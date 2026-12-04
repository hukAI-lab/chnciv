"""Phase 3 checks against the shipped China datasets and event-summing rules."""

import json
import unittest
from collections import Counter

from pipeline.build.disasters import county_event_counts
from pipeline.build.trade import road_graph
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import WEB_DATA


def read(name):
    return json.loads((WEB_DATA / f"{name}.json").read_text(encoding="utf-8"))


class ChinaLayersTest(unittest.TestCase):
    def test_all_resource_types_and_provincial_mapped_capacity(self):
        resources = read("resources")
        ids = ("nuclear hydro coal_mine gold copper iron silver platinum molybdenum lead_zinc rare_earths uranium "
               "coal_plant gas_plant geothermal pumped_storage wind solar battery oil gas").split()
        self.assertEqual([t["id"] for t in resources["types"]], ids)
        counts = Counter(r["type"] for r in resources["items"])
        self.assertEqual(set(counts), set(ids))
        self.assertEqual(counts["nuclear"], 15)
        self.assertEqual(counts["battery"], 18)
        self.assertEqual(sum(len(r["source_ids"]) for r in resources["items"] if r["type"] in ids[2:12] + ids[-2:]), 140)
        for k in ("oil", "gas"):
            self.assertIsNone(resources["summary"]["national"][k]["value"])
        for state in read("states"):
            stats = resources["summary"]["states"].get(state["abbr"], {})
            capacity = {t: r["value"] for t, r in stats.items() if r["unit"] == "MW"}
            if not capacity:
                self.assertIsNone(state["energy"])
                continue
            self.assertEqual(state["energy"]["by_type"], capacity)
            self.assertAlmostEqual(state["energy"]["total"], sum(capacity.values()))

    def test_wonders_keep_all_universities_and_protected_areas(self):
        rows = read("wonders")["wonders"]
        self.assertEqual(len({r["id"] for r in rows}), 55)
        self.assertEqual(Counter(r["rule"] for r in rows), {
            "national_park": 15, "park_unit": 5, "research_university": 20, "landmark": 15})
        universities = {r["name"] for r in rows if r["rule"] == "research_university"}
        self.assertTrue({"北京航空航天大学", "北京理工大学", "同济大学", "香港大学", "台湾大学"} <= universities)
        self.assertEqual(sum(bool(r["cells"]) for r in rows), 20)
        self.assertGreater(len(next(r["cells"] for r in rows if r["id"] == "np_sanjiangyuan")), 100)

    def test_historic_passes_only_and_city_tiers_match_districts(self):
        doc = read("military")
        self.assertEqual(doc["title"], "历代雄关与边防古迹")
        self.assertEqual(doc["sources"], ["cn_history"])
        self.assertEqual(Counter(r["component"] for r in doc["installations"]),
                         {"army": 32, "marines": 30, "navy": 26, "air_force": 28, "army_guard": 30, "other": 30})
        self.assertEqual(len(doc["ranges"]), 12)
        known = {"unesco_great_wall", "unesco_silk_road", "unesco_whc", "ncha_national_heritage",
                 "ncha_historic_records", "tw_national_monument"}
        for row in doc["installations"] + doc["ranges"]:
            self.assertIn(row["source"], known)
            self.assertTrue(row["period"])
            self.assertNotRegex(row["name"], r"现役|军事基地|导弹阵地|军用机场|核武")
        for row in doc["installations"]:
            self.assertIsNone(row["status"])
        for row in doc["states"].values():
            self.assertIsNone(row["personnel"])
            self.assertIsNone(row["spending"])
        self.assertEqual(sum(row["historic_cities"] is None for row in doc["states"].values()), 3)
        districts = read("districts")["cities"]
        for cid, row in doc["cities"].items():
            award = next(d for d in districts[cid]["districts"] if d["id"] == "encampment")
            self.assertEqual(award["tier"], row["tier"])

    def test_event_count_deduplicates_pairs_and_keeps_true_zeroes(self):
        events = {"a": {"type": "flood", "date": "2012-07-21"}, "b": {"type": "other", "date": "2021-05-22"}}
        affected = [{"event_id": e, "geoid": g} for e, g in (
            ("a", "110105"), ("b", "110105"), ("a", "110105"), ("b", "110106"))]
        result, by_event = county_event_counts(events, affected, ["110101", "110105", "110106"])
        self.assertEqual(by_event, {"a": ["110105"], "b": ["110105", "110106"]})
        self.assertEqual(result["110105"]["total"], 2)
        self.assertEqual(result["110105"]["flood"], 1)
        self.assertEqual(result["110105"]["last_date"], "2021-05-22")
        self.assertEqual(result["110101"]["total"], 0)
        self.assertIsNone(result["110101"]["last_date"])

    def test_shipped_disaster_details_counties_and_lens_agree(self):
        disasters = read("disasters")
        fema = disasters["fema"]
        self.assertIsNone(disasters["noaa"]["national"])
        events = fema["events"]
        self.assertEqual(len({e["event_id"] for e in events}), 1149)
        self.assertEqual(Counter(e["type"] for e in events),
                         {"other": 905, "hurricane": 218, "flood": 18, "fire": 4, "winter": 2, "severe_storm": 2})
        pairs = [(e["event_id"], g) for e in events for g in e["counties"]]
        self.assertEqual(len(pairs), 11771)
        self.assertEqual(len(set(pairs)), 11771)
        counts = Counter(g for _, g in pairs)
        self.assertEqual(len(counts), 1836)
        expected = {row[0]: row[1] for row in fema["counties"]["rows"]}
        self.assertEqual(expected, {g: counts[g] for g in expected})
        county_doc = read("counties")
        geoid_idx, disaster_idx = (county_doc["columns"].index(k) for k in ("geoid", "disasters"))
        self.assertEqual(expected, {r[geoid_idx]: r[disaster_idx] for r in county_doc["rows"]})
        w = read("world")
        lens = next(l for l in read("lenses")["lenses"] if l["id"] == "disasters")
        self.assertEqual(lens["values"], [expected[w["counties"][k]["geoid"]] if o >= 0 else None
                                         for k, o in zip(w["county"], w["owner"])])

    def test_transport_routes_and_eager_utf8_byte_caps(self):
        for name in ("infrastructure", "military", "wonders", "trade"):
            with self.subTest(name=name):
                data = (WEB_DATA / f"{name}.json").read_bytes()
                self.assertLessEqual(len(data), 300_000)
                self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
                json.loads(data.decode("utf-8"))
        infra = read("infrastructure")
        self.assertEqual((len(infra["ports"]), len(infra["airports"])), (40, 108))
        self.assertIn("EHU", {a["id"] for a in infra["airports"]})
        trade = read("trade")
        self.assertEqual(len(trade["zones"]), 34)
        self.assertEqual(len(trade["routes"]), 40)
        self.assertEqual(trade["routes"][0]["value_cny"], 1_850_000_000_000)
        world = read("world")
        grid = HexGrid(**world["grid"])
        graph = road_graph(infra)
        for r in trade["routes"]:
            steps = list(zip(r["path"], r["path"][1:]))
            self.assertTrue(all(v in grid.neighbours(u) for u, v in steps))
            self.assertEqual(r["bridged"], any(tuple(sorted((u, v))) not in graph for u, v in steps))
            self.assertIsNone(r["value_musd"])

    def test_catalog_registers_exactly_sixteen_phase3_files(self):
        files = [f["file"].removeprefix("data/raw_cn/") for source in read("sources") for f in source["files"]
                 if source["id"] in {"cn_energy", "cn_transport", "cn_history", "cn_hazards"}]
        expected = {
            "energy/plants.csv", "energy/minerals.csv", "transport/roads.geojson", "transport/rail.geojson",
            "transport/ports.csv", "transport/airports.csv", "transport/zones.csv", "transport/freight.csv",
            "history/wonders.csv", "history/protected_areas.geojson", "history/sites.csv", "history/ranges.geojson",
            "history/province_totals.csv", "hazards/events.csv", "hazards/affected_counties.csv", "hazards/county_counts.csv",
        }
        self.assertEqual(set(files), expected)
        self.assertEqual(len(files), 16)
