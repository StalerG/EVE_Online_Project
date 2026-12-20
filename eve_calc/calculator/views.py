from math import ceil

from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import render

from calculator.esi_market import get_adjusted_prices, get_system_cost_index, get_system_id_by_name
from calculator.constants import (
    DEFAULT_HUB,
    HUBS,
    MAX_MATERIAL_BONUS,
    RIG_ME,
    RIG_TE,
    STRUCTURES,
)
from calculator.models import CalculationPreset, MarketPrice, StockItem
from calculator.sde_helper import (
    get_name,
    get_production_maps,
    get_recipe,
    get_ship_list,
)


def _row_info(row):
    return {
        "price": row["sell"],
        "location_id": row["location_id"],
        "station_name": row["location__name"] or "",
        "system_name": row["system_name"],
        "region_name": row["region_name"],
        "region_id": row["region_id"],
    }


def _price_rows(type_ids):
    """Прибыльные sell-ордера, отсортированные по цене (минимум — первым)."""
    return (
        MarketPrice.objects.filter(
            type_id__in=type_ids,
            sell__isnull=False,
            sell__gt=0,
        )
        .order_by("type_id", "sell", "id")
        .values(
            "type_id",
            "sell",
            "location_id",
            "location__name",
            "system_name",
            "region_name",
            "region_id",
        )
    )


def get_best_prices(type_ids, region_id=None):
    """Возвращает минимальную sell-цену для каждого type_id.

    Если передан region_id, учитываются только станции этого региона.
    Без region_id поиск идёт по всем сохранённым регионам.
    """
    if not type_ids:
        return {}

    best = {}
    for row in _price_rows(type_ids):
        if region_id is not None and row["region_id"] != region_id:
            continue
        best.setdefault(row["type_id"], _row_info(row))
    return best


def get_price_maps(type_ids, region_id, jita_region, include_alt=False):
    """Один запрос к БД: (цены хаба, цены Jita, глобальный минимум[, вне хаба])."""
    hub_prices, jita_prices, best_prices, alt_prices = {}, {}, {}, {}
    if type_ids:
        for row in _price_rows(type_ids):
            tid = row["type_id"]
            info = _row_info(row)
            if tid not in best_prices:
                best_prices[tid] = info
            if row["region_id"] == region_id:
                if tid not in hub_prices:
                    hub_prices[tid] = info
            elif tid not in alt_prices:
                # Строки отсортированы по sell, поэтому первая строка вне
                # выбранного региона — лучшая цена вне хаба.
                alt_prices[tid] = info
            if row["region_id"] == jita_region and tid not in jita_prices:
                jita_prices[tid] = info
    if include_alt:
        return hub_prices, jita_prices, best_prices, alt_prices
    return hub_prices, jita_prices, best_prices


def _parse_int(raw, default, minimum, maximum):
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


def _parse_float(raw, default, minimum, maximum):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


def _get_preset(request):
    raw = request.GET.get("preset", "").strip()
    if not raw:
        return None
    try:
        preset_id = int(raw)
    except ValueError:
        return None
    return CalculationPreset.objects.filter(pk=preset_id).first()


