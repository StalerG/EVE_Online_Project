import json
import os
import sqlite3
import urllib.error
import urllib.request

base = r"D:\PythonProject\EVE_Online_Project"
db = os.path.join(base, "eve_calc", "db.sqlite3")
con = sqlite3.connect("file:" + db.replace("\\", "/") + "?mode=ro", uri=True)
con.row_factory = sqlite3.Row
print("COUNT", con.execute("select count(*) from calculator_station").fetchone()[0])
print("SAMPLE_NAMES", [tuple(r) for r in con.execute("select location_id,name from calculator_station where name<>'' order by location_id limit 25")])
print("EMPTY_NAMES", con.execute("select count(*) from calculator_station where name=''").fetchone()[0])
print("NAME_PATTERNS", [tuple(r) for r in con.execute("select count(*) n from calculator_station where name like '% Station'")][:3])
print("STRUCT_LIKE", [tuple(r) for r in con.execute("select location_id,name from calculator_station where location_id>1000000000000 order by location_id")])
print("NAME_DIFF_FROM_SYSTEM", con.execute("select count(*) from calculator_station s join (select location_id, min(system_name) system_name from calculator_marketprice group by location_id) m on m.location_id=s.location_id where s.name<>'' and s.name<>m.system_name||' Station'").fetchone()[0])
print("WEIRD_NONEMPTY", [tuple(r) for r in con.execute("select location_id,name from calculator_station where name<>'' and name not like '% Station' order by location_id limit 30")])
print("MAX_MIN_IDS", tuple(con.execute("select min(location_id), max(location_id) from calculator_station").fetchone()))
con.close()

sde_path = os.path.join(base, "eve_calc", "eve.db")
sde = sqlite3.connect("file:" + sde_path.replace("\\", "/") + "?mode=ro", uri=True)
sde.row_factory = sqlite3.Row
print("SDE_NPC_STATIONS_COLS", [tuple(r) for r in sde.execute("pragma table_info(npc_stations)")])
print("SDE_NPC_STATIONS_SAMPLE", [dict(r) for r in sde.execute("select * from npc_stations limit 2")])
try:
    print("SDE_ROW", [dict(r) for r in sde.execute("select * from npc_stations where station_id=60003760")])
except Exception as exc:
    print("SDE_ROW_ERR", repr(exc))
sde.close()


def request(url, data=None, method=None):
    headers = {"User-Agent": "EVE_Online_Calc diagnostic (local project)"}
    if data is not None:
        data = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, body[:1500]
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")[:500]
    except Exception as exc:
        return None, repr(exc)


print("ESI_STATION_60003760", request("https://esi.evetech.net/latest/universe/stations/60003760/?datasource=tranquility"))
print("ESI_STATION_60008494", request("https://esi.evetech.net/latest/universe/stations/60008494/?datasource=tranquility"))
ids = [60003760, 60008494, 60005686, 60004588, 60011866, 1044752365771, 1044960858258, 34]
print("ESI_NAMES", request("https://esi.evetech.net/latest/universe/names/?datasource=tranquility", data=ids))
print("ESI_STRUCTURE", request("https://esi.evetech.net/latest/universe/structures/1044752365771/?datasource=tranquility"))
