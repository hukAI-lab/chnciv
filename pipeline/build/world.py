"""The map itself: hex grid, land/water, relief, land cover, states, counties, rivers.

Also saves interim "_world" (grid + projection + per-cell state/county/water/cover)
so the other builders can drop their data onto the same hexes.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict

from ..core.geo import Albers, MapProjection, Shape, ShapeIndex
from ..sources.cn_landcover import pixel
from ..core.hexgrid import SQRT3, HexGrid
from ..core.store import load_interim, save_interim, write_web

REQUIRES = ["cn_boundaries", "cn_natural_earth", "cn_dem", "cn_landcover"]
PRODUCES = ["_world", "world.json"]

HEX_RADIUS_KM = 25.0
MARGIN_KM = 200.0
# Cell owner codes (besides state index >= 0)
WATER, FOREIGN = -1, -2

# --- tables (written to world.json so the frontend and Almanac read one definition) ---------

LAND, OCEAN, COAST, LAKE = range(4)
TIDAL_SEA_SHARE = 0.5  # share of ETOPO samples below 0 m that keeps a sea-centred hex as water
COAST_DEPTH_M = -200
WATER_TABLE = [
    {"id": LAND, "name": "Land", "rule": "At least 4 of the hex's 7 sample points (centre + 6) fall on DataV province or Natural Earth country outlines, unless the centre is sea and the ETOPO1 mean is at or below sea level, or at least half its ETOPO1 samples are (tidal bays stay water)."},
    {"id": OCEAN, "name": "Ocean", "color": "#1b4266", "rule": "Sea deeper than 200 m and not next to land."},
    {"id": COAST, "name": "Coast", "color": "#2d6d97", "rule": "Sea next to a land hex, or shallower than 200 m (ETOPO1 mean)."},
    {"id": LAKE, "name": "Lake", "color": "#3a80b0", "rule": "Water hex (most of its 7 sample points off land) with Natural Earth 1:10m lake points that outnumber sea points, or above sea level."},
]

WATER_NOTE = "Seven samples per hex: inland lakes, Chinese provinces, neighbouring land, then sea."

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # ETOPO samples below this inside a land hex are treated as sea floor
RELIEF_TABLE = [
    {"id": FLAT, "name": "Flat", "rule": "Elevation standard deviation inside the hex under 85 m."},
    {"id": HILLS, "name": "Hills", "rule": "Elevation standard deviation ≥ 85 m."},
    {"id": MOUNTAINS, "name": "Mountains", "rule": "Elevation standard deviation ≥ 240 m, or mean ≥ 3,200 m outside the Tibetan Plateau."},
    {"id": PEAKS, "name": "Peaks", "rule": "Standard deviation ≥ 420 m, or mean ≥ 5,000 m with deviation ≥ 220 m."},
]
RELIEF_NOTE = (
    "From ETOPO1 samples (4 arc-minute grid) with altitude ≥ -100 m, so bays and sea floor don't "
    "count; all samples are used if none qualify. Water hexes are always flat."
)

URBAN_MIN_PCT = 30
# id, key, name, colour, NLCD codes, rule. Ids are fixed by docs/DATA_CONTRACTS.md.
COVER = [
    (1, "forest_deciduous", "Deciduous forest", "#4f7a35", [41], "Forest (41+42+43) is the largest group and deciduous (41) the largest forest type."),
    (2, "forest_evergreen", "Conifer forest", "#2f5a3a", [42], "Forest is the largest group and evergreen (42) the largest forest type."),
    (3, "forest_mixed", "Mixed forest", "#43703f", [43], "Forest is the largest group and mixed (43) the largest forest type."),
    (4, "scrub", "Scrub & desert", "#c9b07a", [52], "Shrub/scrub (52) is the largest group: deserts, chaparral, sagebrush."),
    (5, "grassland", "Grassland", "#a9b35a", [71, 21], "Grassland/herbaceous (71) plus developed open space (21: lawns, parks) is the largest group."),
    (6, "pasture", "Pasture", "#8fb04e", [81], "Pasture/hay (81) is the largest group."),
    (7, "cropland", "Cropland", "#c2b84e", [82], "Cultivated crops (82) is the largest group."),
    (8, "wetland", "Wetland", "#4f8a6e", [90, 95], "Woody (90) plus emergent herbaceous (95) wetlands is the largest group."),
    (9, "urban", "Urban", "#8a8378", [22, 23, 24], f"Developed low/medium/high intensity (22+23+24) is ≥ {URBAN_MIN_PCT}% of the hex's land, whatever else is there."),
    (10, "barren", "Barren", "#bfae95", [31], "Barren land (31: rock, sand, playa) is the largest group."),
    (11, "ice", "Ice & snow", "#e8eef2", [12], "Perennial ice/snow (12) is the largest group."),
]
COVER_NOTE = ("EarthEnv land pixels sampled on a 2 km lattice. Water and no-data pixels are excluded "
              "from the denominator. Foreign and water hexes have no cover class.")
# Groups competing for the dominant cover (urban is decided by its threshold first).
GROUPS = {
    "forest": (41, 42, 43), "scrub": (52,), "grassland": (71, 21), "pasture": (81,), "cropland": (82,),
    "wetland": (90, 95), "barren": (31,), "ice": (12,),
}
FOREST_ID = {41: 1, 42: 2, 43: 3}
GROUP_ID = {"scrub": 4, "grassland": 5, "pasture": 6, "cropland": 7, "wetland": 8, "barren": 10, "ice": 11}
URBAN_ID = 9
PCT = {
    "forest": (41, 42, 43), "crop": (82,), "pasture": (81,), "grass": (71, 21), "shrub": (52,),
    "wetland": (90, 95), "developed": (22, 23, 24),
}
NLCD_STEP_KM = 2.0


def classify_relief(mean: float, std: float, plateau: bool) -> int:
    if (std >= 420 and mean >= 2600) or (mean >= 5000 and std >= 220):
        return PEAKS
    if std >= 240 or (not plateau and mean >= 3200):
        return MOUNTAINS
    if std >= 85:
        return HILLS
    return FLAT


def is_valley_floor(samples: list) -> bool:
    """True when the lower 60% of a hex's land samples is flat lowland (within 60 m, under 400 m): the hex is mostly
    valley floor even if a range at its edge makes the whole hex's spread look hilly or mountainous."""
    if len(samples) < 6:
        return False
    v = sorted(samples)
    lo = v[: max(3, int(len(v) * 0.6))]
    return lo[-1] < 400 and lo[-1] - lo[0] < 60


