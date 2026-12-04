"""Chinese natural hazard records and their shared county-level statistics."""

from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from ..core.store import load_interim, write_web
from ._cn_layers import validate_layer

REQUIRES = ["_world", "cn_boundaries", "cn_hazards"]
PRODUCES = ["disasters.json"]

FEMA_TYPES = [{"id": k, "name": v, "incident_types": [v]} for k, v in (
    ("hurricane", "台风与热带气旋"), ("flood", "洪涝与滑坡泥石流"), ("fire", "森林山火"),
    ("severe_storm", "强对流与龙卷风"), ("winter", "低温雨雪冰冻"), ("other", "强震"))]
TYPE_IDS = [t["id"] for t in FEMA_TYPES]
TYPE_NAMES = {t["id"]: t["name"] for t in FEMA_TYPES}
WINDOW = ["2000-01-01", "2025-12-31"]
RECENT_DAYS = 365
COUNTY_RULE = "2000–2025 年强震（M≥5.0）、热带气旋（TS+）和公开重大洪涝、山火、强对流、冰冻事件；同县同事件计一次。"
EXPECTED_TYPES = {"hurricane": 218, "flood": 18, "fire": 4, "severe_storm": 2, "winter": 2, "other": 905}


def county_event_counts(events, affected, geoids):
    """Count each (event, county) once and return its canonical county list."""
    per = {g: {"total": 0, **dict.fromkeys(TYPE_IDS, 0), "last_date": None} for g in geoids}
    by_event = {eid: set() for eid in events}
    for effect in affected:
        eid, geoid = effect["event_id"], effect["geoid"]
        if eid not in by_event or geoid not in per:
            raise ValueError(f"Unknown hazard event or county: {eid}, {geoid}")
        by_event[eid].add(geoid)
    for eid, counties in by_event.items():
        event = events[eid]
        for g in counties:
            row = per[g]
            row["total"] += 1
            row[event["type"]] += 1
            if row["last_date"] is None or row["last_date"] < event["date"]:
                row["last_date"] = event["date"]
    return per, {eid: sorted(counties) for eid, counties in by_event.items()}


def hazard_statistics(data, geoids):
    per, by_event = county_event_counts(data["events"], data["affected"], geoids)
    published = {r["geoid"]: r["event_count"] for r in data["published"]}
    if (len(published) != len(data["published"]) or published != {g: row["total"] for g, row in per.items()}
            or any((r["from_year"], r["to_year"]) != (2000, 2025) for r in data["published"])):
        raise ValueError("Hazard event details do not reconcile with county_counts.csv")
    return per, by_event


def build():
    world = load_interim("_world")
    data = load_interim("cn_hazards")
    per, by_event = hazard_statistics(data, world["counties"])
    abbr_of = {s["fips"]: s["abbr"] for s in load_interim("cn_boundaries")["states"]}
    states = {abbr_of[f]: {"total": 0, "statewide": None, "by_type": dict.fromkeys(TYPE_IDS, 0)} for f in world["states"]}
    events = []
    for eid, event in sorted(data["events"].items(), key=lambda pair: (pair[1]["date"], pair[0]), reverse=True):
        counties = by_event[eid]
        provinces = sorted({abbr_of[g[:2]] for g in counties})
        for state in provinces:
            states[state]["total"] += 1
            states[state]["by_type"][event["type"]] += 1
        events.append({**event, "states": provinces, "counties": counties})
    cutoff = (date.fromisoformat(WINDOW[1]) - timedelta(days=RECENT_DAYS - 1)).isoformat()
    recent = [{"disaster": e["event_id"], "type": e["type"], "incident_type": TYPE_NAMES[e["type"]],
               "title": e["title"], "date": e["date"], "state": "、".join(e["states"]) or None,
               "counties": e["counties"], "statewide": None, "areas": len(e["counties"])}
              for e in events if e["date"] >= cutoff]
    cols = ["geoid", "total", *TYPE_IDS, "last_date"]
    write_web("disasters.json", {
        "version": 1, "sources": ["cn_hazards"], "vintage": {"fema": "2000–2025 中国公开灾害记录", "noaa": None},
        "fema": {"window": WINDOW, "as_of": WINDOW[1], "rule": COUNTY_RULE, "types": FEMA_TYPES,
                 "counties": {"columns": cols, "rows": [[g, *(per[g][c] for c in cols[1:])] for g in per]},
                 "states": states, "national": {"total": len(events), "by_type": dict(Counter(e["type"] for e in events))},
                 "recent_days": RECENT_DAYS, "recent": recent, "events": events},
        "noaa": {"years": [], "final": None, "unit": None, "types": [], "states": {}, "national": None,
                 "rule": "本地公开资料缺少可比的逐事件分省损失金额。"},
    })


def _validate(doc, world):
    fema = doc["fema"]
    events = fema["events"]
    events_by_id = {e["event_id"]: e for e in events}
    issues = []
    if len(events_by_id) != len(events) or Counter(e["type"] for e in events) != EXPECTED_TYPES:
        issues.append("unexpected event counts or duplicate event IDs")
    if any(not WINDOW[0] <= e["date"] <= WINDOW[1] or len(set(e["counties"])) != len(e["counties"]) for e in events):
        issues.append("event outside the window or repeated county")
    cols, rows = (fema["counties"][k] for k in ("columns", "rows"))
    geoids = [c["geoid"] for c in world["counties"]] if world else [r[0] for r in rows]
    affected = ({"event_id": e["event_id"], "geoid": g} for e in events for g in e["counties"])
    per, _ = county_event_counts(events_by_id, affected, geoids)
    expected_cols = ["geoid", "total", *TYPE_IDS, "last_date"]
    if cols != expected_cols or rows != [[g, *(per[g][c] for c in expected_cols[1:])] for g in geoids]:
        issues.append("county totals or order disagree with deduplicated events")
    if fema["national"] != {"total": len(events), "by_type": EXPECTED_TYPES}:
        issues.append("national totals disagree with events")
    by_state = defaultdict(Counter)
    for e in events:
        for state in set(e["states"]):
            by_state[state][e["type"]] += 1
    if set(by_state) - fema["states"].keys() or any(
            row["total"] != by_state[state].total()
            or row["by_type"] != {t: by_state[state][t] for t in TYPE_IDS} for state, row in fema["states"].items()):
        issues.append("provincial totals disagree with events")
    if doc["sources"] != ["cn_hazards"] or doc["noaa"]["states"] or doc["noaa"]["national"] is not None:
        issues.append("invalid source or unpublished damage data")
    return issues


def check(web_dir):
    return validate_layer(Path(web_dir), "disasters", _validate)
