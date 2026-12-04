"""Economic observations by publication level; shared city/province codes are intentional."""
from ..core.source import SourceInfo
from ._local import LocalSource, csv_rows


class Economy(LocalSource):
    files = tuple("econ/" + f + ".csv" for f in ("areas", "population_series", "employment", "city_members"))
    info = SourceInfo("cn_economy", "地区经济、就业与人口时序", "国家统计局、地方统计机构及民政部",
                      "https://www.stats.gov.cn/", "见清单所列发布方条款",
                      "全国/34省/339城统一采用 2025 年公开统计 GDP（港澳台按 2025 年均汇率折算，伊犁按州直口径）；可支配收入为 2024 年口径；就业为七普长表按家庭户比例缩放（港澳台 2024）。",
                      ["GDP", "人口增长", "行业就业", "市县归属"])

    def process(self):
        areas, series, jobs, cities = {}, {}, {}, {}
        for row in csv_rows(self.files[0], integers="year gdp_cny disposable_income_cny urban_income_cny rural_income_cny"):
            areas.setdefault(row["level"], {})[row["area_code"]] = row
        for row in csv_rows(self.files[1], integers="population"):
            series.setdefault(row["area_code"], {})[row["year"]] = row["population"]
        for row in csv_rows(self.files[2], integers="workers"):
            by_code = jobs.setdefault(row["area_code"], {})
            code, workers = row["gb_industry_code"], row["workers"]
            if code in by_code and by_code[code] != workers:
                raise ValueError(f"Conflicting employment records: {row}")
            by_code[code] = workers
        for row in csv_rows(self.files[3], decimals="lon lat"):
            county = row.pop("geoid")
            city = cities.setdefault(row["city_id"], {**row, "counties": []})
            city["counties"].append(county)
        return {"areas": areas, "series": series, "employment": jobs, "cities": cities,
                "_files": self.files, "vintage": "2010、2020–2025"}
