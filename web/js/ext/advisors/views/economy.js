// Economy advisor: GDP by industry, metro GDP on the map, leaders, specialisation and growth vs output.
import { esc, fin, ratio, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { money, dollars, pct, int, signedPct, count3, fmtShort } from "../core/fmt.js";
import { barList, rampLegend, sizeLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, selectBox, sourcesHtml, frameBtn } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { icon } from "../../../ui/icon.js";
import { hasIcon } from "../../../icons.js";

export const METRO_MIN = 250000;
const short = (s) => String(s || "").replace(/\s*\(.*\)\s*$/, "");
const indIcon = (k) => (hasIcon(`i-${k}`) ? icon(`i-${k}`, "•", { size: 14 }) : k === "government" ? icon("i-public_admin", "🏛", { size: 14 }) : "");

export function mount(ctx) {
  const { app, data, el, link, params } = ctx;
  const nation = app.data.nation;
  const n = nation.nation || {};
  const metros = data.levels.metros;
  const rows = metros.rows;
  const gdpInd = n.gdp_by_industry || {};
  const jobInd = Object.keys(nation.industries || {});

  const metroOnly = rows.filter((r) => r.unitLevel !== "province");
  // --- headline -------------------------------------------------------------------------------------------------
  const topInd = Object.entries(gdpInd).filter(([, v]) => fin(v)).sort((a, b) => b[1] - a[1])[0];
  const natPcOff = fin(n.gdp_per_capita_official) ? n.gdp_per_capita_official : null;
  const natPcEst = ratio(n.gdp, n.population);
  el.insertAdjacentHTML("beforeend", tiles([
    { label: `GDP ${n.gdp_year || ""}`, value: money(n.gdp), sub: "人民币当年价（大陆）" },
    {
      label: "人均 GDP",
      value: money(natPcOff ?? natPcEst),
      sub: natPcOff != null ? `${n.gdp_year || ""} 公报值（年末估算 ${money(natPcEst)}）` : "GDP ÷ 常住人口",
    },
    topInd
      ? { label: "首位行业", value: short(nation.gdp_industries?.[topInd[0]] || topInd[0]), sub: `${pct(topInd[1] / n.gdp)} 占 GDP` }
      : { label: `人均可支配收入 ${n.income_year || 2024}`, value: dollars(n.median_income), sub: `覆盖 ${int(metroOnly.length)} 城（另含台湾省全口径）` },
  ]));

  // --- GDP by industry ------------------------------------------------------------------------------------------
  const stRows = data.levels.states.rows;
  const indRows = Object.entries(gdpInd).filter(([, v]) => fin(v)).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({
    key: k, label: short(nation.gdp_industries?.[k] || k), full: nation.gdp_industries?.[k], value: v, text: money(v), sub: pct(v / n.gdp), icon: indIcon(k),
  }));
  const states = app.data.states || [];
  let indBars = null;
  if (indRows.length) {
    const indBody = section(el, { title: "分行业 GDP", kicker: "全国", note: "以人民币当年价统计各行业增加值。悬停行业可高亮以它为主的省级行政区，点击查看优势城市。" });
    indBars = barList(indBody, {
      rows: indRows, ariaLabel: "分行业 GDP",
      onHover: (r) => {
        if (!r) return link.hover(null);
        const top = states.map((s, i) => ({ i, v: ratio(s.gdp_by_industry?.[r.key], s.gdp) })).filter((x) => fin(x.v)).sort((a, b) => b.v - a.v).slice(0, 8);
        link.hover({ states: new Set(top.map((x) => x.i)), dimOthers: true });
      },
      onClick: (r) => { setIndustry(r.key === "government" ? "public_admin" : r.key); specBody.scrollIntoView({ behavior: "smooth", block: "start" }); },
    });
  } else {
    el.insertAdjacentHTML("beforeend", `<p class="adv-note pad">公开统计暂未发布与 20 门类一一对应的分行业 GDP，各城行业构成详见下方「城市优势行业」。</p>`);
  }

  // --- map: metro GDP circles -----------------------------------------------------------------------------------
  const mapBody = section(el, { title: "城市经济分布", note: "圆圈面积表示城市 GDP，颜色表示人均 GDP。悬停查看数值，点击打开城市。" });
  const ppDomain = robustDomain(rows.filter((r) => r.v.population >= 100000).map((r) => r.v.gdp_pc), 0.03, true) || [30000, 120000];
  const ppColor = colorScale({ type: "seq", domain: ppDomain, ramp: RAMPS.gold });
  const gMax = Math.max(...rows.map((r) => r.v.gdp || 0));
  const spanOf = (r) => (Array.isArray(r.ref.growth_years) && r.ref.growth_years.length === 2 ? `${r.ref.growth_years[0]}–${r.ref.growth_years[1]}` : "");
  const bubbles = ctx.bubbles("gdp", {
    rMax: 30, minR: 1.5, alpha: 0.6,
    tip: (b) => {
      const r = b.row;
      const py = r.ref.population_year ? `（${r.ref.population_year}）` : "";
      const basis = r.v.gdp_pc_basis ? ` <span class="sub">${esc(r.v.gdp_pc_basis)}</span>` : "";
      return `<b>${esc(r.name)}</b> <span class="sub">${esc(r.sub)}</span><br>GDP <b>${money(r.v.gdp)}</b> · 人均 <b>${money(r.v.gdp_pc)}</b>${basis}<br>${count3(r.v.population)} 人${py}`;
    },
    onHover: (b) => { table.setHot(b ? b.key : null); scatter.setHot(b ? b.key : null); link.hover(b ? rowsHighlight(metros, [b.row]) : null); },
    onClick: (b) => app.selectCity(b.row.ref),
  });
  const bubbleItems = rows.filter((r) => fin(r.v.gdp)).map((r) => ({ key: r.key, x: app.w.grid.cx(r.ref.cell), y: app.w.grid.cy(r.ref.cell), value: r.v.gdp, color: ppColor(r.v.gdp_pc), row: r }));
  bubbles.set(bubbleItems, { vMax: gMax });
  const showBubbles = document.createElement("label");
  showBubbles.className = "adv-check";
  showBubbles.innerHTML = `<input type="checkbox" checked> 显示 GDP 圆圈`;
  showBubbles.querySelector("input").addEventListener("change", (e) => bubbles.set(e.target.checked ? bubbleItems : [], { vMax: gMax }));
  mapBody.appendChild(showBubbles);
  mapBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.gold, domain: ppDomain, fmt: money, label: "人均 GDP" })
    + sizeLegend([1e10, 1e11, 1e12].filter((v) => v <= gMax), (v) => 30 * Math.sqrt(v / gMax) , money, "初始缩放下圆圈面积表示 GDP"));

  // --- leaders --------------------------------------------------------------------------------------------------
  const lBody = section(el, { title: "城市经济排名", note: `人均 GDP 榜覆盖 ${count3(METRO_MIN)} 人及以上城市。台湾省按省级全口径列示于表尾，不与单个地级市直接排位（完整排名见 34 省）。` });
  const big = metroOnly.filter((r) => (r.v.population || 0) >= METRO_MIN);
  segmented(lBody, {
    label: "排序依据", value: "gdp",
    options: [{ value: "gdp", label: "GDP 总量" }, { value: "gdp_pc", label: "人均 GDP" }, { value: "growth", label: "增长最快" }],
    onChange: (v) => { table.setRows(v === "gdp" ? rows : big); table.setColumns(cols, { key: v, dir: "desc" }); },
  });
  const cols = [
    { key: "name", label: "城市", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
    { key: "gdp", label: "GDP", value: (r) => r.v.gdp, text: (r) => money(r.v.gdp), bar: { max: gMax, color: "rgba(224,181,76,.35)" } },
    {
      key: "gdp_pc", label: "人均 GDP", value: (r) => r.v.gdp_pc,
      html: (r) => {
        if (!fin(r.v.gdp_pc)) return "–";
        const b = r.v.gdp_pc_basis || "";
        const tag = b.includes("公报") ? "公" : b.includes("/") ? b.replace(/\b20(?=\d{2})/g, "").replace("估算", "") : "估";
        return `${esc(money(r.v.gdp_pc))} <span class="sub">${esc(tag)}</span>`;
      },
      tip: (r) => (fin(r.v.gdp_pc) ? `${dollars(r.v.gdp_pc)}（${r.v.gdp_pc_basis || "估算"}）` : ""),
    },
    {
      key: "growth", label: "年均增长", value: (r) => r.v.growth,
      html: (r) => {
        const yrs = spanOf(r);
        const tag = yrs && yrs !== "2020–2025" ? ` <span class="sub">${esc(yrs.replace(/\b20(?=\d{2})/g, ""))}</span>` : "";
        return `${esc(signedPct(r.v.growth))}${tag}`;
      },
      tip: (r) => (fin(r.v.growth) ? `${signedPct(r.v.growth, 2)}${spanOf(r) ? `（${spanOf(r)}）` : ""}` : ""),
    },
  ];
  const table = createTable(lBody, {
    caption: "城市 GDP 排名", columns: cols, rows, sort: { key: "gdp", dir: "desc" }, rank: true, maxHeight: 280,
    excludeRank: (r) => r.unitLevel === "province",
    search: "搜索城市",
    onHover: (r) => { link.hover(r ? rowsHighlight(metros, [r]) : null); bubbles.setHot(r ? r.key : null); scatter.setHot(r ? r.key : null); },
    onClick: (r) => app.selectCity(r.ref),
  });

  // --- specialisation -------------------------------------------------------------------------------------------
  const specBody = section(el, { title: "城市优势行业", note: `区位商为本市行业就业占比除以全国同业就业占比。纳入 ${count3(METRO_MIN)} 人及以上城市，地图高亮区位商领先的 15 城。` });
  let industry = params.industry && jobInd.includes(params.industry) ? params.industry : "manufacturing";
  const indSel = selectBox(specBody, {
    label: "行业", value: industry,
    options: jobInd.map((k) => ({ value: k, label: short(nation.industries[k]) })),
    onChange: (v) => setIndustry(v),
  });
  const specInfo = document.createElement("p");
  specInfo.className = "adv-note";
  specBody.appendChild(specInfo);
  const lq = (r, k = industry) => {
    const o = r.ref;
    const us = ratio(n.jobs?.[k], n.employed);
    return us ? ratio(ratio(o.jobs?.[k], o.employed), us) : null;
  };
  const specTable = createTable(specBody, {
    caption: "行业优势城市", rank: true, maxHeight: 260, rows: [],
    columns: [
      { key: "name", label: "城市", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "share", label: "就业占比", value: (r) => ratio(r.ref.jobs?.[industry], r.ref.employed), text: (r) => pct(ratio(r.ref.jobs?.[industry], r.ref.employed)) },
      { key: "lq", label: "区位商", value: (r) => lq(r), text: (r) => (fin(lq(r)) ? `×${lq(r).toFixed(2)}` : "–"), bar: { max: 1, color: "rgba(74,134,214,.4)" } },
      { key: "workers", label: "就业人数", value: (r) => r.ref.jobs?.[industry], text: (r) => count3(r.ref.jobs?.[industry]) },
    ],
    sort: { key: "lq", dir: "desc" },
    onHover: (r) => { link.hover(r ? rowsHighlight(metros, [r]) : null); scatter.setHot(r ? r.key : null); bubbles.setHot(r ? r.key : null); },
    onClick: (r) => app.selectCity(r.ref),
  });

  // --- scatter --------------------------------------------------------------------------------------------------
  const scBody = section(el, { title: "人口增长与经济产出", note: "每个点表示一座城市。横轴为人均 GDP，纵轴为人口复合年均增长率，点大小为人口。拖动框选可高亮。" });
  const scCtl = document.createElement("div");
  scCtl.className = "adv-row";
  scBody.appendChild(scCtl);
  let colorBy = "lq", allMetros = false;
  const colorOptions = [
    { value: "lq", label: "所选行业区位商" },
    ...(rows.some((r) => fin(r.v.unemployment)) ? [{ value: "unemployment", label: "失业率" }] : []),
    { value: "median_income", label: "可支配收入" },
    { value: "none", label: "无" },
  ];
  selectBox(scCtl, {
    label: "设色", value: colorBy,
    options: colorOptions,
    onChange: (v) => { colorBy = v; drawScatter(); },
  });
  segmented(scCtl, { label: "城市", value: "big", options: [{ value: "big", label: `${count3(METRO_MIN)}+` }, { value: "all", label: "全部" }], onChange: (v) => { allMetros = v === "all"; drawScatter(); } });
  const legendEl = document.createElement("div");
  const scatter = createScatter(scBody, {
    points: [], height: 300,
    x: { label: "人均 GDP", fmt: (v) => money(v), log: true },
    y: { label: "人口年均增长", fmt: (v) => fmtShort("signed", v) },
    size: { label: "人口", fmt: count3, max: 15, min: 2 },
    refY: [{ v: n.growth ?? 0, label: `全国 ${signedPct(n.growth)}` }],
    onHover: (p) => { link.hover(p ? rowsHighlight(metros, [p.row]) : null); bubbles.setHot(p ? p.key : null); table.setHot(p ? p.key : null, false); },
    onClick: (p) => app.selectCity(p.row.ref),
    onBrush: (set) => {
      const sel = set ? rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(metros, sel, { dim: true }) : specHighlight(), { frame: sel.length > 1 });
      bubbles.setSelected(set);
      brushInfo.innerHTML = sel.length ? brushSummary(sel) : "";
    },
  });
  scBody.appendChild(legendEl);
  const brushInfo = document.createElement("div");
  brushInfo.className = "adv-brushinfo";
  scBody.appendChild(brushInfo);
  const HMT_IDS = new Set(["710000", "810000", "820000"]);
  function brushSummary(sel) {
    const ml = sel.filter((r) => !HMT_IDS.has(r.key));
    const hmt = sel.filter((r) => HMT_IDS.has(r.key));
    const pop = sel.reduce((a, r) => a + (r.v.population || 0), 0);
    const gdp = sel.reduce((a, r) => a + (r.v.gdp || 0), 0);
    const gdpYr = n.gdp_year || nation.year || 2025;
    const natGdpRef = nation.gdp_by_year?.[String(gdpYr)] ?? n.gdp;
    const mlSameYr = ml.filter((r) => r.ref.gdp_year === gdpYr && fin(r.v.gdp));
    const mlGdp = mlSameYr.reduce((a, r) => a + r.v.gdp, 0);
    let shareText = "";
    if (!ml.length) {
      shareText = `（仅港澳台，全国分母为 ${gdpYr} 年大陆口径，不计入分母）`;
    } else if (!hmt.length) {
      shareText = mlSameYr.length === ml.length && natGdpRef
        ? `（分子：已选 ${ml.length} 城 ${gdpYr} 年大陆 GDP ${money(mlGdp)}；分母：${gdpYr} 年大陆 GDP ${money(natGdpRef)}，占 ${pct(mlGdp / natGdpRef)}）`
        : `（所选城市 GDP 年份不一，不直接除以 ${gdpYr} 年大陆 GDP）`;
    } else {
      shareText = natGdpRef && mlSameYr.length
        ? `（其中大陆 ${mlSameYr.length} 城 ${gdpYr} 年 GDP ${money(mlGdp)} ÷ ${gdpYr} 年大陆 GDP ${money(natGdpRef)} = ${pct(mlGdp / natGdpRef)}；港澳台 ${hmt.length} 地不计入大陆分母）`
        : `（混选大陆与港澳台，全国分母仅含大陆）`;
    }
    const popYears = [...new Set(sel.map((r) => r.ref.population_year).filter(Boolean))].sort();
    const popNote = popYears.length > 1 ? `（人口含 ${popYears.join("/")} 年）` : (popYears.length === 1 ? `（${popYears[0]} 年）` : "");
    return `<b>${sel.length}</b> 个城市已选 · ${count3(pop)} 人${popNote} · ${money(gdp)} GDP${shareText} ${frameBtn()}<button type="button" class="adv-mini" data-clear>清除</button>`;
  }
  brushInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(specHighlight()); bubbles.setSelected(null); brushInfo.innerHTML = ""; } });

  function drawScatter() {
    const list = metroOnly.filter((r) => allMetros || (r.v.population || 0) >= METRO_MIN);
    const cv = (r) => (colorBy === "lq" ? lq(r) : colorBy === "none" ? null : r.v[colorBy]);
    let color = null, legend = "";
    if (colorBy !== "none") {
      const dom = robustDomain(list.map(cv), 0.03, colorBy === "lq");
      if (dom) {
        const spec = colorBy === "lq" ? { type: "seq", domain: [Math.max(0.2, dom[0]), Math.max(1.5, dom[1])], log: true, ramp: RAMPS.seq } : { type: "seq", domain: dom, ramp: colorBy === "unemployment" ? RAMPS.heat : RAMPS.gold };
        const cs = colorScale(spec);
        color = (c) => cs(c);
        const f = colorBy === "lq" ? (v) => `×${v.toFixed(1)}` : colorBy === "unemployment" ? (v) => pct(v) : money;
        legend = rampLegend({ ramp: spec.ramp, domain: spec.domain, fmt: f, log: spec.log, label: colorBy === "lq" ? `专业化 · ${short(nation.industries[industry]).toLowerCase()}` : colorBy === "unemployment" ? "失业率" : "人均可支配收入" });
      } else {
        legend = `<p class="adv-note">当前设色指标暂无有效观测。</p>`;
      }
    }
    const labels = [...list].sort((a, b) => (b.v.population || 0) - (a.v.population || 0)).slice(0, 8).map((r) => r.key);
    scatter.update({
      points: list.filter((r) => fin(r.v.gdp_pc) && fin(r.v.growth)).map((r) => ({ key: r.key, x: r.v.gdp_pc, y: r.v.growth, s: r.v.population, c: cv(r), label: r.name, sub: r.sub, row: r })),
      color, labels, colorLabel: colorBy === "none" ? null : colorBy === "lq" ? "区位商" : colorBy === "unemployment" ? "失业率" : "可支配收入",
      colorFmt: colorBy === "lq" ? (v) => `×${(+v).toFixed(2)}` : colorBy === "unemployment" ? pct : dollars,
    });
    legendEl.innerHTML = legend;
  }

  let specTop = [];
  const specHighlight = () => (specTop.length ? rowsHighlight(metros, specTop, { ringMax: 15 }) : null);
  function setIndustry(k) {
    industry = k;
    indSel.set(k);
    const list = big.filter((r) => fin(lq(r))).sort((a, b) => lq(b) - lq(a));
    specTop = list.slice(0, 15);
    const maxLq = Math.max(1, ...list.slice(0, 40).map((r) => lq(r)));
    specTable.setColumns([
      { key: "name", label: "城市", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "share", label: "就业占比", value: (r) => ratio(r.ref.jobs?.[industry], r.ref.employed), text: (r) => pct(ratio(r.ref.jobs?.[industry], r.ref.employed)) },
      { key: "lq", label: "区位商", value: (r) => lq(r), text: (r) => (fin(lq(r)) ? `×${lq(r).toFixed(2)}` : "–"), bar: { max: maxLq, color: "rgba(74,134,214,.45)" } },
      { key: "workers", label: "就业人数", value: (r) => r.ref.jobs?.[industry], text: (r) => count3(r.ref.jobs?.[industry]) },
    ], { key: "lq", dir: "desc" });
    specTable.setRows(list);
    const us = ratio(n.jobs?.[k], n.employed);
    specInfo.innerHTML = `全国: <b>${pct(us)}</b> 的就业居民（${count3(n.jobs?.[k])} 人）从事： ${esc(short(nation.industries[k]).toLowerCase())}.`;
    if (!scatter.selected) link.base(specHighlight());
    indBars?.setSelected(k === "public_admin" ? "government" : k);
    drawScatter();
  }
  setIndustry(industry);

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["cn_economy", "cn_census"], [
    "GDP 按产出地统计（2025 年人民币当年价），就业按居住地统计（大陆 2020 七普，港澳台 2024）。",
    "人均 GDP 优先采用官方同年公报值（标“公”），其余按 GDP ÷ 期末人口估算，跨年城市标明“25/24”或“25/20”。",
    "全国占比分母为中国大陆 31 省区市同年 GDP，港澳台不计入大陆分母；港澳台本币按官方汇率折算详见年鉴。",
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? metros.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      specTable.setHot(r ? r.key : null);
    },
    onEscape() {
      if (scatter.selected) { scatter.setSelected(null); link.base(specHighlight()); bubbles.setSelected(null); brushInfo.innerHTML = ""; return true; }
      return false;
    },
  };
}
