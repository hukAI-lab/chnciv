"""County statistics in map order, including explicit survey coverage and geography."""

import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import MapProjection, ring_contains
from .world import PCT
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

from .disasters import COUNTY_RULE, hazard_statistics

REQUIRES = ["_world", "cn_boundaries", "cn_landcover", "cn_census", "cn_economy", "cn_culture", "cn_hazards"]
PRODUCES = ["counties.json"]
LAND = ("forest", "crop", "pasture", "developed")
PROVENANCE_COLS = ("income", "home_value", "poverty", "broadband", "commute", "uninsured", "amenities", "disasters")
LEVEL_KEY = {"c": "county", "m": "city", "p": "province", "x": "mixed", ".": "null"}
PROVENANCE_META = {
    "income": {
        "c": {"year": 2024, "source": "各区 2024 年国民经济和社会发展统计公报/统计年鉴"},
        "m": {"year": 2024, "source": "所属城市 2024 年统计公报参考值"},
        "p": {"year": 2024, "source": "所属省级 2024 年统计公报/年鉴参考值"},
    },
    "home_value": {
        "m": {"year": 2024, "source": "所属城市 2024 年住宅均价参考值"},
        "p": {"year": 2024, "source": "所属省级 2024 年住宅均价参考值"},
    },
    "poverty": {
        "c": {"year": 2024, "source": "本区县 2024 年城镇/农村人均可支配收入比"},
        "m": {"year": 2024, "source": "所属城市 2024 年城镇/农村人均可支配收入比参考值"},
        "p": {"year": 2024, "source": "所属省级 2024 年城镇/农村人均可支配收入比参考值"},
    },
    "broadband": {
        "p": {"year": 2024, "source": "所属省级 2024 年每百人固定宽带接入用户率参考值"},
    },
    "commute": {
        "m": {"year": 2023, "report_year": 2024, "source": "所属城市平均、2023 年观测、2024 年报告（中规院）"},
    },
    "uninsured": {
        "p": {"year": 2024, "source": "所属省级 2024 年每千人口医疗床位数参考值"},
    },
    "amenities": {
        "p": {"year": 2024, "source": "所属省级 2024 年床位与绿地合成参考值"},
        "x": {"year": 2024, "source": "所属省级 2024 年床位/绿地与所属城市实测 PM2.5 合成参考值"},
        "m": {"year": 2024, "source": "所属城市 2024 年实测 PM2.5 参考值"},
    },
    "disasters": {
        "c": {"year": "2000–2025", "source": "县级去重自然灾害频次"},
        "p": {"year": "2000–2025", "source": "台湾全省汇总自然灾害频次（省级口径，不与单县直接排位）"},
    },
}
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
    "population": ("cn_census", "人", "分县常住人口，内地七普（杭州已按 2021 新区划七普公报校准），港澳 2021 年，台湾为省级全口径。"),
    "land_km2": ("cn_census", "平方公里", "分县陆地面积。"),
    "density": ("cn_census", "人/平方公里", "分县常住人口除以陆地面积。"),
    "income": ("cn_economy", "元/年", "优先采用有出处的 2024 年区县统计公报实测（当前覆盖北京 16 区）；其余区县地图参考层按所属城市或所属省份 2024 年参考值回填，区县排行与相关性分析仅使用区县实测。"),
    "home_value": ("cn_culture", "元/平方米", "2024 年住宅均价参考值（35 座重点城市取市级、其余取省级，当前无全国分县实测）；仅作地图参考层，不作县级排行或相关性分析。"),
    "poverty": ("cn_economy", "倍", "2024 年城镇 ÷ 农村居民人均可支配收入比。优先采用同年区县实测（当前覆盖通州、昌平、怀柔），其余地图参考层按所属城市或省份回填。"),
    "median_age": ("cn_census", "岁", "七普分县人口年龄中位数，含台湾统计（2021 年边界调整区未发布新区划细分值者留空）。"),
    "foreign_born": ("cn_census", "占比", "七普分县外来流动人口占比。"),
    "bachelors": ("cn_census", "占比", "七普分县大专及以上受教育人口占比。"),
    "broadband": ("cn_culture", "占比", "2024 年省级每百人固定宽带接入用户率（省级参考值，非分县实测）。"),
    "commute": ("cn_culture", "分钟", "所属城市平均、2023 年观测、2024 年报告（中规院监测 45 座城市平均单程通勤时长，非分县实测）。"),
    "homeownership": ("cn_census", "占比", "七普家庭户自有住房比例。"),
    "uninsured": ("cn_culture", "张/千人", "2024 年省级每千人口医疗卫生机构床位数（省级参考值，台湾缺测，非分县实测）。"),
    "cbsa": ("cn_economy", None, "市县归属表中的主城市代码，省直管等未归入者为空。"),
    "faith": ("cn_culture", "项/十万人", "（全国重点文保单位数 + 国家级非遗项目数）× 100000 ÷ 县常住人口；缺任一项留空。"),
    "faith_tradition": ("cn_culture", "文化圈", "《中国语言地图集》分县优势方言与地域文化圈，边界内也可能并存多种语言。"),
    "amenities": ("cn_culture", "指数", "省/市级参考合成指数：2024 年省级每千人床位、人均绿地为正向，31 城实测 PM2.5 为负向（非分县实测）。按有观测的县逐项标准化，取可用 z 分均值后以有效县均值居中，100 为平均，每单位差乘 10。"),
    "disasters": ("cn_hazards", "次", COUNTY_RULE + " 台湾省（710000）为省级全口径汇总（155 次），不与单县直接排位。"),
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
    for row in rows:
        has_prov = row.get("beds_per_1000") is not None or row.get("green_m2_per_person") is not None
        has_city = row.get("pm25") is not None
        lv = row.setdefault("_levels", {})
        if row.get("amenities") is None:
            lv["amenities"] = "."
        elif has_prov and has_city:
            lv["amenities"] = "x"
        elif has_city:
            lv["amenities"] = "m"
        else:
            lv["amenities"] = "p"


