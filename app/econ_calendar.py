"""Lịch kinh tế tuần hiện tại (ForexFactory, qua nfs.faireconomy.media) — module mạng THỨ BA của app/ (cùng tv.py).

Chỉ GET một tệp JSON công khai, không khóa, không gửi thông tin cá nhân. Nguồn hạn chế tần suất nên kết quả
được đệm trong data/cache/ (TTL 1 giờ). Lỗi/thiếu dữ liệu → CalendarError, không đoán sự kiện nào.
Tên module cố ý khác `calendar` của thư viện chuẩn.
"""
from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import os
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
SOURCE = "nfs.faireconomy.media/ff_calendar_thisweek"
TIMEOUT_S = 10
CACHE_TTL_S = 3600
# XMBOT_CACHE_DIR: đổi thư mục đệm (test chạy subprocess dùng để không đọc data/cache thật)
CACHE_DIR = Path(os.environ.get("XMBOT_CACHE_DIR") or Path(__file__).resolve().parent.parent / "data" / "cache")
CACHE_FILE = "ff_calendar_thisweek.json"
IMPACTS = ("Low", "Medium", "High", "Holiday")
SHOWN = ("High", "Medium", "Holiday")  # Low bị bỏ khỏi kết quả
VN = timezone(timedelta(hours=7))
UTC = timezone.utc


class CalendarError(Exception):
    """Không lấy/đọc được lịch (mạng, HTTP, JSON hỏng, rỗng)."""


@dataclass(frozen=True)
class Event:
    title: str
    currency: str
    impact: str
    time: datetime  # có múi giờ gốc của nguồn (vd. -05:00)
    forecast: str
    previous: str

    @property
    def time_utc(self) -> datetime:
        return self.time.astimezone(UTC)


@dataclass
class Calendar:
    events: List[Event]
    dropped: int
    fetched_utc: datetime
    from_cache: bool = False


Fetcher = Callable[[str], bytes]


def _now() -> datetime:
    """Giờ thật (tách riêng để test thay được): dùng cho TTL đệm và fetched_utc."""
    return datetime.now(UTC)


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return r.read()


def _text(v) -> Optional[str]:
    if v is None:
        return ""
    return v if isinstance(v, str) else None


def _parse_event(o) -> Optional[Event]:
    if not isinstance(o, dict):
        return None
    title, cur, imp, date_s = o.get("title"), o.get("country"), o.get("impact"), o.get("date")
    fc, pv = _text(o.get("forecast")), _text(o.get("previous"))
    if not (isinstance(title, str) and title.strip() and isinstance(cur, str) and len(cur) == 3
            and cur.isalpha() and cur.isupper() and imp in IMPACTS and isinstance(date_s, str)
            and fc is not None and pv is not None):
        return None
    try:
        t = datetime.fromisoformat(date_s)
    except ValueError:
        return None
    if t.tzinfo is None or t.utcoffset() is None:
        return None  # không có múi giờ thì không đoán
    return Event(title.strip(), cur, imp, t, fc, pv)


def parse(raw) -> Tuple[List[Event], int]:
    """Bytes/chuỗi JSON → (sự kiện hợp lệ, số sự kiện bị bỏ). Không phải mảng/rỗng/toàn hỏng → CalendarError."""
    try:
        j = json.loads(raw)
    except (ValueError, TypeError, RecursionError) as e:  # gồm UnicodeDecodeError, JSONDecodeError (HTML), JSON lồng quá sâu
        raise CalendarError(f"lịch không phải JSON ({type(e).__name__})") from e
    if not isinstance(j, list) or not j:
        raise CalendarError("lịch rỗng hoặc sai dạng")
    events = [e for e in (_parse_event(o) for o in j) if e is not None]
    if not events:
        raise CalendarError("lịch không có sự kiện hợp lệ nào")
    return events, len(j) - len(events)


