"""Province label anchors, measured land shares and provincial economic profiles."""

from __future__ import annotations

import math
from collections import deque

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ..core.geo import MapProjection
from ._cn_layers import read_json
from .resources import SUMMARY_NOTE
from .yields import CN_YIELDS, area_profile

REQUIRES = ["_world", "cn_boundaries", "cn_economy", "cn_culture", "resources.json"]
PRODUCES = ["states.json"]

MIN_LABEL_KM, MAX_LABEL_KM = 14.0, 110.0  # suggested font height range, map km


def label_anchor(grid: HexGrid, owner: list[int], s: int, name: str) -> dict | None:
    """{x, y, angle, size} for state index `s`, or None if it owns no hex (e.g. DC).

    angle: degrees, clockwise on screen (y down), in (-90, 90]. size: suggested font height in map km.
    """
    cells = [i for i, o in enumerate(owner) if o == s]
    if not cells:
        return None
    # Multi-source BFS from the border hexes inward.
    dist = {}
    queue = deque()
    for c in cells:
        nb = grid.neighbours(c)
        if len(nb) < 6 or any(owner[n] != s for n in nb):
            dist[c] = 0
            queue.append(c)
    while queue:
        c = queue.popleft()
        for n in grid.neighbours(c):
            if owner[n] == s and n not in dist:
                dist[n] = dist[c] + 1
                queue.append(n)
    pts = {c: grid.center(*grid.col_row(c)) for c in cells}
    mx = sum(p[0] for p in pts.values()) / len(cells)
    my = sum(p[1] for p in pts.values()) / len(cells)

    # Principal axis of the hex centres. Labels stay horizontal unless tilting them
    # along a clearly elongated state (at most 45°) allows a much bigger name.
    sxx = sum((p[0] - mx) ** 2 for p in pts.values())
    syy = sum((p[1] - my) ** 2 for p in pts.values())
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts.values())
    theta = 0.5 * math.atan2(2 * sxy, sxx - syy)  # (-90°, 90°], clockwise on screen
    angles = [0.0] + ([theta] if 1 <= abs(math.degrees(theta)) <= 45 else [])
    step = grid.radius / 4

    def reach(x: float, y: float, ux: float, uy: float) -> float:
        """Distance (km) from (x, y) along (ux, uy) before leaving the state's hexes."""
        t = 0.0
        while True:
            c = grid.cell_at(x + (t + step) * ux, y + (t + step) * uy)
            if c < 0 or owner[c] != s:
                return t + step / 2
            t += step

    def fit(c: int, t: float) -> float:
        """Font height (km) for a label centred on hex c at angle t: ~0.6 em per character
        over 90% of the local run through c, and no taller than 80% of the local breadth.
        The run is then re-measured along the label's top and bottom edges (twice), so the
        whole box, not just its centre line, stays inside the state."""
        (x, y), ux, uy = pts[c], math.cos(t), math.sin(t)
        across = 2 * min(reach(x, y, -uy, ux), reach(x, y, uy, -ux))
        h, offsets = 0.8 * across, [0.0]
        for _ in range(3):
            along = min(
                2 * min(reach(x - o * uy, y + o * ux, ux, uy), reach(x - o * uy, y + o * ux, -ux, -uy))
                for o in offsets
            )
            h = min(h, 0.9 * along / (0.6 * max(len(name), 4)))
            offsets = [0.0, h / 2, -h / 2]
        return h

    # Candidates: the pole of inaccessibility and hexes nearly as deep; pick the one (and angle)
    # that fits the biggest label, a tilted label only if it is 25% bigger than a flat one.
    far = max(dist.values())
    best = None
    for c in cells:
        if dist[c] < far - 1:
            continue
        for t in angles:
            size = fit(c, t) / (1.25 if t else 1.0)
            score = (round(size), -math.hypot(pts[c][0] - mx, pts[c][1] - my))
            if best is None or score > best[0]:
                best = (score, c, t, size * (1.25 if t else 1.0))
    _, pole, angle, size = best
    px, py = pts[pole]
    return {
        "x": round(px, 1),
        "y": round(py, 1),
        "angle": round(math.degrees(angle), 1),
        "size": round(max(MIN_LABEL_KM, min(MAX_LABEL_KM, size)), 1),
    }


PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]
def land_shares(world: dict, s: int) -> dict | None:
    """Mean world `pct` (0..100) over the state's cells with land-cover samples, as 0..1 fractions."""
    pct, cover, owner = world.get("pct"), world.get("cover"), world["owner"]
    if not pct or not cover:
        return None
    cells = [i for i, o in enumerate(owner) if o == s and cover[i]]
    if not cells:
        return None
    return {k: round(sum(pct[k][i] for i in cells) / len(cells) / 100, 3) for k in PCT_KEYS}


def energy_summary(by_type):
    installed = {kind: row for kind, row in by_type.items() if row["unit"] == "MW" and row["value"] is not None}
    if not installed:
        return None
    capacity = {kind: row["value"] for kind, row in installed.items()}
    return {"unit": "MW", "total": round(sum(capacity.values()), 6), "by_type": capacity,
            "sites": {kind: row["count"] for kind, row in installed.items()}, "note": SUMMARY_NOTE}


def build() -> None:
    world = load_interim("_world")
    meta = {s["fips"]: s for s in load_interim("cn_boundaries")["states"]}
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    econ, culture = load_interim('cn_economy'), load_interim('cn_culture')
    living, search = culture["living"], culture["search"]
    energy = read_json(WEB_DATA, "resources.json")["summary"]["states"]
    rows = []
    for i, fips in enumerate(world["states"]):
        s = meta[fips]
        label = label_anchor(grid, world["owner"], i, s["short_name"])
        if label is None:
            x, y = proj(*s["center"])
            label = {"x": x, "y": y, "angle": 0, "size": MIN_LABEL_KM}
        rows.append({"fips": fips, "name": s["name"], "abbr": s["abbr"], "label": label, "search": search[fips],
                     "land": land_shares(world, i), "energy": energy_summary(energy.get(s["abbr"], {})),
                     **area_profile(econ, living, "province", fips + "0000"),
                     "ranks": {y["key"]: None for y in CN_YIELDS}})
    for y in CN_YIELDS:
        k = y["key"]
        ranked = sorted((s for s in rows if s["yields"][k] is not None), key=lambda s: -s["yields"][k])
        for rank, state in enumerate(ranked, 1):
            state["ranks"][k] = rank
    write_web("states.json", rows)


def check(web_dir):
    import json
    from pathlib import Path

    path = Path(web_dir) / "states.json"
    if not path.exists():
        return [("NOTE", "states.json missing")]
    rows = json.loads(path.read_text(encoding="utf8"))
    by_fips = {s.get("fips"): s for s in rows if isinstance(s, dict)}
    if "11" not in by_fips and "52" not in by_fips:
        return [("NOTE", "states.json: non-China dataset, skipped China direct-stat check")]
    gz = by_fips.get("52")
    if not gz or gz.get("poverty") is None or abs(gz["poverty"] - 44558 / 15856) > 1e-5:
        return [("FAIL", f"Guizhou provincial poverty ratio expected 44558/15856≈2.810166, got {gz.get('poverty') if gz else None}")]
    with_pov = sum(1 for s in rows if s.get("poverty") is not None)
    return [("PASS", f"states direct statistics verified: {with_pov} provinces with direct urban/rural ratio (Guizhou {gz['poverty']:.3f})")]
