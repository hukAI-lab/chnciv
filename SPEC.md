# chnciv — 中国文明策略地图规格文档 (SPEC.md)

> **版本**：v1.0（基于 `usaciv-source.zip` MIT 基线与 `docs/DATA_CONTRACTS.md` v2 制定）  
> **定位**：面向 Codex（主力 GPT-6.2 Sol）的产品与数据契约规格书。本文档定义 **What（目标、契约、红线与验收标准）**；具体改哪些函数由 Codex 先只读源码后产出 `PLAN.md` 决定。

---

## 1. 项目目标与核心原则

将 Andrej Karpathy 的开源项目 `usaciv` 改造为中国版 **`chnciv`**：用边长 **25 km 的六边形网格**、手绘水彩风《文明》策略地图视觉、城市青铜铭牌与五维产出、19 个县级数据滤镜、城市视图（市民小人 + 行业区块）、9 位顾问 + 数据探索器（Explorer），真实呈现中国地理、经济、人口、能源、基建、奇观、方言文化与历史雄关。

### 核心工程原则（严禁违背）
1. **零新增依赖**：严格保持原版技术栈——前端为纯原生 ES Modules + Canvas 2D（无 npm、无构建工具），后端管线为 Python 3.11+ 标准库（`uv` 运行）。
2. **契约兼容优先**：前后端通过 `web/data/` 下的 **15 个静态 JSON 文件**解耦。除本文档显式批准的增量字段外，**严禁破坏 `docs/DATA_CONTRACTS.md` v2 的既有字段名与类型**，以最大化复用全部前端组件、图层和顾问逻辑。
3. **美术与微交互零降级**：严格遵守第 3 节「视觉冻结区」规则，不重写 Canvas 手绘着色器、不改动原版羊皮纸/深海蓝/鎏金青铜配色与交互物理。
4. **数据诚实原则**：未知或缺失数据一律写 **`null`**，绝不用 `0` 冒充未知；若县级指标由地级回退估算，必须在对应字段说明或滤镜 `note` 中如实声明；所有筛选规则（奇观、雄关、贸易路线、区块）均公开写入 JSON 并在「年鉴 (Almanac)」中可溯源。

---

## 2. 地理、投影与合规底图规范

### 2.1 坐标系铁律（统一 WGS-84）
- 全管线（底图矢量、高程栅格、地表覆盖、城市坐标、电厂/矿产/港口/机场/奇观/雄关点位）**必须统一为 WGS-84 经纬度**后再送入 Albers 投影。
- **严禁混用 GCJ-02（火星坐标）与 WGS-84**。若任何本地原始数据源（如高德/DataV 部分 POI 或国内 GeoJSON）为 GCJ-02，必须在 `pipeline/core/geo.py` 提供纯标准库实现的 `gcj02_to_wgs84(lon, lat)`，在对应 `Source.process()` 入口一次性纠偏转换，并在 `SourceInfo` 中记录原始坐标系。

### 2.2 合规中国底图要求
- **必须采用完整合规的中国标准版图**（推荐来源：**阿里云 DataV.GeoAtlas 审图号体系完整行政区划 GeoJSON** 或 **国家基础地理信息中心 / 自然资源部标准地图矢量**，下载后落盘到 `data/raw_cn/boundaries/`）。
- **完整领土核验**：必须完整包含 34 个省级行政区（23 省、5 自治区、4 直辖市、香港、澳门），**严禁遗漏或裁切藏南地区、阿克赛钦、台湾省、海南岛、钓鱼岛及其附属岛屿、南海诸岛**。
- **行政区划两级编码体系（GB/T 2260）**：
  - `states`（34 个省级）：`fips` 使用 **2 位省级国标码**（`"11"` 北京 … `"71"` 台湾、`"81"` 香港、`"82"` 澳门），`abbr` 使用标准 **单字简称**（`"京"`、`"沪"`、`"粤"`、`"川"`、`"藏"`、`"台"`、`"港"`、`"澳"` 等），`name` 使用规范中文名（如 `"广东省"` / 展示短名 `"广东"`）。
  - `counties`（~2,840 个县级区划：市辖区、县级市、县、自治县、旗、自治旗、林区、特区，含港澳台对应分区）：`geoid` 使用 **6 位县级国标码**（如 `"110101"` 东城区、`"440305"` 南山区）。

