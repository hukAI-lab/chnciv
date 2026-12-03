# AGENTS.md — chnciv 项目代理执行铁律（Codex 每次开新会话必读）

你是 **`chnciv`**（基于 Andrej Karpathy 开源 `usaciv` 改造的中国版《文明》策略地图）的工程实现代理。本项目核心目标是在**极省 Token** 的前提下，**100% 保留原版《文明》美术质感与微交互**，完成中国数据管线与本土化。

---

## 1. 必读上下文顺序（省 Token 原则）
每次开启新会话时，**禁止通读全仓库**：
1. 先读 `PROGRESS.md` 确认当前所处的 Phase 和已完成项。
2. 只读 `SPEC.md` 与 `PLAN.md` 中**当前 Phase 相关章节**。
3. 仅在需要核对字段形状时按章节查阅 `docs/DATA_CONTRACTS.md`。
4. 只读取当前 Phase 明确涉及的源码文件。

---

## 2. 技术栈红线
- **后端**：Python 3.11+ **仅限标准库**（通过 `uv run python ...` 运行），严禁引入 `pandas`/`geopandas`/`shapely`/`numpy` 等第三方包。
- **前端**：纯原生 ES Modules + HTML5 Canvas 2D，**零 npm、零构建步骤**。
- **验证门禁**：任何 Phase 宣称完成前，必须执行并通过：
  ```bash
  uv run python -m pipeline check
  uv run python -m unittest discover -s tests
  ```

---

## 3. 视觉冻结区（CRITICAL — 保护原版《文明》美术质感）

以下文件的**绘图算法、配色板、纹理着色、阴影与交互物理**视为冻结资产，**严禁重写或擅自调整风格**：
- `web/js/render/art/city.js`
- `web/js/render/art/improvements.js`
- `web/js/render/art/lod.js`
- `web/js/render/art/people.js`
- `web/js/render/art/sites.js`
- `web/js/render/art/sprites.js`
- `web/js/render/art/water.js`
- `web/js/render/overlays.js`
- `web/js/camera.js`、`web/js/color.js`、`web/js/hex.js`
- `web/css/{style,cityview,advisors}.css` 中的全部色彩变量（`--ink`, `--gold`, `--gold-bright`, `--panel`, `--panel-2` 等）与核心布局

### 仅允许的 5 处视觉层外科手术修改（详见 `SPEC.md` 第 3.2 节）
1. `web/js/render/art/terrain.js`（仅 L375–463 投影与地理区启发式、L677–679 青藏高原雪线）。
2. `web/js/render/map.js`（仅 L585–625 修复 2–3 字中文省名被当美国小州缩写的问题 + 右下角南海诸岛附图框绘制）。
3. `web/css/style.css` / `web/js/render/banners.js` / `web/js/render/map.js`（仅追加中文字体栈回退，不改配色与边框渐变）。
4. `web/js/format.js` / `ext/cityView/fmt.js` / `ext/advisors/core/fmt.js`（仅人民币 `¥` 与 `万`/`亿` 格式化适配）。
5. `web/js/render/snapshot.js`（仅分享图含南海附图框与 `chnciv` 标题/URL）。

---

## 4. 数据与地理红线
1. **统一 WGS-84**：所有输入坐标必须统一为 WGS-84。国内 GCJ-02 数据必须在 `Source.process()` 阶段经 `gcj02_to_wgs84()` 转换，严禁混用。
2. **合规完整版图**：34 个省级行政区 + ~2,840 县级区划，完整保留藏南、阿克赛钦、台湾省、港澳及南海诸岛附图框；严禁使用残缺海外简化底图。
3. **诚实缺失值**：无数据一律填 `null`，绝不写 `0` 冒充未知，绝不凭空编造统计数字。
4. **敏感内容红线**：原 `military.json` 槽位已明确本土化为**「历代雄关与边防古迹（长城关隘、古战场、海防古迹、历史名城）」**，严禁采集或生成任何现代军事设施或涉密数据。
5. **不盲目爬网**：优先读取本地 `data/raw_cn/` 与 `SPEC.md` 指定的确定公开源；如某个原始文件尚未落盘，应清晰列出缺失文件路径与字段格式并向用户报告，而不是消耗大量 Token 在网上反复试错。
6. **体积限制**：首帧后立即加载的 4 个可选图层（`infrastructure.json`、`military.json`、`wonders.json`、`trade.json`）单文件须控制在 **~300 kB 以内**。

---

## 5. 工作节奏（每 Phase 收尾必做）
1. 绝不跨 Phase 提前改动无关模块。
2. 完成当前 Phase 的代码与数据构建后，运行 `pipeline check` 和 `unittest`。
3. 更新 `PROGRESS.md` 中对应条目的完成状态与实测结果摘要。
4. 在回复中列出变更文件清单、测试输出和建议的 `git commit` 信息，然后停止等待用户人工验收与开启下一 Phase 新会话。
