"""citizens builder: published counts, largest-remainder figures, null rows, specialists and its check()."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import citizens as C


def rec(scale=1):
    return {name: {g["key"]: (i + 1) * scale for i, g in enumerate(groups)}
            for name, groups in C.GROUPS.items() if name != "commute"}


class LargestRemainderTest(unittest.TestCase):
    def test_sums_exactly(self):
        for vals in ({"a": 1, "b": 1, "c": 1}, {"a": 0.2, "b": 0.3, "c": 99.5}, {"a": 7, "b": 0, "c": 13}):
            for n in (1, 10, 20):
                self.assertEqual(sum(C.largest_remainder(vals, n).values()), n)

    def test_proportional_and_deterministic(self):
        self.assertEqual(C.largest_remainder({"a": 50, "b": 30, "c": 20}, 10), {"a": 5, "b": 3, "c": 2})
        # three equal remainders, one seat: the earliest key wins
        self.assertEqual(C.largest_remainder({"a": 1, "b": 1, "c": 1}, 1), {"a": 1, "b": 0, "c": 0})

    def test_zero_and_negative(self):
        self.assertEqual(C.largest_remainder({"a": 0, "b": 0}, 10), {"a": 0, "b": 0})
        self.assertEqual(C.largest_remainder({"a": -5, "b": 5}, 4), {"a": 0, "b": 4})


class RowTest(unittest.TestCase):
    def test_counts_and_figures(self):
        for name, n in (("workforce", 20), ("age", 10)):
            row = C.row(rec(), name)
            self.assertEqual(sum(row["counts"].values()), row["total"])
            self.assertEqual(sum(row["figures"].values()), n)

    def test_education_and_origin_denominators(self):
        edu = C.row(rec(), "education")
        self.assertAlmostEqual(edu["bachelors_plus"], 9 / 15)
        nat = C.row(rec(), "nativity")
        self.assertIsNone(nat["counts"]["native_abroad"])
        self.assertAlmostEqual(nat["foreign_born"], 4 / 7, places=4)

    def test_missing_table_or_group_is_null(self):
        r = rec()
        del r["workforce"]["farmer"]
        full = C.full_row(r, None, True)
        self.assertIsNone(full["workforce"])
        self.assertIsNone(full["commute"])
        self.assertIsNotNone(full["age"])
        self.assertIsNone(C.full_row({}, None, True))

    def test_specialists(self):
        local = rec()
        local["workforce"].update(engineer=80, maker=0)
        row = C.full_row(local, C.full_row(rec(), None, True), True)
        self.assertEqual(row["specialists"][0]["key"], "engineer")
        self.assertIn("maker", [s["key"] for s in row["specialists"] if s["ratio"] <= C.SPECIALIST_LOW])


class CheckTest(unittest.TestCase):
    def doc(self):
        nat = C.full_row(rec(), None, True)
        nat.pop("reliable")
        groups = C.GROUPS
        return {"version": 1, "vintage": "七普", "year": 2020, "sources": ["cn_census"],
                "figures": dict(C.FIGURES), "groups": groups, "national": nat,
                "cities": {"1": C.full_row(rec(2), nat, True), "2": None}}

    def run_check(self, doc, cities=None):
        with tempfile.TemporaryDirectory() as tmp:
            if doc is not None:
                (Path(tmp) / "citizens.json").write_text(json.dumps(doc))
            if cities is not None:
                (Path(tmp) / "cities.json").write_text(json.dumps(cities))
            return C.check(Path(tmp))

    def test_missing_file_is_a_note(self):
        self.assertEqual([lv for lv, _ in self.run_check(None)], ["NOTE"])

    def test_valid(self):
        lines = self.run_check(self.doc(), [{"id": "1"}, {"id": "2"}])
        self.assertFalse([m for lv, m in lines if lv == "FAIL"], lines)

    def test_violations(self):
        d = self.doc()
        d["cities"]["1"]["workforce"]["figures"]["engineer"] += 1
        self.assertTrue(any(lv == "FAIL" for lv, _ in self.run_check(d)))
        d = self.doc()
        self.assertTrue(any(lv == "FAIL" for lv, _ in self.run_check(d, [{"id": "1"}, {"id": "3"}])))
        d = self.doc()
        d["groups"]["age"].pop()
        self.assertTrue(any(lv == "FAIL" for lv, _ in self.run_check(d)))


if __name__ == "__main__":
    unittest.main()
