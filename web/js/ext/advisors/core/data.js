// The advisors' data model: three "levels" (states, metros, counties) of rows with typed fields, plus the links
// between rows and the hex map (row → highlight, cell → row). Built once from app.data (counties.json optional).
//
//   level = {id, label, noun, rows: [row], fields: [field], field(key), value(row, key),
//            highlight(rows, opts) → app.state.highlight, rowAtCell(cell) → row | null, focus(row), byKey: Map}
//   row   = {key, name, sub, level, ref, v: {fieldKey: value}}
//   field = {key, label, format, unit, higher_is, source, description, lens?, group, derived?}
import { fin, ratio } from "./util.js";
import { frameBox } from "./frame.js";

const COUNTY_LENS = {
  density: "density", income: "income", home_value: "home", poverty: "poverty", median_age: "age", foreign_born: "foreign_born",
  bachelors: "bachelors", broadband: "broadband", commute: "commute", homeownership: "homeownership", uninsured: "uninsured",
  forest: "forest", developed: "developed",
  // Stable data keys for culture, living conditions, hazards and population composition.
  faith: "faith", faith_tradition: "faith_tradition", amenities: "amenities", disasters: "disasters", veterans_pct: "veterans",
};
// County measures we can roll up to states and metros as population-weighted means (county-observed census/culture only).
const ROLLUP = ["density", "median_age", "foreign_born", "bachelors", "homeownership", "faith"];
// Rolled-up means that only approximate the area's true value (a median or mean of rates).
const APPROX = new Set(["median_age", "faith"]);
const PROVENANCE_COLS = ["income", "home_value", "poverty", "broadband", "commute", "uninsured", "amenities", "disasters"];
export const shortProvince = (name) => String(name || "")
  .replace(/(?:特别行政区|壮族自治区|回族自治区|维吾尔自治区|自治区|省|市)$/, "");

export function stateAliasMap(states = []) {
  const m = new Map();
  for (const s of states) {
    if (!s?.abbr) continue;
    const full = s.name || "";
    const short = shortProvince(full);
    const extra = [...(s.search?.aliases || []), s.search?.pinyin || "", s.search?.initials || ""].filter(Boolean);
    m.set(s.abbr, { full, short, text: [s.abbr, full, short, ...extra].filter(Boolean).join(" ") });
  }
  return m;
}

/** Resolve an exact province abbr, full name, or short name (e.g. "粤"/"广东"/"广东省") to its canonical abbr. */
export function resolveProvinceAbbr(provAlias, query) {
  const q = String(query || "").trim().toLowerCase();
  if (!q || !provAlias) return null;
  for (const [abbr, info] of provAlias) {
    if (q === abbr.toLowerCase() || q === info.full.toLowerCase() || q === info.short.toLowerCase()) {
      return abbr;
    }
  }
  return null;
}

export function obsTooltip(row, key, fmtVal) {
  const ob = row?.obs?.[key];
  if (!ob) return null;
  if (ob.level === "c") {
    if (key === "disasters") return null;
    const yr = ob.year ? `${ob.year} 年` : "";
    const src = ob.source ? `（${ob.source}）` : "";
    return `${row.full || row.name} ${yr}区县实测：${fmtVal(ob.value)}${src}`;
  }
  if (ob.refVal == null) return null;
  if (key === "disasters" && ob.level === "p") {
    return `${ob.area || row.name}省级全口径汇总 ${fmtVal(ob.refVal)}（不与单个县级行政区直接排位）`;
  }
  if (key === "commute") {
    return `所属城市平均（${ob.area || "所属城市"} ${fmtVal(ob.refVal)} · 2023 年观测、2024 年报告）`;
  }
  const yr = ob.reportYear ? `${ob.year} 年观测、${ob.reportYear} 年报告` : ob.year ? `${ob.year}` : "";
  return `本区暂无数据 · ${ob.area || "上级"}参考值 ${fmtVal(ob.refVal)}${yr ? `（${yr}）` : ""}`;
}

export function obsCellHtml(row, key, fmtShortVal) {
  const ob = row?.obs?.[key];
  if (!ob || ob.level === "c" || ob.refVal == null) return null;
  if (key === "disasters" && ob.level === "p") {
    return `<span class="sub">省级汇总 ${fmtShortVal(ob.refVal)}</span>`;
  }
  if (key === "commute") {
    return `<span class="sub">市均值 ${fmtShortVal(ob.refVal)}</span>`;
  }
  const tag = ob.level === "m" ? "市参考" : ob.level === "p" ? "省参考" : "省市参考";
  return `<span class="sub">${tag} ${fmtShortVal(ob.refVal)}</span>`;
}
// County counts summed to states and metros, with their share recomputed from the implied denominators
// (count ÷ share = the county's base population), so the area's share is exact, not a mean of county shares.
const SUMS = [["veterans", "veterans_pct"]];
const LAND_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"];
export const LAND_LABEL = {
  forest: "林地", crop: "耕地", pasture: "牧草地", grass: "草地", shrub: "灌丛与荒漠", wetland: "湿地", developed: "建设用地",
};
export const LAND_COLOR = {
  forest: "#3f7a3a", crop: "#d2c457", pasture: "#93b852", grass: "#b9b06a", shrub: "#c9a874", wetland: "#4f9a86", developed: "#9a8f9e",
};
export { LAND_KEYS };

