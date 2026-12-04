# chnciv 项目进度跟踪 (PROGRESS.md)

> 每次完成一个 Phase 并通过 `pipeline check` + 视觉验收后，立刻在此打勾并执行 `git commit`，然后开启全新的 Codex 会话推进下一阶段。

## 当前状态
- **活跃阶段**：全部 Phase 0–4 已完成、全量验收并发布打包（`chnciv` 1.0 收官版）。
- **基线 Commit**：Phase 1（`6b00e06`）+ 三级提示（`77c2b29`）+ Phase 2（`e9148eb`）+ Phase 3（`4c5be07`）+ Phase 4（全站汉化、顾问、排版与发布打包）均已验收提交；全部 15 份 `web/data/*.json` 就位且 `chnciv.zip` 可复现打包。

---

## 本地原始数据筹备清单（`data/raw_cn/`，不入 Git）
- [x] `data/raw_cn/boundaries/`：中国 34 省级 + 370 地级 + 2,875 县级合规标准 GeoJSON（DataV.GeoAtlas 转统一 WGS-84，含南海十段线与三沙诸岛，见 `MANIFEST_PHASE1.md`）
- [x] `data/raw_cn/dem/`：NOAA ETOPO1 Ice Surface 中国区高程与水深 CSV（`lat 3..58, lon 68..142, stride 4`，917,686 点，约 7.4 km）
- [x] `data/raw_cn/landcover/`：EarthEnv 1 km 全球地表覆盖重采样至中国区 1.85 km 纯标准库格网（4440×2640，NLCD 兼容单字符编码）
- [x] `data/raw_cn/natural_earth/`：Natural Earth `v5.1.2` 1:50m 邻国陆地 + 1:10m/1:50m 江河与湖泊 GeoJSON
- [x] `data/raw_cn/census7/`：七普分县汇总 CSV（2,875 县，含港澳 2021 普查与台湾，人口覆盖 99.76%）+ 市民构成 CSV（337 地区，7,414 行，见 `MANIFEST_PHASE2.md`）
- [x] `data/raw_cn/econ/`：339 主城市 100% 真实 GDP + 34 省与 36 城 2024 可支配收入、人口时序（928 行）、GB/T 4754 二十门类就业（61,381 行）、市县归属表（2,843 行）
- [x] `data/raw_cn/culture/`：《中国语言地图集》13 类分县方言区（2,875 县）+ 5,811 处国保 + 3,465 项国遗、`living.csv`（81 行 2024 NBS/CAUPD）、`district_evidence.csv`（159 行）、`search_aliases.csv`（373 条省市地名检索记录）
- [x] `data/raw_cn/energy/`：WRI GPPD v1.3.0 + 2024 投产核电/水电/抽蓄/储能/风光大基地（4,259 座电厂）+ 140 处大型矿区与主力油气田（完整覆盖 21/21 类资源，见 `MANIFEST_PHASE3.md`）
- [x] `data/raw_cn/transport/`：裁切版 NE 10m 路网 + 八纵八横高铁与高原干线（`roads.geojson` 3,534 段、`rail.geojson` 567 段）、40 大港口、108 民航机场（CAAC 2024）、34 省级物流区与 50 条跨省大动脉货运廊道
- [x] `data/raw_cn/history/`：55 座中国奇观（15+5+20+15）+ 20 保护区多边形 + 176 处公开历代雄关/险关/海防古炮台/丝路边城/古战场/古都 + 12 条历史防线走廊 + 34 省历史名城与国保汇总
- [x] `data/raw_cn/hazards/`：2000–2025 共 1,149 起真实自然灾害事件（905 强震 + 218 台风 + 26 重大洪涝/冰冻/山火/强对流）、11,771 条去重县级影响明细与精确同步的 `county_counts.csv`

---

## 阶段执行 Checklist

