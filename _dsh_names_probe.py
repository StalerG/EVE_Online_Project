import json
import os
import sqlite3
import urllib.error
import urllib.request

base = r"D:\PythonProject\EVE_Online_Project"
eve_dir = os.path.join(base, "eve_calc")
con = sqlite3.connect("file:" + os.path.join(eve_dir, "db.sqlite3").replace("\\", "/") + "?mode=ro", uri=True)
station_rows = con.execute("select location_id, name from calculator_station order by location_id").fetchall()
con.close()
sde = sqlite3.connect("file:" + os.path.join(eve_dir, "eve.db").replace("\\", "/") + "?mode=ro", uri=True)
npc_ids = {row[0] for row in sde.execute("select id from npc_stations")}
sde.close()
all_ids = {row[0] for row in station_rows}
npc_in_db = sorted(all_ids & npc_ids)
other = sorted(all_ids - npc_ids)
print("all", len(all_ids), "npc_in_db", len(npc_in_db), "other", len(other))
print("other_ids", other)
print("npc_max", max(npc_in_db), "other_min", min(other))
print("nonempty_in_other", [(i, n) for i, n in station_rows if i in other and n])
print("npc_with_nonempty", sum(1 for i, n in station_rows if i in npc_ids and n))

req = urllib.request.Request(
    "https://esi.evetech.net/latest/universe/names/?datasource=tranquility",
    data=json.dumps(npc_in_db).encode("utf-8"),
    headers={"Content-Type": "application/json", "User-Agent": "EVE_Online_Calc name probe"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        print("NAMES_STATUS", resp.status)
        data = json.loads(resp.read().decode("utf-8"))
        print("NAMES_COUNT", len(data), "sample", data[:5])
        by_id = {int(item["id"]): item["name"] for item in data if "id" in item}
        missing = [i for i in npc_in_db if i not in by_id]
        print("NAMES_MISSING", len(missing), missing[:20])
        print("FULL_SAMPLE", [(i, by_id.get(i)) for i in [60003760, 60008494, 60005686, 60004588, 60011866]])
        print("LONGEST", max((len(v), v) for v in by_id.values()))
        print("SHORTEST", sorted((len(v), v) for v in by_id.values())[:5])
except urllib.error.HTTPError as exc:
    print("NAMES_HTTP_ERROR", exc.code, exc.read().decode("utf-8", "replace")[:500])
