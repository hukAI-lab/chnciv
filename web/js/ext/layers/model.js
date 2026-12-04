// The map-art model: turns the optional map-layer files (infrastructure, military, wonders, trade) into what the layers
// draw, once per data arrival, and decides where each site stands inside its hex so sites never sit on a city tile
// or on each other.
//
//   createModel(w) → model; model.setData(name, data) (re-runs the placement); model.version (bumps on change)
//   model fields: net, ports, airports, installations, ranges (cell sets), parks (cell sets), wonders, routes, data
//   each site item: {kind, data, cell, x, y (km, where it is drawn), size(Rpx) → css px, minRpx, prio}
//   visibleSites(model, layerId, Rpx) → items drawn at this zoom (decluttered, cached per zoom bucket)
//   wonderMotif(wonder) → the sprite motif for a wonders.json row (WONDER_MOTIF_BY_ID, else a generic one by kind)
//
// Sites stay on their own true hex whenever possible (using the outer rim on city/spill hexes and avoiding the
// banner-adjacent south rim above major cities). Ports and airports on busy city cores may step one ring out,
// strictly constrained to their true direction so landmarks never jump across quadrants or provinces.
// Dense clusters of universities within 12 km (or on the same hex) aggregate into one campus-cluster marker
// whose tooltip lists every member university.
import { prepareNetwork, prepareRoutes, portTier, airportTier } from "../../render/art/improvements.js";
import { prepareCellSet, fortKind, isAirfieldName } from "../../render/art/sites.js";
import { metroSpill } from "../../render/art/city.js";

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

/**
 * What each wonder looks like, by wonders.json id: the motif names a sprite in render/art/sites.js WONDER_MOTIFS.
 * Picked by hand from what the site is (a canyon, a forest, a statue, …); ids not listed get a generic motif for
 * their kind (see sites.js drawWonder).
 */
export const WONDER_MOTIF_BY_ID = {
  // national parks and park units
  "nps-GRCA": "canyon", "nps-ZION": "canyon",
  "nps-ROMO": "peak", "nps-GLAC": "peak", "nps-GRTE": "peak", "nps-YOSE": "peak",
  "nps-GRSM": "forest", "nps-OLYM": "forest", "nps-ACAD": "forest", "nps-CUVA": "forest", "nps-INDU": "forest",
  "nps-JOTR": "desert",
  "nps-YELL": "geyser", "nps-HOSP": "geyser",
  "nps-JEFF": "arch", "nps-MALL": "obelisk",
  "nps-GOGA": "bridge", "nps-GATE": "coast", "nps-GUIS": "coast",
  "nps-LAKE": "dam",
  // landmarks
  "nps-STLI": "statue", "nhl-66000808": "mission", "nhl-84003872": "gantry", "nhl-66000899": "mound",
  "nhl-66000496": "adobe", "nhl-87002652": "ballpark", "nps-INDE": "brickhall", "nhl-66000826": "rotunda",
  "nps-MORU": "carved", "nhl-66000377": "quarter", "nps-WRBR": "flight", "nps-GOSP": "spike",
};
const UNI_MOTIFS = ["hall", "redhall", "spire"];

export function wonderMotif(x) {
  const m = WONDER_MOTIF_BY_ID[x?.id];
  if (m) return m;
  if (x?.kind === "university") return UNI_MOTIFS[hashStr(x.id) % 3];
  return null; // drawWonder falls back to a generic motif by kind and variant
}

// Slots inside a hex, in hex radii from the centre: the centre (only when the hex has no city and no resource), then
// a ring, preferring the lower half (city banners stand above the city tile).
// In a city/spill hex the ring sits further out (0.64 R) so sites flank the skyline rather than cover it.
const ring = (r) => [90, 30, 150, 330, 210, 270].map((deg) => [r * Math.cos((deg * Math.PI) / 180), r * Math.sin((deg * Math.PI) / 180), deg]);
const RING = ring(0.52), CITY_RING = ring(0.64);
const UNI_CLUSTER_KM = 12;
const UNI_SHORT = {
  清华大学: "清华", 北京大学: "北大", 北京航空航天大学: "北航", 北京理工大学: "北理工",
  上海交通大学: "上海交大", 同济大学: "同济", 复旦大学: "复旦",
  东南大学: "东南", 南京大学: "南大", 武汉大学: "武大", 华中科技大学: "华中科大",
};

