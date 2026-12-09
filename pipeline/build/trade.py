"""China's top calibrated provincial freight corridors, routed on the game grid."""

import heapq
import math
from collections import defaultdict
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ._cn_layers import read_json, validate_layer
from .infrastructure import TONNES_PER_SHORT_TON

REQUIRES = ["_world", "cn_boundaries", "cn_transport", "cities.json", "infrastructure.json"]
PRODUCES = ["trade.json"]

TOP_N = 40
MIN_KM = 250
PARTNERS = 5
MODES = {"truck": "公路", "rail": "铁路", "water": "水运", "air": "航空",
         "multiple": "多式联运", "pipeline": "管道", "other": "其他"}
STEP_COST = {"interstate": 1.0, "major": 1.4, "rail": 1.8, "land": 4.0, "water": 10.0}
RULE = "模型校准估算（非官方分省 OD 统计）：按人民币估算货值选取至少 250 公里省际主干廊道前 40 条。O-D 流量基于《中国统计年鉴 2025》分省货运总量与国家主干能源及经贸廊道校准，仅供空间格局示意。"
PATH_NOTE = "路径按路网最短路示意；省际 OD 货值与货运量为模型校准估算，非官方分省 OD 实测统计。"


def build_zones(rows, cities, states, grid):
    abbr = {s["fips"]: s["abbr"] for s in states}
    zones = {}
    for row in rows:
        zid, name, g = row["zone_id"], row["zone_name"], row["geoid"]
        zone = zones.setdefault(zid, {"id": zid, "name": name, "short": name, "kind": "province",
                                      "states": [abbr[g[:2]]], "counties": 0, "cities": [], "anchor": None})
        if zone["states"] != [abbr[g[:2]]]:
            raise ValueError(f"Zone {zid} spans provinces")
        zone["counties"] += 1
    by_state = {z["states"][0]: z for z in zones.values()}
    for city in sorted(cities, key=lambda c: (-(c.get("gdp") or 0), -(c.get("population") or 0), c["id"])):
        zone = by_state[abbr[city["id"][:2]]]
        zone["cities"].append(city["id"])
        if zone["anchor"] is None:
            c = city["cell"]
            x, y = grid.center(*grid.col_row(c))
            zone["anchor"] = {"cell": c, "x": round(x, 3), "y": round(y, 3), "city": city["id"]}
    return zones


def road_graph(infra):
    cost = {(a, b): STEP_COST["rail"] for a, b, _ in infra["rail"]}
    for a, b, rank, _ in infra["roads"]:
        cost[a, b] = min(cost.get((a, b), math.inf), STEP_COST["interstate" if rank == 0 else "major"])
    return cost


def shortest_path(grid: HexGrid, owner: list, links: dict, src: int, dst: int, *, network_only=False) -> list[int]:
    """Cheapest chain of neighbouring cells from src to dst (Dijkstra with an A* bound)."""
    def h(c):
        x0, y0 = grid.center(*grid.col_row(c))
        x1, y1 = grid.center(*grid.col_row(dst))
        return math.hypot(x1 - x0, y1 - y0) / (math.sqrt(3) * grid.radius) * STEP_COST["interstate"]

    best = {src: 0.0}
    prev = {}
    heap = [(h(src), 0.0, src)]
    while heap:
        _, d, c = heapq.heappop(heap)
        if c == dst:
            break
        if d > best.get(c, math.inf):
            continue
        for n in grid.neighbours(c):
            if owner[n] == -2:
                continue
            key = (c, n) if c < n else (n, c)
            step = links.get(key)
            if step is None:
                if network_only:
                    continue
                step = STEP_COST["land"] if owner[n] >= 0 else STEP_COST["water"]
            nd = d + step
            if nd < best.get(n, math.inf):
                best[n] = nd
                prev[n] = c
                heapq.heappush(heap, (nd + h(n), nd, n))
    if dst not in best:
        return []
    path = [dst]
    while path[-1] != src:
        path.append(prev[path[-1]])
    return path[::-1]


