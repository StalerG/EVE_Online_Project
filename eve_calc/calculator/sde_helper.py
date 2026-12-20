from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from evesde import SDE, SDENotFoundError
from sqlalchemy import text

# Путь строится от BASE_DIR, иначе SDE ищется относительно текущего каталога
# и при запуске не из eve_calc/ молча создаётся пустая база.
SDE_PATH = Path(settings.BASE_DIR) / "eve.db"
sde = SDE(f"sqlite:///{SDE_PATH.as_posix()}")

_SYSTEMS_CACHE = None


def _base_price(type_id):
    try:
        return sde.item(type_id).base_price or 0.0
    except Exception:
        return 0.0


def get_recipe(product_type_id: int):
    # Сначала manufacturing, затем reaction (in-game рецепты)
    for activity in ("manufacturing", "reaction"):
        try:
            recipes = sde.industry(product=product_type_id, activity=activity)
        except SDENotFoundError:
            recipes = []
        if not recipes:
            continue
        r = recipes[0]
        return {
            "name": get_name(product_type_id),
            "activity": activity,
            "materials": [
                {
                    "type_id": m.type_id,
                    "quantity": m.quantity,
                    "base_price": _base_price(m.type_id),
                }
                for m in r.materials
            ],
            "output_quantity": r.products[0].quantity if r.products else 1,
            "blueprint_id": r.blueprint_id,
            "activity_time": r.activity_time,
        }
    return None


@lru_cache(maxsize=8192)
def get_name(type_id: int):
    try:
        return sde.item(type_id).name
    except Exception:
        return str(type_id)


@lru_cache(maxsize=1)
def get_production_maps():
    """Кэш рецептов SDE: (manufacturing, reactions, planetary).

    Ключ словаря — type_id готового продукта. Значение — словарь с
    blueprint_id/activity_time/materials (для реакций и производства)
    либо schematic_id/cycle_time/tier/materials (для планетарных схем).
    Нужен для построения полной цепочки производства без запроса к БД
    на каждый узел.
    """
    manufacturing = {}
    reactions = {}
    planetary = {}

    with sde.engine.connect() as conn:
        activities = conn.execute(text(
            "SELECT a.blueprint_id, a.activity_type, a.activity_time, "
            "COALESCE(i.published, 0) AS published "
            "FROM industry_activities a "
            "LEFT JOIN dim_items i ON i.type_id = a.blueprint_id "
            "WHERE a.activity_type IN ('manufacturing', 'reaction') "
            "ORDER BY COALESCE(i.published, 0) DESC, a.blueprint_id"
        )).mappings().all()
        products = conn.execute(text(
            "SELECT blueprint_id, activity_type, type_id, quantity "
            "FROM industry_products "
            "WHERE activity_type IN ('manufacturing', 'reaction') "
            "ORDER BY blueprint_id, seq"
        )).mappings().all()
        materials = conn.execute(text(
            "SELECT blueprint_id, activity_type, type_id, quantity "
            "FROM industry_materials "
            "WHERE activity_type IN ('manufacturing', 'reaction') "
            "ORDER BY blueprint_id, seq"
        )).mappings().all()
        schematics = conn.execute(text(
            "SELECT id, name_en, cycle_time FROM planet_schematics ORDER BY id"
        )).mappings().all()
        schematic_types = conn.execute(text(
            "SELECT planet_schematics_id, source_key, quantity, is_input "
            "FROM planet_schematics_types "
            "ORDER BY planet_schematics_id, seq"
        )).mappings().all()

    products_by_bp = defaultdict(list)
    for row in products:
        key = (row["blueprint_id"], row["activity_type"])
        products_by_bp[key].append((row["type_id"], row["quantity"]))
    materials_by_bp = defaultdict(list)
    for row in materials:
        key = (row["blueprint_id"], row["activity_type"])
        materials_by_bp[key].append((row["type_id"], row["quantity"]))

    for activity in activities:
        bp_id = activity["blueprint_id"]
        activity_type = activity["activity_type"]
        key = (bp_id, activity_type)
        target = manufacturing if activity_type == "manufacturing" else reactions
        bp_materials = materials_by_bp.get(key, [])
        for type_id, quantity in products_by_bp.get(key, []):
            # Предпочитаем опубликованный чертёж (а не тестовый),
            # при равенстве — с меньшим id.
            target.setdefault(type_id, {
                "blueprint_id": bp_id,
                "output_quantity": quantity,
                "activity_time": activity["activity_time"],
                "materials": bp_materials,
            })

    schematic_meta = {row["id"]: row for row in schematics}
    schematic_inputs = defaultdict(list)
    schematic_outputs = {}
    for row in schematic_types:
        schematic_id = row["planet_schematics_id"]
        if row["is_input"]:
            schematic_inputs[schematic_id].append((row["source_key"], row["quantity"]))
        else:
            schematic_outputs[schematic_id] = (row["source_key"], row["quantity"])

    for schematic_id, (product_id, output_quantity) in schematic_outputs.items():
        meta = schematic_meta.get(schematic_id)
        if not meta:
            continue
        planetary.setdefault(product_id, {
            "schematic_id": schematic_id,
            "schematic_name": meta["name_en"] or "",
            "output_quantity": output_quantity,
            "cycle_time": meta["cycle_time"],
            "materials": schematic_inputs.get(schematic_id, []),
        })

    tier_cache = {}

    def pi_tier(type_id, stack=()):
        if type_id in tier_cache:
            return tier_cache[type_id]
        info = planetary.get(type_id)
        if not info or type_id in stack:
            return 0
        subtiers = [
            pi_tier(material_id, stack + (type_id,))
            for material_id, _quantity in info["materials"]
            if material_id in planetary
        ]
        tier = 1 + (max(subtiers) if subtiers else 0)
        tier_cache[type_id] = tier
        return tier

    for type_id, info in planetary.items():
        info["tier"] = pi_tier(type_id)

    return manufacturing, reactions, planetary