### 2.3 中国 Albers 等面积圆锥投影与六边形网格
- 在 `pipeline/core/geo.py` 中替换美国 Albers 参数为中国标准 Albers 等面积圆锥投影（CGCS2000 / China Albers）：
  - `lat1 = 25.0`, `lat2 = 47.0`, `lat0 = 35.0`, `lon0 = 105.0`, `R_EARTH_KM = 6371.0088`
- **网格参数**：保持六边形半径 **`radius = 25.0` km**（pointy-top, odd-r 布局，`pipeline/core/hexgrid.py` ⇄ `web/js/hex.js` 保持零改动同步）。
- **主图画布范围**：聚焦中国陆地、台湾岛、海南岛及周边近海与邻国（约 `72°E–136°E`, `17.5°N–54.5°N`，加 `margin = 200` km），预计产出约 `125–140 cols × 105–120 rows` 网格，中国陆地有效格约 6,000+ 个。
- **`world.json` 必须显式输出 `projection` 字段**：
  ```jsonc
  "projection": {
    "lat1": 25.0, "lat2": 47.0, "lat0": 35.0, "lon0": 105.0,
    "min_x": ..., "max_y": ..., "margin": 200.0
  }
  ```
  使前端 `terrain.js` 动态读取投影参数，彻底解耦美国硬编码常量。

### 2.4 南海诸岛《文明》风缩略附图框
- **视觉呈现**：主图保持 25 km 高清六边形比例，在主地图右下角（小地图上方或左下/右下不与 Minimap 冲突的安全位置，默认紧贴小地图左侧或上方，响应式避让）渲染一个**《文明》青铜镶边羊皮纸风格的「南海诸岛」附图框**。
- **数据支撑**：`world.json` 新增可选字段 `inset_scs`（包含附图框内简化投影后的南海九段线/十段线、海南南部轮廓、东沙/西沙/中沙/南沙群岛及曾母暗沙坐标点与标签），主画布与 `web/js/render/snapshot.js` 分享截图均绘制该附图框，确保合规完整且不影响主图缩放微交互。

---

## 3. 视觉冻结区与精确允许改动清单（保真《文明》美术的核心）

为防止模型改坏原版手绘水彩质感、配色和微交互，将前端代码划分为 **绝对冻结区** 与 **精确外科手术区**：

### 3.1 视觉冻结区（STRICTLY FROZEN — 禁止修改绘图算法、配色和交互物理）
- `web/js/render/art/city.js`（城市村庄→天际线程序化绘制）
- `web/js/render/art/improvements.js`（公路、铁路、港口、机场、贸易弧线绘制）
- `web/js/render/art/lod.js`、`sprites.js`（LOD 分级与离屏精灵缓存）
- `web/js/render/art/people.js`（城市视图市民小人绘制）
- `web/js/render/art/sites.js`（资源、奇观、堡垒/雄关、保护区斜线绘制）
- `web/js/render/art/water.js`（平滑海岸线与湖泊渲染）
- `web/js/render/overlays.js`、`web/js/camera.js`、`web/js/color.js`、`web/js/hex.js`
- `web/css/style.css`、`cityview.css`、`advisors.css` 中的**全部颜色变量**（`--ink: #efe4c6`, `--gold: #c9a45c`, `--gold-bright: #ecd08e`, `--panel`, `--panel-2`, 背景 `#0d2a47`）、面板阴影、毛玻璃、过渡动画与布局框架。