function uniShort(name) {
  return UNI_SHORT[name] || String(name || "").replace(/大学$/, "");
}

function clusterUniversities(w, list) {
  const unis = [];
  const rest = [];
  for (const x of list) (x.kind === "university" ? unis : rest).push(x);
  if (unis.length < 2) return list;

  const used = new Array(unis.length).fill(false);
  const grouped = [];
  for (let i = 0; i < unis.length; i++) {
    if (used[i]) continue;
    const comp = [unis[i]];
    used[i] = true;
    for (let q = 0; q < comp.length; q++) {
      const a = comp[q];
      for (let j = 0; j < unis.length; j++) {
        if (used[j]) continue;
        const b = unis[j];
        if (a.state && b.state && a.state !== b.state) continue;
        const sameCell = a.cell === b.cell;
        const close = Number.isFinite(a.x) && Number.isFinite(a.y) && Number.isFinite(b.x) && Number.isFinite(b.y)
          && Math.hypot(a.x - b.x, a.y - b.y) <= UNI_CLUSTER_KM;
        if (sameCell || close) {
          used[j] = true;
          comp.push(b);
        }
      }
    }
    if (comp.length === 1) {
      grouped.push(comp[0]);
      continue;
    }
    comp.sort((a, b) => (a.rank || 99) - (b.rank || 99));
    const lead = comp[0];
    const xs = comp.map((u) => u.x).filter(Number.isFinite);
    const ys = comp.map((u) => u.y).filter(Number.isFinite);
    const cx = xs.length ? xs.reduce((s, v) => s + v, 0) / xs.length : w.grid.cx(lead.cell);
    const cy = ys.length ? ys.reduce((s, v) => s + v, 0) / ys.length : w.grid.cy(lead.cell);
    const anchor = w.grid.cellAt(cx, cy);
    const cell = anchor >= 0 && !w.water?.[anchor] ? anchor : lead.cell;
    const shorts = comp.map((u) => uniShort(u.name));
    const label = comp.length === 2 ? `${shorts[0]}·${shorts[1]}`
      : comp.length === 3 ? `${shorts[0]}·${shorts[1]}·${shorts[2]}`
      : `${shorts[0]}·${shorts[1]}等${comp.length}校`;
    grouped.push({ ...lead, cell, x: cx, y: cy, short: label, cluster: comp });
  }
  return [...rest, ...grouped];
}

// Zoom rules (hex radius in css px) and sizes (css px), per site kind. Exported for the gallery and the docs.
export const SITE_RULES = {
  port: {
    minRpx: (p) => (p.rank <= 12 ? 10 : p.rank <= 50 ? 22 : 40),
    size: (tier, Rpx) => clamp(Rpx * [1.0, 0.86, 0.72][tier], 13, [66, 58, 50][tier]),
  },
  airport: {
    minRpx: (tier) => [10, 15, 22, 36, 36][tier],
    size: (tier, Rpx) => clamp(Rpx * [1.0, 0.86, 0.72, 0.62, 0.62][tier], 12, [62, 54, 46, 40, 40][tier]),
  },
  fort: {
    minRpx: (f) => (f.tier === "major" ? 8 : f.tier === "base" ? 22 : 40),
    size: (tier, Rpx) => clamp(Rpx * (tier === "major" ? 1.0 : tier === "base" ? 0.8 : 0.62), 12, tier === "major" ? 66 : 52),
  },
  wonder: {
    minRpx: () => 2.4,
    size: (rank, Rpx) => clamp(Rpx * 1.3, rank <= 5 ? 15 : 13, 88),
  },
};

