// Explorer: the generic slice-and-dice. Pick a level, any columns, filter, sort, plot any X / Y / size / colour,
// brush points onto the map, and show a column as a map lens where one exists.
import { esc, fin, colorScale, robustDomain, extent, RAMPS } from "../core/util.js";
import { fmtValue, fmtShort, fmtCell, parseNum, count3, int } from "../core/fmt.js";
import { rampLegend, swatchLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, segmented, selectBox, sourcesHtml, frameBtn } from "../core/view.js";
import { rowsHighlight, extendData, obsTooltip, obsCellHtml } from "../core/data.js";

const DEFAULT_COLS = {
  states: ["population", "growth", "gdp_pc", "median_income", "poverty"],
  metros: ["states", "population", "growth", "gdp_pc", "median_income"],
  counties: ["metro", "state", "population", "density", "bachelors", "income"],
};
const DEFAULT_XY = {
  states: { x: "median_income", y: "growth", s: "population", c: "poverty" },
  metros: { x: "gdp_pc", y: "growth", s: "population", c: "median_income" },
  counties: { x: "bachelors", y: "density", s: "population", c: "median_age" },
};
// Table headers: short enough for a ~60 px column (they wrap to two lines; &shy; marks where a long word may break).
const SHORT = {
  population: "人口", population_year: "人口年", gdp_pc: "人均 GDP", gdp_pc_basis: "人均口径", median_income: "可支配收入", median_rent: "月租金", unemployment: "失业率",
  affordability: "房价收入比", rent_burden: "租金收入比", homeownership: "住房自有率", land_km2: "陆地面积",
  energy_mw: "入图装机", foreign_born: "外来人口", median_age: "中位年龄", uninsured: "每千人床位", broadband: "固定宽带",
  faith_tradition: "文化圈", amenities: "宜居", disasters: "灾害频次", veterans_pct: "少数民族占比",
  installations: "入图遗迹", historic_cities: "历史名城", protected_sites: "国保单位", encampment: "古迹等级",
  city_type: "城市类型", n_districts: "区块数", qcew_jobs: "就业人数", qcew_pay: "平均年薪",
  top_industry: "优势行业", top_lq: "区位商", cz_median_age: "中位年龄", cz_degree: "本科及以上",
  cz_specialist: "代表性人群", cz_drove_alone: "独自驾车", cz_transit: "公共交通", cz_home: "居家办公",
};
const OPS = { num: [">", "≥", "<", "≤", "="], text: ["=", "contains", "≠"] };

