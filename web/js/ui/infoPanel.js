// Shared building blocks for the city and state panels (both render into #city-panel).
import { compact, dollars, esc, int, money, pct, yieldValue } from "../format.js";
import { icon, glyph } from "./icon.js";

// Industry → a "district" glyph: SVG icons i-<key> from icons.js; these emoji are only the fallback.
export const DISTRICT_ICON = {
  agriculture: "🌾", mining: "⛏️", construction: "🏗️", manufacturing: "🏭", wholesale: "📦", retail: "🛍️",
  transportation: "🚢", utilities: "⚡", information: "📡", finance: "🏦", real_estate: "🏘️", professional: "🔬",
  management: "🏢", admin: "🗂️", education: "🎓", health: "🏥", arts: "🎭", accommodation: "🍽️", other: "🔧",
  public_admin: "🏛️",
};

const panelEl = () => document.getElementById("city-panel");

// Yield tiles; `ranks` (optional) adds "#3 of 49" under each.
export function yieldGrid(nation, yields, ranks = null, rankOf = 0) {
  return nation.yields
    .map((y) => {
      const v = yields?.[y.key];
      const r = ranks?.[y.key];
      const label = y.key === "gold" ? "GDP" : y.label;
      return `<div class="yield-tile" title="${esc(y.label)}${y.key === "gold" ? "（GDP）" : ""}：${esc(y.description || "")}">
        <div class="ico" style="color:${esc(y.color)}">${glyph(y, 20)}</div>
        <div class="val" style="color:${esc(y.color)};white-space:nowrap">${yieldValue(y, v)}</div>
        <div class="lbl">${esc(label)}</div>
        ${r ? `<div class="rank" title="${rankOf} 个省级行政区中的排名（1 为最高）">#${r} / ${rankOf}</div>` : ""}</div>`;
    })
    .join("");
}

// One "value ▲ US value" row. higherIsGood: true / false / null (neutral).
export function statRow(ic, fallback, label, v, nv, fmt, higherIsGood) {
  let cmp = "";
  if (v != null && nv != null && nv !== 0) {
    const ratio = v / nv;
    const cls = Math.abs(ratio - 1) < 0.03 || higherIsGood == null ? "" : (higherIsGood ? ratio >= 1 : ratio <= 1) ? "good" : "bad";
    // Within 3% of the U.S. value reads as level: no arrow, no colour (the colour uses the same band).
    const arrow = Math.abs(ratio - 1) < 0.03 ? "≈" : ratio > 1 ? "▲" : "▼";
    cmp = `<span class="cmp ${cls}">${arrow} 全国 ${fmt(nv)}</span>`;
  }
  return `<div class="stat-row"><span class="sl">${icon(ic, fallback, { size: 14 })}${esc(label)}</span><span><b>${fmt(v)}</b>${cmp}</span></div>`;
}

export function amenities(o, n) {
  const incLbl = `人均可支配收入${o.income_year ? `（${o.income_year}）` : ""}`;
  const homeLbl = `住宅均价${o.home_year ? `（${o.home_year}）` : ""}`;
  const fmtHome = (v) => (v == null ? "–" : `${dollars(v)} 元/平方米`);
  const rows = [];
  if (o.unemployment != null || n.unemployment != null) {
    rows.push(statRow("unemployment", "😐", "失业率", o.unemployment, n.unemployment, (x) => pct(x), false));
  }
  rows.push(statRow("l-income", "💵", incLbl, o.median_income, n.median_income, dollars, true));
  rows.push(statRow("l-home", "🏠", homeLbl, o.home_value, n.home_value, fmtHome, null));
  if (o.median_rent != null || n.median_rent != null) {
    rows.push(statRow("l-homeownership", "🔑", "月租金中位数", o.median_rent, n.median_rent, dollars, false));
  }
  if (o.rent_burden != null || n.rent_burden != null) {
    rows.push(statRow(null, "⚖️", "租金收入比", o.rent_burden, n.rent_burden, (x) => pct(x), false));
  }
  const hiddenAny = o.unemployment == null && n.unemployment == null && o.median_rent == null && n.median_rent == null && o.rent_burden == null && n.rent_burden == null;
  return rows.join("") + (hiddenAny ? `<p class="muted" style="font-size:11px;margin:4px 0 0">月租金、租金收入比及城镇调查失业率当前缺测，相关空项已隐藏。</p>` : "");
}

