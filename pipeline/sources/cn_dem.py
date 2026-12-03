import csv

from ..core.paths import RAW_CN
from ..core.source import SourceInfo
from ._local import LocalSource


class Dem(LocalSource):
    files = ("dem/etopo1_cn_lat3_58_lon68_142_stride4.csv",)
    info = SourceInfo("cn_dem", "ETOPO1 Ice Surface", "NOAA NCEI / PacIOOS ERDDAP",
                      "https://www.ncei.noaa.gov/products/etopo-global-relief-model", "Public domain",
                      "中国窗口 WGS-84 高程与水深，4 角分采样，单位为米。", ["地形", "水深"])

    def process(self):
        lat, lon, alt = [], [], []
        with (RAW_CN / self.files[0]).open(encoding="ascii", newline="") as f:
            rows = csv.reader(f)
            if next(rows) != ["latitude", "longitude", "z"] or next(rows)[-1] != "meters":
                raise ValueError("Unexpected ETOPO1 header or units")
            for y, x, z in rows:
                if z != "NaN":
                    lat.append(float(y))
                    lon.append(float(x))
                    alt.append(int(float(z)))
        return {"lat": lat, "lon": lon, "alt": alt, "_files": self.files, "vintage": "ETOPO1 Ice Surface, 4 arc-min"}
