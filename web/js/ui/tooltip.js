import { esc, int, popShort, compact } from "../format.js";
import { formatLensValue } from "./lenses.js";
import { glyph } from "./icon.js";
import { FOREIGN } from "../world.js";

const el = () => document.getElementById("tooltip");

const nameOf = (table, id) => table.find((t) => t.id === id)?.name;

function formatAdminLines(raw, o, i, city) {
  const stName = raw.states[o].name;
  const primary = raw.county[i] >= 0 ? raw.counties[raw.county[i]] : null;
  const rawIdxs = raw.cell_counties?.[i] || raw.cell_counties?.[String(i)];
  const items = (Array.isArray(rawIdxs) && rawIdxs.length ? rawIdxs : primary ? [raw.county[i]] : [])
    .map((k) => raw.counties[k])
    .filter(Boolean);
  if (!items.length) return [esc(stName)];

  const DIRECT_ADMIN = new Set(["北京市", "天津市", "上海市", "重庆市", "香港特别行政区", "澳门特别行政区", "台湾省"]);
  const prefCity = (city && items.some((c) => c.city === city.name) ? city.name : primary?.city || items[0]?.city) || "";
  const prefix = [stName];
  if (prefCity && prefCity !== stName && !DIRECT_ADMIN.has(prefCity)) prefix.push(prefCity);

  const mainItems = prefCity ? items.filter((c) => c.city === prefCity) : items;
  const otherItems = prefCity ? items.filter((c) => c.city && c.city !== prefCity) : [];
  const last = prefix[prefix.length - 1];
  const cleanNames = (arr) =>
    [...new Set(arr.map((c) => c.name).filter((n) => n && n !== last && !n.startsWith(stName + "省")))];

  const mainNames = cleanNames(mainItems);
  const out = [];
  if (mainNames.length <= 1) {
    const line = mainNames.length === 1 ? [...prefix, mainNames[0]] : prefix;
    out.push(line.map(esc).join(" · "));
  } else if (mainNames.length <= 3) {
    out.push(`${prefix.map(esc).join(" · ")} · ${mainNames.map(esc).join("、")}`);
  } else {
    out.push(prefix.map(esc).join(" · "));
    const shown = mainNames.length <= 7 ? mainNames : mainNames.slice(0, 6);
    const tail = mainNames.length > 7 ? ` 等 ${mainNames.length} 区县` : "";
    out.push(`<span class="muted">涵盖：</span>${shown.map(esc).join("、")}${tail}`);
  }
  if (otherItems.length) {
    const otherLabels = [];
    for (const c of otherItems) {
      const label = c.city && c.city !== c.name && !c.city.startsWith(stName) ? `${c.city.replace(/市$/, "")}${c.name}` : c.name;
      if (label && !otherLabels.includes(label)) otherLabels.push(label);
    }
    if (otherLabels.length) {
      const shown = otherLabels.slice(0, 3).map(esc).join("、");
      const tail = otherLabels.length > 3 ? ` 等 ${otherLabels.length} 处` : "";
      out.push(`<span class="muted">格内另含：${shown}${tail}</span>`);
    }
  }
  return out;
}

function lensObsSuffix(lens, raw, o, i, counties) {
  if (!lens) return "";
  const col = lens.ref_col;
  if (!col) return "";
  const k = raw.county[i];
  const stName = o >= 0 ? raw.states[o]?.name : "";
  const prov = counties?.provenance;
  const lv = k >= 0 ? prov?.levels?.[col]?.[k] : null;
  if (lv && lv !== ".") {
    const meta = prov?.meta?.[col]?.[lv];
    const yr = meta?.report_year ? `${meta.year}年观测、${meta.report_year}年报告` : meta?.year ? `${meta.year}` : "";
    if (col === "disasters") {
      return lv === "p" ? ` <span class="muted">（省级汇总，不与单县排位）</span>` : "";
    }
    if (col === "commute") {
      const city = raw.counties[k]?.city || "所属城市";
      return ` <span class="muted">（${esc(city)}平均 · ${esc(yr || "2023年观测、2024年报告")}）</span>`;
    }
    if (lv === "c") {
      return ` <span class="muted">（区县实测${yr ? ` · ${esc(yr)}` : ""}）</span>`;
    }
    if (lv === "m") {
      const city = raw.counties[k]?.city || "所属城市";
      return ` <span class="muted">（本区暂无实测 · ${esc(city)}参考${yr ? ` · ${esc(yr)}` : ""}）</span>`;
    }
    if (lv === "p") {
      return ` <span class="muted">（本区暂无实测 · ${esc(stName || "所属省级")}参考${yr ? ` · ${esc(yr)}` : ""}）</span>`;
    }
    if (lv === "x") {
      return ` <span class="muted">（省/市合成参考${yr ? ` · ${esc(yr)}` : ""}）</span>`;
    }
  }
  if (lens.id === "commute") return ` <span class="muted">（所属城市平均 · 2023年观测、2024年报告）</span>`;
  if (lens.ref_layer) return ` <span class="muted">（参考底图 · 含市/省参考值）</span>`;
  return "";
}

