import requests
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from esi.models import Token


SKILL_SCOPE = "esi-skills.read_skills.v1"
LOCATION_SCOPE = "esi-location.read_location.v1"
SHIP_SCOPE = "esi-location.read_ship_type.v1"
WALLET_SCOPE = "esi-wallet.read_character_wallet.v1"
STRUCTURE_SCOPE = "esi-universe.read_structures.v1"
BLUEPRINT_SCOPE = "esi-characters.read_blueprints.v1"

# Набор скоупов для калькулятора
CALC_SCOPES = [SKILL_SCOPE, LOCATION_SCOPE, SHIP_SCOPE, WALLET_SCOPE, STRUCTURE_SCOPE, BLUEPRINT_SCOPE]

# In-game skill type IDs
SKILL_IDS = {
    "industry": 3380,
    "adv_industry": 3388,
    "reactions": 45746,
}

ESI = "https://esi.evetech.net/latest"
DS = {"datasource": "tranquility"}


def _get_token(request, scopes=None):
    scopes = scopes or [SKILL_SCOPE]
    qs = Token.objects.all()
    if request.user.is_authenticated:
        qs = qs.filter(user=request.user)
    else:
        qs = qs.filter(user__isnull=True)
    token = (
        qs.filter(scopes__name__in=scopes)
        .distinct()
        .require_scopes(scopes)
        .require_valid()
        .order_by("-created")
        .first()
    )
    if token:
        return token, None
    any_token = (
        qs.require_valid().order_by("-created").first()
        if not request.user.is_authenticated
        else Token.objects.filter(user=request.user).require_valid().order_by("-created").first()
    )
    if any_token:
        return None, "missing_scopes"
    return None, "no_token"


def _esi_get(path, token=None, timeout=10):
    headers = {"Accept": "application/json"}
    params = dict(DS)
    if token is not None:
        access = token.valid_access_token()
        headers["Authorization"] = f"Bearer {access}"
    r = requests.get(f"{ESI}{path}", headers=headers, params=params, timeout=timeout)
    r.raise_for_status()
    if not r.text:
        return None
    return r.json()


