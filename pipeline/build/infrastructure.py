"""Rasterise national roads and railways, and place Chinese transport hubs."""

import math
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ._cn_layers import Locator, is_land, read_json, validate_layer

REQUIRES = ["_world", "cn_boundaries", "cn_transport", "cities.json"]
PRODUCES = ["infrastructure.json"]

SAMPLE_KM = 4.0
SITE_RINGS = 2
ROAD_CLASSES = [{"id": "interstate", "name": "国家高速公路"}, {"id": "major", "name": "重要国道"}]
RAIL_TIERS = [{"id": "main", "name": "八纵八横高速铁路"}, {"id": "secondary", "name": "普速干线与高原铁路"}]
HUBS = {"L": "大型枢纽", "M": "中型枢纽", "S": "小型枢纽", "N": "非枢纽机场"}
TONNES_PER_SHORT_TON = 0.90718474


def _axial(grid: HexGrid, cell: int) -> tuple[int, int]:
    col, row = grid.col_row(cell)
    return col - (row - (row & 1)) // 2, row


def _from_axial(grid: HexGrid, q: int, r: int) -> int:
    col = q + (r - (r & 1)) // 2
    if 0 <= col < grid.cols and 0 <= r < grid.rows:
        return grid.index(col, r)
    return -1


def hex_distance(grid: HexGrid, a: int, b: int) -> int:
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    return (abs(q1 - q2) + abs(r1 - r2) + abs((q1 + r1) - (q2 + r2))) // 2


def hex_walk(grid: HexGrid, a: int, b: int) -> list[int]:
    """Cells on the hex line from a to b, both included (cube lerp with a tiny nudge to break ties)."""
    n = hex_distance(grid, a, b)
    if n <= 1:
        return [a, b] if a != b else [a]
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    out = []
    for i in range(n + 1):
        t = i / n
        x = q1 + (q2 - q1) * t + 1e-6
        z = r1 + (r2 - r1) * t + 1e-6
        y = -x - z
        rx, ry, rz = round(x), round(y), round(z)
        dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
        if dx > dy and dx > dz:
            rx = -ry - rz
        elif dy <= dz:
            rz = -rx - ry
        c = _from_axial(grid, rx, rz)
        if c >= 0 and (not out or out[-1] != c):
            out.append(c)
    return out


