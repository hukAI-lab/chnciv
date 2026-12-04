# CODEX_PROMPTS.md — 分阶段高质量开发开场指令模板

> **质量优先版使用方式**：
> 1. 每个 Phase 开始前，先确认该 Phase 对应的本地真实数据已落盘到 `data/raw_cn/`（见 `data/raw_cn/MANIFEST_PHASE*.md`），且上一 Phase 已验收并 `git commit`。
> 2. **务必新开一个干净的 Codex 会话**，按下方每个 Session 标注的 **推荐模型与推理强度** 设置（在 Codex 输入框打 `/model` 即可随时切换模型和推理强度）。
> 3. 直接复制对应 Session 的整段 Prompt 发送；若 Sol 连续 2 轮修不好同一报错，立即 `/model` 切 **GPT-6.2 Astra (High / Extra High)** 救火。

---

## Session 0：只读源码出 `PLAN.md`（不修改任何代码）
- **推荐模型**：`GPT-6.2 Astra` ｜ **推理强度**：`High`

```text
请先阅读项目根目录的 AGENTS.md、SPEC.md、PROGRESS.md，以及 data/raw_cn/MANIFEST_PHASE1.md（如已存在）。
【强制约束】：本轮为纯只读规划阶段，绝对不要修改任何现有代码文件。
请对照 SPEC.md 和 docs/DATA_CONTRACTS.md，按需查看 pipeline/、web/js/、tests/ 的关键入口文件，在项目根目录生成一份精炼、可落地的 PLAN.md：
1. 列出 Phase 1 ~ Phase 4 每个阶段具体要新建、修改和复用的文件清单；
2. 对照 data/raw_cn/MANIFEST_PHASE1.md 确认 Phase 1 本地原始文件可直接读取，并列出 Phase 2 ~ Phase 4 期望的 data/raw_cn/ 文件路径与最小列名/格式；
3. 核对并确认第 3 节「视觉冻结区」没有任何越界改动，同时包含 SPEC.md 中青藏高原 relief/雪线与 CJK 省名的精确修复点；
4. 列出每个 Phase 对应的 unittest 与 pipeline check 验收命令。
输出 PLAN.md 后直接停止，等我审核通过再进入 Phase 1。
```

---

## Session 1：Phase 1 — 中国底图、投影、地形水系与 25km 六边形
- **推荐模型**：`GPT-6.2 Sol`（若遇复杂几何或雪线渲染卡点 2 轮未解，`/model` 切 `Astra High`）｜ **推理强度**：`High`

```text
请先阅读 AGENTS.md、PROGRESS.md、data/raw_cn/MANIFEST_PHASE1.md，以及 SPEC.md 和 PLAN.md 中的 Phase 1 部分。
本会话只做 Phase 1，不要触碰 Phase 2~4 的任何文件：
1. 在 pipeline/core/geo.py 实现中国标准 Albers 等面积投影 (25, 47, 35, 105) 与 gcj02_to_wgs84() 纠偏函数，并补充单元测试；
2. 直接读取 data/raw_cn/ 中已落盘的 Phase 1 真实数据（见 MANIFEST_PHASE1.md），实现中国行政边界（34 省级 + ~2840 县级，统一 WGS-84，含南海诸岛）、高程 DEM、地表覆盖与主要江河湖泊的数据源和 world/states/counties 骨架 builder；注意按 SPEC.md 修正 world.py 的 classify_relief 防止青藏高原平坦草原被误标为高山雪峰；
3. 生成 web/data/world.json（显式包含 projection 与 inset_scs）、states.json 骨架、counties.json 骨架；
4. 严格按 SPEC.md 第 3.2 节，仅对 web/js/render/art/terrain.js（L375-463, L677-679）和 web/js/render/map.js（L585-625 CJK省名修复 + 南海附图框绘制）做外科手术式适配，严禁改动冻结区其余美术代码；
5. 运行 uv run python -m pipeline check 与 uv run python -m unittest discover -s tests，全部通过后更新 PROGRESS.md，汇报变更清单与建议 commit 信息后停止。
```

