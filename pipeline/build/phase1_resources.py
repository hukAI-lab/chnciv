"""The launch-time resource contract, before any Chinese sites are mapped."""

from ..core.store import write_web
from .resources import TYPES, summarize

REQUIRES = []
PRODUCES = ["resources.json"]


def build():
    # The shipped 21 type definitions omit the upstream experimental lithium type.
    types = [{**t, "description": t["name"], "source": None} for t in TYPES if t["id"] != "lithium"]
    summary = summarize([], types)
    summary["note"] = "仅汇总本图已加载的资源点。中国专题数据待补。"
    write_web("resources.json", {"types": types, "items": [], "summary": summary})