def dominant_cover(counts: Counter, land: int) -> int:
    """Cover id for a hex from its NLCD class counts (land = points that are not water or no-data)."""
    if not land:
        return 0
    if round(100 * sum(counts[c] for c in (22, 23, 24)) / land) >= URBAN_MIN_PCT:  # same rounding as pct.developed
        return URBAN_ID
    best, best_n = None, 0
    for g, codes in GROUPS.items():  # dict order breaks ties
        n = sum(counts[c] for c in codes)
        if n > best_n:
            best, best_n = g, n
    if best is None:
        return 0  # only developed land below the urban threshold
    if best == "forest":
        return FOREST_ID[max((41, 42, 43), key=lambda c: counts[c])]
    return GROUP_ID[best]


def simplify(points: list[tuple[float, float]], min_km: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_km:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h) -> list[list[tuple[float, float]]]:
    """Split a polyline into the pieces that lie inside the map rectangle."""
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:  # left the map inside this segment
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def land_runs(pts, is_land, step: float = 2.0) -> list[list[tuple[float, float]]]:
    """Split a projected polyline (densified every `step` km) into the runs whose points satisfy is_land."""
    runs, cur = [], []
    for k, (p, q) in enumerate(zip(pts, pts[1:])):
        n = max(1, math.ceil(math.dist(p, q) / step))
        for j in range(0 if k == 0 else 1, n + 1):
            t = j / n
            pt = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
            if is_land(pt):
                cur.append(pt)
            else:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def join_lines(lines: list[list[tuple[float, float]]], tol: float = 0.5) -> list[list[tuple[float, float]]]:
    """Greedily join polylines whose ends meet (within `tol` km), reversing pieces as needed."""
    lines = [list(l) for l in lines]
    joined = True
    while joined:
        joined = False
        for a in range(len(lines)):
            for b in range(len(lines)):
                if a == b or not lines[a] or not lines[b]:
                    continue
                la, lb = lines[a], lines[b]
                for la2, lb2 in ((la, lb), (la, lb[::-1]), (la[::-1], lb), (la[::-1], lb[::-1])):
                    if math.dist(la2[-1], lb2[0]) <= tol:
                        lines[a] = la2 + lb2[1:]
                        lines[b] = []
                        joined = True
                        break
        lines = [l for l in lines if l]
    return lines