// Remember the explorer's setup per viewer (a convenience; the page works without it).
const STORE = "advisors.explorer.v1";
const load = () => { try { return JSON.parse(localStorage.getItem(STORE) || "null"); } catch { return null; } };
const save = (s) => { try { localStorage.setItem(STORE, JSON.stringify(s)); } catch { /* private mode */ } };

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  // Columns from the optional files (garrisons and defense $, industry districts, citizen mixes, provincial disasters):
  await extendData(data, ["military", "districts", "citizens", "disasters"]);
  const avail = ["states", "metros", "counties"].filter((k) => data.levels[k]);
  const saved = load() || {};
  const st = {
    level: avail.includes(ctx.params.level) ? ctx.params.level : avail.includes(saved.level) ? saved.level : "metros",
    cols: { ...DEFAULT_COLS, ...(saved.cols || {}) },
    xy: { ...DEFAULT_XY, ...(saved.xy || {}) },
    filters: [],
    onlySel: false,
    sel: null,
  };
  const persist = () => save({ level: st.level, cols: st.cols, xy: st.xy });
  const L = () => data.levels[st.level];

  // --- controls -------------------------------------------------------------------------------------------------
  const top = section(el, { title: "探索地图数据", note: "选择地区层级和指标，可筛选、排序或绘制散点图。悬停可查看地图位置，拖动可框选。" });
  const lvRow = document.createElement("div");
  lvRow.className = "adv-row";
  top.appendChild(lvRow);
  segmented(lvRow, {
    label: "地区层级", value: st.level,
    options: avail.map((k) => ({ value: k, label: data.levels[k].label })),
    onChange: (v) => { st.level = v; st.filters = st.filters.filter((f) => L().field(f.key)); st.sel = null; persist(); rebuild(); },
  });
  const colsBox = document.createElement("details");
  colsBox.className = "adv-cols";
  lvRow.appendChild(colsBox);

  const fRow = document.createElement("div");
  fRow.className = "adv-fbuild";
  top.appendChild(fRow);
  const chipsRow = document.createElement("div");
  chipsRow.className = "adv-row adv-filterbar";
  top.appendChild(chipsRow);
  const summary = document.createElement("p");
  summary.className = "adv-note adv-summary";
  top.appendChild(summary);

  // --- table ----------------------------------------------------------------------------------------------------
  const tBody = section(el, { title: "表格" });
  const selRow = document.createElement("div");
  selRow.className = "adv-row";
  tBody.appendChild(selRow);
  const tableHost = document.createElement("div");
  tBody.appendChild(tableHost);
  let table = null;

  // --- chart ----------------------------------------------------------------------------------------------------
  const cBody = section(el, { title: "图表" });
  const axes = document.createElement("div");
  axes.className = "adv-axes";
  cBody.appendChild(axes);
  const axisNote = document.createElement("p");
  axisNote.className = "adv-note";
  cBody.appendChild(axisNote);
  const scatterHost = document.createElement("div");
  cBody.appendChild(scatterHost);
  const scatterEmpty = document.createElement("div");
  scatterEmpty.className = "adv-brushinfo";
  cBody.appendChild(scatterEmpty);
  const legendEl = document.createElement("div");
  cBody.appendChild(legendEl);
  const lensRow = document.createElement("div");
  lensRow.className = "adv-row";
  cBody.appendChild(lensRow);
  const fieldInfo = document.createElement("div");
  fieldInfo.className = "adv-fieldinfo";
  cBody.appendChild(fieldInfo);
  const scatter = createScatter(scatterHost, {
    height: 320, points: [],
    onHover: (p) => { link.hover(p ? rowsHighlight(L(), [p.row]) : null); table?.setHot(p ? p.key : null, false); },
    onClick: (p) => L().focus(p.row),
    onBrush: (set) => { st.sel = set; applySelection(); },
  });
  const srcEl = document.createElement("div");
  el.appendChild(srcEl);

  // --- logic ----------------------------------------------------------------------------------------------------
  const numeric = (f) => f && f.format !== "text";
  const val = (r, k) => r.v[k] ?? null;
  const fmtF = (f, v) => fmtValue(f.format, v, f.unit);
  const validCount = (lv, k) => {
    let n = 0;
    for (const r of lv.rows) {
      const v = val(r, k);
      if (v != null && (typeof v !== "number" || fin(v))) n++;
    }
    return n;
  };
  const hasRefOnly = (lv, k) => lv.id === "counties" && validCount(lv, k) === 0 && lv.rows.some((r) => r.obs?.[k]?.refVal != null);
  const activeFields = (lv) => lv.fields.filter((f) => f.key === "name" || validCount(lv, f.key) > 0);
  const hiddenFields = (lv) => lv.fields.filter((f) => f.key !== "name" && validCount(lv, f.key) === 0);
  const fieldOpts = (withNone = false, numericOnly = true) => {
    const fs = activeFields(L()).filter((f) => (numericOnly ? f.format !== "text" : f.key !== "name"));
    return [...(withNone ? [{ value: "", label: "无" }] : []), ...fs.map((f) => ({ value: f.key, label: f.label, group: f.group }))];
  };
  const clearAllFilters = () => {
    st.filters = [];
    st.sel = null;
    st.onlySel = false;
    scatter.setSelected(null);
    refresh();
  };
  scatterEmpty.addEventListener("click", (e) => {
    if (e.target.closest("[data-clear-filters]")) clearAllFilters();
  });

  function passes(r) {
    for (const f of st.filters) {
      const fd = L().field(f.key);
      if (!fd) continue;
      const v = val(r, f.key);
      if (numeric(fd)) {
        if (!fin(v)) return false;
        const t = f.value;
        if (f.op === ">" && !(v > t)) return false;
        if (f.op === "≥" && !(v >= t)) return false;
        if (f.op === "<" && !(v < t)) return false;
        if (f.op === "≤" && !(v <= t)) return false;
        if (f.op === "=" && !(Math.abs(v - t) <= Math.abs(t) * 0.005 + 1e-9)) return false;
      } else {
        const s = String(v ?? "").toLowerCase(), t = String(f.value).toLowerCase();
        if (f.op === "=" && s !== t) return false;
        if (f.op === "≠" && s === t) return false;
        if (f.op === "contains" && !s.includes(t)) return false;
      }
    }
    return true;
  }
  const filtered = () => L().rows.filter(passes);

  function renderCols() {
    const lv = L();
    const usable = new Set(lv.fields.filter((f) => f.key !== "name" && (validCount(lv, f.key) > 0 || hasRefOnly(lv, f.key))).map((f) => f.key));
    st.cols[st.level] = (st.cols[st.level] || DEFAULT_COLS[st.level]).filter((k) => usable.has(k));
    if (!st.cols[st.level].length) st.cols[st.level] = DEFAULT_COLS[st.level].filter((k) => usable.has(k));
    const on = new Set(st.cols[st.level]);
    const groups = new Map();
    for (const f of lv.fields) {
      if (f.key === "name" || !usable.has(f.key)) continue;
      const g = hasRefOnly(lv, f.key) ? "上级参考值（仅展示，不作县级排位）" : f.group;
      if (!groups.has(g)) groups.set(g, []);
      groups.get(g).push(f);
    }
    colsBox.innerHTML = `<summary class="adv-mini">指标（${on.size}）</summary><div class="adv-cols-pop">${[...groups].map(([g, list]) => `<fieldset><legend>${esc(g)}</legend>${list.map((f) => `<label title="${esc(f.description)}"><input type="checkbox" value="${esc(f.key)}"${on.has(f.key) ? " checked" : ""}> ${esc(f.label)}</label>`).join("")}</fieldset>`).join("")}</div>`;
  }
  function findScrollParent(node) {
    let p = node?.parentElement;
    while (p && p !== document.body) {
      const ov = getComputedStyle(p).overflowY;
      if (ov === "auto" || ov === "scroll") return p;
      p = p.parentElement;
    }
    return null;
  }
  function placeColsPop() {
    if (!colsBox.open) return;
    const pop = colsBox.querySelector(".adv-cols-pop");
    const sum = colsBox.querySelector("summary");
    if (!pop || !sum) return;
    const pad = 12;
    const vw = window.innerWidth, vh = window.innerHeight;
    pop.style.left = "";
    pop.style.right = "";
    pop.style.top = "";
    pop.style.bottom = "";
    pop.style.maxWidth = `${vw - pad * 2}px`;
    pop.style.maxHeight = "";
    pop.style.overflowY = "auto";
    const sr = sum.getBoundingClientRect();
    const sc = findScrollParent(colsBox);
    const scRect = sc ? sc.getBoundingClientRect() : null;
    const clipTop = scRect ? Math.max(pad, scRect.top + 4) : pad;
    const clipBottom = scRect ? Math.min(vh - pad, scRect.bottom - 4) : vh - pad;
    const spaceBelow = Math.floor(clipBottom - sr.bottom - 4);
    const spaceAbove = Math.floor(sr.top - clipTop - 4);
    const openUp = spaceBelow < 220 && spaceAbove > spaceBelow;
    const availH = Math.max(96, Math.min(320, openUp ? spaceAbove : spaceBelow, vh - pad * 2));
    if (openUp) {
      pop.style.top = "auto";
      pop.style.bottom = "calc(100% + 4px)";
    } else {
      pop.style.top = "calc(100% + 4px)";
      pop.style.bottom = "auto";
    }
    pop.style.maxHeight = `${availH}px`;
    const r = pop.getBoundingClientRect();
    if (r.right > vw - pad) {
      pop.style.left = "auto";
      pop.style.right = "0";
      const r2 = pop.getBoundingClientRect();
      if (r2.left < pad) pop.style.right = `${Math.round(r2.left - pad)}px`;
    } else if (r.left < pad) {
      pop.style.left = `${Math.round(pad - r.left)}px`;
    }
    const rv = pop.getBoundingClientRect();
    if (rv.bottom > vh - pad) {
      pop.style.maxHeight = `${Math.max(88, Math.floor(vh - pad - rv.top))}px`;
    } else if (rv.top < pad) {
      pop.style.maxHeight = `${Math.max(88, Math.floor(rv.bottom - pad))}px`;
    }
  }
  colsBox.addEventListener("toggle", placeColsPop);
  window.addEventListener("resize", placeColsPop);
  ctx.cleanup?.(() => window.removeEventListener("resize", placeColsPop));
  colsBox.addEventListener("change", (e) => {
    const k = e.target.value;
    const list = st.cols[st.level].filter((x) => x !== k);
    if (e.target.checked) list.push(k);
    st.cols = { ...st.cols, [st.level]: list };
    colsBox.querySelector("summary").textContent = `指标（${list.length}）`;
    persist();
    buildTable();
  });

  function renderFilterBuilder() {
    fRow.innerHTML = "";
    const fs = activeFields(L());
    const fsel = selectBox(fRow, { label: "筛选列", value: fs.find((f) => f.key === "population")?.key || fs[0].key, options: fs.map((f) => ({ value: f.key, label: f.label, group: f.group })) });
    const ops = document.createElement("select");
    ops.setAttribute("aria-label", "比较方式");
    const valIn = document.createElement("input");
    valIn.type = "text";
    valIn.placeholder = "如 10 万、25%、京";
    valIn.setAttribute("aria-label", "数值");
    const add = document.createElement("button");
    add.type = "button";
    add.className = "adv-mini";
    add.textContent = "添加";
    const syncOps = () => {
      const f = L().field(fsel.value);
      ops.innerHTML = (numeric(f) ? OPS.num : OPS.text).map((o) => `<option value="${esc(o)}">${o === "contains" ? "包含" : esc(o)}</option>`).join("");
      valIn.placeholder = numeric(f) ? (f.format === "pct" || f.format === "signed" ? "如 25%" : f.format === "usd" || f.format === "money" ? "如 ¥8 万" : "如 100 万") : st.level === "counties" ? "如 京" : "输入文字";
    };
    fsel.select.addEventListener("change", syncOps);
    syncOps();
    const submit = () => {
      const f = L().field(fsel.value);
      if (!f || !valIn.value.trim()) return;
      const v = numeric(f) ? parseNum(valIn.value, f.format) : valIn.value.trim();
      if (v == null) { valIn.setCustomValidity("请输入数值"); valIn.reportValidity(); return; }
      valIn.setCustomValidity("");
      st.filters.push({ key: f.key, op: ops.value, value: v });
      valIn.value = "";
      refresh();
    };
    add.addEventListener("click", submit);
    valIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } });
    fRow.append(ops, valIn, add);
    // quick presets
    const presets = document.createElement("span");
    presets.className = "adv-presets";
    const P = st.level === "counties" ? [["population", "≥", 1e5, "10 万人以上"]] : [["population", "≥", 1e6, "100 万人以上"], ["population", "≥", 2.5e5, "25 万人以上"]];
    presets.innerHTML = P.map((p, i) => `<button type="button" class="adv-mini" data-preset="${i}">${esc(p[3])}</button>`).join("");
    presets.addEventListener("click", (e) => {
      const i = e.target.closest("[data-preset]")?.dataset.preset;
      if (i == null) return;
      const [key, op, value] = P[+i];
      st.filters = st.filters.filter((f) => f.key !== key);
      st.filters.push({ key, op, value });
      refresh();
    });
    fRow.appendChild(presets);
  }

  function renderChips() {
    chipsRow.innerHTML = st.filters.map((f, i) => {
      const fd = L().field(f.key);
      const txt = `${fd?.label || f.key} ${f.op === "contains" ? "包含" : f.op} ${numeric(fd) ? fmtShort(fd.format, f.value) : f.value}`;
      return `<span class="adv-fchip">${esc(txt)}<button type="button" data-rm="${i}" aria-label="移除筛选条件 ${esc(txt)}">✕</button></span>`;
    }).join("") + (st.filters.length > 1 ? `<button type="button" class="adv-mini" data-rm="all">全部清除</button>` : "") + (st.filters.length && filterHighlight() ? frameBtn() : "");
  }
  chipsRow.addEventListener("click", (e) => {
    const i = e.target.closest("[data-rm]")?.dataset.rm;
    if (i == null) return;
    if (i === "all") st.filters = [];
    else st.filters.splice(+i, 1);
    refresh();
  });

  function buildTable() {
    const lv = L();
    const keys = st.cols[st.level].filter((k) => lv.field(k));
    const sortKey = keys.includes("population") ? "population" : keys[0] || "name";
    const maxOf = (k) => { const e = extent(lv.rows.map((r) => val(r, k))); return e ? Math.max(Math.abs(e[0]), Math.abs(e[1])) : 1; };
    const cols = [
      { key: "name", label: lv.field("name")?.label || "名称", align: "l", width: "minmax(92px,1.7fr)", value: (r) => r.name, html: (r) => `${esc(r.name)}${st.level !== "states" && r.sub ? ` <span class="sub">${esc(r.sub)}</span>` : ""}` },
      ...keys.map((k) => {
        const f = lv.field(k);
        const title = `${f.label}${f.unit ? ` (${f.unit})` : ""}。点击排序。`;
        const short = SHORT[k] || (k.startsWith("y_") ? esc(f.label.replace(/ workers$/, "")) : null);
        // The name column already carries the state as a suffix, so a state column goes first when space is short.
        const isState = k === "state" || k === "states";
        return numeric(f)
          ? {
            key: k, label: f.label, short, title, value: (r) => val(r, k),
            text: (r) => fmtCell(f.format, val(r, k), f.unit),
            html: st.level === "counties" ? (r) => {
              const v = val(r, k);
              if (fin(v)) return esc(fmtCell(f.format, v, f.unit));
              return obsCellHtml(r, k, (rv) => fmtCell(f.format, rv, f.unit)) || "–";
            } : undefined,
            tip: (r) => {
              if (st.level === "counties") {
                const obTip = obsTooltip(r, k, (rv) => fmtF(f, rv));
                if (obTip) return obTip;
              }
              const base = fmtF(f, val(r, k));
              if (k === "gdp_pc" && r.v.gdp_pc_basis) return `${base}（${r.v.gdp_pc_basis}）`;
              if (k === "population" && r.v.population_year) return `${base}（${r.v.population_year}年）`;
              if (k === "growth") {
                const src = st.level === "metros" ? r.ref : st.level === "states" ? app.data.states?.[r.ref] : null;
                if (Array.isArray(src?.growth_years) && src.growth_years.length === 2) return `${base}（${src.growth_years.join("–")}）`;
              }
              return base;
            },
            bar: k === sortKey ? { max: maxOf(k), color: "rgba(154,123,201,.32)" } : null,
          }
          : { key: k, label: f.label, short, title, align: "l", width: isState ? "minmax(0,.55fr)" : "minmax(0,.8fr)", hideBelow: isState ? 480 : 0, value: (r) => val(r, k), text: (r) => val(r, k) ?? "–" };
      }),
    ];
    if (!table) {
      table = createTable(tableHost, {
        caption: `${lv.label}数据表`, columns: cols, rows: [], sort: { key: sortKey, dir: "desc" }, rank: true, maxHeight: 360,
        excludeRank: st.level !== "states" ? (r) => r.unitLevel === "province" : null,
        search: st.level === "counties" ? "搜索区县、所属市、省份或代码（如：南京 鼓楼）" : `搜索${lv.label.toLowerCase()}`,
        emptyHtml: () => (st.filters.length || st.onlySel
          ? `<div class="adv-empty pad">当前筛选条件下无匹配记录。<button type="button" class="adv-mini" data-clear-filters style="margin-left:8px">清除筛选</button></div>`
          : `<div class="adv-empty pad">暂无记录。</div>`),
        onClearFilters: clearAllFilters,
        onHover: (r) => { link.hover(r ? rowsHighlight(L(), [r]) : null); scatter.setHot(r ? r.key : null); },
        onClick: (r) => L().focus(r),
      });
    } else table.setColumns(cols, { key: sortKey, dir: "desc" });
    refreshRows();
  }

  function axisSelects() {
    axes.innerHTML = "";
    const lv = L();
    const xy = st.xy[st.level];
    const okNum = (k) => k && lv.field(k) && numeric(lv.field(k)) && validCount(lv, k) > 0;
    const okAny = (k) => k && lv.field(k) && validCount(lv, k) > 0;
    const def = DEFAULT_XY[st.level];
    xy.x = okNum(xy.x) ? xy.x : (okNum(def.x) ? def.x : "population");
    xy.y = okNum(xy.y) ? xy.y : (okNum(def.y) ? def.y : "population");
    xy.s = okNum(xy.s) ? xy.s : "";
    xy.c = okAny(xy.c) ? xy.c : "";
    const mk = (key, label, none) => selectBox(axes, {
      label, value: xy[key], options: fieldOpts(none, key !== "c"),
      onChange: (v) => { xy[key] = v; if (key === "x" || key === "y") delete xy[`log${key}`]; persist(); drawScatter(); },
    });
    mk("x", "X", false);
    mk("y", "Y", false);
    mk("s", "气泡大小", true);
    mk("c", "设色", true);
    const logs = document.createElement("span");
    logs.className = "adv-logs";
    logs.innerHTML = `<label class="adv-check"><input type="checkbox" data-log="x"> 横轴对数</label><label class="adv-check"><input type="checkbox" data-log="y"> 纵轴对数</label>`;
    axes.appendChild(logs);
    logs.addEventListener("change", (e) => {
      const a = e.target.dataset.log;
      xy[`log${a}`] = e.target.checked;
      persist();
      drawScatter();
    });
    const omitted = hiddenFields(lv);
    const refOnlyNames = omitted.filter((f) => hasRefOnly(lv, f.key)).map((f) => f.label);
    const unmeasuredNames = omitted.filter((f) => !hasRefOnly(lv, f.key)).map((f) => f.label);
    const notes = [];
    if (st.level !== "states" && lv.rows.some((r) => r.unitLevel === "province")) {
      notes.push("台湾省按省级全口径列示，不参与本级排位与散点（完整排名见「省级行政区」层级）");
    }
    if (refOnlyNames.length) notes.push(`仅具上级参考值、已从县级散点与排行排除：${refOnlyNames.join("、")}`);
    if (unmeasuredNames.length) notes.push(`已隐藏无有效观测指标：${unmeasuredNames.slice(0, 6).join("、")}${unmeasuredNames.length > 6 ? ` 等 ${unmeasuredNames.length} 项` : ""}`);
    axisNote.textContent = notes.join("；");
    axisNote.hidden = !notes.length;
  }
  // A skewed, positive column reads better on a log axis.
  const autoLog = (k, rows) => {
    const e = extent(rows.map((r) => val(r, k)), true);
    const all = rows.map((r) => val(r, k)).filter(fin);
    return !!e && all.every((v) => v > 0) && e[1] / e[0] > 60;
  };

  function drawScatter() {
    const lv = L();
    const xy = st.xy[st.level];
    const allFiltered = filtered();
    const rows = st.level !== "states" ? allFiltered.filter((r) => r.unitLevel !== "province") : allFiltered;
    const fx = lv.field(xy.x), fy = lv.field(xy.y), fs = xy.s ? lv.field(xy.s) : null, fc = xy.c ? lv.field(xy.c) : null;
    const lx = xy.logx ?? autoLog(xy.x, rows), ly = xy.logy ?? autoLog(xy.y, rows);
    axes.querySelector('[data-log="x"]').checked = lx;
    axes.querySelector('[data-log="y"]').checked = ly;
    let color = null;
    legendEl.innerHTML = "";
    if (fc) {
      if (numeric(fc)) {
        const signed = fc.format === "signed";
        const cl = autoLog(fc.key, rows);
        const dom = robustDomain(rows.map((r) => val(r, fc.key)), 0.03, cl) || [0, 1];
        const spec = signed ? { type: "div", domain: dom, mid: 0 } : { type: "seq", domain: dom, log: cl, ramp: fc.higher_is === "bad" ? RAMPS.heat : RAMPS.seq };
        const cs = colorScale(spec);
        color = (c) => cs(c);
        legendEl.innerHTML = rampLegend({ ramp: spec.ramp || RAMPS.div, domain: signed ? [-Math.max(...dom.map(Math.abs)), Math.max(...dom.map(Math.abs))] : dom, log: cl, fmt: (v) => fmtShort(fc.format, v), label: fc.label, mid: signed ? 0 : null });
      } else {
        const cats = [...new Set(rows.map((r) => val(r, fc.key)))].slice(0, 12);
        const pal = ["#e0b54c", "#4a86d6", "#3f9c82", "#c46a4f", "#9a7bc9", "#6e9a3c", "#d98a2b", "#5fbfbf", "#c9a0c0", "#a3a3c2", "#e8774a", "#b9b06a"];
        const m = new Map(cats.map((c, i) => [c, pal[i]]));
        color = (c) => m.get(c) || "#8b8070";
        const more = new Set(rows.map((r) => val(r, fc.key))).size > cats.length;
        legendEl.innerHTML = swatchLegend([...cats.map((c) => ({ label: c ?? "–", color: m.get(c) })), ...(more ? [{ label: "others", color: "#8b8070" }] : [])], fc.label);
      }
    }
    const big = [...rows].sort((a, b) => (val(b, "population") || 0) - (val(a, "population") || 0)).slice(0, st.level === "states" ? 10 : 6).map((r) => r.key);
    const pts = rows.map((r) => ({ key: r.key, x: val(r, xy.x), y: val(r, xy.y), s: fs ? val(r, xy.s) : null, c: fc ? val(r, xy.c) : null, label: r.name, sub: r.sub, row: r }));
    const plotted = pts.filter((p) => fin(p.x) && fin(p.y) && (!lx || p.x > 0) && (!ly || p.y > 0));
    scatter.update({
      points: pts,
      x: { label: fx.label, fmt: (v) => fmtShort(fx.format, v), log: lx },
      y: { label: fy.label, fmt: (v) => fmtShort(fy.format, v), log: ly },
      size: fs && numeric(fs) ? { label: fs.label, fmt: (v) => fmtF(fs, v), max: st.level === "counties" ? 13 : 15, min: 1.6 } : null,
      radius: st.level === "counties" ? 2.2 : 3.5,
      color, colorLabel: fc?.label, colorFmt: (v) => (fc && numeric(fc) ? fmtF(fc, v) : String(v)),
      labels: big,
      refLines: [], refX: [], refY: [],
    });
    scatterEmpty.innerHTML = !plotted.length && st.filters.length
      ? `当前筛选条件下该组指标无匹配数据点。<button type="button" class="adv-mini" data-clear-filters>清除筛选</button>`
      : "";
    if (st.sel) scatter.setSelected(st.sel);
    // Lens buttons for the plotted columns that have a matching map lens.
    lensRow.innerHTML = "";
    const lensFields = [fc, fy, fx].filter((f, i, a) => f && f.lens && a.findIndex((g) => g && g.lens === f.lens) === i);
    for (const f of lensFields) {
      const lens = app.lensById.get(f.lens);
      if (!lens) continue;
      const b = document.createElement("button");
      b.type = "button";
      b.className = "adv-lensbtn";
      const on = app.state.lens?.id === lens.id;
      b.setAttribute("aria-pressed", String(on));
      b.textContent = on ? `已显示${lens.name}滤镜` : `用${f.label}在地图设色`;
      b.addEventListener("click", () => { app.setLens(app.state.lens?.id === lens.id ? null : lens.id); drawScatter(); });
      lensRow.appendChild(b);
    }
    if (!lensFields.length) lensRow.innerHTML = `<span class="adv-note">所选指标可通过悬停或框选在地图中定位。</span>`;
    fieldInfo.innerHTML = [fx, fy, fs, fc].filter((f, i, a) => f && a.indexOf(f) === i).map((f) => `<p><b>${esc(f.label)}</b>${f.unit ? ` <span class="sub">${esc(f.unit)}</span>` : ""}: ${esc(f.description || "")}</p>`).join("");
    const srcIds = [fx, fy, fs, fc].filter(Boolean).map((f) => f.source).filter(Boolean);
    srcEl.innerHTML = sourcesHtml(data, [...srcIds, st.level === "counties" ? "cn_census" : "cn_census"], [
      "≈ 表示按县级人口加权的近似值。",
    "GDP 以人民币当年价统计。就业人口按居住地统计。各列可查看对应口径和来源。",
    ...(data.countiesOffMap ? [`${int(data.countiesOffMap)} 个县级行政区暂无可高亮地格。`] : []),
  ]);
  }

  function applySelection() {
    const lv = L();
    const sel = st.sel ? lv.rows.filter((r) => st.sel.has(r.key)) : [];
    link.base(sel.length ? rowsHighlight(lv, sel, { dim: true }) : filterHighlight(), { frame: sel.length > 1 || (!sel.length && st.filters.length > 0) });
    table?.setSelected(st.sel);
    selRow.innerHTML = st.sel ? `<span class="adv-fchip">${int(st.sel.size)} 项已框选<button type="button" data-clear-sel aria-label="清除选区">✕</button></span>${frameBtn()}
      <label class="adv-check"><input type="checkbox" data-only${st.onlySel ? " checked" : ""}> 仅显示选区</label>` : `<span class="adv-note">拖动散点图可框选。</span>`;
    refreshRows();
    updateSummary();
  }
  selRow.addEventListener("click", (e) => { if (e.target.closest("[data-clear-sel]")) { st.sel = null; st.onlySel = false; scatter.setSelected(null); applySelection(); } });
  selRow.addEventListener("change", (e) => { if (e.target.matches("[data-only]")) { st.onlySel = e.target.checked; refreshRows(); } });

  // With filters on, outline the rows that pass (when there are not too many to read).
  function filterHighlight() {
    if (!st.filters.length) return null;
    const rows = filtered();
    if (!rows.length || rows.length > (st.level === "counties" ? 1500 : 300)) return null;
    return rowsHighlight(L(), rows, { dim: true, ringMax: 12 });
  }

  function refreshRows() {
    if (!table) return;
    let rows = filtered();
    if (st.onlySel && st.sel) rows = rows.filter((r) => st.sel.has(r.key));
    table.setRows(rows);
  }
  function updateSummary() {
    const rows = filtered();
    const pop = rows.reduce((a, r) => a + (val(r, "population") || 0), 0);
    summary.innerHTML = `<b>${int(rows.length)}</b> / ${int(L().rows.length)} ${esc(L().label.toLowerCase())} · ${count3(pop)} 人${st.sel ? ` · <b>${int(st.sel.size)}</b> 已选` : ""}`;
  }
  function refresh() {
    renderChips();
    st.sel = null;
    scatter.setSelected(null);
    refreshRows();
    drawScatter();
    applySelection();
  }
  function rebuild() {
    if (table) { table.destroy(); table = null; }
    renderCols();
    renderFilterBuilder();
    axisSelects();
    buildTable();
    refresh();
  }
  rebuild();

  const hostRowAt = (cell) => (cell >= 0 ? L().rowAtCell(cell) : null);
  return {
    onMapHover(h) {
      const r = hostRowAt(h.cell);
      scatter.setHot(r ? r.key : null);
      table?.setHot(r ? r.key : null);
    },
    onEscape() {
      if (st.sel) { st.sel = null; st.onlySel = false; scatter.setSelected(null); applySelection(); return true; }
      return false;
    },
  };
}
