# chnciv 四阶段实施计划（待审核）

当前为 Phase 0。本轮只核验输入与代码入口。以下路径相对项目根目录，花括号表示同一目录下的多个文件。各阶段沿用 Python 3.11+ 标准库、原生 ES Modules 和 Canvas 2D。输出保持 `docs/DATA_CONTRACTS.md` v2 的键、类型、数组顺序及加载时机，中国语义按 `SPEC.md` §4。

## Phase 1 · 先用本地数据跑通底图

**原始文件已读通。** 以下路径均相对 `data/raw_cn/`。已解析全部 9 个 GeoJSON、整份 DEM 和地表格网。坐标系依据 `MANIFEST_PHASE1.md` 为 WGS-84，行政边界已经纠偏。只有今后明确标为 GCJ-02 的输入才在对应 `Source.process()` 中转换一次。

| 本地输入 | 实读结果与读取约定 |
|---|---|
| `boundaries/china_provinces_wgs84.geojson` | 34 个面，取 `fips,abbr,name,short_name,center`。省码为两位字符串。 |
| `boundaries/china_counties_wgs84.geojson` | 2,875 个面、2,875 个不同的 `geoid`，按 `prov_fips,city_adcode` 关联。台湾 `710000` 是 `province_unit`，保留占位层级，不解读为分县统计。 |
| `boundaries/china_cities_wgs84.geojson` | 370 个面，含 `adcode,name,prov_fips,level,center`，Phase 2 使用。370 是输入要素数，城市入选数另按统计口径确定。 |
| `boundaries/china_scs_inset_wgs84.geojson` | `sansha`、`nine_dash_line` 两个 MultiPolygon，后者名称为“南海诸岛十段线”。保留多部件几何；海南轮廓取省界。 |
| `dem/etopo1_cn_lat3_58_lon68_142_stride4.csv` | 表头 `latitude,longitude,z`，跳过第二行单位，实读 917,686 个数值三元组；高程、水深均为米。 |
| `landcover/earthenv_cn_2km.txt` | 读头部 `crs,lon0,lat0,dlon,dlat,cols,rows,legend`，从 `Band 0:` 后实读 2,640 行，每行 4,440 字符。按负 `dlat` 和文件图例采样，再映射固定 cover ID 0–11。 |
| `natural_earth/ne_50m_admin_0_countries.geojson` | 全文件 242 个要素，按主图窗口筛选，剔除 `ADM0_A3` 为 CHN/TWN/HKG/MAC 的要素。 |
| `natural_earth/ne_{10m,50m}_lakes.geojson`、`natural_earth/ne_{10m,50m}_rivers_lake_centerlines.geojson` | 10m 主用、50m 备选。全文件分别为湖 1,355/412、河 1,455/462；清单列的是窗口内数量。裁窗、去湖心线、筛 `scalerank`、合并同一河流后核验 60–80 条主干江河。 |

**附图资料缺口。** 两个面没有东沙、西沙、中沙、南沙及曾母暗沙的具名标注点。主图和附图几何可离线开工。逐项核对已获授权的标准图注记；如无对应资料，待补 `boundaries/scs_labels_wgs84.geojson`（Point，`properties.name,source`，坐标为经纬度）。不得从三沙整体质心猜测各标签位置；具名附图通过核对后再验收。

| 文件动作 | 范围 |
|---|---|
| 新建 | `pipeline/sources/cn_{boundaries,dem,landcover,natural_earth}.py`，`tests/test_cn_geography.py`（投影往返、GCJ 转换、格网方向、边界优先级、relief 临界值）。 |
| 修改 | `pipeline/core/{geo,paths}.py`（中国投影序列化与本地输入根），`pipeline/sources/__init__.py`（默认注册当期中国源），`pipeline/build/{world,states,counties}.py`（底图和同序骨架），`pipeline/build/{cities,lenses,catalog}.py`（首屏最小数据与本地来源），`pipeline/check.py`、`tests/{test_check,test_builders}.py`（六位县码、中国范围、阶段产物和依赖），`web/js/render/{art/terrain,map}.js`（下文白名单）。 |
| 复用 | `pipeline/core/{source,store,hexgrid}.py`、`pipeline/build/__init__.py`、`pipeline/__main__.py` 的发现、排序、具名 process/build 与离线入口；`tests/test_hexgrid.py` 和 `tests/fixtures/hex_cases.json` 校验前后端同一格网。 |
| 构建物 | `data/interim/_world.json`、`web/data/{world,states,counties}.json`。首屏另生成 `cities.json` 空列表、含五项产出定义的 `nation.json` 骨架、空集合的 `lenses.json` 及真实 `sources.json`。统计值缺失写 `null`。 |

