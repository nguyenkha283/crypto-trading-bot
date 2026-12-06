"""Lấy dữ liệu phân tích từ máy quét công khai của TradingView (một trong các module mạng của app/; cùng econ_calendar.py).

Chỉ gọi https://scanner.tradingview.com/<screener>/scan (POST JSON, không khóa, không gửi thông tin cá nhân).
Không có dữ liệu thì trả lỗi NO_DATA, không trả số nào (luật chống bịa số).
"""
from __future__ import annotations

import http.client
import json
import math
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Callable, Dict, List, Optional, Sequence

from . import analysis, codes, econ_calendar, session, strategy as strategy_mod
from .fmt import mt5_num
from .instruments import Instrument

SCAN_URL = "https://scanner.tradingview.com/{screener}/scan"
# tv_exchange -> screener của máy quét (kiểm bằng gọi thật, xem claude/reports/US-01-code.md)
SCREENERS = {"TVC": "cfd", "FX_IDC": "forex", "OANDA": "cfd", "FX": "cfd", "BITSTAMP": "crypto"}
TIMEOUT_S = 10
TFS = (("h4", "240"), ("h1", "60"), ("m15", "15"))
PIVOT_KEYS = ("s3", "s2", "s1", "pivot", "r1", "r2", "r3")
_PIVOT_COLS = ("S3", "S2", "S1", "Middle", "R1", "R2", "R3")
PIVOT_RES = "15"  # pivot Classic gần giá; hậu tố |60 cho pivot quá xa để lọc 2 x ATR H1
BIAS_THRESHOLD = Decimal("0.1")  # ngưỡng NEUTRAL của TradingView cho Recommend.All
REALTIME_MODE = "streaming"
STALE_BAR = timedelta(days=4)  # nến ngày của máy quét cũ hơn thế thì dữ liệu coi là không mới

COLUMNS: List[str] = (
    ["close", "ATR|60"]
    + [f"RSI|{tf}" for _, tf in TFS]
    + [f"Recommend.All|{tf}" for _, tf in TFS]
    + [f"Pivot.M.Classic.{c}|{PIVOT_RES}" for c in _PIVOT_COLS]
    + ["update_mode", "time"]
)
VN = timezone(timedelta(hours=7))
MAX_ABS = Decimal("1e12")  # giá/ATR/pivot lớn hơn thế là dữ liệu hỏng


class NoData(Exception):
    """Máy quét lỗi hoặc thiếu dữ liệu bắt buộc."""


class UnsupportedExchange(Exception):
    """tv_exchange trong config/instruments.yaml chưa có screener tương ứng (lỗi cấu hình)."""


def _now() -> datetime:
    """Giờ thật lúc lấy dữ liệu (tách riêng để test thay được; CLI không cho ghi đè)."""
    return datetime.now(timezone.utc)


@dataclass
class TvResult:
    ok: bool
    reason_code: str
    message: str
    warnings: List[str] = field(default_factory=list)
    data: Optional[dict] = None


Fetcher = Callable[[str, bytes], bytes]


def _http_post(url: str, body: bytes) -> bytes:
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return r.read()


def bias_from_score(score, threshold=None) -> str:
    """Recommend.All > ngưỡng → up; < -ngưỡng → down; còn lại flat (ngưỡng mặc định 0,1; strategy.yaml)."""
    s = Decimal(str(score))
    th = BIAS_THRESHOLD if threshold is None else Decimal(str(threshold))
    if s > th:
        return "up"
    if s < -th:
        return "down"
    return "flat"


