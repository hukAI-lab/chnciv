from ..core.paths import RAW_CN
from ..core.source import SourceInfo
from ._local import LocalSource


def read_grid(stream):
    header = {}
    for line in stream:
        if line.strip() == "Band 0:":
            break
        if "=" in line and not line.startswith("#"):
            k, v = line.strip().split("=", 1)
            header[k] = v
    legend = {k: int(v) for k, v in (pair.split(":") for pair in header["legend"].split(","))}
    rows = [line.rstrip("\r\n") for line in stream]
    if (header["crs"] != "EPSG:4326" or len(rows) != int(header["rows"])
            or any(len(r) != int(header["cols"]) or set(r) - legend.keys() for r in rows)):
        raise ValueError("Invalid EarthEnv WGS-84 grid, dimensions or legend")
    return {**{k: float(header[k]) for k in ("lon0", "dlon", "lat0", "dlat")}, "legend": legend, "rows": rows}


def pixel(grid, lon, lat):
    col = round((lon - grid["lon0"]) / grid["dlon"])
    row = round((lat - grid["lat0"]) / grid["dlat"])
    rows = grid["rows"]
    if 0 <= row < len(rows) and 0 <= col < len(rows[row]):
        return grid["legend"][rows[row][col]]
    return 0


class LandCover(LocalSource):
    files = ("landcover/earthenv_cn_2km.txt",)
    info = SourceInfo("cn_landcover", "EarthEnv Consensus Land Cover", "Tuanmu & Jetz / EarthEnv",
                      "https://www.earthenv.org/landcover", "CC BY 4.0",
                      "全球 1 km 地表覆盖降采样至中国窗口 1 角分 WGS-84 格网。", ["地表覆盖", "土地占比"])

    def process(self):
        with (RAW_CN / self.files[0]).open(encoding="ascii") as f:
            return {**read_grid(f), "_files": self.files, "vintage": "EarthEnv 2014 · 1 arc-min"}
