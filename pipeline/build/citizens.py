"""City citizen rows from the seventh census, with Hamilton figure allocation."""
from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web

REQUIRES = ["cn_census", "cn_economy", "cities.json"]
PRODUCES = ["citizens.json"]

FIGURES = {"workforce": 20, "age": 10, "commute": 10}
SPECIALIST_HIGH = 1.5
SPECIALIST_LOW = 0.67
MIN_SHARE = 0.01
MAX_HIGH, MAX_LOW = 4, 2  # specialists kept: the strongest over- and under-represented categories
GROUPS = {
    "workforce": [
        {'key': 'executive', 'icon': 'c-executive', 'label': '管理人员', 'lines': '七普 workforce/executive'},
        {'key': 'engineer', 'icon': 'c-engineer', 'label': '技术人员', 'lines': '七普 workforce/engineer'},
        {'key': 'scholar', 'icon': 'c-scholar', 'label': '教学文艺人员', 'lines': '七普 workforce/scholar'},
        {'key': 'healer', 'icon': 'c-healer', 'label': '医疗人员', 'lines': '七普 workforce/healer'},
        {'key': 'service', 'icon': 'c-service', 'label': '服务人员', 'lines': '七普 workforce/service'},
        {'key': 'clerk', 'icon': 'c-clerk', 'label': '办事与销售人员', 'lines': '七普 workforce/clerk'},
        {'key': 'farmer', 'icon': 'c-farmer', 'label': '农林牧渔人员', 'lines': '七普 workforce/farmer'},
        {'key': 'builder', 'icon': 'c-builder', 'label': '建设施工人员', 'lines': '七普 workforce/builder'},
        {'key': 'maker', 'icon': 'c-maker', 'label': '生产运输人员', 'lines': '七普 workforce/maker'},
    ],
    "age": [
        {'key': 'child', 'icon': 'c-child', 'label': '少年儿童', 'lines': '七普 age/child'},
        {'key': 'young', 'icon': 'c-young', 'label': '青年', 'lines': '七普 age/young'},
        {'key': 'midlife', 'icon': 'c-midlife', 'label': '中年', 'lines': '七普 age/midlife'},
        {'key': 'elder', 'icon': 'c-elder', 'label': '老年', 'lines': '七普 age/elder'},
    ],
    "commute": [
        {'key': 'drove_alone', 'icon': 'c-car', 'label': '私家车', 'lines': '未公布'},
        {'key': 'carpool', 'icon': 'c-carpool', 'label': '电动两轮车', 'lines': '未公布'},
        {'key': 'transit', 'icon': 'c-transit', 'label': '公交轨道', 'lines': '未公布'},
        {'key': 'walk', 'icon': 'c-walk', 'label': '步行', 'lines': '未公布'},
        {'key': 'other', 'icon': 'c-bike', 'label': '骑行与其他', 'lines': '未公布'},
        {'key': 'home', 'icon': 'c-home', 'label': '居家', 'lines': '未公布'},
    ],
    "education": [
        {'key': 'less_than_hs', 'icon': 'c-edu0', 'label': '高中以下', 'lines': '七普 education/less_than_hs'},
        {'key': 'high_school', 'icon': 'c-edu1', 'label': '高中', 'lines': '七普 education/high_school'},
        {'key': 'some_college', 'icon': 'c-edu2', 'label': '大专', 'lines': '七普 education/some_college'},
        {'key': 'bachelors', 'icon': 'c-edu3', 'label': '本科', 'lines': '七普 education/bachelors'},
        {'key': 'graduate', 'icon': 'c-edu4', 'label': '研究生', 'lines': '七普 education/graduate'},
    ],
    "nativity": [
        {'key': 'born_in_state', 'icon': 'c-local', 'label': '本地户籍', 'lines': '七普 nativity/born_in_state'},
        {'key': 'other_state', 'icon': 'c-newcomer', 'label': '本省外市', 'lines': '七普 nativity/other_state'},
        {'key': 'native_abroad', 'icon': 'c-abroad', 'label': '港澳台及外籍（未单列）', 'lines': '七普 nativity/native_abroad'},
        {'key': 'foreign_born', 'icon': 'c-immigrant', 'label': '省外流入', 'lines': '七普 nativity/foreign_born'},
    ],
}
ROW_LABELS = {"workforce": "就业人口职业构成", "age": "年龄构成", "commute": "通勤方式",
              "education": "受教育程度", "nativity": "人口来源地"}

def largest_remainder(values: dict[str, float], n: int) -> dict[str, int]:
    """Integer counts summing exactly to n, proportional to `values` (Hamilton's method).

    Ties in the remainders go to the larger value, then to the earlier key, so the result is deterministic.
    Negative values count as 0. All-zero input → all zeros.
    """
    keys = list(values)
    vals = [max(0.0, float(values[k] or 0)) for k in keys]
    total = sum(vals)
    if total <= 0 or n <= 0:
        return {k: 0 for k in keys}
    quotas = [v * n / total for v in vals]
    base = [math.floor(q) for q in quotas]
    left = n - sum(base)
    order = sorted(range(len(keys)), key=lambda i: (-(quotas[i] - base[i]), -vals[i], i))
    for i in order[:left]:
        base[i] += 1
    return dict(zip(keys, base))


