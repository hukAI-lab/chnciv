from ..core.geo import geojson_rings, load_geojson
from ..core.paths import RAW_CN
from ..core.source import SourceInfo
from ._local import LocalSource


def main_rings(rings):
    """Island components south of the main map are drawn in the SCS inset."""
    return [r for r in rings if min(lat for _, lat in r) >= 17.5]


class Boundaries(LocalSource):
    info = SourceInfo("cn_boundaries", "中国行政区划与南海诸岛", "DataV.GeoAtlas / 本地附图注记",
                      "https://datav.aliyun.com/portal/school/atlas/area_selector", "见原发布方使用条款",
                      "areas_v3 行政区划由 GCJ-02 预转换至 WGS-84。附图注记读取本地 WGS-84 标注文件。",
                      ["省县边界", "南海诸岛附图"])
    files = tuple("boundaries/" + name + "_wgs84.geojson" for name in
                  ("china_provinces", "china_counties", "china_scs_inset", "scs_labels"))

    def process(self):
        provinces, counties, inset, labels = (load_geojson(RAW_CN / f) for f in self.files)
        states, districts, geometry = [], [], {}
        for f in provinces:
            p = f["properties"]
            rings = geojson_rings(f["geometry"])
            states.append({**p, "rings": main_rings(rings)})
            if p["fips"] == "46":
                geometry["hainan"] = main_rings(rings)
        for f in counties:
            p = f["properties"]
            districts.append({**p, "state_fips": p["prov_fips"], "rings": main_rings(geojson_rings(f["geometry"]))})
        for f in inset:
            geometry[f["properties"]["id"]] = geojson_rings(f["geometry"])
        points = [{**f["properties"], "point": f["geometry"]["coordinates"]} for f in labels]
        return {"states": states, "counties": districts, "inset": geometry, "labels": points,
                "_files": self.files, "vintage": "DataV areas_v3 · WGS-84"}
