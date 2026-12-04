"""Public historical passes, fortifications and ancient cities in the fort layer."""

from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import ring_contains
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ._cn_layers import Locator, is_land, read_json, validate_layer

REQUIRES = ["_world", "cn_boundaries", "cn_history", "cities.json"]
PRODUCES = ["military.json"]

COMPONENTS = [{"id": k, "name": name, "codes": [k]} for k, name in (
    ("army", "长城雄关"), ("marines", "内陆险关要塞"), ("navy", "海防炮台与水师古迹"),
    ("air_force", "丝路边疆古城与烽燧"), ("army_guard", "历代古战场"), ("other", "历代古都与兵家名城"))]
COMPONENT_COUNTS = {"army": 32, "marines": 30, "navy": 26, "air_force": 28, "army_guard": 30, "other": 30}
TIERS = ("major", "base", "site")
PUBLIC_SOURCES = {"ncha_historic_records", "ncha_national_heritage", "tw_national_monument",
                  "unesco_great_wall", "unesco_silk_road", "unesco_whc"}
CITY_RULE = "以本地历史遗迹名录所列城市聚合。至少一处重点遗迹的城市评为雄关，其他评为古迹城市。"
CAVEATS = "仅收录公开文遗与历史记录。防线走廊按本地历史地理范围示意，等级沿用遗迹名录。"


def historic_sites(loc, rows, city_ids):
    installations = []
    for row in rows:
        at = loc.required_site(row, city_id=row["city_id"])
        if row["source"] not in PUBLIC_SOURCES or not row["period"]:
            raise ValueError(f"Missing public historical provenance for {row['id']}")
        if row["city_id"] is not None and row["city_id"] not in city_ids:
            raise ValueError(f"Unknown historic site city {row['city_id']} for {row['id']}")
        installations.append({
            "id": row["id"], "name": row["name"], "component": row["component"], "tier": row["tier"],
            "period": row["period"], "source": row["source"], "joint": False, "status": None, "curated": True,
            "area_km2": None, "cells": None, "state_filed": None, **at, "cbsa": row["city_id"],
        })
    return sorted(installations, key=lambda row: (TIERS.index(row["tier"]), row["id"]))


def projected_area(rings):
    total = 0.0
    for ring in rings:
        area = abs(sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2
        x, y = ring[0]
        depth = sum(ring_contains(other, x, y) for other in rings if other is not ring)
        total += area if depth % 2 == 0 else -area
    return round(total, 1)


def historic_ranges(loc, rows):
    out = []
    for row in rows:
        cells = loc.area_cells(row["rings"])
        if not cells or row["source"] not in PUBLIC_SOURCES:
            raise ValueError(f"Missing mapped historical range or provenance for {row['id']}")
        counts = Counter(loc.owner[i] for i in cells)
        state = loc.abbrs[counts.most_common(1)[0][0]]
        out.append({"id": row["id"], "name": row["name"], "period": row["period"], "source": row["source"],
                    "cells": cells, "component": None, "installation": None, "state": state, "hex_state": state,
                    "area_km2": projected_area([[loc.proj(*p) for p in ring] for ring in row["rings"]])})
    return out


def city_sites(installations):
    by_city = defaultdict(list)
    for row in installations:
        if row["cbsa"] is not None:
            by_city[row["cbsa"]].append(row)
    return {
        cid: {"tier": "fortress" if any(r["tier"] == "major" for r in rows) else "garrison",
              "armed_forces": None, "share": None, "naval": any(r["component"] == "navy" for r in rows),
              "installations": [r["id"] for r in rows], "installation_count": len(rows)}
        for cid, rows in sorted(by_city.items())
    }


def historic_totals(states, rows, installations):
    by_fips = {r["fips"]: r for r in rows}
    counts = Counter(row["state"] for row in installations)
    per = {}
    for state in states:
        abbr = state["abbr"]
        record = by_fips[state["fips"]]
        per[abbr] = {k: record[k] for k in ("historic_cities", "protected_sites", "year", "source")}
        per[abbr].update(site_count=counts[abbr], personnel=None, spending=None)
    national = {k: sum(r[k] for r in per.values() if r[k] is not None) for k in ("historic_cities", "protected_sites")}
    national.update(site_count=len(installations), personnel=None, spending=None, veterans=None,
                    armed_forces_resident=None, scope="名城及国保按国务院内地名录汇总，图层古迹按入图点位统计。")
    return per, national


def build():
    bounds = load_interim("cn_boundaries")
    states = bounds["states"]
    cities = read_json(WEB_DATA, "cities.json")
    loc = Locator(load_interim("_world"), states, cities, bounds["counties"])
    data = load_interim("cn_history")
    installations = historic_sites(loc, data["sites"], {c["id"] for c in cities})
    per_state, national = historic_totals(states, data["province_totals"], installations)
    write_web("military.json", {
        "version": 1, "title": "历代雄关与边防古迹", "sources": ["cn_history"],
        "vintage": {"installations": "2024 公开历史遗迹名录", "ranges": "2024 历史地理走廊",
                    "province_totals": "2024 名城与国保名录"},
        "rule": CITY_RULE, "rules": {"tier": "沿用清单所列历史遗迹展示等级。", "encampment": CITY_RULE,
                                    "ranges": "按历史防线范围落格。", "installations": CAVEATS, "names": "采用清单名称。"},
        "caveats": CAVEATS, "flagships": [], "components": COMPONENTS,
        "installations": installations, "ranges": historic_ranges(loc, data["ranges"]),
        "states": per_state, "national": national, "cities": city_sites(installations),
    })


def _validate(doc, world):
    sites, ranges = doc["installations"], doc["ranges"]
    issues = []
    if doc["title"] != "历代雄关与边防古迹" or doc["sources"] != ["cn_history"]:
        issues.append("unexpected historical layer title or data source")
    if len({r["id"] for r in sites}) != 176 or Counter(r["component"] for r in sites) != COMPONENT_COUNTS:
        issues.append("expected 176 unique historic sites in the six published categories")
    if any(not r["period"] or r["source"] not in PUBLIC_SOURCES or r["tier"] not in TIERS
           or r["status"] is not None or not is_land(world, r["cell"]) for r in sites):
        issues.append("invalid historical site period, provenance, tier or position")
    if len(ranges) != 12 or len({r["id"] for r in ranges}) != 12 or any(
            not r["period"] or r["source"] not in PUBLIC_SOURCES or not r["cells"] or r["area_km2"] <= 0
            or r["cells"] != sorted(set(r["cells"])) or any(not is_land(world, i) for i in r["cells"]) for r in ranges):
        issues.append("invalid historical range coverage or provenance")
    if doc["cities"] != city_sites(sites):
        issues.append("city tiers and counts do not match the historic sites")
    totals = doc["national"]
    if len(doc["states"]) != 34 or totals["site_count"] != len(sites) or any(
            totals[k] != expected for k, expected in (("historic_cities", 147), ("protected_sites", 5811))):
        issues.append("expected provincial historical city and heritage aggregates")
    if any(r["personnel"] is not None or r["spending"] is not None for r in [totals, *doc["states"].values()]):
        issues.append("unsupported personnel or spending values")
    return issues


def check(web_dir):
    return validate_layer(Path(web_dir), "military", _validate)