def row(rec: dict | None, name: str) -> dict | None:
    data = (rec or {}).get(name)
    if not data:
        return None
    counts = {g["key"]: data.get(g["key"]) for g in GROUPS[name]}
    if name == "nativity":
        # A structural zero in this source means the group was not tabulated.
        counts["native_abroad"] = None
    if any(v is None for k, v in counts.items() if (name, k) != ("nativity", "native_abroad")):
        return None
    total = sum(v for v in counts.values() if v is not None)
    if not total:
        return None
    out = {"total": total, "counts": counts,
           "shares": {k: round(v / total, 4) if v is not None else None for k, v in counts.items()}}
    if name in FIGURES:
        out["figures"] = largest_remainder(counts, FIGURES[name])
    if name == "age":
        out["median"] = None
    if name == "education":
        out["bachelors_plus"] = round((counts["bachelors"] + counts["graduate"]) / total, 4)
    if name == "nativity":
        out["foreign_born"] = out["shares"]["foreign_born"]
        out["born_in_state"] = out["shares"]["born_in_state"]
    return out


def specialists(r: dict, nat: dict) -> list[dict]:
    hi, lo = [], []
    for name in GROUPS:
        a, b = r.get(name), nat.get(name)
        if not a or not b:
            continue
        for k, n in a["counts"].items():
            if n is None or b["counts"][k] is None:
                continue
            s, ns = n / a["total"], b["counts"][k] / b["total"]
            if not ns or (s < MIN_SHARE and ns < MIN_SHARE):
                continue
            ratio = s / ns
            item = {"row": name, "key": k, "share": round(s, 3), "national": round(ns, 3), "ratio": round(ratio, 2)}
            if ratio >= SPECIALIST_HIGH:
                hi.append(item)
            elif ratio <= SPECIALIST_LOW:
                lo.append(item)
    hi.sort(key=lambda x: -x["ratio"])
    lo.sort(key=lambda x: x["ratio"])
    return hi[:MAX_HIGH] + lo[:MAX_LOW]


def full_row(rec: dict | None, nat: dict | None, reliable: bool) -> dict | None:
    parts = {name: row(rec, name) for name in GROUPS}
    if all(v is None for v in parts.values()):
        return None
    if nat is not None:
        parts["specialists"] = specialists(parts, nat)
    parts["reliable"] = reliable
    return parts


# Only cite causes directly verifiable from local raw tables (counties.csv / city_members.csv).
COVERAGE_REASONS = {
    "220500": "县级七普汇总包含行政代管的省直管梅河口市（220581，509,336 人），与市级 2020 公报差额完全一致",
    "330100": "市民分组原表系按 2021 年区划调整前七普分县表汇总（9,962,374 人，未含原下城区、原江干区）；区县人口表已按 2021 年新区划七普公报校准至 11,936,010 人",
}


def _coverage(cid: str, row: dict | None, series: dict) -> dict | None:
    if not row or not row.get("age"):
        return None
    p20 = series.get(cid, {}).get("2020") or series.get(cid, {}).get(2020)
    age_total = row["age"]["total"]
    if not p20 or not age_total:
        return None
    diff = age_total - p20
    ratio = round(age_total / p20, 4)
    partial = abs(diff) / p20 > 0.05
    if not partial:
        return {"age_total": age_total, "city_pop_2020": p20, "ratio": ratio, "diff": diff, "partial": False, "reason": None}
    reason = COVERAGE_REASONS.get(
        cid,
        "按七普县级成员表汇总，与 2020 年全市统计口径存在差额（可能涉及单列开发区、托管或代管区划边界等，具体分项未逐城核实）",
    )
    return {"age_total": age_total, "city_pop_2020": p20, "ratio": ratio, "diff": diff, "partial": True, "reason": reason}


def build() -> None:
    groups = load_interim("cn_census")["groups"]
    series = load_interim("cn_economy")["series"]
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf8"))
    national = full_row(groups["000000"], None, True)
    national.pop("reliable")
    national["specialists"] = []
    out = {}
    for c in cities:
        r = full_row(groups.get(c["id"]), national, True)
        if r is not None:
            cov = _coverage(c["id"], r, series)
            if cov is not None:
                r["coverage"] = cov
        out[c["id"]] = r
    doc = {
        "version": 1, "vintage": "第七次全国人口普查（2020）", "year": 2020,
        "sources": ["cn_census"], "figures": FIGURES, "rows": ROW_LABELS, "groups": GROUPS,
        "rule": {"specialist_high": SPECIALIST_HIGH, "specialist_low": SPECIALIST_LOW,
                 "min_share": MIN_SHARE, "max_high": MAX_HIGH, "max_low": MAX_LOW,
                 "text": "按最大余数法分配小人。各组与全国同口径占比比较。通勤方式无分市统计；来源地以已列人数为分母，港澳台及外籍未单列。43 座县级汇总与 2020 全市人口相差超 5% 的城市均标明实际覆盖人数与口径差异。"},
        "national": national,
        "cities": out,
    }
    write_web("citizens.json", doc)