def county_stats(g, city_id, census, econ, culture, hazards):
    c, group = census[g], culture["counties"][g]
    prov = g[:2] + "0000"
    ci = econ.get("county_income", {}).get(g, {})
    city = econ["areas"]["city"].get(city_id, {})
    province = econ["areas"]["province"][prov]
    living = culture["living"]
    local = living["city"].get(city_id, {})
    region = living["province"][prov]

    c_inc = ci.get("disposable_income_cny")
    m_inc = city.get("disposable_income_cny")
    p_inc = province.get("disposable_income_cny")
    if c_inc is not None:
        income, income_lvl = c_inc, "c"
    elif m_inc is not None:
        income, income_lvl = m_inc, "m"
    elif p_inc is not None:
        income, income_lvl = p_inc, "p"
    else:
        income, income_lvl = None, "."

    m_price, p_price = local.get("home_cny_m2"), region.get("home_cny_m2")
    if m_price is not None:
        home_val, home_lvl = m_price, "m"
    elif p_price is not None:
        home_val, home_lvl = p_price, "p"
    else:
        home_val, home_lvl = None, "."

    c_gap = divide(ci.get("urban_income_cny"), ci.get("rural_income_cny"))
    m_gap = divide(city.get("urban_income_cny"), city.get("rural_income_cny"))
    p_gap = divide(province.get("urban_income_cny"), province.get("rural_income_cny"))
    if c_gap is not None:
        poverty, poverty_lvl = c_gap, "c"
    elif m_gap is not None:
        poverty, poverty_lvl = m_gap, "m"
    elif p_gap is not None:
        poverty, poverty_lvl = p_gap, "p"
    else:
        poverty, poverty_lvl = None, "."

    broadband = divide(region["broadband_pct"], 100)
    commute = local.get("commute_min")
    uninsured = region["beds_per_1000"]
    disasters = hazards[g]["total"]
    heritage, ich = group["heritage_sites"], group["ich_items"]
    levels = {
        "income": income_lvl,
        "home_value": home_lvl,
        "poverty": poverty_lvl,
        "broadband": "p" if broadband is not None else ".",
        "commute": "m" if commute is not None else ".",
        "uninsured": "p" if uninsured is not None else ".",
        "amenities": ".",
        "disasters": "." if disasters is None else ("p" if g == "710000" else "c"),
    }
    return {
        "population": c["population"], "land_km2": c["land_km2"], "median_age": c["median_age"],
        "cbsa": city_id, "density": divide(c["population"], c["land_km2"]),
        "veterans": c["minority_population"], "veterans_pct": divide(c["minority_population"], c["population"]),
        "foreign_born": divide(c["inflow_pct"], 100), "bachelors": divide(c["college_pct"], 100),
        "homeownership": divide(c["homeownership_pct"], 100),
        "income": income, "poverty": poverty, "home_value": home_val,
        "broadband": broadband, "commute": commute,
        "uninsured": uninsured, "beds_per_1000": uninsured,
        "green_m2_per_person": region["green_m2_per_person"], "pm25": local.get("pm25"),
        "faith": divide(100000 * (heritage + ich), c["population"]) if heritage is not None and ich is not None else None,
        "faith_tradition": group["dialect_group"], "disasters": disasters,
        "_levels": levels,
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
    boundaries = load_interim("cn_boundaries")
    districts = {c["geoid"]: c for c in boundaries["counties"]}
    province_names = {s["abbr"]: s["name"] for s in boundaries["states"]}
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
    levels = {col: "".join(r["_levels"][col] for r in rows) for col in PROVENANCE_COLS}
    counts = {
        col: {
            name: levels[col].count(code)
            for code, name in LEVEL_KEY.items()
        }
        for col in PROVENANCE_COLS
    }
    county_sources = {
        g: {"year": rec["year"], "source": rec["source"], "url": rec["source_url"]}
        for g, rec in sorted(econ.get("county_income", {}).items())
    }
    provenance = {
        "unit_level": {"710000": "province"},
        "levels": levels,
        "meta": PROVENANCE_META,
        "province_names": province_names,
        "county_sources": county_sources,
        "counts": counts,
    }
    rows = [[r.get(key) for key in columns] for r in rows]
    write_web("counties.json", {
        "vintage": "七普与港澳台统计、地方年鉴、2024 收入与生活参考指标（通勤为 2023 年观测/2024 年报告）、EarthEnv 及 2000–2025 灾害",
        "fields": schema, "columns": columns, "rows": rows, "provenance": provenance,
    })


def check(web_dir):
    path = Path(web_dir) / "counties.json"
    if not path.exists():
        return [("NOTE", "counties.json missing")]
    doc = json.loads(path.read_text(encoding="utf8"))
    cols = {k: i for i, k in enumerate(doc.get("columns", []))}
    rows = doc.get("rows", [])
    if not rows or "geoid" not in cols or len(str(rows[0][cols["geoid"]])) != 6:
        return [("NOTE", "counties.json: non-China dataset, skipped China provenance check")]
    prov = doc.get("provenance")
    if not isinstance(prov, dict) or not {"unit_level", "levels", "meta", "counts", "province_names"} <= prov.keys():
        return [("FAIL", "counties.json missing structured provenance block")]
    n = len(rows)
    by_geoid = {r[cols["geoid"]]: (i, r) for i, r in enumerate(rows)}
    out = []
    for col in PROVENANCE_COLS:
        lv = prov["levels"].get(col)
        if not isinstance(lv, str) or len(lv) != n:
            return [("FAIL", f"counties.json provenance.levels[{col}] length mismatch")]
        idx = cols[col]
        bad_null = sum(1 for i, r in enumerate(rows) if (r[idx] is None) != (lv[i] == "."))
        if bad_null:
            return [("FAIL", f"counties.json provenance.levels[{col}] disagrees with nulls on {bad_null} rows")]
        got = {name: lv.count(code) for code, name in LEVEL_KEY.items()}
        if got != prov["counts"].get(col):
            return [("FAIL", f"counties.json provenance.counts[{col}] mismatch")]
        ref_n = got["city"] + got["province"] + got["mixed"]
        out.append(("NOTE", f"county coverage [{col}]: real_county={got['county']}, upper_ref={ref_n} (city={got['city']}, prov={got['province']}, mixed={got['mixed']}), null={got['null']}"))
    # Key acceptance assertions: Beijing real county income, Suzhou Gusu mixed ref, Hangzhou alignment, Taiwan unit level
    dc_i, dc = by_geoid["110101"]
    fs_i, fs = by_geoid["110111"]
    gs_i, gs = by_geoid["320508"]
    if dc[cols["income"]] != 99661 or prov["levels"]["income"][dc_i] != "c":
        return [("FAIL", f"Dongcheng 110101 income expected 99661 (county), got {dc[cols['income']]} ({prov['levels']['income'][dc_i]})")]
    if fs[cols["income"]] != 55108 or prov["levels"]["income"][fs_i] != "c":
        return [("FAIL", f"Fangshan 110111 income expected 55108 (county), got {fs[cols['income']]} ({prov['levels']['income'][fs_i]})")]
    if prov["levels"]["income"][gs_i] != "m" or prov["levels"]["home_value"][gs_i] != "p":
        return [("FAIL", "Suzhou Gusu 320508 provenance should distinguish city income (m) and province home_value (p)")]
    hz_pop = sum(r[cols["population"]] or 0 for g, (_, r) in by_geoid.items() if g.startswith("3301"))
    if hz_pop != 11936010 or by_geoid["330102"][1][cols["population"]] != 1323467 or by_geoid["330113"][1][cols["population"]] != 1175841:
        return [("FAIL", f"Hangzhou 2021 new-boundary 7th census sum mismatch ({hz_pop})")]
    tw_i, _ = by_geoid["710000"]
    if prov["unit_level"].get("710000") != "province" or prov["levels"]["disasters"][tw_i] != "p":
        return [("FAIL", "Taiwan 710000 must be tagged as province-level aggregate")]
    out.append(("PASS", f"counties provenance verified: real county income={prov['counts']['income']['county']}, Hangzhou=11,936,010, Taiwan=province"))
    return out
