// The Almanac: what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { esc } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const CATEGORY = { energy: "能源", mineral: "矿产", agri: "农业" };

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  let restoreFocus = null;

  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;

  const pages = {
    "About this map": () => `
      ${h2("pedia", "📖", "关于地图")}
      <p>这张中国策略地图以公开地理资料和统计数据绘制。可在「数据来源」查阅原始文件和口径。</p>
      <h4>底图</h4>
      <p>地图采用中国 Albers 等积投影，主图由 ${data.world.grid.cols} × ${data.world.grid.rows} 个六边形格组成。每格对角约 ${data.world.grid.radius * 2} 公里。行政归属以格网采样为依据，地势取自格内高程样本。</p>
      <p>城市以主城区的代表格标注，城市统计覆盖各市统计口径所辖区域。右下角为南海诸岛附图。</p>
      <h4>统计口径说明</h4>
      <p>顶部全国总计采国家统计局大陆 2025 年公报口径（常住人口 14.05 亿、地区生产总值 140.19 万亿元）；34 个省级行政区与 339 座城市已统一更新为 2025 年公开统计 GDP（港澳台按 2025 年平均汇率折算人民币），常住人口同步更新至 2025 年末（覆盖全国、34 省及 325 座城市；其余 14 城因 2025 公报未单列常住人口，诚实沿用 2024 或 2020 七普口径并在视图标注年份；分县密度与就业沿用七普 2020）。其中台湾省在城市视图与城市排行中按省级全口径作为一个整体单元列示；伊犁哈萨克自治州 GDP 按州直口径列示，不与塔城、阿勒泰重复统计。</p>
      <h4>地图操作</h4>
      <p>拖动、方向键或 WASD 平移。滚轮、加减键或双击缩放。点击城市或地格查看详情。按 / 或 Ctrl K 搜索，L 切换滤镜，R 显隐资源，? 查看帮助，Esc 关闭面板。</p>
      <p>地址保留当前地图视图。点击「分享」可复制链接或下载地图图片。</p>`,
    Yields: () => `
      ${h2("y-production", "⚙️", "产出")}
      <p>五维产出采用公开统计。就业指标按居民所在行业计，金币采用地区生产总值，以人民币当年价计。</p>
      <table>${data.nation.yields.map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.label)}</b><br>${esc(y.description)}</td></tr>`).join("")}</table>
      <h4>民生与住房</h4>
      <p>可支配收入为全体居民人均可支配收入，住宅均价以元/平方米计。数据缺项用短横线表示。</p>`,
    States: () => `
      ${h2("terrain", "🗺️", "省级行政区")}
      <p>点击陆地地格可查看省级行政区。地区统计包括城镇和乡村，数据口径见 ${esc(data.nation.vintage)}。</p>
      <p>产出排名比较图上 34 个省级行政区的有效数据，1 为最高。各项指标的覆盖范围可能不同。</p>`,
    Terrain: () => {
      const t = data.w?.tables || resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover);
      const row = (x) => `<tr><td class="nm">${x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : ""}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      return `
      ${h2("terrain", "🗺️", "地形")}
      <p>地格高程取自 ETOPO1，地势依据平均海拔和格内起伏划分。阴影反映相邻地格高差。</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} 地表覆盖</h4>
      ${hasCover
        ? `<p>底色代表格内占比最高的陆地覆盖类别。树木、农田、芦苇、灌木和草丛表示格内地表构成。</p>
           <table>${t.cover.filter((x) => x.id > 0).map(row).join("")}</table>`
        : `<p class="muted">暂无地表覆盖数据，陆地按海拔设色。</p>`}
      <h4>地势</h4>
      <table>${t.relief.map(row).join("")}</table>
      <h4>${icon("r-hydro", "💧", { size: 16 })} 水域</h4>
      <table>${t.water.filter((x) => x.id > 0).map(row).join("")}</table>
      <h4>境外地形</h4>
      <p class="muted">周边国家地形以淡色绘制，供定位参照。</p>`;
    },
    Lenses: () => `
      ${h2("layers", "▤", "滤镜")}
      <p>专题滤镜根据县级资料为地图着色（${esc(data.lenses.vintage)}）。数值采用对应滤镜注明的格网聚合方式，分类滤镜取格内主县的类别。</p>
      <p>图例给出数值分布或类别。拖动数值图例可筛选范围，点击类别可切换分类筛选。</p>
      ${(data.lenses.groups || [{ id: null, name: "" }]).map((g) => {
        const ls = data.lenses.lenses.filter((l) => !g.id || l.group === g.id);
        if (!ls.length) return "";
        return `${g.name ? `<h3 class="grp">${icon(`g-${g.id}`, "", { size: 16 })} ${esc(g.name)}</h3>` : ""}${ls.map((l) => `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(l.name)}</h4><p>${esc(l.description)}<br>
          ${l.categories?.length
            ? `<span class="muted">${l.categories.map((c) => esc(c.name)).join("、")}</span>`
            : `<i class="le-ramp" style="background:linear-gradient(90deg, ${(l.ramp || []).map(esc).join(",")})"></i>
              <span class="muted">${l.scale === "log" ? "对数刻度" : "线性刻度"} · ${l.domain[0].toLocaleString()}–${l.domain[1].toLocaleString()} ${esc(l.unit)}</span>`}
          ${l.source ? " · " + esc(srcName(l.source)) : ""}</p></div></div>`).join("")}`;
      }).join("")}`,
    Resources: () => {
      const r = data.resources;
      if (!r?.types?.length) return `${h2("resources", "⛏️", "资源")}<p class="muted">暂无资源图层。</p>`;
      const count = new Map();
      for (const it of r.items || []) count.set(it.type, (count.get(it.type) || 0) + 1);
      const cats = [...new Set(r.types.map((t) => t.category || "other"))];
      return `
      ${h2("resources", "⛏️", "资源")}
      <p>资源图标标示达到收录门槛的电厂、矿区与油气田。部分燃煤、水电、燃气与新能源电站沿用 WRI GPPD 国际开源数据库原名。缩小时每格优先显示主要资源，放大后可查看更多。按 <b>R</b> 显示或隐藏资源。</p>
      ${cats.map((c) => `<h4>${esc(CATEGORY[c] || c)}</h4><table class="res-table">
        <tr><th></th><th>类型</th><th>收录口径</th><th>入图地点</th></tr>
        ${r.types.filter((t) => (t.category || "other") === c).map((t) => `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(t.color || "#24384f")};color:${inkOn(t.color)}">${glyph(t, 20)}</span></td>
          <td class="nm"><b>${esc(t.name)}</b>${t.unit ? `<br><span class="muted">单位 ${esc(t.unit)}</span>` : ""}</td>
          <td>${esc(t.description || "")}<br><span class="muted">来源：${esc(srcName(t.source))}</span></td>
          <td class="num">${count.get(t.id) || 0}</td></tr>`).join("")}</table>`).join("")}`;
    },
    Sources: () => `
      ${h2("pedia", "📖", "数据来源")}
      ${data.sources.map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description)}<br>
        <span class="muted">${esc(s.publisher)} · ${esc(s.license)}${s.vintage ? " · " + esc(s.vintage) : ""} ·
        <a href="${esc(s.homepage)}" target="_blank" rel="noopener">发布方网站</a></span></p>
        ${(s.files || []).map((f) => `<details><summary>${esc(f.file)} · ${(f.bytes / 1000).toLocaleString("zh-CN", { maximumFractionDigits: 1 })} kB</summary>
          <p style="overflow-wrap:anywhere"><code>SHA-256 ${esc(f.sha256 || "")}</code>${f.retrieved ? `<br>获取日期 ${esc(f.retrieved.slice(0, 10))}` : ""}</p></details>`).join("")}`).join("")}`,
  };
  const titles = {
    "About this map": "关于地图", Yields: "产出", States: "省级行政区",
    Terrain: "地形", Lenses: "滤镜", Resources: "资源", Sources: "数据来源",
  };

  const show = (name) => {
    if (!pages[name]) name = "About this map";
    body.innerHTML = pages[name]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">年鉴</div>` + Object.keys(pages).map((p) => `<button data-page="${esc(p)}">${esc(titles[p])}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "About this map") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}