### Phase 0：只读审图出计划（Codex 只读模式，不改代码）
- [x] Codex 阅读 `AGENTS.md`、`SPEC.md` 与对应源码模块，输出 `PLAN.md`
- [x] 人工花 2 分钟核对 `PLAN.md`（确认未触碰视觉冻结区、路径合理、阶段边界清晰）
- [x] `git commit -m "docs: approve Phase 0 PLAN.md and mark Phase 1 ready"`

### Phase 1：中国底图、投影、地形水系与 25km 六边形引擎
- [x] `pipeline/core/geo.py`：中国 Albers (`25/47/35/105`) + `gcj02_to_wgs84` 工具 + 单元测试
- [x] 中国底图/DEM/地表/水系 `sources` 与 `world`/`states`/`counties` 骨架 builders
- [x] 生成 `world.json`（含 `projection` + `inset_scs`）、`states.json`（34省骨架）、`counties.json`（2,875 县骨架）
- [x] 生成首屏的 `cities.json`、`nation.json`、`lenses.json`、`resources.json` 空骨架与本地来源目录 `sources.json`，移除 7 个旧美国可选图层
- [x] `web/js/render/art/terrain.js` 外科手术（读取 `projection`、中国地理区、青藏高原雪线）
- [x] `web/js/render/map.js` 外科手术（修复 2–3 字中文省名缩放 bug + 绘制右下角南海诸岛附图框）
- [x] 验证：`uv run python -m pipeline check` + `unittest` + 浏览器实测中国地形与南海附图框
- [x] `git commit -m "feat(phase1): china projection, compliant basemap, terrain and hex grid"`

### Phase 2：333+ 城市、五维产出、19 滤镜与城市视图
- [x] 接入七普分县、经济/GDP/行业就业、方言文化圈等中国 `sources`
- [x] 生成 `cities.json`、`nation.json`、完整 `states.json` & `counties.json`
- [x] 生成 `lenses.json`（19 滤镜，含 `faith_tradition`「方言与地域文化圈」分类滤镜与 `veterans`「少数民族占比」）
- [x] 生成 `citizens.json`（市民小人）与 `districts.json`（10 类专业区块与中文城市徽章）
- [x] 验证：`uv run python -m pipeline check` + `unittest` + 浏览器抽检北京/上海/深圳/成都/拉萨城市视图与 19 滤镜
- [x] `git commit -m "feat(phase2): china cities, yields, 19 county lenses, citizens and districts"`

### Phase 3：能源矿产、高铁基建、55 奇观、贸易廊道、灾害与历代雄关
- [x] 生成 `resources.json`（21 类能源矿产、809 个图示点）
- [x] 生成 `infrastructure.json`（八纵八横高铁、高速公路、40 港及 108 个民航机场，≤300,000 字节）
- [x] 生成 `wonders.json`（55 座奇观，含全部 20 所高校和 20 处保护区格网，≤300,000 字节）
- [x] 生成 `trade.json`（34 个省级物流区、40 条国内货运廊道，≤300,000 字节）
- [x] 生成 `military.json`（176 处公开历史古迹、12 条历史防线，≤300,000 字节）
- [x] 生成 `disasters.json`（6 类、1,149 起公开灾害事件）
- [x] 联动重建 `states.json`、`counties.json`、`lenses.json`、`districts.json`、`sources.json`
- [x] 验证：`pipeline check` 43 PASS / 0 WARN / 0 FAIL，`unittest` 170 项全绿，浏览器逐项操作地图图层
- [x] 人工验收
- [x] `git commit -m "feat(phase3): resources, HSR infrastructure, wonders, trade, hazards and historic passes"`

