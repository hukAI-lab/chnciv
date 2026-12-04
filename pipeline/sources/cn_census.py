"""Seventh census county measures and city composition."""
from ..core.source import SourceInfo
from ._local import LocalSource, csv_rows


class Census(LocalSource):
    files = ("census7/counties.csv", "census7/citizen_groups.csv")
    info = SourceInfo("cn_census", "七普分县资料与市民构成", "国家统计局及港澳台统计机构",
                      "https://www.stats.gov.cn/", "见清单所列发布方条款",
                      "内地七普、港澳 2021 普查及台湾人口统计；市民构成仅有内地。", ["人口", "市民构成"])

    def process(self):
        counties = {}
        for row in csv_rows(self.files[0], integers="population minority_population year",
                            decimals="land_km2 median_age inflow_pct college_pct homeownership_pct"):
            counties[row["geoid"]] = row
        groups = {}
        for row in csv_rows(self.files[1], integers="count year"):
            area = groups.setdefault(row["area_code"], {})
            area.setdefault(row["row_key"], {})[row["group_key"]] = row["count"]
        return {"counties": counties, "groups": groups, "_files": self.files, "vintage": "2020–2021"}