### 3.2 仅允许的 5 处外科手术式视觉/排版适配（经源码实测定位）
1. **`web/js/render/art/terrain.js`（仅限 L375–463 与 L677–679）**：
   - 将硬编码的美国 `ALBERS` / `SHIPPED_PROJ` 改为读取 `world.json` 中的 `projection`（含 `lat1/lat2/lat0/lon0`），回退为中国 Albers 参数。
   - 替换 4 个美国地理启发式函数为中国真实地理区：
     - `onPlateau(w, i)`（红岩台地/丹霞与黄土台塬）：`elev 1000..2300` 且位于黄土高原/河西丹霞区（`lat 34.5..39.8, lon 100.5..111.5`）。
     - `inGreatBasin(w, i)`（内陆荒漠盆地与戈壁盐沼）：塔里木、准噶尔、柴达木与阿拉善戈壁（`lat 36.0..46.8, lon 75.0..104.5`, `elev < 3500`）。
     - `pivotCountry(w, i)`（干旱灌溉农区）：西北绿洲与河套/内蒙古西部（`lon < 107.5`）。
     - `fieldRegion(w, i)`（规则大农场 vs 传统有机田块）：东北平原与北疆垦区（`lat > 42.0 || lon < 90.0`）使用规整经纬农田，华北/江淮/江南/四川/珠三角保持有机错落田块。
   - **青藏高原雪线与地形分级双修正（极关键）**：
     - **`pipeline/build/world.py` 的 `classify_relief(mean, std)`**：原版 `mean >= 2700 → PEAKS`、`mean >= 2300 → MOUNTAINS` 会把平均海拔 4,500m 但地势平坦的羌塘/青海高寒草原全部判成 `PEAKS (rel=3)`！改造为：**主要依据粗糙度 `std` 判地形起伏**（`std < 85 → FLAT`, `85 ≤ std < 240 → HILLS`, `std ≥ 240 → MOUNTAINS`, `std ≥ 420 或 (mean ≥ 5000 且 std ≥ 220) → PEAKS`），在非青藏地区保留 `mean ≥ 3200 → MOUNTAINS`；从而让青藏高原呈现“平坦高寒草原 + 喜马拉雅/昆仑/唐古拉/横断山脉清晰耸立”的真实地貌。
     - **`web/js/render/art/terrain.js`（L678–679）**：原版 `elev > 2400 || emax > 3000` 同样会把青藏草原涂白。改为分区雪线：
       - 青藏高原主体（`lat < 36.5 && lon < 103.0`）：`snowy = cv === COVER.ICE || rel === 3 || (desert ? elev > 4800 || emax > 5200 : elev > 4400 || emax > 4900)`，`alpine = rel === 3 || (rel === 2 && emax > 5300)`。
       - 其余高山（天山/阿尔泰/祁连/横断山等）：`snowy = cv === COVER.ICE || rel === 3 || (desert ? elev > 3400 || emax > 3800 : elev > 2800 || emax > 3400)`，`alpine = rel === 3 || (rel === 2 && emax > 4000)`。
2. **`web/js/render/map.js`（仅限 L585–625 省名绘制 + 南海附图框钩子）**：
   - **修复原版 CJK 陷阱（L589）**：原版 `const abbr = lbl.text.length <= 3` 会把几乎所有 2–3 字中国省名（如“新疆”“西藏”“四川”）当成美国 2 字母小州缩写压缩成 ≤15px 小字！改为依据 `cells[lbl.state] < 28`（仅北京/天津/上海/香港/澳门/宁夏/海南/台湾等小面积省区走紧凑标签逻辑），并将 CJK 字符宽估算系数由 `0.78` 调整为 `1.0`。
   - 省名字体 `LABEL_FONT` 追加中文衬线回退，针对汉字笔画在复杂地形底图上的可读性微调省名描边与不透明度（`lineWidth` 下限 `1.8` / `0.085×px`、描边 `rgba(22,16,9,…)`、填充不透明度 `0.78` / 紧凑 `0.86`，Phase 1 验收确认），并在渲染末端调用南海诸岛附图框绘制。
3. **中文字体栈与数字/货币格式化**：
   - `web/css/style.css`、`web/js/render/banners.js`、`web/js/render/map.js` 的 `--serif` / `SERIF` 追加：`"Noto Serif SC", "Source Han Serif SC", "Songti SC", "STSong", "SimSun"`；`--sans` / `SANS` 追加：`"PingFang SC", "Microsoft YaHei", "Noto Sans SC"`。保留原版所有字号比例与金属青铜渐变（`BRONZE` / `GOLD` / `INK`）。
   - `web/js/format.js`、`web/js/ext/cityView/fmt.js`、`web/js/ext/advisors/core/fmt.js` 适配中文习惯：货币符号改为 **`¥`**，大数缩写支持 **`万` / `亿` / `万亿`**（如 `¥4.72万亿`、`2186万`），保持短小紧凑不撑破青铜铭牌。
4. **`web/js/render/snapshot.js` & `web/js/app/share.js`**：
   - 分享卡片品牌标题与水印改为 `chnciv`，并确保离屏快照包含南海诸岛附图框。
5. **纯文案汉化与本土化面板**（`web/index.html`、`web/js/main.js`、`web/js/ui/*`、`web/js/app/*`、`web/js/ext/{advisors,cityView,layers}/*`）：
   - 全量中文化 UI 标签、提示、年鉴、快捷键帮助、搜索（支持中文名 + 拼音首字母/简称搜索如 `bj`/`北京`/`京`）。
   - 仅改写 `views/military.js`（改为「兵要与雄关」视角）与 `views/culture.js`（将宗教段落改为「方言与地域文化圈」视角），其余顾问保持原结构仅做汉化与中文单位适配。