### Phase 4：全站中文精修、9 位顾问本土化、年鉴与发布打包
- [x] 全站 UI、标题、搜索（中文+拼音简称）、Tooltip、快捷键帮助、年鉴（Almanac）中文化
- [x] 9 位顾问 + Explorer 完整中文化（重点改造 `views/military.js` → 兵要与雄关、`views/culture.js` → 方言文化圈）
- [x] 中文字体栈（衬线标题配青铜铭牌）与 `¥` / `万` / `亿` 紧凑格式化落地
- [x] `snapshot.js` 分享图含南海附图框与 `chnciv` 标识；重新生成 `sources.json` 与 `og-image.png`
- [x] 更新 `pipeline/package.py` 支持打包 `chnciv.zip`
- [x] 终验：`pipeline check` 43 PASS / 0 WARN / 0 FAIL，`unittest` 175 项全绿，主站和 `/dev/art.html` 通过桌面与移动视口检查
- [x] `git commit -m "feat(phase4): full Chinese localization, advisors, typography and release packaging"`

---

## 阶段实测记录（由 Codex 每阶段追加）
### Phase 1（2026-12-03）
- 离线读取 4 个来源的 9 个 WGS-84 文件。25 km 主图为 122 × 120 共 14,640 格，含 5,847 个国内陆地格、34 个省级区、2,875 条县级记录。80 条具名河流按 113 段折线绘制；南海附图保留十段线及 6 个具名标注。
- `world.json` 864,553 字节，`states.json` 34,731 字节，`counties.json` 553,464 字节。59 个外围格无 DEM，3 个国内格无有效地表覆盖样本，缺测量保留 `null`。25 km 主图以代表格展示钓鱼岛与澳门，同步保留原始边界的投影轮廓。
- `uv run python -m pipeline check` 得到 10 PASS、0 WARN、0 FAIL。全量 unittest 收集 184 项，183 项通过，1 项按既有条件跳过（专题统计滤镜尚未生成）。
- 1280 × 720 桌面实测首帧、省名随缩放、青藏草地与雪峰、南海附图。390 × 844 手机视口实测小地图开关，展开后与附图无重叠。
- **Architect 视觉验收与精修（已通过）**：① `world.py` `classify_relief` 要求 `PEAKS` 同步满足 `mean >= 2600`，彻底消除台湾省中高山的错误雪峰（台湾 26 格全转为青翠 `MOUNTAINS/HILLS/FLAT`）；② `map.js` 优化中文省名尺寸比例与碰撞退让，使 `河北`、`安徽`、`江西` 全部清晰现身且无重叠；③ 将右下角 `南海诸岛` 附图框升级为与左下角小地图一致的深海蓝渐变 + 鎏金双边框 + 鎏金十段线，并调精尺寸确保不遮挡台湾岛。1440×900 实拍终验 0 JS 报错、`pipeline check` 10 PASS / 0 FAIL、`unittest` 184 项全绿。


