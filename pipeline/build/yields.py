"""The game-concept → real-data mapping, in one place.

Each yield is defined once here and exported to the browser, so the UI and the
Almanac always describe exactly what was computed. Gold is GDP (BEA); the
other yields count workers by industry where they live (ACS C24030).
"""

from __future__ import annotations

import re

# C24030 (Sex by Industry): line numbers in the "Male" block; the "Female"
# block repeats them 27 lines later.
INDUSTRY_LINES = {
    "agriculture": (4, "Agriculture, forestry, fishing & hunting"),
    "mining": (5, "Mining, quarrying, oil & gas"),
    "construction": (6, "Construction"),
    "manufacturing": (7, "Manufacturing"),
    "wholesale": (8, "Wholesale trade"),
    "retail": (9, "Retail trade"),
    "transportation": (11, "Transportation & warehousing"),
    "utilities": (12, "Utilities"),
    "information": (13, "Information"),
    "finance": (15, "Finance & insurance"),
    "real_estate": (16, "Real estate"),
    "professional": (18, "Professional, scientific & technical"),
    "management": (19, "Management of companies"),
    "admin": (20, "Administrative & waste services"),
    "education": (22, "Educational services"),
    "health": (23, "Health care & social assistance"),
    "arts": (25, "Arts, entertainment & recreation"),
    "accommodation": (26, "Accommodation & food services"),
    "other": (27, "Other services"),
    "public_admin": (28, "Public administration"),
}
FEMALE_OFFSET = 27

# BEA CAGDP2 line codes for the same industries (NAICS sectors). ACS "public
# administration" has no GDP twin: BEA's "government" line also covers public
# schools, hospitals and utilities run by governments, so it gets its own key.
GDP_LINES = {
    "agriculture": "3",
    "mining": "6",
    "construction": "11",
    "manufacturing": "12",
    "wholesale": "34",
    "retail": "35",
    "transportation": "36",
    "utilities": "10",
    "information": "45",
    "finance": "51",
    "real_estate": "56",
    "professional": "60",
    "management": "64",
    "admin": "65",
    "education": "69",
    "health": "70",
    "arts": "76",
    "accommodation": "79",
    "other": "82",
    "government": "83",
}
GDP_INDUSTRIES = {k: INDUSTRY_LINES[k][1] for k in GDP_LINES if k in INDUSTRY_LINES} | {
    "government": "Government & government enterprises (federal, state & local, incl. public schools & hospitals)"
}

YIELDS = [
    {
        "key": "food",
        "icon": "y-food",
        "emoji": "🌾",
        "label": "Food",
        "color": "#7fbf3f",
        "unit": "workers",
        "industries": ["agriculture"],
        "description": "Workers in agriculture, forestry, fishing & hunting, counted where they live (ACS C24030).",
    },
    {
        "key": "production",
        "icon": "y-production",
        "emoji": "⚙️",
        "label": "Production",
        "color": "#d9823b",
        "unit": "workers",
        "industries": ["manufacturing", "construction", "mining"],
        "description": "Workers in manufacturing, construction and mining, counted where they live (ACS C24030).",
    },
    {
        "key": "gold",
        "icon": "y-gold",
        "emoji": "💰",
        "label": "Gold",
        "color": "#f2c94c",
        "unit": "usd",
        "industries": [],
        "description": "Gross domestic product per year in current dollars, counted where the work is done (BEA "
        "CAGDP2, all industries). Metro GDP is the sum of the metro's counties (OMB 2023 delineations); for "
        "Virginia's combined county + independent city areas BEA reports one figure, split here by population "
        "only where the parts fall in different metros.",
    },
    {
        "key": "science",
        "icon": "y-science",
        "emoji": "🔬",
        "label": "Science",
        "color": "#4fa3e0",
        "unit": "workers",
        "industries": ["professional", "information"],
        "description": "Workers in professional, scientific & technical services and the information sector, counted "
        "where they live (ACS C24030).",
    },
    {
        "key": "culture",
        "icon": "y-culture",
        "emoji": "🎭",
        "label": "Culture",
        "color": "#b07ce0",
        "unit": "workers",
        "industries": ["arts"],
        "description": "Workers in arts, entertainment & recreation, counted where they live (ACS C24030).",
    },
]


