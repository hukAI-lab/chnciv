import { esc, el as mk } from "../core/util.js";
import { int } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, selectBox, sourcesHtml, frameBtn } from "../core/view.js";
import { resolveProvinceAbbr } from "../core/data.js";

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  const history = await app.loadData("military");
  if (!history || !el.isConnected) return {};

  const { components, installations: sites, ranges, national } = history;
  const states = data.levels.states;
  const byComponent = new Map(components.map((c) => [c.id, c.name]));
  const siteCells = (site) => site.cells?.length ? site.cells : site.cell == null ? [] : [site.cell];
  const shape = (row) => ({ cells: new Set(siteCells(row)), label: row.name });
  const show = (row) => link.base(shape(row), { frame: true });
  const hover = (row) => link.hover(row ? shape(row) : null);
  const byCell = new Map(sites.filter((s) => s.cell != null).map((s) => [s.cell, s]));

  el.innerHTML = tiles([
    { label: "公开历史遗迹", value: int(sites.length), sub: components.length + "类" },
    { label: "历史防线", value: int(ranges.length), sub: "历史范围示意" },
    { label: "国家历史文化名城", value: int(national.historic_cities), sub: "名录汇总" },
    { label: "全国重点文物保护单位", value: int(national.protected_sites), sub: "名录汇总" },
  ]);

  const sBody = section(el, { title: "历代雄关与边防古迹", note: "按类别浏览。悬停在地图上标记位置，点击可定位。" });
  const detail = mk("div", "adv-detail");
  const list = mk("div");
  const selectSite = (site) => {
    show(site);
    siteTable.setSelected(new Set([site.id]));
    detail.innerHTML = `<div class="adv-card-detail"><h4 class="adv-h4">${esc(site.name)}</h4>
      <p>${esc(byComponent.get(site.component))} · ${esc(site.period)} · ${esc(site.state || "")}</p>${frameBtn()}</div>`;
  };
  const siteTable = createTable(list, {
    caption: "公开历史遗迹", maxHeight: 260, rows: [], search: "搜索遗迹、省份或时代",
    searchText: (s) => `${s.name} ${s.period} ${s.state ? (data.provAlias?.get(s.state)?.text || s.state) : ""}`,
    matchRow: (s, q, tokens) => {
      if (tokens.length === 1) {
        const abbr = resolveProvinceAbbr(data.provAlias, q);
        if (abbr) return s.state === abbr;
      }
      const hay = `${s.name} ${s.period} ${s.state ? (data.provAlias?.get(s.state)?.text || s.state) : ""}`.toLowerCase();
      return tokens.every((t) => hay.includes(t));
    },
    columns: [
      { key: "name", label: "遗迹", align: "l", width: "minmax(0,2fr)", value: (s) => s.name },
      { key: "period", label: "时代", value: (s) => s.period },
      { key: "state", label: "地区", value: (s) => s.state },
    ],
    onHover: (site) => hover(site),
    onClick: selectSite,
  });
  ctx.cleanup(() => siteTable.destroy());
  function filterSites(component) {
    const selected = (component ? sites.filter((s) => s.component === component) : sites)
      .map((site) => ({ ...site, key: site.id }));
    detail.replaceChildren();
    siteTable.setSelected(null);
    siteTable.setRows(selected);
    bubbles.set(selected.filter((s) => Number.isFinite(s.x) && Number.isFinite(s.y))
      .map((s) => ({ key: s.id, x: s.x, y: s.y, value: 1, color: "#d9a457", site: s })), { vMax: 1 });
  }
  const bubbles = ctx.bubbles("historic-sites", {
    minR: 4, rMax: 6, alpha: 0.55,
    tip: (b) => `<b>${esc(b.site.name)}</b><br>${esc(b.site.period)} · ${esc(byComponent.get(b.site.component))}`,
    onHover: (b) => { siteTable.setHot(b?.key ?? null, false); hover(b?.site); },
    onClick: (b) => selectSite(b.site),
  });
  const kinds = selectBox(sBody, {
    label: "遗迹类别", value: "",
    options: [{ value: "", label: "全部类别" }, ...components.map((c) => ({
      value: c.id, label: `${c.name}（${sites.filter((s) => s.component === c.id).length}）`,
    }))],
    onChange: filterSites,
  });
  sBody.append(list, detail);
  filterSites("");

  const rBody = section(el, { title: "历史防线", note: "点击防线查看示意范围。格网范围来自历史地理资料。" });
  barList(rBody, {
    compact: true, ariaLabel: "历史防线",
    rows: ranges.map((r) => ({ key: r.id, label: r.name, sub: r.period, range: r })),
    onHover: (row) => hover(row?.range),
    onClick: (row) => show(row.range),
  });

  const pBody = section(el, { title: "各省级行政区名录", note: "国家历史文化名城和全国重点文物保护单位按各地公开名录汇总。" });
  const table = createTable(pBody, {
    caption: "各省级行政区名城与国保单位数", rows: states.rows.map((r) => ({ ...r, ...history.states[r.key] })),
    sort: { key: "protected", dir: "desc" },
    columns: [
      { key: "name", label: "省级行政区", align: "l", width: "minmax(0,1.5fr)", value: (r) => r.name },
      { key: "cities", label: "历史文化名城", value: (r) => r.historic_cities, text: (r) => int(r.historic_cities) },
      { key: "protected", label: "国保单位", value: (r) => r.protected_sites, text: (r) => int(r.protected_sites) },
      { key: "sites", label: "入图遗迹", value: (r) => r.site_count, text: (r) => int(r.site_count) },
    ],
    onHover: (r) => link.hover(r ? states.highlight([r]) : null),
    onClick: (r) => states.focus(r),
  });
  ctx.cleanup(() => table.destroy());
  el.insertAdjacentHTML("beforeend", sourcesHtml(data, history.sources, [esc(history.caveats)]));
  return {
    onMapHover: (hit) => siteTable.setHot(byCell.get(hit?.cell)?.id ?? null, false),
    onMapClick({ cell }) {
      const site = byCell.get(cell);
      if (!site) return false;
      kinds.set(site.component);
      filterSites(site.component);
      selectSite(site);
      return true;
    },
  };
}
