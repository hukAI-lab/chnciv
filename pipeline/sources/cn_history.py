"""Curated wonders, protected areas and publicly documented historic sites."""

from ..core.geo import geojson_rings, load_geojson
from ..core.paths import RAW_CN
from ..core.source import SourceInfo
from ._local import LocalSource, csv_rows


def areas(path):
    return [{**{k: v if v != "" else None for k, v in f["properties"].items()},
             "rings": geojson_rings(f["geometry"])} for f in load_geojson(RAW_CN / path)]


class History(LocalSource):
    files = tuple("history/" + f for f in (
        "wonders.csv", "protected_areas.geojson", "sites.csv", "ranges.geojson", "province_totals.csv"))
    info = SourceInfo("cn_history", "中国奇观、保护区与历代雄关边防古迹", "国家林草局 / UNESCO / 国务院及各地公开资料",
                      "https://whc.unesco.org/en/statesparties/cn", "见清单所列发布方条款",
                      "公开自然与文化名录、高校年度预算、文保历史遗迹与历史地理走廊。",
                      ["奇观", "保护区", "历代雄关与边防古迹", "城市区块"])

    def process(self):
        return {"wonders": list(csv_rows(self.files[0], integers="year", decimals="lon lat value")),
                "protected_areas": areas(self.files[1]),
                "sites": list(csv_rows(self.files[2], decimals="lon lat")),
                "ranges": areas(self.files[3]),
                "province_totals": list(csv_rows(self.files[4], integers="year historic_cities protected_sites")),
                "_files": self.files, "vintage": "2024"}