export function buildData(app) {
  const { cities = [], states = [], nation = {}, counties, resources, sources = [] } = app.data;
  const w = app.w;
  const grid = w.grid;
  const owner = w.raw.owner;
  const countyOf = w.raw.county || [];
  const n = grid.size;

  // --- cell indexes ---------------------------------------------------------------------------------------------
  const stateCells = new Map();
  const countyCells = new Map();
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (!(o >= 0)) continue;
    if (!stateCells.has(o)) stateCells.set(o, []);
    stateCells.get(o).push(i);
    const c = countyOf[i];
    if (c >= 0) {
      if (!countyCells.has(c)) countyCells.set(c, []);
      countyCells.get(c).push(i);
    }
  }
  // cell → metro: footprints, smaller metros first so a bigger metro's majority wins; then every city's own cell.
  const cellMetro = new Map();
  for (let k = cities.length - 1; k >= 0; k--) for (const cell of cities[k].footprint || []) cellMetro.set(cell, cities[k]);
  for (const c of cities) if (c.cell != null) cellMetro.set(c.cell, c);

  const srcTitle = new Map(sources.map((s) => [s.id, s]));
  const nat = nation.nation || {};
  const vintage = nation.vintage || "公开人口与经济统计";
  const countyVintage = counties?.vintage || "县级公开统计";

  // --- fields ---------------------------------------------------------------------------------------------------
  const F = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || "经济", derived: !!o.derived });
  const econFields = () => [
    F("population", "人口", "int", { unit: "人", source: "cn_economy", group: "人口", description: "各地年末常住人口（34 省与 325 城为 2025 年；其余 14 城按 2024 或 2020 回退，香港为修订总人口、台湾为户籍登记人口、澳门为期末总人口）。", lens: "density" }),
    F("population_year", "人口年份", "text", { unit: "年", source: "cn_economy", group: "人口", description: "当前人口数值对应的统计年份（2025 / 2024 / 2020）。" }),
    F("growth", "复合年均增长", "signed", { unit: "人口复合年均增长", higher_is: "neutral", source: "cn_economy", group: "人口", description: "根据各地区连续口径两期常住人口计算的复合年均增长率（全国与 34 省 2020–2025，未披露 2025 城按 2020–2024 或 2010–2020）。" }),
    F("gdp", "GDP", "money", { unit: "元/年", source: "cn_economy", description: `${nation.gdp_vintage || "公开统计，人民币当年价"}。港澳台按公开官方本币与官方汇率折算。` }),
    F("gdp_pc", "人均 GDP", "usd", { unit: "元/人", higher_is: "good", source: "cn_economy", description: "有官方同年公报值者优先采用公报值，其余按 GDP ÷ 期末人口估算（部分未披露 2025 人口城市为跨年估算）。" }),
    F("gdp_pc_basis", "人均 GDP 口径", "text", { source: "cn_economy", group: "经济", description: "标注人均 GDP 为官方公报值、同年年末估算或跨年估算。" }),
    F("median_income", "人均可支配收入（2024）", "usd", { unit: "元/人·年", higher_is: "good", source: "cn_economy", group: "民生与住房", description: "2024 年全体居民人均可支配收入（来自 2024 年各地统计公报与统计年鉴）。", lens: "income" }),
    F("median_rent", "月租金", "usd", { unit: "月租金中位数", source: "cn_economy", group: "民生与住房", description: "每月租金中位数（当前数据缺测留空）。" }),
    F("home_value", "住宅均价（2024）", "usd", { unit: "元/平方米", source: "cn_culture", group: "民生与住房", description: "2024 年住宅成交/挂牌均价（元/平方米，来自文化与民生扩展数据）。", lens: "home" }),
    F("poverty", "城乡收入比（2024）", "ratio", { unit: "倍", higher_is: "bad", source: "cn_economy", group: "民生与住房", description: "2024 年同级城镇居民 ÷ 农村居民人均可支配收入比（直接按本级公报/年鉴原表计算，非下辖县均值）。", lens: "poverty" }),
    F("affordability", "每平方米房价收入比", "ratio", { unit: "倍/平方米", higher_is: "bad", source: "cn_culture", group: "民生与住房", description: "2024 年每平方米住宅均价 ÷ 2024 年人均可支配收入。", derived: true }),
    F("broadband", "固定宽带普及率（2024）", "pct", { unit: "每百人接入率", higher_is: "good", source: "cn_culture", group: "教育与网络", description: "2024 年每百人固定宽带接入用户率（省级口径）。", lens: "broadband" }),
    F("commute", "通勤时间（2023 观测）", "minutes", { unit: "分钟", higher_is: "bad", source: "cn_culture", group: "通勤", description: "所属城市平均、2023 年观测、2024 年报告（中规院《2024 年度中国主要城市通勤监测报告》，45 座城市）。", lens: "commute" }),
    F("uninsured", "医疗床位数（2024）", "float", { unit: "张/千人", higher_is: "good", source: "cn_culture", group: "民生与住房", description: "2024 年每千人口医疗卫生机构床位数（省级口径，台湾缺测）。", lens: "uninsured" }),
    F("rent_burden", "租金收入比", "pct", { unit: "月租金中位数 × 12 ÷ 年收入", higher_is: "bad", source: "cn_economy", group: "民生与住房", description: "月租金中位数 × 12 ÷ 年收入。" }),
    F("unemployment", "失业率", "pct", { unit: "失业人数 ÷ 劳动力人口", higher_is: "bad", source: "cn_economy", group: "民生与住房", description: "公开统计城镇调查失业率（缺测留空）。" }),
    F("employed", "就业人数（七普）", "int", { unit: "就业居民", source: "cn_economy", description: "按居住地统计的就业居民（中国大陆为 2020 七普，港澳台为 2024 年统计）。" }),
    ...(nation.yields || []).filter((y) => y.key !== "gold").map((y) => F(`y_${y.key}`, `${y.label}就业人数`, "int", { unit: "人", source: "cn_economy", group: "产出", description: y.description })),
  ];
  const rollupFields = () => counties ? [...ROLLUP.map((k) => {
    const f = counties.fields.find((x) => x.key === k);
    if (!f) return null;
    const approx = APPROX.has(k);
    return F(k, f.label + (approx ? " ≈" : ""), f.format, {
      unit: f.unit, higher_is: f.higher_is, source: f.source || "cn_census", group: groupOf(k), lens: COUNTY_LENS[k],
      description: k === "density" ? `所辖县级行政区常住人口之和 ÷ 陆地面积之和（${countyVintage}）。`
        : `${f.description} 按县级人口加权汇总${approx ? "（近似值）" : ""}。`,
      derived: true,
    });
  }), ...SUMS.flatMap(([n, p]) => {
    const fn = counties.fields.find((x) => x.key === n), fp = counties.fields.find((x) => x.key === p);
    if (!fn || !fp) return [];
    return [
      F(n, fn.label, fn.format, { unit: fn.unit, source: fn.source, group: groupOf(n), description: `${fn.description} 各县加总 (${countyVintage}).`, derived: true }),
      F(p, fp.label, fp.format, { unit: fp.unit, source: fp.source, group: groupOf(p), lens: COUNTY_LENS[p], description: `${fp.description} 各县计数之和 ÷ 相应人口之和 (${countyVintage}).`, derived: true }),
    ];
  })].filter(Boolean) : [];

  // --- roll-ups from counties -------------------------------------------------------------------------------------
  const roll = { states: new Map(), metros: new Map() };
  const cRows = [];
  if (counties) {
    const col = Object.fromEntries(counties.columns.map((k, j) => [k, j]));
    counties.rows.forEach((r, i) => cRows.push({ r, i }));
    const add = (map, key, r) => {
      if (key == null) return;
      let a = map.get(key);
      if (!a) map.set(key, (a = { pop: 0, land: 0, s: {}, wt: {}, n: {}, d: {}, dn: {}, dp: {}, zp: {} }));
      const pop = r[col.population];
      if (fin(pop)) a.pop += pop;
      if (fin(r[col.land_km2])) a.land += r[col.land_km2];
      for (const k of ROLLUP) {
        if (k === "density") continue;
        const v = r[col[k]];
        if (fin(v) && fin(pop) && pop > 0) {
          a.s[k] = (a.s[k] || 0) + v * pop;
          a.wt[k] = (a.wt[k] || 0) + pop;
        }
      }
      for (const [n, p] of SUMS) {
        if (col[n] == null) continue;
        const c = r[col[n]], s = col[p] != null ? r[col[p]] : null;
        if (!fin(c)) continue;
        a.n[n] = (a.n[n] || 0) + c;
        // A county with a zero count (share 0) has no implied base: it is estimated from its population at the
        // base-to-population ratio of the other counties (if every county is zero the share stays null, not 0).
        if (fin(s) && s > 0) {
          a.d[n] = (a.d[n] || 0) + c / s;
          a.dn[n] = (a.dn[n] || 0) + c;
          if (fin(pop)) a.dp[n] = (a.dp[n] || 0) + pop;
        } else if (c === 0 && fin(pop)) a.zp[n] = (a.zp[n] || 0) + pop;
      }
    };
    for (const { r } of cRows) {
      add(roll.states, r[col.state], r);
      add(roll.metros, r[col.cbsa], r);
    }
  }
  const MIN_ROLLUP_COV = 0.9;
  const rolled = (map, key) => {
    const a = map.get(key);
    const out = {};
    if (!a) return out;
    out.density = a.land > 0 ? a.pop / a.land : null;
    out.land_km2 = a.land || null;
    for (const k of ROLLUP) {
      if (k === "density") continue;
      const cov = a.pop > 0 && a.wt[k] ? a.wt[k] / a.pop : 0;
      out[k] = cov >= MIN_ROLLUP_COV ? a.s[k] / a.wt[k] : null;
    }
    for (const [n, p] of SUMS) {
      const coveredPop = (a.dp[n] || 0) + (a.zp[n] || 0);
      const cov = a.pop > 0 ? coveredPop / a.pop : 0;
      if (cov < MIN_ROLLUP_COV) {
        out[n] = null;
        out[p] = null;
      } else {
        out[n] = a.n[n] ?? null;
        const zeroBase = a.zp[n] && a.dp[n] ? (a.zp[n] * a.d[n]) / a.dp[n] : 0;
        out[p] = a.d[n] > 0 ? a.dn[n] / (a.d[n] + zeroBase) : null;
      }
    }
    return out;
  };

  const gdpPcBasis = (o) => {
    if (fin(o.gdp_per_capita_official)) return `${o.gdp_year || ""}公报值`;
    if (o.gdp == null || !o.population) return null;
    if (o.gdp_year && o.population_year && o.gdp_year !== o.population_year) return `${o.gdp_year}/${o.population_year}估算`;
    return `${o.gdp_year || ""}估算`;
  };
  const econValues = (o) => ({
    population: o.population ?? null,
    population_year: o.population_year != null ? String(o.population_year) : null,
    growth: o.growth ?? null,
    gdp: o.gdp ?? o.yields?.gold ?? null,
    gdp_pc: fin(o.gdp_per_capita_official) ? o.gdp_per_capita_official : ratio(o.gdp ?? o.yields?.gold, o.population),
    gdp_pc_basis: gdpPcBasis(o),
    median_income: o.median_income ?? null,
    median_rent: o.median_rent ?? null,
    home_value: o.home_value ?? null,
    poverty: o.poverty ?? null,
    affordability: ratio(o.home_value, o.median_income),
    broadband: o.broadband ?? null,
    commute: o.commute ?? null,
    uninsured: o.uninsured ?? null,
    rent_burden: o.rent_burden ?? null,
    unemployment: o.unemployment ?? null,
    employed: o.employed ?? null,
    ...Object.fromEntries((nation.yields || []).filter((y) => y.key !== "gold").map((y) => [`y_${y.key}`, o.yields?.[y.key] ?? null])),
  });

  // --- resources by place ---------------------------------------------------------------------------------------
  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((t) => [t.id, t]));
  const mwByMetro = new Map();
  items.forEach((it) => {
    if (typeById.get(it.type)?.unit !== "MW" || !fin(it.value)) return;
    if (it.cbsa_shares) {
      for (const [cid, share] of Object.entries(it.cbsa_shares)) {
        if (fin(share)) mwByMetro.set(cid, (mwByMetro.get(cid) || 0) + share);
      }
    } else if (it.cbsa) {
      mwByMetro.set(it.cbsa, (mwByMetro.get(it.cbsa) || 0) + it.value);
    }
  });

  // --- states ---------------------------------------------------------------------------------------------------
  const provAlias = stateAliasMap(states);
  const stateRows = (Array.isArray(states) ? states : []).map((s, idx) => ({
    key: s.abbr, name: s.name, sub: s.abbr, search: provAlias.get(s.abbr)?.text || `${s.name} ${s.abbr}`, level: "states", ref: idx,
    v: {
      name: s.name, abbr: s.abbr, ...econValues(s), ...rolled(roll.states, s.abbr),
      ...Object.fromEntries(LAND_KEYS.map((k) => [`land_${k}`, s.land?.[k] ?? null])),
      energy_mw: s.energy ? s.energy.total : null,
    },
  }));
  const landFields = LAND_KEYS.map((k) => F(`land_${k}`, LAND_LABEL[k], "pct", { unit: "占陆地面积", source: "cn_landcover", group: "地表", description: `${LAND_LABEL[k]}占陆地比例，按 EarthEnv 格网统计。`, lens: k === "forest" ? "forest" : k === "developed" ? "developed" : null }));
  const energyField = F("energy_mw", "入图装机", "mw", { unit: "兆瓦", source: "cn_energy", group: "能源", description: "达到收录门槛的入图电厂装机容量。" });
  const states_ = makeLevel({
    id: "states", label: "省级行政区", noun: "state",
    rows: stateRows,
    fields: [F("name", "省级行政区", "text", { group: "名称" }), ...econFields(), ...rollupFields(), F("land_km2", "陆地面积", "km2", { unit: "平方公里", source: "cn_census", group: "地表", derived: true }), ...landFields, energyField],
    highlight: (rows) => ({ states: new Set(rows.map((r) => r.ref)) }),
    rowAtCell: (cell, byKey) => (owner[cell] >= 0 ? stateRows[owner[cell]] || null : null),
    focus: (row) => app.selectState(row.ref, { fly: true }),
    cellsOf: (row) => stateCells.get(row.ref) || [],
  });

  // --- metros ---------------------------------------------------------------------------------------------------
  const metroRows = cities.map((c) => {
    const pTxt = (c.states || []).map((a) => provAlias.get(a)?.text || a).join(" ");
    const aliasTxt = [c.search?.pinyin, c.search?.initials, ...(c.search?.aliases || [])].filter(Boolean).join(" ");
    const isProvUnit = c.unit_level === "province" || c.id === "710000";
    return {
      key: c.id, name: c.name, sub: isProvUnit ? "省级汇总" : (c.states || []).join("–"),
      unitLevel: isProvUnit ? "province" : "city",
      search: `${c.name} ${c.full || ""} ${pTxt} ${aliasTxt}`.trim(),
      level: "metros", ref: c,
      v: {
        name: c.name, states: (c.states || []).join("–"), kind: isProvUnit ? "省级全口径" : "城市",
        ...econValues(c), ...rolled(roll.metros, c.id), energy_mw: mwByMetro.get(c.id) ?? 0,
      },
    };
  });
  const metroByCity = new Map(metroRows.map((r) => [r.ref, r]));
  const metros = makeLevel({
    id: "metros", label: "城市", noun: "metro",
    rows: metroRows,
    fields: [F("name", "城市", "text", { group: "名称" }), F("states", "省级行政区", "text", { group: "名称" }), F("kind", "类型", "text", { group: "名称", description: "中国城市或地区统计单元。" }), ...econFields(), ...rollupFields(), F("land_km2", "陆地面积", "km2", { unit: "平方公里", source: "cn_census", group: "地表", derived: true }), energyField],
    highlight: (rows, o = {}) => {
      const cells = new Set();
      for (const r of rows) for (const c of r.ref.footprint || [r.ref.cell]) cells.add(c);
      return { cells, cities: rows.length <= (o.ringMax ?? 30) ? new Set(rows.map((r) => r.key)) : undefined };
    },
    rowAtCell: (cell) => { const c = cellMetro.get(cell); return c ? metroByCity.get(c) : null; },
    focus: (row) => app.selectCity(row.ref, { fly: true }),
    cellsOf: (row) => row.ref.footprint || [row.ref.cell],
  });

  // --- counties ---------------------------------------------------------------------------------------------------
  let counties_ = null;
  if (counties) {
    const cols = counties.columns;
    const prov = counties.provenance || null;
    const provLevels = prov?.levels || {};
    const provMeta = prov?.meta || {};
    const countySources = prov?.county_sources || {};
    const cityName = new Map(cities.map((c) => [c.id, c.name]));
    // counties.json carries the faith_tradition category id; tables and filters read better with its name.
    const tradName = new Map((app.lensById?.get("faith_tradition")?.categories || []).map((c) => [c.id, c.name]));
    const countyRows = cRows.map(({ r, i }) => {
      const v = {};
      cols.forEach((k, j) => (v[k] = r[j]));
      v.metro = v.cbsa ? cityName.get(v.cbsa) || null : null;
      if (v.faith_tradition != null) v.faith_tradition = tradName.get(v.faith_tradition) || v.faith_tradition;
      const pInfo = provAlias.get(v.state);
      const provFull = pInfo?.full || prov?.province_names?.[v.state] || v.state || "";
      const provShort = pInfo?.short || shortProvince(provFull);
      const obs = {};
      for (const k of PROVENANCE_COLS) {
        const rawVal = v[k];
        const lv = provLevels[k]?.[i] ?? (rawVal != null ? "c" : ".");
        const meta = provMeta[k]?.[lv] || {};
        const cSrc = lv === "c" ? countySources[v.geoid] : null;
        const area = lv === "c" ? v.name
          : lv === "m" ? (v.metro || provFull)
            : lv === "p" ? provFull
              : lv === "x" ? `${provFull}${v.metro && v.metro !== provFull ? ` / ${v.metro}` : ""}`
                : null;
        obs[k] = {
          level: lv === "." ? null : lv,
          area,
          year: cSrc?.year ?? meta.year ?? null,
          reportYear: meta.report_year ?? null,
          source: cSrc?.source || meta.source || null,
          value: lv === "c" ? rawVal : null,
          refVal: rawVal,
        };
        // County rankings & scatter/correlations only use level-matched (county-observed) values.
        if (lv !== "c") v[k] = null;
      }
      const metroShort = v.metro ? v.metro.replace(/市$/, "") : "";
      const uLevel = prov?.unit_level?.[v.geoid] || "county";
      const sub = uLevel === "province" ? "省级汇总" : (v.metro && v.metro !== v.name && v.metro !== provFull ? `${metroShort} · ${v.state}` : v.state);
      const search = [v.name, v.metro, metroShort, provFull, provShort, v.state, v.geoid].filter(Boolean).join(" ");
      return {
        key: v.geoid, name: shortCounty(v.name), full: v.name, sub, search,
        unitLevel: uLevel,
        level: "counties", ref: i, v, obs,
      };
    });
    // counties.json rows follow world.json counties; map by geoid anyway in case they ever diverge.
    const worldIdx = new Map((w.raw.counties || []).map((c, k) => [c.geoid, k]));
    for (const row of countyRows) row.ref = worldIdx.get(row.key) ?? row.ref;
    const rowByWorld = new Map(countyRows.map((r) => [r.ref, r]));
    // Counties smaller than a hex own no cell: counties.json `cell` (the hex nearest the county's centre) stands in.
    const cellsOfRow = (r) => countyCells.get(r.ref) || (Number.isInteger(r.v.cell) ? [r.v.cell] : []);
    const fields = counties.fields.filter((f) => f.key !== "cbsa" && f.key !== "geoid" && f.key !== "cell" && !["armed_forces", "armed_forces_pct", "mhlth", "loneliness"].includes(f.key)).map((f) => ({
      ...F(f.key, f.key === "name" ? "县级行政区" : f.label, f.format, { unit: f.unit, higher_is: f.higher_is, source: f.source, description: f.description, lens: COUNTY_LENS[f.key], group: groupOf(f.key) }),
    }));
    fields.splice(2, 0, F("metro", "城市", "text", { group: "名称", description: "本县所属城市。部分省直管县无对应城市。" }));
    counties_ = makeLevel({
      id: "counties", label: "县级行政区", noun: "county",
      rows: countyRows, fields,
      highlight: (rows) => {
        const cells = new Set();
        for (const r of rows) for (const c of cellsOfRow(r)) cells.add(c);
        return { cells };
      },
      rowAtCell: (cell) => (countyOf[cell] >= 0 ? rowByWorld.get(countyOf[cell]) || null : null),
      focus: (row) => {
        let cells = cellsOfRow(row);
        // A county smaller than a hex owns no cell: frame its metro instead, or open its state.
        if (!cells.length && row.v.cbsa) cells = cities.find((c) => c.id === row.v.cbsa)?.footprint || [];
        if (!cells.length) return app.selectState(row.v.state, { fly: true });
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
        for (const c of cells) {
          const x = grid.cx(c), y = grid.cy(c);
          x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        }
        const R = grid.R * 6;
        frameBox(app, { x0: x0 - R, y0: y0 - R, x1: x1 + R, y1: y1 + R }, { pad: 24, maxScale: 2.4 });
      },
      cellsOf: (row) => cellsOfRow(row),
    });
  }

  const countiesOffMap = counties_ ? counties_.rows.filter((r) => !counties_.cellsOf(r).length).length : 0; // no hex, not even a stand-in
  return {
    app, nation, nat, vintage, countyVintage, countiesOffMap, provAlias,
    levels: { states: states_, metros, counties: counties_ },
    stateCells, countyCells, cellMetro, metroByCity,
    items, typeById,
    source: (id) => srcTitle.get(id) || null,
  };
}

