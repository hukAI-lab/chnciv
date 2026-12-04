"""County statistics in map order, including explicit survey coverage and geography."""

import math
import statistics
from collections import Counter, defaultdict

from ..core.geo import MapProjection, ring_contains
from .world import PCT
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

from .disasters import COUNTY_RULE, hazard_statistics

REQUIRES = ["_world", "cn_boundaries", "cn_landcover", "cn_census", "cn_economy", "cn_culture", "cn_hazards"]
PRODUCES = ["counties.json"]
LAND = ("forest", "crop", "pasture", "developed")
COLUMNS = (
    ("geoid", "区划代码", "text"), ("name", "县级区划", "text"), ("state", "省级简称", "text"),
    ("population", "人口", "int"), ("land_km2", "陆地面积", "km2"), ("density", "人口密度", "float"),
    ("income", "可支配收入", "float"), ("home_value", "住宅均价", "float"), ("poverty", "城乡收入比", "float"),
    ("median_age", "年龄中位数", "years"), ("foreign_born", "外来人口占比", "pct"),
    ("bachelors", "大专及以上占比", "pct"), ("broadband", "宽带普及率", "pct"),
    ("commute", "通勤时间", "minutes"), ("homeownership", "住房自有率", "pct"), ("uninsured", "医疗床位数", "float"),
    ("forest", "林地", "pct"), ("crop", "耕地", "pct"), ("pasture", "牧草地", "pct"), ("developed", "建设用地", "pct"),
    ("cbsa", "所属城市", "text"), ("cell", "代表格", "int"), ("faith", "文保与非遗密度", "float"),
    ("faith_tradition", "方言文化圈", "text"), ("amenities", "宜居指数", "float"),
    ("mhlth", "心理健康指标", "pct"), ("loneliness", "孤独感指标", "pct"), ("disasters", "自然灾害频次", "int"),
    ("veterans", "少数民族人口", "int"), ("veterans_pct", "少数民族占比", "pct"),
    ("armed_forces", "保留列", "int"), ("armed_forces_pct", "保留列占比", "pct"),
)


# Descriptions are also used by the corresponding map lenses.
DETAILS = {
    "population": ("cn_census", "人", "分县常住人口，内地七普，港澳 2021 年。"),
    "land_km2": ("cn_census", "km²", "分县陆地面积。"),
    "density": ("cn_census", "人/km²", "分县常住人口除以陆地面积。"),
    "income": ("cn_economy", "元/年", "36 城采用市级收入，其余采用所属省份 2024 年口径。市级按原表年份，34 城为 2024 年，2 城记录为 2021 年。"),
    "home_value": ("cn_culture", "元/m²", "2024 年住宅均价，35 个重点城市采用地市值，其余采用所属省份均值。"),
    "poverty": ("cn_economy", "倍", "城镇居民人均可支配收入 ÷ 农村居民人均可支配收入。同一行两项齐备时优先采用市级（2021 或 2024），其余采用 2024 年省级。"),
    "median_age": ("cn_census", "岁", "七普分县人口年龄中位数，含台湾统计。"),
    "foreign_born": ("cn_census", "占比", "七普分县外来流动人口占比。"),
    "bachelors": ("cn_census", "占比", "七普分县大专及以上受教育人口占比。"),
    "broadband": ("cn_culture", "占比", "2024 年省级每百人固定宽带接入用户率。"),
    "commute": ("cn_culture", "分钟", "中规院 2024 年监测的 45 座城市平均单程通勤时长；仅对这些城市的成员县展示。"),
    "homeownership": ("cn_census", "占比", "七普家庭户自有住房比例。"),
    "uninsured": ("cn_culture", "张/千人", "2024 年省级每千人口医疗卫生机构床位数，台湾缺测。"),
    "cbsa": ("cn_economy", None, "市县归属表中的主城市代码，省直管等未归入者为空。"),
    "faith": ("cn_culture", "项/十万人", "（全国重点文保单位数 + 国家级非遗项目数）× 100000 ÷ 县常住人口；缺任一项留空。"),
    "faith_tradition": ("cn_culture", "文化圈", "《中国语言地图集》分县优势方言与地域文化圈，边界内也可能并存多种语言。"),
    "amenities": ("cn_culture", "指数", "2024 年省级每千人床位、人均绿地为正向，31 城实测 PM2.5 为负向。按有观测的县逐项标准化，取可用 z 分均值后以有效县均值居中，100 为平均，每单位差乘 10。"),
    "disasters": ("cn_hazards", "次", COUNTY_RULE),
    "veterans": ("cn_census", "人", "七普分县少数民族常住人口。"),
    "veterans_pct": ("cn_census", "占比", "七普少数民族常住人口 ÷ 同县常住人口。"),
}
GOOD = {"income", "bachelors", "broadband", "uninsured", "amenities"}
BAD = {"poverty", "commute", "disasters"}


def divide(value, denominator):
    return value / denominator if value is not None and denominator else None


def amenities(rows):
    keys = ("beds_per_1000", "green_m2_per_person", "pm25")
    scores = [[] for _ in rows]
    for key in keys:
        values = [r[key] for r in rows if r[key] is not None]
        if not values:
            continue
        mean, sd = statistics.mean(values), statistics.pstdev(values)
        for row, score in zip(rows, scores):
            if row[key] is not None and sd:
                z = (row[key] - mean) / sd
                score.append(-z if key == "pm25" else z)
    means = [statistics.mean(s) if s else None for s in scores]
    valid = [v for v in means if v is not None]
    if valid:
        center = statistics.mean(valid)
        for row, value in zip(rows, means):
            row["amenities"] = None if value is None else round(100 + 10 * (value - center), 3)


