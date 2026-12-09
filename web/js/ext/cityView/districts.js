// City View "城市区块": the metro's real industry specialisation (districts.json, BLS QCEW) as strategy-game
// districts, plus the Encampment tier from military.json (installations + armed-forces residents).
//
//   cityDistricts(ddata, mil, id) → [district]   the metro's districts, strongest first, each with what the dock and
//                                                the map plaques need ({id, name, short, color, icon, lq, emp, …})
//   badgeOf(ddata, id) → {label, text, color, icon, district} | null | undefined   the city-type badge
//   districtsHtml(m, ddata, mil) → HTML          the section body
//   badgeHtml(m, ddata) → HTML                   the header badge
import { esc, int, pct } from "../../format.js";
import { compact, money } from "./fmt.js";
import { icon } from "../../ui/icon.js";
import { hasIcon } from "../../icons.js";

// Icons the district catalog names (d-*) are not drawn yet; until they are, a near icon from the set stands in,
// and canvas plaques without any icon get the letter in `mark`.
const FALLBACK = {
  campus: ["y-science", "🎓"], commercial_hub: ["i-finance", "💰"], industrial_zone: ["i-manufacturing", "🏭"],
  harbor: ["i-transportation", "⚓"], theater_square: ["i-arts", "🎭"], entertainment_complex: ["i-accommodation", "🎡"],
  aerodrome: ["i-transportation", "✈️"], government_plaza: ["i-public_admin", "🏛"], encampment: [null, "⛺"],
  aqueduct: ["i-utilities", "💧"],
};
const SHORT = {
  campus: "科教", commercial_hub: "商贸", industrial_zone: "工业", harbor: "港口", theater_square: "文艺",
  entertainment_complex: "休闲", aerodrome: "航空", government_plaza: "行政", encampment: "雄关古迹",
  aqueduct: "水利",
};
const TIER = { garrison: "古迹", fortress: "雄关" };

const catCache = new WeakMap();
function catalog(ddata) {
  let m = catCache.get(ddata);
  if (!m) catCache.set(ddata, (m = new Map((ddata?.catalog || []).map((c) => [c.id, c]))));
  return m;
}

export function iconFor(id, cat) {
  if (cat?.icon && hasIcon(cat.icon)) return cat.icon;
  const f = FALLBACK[id]?.[0];
  return f && hasIcon(f) ? f : null;
}

const instCache = new WeakMap();
function installationsById(mil) {
  let m = instCache.get(mil);
  if (!m) instCache.set(mil, (m = new Map((mil?.installations || []).map((i) => [i.id, i]))));
  return m;
}

/**
 * The metro's districts: districts.json entries (strongest first), with military.json's Encampment merged in (its
 * tier label; added at the end when only military.json has one).
 */
export function cityDistricts(ddata, mil, id) {
  const cat = catalog(ddata);
  const row = ddata?.cities?.[id] || null;
  const mc = mil?.cities?.[id] || null;
  const out = [];
  for (const d of row?.districts || []) {
    const c = cat.get(d.id) || {};
    const spec = d.via === "specialty" && d.sub;
    out.push({
      ...d, name: c.name || d.id, color: c.color || "#5a6a7a", icon: iconFor(d.id, c), emoji: FALLBACK[d.id]?.[1] || "◆",
      cat: c, subName: d.sub ? c.sub?.[d.sub] || ddata.industries?.[d.sub]?.title || d.sub : null,
      // The map plaque: a speciality-qualified district is labelled by that speciality (its own LQ is the reason).
      short: spec ? c.sub?.[d.sub] || SHORT[d.id] : SHORT[d.id] || c.name || d.id,
      mapLq: spec ? d.sub_lq : d.lq,
      military: d.id === "encampment" ? mc : null,
    });
  }
  if (mc && !out.some((d) => d.id === "encampment")) {
    const c = cat.get("encampment") || {};
    out.push({
      id: "encampment", name: c.name || "雄关古迹", color: c.color || "#8a4a3a", icon: iconFor("encampment", c), emoji: "⛺",
      cat: c, lq: null, emp: null, short: TIER[mc.tier] || "雄关古迹", mapLq: null, military: mc, militaryOnly: true,
    });
  }
  for (const d of out) {
    if (d.military) d.tierLabel = TIER[d.military.tier] || d.military.tier;
  }
  return out;
}