def get_calc_settings(request):
    """Настройки расчёта (in-game): ME/TE, структура, риги, навыки, импланты, индексы и налоги."""
    preset = _get_preset(request)
    raw_structure = request.GET.get("structure") or (preset.structure if preset else "")
    if raw_structure not in STRUCTURES:
        raw_structure = "npc"

    defaults = {
        "me": 0,
        "te": 0,
        "runs": 1,
        "rig_mfg": preset.rig_mfg if preset else 0.0,
        "rig_te": 0.0,
        "industry_skill": 0,
        "adv_industry_skill": 0,
        "reaction_skill": 0,
        "implant_te": 0.0,
        "sys_mfg_idx": preset.sys_mfg_idx if preset else 0.0,
        "fac_tax": preset.fac_tax if preset else 0.0,
        "tax_rate": preset.tax_rate if preset else 0.0,
    }
    structure = STRUCTURES[raw_structure]
    industry_skill = _parse_int(
        request.GET.get("industry_skill"), defaults["industry_skill"], 0, 5
    )
    adv_industry_skill = _parse_int(
        request.GET.get("adv_industry_skill"), defaults["adv_industry_skill"], 0, 5
    )
    reaction_skill = _parse_int(
        request.GET.get("reaction_skill"), defaults["reaction_skill"], 0, 5
    )
    # Авто-расчёт бонуса навыков (как в игре): 4%/ур. Industry, 3%/ур. Adv. Industry.
    skill_te = industry_skill * 4 + adv_industry_skill * 3

    # Риги: можно выбрать пресет (T1/T2 + sec) или передать числом.
    rig_me_key = request.GET.get("rig_me_key")
    rig_te_key = request.GET.get("rig_te_key")
    if rig_me_key in RIG_ME:
        rig_mfg = RIG_ME[rig_me_key]["value"]
    elif "rig_mfg" in request.GET or rig_me_key == "custom":
        rig_mfg = _parse_float(request.GET.get("rig_mfg"), defaults["rig_mfg"], 0, 100)
        rig_me_key = "custom"
    else:
        # Нет явного параметра — берём дефолт/пресет.
        rig_mfg = _parse_float(None, defaults["rig_mfg"], 0, 100)
        rig_me_key = "none" if rig_mfg == 0 else "custom"

    if rig_te_key in RIG_TE:
        rig_te = RIG_TE[rig_te_key]["value"]
    elif "rig_te" in request.GET or rig_te_key == "custom":
        rig_te = _parse_float(request.GET.get("rig_te"), defaults["rig_te"], 0, 100)
        rig_te_key = "custom"
    else:
        rig_te = _parse_float(None, defaults["rig_te"], 0, 100)
        rig_te_key = "none" if rig_te == 0 else "custom"

    sys_mfg_idx = _parse_float(
        request.GET.get("sys_mfg_idx"), defaults["sys_mfg_idx"], 0, 100
    )
    system_id_raw = request.GET.get("system_id")
    system_id = _parse_int(system_id_raw, 0, 0, 2**31 - 1) if system_id_raw else None
    system_name = (request.GET.get("system") or "").strip()
    if not system_id and system_name:
        system_id = get_system_id_by_name(system_name)
    if system_id:
        idx = get_system_cost_index(system_id, "manufacturing")
        if idx is not None:
            sys_mfg_idx = round(float(idx) * 100, 4)

    return {
        "preset": preset,
        "structure": raw_structure,
        "structure_label": structure["label"],
        "structure_bonus": structure["material_bonus"],
        "structure_time_bonus": structure.get("time_bonus", 0.0),
        "me": _parse_int(request.GET.get("me"), defaults["me"], 0, 10),
        "te": _parse_int(request.GET.get("te"), defaults["te"], 0, 20),
        "runs": _parse_int(request.GET.get("runs"), defaults["runs"], 1, 100000),
        "rig_mfg": rig_mfg,
        "rig_me_key": rig_me_key,
        "rig_te": rig_te,
        "rig_te_key": rig_te_key,
        "industry_skill": industry_skill,
        "adv_industry_skill": adv_industry_skill,
        "reaction_skill": reaction_skill,
        "skill_te": skill_te,
        "implant_te": _parse_float(
            request.GET.get("implant_te"), defaults["implant_te"], 0, 100
        ),
        "sys_mfg_idx": sys_mfg_idx,
        "system_id": system_id,
        "fac_tax": _parse_float(request.GET.get("fac_tax"), defaults["fac_tax"], 0, 100),
        "tax_rate": _parse_float(request.GET.get("tax_rate"), defaults["tax_rate"], 0, 100),
    }


def material_factor(me, structure_bonus, rig_mfg):
    """Множитель расхода материалов (как в игре, мультипликативно)."""
    me = max(0.0, min(10.0, float(me or 0)))
    structure_bonus = max(0.0, float(structure_bonus or 0))
    rig_mfg = max(0.0, float(rig_mfg or 0))
    return (1.0 - me / 100.0) * (1.0 - structure_bonus / 100.0) * (1.0 - rig_mfg / 100.0)


def material_reduction_pct(me, structure_bonus, rig_mfg):
    """Итоговое снижение расхода материалов, % (для отображения)."""
    factor = material_factor(me, structure_bonus, rig_mfg)
    pct = (1.0 - factor) * 100.0
    return round(max(0.0, pct), 4)


