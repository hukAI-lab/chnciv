"""Economic observations by publication level; shared city/province codes are intentional."""
from ..core.source import SourceInfo
from ._local import LocalSource, csv_rows


class Economy(LocalSource):
    files = tuple("econ/" + f + ".csv" for f in ("areas", "population_series", "employment", "city_members", "hmt_gdp_fx", "county_income"))
    info = SourceInfo("cn_economy", "地区经济、就业与人口时序", "国家统计局、地方统计机构、香港统计处、澳门统计局、台湾主计总处及民政部",
                      "https://www.stats.gov.cn/sj/zxfb/202602/t20260228_1962662.html", "见清单所列发布方条款",
                      "全国/34省/339城统一采用 2025 年公开统计 GDP（港澳台换算凭据见 econ/hmt_gdp_fx.csv，伊犁按州直口径）；可支配收入为 2024 年口径（含北京 16 区县级实测 econ/county_income.csv）；就业为七普长表按家庭户比例缩放（港澳台 2024）。",
                      ["GDP", "人口增长", "行业就业", "市县归属", "区县收入", "港澳台汇率换算"])

    def process(self):
        areas, series, jobs, cities, fx, county_income = {}, {}, {}, {}, {}, {}
        for row in csv_rows(
            self.files[0],
            integers="year gdp_cny income_year disposable_income_cny urban_income_cny rural_income_cny gdp_per_capita_official",
        ):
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
        for row in csv_rows(self.files[4], integers="year cny_amount cny_per_capita", decimals="local_amount rate_value local_per_capita"):
            fx[row["area_code"]] = row
        for row in csv_rows(self.files[5], integers="year disposable_income_cny urban_income_cny rural_income_cny"):
            county_income[row["geoid"]] = row
        return {"areas": areas, "series": series, "employment": jobs, "cities": cities, "fx": fx,
                "county_income": county_income, "_files": self.files, "vintage": "2010、2020–2025"}
