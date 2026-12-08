import { esc, el as mk, fin } from "../core/util.js";
import { int, money, compact } from "../core/fmt.js";
import { barList, stackedBars } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, segmented, mapPicker, sourcesHtml } from "../core/view.js";
import { frameBox, focusPoint } from "../core/frame.js";

const WONDER_GROUPS = {
  national_park: ["自然遗产与国家公园", "#6aa84f"],
  park_unit: ["人文山水名胜", "#519e88"],
  research_university: ["研究型高校", "#4a86d6"],
  landmark: ["文明与工程地标", "#e0b54c"],
};
const HAZARD_COLOR = { hurricane: "#4f9ad6", flood: "#2fa4b8", fire: "#e8774a", severe_storm: "#9a7bc9", winter: "#c9dcef", other: "#9a9aa8" };

function wonderMetric(w) {
  const { value, unit } = w.metrics || {};
  if (!fin(value)) return "–";
  if (unit === "CNY") return money(value);
  if (unit === "visits/yr") return `${compact(value)}人次/年`;
  if (unit === "km²") return `${int(value)}平方公里`;
  if (unit === "year") return value < 0 ? `公元前 ${-value} 年` : `公元 ${value} 年`;
  return unit ? `${int(value)} ${unit}` : int(value);
}

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  const [won, dis] = await Promise.all([app.loadData("wonders"), app.loadData("disasters")]);
  if (!el.isConnected) return {};
  const { states, counties } = data.levels;
  const dialect = app.lensById.get("faith_tradition");
  const hazards = dis?.fema;
  const wonders = won?.wonders || [];
  const byKind = new Map(Object.keys(WONDER_GROUPS).map((key) => [key, wonders.filter((w) => w.rule === key)]));
  const dialectByName = new Map((dialect?.categories || []).map((c) => [c.name, []]));
  for (const county of counties?.rows || []) dialectByName.get(county.v.faith_tradition)?.push(county);

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "中国奇观", value: int(wonders.length), sub: "国家公园、山水名胜、高校与地标" },
    { label: "方言与地域文化圈", value: int(dialect?.categories.length), sub: "分县优势方言与语言文化区" },
    { label: "自然灾害记录", value: int(hazards?.national.total), sub: hazards?.window.map((d) => d.slice(0, 4)).join("–") },
  ]));

  mapPicker(ctx, el, {
    value: "terrain",
    options: [{ value: "terrain", label: "地形", lens: () => null },
      ...["faith_tradition", "faith", "amenities", "disasters"].map((id) => app.lensById.get(id)).filter(Boolean)
        .map((lens) => ({ value: lens.id, label: lens.name, lens: () => lens }))],
  });

  const wBody = section(el, { title: "中国奇观", note: "按清单分为四类。点击奇观在地图上定位。" });
  const host = mk("div");
  let wonderBars = [];
  const go = (w) => {
    const area = w.cells?.length > 2 && app.highlightBounds({ cells: new Set(w.cells) });
    if (area) return frameBox(app, area, { pad: 60, maxScale: 3 });
    focusPoint(app, w.x, w.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, app.cam.fitScale * 3.2)));
  };
  const bubbles = ctx.bubbles("wonders", {
    rMax: 9, minR: 9, alpha: 0.28,
    tip: (b) => `<b>${esc(b.w.name)}</b><br>${esc(wonderMetric(b.w))}`,
    onHover: (b) => wonderBars.forEach((bar) => bar.setHot(b?.key ?? null)),
    onClick: (b) => go(b.w),
  });
  function drawWonders(kind) {
    host.replaceChildren();
    wonderBars = [];
    for (const rule of won?.rules || []) {
      const list = byKind.get(rule.id) || [];
      if (!list.length || (kind !== "all" && rule.id !== kind)) continue;
      const [name, color] = WONDER_GROUPS[rule.id];
      const body = section(host, { title: name, note: esc(rule.text) });
      wonderBars.push(barList(body, {
        compact: true, ariaLabel: name,
        rows: list.map((w) => ({ key: w.id, label: w.short || w.name, full: w.name, sub: w.state, text: wonderMetric(w), w })),
        onHover: (r) => {
          const w = r?.w;
          link.hover(w ? { cells: new Set(w.cells?.length ? w.cells : [w.cell]), label: w.name, color } : null);
          bubbles.setHot(w?.id ?? null);
        },
        onClick: (r) => go(r.w),
      }));
    }
    bubbles.set(wonders.filter((w) => (kind === "all" || w.rule === kind) && fin(w.x) && fin(w.y))
      .map((w) => ({ key: w.id, x: w.x, y: w.y, value: 1, color: WONDER_GROUPS[w.rule]?.[1], w })), { vMax: 1 });
  }
  segmented(wBody, {
    label: "奇观类别", value: "all",
    options: [{ value: "all", label: "全部" }, ...[...byKind].map(([value, rows]) => ({
      value, label: `${WONDER_GROUPS[value][0]} ${rows.length}`,
    }))],
    onChange: drawWonders,
  });
  wBody.appendChild(host);
  drawWonders("all");

  if (dialect && counties) {
    const dBody = section(el, { title: "方言与地域文化圈", kicker: "《中国语言地图集》", note: esc(dialect.description) });
    let selected = null;
    const highlight = (r) => r ? { ...counties.highlight(r.counties), label: r.label, color: r.color } : null;
    const bars = barList(dBody, {
      compact: true, ariaLabel: "方言文化圈覆盖县级记录数",
      rows: dialect.categories.map((c) => ({
        key: c.id, label: c.name, color: c.color, counties: dialectByName.get(c.name),
        value: dialectByName.get(c.name).length, text: `${int(dialectByName.get(c.name).length)} 县`,
      })),
      onHover: (r) => link.hover(highlight(r)),
      onClick: (r) => {
        selected = selected === r ? null : r;
        bars.setSelected(selected?.key ?? null);
        link.base(highlight(selected));
      },
    });
    dBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(dialect.note)}</p>`);
  }

  if (hazards) {
    const hBody = section(el, { title: "中国自然灾害", note: esc(hazards.rule) });
    const types = hazards.types.map((t) => ({ key: t.id, label: t.name, color: HAZARD_COLOR[t.id] }));
    barList(hBody, {
      compact: true, ariaLabel: "全国各类灾害事件数",
      rows: types.map((t) => ({ ...t, value: hazards.national.by_type[t.key], text: int(hazards.national.by_type[t.key]) })),
    });
    const stateRows = states.rows.map((r) => ({ ...r, total: hazards.states[r.key]?.total }));
    const table = createTable(hBody, {
      caption: "各省级行政区受影响事件数", rank: true, rows: stateRows, maxHeight: 270,
      sort: { key: "total", dir: "desc" },
      columns: [
        { key: "name", label: "省级行政区", align: "l", width: "minmax(0,1.5fr)", value: (r) => r.name },
        { key: "total", label: "事件数", value: (r) => r.total, text: (r) => int(r.total) },
        { key: "earthquakes", label: "强震", value: (r) => hazards.states[r.key]?.by_type.other, text: (r) => int(hazards.states[r.key]?.by_type.other) },
        { key: "cyclones", label: "热带气旋", value: (r) => hazards.states[r.key]?.by_type.hurricane, text: (r) => int(hazards.states[r.key]?.by_type.hurricane) },
      ],
      onHover: (r) => link.hover(r ? states.highlight([r]) : null),
      onClick: (r) => states.focus(r),
    });
    ctx.cleanup(() => table.destroy());
    hBody.insertAdjacentHTML("beforeend", '<p class="adv-note">上表为省级去重口径（台湾省 155 次在此与各省并列比较，不与单个县级行政区直接排位）；跨省事件分别计入受影响的省级行政区，全国事件按唯一记录计数。</p>');
    const annual = new Map();
    for (const event of hazards.events) {
      const year = event.date.slice(0, 4);
      if (!annual.has(year)) annual.set(year, {});
      const row = annual.get(year);
      row[event.type] = (row[event.type] || 0) + 1;
    }
    const yBody = section(hBody, { title: "历年事件数", open: false });
    stackedBars(yBody, {
      keys: types, fmt: int,
      rows: [...annual].sort(([a], [b]) => a.localeCompare(b)).map(([year, parts]) => ({
        key: year, label: `${year} 年`, parts, text: int(Object.values(parts).reduce((sum, n) => sum + n, 0)),
      })),
    });
  }
  el.insertAdjacentHTML("beforeend", sourcesHtml(data, [...(won?.sources || []), "cn_culture", ...(dis?.sources || [])]));
  return {};
}