def industries(rec: dict) -> dict[str, int | None]:
    """Workers per industry; None when the table is missing for this geography."""
    out = {}
    for key, (line, _) in INDUSTRY_LINES.items():
        m = rec.get(f"C24030_{line:03d}")
        f = rec.get(f"C24030_{line + FEMALE_OFFSET:03d}")
        out[key] = None if m is None and f is None else int((m or 0) + (f or 0))
    return out


def economy(rec: dict, gdp: dict | None = None) -> dict:
    """Yields + economic profile for one ACS geography record, plus optional GDP.

    `gdp` is {"total": usd|None, "year": int, "by_industry": {key: usd|None}}.
    """
    jobs = industries(rec)
    gdp = gdp or {}
    yields = {}
    for y in YIELDS:
        if y["key"] == "gold":
            yields["gold"] = gdp.get("total")
        else:
            vals = [jobs[k] for k in y["industries"]]
            yields[y["key"]] = None if any(v is None for v in vals) else sum(vals)
    labor = rec.get("B23025_003")
    unemployed = rec.get("B23025_005")
    income = rec.get("B19013_001")
    rent = rec.get("B25064_001")
    return {
        "population": rec.get("B01003_001"),
        "yields": yields,
        "jobs": jobs,
        "employed": rec.get("C24030_001"),
        "median_income": income,
        "median_rent": rent,
        "home_value": rec.get("B25077_001"),
        "unemployment": round(unemployed / labor, 4) if labor and unemployed is not None else None,
        "rent_burden": round(rent * 12 / income, 4) if rent and income else None,
        "gdp": gdp.get("total"),
        "gdp_year": gdp.get("year"),
        "gdp_by_industry": gdp.get("by_industry"),
        "gdp_undisclosed": gdp.get("undisclosed"),
        "gdp_estimated": gdp.get("estimated"),
    }


# CAGDP2 lines that are the sum of other lines. BEA withholds (D) a county's line to protect one business, but the
# parent and the siblings are often published, so the withheld value follows by subtraction.
GDP_IDENTITIES = [
    ("1", ["2", "83"]),
    ("2", ["91", "92"]),
    ("91", ["87", "11", "12"]),
    ("92", ["10", "88", "36", "45", "50", "59", "68", "75", "82"]),
    ("87", ["3", "6"]),
    ("88", ["34", "35"]),
    ("89", ["36", "10"]),
    ("90", ["12", "45"]),
    ("12", ["13", "25"]),
    ("50", ["51", "56"]),
    ("59", ["60", "64", "65"]),
    ("68", ["69", "70"]),
    ("75", ["76", "79"]),
]


# Apportioning order: the finest groups first, so a sector's remainder is split among as few lines as possible.
APPORTION_ORDER = ["87", "88", "89", "90", "12", "50", "59", "68", "75", "91", "92", "2", "1"]


def _exact(out: dict) -> bool:
    changed = False
    for parent, kids in GDP_IDENTITIES:
        terms = [parent, *kids]
        if any(t not in out for t in terms):
            continue
        unknown = [t for t in terms if out[t] is None]
        if len(unknown) != 1:
            continue
        u = unknown[0]
        known = sum(out[k] for k in kids if k != u)
        out[u] = round(out[parent] - known) if u != parent else round(known)
        changed = True
    return changed