def hex_lattice(radius: float, step: float) -> list[tuple[float, float]]:
    """Offsets of a square lattice (spacing `step`) that fall inside a pointy-top hex."""
    half_w = SQRT3 / 2 * radius
    n = int(radius // step) + 1
    out = []
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            x, y = (ix + 0.5) * step, (iy + 0.5) * step
            if abs(x) <= half_w and abs(y) <= radius - abs(x) / SQRT3:
                out.append((x, y))
    return out


def majority(values: list, centre) -> object:
    """Most common value; ties go to `centre` if it is among the tied, else to the first seen."""
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


class GeographicShape(Shape):
    """Index long outlines by latitude to avoid scanning entire countries at each point."""

    def __init__(self, rings):
        super().__init__(rings)
        self.edges = defaultdict(list)
        for ring in self.rings:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
                if y1 == y2:
                    continue
                for band in range(math.floor(min(y1, y2) * 10), math.floor(max(y1, y2) * 10) + 1):
                    self.edges[band].append((x1, y1, x2, y2))

    def contains(self, x, y):
        x0, y0, x1, y1 = self.bbox
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            return False
        inside = False
        for ax, ay, bx, by in self.edges.get(math.floor(y * 10), ()):
            if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
                inside = not inside
        return inside


def sample_kind(point, lakes, states, foreign):
    if lakes.locate(*point) >= 0:
        return "lake"
    province = states.locate(*point)
    if province >= 0:
        return province
    return FOREIGN if foreign.locate(*point) >= 0 else "sea"


def build_inset(bounds):
    albers = Albers()
    rings = {key: [[albers(*p) for p in ring] for ring in parts] for key, parts in bounds["inset"].items()}
    xs, ys = zip(*(p for parts in rings.values() for ring in parts for p in ring))
    left, top = min(xs), max(ys)

    def xy(p):
        return [round(p[0] - left, 2), round(top - p[1], 2)]

    return {"width": max(xs) - left, "height": top - min(ys),
            "rings": {key: [[xy(p) for p in simplify(r, 0.3)] if len(r) > 5 else [xy(p) for p in r]
                            for r in parts] for key, parts in rings.items()},
            "labels": [{"id": p["id"], "name": p["name"], "point": xy(albers(*p["point"]))}
                       for p in bounds["labels"]]}


def build() -> None:
    bounds = load_interim("cn_boundaries")
    ne = load_interim("cn_natural_earth")
    etopo = load_interim("cn_dem")
    landcover = load_interim("cn_landcover")
    states = sorted(bounds["states"], key=lambda s: s["fips"])
    counties = sorted(bounds["counties"], key=lambda c: c["geoid"])
    probe = Albers()
    xs, ys = [], []
    for s in states:
        for ring in s["rings"]:
            for lon, lat in ring:
                x, y = probe(lon, lat)
                xs.append(x)
                ys.append(y)
    proj = MapProjection(min(xs), max(ys), MARGIN_KM)
    width = max(xs) - min(xs) + 2 * MARGIN_KM
    height = max(ys) - min(ys) + 2 * MARGIN_KM
    grid = HexGrid.covering(width, height, HEX_RADIUS_KM)
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {HEX_RADIUS_KM:g} km")

    def index(features):
        return ShapeIndex([GeographicShape(f["rings"]) for f in features], cell_km=1.0)

    state_idx, county_idx = index(states), index(counties)
    foreign_idx, lake_idx = index(ne["countries"]), index(ne["lakes"])

    # --- elevation statistics per hex (land samples and all samples) -----------------------------
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]  # land altitudes, for the peak height and the valley-floor test
    below_sea = [0] * grid.size  # ETOPO samples below 0 m ...
    below_sum = [0.0] * grid.size  # ... and their altitude sum
    for lat, lon, alt in zip(etopo["lat"], etopo["lon"], etopo["alt"]):
        i = grid.cell_at(*proj(lon, lat))
        if i < 0:
            continue
        if alt < 0:
            below_sea[i] += 1
            below_sum[i] += alt
        for st in (stats_all[i], stats_land[i]) if alt >= LAND_MIN_ALT_M else (stats_all[i],):
            st[0] += 1
            st[1] += alt
            st[2] += alt * alt
        if alt >= LAND_MIN_ALT_M:
            samples_land[i].append(alt)

    def sea_share(i):
        return below_sea[i] / stats_all[i][0] if stats_all[i][0] else 0.0

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    # --- ownership: majority of 7 sample points --------------------------------------------------
    # The centre plus six points 60% of the way to each corner. Each point is lake, a state, foreign
    # land or other water; the majority decides (the centre breaks ties). All seven also give an
    # area-weighted county mix for lenses.
    offsets = [(0.0, 0.0)] + [
        (0.6 * HEX_RADIUS_KM * math.cos(math.radians(60 * k - 30)), 0.6 * HEX_RADIUS_KM * math.sin(math.radians(60 * k - 30)))
        for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds = [sample_kind(proj.inverse(cx + dx, cy + dy), lake_idx, state_idx, foreign_idx) for dx, dy in offsets]
        land = [k for k in kinds if not isinstance(k, str)]
        m_all, _ = mean_std(stats_all[i])
        # Tidal bays (Chesapeake, Mobile, Biscayne, Puget Sound) are narrower than half a hex; keep them
        # water when the centre is sea and the hex is mostly at or below sea level in ETOPO1.
        tidal = kinds[0] == "sea" and m_all is not None and (m_all <= 0 or sea_share(i) >= TIDAL_SEA_SHARE)
        if len(land) * 2 > len(kinds) and not tidal:
            domestic = [k for k in land if k >= 0]
            n_foreign = len(land) - len(domestic)
            if len(domestic) > n_foreign or (len(domestic) == n_foreign and kinds[0] != FOREIGN):
                owner[i] = majority(domestic, kinds[0])
            else:
                owner[i] = FOREIGN
            water[i] = LAND
        else:
            wet = [k for k in kinds if isinstance(k, str)]
            # Points in neither the lake nor the land outlines are usually sea, but next to a lake they are
            # mostly gaps between the two datasets' shorelines, so a lake hex needs only to be above sea level.
            above_sea = m_all is not None and m_all > 0
            lakeish = "lake" in wet and (above_sea or majority(wet, kinds[0] if kinds[0] in wet else "lake") == "lake")
            water[i] = LAKE if lakeish else OCEAN

    # Keep sub-hex SARs and the Diaoyu island group represented at their actual locations.
    # A representative hex is a map symbol; retain the precise source rings alongside it.
    detail = []
    forced_islets: set[int] = set()
    for state, province in enumerate(states):
        rings = province["rings"]
        is_diaoyu = False
        if state not in owner:
            points = [province["center"]]
        elif province["fips"] == "71":
            rings = [r for r in rings if all(123 < x < 125 and 25 < y < 27 for x, y in r)]
            points = [r[0] for r in rings]
            is_diaoyu = True
        else:
            continue
        for point in points:
            cell = grid.cell_at(*proj(*point))
            owner[cell], water[cell] = state, LAND
            if is_diaoyu:
                forced_islets.add(cell)
        detail.append({"state": state, "rings": [[[round(v, 2) for v in proj(*p)] for p in r] for r in rings]})

    # Record Chinese names for inland lake hexes from Natural Earth 10m lakes.
    lake_names: dict[str, str] = {}
    for i in range(grid.size):
        if water[i] != LAKE:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        hits = []
        for dx, dy in offsets:
            k = lake_idx.locate(*proj.inverse(cx + dx, cy + dy))
            if k >= 0:
                nm = ne["lakes"][k].get("name") or ""
                if nm:
                    hits.append(nm)
        if hits:
            lake_names[str(i)] = majority(hits, hits[0])

    county = [-1] * grid.size
    county_samples: list[list[int]] = [[] for _ in range(grid.size)]
    for i in range(grid.size):
        if owner[i] >= 0:
            cx, cy = grid.center(*grid.col_row(i))
            county_samples[i] = [county_idx.locate(*proj.inverse(cx + dx, cy + dy)) for dx, dy in offsets]
    # Preserve the actual seven samples, including misses. Small mapped islands and
    # SARs may have no sample: use their source centre/ring to resolve the display county.
    for i, samples in enumerate(county_samples):
        if samples:
            fips = states[owner[i]]["fips"]
            same = [k for k in samples if k >= 0 and counties[k]["state_fips"] == fips]
            if same:
                county[i] = majority(same, samples[0])
    for k, district in enumerate(counties):
        for point in [district["center"], *(r[0] for r in district["rings"])]:
            if point:
                i = grid.cell_at(*proj(*point))
                if i >= 0 and county[i] < 0 and owner[i] >= 0 and states[owner[i]]["fips"] == district["state_fips"]:
                    county[i] = k

    # Record all counties whose centroid lands in (or snaps within 2 rings to) each domestic hex,
    # so dense urban cores whose small districts get 0 primary hexes remain visible in hex tooltips.
    cell_centers: dict[int, list[int]] = defaultdict(list)
    fips_by_state = [s["fips"] for s in states]
    for k, district in enumerate(counties):
        pt = district.get("center") or (district["rings"][0][0] if district.get("rings") and district["rings"][0] else None)
        if not pt:
            continue
        px, py = proj(*pt)
        i = grid.cell_at(px, py)
        sf = district["state_fips"]
        if 0 <= i < grid.size and owner[i] >= 0 and fips_by_state[owner[i]] == sf:
            cell_centers[i].append(k)
        else:
            reached, frontier = {i}, {i}
            found = -1
            for _ in range(2):
                frontier = {n for x in frontier if 0 <= x < grid.size for n in grid.neighbours(x)} - reached
                reached.update(frontier)
                cands = [n for n in frontier if owner[n] >= 0 and fips_by_state[owner[n]] == sf]
                if cands:
                    found = min(cands, key=lambda n: (math.dist(grid.center(*grid.col_row(n)), (px, py)), n))
                    break
            if found >= 0:
                cell_centers[found].append(k)
    cell_counties: dict[str, list[int]] = {}
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        lst: list[int] = []
        seen: set[int] = set()
        for k in sorted(cell_centers.get(i, ()), key=lambda k: counties[k]["geoid"]):
            if k not in seen:
                lst.append(k)
                seen.add(k)
        if county[i] >= 0 and county[i] not in seen:
            lst.append(county[i])
        if len(lst) > 1 or (len(lst) == 1 and lst[0] != county[i]):
            cell_counties[str(i)] = lst

    # --- elevation, water depth classes and relief -------------------------------------------------
    elev = [None] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0 if w != LAND else None for w in water]  # highest land sample (m): snow on high ranges whose mean is held down by valleys
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            if i in forced_islets:
                pos = [v for v in samples_land[i] if v >= 0]
                if not pos:
                    no_elev += 1
                    relief[i] = None
                    elev_max[i] = None
                    continue  # sub-hex oceanic islet surrounded by deep trench; leave elevation honest null
                m = sum(pos) / len(pos)
                sd = math.sqrt(max(0.0, sum(v * v for v in pos) / len(pos) - m * m))
                elev[i] = round(m)
                relief[i] = classify_relief(m, sd, False)
                elev_max[i] = round(max(pos))
                continue
            inland = all(water[j] == LAND for j in grid.neighbours(i))
            m, sd = mean_std(stats_all[i] if inland else stats_land[i])
            if m is None:
                m, sd = mean_std(stats_all[i])

            if m is None:
                no_elev += 1
                relief[i] = None
                continue  # outside the measured DEM window
            elev[i] = round(m)
            lon, lat = proj.inverse(*grid.center(*grid.col_row(i)))
            relief[i] = classify_relief(m, sd, lat < 36.5 and lon < 103)
            if samples_land[i]:
                elev_max[i] = max(0, round(max(samples_land[i])))
        else:
            m, _ = mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = None
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])  # sea: mean depth of the samples under water
            else:
                elev[i] = min(round(m), 0)
            if water[i] == OCEAN:
                near_land = any(water[j] == LAND for j in grid.neighbours(i))
                water[i] = COAST if near_land or (elev[i] is not None and elev[i] > COAST_DEPTH_M) else OCEAN
    print(f"    {no_elev} hexes without elevation samples")

    # --- EarthEnv WGS-84 land cover ---------------------------------------------------------------
    lattice = hex_lattice(HEX_RADIUS_KM, NLCD_STEP_KM)
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in PCT}
    no_cover = 0
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        counts: Counter = Counter()
        for ox, oy in lattice:
            counts[pixel(landcover, *proj.inverse(cx + ox, cy + oy))] += 1
        land = sum(n for code, n in counts.items() if code not in (0, 11))
        cover[i] = dominant_cover(counts, land)
        if not land:
            no_cover += 1
            for values in pct.values():
                values[i] = None
            continue
        for k, codes in PCT.items():
            pct[k][i] = round(100 * sum(counts[c] for c in codes) / land)
    print(f"    {len(lattice)} EarthEnv points per hex; {no_cover} domestic hexes without land-cover samples")

    # --- rivers ----------------------------------------------------------------------------------
    # Select the most prominent named rivers that actually intersect Chinese land.
    # Keep disconnected pieces separate for the Canvas polyline contract.
    by_river = defaultdict(list)
    ranks = {}
    for river in ne["rivers"]:
        line = river["line"]
        name = river["name"]
        if any(state_idx.locate(*pt) >= 0 for pt in line):
            ranks[name] = min(river["rank"], ranks.get(name, river["rank"]))
            by_river[name].extend(clip_polyline([proj(*p) for p in line], width, height))
    rivers = []
    # Retain named Chinese trunk rivers (including the Wei and Fen at NE ranks 8/9),
    # then fill the remaining places by cartographic prominence.
    major = {"长江", "黄河", "西江", "东江", "北江", "黑龙江", "松花江", "淮河", "辽河", "汉江",
             "雅鲁藏布江", "澜沧江", "怒江", "塔里木河", "湘江", "赣江", "岷江", "渭河", "汾河"}
    for name in sorted(ranks, key=lambda name: (name not in major, ranks[name], name))[:80]:
        for piece in join_lines(by_river[name]):
            if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) >= 1:
                rivers.append({"name": name, "rank": ranks[name],
                               "pts": [round(v, 1) for p in simplify(piece, 4.0) for v in p]})

    cover_table = [{"id": 0, "key": "none", "name": "None", "rule": "Water, foreign land, or no EarthEnv land pixels."}] + [
        {"id": cid, "key": key, "name": name, "color": color, "nlcd": codes, "rule": rule}
        for cid, key, name, color, codes, rule in COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": COVER_NOTE},
    }
    states_out = [{"fips": s["fips"], "abbr": s["abbr"], "name": s["short_name"]} for s in states]
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "inset_scs": build_inset(bounds),
            "subhex_regions": detail,
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": MARGIN_KM,
            "owner": owner,
            "county": county,
            "cell_counties": cell_counties,
            "lake_names": lake_names,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "tables": tables,
            "states": states_out,
            "counties": [{"geoid": c["geoid"], "name": c["name"], "city": c.get("city_name"), "level": c["level"]} for c in counties],
            "rivers": rivers,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "county_samples": county_samples,
            "states": [s["fips"] for s in states],
            "counties": [c["geoid"] for c in counties],
            "water": water,
            "cover": cover,
            "pct": pct,
        },
    )
