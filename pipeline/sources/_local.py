"""An input listed in data/raw_cn/MANIFEST_PHASE1.md, already in WGS-84."""

from ..core.paths import RAW_CN
from ..core.source import Source


class LocalSource(Source):
    files: tuple[str, ...]

    def fetch(self, force=False):
        for name in self.files:
            if not (RAW_CN / name).is_file():
                raise FileNotFoundError(RAW_CN / name)