def _read_cache(now: datetime, cache_dir: Path) -> Optional[Calendar]:
    try:
        d = json.loads((cache_dir / CACHE_FILE).read_text(encoding="utf-8"))
        fetched = datetime.fromisoformat(d["fetched_utc"])
        if fetched.tzinfo is None or not (timedelta(0) <= now - fetched < timedelta(seconds=CACHE_TTL_S)):
            return None
        events, dropped = parse(d["raw"])
        return Calendar(events, dropped, fetched.astimezone(UTC), True)
    except (OSError, ValueError, KeyError, TypeError, CalendarError):
        return None  # đệm hỏng/hết hạn: coi như không có


def _write_cache(raw: bytes, now: datetime, cache_dir: Path) -> None:
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / CACHE_FILE).write_text(
            json.dumps({"fetched_utc": now.isoformat(), "raw": raw.decode("utf-8")}), encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        pass  # không ghi được đệm không làm hỏng kết quả


def load(fetch: Optional[Fetcher] = None, cache_dir: Optional[Path] = None) -> Calendar:
    """Lịch tuần này: đệm còn hạn (1 giờ) thì dùng, không thì tải. Lỗi → CalendarError."""
    now = _now().astimezone(UTC)
    cdir = Path(cache_dir) if cache_dir is not None else CACHE_DIR
    cached = _read_cache(now, cdir)
    if cached is not None:
        return cached
    try:
        raw = (fetch or _http_get)(CALENDAR_URL)
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError, ValueError) as e:
        raise CalendarError(f"không lấy được lịch kinh tế ({type(e).__name__})") from e
    events, dropped = parse(raw)
    _write_cache(raw, now, cdir)
    return Calendar(events, dropped, now)


def currencies_for(symbol: str, config=None) -> Tuple[str, ...]:
    from .instruments import load_config
    cfg = config or load_config()
    inst = cfg.instruments.get(str(symbol).strip().upper())
    if inst is None:
        raise KeyError(f"mã {symbol!r} không có trong config/instruments.yaml")
    return inst.currencies


def events(symbol: str, now: datetime, hours_ahead: float = 24, hours_back: float = 0,
           cal: Optional[Calendar] = None, fetch: Optional[Fetcher] = None, config=None) -> List[dict]:
    """Sự kiện High/Medium/Holiday của các đồng tiền của mã trong [now - hours_back, now + hours_ahead], theo giờ."""
    cur = currencies_for(symbol, config)
    cal = cal or load(fetch)
    now = now.astimezone(UTC)
    lo, hi = now - timedelta(hours=float(hours_back)), now + timedelta(hours=float(hours_ahead))
    out = []
    for e in sorted(cal.events, key=lambda x: x.time_utc):
        if e.currency in cur and e.impact in SHOWN and lo <= e.time_utc <= hi:
            out.append(_row(e, now))
    return out


def _row(e: Event, now: datetime) -> dict:
    secs = (e.time_utc - now).total_seconds()
    return {"title": e.title, "currency": e.currency, "impact": e.impact,
            "time_utc": e.time_utc.isoformat(), "time_vn": e.time_utc.astimezone(VN).strftime("%H:%M %d/%m"),
            "minutes_from_now": int(secs // 60), "forecast": e.forecast, "previous": e.previous,
            "_seconds": secs}


def public(rows: Sequence[dict]) -> List[dict]:
    """Bỏ trường nội bộ trước khi in JSON."""
    return [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]


def holiday_today(symbol: str, now: datetime, cal: Optional[Calendar] = None,
                  fetch: Optional[Fetcher] = None, config=None) -> bool:
    """Hôm nay (so NGÀY UTC của sự kiện với ngày UTC của now; quyết định 06/12) có Holiday của một đồng tiền của mã.
    Ngày theo -05:00 của nguồn lệch ngày lễ thật sang hôm sau ở giờ VN, nên không dùng."""
    cur = currencies_for(symbol, config)
    cal = cal or load(fetch)
    for e in cal.events:
        if e.impact == "Holiday" and e.currency in cur:
            day: date = e.time.astimezone(timezone.utc).date()
            if now.astimezone(timezone.utc).date() == day:
                return True
    return False