---

## 4. 15 个 `web/data/*.json` 中国版数据契约映射

完全对齐 `docs/DATA_CONTRACTS.md` v2；下表明确每个文件的中国版定义、单位与特殊约定：

### 4.1 基础世界与行政区（Phase 1）
| 文件 | 中国版内容 | 关键契约约束 |
|---|---|---|
| **`world.json`** | `grid`（25km 六边形）、`projection`（中国 Albers）、`owner`（`-1` 水体, `-2` 邻国陆地, `0..33` 34 省级索引）、`county`（`0..N-1` 约 2,840 县级索引, `-1` 无）、`elev` / `elev_max`（ETOPO/DEM 高程，米）、`water`（0陆/1海/2近海/3湖）、`relief`（0平/1丘/2山/3高山）、`cover`（严格映射至原版固定 0..11 地表 ID）、`pct`（7 类百分比）、`states`（34 省）、`counties`（~2,840 县）、`rivers`（60–80 条中国主要江河）、`inset_scs`（南海诸岛附图几何） | `cover` 12 类 ID 不得改动；邻国陆地标 `-2`；县级 `_world.county_samples` 保持每格 7 采样点供后续聚合 |
| **`states.json`** | 34 个省级行政区（按 `world.json` 顺序），含 `fips`（2位国标码）、`abbr`（单字简称）、`name`、`label: {x, y, angle, size, compact?}`、`land`（7类占比）、`energy`（Mapped MW 汇总）、经济与五维产出、人口增速、排名 `ranks`（1..34） | 34 个省级全覆盖（含港澳台，港澳台部分缺失的国内统计口径指标如实填 `null`） |
| **`counties.json`** | 约 2,840 个县级行政区（按 `world.json` `counties` 顺序，列式存储 `columns` + `rows`），完整保留原版全部列键名（`geoid`, `name`, `state`, `population`, `land_km2`, `density`, `income`, `home_value`, `poverty`, `median_age`, `foreign_born`, `bachelors`, `broadband`, `commute`, `homeownership`, `uninsured`, `forest`, `crop`, `pasture`, `developed`, `cbsa`, `cell` + `faith`, `faith_tradition`, `amenities`, `mhlth`, `loneliness`, `disasters`, `veterans`, `veterans_pct`, `armed_forces`, `armed_forces_pct`） | 保留键名以零成本兼容 `Explorer` 与全部顾问；中文语义见 4.2；对无县级统计的指标填 `null` 或注明地级分摊估算规则，严禁填假 `0` |

### 4.2 城市、五维产出、19 滤镜与城市视图（Phase 2）
- **`cities.json`**：约 **333–340 个地级及以上城市/都市圈**（4 直辖市 + 293 地级市 + 30 自治州 + 7 地区 + 3 盟 + 香港/澳门/台北/台中/高雄等），按常住人口降序排列；`id` 为 4 位/6 位市级国标码；北京标记 `"capital": true`；`counties` 为其下辖全部 6 位县级码列表；`footprint` 按原版多数采样规则生成。
  - **五维产出（Yields）映射**：
    - 🌾 `food`（粮食，单位 `workers`）：农、林、牧、渔业就业人数
    - ⚙ `production`（生产力，单位 `workers`）：制造业 + 采矿业 + 建筑业 + 电力热力燃气及水生产供应业就业人数
    - 💰 `gold`（金币，单位 `usd` 字段键保持兼容或扩展 `cny`，前端统一显示 `¥`）：地区生产总值 GDP（人民币元）
    - 🧪 `science`（科技，单位 `workers`）：信息传输软件和信息技术服务业 + 科学研究和技术服务业就业人数
    - 🎭 `culture`（文化，单位 `workers`）：文化体育和娱乐业 + 教育/传媒文创相关就业人数
  - **人口增速 `growth`**：七普（2020）至最新统计年鉴年份（如 2024/2025）常住人口同口径增长率（`growth_years: [2020, 2024]`），保留 `pop_series`、`ranks`、`peers`（人口最接近的 5 座对标城市）。
- **`nation.json`**：全国汇总、数据年份、`yields`（中文标签：粮食/生产力/金币/科技/文化）、`industries`（中国 GB/T 4754 20 门类精准映射到原版 20 个英文 key，中文显示名放值中，保证所有行业图标零修改生效）。
- **`lenses.json`（19 个县级滤镜完整映射，保持原 `id` 兼容顾问与 URL）**：