/** The city-type badge; undefined while districts.json is loading, null when there is none. */
export function badgeOf(ddata, id) {
  if (!ddata) return ddata; // undefined (loading) or null (missing)
  const row = ddata.cities?.[id];
  if (!row) return null;
  if (!row.badge) return { label: "多元城市", text: "暂无达到授予条件的区块。", color: "#6a7484", icon: null, district: null };
  const c = catalog(ddata).get(row.badge.district) || {};
  return { ...row.badge, color: c.color || "#6a7484", icon: iconFor(row.badge.district, c), emoji: FALLBACK[row.badge.district]?.[1] };
}

export function badgeHtml(m, ddata) {
  const b = badgeOf(ddata, m.city.id);
  if (!b) return "";
  return `<span class="cv-type${b.district ? "" : " plain"}" style="--tc:${esc(b.color)}" title="城市类型： ${esc(b.text || b.label)} （${esc(String(ddata.year || ""))}）">
    <span class="cv-type-ic">${icon(b.icon, b.emoji || "◆", { size: 13 })}</span>${esc(b.label)}</span>`;
}

const ge = (lb) => (lb ? "≥" : "");
const signed = (x) => (x == null ? "–" : `${x >= 0 ? "+" : "−"}${Math.abs(x * 100).toFixed(1)}%`);

function lqTag(lq, lb, tip) {
  if (lq == null) return "";
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip || `区位商： ${lq.toFixed(2)} 倍于全国就业占比。`)}">×${ge(lb)}${lq.toFixed(1)}</span>`;
}

function districtCard(d, row, ddata, mil) {
  const c = d.cat || {};
  const lb = !!d.lower_bound;
  const supTip = lb ? " 数据为下限。" : "";
  const facts = [];
  if (d.emp != null) {
    facts.push(`<div><span>就业</span><b>${ge(lb)}${compact(d.emp)}</b><small>${d.share != null ? `${pct(d.share, 1)} 的本市就业` : ""}</small></div>`);
  }
  if (d.avg_pay != null) {
    facts.push(`<div><span>平均薪酬</span><b>${money(d.avg_pay)}</b><small>${row?.avg_pay != null ? `全市 ${money(row.avg_pay)}` : ""}</small></div>`);
  }
  if (d.strength != null) {
    facts.push(`<div title="超基准人数 = 就业人数 − 就业人数 ÷ 区位商"><span>超基准人数</span><b>${ge(lb)}${compact(Math.max(0, d.strength))}</b><small>人</small></div>`);
  }
  let spec = "";
  if (d.sub && d.subName) {
    // the speciality's own withheld flag (districts.json sub_lower_bound; older files: the top-industries row)
    const slb = d.sub_lower_bound ?? !!(row?.top || []).find((t) => t.naics === d.sub)?.lower_bound;
    spec = `<p class="cv-dc-sub">${d.via === "specialty" ? "授予所依据的行业" : "主要专业行业"}: <b>${esc(d.subName)}</b> ${lqTag(d.sub_lq, slb, slb ? `区位商： 至少为全国占比的 ${d.sub_lq.toFixed(2)} 倍` : undefined)}${
      d.sub_emp != null ? ` <small>${ge(slb)}${compact(d.sub_emp)} 人</small>` : ""}${
      d.via === "specialty" && d.lq != null ? `<br><small>区块整体占比为全国的 ${d.lq.toFixed(2)} 倍。该行业的占比已达到授予门槛。</small>` : ""}</p>`;
  }
  let milHtml = "";
  if (d.military) {
    const mc = d.military;
    const inst = installationsById(mil);
    const names = (mc.installations || []).map((i) => inst.get(i)?.name).filter(Boolean);
    milHtml = `<div class="cv-dc-mil">
      <p><b>${esc(d.tierLabel)}</b> · ${int(mc.installation_count)} 处入图遗迹</p>
      ${names.length ? `<p class="cv-dc-inst">${names.slice(0, 5).map((n) => `<span>${esc(n)}</span>`).join("")}${
        mc.installation_count > Math.min(5, names.length) ? `<small>+${mc.installation_count - Math.min(5, names.length)} 处</small>` : ""}</p>` : ""}
    </div>`;
  }
  const caveat = c.caveat ? `<p class="cv-dc-cav">${esc(c.caveat)}</p>` : "";
  const title = d.militaryOnly ? `${esc(d.name)} · ${esc(d.tierLabel)}` : d.military ? `${esc(d.name)} · ${esc(d.tierLabel)}` : esc(d.name);
  return `<div class="cv-dc" style="--dc:${esc(d.color)}" title="${esc(c.description || "")}${esc(supTip)}">
    <div class="cv-dc-h"><span class="cv-dc-hex">${icon(d.icon, d.emoji, { size: 18 })}</span>
      <div class="cv-dc-t"><b>${title}</b><small>${esc(c.description || "")}</small></div>
      ${d.lq != null ? lqTag(d.lq, lb, `区位商： 本市相关行业就业占比为全国的 ${d.lq.toFixed(2)} 倍。${supTip}`) : ""}</div>
    ${facts.length ? `<div class="cv-dc-f">${facts.join("")}</div>` : ""}
    ${spec}${milHtml}${caveat}
  </div>`;
}