def apply_material_reduction(quantity, reduction):
    """Совместимость: применяет снижение в % к количеству (минимум 1 единица)."""
    if reduction <= 0:
        return quantity
    return max(1, ceil(quantity * (100 - reduction) / 100))


def apply_material_reduction_for_runs(base_quantity, runs, reduction, *, me=None, structure_bonus=None, rig_mfg=None):
    """Снижение материалов для N прогонов (формула EVE: max(runs, ceil(round(runs*base*factor,2))))."""
    runs = max(1, int(runs or 1))
    base_quantity = max(0, int(base_quantity or 0))
    if base_quantity == 0:
        return 0
    if me is not None or structure_bonus is not None or rig_mfg is not None:
        factor = material_factor(me or 0, structure_bonus or 0, rig_mfg or 0)
    else:
        factor = 1.0
        if reduction > 0:
            factor = max(0.0, (100.0 - float(reduction)) / 100.0)
    return max(runs, ceil(round(runs * base_quantity * factor, 2)))


def adjusted_quantity(quantity, me, structure_bonus, rig_mfg):
    """Количество материала с учётом ME, бонуса структуры и ригов."""
    return apply_material_reduction(
        quantity, material_reduction_pct(me, structure_bonus, rig_mfg)
    )


def _ceil_div(a, b):
    return (a + b - 1) // b


def build_production_chain(root_materials, reduction_pct):
    """Считает реакции и планетарную продукцию для полного цикла.

    root_materials — материалы верхнего уровня (с уже применённым ME).
    Для каждого manufacturing-этапа вглубь применяется то же снижение
    reduction_pct. Реакции считаются циклами по реакционным формулам,
    планетарные товары — циклами по схемам PI. Возвращает
    (reactions, planetary_products) — списки словарей, отсортированные
    по убыванию требуемого количества.
    """
    manufacturing, reactions_map, planetary_map = get_production_maps()
    reaction_acc = {}
    planetary_acc = {}

    def expand(type_id, quantity, stack):
        if quantity <= 0:
            return
        if type_id in reactions_map:
            info = reactions_map[type_id]
            out_qty = max(1, info["output_quantity"] or 1)
            runs = _ceil_div(quantity, out_qty)
            acc = reaction_acc.setdefault(type_id, {"need": 0, "runs": 0})
            acc["need"] += quantity
            acc["runs"] += runs
            next_stack = stack | {type_id}
            for material_id, material_qty in info["materials"]:
                expand(material_id, runs * material_qty, next_stack)
            return
        if type_id in planetary_map:
            info = planetary_map[type_id]
            out_qty = max(1, info["output_quantity"] or 1)
            cycles = _ceil_div(quantity, out_qty)
            acc = planetary_acc.setdefault(type_id, {"need": 0, "cycles": 0})
            acc["need"] += quantity
            acc["cycles"] += cycles
            next_stack = stack | {type_id}
            for material_id, material_qty in info["materials"]:
                expand(material_id, cycles * material_qty, next_stack)
            return
        if type_id in manufacturing and type_id not in stack and len(stack) < 30:
            info = manufacturing[type_id]
            out_qty = max(1, info["output_quantity"] or 1)
            runs = _ceil_div(quantity, out_qty)
            next_stack = stack | {type_id}
            for material_id, material_qty in info["materials"]:
                per_run = apply_material_reduction(material_qty, reduction_pct)
                expand(material_id, runs * per_run, next_stack)

    for material in root_materials:
        expand(
            material["type_id"],
            material.get("adjusted_quantity", material["quantity"]),
            frozenset(),
        )

    reaction_rows = []
    for type_id, acc in reaction_acc.items():
        info = reactions_map[type_id]
        out_qty = max(1, info["output_quantity"] or 1)
        per_run_time = info.get("activity_time") or 0
        runs = acc["runs"]
        reaction_rows.append({
            "type_id": type_id,
            "name": get_name(type_id),
            "quantity": acc["need"],
            "runs": runs,
            "output_quantity": out_qty,
            "blueprint_id": info["blueprint_id"],
            "blueprint_name": get_name(info["blueprint_id"]),
            "time_per_run": per_run_time,
            "total_time": per_run_time * runs,
            "materials": [
                {
                    "type_id": material_id,
                    "name": get_name(material_id),
                    "quantity": material_qty,
                    "total_quantity": material_qty * runs,
                }
                for material_id, material_qty in info["materials"]
            ],
        })
    reaction_rows.sort(key=lambda row: (-row["quantity"], row["name"]))

    planetary_rows = []
    for type_id, acc in planetary_acc.items():
        info = planetary_map[type_id]
        out_qty = max(1, info["output_quantity"] or 1)
        cycle_time = info.get("cycle_time") or 0
        cycles = acc["cycles"]
        planetary_rows.append({
            "type_id": type_id,
            "name": get_name(type_id),
            "quantity": acc["need"],
            "cycles": cycles,
            "output_quantity": out_qty,
            "schematic_id": info["schematic_id"],
            "schematic_name": info.get("schematic_name") or get_name(type_id),
            "tier": info.get("tier") or 0,
            "cycle_time": cycle_time,
            "total_time": cycle_time * cycles,
            "materials": [
                {
                    "type_id": material_id,
                    "name": get_name(material_id),
                    "quantity": material_qty,
                    "total_quantity": material_qty * cycles,
                    "is_pi": material_id in planetary_map,
                }
                for material_id, material_qty in info["materials"]
            ],
        })
    planetary_rows.sort(key=lambda row: (-row["quantity"], row["name"]))

    return reaction_rows, planetary_rows


