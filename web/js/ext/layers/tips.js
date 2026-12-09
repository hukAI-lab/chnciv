// Tooltips for the map layers. The local data catalog carries the detailed rules.
import { esc, compact, int } from "../../format.js";

const muted = (s) => `<span class="muted">${s}</span>`;
const cny = (v) => (v == null || !Number.isFinite(v) ? "–" : v >= 1e12 ? `¥${(v / 1e12).toFixed(2)}万亿` : v >= 1e8 ? `¥${(v / 1e8).toFixed(1)}亿` : `¥${int(v)}`);
const tonnesZh = (v) => (v == null || !Number.isFinite(v) ? "–" : v >= 1e8 ? `${(v / 1e8).toFixed(2)}亿吨` : v >= 1e4 ? `${Math.round(v / 1e4).toLocaleString()}万吨` : `${int(v)}吨`);

export const tips = {
  port(p, m) {
    return [
      `<b>${esc(p.name)}</b> ${muted(esc(p.state || ""))}`,
      `#${esc(p.rank)} · 年吞吐量 <b>${tonnesZh(p.cargo_tonnes)}</b>（${esc(p.year ?? "")}）`,
      muted(esc(m.data.infrastructure?.vintage?.ports || "")),
    ].join("<br>");
  },
  airport(a, m) {
    const info = m.data.infrastructure;
    const lines = [`<b>${esc(a.id)} · ${esc(a.name)}</b> ${muted(esc([a.city, a.state].filter(Boolean).join(" · ")))}`];
    if (a.hub && info?.hubs?.[a.hub]) lines.push(esc(info.hubs[a.hub]));
    if (a.passengers != null) lines.push(`年旅客吞吐量 <b>${compact(a.passengers)}</b> 人次（${esc(a.year)}）`);
    if (a.cargo_tonnes != null) lines.push(`年货邮吞吐量 ${tonnesZh(a.cargo_tonnes)}`);
    lines.push(muted(esc(info?.vintage?.airports || "")));
    return lines.join("<br>");
  },
  fort(f, m) {
    const comp = m.data.military?.components?.find((c) => c.id === f.component);
    return [
      `<b>${esc(f.name)}</b> ${muted(esc(f.state || ""))}`,
      esc([comp?.name, f.period].filter(Boolean).join(" · ")),
    ].join("<br>");
  },
  range(r, m) {
    return [
      `<b>${esc(r.name)}</b> ${muted(esc(r.state || ""))}`,
      `${esc(r.period || "")} · ${int(r.area_km2)} 平方公里`,
      muted(esc(m.data.military?.rules?.ranges || "")),
    ].join("<br>");
  },
  wonder(x, m) {
    const rule = m.data.wonders?.rules?.find((r) => r.id === x.rule);
    if (Array.isArray(x.cluster) && x.cluster.length > 1) {
      const lines = [`<b>${esc(x.short || "高校群")}（${x.cluster.length} 所）</b> ${muted(esc(x.state || ""))}`];
      for (const u of x.cluster) {
        const mt = u.metrics || {};
        const val = mt.value != null && mt.unit === "CNY" ? ` · ${cny(mt.value)}` : "";
        lines.push(`#${esc(u.rank)} <b>${esc(u.name)}</b>${muted(val)}`);
      }
      if (rule?.text) lines.push(muted(esc(rule.text)));
      return lines.join("<br>");
    }
    const mt = x.metrics || {};
    const lines = [`<b>${esc(x.name)}</b> ${muted(esc(x.state || ""))}`];
    if (mt.value != null) {
      if (mt.unit === "CNY") lines.push(`年度预算 <b>${cny(mt.value)}</b>（${esc(mt.year ?? "")}）`);
      else if (mt.unit === "year") lines.push(`${mt.value < 0 ? `公元前 ${-mt.value} 年建` : `公元 ${mt.value} 年建`}${mt.year ? ` · ${esc(mt.year)} 年列入名录` : ""}`);
      else if (mt.unit === "visits/yr") lines.push(`年访客 <b>${Math.round(mt.value / 1e4).toLocaleString()} 万</b>（${esc(mt.year ?? "")}）`);
      else lines.push(`<b>${int(mt.value)} ${esc(mt.unit || "")}</b>（${esc(mt.year ?? "")}）`);
    }
    if (rule?.text) lines.push(muted(esc(rule.text)));
    return lines.join("<br>");
  },
  route(rt, m) {
    const r = rt.route;
    const t = m.data.trade || {};
    const a = rt.a?.short || rt.a?.name || r.a;
    const b = rt.b?.short || rt.b?.name || r.b;
    const mode = t.modes?.find((m) => m.id === r.top_mode)?.name;
    return [
      `<b>${esc(a)} ⇄ ${esc(b)}</b> ${muted(`#${esc(r.rank)} · 模型校准估算`)}`,
      `估算货值 <b>${cny(r.value_cny)}</b> · ${tonnesZh(r.tonnes)}（${esc(t.year ?? "")}）`,
      esc([mode, t.commodities?.[r.top_commodity]].filter(Boolean).join(" · ")),
      muted("非官方分省 OD 统计；" + esc(t.path_note || "")),
    ].join("<br>");
  },
};