### Phase 2（2026-12-04）
- 已按清单的 SHA-256 前缀核对全部 10 份本地 CSV，使用标准库离线生成 8 份统计产物。来源目录共 8 个来源、19 个文件（含 Phase 1 的 9 个底图文件）。
- 共 339 城、34 省、2,875 县。北京为唯一首都，339 个铭牌各占一个国内陆地格；2,843 县有市县归属，32 县的 `cbsa` 为空。各市 footprint 使用七点多数规则并包含本城锚点。与 `77c2b29` 比对，县级 `city` 字段及三级 Tooltip 保持原样。
- 339/339 城有 GDP。按 CSV 的年份，2015 年 4 城、2021 年 217 城、2023 年 4 城、2024 年 114 城。市级收入覆盖 36 城，其中南宁、海口的记录标为 2021 年，其余 34 城标为 2024 年。县级优先采用市级收入，缺测回退至 2024 年省级记录；城乡收入比使用同一地区、同一行的城镇收入除以农村收入。
- 五维产出按粮食、生产力、金币、科技、文化分别覆盖 337、336、339、337、339 城。就业门类缺项保留空值，批零合计只计一次，市县同码的 79 条相同就业观测去重。人口增长为同一地区时序的复合年均率，90 城采用 2020–2024，249 城采用 2010–2020。
- 县级人口与密度覆盖 2,868/2,875（99.76%），地图人口守恒比 100.00%。少数民族占比覆盖 2,842 县，县级方言 13 类及灾害频次均覆盖全部 2,875 县。1,305 县记录至少一次强震或热带气旋影响。收入、房价、宽带覆盖 2,848 县，床位及宜居指数覆盖 2,874 县。县级地表占比覆盖 2,873 县，西沙区、南沙区缺有效陆地观测，保留空值。
- 通勤时长仅覆盖中规院监测的 45 城、505 县，主图 354/5,847 个国内格有值。门禁逐格检查通勤值与所属县一致，将这一采样限制记为 NOTE。其余县级数值滤镜在本省内做人口加权，主县缺测留空。港澳格的收入与少数民族占比为空，每千人床位分别采用 CSV 的 4.89、2.59。
- 336 城有市民构成，港澳台留空。七普缺分市通勤方式，所有城市该行均为空。就业与年龄行按最大余数法分配 20/10 个小人。来源地中的港澳台及外籍未单列，计数和占比保留空值。10 类专业区均有授予，207 城获得徽章，159 条逐市公开依据可回查；仅有历史、港口等事实依据时，相关就业人数与区位商留空。
- `uv run python -m pipeline check` 得到 35 PASS、0 WARN、0 FAIL；`uv run python -m unittest discover -s tests` 运行 181 项，全部通过。浏览器抽检北京、上海、深圳、成都、西安、拉萨城市视图，北京显示首都星标。逐一操作 18 个数值滤镜与 1 个分类滤镜，均有刷选反馈，抽检时控制台无 JS 错误。界面原有英文文案、美元显示及累计增长措辞归入 Phase 4。
- **Architect 视觉验收与精修（已通过）**：① 拆分 `lenses.py` 中重复的 `description`/`note` 字段，并精简 3 个滤镜标题（`可支配收入`、`医疗床位数`、`方言文化圈`），消除图例重复与卡片省略号截断；② 修复 `web/js/app/search.js` 仅保留 ASCII 导致无法搜中文地名的正则问题（改为 Unicode `\p{L}\p{N}`），支持直接搜 `北京`/`深圳`/`香港`/`粤`；③ 优化 `districts.py` `badge_for()` 排序：首都北京保持 `首都`，其余城市优先展示主导行业专业区（深圳/苏州/广州/宁波→`工业重镇`，香港→`金融中心`，澳门→`文体名城`，上海/杭州/成都/武汉/西安/南京→`科教名城`），无达标行业区时回退地标/行政中心；④ `yields.py` 为港澳台启用已披露门类就业合计（香港 `3,669,000`、澳门 `376,000`、台湾 `11,590,000`），同时保持五维产出公式与 `check.py` 严格一致。重建并终验 `pipeline check` 35 PASS / 0 WARN / 0 FAIL、`unittest` 181 项全绿、浏览器实拍 4 项修复全通过且 0 JS 报错。

### Phase 3（2026-12-04）