def _get_stock(type_ids):
    if not type_ids:
        return {}
    return dict(
        StockItem.objects.filter(type_id__in=type_ids, quantity__gt=0)
        .values_list("type_id", "quantity")
    )


def calculate(request):
    raw_type_id = request.GET.get("type_id", "").strip()
    is_json = request.GET.get("format") == "json"
    if raw_type_id:
        try:
            type_id = int(raw_type_id)
        except (TypeError, ValueError):
            type_id = None
        if type_id is None or type_id <= 0:
            if is_json:
                return JsonResponse(
                    {
                        "error": "invalid_type_id",
                        "detail": "type_id должен быть положительным целым числом",
                    },
                    status=400,
                )
            return HttpResponseBadRequest(
                "Некорректный type_id: ожидается положительное целое число."
            )
    else:
        type_id = 4306

    hub = request.GET.get("hub", DEFAULT_HUB)
    if hub not in HUBS:
        hub = DEFAULT_HUB
    region_id = HUBS[hub]
    jita_region = HUBS[DEFAULT_HUB]

    calc = get_calc_settings(request)
    runs = calc["runs"]

    recipe = get_recipe(type_id)
    activity = (recipe or {}).get("activity", "manufacturing")
    is_reaction = activity == "reaction"

    # In-game: реакции не используют ME/TE чертежа; время зависит от навыка Reactions.
    eff_me = 0 if is_reaction else calc["me"]
    eff_te = 0 if is_reaction else calc["te"]
    eff_industry_skill = 0 if is_reaction else calc["industry_skill"]
    eff_adv_industry_skill = 0 if is_reaction else calc["adv_industry_skill"]
    eff_reaction_skill = calc.get("reaction_skill", 0) if is_reaction else 0
    eff_skill_te = (eff_reaction_skill * 4) if is_reaction else (eff_industry_skill * 4 + eff_adv_industry_skill * 3)

    reduction_pct = material_reduction_pct(
        eff_me, calc["structure_bonus"], calc["rig_mfg"]
    )
    materials = []
    reactions = []
    planetary_products = []
    total = None
    known_total = 0.0
    missing_prices = []
    job_cost = 0.0
    facility_tax = 0.0
    scc_surcharge = 0.0
    total_cost = None
    output_per_run = recipe["output_quantity"] if recipe else 1
    output_quantity = (output_per_run or 1) * runs
    product_price = None

    if recipe:
        material_type_ids = [m["type_id"] for m in recipe["materials"]]
        price_type_ids = material_type_ids + [type_id]
        hub_prices, jita_prices, best_prices, alt_prices = get_price_maps(
            price_type_ids, region_id, jita_region, include_alt=True
        )
        stock = _get_stock(material_type_ids)

        for m in recipe["materials"]:
            tid = m["type_id"]
            base_qty = m["quantity"] * runs
            adjusted = apply_material_reduction_for_runs(
                m["quantity"], runs, reduction_pct,
                me=eff_me, structure_bonus=calc["structure_bonus"], rig_mfg=calc["rig_mfg"],
            )
            in_stock = min(stock.get(tid, 0), adjusted)
            to_buy = adjusted - in_stock

            hub_price = hub_prices.get(tid)
            unit = hub_price["price"] if hub_price else None
            cost = unit * to_buy if unit is not None else None
            if cost is None:
                missing_prices.append(tid)
            else:
                known_total += cost

            jita_price = jita_prices.get(tid)
            jita_unit = jita_price["price"] if jita_price else None
            best = best_prices.get(tid)
            best_price = best["price"] if best else None
            best_station = best.get("station_name", "") if best else ""
            best_region = best.get("region_name", "") if best else ""

            alt = alt_prices.get(tid)
            best_other_price = alt["price"] if alt else None
            best_other_station = alt.get("station_name", "") if alt else ""
            best_other_region = alt.get("region_name", "") if alt else ""

            materials.append({
                "type_id": tid,
                "name": get_name(tid),
                "quantity": base_qty,
                "quantity_per_run": m["quantity"],
                "adjusted_quantity": adjusted,
                "reduction_pct": reduction_pct,
                "saved_quantity": base_qty - adjusted,
                "in_stock": in_stock,
                "to_buy": to_buy,
                "unit_price": unit,
                "jita_price": jita_unit,
                "best_price": best_price,
                "best_station": best_station,
                "best_region": best_region,
                "best_other_price": best_other_price,
                "best_other_station": best_other_station,
                "best_other_region": best_other_region,
                "total": cost,
                "base_price": m.get("base_price", 0.0),
            })

        # Job cost (in-game): EIV по базовым количествам материалов (без ME) * прогоны.
        # EIV использует adjusted_price из ESI (как в игре), fallback на SDE base_price.
        adjusted_prices = get_adjusted_prices([m["type_id"] for m in recipe["materials"]])
        eiv = sum(
            (adjusted_prices.get(m["type_id"], m.get("base_price", 0.0)) * m["quantity"])
            for m in recipe["materials"]
        ) * runs
        job_cost = eiv * calc["sys_mfg_idx"] / 100
        facility_tax = job_cost * calc["fac_tax"] / 100
        scc_surcharge = eiv * 0.04

        if not missing_prices:
            total = known_total
            total_cost = known_total + job_cost + facility_tax + scc_surcharge

        product = hub_prices.get(type_id) or best_prices.get(type_id)
        if product:
            product_price = product["price"]

        reactions, planetary_products = build_production_chain(
            materials, reduction_pct
        )

    price_complete = bool(recipe) and not missing_prices

    output_quantity = max(1, output_quantity or 1)
    per_unit_cost = total_cost / output_quantity if total_cost is not None else None

    # TE (Time Efficiency) задаётся в процентах: 0–20% снижения времени.
    # Дополнительно учитываем бонус структуры, риг времени, навыки и имплант (мультипликативно, как в игре).
    base_time = recipe.get("activity_time") if recipe else None
    production_time = None
    saved_time = None
    if base_time is not None:
        base_time_total = base_time * runs
        time_factor = (1 - eff_te / 100)
        time_factor *= (1 - max(0.0, calc.get("structure_time_bonus", 0.0)) / 100)
        time_factor *= (1 - min(99.0, calc["rig_te"]) / 100)
        if is_reaction:
            time_factor *= (1 - 0.04 * eff_reaction_skill)
        else:
            time_factor *= (1 - 0.04 * eff_industry_skill)
            time_factor *= (1 - 0.03 * eff_adv_industry_skill)
        time_factor *= (1 - min(99.0, calc["implant_te"]) / 100)
        production_time = base_time_total * max(0.0, time_factor)
        saved_time = base_time_total - production_time
        base_time = base_time_total

    revenue = None
    profit = None
    profit_per_unit = None
    margin_pct = None
    if product_price is not None:
        revenue = product_price * output_quantity * (1 - calc["tax_rate"] / 100)
        if total_cost is not None:
            profit = revenue - total_cost
            profit_per_unit = profit / output_quantity
            margin_pct = (profit / total_cost * 100) if total_cost > 0 else None

    preset = calc["preset"]
    payload = {
        "type_id": type_id,
        "hub": hub,
        "name": recipe["name"] if recipe else None,
        "materials": materials,
        "total": total,
        "known_total": known_total,
        "missing_prices": missing_prices,
        "price_complete": price_complete,
        "recipe_found": bool(recipe),
        "production_time": production_time,
        "output_quantity": output_quantity,
        "runs": runs,
        "material_cost": total,
        "job_cost": job_cost,
        "scc_surcharge": scc_surcharge,
        "facility_tax": facility_tax,
        "total_cost": total_cost,
        "per_unit_cost": per_unit_cost,
        "product_price": product_price,
        "revenue": revenue,
        "profit": profit,
        "profit_per_unit": profit_per_unit,
        "margin_pct": margin_pct,
        "reactions": reactions,
        "planetary_products": planetary_products,
        "material_reduction": {
            "me": eff_me,
            "structure_bonus": calc["structure_bonus"],
            "rig_mfg": calc["rig_mfg"],
            "structure_rig": calc["structure_bonus"] + calc["rig_mfg"],
            "total_pct": reduction_pct,
        },
        "time_calc": {
            "base_time": base_time,
            "te": eff_te,
            "structure_time_bonus": calc.get("structure_time_bonus", 0.0),
            "rig_te": calc["rig_te"],
            "skill_te": eff_skill_te,
            "industry_skill": eff_industry_skill,
            "adv_industry_skill": eff_adv_industry_skill,
            "reaction_skill": eff_reaction_skill,
            "implant_te": calc["implant_te"],
            "production_time": production_time,
            "saved_time": saved_time,
        },
        "settings": {
            "me": calc["me"],
            "te": calc["te"],
            "runs": runs,
            "structure": calc["structure"],
            "structure_label": calc["structure_label"],
            "structure_time_bonus": calc.get("structure_time_bonus", 0.0),
            "rig_mfg": calc["rig_mfg"],
            "rig_me_key": calc.get("rig_me_key", "none"),
            "rig_te": calc["rig_te"],
            "rig_te_key": calc.get("rig_te_key", "none"),
            "industry_skill": calc["industry_skill"],
            "adv_industry_skill": calc["adv_industry_skill"],
            "skill_te": calc["skill_te"],
            "implant_te": calc["implant_te"],
            "sys_mfg_idx": calc["sys_mfg_idx"],
            "system_id": calc.get("system_id"),
            "fac_tax": calc["fac_tax"],
            "tax_rate": calc["tax_rate"],
        },
        "preset": (
            {"id": preset.pk, "name": preset.name} if preset else None
        ),
    }

    if is_json:
        return JsonResponse(payload)

    return render(request, "calculator/calculate.html", {
        "type_id": type_id,
        "hub": hub,
        "structure": calc["structure"],
        "me": calc["me"],
        "te": calc["te"],
        "runs": runs,
        "rig_mfg": calc["rig_mfg"],
        "rig_me_key": calc.get("rig_me_key", "none"),
        "rig_te": calc["rig_te"],
        "rig_te_key": calc.get("rig_te_key", "none"),
        "industry_skill": calc["industry_skill"],
        "adv_industry_skill": calc["adv_industry_skill"],
        "reaction_skill": calc.get("reaction_skill", 0),
        "implant_te": calc["implant_te"],
        "tax": calc["tax_rate"],
        "system_id": calc.get("system_id") or "",
        "sys_mfg_idx": calc["sys_mfg_idx"],
        "recipe": recipe,
        "structures": [
            {"key": key, "label": value["label"]}
            for key, value in STRUCTURES.items()
        ],
        "rig_me_options": [{"key": k, "label": v["label"], "value": v["value"]} for k, v in RIG_ME.items()],
        "rig_te_options": [{"key": k, "label": v["label"], "value": v["value"]} for k, v in RIG_TE.items()],
    })


def ships_json(request):
    return JsonResponse(get_ship_list(), safe=False)