1. `MapProjection` 支持 `lat1=25, lat2=47, lat0=35, lon0=105`、地球半径 6371.0088 km；将四参数及 `min_x,max_y,margin=200` 写入 world 和 interim，保证下游可反序列化。主图由北纬 17.5° 及以北的中国边界定界与采样；南海完整几何另投影至 `inset_scs`。保持 25 km、pointy-top、odd-r。先判中国省界，再判邻国；检查藏南、阿克赛钦、台港澳、海南、钓鱼岛和南海诸岛。
2. 所有格层长度均为 `rows × cols`。保留 `owner=-1/-2/0..33`、七类 `pct`、水深与湖泊、国内格七点 `county_samples`（首点为中心）。`states/counties` 与 world 索引逐行一致。对小于一格的岛屿和行政区单独核查边界、标签和统计归属。
3. 首次切换中国输出时，将旧美国可选 JSON 排除出供浏览器和检查器读取的 `web/data/`。只处理基线生成物，后续各阶段按表重新生成。现有 `main.js` 首屏必读 world/cities/nation，`check.py` 还必查 states/lenses/sources，不能只换三份骨架。用具名中国源和 builder 离线构建；保留契约检错，并为单个阶段要求的文件加存在性断言，避免空目录或旧数据通过验收。

### 精确视觉边界（Phase 1 与 Phase 4 共用）

| 位置 | 允许的改动与判据 |
|---|---|
| `pipeline/build/world.py`，`classify_relief` 及调用处 | 从格心逆投影传入青藏区域标志。依次判定：`std >= 420` 或 `mean >= 5000 && std >= 220` → PEAKS；`std >= 240` 或 **非青藏**且 `mean >= 3200` → MOUNTAINS；`std >= 85` → HILLS；其余 FLAT。用同样 4,500 m 均高的平坦高原与粗糙山脊作对照。 |
| `web/js/render/art/terrain.js:375–463` | `ALBERS/SHIPPED_PROJ/geo` 按 world.projection 反算格心经纬度，缺参数时用中国 Albers，保留合成画廊的无定位回退。`onPlateau` 取海拔 1000–2300 m、纬 34.5–39.8、经 100.5–111.5；`inGreatBasin` 取纬 36.0–46.8、经 75.0–104.5 且海拔 <3500 m；`pivotCountry` 取经度 <107.5；`fieldRegion` 仅在纬度 >42 或经度 <90 时用规整田块。 |
| 同文件 L677–679 | 青藏主体条件为 `lat < 36.5 && lon < 103.0`。两区统一 `snowy = cv === COVER.ICE ∨ rel === 3 ∨ elev > E ∨ emax > M`；青藏荒漠阈值 (E,M)=(4800,5200)，非荒漠 (4400,4900)；其余地区分别 (3400,3800)、(2800,3400)。`alpine = rel === 3 ∨ (rel === 2 ∧ emax > A)`；青藏 A=5300，其余 A=4000。 |
| `web/js/render/map.js:585–625` 及附图钩子 | L589 将 `lbl.text.length <= 3` 换成 `cells[lbl.state] < 28`；L600 将 CJK 字宽系数 0.78 改为 1.0。以四川/新疆和实际占格 <28 的小省区对照缩放、碰撞和 15px 上限。屏幕坐标在绘制末端加南海附图，桌面/移动避让小地图，共用几何供快照调用。 |
| Phase 4 排版与分享 | 仅 `web/css/style.css`、`web/js/render/{banners,map}.js` 追加 §3.2 字体栈（位于通用 serif/sans-serif 之前）。`LABEL_FONT` 定义在 `web/js/world.js`，在允许的 map.js 绘制处组合回退。三个 fmt 入口仅适配人民币和中文数量级。快照只加附图和 chnciv 标题/URL，分享文案放在 `app/share.js`。 |

