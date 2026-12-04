"""Provincial zones, shortest paths and the calibrated freight output."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import trade
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import WEB_DATA

GRID = HexGrid(10.0, 12, 10)


class ZonesTest(unittest.TestCase):
    def test_most_populous_city_anchors_provincial_zone(self):
        rows = [{"zone_id": "Z11", "zone_name": "北京", "geoid": g} for g in ("110101", "110102")]
        cities = [{"id": "110100", "population": 10, "cell": 1}, {"id": "110000", "population": 20, "cell": 2}]
        zones = trade.build_zones(rows, cities, [{"fips": "11", "abbr": "京"}], GRID)
        self.assertEqual(zones["Z11"]["counties"], 2)
        self.assertEqual(zones["Z11"]["cities"], ["110000", "110100"])
        self.assertEqual(zones["Z11"]["anchor"]["cell"], 2)


class PathTest(unittest.TestCase):
    def test_path_prefers_roads_and_joins_ends(self):
        owner = [0] * GRID.size
        a, b = GRID.index(1, 1), GRID.index(8, 1)
        road = trade.road_graph({"road_classes": [{"id": "interstate"}, {"id": "major"}], "rail": [],
                                 "roads": [[min(u, v), max(u, v), 0, None]
                                           for u, v in zip(range(a, b), range(a + 1, b + 1))]})
        path = trade.shortest_path(GRID, owner, road, a, b)
        self.assertEqual(path, list(range(a, b + 1)))
        far = trade.shortest_path(GRID, owner, {}, GRID.index(0, 0), GRID.index(11, 9))
        self.assertEqual(far[0], GRID.index(0, 0))
        self.assertEqual(far[-1], GRID.index(11, 9))
        for u, v in zip(far, far[1:]):
            self.assertIn(v, GRID.neighbours(u))


    def test_network_only_and_foreign_gap(self):
        a, b = GRID.index(1, 1), GRID.index(3, 1)
        owner = [0] * GRID.size
        owner[a + 1] = -2
        self.assertEqual(trade.shortest_path(GRID, owner, {}, a, b, network_only=True), [])
        self.assertNotIn(a + 1, trade.shortest_path(GRID, owner, {}, a, b))


class CheckTest(unittest.TestCase):
    def test_missing_is_note_good_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual({lv for lv, _ in trade.check(tmp)}, {"NOTE"})
        self.assertEqual({lv for lv, _ in trade.check(WEB_DATA)}, {"PASS"})

    def test_violations_fail(self):
        changes = (
            lambda d: d["routes"][0].__setitem__("dist_km", 1),
            lambda d: d["routes"][0]["path"].reverse(),
            lambda d: d["routes"][0].__setitem__("value_cny", 1),
            lambda d: d["zones"].pop(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            for change in changes:
                doc = json.loads((WEB_DATA / "trade.json").read_text(encoding="utf8"))
                change(doc)
                (Path(tmp) / "trade.json").write_text(json.dumps(doc), encoding="utf8")
                self.assertIn("FAIL", {lv for lv, _ in trade.check(tmp)})
