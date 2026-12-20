import json
import sys
import asyncio
from pathlib import Path
from datetime import timedelta
from types import SimpleNamespace

import aiohttp
from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from calculator.constants import HUBS, is_public_station_id
from calculator.models import MarketPrice, Station
from calculator.sde_helper import get_all_price_type_ids, get_system_info

ERRORS_FILE = Path(settings.BASE_DIR) / "price_errors.json"


def draw_bar(current, total, width=30):
    filled = int(width * current / total) if total else 0
    bar = "█" * filled + "░" * (width - filled)
    pct = current * 100 // total if total else 0
    return f"[{bar}] {pct:>3}% ({current}/{total})"


def parse_orders(orders):
    by_loc = {}
    for o in orders:
        loc = getattr(o, "location_id", None)
        sys_id = getattr(o, "system_id", None)
        if not loc:
            continue
        d = by_loc.setdefault(loc, {"sell": None, "buy": None, "system_id": sys_id})
        if getattr(o, "is_buy_order", False):
            if d["buy"] is None or o.price > d["buy"]:
                d["buy"] = o.price
        else:
            if d["sell"] is None or o.price < d["sell"]:
                d["sell"] = o.price
    return by_loc


async def fetch_orders_async(region_id, type_id, session, retries=3, delay=2):
    """Загружает все страницы ордеров ESI для региона и типа."""
    url = f"https://esi.evetech.net/latest/markets/{region_id}/orders/"
    all_orders = []
    page = 1

    while True:
        params = {
            "order_type": "all",
            "type_id": type_id,
            "datasource": "tranquility",
            "page": page,
        }
        last_exc = None
        data = None
        pages = 1

        for attempt in range(1, retries + 1):
            try:
                async with session.get(
                    url, params=params, timeout=aiohttp.ClientTimeout(total=30)
                ) as resp:
                    if resp.status == 404:
                        return all_orders
                    if resp.status == 504 or resp.status >= 500:
                        last_exc = Exception(f"HTTP {resp.status}")
                        if attempt < retries:
                            await asyncio.sleep(delay * attempt)
                        continue
                    resp.raise_for_status()
                    data = await resp.json()
                    try:
                        pages = max(1, int(resp.headers.get("X-Pages", "1")))
                    except (TypeError, ValueError):
                        pages = 1
                    break
            except Exception as e:
                last_exc = e
                if attempt < retries:
                    await asyncio.sleep(delay * attempt)
        else:
            raise last_exc

        for o in data:
            all_orders.append(
                SimpleNamespace(
                    location_id=o.get("location_id"),
                    system_id=o.get("system_id"),
                    price=o.get("price"),
                    is_buy_order=o.get("is_buy_order", False),
                )
            )

        if page >= pages:
            return all_orders
        page += 1


@sync_to_async
def _load_fresh_cache(hubs, cutoff):
    cache = {}
    if cutoff is None:
        return cache
    for hub_name, region_id in hubs.items():
        qs = MarketPrice.objects.filter(region_id=region_id, updated__gte=cutoff)
        for tid, updated in qs.values_list("type_id", "updated"):
            cache[(region_id, tid)] = updated
    return cache


@sync_to_async
def _save_hub_prices(region_id, tid, orders):
    by_loc = parse_orders(orders)
    if not by_loc:
        return

    locs = list(by_loc)
    existing = set(
        Station.objects.filter(location_id__in=locs).values_list("location_id", flat=True)
    )
    missing_locs = [loc for loc in locs if loc not in existing]
    if missing_locs:
        # Названия станций хранятся отдельно и не затираются при обновлении цен.
        Station.objects.bulk_create(
            [Station(location_id=loc) for loc in missing_locs],
            ignore_conflicts=True,
        )

    rows = []
    for loc, d in by_loc.items():
        sys_id = d["system_id"]
        sys_name, region_name = get_system_info(sys_id) if sys_id else ("", "")
        rows.append(
            MarketPrice(
                region_id=region_id,
                type_id=tid,
                location_id=loc,
                location_type="station" if is_public_station_id(loc) else "structure",
                system_id=sys_id,
                system_name=sys_name,
                region_name=region_name,
                sell=d["sell"],
                buy=d["buy"],
            )
        )
    MarketPrice.objects.bulk_create(
        rows,
        update_conflicts=True,
        unique_fields=["region_id", "type_id", "location"],
        update_fields=[
            "location_type",
            "system_id",
            "system_name",
            "region_name",
            "sell",
            "buy",
            "updated",
        ],
    )


