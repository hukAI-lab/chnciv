"""Historical layer and standalone geometry/source helpers."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pipeline.build import military
from pipeline.sources import dmdc, mirta

from pipeline.core.paths import WEB_DATA


def square(lon0, lat0, size):
    return [[lon0, lat0], [lon0 + size, lat0], [lon0 + size, lat0 + size], [lon0, lat0 + size], [lon0, lat0]]


class GeometryHelpersTest(unittest.TestCase):
    def test_polygon_area_is_equal_area_and_subtracts_holes(self):
        one = mirta.polygon_area_km2({"type": "Polygon", "coordinates": [square(-100, 40, 1)]})
        self.assertAlmostEqual(one, 111.2 * 111.2 * 0.7604, delta=one * 0.01)  # ~1° x 1° at 40.5°N
        holed = mirta.polygon_area_km2({"type": "Polygon", "coordinates": [square(-100, 40, 1), square(-99.75, 40.25, 0.5)]})
        self.assertAlmostEqual(holed, one * 0.75, delta=one * 0.01)
        multi = mirta.polygon_area_km2({"type": "MultiPolygon", "coordinates": [[square(-100, 40, 1)], [square(-90, 40, 1)]]})
        self.assertAlmostEqual(multi, 2 * one, delta=one * 0.02)
        self.assertIsNone(mirta.polygon_area_km2(None))

    def test_simplify_drops_collinear_points_and_tiny_rings(self):
        ring = [[0, 0], [0.5, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
        rings = mirta.simplify_rings({"type": "Polygon", "coordinates": [ring, square(5, 5, 0.0001)]}, tol=0.01)
        self.assertEqual(len(rings), 1)
        self.assertNotIn([0.5, 0], rings[0])

    def test_component_codes_from_both_layers(self):
        self.assertEqual(mirta.component_id("usa"), "army")
        self.assertEqual(mirta.component_id("USA"), "army")
        self.assertEqual(mirta.component_id("armyNationalGuard"), "army_guard")
        self.assertEqual(mirta.component_id("Army National Guard"), "army_guard")
        self.assertEqual(mirta.component_id("WHS"), "other")

    def test_dmdc_quarters_newest_first_and_only_past(self):
        q = dmdc._quarters(date(2026, 11, 25))
        self.assertEqual(q[:3], ["2609", "2606", "2603"])
        self.assertEqual(dmdc._quarters(date(2026, 9, 10))[0], "2606")

class HistoricalCitiesTest(unittest.TestCase):
    def test_tier_from_historical_sites(self):
        out = military.city_sites([
            {"id": "a", "cbsa": "130300", "tier": "base", "component": "army"},
            {"id": "b", "cbsa": "130300", "tier": "major", "component": "army"},
            {"id": "c", "cbsa": "130300", "tier": "base", "component": "navy"},
            {"id": "d", "cbsa": "130400", "tier": "site", "component": "other"},
            {"id": "e", "cbsa": None, "tier": "major", "component": "army"},
        ])
        self.assertEqual(out["130300"]["tier"], "fortress")
        self.assertEqual(out["130300"]["installations"], ["a", "b", "c"])
        self.assertTrue(out["130300"]["naval"])
        self.assertEqual(out["130400"]["tier"], "garrison")
        self.assertIsNone(out["130300"]["armed_forces"])
        self.assertNotIn(None, out)

    def test_projected_area_subtracts_holes(self):
        self.assertEqual(military.projected_area([square(0, 0, 10), square(2, 2, 2), square(20, 20, 3)]), 105)


class MilitaryCheckTest(unittest.TestCase):
    def test_missing_file_is_a_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual({lv for lv, _ in military.check(tmp)}, {"NOTE"})

    def test_valid_file_passes(self):
        self.assertEqual({lv for lv, _ in military.check(WEB_DATA)}, {"PASS"})

    def test_violations_fail(self):
        changes = (
            lambda d: d["installations"][0].__setitem__("source", "unknown"),
            lambda d: d["installations"][0].__setitem__("status", "act"),
            lambda d: d["ranges"][0].__setitem__("cells", []),
            lambda d: d["national"].__setitem__("personnel", {"total": 1}),
        )
        with tempfile.TemporaryDirectory() as tmp:
            for change in changes:
                doc = json.loads((WEB_DATA / "military.json").read_text(encoding="utf8"))
                change(doc)
                (Path(tmp) / "military.json").write_text(json.dumps(doc), encoding="utf8")
                self.assertIn("FAIL", {lv for lv, _ in military.check(tmp)})
