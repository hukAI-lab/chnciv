# CODEX_PROMPTS.md — 分阶段极省 Token 开场指令模板

> **使用方式**：
> 1. 每次进入新 Phase 前，先确保上一 Phase 已 `git commit` 且在 `PROGRESS.md` 打勾。
> 2. **务必新开一个干净的 Codex 会话**（默认使用 **GPT-6.2 Sol**；仅在遇到深层几何/渲染/测试卡壳时，单次切换 **GPT-6.2 Astra** 救火）。
> 3. 直接复制下面对应 Session 的整段 Prompt 发送即可。

---

## Session 0：只读源码出 `PLAN.md`（不修改任何代码）

```text
请先阅读项目根目录的 AGENTS.md、SPEC.md 和 PROGRESS.md。
【强制约束】：本轮为纯只读规划阶段，绝对不要修改任何现有代码文件。
请对照 SPEC.md 和 docs/DATA_CONTRACTS.md，按需查看 pipeline/、web/js/、tests/ 的关键入口文件，在项目根目录生成一份精炼、可落地的 PLAN.md：
1. 列出 Phase 1 ~ Phase 4 每个阶段具体要新建、修改和复用的文件清单；
2. 明确每个阶段需要读取哪些 data/raw_cn/ 本地文件及其期望的最小列名/格式（方便我提前准备数据）；
3. 核对并确认第 3 节「视觉冻结区」没有任何越界改动；
4. 列出每个 Phase 对应的 unittest 与 pipeline check 验收命令。
输出 PLAN.md 后直接停止，等我审核通过再进入 Phase 1。
```

---

## Session 1：Phase 1 — 中国底图、投影、地形水系与 25km 六边形

```text
请先阅读 AGENTS.md、PROGRESS.md，以及 SPEC.md 和 PLAN.md 中的 Phase 1 部分。
本会话只做 Phase 1，不要触碰 Phase 2~4 的任何文件：
1. 在 pipeline/core/geo.py 实现中国标准 Albers 等面积投影 (25, 47, 35, 105) 与 gcj02_to_wgs84() 纠偏函数，并补充单元测试；
2. 实现中国行政边界（34 省级 + ~2840 县级，统一 WGS-84，含南海诸岛）、高程 DEM、地表覆盖与主要江河湖泊的数据源和 world/states/counties 骨架 builder；
3. 生成 web/data/world.json（显式包含 projection 与 inset_scs）、states.json 骨架、counties.json 骨架；
4. 严格按 SPEC.md 第 3.2 节，仅对 web/js/render/art/terrain.js（L375-463, L677-679）和 web/js/render/map.js（L585-625 CJK省名修复 + 南海附图框绘制）做外科手术式适配，严禁改动冻结区其余美术代码；
5. 运行 uv run python -m pipeline check 与 uv run python -m unittest discover -s tests，全部通过后更新 PROGRESS.md，汇报变更清单与建议 commit 信息后停止。
如果 data/raw_cn/ 下有尚未落盘的必需文件，请先写好下载/预处理脚本或清晰列出缺失清单再汇报，不要盲目联网乱爬。
```

---

## Session 2：Phase 2 — 城市、五维产出、19 县级滤镜与城市视图

```text
请先阅读 AGENTS.md、PROGRESS.md，以及 SPEC.md 和 PLAN.md 中的 Phase 2 部分。
本会话只做 Phase 2，不要改动视觉冻结区与 Phase 3/4 前端汉化：
1. 接入 data/raw_cn/ 中的七普分县数据、地级市 GDP/行业就业/人口增速数据、方言与地域文化圈分县归属表；
2. 编写对应 pipeline/sources/ 与更新 build/{cities,states,counties,lenses,citizens,districts,growth,yields}.py；
3. 生成符合 docs/DATA_CONTRACTS.md v2 与 SPEC.md 第 4.2 节契约的 cities.json（333+ 城市，北京 capital=true）、nation.json、完整 states.json & counties.json、lenses.json（完整 19 个滤镜，含 faith_tradition 分类滤镜）、citizens.json、districts.json；
4. 严格遵守“缺失写 null、绝不写 0 冒充未知”，并在有地级回退或样本局限的滤镜中写明 note；
5. 运行 uv run python -m pipeline check 与 uv run python -m unittest discover -s tests，全部通过后更新 PROGRESS.md，汇报关键覆盖率统计与建议 commit 信息后停止。
```