export function createModel(w) {
  const m = {
    w, version: 0, data: {},
    net: null, ports: [], airports: [], installations: [], ranges: [], parks: [], wonders: [], routes: [],
    rangeById: new Map(),
    _vis: new Map(),
  };
  m.setData = (name, data) => {
    m.data[name] = data || null;
    if (name === "infrastructure") {
      m.net = data ? prepareNetwork(w, data) : null;
      m.ports = (data?.ports || []).filter(okCell(w)).map((p) => ({
        kind: "port", data: p, cell: p.cell, tier: portTier(p), prio: 300 + (p.rank || 999),
        minRpx: SITE_RULES.port.minRpx(p), pref: waterAngle(w, p),
      }));
      m.airports = (data?.airports || []).filter(okCell(w)).map((a, k) => {
        const tier = airportTier(a);
        return { kind: "airport", data: a, cell: a.cell, tier, prio: 400 + tier * 1000 + k, minRpx: SITE_RULES.airport.minRpx(tier), pref: towards(w, a, 30) };
      });
    } else if (name === "military") {
      m.installations = (data?.installations || []).filter(okCell(w)).map((f, k) => ({
        kind: "fort", data: f, cell: f.cell, tier: f.tier, fort: fortKind(f.component), prio: 200 + k,
        minRpx: SITE_RULES.fort.minRpx(f), pref: 150, muted: f.status && f.status !== "act", coastal: nearWater(w, f.cell), airfield: isAirfieldName(f.name),
      }));
      m.ranges = (data?.ranges || []).filter((r) => Array.isArray(r.cells) && r.cells.length).map((r) => ({ range: r, ...prepareCellSet(w, r.cells) }));
      m.rangeById = new Map(m.ranges.map((r) => [r.range.id, r]));
    } else if (name === "wonders") {
      const grouped = clusterUniversities(w, (data?.wonders || []).filter(okCell(w)));
      m.wonders = grouped.map((x, k) => ({
        kind: "wonder", data: x, cell: x.cell, wkind: x.kind, prio: (x.rank || 99) * 4 + k * 0.01, minRpx: SITE_RULES.wonder.minRpx(),
        pref: towards(w, x, 90), variant: hashStr(x.id) % 3, motif: wonderMotif(x),
      }));
      m.parks = (data?.wonders || []).filter((x) => Array.isArray(x.cells) && x.cells.length >= 1)
        .map((x) => ({ wonder: x, ...prepareCellSet(w, x.cells) }));
    } else if (name === "trade") {
      if (data?.units?.value_cny) {
        // The painter uses this slot for relative line weights. Keep the source row for hover details.
        const byRank = new Map(data.routes.map((r) => [r.rank, r]));
        const weighted = data.routes.map((r) => ({ ...r, value_musd: r.value_cny / 1e6 }));
        m.routes = prepareRoutes(w, { ...data, routes: weighted }).map((r) => ({ ...r, route: byRank.get(r.route.rank) }));
      } else {
        m.routes = data ? prepareRoutes(w, data) : [];
      }
    }
    place(m);
    m._vis.clear();
    m.version++;
  };
  return m;
}

const okCell = (w) => (x) => x && Number.isInteger(x.cell) && x.cell >= 0 && x.cell < w.grid.size;

function hashStr(s) {
  let h = 2166136261;
  for (const ch of String(s)) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}

// Preferred direction (deg, y down) toward the site's true position, or `def` when it sits at the centre.
function towards(w, it, def) {
  const { grid } = w;
  if (!Number.isFinite(it.x) || !Number.isFinite(it.y)) return def;
  const dx = it.x - grid.cx(it.cell), dy = it.y - grid.cy(it.cell);
  if (Math.hypot(dx, dy) < 0.2 * grid.R) return def;
  return (Math.atan2(dy, dx) * 180) / Math.PI;
}

// A port leans toward open water: its true point if it is off the centre, else the first water neighbour.
function waterAngle(w, p) {
  const a = towards(w, p, null);
  if (a != null) return a;
  for (let d = 0; d < 6; d++) {
    const j = w.grid.neighbour(p.cell, d);
    if (j >= 0 && w.water?.[j]) return d * 60;
  }
  return 90;
}

function nearWater(w, cell) {
  if (w.water?.[cell]) return true;
  for (let d = 0; d < 6; d++) {
    const j = w.grid.neighbour(cell, d);
    if (j >= 0 && w.water?.[j]) return true;
  }
  return false;
}

const angDist = (a, b) => {
  const d = Math.abs((((a - b) % 360) + 360) % 360);
  return Math.min(d, 360 - d);
};

