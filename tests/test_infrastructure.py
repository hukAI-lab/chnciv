"""infrastructure builder: hex rasterisation of lines, site placement rules and its check()."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import infrastructure as infra
from pipeline.core.paths import WEB_DATA
from pipeline.core.hexgrid import HexGrid

GRID = HexGrid(10.0, 12, 10)


class IdentityProj:
    """lon/lat are already map km in these tests."""

    def __call__(self, lon, lat):
        return lon, lat


def centre(cell):
    return GRID.center(*GRID.col_row(cell))


class HexLineTest(unittest.TestCase):
    def test_walk_steps_are_neighbours_and_ends_are_kept(self):
        for a, b in [(0, GRID.size - 1), (13, 58), (5, 5), (40, 41), (GRID.index(11, 0), GRID.index(0, 9))]:
            path = infra.hex_walk(GRID, a, b)
            self.assertEqual(path[0], a)
            self.assertEqual(path[-1], b)
            self.assertEqual(len(path), infra.hex_distance(GRID, a, b) + 1)
            for u, v in zip(path, path[1:]):
                self.assertIn(v, GRID.neighbours(u))

    def test_straighten_drops_corner_clips(self):
        # Row 2 → row 3 → row 2 along a row boundary: the row-3 cell only clips a corner.
        a, b, c = GRID.index(2, 2), GRID.index(2, 3), GRID.index(3, 2)
        self.assertIn(c, GRID.neighbours(a))
        self.assertEqual(infra.straighten(GRID, [a, b, c]), [a, c])

    def test_horizontal_line_along_row_boundary_does_not_zigzag(self):
        # y halfway between rows 2 and 3: plain sampling alternates between the two rows.
        y = (centre(GRID.index(0, 2))[1] + centre(GRID.index(0, 3))[1]) / 2
        runs = infra.sample_cells(GRID, [(1.0, y), (180.0, y)])
        links = {l for run in runs for l in infra.links_of(GRID, run)}
        cells = {c for l in links for c in l}
        rows = [GRID.col_row(c)[1] for c in cells]
        self.assertGreater(len(links), 5)
        # Each column is crossed once: no up-down sawtooth.
        self.assertLessEqual(len(links), len(cells) - 1)
        self.assertTrue(set(rows) <= {2, 3})

    def test_keep_breaks_runs(self):
        y = centre(GRID.index(0, 4))[1]
        runs = infra.sample_cells(GRID, [(1.0, y), (180.0, y)], keep=lambda x, _: not 80 < x < 110)
        self.assertEqual(len(runs), 2)


class RoadsTest(unittest.TestCase):
    def test_classes_names_and_land_rules(self):
        owner = [0] * GRID.size
        foreign = GRID.index(9, 5)
        owner[foreign] = -2
        y = centre(GRID.index(0, 5))[1]
        y2 = centre(GRID.index(0, 7))[1]
        features = [
            {"class": 0, "name": "G1", "lines": [[(1.0, y), (190.0, y)]]},
            {"class": 1, "name": "G318", "lines": [[(1.0, y), (60.0, y)], [(1.0, y2), (100.0, y2)]]},
        ]
        roads = infra.network_links(GRID, IdentityProj(), owner, features, names=True)
        pairs = [(a, b) for a, b, *_ in roads]
        self.assertEqual(len(pairs), len(set(pairs)))
        for a, b, cls, name in roads:
            self.assertLess(a, b)
            self.assertIn(b, GRID.neighbours(a))
            self.assertNotIn(foreign, (a, b))
            self.assertEqual(name, {0: "G1", 1: "G318"}[cls])
        row5 = [r for r in roads if GRID.col_row(r[0])[1] == GRID.col_row(r[1])[1] == 5]
        self.assertTrue(row5 and all(r[2] == 0 for r in row5))
        self.assertTrue(any(r[2] == 1 for r in roads))
        rail = infra.network_links(GRID, IdentityProj(), owner, features)
        self.assertEqual(rail, [r[:3] for r in roads])


class CheckTest(unittest.TestCase):
    def test_missing_file_is_a_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual({lv for lv, _ in infra.check(tmp)}, {"NOTE"})

    def test_good_file_passes(self):
        self.assertEqual({lv for lv, _ in infra.check(WEB_DATA)}, {"PASS"})

    def test_violations_fail(self):
        changes = (
            lambda d: d["rail"].append(d["rail"][0]),
            lambda d: d["roads"][0].__setitem__(1, d["roads"][0][0] + 5),
            lambda d: d["ports"][0].__setitem__("cell", -1),
            lambda d: d["airports"][0].__setitem__("hub", "X"),
            lambda d: d.pop("airports"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / "world.json").write_bytes((WEB_DATA / "world.json").read_bytes())
            for change in changes:
                doc = json.loads((WEB_DATA / "infrastructure.json").read_text(encoding="utf8"))
                change(doc)
                (web / "infrastructure.json").write_text(json.dumps(doc), encoding="utf8")
                self.assertIn("FAIL", {lv for lv, _ in infra.check(web)})
