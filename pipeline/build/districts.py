"""GB/T 4754 employment specialization and documented city landmarks."""
import json
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ._cn_layers import read_json
from .yields import GB, section_sum

REQUIRES = ["cn_economy", "cn_culture", "cities.json", "counties.json", "military.json"]
PRODUCES = ["districts.json"]
MIN_LQ, MIN_JOBS, MIN_SHARE = 1.25, 1000, 0.01
MAX_PER_CITY = 5
RULE_TEXT = ("就业区位商为当地行业占比除以全国相同已披露门类的占比。区位商至少 1.25，且就业至少千人或占比至少 1%。"
             "先列有公开依据的区块，再按超出全国基准的就业人数排序，通常最多五项。"
             "新增历史遗迹依据时，若五项均为已收录依据或支撑城市徽章，则额外显示雄关古迹。"
             "城市徽章中首都优先，其余城市优先取主导行业专业区（极高区位商优先），无达标行业专业区时回退至地标或行政中心依据。港澳台就业用 2024 年，与内地七普基准年份不同。")
CATALOG = [
    {"id": key, "name": name, "icon": "d-" + key.replace("_", "-"), "color": color,
     "naics": list(codes), "own": [], "sub": {}, "badge": {"id": badge, "label": label, "labels": {}},
     "description": desc, "caveat": None}
    for key, name, color, codes, badge, label, desc in (
        ("campus", "学院区", "#4a7bd0", "IMP", "scientific", "科教名城", "信息、科研和教育就业或研究型高校依据。"),
        ("commercial_hub", "商业中心", "#d0a23a", "J", "commercial", "金融中心", "金融业就业区位商。"),
        ("industrial_zone", "工业区", "#c2643a", "BC", "industrial", "工业重镇", "采矿与制造业就业区位商。"),
        ("harbor", "港口", "#2f8fb0", "", "maritime", "港口名城", "交通运输部公布的港口吞吐量。"),
        ("theater_square", "剧院广场", "#a15bc4", "R", "cultural", "文体名城", "文化、体育和娱乐业就业区位商。"),
        ("entertainment_complex", "休闲娱乐区", "#d0508a", "H", "entertainment", "休闲服务名城", "住宿餐饮就业区位商。"),
        ("aerodrome", "航空港", "#6a8fb8", "", "aviation", "航空枢纽", "民航局公布的客货运枢纽依据。"),
        ("government_plaza", "行政广场", "#8a9a5b", "", "governmental", "行政中心", "行政中心名录。"),
        ("encampment", "雄关古迹", "#8a4a3a", "", "militaristic", "雄关重镇", "公开文保名录中的历代关隘与古都。"),
        ("aqueduct", "水利与公用设施", "#3aa0a0", "DN", "utility", "水利能源重镇", "水利环境与能源供应行业就业区位商。"),
    )
]
IDS = [d["id"] for d in CATALOG]
BY_ID = {d["id"]: d for d in CATALOG}


def evaluate(workers, national, evidence):
    """Use the same disclosed basket in both denominators, never invent missing jobs."""
    observed = {k: v for k, v in workers.items() if v is not None}
    total = sum(observed.values())
    reference = section_sum(national, observed)
    districts, top = [], []
    for d in CATALOG:
        codes = d["naics"]
        emp = section_sum(observed, codes) if codes else None
        base = section_sum(national, codes) if codes else None
        share = emp / total if emp is not None and total else None
        q = share * reference / base if share is not None and base and reference else None
        fact = evidence.get(d["id"])
        if not fact and not (q is not None and q >= MIN_LQ and (emp >= MIN_JOBS or share >= MIN_SHARE)):
            continue
        districts.append({"id": d["id"], "lq": round(q, 4) if q is not None else None,
                          "emp": emp, "share": round(share, 5) if share is not None else None, "avg_pay": None,
                          "via": "evidence" if fact else "broad", "evidence": fact,
                          "strength": round(max(0, emp - emp / q)) if q else None,
                          "sub": None, "sub_lq": None, "sub_emp": None, "sub_lower_bound": False,
                          "suppressed": 0, "lower_bound": False})
    districts.sort(key=lambda d: (d["via"] != "evidence", -(d["strength"] or 0)))
    for code, emp in observed.items():
        if emp >= MIN_JOBS and national.get(code) and total:
            top.append({"naics": code, "emp": emp, "lq": round(emp / total * reference / national[code], 4),
                        "avg_pay": None, "oty_pct": None, "suppressed": 0, "lower_bound": False})
    top.sort(key=lambda r: -r["lq"])
    return districts[:MAX_PER_CITY], top[:8], total or None


