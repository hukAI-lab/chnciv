// Small inline-SVG charts for the city screen (no libraries). All return HTML strings.
import { esc } from "../../format.js";

let uid = 0;

/**
 * 常住人口 sparkline: area + line + a dot per year, first/last values labelled.
 * series = [{year, value}], fmt(value) → text. Width scales with the container (viewBox).
 * breaks = [year, ...] splits the line/area before each scope-change year so incomparable eras never bridge.
 */
export function sparkline(series, { fmt, color = "#ecd08e", height = 92, title = "", breaks = [] } = {}) {
  if (series.length < 2) return `<p class="muted cv-note">暂无该城市的逐年人口数据。</p>`;
  const W = 400, H = height, padL = 6, padR = 6, padT = 22, padB = 20;
  const vals = series.map((p) => p.value);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const span = hi - lo || hi * 0.01 || 1;
  lo -= span * 0.12;
  hi += span * 0.12;
  const y0 = series[0].year, y1 = series.at(-1).year;
  const X = (k) => padL + ((y1 > y0 ? (series[k].year - y0) / (y1 - y0) : k / (series.length - 1)) * (W - padL - padR));
  const Y = (v) => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
  const pts = series.map((p, k) => [X(k), Y(p.value)]);
  const breakSet = new Set((breaks || []).map(Number));
  const segs = [];
  let cur = [];
  for (let k = 0; k < series.length; k++) {
    if (k > 0 && breakSet.has(series[k].year) && cur.length) {
      segs.push(cur);
      cur = [];
    }
    cur.push({ k, x: pts[k][0], y: pts[k][1], p: series[k] });
  }
  if (cur.length) segs.push(cur);
  const id = `cvg${++uid}`;
  const first = series[0], last = series.at(-1);
  const lastSeg = segs.at(-1);
  const up = lastSeg.length >= 2 ? lastSeg.at(-1).p.value >= lastSeg[0].p.value : last.value >= first.value;
  const lineCol = up ? color : "#f08a6a";
  const areas = segs
    .filter((s) => s.length >= 2)
    .map((s) => {
      const l = s.map((pt, j) => `${j ? "L" : "M"}${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`).join("");
      return `<path d="${l}L${s.at(-1).x.toFixed(1)} ${H - padB}L${s[0].x.toFixed(1)} ${H - padB}Z" fill="url(#${id})"/>`;
    }).join("");
  const lines = segs
    .filter((s) => s.length >= 2)
    .map((s) => {
      const l = s.map((pt, j) => `${j ? "L" : "M"}${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`).join("");
      return `<path d="${l}" fill="none" stroke="${lineCol}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>`;
    }).join("");
  const dividers = segs.slice(1).map((s, idx) => {
    const prev = segs[idx].at(-1);
    const bx = ((prev.x + s[0].x) / 2).toFixed(1);
    return `<line x1="${bx}" x2="${bx}" y1="${padT}" y2="${H - padB}" stroke="rgba(240,138,106,.55)" stroke-width="1" stroke-dasharray="3 3"><title>口径断点（${s[0].p.year} 年起统计范围变更，不连线）</title></line>`;
  }).join("");
  const dots = pts.map(([x, y], k) =>
    `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${k === pts.length - 1 ? 4 : 2.6}" fill="${k === pts.length - 1 ? lineCol : "#16212d"}" stroke="${lineCol}" stroke-width="1.6"><title>${series[k].year}: ${esc(fmt(series[k].value))}</title></circle>`).join("");
  // Keep exact proportional X positions; thin intermediate year ticks so labels never collide even at 390px width.
  const shown = new Set([0, series.length - 1]);
  const lastX = X(series.length - 1);
  let prevX = X(0);
  const MIN_GAP = 40;
  const LAST_GAP = 54;
  for (let k = 1; k < series.length - 1; k++) {
    const x = X(k);
    if (x - prevX >= MIN_GAP && lastX - x >= LAST_GAP) {
      shown.add(k);
      prevX = x;
    }
  }
  const years = series.map((p, k) => (shown.has(k)
    ? `<text x="${X(k).toFixed(1)}" y="${H - 5}" text-anchor="${k === 0 ? "start" : k === series.length - 1 ? "end" : "middle"}" class="cv-ax">${p.year}</text>`
    : "")).join("");
  const grid = [0.25, 0.5, 0.75].map((f) => {
    const y = (padT + f * (H - padT - padB)).toFixed(1);
    return `<line x1="${padL}" x2="${W - padR}" y1="${y}" y2="${y}" class="cv-grid"/>`;
  }).join("");
  return `<svg class="cv-spark" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(title)}">
    <defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1">
      <stop offset="0" stop-color="${lineCol}" stop-opacity=".42"/><stop offset="1" stop-color="${lineCol}" stop-opacity="0"/>
    </linearGradient></defs>
    ${grid}
    ${areas}
    ${lines}
    ${dividers}
    ${dots}
    <text x="${pts[0][0].toFixed(1)}" y="${(pts[0][1] - 9).toFixed(1)}" class="cv-lab" text-anchor="start">${esc(fmt(first.value))}</text>
    <text x="${pts.at(-1)[0].toFixed(1)}" y="${(pts.at(-1)[1] - 10).toFixed(1)}" class="cv-lab cv-lab-hi" text-anchor="end">${esc(fmt(last.value))}</text>
    ${years}
  </svg>`;
}

/**
 * A comparison meter: the city's value as a bar on a 0..max scale, with a tick at the U.S. value.
 * better: "high" | "low" | null decides the bar colour against the U.S. value.
 */
export function meter(v, us, max, better = null) {
  if (v == null || !(max > 0)) return `<div class="cv-meter"><i style="width:0"></i></div>`;
  const f = Math.max(0, Math.min(1, v / max));
  const u = us != null ? Math.max(0, Math.min(1, us / max)) : null;
  let cls = "";
  if (better && us != null && Math.abs(v / us - 1) >= 0.03) cls = (better === "high" ? v > us : v < us) ? "good" : "bad";
  return `<div class="cv-meter ${cls}"><i style="width:${(f * 100).toFixed(1)}%"></i>${
    u != null ? `<b class="us" style="left:${(u * 100).toFixed(1)}%" title="全国"></b>` : ""}</div>`;
}

/** A thin horizontal bar (0..1) in a colour; optional tick (0..1) for a reference such as the U.S. share. */
export function bar(frac, color, tick = null) {
  const f = Math.max(0, Math.min(1, frac || 0));
  return `<div class="cv-bar"><i style="width:${(f * 100).toFixed(1)}%;background:${color}"></i>${
    tick != null ? `<b style="left:${(Math.max(0, Math.min(1, tick)) * 100).toFixed(1)}%" title="全国占比"></b>` : ""}</div>`;
}