| # | 保留 `id` | 分组 `group` | 中文名 | 县级统计口径与说明 |
|---|---|---|---|---|
| 1 | `density` | `people` 人口 | 人口密度 | 七普/最新县级常住人口 ÷ 陆地面积（人/km²，`log`） |
| 2 | `income` | `prosperity` 民生 | 居民可支配收入 | 县级全体居民人均可支配收入（元/年） |
| 3 | `home` | `prosperity` 民生 | 住宅均价 | 县/地级新建或二手住宅均价（元/m²，`log`；无可靠样本县为 `null`） |
| 4 | `poverty` | `prosperity` 民生 | 城乡收入比 / 低收入占比 | 县级城镇与农村居民收入比（或农村人口/低保占比，明确写明 `higher_is: bad` 与 `note`） |
| 5 | `age` | `people` 人口 | 人口中位年龄 | 七普县级人口平均/中位年龄（岁） |
| 6 | `foreign_born` | `people` 人口 | 外来流动人口占比 | 七普县级跨省/省外流入常住人口占比（点亮长三角、珠三角、京津、疆藏） |
| 7 | `bachelors` | `knowledge` 科教 | 大学学历占比 | 七普县级大专及以上（或本科及以上）受教育人口占常住人口比例 |
| 8 | `broadband` | `knowledge` 科教 | 宽带普及率 | 固定宽带家庭普及率（省级/地级统计口径，于 `note` 标注粒度） |
| 9 | `commute` | `life` 日常生活 | 平均通勤时长 | 重点城市平均单程通勤分钟数（非监测县诚实置 `null`，于 `note` 标注覆盖城市数） |
| 10 | `homeownership` | `life` 日常生活 | 住房自有率 | 七普家庭户自有住房比例（含自建、购买商品房/保障房） |
| 11 | `uninsured` | `life` 日常生活 | 医疗床位紧缺 / 每千人床位数 | 县级每千人口医疗卫生机构床位数（或以“每千人床位”正向展示，`higher_is: good`） |
| 12 | `forest` | `land` 土地 | 森林覆盖率 | 由地表覆盖栅格直接聚合（100% 全县覆盖） |
| 13 | `farmland` | `land` 土地 | 耕地占比 | 由地表覆盖栅格直接聚合（100% 全县覆盖） |
| 14 | `developed` | `land` 土地 | 城镇建成区占比 | 由地表覆盖栅格直接聚合（100% 全县覆盖） |
| 15 | `faith` | `faith` 方言文化 | 地域文化/文保密度 | 国家级重点文保单位 + 国家级非遗项目按区域人口/面积折算的文化遗产活跃度指数（或方言区边界多样性） |
| 16 | `faith_tradition` | `faith` 方言文化 | **方言与地域文化圈** | **`format: "category"` 分类滤镜**（据《中国语言地图集》县级归属）：北方官话、中原/兰银官话、西南官话、江淮官话、吴语、粤语、闽语、客家话、湘语、赣语、晋语、徽语/平话、少数民族语言文化区（藏/维/蒙/壮等） |
| 17 | `amenities` | `life` 日常生活 | 宜居度综合指数 | `100 = 全国县级均值`，由人均预期寿命/空气质量 PM2.5/人均绿地或医疗教育可得性 z-score 合成，写明公式与 `note` |
| 18 | `disasters` | `hazards` 灾害 | 自然灾害频次 | 2000 年以来历史强震影响 + 登陆/影响台风路径 + 洪涝/地质灾害记录次数（`int`） |
| 19 | `veterans` | `people` 人口 | 少数民族人口占比 | 七普县级少数民族常住人口占比（100% 权威覆盖，与人口/边疆雄关高度呼应） |

- **`citizens.json`（城市视图市民小人）**：严格保持 5 行结构与小人数（`workforce`: 20人, `age`: 10人, `commute`: 10人 + `education` + `nativity`），最大余数法取整保证前端直接复用 `art/people.js`；其中 `nativity` 映射为 **本市户籍 / 本省外市 / 省外流入 / 港澳台及外籍**，`commute` 映射为 **私家车 / 电动两轮车 / 轨道与公交 / 步行 / 骑行与其他 / 居家**（保留原 key 或在 `groups` 中定义中文 `label` 即可零改动渲染）。
- **`districts.json`（城市视图 10 大专业区块与城市徽章）**：完全沿用原版 10 个固定 `id`（`campus`, `commercial_hub`, `industrial_zone`, `harbor`, `theater_square`, `entertainment_complex`, `aerodrome`, `government_plaza`, `encampment`, `aqueduct`），依据中国 GB/T 4754 行业就业区位商 LQ 与高校/港口/雄关数据计算，生成地道中文城市标签（如 **科创名城、金融中心、汽车之都、芯片重镇、港口名城、演艺文创之都、度假胜地、航空枢纽、首都/省会、雄关重镇、能源水电之都**）。