---

## Session 2：Phase 2 — 城市、五维产出、19 县级滤镜与城市视图
- **推荐模型**：`GPT-6.2 Sol` ｜ **推理强度**：`High`

```text
请先阅读 AGENTS.md、PROGRESS.md、data/raw_cn/MANIFEST_PHASE2.md，以及 SPEC.md 和 PLAN.md 中的 Phase 2 部分。
本会话只做 Phase 2，不要改动视觉冻结区与 Phase 3/4 前端汉化，也不要回退 commit 77c2b29 的三级悬浮 Tooltip（world.json["counties"] 中的 city 字段与 tooltip.js）：
1. 严格按 data/raw_cn/MANIFEST_PHASE2.md 中的 10 份本地 CSV（census7/、econ/、culture/、hazards/county_counts.csv），仅用 Python 标准库编写 pipeline/sources/cn_{census,economy,culture}.py（及灾害前置读取）；
2. 更新 pipeline/build/{cities,states,counties,lenses,citizens,districts,growth,yields}.py 与 pipeline/check.py（对齐中国口径，对诚实稀疏的 45 城通勤等滤镜做好合理检验与说明）；
3. 生成符合 docs/DATA_CONTRACTS.md v2 与 SPEC.md 第 4.2 节契约的 cities.json（339 城，北京 capital=true）、nation.json、完整 states.json & counties.json、lenses.json（完整 19 个滤镜，含 13 类 faith_tradition 方言文化圈分类滤镜与 veterans 少数民族占比）、citizens.json、districts.json 与更新的 sources.json；
4. 严格遵守“缺失写 null、绝不写 0 冒充未知”，百分比滤镜统一转 [0, 1]，并在有地级/省级回退或样本局限的滤镜中写明 note；
5. 新增 tests/test_cn_statistics.py 并同步对齐既有统计回归测试，运行 uv run python -m pipeline check 与 uv run python -m unittest discover -s tests，全部通过后更新 PROGRESS.md，汇报关键覆盖率统计与建议 commit 信息后停止。
```

---

## Session 3：Phase 3 — 能源矿产、高铁基建、55 奇观、贸易廊道、灾害与历代雄关
- **推荐模型**：`GPT-6.2 Sol` ｜ **推理强度**：`High`

```text
请先阅读 AGENTS.md、PROGRESS.md、data/raw_cn/MANIFEST_PHASE3.md，以及 SPEC.md 和 PLAN.md 中的 Phase 3 部分。
本会话只做 Phase 3，严格保护视觉冻结区，不要改动 Phase 4 前端汉化，也不要回退 Phase 1/2 已完成的精修：
1. 严格按 data/raw_cn/MANIFEST_PHASE3.md 中的 16 份本地文件（energy/、transport/、history/、hazards/），仅用 Python 标准库编写 pipeline/sources/cn_{energy,transport,history,hazards}.py；
2. 更新 pipeline/build/{resources,infrastructure,wonders,trade,military,disasters}.py，实现中国版 resources.json（全部 21 类能源矿产）、infrastructure.json（八纵八横高铁 + 高速公路 + 40 港口 + 108 机场）、wonders.json（全部 55 座中国奇观及 20 保护区格网，勿用 PER_METRO=2 裁掉 20 所大学）、trade.json（34 省级分区 Top 40 国内货运廊道）、disasters.json（1,149 起真实灾害事件，与 lenses/counties 共用同一去重计数函数）；
3. 将 military.json 完整本土化为「历代雄关与边防古迹（长城雄关、内陆险关、海防古炮台、丝路边城、历代古战场、历代古都与 12 条历史防线）」，严禁包含任何现代涉密军事设施或文案，保留原字段键以零改动复用堡垒与斜线渲染；
4. 联动重建 states.json（能源装机汇总）、counties.json、lenses.json、districts.json 与 sources.json；严格确保 infrastructure.json、military.json、wonders.json、trade.json 单文件 UTF-8 体积均 ≤ 300,000 字节；
5. 新增 tests/test_cn_layers.py（验证 21 类资源、55 奇观、历史雄关非涉密、灾害去重一致及 4 文件 ≤ 300 kB 硬上限）并同步既有图层测试，运行 uv run python -m pipeline check 与 uv run python -m unittest discover -s tests，全部通过后更新 PROGRESS.md，汇报各文件体积/数量与建议 commit 信息后停止。
```