/** "Los Angeles County" → "Los Angeles Co.", "Orleans Parish" → "Orleans Par." (tables and chart labels). */
export function shortCounty(name) {
  return String(name || "").replace(/ County$/, " Co.").replace(/ Parish$/, " Par.");
}

function groupOf(k) {
  if (["population", "density", "median_age", "foreign_born", "growth"].includes(k)) return "人口";
  if (["income", "home_value", "poverty", "homeownership", "uninsured"].includes(k)) return "民生与住房";
  if (["bachelors", "broadband"].includes(k)) return "教育与网络";
  if (["commute"].includes(k)) return "通勤";
  if (["forest", "crop", "pasture", "developed", "land_km2"].includes(k)) return "地表";
  if (["name", "state", "metro"].includes(k)) return "名称";
  if (["faith", "faith_tradition"].includes(k)) return "方言与文保";
  if (["amenities", "mhlth", "loneliness"].includes(k)) return "宜居";
  if (["disasters"].includes(k)) return "自然灾害";
  if (["veterans", "veterans_pct", "armed_forces", "armed_forces_pct"].includes(k)) return "民族构成";
  return "其他";
}

function makeLevel(def) {
  const fieldByKey = new Map(def.fields.map((f) => [f.key, f]));
  const byKey = new Map(def.rows.map((r) => [r.key, r]));
  return {
    ...def,
    byKey,
    field: (k) => fieldByKey.get(k) || null,
    value: (row, k) => row.v[k] ?? null,
    numericFields: () => def.fields.filter((f) => f.format !== "text"),
    /** Add fields after the fact (optional files that load on demand); a key already present is skipped. */
    addFields(list) {
      for (const f of list) {
        if (fieldByKey.has(f.key)) continue;
        def.fields.push(f);
        fieldByKey.set(f.key, f);
      }
    },
  };
}

