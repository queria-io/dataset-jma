"""気象警報・注意報の電文を、防災情報XMLの長期フィードから取得して蓄積する。

長期フィードに載るのは直近の約 1 週間の電文なので、毎日取得して _source に残す。
単位は発表日（日本時間）。終わった日は 1 度だけ取得する。
"""

import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TABLE = "jma._source.weather_warning_telegrams"
FEED_URL = "https://www.data.jma.go.jp/developer/xml/feed/extra_l.xml"
# R06 形式の警報・注意報（大雨・土砂・高潮・暴風・波浪・大雪・その他）
TELEGRAM = re.compile(r'href="(https://[^"]+/(\d{14})_\d+_VPWW(?:5[5-9]|6[01])_\d+\.xml)"')
CITY_WARNINGS = "気象警報・注意報（市町村等）"
INTERVAL_SEC = 0.5
NS = {
    "r": "http://xml.kishou.go.jp/jmaxml1/",
    "h": "http://xml.kishou.go.jp/jmaxml1/informationBasis1/",
    "b": "http://xml.kishou.go.jp/jmaxml1/body/meteorology1/",
}
JST = ZoneInfo("Asia/Tokyo")


def urls_by_date(feed: str, today: str) -> dict[str, list[str]]:
    """フィードの電文の URL を、終わった発表日（日本時間）ごとにまとめる。"""
    dated = sorted(
        ((datetime.strptime(stamp, "%Y%m%d%H%M%S") + timedelta(hours=9)).date().isoformat(), url)
        for url, stamp in TELEGRAM.findall(feed)
    )
    return {day: [u for d, u in dated if d == day] for day, _ in dated if day < today}


def parse(url: str, xml: str) -> dict:
    """1 つの電文を、市町村等の警報・注意報の一覧にする。"""
    root = ET.fromstring(xml)
    text = lambda node, path: node.findtext(path, namespaces=NS)
    items = [
        {
            "area_code": text(item, "b:Area/b:Code"),
            "area_name": text(item, "b:Area/b:Name"),
            "warning_code": text(kind, "b:Code"),
            "warning_name": text(kind, "b:Name"),
            "status": text(kind, "b:Status"),
        }
        for warning in root.iterfind("b:Body/b:Warning", NS)
        if warning.get("type") == CITY_WARNINGS
        for item in warning.iterfind("b:Item", NS)
        for kind in item.iterfind("b:Kind", NS)
        if text(kind, "b:Code")
    ]
    return {
        "url": url,
        "reported_at": datetime.fromisoformat(text(root, "h:Head/h:ReportDateTime")),
        "title": text(root, "h:Head/h:Title"),
        "info_type": text(root, "h:Head/h:InfoType"),
        "control_status": text(root, "r:Control/r:Status"),
        "publishing_office": text(root, "r:Control/r:PublishingOffice"),
        "items": items,
        "xml": xml,
    }


def _schema():
    import pyarrow as pa

    item = pa.struct(
        [(n, pa.string()) for n in ("area_code", "area_name", "warning_code", "warning_name", "status")]
    )
    strings = ("title", "info_type", "control_status", "publishing_office")
    return pa.schema(
        [("url", pa.string()), ("reported_at", pa.timestamp("us", tz="Asia/Tokyo"))]
        + [(n, pa.string()) for n in strings]
        + [("items", pa.list_(item)), ("xml", pa.string())]
    )


def ingest_weather_warnings(user_agent: str) -> None:
    from shared.fetch import fetch
    from shared.ingest import ingest, write_rows

    def get(url: str) -> str:
        time.sleep(INTERVAL_SEC)
        return fetch(url, user_agent=user_agent).decode("utf-8")

    today = datetime.now(JST).date().isoformat()
    urls = urls_by_date(get(FEED_URL), today)

    def fetch_day(day: str, out: Path) -> None:
        write_rows((parse(url, get(url)) for url in urls[day]), out, _schema())

    result = ingest(TABLE, {day: "settled" for day in urls}, fetch_day)
    print(f"  weather_warnings: {len(result.loaded)} days loaded")
