"""Local event catalogue and county impact crosswalk, with a published count audit."""

from ..core.source import SourceInfo
from ._local import LocalSource, csv_rows


class Hazards(LocalSource):
    files = ("hazards/events.csv", "hazards/affected_counties.csv", "hazards/county_counts.csv")
    info = SourceInfo("cn_hazards", "中国自然灾害事件与分县影响", "USGS ComCat / JMA RSMC Tokyo / 应急管理部等",
                      "https://earthquake.usgs.gov/", "见清单所列发布方条款",
                      "2000–2025 年强震、热带气旋与重大洪涝、山火、强对流和冰冻事件及分县影响。",
                      ["灾害明细", "分县灾害统计", "灾害滤镜"])

    def process(self):
        events = {}
        for event in csv_rows(self.files[0]):
            eid = event["event_id"]
            if eid in events and events[eid] != event:
                raise ValueError(f"Conflicting hazard event {eid}")
            events[eid] = event
        return {"events": events, "affected": list(csv_rows(self.files[1])),
                "published": list(csv_rows(self.files[2], integers="from_year to_year event_count")),
                "_files": self.files, "vintage": "2000–2025"}
