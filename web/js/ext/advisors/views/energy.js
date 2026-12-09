// Energy & Resources advisor: the 处入图 power 处, mines and oil & gas plays.
import { esc, fin } from "../core/util.js";
import { fmtValue, mw, int, count3 } from "../core/fmt.js";
import { barList, shareBar, stackedBars, sizeLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, chips, sourcesHtml } from "../core/view.js";
import { frameBox, focusPoint } from "../core/frame.js";
import { resolveProvinceAbbr } from "../core/data.js";
import { glyph } from "../../../ui/icon.js";

const GROUPS = [
  { id: "thermal", label: "发电设施", types: ["nuclear", "coal_plant", "gas_plant", "geothermal"] },
  { id: "water", label: "水电", types: ["hydro", "pumped_storage"] },
  { id: "renew", label: "风电、光伏与储能", types: ["wind", "solar", "battery"] },
  { id: "mines", label: "矿区", types: ["coal_mine", "gold", "copper", "iron", "silver", "platinum", "molybdenum", "lead_zinc", "rare_earths", "uranium"] },
  { id: "plays", label: "油气田", types: ["oil", "gas"] },
];

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const res = app.data.resources;
  if (!res) {
    el.innerHTML = `<p class="adv-empty pad">暂无资源数据。</p>`;
    return {};
  }
  const types = res.types;
  const typeById = new Map(types.map((t) => [t.id, t]));
  const items = res.items.map((it, i) => ({ ...it, idx: i, key: String(i) }));
  const nat = res.summary?.national || {};
  const isMW = (t) => typeById.get(t)?.unit === "MW";
  const mwTypes = types.filter((t) => t.unit === "MW");
  const states = app.data.states || [];
  const stateIdx = new Map(states.map((s, i) => [s.abbr, i]));
  // Draw groups in GROUPS order, plus any type the groups do not list.
  const listed = new Set(GROUPS.flatMap((g) => g.types));
  const groups = GROUPS.map((g) => ({ ...g, types: g.types.filter((t) => typeById.has(t)) })).filter((g) => g.types.length);
  const extra = types.filter((t) => !listed.has(t.id)).map((t) => t.id);
  if (extra.length) groups.push({ id: "other", label: "其他", types: extra });

  const st = { on: new Set(types.map((t) => t.id)), min: 0, state: null };
  ctx.setShowResources(true);

  // --- headline -------------------------------------------------------------------------------------------------
  const totalMW = mwTypes.reduce((a, t) => a + (nat[t.id]?.value || 0), 0);
  const sites = mwTypes.reduce((a, t) => a + (nat[t.id]?.count || 0), 0);
  const top = el.appendChild(document.createElement("div"));
  top.innerHTML = tiles([
    { label: "入图装机", value: mw(totalMW), sub: `${int(sites)} 处` },
    { label: "矿区", value: int(groups.find((g) => g.id === "mines")?.types.reduce((a, t) => a + (nat[t]?.count || 0), 0) || 0), sub: "达到收录门槛" },
    { label: "油气田", value: int((nat.oil?.count || 0) + (nat.gas?.count || 0)), sub: "油气资源格" },
  ]) + `<p class="adv-callout">${esc(res.summary?.note || "统计范围为入图地点。")}</p>`;

  // --- national mix ---------------------------------------------------------------------------------------------
  const mixBody = section(el, { title: "全国入图电源结构", kicker: "达到各类收录门槛的地点", note: "按电源类型汇总达到收录门槛的入图设施装机容量。" });
  const mixParts = mwTypes.map((t) => ({ key: t.id, label: t.name, value: nat[t.id]?.value || 0, color: t.color, text: mw(nat[t.id]?.value), icon: glyph(t, 14) })).sort((a, b) => b.value - a.value);
  const mixHover = (p) => {
    if (!p) { link.hover(null); bubbles.setSelected(null); return; }
    const set = new Set(visible().filter((it) => it.type === p.key).map((it) => it.idx));
    link.hover({ resources: set, dimOthers: true });
    bubbles.setSelected(new Set(visible().filter((it) => it.type === p.key).map((it) => it.key)));
  };
  const solo = (typeId) => {
    const only = st.on.size === 1 && st.on.has(typeId);
    st.on = only ? new Set(types.map((t) => t.id)) : new Set([typeId]);
    typeChips.set(st.on);
    apply();
  };
  shareBar(mixBody, { parts: mixParts, legend: false, onHover: mixHover, onClick: (p) => solo(p.key) });
  const mixBars = barList(mixBody, {
    rows: mixParts.map((p) => ({ ...p, sub: `${int(nat[p.key]?.count || 0)} 处` })),
    onHover: mixHover, onClick: (p) => solo(p.key), ariaLabel: "各类入图装机容量",
  });

  // --- filters --------------------------------------------------------------------------------------------------
  const fBody = section(el, { title: "筛选地图资源", note: "点击类别切换显示。按住 Alt 点击可单独显示一类。圆圈面积随装机容量变化。" });
  const typeChips = chips(fBody, {
    label: "资源类别",
    items: groups.flatMap((g) => g.types.map((t) => {
      const ty = typeById.get(t);
      return { key: t, label: ty.name.replace(/ \(shale play\)/, ""), color: ty.color, icon: glyph(ty, 13), count: nat[t]?.count ?? null };
    })),
    onChange: (on) => { st.on = on; apply(); },
  });
  const quick = document.createElement("div");
  quick.className = "adv-row";
  quick.innerHTML = groups.map((g) => `<button type="button" class="adv-mini" data-g="${g.id}">${esc(g.label)}</button>`).join("") +
    `<button type="button" class="adv-mini" data-g="all">全部</button><button type="button" class="adv-mini" data-g="none">无</button>`;
  fBody.appendChild(quick);
  quick.addEventListener("click", (e) => {
    const g = e.target.closest("[data-g]")?.dataset.g;
    if (!g) return;
    st.on = g === "all" ? new Set(types.map((t) => t.id)) : g === "none" ? new Set() : new Set(groups.find((x) => x.id === g).types);
    typeChips.set(st.on);
    apply();
  });
  const slider = document.createElement("div");
  slider.className = "adv-slider";
  slider.innerHTML = `<label><span>最低装机容量</span><input type="range" min="0" max="3000" step="100" value="0" aria-label="最低装机容量（兆瓦）"><b>不限</b></label>
    <p class="adv-note adv-min-note" hidden>设置最低装机容量后仅保留电力设施。</p>`;
  fBody.appendChild(slider);
  const range = slider.querySelector("input");
  range.addEventListener("input", () => {
    st.min = +range.value;
    slider.querySelector("b").textContent = st.min ? `≥ ${int(st.min)} MW` : "不限";
    slider.querySelector(".adv-min-note").hidden = !st.min;
    apply();
  });
  const stateChip = document.createElement("div");
  stateChip.className = "adv-row adv-filterbar";
  fBody.appendChild(stateChip);
  stateChip.addEventListener("click", (e) => { if (e.target.closest("[data-clear-state]")) setState(null); });
  const legendBox = document.createElement("div");
  fBody.appendChild(legendBox);

  // --- top 处 ------------------------------------------------------------------------------------------------
  const tBody = section(el, { title: "地点", note: "列出符合筛选条件的资源点。悬停查看地图位置，点击可定位。" });
  const sizeSort = (r) => (isMW(r.type) && fin(r.value) ? r.value : null);
  const itemStateLabel = (r) => (r.state_shares ? Object.keys(r.state_shares).join("/") : r.state ? r.state : r.offshore ? "离岸" : "–");
  const itemStateSearch = (r) => {
    const abbrs = r.state_shares ? Object.keys(r.state_shares) : r.state ? [r.state] : [];
    return abbrs.map((a) => data.provAlias?.get(a)?.text || a).join(" ");
  };
  const itemMatchesState = (it, abbr) => it.state === abbr || !!(it.state_shares && Object.prototype.hasOwnProperty.call(it.state_shares, abbr));
  const table = createTable(tBody, {
    caption: "入图资源点",
    search: "搜索地点、省级行政区（全称/简称）或运营单位",
    searchText: (r) => `${r.name} ${itemStateLabel(r)} ${itemStateSearch(r)} ${r.detail || ""} ${typeById.get(r.type)?.name || ""}`,
    matchRow: (r, q, tokens) => {
      if (tokens.length === 1) {
        const abbr = resolveProvinceAbbr(data.provAlias, q);
        if (abbr) return itemMatchesState(r, abbr);
      }
      const hay = `${r.name} ${itemStateLabel(r)} ${itemStateSearch(r)} ${r.detail || ""} ${typeById.get(r.type)?.name || ""}`.toLowerCase();
      return tokens.every((t) => hay.includes(t));
    },
    rank: true,
    columns: [
      { key: "name", label: "地点", align: "l", width: "minmax(0,1.7fr)", value: (r) => r.name, html: (r) => `<span class="ic">${glyph(typeById.get(r.type), 13)}</span>${esc(r.name)}` },
      { key: "type", label: "类型", align: "l", width: "minmax(0,1fr)", value: (r) => typeById.get(r.type)?.name, text: (r) => typeById.get(r.type)?.name.replace(/ \(shale play\)/, "") || r.type },
      {
        key: "state", label: "省级行政区", align: "l", width: "54px",
        value: (r) => itemStateLabel(r),
        text: (r) => itemStateLabel(r),
        tip: (r) => (r.state_shares
          ? `跨省合并绘制，按原始点归属统计：${Object.entries(r.state_shares).map(([k, v]) => `${k} ${mw(v)}`).join("，")}`
          : !r.state && r.offshore
            ? "离岸油气田（绘图附着至最近陆地格，不计入省级行政区统计）"
            : r.state && r.offshore
              ? `海上/边界电力设施（绘图附着至最近陆地格，按原坐标归入${r.state}统计）`
              : (r.state || "")),
      },
      { key: "value", label: "规模", width: "minmax(0,.95fr)", value: sizeSort, text: (r) => sizeText(r), title: "按装机容量排序（兆瓦）" },
    ],
    rows: [],
    sort: { key: "value", dir: "desc" },
    maxHeight: 300,
    onHover: (r) => {
      link.hover(r ? { resources: new Set([r.idx]), dimOthers: true, label: r.name } : null);
      bubbles.setHot(r ? r.key : null);
    },
    onClick: (r) => flyTo(r),
  });
  function sizeText(r) {
    const t = typeById.get(r.type);
    if (!fin(r.value)) return "–";
    if (t?.unit === "MW") return mw(r.value);
    if (t?.unit === "employees") return `${int(r.value)} 人`;
    if (/tons|tonnes/.test(t?.unit || "")) return `${count3(r.value)} 吨/年`;
    if (/km|平方公里/.test(t?.unit || "")) return `${count3(r.value)} 平方公里`;
    if (t?.unit) return `${count3(r.value)} ${t.unit}`;
    return fmtValue("float", r.value);
  }
  function flyTo(r) {
    focusPoint(app, r.x, r.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2)));
  }

  // --- per state ------------------------------------------------------------------------------------------------
  const sBody = section(el, { title: "省级入图装机", note: "按省级行政区和电源类型汇总。点击筛选，重复点击清除。" });
  const stateRows = states
    .map((s, i) => ({ key: s.abbr, label: s.name, idx: i, parts: s.energy?.by_type || {}, total: s.energy?.total || 0, text: mw(s.energy?.total) }))
    .filter((r) => r.total > 0)
    .sort((a, b) => b.total - a.total);
  const stacks = stackedBars(sBody, {
    rows: stateRows, keys: mwTypes.map((t) => ({ key: t.id, label: t.name, color: t.color })), fmt: (v) => mw(v),
    ariaLabel: "各省级行政区入图装机",
    onHover: (x) => {
      if (!x) return link.hover(null);
      const sIdx = x.row.idx;
      const set = x.part ? new Set(items.filter((it) => itemMatchesState(it, x.row.key) && it.type === x.part).map((it) => it.idx)) : undefined;
      link.hover({ states: new Set([sIdx]), resources: set, dimOthers: true, label: x.part ? `${x.row.label}: ${typeById.get(x.part)?.name || x.part}` : x.row.label });
    },
    onClick: (x) => setState(st.state === x.row.key ? null : x.row.key, true),
  });
  const noPower = states.filter((s) => !(s.energy?.total > 0)).map((s) => s.abbr);
  if (noPower.length) sBody.insertAdjacentHTML("beforeend", `<p class="adv-note">暂无入图电力设施：${esc(noPower.join("、"))}。</p>`);

  // --- explainer ------------------------------------------------------------------------------------------------
  const eBody = section(el, { title: "资源图示与口径", note: "各资源类型的收录门槛和数据来源。" });
  eBody.innerHTML = groups.map((g) => `<h4 class="adv-h4">${esc(g.label)}</h4>${g.types.map((t) => {
    const ty = typeById.get(t);
    const s = nat[t] || {};
    const src = data.source(ty.source);
    const total = fin(s.value) ? (ty.unit === "MW" ? mw(s.value) : `${count3(s.value)} ${ty.unit}`) : (ty.unit === "平方公里" || ty.unit === "km² play area") ? "面积不可累加" : "";
    return `<div class="adv-explain" style="--cc:${esc(ty.color)}"><span class="ic">${glyph(ty, 22)}</span><div>
      <b>${esc(ty.name)}</b> <span class="sub">${int(s.count || 0)} 处入图${total ? ` · ${esc(total)}` : ""} · 单位 ${esc(ty.unit)}</span>
      <p>${esc(ty.description)}</p><span class="src">来源： ${esc(src ? `${src.title} (${src.vintage || src.publisher})` : ty.source)}</span></div></div>`;
  }).join("")}`).join("");

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["cn_energy"], [
    "装机合计为达到各类收录门槛的设施之和，省级汇总按原始点行政归属统计（同格跨省合绘点按各省实装分摊），全国总量守恒。",
    "装机容量以兆瓦计，年发电量另有统计口径。",
    "矿区和油气田采用资源名录中的规模指标，缺测留空。",
    "离岸油气田在地图上附着至最近陆地格以便定位，统计上标为离岸，不计入任何省市行政归属。",
  ]));

  // --- map ------------------------------------------------------------------------------------------------------
  const bubbles = ctx.bubbles("sites", {
    rMax: 24,
    tip: (b) => {
      const it = b.it, t = typeById.get(it.type);
      const stLbl = it.state_shares
        ? Object.entries(it.state_shares).map(([k, v]) => `${k} ${mw(v)}`).join(" / ")
        : it.state
          ? (it.offshore ? `${it.state}（海上/边界）` : it.state)
          : it.offshore ? "离岸" : "";
      return `<b>${esc(it.name)}</b><br>${esc(t.name)} · <b>${esc(mw(it.value))}</b>${stLbl ? ` · ${esc(stLbl)}` : ""}${it.detail ? `<br><span class="sub">${esc(it.detail)}</span>` : ""}`;
    },
    onHover: (b) => table.setHot(b ? b.key : null),
    onClick: (b) => { table.setHot(b.key); flyTo(b.it); },
  });

  function visible() {
    return items.filter((it) => st.on.has(it.type) && (!st.min || (isMW(it.type) && fin(it.value) && it.value >= st.min)) && (!st.state || itemMatchesState(it, st.state)));
  }

  function setState(abbr, fly = false) {
    st.state = abbr;
    stacks.setSelected(abbr);
    apply();
    if (abbr && fly) {
      const b = app.highlightBounds({ states: new Set([stateIdx.get(abbr)]) });
      if (b) frameBox(app, b, { pad: 30, maxScale: 2.6 });
    }
  }

  function apply() {
    const typesOn = st.min ? new Set([...st.on].filter(isMW)) : st.on;
    const all = typesOn.size === types.length && !st.min;
    ctx.setResourceFilter(all ? null : { types: new Set(typesOn), minValue: st.min || undefined });
    const vis = visible();
    table.setRows(vis);
    const mwVis = vis.filter((it) => isMW(it.type) && fin(it.value));
    const vMax = Math.max(1, ...items.filter((it) => isMW(it.type) && fin(it.value)).map((it) => it.value));
    bubbles.set(mwVis.map((it) => ({ key: it.key, x: it.x, y: it.y, value: it.value, color: typeById.get(it.type).color, it })), { vMax });
    const sIdx = st.state ? stateIdx.get(st.state) : null;
    link.base({ dimOthers: true, states: sIdx != null ? new Set([sIdx]) : undefined });
    stateChip.innerHTML = st.state
      ? `<span class="adv-fchip">地区： <b>${esc(states[sIdx]?.name || st.state)}</b> · ${int(vis.length)} 处<button type="button" data-clear-state aria-label="清除地区筛选">✕</button></span>`
      : "";
    const r = (v) => 24 * Math.sqrt(v / vMax);
    legendBox.innerHTML = sizeLegend([250, 1000, 4000].filter((v) => v <= vMax * 1.2), r, (v) => `${int(v)} MW`, "圆圈面积表示装机容量");
    mixBars.setSelected(st.on.size === 1 ? [...st.on][0] : null);
  }
  apply();

  return {
    onMapHover(h) {
      if (h.resource) {
        const it = items[res.items.indexOf(h.resource)];
        if (it) table.setHot(it.key);
      }
    },
    onEscape() {
      if (st.state) { setState(null); return true; }
      return false;
    },
    destroy() {},
  };
}