// --- fields from files that load on demand ------------------------------------------------------------------------
// extendData(data, names) loads the named files (military, districts, citizens) through app.loadData and adds their
// columns to the levels once per data model. Missing files (null) add nothing. Returns the loaded files by name.
const F4 = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || "其他", derived: !!o.derived });

export async function extendData(data, names) {
  const app = data.app;
  const files = Object.fromEntries(await Promise.all(names.map(async (n) => [n, await app.loadData(n).catch(() => null)])));
  data.extended ??= new Set();
  for (const n of names) {
    if (data.extended.has(n) || !files[n]) continue;
    data.extended.add(n);
    try {
      if (n === "military") extendMilitary(data, files[n]);
      if (n === "districts") extendDistricts(data, files[n]);
      if (n === "citizens") extendCitizens(data, files[n]);
      if (n === "disasters") extendDisasters(data, files[n]);
    } catch (err) {
      console.error(`advisors: could not add the ${n} columns`, err);
    }
  }
  return files;
}

function extendMilitary(data, history) {
  const { states, metros } = data.levels;
  const field = (key, label, format = "int") => F4(key, label, format, {
    source: "cn_history", group: "历史遗迹",
  });
  states.addFields([field("historic_cities", "国家历史文化名城"), field("protected_sites", "全国重点文物保护单位"), field("installations", "入图历史遗迹")]);
  for (const r of states.rows) {
    const entry = history.states?.[r.key];
    r.v.historic_cities = entry?.historic_cities ?? null;
    r.v.protected_sites = entry?.protected_sites ?? null;
    r.v.installations = entry?.site_count ?? null;
  }
  metros.addFields([field("encampment", "古迹等级", "text"), field("installations", "入图历史遗迹")]);
  for (const r of metros.rows) {
    const city = history.cities?.[r.key];
    r.v.encampment = city ? (city.tier === "fortress" ? "雄关" : "古迹城市") : null;
    r.v.installations = history.installations.filter((site) => site.cbsa === r.key).length;
  }
}