---

## Session 3：Phase 3 — 能源矿产、高铁基建、55 奇观、贸易廊道、灾害与历代雄关

```text
请先阅读 AGENTS.md、PROGRESS.md，以及 SPEC.md 和 PLAN.md 中的 Phase 3 部分。
本会话只做 Phase 3，严格复用原版图层契约与 sites/improvements 渲染代码（不修改冻结区）：
1. 实现中国版 resources.json（21 类能源与矿产大基地）、infrastructure.json（八纵八横高铁 + 高速公路 + 主要港口 + 民航机场）、wonders.json（55 座中国奇观，按 4 条公开规则）、trade.json（40 条国内经贸货运廊道）、disasters.json（台风/地震/洪涝等自然灾害）；
2. 将 military.json 完整本土化为「历代雄关与边防古迹（长城雄关、内陆险关、海防炮台、丝路边城、历代古战场、战略防线）」，严禁包含任何现代涉密军事设施，保持字段兼容以零改动复用原版堡垒与斜线渲染；
3. 确保 infrastructure.json、military.json、wonders.json、trade.json 单文件体积均控制在 ~300 kB 以内；
4. 运行 uv run python -m pipeline check 与 uv run python -m unittest discover -s tests，全部通过后更新 PROGRESS.md，汇报各文件体积/数量与建议 commit 信息后停止。
```

---

## Session 4：Phase 4 — 全站中文精修、9 位顾问本土化、年鉴与打包

```text
请先阅读 AGENTS.md、PROGRESS.md，以及 SPEC.md 和 PLAN.md 中的 Phase 4 部分。
本会话完成最终汉化、排版与发布收尾，严格保护视觉冻结区配色与交互手感：
1. 汉化 web/index.html、main.js、app/{help,search,share}.js、ui/*、ext/cityView/*、ext/layers/tips.js 与全部 9 位顾问 + Explorer；其中搜索支持中文名 + 拼音首字母/省级简称；
2. 改造 web/js/ext/advisors/views/military.js 为「兵要与雄关顾问」，改造 views/culture.js 宗教区块为「方言与地域文化圈」；
3. 仅在 style.css、banners.js、map.js 追加中文字体栈（衬线配青铜羊皮纸风），并在 format.js / cityView/fmt.js / advisors/core/fmt.js 完成人民币 ¥ 与 万/亿 紧凑格式化；
4. 确认 snapshot.js 分享卡片包含南海诸岛附图框与 chnciv 标题，运行 catalog 生成最新 sources.json，更新 pipeline/package.py 输出 chnciv.zip；
5. 运行 uv run python -m pipeline check 与 uv run python -m unittest discover -s tests，确保 0 FAIL 并更新 PROGRESS.md 后停止。
```

---

## 应急救火 Prompt（仅在 Sol 卡壳时，临时切 GPT-6.2 Astra 使用）

```text
请先读 AGENTS.md 和 PROGRESS.md。我在当前 Phase 遇到了一个明确的技术阻塞，请用最小改动精准修复，不要顺带重构无关文件，也不要触碰视觉冻结区：
- 现象/报错：<粘贴完整报错或截图描述>
- 复现命令：<例如 uv run python -m pipeline check 或具体 unittest>
- 相关文件：<只列出 1-3 个相关文件路径>
修完后运行复现命令验证通过并简述根因即可停止。
```
