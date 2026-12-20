HUBS = {
    "jita": 10000002,
    "amarr": 10000043,
    "dodixie": 10000032,
    "hek": 10000042,
    "rens": 10000030,
}

DEFAULT_HUB = "jita"

# /universe/names/ принимает только int32. У структур игроков id больше.
ESI_INT32_MAX = 2**31 - 1

# Структуры: бонусы как в игре (Upwell manufacturing role bonuses).
# material_bonus/time_bonus — проценты снижения (role bonus структуры).
STRUCTURES = {
    "npc": {"label": "NPC станция", "material_bonus": 0.0, "time_bonus": 0.0},
    "raitaru": {"label": "Raitaru", "material_bonus": 1.0, "time_bonus": 15.0},
    "azbel": {"label": "Azbel", "material_bonus": 1.0, "time_bonus": 20.0},
    "sotiyo": {"label": "Sotiyo", "material_bonus": 1.0, "time_bonus": 30.0},
    "athanor": {"label": "Athanor (реакции)", "material_bonus": 0.0, "time_bonus": 0.0},
    "tatara": {"label": "Tatara (реакции)", "material_bonus": 0.0, "time_bonus": 25.0},
}

# Риги производства (ME/TE) по безопасности пространства.
# Значения — итоговый бонус % (T1/T2, HS/LS/Null-Wh).
RIG_ME = {
    "none": {"label": "Нет", "value": 0.0},
    "t1_hs": {"label": "T1 (HS) 2.0%", "value": 2.0},
    "t1_ls": {"label": "T1 (LS) 3.8%", "value": 3.8},
    "t1_ns": {"label": "T1 (Null/WH) 4.2%", "value": 4.2},
    "t2_hs": {"label": "T2 (HS) 2.4%", "value": 2.4},
    "t2_ls": {"label": "T2 (LS) 4.56%", "value": 4.56},
    "t2_ns": {"label": "T2 (Null/WH) 5.04%", "value": 5.04},
}

RIG_TE = {
    "none": {"label": "Нет", "value": 0.0},
    "t1_hs": {"label": "T1 (HS) 20%", "value": 20.0},
    "t1_ls": {"label": "T1 (LS) 38%", "value": 38.0},
    "t1_ns": {"label": "T1 (Null/WH) 42%", "value": 42.0},
    "t2_hs": {"label": "T2 (HS) 24%", "value": 24.0},
    "t2_ls": {"label": "T2 (LS) 45.6%", "value": 45.6},
    "t2_ns": {"label": "T2 (Null/WH) 50.4%", "value": 50.4},
}

# Совместимость со старым кодом/пресетами.
MAX_MATERIAL_BONUS = 10.0


def is_public_station_id(location_id):
    # NPC-станции имеют id в диапазоне int32; структуры игроков — нет.
    return location_id is not None and 0 < location_id <= ESI_INT32_MAX