function extendDistricts(data, d) {
  const { metros, counties } = data.levels;
  const cat = new Map((d.catalog || []).map((c) => [c.id, c]));
  const vint = d.vintage || "七普就业与公开依据";
  const lb = (x) => (x?.lower_bound ? "（下限）" : "");
  metros.addFields([
    F4("city_type", "城市类型", "text", { source: "cn_economy", group: "城市区块", description: `按优势行业或公开依据授予的城市徽章（${vint}）。` }),
    F4("districts", "城市区块", "text", { source: "cn_economy", group: "城市区块", description: `本市获授区块。 ${d.rule?.text || ""}` }),
    F4("n_districts", "区块数量", "int", { source: "cn_economy", group: "城市区块", description: "本市获授区块数。" }),
    F4("qcew_jobs", "统计就业人数", "int", { unit: "统计就业岗位", source: "cn_economy", group: "城市区块", description: `纳入区块统计的就业人数（${vint}）。` }),
    F4("qcew_pay", "平均年薪", "usd", { unit: "元/人·年", source: "cn_economy", group: "城市区块", description: `统计覆盖岗位的平均年薪（${vint}）。` }),
    F4("top_industry", "优势行业", "text", { source: "cn_economy", group: "城市区块", description: "达到就业门槛且区位商最高的行业。" }),
    F4("top_lq", "优势行业区位商", "lq", { unit: "倍于全国就业占比", source: "cn_economy", group: "城市区块", description: "优势行业就业占比 ÷ 全国同业就业占比。" }),
  ]);
  for (const r of metros.rows) {
    const c = d.cities?.[r.key];
    const top = c?.top?.[0];
    Object.assign(r.v, {
      city_type: c?.badge?.label ?? null,
      districts: c ? (c.districts || []).map((x) => cat.get(x.id)?.name || x.id).join(", ") || null : null,
      n_districts: c ? (c.districts || []).length : null,
      qcew_jobs: c?.emp ?? null, qcew_pay: c?.avg_pay ?? null,
      top_industry: top ? `${d.industries?.[top.naics]?.title || top.naics}${lb(top)}` : null,
      top_lq: top?.lq ?? null,
    });
  }
  if (counties && d.counties) {
    counties.addFields([
      F4("districts", "城市区块", "text", { source: "cn_economy", group: "城市区块", description: `本县获授区块（${vint}）。 ${d.rule?.county_note || ""}` }),
      F4("qcew_jobs", "统计就业人数", "int", { unit: "统计就业岗位", source: "cn_economy", group: "城市区块", description: `纳入统计的就业人数（${vint}）。` }),
    ]);
    for (const r of counties.rows) {
      const c = d.counties[r.key];
      r.v.districts = c ? (c.districts || []).map((x) => cat.get(x[0])?.name || x[0]).join(", ") || null : null;
      r.v.qcew_jobs = c?.emp ?? null;
    }
  }
}

