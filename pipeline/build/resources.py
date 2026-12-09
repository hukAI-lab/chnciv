"""China's major electricity, mineral and fuel sites on the game grid."""

from collections import defaultdict
import re

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ._cn_layers import Locator, read_json

REQUIRES = ["_world", "cn_boundaries", "cn_energy", "cities.json"]
PRODUCES = ["resources.json"]

PLANT_MIN = {"hydro": 250, "coal_plant": 1000, "gas_plant": 800, "pumped_storage": 1000}
CLUSTER_MIN = {"wind": 500, "solar": 500, "battery": 200, "geothermal": 10}
NOT_ADDITIVE = {"oil", "gas"}
SUMMARY_NOTE = "仅汇总入图点位。跨省合并点按原始坐标分省计入装机；离岸油气田绘图吸附至最近陆格，统计归属仅计入全国、不计入省市；油气田面积不累加。"

TYPE_STYLE = [
    ('nuclear', '核电站', 'energy', '☢️', '#e8d44d'),
    ('hydro', '水电站', 'energy', '💧', '#3fa7d6'),
    ('coal_mine', '煤矿', 'mineral', '⛏️', '#4a4038'),
    ('gold', '金矿', 'mineral', '🥇', '#d4af37'),
    ('copper', '铜矿', 'mineral', '🥉', '#b87333'),
    ('iron', '铁矿', 'mineral', '⛓️', '#8a4b2a'),
    ('silver', '银矿', 'mineral', '🥈', '#b8c0c8'),
    ('platinum', '铂族金属矿', 'mineral', '💍', '#9fb4c7'),
    ('molybdenum', '钼矿', 'mineral', '🔩', '#6f7f8f'),
    ('lead_zinc', '铅锌矿', 'mineral', '🪨', '#7d8a99'),
    ('rare_earths', '稀土矿', 'mineral', '🧲', '#b05fc7'),
    ('uranium', '铀矿', 'mineral', '⚛️', '#6fcf3f'),
    ('coal_plant', '燃煤电厂', 'energy', '🏭', '#5a5a5a'),
    ('gas_plant', '燃气电厂', 'energy', '⚡', '#f08a24'),
    ('geothermal', '地热电站', 'energy', '♨️', '#d9534f'),
    ('pumped_storage', '抽水蓄能电站', 'energy', '🔄', '#2f7fb8'),
    ('wind', '风电基地', 'energy', '🌬️', '#9fd8cb'),
    ('solar', '光伏基地', 'energy', '☀️', '#ffc93c'),
    ('battery', '电池储能电站', 'energy', '🔋', '#7bc96f'),
    ('oil', '油田', 'energy', '🛢️', '#3a2f2a'),
    ('gas', '气田', 'energy', '🔥', '#8fb3c9'),
]


UNIT_LABELS = {
    "km² play area": "平方公里",
    "tonnes/yr": "吨/年",
    "Mt ore/yr": "百万吨矿石/年",
    "kt Cu/yr": "千吨铜/年",
    "kt Mo/yr": "千吨钼/年",
    "kt Pb+Zn/yr": "千吨铅锌/年",
    "kt REO/yr": "千吨稀土氧化物/年",
    "t Ag/yr": "吨银/年",
    "t Au/yr": "吨金/年",
    "t PGE/yr": "吨铂族/年",
    "t U/yr": "吨铀/年",
}


def _clean_name(name):
    return re.sub(r"\bBejing\b", "Beijing", name) if isinstance(name, str) else name


def resource_types(minerals):
    units = defaultdict(set)
    for row in minerals:
        if row["unit"] is not None:
            units[row["type"]].add(UNIT_LABELS.get(row["unit"], row["unit"]))
    types = []
    for tid, name, category, emoji, color in TYPE_STYLE:
        if tid in units:
            if len(units[tid]) != 1:
                raise ValueError(f"Inconsistent units for {tid}: {units[tid]}")
            unit = next(iter(units[tid]))
            description = "本地名录中的大型矿区与主力油气田；同格同类合并。"
            if tid in NOT_ADDITIVE:
                description += "单点展示代表油气田面积；离岸油气田绘于最近的国内陆地格。"
        else:
            unit = "MW"
            if tid in CLUSTER_MIN:
                description = f"同格装机合计至少 {CLUSTER_MIN[tid]:,} MW。"
            elif tid in PLANT_MIN:
                description = f"单站装机至少 {PLANT_MIN[tid]:,} MW。"
            else:
                description = "本地名录中的全部在运核电站。"
        types.append({"id": tid, "name": name, "category": category, "emoji": emoji, "icon": f"r-{tid}",
                      "color": color, "unit": unit, "description": description, "source": "cn_energy"})
    return types


