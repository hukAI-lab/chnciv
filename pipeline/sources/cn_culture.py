"""Local culture, quality-of-life indicators, district evidence and hazard counts."""
from ..core.source import SourceInfo
from ._local import LocalSource, csv_rows


class Culture(LocalSource):
    files = ("culture/county_culture.csv", "culture/living.csv", "culture/district_evidence.csv")
    info = SourceInfo("cn_culture", "方言、文化遗产、生活指标与专业区依据", "语言地图集、统计年鉴与主管部门公报",
                      "https://www.stats.gov.cn/", "见清单所列发布方条款",
                      "分县方言与文保非遗；2024 年省市生活指标和中规院 45 城通勤监测；区块依据逐条标注来源。",
                      ["方言", "文保非遗", "生活指标", "城市区块"])

    def process(self):
        counties = {r["geoid"]: r for r in csv_rows(self.files[0], integers="year heritage_sites ich_items")}
        living, evidence = {}, {}
        for row in csv_rows(self.files[1], integers="year", decimals="home_cny_m2 broadband_pct commute_min beds_per_1000 pm25 green_m2_per_person"):
            living.setdefault(row["level"], {})[row["area_code"]] = row
        for row in csv_rows(self.files[2], integers="year", decimals="value"):
            evidence.setdefault(row["city_id"], {})[row["district_id"]] = row
        return {"counties": counties, "living": living, "evidence": evidence,
                "_files": self.files, "vintage": "2022–2024"}


class HazardCounts(LocalSource):
    files = ("hazards/county_counts.csv",)
    info = SourceInfo("cn_hazard_counts", "分县强震与热带气旋影响频次", "USGS ComCat / JMA RSMC Tokyo",
                      "https://earthquake.usgs.gov/", "见清单所列发布方条款",
                      "2000–2025，M≥5.0 强震与 TS+ 热带气旋影响县的去重事件计数。", ["灾害滤镜"])

    def process(self):
        counts = {r["geoid"]: r["event_count"] for r in csv_rows(self.files[0], integers="event_count")}
        return {"counts": counts, "_files": self.files, "vintage": "2000–2025"}