export function showCellTooltip(mx, my, w, i, lens, showResources = true, counties = null) {
  const raw = w.raw;
  const lines = [];
  const city = w.cityByCell.get(i);
  if (city) lines.push(`<b>${esc(city.name)}</b> <span class="muted">· ${popShort(city.population)} 人</span>`);

  const wt = w.water[i];
  if (wt) {
    const lake = wt === 3 ? (raw.lake_names?.[i] || raw.lake_names?.[String(i)] || "") : "";
    const label = lake ? `${nameOf(w.tables.water, wt) || "湖泊"} · ${lake}` : (nameOf(w.tables.water, wt) || "水域");
    lines.push(`<b>${esc(label)}</b>`);
  } else {
    const cover = w.cover[i] > 0 ? nameOf(w.tables.cover, w.cover[i]) : null;
    const relief = w.relief[i] != null ? nameOf(w.tables.relief, w.relief[i]) : null;
    const terrain = [cover, relief].filter(Boolean).join(" · ") || (relief ?? "陆地");
    const alt = raw.elev[i] != null ? ` <span class="muted">· ${int(raw.elev[i])} m</span>` : "";
    lines.push(`<b>${esc(terrain)}</b>${alt}`);
  }
  const o = raw.owner[i];
  if (o >= 0) {
    lines.push(...formatAdminLines(raw, o, i, city));
    if (lens) {
      const val = lens.values[i];
      const suffix = val != null ? lensObsSuffix(lens, raw, o, i, counties) : "";
      lines.push(`${glyph(lens, 13)} ${esc(lens.name)}: <b>${formatLensValue(lens, val)}</b>${suffix}`);
    }
  } else if (o === FOREIGN) {
    lines.push(`<span class="muted">境外地区</span>`);
  }
  const res = showResources && w.resources?.byCell.get(i);
  if (res) {
    for (const it of res.slice(0, 4)) {
      const t = w.resources.typeById.get(it.type);
      const num = it.value == null ? "" : Math.abs(it.value) < 1e6 ? int(it.value) : compact(it.value);
      const val = num ? ` · ${num}${t.unit ? " " + esc(t.unit) : ""}` : "";
      const kind = it.name && it.name !== t.name ? ` <span class="muted">· ${esc(t.name)}${val}</span>` : `<span class="muted">${val}</span>`;
      lines.push(`<span style="color:${esc(t.color || "#efe4c6")}">${glyph(t, 13)}</span> ${esc(it.name || t.name)}${kind}`);
    }
    if (res.length > 4) lines.push(`<span class="muted">+${res.length - 4} 项</span>`);
  }
  if (city) lines.push(`<span class="muted">点击查看城市</span>`);
  else if (o >= 0) lines.push(`<span class="muted">点击查看 ${esc(raw.states[o].name)}</span>`);
  show(mx, my, lines.join("<br>"));
}

/**
 * A tooltip with ready-made content: a string is HTML (escape any data yourself with format.js esc), {text} is
 * plain text. Used for registered static layers' tooltip(item).
 */
export function showHtmlTooltip(mx, my, content) {
  if (content == null || content === "") return hideTooltip();
  const html = typeof content === "string" ? content : esc(content.text ?? "");
  show(mx, my, html);
}

export function showCityTooltip(mx, my, city) {
  show(mx, my, `<b>${esc(city.full)}</b><br><span class="muted">点击查看城市</span>`);
}

function show(mx, my, html) {
  const t = el();
  t.innerHTML = html;
  t.hidden = false;
  const r = t.getBoundingClientRect();
  t.style.left = Math.max(4, Math.min(window.innerWidth - r.width - 8, mx + 16)) + "px";
  t.style.top = Math.max(4, Math.min(window.innerHeight - r.height - 8, my + 16)) + "px";
}

export function hideTooltip() {
  el().hidden = true;
}
