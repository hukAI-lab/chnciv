# 中华 · chnciv

从公开资料绘制的中国六边形策略地图。浏览 34 个省级行政区、339 座城市和 2,875 条县级记录，在地图、城市视图、年鉴和九位专题顾问之间交叉查阅。顶部搜索支持中文、拼音全拼、首字母和简称。

## 本地运行

使用 Python 3.11 与 uv。在项目根目录运行：

```powershell
uv run python -m pipeline serve
```

打开浏览器访问 http://127.0.0.1:8765/。发布包自带构建后的 15 份 JSON，网页可由任意静态 HTTP 服务器提供。美术画廊 `/dev/art.html` 位于源码目录（仓库或 `chnciv-source.zip` 解压后的 `web/`），不随精简公开站点目录打包。

## 数据与发布

原始资料的文件名、发布方和校验值列在年鉴与 `web/data/sources.json` 中。原始数据放在 `data/raw_cn/`，目录口径见 `PROGRESS.md` 和 `docs/DATA_CONTRACTS.md`。

```powershell
uv run python -m pipeline package
uv run python -m pipeline check
uv run python -m unittest discover -s tests
```

`chnciv.zip` 解压为 `chnciv/`，内含站点和从帮助页可下载的 `chnciv-source.zip`。已知公开部署地址时，可在打包前设置 `CHNCIV_SITE_URL` 为站点完整 URL，打包器会写入社交卡片的绝对地址。分享截图会采用浏览器当前的实际部署地址。

地图渲染器源自 Andrej Karpathy 的开源策略地图项目。原始许可与署名见 `LICENSE`。
