"""District specialization, public evidence and output validation."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import districts as D

OWNS = [1, 2, 3, 5]


NATIONAL = {"C": 20000, "B": 1000, "J": 1000, "A": 78000}
CITY = {"id": "A", "seat_type": "prefecture", "capital": False}


class RuleTest(unittest.TestCase):
    def test_lq_compares_same_disclosed_sections(self):
        dl, top, total = D.evaluate({"C": 1000, "B": 0, "J": 1000, "A": 0}, NATIONAL, {})
        finance = next(d for d in dl if d["id"] == "commercial_hub")
        self.assertEqual(total, 2000)
        self.assertEqual(finance["lq"], 50)
        self.assertEqual(top[0]["naics"], "J")
        partial, _, _ = D.evaluate({"C": 9000, "J": 1000}, NATIONAL, {})
        self.assertNotIn("industrial_zone", [d["id"] for d in partial])
        self.assertAlmostEqual(partial[0]["lq"], 2.1)

    def test_evidence_only_districts_keep_unknown_jobs_null(self):
        fact = {"city_id": "A", "district_id": "encampment", "source": "文保", "evidence": "古关"}
        dl, _, _ = D.evaluate({"A": 3000}, NATIONAL, {"encampment": fact})
        self.assertEqual(dl[0]["evidence"], fact)
        self.assertIsNone(dl[0]["lq"])
        self.assertIsNone(dl[0]["emp"])
        self.assertEqual(D.badge_for(dl, CITY)["label"], "雄关重镇")

    def test_capital_badge_requires_administrative_evidence(self):
        fact = {"city_id": "110000", "district_id": "government_plaza", "source": "民政", "evidence": "首都"}
        dl, _, _ = D.evaluate({"A": 3000}, NATIONAL, {"government_plaza": fact})
        self.assertEqual(D.badge_for(dl, {**CITY, "capital": True})["label"], "首都")
        self.assertIsNone(D.badge_for([], CITY))


class CheckTest(unittest.TestCase):
    def doc(self):
        dl, top, total = D.evaluate({"A": 1000, "C": 9000, "B": 0, "J": 1000}, NATIONAL, {})
        return {"version": 1, "vintage": "七普", "year": 2020, "sources": ["cn_economy"], "rule": {"text": D.RULE_TEXT},
                "catalog": D.CATALOG, "industries": {k: {"title": k} for k in NATIONAL},
                "national": {"emp": 100000, "avg_pay": None},
                "cities": {"A": {"emp": total, "avg_pay": None, "counties": [1, 1], "top": top,
                                 "districts": dl, "badge": D.badge_for(dl, CITY)}, "B": None}, "counties": {}}

    def run_check(self, doc, cities=None):
        with tempfile.TemporaryDirectory() as tmp:
            if doc is not None:
                (Path(tmp) / "districts.json").write_text(json.dumps(doc))
            if cities is not None:
                (Path(tmp) / "cities.json").write_text(json.dumps(cities))
            return D.check(Path(tmp))

    def test_missing_file_is_a_note(self):
        self.assertEqual([lv for lv, _ in self.run_check(None)], ["NOTE"])

    def test_valid(self):
        lines = self.run_check(self.doc(), [{"id": "A"}, {"id": "B"}])
        self.assertFalse([m for lv, m in lines if lv == "FAIL"], lines)

    def test_violations(self):
        cases = {
            "badge": lambda d: d["cities"]["A"].update(badge=None),
            "badge district": lambda d: d["cities"]["A"]["badge"].update(district="spaceport"),
            "ipeds badge": lambda d: d["cities"]["A"].update(badge={"district": "campus", "basis": "ipeds"}),
            "lower_bound": lambda d: d["cities"]["A"]["districts"][0].update(lower_bound=False, suppressed=3),
            "unknown": lambda d: d["cities"]["A"]["districts"].append({"id": "spaceport", "emp": 1}),
            "catalog": lambda d: d["catalog"].pop(),
            "top": lambda d: d["cities"]["A"]["top"].append({"naics": "9999"}),
        }
        for what, change in cases.items():
            d = self.doc()
            change(d)
            with self.subTest(what=what):
                self.assertTrue(any(lv == "FAIL" for lv, _ in self.run_check(d)), what)
        self.assertTrue(any(lv == "FAIL" for lv, _ in self.run_check(self.doc(), [{"id": "A"}, {"id": "C"}])))
