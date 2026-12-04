"""Readers for the locally staged China data manifests."""

import csv

from ..core.paths import RAW_CN
from ..core.source import Source


class LocalSource(Source):
    files: tuple[str, ...]

    def fetch(self, force=False):
        for name in self.files:
            if not (RAW_CN / name).is_file():
                raise FileNotFoundError(RAW_CN / name)


def csv_rows(name, *, integers="", decimals=""):
    converters = {**dict.fromkeys(integers.split(), int), **dict.fromkeys(decimals.split(), float)}
    with (RAW_CN / name).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            for key, value in row.items():
                if value == "":
                    row[key] = None
                elif key in converters:
                    row[key] = converters[key](value)
            yield row