def build_routes(grid, owner, links, zones, freight):
    candidates, partners = [], defaultdict(list)
    seen = set()
    for row in freight:
        a, b = row["origin_zone"], row["dest_zone"]
        key = tuple(sorted((a, b)))
        if a == b or key in seen:
            raise ValueError(f"Expected one calibrated flow per interprovincial pair: {a}, {b}")
        seen.add(key)
        za, zb = zones[a]["anchor"], zones[b]["anchor"]
        dist = math.dist((za["x"], za["y"]), (zb["x"], zb["y"]))
        value, mode = row["value_cny"], row["mode"]
        if value is not None:
            partners[a].append([b, value, mode])
            partners[b].append([a, value, mode])
        if dist >= MIN_KM and value is not None:
            candidates.append((row, dist))
    for zid, zone in zones.items():
        ps = sorted(partners[zid], key=lambda p: (-p[1], p[0]))
        zone["partners"] = ps[:PARTNERS]
        zone["totals_cny"] = {"within": None, "other_zones": sum(p[1] for p in ps) if ps else None,
                              "import": None, "export": None}
    candidates.sort(key=lambda item: (-item[0]["value_cny"], item[0]["origin_zone"], item[0]["dest_zone"]))
    routes = []
    for rank, (row, dist) in enumerate(candidates[:TOP_N], 1):
        a, b = row["origin_zone"], row["dest_zone"]
        src, dst = zones[a]["anchor"]["cell"], zones[b]["anchor"]["cell"]
        path = shortest_path(grid, owner, links, src, dst, network_only=True)
        bridged = not path
        if bridged:
            path = shortest_path(grid, owner, links, src, dst)
        if not path:
            raise ValueError(f"No grid path between {a} and {b}")
        routes.append({"a": a, "b": b, "rank": rank, "value_cny": row["value_cny"], "tonnes": row["tonnes"],
                       "value_musd": None,
                       "tons_k": round(row["tonnes"] / TONNES_PER_SHORT_TON / 1000, 3) if row["tonnes"] is not None else None,
                       "tmiles_m": None, "modes": {}, "top_mode": row["mode"],
                       "top_commodity": row["commodity"], "dist_km": round(dist), "path": path, "bridged": bridged})
    return routes


def build():
    world = load_interim("_world")
    grid = HexGrid(**world["grid"])
    data = load_interim("cn_transport")
    zones = build_zones(data["zones"], read_json(WEB_DATA, "cities.json"), load_interim("cn_boundaries")["states"], grid)
    links = road_graph(read_json(WEB_DATA, "infrastructure.json"))
    routes = build_routes(grid, world["owner"], links, zones, data["freight"])
    write_web("trade.json", {
        "version": 1, "vintage": "2024 省际货运校准估算（非官方 OD 统计）", "year": 2024, "estimated": True, "sources": ["cn_transport"],
        "rule": RULE, "path_note": PATH_NOTE,
        "units": {"value_cny": "人民币元", "tonnes": "公吨", "tons_k": "千短吨", "partners": "人民币元"},
        "modes": [{"id": k, "name": name} for k, name in MODES.items()],
        "commodities": {r["top_commodity"]: r["top_commodity"] for r in routes if r["top_commodity"]},
        "national_musd": {"domestic": None, "import": None, "export": None},
        "zones": [zones[k] for k in sorted(zones)], "routes": routes,
    })


def _validate(doc, world):
    zones = {z["id"]: z for z in doc["zones"]}
    routes = doc["routes"]
    issues = []
    if len(zones) != 34 or len(doc["zones"]) != 34 or sum(z["counties"] for z in zones.values()) != 2875:
        issues.append("expected 34 zones covering 2,875 counties")
    if len(routes) != TOP_N or len({tuple(sorted((r["a"], r["b"]))) for r in routes}) != TOP_N:
        issues.append("expected 40 distinct interprovincial corridors")
    if [r["value_cny"] for r in routes] != sorted((r["value_cny"] for r in routes), reverse=True):
        issues.append("corridors are out of value order")
    grid = HexGrid(**world["grid"]) if world else None
    for i, r in enumerate(routes, 1):
        a, b, path = r["a"], r["b"], r["path"]
        if (r["rank"] != i or a == b or r["dist_km"] < MIN_KM or r["top_mode"] not in MODES or len(path) < 2
                or [path[0], path[-1]] != [zones[z]["anchor"]["cell"] for z in (a, b)]
                or (grid and (any(not 0 <= c < grid.size or world["owner"][c] == -2 for c in path)
                              or any(y not in grid.neighbours(x) for x, y in zip(path, path[1:]))))):
            issues.append(f"invalid corridor or grid path at rank {i}")
    return issues


def check(web_dir):
    return validate_layer(Path(web_dir), "trade", _validate)