// Workforce by industry with location quotients vs. the nation ("specialisation"). limit = max rows (0 = all).
export function industries(o, nation, limit = 0) {
  const n = nation.nation;
  const total = o.employed || 1;
  const nTotal = n.employed || 1;
  let rows = Object.entries(o.jobs || {})
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1]);
  if (limit) rows = rows.slice(0, limit);
  if (!rows.length) return `<p class="muted">暂无行业数据。</p>`;
  const maxShare = rows[0][1] / total;
  return rows
    .map(([k, v]) => {
      const share = v / total;
      const nShare = (n.jobs?.[k] || 0) / nTotal;
      const lq = nShare > 0 ? share / nShare : 1;
      const tip = `就业占比相当于全国的 ${lq.toFixed(1)} 倍`;
      const badge = lq >= 1.3 ? `<span class="lq hi" title="${tip}">×${lq.toFixed(1)}</span>`
        : lq <= 0.6 ? `<span class="lq lo" title="${tip}">×${lq.toFixed(1)}</span>` : "";
      return `<div class="ind"><span aria-hidden="true">${icon(`i-${k}`, DISTRICT_ICON[k] || "•")}</span>
        <span>${esc(nation.industries?.[k] || k)}${badge}</span><span class="n">${v >= 1e4 ? compact(v) : int(v)} · ${pct(share, 0)}</span>
        <div class="bar"><i style="width:${(share / maxShare) * 100}%;background:${lq >= 1.3 ? "#9fd76a" : "#c9a45c"}"></i></div></div>`;
    })
    .join("");
}

export const gdpRow = (o) => {
  if (o.gdp == null) return "";
  const pc = o.gdp_per_capita_official != null ? o.gdp_per_capita_official : (o.population ? o.gdp / o.population : null);
  const tag = o.gdp_per_capita_official != null
    ? "公报人均"
    : o.gdp_year && o.population_year && o.gdp_year !== o.population_year
      ? `人均（${o.gdp_year}/${o.population_year}估算）`
      : "人均（估算）";
  const rowTip = o.gdp_note ? ` title="${esc(o.gdp_note)}"` : "";
  return `<div class="stat-row"${rowTip}><span class="sl">${icon("y-gold", "💰", { size: 14 })}GDP${o.gdp_year ? `（${o.gdp_year}）` : ""}</span><span><b>${money(o.gdp)}</b>${
    pc != null ? `<span class="cmp" title="${esc(o.gdp_per_capita_note || tag)}">${money(pc)} ${esc(tag)}</span>` : ""}</span></div>`;
};

// " · ▲ 3.4% since 2021" from growth / growth_years (cities and states), compared with the nation in the tooltip.
// Empty when growth is missing (null means "not measured", never zero).
export function growthSpan(o, n = null) {
  if (!Number.isFinite(o?.growth)) return "";
  const yrs = Array.isArray(o.growth_years) && o.growth_years.length === 2 ? o.growth_years : null;
  const nYrs = Array.isArray(n?.growth_years) && n.growth_years.length === 2 ? n.growth_years : null;
  const p = (g) => `${g >= 0 ? "+" : "−"}${Math.abs(g * 100).toFixed(1)}%`;
  const period = yrs ? `${yrs[0]}–${yrs[1]}` : "最近一次统计区间";
  const nPeriod = nYrs ? `${nYrs[0]}–${nYrs[1]} ` : "";
  const us = Number.isFinite(n?.growth) ? `（全国 ${nPeriod}${p(n.growth)}）` : "";
  const tip = `${period} 年人口复合年均增长： ${p(o.growth)}${us}`;
  const cls = o.growth >= 0 ? "good" : "bad";
  return ` · <span class="growth ${cls}" title="${esc(tip)}">${o.growth >= 0 ? "▲" : "▼"} ${Math.abs(o.growth * 100).toFixed(1)}%${
    yrs ? ` <span class="since">${yrs[0]}–${yrs[1]}</span>` : ""}</span>`;
}

