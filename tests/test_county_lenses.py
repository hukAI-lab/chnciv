"""County metrics, local hazards and statistical lens contracts."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import counties, disasters, lenses
from pipeline.sources import noaa_billion, openfema
from pipeline.core.paths import WEB_DATA


class CountyMetricsTest(unittest.TestCase):
    def test_missing_or_zero_denominator(self):
        self.assertIsNone(counties.divide(None, 10))
        self.assertIsNone(counties.divide(5, 0))
        self.assertEqual(counties.divide(0, 10), 0)

    def test_amenities_direction_center_and_missing(self):
        rows = [dict(zip(("beds_per_1000", "green_m2_per_person", "pm25"), vals))
                for vals in ((3, 8, 10), (1, 2, 30), (None, None, None))]
        counties.amenities(rows)
        self.assertEqual([r["amenities"] for r in rows], [110, 90, None])


class DeclarationsTest(unittest.TestCase):
    def test_page_url_filters_dr_without_biological(self):
        url = openfema.page_url(20000)
        self.assertIn("declarationType%20eq%20'DR'", url)
        self.assertIn("incidentType%20ne%20'Biological'", url)
        self.assertIn("$skip=20000", url)
        self.assertIn("$orderby=id", url)


class NoaaTest(unittest.TestCase):
    def test_title_lines_are_skipped(self):
        text = "1980-2024 Billion-Dollar Disasters Cost (in $Millions)\nstate,\"drought\"\nTX,12.5\n"
        self.assertEqual(noaa_billion._table(text, "state"), [{"state": "TX", "drought": "12.5"}])


class ChecksTest(unittest.TestCase):
    def test_missing_outputs_are_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual({lv for lv, _ in disasters.check(tmp)}, {"NOTE"})
            self.assertEqual({lv for lv, _ in lenses.check(tmp)}, {"NOTE"})
            (Path(tmp) / "lenses.json").write_text(json.dumps({"vintage": "x", "groups": [], "lenses": []}))
            self.assertEqual({lv for lv, _ in lenses.check(tmp)}, {"FAIL"})

    def test_valid_hazards_pass(self):
        self.assertEqual({lv for lv, _ in disasters.check(WEB_DATA)}, {"PASS"})

    def check_bad_county(self, column, value):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            doc = json.loads((WEB_DATA / "disasters.json").read_text(encoding="utf8"))
            doc["fema"]["counties"]["rows"][0][column] = value
            (web / "disasters.json").write_text(json.dumps(doc), encoding="utf8")
            (web / "world.json").write_bytes((WEB_DATA / "world.json").read_bytes())
            self.assertIn("FAIL", {lv for lv, _ in disasters.check(web)})

    def test_county_total_must_match_the_event_records(self):
        self.check_bad_county(1, 10000)

    def test_wrong_county_order_fails(self):
        self.check_bad_county(0, "110102")


class ContractTest(unittest.TestCase):
    """The faith, wellbeing, disaster and veteran lenses in the built file (skipped when web/data has not been built with them)."""

    def test_built_lenses(self):
        path = Path(__file__).resolve().parents[1] / "web" / "data" / "lenses.json"
        by_id = {l["id"]: l for l in json.loads(path.read_text())["lenses"]}
        self.assertEqual(len(by_id), 19)
        self.assertEqual(len(by_id["faith_tradition"]["categories"]), 13)
        self.assertIn("十万人", by_id["faith"]["unit"])
        self.assertEqual(by_id["faith_tradition"]["format"], "category")
        for lid in ("faith", "faith_tradition", "amenities", "disasters"):
            self.assertTrue(by_id[lid].get("note"), lid)
        self.assertTrue(all(v is None or 0 <= v <= 1 for v in by_id["veterans"]["values"]))
        self.assertTrue(all(v is None or isinstance(v, int) for v in by_id["disasters"]["values"]))


if __name__ == "__main__":
    unittest.main()