// Classify cells around cities instead of kicking every landmark off its own hex:
// - cityCells: actual city tiles (wonders/forts stay on the lower/side rim; hubs may step 1 ring out directionally)
// - spillCells: decorative metroSpill tiles (wonders/forts stay in their true hex on the outer rim; never displaced)
// - bannerCells: the two hexes above a 250k+ city (sites stay in their true hex, avoiding the south edge under the banner)
const BANNER_POP = 2.5e5;
function cityZones(w) {
  const cityCells = new Set(w.cityByCell.keys());
  const spillCells = new Set();
  try { for (const c of metroSpill(w).keys()) spillCells.add(c); } catch { /* no spill art */ }
  const bannerCells = new Set();
  for (const [cell, city] of w.cityByCell) {
    if (!(city.population >= BANNER_POP)) continue;
    for (const d of [4, 5]) {
      const j = w.grid.neighbour(cell, d);
      if (j >= 0) bannerCells.add(j);
    }
  }
  return { cityCells, spillCells, bannerCells };
}

/**
 * The hex to draw a site on: wonders and historic forts always stay on their own true hex so geographic
 * bearings remain faithful; ports and airports on a dense city core may step one ring out strictly within
 * their true directional sector (and preferring the same province).
 */
const WATER_OK = new Set(["coast", "bridge", "dam"]);
function chooseCell(m, it, zones, load) {
  const { grid } = m.w;
  const keepTrue = it.kind === "wonder" || it.kind === "fort";
  if (keepTrue || (!zones.cityCells.has(it.cell) && !zones.spillCells.has(it.cell))) return it.cell;
  const cx0 = grid.cx(it.cell), cy0 = grid.cy(it.cell);
  const tx = Number.isFinite(it.data.x) ? it.data.x : cx0;
  const ty = Number.isFinite(it.data.y) ? it.data.y : cy0;
  const hasDir = Math.hypot(tx - cx0, ty - cy0) >= 0.16 * grid.R;
  const trueAng = hasDir ? (Math.atan2(ty - cy0, tx - cx0) * 180) / Math.PI : it.pref;
  const waterOk = it.kind === "port" || WATER_OK.has(it.motif);
  const trueOwner = m.w.raw?.owner?.[it.cell];
  const ring1 = [];
  for (let d = 0; d < 6; d++) {
    const j = grid.neighbour(it.cell, d);
    if (j >= 0) ring1.push(j);
  }
  const pick = (maxAng) => {
    let best = -1, bestS = Infinity;
    for (const c of ring1) {
      if (zones.cityCells.has(c) || zones.spillCells.has(c) || zones.bannerCells.has(c)) continue;
      if (m.w.water?.[c] && !waterOk) continue;
      const nAng = (Math.atan2(grid.cy(c) - cy0, grid.cx(c) - cx0) * 180) / Math.PI;
      if (maxAng != null && Number.isFinite(trueAng) && angDist(nAng, trueAng) > maxAng) continue;
      const crossProv = trueOwner >= 0 && m.w.raw?.owner?.[c] >= 0 && m.w.raw.owner[c] !== trueOwner ? 0.8 : 0;
      const sc = Math.hypot(grid.cx(c) - tx, grid.cy(c) - ty) / grid.R + (load.get(c) || 0) * 0.18 + crossProv +
        (m.w.resources?.byCell?.get(c)?.length ? 0.25 : 0);
      if (sc < bestS) { bestS = sc; best = c; }
    }
    return best;
  };
  const best = pick(75);
  return best >= 0 ? best : it.cell;
}