// Citizens: a few telling shares of each ACS row (the City View draws the whole mix as person icons).
const CZ = [
  ["workforce", "executive", "管理人员"], ["workforce", "engineer", "工程与科研"], ["workforce", "healer", "医疗卫生"],
  ["workforce", "service", "服务人员"], ["workforce", "farmer", "农林牧渔"], ["workforce", "builder", "建筑与维修"],
  ["workforce", "maker", "生产与运输"],
  ["age", "child", "未成年人"], ["age", "young", "青年"], ["age", "elder", "65 岁及以上"],
  ["commute", "drove_alone", "独自驾车"], ["commute", "transit", "公共交通"], ["commute", "walk", "步行通勤"], ["commute", "home", "居家办公"],
  ["education", "graduate", "研究生及以上"],
  ["nativity", "born_in_state", "本地户籍"], ["nativity", "foreign_born", "省外流入"],
];
function extendCitizens(data, cz) {
  const { metros } = data.levels;
  const vint = cz.vintage || "公开人口与经济统计";
  const label = new Map(Object.entries(cz.groups || {}).flatMap(([row, list]) => list.map((g) => [`${row}.${g.key}`, g.label])));
  const grp = { workforce: "市民 · 就业", age: "市民 · 年龄", commute: "市民 · 通勤", education: "市民 · 教育", nativity: "市民 · 出生地" };
  metros.addFields([
    ...CZ.map(([row, key, lbl]) => F4(`cz_${key}`, label.get(`${row}.${key}`) || lbl, "pct", {
      unit: "占比", source: "cn_census", group: grp[row],
      description: `${label.get(`${row}.${key}`) || lbl} · ${vint}。缺测留空。`,
    })),
    F4("cz_median_age", "年龄中位数", "岁", { unit: "岁", source: "cn_census", group: grp.age, description: `本市居民年龄中位数（${vint}）。` }),
    F4("cz_degree", "本科及以上", "pct", { unit: "占 6 岁及以上人口", source: "cn_census", group: grp.education, description: `6 岁及以上人口中本科及以上教育占比（${vint}）。` }),
    F4("cz_specialist", "代表性人群", "text", { source: "cn_census", group: "市民", description: `相对全国占比差异最大的代表性人群（至少 1.5 倍）。 ${cz.rule?.text || ""}` }),
  ]);
  for (const r of metros.rows) {
    const c = cz.cities?.[r.key];
    for (const [row, key] of CZ) r.v[`cz_${key}`] = c?.[row]?.shares?.[key] ?? null;
    r.v.cz_median_age = c?.age?.median ?? null;
    r.v.cz_degree = c?.education?.bachelors_plus ?? null;
    const sp = (c?.specialists || []).find((s) => s.ratio >= 1);
    r.v.cz_specialist = sp ? `${label.get(`${sp.row}.${sp.key}`) || sp.key} ×${sp.ratio.toFixed(1)}${c.reliable === false ? "（估算）" : ""}` : null;
  }
}

function extendDisasters(data, dis) {
  const { states } = data.levels;
  const stMap = dis?.fema?.states;
  if (!states || !stMap) return;
  states.addFields([
    F4("disasters", "自然灾害频次（省级）", "int", {
      unit: "次", higher_is: "bad", source: "cn_hazards", group: "自然灾害", lens: "disasters",
      description: "2000–2025 年受影响自然灾害事件数（省级去重，含台湾省 155 次，与县级单县统计区分）。",
    }),
  ]);
  for (const r of states.rows) {
    r.v.disasters = stMap[r.key]?.total ?? null;
  }
}

/** The highlight for a set of rows of one level, with defaults (gold outline, other land dimmed when asked). */
export function rowsHighlight(level, rows, opts = {}) {
  if (!level || !rows || !rows.length) return null;
  const one = rows.length === 1 ? rows[0] : null;
  const label = opts.label ?? (one ? (one.level === "states" ? one.name : `${one.full || one.name}${one.sub ? `, ${one.sub}` : ""}`) : "");
  return { ...level.highlight(rows, opts), dimOthers: !!opts.dim, color: opts.color, label };
}