def _esi_post(path, payload, timeout=10):
    r = requests.post(f"{ESI}{path}", json=payload, params=DS, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _resolve_names(ids):
    ids = [int(i) for i in ids if i]
    if not ids:
        return {}
    try:
        data = _esi_post("/universe/names/", ids)
        return {int(x["id"]): x.get("name") for x in data if isinstance(x, dict)}
    except Exception:
        return {}


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


@require_GET
def login_skills(request):
    """Запускает SSO-логин с правами для калькулятора (скиллы/локация/корабль/кошелёк)."""
    from esi.views import sso_redirect

    return sso_redirect(request, scopes=CALC_SCOPES, return_to="calculate")


@require_GET
def character_skills(request):
    """Возвращает данные персонажа для калькулятора."""
    token, err = _get_token(request, scopes=CALC_SCOPES)
    missing_scopes = []
    if err == "missing_scopes":
        token, err2 = _get_token(request, scopes=[SKILL_SCOPE])
        if err2 is not None:
            return JsonResponse(
                {"ok": False, "error": "no_token", "login_url": "/esi/login/?next=/calc/"},
                status=401,
            )
        missing_scopes = [s for s in CALC_SCOPES if s != SKILL_SCOPE]
    elif err is not None:
        return JsonResponse(
            {"ok": False, "error": "no_token", "login_url": "/esi/login/?next=/calc/"},
            status=401,
        )

    character_id = token.character_id
    character_name = getattr(token, "character_name", "") or ""

    skills_payload = _safe(lambda: _esi_get(f"/characters/{character_id}/skills/", token=token), {})
    skills = skills_payload.get("skills", []) if isinstance(skills_payload, dict) else []
    by_id = {s.get("skill_id"): s for s in skills if isinstance(s, dict)}
    industry = by_id.get(SKILL_IDS["industry"], {})
    adv = by_id.get(SKILL_IDS["adv_industry"], {})
    reactions = by_id.get(SKILL_IDS["reactions"], {})

    pub = _safe(lambda: _esi_get(f"/characters/{character_id}/"), {}) or {}
    corp_id = pub.get("corporation_id")
    alliance_id = pub.get("alliance_id")
    corp = _safe(lambda: _esi_get(f"/corporations/{corp_id}/"), {}) if corp_id else {}
    alliance = _safe(lambda: _esi_get(f"/alliances/{alliance_id}/"), {}) if alliance_id else {}

    ship = None
    if SHIP_SCOPE not in missing_scopes:
        ship_info = _safe(lambda: _esi_get(f"/characters/{character_id}/ship/", token=token), None)
        if isinstance(ship_info, dict):
            ship_type_id = ship_info.get("ship_type_id")
            ship_type = _safe(lambda: _esi_get(f"/universe/types/{ship_type_id}/"), {}) if ship_type_id else {}
            ship = {
                "type_id": ship_type_id,
                "type_name": (ship_type or {}).get("name") or ship_info.get("ship_type_name"),
                "name": ship_info.get("ship_name"),
            }

    location = None
    if LOCATION_SCOPE not in missing_scopes:
        loc = _safe(lambda: _esi_get(f"/characters/{character_id}/location/", token=token), None)
        if isinstance(loc, dict):
            solar_system_id = loc.get("solar_system_id")
            station_id = loc.get("station_id")
            structure_id = loc.get("structure_id")
            sys_name = None
            if solar_system_id:
                sys_info = _safe(lambda: _esi_get(f"/universe/systems/{solar_system_id}/"), {}) or {}
                sys_name = sys_info.get("name")
            place_name = None
            place_type = None
            if station_id:
                st = _safe(lambda: _esi_get(f"/universe/stations/{station_id}/"), {}) or {}
                place_name = st.get("name")
                place_type = "station"
            elif structure_id:
                st = _safe(lambda: _esi_get(f"/universe/structures/{structure_id}/", token=token), None)
                if isinstance(st, dict):
                    place_name = st.get("name")
                else:
                    names = _resolve_names([structure_id])
                    place_name = names.get(int(structure_id))
                place_type = "structure"
            location = {
                "solar_system_id": solar_system_id,
                "solar_system_name": sys_name,
                "place_name": place_name,
                "place_type": place_type,
            }

    wallet = None
    if WALLET_SCOPE not in missing_scopes:
        bal = _safe(lambda: _esi_get(f"/characters/{character_id}/wallet/", token=token), None)
        if isinstance(bal, (int, float)):
            wallet = float(bal)
        elif isinstance(bal, dict) and "balance" in bal:
            wallet = float(bal.get("balance") or 0)

    return JsonResponse(
        {
            "ok": True,
            "character_id": character_id,
            "character_name": character_name,
            "portrait_url": f"https://images.evetech.net/characters/{character_id}/portrait?size=128",
            "corporation": {
                "id": corp_id,
                "name": (corp or {}).get("name"),
                "ticker": (corp or {}).get("ticker"),
                "logo_url": f"https://images.evetech.net/corporations/{corp_id}/logo?size=64",
            } if corp_id else None,
            "alliance": {
                "id": alliance_id,
                "name": (alliance or {}).get("name"),
                "ticker": (alliance or {}).get("ticker"),
                "logo_url": f"https://images.evetech.net/alliances/{alliance_id}/logo?size=64",
            } if alliance_id else None,
            "ship": ship,
            "location": location,
            "wallet_isk": wallet,
            "industry_skill": int(industry.get("active_skill_level", 0) or 0),
            "adv_industry_skill": int(adv.get("active_skill_level", 0) or 0),
            "reaction_skill": int(reactions.get("active_skill_level", 0) or 0),
            "skills": [
                {"name": "Industry", "type_id": 3380, "icon_url": "https://images.evetech.net/types/3380/icon?size=32", "level": int(industry.get("active_skill_level", 0) or 0), "effect": "-4% / ур."},
                {"name": "Advanced Industry", "type_id": 3388, "icon_url": "https://images.evetech.net/types/3388/icon?size=32", "level": int(adv.get("active_skill_level", 0) or 0), "effect": "-3% / ур."},
                {"name": "Reactions", "type_id": 45746, "icon_url": "https://images.evetech.net/types/45746/icon?size=32", "level": int(reactions.get("active_skill_level", 0) or 0), "effect": "-4% / ур. (реакции)"},
            ],
            "missing_scopes": missing_scopes,
            "login_url": "/esi/login/?next=/calc/",
        }
    )


@require_GET
def character_blueprint(request):
    # Best ME/TE blueprint for product
    product_type_id = request.GET.get("type_id")
    try:
        product_type_id = int(product_type_id)
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "bad_type_id"}, status=400)

    token, err = _get_token(request, scopes=[BLUEPRINT_SCOPE])
    if err is not None:
        return JsonResponse({"ok": False, "error": err, "login_url": "/esi/login/?next=/calc/"}, status=401)

    blueprint_id = None
    try:
        from calculator.sde_helper import get_recipe
        recipe = get_recipe(product_type_id)
        if recipe:
            blueprint_id = recipe.get("blueprint_id")
    except Exception:
        blueprint_id = None

    if not blueprint_id:
        try:
            from calculator.sde_helper import sde
            recipes = sde.industry(product=product_type_id, activity="manufacturing")
            if recipes:
                blueprint_id = recipes[0].blueprint_id
        except Exception:
            pass

    if not blueprint_id:
        return JsonResponse({"ok": True, "found": False, "reason": "no_blueprint"})

    best = None
    page = 1
    try:
        access = token.valid_access_token()
        headers = {"Authorization": f"Bearer {access}", "Accept": "application/json"}
        while page <= 10:
            r = requests.get(
                f"{ESI}/characters/{token.character_id}/blueprints/",
                headers=headers,
                params={**DS, "page": page},
                timeout=15,
            )
            if r.status_code == 204:
                break
            r.raise_for_status()
            rows = r.json() or []
            for bp in rows:
                if int(bp.get("type_id", -1)) != int(blueprint_id):
                    continue
                cand = {
                    "item_id": bp.get("item_id"),
                    "blueprint_type_id": bp.get("type_id"),
                    "me": int(bp.get("material_efficiency", 0) or 0),
                    "te": int(bp.get("time_efficiency", 0) or 0),
                    "runs": int(bp.get("runs", -1) or -1),
                    "quantity": int(bp.get("quantity", 0) or 0),
                    "location_id": bp.get("location_id"),
                }
                if best is None:
                    best = cand
                else:
                    best_is_bpo = best["runs"] == -1
                    cand_is_bpo = cand["runs"] == -1
                    if (cand_is_bpo and not best_is_bpo) or (cand_is_bpo == best_is_bpo and (cand["me"], cand["te"]) > (best["me"], best["te"])):
                        best = cand
            xpages = r.headers.get("X-Pages")
            try:
                xpages = int(xpages) if xpages else 1
            except Exception:
                xpages = 1
            if page >= xpages:
                break
            page += 1
    except Exception as e:
        return JsonResponse({"ok": False, "error": "esi_error", "detail": str(e)}, status=502)

    if not best:
        return JsonResponse({"ok": True, "found": False, "blueprint_type_id": blueprint_id})

    return JsonResponse({
        "ok": True,
        "found": True,
        "blueprint_type_id": blueprint_id,
        "me": best["me"],
        "te": best["te"],
        "runs": best["runs"],
        "is_bpo": best["runs"] == -1,
    })
