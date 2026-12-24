"""気象官署の日別値を、過去の気象データ・ダウンロードから観測開始まで遡って取得する。

https://www.data.jma.go.jp/risk/obsdl/ の CSV を、1 観測所の約 30 年分ずつ取得する。
アクセスを減らすため、終わった期間は 1 度だけ取得し、毎回取得するのは今の期間だけにする。
値は品質情報と一緒に _source.daily_observations に残し、使えるかどうかは stg で決める。
"""

import csv
import io
import json
import re
import time
from collections.abc import Iterable, Iterator
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request
from zoneinfo import ZoneInfo

TABLE = "jma._source.daily_observations"
URL = "https://www.data.jma.go.jp/risk/obsdl/show/table"

# 1 回に取得する年数。9 項目 × 30 年は、取得画面が示すデータ量の上限の約半分
SPAN = 30
# 平年値の統計期間（1991〜2020 年）に区切りをそろえる
SPAN_BASE = 1991

# 取得画面で選べる最初の年。これより前を含めるとエラーになる
FIRST_YEAR = 1872

# リクエストの間隔（秒）。前の応答を受け取ってから数える
INTERVAL_SEC = 5.0
TIMEOUT_SEC = 300

# 項目コード, CSV の項目名, 列名, 現象なし情報の列があるか
ELEMENTS = (
    ("101", "降水量の合計(mm)", "precipitation_mm", True),
    ("201", "平均気温(℃)", "temp_avg_c", False),
    ("202", "最高気温(℃)", "temp_max_c", False),
    ("203", "最低気温(℃)", "temp_min_c", False),
    ("401", "日照時間(時間)", "sunshine_hours", True),
    ("503", "降雪量合計(cm)", "snowfall_cm", True),
    ("501", "最深積雪(cm)", "snow_depth_cm", True),
    ("701", "天気概況(昼：06時～18時)", "weather_day", False),
    ("702", "天気概況(夜：18時～翌日06時)", "weather_night", False),
)
TEXT_COLUMNS = {"weather_day", "weather_night"}


def span_start(year: int) -> int:
    return SPAN_BASE + (year - SPAN_BASE) // SPAN * SPAN


def units(observed_years: Iterable[tuple[str, int]], today: date) -> dict[str, str | None]:
    """観測所と月別値のある年から、「観測所番号/期間の最初の年」→ 版を返す。

    今の期間は版を None にして毎回取得し、終わった期間は 1 度だけ取得する。
    """
    # 月別値は資料が足りない月を除いているので、日別値が前の年から始まることがある
    starts = {
        (block_no, span_start(y)) for block_no, year in observed_years for y in (year - 1, year)
    }
    current = span_start(today.year)
    return {
        f"{block_no}/{start}": None if start == current else "settled"
        for block_no, start in sorted(starts, key=lambda s: (-s[1], s[0]))
    }


def request_body(unit: str, today: date) -> bytes:
    block_no, start = unit.split("/")
    first = date(max(int(start), FIRST_YEAR), 1, 1)
    last = min(date(int(start) + SPAN - 1, 12, 31), today - timedelta(days=1))
    period = [first.year, last.year, first.month, last.month, first.day, last.day]
    return urlencode(
        {
            "stationNumList": json.dumps([f"s{block_no}"]),
            "aggrgPeriod": 1,  # 日別値
            "elementNumList": json.dumps([[code, ""] for code, *_ in ELEMENTS]),
            "interAnnualType": 1,  # 連続した期間
            "ymdList": json.dumps([str(v) for v in period]),
            "option": "[]",
            "downloadFlag": "true",
            "rmkFlag": 1,  # 利用上注意が必要な値も、品質情報を付けて出す
            "disconnectFlag": 1,  # 観測環境が変わる前の値も出す
            "youbiFlag": 0,
            "fukenFlag": 0,
            "kijiFlag": 0,
            "csvFlag": 1,  # 記号を使わず、品質情報を別の列に出す
            "jikantaiFlag": 0,
            "jikantaiList": "[1,24]",
            "ymdLiteral": 1,
        }
    ).encode()


def decode(body: bytes) -> str:
    """応答を CSV の文字列にする。データ量の超過などのエラーは、200 の HTML で返ってくる。"""
    if body.lstrip().startswith(b"<"):
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body.decode("utf-8", errors="replace")))
        raise RuntimeError(f"CSV を取得できない: {text[-200:]}")
    return body.decode("cp932")


def parse(content: str) -> Iterator[dict]:
    """1 観測所の CSV を、日ごとの値と品質情報にする。観測も統計もしていない日は除く。"""
    rows = list(csv.reader(io.StringIO(content)))
    # 値, （現象なし情報）, 品質情報, 均質番号 の順に並ぶ
    expected = ["年月日"] + [name for _, name, _, flag in ELEMENTS for _ in range(4 if flag else 3)]
    header = next((i for i, row in enumerate(rows) if row and row[0] == "年月日"), None)
    if header is None or rows[header] != expected:
        raise RuntimeError(f"CSV の項目が想定と違う: {content[:200]!r}")
    for cells in rows[header + 1 :]:
        if not cells or "/" not in cells[0]:
            continue
        row: dict = {"observed_date": datetime.strptime(cells[0], "%Y/%m/%d").date()}
        i = 1
        for _, _, column, flag in ELEMENTS:
            value, none, quality = cells[i], cells[i + 1] if flag else None, cells[i + 1 + flag]
            i += 3 + flag
            # 値が無い日も品質情報は入る。空白は、配布元がデータを取り出せなかったとき
            if quality == "":
                raise RuntimeError(f"{cells[0]} の {column} の品質情報が空白")
            row[column] = (value or None) if column in TEXT_COLUMNS else float(value) if value else None
            if flag:
                row[f"{column}_none"] = none == "1" if none else None
            row[f"{column}_quality"] = int(quality)
        if any(row[column] is not None for _, _, column, _ in ELEMENTS):
            yield row


def _schema():
    import pyarrow as pa

    fields = [("block_no", pa.string()), ("observed_date", pa.date32())]
    for _, _, column, flag in ELEMENTS:
        fields.append((column, pa.string() if column in TEXT_COLUMNS else pa.float64()))
        if flag:
            fields.append((f"{column}_none", pa.bool_()))
        fields.append((f"{column}_quality", pa.int8()))
    return pa.schema(fields)


def ingest_daily_observations(
    observed_years: Iterable[tuple[str, int]], user_agent: str, *, max_minutes: float
) -> None:
    import pyarrow as pa

    from shared.fetch import request
    from shared.ingest import ingest, write_batches

    today = datetime.now(ZoneInfo("Asia/Tokyo")).date()

    def fetch(unit: str, out: Path) -> None:
        time.sleep(INTERVAL_SEC)
        req = Request(URL, data=request_body(unit, today), headers={"User-Agent": user_agent})
        content = decode(request(req, lambda r: r.read(), timeout=TIMEOUT_SEC, backoff=30))
        block_no = unit.split("/")[0]
        rows = [{"block_no": block_no, **row} for row in parse(content)]
        write_batches([pa.Table.from_pylist(rows, schema=_schema())], out)

    result = ingest(TABLE, units(observed_years, today), fetch, max_minutes=max_minutes)
    print(f"  daily_observations: {len(result.loaded)} loaded / {len(result.remaining)} remaining")
