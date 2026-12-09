// Prosperity & Housing advisor: income vs home values, poverty, rents and unemployment.
import { esc, fin, colorScale, RAMPS } from "../core/util.js";
import { money, dollars, pct, int, count3, fmtShort } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, lensButton, sourcesHtml, topBy, frameBtn } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";

const METRO_MIN = 250000;
const BIG_METRO = 500000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const { states, metros, counties } = data.levels;
  const hasUnemp = fin(n.unemployment) || states.rows.some((r) => fin(r.v.unemployment)) || metros.rows.some((r) => fin(r.v.unemployment));

  el.insertAdjacentHTML("beforeend", tiles([
    { label: `人均可支配收入（${n.income_year || 2024}）`, value: dollars(n.median_income), sub: "元/人·年 · 2024 统计公报" },
    { label: `住宅均价（${n.home_year || 2024}）`, value: `${dollars(n.home_value)} 元/平方米`, sub: "2024 文化民生表" },
    hasUnemp
      ? { label: "失业率", value: pct(n.unemployment), sub: data.vintage }
      : { label: `城乡收入比（${n.poverty_year || 2024}）`, value: fin(n.poverty) ? fmtShort("ratio", n.poverty) : "–", sub: fin(n.urban_income) && fin(n.rural_income) ? `城镇 ${dollars(n.urban_income)} ÷ 农村 ${dollars(n.rural_income)}` : "2024 统计公报" },
  ]));

  // --- income vs home value -------------------------------------------------------------------------------------
  const aBody = section(el, { title: "收入与住宅均价", note: "横轴为 2024 年人均可支配收入，纵轴为每平方米住宅均价。当前公开数据无全国分县住宅均价实测，为避免跨级混算（如将省级房价与市级收入配对），本节仅在同级城市与省级开展；地图参考底图仍可浏览。" });
  const aCtl = document.createElement("div");
  aCtl.className = "adv-row";
  aBody.appendChild(aCtl);
  let level = "metros";
  segmented(aCtl, { label: "地区", value: level, options: [{ value: "metros", label: "城市" }, { value: "states", label: "省级行政区" }], onChange: (v) => { level = v; drawAfford(); } });
  for (const [id, label] of [["income", "收入参考底图"], ["home", "住宅均价参考底图"]]) {
    const b = lensButton(app, id, label);
    if (b) aCtl.appendChild(b);
  }
  const ratioDomain = [0, 1];
  const ratioColor = colorScale({ type: "seq", domain: ratioDomain, ramp: RAMPS.heat });
  const lv = () => data.levels[level];
  const inc = (r) => r.v.median_income;
  const ratioOf = (r) => (fin(r.v.home_value) && fin(inc(r)) && inc(r) > 0 ? r.v.home_value / inc(r) : null);
  const scatter = createScatter(aBody, {
    height: 310, points: [],
    x: { label: "人均可支配收入", fmt: money, log: true },
    y: { label: "住宅均价（元/平方米）", fmt: money, log: true },
    size: { label: "人口", fmt: count3, max: 14, min: 1.4 },
    color: (c) => ratioColor(c), colorLabel: "每平方米房价收入比", colorFmt: (v) => `×${(+v).toFixed(1)}`,
    onHover: (p) => { link.hover(p ? rowsHighlight(lv(), [p.row]) : null); affTable.setHot(p ? p.key : null, false); },
    onClick: (p) => lv().focus(p.row),
    onBrush: (set) => {
      const sel = set ? lv().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      affTable.setSelected(set);
      selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> 已选 ${lv().label} · ${count3(sel.reduce((a, r) => a + (r.v.population || 0), 0))} 人 ${frameBtn()}<button type="button" class="adv-mini" data-clear>清除</button>` : "";
    },
  });
  aBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.heat, domain: ratioDomain, fmt: (v) => `×${v}`, label: "每平方米房价收入比" }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  aBody.appendChild(selInfo);
  const clearSel = () => { scatter.setSelected(null); affTable.setSelected(null); link.base(null); selInfo.innerHTML = ""; };
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) clearSel(); });
  aBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">房价与收入比较</h4>`);
  const affTable = createTable(aBody, {
    caption: "每平方米房价收入比", rank: true, maxHeight: 260, rows: [], search: "搜索地区",
    columns: [
      { key: "name", label: "地区", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "inc", label: "可支配收入", value: inc, text: (r) => money(inc(r)) },
      { key: "home", label: "住宅", value: (r) => r.v.home_value, text: (r) => money(r.v.home_value) },
      { key: "ratio", label: "比值", value: (r) => ratioOf(r), html: (r) => fin(ratioOf(r)) ? `<span class="dot" style="background:${ratioColor(ratioOf(r))}"></span>×${ratioOf(r).toFixed(1)}` : "–" },
    ],
    sort: { key: "ratio", dir: "desc" },
    onHover: (r) => { link.hover(r ? rowsHighlight(lv(), [r]) : null); scatter.setHot(r ? r.key : null); },
    onClick: (r) => lv().focus(r),
  });
  function drawAfford() {
    clearSel();
    const rows = lv().rows.filter((r) => (level === "states" || r.unitLevel !== "province") && fin(ratioOf(r)));
    scatter.update({
      points: rows.map((r) => ({ key: r.key, x: inc(r), y: r.v.home_value, s: r.v.population, c: ratioOf(r), label: r.name, sub: r.sub, row: r })),
      labels: topBy(rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key),
    });
    affTable.setRows(rows);
  }
  drawAfford();

  // --- poverty (urban/rural income ratio, level-matched) -------------------------------------------------------
  let povHist = null;
  let povLevel = "states";
  const povCountyRows = counties ? counties.rows.filter((r) => r.unitLevel !== "province" && fin(r.v.poverty)) : [];
  const povMetroRows = metros.rows.filter((r) => r.unitLevel !== "province" && fin(r.v.poverty));
  const povStateRows = states.rows.filter((r) => fin(r.v.poverty));
  const povOpts = [
    ...(povStateRows.length ? [{ value: "states", label: `省级 (${povStateRows.length})` }] : []),
    ...(povMetroRows.length ? [{ value: "metros", label: `城市 (${povMetroRows.length})` }] : []),
    ...(povCountyRows.length ? [{ value: "counties", label: `区县实测 (${povCountyRows.length})` }] : []),
  ];
  let povTable = null;
  const povLv = () => data.levels[povLevel];
  if (povOpts.length) {
    povLevel = povOpts[0].value;
    const pBody = section(el, { title: "城乡收入比", note: "2024 年同级城镇居民人均可支配收入 ÷ 农村居民人均可支配收入（直接按本级公报/年鉴原表计算，仅对同级实测地区排位）。" });
    const pCtl = document.createElement("div");
    pCtl.className = "adv-row";
    pBody.appendChild(pCtl);
    segmented(pCtl, { label: "层级", value: povLevel, options: povOpts, onChange: (v) => { povLevel = v; drawPov(); } });
    const lb = lensButton(app, "poverty", "城乡收入比参考底图");
    if (lb) pCtl.appendChild(lb);
    const pNote = document.createElement("p");
    pNote.className = "adv-note";
    pBody.appendChild(pNote);
    const pHost = document.createElement("div");
    pBody.appendChild(pHost);
    const povInc = (r) => (povLevel === "counties" ? r.v.income : r.v.median_income);
    povTable = createTable(pBody, {
      caption: "同级城乡收入比", rank: true, maxHeight: 240, rows: [], search: "搜索地区（保留全量名次）",
      columns: [
        { key: "name", label: "地区", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
        { key: "population", label: "人口", value: (r) => r.v.population, text: (r) => count3(r.v.population) },
        {
          key: "poverty", label: "城乡收入比", value: (r) => r.v.poverty,
          text: (r) => (fin(r.v.poverty) ? `×${r.v.poverty.toFixed(2)}` : "–"),
          tip: (r) => {
            if (!fin(r.v.poverty)) return "";
            const src = povLevel === "states" ? app.data.states?.[r.ref] : povLevel === "metros" ? r.ref : null;
            if (fin(src?.urban_income) && fin(src?.rural_income)) {
              return `${r.name} 2024 年：城镇 ${dollars(src.urban_income)} ÷ 农村 ${dollars(src.rural_income)} = ${r.v.poverty.toFixed(3)} 倍`;
            }
            return `${r.name}：${r.v.poverty.toFixed(3)} 倍`;
          },
          bar: { max: 3.5, color: "rgba(232,119,74,.4)" },
        },
        { key: "income", label: "可支配收入", value: povInc, text: (r) => money(povInc(r)) },
      ],
      sort: { key: "poverty", dir: "desc" },
      onHover: (r) => link.hover(r ? rowsHighlight(povLv(), [r]) : null),
      onClick: (r) => povLv().focus(r),
    });
    function drawPov() {
      const L = povLv();
      const rows = L.rows.filter((r) => (povLevel === "states" || r.unitLevel !== "province") && fin(r.v.poverty));
      pNote.textContent = povLevel === "states"
        ? "省级直接按同年省级城镇收入 ÷ 农村收入计算（如贵州 44,558 ÷ 15,856 ≈ 2.810 倍），不采用下辖县加权。"
        : povLevel === "metros"
          ? `仅包含 2024 年原表同时披露城镇与农村收入的 ${rows.length} 座城市。`
          : `仅包含有 2024 年区县城镇/农村收入实测的 ${rows.length} 个区（其余区县暂缺分县实测，不参与县级排位）。`;
      pHost.innerHTML = "";
      const maxPov = Math.max(2.6, ...rows.map((r) => r.v.poverty || 0));
      povHist = histogram(pHost, {
        values: rows.map((r) => ({ key: r.key, v: r.v.poverty, w: r.v.population })), bins: Math.min(20, Math.max(6, rows.length)), domain: [1, maxPov], height: 110,
        fmt: (v) => fmtShort("ratio", v), unitLabel: L.label, label: `${L.label}城乡收入比分布`,
        colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.heat })(t),
        markers: fin(n.poverty) ? [{ v: n.poverty, label: `全国 ${fmtShort("ratio", n.poverty)}` }] : [],
        onHover: (bin) => link.hover(bin ? rowsHighlight(L, bin.keys.map((k) => L.byKey.get(k)), { dim: true }) : null),
      });
      povTable.setRows(rows);
    }
    drawPov();
    ctx.cleanup(() => povTable.destroy());
  }

  // --- rent & unemployment (only shown when observations exist) ------------------------------------------------
  const hi = topBy(metros.rows, (r) => r.v.rent_burden, { n: 10, min: METRO_MIN });
  const lo = topBy(metros.rows, (r) => r.v.rent_burden, { n: 5, min: METRO_MIN, asc: true });
  if (hi.length || lo.length) {
    const rBody = section(el, { title: "城市租金收入比", note: `城市榜覆盖 ${count3(METRO_MIN)} 人及以上，缺测城市留空。` });
    const rentRows = (list) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: `${dollars(x.r.v.median_rent)}/月`, value: x.v, text: pct(x.v), row: x.r }));
    const rOpts = { onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null), onClick: (r) => metros.focus(r.row) };
    const rmax = Math.max(...hi.map((x) => x.v));
    rBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">较高</h4>`);
    barList(rBody, { ...rOpts, rows: rentRows(hi), max: rmax, ariaLabel: "较高租金收入比" });
    rBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">较低</h4>`);
    barList(rBody, { ...rOpts, rows: rentRows(lo), max: rmax, ariaLabel: "较低租金收入比" });
  }

  if (hasUnemp) {
    const uBody = section(el, { title: "失业率", note: `失业人口占劳动力人口的比例。城市榜覆盖 ${count3(BIG_METRO)} 人及以上，缺测留空。` });
    const uHost = document.createElement("div");
    let uLevel = "states";
    segmented(uBody, { label: "地区", value: uLevel, options: [{ value: "states", label: "省级行政区" }, { value: "metros", label: "主要城市" }], onChange: (v) => { uLevel = v; drawU(); } });
    uBody.appendChild(uHost);
    function drawU() {
      uHost.innerHTML = "";
      const lvU = uLevel === "states" ? states : metros;
      const min = uLevel === "states" ? 0 : BIG_METRO;
      const high = topBy(lvU.rows, (r) => r.v.unemployment, { n: 8, min });
      const low = topBy(lvU.rows, (r) => r.v.unemployment, { n: 8, min, asc: true });
      const max = Math.max(...high.map((x) => x.v));
      const mk = (list) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: uLevel === "metros" ? x.r.sub : "", value: x.v, text: pct(x.v), tone: x.v > n.unemployment * 1.03 ? "bad" : x.v < n.unemployment * 0.97 ? "good" : null, row: x.r }));
      const o = { max, onHover: (r) => link.hover(r ? rowsHighlight(lvU, [r.row]) : null), onClick: (r) => lvU.focus(r.row) };
      uHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">最高</h4>`);
      barList(uHost, { ...o, rows: mk(high) });
      uHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">最低</h4>`);
      barList(uHost, { ...o, rows: mk(low) });
    }
    drawU();
  }

  if (!hi.length && !lo.length && !hasUnemp) {
    el.insertAdjacentHTML("beforeend", `<p class="adv-callout">月租金、租金收入比及城镇调查失业率在当前公开数据集中尚无分省/分市有效观测，相关空榜与顶栏入口已隐藏。</p>`);
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["cn_economy", "cn_culture", "cn_census"], [
    `人均可支配收入为 2024 年各地统计公报与年鉴（cn_economy），住宅均价为 2024 年文化与民生扩展数据（cn_culture）。县级资料口径见 ${esc(data.countyVintage)}。`,
    "住宅均价以元/平方米计。排行与散点仅纳入层级匹配的实测地区。",
    "城乡收入比直接采用同级原表城镇收入 ÷ 农村收入。",
    ...(data.countiesOffMap ? [`${int(data.countiesOffMap)} 个县级行政区暂无可高亮地格。`] : []),
  ]));

  return {
    onMapHover(h) {
      const l = lv();
      const r = h.cell >= 0 ? l.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      affTable.setHot(r ? r.key : null);
      if (povHist) {
        const pL = povLv();
        const c = h.cell >= 0 ? pL.rowAtCell(h.cell) : null;
        povHist.setHot(c && fin(c.v.poverty) ? povHist.binOf(c.v.poverty)?.i ?? null : null);
      }
    },
    onEscape() {
      if (scatter.selected) { clearSel(); return true; }
      return false;
    },
  };
}