def fill_suppressed(lines: dict, ref: dict | None = None, estimated: set | None = None) -> dict:
    """{line: usd|None} with withheld lines recovered.

    First exactly: an identity (parent = sum of its lines) with one unknown term gives it by subtraction. BEA
    suppresses complementary cells, so a county often has two or more unknown lines under a known parent; with
    `ref` (a fully disclosed row set, e.g. the nation) that remainder is then split among them in proportion to
    `ref`, and those lines are added to `estimated`.
    """
    out = dict(lines)
    while _exact(out):
        pass
    if ref is None:
        return out
    idents = dict(GDP_IDENTITIES)
    progress = True
    while progress:
        progress = False
        for parent in APPORTION_ORDER:
            kids = idents[parent]
            if out.get(parent) is None or any(k not in out for k in kids):
                continue
            unknown = [k for k in kids if out[k] is None]
            if len(unknown) < 2:
                continue
            rest = max(0.0, out[parent] - sum(out[k] for k in kids if out[k] is not None))
            weights = [max(0.0, ref.get(k) or 0.0) for k in unknown]
            tw = sum(weights)
            for k, wgt in zip(unknown, weights):
                out[k] = round(rest * (wgt / tw if tw > 0 else 1 / len(unknown)))
                if estimated is not None:
                    estimated.add(k)
            while _exact(out):
                pass
            progress = True
    return out


def gdp_profile(lines: dict | None, year: int, estimated: set | None = None) -> dict:
    """A BEA row set {line: usd|None} → the `gdp` argument of economy(). Withheld lines are recovered from their
    parent and sibling lines where possible; what stays withheld is reported as `undisclosed` (the total minus the
    disclosed industries), so shares can be taken of the real total."""
    if not lines:
        return {"total": None, "year": year, "by_industry": None, "undisclosed": None, "estimated": None}
    lines = fill_suppressed(lines)
    by = {k: lines.get(line) for k, line in GDP_LINES.items()}
    est = sorted(k for k, line in GDP_LINES.items() if estimated and line in estimated and by.get(k) is not None)
    total = lines.get("1")
    undisclosed = None
    if total is not None and any(v is None for v in by.values()):
        undisclosed = max(0, round(total - sum(v for v in by.values() if v is not None)))
    return {"total": total, "year": year, "by_industry": by, "undisclosed": undisclosed, "estimated": est or None}


def bea_combos(bea: dict, gaz_counties: dict) -> dict[str, list[str]]:
    """BEA combination areas → component county FIPS, by matching names to the Gazetteer.

    Virginia: 'Fairfax, Fairfax City + Falls Church, VA*' = Fairfax County + Fairfax city + Falls Church city.
    Hawaii: 'Maui + Kalawao, HI*' = Maui County + Kalawao County.
    """
    by_name = {(g["usps"], g["name"].lower()): geoid for geoid, g in gaz_counties.items()}
    out = {}
    for fips, name in bea["county_names"].items():
        if " + " not in name:
            continue
        body, _, st = name.rpartition(", ")
        st = st.rstrip("*")
        parts = re.split(r", | \+ ", body)
        names = [f"{parts[0]} County"] + [
            re.sub(r" City$", "", p) + (" city" if st == "VA" else " County") for p in parts[1:]
        ]
        comps = [by_name.get((st, n.lower())) for n in names]
        if None in comps:
            raise RuntimeError(f"cannot resolve BEA area {fips} {name!r} → {names}")
        out[fips] = comps
    return out


def sum_counties(fips_list: list[str], bea: dict, combos: dict, pop: dict, estimated: set | None = None) -> tuple[dict, bool]:
    """Add up BEA lines over counties. Returns ({line: usd|None}, split_used). Lines that needed an apportioned
    county value are added to `estimated`.

    Withheld county lines are first recovered from their parent and sibling lines (fill_suppressed: exactly where
    possible, else the parent's remainder split in the nation's proportions); a line is None if any county's value
    is still unknown. A combination area counts in full
    when all its parts are in the list, otherwise by the parts' share of population.
    """
    wanted = set(fips_list)
    part_of = {c: (combo, comps) for combo, comps in combos.items() for c in comps}
    shares: dict[str, float] = {}
    split = False
    for f in wanted:
        if f in bea["counties"]:
            shares[f] = 1.0
        elif f in part_of:
            combo, comps = part_of[f]
            if combo in shares:
                continue
            inside = [c for c in comps if c in wanted]
            if len(inside) == len(comps):
                shares[combo] = 1.0
            else:
                total = sum(pop.get(c) or 0 for c in comps)
                shares[combo] = sum(pop.get(c) or 0 for c in inside) / total if total else None
                split = True
        else:
            shares[f] = None  # not in BEA at all
    filled = {f: fill_suppressed(bea["counties"].get(f, {}), bea.get("nation"), estimated) for f in shares}
    out: dict[str, float | None] = {}
    for line in bea["lines"]:
        acc = 0.0
        for f, share in shares.items():
            v = filled[f].get(line)
            if v is None or share is None:
                acc = None
                break
            acc += v * share
        out[line] = round(acc) if acc is not None else None
    return out, split


