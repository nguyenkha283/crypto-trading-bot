"""Kiểm nguồn dữ liệu (US-18): gọi thử TradingView, Yahoo, ForexFactory đúng một lần, in OK/ERROR.

Chạy trên máy Oracle TRƯỚC khi cài bot, để biết IP có bị chặn không. Thoát 0 nếu cả ba OK, 1 nếu có nguồn lỗi.
Chạy: python scripts/check_sources.py
"""
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import econ_calendar, history, tv  # noqa: E402
from app.instruments import load_config  # noqa: E402


def check_tradingview() -> str:
    cols = tv.scan(load_config().instruments["GOLD"])
    if not cols:
        raise ValueError("không có dòng dữ liệu")
    return f"GOLD {len(cols)} cột"


def check_yahoo() -> str:
    url = history.YAHOO_URL.format(symbol=urllib.parse.quote("GC=F", safe=""), interval="1d", range="5d")
    res = json.loads(history._http_get(url))["chart"]["result"][0]
    return f"{len(res['timestamp'])} nến 1d"


def check_forexfactory() -> str:
    events, _ = econ_calendar.parse(json.loads(econ_calendar._http_get(econ_calendar.CALENDAR_URL)))
    if not events:
        raise ValueError("lịch rỗng")
    return f"{len(events)} sự kiện"


def main() -> int:
    bad = 0
    for name, fn in (("TradingView scanner", check_tradingview), ("Yahoo chart", check_yahoo), ("ForexFactory", check_forexfactory)):
        try:
            print(f"OK    {name}: {fn()}")
        except Exception as e:  # in loại lỗi, không dừng ở nguồn đầu
            bad += 1
            print(f"ERROR {name}: {type(e).__name__}: {e}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