# ---------------------------------------------------------------------------------------------- check


def _check_row(cid: str, r: dict, bad) -> None:
    for name in GROUPS:
        if name not in r:
            bad(f"{cid}: missing row {name!r}")
            continue
        v = r[name]
        if v is None:
            continue
        keys = [g["key"] for g in GROUPS[name]]
        if list(v.get("counts", {})) != keys or list(v.get("shares", {})) != keys:
            bad(f"{cid}: {name} categories differ from groups")
            continue
        if any(not isinstance(x, int) or x < 0 for k, x in v["counts"].items()
               if not (name == "nativity" and k == "native_abroad" and x is None)):
            bad(f"{cid}: {name} invalid counts")
            continue
        if sum(x for x in v["counts"].values() if x is not None) != v["total"]:
            bad(f"{cid}: {name} counts disagree with total")
        if name in FIGURES:
            f = v.get("figures") or {}
            if list(f) != keys or sum(f.values()) != FIGURES[name]:
                bad(f"{cid}: {name} figures must cover every category and sum to {FIGURES[name]}")


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    p = web_dir / "citizens.json"
    if not p.exists():
        return [("NOTE", "citizens.json: missing (optional, skipped)")]
    out: list[tuple[str, str]] = []
    bad = lambda m: out.append(("FAIL", f"citizens.json: {m}"))  # noqa: E731
    try:
        doc = json.loads(p.read_text())
    except ValueError as exc:
        return [("FAIL", f"citizens.json: invalid JSON ({exc})")]
    if not isinstance(doc, dict):
        return [("FAIL", "citizens.json: top level is not an object")]
    for k in ("version", "vintage", "year", "sources", "figures", "groups", "national", "cities"):
        if k not in doc:
            bad(f"missing key {k!r}")
    if out:
        return out
    sp = web_dir / "sources.json"
    if sp.exists() and isinstance(doc["sources"], list):
        try:
            known = {x.get("id") for x in json.loads(sp.read_text()) if isinstance(x, dict)}
        except (ValueError, AttributeError):
            known = None
        if known is not None and set(doc["sources"]) - known:
            out.append(("WARN", f"citizens.json: sources missing from sources.json: {sorted(set(doc['sources']) - known)}"))
    if doc["version"] != 1:
        bad(f"version {doc['version']!r} != 1")
    if doc["figures"] != FIGURES:
        bad(f"figures {doc['figures']} != {FIGURES}")
    for name, gs in GROUPS.items():
        got = [g.get("key") for g in doc["groups"].get(name, [])]
        if got != [g["key"] for g in gs]:
            bad(f"groups.{name} keys {got} differ from the contract")
        for g in doc["groups"].get(name, []):
            if not g.get("label") or not g.get("lines"):
                bad(f"groups.{name}.{g.get('key')}: label and lines are required")
    if not isinstance(doc["national"], dict):
        bad("national row missing")
    else:
        _check_row("national", doc["national"], bad)
    cities = doc["cities"] if isinstance(doc["cities"], dict) else {}
    cp = web_dir / "cities.json"
    if cp.exists():
        try:
            ids = {c.get("id") for c in json.loads(cp.read_text()) if isinstance(c, dict)}
        except (ValueError, TypeError, AttributeError):
            ids = None
        if ids is not None:
            if ids - set(cities):
                bad(f"{len(ids - set(cities))} cities.json ids missing, e.g. {sorted(ids - set(cities))[:3]}")
            if set(cities) - ids:
                bad(f"{len(set(cities) - ids)} ids not in cities.json")
    n_null = 0
    row_null = {name: 0 for name in GROUPS}
    for cid, r in cities.items():
        if r is None:
            n_null += 1
            continue
        _check_row(cid, r, bad)
        for name in GROUPS:
            if r.get(name) is None:
                row_null[name] += 1
        if not isinstance(r.get("reliable"), bool):
            bad(f"{cid}: reliable must be a boolean")
    if any(lv == "FAIL" for lv, _ in out[:50]):
        return out[:50]
    out.append(("PASS", f"citizens.json: {len(cities)} cities, {n_null} with no census composition tables"))
    out.append(("NOTE", "citizens.json: cities without a row (not published): "
                + ", ".join(f"{k} {v}" for k, v in row_null.items())))
    return out