- 16 份 WGS-84 本地专题文件均与清单 SHA-256 前缀一致。标准库离线构建，来源目录合计 11 个来源、34 个文件。
- 4,259 座原始电厂按单站及同格阈值筛选，140 处矿产油气点全部参与入图，合计 21 类 809 点。两处离岸油气田绘于最近国内陆地格，油气田面积汇总留空。33 个省级行政区有图示装机，澳门无入图装机，保留空值。
- 2,944 条道路格链中 2,112 条为高速，1,304 条铁路格链中 634 条为高铁。港口 40 个、机场 108 个。货运 40 条中 37 条完全沿道路或铁路格链，3 条在断网处以国内陆地或水域格补接，路径仅作示意。
- 55 座奇观按 15/5/20/15 全量入图。20 处保护区均有覆盖格，小于单格的范围用边界点所在格表示。历史层使用 176 处公开遗迹、12 条历史防线，117 个有明确遗迹关联的城市同步区块等级。保留 Phase 2 的 159 条区块依据和全部已授予的城市徽章，广州增加第六项雄关古迹。
- 1,149 起事件覆盖 11,771 个唯一事件县对，1,836 县至少受影响一次。全部 2,875 县与原表逐县对账，灾害滤镜按主县展示同一计数。缺少可比的逐事件分省损失金额，相关值留空。
- 实测 UTF-8 字节数：`resources.json` 222,267，`infrastructure.json` 217,304，`wonders.json` 28,097，`trade.json` 42,539，`military.json` 97,115，`disasters.json` 441,254，`states.json` 53,457，`counties.json` 831,772，`lenses.json` 1,536,871，`districts.json` 751,107，`sources.json` 13,548。
- `uv run python -m pipeline check` 43 PASS / 0 WARN / 0 FAIL，`uv run python -m unittest discover -s tests` 170 项全绿。浏览器逐项操作六个地图图层开关、资源开关和灾害滤镜，抽检交通线、历史防线底纹、遗迹及货运弧线，控制台 0 错误。复用原有绘制代码，地图数据适配和专题提示采用本地口径。冻结美术、Phase 4 界面汉化及 `uv.lock` 无变更。
- **Architect 视觉验收与精修（已通过）**：① 优化 `trade.py` 省级物流区锚点排序为 GDP 优先（其次常住人口），使新疆锚定乌鲁木齐（替代喀什）、山东锚定青岛（替代临沂）、内蒙古锚定鄂尔多斯、辽宁锚定大连，40 条贸易弧线更贴合经济大动脉（`trade.json` 42,722 字节）；② 精修 `web/js/ext/layers/tips.js` 专题悬浮提示：货运走廊与港口以 `¥1.12万亿 · 1.38亿吨` 紧凑中文单位展示（替代 13 位原始整型），奇观地标建成年份与高校预算分别以 `公元 366 年建 · 1987 年列入名录` / `年度预算 ¥385.7亿` 清晰呈现。重建并终验 `pipeline check` 43 PASS / 0 WARN / 0 FAIL、`unittest` 170 项全绿，1440×900 浏览器实拍全部 15 份 JSON HTTP 200、0 JS 报错。

### Phase 4（2026-12-04）

