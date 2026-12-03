"""Provenance of the local WGS-84 files used by the China build."""

from hashlib import file_digest

from ..core.paths import RAW_CN
from ..core.store import load_interim_payload, write_web
from ..sources import SOURCES

REQUIRES = [s.id for s in SOURCES]
PRODUCES = ["sources.json"]
RUN_LAST = True


def build() -> None:
    out = []
    for source in SOURCES:
        payload = load_interim_payload(source.id)
        files = []
        for name in payload["files"]:
            path = RAW_CN / name
            with path.open("rb") as f:
                digest = file_digest(f, "sha256").hexdigest()
            files.append({"file": "data/raw_cn/" + name, "url": source.info.homepage,
                          "retrieved": None, "sha256": digest, "bytes": path.stat().st_size})
        out.append({**source.info.to_dict(), "vintage": payload["vintage"], "files": files})
    write_web("sources.json", out)