def get_reaction_recipe(product_type_id: int):
    """Реакционный чертёж (формула) для продукта реакции или None."""
    _, reactions, _ = get_production_maps()
    info = reactions.get(product_type_id)
    if not info:
        return None
    return {
        "type_id": product_type_id,
        "name": get_name(product_type_id),
        "blueprint_id": info["blueprint_id"],
        "blueprint_name": get_name(info["blueprint_id"]),
        "output_quantity": info["output_quantity"],
        "activity_time": info["activity_time"],
        "materials": [
            {"type_id": type_id, "name": get_name(type_id), "quantity": quantity}
            for type_id, quantity in info["materials"]
        ],
    }


def get_planetary_schematic(product_type_id: int):
    """Планетарная схема (PI) для продукта или None."""
    _, _, planetary = get_production_maps()
    info = planetary.get(product_type_id)
    if not info:
        return None
    return {
        "type_id": product_type_id,
        "name": get_name(product_type_id),
        "schematic_id": info["schematic_id"],
        "schematic_name": info["schematic_name"],
        "tier": info["tier"],
        "cycle_time": info["cycle_time"],
        "output_quantity": info["output_quantity"],
        "materials": [
            {"type_id": type_id, "name": get_name(type_id), "quantity": quantity}
            for type_id, quantity in info["materials"]
        ],
    }


@lru_cache(maxsize=1)
def get_ship_list():
    ships = sde.items(category="Ship", published=True)
    result = []
    for s in ships:
        if not sde.industry(product=s.type_id, activity="manufacturing"):
            continue
        result.append({
            "id": s.type_id,
            "name": s.name,
            "group": s.group_name or "",
            "race": s.race_name or "",
            "race_id": s.race_id or 0,
            "faction": s.faction_name or "",
            "faction_id": s.faction_id or 0,
            "meta": s.meta_group_name or "Tech I",
            "portion_size": s.portion_size or 1,
        })
    result.sort(key=lambda x: x["name"])
    return result


def clear_caches():
    """Сбрасывает кэш SDE (например, после обновления eve.db)."""
    get_ship_list.cache_clear()
    get_all_material_type_ids.cache_clear()
    get_chain_type_ids.cache_clear()
    get_all_price_type_ids.cache_clear()
    get_production_maps.cache_clear()
    get_name.cache_clear()


@lru_cache(maxsize=1)
def get_all_material_type_ids():
    ships = sde.items(category="Ship", published=True)
    ids = set()
    for ship in ships:
        recipes = sde.industry(product=ship.type_id, activity="manufacturing")
        if recipes:
            for m in recipes[0].materials:
                ids.add(m.type_id)
    return sorted(ids)


@lru_cache(maxsize=1)
def get_chain_type_ids():
    """Типы, входящие в цепочки реакций и планетарной продукции.

    Это продукты реакций/PI и все их материалы — им нужны иконки
    в таблицах цепочек.
    """
    _, reactions, planetary = get_production_maps()
    ids = set(reactions) | set(planetary)
    for info in reactions.values():
        for material_id, _qty in info["materials"]:
            ids.add(material_id)
    for info in planetary.values():
        for material_id, _qty in info["materials"]:
            ids.add(material_id)
    return sorted(ids)


@lru_cache(maxsize=1)
def get_all_price_type_ids():
    """Материалы + сами корабли: нужны и себестоимость, и цена продажи."""
    ids = set(get_all_material_type_ids())
    ids.update(ship["id"] for ship in get_ship_list())
    return sorted(ids)


def get_system_info(system_id):
    """Возвращает (system_name, region_name) по solar_system_id."""
    global _SYSTEMS_CACHE
    if _SYSTEMS_CACHE is None:
        _SYSTEMS_CACHE = {s.solar_system_id: s for s in sde.systems()}
    s = _SYSTEMS_CACHE.get(system_id)
    if not s:
        return "", ""
    return s.name or "", s.region_name or ""
