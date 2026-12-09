"""Chinese administrative seats, metropolitan footprints, rankings and national statistics."""

from __future__ import annotations

import math
import re

from ..core.hexgrid import HexGrid
from ..core.geo import MapProjection
from ..core.store import load_interim, write_web
from .yields import CN_INDUSTRIES, CN_YIELDS, area_profile

REQUIRES = ["_world", "cn_boundaries", "cn_economy", "cn_culture"]
PRODUCES = ["cities.json", "nation.json"]

NON_CONUS = {"AK", "HI", "PR"}
CAPITAL_CBSA = "47900"  # Washington-Arlington-Alexandria, DC-VA-MD-WV
DISPLAY_NAME = {"Boise City": "Boise"}  # official CBSA names that read oddly on a map
HYPHENATED = {"Winston-Salem", "Wilkes-Barre", "Sedro-Woolley", "Lee's Summit", "Coeur d'Alene"}
PLACE_SUFFIX = re.compile(
    r" (city|town|village|borough|municipality|CDP|city and borough|urban county|"
    r"metropolitan government|consolidated government|unified government)\b.*$"
)


def parse_cbsa_name(full: str) -> tuple[str, list[str]]:
    """'Dallas-Fort Worth-Arlington, TX Metro Area' → ('Dallas', ['TX'])."""
    base = re.sub(r" (Metro|Micro) Area$", "", full)
    cities, _, states = base.rpartition(", ")
    first = cities
    for h in HYPHENATED:
        if cities.startswith(h):
            first = h
            break
    else:
        first = re.split(r"--|-|/", cities)[0]
    return first.strip(), states.split("-")


def name_matches(pname: str, name: str) -> bool:
    return pname == name or pname.startswith((name + " ", name + "-", name + "/"))


def principal_place(places_by_state: dict, name: str, state: str):
    """Fallback: the Gazetteer place best matching `name` in `state` (exact name first, then largest)."""
    best = None
    for p in places_by_state.get(state, ()):
        pname = p["name"]
        if not name_matches(pname, name):
            continue
        rest = PLACE_SUFFIX.sub("", pname)
        exact = rest == name or rest.startswith(name + "-")
        score = (exact, p["aland_km2"])
        if best is None or score > best[0]:
            best = (score, p)
    return best[1] if best else None


def delineated_place(principals: list[dict], places_by_geoid: dict, name: str, states: list[str]):
    """The OMB principal city that the CBSA title names first, as a Gazetteer place."""
    for p in principals:
        place = places_by_geoid.get(p["place_geoid"])
        if place and name_matches(PLACE_SUFFIX.sub("", p["name"]), name) and place["usps"] in states:
            return place
    return None


def ring_search(grid: HexGrid, start: int, max_rings: int):
    """Yield (ring, cell) for every cell within `max_rings` steps of `start`, nearest rings first."""
    seen = {start}
    frontier = [start]
    yield 0, start
    for ring in range(1, max_rings + 1):
        nxt = []
        for c in frontier:
            for n in grid.neighbours(c):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
                    yield ring, n
        frontier = nxt


def nearest_land(grid: HexGrid, owner: list[int], cell: int, x: float, y: float, state: int, max_rings=8):
    """Nearest US land cell to (x, y), preferring `state`: the first ring with land, plus one more."""
    found_ring = None
    best = None
    for ring, c in ring_search(grid, cell, max_rings):
        if found_ring is not None and ring > found_ring + 1:
            break
        if owner[c] < 0:
            continue
        found_ring = ring if found_ring is None else found_ring
        cx, cy = grid.center(*grid.col_row(c))
        score = (owner[c] != state, math.hypot(cx - x, cy - y))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else -1


def free_cell(grid: HexGrid, owner, taken: set, cell: int, x: float, y: float, state: int, max_rings=2):
    """Nearest untaken land cell within `max_rings`, preferring `state`; None if there is none."""
    best = None
    for ring, c in ring_search(grid, cell, max_rings):
        if owner[c] < 0 or c in taken:
            continue
        cx, cy = grid.center(*grid.col_row(c))
        score = (owner[c] != state, math.hypot(cx - x, cy - y))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else None


FOOTPRINT_MAJORITY = 4  # of a cell's 7 county samples
PEERS = 5
PROVINCE_UNIT_IDS = {"710000"}  # provincial-level aggregate unit displayed on city layer, ranked among 34 provinces
RANK_KEYS = ["population", "gdp", "gdp_per_capita", "growth"] + [y["key"] for y in CN_YIELDS]


def footprints(world: dict, members: dict[str, list[str]]) -> dict[str, set[int]]:
    """CBSA code → US land cells where at least FOOTPRINT_MAJORITY of the 7 county samples are member counties."""
    cbsa_of = {g: code for code, geoids in members.items() for g in geoids}
    by_index = [cbsa_of.get(g) for g in world["counties"]]
    out: dict[str, set[int]] = {}
    for cell, s in enumerate(world["county_samples"]):
        if not s or world["owner"][cell] < 0:
            continue
        votes: dict[str, int] = {}
        for k in s:
            code = by_index[k] if k >= 0 else None
            if code:
                votes[code] = votes.get(code, 0) + 1
        for code, n in votes.items():
            if n >= FOOTPRINT_MAJORITY:
                out.setdefault(code, set()).add(cell)
    return out


