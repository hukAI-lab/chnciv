"""County rows in world index order. Only geography is available in Phase 1."""

from collections import Counter, defaultdict

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "cn_boundaries"]
PRODUCES = ["counties.json"]
LAND = ("forest", "crop", "pasture", "developed")
COLUMNS = (
    ("geoid", "区划代码", "text"), ("name", "县级区划", "text"), ("state", "省级简称", "text"),
    ("population", "人口", "int"), ("land_km2", "陆地面积", "km2"), ("density", "人口密度", "float"),
    ("income", "收入", "float"), ("home_value", "住房价值", "float"), ("poverty", "贫困比例", "pct"),
    ("median_age", "年龄中位数", "years"), ("foreign_born", "外来人口占比", "pct"),
    ("bachelors", "本科及以上占比", "pct"), ("broadband", "宽带普及率", "pct"),
    ("commute", "通勤时间", "minutes"), ("homeownership", "住房自有率", "pct"), ("uninsured", "未参保占比", "pct"),
    ("forest", "林地", "pct"), ("crop", "耕地", "pct"), ("pasture", "牧草地", "pct"), ("developed", "建设用地", "pct"),
    ("cbsa", "所属城市", "text"), ("cell", "代表格", "int"), ("faith", "地域文化指标", "float"),
    ("faith_tradition", "方言与地域文化圈", "text"), ("amenities", "宜居指数", "float"),
    ("mhlth", "心理健康指标", "pct"), ("loneliness", "孤独感指标", "pct"), ("disasters", "灾害", "int"),
    ("veterans", "少数民族人口", "int"), ("veterans_pct", "少数民族占比", "pct"),
    ("armed_forces", "保留列", "int"), ("armed_forces_pct", "保留列占比", "pct"),
)


def fields():
    out = []
    for key, label, fmt in COLUMNS:
        source = None
        description = "统计数据待补。"
        if key in ("geoid", "name", "state", "cell"):
            source, description = "cn_boundaries", label
        elif key in LAND:
            source, description = "cn_landcover", "县内采样点所属格的地表占比均值。"
        out.append({"key": key, "label": label, "format": fmt, "unit": None, "source": source,
                    "higher_is": "neutral", "description": description})
    return out


def build():
    w = load_interim("_world")
    districts = {c["geoid"]: c for c in load_interim("cn_boundaries")["counties"]}
    proj, grid = MapProjection(**w["projection"]), HexGrid(**w["grid"])
    sampled = defaultdict(Counter)
    owned = defaultdict(list)
    for i, points in enumerate(w["county_samples"]):
        for county in points:
            if county >= 0 and w["cover"][i]:
                sampled[county][i] += 1
        if w["owner"][i] >= 0:
            owned[w["states"][w["owner"][i]]].append(i)
    schema = fields()
    columns = [f["key"] for f in schema]
    rows = []
    for k, geoid in enumerate(w["counties"]):
        c = districts[geoid]
        row = {"geoid": geoid, "name": c["name"], "state": c["prov_abbr"]}
        if c["center"] and c["center"][1] >= 17.5 and c["rings"]:
            x, y = proj(*c["center"])
            def distance(i):
                cx, cy = grid.center(*grid.col_row(i))
                return (cx - x)**2 + (cy - y)**2
            row["cell"] = min(owned[c["prov_fips"]], key=distance, default=None)
        hits = sampled[k]
        total = hits.total()
        if total:
            for field in LAND:
                row[field] = round(sum(w["pct"][field][i] * n for i, n in hits.items()) / (100 * total), 4)
        rows.append([row.get(key) for key in columns])
    write_web("counties.json", {"vintage": "DataV areas_v3 / EarthEnv", "fields": schema, "columns": columns,
                                "rows": rows})
