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