def pop_series(pep: dict | None, code: str, members: list[str] | None) -> dict | None:
    """{year: population} from the PEP metro file, or None (missing, or a different county list, as for growth)."""
    rec = pep["cbsa"].get(code) if pep else None
    if not rec or not rec.get("pop") or (members is not None and set(members) != set(rec["counties"])):
        return None
    return {str(y): (round(v) if v is not None else None) for y, v in zip(pep["years"], rec["pop"])}


def add_ranks(cities: list[dict]) -> None:
    """ranks: 1 = highest among city-level units (excluding provincial-level aggregates such as Taiwan Province),
    null where the value is null or unit_level == 'province'. peers: the PEERS city-level units closest in
    population (by ratio), never including provincial-level aggregates as peers of prefecture/municipal cities."""
    def value(c, key):
        if key == "gdp_per_capita":
            if c.get("gdp_per_capita_official") is not None:
                return c["gdp_per_capita_official"]
            return c["gdp"] / c["population"] if c.get("gdp") is not None and c.get("population") else None
        if key in ("population", "gdp", "growth"):
            return c.get(key)
        return c["yields"].get(key)

    rankable = [c for c in cities if c.get("unit_level") != "province"]
    for c in cities:
        c["ranks"] = {}
    for key in RANK_KEYS:
        have = [c for c in rankable if value(c, key) is not None]
        have.sort(key=lambda c: -value(c, key))  # stable: ties stay in population order
        for r, c in enumerate(have, 1):
            c["ranks"][key] = r
        for c in cities:
            c["ranks"].setdefault(key, None)
    for i, c in enumerate(cities):
        lp = math.log(c["population"])
        near = sorted(
            (abs(math.log(o["population"]) - lp), j)
            for j, o in enumerate(cities)
            if j != i and o.get("unit_level") != "province"
        )
        c["peers"] = [cities[j]["id"] for _, j in near[:PEERS]]


def build() -> None:
    w = load_interim("_world")
    econ, culture = load_interim("cn_economy"), load_interim("cn_culture")
    living, search = culture["living"], culture["search"]
    abbrs = {s["fips"]: s["abbr"] for s in load_interim("cn_boundaries")["states"]}
    grid, proj = HexGrid(**w["grid"]), MapProjection(**w["projection"])
    fps = footprints(w, {k: v["counties"] for k, v in econ["cities"].items()})
    cities = []
    for code, seat in econ["cities"].items():
        x, y = proj(seat["lon"], seat["lat"])
        row = {**area_profile(econ, living, "city", code), "id": code,
               "name": seat["city_name"], "full": seat["city_name"], "states": [abbrs[code[:2]]],
               "search": search[code],
               "metro": True, "capital": code == "110000", "seat_type": seat["seat_type"],
               "counties": sorted(seat["counties"]), "x": round(x, 3), "y": round(y, 3)}
        if code in PROVINCE_UNIT_IDS:
            row["unit_level"] = "province"
        cities.append(row)
    cities.sort(key=lambda c: -c["population"])
    taken = set()
    for c in cities:
        x, y = c["x"], c["y"]
        state = w["states"].index(c["id"][:2])
        cell = nearest_land(grid, w["owner"], grid.cell_at(x, y), x, y, state)
        if cell < 0:
            raise ValueError(f"No land near {c['name']}")
        if cell in taken:
            cell = free_cell(grid, w["owner"], taken, cell, x, y, state)
            if cell is None:
                raise ValueError(f"No free banner cell for {c['name']}")
        c.update(cell=cell, footprint=sorted(fps.get(c["id"], set()) | {cell}))
        taken.add(cell)
    add_ranks(cities)
    write_web("cities.json", cities)
    nat_pop_series = {str(y): v for y, v in sorted(econ["series"].get("000000", {}).items()) if v is not None}
    write_web("nation.json", {"vintage": "七普就业（港澳台 2024）与 2010–2025 常住人口",
                              "year": 2025, "gdp_vintage": "2025 年各地统计公报与统一核算，人民币当年价",
                              "gdp_by_year": {"2025": 140187900000000},
                              "pop_by_year": nat_pop_series,
                              "census_pop_2020": 1411778724,
                              "census_pop_2020_note": "2020-11-01 第七次全国人口普查大陆 31 省区市常住人口（区别于 2020 年末 1,412,120,000）",
                              "fx_conversions": list(econ.get("fx", {}).values()),
                              "growth_note": "人口取地区最新观测，增长为 2020 至末年（全国、34 省及 325 城为 2020–2025；6 城为 2020–2024）或 2010–2020（8 城）的复合年均率；跨口径断点不连线。",
                              "income_note": "median_income 为 2024 年全体居民人均可支配收入，home_value 为 2024 年住宅均价（元/平方米）。",
                              "nation": area_profile(econ, living, "national", "000000"),
                              "yields": CN_YIELDS, "industries": CN_INDUSTRIES})
