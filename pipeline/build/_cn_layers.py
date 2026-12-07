"""Shared grid placement and output checks for the Chinese thematic layers."""

import json
import math

from ..core.geo import MapProjection, Shape, ShapeIndex
from ..core.hexgrid import HexGrid

BYTE_LIMIT = 300_000


def read_json(directory, name):
    return json.loads((directory / name).read_text(encoding="utf-8"))


class Locator:
    def __init__(self, world, states, cities, counties=None):
        self.grid = HexGrid(**world["grid"])
        self.proj = MapProjection(**world["projection"])
        self.owner, self.county, self.geoids = world["owner"], world["county"], world["counties"]
        self.states = states
        self.abbr_of = {s["fips"]: s["abbr"] for s in states}
        self.abbrs = [self.abbr_of[fips] for fips in world["states"]]
        self.cbsa_of = {g: c["id"] for c in cities for g in c["counties"]}
        self.state_of_cbsa = {c["id"]: c["states"][0] for c in cities if c.get("states")}
        self.land = {i: self.grid.center(*self.grid.col_row(i)) for i, o in enumerate(self.owner) if o >= 0}
        self.state_idx = ShapeIndex([Shape(s["rings"]) for s in states]) if states and states[0].get("rings") else None
        self.counties = counties or []
        self.county_idx = (
            ShapeIndex([Shape(c["rings"]) for c in self.counties])
            if self.counties and self.counties[0].get("rings")
            else None
        )
        self._county_centers_by_state: dict[str, list[tuple[float, float, dict]]] = {}
        for c in self.counties:
            pt = c.get("center")
            if pt:
                abbr = self.abbr_of.get(c["state_fips"])
                if abbr:
                    self._county_centers_by_state.setdefault(abbr, []).append((pt[0], pt[1], c))

    def _resolve_admin(self, lon, lat, cell, city_id=None):
        geoid = self.geoids[self.county[cell]]
        cbsa = self.cbsa_of.get(geoid)
        state = self.abbrs[self.owner[cell]]
        if self.county_idx is not None:
            ci = self.county_idx.locate(lon, lat)
            if ci >= 0:
                c = self.counties[ci]
                geoid = c["geoid"]
                cbsa = self.cbsa_of.get(geoid)
                state = self.abbr_of[c["state_fips"]]
            elif self.state_idx is not None:
                si = self.state_idx.locate(lon, lat)
                if si >= 0:
                    state = self.abbr_of[self.states[si]["fips"]]
                    if cbsa is None or self.state_of_cbsa.get(cbsa) != state:
                        cands = self._county_centers_by_state.get(state, ())
                        if cands:
                            _, _, nearest = min(cands, key=lambda item: (math.hypot(item[0] - lon, item[1] - lat), item[2]["geoid"]))
                            geoid = nearest["geoid"]
                            cbsa = self.cbsa_of.get(geoid)
        elif self.state_idx is not None:
            si = self.state_idx.locate(lon, lat)
            if si >= 0:
                state = self.abbr_of[self.states[si]["fips"]]
        if city_id is not None:
            cbsa = city_id
            state = self.abbr_of.get(city_id[:2], state)
        return geoid, cbsa, state

    def place(self, lon, lat, rings=2, *, city_id=None, offshore_no_cbsa=False, offshore_no_admin=False):
        if lon is None or lat is None:
            return None
        x, y = self.proj(lon, lat)
        cell = self.grid.cell_at(x, y)
        if cell < 0:
            return None
        offshore = False
        # Search the whole neighbourhood by projected distance, keeping the true point.
        if cell not in self.land:
            offshore = (
                (self.county_idx is None or self.county_idx.locate(lon, lat) < 0)
                and (self.state_idx is None or self.state_idx.locate(lon, lat) < 0)
            )
            candidates = self.land.keys()
            if rings is not None:
                reached, frontier = {cell}, {cell}
                for _ in range(rings):
                    frontier = {n for c in frontier for n in self.grid.neighbours(c)} - reached
                    reached.update(frontier)
                candidates = reached & candidates
            cell = min(candidates, key=lambda i: (math.dist(self.land[i], (x, y)), i), default=-1)
            if cell < 0:
                return None
        geoid, cbsa, state = self._resolve_admin(lon, lat, cell, city_id=city_id)
        if offshore and (offshore_no_cbsa or offshore_no_admin):
            cbsa = None
        if offshore and offshore_no_admin:
            state = None
            geoid = None
        out = {"x": round(x, 1), "y": round(y, 1), "cell": cell, "county": geoid,
               "cbsa": cbsa, "state": state}
        if offshore:
            out["offshore"] = True
            out["raw_lon"] = round(lon, 4)
            out["raw_lat"] = round(lat, 4)
        return out

    def required_site(self, row, rings=2, *, city_id=None, offshore_no_cbsa=False, offshore_no_admin=False):
        at = self.place(row["lon"], row["lat"], rings, city_id=city_id,
                        offshore_no_cbsa=offshore_no_cbsa, offshore_no_admin=offshore_no_admin)
        if at is None:
            raise ValueError(f"No eligible domestic land cell for {row['id']}")
        return at

    def area_cells(self, rings):
        shape = Shape([[self.proj(lon, lat) for lon, lat in ring] for ring in rings])
        cells = [i for i, (x, y) in self.land.items() if shape.contains(x, y)]
        if cells:
            return cells
        # Preserve sub-grid polygons in the cells containing their boundary vertices.
        return sorted({self.grid.cell_at(x, y) for ring in shape.rings for x, y in ring} & self.land.keys())


def validate_layer(web_dir, name, validate):
    """Run a layer's data checks and enforce the eager payload budget where applicable."""
    path = web_dir / f"{name}.json"
    if not path.exists():
        return [("NOTE", f"{path.name} missing")]
    try:
        doc = read_json(web_dir, path.name)
        world_path = web_dir / "world.json"
        world = read_json(web_dir, world_path.name) if world_path.exists() else None
        issues = validate(doc, world)
    except (IndexError, KeyError, TypeError, ValueError) as exc:
        issues = [f"invalid layer ({exc})"]
    size = path.stat().st_size
    if name != "disasters" and size > BYTE_LIMIT:
        issues.append(f"{size:,} bytes exceeds {BYTE_LIMIT:,} bytes")
    if issues:
        return [("FAIL", f"{path.name}: {message}") for message in issues]
    return [("PASS", f"{path.name}: valid, {size:,} bytes")]


def is_land(world, cell):
    return type(cell) is int and cell >= 0 and (
        world is None or (cell < len(world["owner"]) and world["owner"][cell] >= 0))
