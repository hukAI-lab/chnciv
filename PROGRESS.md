# chnciv 项目进度跟踪 (PROGRESS.md)

> 每次完成一个 Phase 并通过 `pipeline check` + 视觉验收后，立刻在此打勾并执行 `git commit`，然后开启全新的 Codex 会话推进下一阶段。

## 当前状态
- **活跃阶段**：`Phase 1（PLAN.md 已审核通过 → 可启动 Codex Session 1 施工）`
- **基线 Commit**：已导入 `usaciv-source.zip` (MIT) 原始源码，完成 `SPEC.md` / `AGENTS.md` / `CODEX_PROMPTS.md` / `PLAN.md` 编写与 Phase 1 本地数据全量落盘。

---

## 本地原始数据筹备清单（`data/raw_cn/`，不入 Git）
- [x] `data/raw_cn/boundaries/`：中国 34 省级 + 370 地级 + 2,875 县级合规标准 GeoJSON（DataV.GeoAtlas 转统一 WGS-84，含南海十段线与三沙诸岛，见 `MANIFEST_PHASE1.md`）
- [x] `data/raw_cn/dem/`：NOAA ETOPO1 Ice Surface 中国区高程与水深 CSV（`lat 3..58, lon 68..142, stride 4`，917,686 点，约 7.4 km）
- [x] `data/raw_cn/landcover/`：EarthEnv 1 km 全球地表覆盖重采样至中国区 1.85 km 纯标准库格网（4440×2640，NLCD 兼容单字符编码）
- [x] `data/raw_cn/natural_earth/`：Natural Earth `v5.1.2` 1:50m 邻国陆地 + 1:10m/1:50m 江河与湖泊 GeoJSON
- [ ] `data/raw_cn/census7/`：第七次全国人口普查分县汇总 CSV（人口、年龄、受教育、流动人口、住房、少数民族）
- [ ] `data/raw_cn/econ/`：地级市及县域 GDP、行业就业、人均可支配收入、人口时序 CSV
- [ ] `data/raw_cn/culture/`：《中国语言地图集》县级方言与地域文化圈归属 CSV、文保/非遗、通勤/医疗/房价参考表
- [ ] `data/raw_cn/energy/`：中国电厂（WRI GPPD / GEM）、矿产、油气田公开表
- [ ] `data/raw_cn/transport/`：高铁/高速/国道路网矢量、港口吞吐量、民航机场吞吐量、省际货运廊道数据
- [ ] `data/raw_cn/history/`：55 座中国奇观清单（国家公园/5A/高校经费/地标）+ 历代雄关、古战场、海防要塞与防线清单（公开史料）
- [ ] `data/raw_cn/hazards/`：中国历史强震（USGS/台网）、西太台风（NOAA IBTrACS）、洪涝/灾害公开统计

---

## 阶段执行 Checklist

### Phase 0：只读审图出计划（Codex 只读模式，不改代码）
- [x] Codex 阅读 `AGENTS.md`、`SPEC.md` 与对应源码模块，输出 `PLAN.md`
- [x] 人工花 2 分钟核对 `PLAN.md`（确认未触碰视觉冻结区、路径合理、阶段边界清晰）
- [x] `git commit -m "docs: approve Phase 0 PLAN.md and mark Phase 1 ready"`

### Phase 1：中国底图、投影、地形水系与 25km 六边形引擎
- [ ] `pipeline/core/geo.py`：中国 Albers (`25/47/35/105`) + `gcj02_to_wgs84` 工具 + 单元测试
- [ ] 中国底图/DEM/地表/水系 `sources` 与 `world`/`states`/`counties` 骨架 builders
- [ ] 生成 `world.json`（含 `projection` + `inset_scs`）、`states.json`（34省骨架）、`counties.json`（~2,840县骨架）
- [ ] `web/js/render/art/terrain.js` 外科手术（读取 `projection`、中国地理区、青藏高原雪线）
- [ ] `web/js/render/map.js` 外科手术（修复 2–3 字中文省名缩放 bug + 绘制右下角南海诸岛附图框）
- [ ] 验证：`uv run python -m pipeline check` + `unittest` + 浏览器实测中国地形与南海附图框
- [ ] `git commit -m "feat(phase1): china projection, compliant basemap, terrain and hex grid"`

### Phase 2：333+ 城市、五维产出、19 滤镜与城市视图
- [ ] 接入七普分县、经济/GDP/行业就业、方言文化圈等中国 `sources`
- [ ] 生成 `cities.json`、`nation.json`、完整 `states.json` & `counties.json`
- [ ] 生成 `lenses.json`（19 滤镜，含 `faith_tradition`「方言与地域文化圈」分类滤镜与 `veterans`「少数民族占比」）
- [ ] 生成 `citizens.json`（市民小人）与 `districts.json`（10 类专业区块与中文城市徽章）
- [ ] 验证：`uv run python -m pipeline check` + `unittest` + 浏览器抽检北京/上海/深圳/成都/拉萨城市视图与 19 滤镜
- [ ] `git commit -m "feat(phase2): china cities, yields, 19 county lenses, citizens and districts"`

### Phase 3：能源矿产、高铁基建、55 奇观、贸易廊道、灾害与历代雄关
- [ ] 生成 `resources.json`（21 类能源与矿产大基地）
- [ ] 生成 `infrastructure.json`（八纵八横高铁 + 高速公路 + 主要港口 + 民航机场，≤300 kB）
- [ ] 生成 `wonders.json`（55 座中国奇观，≤300 kB）
- [ ] 生成 `trade.json`（40 条国内货运贸易廊道，≤300 kB）
- [ ] 生成 `military.json`（历代雄关、古战场、海防炮台、边疆古城与防线，≤300 kB）
- [ ] 生成 `disasters.json`（台风/地震/洪涝/干旱等自然灾害）
- [ ] 验证：`uv run python -m pipeline check` + `unittest` + 浏览器逐个开启地图图层验收
- [ ] `git commit -m "feat(phase3): resources, HSR infrastructure, wonders, trade, hazards and historic passes"`

### Phase 4：全站中文精修、9 位顾问本土化、年鉴与发布打包
- [ ] 全站 UI、标题、搜索（中文+拼音简称）、Tooltip、快捷键帮助、年鉴（Almanac）中文化
- [ ] 9 位顾问 + Explorer 完整中文化（重点改造 `views/military.js` → 兵要与雄关、`views/culture.js` → 方言文化圈）
- [ ] 中文字体栈（衬线标题配青铜铭牌）与 `¥` / `万` / `亿` 紧凑格式化落地
- [ ] `snapshot.js` 分享图含南海附图框与 `chnciv` 标识；重新生成 `sources.json` 与 `og-image.png`
- [ ] 更新 `pipeline/package.py` 支持打包 `chnciv.zip`
- [ ] 终验：`pipeline check` 零 FAIL + `unittest` 全绿 + `/dev/art.html` 与桌面/移动端视觉验收
- [ ] `git commit -m "feat(phase4): full Chinese localization, advisors, typography and release packaging"`

---

## 阶段实测记录（由 Codex 每阶段追加）
- *(Phase 0 尚未开始)*