export const popLine = (o, extra = "") => {
  const def = o.pop_meta?.definition ? ` <span class="muted">${esc(o.pop_meta.definition)}${o.population_year ? `（${o.population_year}）` : ""}</span>` : "";
  const tip = o.pop_meta?.components
    ? ` title="常住居民 ${int(o.pop_meta.components.usual_residents)} + 流动居民 ${int(o.pop_meta.components.mobile_residents)}"`
    : o.pop_meta?.scope_note ? ` title="${esc(o.pop_meta.scope_note)}"` : "";
  return `<div class="cp-pop"${tip}>${icon("pop", "👥", { size: 16 })} <b>${int(o.population)}</b> 人${def} · ${int(o.employed)} 人就业${extra}</div>`;
};

/**
 * Fill and show the panel.
 * spec: {kind: "city"|"state", stripe, title, sub, headExtra, sections: [{title, html}], foot, onClose, onPedia, wire(panel)}
 */
export function showPanel(spec) {
  const panel = panelEl();
  panel.dataset.kind = spec.kind;
  panel.setAttribute("aria-label", `${spec.kind === "state" ? "省级行政区" : "城市"}: ${spec.title}`);
  panel.innerHTML = `
    <div class="sheet-grip" aria-hidden="true"></div>
    <div class="cp-head">
      <div class="stripe" style="background:${spec.stripe}"></div>
      <button class="icon-btn cp-close" aria-label="关闭面板（Esc）" title="关闭（Esc）">${icon("close", "✕", { size: 13 })}</button>
      <div class="cp-kind">${spec.kind === "state" ? "省级行政区" : "城市"}</div>
      <h2 class="cp-name">${spec.titleHtml ?? esc(spec.title)}</h2>
      ${spec.sub ? `<div class="cp-full">${spec.sub}</div>` : ""}
      ${spec.headExtra || ""}
    </div>
    ${spec.sections.filter(Boolean).map((s) => `<section class="cp-section"><h3>${s.title}</h3>${s.html}</section>`).join("")}
    <div class="cp-foot">${spec.foot || ""} <a href="#" data-pedia>年鉴 ›</a></div>`;
  panel.hidden = false;
  panel.scrollTop = 0;
  panel.classList.remove("dragging-sheet");
  panel.style.transform = "";
  document.body.classList.add("panel-open");
  panel.querySelector(".cp-close").onclick = spec.onClose;
  panel.querySelector("[data-pedia]").onclick = (e) => {
    e.preventDefault();
    spec.onPedia?.();
  };
  spec.wire?.(panel);
}

export function hidePanel() {
  const panel = panelEl();
  panel.hidden = true;
  panel.innerHTML = "";
  delete panel.dataset.kind;
  document.body.classList.remove("panel-open");
}

// Bottom-sheet swipe-down to close (mobile). Installed once.
export function installSheetSwipe(onClose) {
  const panel = panelEl();
  let start = null;
  panel.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" || !matchMedia("(max-width: 700px)").matches) return;
    // Only from the grip/head, or anywhere while the sheet is scrolled to the top.
    const fromHead = e.target.closest(".sheet-grip, .cp-head");
    if (!fromHead && panel.scrollTop > 0) return;
    if (e.target.closest("button, a, input")) return;
    start = { y: e.clientY, id: e.pointerId, dy: 0, head: !!fromHead };
  });
  panel.addEventListener("pointermove", (e) => {
    if (!start || e.pointerId !== start.id) return;
    start.dy = Math.max(0, e.clientY - start.y);
    if (start.dy > 6 && (start.head || panel.scrollTop <= 0)) {
      panel.classList.add("dragging-sheet");
      panel.style.transform = `translateY(${start.dy}px)`;
    }
  });
  const end = (e) => {
    if (!start || e.pointerId !== start.id) return;
    const dy = start.dy;
    start = null;
    panel.classList.remove("dragging-sheet");
    panel.style.transform = "";
    if (dy > 80) onClose();
  };
  panel.addEventListener("pointerup", end);
  panel.addEventListener("pointercancel", end);
}
