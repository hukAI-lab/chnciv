// Knowledge advisor: degrees, broadband and the Science yield.
import { esc, fin, ratio, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { money, pct, int, count3, fmtShort } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { scienceLens } from "../core/lenses.js";

const METRO_MIN = 250000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const nation = app.data.nation;
  const { states, metros, counties } = data.levels;
  const sci = nation.yields?.find((y) => y.key === "science");
  const usSci = n.yields?.science;
  const usShare = ratio(usSci, n.employed);
  const wavg = (rows, k) => {
    if (!rows) return null;
    let a = 0, w = 0;
    for (const r of rows) if (fin(r.v[k]) && fin(r.v.population)) { a += r.v[k] * r.v.population; w += r.v.population; }
    return w ? a / w : null;
  };

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "科技相关就业", value: count3(usSci), sub: `${pct(usShare)} 占就业居民比例`, color: sci?.color },
    { label: "高等教育", value: pct(wavg(counties?.rows, "bachelors")), sub: "大专及以上受教育人口占比" },
    { label: "固定宽带（2024）", value: pct(wavg(states?.rows, "broadband")), sub: "省级每百人固定宽带接入用户数" },
  ]));

  // --- the map: degrees by default (the scatter's x axis), or the Science yield's share by metro ----------------
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const picker = mapPicker(ctx, mapRow, {
    value: counties ? "bachelors" : "science",
    options: [
      ...(counties ? [{ value: "bachelors", label: "学历", lens: () => "bachelors" }] : []),
      { value: "science", label: "科技相关就业", lens: () => scienceLens(data) },
      ...(counties ? [{ value: "broadband", label: "固定宽带参考层", lens: () => "broadband" }] : []),
      { value: "terrain", label: "地形", lens: () => null },
    ],
  });

  // --- science yield --------------------------------------------------------------------------------------------
  const sBody = section(el, { title: "科技产出", note: `${esc(sci?.description || "纳入科技产出的就业行业见年鉴。")} 占比榜覆盖 ${count3(METRO_MIN)} 人及以上城市。` });
  const sHost = document.createElement("div");
  let mode = "share";
  segmented(sBody, { label: "排序依据", value: mode, options: [{ value: "share", label: "就业占比" }, { value: "abs", label: "就业人数" }], onChange: (v) => { mode = v; drawSci(); } });
  const sMap = document.createElement("button");
  sMap.type = "button";
  sMap.className = "adv-mini";
  sMap.textContent = "显示科技就业滤镜";
  sMap.addEventListener("click", () => picker.set("science"));
  sBody.querySelector(".adv-seg")?.after(sMap);
  sBody.appendChild(sHost);
  const share = (r) => ratio(r.v.y_science, r.v.employed);
  const metroSameLevel = metros.rows.filter((r) => r.unitLevel !== "province");
  function drawSci() {
    sHost.innerHTML = "";
    const list = mode === "abs" ? topBy(metroSameLevel, (r) => r.v.y_science, { n: 12 }) : topBy(metroSameLevel, share, { n: 12, min: METRO_MIN });
    barList(sHost, {
      rank: true, ariaLabel: "科技就业领先城市",
      rows: list.map((x) => ({ key: x.r.key, label: x.r.name, sub: mode === "abs" ? pct(share(x.r)) : `×${(share(x.r) / usShare).toFixed(2)} 全国`, value: x.v, text: mode === "abs" ? count3(x.v) : pct(x.v), color: sci?.color, row: x.r })),
      onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null),
      onClick: (r) => metros.focus(r.row),
    });
  }
  drawSci();

  // --- degrees vs income (level-matched) ------------------------------------------------------------------------
  const realCountyInc = counties ? counties.rows.filter((r) => fin(r.v.income) && fin(r.v.bachelors)) : [];
  const dBody = section(el, { title: "学历与收入", note: "横轴为大专及以上占比，纵轴为 2024 年人均可支配收入。所有点均为层级匹配的实测地区，不混入上级参考回填值。" });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let level = "states";
  segmented(dCtl, {
    label: "地区", value: level,
    options: [
      { value: "states", label: "省级行政区" },
      { value: "metros", label: "城市" },
      ...(realCountyInc.length ? [{ value: "counties", label: `区县实测 (${realCountyInc.length})` }] : []),
    ],
    onChange: (v) => { level = v; drawDeg(); },
  });
  const degNote = document.createElement("p");
  degNote.className = "adv-note";
  dBody.appendChild(degNote);
  const lv = () => data.levels[level];
  const inc = (r) => (level === "counties" ? r.v.income : r.v.median_income);
  const bbDom = robustDomain(states.rows.map((r) => r.v.broadband), 0.02) || [0.35, 0.65];
  const bbColor = colorScale({ type: "seq", domain: bbDom, ramp: RAMPS.seq });
  const scatter = createScatter(dBody, {
    height: 300, points: [],
    x: { label: "大专及以上占比", fmt: (v) => fmtShort("pct", v) },
    y: { label: "人均可支配收入", fmt: money, log: true },
    size: { label: "人口", fmt: count3, max: 14, min: 1.4 },
    color: (c) => (fin(c) ? bbColor(c) : "#c9a45c"), colorLabel: "省级固定宽带", colorFmt: (v) => pct(v),
    onHover: (p) => link.hover(p ? rowsHighlight(lv(), [p.row]) : null),
    onClick: (p) => lv().focus(p.row),
    onBrush: (set) => {
      const sel = set ? lv().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> ${data.levels[level].label} · ${count3(sel.reduce((a, r) => a + (r.v.population || 0), 0))} 人 ${frameBtn()}<button type="button" class="adv-mini" data-clear>清除</button>` : "";
    },
  });
  const bbLegendEl = document.createElement("div");
  bbLegendEl.innerHTML = rampLegend({ ramp: RAMPS.seq, domain: bbDom, fmt: (v) => fmtShort("pct", v), label: "每百人固定宽带接入（省级）" });
  dBody.appendChild(bbLegendEl);
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  dBody.appendChild(selInfo);
  const clearSel = () => { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; };
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) clearSel(); });
  function drawDeg() {
    clearSel();
    const rows = lv().rows.filter((r) => (level === "states" || r.unitLevel !== "province") && fin(r.v.bachelors) && fin(inc(r)));
    const useBb = level === "states";
    bbLegendEl.hidden = !useBb;
    degNote.textContent = level === "states"
      ? `展示 ${rows.length} 个有同级实测的省级行政区，颜色表示省级 2024 年固定宽带普及率。`
      : level === "metros"
        ? `展示 ${rows.length} 座披露 2024 年市级可支配收入的城市（不含宽带分省回填着色）。`
        : `仅绘制同时具备 2024 年区县可支配收入实测与七普学历的 ${rows.length} 个区（北京市），不混入市/省回填值。`;
    scatter.update({
      points: rows.map((r) => ({ key: r.key, x: r.v.bachelors, y: inc(r), s: r.v.population, c: useBb ? r.v.broadband : null, label: r.name, sub: r.sub, row: r })),
      labels: topBy(rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key),
    });
  }
  drawDeg();

  // --- broadband (provincial level-matched) ---------------------------------------------------------------------
  const bbRows = states.rows.filter((r) => fin(r.v.broadband));
  const bBody = section(el, { title: "省级固定宽带普及分布", note: "固定宽带普及率为 2024 年省级口径（每百人固定宽带接入用户数），当前无全国分县实测，故按省级行政区展示分布与排行。" });
  const bHost = document.createElement("div");
  bBody.appendChild(bHost);
  const bbVals = bbRows.map((r) => r.v.broadband);
  const bbMin = bbVals.length ? Math.max(0, Math.floor(Math.min(...bbVals) * 20) / 20) : 0.35;
  const bbMax = bbVals.length ? Math.min(1, Math.ceil(Math.max(...bbVals) * 20) / 20) : 0.65;
  const bbHistDom = bbMax > bbMin ? [bbMin, bbMax] : [0, 1];
  const bbHist = histogram(bHost, {
    values: bbRows.map((r) => ({ key: r.key, v: r.v.broadband })), bins: 14, domain: bbHistDom, height: 110,
    fmt: (v) => fmtShort("pct", v), unitLabel: "省级行政区", label: "省级固定宽带普及率分布",
    colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.seq })(t),
    onHover: (bin) => link.hover(bin ? rowsHighlight(states, bin.keys.map((k) => states.byKey.get(k)), { dim: true }) : null),
  });
  const bbTable = createTable(bBody, {
    caption: "省级固定宽带普及率", rank: true, maxHeight: 240, search: "搜索省级行政区（保留全量名次）",
    rows: bbRows,
    columns: [
      { key: "name", label: "省级行政区", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "population", label: "人口", value: (r) => r.v.population, text: (r) => count3(r.v.population) },
      { key: "broadband", label: "固定宽带", value: (r) => r.v.broadband, text: (r) => pct(r.v.broadband), bar: { max: 1, color: "rgba(74,134,214,.4)" } },
      { key: "bachelors", label: "学历", value: (r) => r.v.bachelors, text: (r) => pct(r.v.bachelors) },
    ],
    sort: { key: "broadband", dir: "desc" },
    onHover: (r) => link.hover(r ? rowsHighlight(states, [r]) : null),
    onClick: (r) => states.focus(r),
  });
  ctx.cleanup(() => bbTable.destroy());

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["cn_census", "cn_culture", "cn_economy"], [
    "科技产出按指定行业的就业居民统计。",
    "省级与城市学历指标按县级七普人口加权汇总；固定宽带为 2024 年省级直接统计值。",
    "科技就业滤镜按城市数据着色，灰色表示缺测。",
    ...(data.countiesOffMap ? [`${int(data.countiesOffMap)} 个县级行政区暂无可高亮地格。`] : []),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? lv().rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      const st = h.cell >= 0 ? states.rowAtCell(h.cell) : null;
      bbHist.setHot(st && fin(st.v.broadband) ? bbHist.binOf(st.v.broadband)?.i ?? null : null);
    },
    onEscape() {
      if (scatter.selected) { clearSel(); return true; }
      return false;
    },
  };
}