- 保留 15 份静态 JSON。`cities.json` 和 `states.json` 增加来自本地校订表的 339 城、34 省级行政区别名。`sources.json` 记录 11 个来源、35 个文件。浏览器验证北京／bj／beijing／京、厦门／xm、重庆／cq、香港／hk；在搜索框按 Enter 可打开对应城市。
- 兵要与雄关顾问展示 6 类、176 处公开遗迹、12 条历史防线和省级名录。文化顾问联动 13 类方言文化圈，列出 55 座奇观及 2000–2025 年 1,149 起自然灾害。Explorer 按中国字段口径展示城乡收入比、外来流动人口、少数民族构成和历史古迹。
- 桌面 1440×900、移动 390×844 实测主页、城市视图、九顾问、Explorer、帮助与年鉴。检查地图图层菜单、遗迹筛选定位、手机小地图、分享下载、美术画廊与宣传片预览。控制台 0 报错、HTTP 0 失败。经可视检查，下载图及 1200×630 OG 图均有右下角南海诸岛附图与 chnciv 品牌。
- `uv run python -m pipeline package` 生成约 10.41 MB 的 `chnciv.zip`，内含 92 个站点文件与约 7.89 MB 的嵌套源码包。浏览器分享水印采用当前访问地址；正式部署地址通过打包环境变量 `CHNCIV_SITE_URL` 写入社交元数据。
- `uv run python -m pipeline check` 实测 43 PASS / 0 WARN / 0 FAIL。`uv run python -m unittest discover -s tests` 实测 175 项全绿，新增发布专项 5 项。冻结绘图模块、CSS 配色和核心布局通过差异核对。
- **Architect 终验与精修（已通过）**：① 复核视觉冻结区 100% 零越界、Python 纯标准库无第三方依赖、`web/og-image.png`（1200×630）与 1600×900 分享图均含清晰南海诸岛附图与 `中华 · chnciv` 标识；② 实机浏览器全链路抽检（桌面 1440×900、移动 390×844、拼音简称搜索、城市视图、兵要与雄关/文化/经济/人口/能源/商贸/探索者顾问、年鉴、帮助、分享下载、`/dev/art.html`）全程 0 JS 报错、全部 15 份 JSON HTTP 200；③ 修复实测发现的 5 处细节残余英文与格式：`web/js/ui/infoPanel.js`（`since`→年份区间）、`web/js/ext/cityView/citizens.js`（汉化 ACS 脚注为七普口径）、`web/js/ext/cityView/screen.js`（清理 `Population`/`Member counties`/`of`/`Yields`/`个入图地点s` 五处残余）、`web/js/ext/advisors/views/culture.js`（为 4 座地标指标补全 `km`/`m`/`MW` 单位）、`web/js/ext/advisors/views/explorer.js`（`"250K+"`→`"25 万人以上"`）；④ 重新执行 `pipeline package`、`pipeline check`（43 PASS / 0 WARN / 0 FAIL）与 `unittest`（175 项全绿），全部通过并提交收官。
- **地标落位与中心城区多区县覆盖优化（2026-12-04，方案 1A+1B+2A）**：
  - **方案 1A+1B（地标真位与同城高校群聚合）**：改造 `web/js/ext/layers/model.js`、`layers.js`、`tips.js`——奇观与历史古迹不再被 `metroSpill` 和铭牌留白粗暴甩出真实格（故宫与北京古都稳坐北京主城格，颐和园与海淀高校群同驻北京西侧海淀格，八达岭与居庸关独立保留在延庆山地格，彻底消除“清华甩去廊坊、故宫/北航甩去城东”错位）；12 km 内/同格研究型高校自动聚合成高校群（`清华·北大等4校`、`上海交大·同济·复旦`、`东南·南大`、`武大·华中科大`），悬停完整列出各校排名与预算；港口/机场外移施加 ±75° 真实方位角硬约束与同省优先；铭牌图层提升至 `z=82`（高于资源图标 `z=80`）、增加防碰撞上方回退与超长括号后缀精简，修复 `layers.js` 漏翻的 `'s city hex`。
  - **方案 2A（格内多区县覆盖 `cell_counties`）**：在 `pipeline/build/world.py` 中为 `world.json` 新增稀疏字段 `cell_counties`（仅 733 格、约 15.8 kB，将县级覆盖率从 68.9% 提升至 **99.90%（2,872/2,875）**），升级 `web/js/ui/tooltip.js` 展示主城格及多区格涵盖的全部区县（武汉主城格清晰列出江岸/江汉/硚口/汉阳/武昌/东西湖/蔡甸，东格列出青山/洪山/江夏；北京主城格列出东城/朝阳/通州/顺义，海淀格列出石景山/海淀/门头沟/昌平）；同步在 `web/js/main.js` 与 `pipeline/__main__.py` 修复数据 JSON 缓存校验。新增 `test_cell_counties_urban_coverage`，终验 `pipeline check` 43 PASS / 0 WARN / 0 FAIL、`unittest` 176 项全绿、浏览器实测北京与武汉全程 0 报错。