### 4.3 地图图层、奇观、贸易与历代雄关（Phase 3）
- **`resources.json`**：沿用原版 21 个资源 `type.id`（确保 `icons.js` 与 `sites.js` 零改动），汉化名称并填充中国真实大基地：
  - 能源（MW 阈值过滤）：核电（秦山、大亚湾、阳江、田湾、福清、红沿河、防城港等）、水电（三峡、白鹤滩、溪洛渡、乌东德、向家坝、龙滩、二滩/锦屏、龙羊峡、小浪底等）、火电、气电、风电大基地（酒泉、蒙东/蒙西、哈密、江苏/广东海上）、光伏大基地（青海塔拉滩、库布其、腾格里）、抽水蓄能（丰宁、惠州等）、大型储能、地热（羊八井）。
  - 矿产与油气：大型煤矿（神东、晋北、鄂尔多斯、准东）、铁矿（鞍本、攀西、冀东）、稀土（白云鄂博、赣南）、铜矿（德兴、玉龙、驱龙、紫金山）、金矿（胶东）、铅锌/钨钼/银/铀、主力油气田（大庆、胜利、长庆、塔里木、渤海、川渝页岩气、鄂尔多斯气田）。
- **`infrastructure.json`**（≤300 kB，首帧后即时加载）：
  - `roads`：类 0 = **国家高速公路网**（G1–G7、京沪/京港澳/沈海/连霍/沪昆/包茂等主干），类 1 = **重要国道**（G318、G219、G109、G214、G312 等）。
  - `rail`：档 0 = **高速铁路主干网（八纵八横）**，档 1 = **普速干线与高原铁路（青藏、兰新、京广、京沪、陇海、成昆等）**。
  - `ports`：中国主要沿海及内河港口（宁波舟山、上海、唐山、青岛、广州、天津、苏州、日照、深圳、连云港、大连、营口、厦门、湛江、武汉、重庆等，按年吞吐量排序）。
  - `airports`：中国主要民航机场（按民航局年旅客/货邮吞吐量排序，含鄂州花湖等专业货运枢纽，`hub: L|M|S|N`）。
- **`wonders.json`（55 座中国奇观，遵循 4 条公开规则）**：
  - `national_park`（15 座，自然奇观）：首批国家公园（三江源、大熊猫、东北虎豹、海南热带雨林、武夷山）+ 代表性世界自然遗产/5A 名山大川（张家界、九寨沟、黄山、泰山、桂林山水、长白山、喀纳斯、珠峰、神农架、玉龙雪山），大型保护区填充 `cells` 显示原版绿色斜线保护区。
  - `park_unit`（5 座，人文山水名胜）：杭州西湖、北京颐和园、承德避暑山庄、厦门鼓浪屿、台湾日月潭。
  - `research_university`（20 所，研究型大学）：按公开年度预算/科研经费排名的顶尖高校（清华、北大、浙大、上海交大、复旦、中科大、南大、华中科大、中山、哈工大、西安交大、武大、北航、川大、同济、山大、北理工、东南、香港大学、台湾大学）。
  - `landmark`（15 座，精选文明与超级工程地标）：故宫、万里长城（八达岭）、秦始皇兵马俑、敦煌莫高窟、拉萨布达拉宫、都江堰、京杭大运河、三星堆遗址、平遥古城、福建土楼、港珠澳大桥、中国天眼（FAST）、三峡大坝、酒泉/文昌航天发射场、台北101/维多利亚港。
