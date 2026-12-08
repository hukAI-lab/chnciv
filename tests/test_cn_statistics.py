"""Phase 2 regressions on the shipped data, runnable without the ignored raw directory."""
import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pipeline.core.paths import WEB_DATA
from pipeline.sources._local import csv_rows


def read(name):
    return json.loads((WEB_DATA / (name + ".json")).read_text(encoding="utf8"))


class LocalCsvTest(unittest.TestCase):
    def test_codes_blanks_zero_and_unicode(self):
        with TemporaryDirectory() as tmp, patch("pipeline.sources._local.RAW_CN", Path(tmp)):
            (Path(tmp) / "a.csv").write_text("code,workers,pct,name\n000000,0,,全国\n110000,,0,北京\n", encoding="utf8")
            rows = list(csv_rows("a.csv", integers="workers", decimals="pct"))
        self.assertEqual(rows, [{"code": "000000", "workers": 0, "pct": None, "name": "全国"},
                                {"code": "110000", "workers": None, "pct": 0.0, "name": "北京"}])


class ChineseStatisticsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cities = {r["id"]: r for r in read("cities")}
        cls.world = read("world")
        doc = read("counties")
        cls.rows = {r[0]: dict(zip(doc["columns"], r)) for r in doc["rows"]}
        cls.lenses = {l["id"]: l for l in read("lenses")["lenses"]}

    def test_membership_and_county_alignment(self):
        self.assertEqual(len(self.cities), 339)
        self.assertEqual([k for k, c in self.cities.items() if c["capital"]], ["110000"])
        self.assertEqual(list(self.rows), [c["geoid"] for c in self.world["counties"]])
        self.assertTrue(all("city" in c for c in self.world["counties"]))
        self.assertEqual(self.cities["710000"]["counties"], ["710000"])
        mapping = {g: k for k, c in self.cities.items() for g in c["counties"]}
        self.assertEqual(len(mapping), 2843)
        self.assertEqual(sum(len(c["counties"]) for c in self.cities.values()), len(mapping))
        self.assertTrue(all(row["cbsa"] == mapping.get(g) for g, row in self.rows.items()))

    def test_census_denominators_and_nulls(self):
        dongcheng = self.rows["110101"]
        self.assertAlmostEqual(dongcheng["density"], 708829 / 41.77)
        self.assertAlmostEqual(dongcheng["veterans_pct"], 40970 / 708829)
        self.assertAlmostEqual(dongcheng["bachelors"], .4563)
        self.assertAlmostEqual(dongcheng["foreign_born"], .3269)
        self.assertAlmostEqual(dongcheng["faith"], (37 + 56) * 100000 / 708829)
        self.assertEqual(sum(r["population"] is None for r in self.rows.values()), 5)
        self.assertEqual(self.rows["330102"]["population"], 1_323_467)
        self.assertEqual(self.rows["330113"]["population"], 1_175_841)
        self.assertEqual(self.rows["330114"]["population"], 769_150)
        self.assertAlmostEqual(self.rows["330113"]["density"], 1_175_841 / 283.13)
        self.assertEqual(sum(r["population"] or 0 for g, r in self.rows.items() if g.startswith("3301")), 11_936_010)
        self.assertIsNone(self.rows["710000"]["veterans_pct"])
        self.assertEqual(dongcheng["disasters"], 0)
        self.assertEqual(self.rows["710000"]["disasters"], 155)

    def test_sparse_commute_and_provincial_fallback(self):
        measured = [r for r in self.rows.values() if r["commute"] is not None]
        self.assertEqual(len({r["cbsa"] for r in measured}), 45)
        self.assertEqual(len(measured), 505)
        self.assertEqual(self.rows["110101"]["commute"], 46)
        self.assertIsNone(self.rows["710000"]["commute"])
        rows = list(self.rows.values())
        for i, value in enumerate(self.lenses["commute"]["values"]):
            k = self.world["county"][i]
            self.assertEqual(value, rows[k]["commute"] if k >= 0 else None)
        shenzhen = self.rows[self.cities["440300"]["counties"][0]]
        self.assertEqual(shenzhen["income"], 81123)
        self.assertIsNotNone(shenzhen["poverty"])  # no urban/rural pair in Shenzhen's city row
        self.assertEqual(self.rows["110101"]["poverty"], 92464 / 39856)
        self.assertIsNone(self.rows["710000"]["income"])
        self.assertIsNone(self.rows["710000"]["uninsured"])

    def test_all_lens_domains_and_categories(self):
        self.assertEqual(len(self.lenses), 19)
        for lens in self.lenses.values():
            values = [v for v in lens["values"] if v is not None]
            self.assertTrue(values, lens["id"])
            self.assertLess(*lens["domain"])
            if lens["format"] == "pct":
                self.assertGreaterEqual(min(values), 0)
                self.assertLessEqual(max(values), 1)
        dialect = self.lenses["faith_tradition"]
        self.assertEqual(len(dialect["categories"]), 13)
        self.assertEqual(set(r["faith_tradition"] for r in self.rows.values()), {c["id"] for c in dialect["categories"]})
        self.assertEqual(set(dialect["values"]) - {None}, set(range(13)))

    def test_neighbouring_mainland_observations_do_not_fill_sar_hexes(self):
        for i, owner in enumerate(self.world["owner"]):
            if owner < 0:
                continue
            province = self.world["states"][owner]["fips"]
            if province in ("81", "82"):
                self.assertIsNone(self.lenses["income"]["values"][i])
                self.assertIsNone(self.lenses["veterans"]["values"][i])
                self.assertEqual(self.lenses["uninsured"]["values"][i], {"81": 4.89, "82": 2.59}[province])

    def test_city_years_and_national_jobs(self):
        years = Counter(c["gdp_year"] for c in self.cities.values())
        self.assertEqual(years, {2025: 339})
        self.assertEqual(Counter(tuple(c["growth_years"]) for c in self.cities.values()),
                         {(2020, 2025): 325, (2020, 2024): 6, (2010, 2020): 8})
        self.assertTrue(all(c["gdp"] == c["yields"]["gold"] > 0 for c in self.cities.values()))
        nat = read("nation")["nation"]
        self.assertEqual(nat["yields"]["production"], 5707134 + 116687963 + 5685163 + 73711937)
        self.assertEqual(nat["yields"]["science"], 11078539 + 8256870)
        self.assertEqual(nat["yields"]["culture"], 26988520 + 4666186)
        self.assertIsNone(nat["jobs"]["wholesale"])
        self.assertEqual(sum(v for v in nat["jobs"].values() if v is not None), nat["employed"])
        self.assertIsNone(self.cities["810000"]["yields"]["food"])

    def test_city_view_and_historical_evidence(self):
        citizens, districts = read("citizens"), read("districts")
        self.assertEqual(set(citizens["cities"]), set(self.cities))
        self.assertEqual({k for k, v in citizens["cities"].items() if v is None}, {"710000", "810000", "820000"})
        self.assertTrue(all(r["commute"] is None for r in citizens["cities"].values() if r))
        self.assertEqual(districts["cities"]["110000"]["badge"]["label"], "首都")
        awarded = [d for row in districts["cities"].values() for d in row["districts"]]
        self.assertEqual({d["id"] for d in awarded}, {d["id"] for d in districts["catalog"]})
        self.assertEqual(sum(d["via"] == "evidence" and d["evidence"]["source"] != "cn_history" for d in awarded), 159)
        for d in awarded:
            if d["id"] == "encampment":
                self.assertIn(d["evidence"]["unit"], {"national_heritage_fortress", "public_historic_site"})
                self.assertIsNone(d["emp"])

    def test_catalog_retains_phase2_inputs_and_search_aliases(self):
        paths = {f["file"].removeprefix("data/raw_cn/") for s in read("sources") for f in s["files"]
                 if s["id"] in {"cn_census", "cn_economy", "cn_culture"}}
        self.assertEqual(paths, {"census7/counties.csv", "census7/citizen_groups.csv", "econ/areas.csv",
                                 "econ/city_members.csv", "econ/county_income.csv", "econ/employment.csv",
                                 "econ/population_series.csv", "econ/hmt_gdp_fx.csv",
                                 "culture/county_culture.csv", "culture/living.csv", "culture/district_evidence.csv",
                                 "culture/search_aliases.csv"})
