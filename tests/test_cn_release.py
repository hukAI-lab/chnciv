"""Release checks against the checked-in China data and the generated deployment archive."""
import hashlib
import io
import json
import re
import struct
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from pipeline.core.paths import ROOT, WEB
from pipeline.package import cmd_package

DATA_NAMES = {
    "cities", "citizens", "counties", "disasters", "districts", "infrastructure", "lenses", "military",
    "nation", "resources", "sources", "states", "trade", "wonders", "world",
}
LEGACY_BRAND = re.compile(r"\busaciv\b|\bunited[- ]states\b|karpathy\.ai/usaciv|U\.S\. GDP|BLS QCEW|CDC PLACES|U\.S\. Religion Census", re.I)


class ChinaReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {
            name: json.loads((WEB / "data" / f"{name}.json").read_text(encoding="utf-8"))
            for name in DATA_NAMES
        }
        cls.bundle = ROOT / "chnciv.zip"
        if not cls.bundle.is_file():
            tmp = tempfile.TemporaryDirectory()
            cls.addClassCleanup(tmp.cleanup)
            output = Path(tmp.name)
            cmd_package(output)
            cls.bundle = output / cls.bundle.name

    def test_static_json_inventory_and_counts(self):
        self.assertEqual({p.stem for p in (WEB / "data").glob("*.json")}, DATA_NAMES)
        for name, doc in self.data.items():
            with self.subTest(name=name):
                self.assertTrue(doc)
        self.assertEqual(len(self.data["cities"]), 339)
        self.assertEqual(len(self.data["states"]), 34)
        self.assertEqual(len(self.data["counties"]["rows"]), 2875)
        self.assertEqual(len(self.data["lenses"]["lenses"]), 19)
        self.assertEqual(len(self.data["wonders"]["wonders"]), 55)
        self.assertEqual(len(self.data["military"]["installations"]), 176)
        self.assertEqual(len(self.data["military"]["ranges"]), 12)
        self.assertEqual(self.data["disasters"]["fema"]["national"]["total"], 1149)
        self.assertTrue(self.data["world"]["inset_scs"]["labels"])

    def test_cell_counties_urban_coverage(self):
        world = self.data["world"]
        cell_counties = world.get("cell_counties")
        self.assertIsInstance(cell_counties, dict)
        self.assertGreater(len(cell_counties), 500)
        owner = world["owner"]
        states = world["states"]
        counties = world["counties"]
        covered = {c for c in world["county"] if c >= 0}
        for cell_key, idxs in cell_counties.items():
            cell = int(cell_key)
            self.assertGreaterEqual(owner[cell], 0)
            st_fips = states[owner[cell]]["fips"]
            self.assertTrue(idxs)
            for k in idxs:
                self.assertTrue(0 <= k < len(counties))
                self.assertTrue(counties[k]["geoid"].startswith(st_fips))
                covered.add(k)
        self.assertGreaterEqual(len(covered), len(counties) - 5)
        cities = {c["name"]: c for c in self.data["cities"]}
        wuhan_main = {counties[k]["name"] for k in cell_counties[str(cities["武汉市"]["cell"])]}
        self.assertTrue({"江岸区", "江汉区", "硚口区", "汉阳区", "武昌区"} <= wuhan_main)
        wuhan_all = {
            counties[k]["name"]
            for cell in [cities["武汉市"]["cell"], *cities["武汉市"].get("footprint", [])]
            for k in cell_counties.get(str(cell), [world["county"][cell]])
            if k >= 0
        }
        self.assertTrue({"武昌区", "洪山区", "青山区", "江岸区", "蔡甸区", "江夏区"} <= wuhan_all)
        beijing_all = {
            counties[k]["name"]
            for cell in [cities["北京市"]["cell"], *cities["北京市"].get("footprint", [])]
            for k in cell_counties.get(str(cell), [world["county"][cell]])
            if k >= 0
        }
        self.assertTrue({"东城区", "西城区", "朝阳区", "海淀区"} <= beijing_all)

    def test_audit_batch_a_fixes(self):
        world = self.data["world"]
        # 1. All 58 inland lake hexes carry Simplified Chinese names (including Zhari Namco).
        lake_cells = [i for i, wt in enumerate(world["water"]) if wt == 3]
        lake_names = world.get("lake_names") or {}
        self.assertEqual(len(lake_names), len(lake_cells))
        self.assertTrue({"青海湖", "鄱阳湖", "太湖", "纳木错", "色林错", "洪泽湖", "呼伦湖", "扎日南木错"} <= set(lake_names.values()))
        # 2. Forced Diaoyu Islands representative land hexes carry honest null (never deep-trench negative elev).
        for i in range(len(world["owner"])):
            if world["owner"][i] >= 0 and world["elev"][i] is not None:
                self.assertGreaterEqual(world["elev"][i], -200)
        # 3. Zero English airport names and exact province/city attribution for border hubs & historic sites.
        infra = self.data["infrastructure"]
        self.assertFalse([a["name"] for a in infra["airports"] if re.search(r"[A-Za-z]{3,}", a["name"])])
        ap_by_id = {a["id"]: a for a in infra["airports"]}
        self.assertEqual((ap_by_id["SZX"]["state"], ap_by_id["SZX"]["city"]), ("粤", "深圳市"))
        self.assertEqual((ap_by_id["PKX"]["state"], ap_by_id["PKX"]["city"]), ("京", "北京市"))
        self.assertEqual((ap_by_id["ZUH"]["state"], ap_by_id["ZUH"]["city"]), ("粤", "珠海市"))
        self.assertEqual((ap_by_id["XUZ"]["state"], ap_by_id["XUZ"]["city"]), ("苏", "徐州市"))
        self.assertEqual((ap_by_id["MIG"]["name"], ap_by_id["MIG"]["city"]), ("绵阳南郊机场", "绵阳市"))
        port_by_id = {p["id"]: p for p in infra["ports"]}
        self.assertEqual((port_by_id["CNSZX"]["state"], port_by_id["CNSZX"]["cbsa"]), ("粤", "440300"))
        self.assertEqual((port_by_id["CNSZU"]["state"], port_by_id["CNSZU"]["cbsa"]), ("苏", "320500"))
        self.assertEqual((port_by_id["CNJJG"]["state"], port_by_id["CNJJG"]["cbsa"]), ("赣", "360400"))
        mil_by_name = {m["name"]: m for m in self.data["military"]["installations"]}
        self.assertEqual(mil_by_name["安阳殷墟（商代晚期都城）"]["state"], "豫")
        self.assertEqual(mil_by_name["深圳南头古城（岭南海防重镇）"]["state"], "粤")
        self.assertEqual(mil_by_name["潼关故城（关中东门户）"]["state"], "陕")
        # 4. All 339 cities, 34 provinces, and national GDP are unified to official 2025 figures.
        self.assertTrue(all(c.get("gdp_year") == 2025 for c in self.data["cities"]))
        self.assertTrue(all(s.get("gdp_year") == 2025 for s in self.data["states"]))
        cities_by_id = {c["id"]: c for c in self.data["cities"]}
        self.assertEqual(cities_by_id["310000"]["gdp"], 5_670_871_000_000)
        self.assertEqual(cities_by_id["460400"]["gdp"], 103_034_000_000)
        self.assertEqual(cities_by_id["654000"]["gdp"], 193_627_000_000)  # Yili direct (no Tacheng/Altay double count)
        self.assertEqual(self.data["nation"]["gdp_by_year"], {"2025": 140_187_900_000_000})
        self.assertEqual(self.data["nation"]["year"], 2025)
        self.assertEqual(self.data["nation"]["nation"]["gdp"], 140_187_900_000_000)
        self.assertEqual(self.data["nation"]["nation"]["gdp_year"], 2025)
        self.assertEqual(self.data["nation"]["nation"]["population"], 1_404_890_000)
        self.assertEqual(self.data["nation"]["nation"]["population_year"], 2025)
        self.assertTrue(all(s.get("population_year") == 2025 for s in self.data["states"]))
        self.assertEqual((cities_by_id["310000"]["population"], cities_by_id["310000"]["population_year"]), (24_854_100, 2025))
        self.assertEqual((cities_by_id["460400"]["population"], cities_by_id["460400"]["population_year"]), (1_028_700, 2025))
        self.assertEqual((cities_by_id["220500"]["population"], cities_by_id["220500"]["pop_series"]["2020"]), (1_147_000, 1_302_778))
        # 5. Second-auditor fixes: Jinshanling in Hebei/Chengde, no Qiongzhou road bridge, no air freight overcount,
        #    offshore oil/gas cbsa=None with Chinese unit, and restored Home key / Chinese cityView labels.
        self.assertEqual((mil_by_name["金山岭长城"]["state"], mil_by_name["金山岭长城"]["cbsa"], mil_by_name["金山岭长城"]["county"]), ("冀", "130800", "130824"))
        w_fips = [s["fips"] for s in world["states"]]
        for edge in infra["roads"]:
            a, b = edge[0], edge[1]
            if world["owner"][a] >= 0 and world["owner"][b] >= 0:
                self.assertNotEqual({w_fips[world["owner"][a]], w_fips[world["owner"][b]]}, {"44", "46"})
        for route in self.data["trade"]["routes"]:
            self.assertNotEqual(route["top_mode"], "air")
            self.assertEqual(route["modes"], {})
        oil_type = next(t for t in self.data["resources"]["types"] if t["id"] == "oil")
        self.assertEqual(oil_type["unit"], "平方公里")
        nanhai_e = next(it for it in self.data["resources"]["items"] if "oil_nanhai_e" in it["source_ids"])
        self.assertIsNone(nanhai_e["cbsa"])
        self.assertIn('"Home"', (WEB / "js/ext/advisors/index.js").read_text(encoding="utf-8"))
        self.assertNotIn('"住宅"', (WEB / "js/ext/advisors/index.js").read_text(encoding="utf-8"))
        self.assertIn("6 岁及以上", (WEB / "js/ext/cityView/citizens.js").read_text(encoding="utf-8"))
        self.assertIn("居民就业行业", (WEB / "js/ext/cityView/index.js").read_text(encoding="utf-8"))

    def test_pre_release_17_audit_fixes(self):
        import csv as _csv
        cities = {c["id"]: c for c in self.data["cities"]}
        states = {s["abbr"]: s for s in self.data["states"]}
        nation = self.data["nation"]
        # A1: Official 2024 year-end population for Guangzhou, Shenzhen, Quanzhou & recomputed Quanzhou CAGR / GDP per cap
        self.assertEqual(cities["440100"]["pop_series"]["2024"], 18_978_000)
        self.assertEqual(cities["440300"]["pop_series"]["2024"], 17_989_500)
        self.assertEqual(cities["350500"]["pop_series"]["2024"], 8_914_000)
        self.assertEqual(cities["350500"]["population"], 8_914_000)
        self.assertAlmostEqual(cities["350500"]["growth"], 0.003729, places=5)
        self.assertEqual(round(cities["350500"]["gdp"] / cities["350500"]["population"]), 154_570)
        # A2: Tonghua scope break at 2020, Danzhou 2010 aligned with Yangpu, and 43 partial-coverage cities annotated
        self.assertEqual(cities["220500"]["pop_meta"]["breaks"], [2020])
        self.assertEqual(cities["220500"]["growth_years"], [2020, 2025])
        self.assertEqual(cities["460400"]["pop_series"]["2010"], 932_362)
        cz_cities = self.data["citizens"]["cities"]
        partial_ids = {cid for cid, entry in cz_cities.items() if entry and (entry.get("coverage") or {}).get("partial")}
        self.assertEqual(len(partial_ids), 43)
        self.assertTrue({"371000", "220500", "610400", "130600", "330100", "220100"} <= partial_ids)
        self.assertNotIn("公主岭", cz_cities["220100"]["coverage"]["reason"])
        self.assertIn("未逐城核实", cz_cities["371000"]["coverage"]["reason"])
        # A3: HK/MO/TW 2024 & 2025 aligned comparable series and definitions
        hk_c, hk_s = cities["810000"], states["港"]
        self.assertEqual((hk_c["pop_series"]["2024"], hk_c["population"]), (7_500_600, 7_508_700))
        self.assertEqual(hk_s["population"], 7_508_700)
        self.assertEqual((cities["820000"]["pop_series"]["2024"], cities["820000"]["population"]), (688_300, 688_900))
        self.assertEqual((cities["710000"]["pop_series"]["2024"], cities["710000"]["population"]), (23_400_220, 23_299_132))
        comp = hk_c["pop_meta"]["components"]
        self.assertEqual((comp["usual_residents"], comp["mobile_residents"]), (7_242_100, 266_600))
        self.assertEqual(comp["usual_residents"] + comp["mobile_residents"], hk_c["population"])
        self.assertEqual(cities["710000"]["pop_meta"]["definition"], "户籍登记人口")
        self.assertEqual(cities["820000"]["pop_meta"]["definition"], "期末总人口")
        # A4: Same-year & 2020 census point-in-time national population denominators & HMT guards
        self.assertEqual(nation["census_pop_2020"], 1_411_778_724)
        self.assertEqual(nation["pop_by_year"]["2020"], 1_412_120_000)
        self.assertEqual(nation["pop_by_year"]["2025"], 1_404_890_000)
        self.assertIn("census_pop_2020", (WEB / "js/ext/cityView/screen.js").read_text(encoding="utf-8"))
        self.assertIn("census_pop_2020", (WEB / "js/ext/advisors/views/people.js").read_text(encoding="utf-8"))
        self.assertIn("census_pop_2020", (WEB / "js/ui/yieldReport.js").read_text(encoding="utf-8"))
        self.assertIn("HMT_IDS", (WEB / "js/ext/advisors/views/economy.js").read_text(encoding="utf-8"))
        self.assertIn("HMT_SUBS", (WEB / "js/ext/advisors/views/people.js").read_text(encoding="utf-8"))
        # A5: Raw-point provincial & city energy attribution (state_shares + cbsa_shares), MW conservation, offshore decoupling
        res = self.data["resources"]
        by_name = {it["name"]: it for it in res["items"]}
        self.assertEqual(by_name["Ningdong NGEI"]["state_shares"], {"宁": 520.0, "蒙": 300.0})
        self.assertEqual(by_name["Ningdong NGEI"]["cbsa_shares"], {"640100": 400.0, "150600": 300.0, "640300": 120.0})
        self.assertEqual(by_name["Saihanba"]["state_shares"], {"蒙": 432.8, "冀": 253.7})
        self.assertEqual(by_name["Saihanba"]["cbsa_shares"], {"150400": 432.8, "130800": 253.7})
        self.assertEqual(by_name["宁夏腾格里沙漠新能源光伏基地"]["state_shares"], {"蒙": 3000.0, "宁": 70.0})
        self.assertEqual(by_name["宁夏腾格里沙漠新能源光伏基地"]["cbsa_shares"], {"152900": 3000.0, "640500": 70.0})
        for it in res["items"]:
            if it.get("cbsa_shares"):
                self.assertAlmostEqual(sum(it["cbsa_shares"].values()), it["value"], places=3)
        mw_types = {t["id"] for t in res["types"] if t["unit"] == "MW"}
        nat_mw = sum(res["summary"]["national"].get(t, {}).get("value", 0) or 0 for t in mw_types)
        st_mw = sum(s["energy"]["total"] for s in self.data["states"] if s.get("energy"))
        self.assertAlmostEqual(nat_mw, st_mw, places=4)
        for sid in ("oil_bohai", "oil_nanhai_e", "oil_nanhai_w", "gas_shenhai1", "gas_donghai"):
            item = next(it for it in res["items"] if sid in it["source_ids"])
            self.assertIsNone(item["state"])
            self.assertIsNone(item["cbsa"])
            self.assertTrue(item.get("offshore"))
        self.assertEqual((by_name["Lamma Gas"]["state"], by_name["Lamma Gas"]["cbsa"]), ("港", "810000"))
        self.assertIn("!r.state && r.offshore", (WEB / "js/ext/advisors/views/energy.js").read_text(encoding="utf-8"))
        # B1–B3: Dynamic topbar year, official per-capita GDP vs estimate, explicit 2024 income/home years, Hotan gdp_note
        self.assertNotIn("2024 年", (WEB / "js/ui/topbar.js").read_text(encoding="utf-8"))
        self.assertNotIn(".replace(/20/g", (WEB / "js/ext/advisors/views/economy.js").read_text(encoding="utf-8"))
        self.assertEqual(nation["nation"]["gdp_per_capita_official"], 99_665)
        self.assertEqual(cities["440100"]["gdp_per_capita_official"], 168_279)
        self.assertEqual(cities["650500"]["gdp_per_capita_official"], 172_160)
        self.assertTrue(cities["653200"].get("gdp_note"))
        self.assertEqual(cities["450100"]["income_year"], 2024)
        self.assertEqual(cities["460100"]["income_year"], 2024)
        self.assertEqual(nation["nation"]["income_year"], 2024)
        self.assertEqual(nation["nation"]["home_year"], 2024)
        lenses_by_id = {l["id"]: l for l in self.data["lenses"]["lenses"]}
        self.assertNotIn("2021", lenses_by_id["income"]["note"])
        self.assertNotIn("2021", lenses_by_id["poverty"]["note"])
        # B4: Auditable HMT GDP FX conversions reproduce exact CNY totals
        fx = {r["area_code"]: r for r in nation["fx_conversions"]}
        self.assertEqual(round(fx["810000"]["local_amount"] * 1e6 / fx["810000"]["rate_value"]), cities["810000"]["gdp"])
        self.assertEqual(round(fx["820000"]["local_amount"] * 1e6 / fx["820000"]["rate_value"]), cities["820000"]["gdp"])
        self.assertEqual(round(fx["710000"]["local_amount"] * 1e6 * fx["710000"]["rate_value"]), cities["710000"]["gdp"])
        # B5–B8: County density bounds, ocean depth disabled, 58 lake hexes / 23 distinct lake names
        col = {k: i for i, k in enumerate(self.data["counties"]["columns"])}
        dens = [r[col["density"]] for r in self.data["counties"]["rows"] if r[col["density"]] and r[col["density"]] > 0]
        self.assertLess(min(dens), 0.1)
        self.assertGreater(max(dens), 100_000)
        self.assertNotIn("米深", (WEB / "js/ui/tooltip.js").read_text(encoding="utf-8"))
        lakes = self.data["world"]["lake_names"]
        self.assertEqual((len(lakes), len(set(lakes.values()))), (58, 23))
        # C1–C4: native_abroad missing (no structural zeros), Chinese area/density units, fullwidth parens, Huaibei precision
        cg_csv = ROOT / "data/raw_cn/census7/citizen_groups.csv"
        if cg_csv.is_file():
            with cg_csv.open(encoding="utf-8-sig") as f:
                bad_zeros = [r for r in _csv.DictReader(f) if r["group_key"] == "native_abroad" and r["count"] == "0"]
            self.assertEqual(bad_zeros, [])
        for f in self.data["counties"]["fields"]:
            self.assertNotIn("km²", f.get("unit") or "")
        for l in self.data["lenses"]["lenses"]:
            self.assertNotIn("km²", l.get("unit") or "")
        self.assertNotIn("指标（${list.length})", (WEB / "js/ext/advisors/views/explorer.js").read_text(encoding="utf-8"))
        self.assertEqual(cities["340600"]["gdp"], 141_915_000_000)
        dated = 0
        for src in self.data["sources"]:
            for entry in src["files"]:
                self.assertTrue(entry.get("url"))
                if entry.get("retrieved") is not None:
                    self.assertRegex(entry["retrieved"], r"^\d{4}-\d{2}-\d{2}$")
                    dated += 1
        self.assertEqual(dated, 6)

    def test_post_launch_9_ux_and_data_trust_fixes(self):
        counties = self.data["counties"]
        cols = {k: i for i, k in enumerate(counties["columns"])}
        rows_by_g = {r[cols["geoid"]]: (i, r) for i, r in enumerate(counties["rows"])}
        prov = counties["provenance"]
        cities = {c["id"]: c for c in self.data["cities"]}
        states = {s["fips"]: s for s in self.data["states"]}
        lenses = {l["id"]: l for l in self.data["lenses"]["lenses"]}

        # 1. Real county observations vs parent-level reference fallbacks
        self.assertEqual(prov["counts"]["income"]["county"], 16)
        self.assertEqual(prov["counts"]["home_value"]["county"], 0)
        self.assertEqual(prov["counts"]["broadband"]["county"], 0)
        self.assertEqual(prov["counts"]["commute"]["county"], 0)
        self.assertEqual(prov["counts"]["uninsured"]["county"], 0)
        self.assertEqual(prov["counts"]["amenities"]["county"], 0)
        dc_i, dc = rows_by_g["110101"]
        fs_i, fs = rows_by_g["110111"]
        gs_i, gs = rows_by_g["320508"]
        self.assertEqual((dc[cols["income"]], prov["levels"]["income"][dc_i]), (99_661, "c"))
        self.assertEqual((fs[cols["income"]], prov["levels"]["income"][fs_i]), (55_108, "c"))
        self.assertEqual(cities["110000"]["median_income"], 85_415)
        self.assertEqual((gs[cols["income"]], prov["levels"]["income"][gs_i]), (77_524, "m"))
        self.assertEqual((gs[cols["home_value"]], prov["levels"]["home_value"][gs_i]), (11_163.0, "p"))
        self.assertIn("obsTooltip", (WEB / "js/ext/advisors/core/data.js").read_text(encoding="utf-8"))
        self.assertIn("本区暂无数据", (WEB / "js/ext/cityView/screen.js").read_text(encoding="utf-8"))

        # 2. Hangzhou 2021 new-boundary census alignment, Guizhou direct provincial poverty, commute wording, Taiwan disasters, commerce labels
        hz_expected = {
            "330102": 1_323_467, "330105": 1_120_985, "330106": 1_112_992, "330108": 503_859,
            "330109": 2_011_699, "330110": 1_226_673, "330111": 832_017, "330112": 634_555,
            "330113": 1_175_841, "330114": 769_150, "330122": 453_106, "330127": 328_957, "330182": 442_709,
        }
        for g, expected_pop in hz_expected.items():
            self.assertEqual(rows_by_g[g][1][cols["population"]], expected_pop)
        self.assertEqual(sum(hz_expected.values()), 11_936_010)
        self.assertEqual(rows_by_g["330110"][1][cols["population"]] + rows_by_g["330113"][1][cols["population"]], 2_402_514)
        self.assertAlmostEqual(states["52"]["poverty"], 44558 / 15856, places=5)
        self.assertIn("2023 年观测", lenses["commute"]["description"])
        self.assertIn("2024 年报告", lenses["commute"]["description"])
        self.assertIn("所属城市平均", lenses["commute"]["description"])
        tw_i, _ = rows_by_g["710000"]
        self.assertEqual(prov["unit_level"].get("710000"), "province")
        self.assertEqual(prov["levels"]["disasters"][tw_i], "p")
        commerce_js = (WEB / "js/ext/advisors/views/commerce.js").read_text(encoding="utf-8")
        self.assertIn("按主导方式归类", commerce_js)
        self.assertIn("锚点直线距离", commerce_js)

        # 3. Table search rank preservation & empty board/axis guards
        table_js = (WEB / "js/ext/advisors/core/table.js").read_text(encoding="utf-8")
        self.assertIn("rankMap", table_js)
        self.assertIn("data-clear-search", table_js)
        self.assertIn("序号", table_js)
        self.assertIn("hasUnemp", (WEB / "js/ui/topbar.js").read_text(encoding="utf-8"))
        self.assertIn("相关空榜与顶栏入口已隐藏", (WEB / "js/ext/advisors/views/prosperity.js").read_text(encoding="utf-8"))
        explorer_js = (WEB / "js/ext/advisors/views/explorer.js").read_text(encoding="utf-8")
        self.assertIn("validCount", explorer_js)
        self.assertIn("data-clear-filters", explorer_js)

        # 4. Topbar county search, expandable counties table, unified province search
        search_js = (WEB / "js/app/search.js").read_text(encoding="utf-8")
        self.assertIn('kind: "county"', search_js)
        self.assertIn("data-toggle-counties", (WEB / "js/ext/cityView/screen.js").read_text(encoding="utf-8"))
        self.assertIn("resolveProvinceAbbr", (WEB / "js/ext/advisors/views/energy.js").read_text(encoding="utf-8"))

        # 5 & 6. Cross-city Back/Forward cvState & shareable res toggle
        self.assertIn("history.replaceState(history.state", (WEB / "js/app/api.js").read_text(encoding="utf-8"))
        self.assertIn("cvState", (WEB / "js/ext/cityView/index.js").read_text(encoding="utf-8"))
        main_js = (WEB / "js/main.js").read_text(encoding="utf-8")
        self.assertIn('url.register("res"', main_js)

        # 7, 8 & 9. Mobile minimap offset, land "other" highlight, help Tab trap
        self.assertIn("--lens-area-h", main_js)
        self.assertIn("--lens-area-h", (WEB / "css/style.css").read_text(encoding="utf-8"))
        self.assertIn('best = "other"', (WEB / "js/ext/advisors/views/land.js").read_text(encoding="utf-8"))
        self.assertIn("e.shiftKey", (WEB / "js/app/help.js").read_text(encoding="utf-8"))

    def test_v102_independent_audit_remediations(self):
        cities = {c["id"]: c for c in self.data["cities"]}
        trade = self.data["trade"]
        res = self.data["resources"]

        # P0-1: SCS inset dynamic placement avoiding floating overlays and drawn after banners
        map_js = (WEB / "js/render/map.js").read_text(encoding="utf-8")
        main_js = (WEB / "js/main.js").read_text(encoding="utf-8")
        self.assertIn("placeInsetRect", map_js)
        self.assertIn("_scsInsetRect", map_js)
        self.assertIn("inset: false", main_js)
        self.assertLess(main_js.index("drawBanners("), main_js.index("drawScsInset("))

        # P0-2: Calibrated model estimate disclosure across trade.json, commerce advisor, map tooltip, and almanac
        self.assertTrue(trade.get("estimated"))
        self.assertIn("估算", trade.get("vintage", ""))
        self.assertIn("非官方", trade.get("rule", ""))
        commerce_js = (WEB / "js/ext/advisors/views/commerce.js").read_text(encoding="utf-8")
        self.assertIn("模型校准估算", commerce_js)
        self.assertIn("hasWithin", commerce_js)
        self.assertIn("hasForeign", commerce_js)
        self.assertIn("模型校准估算", (WEB / "js/ext/layers/tips.js").read_text(encoding="utf-8"))
        self.assertIn("模型校准估算", (WEB / "js/ui/pedia.js").read_text(encoding="utf-8"))

        # P1-1: Deep-link hash race protection (pendingExtras) & empty #layers= guard
        api_js = (WEB / "js/app/api.js").read_text(encoding="utf-8")
        self.assertIn("pendingExtras", api_js)
        self.assertIn('v == null || v === "" ? null : parse(v)', api_js)

        # P1-2: Taiwan provincial-level unit excluded from city ranks, peers, and county/metro leaderboards
        self.assertEqual(cities["710000"].get("unit_level"), "province")
        self.assertTrue(all(v is None for v in cities["710000"]["ranks"].values()))
        self.assertEqual(cities["310000"]["ranks"]["gdp"], 1)
        self.assertEqual(cities["110000"]["ranks"]["gdp"], 2)
        self.assertEqual(cities["500000"]["ranks"]["population"], 1)
        self.assertEqual(cities["310000"]["ranks"]["population"], 2)
        self.assertEqual(cities["110000"]["ranks"]["population"], 3)
        for cid, c in cities.items():
            self.assertNotIn("710000", c["peers"], f"{cid} peers should not include provincial unit 710000")
        self.assertIn("excludeRank", (WEB / "js/ext/advisors/core/table.js").read_text(encoding="utf-8"))
        self.assertIn("excludeRank", (WEB / "js/ext/advisors/views/explorer.js").read_text(encoding="utf-8"))
        self.assertIn('c.unit_level !== "province"', (WEB / "js/ui/yieldReport.js").read_text(encoding="utf-8"))

        # P1-3: Rollup >=90% population coverage threshold (prevents Hangzhou 36.1% / Zhejiang 88.1% partial rollup bias)
        data_js = (WEB / "js/ext/advisors/core/data.js").read_text(encoding="utf-8")
        self.assertIn("MIN_ROLLUP_COV = 0.9", data_js)

        # P1-4: Hide remaining 100%-empty rows/columns/sections (infoPanel, cityView, districts, economy)
        self.assertIn("相关空项已隐藏", (WEB / "js/ui/infoPanel.js").read_text(encoding="utf-8"))
        screen_js = (WEB / "js/ext/cityView/screen.js").read_text(encoding="utf-8")
        self.assertIn("相关空项已隐藏", screen_js)
        self.assertIn("房价收入比", screen_js)
        self.assertIn("通勤时间", screen_js)
        self.assertNotIn("暂无该城市的分行业 GDP", screen_js)
        self.assertIn("hasPay", (WEB / "js/ext/cityView/districts.js").read_text(encoding="utf-8"))
        self.assertIn("if (indRows.length)", (WEB / "js/ext/advisors/views/economy.js").read_text(encoding="utf-8"))

        # P2: Ratio 2-decimal precision, no "指数" suffix duplication, shareBar aria-pressed, Chinese mineral units, Beijing typo fix, version 1.0.2
        self.assertIn('case "ratio": return `×${v.toFixed(2)}`;', (WEB / "js/ext/advisors/core/fmt.js").read_text(encoding="utf-8"))
        self.assertIn('lens.unit !== "指数"', (WEB / "js/ui/lenses.js").read_text(encoding="utf-8"))
        self.assertIn("aria-pressed", (WEB / "js/ext/advisors/core/charts.js").read_text(encoding="utf-8"))
        for t in res["types"]:
            self.assertNotRegex(t["unit"], r"/(?:yr)$", f"unlocalized mineral unit: {t['unit']}")
        for it in res["items"]:
            self.assertNotIn("Bejing", it["name"])
            self.assertNotIn("Bejing", it.get("detail") or "")
        self.assertIn('version = "1.0.2"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def test_catalog_cross_references_and_files(self):
        entries = self.data["sources"]
        catalog = {item["id"]: item for item in entries}
        self.assertEqual(len(entries), len(catalog))
        refs = set()
        for doc in self.data.values():
            if isinstance(doc, dict):
                refs.update(doc.get("sources", []))
        for dataset, rows in (("lenses", "lenses"), ("resources", "types"), ("counties", "fields")):
            refs.update(row["source"] for row in self.data[dataset][rows] if row.get("source"))
        self.assertFalse(refs - catalog.keys())
        files = [entry for item in entries for entry in item["files"]]
        self.assertEqual(len(files), len({f["file"] for f in files}))
        self.assertIn("data/raw_cn/culture/search_aliases.csv", {f["file"] for f in catalog["cn_culture"]["files"]})
        for entry in files:
            with self.subTest(file=entry["file"]):
                self.assertRegex(entry["sha256"], r"^[0-9a-f]{64}$")
                self.assertGreater(entry["bytes"], 0)
                path = ROOT / entry["file"]
                if path.is_file():
                    self.assertEqual(path.stat().st_size, entry["bytes"])
                    with path.open("rb") as stream:
                        self.assertEqual(hashlib.file_digest(stream, "sha256").hexdigest(), entry["sha256"])

    def test_search_aliases(self):
        rows = self.data["cities"] + self.data["states"]
        for row in rows:
            with self.subTest(name=row["name"]):
                self.assertRegex(row["search"]["pinyin"], r"^[a-z]+$")
                self.assertRegex(row["search"]["initials"], r"^[a-z]+$")
                self.assertIsInstance(row["search"]["aliases"], list)
        cities = {row["id"]: row["search"] for row in self.data["cities"]}
        for code, pinyin, initials in (
            ("110000", "beijing", "bj"), ("350200", "xiamen", "xm"),
            ("500000", "chongqing", "cq"), ("810000", "xianggang", "hk"),
        ):
            alias = cities[code]
            self.assertEqual(alias["pinyin"], pinyin)
            self.assertIn(initials, [alias["initials"], *alias["aliases"]])
        self.assertIn("京", self.data["states"][0]["search"]["aliases"])

    def test_zip_layout_and_unmodified_site_assets(self):
        with ZipFile(self.bundle) as z:
            files = z.namelist()
            self.assertEqual(len(files), len(set(files)))
            for name in files:
                parts = PurePosixPath(name).parts
                self.assertEqual(parts[0], "chnciv")
                self.assertNotIn("..", parts)
                self.assertNotIn("dev", parts[1:])
            self.assertIsNone(z.testzip())
            for name in DATA_NAMES:
                path = f"data/{name}.json"
                self.assertEqual(z.read(f"chnciv/{path}"), (WEB / path).read_bytes())
            og = z.read("chnciv/og-image.png")
            self.assertEqual(og[:16], b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR")
            self.assertEqual(struct.unpack(">II", og[16:24]), (1200, 630))
            self.assertEqual(og, (WEB / "og-image.png").read_bytes())
            with ZipFile(io.BytesIO(z.read("chnciv/chnciv-source.zip"))) as source:
                self.assertIsNone(source.testzip())
                self.assertTrue({"chnciv/LICENSE", "chnciv/pipeline/package.py", "chnciv/web/dev/art.html"} <= set(source.namelist()))
                self.assertFalse(any("/data/raw_cn/" in n or "/data/interim/" in n for n in source.namelist()))

    def test_no_legacy_release_brand(self):
        with ZipFile(self.bundle) as z:
            index = z.read("chnciv/index.html").decode("utf-8")
            self.assertIn('lang="zh-CN"', index)
            self.assertIn('content="chnciv"', index)
            self.assertIn('content="中华 · 中国策略地图"', index)
            help_js = z.read("chnciv/js/app/help.js").decode("utf-8")
            self.assertIn('href="chnciv-source.zip"', help_js)
            for name in z.namelist():
                if not name.endswith((".html", ".js", ".css")):
                    continue
                with self.subTest(path=name):
                    code = z.read(name).decode("utf-8")
                    # The renderer contains original source comments and an internal icon vocabulary.
                    code = re.sub(r"/\*[\s\S]*?\*/|(?m:^\s*//[^\n]*)", "", code)
                    self.assertNotRegex(code, LEGACY_BRAND)
                    if "/js/ext/" in name or "/js/ui/" in name:
                        self.assertNotRegex(code, r"\b(?:FEMA|NOAA|NPS)\b|(?i:\bborn abroad\b)")


if __name__ == "__main__":
    unittest.main()
