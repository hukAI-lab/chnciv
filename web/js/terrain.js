// Terrain tables. world.json v2 ships its own `tables` (water / relief / cover); these are the fallbacks used
// when a field is missing, and the v1 `terrain` codes, which are translated into the v2 arrays.
import { parseHex } from "./color.js";

// v1 terrain codes (pipeline/build/world.py before v2). Only used to derive water/relief from old files.
export const V1_TERRAIN = [
  { id: 0, name: "Ocean", water: 1 }, { id: 1, name: "Coast", water: 2 }, { id: 2, name: "Lake", water: 3 },
  { id: 3, name: "Lowlands" }, { id: 4, name: "Plains" }, { id: 5, name: "High plains" }, { id: 6, name: "Plateau" },
  { id: 7, name: "Hills", relief: 1 }, { id: 8, name: "Mountains", relief: 2 }, { id: 9, name: "Alpine", relief: 3 },
];

export const DEFAULT_TABLES = {
  water: [
    { id: 0, name: "Land" },
    { id: 1, name: "Ocean", color: "#1b4266", rule: "Water deeper than ~200 m, away from land." },
    { id: 2, name: "Coast", color: "#2d6d97", rule: "Water next to land or shallower than 200 m." },
    { id: 3, name: "Lake", color: "#3a80b0", rule: "Hex centre inside a Natural Earth lake." },
  ],
  relief: [
    { id: 0, name: "Flat", rule: "Gentle terrain." },
    { id: 1, name: "Hills", rule: "Rough terrain inside the hex." },
    { id: 2, name: "Mountains", rule: "Very rough or high terrain." },
    { id: 3, name: "Peaks", rule: "Alpine heights." },
  ],
  cover: [
    { id: 0, key: "none", name: "Unknown" },
    { id: 1, key: "forest_deciduous", name: "Deciduous forest", color: "#4f7a35" },
    { id: 2, key: "forest_evergreen", name: "Evergreen forest", color: "#2f5f3a" },
    { id: 3, key: "forest_mixed", name: "Mixed forest", color: "#436d36" },
    { id: 4, key: "scrub", name: "Scrub & desert", color: "#b8a26a" },
    { id: 5, key: "grassland", name: "Grassland", color: "#9fb35a" },
    { id: 6, key: "pasture", name: "Pasture & hay", color: "#a8b862" },
    { id: 7, key: "cropland", name: "Cropland", color: "#c2b65c" },
    { id: 8, key: "wetland", name: "Wetland", color: "#4f7f68" },
    { id: 9, key: "urban", name: "Urban", color: "#8c8780" },
    { id: 10, key: "barren", name: "Barren", color: "#b9ab94" },
    { id: 11, key: "ice", name: "Ice & snow", color: "#e8eef2" },
  ],
};

const TERRAIN_LABELS = {
  water: [
    ["陆地", "依据省级与周边陆地边界的七点采样判定，低于海平面的潮汐水域保留水域类别。"],
    ["深海", "水深超过 200 米，且与陆地地格不相邻。"],
    ["近海", "与陆地地格相邻，或平均水深不超过 200 米。"],
    ["湖泊", "依据 Natural Earth 湖泊边界、高程和格网采样判定内陆水域。"],
  ],
  relief: [
    ["平地", "格内高程标准差小于 85 米。"],
    ["丘陵", "格内高程标准差达到 85 米。"],
    ["山地", "格内高程标准差达到 240 米，或在青藏高原之外平均高程达到 3,200 米。"],
    ["高峰", "平均高程至少 2,600 米，且标准差达到 420 米；或均值至少 5,000 米且标准差达到 220 米。"],
  ],
  cover: [
    ["无覆盖数据", "水域、境外地格或缺少有效地表覆盖样本。"],
    ["落叶林", "林地占比最大，且以落叶林为主。"],
    ["针叶林", "林地占比最大，且以常绿林为主。"],
    ["混交林", "林地占比最大，且以混交林为主。"],
    ["灌丛与荒漠", "以灌丛和疏生植被覆盖为主。"],
    ["草地", "以草本植被和开放绿地为主。"],
    ["牧草地", "以人工牧草地为主。"],
    ["耕地", "以农作物地表为主。"],
    ["湿地", "以木本或草本湿地覆盖为主。"],
    ["建设用地", "建设用地至少占地格陆地的 30%。"],
    ["裸地", "以裸岩、沙地等裸地为主。"],
    ["冰雪", "以常年冰雪为主。"],
  ],
};

// Cover ids (fixed by the data contract).
export const COVER = {
  NONE: 0, DECIDUOUS: 1, EVERGREEN: 2, MIXED: 3, SCRUB: 4, GRASS: 5, PASTURE: 6, CROP: 7, WETLAND: 8, URBAN: 9,
  BARREN: 10, ICE: 11,
};

// Merge the file's tables over the defaults (by id), so a missing colour or name never breaks rendering.
export function resolveTables(tables) {
  const out = {};
  for (const key of ["water", "relief", "cover"]) {
    const byId = new Map(DEFAULT_TABLES[key].map((t) => [t.id, { ...t }]));
    for (const t of tables?.[key] || []) byId.set(t.id, { ...(byId.get(t.id) || {}), ...t });
    out[key] = [...byId.values()].sort((a, b) => a.id - b.id).map((item) => {
      const labels = TERRAIN_LABELS[key][item.id];
      return labels ? { ...item, name: labels[0], rule: labels[1] } : item;
    });
  }
  return out;
}

// Elevation colour ramp for land without land-cover data (Canada, Mexico, v1 files).
const ELEV_STOPS = [
  [-100, "#5d8a39"], [250, "#7c9744"], [700, "#a39c58"], [1400, "#b09366"], [2200, "#9a8068"], [3000, "#8c8078"],
  [3800, "#d8dde0"],
].map(([e, c]) => [e, parseHex(c)]);

export function elevColor(elev) {
  if (elev <= ELEV_STOPS[0][0]) return ELEV_STOPS[0][1];
  for (let k = 1; k < ELEV_STOPS.length; k++) {
    const [e1, c1] = ELEV_STOPS[k];
    if (elev <= e1) {
      const [e0, c0] = ELEV_STOPS[k - 1];
      const t = (elev - e0) / (e1 - e0);
      return [c0[0] + (c1[0] - c0[0]) * t, c0[1] + (c1[1] - c0[1]) * t, c0[2] + (c1[2] - c0[2]) * t];
    }
  }
  return ELEV_STOPS[ELEV_STOPS.length - 1][1];
}

export const OCEAN_DEEP = parseHex("#0d2a47");
export const OCEAN_DEEP_CSS = "#0d2a47";