class Command(BaseCommand):
    help = "Обновляет цены на все материалы из рецептов и сами корабли (по станциям)"

    def add_arguments(self, parser):
        parser.add_argument("--only-errors", action="store_true")
        parser.add_argument("--max-age", type=float, default=0)
        parser.add_argument("--hubs", type=str, default="")

    def handle(self, *args, **options):
        needed_types = get_all_price_type_ids()
        total = len(needed_types)
        self.stdout.write("-" * 99)
        self.stdout.write(f"| Найдено слотов для загрузки: {total} |".center(99))
        self.stdout.write("-" * 99)

        hubs_filter = options["hubs"]
        if hubs_filter:
            allowed = {h.strip() for h in hubs_filter.split(",") if h.strip()}
            hubs = {k: v for k, v in HUBS.items() if k in allowed}
            if not hubs:
                self.stdout.write(self.style.ERROR("Не найдено ни одного хаба из --hubs"))
                return
        else:
            hubs = HUBS

        only_errors = options["only_errors"]
        if only_errors:
            if not ERRORS_FILE.exists():
                self.stdout.write(self.style.WARNING("price_errors.json не найден — нечего добивать"))
                return
            data = json.loads(ERRORS_FILE.read_text(encoding="utf-8"))
            types_by_hub = {}
            for hub_name in hubs:
                error_ids = {int(tid) for tid in data.get(hub_name, [])}
                types_by_hub[hub_name] = [tid for tid in needed_types if tid in error_ids]
            total = sum(len(ids) for ids in types_by_hub.values())
            self.stdout.write(f"Режим --only-errors: type_id к добивке: {total}")
            if total == 0:
                self.stdout.write(self.style.SUCCESS("Ошибок для выбранных хабов нет — обновлять нечего"))
                return
        else:
            if not needed_types:
                self.stdout.write(self.style.WARNING("Список type_id пуст — выходим"))
                return
            types_by_hub = {hub_name: needed_types for hub_name in hubs}

            # Удаляем цены только при полном обновлении: при --only-errors
            # остальные материалы должны остаться в базе.
            needed_set = set(needed_types)
            for hub_name, region_id in hubs.items():
                stale = MarketPrice.objects.filter(region_id=region_id).exclude(
                    type_id__in=needed_set
                )
                deleted_count = stale.count()
                if deleted_count:
                    stale.delete()
                    self.stdout.write(
                        self.style.WARNING(
                            f"  {hub_name.capitalize():<10} удалено устаревших записей — {deleted_count}"
                        )
                    )

        max_age = options["max_age"]
        cutoff = timezone.now() - timedelta(hours=max_age) if max_age > 0 else None

        stats = asyncio.run(self._process_all(hubs, types_by_hub, cutoff))
        self._save_errors(stats)

        self._print_table(stats, total)

        # count — уже в синхронном контексте, после asyncio.run
        self.stdout.write(f"\nЗаписей в БД: {MarketPrice.objects.count()}")
        self.stdout.write("=" * 78)

    def _save_errors(self, stats):
        """Сохраняет ошибки только что обработанных хабов, не теряя чужие."""
        existing = {}
        if ERRORS_FILE.exists():
            try:
                loaded = json.loads(ERRORS_FILE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    existing = loaded
            except (OSError, ValueError):
                existing = {}

        all_errors = {}
        for hub_name in HUBS:
            if hub_name in stats:
                all_errors[hub_name] = [tid for tid, _ in stats[hub_name]["errors"]]
            elif hub_name in existing:
                all_errors[hub_name] = existing[hub_name]
        for hub_name, ids in existing.items():
            if hub_name not in all_errors:
                all_errors[hub_name] = ids

        if any(all_errors.values()):
            ERRORS_FILE.write_text(
                json.dumps(all_errors, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.stdout.write(f"\nОшибки сохранены в {ERRORS_FILE}")
        elif ERRORS_FILE.exists():
            ERRORS_FILE.unlink()
            self.stdout.write(f"\nФайл ошибок {ERRORS_FILE} удалён — всё чисто")

    async def _process_all(self, hubs, types_by_hub, cutoff):
        fresh_cache = await _load_fresh_cache(hubs, cutoff)
        if fresh_cache:
            self.stdout.write(f"📥 Загружено {len(fresh_cache)} записей в кэш")

        stats = {}

        async with aiohttp.ClientSession() as session:
            semaphore = asyncio.Semaphore(10)

            for hub_name, region_id in hubs.items():
                needed_types = types_by_hub.get(hub_name, [])
                ok = 0
                empty = 0
                skipped = 0
                errors = []

                to_fetch = [
                    tid for tid in needed_types
                    if (region_id, tid) not in fresh_cache
                ]
                skipped = len(needed_types) - len(to_fetch)
                hub_total = len(to_fetch)

                sys.stdout.write(
                    f"\n{hub_name.capitalize():<10} {draw_bar(0, hub_total)} "
                    f"ok={ok} empty={empty} skipped={skipped} errors={len(errors)}"
                )
                sys.stdout.flush()

                async def do_fetch(tid):
                    async with semaphore:
                        try:
                            orders = await fetch_orders_async(region_id, tid, session)
                            return (tid, orders, None)
                        except Exception as e:
                            return (tid, None, str(e))

                tasks = [do_fetch(tid) for tid in to_fetch]
                completed = 0
                batch_size = 50

                for i in range(0, hub_total, batch_size):
                    batch = tasks[i:i + batch_size]
                    results = await asyncio.gather(*batch, return_exceptions=False)
                    for tid, orders, err in results:
                        if err:
                            errors.append((tid, err))
                        elif not orders:
                            empty += 1
                        else:
                            await _save_hub_prices(region_id, tid, orders)
                            ok += 1
                    completed += len(batch)
                    sys.stdout.write(
                        f"\r{hub_name.capitalize():<10} {draw_bar(completed, hub_total)} "
                        f"ok={ok} empty={empty} skipped={skipped} errors={len(errors)}"
                    )
                    sys.stdout.flush()
                    if i + batch_size < hub_total:
                        await asyncio.sleep(0.3)

                sys.stdout.write("\n")
                stats[hub_name] = {
                    "ok": ok,
                    "empty": empty,
                    "skipped": skipped,
                    "errors": errors,
                }
                await asyncio.sleep(1)

        return stats

    def _print_table(self, stats, total):
        self.stdout.write("\n" + "=" * 78)
        self.stdout.write(self.style.SUCCESS("ИТОГ ОБНОВЛЕНИЯ ЦЕН"))
        self.stdout.write("=" * 78)
        self.stdout.write(
            f"{'Хаб':<10} | {'OK':>6} | {'Empty':>7} | {'Skip':>7} | {'Errors':>7} | {'Всего':>7}"
        )
        self.stdout.write("-" * 78)

        total_errors = total_empty = total_ok = total_skipped = 0
        for hub_name, st in stats.items():
            hub_total = st["ok"] + st["empty"] + st["skipped"] + len(st["errors"])
            total_ok += st["ok"]
            total_empty += st["empty"]
            total_skipped += st["skipped"]
            total_errors += len(st["errors"])
            self.stdout.write(
                f"{hub_name.capitalize():<10} | {st['ok']:>6} | {st['empty']:>7} | "
                f"{st['skipped']:>7} | {len(st['errors']):>7} | {hub_total:>7}"
            )

        self.stdout.write("-" * 78)
        self.stdout.write(
            f"{'ИТОГО':<10} | {total_ok:>6} | {total_empty:>7} | "
            f"{total_skipped:>7} | {total_errors:>7} | "
            f"{total_ok + total_empty + total_skipped + total_errors:>7}"
        )
        self.stdout.write("=" * 78)

        if total_errors:
            self.stdout.write("\n" + self.style.WARNING("ОШИБКИ:"))
            for hub_name, st in stats.items():
                for tid, err in st["errors"]:
                    self.stdout.write(self.style.WARNING(f"  {hub_name} / {tid}: {err}"))