- **`trade.json`**：中国 30–35 个经济/物流大区之间的 **40 条核心国内经贸与货运廊道**（长三角↔珠三角、京津冀↔长三角、成渝↔长三角、晋陕蒙“西煤东运”、新疆/川渝“西气东输”、长江黄金水道、西部陆海新通道、粤港澳大湾区↔华中、东北粮运南下等），路径自动沿 `infrastructure.json` 公路/铁路最短路生成。
- **`military.json`（本土化为「历代雄关与边防古迹 / 兵要地志」，保留原文件与核心键以零改动复用堡垒渲染与 `layers.js`）**：
  - **严格合规**：不涉及任何现代涉密军事设施与兵力部署；全部为公开历史遗迹、世界文化遗产与全国重点文物保护单位。
  - `components`（沿用原图标槽位并赋予中文分类）：
    - `army` → **长城雄关**（山海关、嘉峪关、居庸关、雁门关、偏头关、宁武关、娘子关、古北口、喜峰口、平型关等）
    - `marines` → **内陆险关要塞**（潼关、函谷关、武关、大散关、剑门关、夔门/白帝城、娄山关、仙霞关、梅关、镇南/友谊关等）
    - `navy` → **海防炮台与水师古迹**（虎门炮台、大沽口炮台、威海卫刘公岛、蓬莱水城、镇海口海防、胡里山炮台、赤嵌楼/安平古堡、旅顺古炮台等）
    - `air_force` → **丝路边疆古城与烽燧**（玉门关、阳关、交河故城、高昌故城、楼兰遗址、克孜尔尕哈烽燧、统万城、居延海黑水城、江孜宗山古堡等）
    - `army_guard` → **历代古战场**（牧野、长平、垓下、官渡、赤壁、淝水、钓鱼城、崖山、襄阳、台儿庄等）
    - `other` → **历代古都与兵家名城**（长安、洛阳、开封、南京、杭州、北京、成都、荆州、徐州、大同、凉州等）
  - `installations`：约 150–200 处公开历史关隘、古战场、海防要塞与边城古迹，分 `tier: "major" | "base" | "site"`。
  - `ranges`：约 10–15 条中国历史上著名的战略防线与地理走廊（明长城主带、河西走廊、秦岭蜀道、关中四塞、燕云防线、川渝抗蒙山城体系等），复用原版 `drawRestricted` 斜线底纹。
  - `states` & `national`：各省国家级历史文化名城数量、全国重点文保单位（古建筑+古遗址）数量与雄关古迹统计（供汉化改造后的「兵要与史迹顾问」渲染柱状图与榜单）。
  - `cities`：含核心雄关或历史古都的都市圈标记 `tier: "fortress" | "garrison"`，使其在城市视图中点亮「雄关要塞」区块。
- **`disasters.json`**：2000 年以来中国自然灾害记录（台风、洪涝、地震、干旱、寒潮冰雪、地质/林火），对应 `disasters` 滤镜与文化顾问灾害视图。
- **`sources.json`**：由 `pipeline/build/catalog.py` 自动汇总全部中国版 `SourceInfo` 与文件哈希、来源网址与许可协议。

---

## 5. 数据源筹备策略（防 Codex 烧 Token 协议）

1. **禁止 Codex 自行联网探索爬取散乱中文网页**。所有中国公开原始数据均应提前整理或通过确定 URL 下载到 `data/raw_cn/`（按主题分目录：`boundaries/`, `dem/`, `landcover/`, `census7/`, `econ/`, `energy/`, `transport/`, `culture/`, `history/`, `hazards/`）。
2. **推荐零 API Key 公开数据源清单**：
   - **行政底图**：阿里云 DataV.GeoAtlas（审图号体系省/市/县全套 GeoJSON，含南海诸岛）或自然资源部标准地图矢量。
   - **高程与水系**：NOAA ETOPO 2022 / Copernicus DEM（降采样至 ~2–5 km 足够 25 km 六边形采样）+ Natural Earth 1:10m 河流湖泊与邻国陆地。
   - **地表覆盖**：ESA WorldCover 10m（重采样）或 MODIS MCD12Q1 / 武汉大学 CLCD（中国 30m 土地利用），重分类到原版 0..11 类别。
   - **人口/学历/年龄/流动/住房/民族**：第七次全国人口普查分县资料（2020）+ 国家统计局/各省最新统计年鉴常住人口更新。
   - **经济/GDP/就业/收入**：国家统计局分省/分市年度数据 + 县域统计年鉴汇总 CSV。
   - **能源与矿产**：WRI Global Power Plant Database (China subset) + Global Energy Monitor 公开电厂/煤矿表 + 公开大型矿床与油气田坐标表。
   - **交通与物流**：Natural Earth 1:10m 道路铁路 + OSM 中国高铁/高速主干精简矢量 + 交通运输部港口吞吐量年报 + 民航局机场吞吐量公报。
   - **方言、奇观、历代雄关与灾害**：《中国语言地图集》县级方言归属表、国家公园/5A/高校经费公开表、国家文物局全国重点文保与历史文化名城名录 + 历代雄关古战场策划表（透明公开规则）、USGS/中国地震台网 + NOAA IBTrACS 西太台风路径 + EM-DAT。
