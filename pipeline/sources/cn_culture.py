"""Local culture, quality-of-life indicators and district evidence."""
from ..core.source import SourceInfo
from ._local import LocalSource, csv_rows


class Culture(LocalSource):
    files = ("culture/county_culture.csv", "culture/living.csv", "culture/district_evidence.csv",
             "culture/search_aliases.csv")
    info = SourceInfo("cn_culture", "方言、文化遗产、生活指标、专业区依据与地名检索", "语言地图集、统计年鉴、主管部门公报及本地校订",
                      "https://www.stats.gov.cn/", "见清单所列发布方条款",
                      "分县方言与文保非遗；2024 年省市生活指标和中规院 45 城通勤监测；区块依据逐条标注来源；省市拼音、首字母和别名来自本地校订表。",
                      ["方言", "文保非遗", "生活指标", "城市区块", "地名检索"])

    def process(self):
        counties = {r["geoid"]: r for r in csv_rows(self.files[0], integers="year heritage_sites ich_items")}
        living, evidence = {}, {}
        for row in csv_rows(self.files[1], integers="year", decimals="home_cny_m2 broadband_pct commute_min beds_per_1000 pm25 green_m2_per_person"):
            living.setdefault(row["level"], {})[row["area_code"]] = row
        for row in csv_rows(self.files[2], integers="year", decimals="value"):
            evidence.setdefault(row["city_id"], {})[row["district_id"]] = row
        search = {}
        for row in csv_rows(self.files[3]):
            code = row["area_code"]
            if code in search or not row["pinyin"] or not row["initials"]:
                raise ValueError(f"重复或缺少拼音的地名代码：{code}")
            search[code] = {"pinyin": row["pinyin"], "initials": row["initials"],
                            "aliases": row["aliases"].split("|") if row["aliases"] else []}
        return {"counties": counties, "living": living, "evidence": evidence, "search": search,
                "_files": self.files, "vintage": "2022–2024"}
