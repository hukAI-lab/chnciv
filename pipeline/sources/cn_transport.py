"""Local WGS-84 transport networks, hubs and provincial freight flows."""

from ..core.geo import geojson_lines, load_geojson
from ..core.paths import RAW_CN
from ..core.source import SourceInfo
from ._local import LocalSource, csv_rows


class Transport(LocalSource):
    files = tuple("transport/" + f for f in (
        "roads.geojson", "rail.geojson", "ports.csv", "airports.csv", "zones.csv", "freight.csv"))
    info = SourceInfo("cn_transport", "中国交通骨架、枢纽与国内货运", "Natural Earth / 交通运输部 / 民航局 / 国家统计局",
                      "https://www.stats.gov.cn/", "见清单所列发布方条款",
                      "Natural Earth v5.1.2 裁切路网与国内主干补充，2024 港口及民航统计，分省货运校准流量。",
                      ["路网", "枢纽", "货运廊道"])

    def process(self):
        networks = {}
        for key, path in zip(("roads", "rail"), self.files[:2]):
            networks[key] = [{**{k: v if v != "" else None for k, v in f["properties"].items()},
                              "lines": geojson_lines(f["geometry"])} for f in load_geojson(RAW_CN / path)]
        return {**networks,
                "ports": list(csv_rows(self.files[2], integers="year cargo_tonnes", decimals="lon lat")),
                "airports": list(csv_rows(self.files[3], integers="year passengers", decimals="lon lat cargo_tonnes")),
                "zones": list(csv_rows(self.files[4])),
                "freight": list(csv_rows(self.files[5], integers="year value_cny tonnes")),
                "_files": self.files, "vintage": "2024"}
