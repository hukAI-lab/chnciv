"""Build reproducible chnciv site and source archives for static hosting."""

from __future__ import annotations

import os
import shutil
import zipfile
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from .core.paths import ROOT, WEB

NAME = "chnciv"
SOURCE_ZIP = f"{NAME}-source.zip"

# What goes into the source zip (relative to ROOT). Downloads, caches and build output are left out: anyone can
# recreate them with `uv run python -m pipeline all`.
SOURCE_ITEMS = ["README.md", "LICENSE", "AGENTS.md", "SPEC.md", "PLAN.md", "PROGRESS.md", "pyproject.toml",
                "uv.lock", ".gitignore", "docs", "pipeline", "tests", "web"]
SKIP_NAMES = {"__pycache__", ".DS_Store"}
SKIP_SUFFIXES = {".pyc", ".part"}
# Dev-only pages (art gallery, trailer maker) ship in the source zip but not on the public site.
SITE_SKIP_DIRS = {"dev"}

ZIP_TIME = (2026, 1, 1, 0, 0, 0)
DATA_FILES = (
    "cities", "citizens", "counties", "disasters", "districts", "infrastructure", "lenses", "military",
    "nation", "resources", "sources", "states", "trade", "wonders", "world",
)


def _files(base: Path, rel_items):
    for item in rel_items:
        p = base / item
        if p.is_file():
            yield p
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and not (SKIP_NAMES & set(f.relative_to(base).parts)) and f.suffix not in SKIP_SUFFIXES:
                    yield f


def _zip(path: Path, files, base: Path, prefix: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".zip.part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(set(files), key=lambda f: f.relative_to(base).as_posix()):
            info = zipfile.ZipInfo(f"{prefix}/{f.relative_to(base).as_posix()}", ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, f.read_bytes(), compresslevel=9)
    tmp.replace(path)
    return path.stat().st_size


def cmd_package(output: Path = ROOT) -> None:
    site = output / "dist" / NAME
    required = ["index.html", "og-image.png", *(f"data/{name}.json" for name in DATA_FILES)]
    missing = [p for p in required if not (WEB / p).is_file()]
    if missing:
        raise SystemExit(f"web/ 缺少发布文件：{', '.join(missing)}")
    site_url = os.environ.get("CHNCIV_SITE_URL", "").strip().rstrip("/")
    if site_url:
        url = urlsplit(site_url)
        if url.scheme not in ("http", "https") or not url.hostname or url.username or url.query or url.fragment:
            raise SystemExit("CHNCIV_SITE_URL 须为完整的站点部署地址")
    if site.exists():
        if site.resolve() != output.resolve() / "dist" / NAME:
            raise SystemExit("dist/chnciv 指向发布目录之外")
        shutil.rmtree(site)
    site.mkdir(parents=True)

    # 1. The site: web/ without the dev pages.
    n_site = 0
    for f in _files(WEB, ["."]):
        rel = f.relative_to(WEB)
        if rel.parts[0] in SITE_SKIP_DIRS:
            continue
        dst = site / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
        n_site += 1
    if site_url:
        index = site / "index.html"
        base = escape(site_url + "/", quote=True)
        html = index.read_text(encoding="utf-8").replace('content="og-image.png"', f'content="{base}og-image.png"')
        html = html.replace('  <meta property="og:type"', f'  <link rel="canonical" href="{base}">\n'
                            f'  <meta property="og:url" content="{base}">\n  <meta property="og:type"', 1)
        index.write_text(html, encoding="utf-8", newline="\n")

    # 2. The source code, served next to the site.
    src_files = list(_files(ROOT, SOURCE_ITEMS))
    src_size = _zip(site / SOURCE_ZIP, src_files, ROOT, NAME)

    # 3. The whole site as one zip, for uploading.
    bundle = output / f"{NAME}.zip"
    site_size = _zip(bundle, _files(site, ["."]), site, NAME)
    print(f"{bundle.name}：{site_size:,} 字节，解压至 {NAME}/，含 {n_site} 个站点文件")
    print(f"  {SOURCE_ZIP}：{src_size:,} 字节，含 {len(src_files)} 个源码包文件")