def badge_for(districts, city):
    if not districts:
        return None
    seat = next((d for d in districts if d["id"] == "government_plaza"), None)
    if city["capital"] and seat:
        best = seat
    else:
        lq_hits = [d for d in districts if d["lq"] is not None and d["lq"] >= MIN_LQ and (d["strength"] or 0) > 0]
        extreme = [d for d in lq_hits if d["lq"] >= 3.0 and (d["share"] or 0) >= 0.03]
        pool = extreme or lq_hits
        best = max(pool, key=lambda d: d["strength"] or 0) if pool else (seat or districts[0])
    badge = BY_ID[best["id"]]["badge"]
    fact = best["evidence"]
    label = "首都" if (city["capital"] and best["id"] == "government_plaza") else badge["label"]
    if best["id"] == "government_plaza" and not city["capital"]:
        label = {"municipality": "直辖市", "province_seat": "省会/首府", "sar": "特别行政区"}.get(city["seat_type"], label)
        if city["id"] == "710000":
            label = "省级行政中心"
    use_fact = bool(fact and (best["lq"] is None or best["lq"] < MIN_LQ or best["id"] == "government_plaza"))
    return {"id": badge["id"], "label": label, "district": best["id"],
            "basis": "evidence" if use_fact else "broad",
            "text": fact["evidence"] if use_fact else f"行业就业占比为全国同口径的 {best['lq']:.2f} 倍。"}


