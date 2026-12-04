"""Map all curated Chinese wonders and the hexes covered by protected areas."""

from collections import Counter
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ._cn_layers import Locator, is_land, read_json, validate_layer

REQUIRES = ["_world", "cn_boundaries", "cn_history", "cities.json"]
PRODUCES = ["wonders.json"]

RULE_COUNTS = {"national_park": 15, "park_unit": 5, "research_university": 20, "landmark": 15}
PARK_RULES = {"national_park", "park_unit"}
RULES = [
    {"id": "national_park", "kind": "natural", "year": 2024, "text": "首批五座国家公园与十处代表性自然遗产或风景名胜。"},
    {"id": "park_unit", "kind": "recreation", "kinds": ["recreation", "monument", "coastal"], "year": 2024,
     "text": "五处代表性人文山水名胜。保护区按清单多边形计算覆盖格。"},
    {"id": "research_university", "kind": "university", "year": 2024,
     "text": "精选二十所研究型高校，以公开年度预算列序。预算单位为人民币元。"},
    {"id": "landmark", "kind": "landmark", "kinds": ["landmark", "monument"], "curated": True,
     "text": "十五处精选文明与工程地标。"},
]


def build_wonders(loc, data):
    areas = {r["wonder_id"]: r["rings"] for r in data["protected_areas"]}
    ranks = Counter()
    out = []
    for row in data["wonders"]:
        rid, rule, metric = row["id"], row["rule"], row["metric"]
        at = loc.required_site(row)
        ranks[rule] += 1
        cells = None
        if rule in PARK_RULES:
            # A sub-grid polygon may cover no centre. Use its documented site cell in that case.
            cells = loc.area_cells(areas[rid]) or [at["cell"]]
        metrics = {"year": row["year"], "unit": row["unit"], "metric": metric, "value": row["value"],
                   "area_km2": row["value"] if metric == "protected_area_km2" else None,
                   "visits": row["value"] if metric == "annual_visits" else None,
                   "annual_budget_cny": row["value"] if metric == "annual_budget_cny" else None}
        out.append({"id": rid, "name": row["name"], "short": row["name"], "rule": rule, "rank": ranks[rule],
                    "kind": row["kind"], "metrics": metrics, "curated": rule == "landmark",
                    "source": row["source"], "cells": cells, **at})
    return out


def build():
    bounds = load_interim("cn_boundaries")
    loc = Locator(load_interim("_world"), bounds["states"], read_json(WEB_DATA, "cities.json"), bounds["counties"])
    data = load_interim("cn_history")
    write_web("wonders.json", {
        "version": 1, "sources": ["cn_history"], "rules": RULES,
        "vintage": {"parks": "2024 自然与人文名录", "boundaries": "本地保护区范围示意",
                    "universities": "2024 高校公开预算", "landmarks": "2024 文明与工程名录"},
        "national": {"park_visits": None, "park_visits_year": None, "r1_universities": None},
        "wonders": build_wonders(loc, data),
    })


def _validate(doc, world):
    rows = doc["wonders"]
    issues = []
    if Counter(r["rule"] for r in rows) != RULE_COUNTS or len({r["id"] for r in rows}) != len(rows):
        issues.append("expected 55 distinct wonders in the four published groups")
    allowed = {r["id"]: r.get("kinds", [r["kind"]]) for r in RULES}
    ranks = Counter()
    for row in rows:
        rule = row["rule"]
        ranks[rule] += 1
        cells = row["cells"]
        if (row["rank"] != ranks[rule] or row["kind"] not in allowed.get(rule, ())
                or not is_land(world, row["cell"]) or bool(cells) != (rule in PARK_RULES)
                or (cells and (sorted(set(cells)) != cells or any(not is_land(world, c) for c in cells)))):
            issues.append(f"invalid wonder placement, kind or rank for {row['id']}")
    return issues


def check(web_dir):
    return validate_layer(Path(web_dir), "wonders", _validate)