def _item(group, value, *, additive=True):
    lead, at, _ = max(group, key=lambda entry: (entry[2] is not None, entry[2] or 0))
    names = [_clean_name(row["name"]) for row, _, _ in group]
    out = {"type": lead["type"], "name": _clean_name(lead["name"]), "value": value, "year": lead["year"],
           "source_ids": [row["id"] for row, _, _ in group], "detail": "、".join(names),
           **{k: at[k] for k in ("cell", "x", "y", "state", "cbsa")}}
    if at.get("offshore"):
        out["offshore"] = True
        out["raw_lon"] = at["raw_lon"]
        out["raw_lat"] = at["raw_lat"]
    if additive:
        by_state = defaultdict(float)
        by_cbsa = defaultdict(float)
        for _, member_at, member_val in group:
            if member_val is None:
                continue
            if member_at.get("state"):
                by_state[member_at["state"]] += member_val
            if member_at.get("cbsa"):
                by_cbsa[member_at["cbsa"]] += member_val
        if len(by_state) > 1:
            out["state_shares"] = {
                st: round(val, 6) for st, val in sorted(by_state.items(), key=lambda kv: (-kv[1], kv[0]))
            }
            out["state"] = max(by_state.items(), key=lambda kv: (kv[1], kv[0]))[0]
        if len(by_cbsa) > 1 or (by_cbsa and value and sum(by_cbsa.values()) < value - 1e-3):
            out["cbsa_shares"] = {
                cid: round(val, 6) for cid, val in sorted(by_cbsa.items(), key=lambda kv: (-kv[1], kv[0]))
            }
            out["cbsa"] = max(by_cbsa.items(), key=lambda kv: (kv[1], kv[0]))[0]
    return out


def _value(group, *, additive=True):
    values = [value for _, _, value in group if value is not None]
    if not values:
        return None
    return round(sum(values), 6) if additive else max(values)


def power_plants(loc, rows):
    groups, items = defaultdict(list), []
    for row in rows:
        kind, mw = row["type"], row["capacity_mw"]
        if kind in PLANT_MIN and (mw is None or mw < PLANT_MIN[kind]):
            continue
        if kind in CLUSTER_MIN:
            at = loc.place(row["lon"], row["lat"], rings=3 if kind == "wind" else 2)
            if at is not None:
                groups[kind, at["cell"]].append((row, at, mw))
        else:
            items.append(_item([(row, loc.required_site(row), mw)], mw, additive=True))
    for (kind, _), group in groups.items():
        value = _value(group)
        if value is not None and value >= CLUSTER_MIN[kind]:
            items.append(_item(group, value, additive=True))
    return items


def mineral_items(loc, rows):
    groups = defaultdict(list)
    for row in rows:
        offshore_snap = row["type"] in NOT_ADDITIVE
        at = loc.required_site(row, rings=None if offshore_snap else 2, offshore_no_admin=offshore_snap)
        groups[row["type"], at["cell"]].append((row, at, row["value"]))
    return [_item(group, _value(group, additive=kind not in NOT_ADDITIVE), additive=kind not in NOT_ADDITIVE)
            for (kind, _), group in groups.items()]


def _settle(items: list[dict], grid: HexGrid) -> int:
    """Round x/y, and move any point whose rounded position is not in its cell (offshore or snapped sites,
    a cluster's mean point) to that cell's centre, so x/y and cell always agree. Returns how many moved."""
    moved = 0
    for it in items:
        x, y = round(it["x"], 1), round(it["y"], 1)
        if grid.cell_at(x, y) != it["cell"]:
            x, y = (round(v, 1) for v in grid.center(*grid.col_row(it["cell"])))
            moved += 1
        it["x"], it["y"] = x, y
    return moved


def summarize(items, types):
    """National and per-province totals for the plotted subset."""
    units = {t["id"]: t["unit"] for t in types}
    def total(kind, values):
        observed = [v for v in values if v is not None]
        value = round(sum(observed), 6) if kind not in NOT_ADDITIVE and observed else None
        return {"count": len(values), "value": value, "unit": units[kind]}

    national = {kind: [] for kind in units}
    states = defaultdict(lambda: defaultdict(list))
    for row in items:
        national[row["type"]].append(row["value"])
        if row.get("state_shares"):
            for st, val in row["state_shares"].items():
                states[st][row["type"]].append(val)
        elif row.get("state"):
            states[row["state"]][row["type"]].append(row["value"])
    return {"note": SUMMARY_NOTE, "national": {k: total(k, v) for k, v in national.items()},
            "states": {st: {k: total(k, v) for k, v in groups.items()} for st, groups in sorted(states.items())}}


def build():
    bounds = load_interim("cn_boundaries")
    loc = Locator(load_interim("_world"), bounds["states"], read_json(WEB_DATA, "cities.json"), bounds["counties"])
    data = load_interim("cn_energy")
    types = resource_types(data["minerals"])
    rank = {t["id"]: i for i, t in enumerate(types)}
    items = power_plants(loc, data["plants"]) + mineral_items(loc, data["minerals"])
    items.sort(key=lambda row: (rank[row["type"]], -(row["value"] or 0), row["source_ids"][0]))
    _settle(items, loc.grid)
    write_web("resources.json", {"types": types, "items": items, "summary": summarize(items, types)})