def sample_cells(grid: HexGrid, pts: list[tuple[float, float]], keep=None) -> list[list[int]]:
    """Runs of distinct consecutive cells along a projected line, sampled every SAMPLE_KM. `keep(x, y)` False
    breaks the run (the sample is dropped)."""
    runs, run = [], []

    def add(x, y):
        nonlocal run
        if keep is not None and not keep(x, y):
            if len(run) > 1:
                runs.append(run)
            run = []
            return
        c = grid.cell_at(x, y)
        if c < 0:
            return
        if not run or run[-1] != c:
            run.append(c)

    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        steps = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / SAMPLE_KM))
        for i in range(steps):
            t = i / steps
            add(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
    if pts:
        add(*pts[-1])
    if len(run) > 1:
        runs.append(run)
    return runs


def straighten(grid: HexGrid, run: list[int]) -> list[int]:
    """Drop detour cells: where the cells before and after a cell are neighbours themselves, the line only clipped
    that cell's corner. Without this, a road running along a row boundary zigzags between two rows."""
    out = []
    for c in run:
        while len(out) >= 2 and c in grid.neighbours(out[-2]):
            out.pop()
        if not out or out[-1] != c:
            out.append(c)
    return out


def links_of(grid: HexGrid, run: list[int]) -> list[tuple[int, int]]:
    out = []
    run = straighten(grid, [c for path in ([run[0]], *(hex_walk(grid, a, b)[1:] for a, b in zip(run, run[1:])))
                            for c in path])
    for a, b in zip(run, run[1:]):
        path = hex_walk(grid, a, b)
        for u, v in zip(path, path[1:]):
            if u != v:
                out.append((u, v) if u < v else (v, u))
    return out


def network_links(grid, proj, owner, features, *, names=False, fips_by_owner=None):
    pairs = {}
    for feature in features:
        rank = feature["class"]
        if rank not in (0, 1):
            raise ValueError(f"Unknown road or rail class {rank}")
        name = feature["name"]
        # Prefer a named route for ties after retaining the highest class.
        priority = (rank, not bool(name), name or "")
        for line in feature["lines"]:
            for run in sample_cells(grid, [proj(lon, lat) for lon, lat in line]):
                for a, b in links_of(grid, run):
                    if -2 in (owner[a], owner[b]) or max(owner[a], owner[b]) < 0:
                        continue
                    # Do not draw a solid highway across the Qiongzhou Strait (Xuwen–Haikou is a Ro-Ro ferry).
                    if fips_by_owner and owner[a] >= 0 and owner[b] >= 0 and {fips_by_owner[owner[a]], fips_by_owner[owner[b]]} == {"44", "46"}:
                        continue
                    if (a, b) not in pairs or priority < pairs[(a, b)][0]:
                        pairs[a, b] = (priority, name)
    return [[a, b, priority[0], *([name] if names else [])]
            for (a, b), (priority, name) in sorted(pairs.items())]


def build_ports(loc, ports):
    ranked = sorted(ports, key=lambda p: (p["cargo_tonnes"] is None, -(p["cargo_tonnes"] or 0), p["id"]))
    return [{"id": p["id"], "name": p["name"], "type": None, "rank": rank,
             "cargo_tonnes": p["cargo_tonnes"],
             "tons": round(p["cargo_tonnes"] / TONNES_PER_SHORT_TON) if p["cargo_tonnes"] is not None else None,
             "domestic": None, "foreign": None, "imports": None, "exports": None,
             "year": p["year"], **loc.required_site(p, SITE_RINGS)} for rank, p in enumerate(ranked, 1)]


def build_airports(loc, airports, cities):
    ranked = sorted(airports, key=lambda a: (-(a["passengers"] or 0), -(a["cargo_tonnes"] or 0), a["id"]))
    out = []
    for a in ranked:
        at = loc.required_site(a, SITE_RINGS)
        # The local totals cover arrivals and departures. Historical US-only metrics stay null.
        out.append({"id": a["id"], "name": a["name"], "city": cities.get(at["cbsa"]), "hub": a["hub"],
                    "passengers": a["passengers"], "cargo_tonnes": a["cargo_tonnes"], "year": a["year"],
                    "enplanements": None, "enplanements_prev": None, "cargo_lbs": None, **at})
    return out


def build():
    w = load_interim("_world")
    cn = load_interim("cn_transport")
    bounds = load_interim("cn_boundaries")
    cities = read_json(WEB_DATA, "cities.json")
    loc = Locator(w, bounds["states"], cities, bounds["counties"])
    roads = network_links(loc.grid, loc.proj, loc.owner, cn["roads"], names=True, fips_by_owner=w["states"])
    rail = network_links(loc.grid, loc.proj, loc.owner, cn["rail"], fips_by_owner=w["states"])
    write_web("infrastructure.json", {
        "version": 1, "sources": ["cn_transport"],
        "vintage": {"roads": "Natural Earth v5.1.2 与国内干线补充", "rail": "Natural Earth v5.1.2 与国内干线补充",
                    "ports": "2024 港口货物吞吐量", "airports": "2024 民航机场生产统计"},
        "rules": {"roads": "国家高速公路和重要国道；同格对保留最高等级。",
                  "rail": "八纵八横高铁和普速主干线；同格对保留最高等级。",
                  "ports": "按年货物吞吐量（公吨）排序。",
                  "airports": "按客运、货邮吞吐量排序；旅客为进出港合计，货邮单位为公吨。"},
        "road_classes": ROAD_CLASSES, "rail_tiers": RAIL_TIERS, "hubs": HUBS,
        "roads": roads, "rail": rail, "ports": build_ports(loc, cn["ports"]),
        "airports": build_airports(loc, cn["airports"], {c["id"]: c["name"] for c in cities}),
    })


def _validate(doc, world):
    issues = []
    if doc["version"] != 1 or doc["sources"] != ["cn_transport"]:
        issues.append("invalid version or source")
    grid = HexGrid(**world["grid"]) if world else None
    for name, length in (("roads", 4), ("rail", 3)):
        rows = doc[name]
        if not rows or {row[2] for row in rows} != {0, 1}:
            issues.append(f"{name} must contain both link classes")
        pairs = set()
        for row in rows:
            a, b, rank, *_ = row
            if (len(row) != length or not 0 <= a < b or (a, b) in pairs or rank not in (0, 1)
                    or (grid and (b >= grid.size or b not in grid.neighbours(a)
                                  or -2 in (world["owner"][a], world["owner"][b])
                                  or not (is_land(world, a) or is_land(world, b))))):
                issues.append(f"invalid or duplicate {name} link {row}")
                break
            pairs.add((a, b))
    for name, expected in (("ports", 40), ("airports", 108)):
        sites = doc[name]
        if len(sites) != expected or len({s["id"] for s in sites}) != expected:
            issues.append(f"expected {expected} unique {name}")
        if any(not is_land(world, s["cell"]) for s in sites):
            issues.append(f"{name} must be on domestic land cells")
    if [p["rank"] for p in doc["ports"]] != list(range(1, 41)):
        issues.append("non-consecutive port ranks")
    if any(a["hub"] not in HUBS and a["hub"] is not None for a in doc["airports"]):
        issues.append("unknown airport hub class")
    return issues


def check(web_dir):
    return validate_layer(Path(web_dir), "infrastructure", _validate)