/** Assign each site a hex and a slot in it (highest priority first), keeping landmarks geographically true. */
function place(m) {
  const { grid } = m.w;
  const R = grid.R;
  const all = [...m.wonders, ...m.installations, ...m.ports, ...m.airports].sort((a, b) => a.prio - b.prio);
  const res = m.w.resources?.byCell;
  const zones = cityZones(m.w);
  const load = new Map(); // drawCell → sites so far
  for (const it of all) {
    it.drawCell = chooseCell(m, it, zones, load);
    it.nudged = it.drawCell !== it.cell;
    load.set(it.drawCell, (load.get(it.drawCell) || 0) + 1);
  }
  const taken = new Map(); // drawCell → Set(slot index; -1 = centre)
  for (const it of all) {
    const cell = it.drawCell;
    const n = load.get(cell);
    const isCity = zones.cityCells.has(cell);
    const isUrban = isCity || zones.spillCells.has(cell);
    const isBannerAbove = !isCity && zones.bannerCells.has(cell);
    it.k = Math.min(isCity ? 0.72 : isUrban ? 0.82 : 1, n >= 3 ? 0.6 : n === 2 ? 0.74 : 1);
    let t = taken.get(cell);
    if (!t) taken.set(cell, (t = new Set()));
    const hasRes = !!(res && res.get(cell)?.length);
    const centreFree = !isUrban && !hasRes && !t.has(-1);
    let slot = -1;
    if (!centreFree) {
      const pref = it.nudged
        ? (Math.atan2(grid.cy(it.cell) - grid.cy(cell), grid.cx(it.cell) - grid.cx(cell)) * 180) / Math.PI
        : isBannerAbove ? (hasRes ? 330 : 270) : (it.pref ?? 90);
      let best = -1, bestD = Infinity;
      RING.forEach(([, , deg], k) => {
        if (t.has(k)) return;
        // On a city hex, avoid the top 270° slot where the bronze banner stands; above a city, avoid bottom 90°.
        // When a non-urban hex also holds a centre resource pin, avoid 270° so the plaque below doesn't hit the pin.
        const avoidPenalty = (isCity && deg === 270) || (isBannerAbove && deg === 90) || (hasRes && !isUrban && deg === 270) ? 180 : 0;
        const d = angDist(deg, pref) + avoidPenalty + k * 0.01;
        if (d < bestD) { bestD = d; best = k; }
      });
      slot = best >= 0 ? best : t.size % 6;
    }
    t.add(slot);
    const [ox, oy] = slot < 0 ? [0, 0] : (isUrban ? CITY_RING : RING)[slot];
    it.x = grid.cx(cell) + ox * R;
    it.y = grid.cy(cell) + oy * R;
    it.slot = slot;
  }
}

/** Glyph size (css px) of a site at a zoom. */
export function siteSize(it, Rpx) {
  const k = Rpx >= 16 ? it.k ?? 1 : 1; // zoomed out only one site per hex shows anyway
  if (it.kind === "port") return k * SITE_RULES.port.size(it.tier, Rpx);
  if (it.kind === "airport") return k * SITE_RULES.airport.size(it.tier, Rpx);
  if (it.kind === "fort") return k * SITE_RULES.fort.size(it.tier, Rpx);
  return k * SITE_RULES.wonder.size(it.data.rank || 99, Rpx);
}

/**
 * The items of a layer drawn at this zoom: passing their zoom rule, then decluttered greedily by priority (a site is
 * skipped when it would cover more than ~40% of one already kept). Depends only on the zoom (not the viewport), so
 * hit tests agree with what was drawn; cached per 0.25 px bucket.
 */
export function visibleSites(m, layerId, items, Rpx) {
  const b = Math.round(Rpx * 4) / 4;
  const key = `${layerId}|${b}`;
  let out = m._vis.get(key);
  if (out) return out;
  const s = b / m.w.grid.R; // css px per km
  const cand = items.filter((it) => b >= it.minRpx).sort((p, q) => p.prio - q.prio);
  out = [];
  const kept = [];
  for (const it of cand) {
    const r = siteSize(it, b) / 2;
    const x = it.x * s, y = it.y * s;
    let ok = true;
    for (const [kx, ky, kr] of kept) {
      if ((kx - x) ** 2 + (ky - y) ** 2 < ((kr + r) * 0.62) ** 2) { ok = false; break; }
    }
    if (!ok) continue;
    kept.push([x, y, r]);
    out.push(it);
  }
  if (m._vis.size > 400) m._vis.clear();
  m._vis.set(key, out);
  return out;
}

/** The topmost item of `list` under (x, y) km at this zoom, or null. */
export function hitSites(list, x, y, Rpx, grid) {
  const s = Rpx / grid.R;
  for (let k = list.length - 1; k >= 0; k--) {
    const it = list[k];
    const r = (siteSize(it, Rpx) / 2) * 0.85 / s;
    if ((it.x - x) ** 2 + (it.y - y) ** 2 <= r * r) return it;
  }
  return null;
}
