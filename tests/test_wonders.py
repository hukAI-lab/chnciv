"""Wonders placement and validation."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import wonders
from pipeline.core.paths import WEB_DATA
from pipeline.sources import nps


class ParkRulesTest(unittest.TestCase):
    def test_unit_type_normalisation(self):
        self.assertEqual(nps.unit_type("National Parks"), "National Park")
        self.assertEqual(nps.unit_type("Parkways"), "Parkway")
        self.assertEqual(nps.unit_type("National Recreation Areas"), "National Recreation Area")
        self.assertEqual(nps.unit_type("National Park"), "National Park")


class WondersCheckTest(unittest.TestCase):
    def test_missing_file_is_a_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual({lv for lv, _ in wonders.check(tmp)}, {"NOTE"})

    def test_valid_file_passes(self):
        self.assertEqual({lv for lv, _ in wonders.check(WEB_DATA)}, {"PASS"})

    def test_violations_fail(self):
        changes = (
            lambda rows: rows.pop(),
            lambda rows: rows[1].__setitem__("id", rows[0]["id"]),
            lambda rows: rows[0].__setitem__("cells", []),
            lambda rows: rows[0].__setitem__("rank", 42),
        )
        with tempfile.TemporaryDirectory() as tmp:
            for change in changes:
                doc = json.loads((WEB_DATA / "wonders.json").read_text(encoding="utf8"))
                change(doc["wonders"])
                (Path(tmp) / "wonders.json").write_text(json.dumps(doc), encoding="utf8")
                self.assertIn("FAIL", {lv for lv, _ in wonders.check(tmp)})
