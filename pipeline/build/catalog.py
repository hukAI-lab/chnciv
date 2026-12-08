"""Provenance of the local WGS-84 files used by the China build."""

from hashlib import file_digest

from ..core.paths import RAW_CN
from ..core.store import load_interim_payload, write_web
from ..sources import SOURCES

REQUIRES = [s.id for s in SOURCES]
PRODUCES = ["sources.json"]
RUN_LAST = True

FILE_PROVENANCE = {
    "econ/areas.csv": ("https://www.stats.gov.cn/sj/zxfb/202602/t20260228_1962662.html", "2026-12-07"),
    "econ/population_series.csv": ("https://www.stats.gov.cn/sj/zxfb/202602/t20260228_1962662.html", "2026-12-07"),
    "econ/hmt_gdp_fx.csv": ("https://www.censtatd.gov.hk/en/web_table.html?id=340-46001", "2026-12-07"),
    "econ/county_income.csv": ("https://tjj.beijing.gov.cn/", "2026-12-08"),
    "census7/counties.csv": ("https://www.stats.gov.cn/sj/pcsj/rkpc/7rp/zk/indexch.htm", "2026-12-08"),
    "census7/citizen_groups.csv": ("https://www.stats.gov.cn/sj/pcsj/rkpc/7rp/zk/indexch.htm", "2026-12-07"),
}


def build() -> None:
    out = []
    for source in SOURCES:
        payload = load_interim_payload(source.id)
        files = []
        for name in payload["files"]:
            path = RAW_CN / name
            with path.open("rb") as f:
                digest = file_digest(f, "sha256").hexdigest()
            url, retrieved = FILE_PROVENANCE.get(name, (source.info.homepage, None))
            files.append({"file": "data/raw_cn/" + name, "url": url,
                          "retrieved": retrieved, "sha256": digest, "bytes": path.stat().st_size})
        out.append({**source.info.to_dict(), "vintage": payload["vintage"], "files": files})
    write_web("sources.json", out)