def build():
    employment = load_interim("cn_economy")["employment"]
    facts = load_interim("cn_culture")["evidence"]
    national = employment["000000"]
    city_rows, county_rows = {}, {}
    county_doc = read_json(WEB_DATA, "counties.json")
    history = read_json(WEB_DATA, "military.json")
    site_names = {r["id"]: r["name"] for r in history["installations"]}
    for row in county_doc["rows"]:
        geoid = row[county_doc["columns"].index("geoid")]
        if geoid in employment:
            dl, _, total = evaluate(employment[geoid], national, {})
            county_rows[geoid] = {"emp": total, "districts": [[d["id"], d["lq"], d["emp"]] for d in dl]}
    for city in read_json(WEB_DATA, "cities.json"):
        cid = city["id"]
        workers = employment.get(cid, {})
        evidence = facts.get(cid, {})
        dl, top, total = evaluate(workers, national, evidence)
        badge = badge_for(dl, city)
        historic = history["cities"].get(cid)
        if historic:
            district = next((d for d in dl if d["id"] == "encampment"), None)
            if district is None:
                names = "、".join(site_names[sid] for sid in historic["installations"])
                fact = {"city_id": cid, "district_id": "encampment", "evidence": f"公开历史遗迹名录收录：{names}。",
                        "source": "cn_history", "value": None, "unit": "public_historic_site", "year": 2024}
                district = evaluate(workers, national, {"encampment": fact})[0][0]
                if len(dl) == MAX_PER_CITY:
                    # Keep existing documented evidence and the award behind the city badge.
                    drop = next((i for i in reversed(range(len(dl)))
                                 if dl[i]["via"] == "broad" and dl[i]["id"] != badge["district"]), None)
                    if drop is not None:
                        del dl[drop]
                dl.insert(sum(d["via"] == "evidence" for d in dl), district)
            district["tier"] = historic["tier"]
            if badge is None:
                badge = badge_for(dl, city)
        city_rows[cid] = {"emp": total, "counties": [sum(g in county_rows for g in city["counties"]), len(city["counties"])],
                          "avg_pay": None, "top": top, "districts": dl, "badge": badge}
    write_web("districts.json", {"version": 1, "year": 2024, "vintage": "七普就业与 2022–2024 区块依据",
                                 "sources": ["cn_economy", "cn_culture", "cn_history"], "catalog": CATALOG,
                                 "rule": {"text": RULE_TEXT, "min_lq": MIN_LQ, "min_jobs": MIN_JOBS,
                                          "min_share": MIN_SHARE, "max_per_city": MAX_PER_CITY,
                                          "county_note": "县级按已披露行业就业数计算；市级地标证据仅用于城市。"},
                                 "industries": {k: {"title": title, "us_emp": national.get(k)} for k, (_, title) in GB.items()},
                                 "national": {"emp": section_sum(national, GB), "avg_pay": None},
                                 "cities": city_rows, "counties": county_rows})


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    p = web_dir / "districts.json"
    if not p.exists():
        return [("NOTE", "districts.json: missing (optional, skipped)")]
    out: list[tuple[str, str]] = []
    bad = lambda m: out.append(("FAIL", f"districts.json: {m}"))  # noqa: E731
    try:
        doc = json.loads(p.read_text())
    except ValueError as exc:
        return [("FAIL", f"districts.json: invalid JSON ({exc})")]
    if not isinstance(doc, dict):
        return [("FAIL", "districts.json: top level is not an object")]
    for k in ("version", "vintage", "year", "sources", "rule", "catalog", "industries", "national", "cities", "counties"):
        if k not in doc:
            bad(f"missing key {k!r}")
    if out:
        return out
    sp = web_dir / "sources.json"
    if sp.exists() and isinstance(doc["sources"], list):
        try:
            known = {x.get("id") for x in json.loads(sp.read_text()) if isinstance(x, dict)}
        except (ValueError, AttributeError):
            known = None
        if known is not None and set(doc["sources"]) - known:
            out.append(("WARN", f"districts.json: sources missing from sources.json: {sorted(set(doc['sources']) - known)}"))
    if doc["version"] != 1:
        bad(f"version {doc['version']!r} != 1")
    if not isinstance(doc["sources"], list) or not doc["sources"]:
        bad("sources must be a non-empty list")
    if not isinstance(doc["rule"], dict) or not isinstance(doc["rule"].get("text"), str):
        bad("rule.text missing")
    cat = doc["catalog"]
    ids = [d.get("id") for d in cat] if isinstance(cat, list) else []
    if ids != IDS:
        bad(f"catalog ids {ids} != {IDS}")
    for d in cat if isinstance(cat, list) else []:
        for k in ("name", "icon", "color", "naics", "own", "sub", "badge", "description"):
            if k not in d:
                bad(f"catalog {d.get('id')}: missing {k!r}")
    industries = doc["industries"] if isinstance(doc["industries"], dict) else {}
    cities_path = web_dir / "cities.json"
    city_ids = None
    if cities_path.exists():
        try:
            city_ids = {c.get("id") for c in json.loads(cities_path.read_text()) if isinstance(c, dict)}
        except (ValueError, TypeError, AttributeError):
            city_ids = None
    cities = doc["cities"] if isinstance(doc["cities"], dict) else {}
    if city_ids is not None:
        missing = city_ids - set(cities)
        extra = set(cities) - city_ids
        if missing:
            bad(f"{len(missing)} cities.json ids missing, e.g. {sorted(missing)[:3]}")
        if extra:
            bad(f"{len(extra)} ids not in cities.json, e.g. {sorted(extra)[:3]}")
    n_null = n_badge = n_lower = 0
    counts = {i: 0 for i in IDS}
    for cid, row in cities.items():
        if row is None:
            n_null += 1
            continue
        if not isinstance(row.get("emp"), (int, float)) or row["emp"] <= 0:
            bad(f"city {cid}: emp must be a positive number")
        dl = row.get("districts")
        b = row.get("badge")
        limit = MAX_PER_CITY
        if isinstance(dl, list) and any(d["id"] == "encampment" and (d.get("evidence") or {}).get("source") == "cn_history"
                                        for d in dl) and all(d["via"] == "evidence" or d["id"] == (b or {}).get("district")
                                                             for d in dl):
            limit += 1
        if not isinstance(dl, list) or len(dl) > limit:
            bad(f"city {cid}: districts must be a list of at most {limit}")
            continue
        for d in dl:
            if d.get("id") not in counts:
                bad(f"city {cid}: unknown district {d.get('id')!r}")
                continue
            counts[d["id"]] += 1
            if d.get("via") == "evidence":
                fact = d.get("evidence") or {}
                if not fact.get("source") or not fact.get("evidence") or fact.get("city_id") != cid or fact.get("district_id") != d["id"]:
                    bad(f"city {cid}: missing or mismatched district evidence")
            elif d.get("emp") is None or d["emp"] <= 0:
                bad(f"city {cid}: district {d['id']} without jobs")
            if d.get("lower_bound") != (d.get("suppressed", 0) > 0):
                bad(f"city {cid}: district {d['id']} lower_bound disagrees with suppressed")
            if d.get("lower_bound"):
                n_lower += 1
        for t in row.get("top") or []:
            if t.get("naics") not in industries:
                bad(f"city {cid}: top industry {t.get('naics')!r} not in industries")
        if b is not None:
            n_badge += 1
            if b.get("basis") == "ipeds":
                if b.get("withheld") is not True or b.get("district") != "campus":
                    bad(f"city {cid}: an IPEDS badge must be a withheld Campus")
            elif not dl or b.get("district") not in {d.get("id") for d in dl}:
                bad(f"city {cid}: badge does not name one of its districts")
        elif dl:
            bad(f"city {cid}: districts but no badge")
    if any(lv == "FAIL" for lv, _ in out):
        return out
    out.append(("PASS", f"districts.json: {len(cities)} cities ({n_null} without employment data), {n_badge} with a city "
                        f"type, {len(doc['counties'])} counties"))
    out.append(("NOTE", "districts.json: cities per district: " + ", ".join(f"{k} {v}" for k, v in counts.items())))
    out.append(("NOTE", f"districts.json: {n_lower} city districts are lower bounds (suppressed counties left out)"))
    return out