def _num(v) -> Optional[Decimal]:
    """Số hữu hạn → Decimal; null / không phải số / NaN / vô cực → None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return Decimal(str(v))


def _q(d: Decimal, digits: int) -> Decimal:
    return d.quantize(Decimal(1).scaleb(-digits))


def _pos(v) -> Optional[Decimal]:
    """Số dương hợp lý (0 < v <= MAX_ABS) hoặc None."""
    d = _num(v)
    return d if d is not None and 0 < d <= MAX_ABS else None


def _row_cols(ticker: str, rows) -> Dict[str, object]:
    """Tìm đúng dòng của `ticker` (theo trường s, không theo thứ tự) và ghép với COLUMNS."""
    if not isinstance(rows, list) or not rows:
        raise NoData(f"TradingView không có dữ liệu cho {ticker}")
    for row in rows:
        if isinstance(row, dict) and row.get("s") == ticker:
            vals = row.get("d")
            if not isinstance(vals, list) or len(vals) != len(COLUMNS):
                raise NoData(f"phản hồi TradingView không đúng dạng cho {ticker}")
            return dict(zip(COLUMNS, vals))
    raise NoData(f"TradingView không có dữ liệu cho {ticker}")


def _screener(inst: Instrument) -> str:
    screener = SCREENERS.get(inst.tv_exchange)
    if screener is None:
        raise UnsupportedExchange(f"tv_exchange {inst.tv_exchange!r} của {inst.symbol} chưa hỗ trợ (cần một trong {sorted(SCREENERS)})")
    return screener


def _post_scan(screener: str, tickers: List[str], fetch: Optional[Fetcher]):
    body = json.dumps({"symbols": {"tickers": tickers}, "columns": COLUMNS}).encode()
    try:
        raw = (fetch or _http_post)(SCAN_URL.format(screener=screener), body)
        j = json.loads(raw)
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError, ValueError) as e:
        raise NoData(f"không lấy được dữ liệu TradingView ({type(e).__name__})") from e
    return j.get("data") if isinstance(j, dict) else None


def scan(inst: Instrument, fetch: Optional[Fetcher] = None) -> Dict[str, object]:
    """Gọi máy quét, trả dict cột → giá trị thô. Lỗi mạng/HTTP/JSON/không có mã → NoData."""
    screener = _screener(inst)
    ticker = f"{inst.tv_exchange}:{inst.tv_symbol}"
    return _row_cols(ticker, _post_scan(screener, [ticker], fetch))


def scan_many(insts: Sequence[Instrument], fetch: Optional[Fetcher] = None) -> Dict[str, object]:
    """Một yêu cầu cho mỗi screener (nhóm theo screener, US-01). Trả {mã XM: dict cột | NoData}:
    lỗi của một nhóm/một mã không làm hỏng mã khác. Không ném NoData; tv_exchange lạ -> UnsupportedExchange trong giá trị."""
    out: Dict[str, object] = {}
    groups: Dict[str, List[Instrument]] = {}
    for inst in insts:
        try:
            groups.setdefault(_screener(inst), []).append(inst)
        except UnsupportedExchange as e:
            out[inst.symbol] = e
    for screener, members in groups.items():
        tickers = [f"{i.tv_exchange}:{i.tv_symbol}" for i in members]
        try:
            rows = _post_scan(screener, tickers, fetch)
        except NoData as e:
            for i in members:
                out[i.symbol] = e
            continue
        for i, tk in zip(members, tickers):
            try:
                out[i.symbol] = _row_cols(tk, rows)
            except NoData as e:
                out[i.symbol] = e
    return out


def analyze(inst: Instrument, now: Optional[datetime] = None, fetch: Optional[Fetcher] = None,
            holiday_check: bool = False, calendar_fetch=None, prefetched=None, strategy=None) -> TvResult:
    """`prefetched`: kết quả của scan_many cho mã này (dict cột hoặc NoData) thay cho gọi máy quét riêng."""
    strat = strategy or strategy_mod.load()
    now = (now or _now()).astimezone(timezone.utc)
    try:
        if isinstance(prefetched, NoData):
            raise prefetched
        cols = prefetched if isinstance(prefetched, dict) else scan(inst, fetch)
    except NoData as e:
        return TvResult(False, codes.NO_DATA, f"Không có dữ liệu: {e}. Không đưa mức giá.")

    price, atr = _pos(cols["close"]), _pos(cols["ATR|60"])
    dg = inst.digits
    # kiểm SAU khi làm tròn: số dương rất nhỏ có thể tròn về 0
    price_q = _q(price, dg) if price is not None else None
    atr_q = _q(atr, dg + 1) if atr is not None else None
    missing = []
    if not price_q:
        missing.append("close")
    if not atr_q:
        missing.append("ATR|60")
    scores = {}
    for k, tf in TFS:
        s = _num(cols[f"Recommend.All|{tf}"])
        if s is None or abs(s) > 1:
            missing.append(f"Recommend.All|{tf}")
        scores[k] = s
    if missing:
        return TvResult(False, codes.NO_DATA,
                        f"Không có dữ liệu: TradingView thiếu {', '.join(missing)}. Không đưa mức giá.")

    bias = {k: bias_from_score(s, strat.bias_threshold) for k, s in scores.items()}
    conclusion = analysis.conclude(bias["h4"], bias["h1"], bias["m15"], strat.require_m15)
    filtered = ""
    if conclusion != analysis.STAND_ASIDE:  # bộ lọc của strategy.yaml (mặc định: không lọc gì)
        if not strat.symbol_enabled(inst.symbol):
            conclusion, filtered = analysis.STAND_ASIDE, " Mã này không nằm trong symbols_enabled của strategy.yaml."
        elif not strat.in_session(now.hour):
            conclusion, filtered = analysis.STAND_ASIDE, " Ngoài giờ phiên sessions_utc của strategy.yaml."
    pivots = {}
    for key, col in zip(PIVOT_KEYS, _PIVOT_COLS):
        v = _pos(cols[f"Pivot.M.Classic.{col}|{PIVOT_RES}"])
        pivots[key] = _q(v, dg) if v is not None else None
    sup, res = analysis.filter_levels(price_q, [v for v in pivots.values() if v is not None], atr_q)

    mode = cols["update_mode"] if isinstance(cols["update_mode"], str) else None
    market = session.market_status(inst.symbol, now, inst.session)
    # `time` của máy quét = giờ MỞ nến ngày hiện tại (không phải giờ tick cuối): chỉ để tham khảo và chặn dữ liệu cũ
    t, bar_time, bar_dt = _num(cols["time"]), None, None
    if t is not None and t > 0:
        try:
            bar_dt = datetime.fromtimestamp(int(t), timezone.utc)
            bar_time = bar_dt.isoformat()
        except (OverflowError, OSError, ValueError):
            bar_dt = bar_time = None
    stale = bar_dt is not None and now - bar_dt > STALE_BAR
    # thị trường đóng thì máy quét vẫn có thể báo "streaming": giá chỉ là giá đóng cửa gần nhất;
    # nến ngày cũ hơn 4 ngày = nguồn đóng băng (vd. chỉ số tiền mặt ngoài giờ), không coi là thời gian thực
    realtime = mode == REALTIME_MODE and market == session.OPEN and not stale
    warnings = [] if realtime else [codes.DATA_DELAYED]
    holiday = False
    if holiday_check:
        try:  # lịch lỗi thì bỏ qua yên lặng (kế hoạch đã có chặn `deviation`)
            holiday = econ_calendar.holiday_today(inst.symbol, now, fetch=calendar_fetch)
        except econ_calendar.CalendarError:
            holiday = False
    if holiday:  # chỉ cảnh báo thanh khoản; `realtime` chỉ nói về độ mới dữ liệu (quyết định 06/12)
        warnings.append(codes.HOLIDAY)
    rsi = {}
    for k, tf in TFS:
        r = _num(cols[f"RSI|{tf}"])
        rsi[k] = float(r.quantize(Decimal("0.1"))) if r is not None and 0 <= r <= 100 else None

    data = {
        "symbol": inst.symbol, "source": f"{inst.tv_exchange}:{inst.tv_symbol}",
        "screener": SCREENERS[inst.tv_exchange],
        "fetched_utc": now.isoformat(), "fetched_vn": now.astimezone(VN).strftime("%H:%M %d/%m"),
        "update_mode": mode, "market": market, "realtime": realtime, "holiday_today": holiday, "bar_time_utc": bar_time,
        "price": float(price_q), "price_mt5": mt5_num(price_q, dg),
        "atr_h1": float(atr_q), "max_distance": float(analysis.ATR_MULT * atr_q),
        "rsi": rsi, "score": {k: float(s.quantize(Decimal("0.001"))) for k, s in scores.items()},
        "bias": bias, "conclusion": conclusion,
        "pivots": {k: (float(v) if v is not None else None) for k, v in pivots.items()},
        "supports": [float(x) for x in sup], "resistances": [float(x) for x in res],
        "supports_mt5": [mt5_num(x, dg) for x in sup], "resistances_mt5": [mt5_num(x, dg) for x in res],
    }
    msg = f"Kết luận: {conclusion}.{filtered}"
    if market != session.OPEN:
        msg = "Thị trường đang đóng: giá là giá đóng cửa gần nhất, không phân tích như giá trực tiếp. " + msg
    elif not realtime:
        msg += f" Dữ liệu không phải thời gian thực (update_mode={mode!r}{', nến cũ hơn 4 ngày' if stale else ''})."
    if holiday:
        msg += " Hôm nay là ngày lễ của một đồng tiền của mã (HOLIDAY): thanh khoản mỏng, giá dễ giật."
    if not sup and not res:
        msg += " Không còn mức nào trong 2 x ATR H1: không đưa mức giá."
    return TvResult(True, codes.OK, msg, warnings, data)


def to_text(r: TvResult) -> str:
    if not r.ok:
        return f"TỪ CHỐI [{r.reason_code}]: {r.message}"
    d = r.data
    rt = ("real-time" if d["realtime"] else
          "THỊ TRƯỜNG ĐÓNG" if d["market"] != session.OPEN else f"DELAYED ({d['update_mode']})")
    if d.get("holiday_today"):
        rt += " · NGÀY LỄ (thanh khoản mỏng)"
    b = d["bias"]
    return "\n".join([
        f"{d['symbol']} — dữ liệu TradingView {d['source']}, lấy lúc {d['fetched_vn']} (giờ VN), {rt}",
        f"Giá: {d['price_mt5']} · ATR H1: {d['atr_h1']} · RSI H4/H1/M15: {d['rsi']['h4']}/{d['rsi']['h1']}/{d['rsi']['m15']}",
        f"Xu hướng H4/H1/M15: {b['h4']}/{b['h1']}/{b['m15']} → Kết luận: {d['conclusion']}",
        f"Hỗ trợ: {', '.join(d['supports_mt5']) or 'không có'} · Kháng cự: {', '.join(d['resistances_mt5']) or 'không có'}",
        r.message,
    ])
