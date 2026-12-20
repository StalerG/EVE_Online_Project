import sys
import urllib.request
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from calculator.sde_helper import (
    get_all_material_type_ids,
    get_chain_type_ids,
    get_ship_list,
)

ICON_SIZE = 64
TYPE_URL = "https://images.evetech.net/types/{id}/icon?size={size}"
FACTION_URL = "https://images.evetech.net/corporations/{id}/logo?size={size}"


def draw_bar(current, total, width=30):
    filled = int(width * current / total) if total else 0
    bar = "█" * filled + "░" * (width - filled)
    pct = current * 100 // total if total else 0
    return f"[{bar}] {pct:>3}% ({current}/{total})"


class Command(BaseCommand):
    help = "Скачивает иконки кораблей/материалов и фракций"

    def add_arguments(self, parser):
        parser.add_argument("--size", type=int, default=ICON_SIZE)
        parser.add_argument("--force", action="store_true")

    def handle(self, *args, **options):
        size = options["size"]
        force = options["force"]

        base = Path(settings.BASE_DIR) / "calculator" / "static" / "calculator"
        icons_dir = base / "icons"
        factions_dir = base / "factions"

        for d in (icons_dir, factions_dir):
            d.mkdir(parents=True, exist_ok=True)

        ships = get_ship_list()
        materials = get_all_material_type_ids()

        # type_id — корабли + материалы + типы цепочек (реакции/PI)
        type_ids = sorted(
            {s["id"] for s in ships}
            | set(materials)
            | set(get_chain_type_ids())
        )

        # faction_id — только фракции, что встречаются у кораблей
        faction_ids = sorted({s["faction_id"] for s in ships if s["faction_id"]})

        self.stdout.write(
            f"Найдено: типов={len(type_ids)}, фракций={len(faction_ids)}"
        )

        # --- Чистка устаревших ---
        def clean(dir_path, valid_ids):
            existing = {int(p.stem) for p in dir_path.glob("*.png") if p.stem.isdigit()}
            stale = existing - set(valid_ids)
            for tid in stale:
                (dir_path / f"{tid}.png").unlink(missing_ok=True)
            if stale:
                self.stdout.write(
                    self.style.WARNING(
                        f"  {dir_path.name}: удалено устаревших — {len(stale)}"
                    )
                )

        clean(icons_dir, type_ids)
        clean(factions_dir, faction_ids)

        # --- Скачивание ---
        def download_group(label, dir_path, ids, url_template):
            total = len(ids)
            if not total:
                return 0, 0, []

            downloaded = 0
            skipped = 0
            errors = []

            sys.stdout.write(f"\n{label:<10} {draw_bar(0, total)}")
            sys.stdout.flush()

            for i, tid in enumerate(ids, 1):
                path = dir_path / f"{tid}.png"

                if path.exists() and not force:
                    skipped += 1
                    sys.stdout.write(
                        f"\r{label:<10} {draw_bar(i, total)} "
                        f"downloaded={downloaded} skipped={skipped} errors={len(errors)}"
                    )
                    sys.stdout.flush()
                    continue

                url = url_template.format(id=tid, size=size)
                try:
                    with urllib.request.urlopen(url, timeout=10) as resp:
                        path.write_bytes(resp.read())
                    downloaded += 1
                except Exception as e:
                    errors.append((tid, str(e)))

                sys.stdout.write(
                    f"\r{label:<10} {draw_bar(i, total)} "
                    f"downloaded={downloaded} skipped={skipped} errors={len(errors)}"
                )
                sys.stdout.flush()

            sys.stdout.write("\n")
            return downloaded, skipped, errors

        d1, s1, e1 = download_group("Типы", icons_dir, type_ids, TYPE_URL)
        d2, s2, e2 = download_group("Фракции", factions_dir, faction_ids, FACTION_URL)

        # --- Итог ---
        self.stdout.write("\n" + "=" * 78)
        self.stdout.write(self.style.SUCCESS("ИТОГ ЗАГРУЗКИ ИКОНОК"))
        self.stdout.write("=" * 78)
        self.stdout.write(
            f"{'Группа':<12} | {'Скачано':>8} | {'Пропущ':>8} | {'Ошибок':>8} | {'Всего':>8}"
        )
        self.stdout.write("-" * 78)

        for label, d, s, e in [
            ("Типы", d1, s1, e1),
            ("Фракции", d2, s2, e2),
        ]:
            total = d + s + len(e)
            self.stdout.write(
                f"{label:<12} | {d:>8} | {s:>8} | {len(e):>8} | {total:>8}"
            )

        self.stdout.write("-" * 78)
        all_errors = e1 + e2
        self.stdout.write(
            f"{'ИТОГО':<12} | {d1+d2:>8} | {s1+s2:>8} | "
            f"{len(all_errors):>8} | {d1+d2+s1+s2+len(all_errors):>8}"
        )
        self.stdout.write("=" * 78)

        if all_errors:
            self.stdout.write("\n" + self.style.WARNING("ОШИБКИ:"))
            for tid, err in all_errors[:20]:
                self.stdout.write(self.style.WARNING(f"  {tid}: {err}"))
            if len(all_errors) > 20:
                self.stdout.write(
                    self.style.WARNING(f"  ... и ещё {len(all_errors) - 20}")
                )

        self.stdout.write(f"\nПапки: {base}")
        self.stdout.write("=" * 78)