3. **增量构建策略**：Phase 1 先只依赖 **底图 + ETOPO/DEM + 地表覆盖 + Natural Earth 水系** 即可 100% 跑通中国大地图视觉；Phase 2/3 再逐批补齐统计 CSV/JSON，每批都能独立运行 `pipeline check`。

---

## 6. 分阶段交付计划（4 个解耦 Phase）与验收标准

### Phase 1：中国骨架、合规底图、地形水系与六边形引擎
- **范围**：
  - `pipeline/core/geo.py` 升级中国 Albers + `gcj02_to_wgs84` 工具；
  - 新建中国底图/地形/地表/水系 `sources` 与 `build/world.py`、`build/states.py`、`build/counties.py` 骨架；
  - 输出首版 `world.json`（含 `projection` 与 `inset_scs`）、`states.json`（34 省骨架）、`counties.json`（~2,840 县骨架）；
  - 执行第 3.2 节的 `terrain.js`（中国地理区+青藏高原雪线）与 `map.js`（CJK 省名修复+南海附图框）两处外科手术适配。
- **自动化验收**：`uv run python -m pipeline check` 无 FAIL；`uv run python -m unittest discover -s tests` 通过。
- **视觉验收**：启动 `uv run python -m pipeline serve`，浏览器看到完整合规的中国 25 km 六边形手绘地图（青藏高原呈高寒草原+雪峰脉络、塔里木呈盆地荒漠、东北与江南田块分明、长江黄河清晰、34 省名排版自然、右下角出现《文明》风南海诸岛附图框）。

### Phase 2：城市、五维产出、19 滤镜与城市视图（市民/区块）
- **范围**：
  - 接入七普县级数据、地级市 GDP/行业就业/人口增长数据、方言区归属表；
  - 构建 `cities.json`（333+ 城市）、`nation.json`、完整 `states.json` & `counties.json`、`lenses.json`（完整 19 滤镜，含「方言与地域文化圈」分类滤镜）、`citizens.json`、`districts.json`。
- **自动化验收**：`pipeline check` 全部核心与 builder checks 通过，无把未知写 `0` 的违例；所有 19 滤镜域值与直方图刷选正常。
- **视觉验收**：北京显示首都星标，各大城市出现原版青铜铭牌与五维产出；切换「方言与地域文化圈」「人口密度」「外来流动人口」滤镜着色清晰；点开上海/深圳/成都/西安/拉萨等城市视图，市民小人与 10 类区块徽章准确呈现。

### Phase 3：能源矿产、高铁基建、55 奇观、贸易廊道、灾害与历代雄关
- **范围**：
  - 构建 `resources.json`（21 类能源/矿产）、`infrastructure.json`（高速/高铁/港口/机场）、`wonders.json`（55 座中国奇观）、`trade.json`（40 条国内货运贸易走廊）、`disasters.json`（地震/台风/洪涝等）、`military.json`（历代雄关、古战场、海防要塞、边疆古城与防线）。
- **自动化验收**：`infrastructure`/`military`/`wonders`/`trade` 单文件体积均控制在 **~300 kB 以内**；`pipeline check` 全部 builder checks 零 FAIL。
- **视觉验收**：打开地图图层开关，八纵八横高铁、高速路网、三峡/白鹤滩/白云鄂博资源图标、55 座奇观、山海关/嘉峪关/剑门关/虎门炮台堡垒图标与贸易弧线全部无缝渲染。

### Phase 4：全站中文精修、9 位顾问本土化、年鉴溯源与发布打包
- **范围**：
  - 全站 UI、标题、搜索（含中文+拼音简称）、Tooltip、快捷键帮助、年鉴（Almanac）与 9 位顾问 + Explorer 完整中文化；
  - 改造 `views/military.js` 为「兵要与雄关顾问」，改造 `views/culture.js` 宗教模块为「方言与地域文化圈」；
  - 落地中文字体栈（衬线标题配羊皮纸鎏金风）与人民币 `¥` / `万` / `亿` 格式化；
  - 生成完整 `sources.json` 与 `og-image.png`，更新 `pipeline/package.py` 输出 `chnciv.zip`。
- **自动化与视觉验收**：
  - `uv run python -m pipeline check` 零 FAIL、零意外 WARN；
  - `uv run python -m unittest discover -s tests` 100% 通过；
  - `/dev/art.html` 与主界面在桌面端/移动端视口下无中文截断、无青铜铭牌重叠、无控制台报错。
