"""Tải nến lịch sử từ Yahoo Finance chart API (module mạng thứ hai của app/, cùng với tv.py).

Chỉ gọi https://query1.finance.yahoo.com/v8/finance/chart/<mã> (GET, không khóa, không gửi thông tin cá nhân).
Nến có open/high/low/close null bị bỏ (không nội suy). Giờ UTC; `Bar.t` là giờ MỞ nến (epoch giây).
Không có dữ liệu thì ném HistoryError, không trả số nào (luật chống bịa số).
"""
from __future__ import annotations

import csv
import http.client
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
import os
from pathlib import Path
from typing import Callable, List, Optional

from .ta import Bar

YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval={interval}&range={range}"
TIMEOUT_S = 20
INTERVAL_SECONDS = {"15m": 900, "1h": 3600, "1d": 86400}
DEFAULT_RANGE = {"15m": "60d", "1h": "730d", "1d": "5y"}
# XMBOT_CACHE_DIR: đổi thư mục đệm (test chạy subprocess dùng để không đọc data/cache thật)
CACHE_DIR = Path(os.environ.get("XMBOT_CACHE_DIR") or Path(__file__).resolve().parent.parent / "data" / "cache")
CACHE_MAX_AGE_S = 6 * 3600

Fetcher = Callable[[str], bytes]


class HistoryError(Exception):
    """Lỗi mạng/HTTP/JSON hoặc Yahoo không có dữ liệu."""


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return r.read()


def _ok_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def parse_chart(raw: bytes) -> List[Bar]:
    """JSON của Yahoo -> danh sách Bar tăng dần theo giờ, đã bỏ nến thiếu giá."""
    try:
        j = json.loads(raw)
        res = j["chart"]["result"]
        r0 = res[0]
        ts = r0["timestamp"]
        q = r0["indicators"]["quote"][0]
        o, h, l, c, v = q["open"], q["high"], q["low"], q["close"], q.get("volume") or [0] * len(ts)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise HistoryError(f"phản hồi Yahoo không đúng dạng ({type(e).__name__})") from e
    if not all(len(x) == len(ts) for x in (o, h, l, c, v)):
        raise HistoryError("phản hồi Yahoo lệch độ dài mảng")
    out = {}
    for i, t in enumerate(ts):
        if not (isinstance(t, int) and all(_ok_num(x[i]) for x in (o, h, l, c))):
            continue
        if min(o[i], h[i], l[i], c[i]) <= 0 or h[i] < l[i]:
            continue
        out[t] = Bar(t, float(o[i]), float(h[i]), float(l[i]), float(c[i]), float(v[i]) if _ok_num(v[i]) else 0.0)
    return [out[t] for t in sorted(out)]


def _write_cache(path: Path, bars: List[Bar]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(Bar._fields)
        w.writerows(bars)
    tmp.replace(path)


def _read_cache(path: Path) -> List[Bar]:
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.reader(fh)
        next(rd)
        return [Bar(int(r[0]), *(float(x) for x in r[1:])) for r in rd]


def load_bars(yahoo_symbol: str, interval: str, range_: Optional[str] = None, *,
              fetch: Optional[Fetcher] = None, cache_dir=None, now: Optional[float] = None,
              max_age_s: float = CACHE_MAX_AGE_S) -> List[Bar]:
    """Nến đã ĐÓNG của `yahoo_symbol` (nến đang chạy bị bỏ). Dùng đệm CSV nếu còn mới (< max_age_s)."""
    if interval not in INTERVAL_SECONDS:
        raise ValueError(f"interval phải thuộc {sorted(INTERVAL_SECONDS)}")
    rng = range_ or DEFAULT_RANGE[interval]
    now = time.time() if now is None else now
    safe = urllib.parse.quote(yahoo_symbol, safe="").replace("%", "_")
    path = Path(cache_dir or CACHE_DIR) / f"{safe}_{interval}_{rng}.csv"
    step = INTERVAL_SECONDS[interval]
    bars = None
    if path.exists() and now - path.stat().st_mtime < max_age_s:
        try:
            bars = _read_cache(path)
        except (OSError, ValueError, IndexError, StopIteration):
            bars = None
    if bars is None:
        url = YAHOO_URL.format(symbol=urllib.parse.quote(yahoo_symbol, safe=""), interval=interval, range=rng)
        try:
            raw = (fetch or _http_get)(url)
        except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError, ValueError) as e:
            raise HistoryError(f"không lấy được dữ liệu Yahoo ({type(e).__name__})") from e
        # chỉ giữ nến ĐÃ ĐÓNG tại giờ tải: nến đang chạy không bao giờ được ghi vào đệm
        bars = [b for b in parse_chart(raw) if b.t + step <= now]
        if bars:
            try:
                _write_cache(path, bars)
            except OSError:
                pass  # đệm hỏng/không ghi được thì thôi, không phải lỗi dữ liệu
    bars = [b for b in bars if b.t + step <= now]
    if not bars:
        raise HistoryError(f"Yahoo không có dữ liệu cho {yahoo_symbol} ({interval})")
    return bars