# GB/T 4754 sections retain the browser's industry keys. Wholesale and retail
# are published together (F); S and T share the public administration slot.
GB = {
    "A": ("agriculture", "农林牧渔业"), "B": ("mining", "采矿业"), "C": ("manufacturing", "制造业"),
    "D": ("utilities", "电力、热力、燃气及水生产和供应业"), "E": ("construction", "建筑业"),
    "F": ("retail", "批发和零售业"), "G": ("transportation", "交通运输、仓储和邮政业"),
    "H": ("accommodation", "住宿和餐饮业"), "I": ("information", "信息传输、软件和信息技术服务业"),
    "J": ("finance", "金融业"), "K": ("real_estate", "房地产业"), "L": ("admin", "租赁和商务服务业"),
    "M": ("professional", "科学研究和技术服务业"), "N": ("management", "水利、环境和公共设施管理业"),
    "O": ("other", "居民服务、修理和其他服务业"), "P": ("education", "教育"),
    "Q": ("health", "卫生和社会工作"), "R": ("arts", "文化、体育和娱乐业"),
    "S": ("public_admin", "公共管理、社会保障和社会组织"), "T": ("public_admin", "国际组织"),
}
CN_INDUSTRIES = {key: label for key, label in GB.values()} | {
    "public_admin": "公共管理、社会保障、社会组织及国际组织", "wholesale": "批发业（已合并入批发和零售业）"}
SECTIONS = {"food": "A", "production": "BCDE", "gold": "", "science": "IM", "culture": "PR"}
CN_YIELDS = [
    {**y, "label": label, "industries": [GB[k][0] for k in SECTIONS[y["key"]]],
     "unit": "cny" if y["key"] == "gold" else "workers",
     "description": "地区生产总值（当年价人民币元）" if y["key"] == "gold" else
                    "、".join(GB[k][1] for k in SECTIONS[y["key"]]) + "就业人数"}
    for y, label in zip(YIELDS, ("粮食", "生产力", "金币", "科技", "文化"))
]


def section_sum(workers, codes):
    values = [workers.get(k) for k in codes]
    return sum(values) if all(v is not None for v in values) else None


def disclosed_sum(workers, codes, *, min_sections=1, require_any=()):
    """Sum disclosed sections for regional labor tables (e.g. HK/Macao/Taiwan) that omit negligible sectors."""
    exact = section_sum(workers, codes)
    if exact is not None:
        return exact
    observed = {k: v for k, v in workers.items() if v is not None}
    if len(observed) < min_sections:
        return None
    if require_any and not any(k in observed for k in require_any):
        return None
    vals = [observed[k] for k in codes if k in observed]
    return sum(vals) if vals else None


