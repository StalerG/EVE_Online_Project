import asyncio
import json
from pathlib import Path

import aiohttp
from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.management.base import BaseCommand

from calculator.constants import ESI_INT32_MAX, is_public_station_id
from calculator.models import MarketPrice, Station

ERRORS_FILE = Path(settings.BASE_DIR) / "station_errors.json"
NAMES_URL = "https://esi.evetech.net/latest/universe/names/"
NAMES_BATCH_SIZE = 1000
# /universe/names/ принимает только int32. У структур игроков id больше этого значения.
# ESI_INT32_MAX и is_public_station_id импортированы для обратной совместимости.


def is_placeholder_station_name(name, system_name):
    """Старые сокращённые названия вида «Jita Station» вместо полного имени."""
    return bool(name) and bool(system_name) and name == f"{system_name} Station"


async def _fetch_names_batch(session, ids, retries=3, delay=2):
    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            async with session.post(
                NAMES_URL,
                params={"datasource": "tranquility"},
                json=ids,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status >= 500:
                    last_exc = Exception(f"HTTP {resp.status}")
                    if attempt < retries:
                        await asyncio.sleep(delay * attempt)
                    continue
                resp.raise_for_status()
                return await resp.json()
        except Exception as e:
            last_exc = e
            if attempt < retries:
                await asyncio.sleep(delay * attempt)
    raise last_exc


async def fetch_npc_station_names(location_ids, session, retries=3, delay=2):
    """Возвращает ({location_id: полное название}, {location_id: ошибка})."""
    names = {}
    errors = {}
    ids = sorted({int(location_id) for location_id in location_ids})

    for start in range(0, len(ids), NAMES_BATCH_SIZE):
        chunk = ids[start:start + NAMES_BATCH_SIZE]
        try:
            data = await _fetch_names_batch(session, chunk, retries=retries, delay=delay)
        except Exception as e:
            message = str(e) or e.__class__.__name__
            for loc_id in chunk:
                errors[loc_id] = message
            continue

        found = set()
        for item in data:
            try:
                loc_id = int(item["id"])
                name = item.get("name")
            except (KeyError, TypeError, ValueError):
                continue
            if name:
                names[loc_id] = name
                found.add(loc_id)

        for loc_id in chunk:
            if loc_id not in found:
                errors[loc_id] = "название не найдено в ответе ESI"

    return names, errors


@sync_to_async
def _get_all_location_ids():
    """Получает все уникальные location_id из БД."""
    return list(MarketPrice.objects.filter(
        location_id__isnull=False
    ).values_list("location_id", flat=True).distinct())


@sync_to_async
def _save_station_name(location_id, name):
    """Сохраняет полное название станции в отдельной таблице Station."""
    Station.objects.update_or_create(
        location_id=location_id,
        defaults={"name": name},
    )


@sync_to_async
def _get_db_count():
    return MarketPrice.objects.count()


class Command(BaseCommand):
    help = "Загружает полные названия NPC-станций из ESI API"

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Перезаписать все названия",
        )

    def handle(self, *args, **options):
        self.stdout.write("-" * 78)
        self.stdout.write("| ЗАГРУЗКА НАЗВАНИЙ СТАНЦИЙ |".center(78))
        self.stdout.write("-" * 78)

        location_ids = asyncio.run(_get_all_location_ids())
        public_ids = sorted(
            location_id for location_id in location_ids
            if is_public_station_id(location_id)
        )
        structure_ids = sorted(
            location_id for location_id in location_ids
            if not is_public_station_id(location_id)
        )

        if structure_ids:
            self.stdout.write(self.style.WARNING(
                f"Структуры игроков: {len(structure_ids)} — публичный ESI не отдаёт их названия "
                "без токена с правом esi-universe.read_structures.v1; пропущены"
            ))

        if options["force"]:
            to_fetch = public_ids
            self.stdout.write(f"Режим --force: загрузим все {len(to_fetch)} NPC-станций")
        else:
            existing = dict(
                Station.objects.filter(location_id__in=public_ids)
                .values_list("location_id", "name")
            )
            system_names = {}
            for loc_id, system_name in MarketPrice.objects.filter(
                location_id__in=public_ids
            ).values_list("location_id", "system_name"):
                if not system_names.get(loc_id) and system_name:
                    system_names[loc_id] = system_name

            existing_ids = {
                loc_id for loc_id, name in existing.items()
                if name and not is_placeholder_station_name(name, system_names.get(loc_id, ""))
            }
            to_fetch = [loc_id for loc_id in public_ids if loc_id not in existing_ids]
            self.stdout.write(f"Уже есть полные названия: {len(existing_ids)}")
            self.stdout.write(f"Нужно загрузить: {len(to_fetch)}")

        if not to_fetch:
            self.stdout.write(self.style.SUCCESS("✅ Все полные названия уже загружены"))
            return

        success, errors = asyncio.run(self._fetch_all(to_fetch))

        if errors:
            ERRORS_FILE.write_text(
                json.dumps(errors, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.stdout.write(f"\nОшибки сохранены в {ERRORS_FILE}")
        elif ERRORS_FILE.exists():
            ERRORS_FILE.unlink()
            self.stdout.write("\n✅ Все станции загружены успешно")

        self.stdout.write("=" * 78)
        self.stdout.write(self.style.SUCCESS("ИТОГ ЗАГРУЗКИ СТАНЦИЙ"))
        self.stdout.write("=" * 78)
        self.stdout.write(f"Загружено: {success}")
        self.stdout.write(f"Ошибок: {len(errors)}")
        self.stdout.write(f"Всего записей в БД: {asyncio.run(_get_db_count())}")
        self.stdout.write("=" * 78)

    async def _fetch_all(self, location_ids):
        errors = {}
        success = 0

        async with aiohttp.ClientSession() as session:
            names, fetch_errors = await fetch_npc_station_names(location_ids, session)
            for loc_id, error in fetch_errors.items():
                errors[str(loc_id)] = error

            for loc_id, name in names.items():
                try:
                    await _save_station_name(loc_id, name)
                    success += 1
                except Exception as e:
                    errors[str(loc_id)] = str(e) or e.__class__.__name__

        return success, errors
