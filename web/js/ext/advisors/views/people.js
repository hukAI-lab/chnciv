// People advisor: population, growth, density, age and immigration.
import { esc, fin, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { pct, int, signedPct, count3, fmtShort, fmtValue } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { growthLens } from "../core/lenses.js";

const METRO_MIN = 250000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const { states, metros, counties } = data.levels;
  const yrs = n.growth_years || [];

  const metroSameLevel = metros.rows.filter((r) => r.unitLevel !== "province");
  const countySameLevel = counties ? counties.rows.filter((r) => r.unitLevel !== "province") : [];
  el.insertAdjacentHTML("beforeend", tiles([
    { label: "常住人口", value: count3(n.population), sub: data.vintage },
    { label: `复合年均增长 ${yrs.join("–")}`, value: signedPct(n.growth, 2), sub: "常住人口统计" },
    { label: "城市", value: int(metroSameLevel.length), sub: counties ? `${int(countySameLevel.length)} 个县级行政区（另含台湾省全口径）` : "" },
  ]));

  // --- the map: growth by default, so the map tells the same story as the first chart ---------------------------
  let gLevel = "metros";
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const lensOpt = (value, label, id) => ({ value, label, lens: () => id });
  const picker = mapPicker(ctx, mapRow, {
    value: "growth",
    options: [
      { value: "growth", label: "年均增长", lens: () => growthLens(data, gLevel) },
      ...(counties ? [lensOpt("density", "人口密度", "density"), lensOpt("age", "年龄", "age"), lensOpt("foreign_born", "外来人口", "foreign_born")] : []),
      { value: "terrain", label: "地形", lens: () => null },
    ],
  });

  // --- growth ---------------------------------------------------------------------------------------------------
  const gBody = section(el, { title: "人口增长与下降", note: `各地采用可用统计区间的常住人口复合年均增长率。城市榜覆盖 ${count3(METRO_MIN)} 人及以上。` });
  const gHost = document.createElement("div");
  segmented(gBody, { label: "地区", value: gLevel, options: [{ value: "metros", label: "城市" }, { value: "states", label: "省级行政区" }], onChange: (v) => { gLevel = v; drawGrowth(); if (picker.value === "growth") picker.refresh(); } });
  gBody.appendChild(gHost);
  function drawGrowth() {
    gHost.innerHTML = "";
    const lv = gLevel === "metros" ? metros : states;
    const pool = gLevel === "metros" ? metroSameLevel : states.rows;
    const min = gLevel === "metros" ? METRO_MIN : 0;
    const fast = topBy(pool, (r) => r.v.growth, { n: 8, min });
    const slow = topBy(pool, (r) => r.v.growth, { n: 8, min, asc: true });
    const max = Math.max(...[...fast, ...slow].map((x) => Math.abs(x.v)));
    const spanOf = (r) => {
      const o = gLevel === "metros" ? r.ref : app.data.states?.[r.ref];
      return Array.isArray(o?.growth_years) && o.growth_years.length === 2 ? `${o.growth_years[0]}–${o.growth_years[1]}` : "";
    };
    const mk = (list) => list.map((x) => {
      const sp = spanOf(x.r);
      const sub = [gLevel === "metros" ? x.r.sub : "", sp].filter(Boolean).join(" · ");
      return { key: x.r.key, label: x.r.name, sub, value: x.v, text: signedPct(x.v), tone: x.v >= 0 ? "good" : "bad", row: x.r };
    });
    const opts = {
      diverging: true, max,
      onHover: (r) => link.hover(r ? rowsHighlight(lv, [r.row]) : null),
      onClick: (r) => lv.focus(r.row),
    };
    gHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">增长最快</h4>`);
    barList(gHost, { ...opts, rows: mk(fast), ariaLabel: "增长最快" });
    gHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${slow.every((x) => x.v < 0) ? "人口下降" : "增长最慢"}</h4>`);
    barList(gHost, { ...opts, rows: mk(slow), ariaLabel: "增长最慢" });
  }
  drawGrowth();

  if (!counties) {
    el.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">暂无县级数据。</p>`);
    el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["cn_census", "cn_economy"], []));
    return {};
  }

  // --- density --------------------------------------------------------------------------------------------------
  const dBody = section(el, { title: "人口密度分布", note: "按每平方公里常住人口分组（对数刻度）。切换到「人口」可按人口加权。悬停查看分组地区，点击持续高亮。" });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let weighted = false, pinnedBin = null;
  segmented(dCtl, { label: "计数方式", value: "counties", options: [{ value: "counties", label: "县级行政区" }, { value: "people", label: "人口" }], onChange: (v) => { weighted = v === "people"; drawHist(); } });
  const dLens = document.createElement("button");
  dLens.type = "button";
  dLens.className = "adv-mini";
  dLens.textContent = "显示人口密度滤镜";
  dLens.addEventListener("click", () => picker.set("density"));
  dCtl.appendChild(dLens);
  const histHost = document.createElement("div");
  dBody.appendChild(histHost);
  const binInfo = document.createElement("div");
  binInfo.className = "adv-brushinfo";
  dBody.appendChild(binInfo);
  let hist = null;
  const usDensity = countySameLevel.reduce((a, r) => a + (r.v.population || 0), 0) / countySameLevel.reduce((a, r) => a + (r.v.land_km2 || 0), 0);
  const cByKey = counties.byKey;
  const densRamp = RAMPS.heat;
  function drawHist() {
    histHost.innerHTML = "";
    const vals = countySameLevel.map((r) => ({ key: r.key, v: r.v.density, w: r.v.population }));
    const pos = vals.map((d) => d.v).filter((v) => fin(v) && v > 0);
    const minObs = pos.length ? Math.min(...pos) : 0.08;
    const maxObs = pos.length ? Math.max(...pos) : 120000;
    const dom = [Math.min(0.08, minObs * 0.9), Math.max(120000, maxObs * 1.1)];
    hist = histogram(histHost, {
      values: vals, log: true, bins: 30, domain: dom, weighted, height: 130,
      fmt: (v) => fmtShort("float", v), unitLabel: "县级行政区", weightFmt: (w) => `${count3(w)} 人`,
      label: "县级人口密度分布",
      colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: densRamp })(t),
      markers: [{ v: usDensity, label: "全国平均" }],
      onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => cByKey.get(k)), { dim: true }) : null),
      onClick: (bin) => {
        pinnedBin = pinnedBin === bin.i ? null : bin.i;
        const rows = pinnedBin != null ? bin.keys.map((k) => cByKey.get(k)) : [];
        link.base(rows.length ? rowsHighlight(counties, rows, { dim: true }) : null, { frame: rows.length > 1 });
        binInfo.innerHTML = rows.length ? `<b>${int(rows.length)}</b> 个县级行政区 · ${fmtShort("float", bin.x0)}–${fmtShort("float", bin.x1)} 人/平方公里 · ${count3(rows.reduce((a, r) => a + (r.v.population || 0), 0))} 人 ${frameBtn()}<button type="button" class="adv-mini" data-clear>清除</button>` : "";
      },
    });
  }
  binInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { pinnedBin = null; link.base(null); binInfo.innerHTML = ""; } });
  drawHist();

  // --- age and foreign-born -------------------------------------------------------------------------------------
  const aBody = section(el, { title: "年龄与人口流动", note: "每个点表示一个县级行政区。横轴为年龄中位数，纵轴为外来流动人口占比。点大小表示人口，颜色表示密度。拖动框选可在地图高亮。" });
  const aCtl = document.createElement("div");
  aCtl.className = "adv-row";
  aBody.appendChild(aCtl);
  aCtl.innerHTML = `<span class="adv-note">地图设色</span><button type="button" class="adv-mini" data-map="age">年龄中位数</button><button type="button" class="adv-mini" data-map="foreign_born">外来人口</button>`;
  aCtl.addEventListener("click", (e) => { const v = e.target.closest("[data-map]")?.dataset.map; if (v) picker.set(v); });
  const dDom = robustDomain(countySameLevel.map((r) => r.v.density), 0.02, true) || [1, 2000];
  const dColor = colorScale({ type: "seq", domain: dDom, log: true, ramp: RAMPS.heat });
  const big = topBy(countySameLevel, (r) => r.v.population, { n: 6 }).map((x) => x.r.key);
  const scatter = createScatter(aBody, {
    height: 310,
    points: countySameLevel.map((r) => ({ key: r.key, x: r.v.median_age, y: r.v.foreign_born, s: r.v.population, c: r.v.density, label: r.name, sub: r.sub, row: r })),
    x: { label: "年龄中位数", fmt: (v) => String(+v.toFixed(0)) },
    y: { label: "外来人口", fmt: (v) => fmtShort("pct", v) },
    size: { label: "人口", fmt: count3, max: 14, min: 1.4 },
    color: (c) => dColor(c), colorLabel: "人口密度", colorFmt: (v) => `${fmtValue("float", v)} 人/平方公里`,
    labels: big,
    refX: fin(medianOf(countySameLevel, "median_age")) ? [{ v: medianOf(countySameLevel, "median_age"), label: "县级中位数" }] : [],
    onHover: (p) => link.hover(p ? rowsHighlight(counties, [p.row]) : null),
    onClick: (p) => counties.focus(p.row),
    onBrush: (set) => {
      const sel = set ? countySameLevel.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(counties, sel, { dim: true }) : null, { frame: sel.length > 1 });
      selInfo.innerHTML = sel.length ? selSummary(sel) : "";
    },
  });
  aBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.heat, domain: dDom, log: true, fmt: (v) => fmtShort("float", v), label: "人/平方公里" }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  aBody.appendChild(selInfo);
  const HMT_SUBS = new Set(["台", "港", "澳"]);
  const natCensus2020 = data.nation?.census_pop_2020 ?? data.nation?.pop_by_year?.["2020"] ?? null;
  function selSummary(sel) {
    const ml = sel.filter((r) => !HMT_SUBS.has(r.sub));
    const hmt = sel.filter((r) => HMT_SUBS.has(r.sub));
    const pop = sel.reduce((a, r) => a + (r.v.population || 0), 0);
    const mlPop = ml.reduce((a, r) => a + (r.v.population || 0), 0);
    const top = [...sel].sort((a, b) => (b.v.population || 0) - (a.v.population || 0)).slice(0, 5);
    let shareText = "";
    if (!ml.length) {
      shareText = "（仅港澳台县级单元，不计入 2020 七普大陆人口分母）";
    } else if (!hmt.length) {
      shareText = natCensus2020
        ? `（分子：已选 ${int(ml.length)} 个大陆县 2020 七普人口 ${count3(mlPop)}；分母：2020 七普同时点大陆人口 ${count3(natCensus2020)}，占 ${pct(mlPop / natCensus2020)}）`
        : "";
    } else {
      shareText = natCensus2020
        ? `（其中大陆 ${int(ml.length)} 县 2020 七普人口 ${count3(mlPop)} ÷ 2020 七普大陆人口 ${count3(natCensus2020)} = ${pct(mlPop / natCensus2020)}；港澳台 ${int(hmt.length)} 单元不计入大陆分母）`
        : `（含大陆 ${int(ml.length)} 县与港澳台 ${int(hmt.length)} 单元，年份与地域口径不同）`;
    }
    return `<b>${int(sel.length)}</b> 个县级行政区 · ${count3(pop)} 人${shareText}<br><span class="sub">人口最多： ${top.map((r) => `${esc(r.name)}, ${esc(r.sub)}`).join(" · ")}</span> ${frameBtn()}<button type="button" class="adv-mini" data-clear>清除</button>`;
  }
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; } });

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["cn_census", "cn_economy", "cn_census", "cn_census"], [
    "切换层级可按城市或省级行政区显示人口增长。灰色表示缺测。",
    `累计人口与增长采用各地常住人口统计。增长指标为复合年均率。`,
    `县级资料口径见 ${esc(data.countyVintage)}。`,
    "年龄中位数为县级统计值。",
    ...(data.countiesOffMap ? [`${int(data.countiesOffMap)} 个县级行政区暂无可高亮地格。`] : []),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? counties.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      hist?.setHot(r ? hist.binOf(r.v.density)?.i ?? null : null);
    },
    onEscape() {
      if (scatter.selected || pinnedBin != null) {
        scatter.setSelected(null); pinnedBin = null; link.base(null); selInfo.innerHTML = ""; binInfo.innerHTML = "";
        return true;
      }
      return false;
    },
  };
}

function medianOf(rows, k) {
  const s = rows.map((r) => r.v[k]).filter(fin).sort((a, b) => a - b);
  return s.length ? s[Math.floor(s.length / 2)] : null;
}