POP_SPECIAL_META = {
    "810000": {
        "definition": "期末总人口（修订值）",
        "point_in_time": "2025 年底",
        "revision": "2026-08-18 修订",
        "components": {"usual_residents": 7242100, "mobile_residents": 266600},
        "source": "香港政府统计处",
        "source_url": "https://www.info.gov.hk/gia/general/202608/18/P2026081800249p.htm",
    },
    "710000": {
        "definition": "户籍登记人口",
        "point_in_time": "2025 年底",
        "revision": "2025 年 12 月户籍统计",
        "source": "台湾内政部户政司",
        "source_url": "https://www.moi.gov.tw/News_Content.aspx?Create=1&n=2&s=335870",
    },
    "820000": {
        "definition": "期末总人口",
        "point_in_time": "2025 年底",
        "revision": "2025 年人口统计",
        "source": "澳门统计暨普查局",
        "source_url": "https://www.gov.mo/zh-hans/news/893749/?noredirect=zh_hans",
    },
    "220500": {
        "definition": "年末常住人口（不含省直管梅河口市）",
        "point_in_time": "2025 年末（2010 年含梅河口，2020 年起不含）",
        "breaks": [2020],
        "scope_note": "2020 年起采用通化市统计公报不含省直管梅河口市口径；2010 年含梅河口（2,324,439 人），折线于 2020 年断开，增速仅按 2020–2025 连续段计算。",
        "source": "吉林省七普公报、通化市 2025 统计公报",
        "source_url": "https://tjj.jl.gov.cn/tjsj/tjgb/ndgb/202609/t20260908_3668976.html",
    },
    "460400": {
        "definition": "年末常住人口（含洋浦经济开发区）",
        "point_in_time": "2025 年末（2010、2020 为普查时点）",
        "scope_note": "2010（六普 932,362）、2020（七普 954,259）与 2025（公报年末 1,028,700）均统一采用含洋浦经济开发区口径；普查时点与年末时点存在口径差异。",
        "source": "海南省六普/七普公报、儋州年鉴表 3-7、儋州 2025 公报",
        "source_url": "https://www.danzhou.gov.cn/danzhou/zfxxgkzl/bm/tjj/gkml/202604/t20260424_4065555.html",
    },
}


def _pop_meta(code, pop_year):
    if code in POP_SPECIAL_META:
        return dict(POP_SPECIAL_META[code])
    if pop_year == 2020:
        return {"definition": "七普常住人口", "point_in_time": "2020-11-01 普查时点"}
    if pop_year:
        return {"definition": "年末常住人口", "point_in_time": f"{pop_year} 年末"}
    return None


def area_profile(econ, living, level, code):
    from .growth import population_profile

    area = econ["areas"][level][code]
    workers = econ["employment"].get(code, {})
    jobs = {key: workers.get(k) for k, (key, _) in GB.items()}
    jobs.update(wholesale=None, public_admin=disclosed_sum(workers, "ST", min_sections=10, require_any=("S",)))
    special = POP_SPECIAL_META.get(code, {})
    pop = population_profile(econ["series"].get(code, {}), breaks=special.get("breaks"))
    liv = living[level].get(code, {})
    home_val = liv.get("home_cny_m2")
    urb, rur = area.get("urban_income_cny"), area.get("rural_income_cny")
    poverty_val = round(urb / rur, 6) if urb is not None and rur else None
    bb_val = round(liv["broadband_pct"] / 100, 6) if liv.get("broadband_pct") is not None else None
    out = {
        **pop,
        "pop_meta": _pop_meta(code, pop["population_year"]),
        "jobs": jobs, "employed": disclosed_sum(workers, GB, min_sections=10),
        "yields": {k: section_sum(workers, codes) if codes else area["gdp_cny"] for k, codes in SECTIONS.items()},
        "gdp": area["gdp_cny"], "gdp_year": area["year"], "gdp_by_industry": None,
        "gdp_estimated": None, "gdp_undisclosed": None,
        "gdp_note": area.get("gdp_note") or None,
        "gdp_per_capita_official": area.get("gdp_per_capita_official"),
        "gdp_per_capita_note": area.get("gdp_per_capita_note") or None,
        "median_income": area["disposable_income_cny"],
        "income_year": area.get("income_year") if area["disposable_income_cny"] is not None else None,
        "poverty": poverty_val,
        "poverty_year": area.get("income_year") if poverty_val is not None else None,
        "urban_income": urb,
        "rural_income": rur,
        "broadband": bb_val,
        "commute": liv.get("commute_min"),
        "uninsured": liv.get("beds_per_1000"),
        "median_rent": None,
        "home_value": home_val,
        "home_year": liv.get("year") if home_val is not None else None,
        "rent_burden": None, "unemployment": None,
    }
    if code in econ.get("fx", {}):
        out["gdp_fx"] = econ["fx"][code]
    return out
