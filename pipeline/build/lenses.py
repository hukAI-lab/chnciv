"""County and land lenses on the China hex grid."""
import json
import math
from collections import Counter
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from .counties import fields

REQUIRES = ["_world", "counties.json"]
PRODUCES = ["lenses.json"]

STYLE = {
    'income': ('l-income', '💵', ['#3a1c0b', '#7a4413', '#b8781f', '#e3b23c', '#f6e27f', '#fffbe0']),
    'home': ('l-home', '🏠', ['#0b2a2e', '#165a5c', '#2f8f83', '#7cc29a', '#d4ecb0', '#ffffe0']),
    'poverty': ('l-poverty', '🥣', ['#03051a', '#4c1d4b', '#a11a5b', '#e83f3f', '#f69c73', '#faebdd']),
    'age': ('l-age', '🎂', ['#00224e', '#35456c', '#666970', '#948e77', '#c8b866', '#fee838']),
    'foreign_born': ('l-foreign-born', '🌍', ['#0b0405', '#382a54', '#395d9c', '#3497a9', '#60ceac', '#def5e5']),
    'bachelors': ('l-degrees', '🎓', ['#08203e', '#0f4c81', '#2a7fc1', '#5fa8e0', '#a6d1f2', '#eaf5ff']),
    'broadband': ('l-broadband', '📡', ['#1a0a2e', '#3f1d6b', '#6a3fa0', '#9a72c9', '#c9a9e6', '#f3e8ff']),
    'commute': ('l-commute', '🚗', ['#2b0b1e', '#5e1742', '#93275f', '#c84f7c', '#ea8fa8', '#fbd9e1']),
    'homeownership': ('l-homeownership', '🔑', ['#1c1a05', '#45410f', '#76701d', '#a8a033', '#d4ce62', '#f8f6c4']),
    'uninsured': ('l-uninsured', '🩺', ['#1a0505', '#4a0f0f', '#80201a', '#b8452b', '#e07b54', '#f9c9a8']),
    'forest': ('l-forest', '🌲', ['#0b1f0f', '#14401c', '#1f6b2b', '#3a9443', '#7fc07a', '#d5efcd']),
    'farmland': ('l-farmland', '🚜', ['#141d05', '#2f4510', '#557019', '#84a02a', '#b8cf55', '#eef7b8']),
    'developed': ('l-developed', '🏙️', ['#121218', '#2c2c3c', '#4b4b66', '#727294', '#a3a3c2', '#e2e2f0']),
}


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    """[2nd, 98th] percentile of the non-null hex values, rounded outward; positive values only on a log scale."""
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(0.02 * (len(vals) - 1))], vals[int(0.98 * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]



def _spread(weights, cvals: list, digits: int) -> list:
    """Population-weighted mean of the county values over each hex's parts (None where no part has a value)."""
    out = [None] * len(weights)
    for i, parts in enumerate(weights):
        vals = [(cvals[k], p) for k, p in parts if cvals[k] is not None]
        wsum = sum(p for _, p in vals)
        if wsum:
            out[i] = round(sum(v * p for v, p in vals) / wsum, digits)
    return out


GROUPS = {"people": "人口", "prosperity": "民生", "knowledge": "科教", "life": "日常生活",
          "faith": "方言文化", "hazards": "灾害", "land": "土地"}
# (lens id, county column, group)
METRICS = [
    ("density", "density", "people"), ("income", "income", "prosperity"), ("home", "home_value", "prosperity"),
    ("poverty", "poverty", "prosperity"), ("age", "median_age", "people"), ("foreign_born", "foreign_born", "people"),
    ("bachelors", "bachelors", "knowledge"), ("broadband", "broadband", "knowledge"), ("commute", "commute", "life"),
    ("homeownership", "homeownership", "life"), ("uninsured", "uninsured", "life"),
    ("forest", "forest", "land"), ("farmland", "crop", "land"), ("developed", "developed", "land"),
    ("faith", "faith", "faith"), ("faith_tradition", "faith_tradition", "faith"),
    ("amenities", "amenities", "life"), ("disasters", "disasters", "hazards"), ("veterans", "veterans_pct", "people"),
]
STYLE.update({
    "density": ("l-people", "👥", ["#132436", "#286468", "#8ba668", "#ffe48b"]),
    "faith": ("l-faith", "🏛️", ["#241435", "#693e73", "#bf8194", "#ffe9c0"]),
    "faith_tradition": ("l-faith-tradition", "🗺️", []),
    "amenities": ("l-amenities", "🎭", ["#3b0a1e", "#b9534f", "#c9d97a", "#7ecf8e"]),
    "disasters": ("l-disasters", "🌪️", ["#14161f", "#5b3466", "#cf6a4a", "#f4b860"]),
    "veterans": ("l-veterans", "👥", ["#0d1a12", "#3b6340", "#a9b46a", "#ece2a6"]),
})
CATEGORIES = [
    {"id": key, "name": name, "color": color} for key, name, color in (
        ("mandarin_north", "北方官话", "#cf7848"), ("mandarin_central", "中原/兰银官话", "#efb856"),
        ("mandarin_southwest", "西南官话", "#b3bf56"), ("mandarin_jianghuai", "江淮官话", "#89cfa1"),
        ("jin", "晋语", "#a87553"), ("wu", "吴语", "#538dcc"), ("yue", "粤语", "#ab5aa2"),
        ("min", "闽语", "#498f90"), ("hakka", "客家话", "#e199bb"), ("xiang", "湘语", "#aa85d2"),
        ("gan", "赣语", "#6970b2"), ("hui_ping", "徽语/平话", "#e0ce92"),
        ("minority", "少数民族语言文化区", "#62945e"))
]


def population_weights(w, rows):
    # Coastal and border hexes can sample a neighbouring province. Keep county statistics inside their owner.
    hits = [Counter(k for k in samples if k >= 0 and rows[k]["geoid"][:2] == w["states"][owner])
            for owner, samples in zip(w["owner"], w["county_samples"])]
    totals = Counter()
    for cell in hits:
        totals.update(cell)
    weights = [[] for _ in hits]
    for i, cell in enumerate(hits):
        for k, n in cell.items():
            pop = rows[k]["population"]
            if pop is not None:
                weights[i].append((k, pop * n / totals[k]))
    for k, row in enumerate(rows):
        if k not in totals and row["cell"] is not None and row["population"] is not None:
            weights[row["cell"]].append((k, row["population"]))
    return weights


def build():
    w = load_interim("_world")
    doc = json.loads((WEB_DATA / "counties.json").read_text(encoding="utf8"))
    rows = [dict(zip(doc["columns"], row)) for row in doc["rows"]]
    schema = {f["key"]: f for f in fields()}
    weights = population_weights(w, rows)
    area = 1.5 * math.sqrt(3) * w["grid"]["radius"] ** 2
    category_ids = {cat["id"]: i for i, cat in enumerate(CATEGORIES)}
    out = []
    for lid, col, group in METRICS:
        f = schema[col]
        icon, emoji, ramp = STYLE[lid]
        fmt = f["format"]
        description = f["description"]
        note = ""
        scale = "log" if lid in ("density", "home") else "linear"
        extra = {}
        if group == "land":
            vals = [v / 100 if o >= 0 and cover else None
                    for v, o, cover in zip(w["pct"][col], w["owner"], w["cover"])]
            description = f"EarthEnv 地表覆盖：{f['label']}占陆地面积比例。"
            note = "按格内有效陆地样本统计，无有效样本留空。"
        elif lid == "density":
            vals = []
            for samples, parts in zip(w["county_samples"], weights):
                land = sum(k >= 0 for k in samples) / 7 or 1
                vals.append(round(sum(p for _, p in parts) / (land * area), 4) if parts else None)
            note = "地图按七点采样分配县人口，未命中县归入代表格，再除以格内陆地面积。"
        elif lid in ("faith_tradition", "commute", "disasters"):
            vals = [rows[k][col] if o >= 0 and k >= 0 else None for o, k in zip(w["owner"], w["county"])]
            if lid == "faith_tradition":
                vals = [category_ids[v] if v is not None else None for v in vals]
                ramp = [c["color"] for c in CATEGORIES]
                extra["categories"] = CATEGORIES
                fmt = "category"
                note = "覆盖全部 2,875 县（含 609 县精校与少数民族语言区口径）；混合格取主县类别。"
            elif lid == "commute":
                description = "重点城市常住居民平均单程通勤时长（所属城市平均、2023 年观测、2024 年报告）。"
                note = "参考底图：中规院 45 座城市平均单程通勤时长（2023 年观测、2024 年报告），按所属城市展示，非分县实测。"
            else:
                note = "混合格取主县去重事件数；台湾省（155 次）为省级汇总，不与单县直接排位。"
        else:
            vals = _spread(weights, [r[col] for r in rows], 5)
            # Do not paint a county with an unpublished value using its neighbour's estimate.
            # Some small areas have an observation but no usable population weight.
            for i, k in enumerate(w["county"]):
                primary = rows[k][col] if w["owner"][i] >= 0 and k >= 0 else None
                if primary is None or vals[i] is None:
                    vals[i] = primary
            fallback_notes = {
                "income": "参考底图：北京 16 区为 2024 年区级实测，其余 35 城取 2024 市级参考值、余下区县取 2024 省级参考值（非全国分县实测）；混合格按人口加权。",
                "home": "参考底图：35 城取 2024 市级参考值，其余区县取 2024 省级参考值（当前无全国分县实测）；混合格按人口加权。",
                "poverty": "参考底图：通州/昌平/怀柔为 2024 区级实测，其余重点城市取市级、余下区县取省级参考值；混合格按人口加权。",
                "broadband": "参考底图：2024 省级参考口径（非分县实测）；混合格在本省内按人口加权，主县缺测留空。",
                "uninsured": "参考底图：2024 省级参考口径（台湾缺测，非分县实测）；混合格按人口加权。",
                "amenities": "参考底图：2024 省级床位/绿地与 31 城实测 PM2.5 合成（非分县实测）；混合格按人口加权。",
            }
            note = fallback_notes.get(lid, "混合格在本省内按人口加权；主县缺测留空。")
        if lid in ("income", "home", "poverty", "broadband", "commute", "uninsured", "amenities"):
            extra["ref_layer"] = True
            extra["ref_col"] = col
        elif lid == "disasters":
            extra["ref_col"] = col
        domain = [0, len(CATEGORIES) - 1] if fmt == "category" else percentile_domain(vals, scale == "log")
        if domain is None or domain[0] == domain[1]:
            raise ValueError(f"No usable display domain for {lid}")
        out.append({"id": lid, "group": group, "name": f["label"], "icon": icon, "emoji": emoji,
                    "unit": f["unit"] or "占比", "format": fmt, "scale": scale, "domain": domain,
                    "ramp": ramp, "higher_is": f["higher_is"], "source": f["source"], "note": note,
                    "description": description, "values": vals, **extra})
    write_web("lenses.json", {"vintage": doc["vintage"], "groups": [{"id": k, "name": v} for k, v in GROUPS.items()],
                              "lenses": out})


def check(web_dir):
    path = Path(web_dir) / "lenses.json"
    if not path.exists():
        return [("NOTE", "lenses.json missing")]
    doc = json.loads(path.read_text(encoding="utf8"))
    by_id = {l["id"]: l for l in doc["lenses"]}
    if set(by_id) != {k for k, _, _ in METRICS}:
        return [("FAIL", "expected all 19 China county lenses")]
    if by_id["faith_tradition"].get("categories") != CATEGORIES:
        return [("FAIL", "dialect category definitions differ from the 13 published groups")]
    if any(not l.get("note") or not any(v is not None for v in l["values"]) for l in by_id.values()):
        return [("FAIL", "missing lens coverage or methodology")]
    return [("PASS", "19 statistical lenses with methodology, including 13 dialect regions")]