**冻结核对。** 文件清单不涉及 `web/js/render/art/{city,improvements,lod,people,sites,sprites,water}.js`、`web/js/render/overlays.js`、`web/js/{camera,color,hex}.js` 的编辑。三个 CSS 文件的颜色、阴影、渐变、动画和核心布局均在冻结区。每阶段对照阶段起点用 `git diff --name-only` 核文件，再用 `git diff` 核白名单文件的具体改动。本轮没有视觉代码改动。

## Phase 2 · 城市、县级统计与城市视图

| 文件动作 | 范围 |
|---|---|
| 新建 | `pipeline/sources/cn_{census,economy,culture}.py`，`tests/test_cn_statistics.py`（行政层级、分母、缺值、同比口径及县序）。 |
| 修改 | `pipeline/build/{cities,states,counties,yields,growth,lenses,citizens,districts}.py`；`pipeline/check.py` 与 `tests/test_{county_lenses,citizens,districts,growth,gdp_fill,city_view}.py` 对齐中国口径，保留缺失值与契约回归。 |
| 复用 | `_world` 七点采样、370 个地级面、`web/js/{world,icons}.js`、`web/js/ui/lenses.js`、`web/js/ext/cityView/{model,figures,districts}.js` 的既有协议；用最大余数法分配市民。 |
| 构建物 | `web/data/{cities,nation,states,counties,lenses,citizens,districts,sources}.json`。nation 由 cities builder 同产。 |

**待备数据。** 以下为拟议交接文件名，当前本地尚无这些目录。表内路径均相对 `data/raw_cn/`。CSV 使用带表头的 UTF-8，行政码按字符串读取，空字段转 `null`。每份输入随附或登记发布者、原始 URL、许可、统计年份、单位及覆盖范围，由 catalog 记录实际用到的文件、字节数和 SHA-256。地级回填仅用于允许的指标，并在 lens.note 写出粒度、年份和算法。

| 期望路径 | 最小列 / 格式 |
|---|---|
| `census7/counties.csv` | `geoid,year,population,land_km2,median_age,inflow_pct,college_pct,homeownership_pct,minority_population`。百分比列统一 0–100 并按输出契约换算。 |
| `census7/citizen_groups.csv` | `area_code,year,row_key,group_key,count`，全国及城市五行 workforce/age/commute/education/nativity，各组人数同口径。 |
| `econ/areas.csv`、`econ/population_series.csv` | 前者 `area_code,level,year,gdp_cny,disposable_income_cny,urban_income_cny,rural_income_cny`；后者 `area_code,year,population`。覆盖全国、省、市及有发布值的县。 |
| `econ/employment.csv`、`econ/city_members.csv` | 前者 `area_code,year,gb_industry_code,workers`，支持 20 门类及区块细行业；后者 `city_id,city_name,geoid,lon,lat,seat_type`，记载市县归属与行政中心，含直辖、直管和港澳台例外。台湾占位不可重复分摊至多市。 |
| `culture/county_culture.csv` | `geoid,year,dialect_group,heritage_sites,ich_items`，县级方言分类和文保、非遗密度。 |
| `culture/living.csv`、`culture/district_evidence.csv` | 前者 `area_code,level,year,home_cny_m2,broadband_pct,commute_min,beds_per_1000,pm25,green_m2_per_person`；后者 `city_id,district_id,evidence,value,unit,year,source`，用于有出处的高校、港口、历史雄关等区块依据。 |
| `hazards/county_counts.csv` | `geoid,from_year,to_year,event_count,coverage,source`，Phase 2 灾害滤镜可用的前置汇总；缺表保留滤镜和空值，记录覆盖，Phase 3 用事件明细复核。 |

按入选表构建 333–340 个城市，输出 4/6 位市码、六位下辖县码、footprint、人口排名、5 个 peers 和北京首都星标。按 §4.2 映射行业到五维产出与原 20 个行业键，GDP 以人民币元计；增长使用 2020 至同口径末年的常住人口。保留原 19 个滤镜 ID 和全部县列；`faith_tradition` 为分类，`veterans` 为少数民族占比。市民三行小人数为 20/10/10，教育与来源保留分布。10 类区块按 LQ 及可核对证据授予；数据缺失时保留空值并标明覆盖。

## Phase 3 · 六个专题图层