function topTable(row, ddata) {
  const top = row?.top || [];
  if (!top.length) return "";
  const max = Math.max(...top.map((t) => t.lq || 0), 1);
  const hasPay = top.some((t) => t.avg_pay != null);
  const hasOty = top.some((t) => t.oty_pct != null);
  const gridCols = hasPay && hasOty ? "" : ` style="grid-template-columns:minmax(0,1fr) 68px 52px${hasPay ? " 46px" : ""}${hasOty ? " 46px" : ""}"`;
  const fmtEmp = (n) => (n == null ? "–" : Math.abs(n) >= 1e4 ? compact(n) : int(n));
  return `<h4 class="cv-h4">优势行业 <span class="muted">按区位商</span></h4>
  <div class="cv-top" role="table" aria-label="优势行业">
    <div class="cv-top-r cv-top-hd" role="row"${gridCols}><span role="columnheader">行业</span><span role="columnheader">就业</span><span role="columnheader">全国比</span>${hasPay ? `<span role="columnheader">薪酬</span>` : ""}${hasOty ? `<span role="columnheader">同比</span>` : ""}</div>
    ${top.map((t) => {
      const title = ddata.industries?.[t.naics]?.title || `行业代码 ${t.naics}`;
      const lb = !!t.lower_bound;
      const smallTip = t.emp != null && t.emp < 5000 ? "（小样本行业）" : "";
      return `<div class="cv-top-r" role="row"${gridCols} title="${esc(title)}（行业代码 ${esc(t.naics)}）${smallTip}${lb ? "。数值为下限。" : ""}">
        <span role="cell" class="cv-top-n">${esc(title)}<i style="width:${((Math.log(1 + (t.lq || 0)) / Math.log(1 + max)) * 100).toFixed(1)}%"></i></span>
        <span role="cell">${ge(lb)}${fmtEmp(t.emp)}</span>
        <span role="cell"><b>${t.lq != null ? `${ge(lb)}×${t.lq.toFixed(1)}` : "–"}</b></span>
        ${hasPay ? `<span role="cell">${money(t.avg_pay)}</span>` : ""}
        ${hasOty ? `<span role="cell" class="${t.oty_pct == null ? "" : t.oty_pct >= 0 ? "good" : "bad"}">${signed(t.oty_pct)}</span>` : ""}</div>`;
    }).join("")}
  </div>`;
}

/** The Districts section body. ddata: districts.json (undefined while loading, null when missing). */
export function districtsHtml(m, ddata, mil) {
  if (ddata === undefined) return `<p class="muted cv-note">正在加载城市区块…</p>`;
  if (!ddata) return `<p class="muted cv-note">暂无城市区块数据。</p>`;
  const id = m.city.id;
  const row = ddata.cities?.[id] || null;
  const list = cityDistricts(ddata, mil, id);
  const b = badgeOf(ddata, id);
  const badgeText = (b?.text || "").replace(/[。.]+$/, "");
  const lead = row
    ? `<p class="cv-lead">${b?.district ? `<b class="cv-type-l" style="--tc:${esc(b.color)}">${esc(b.label)}</b> · ${esc(badgeText)}。` : ""}${row.emp == null ? "" : `统计就业 ${int(row.emp)} 人。`}</p>`
    : `<p class="cv-lead">${esc(m.city.name)}暂无区块统计。</p>`;
  const cards = list.length
    ? `<div class="cv-dcs">${list.map((d) => districtCard(d, row, ddata, mil)).join("")}</div>`
    : row ? `<p class="muted cv-note">暂无达到授予条件的专业区块。</p>` : "";
  const milRule = mil?.rule && list.some((d) => d.military) ? `<p><b>遗迹等级</b>： ${esc(mil.rule)}</p>` : "";
  return `${lead}
    ${cards}
    ${topTable(row, ddata)}
    <div class="cv-schematic">
      <p><b>◆ 地图区块</b>以城市附近的铭牌表示，位置为示意。</p>
    </div>
    <details class="cv-more cv-rule"><summary>区块授予口径</summary>
      <p>${esc(ddata.rule?.text || "")}</p>${milRule}
    </details>
    <p class="cv-note">${esc(ddata.vintage || "公开就业与区块资料")}。×N 为区位商，≥ 表示下限。</p>`;
}
