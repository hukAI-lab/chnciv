"""Local WGS-84 power plants and major mineral and fuel sites."""

from ..core.source import SourceInfo
from ._local import LocalSource, csv_rows


class Energy(LocalSource):
    files = ("energy/plants.csv", "energy/minerals.csv")
    info = SourceInfo("cn_energy", "中国电厂与大型矿产油气基地", "WRI GPPD / 国内能源与矿产公开资料",
                      "https://datasets.wri.org/dataset/globalpowerplantdatabase",
                      "见清单所列发布方条款", "WRI GPPD v1.3.0 与 2021–2024 投产补充；大型矿区及主力油气田。",
                      ["能源矿产图层", "省级图示装机"])

    def process(self):
        return {"plants": list(csv_rows(self.files[0], integers="year", decimals="lon lat capacity_mw")),
                "minerals": list(csv_rows(self.files[1], integers="year", decimals="lon lat value")),
                "_files": self.files, "vintage": "2020–2024"}