| 文件动作 | 范围 |
|---|---|
| 新建 | `pipeline/sources/cn_{energy,transport,history,hazards}.py`，`tests/test_cn_layers.py`（资源类型、县级灾害去重、索引与字节预算）。 |
| 修改 | `pipeline/build/{resources,infrastructure,wonders,trade,military,disasters}.py` 及 `tests/test_{infrastructure,wonders,trade,military}.py`。在依赖明确后重建 `states,lenses,counties,districts` 的能源、灾害及区块依据。 |
| 复用 | `pipeline/build/infrastructure.py` 的相邻格连线与选址、`trade.py` 的最短路、`web/js/ext/layers/{index,layers,model}.js` 的开关和命中测试，以及原版全部资源、堡垒、保护区与交通图标。 |
| 构建物 | `web/data/{resources,infrastructure,wonders,trade,military,disasters}.json`、更新的关联统计及 `sources.json`。 |

| 期望路径（均待备） | 最小列 / 格式 |
|---|---|
| `energy/plants.csv`、`energy/minerals.csv` | 电厂 `id,name,type,lon,lat,capacity_mw,year`；矿产/油气 `id,name,type,lon,lat,value,unit,year`。原始值缺失保留空。 |
| `transport/{roads,rail}.geojson` | FeatureCollection，LineString/MultiLineString，属性 `id,name,class`。道路 0/1 对应高速/国道，铁路 0/1 对应高铁/普速。 |
| `transport/ports.csv`、`transport/airports.csv` | 共用 `id,name,lon,lat,year`；港口加 `cargo_tonnes`，民航机场加 `passengers,cargo_tonnes,hub`。 |
| `transport/zones.csv`、`transport/freight.csv` | 分区 `zone_id,zone_name,geoid`；流量 `origin_zone,dest_zone,year,mode,commodity,value_cny,tonnes`。明示货值/运量与输出单位，网络路径只作示意。 |
| `history/wonders.csv`、`history/protected_areas.geojson` | 名录 `id,name,rule,kind,lon,lat,metric,value,unit,year,source`；保护区 Polygon/MultiPolygon 以 `wonder_id` 关联，计算 `cells`。高校经费注明年度与口径。 |
| `history/sites.csv`、`history/ranges.geojson`、`history/province_totals.csv` | 仅公开历史遗存。点表 `id,name,component,tier,period,lon,lat,city_id,source`；历史防线几何以 `id,name,period,source` 标识；省级公报名录数 `fips,year,historic_cities,protected_sites,source`。 |
| `hazards/events.csv`、`hazards/affected_counties.csv` | 事件 `event_id,type,date,title,source`；影响表 `event_id,geoid,source`。台风、强震或洪涝按公开受影响县归属，同县同事件计一次；记录统计窗口和覆盖。 |

先落资源与交通，再做选址、区域归属及货运路径。保留 21 个资源 ID；55 座奇观按 15/5/20/15 四规则入选；30–35 个物流区产出 40 条国内廊道。历史层沿用 `components/installations/ranges/states/national/cities`，约 150–200 处遗迹、10–15 条防线。灾害滤镜、县列、灾害详情共用同一统计函数。四个首帧后图层各以落盘 UTF-8 文件实测 **≤300,000 字节**；先简化线、去重格链，再复核公开筛选规则。

## Phase 4 · 全站汉化与发布

| 文件动作 | 范围 |
|---|---|
| 新建 / 生成 | `tests/test_cn_release.py`（15 份静态 JSON、来源交叉引用、包内路径和品牌），重生成 `web/og-image.png`（1200×630）与根目录 `chnciv.zip`。 |
| 修改 | `web/index.html`、`web/js/main.js`、`web/js/app/{search,share,help,urlstate}.js`；`web/js/ui/{cityPanel,statePanel,infoPanel,lenses,pedia,tooltip,topbar,yieldReport}.js`；`web/js/ext/cityView/{index,screen,charts,citizens,districts,figures}.js`、`web/js/ext/layers/{index,tips}.js` 的可见文案。 |
| 修改 | `web/js/ext/advisors/index.js`、`core/{frame,view,table,lenses,scatter,charts}.js` 及 `views/{commerce,culture,economy,energy,explorer,knowledge,land,military,people,prosperity}.js`（均相对 advisors 目录）。只重组 culture 的方言文化圈与 military 的兵要与雄关两页；其余顾问及 Explorer 沿用结构。 |
| 修改 | `web/css/style.css`、`web/js/render/{map,banners,snapshot}.js` 按视觉白名单；`web/js/{format,ext/cityView/fmt,ext/advisors/core/fmt}.js` 统一 `¥/万/亿/万亿`；`pipeline/package.py` 更新站点包名、源码包链接。 |
| 复用 | `pipeline/build/catalog.py` 重建最终 `web/data/sources.json`，年鉴展示口径与来源；复用 `snapshot.renderToCanvas`、原 URL/搜索交互、`web/dev/art.html` 画廊及现有 ZIP 打包器。 |

