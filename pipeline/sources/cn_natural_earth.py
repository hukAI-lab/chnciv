from ..core.geo import geojson_lines, geojson_rings, load_geojson
from ..core.paths import RAW_CN
from ..core.source import SourceInfo
from ._local import LocalSource


def in_window(points):
    # Wider than the inverse-projected corners of the padded map.
    xs, ys = zip(*points)
    return max(xs) >= 55 and min(xs) <= 155 and max(ys) >= 12 and min(ys) <= 60


# Names of major reaches. Use the Natural Earth river number to distinguish
# Sichuan's Min from the unrelated river of the same English name in Fujian.
NAMES = {"Yangtze": "长江", "Chang Jiang": "长江", "Huang": "黄河", "Xi": "西江", "Dong": "东江",
         "Bei": "北江", "Heilong Jiang": "黑龙江", "Amur": "黑龙江", "Songhua": "松花江",
         "Huai": "淮河", "Liao": "辽河", "Yarlung": "雅鲁藏布江", "Lancang": "澜沧江",
         "Nu": "怒江", "Tarim": "塔里木河", "Xiang": "湘江", "Gan": "赣江", "Wei": "渭河",
         "Fen": "汾河", "Jinsha": "金沙江", "Tongtian": "通天河", "Tuotuo": "沱沱河",
         "Nanpan": "南盘江", "Hongshui": "红水河", "Xun": "浔江", "Jialing": "嘉陵江",
         "Yalong": "雅砻江", "Dadu": "大渡河", "Hai": "海河"}


LAKE_SIMPLIFY = {"呼倫湖": "呼伦湖", "烏布蘇湖": "乌布苏湖", "布拉茨克水庫": "布拉茨克水库"}


def lake_name(props, rings):
    raw = (props.get("name_zh") or props.get("name") or "").strip()
    if raw:
        return LAKE_SIMPLIFY.get(raw, raw)
    # Natural Earth 10m omits the name for Tibet's Zhari Namco (扎日南木错, ~85.6°E, 30.9°N).
    pts = [pt for ring in rings for pt in ring]
    if pts:
        lon = sum(p[0] for p in pts) / len(pts)
        lat = sum(p[1] for p in pts) / len(pts)
        if 85.0 <= lon <= 86.2 and 30.5 <= lat <= 31.3:
            return "扎日南木错"
    return ""


class NaturalEarth(LocalSource):
    files = tuple("natural_earth/ne_" + name + ".geojson" for name in
                  ("50m_admin_0_countries", "10m_lakes", "10m_rivers_lake_centerlines"))
    info = SourceInfo("cn_natural_earth", "Natural Earth Vector", "Natural Earth",
                      "https://www.naturalearthdata.com/", "Public domain",
                      "1:50m 周边陆地，1:10m 湖泊和河流，WGS-84。国内行政区采用 DataV。", ["邻国陆地", "江河湖泊"])

    def process(self):
        countries, lakes, rivers = [], [], []
        for index, dest in enumerate((countries, lakes)):
            for f in load_geojson(RAW_CN / self.files[index]):
                if f["properties"].get("ADM0_A3") in {"CHN", "TWN", "HKG", "MAC"}:
                    continue
                rings = [r for r in geojson_rings(f["geometry"]) if in_window(r)]
                if rings:
                    entry = {"rings": rings}
                    if index == 1:
                        entry["name"] = lake_name(f["properties"], rings)
                    dest.append(entry)
        for f in load_geojson(RAW_CN / self.files[2]):
            p = f["properties"]
            if not p["name"] or p["featurecla"].startswith("Lake Centerline"):
                continue
            for line in geojson_lines(f["geometry"]):
                if in_window(line):
                    name = NAMES.get(p["name"], p["name"])
                    if p["name"] == "Min":
                        name = "岷江" if p["rivernum"] == 367 else "闽江"
                    if p["name"] == "Han" and 105 < line[0][0] < 116:
                        name = "汉江"
                    rivers.append({"name": name, "rank": int(p["scalerank"]), "line": line})
        return {"countries": countries, "lakes": lakes, "rivers": rivers,
                "_files": self.files, "vintage": "Natural Earth v5.1.2"}