---

## Session 4：Phase 4 — 全站中文精修、9 位顾问本土化、年鉴与发布打包
- **推荐模型**：`GPT-6.2 Sol` ｜ **推理强度**：`High`

```text
请先阅读 AGENTS.md、PROGRESS.md，以及 SPEC.md 和 PLAN.md 中的 Phase 4 部分。
本会话完成最终全站汉化、排版与发布打包，严禁改动视觉冻结区（art/city,improvements,lod,people,sites,sprites,water.js、overlays.js、camera/color/hex.js 及 CSS 色彩变量），严禁回退 Phase 1–3 已完成的精修：
1. 全面中文化所有可见 UI，彻底清零残留美国文案（包括 index.html 标题、顶部 UNITED STATES → 中华/中国、搜索占位符、Map 图层菜单 Roads/Railroads/Ports/Military/Wonders/Trade、快捷键帮助、年鉴 Almanac、City View 中的 US 均值/BORN ABROAD/BLS QCEW/U.S. GDP、以及全部 9 位顾问 + Explorer 中的 FEMA/NOAA/U.S. Religion Census/CDC PLACES/NPS 等残留英文）；
2. 重点本土化改造两页顾问：web/js/ext/advisors/views/military.js → 「兵要与雄关顾问」（展示 6 类公开历史遗迹、12 条历史防线、各省国家历史文化名城与国保数，零现代军事表述）；web/js/ext/advisors/views/culture.js → 宗教区块改为「方言与地域文化圈」（13 类方言文化圈）+ 中国自然灾害与 55 奇观统计；
3. 接入已落盘的 data/raw_cn/culture/search_aliases.csv（373 条：34 省 + 339 城，含多音字精校拼音/首字母/别名），使搜索同时支持中文、拼音全拼、首字母与简称（验证 北京 / bj / beijing / 京、厦门 / xm、重庆 / cq、香港 / hk 等）；
4. 严格按视觉白名单，仅在 web/css/style.css、web/js/render/banners.js、web/js/render/map.js 追加中文字体栈（衬线配青铜羊皮纸风），并在 web/js/format.js、ext/cityView/fmt.js、ext/advisors/core/fmt.js 完成人民币 ¥ 与 万/亿/万亿 紧凑格式化；
5. 确认 web/js/render/snapshot.js 与 share.js 的分享快照含右下角南海诸岛附图框与 chnciv 品牌；更新 pipeline/package.py 打包根目录 chnciv.zip，生成 web/og-image.png（1200×630）与最新 sources.json；
6. 新增 tests/test_cn_release.py（校验 15 份静态 JSON、来源交叉引用、chnciv.zip 结构与零美国品牌残留），运行 uv run python -m pipeline package、uv run python -m pipeline check 与 uv run python -m unittest discover -s tests，全部通过后更新 PROGRESS.md，汇报打包体积、测试结果与建议 commit 信息后停止。
```

---

## 应急救火 Prompt（Sol 连续 2 轮未解时，`/model` 切 `GPT-6.2 Astra` + `High / Extra High`）

```text
请先读 AGENTS.md 和 PROGRESS.md。我在当前 Phase 遇到了一个明确的技术阻塞，不要继续试错，请先深度分析根因，再用最小改动精准修复，绝不重构无关文件，绝不触碰视觉冻结区：
- 现象/报错：<粘贴完整报错或截图描述>
- 复现命令：<例如 uv run python -m pipeline check 或具体 unittest>
- 相关文件：<只列出 1-3 个相关文件路径>
修完后运行复现命令验证通过并简述根因即可停止。
```