**原始输入。** 复用前三阶段的文件及出处，无新增必需统计表。若行政名录无拼音，拟补 `data/raw_cn/culture/search_aliases.csv`（UTF-8，`area_code,pinyin,initials,aliases`），由统计 builder 将审核后的别名随地区/城市数据供搜索读取。用“北京 / bj / 京”校验同一目的地。确认分享和 OG 使用实际发布 URL。

## 每阶段验收与停止点

以下命令在各阶段实现并生成当期中国数据后，从项目根目录执行。专项回归之外，两道全量门禁每阶段均须通过。

| 阶段 | 专项 unittest | 全量 unittest | 数据门禁与人工验收 |
|---|---|---|---|
| 1 | `uv run python -m unittest discover -s tests -p "test_cn_geography.py"` | `uv run python -m unittest discover -s tests` | `uv run python -m pipeline check` 零 FAIL。用 `uv run python -m pipeline serve` 核验边界、青藏草原和雪峰、两类田块、长江黄河、大小省名及南海附图。 |
| 2 | `uv run python -m unittest discover -s tests -p "test_cn_statistics.py"` | `uv run python -m unittest discover -s tests` | `uv run python -m pipeline check` 核验五维产出、排名、样本/缺失比例和 19 个 ID。浏览器试分类/数值刷选，抽查京沪深、成都、西安、拉萨的铭牌、市民及区块。 |
| 3 | `uv run python -m unittest discover -s tests -p "test_cn_layers.py"` | `uv run python -m unittest discover -s tests` | `uv run python -m pipeline check` 六份图层齐备、builder checks 零 FAIL、四个文件分别达标。逐层开关并点击高铁、港口、资源、奇观、历史雄关、贸易路线。 |
| 4 | `uv run python -m unittest discover -s tests -p "test_cn_release.py"` | `uv run python -m unittest discover -s tests` | `uv run python -m pipeline package` 后抽查压缩包，再执行 `uv run python -m pipeline check`，零 FAIL、零意外 WARN。桌面/移动端检查主页、九顾问、Explorer、年鉴、快照与 `/dev/art.html`，确认文字、铭牌、附图与控制台。 |

各阶段通过后再记录 `PROGRESS.md` 的实测计数、体积和验收结果，停在该阶段供人工审核。Phase 0 的审核对象仅为本计划。

---

## Architect Review 审核结论（已核准放行 Phase 1）

本计划结构严谨、视觉冻结边界清晰、未修改任何现有源码，**审核通过**。Phase 1 执行时补充落实以下 3 项细节：
1. **首屏核心文件补全 `resources.json`**：`web/js/main.js` 启动前必读 7 个核心文件（`world, cities, states, nation, lenses, resources, sources`），Phase 1 除移走旧美国可选图层（`infrastructure, military, wonders, trade, citizens, districts, disasters`）外，还须同步输出一份符合契约的**空 items 骨架 `web/data/resources.json`**（保留 `types` 定义、`items: []`、对应 `summary`），避免首屏 404 或把美国电厂画到中国地图上。
2. **南海附图具名标注已补齐**：已按本计划第 20 行建议补建 `data/raw_cn/boundaries/scs_labels_wgs84.geojson`（东沙/西沙/中沙/黄岩岛/南沙/曾母暗沙 6 个 WGS-84 标注点，并已登记入 `MANIFEST_PHASE1.md`），Phase 1 可直接完成具名南海附图框渲染。
3. **Windows 单测稳定化**：上游 `tests/test_builders.py::PlanningTest::test_staleness` 在 Windows NTFS 同毫秒写入时偶发 `mtime` 抖动，可在 Phase 1 中通过显式拉开 `os.utime` 时间差使其在 Windows 稳定全绿。