- **六维全量体检与批次 A 根治精修（2026-12-04）**：
  - **P0-1 实体精准省市归属**：升级 `pipeline/build/_cn_layers.py` 的 `Locator`，按原始点位精准查询县／省多边形并优先采用名录 `city_id`，同步微调九江港南岸坐标；彻底修复省／市界处 11 处历史古迹（安阳殷墟→豫、深圳南头古城→粤、古北口/司马台→京、潼关→陕等）、10 座港口（深圳港→粤/深圳、苏州港→苏/苏州、九江港→赣/九江等）、14 座机场（`SZX`→深圳、`PKX`→北京、`ZUH`→珠海、`XUZ`→徐州等）及香港城市视图误归深圳电厂的归属串位。
  - **P0-2/P0-3/P1-1/P1-2 数据修正与湖名机场汉化**：钓鱼岛 3 个代表陆地格若无正海拔样本则留空 `null`（消除 `-1,228 m` 负海拔山地）；更新 4 城 2015 年与 4 城 2023 年 GDP 至 2024 年官方统计公报（339 城 GDP 年份全面收敛至 2021–2024）；为全部 58 个湖泊格补齐简体中文湖名 `lake_names`（含补名 `扎日南木错`）并取消内陆湖泊海深格式（太湖清晰显示 `湖泊 · 太湖`）；全量汉化 22 座英文机场名。
  - **P0-4/P1-3/P2 文案与排版精修**：修复探索者 `Size`→`气泡大小`、商贸顾问港口规则泄漏 `cargo_tonnes`、商贸港口气泡图例档位重叠（调至 1亿/10亿吨）、城市视图重复 `，人民币当年价`／双句号 `。。`／`and its peers`／紧凑卡片金额折行及顾问页脚 `, `；在年鉴补充大陆 2024 全国口径与港澳台全口径说明、台湾省级单元标注及 WRI GPPD 电厂原名说明。新增 `test_audit_batch_a_fixes`，终验 `pipeline check` 43 PASS / 0 WARN / 0 FAIL、`unittest` 177 项全绿、浏览器实测全程 0 报错。
- **独立复核（Second Pair of Eyes）全量 23 项修复（2026-12-04）**：
  - **P0 数据与口径根治**：`nation.json` 新增 `gdp_by_year`（2021/2024）实现城市“占全国 GDP”同年同口径对比（港澳台不计入大陆分母）、儋州更新为 2024 正式公报 `¥1,012.72 亿`；市民教育分母由误沿用美国的“25 岁及以上”修正为七普真实的“6 岁及以上”并补充县表汇总与公报口径说明；人口顾问城市增长图例准确注明多区间（重点城 2020–2024、余城 2010–2020）；科教顾问宽带直方图改为按实测值域动态分箱（`35%–60%`，消除 1,784 县下溢夹入首柱）；国土顾问纳入全部 748 个裸地格与 6 个冰雪格（`其他` 修正为 26%、`林地` 22%）；货运廊道 `Z31→Z11` 与 `Z11→Z44` 改为多式联运且 `modes` 诚实留空（消除单条线超全国民航货量）；`G15 沈海高速` 截断于琼州海峡两岸码头（不画跨海实体高速）；`金山岭长城` 归正至河北承德滦平（`130800/130824`）；离岸油气田（如南海东部油田）绘图吸附与行政归属解耦（`cbsa=null`，不再归入香港城市视图）。
  - **P1/P2 交互、移动端与文档闭环**：6 个省级回退滤镜在手机可见 `.note` 明确标注取值层级与年份；`sizeLegend` 改为按实际文字宽度动态排版（桌面与 `390×844` 零重叠）；城市视图人口折线按真实年份比例排布；`tooltip.js` 仅对直辖市/港澳台去重，恢复 `吉林 · 吉林市 · 舒兰市`；6 处单格保护区恢复绿色底纹（`cells.length >= 1`）；移动端探索者指标弹层按视口防溢出（不动冻结 `advisors.css`）；经济顾问隐藏零数据失业率设色选项；恢复城市快览 `城市区块 ›` 入口与汉化 `打开城市视图` 提示、修复能源顾问句号与油气田单位 `平方公里`；修复顾问标签栏 `"住宅"`→`"Home"` 快捷键；同步 `SPEC.md` 省名描边说明、`README.md` 画廊路径说明及 `MANIFEST_PHASE2/3.md` 最新哈希。终验 `pipeline check` 43 PASS / 0 WARN / 0 FAIL、`unittest` 177 项全绿、桌面 `1440×900` 与移动 `390×844` 浏览器实测全程 **0 报错**。