def county_stats(g, city_id, census, econ, culture, hazards):
    c, group = census[g], culture["counties"][g]
    prov = g[:2] + "0000"
    city = econ["areas"]["city"].get(city_id, {})
    province = econ["areas"]["province"][prov]
    living = culture["living"]
    local = living["city"].get(city_id, {})
    region = living["province"][prov]
    income = city.get("disposable_income_cny")
    price = local.get("home_cny_m2")
    gap = divide(city.get("urban_income_cny"), city.get("rural_income_cny"))
    heritage, ich = group["heritage_sites"], group["ich_items"]
    return {
        "population": c["population"], "land_km2": c["land_km2"], "median_age": c["median_age"],
        "cbsa": city_id, "density": divide(c["population"], c["land_km2"]),
        "veterans": c["minority_population"], "veterans_pct": divide(c["minority_population"], c["population"]),
        "foreign_born": divide(c["inflow_pct"], 100), "bachelors": divide(c["college_pct"], 100),
        "homeownership": divide(c["homeownership_pct"], 100),
        "income": income if income is not None else province["disposable_income_cny"],
        "poverty": gap if gap is not None else divide(province["urban_income_cny"], province["rural_income_cny"]),
        "home_value": price if price is not None else region["home_cny_m2"],
        "broadband": divide(region["broadband_pct"], 100), "commute": local.get("commute_min"),
        "uninsured": region["beds_per_1000"], "beds_per_1000": region["beds_per_1000"],
        "green_m2_per_person": region["green_m2_per_person"], "pm25": local.get("pm25"),
        "faith": divide(100000 * (heritage + ich), c["population"]) if heritage is not None and ich is not None else None,
        "faith_tradition": group["dialect_group"], "disasters": hazards[g]["total"],
    }


def small_county_land(rings, raster, subdivisions=1):
    """Count real EarthEnv land pixel centres inside polygons missed by the seven samples."""
    counts = Counter()
    for ring in rings:
        xs, ys = zip(*ring)
        def indices(bounds, origin, step, size):
            a, b = sorted((v - origin) / step for v in bounds)
            return range(max(0, math.ceil(a)), min(size, math.floor(b) + 1))
        dx, dy = raster["dlon"] / subdivisions, raster["dlat"] / subdivisions
        x0 = raster["lon0"] - (raster["dlon"] - dx) / 2
        y0 = raster["lat0"] - (raster["dlat"] - dy) / 2
        cols = indices((min(xs), max(xs)), x0, dx, len(raster["rows"][0]) * subdivisions)
        for j in indices((min(ys), max(ys)), y0, dy, len(raster["rows"]) * subdivisions):
            lat = y0 + j * dy
            for i in cols:
                code = raster["legend"][raster["rows"][j // subdivisions][i // subdivisions]]
                if code not in (0, 11) and ring_contains(ring, x0 + i * dx, lat):
                    counts[code] += 1
    if counts:
        return {k: round(sum(counts[c] for c in PCT[k]) / counts.total(), 4) for k in LAND}
    if rings and subdivisions == 1:
        # Tiny districts can lie wholly between pixel centres. Sample the same raster within their border.
        return small_county_land(rings, raster, subdivisions=8)
    return {}


def fields():
    out = []
    for key, label, fmt in COLUMNS:
        source, unit, description = DETAILS.get(key, (None, None, "本批次无对应县级观测。"))
        if key in ("geoid", "name", "state", "cell"):
            source, description = "cn_boundaries", label
        elif key in LAND:
            source, description = "cn_landcover", "县内采样点所属格的地表占比均值；无采样点则统计县界内 EarthEnv 有效陆地像元，小于像元的区划按 8 × 8 子网格采样同一栅格，仍无观测留空。"
        out.append({"key": key, "label": label, "format": fmt, "unit": unit, "source": source,
                    "higher_is": "good" if key in GOOD else "bad" if key in BAD else "neutral", "description": description})
    return out


def build():
    w = load_interim("_world")
    districts = {c["geoid"]: c for c in load_interim("cn_boundaries")["counties"]}
    proj, grid = MapProjection(**w["projection"]), HexGrid(**w["grid"])
    econ = load_interim("cn_economy")
    census = load_interim("cn_census")["counties"]
    culture = load_interim("cn_culture")
    hazards, _ = hazard_statistics(load_interim("cn_hazards"), w["counties"])
    raster = load_interim("cn_landcover")
    membership = {g: cid for cid, seat in econ["cities"].items() for g in seat["counties"]}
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
        else:
            row.update(small_county_land(c["rings"], raster))
        row.update(county_stats(geoid, membership.get(geoid), census, econ, culture, hazards))
        rows.append(row)
    amenities(rows)
    rows = [[r.get(key) for key in columns] for r in rows]
    write_web("counties.json", {"vintage": "七普与港澳台统计、地方年鉴、2024 生活指标、EarthEnv 及 2000–2025 灾害", "fields": schema, "columns": columns,
                                "rows": rows})
