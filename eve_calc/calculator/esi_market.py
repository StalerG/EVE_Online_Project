import time

import requests

ESI = "https://esi.evetech.net/latest"
DS = {"datasource": "tranquility"}
TIMEOUT = 10

# Простые in-memory кеши (достаточно для локального/однопроцессного сервиса)
_ADJUSTED_CACHE = {"ts": 0.0, "data": {}}
_SYSTEMS_CACHE = {"ts": 0.0, "data": {}}
_ADJUSTED_TTL = 60 * 30  # 30 минут
_SYSTEMS_TTL = 60 * 10   # 10 минут


def _get_json(path, params=None):
    p = dict(DS)
    if params:
        p.update(params)
    r = requests.get(f"{ESI}{path}", params=p, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def get_adjusted_prices(type_ids):
    """Возвращает {type_id: adjusted_price} из ESI /markets/prices/ (кеш)."""
    now = time.time()
    if not _ADJUSTED_CACHE["data"] or (now - _ADJUSTED_CACHE["ts"]) > _ADJUSTED_TTL:
        try:
            rows = _get_json("/markets/prices/")
            data = {}
            for row in rows or []:
                tid = row.get("type_id")
                if tid is None:
                    continue
                # adjusted_price может отсутствовать
                ap = row.get("adjusted_price")
                if ap is None:
                    ap = row.get("average_price")
                if ap is not None:
                    data[int(tid)] = float(ap)
            _ADJUSTED_CACHE["data"] = data
            _ADJUSTED_CACHE["ts"] = now
        except Exception:
            # при ошибке используем старый кеш, если есть
            if not _ADJUSTED_CACHE["data"]:
                _ADJUSTED_CACHE["data"] = {}

    wanted = {int(t) for t in (type_ids or [])}
    if not wanted:
        return {}
    src = _ADJUSTED_CACHE["data"]
    return {tid: src[tid] for tid in wanted if tid in src}


def get_system_cost_index(solar_system_id, activity="manufacturing"):
    """Возвращает cost index (доля, напр. 0.025) для системы/активности."""
    if not solar_system_id:
        return None
    now = time.time()
    if not _SYSTEMS_CACHE["data"] or (now - _SYSTEMS_CACHE["ts"]) > _SYSTEMS_TTL:
        try:
            rows = _get_json("/industry/systems/")
            data = {}
            for row in rows or []:
                sid = row.get("solar_system_id")
                if sid is None:
                    continue
                indices = {}
                for item in row.get("cost_indices", []) or []:
                    act = item.get("activity")
                    val = item.get("cost_index")
                    if act and val is not None:
                        indices[act] = float(val)
                data[int(sid)] = indices
            _SYSTEMS_CACHE["data"] = data
            _SYSTEMS_CACHE["ts"] = now
        except Exception:
            if not _SYSTEMS_CACHE["data"]:
                _SYSTEMS_CACHE["data"] = {}

    info = _SYSTEMS_CACHE["data"].get(int(solar_system_id)) or {}
    val = info.get(activity)
    return float(val) if val is not None else None


def get_system_id_by_name(name):
    """Резолвит имя системы в solar_system_id через ESI search."""
    if not name:
        return None
    try:
        rows = _get_json("/search/", params={"categories": "solar_system", "search": name, "strict": "true"})
        ids = (rows or {}).get("solar_system") or []
        return int(ids[0]) if ids else None
    except Exception:
        return None
