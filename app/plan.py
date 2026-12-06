"""Kế hoạch lệnh (US-03): ghép phân tích (US-02) với tính lot (US-04). Thuần Python, Decimal.

Giá entry/sl/tp/xm_price là giá BÁN (bid) của XM. `now` được truyền vào để test.
Thứ tự xử lý, dừng ở luật đầu tiên bị vi phạm:
mã -> lệch giá -> logic mức -> loại lệnh -> R:R -> lot (risk.calc_lot) -> biên < 30% -> hạn hiệu lực
-> lịch tin (US-14: NEWS_BLACKOUT từ chối; NEWS_SOON/HOLIDAY/NEWS_UNKNOWN chỉ cảnh báo).
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Decimal, localcontext
from pathlib import Path
from typing import List, Optional

import yaml

from . import codes, econ_calendar, price_check, strategy as strategy_mod
from .fmt import floor_dp, mt5_num, vn
from .instruments import InstrumentsConfig, load_config
from .risk import RiskResult, calc_lot

D = Decimal
MIN_RR = D("1.5")
TIME_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "xm_server_time.yaml"
VN_TZ = _dt.timezone(_dt.timedelta(hours=7))
MAX_ABS = D("1e9")
BLACKOUT_S = 15 * 60  # tin High trong ±15 phút (đúng 15 phút vẫn chặn)
NEWS_LOOKAHEAD_H = 24


@dataclass
class PlanResult:
    ok: bool
    reason_code: str
    message: str
    warnings: List[str] = field(default_factory=list)
    plan: Optional[dict] = None
    risk: Optional[RiskResult] = None
    extra: Optional[dict] = None  # vd. rr/rr_display khi RR_TOO_LOW
    news: Optional[dict] = None   # {checked, blackout, next_high, holiday}; None khi --no-news-check


def _nth_sunday(year: int, month: int, n: int) -> _dt.date:
    d = _dt.date(year, month, 1)
    first = d + _dt.timedelta(days=(6 - d.weekday()) % 7)
    return first + _dt.timedelta(weeks=n - 1)


def load_time_config(path=None) -> dict:
    with open(path or TIME_CONFIG_PATH, encoding="utf-8") as fh:
        c = yaml.safe_load(fh)
    for k in ("verified", "winter_offset_hours", "summer_offset_hours"):
        if not isinstance(c, dict) or k not in c:
            raise ValueError(f"xm_server_time.yaml: thiếu trường {k}")
    return c


def server_offset_hours(t_utc: _dt.datetime, tcfg: dict) -> int:
    """GMT+2 mùa đông, GMT+3 từ Chủ nhật thứ 2 tháng 3 đến Chủ nhật đầu tháng 11 (xấp xỉ, 00:00 UTC)."""
    y = t_utc.year
    start = _dt.datetime.combine(_nth_sunday(y, 3, 2), _dt.time(), tzinfo=_dt.timezone.utc)
    end = _dt.datetime.combine(_nth_sunday(y, 11, 1), _dt.time(), tzinfo=_dt.timezone.utc)
    return int(tcfg["summer_offset_hours"] if start <= t_utc < end else tcfg["winter_offset_hours"])


def _fmt_time(t: _dt.datetime) -> str:
    return t.strftime("%H:%M %d/%m")


def sl_offset(symbol, side, level, atr_h1, config: Optional[InstrumentsConfig] = None,
              atr_mult=None) -> dict:
    """SL ngoài mức cản `level` thêm max(spread, sl_atr_mult x ATR H1) (mặc định 0,5; strategy.yaml);
    làm tròn về phía xa giá (an toàn)."""
    cfg = config or load_config()
    sym = str(symbol).upper()
    inst = cfg.instruments.get(sym)
    if inst is None:
        raise price_check.UnsupportedSymbol(f"mã {sym!r} không có trong config/instruments.yaml")
    if side not in ("buy", "sell"):
        raise ValueError("side phải là buy hoặc sell")
    level, atr = D(str(level)), D(str(atr_h1))
    if not (level.is_finite() and atr.is_finite()) or level <= 0 or atr <= 0 or level > MAX_ABS or atr > MAX_ABS:
        raise ValueError("level và atr_h1 phải là số hữu hạn > 0")
    mult = strategy_mod.load().sl_atr_mult if atr_mult is None else D(str(atr_mult))
    off = max(inst.spread_ref, mult * atr)
    q = D(1).scaleb(-inst.digits)
    if side == "buy":
        sl = (level - off).quantize(q, rounding=ROUND_FLOOR)
    else:
        sl = (level + off).quantize(q, rounding=ROUND_CEILING)
    return {"symbol": sym, "side": side, "level": level, "atr_h1": atr, "spread": inst.spread_ref,
            "offset": off, "sl": sl, "sl_mt5": mt5_num(sl, inst.digits), "digits": inst.digits}


def rr_parts(entry, sl, tp, spread):
    """(tử, mẫu) của R:R sau spread: (|tp - vào| - spread, |vào - sl| + spread). R:R = tử / mẫu.
    Dùng chung cho plan và backtest (US-09) để công thức chỉ nằm một chỗ."""
    return abs(tp - entry) - spread, abs(entry - sl) + spread


def rr_ok(entry, sl, tp, spread, min_rr=None) -> bool:
    """R:R >= min_rr (mặc định MIN_RR = 1,5; so sánh giá trị chính xác, không chia)."""
    num, den = rr_parts(entry, sl, tp, spread)
    return num >= (MIN_RR if min_rr is None else D(str(min_rr))) * den


def _refuse(code, msg, warnings=(), risk=None, news=None) -> PlanResult:
    return PlanResult(False, code, msg, list(warnings), None, risk, news=news)


def plan(symbol, side, entry, sl, tp, tv_price, xm_price, equity, peak, *, open_risk=0,
         free_margin=None, valid_hours=4, order="auto", allow_low_buffer=False,
         now: Optional[_dt.datetime] = None, config: Optional[InstrumentsConfig] = None,
         time_config: Optional[dict] = None, news_check: bool = True, allow_news: bool = False,
         news_fetch=None, strategy=None) -> PlanResult:
    with localcontext() as ctx:
        ctx.prec = 40
        return _plan(symbol, side, entry, sl, tp, tv_price, xm_price, equity, peak, open_risk,
                     free_margin, valid_hours, order, allow_low_buffer, now, config, time_config,
                     news_check, allow_news, news_fetch, strategy or strategy_mod.load())


def _plan(symbol, side, entry, sl, tp, tv_price, xm_price, equity, peak, open_risk, free_margin,
          valid_hours, order, allow_low_buffer, now, config, time_config, news_check=False,
          allow_news=False, news_fetch=None, strat=None) -> PlanResult:
    cfg = config or load_config()
    sym = str(symbol).strip().upper()
    side = str(side).strip().lower()
    order = str(order).strip().lower()
    if side not in ("buy", "sell"):
        raise ValueError("side phải là buy hoặc sell")
    if order not in ("auto", "market"):
        raise ValueError("order phải là auto hoặc market")
    nums = {"entry": entry, "sl": sl, "tp": tp, "tv_price": tv_price, "xm_price": xm_price}
    for name, v in nums.items():
        v = D(str(v))
        if not v.is_finite() or v <= 0 or v > MAX_ABS:
            raise ValueError(f"{name} phải là số hữu hạn > 0")
        nums[name] = v
    entry, sl, tp, tv, xm = (nums[k] for k in ("entry", "sl", "tp", "tv_price", "xm_price"))
    hours = D(str(valid_hours))
    if not hours.is_finite() or hours <= 0 or hours > 24 * 7:
        raise ValueError("valid_hours phải trong khoảng (0; 168]")
    now = now or _dt.datetime.now(_dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=_dt.timezone.utc)

    # 1. mã
    inst = cfg.instruments.get(sym)
    if inst is None or inst.quote_type == "CROSS":
        return _refuse(codes.UNSUPPORTED_SYMBOL, f"Mã {sym} không hỗ trợ.")
    if not inst.spec_verified:  # US-01: mã mới chưa có Spec thật, không tính lot
        return _refuse(codes.SPEC_UNVERIFIED, f"Mã {sym} chưa có Specification thật (spec_verified: false): "
                       "chụp Specification mã này trên app XM để mở tính lot.")
    spread = inst.spread_ref
    warnings: List[str] = []

    # 3. lệch giá TradingView so với XM
    dv = price_check.deviation(sym, tv, xm, cfg)
    shifted = False
    if dv.level == price_check.REJECT:
        return _refuse(codes.PRICE_DEVIATION,
                       f"Giá XM lệch giá TradingView {vn(dv.dev_spreads, 1)} spread (> 3): dữ liệu lệch hoặc cũ, "
                       "hỏi lại sau 1-2 phút.")
    if dv.level == price_check.WARN:
        shifted = True
        warnings.append(codes.PRICE_DEVIATION)
        entry, sl, tp = entry + dv.dev, sl + dv.dev, tp + dv.dev

    # làm tròn theo digits: SL ra xa vào, TP về phía vào, vào gần nhất; mọi tính toán dùng giá đã làm tròn
    q = D(1).scaleb(-inst.digits)
    entry = entry.quantize(q, rounding=ROUND_HALF_EVEN)
    if side == "buy":
        sl, tp = sl.quantize(q, rounding=ROUND_FLOOR), tp.quantize(q, rounding=ROUND_FLOOR)
    else:
        sl, tp = sl.quantize(q, rounding=ROUND_CEILING), tp.quantize(q, rounding=ROUND_CEILING)

    # 4. logic mức
    ok_levels = (sl < entry < tp) if side == "buy" else (tp < entry < sl)
    if not ok_levels:
        need = "SL < vào < TP" if side == "buy" else "TP < vào < SL"
        return _refuse(codes.BAD_LEVELS, f"Lệnh {'mua' if side == 'buy' else 'bán'} cần {need}.", warnings)

    # 5. loại lệnh (so với giá XM)
    gap = entry - xm
    if abs(gap) <= spread:
        order_type = "MARKET"
    elif order == "market":
        return _refuse(codes.PRICE_DEVIATION,
                       "Giá vào cách giá XM hơn 1 spread, không thể vào lệnh thị trường.", warnings)
    elif side == "buy":
        order_type = "BUY LIMIT" if gap < 0 else "BUY STOP"
    else:
        order_type = "SELL LIMIT" if gap > 0 else "SELL STOP"

    # 6. R:R (so sánh bằng giá trị chính xác)
    num, den = rr_parts(entry, sl, tp, spread)
    rr = num / den
    rr_disp = vn(floor_dp(rr, 2), 2)
    if not rr_ok(entry, sl, tp, spread, strat.min_rr):
        r = _refuse(codes.RR_TOO_LOW, f"R:R {rr_disp} thấp hơn {vn(strat.min_rr.normalize(), 1)}: không đưa kế hoạch.",
                    warnings)
        r.extra = {"rr": rr, "rr_display": rr_disp}
        return r
    if strat.min_sl_spread_ratio > 0 and abs(entry - sl) < strat.min_sl_spread_ratio * spread:
        return _refuse(codes.SL_TOO_TIGHT, f"SL cách vào chưa tới {vn(strat.min_sl_spread_ratio.normalize(), 1)} "
                       "lần spread: spread ăn quá nhiều rủi ro, không đưa kế hoạch.", warnings)

    # 7. lot
    risk = calc_lot(sym, equity, peak, entry, sl, open_risk=open_risk, free_margin=free_margin, config=cfg)
    if not risk.ok:
        return _refuse(risk.reason_code, risk.message, warnings, risk)
    warnings += [w for w in risk.warnings if w not in warnings]

    # 8. biên < 30%
    if risk.buffer_pct < 30:
        if not allow_low_buffer:
            warnings = [w for w in warnings if w != codes.BUFFER_LOW]
            return _refuse(codes.BUFFER_LOW, "Biên còn dưới 30%: chỉ nên giảm hoặc đóng vị thế.",
                           warnings, risk)

    # 9. hạn hiệu lực
    tcfg = time_config or load_time_config()
    exp = now + _dt.timedelta(hours=float(hours))
    exp_utc = exp.astimezone(_dt.timezone.utc)
    off = server_offset_hours(exp_utc, tcfg)
    exp_vn = exp_utc.astimezone(VN_TZ)
    exp_srv = exp_utc.astimezone(_dt.timezone(_dt.timedelta(hours=off)))

    # 10. lịch tin (sau mọi luật cũ, trước khi trả ok)
    news, news_msg = None, ""
    if news_check:
        news, news_warns, news_msg, blocked = _check_news(sym, now, float(hours), cfg, news_fetch, allow_news)
        if blocked:
            return _refuse(codes.NEWS_BLACKOUT, blocked, warnings, risk, news)
        warnings += [w for w in news_warns if w not in warnings]

    digits = inst.digits
    lot_dp = max(0, -inst.lot_step.as_tuple().exponent)
    buffer_after = risk.buffer - risk.loss_at_sl
    reason = risk.reason_code  # OK hoặc MARGIN_LIMITED (vẫn ok=true)
    p = {
        "symbol": sym, "side": side, "order_type": order_type,
        "entry": entry, "sl": sl, "tp": tp,
        "entry_mt5": mt5_num(entry, digits), "sl_mt5": mt5_num(sl, digits), "tp_mt5": mt5_num(tp, digits),
        "lot": risk.lot, "lot_mt5": mt5_num(risk.lot, lot_dp),
        "rr": rr, "rr_display": rr_disp,
        "loss_at_sl": risk.loss_at_sl, "loss_pct_of_buffer": risk.loss_pct_of_buffer,
        "buffer_after": buffer_after,
        "deviation": dv.dev, "dev_mt5": mt5_num(dv.dev, digits), "dev_spreads": dv.dev_spreads, "shifted": shifted,
        "spread": spread, "valid_hours": hours,
        "expires_vn": _fmt_time(exp_vn), "expires_server": _fmt_time(exp_srv),
        "server_offset_hours": off, "server_time_verified": bool(tcfg["verified"]) and (
            off == int(tcfg["winter_offset_hours"]) or bool(tcfg.get("summer_verified", False))),
    }
    if news is not None:
        p["news"] = news
    return PlanResult(True, reason, "Kế hoạch lệnh hợp lệ." + news_msg, warnings, p, risk, news=news)


def _check_news(sym, now, hours, cfg, fetch, allow_news):
    """-> (news, warnings, thông điệp thêm, lý do chặn hoặc ""). Lịch lỗi → NEWS_UNKNOWN, không chặn."""
    news = {"checked": False, "blackout": False, "next_high": None, "holiday": False}
    try:
        cal = econ_calendar.load(fetch)
        rows = econ_calendar.events(sym, now, max(NEWS_LOOKAHEAD_H, hours), BLACKOUT_S / 3600, cal=cal, config=cfg)
        holiday = econ_calendar.holiday_today(sym, now, cal=cal, config=cfg)
    except econ_calendar.CalendarError:
        return (news, [codes.NEWS_UNKNOWN],
                " Không kiểm được lịch tin (NEWS_UNKNOWN): tự kiểm tin trước khi đặt lệnh.", "")
    high = [r for r in rows if r["impact"] == "High"]
    black = [r for r in high if abs(r["_seconds"]) <= BLACKOUT_S]
    soon = [r for r in high if BLACKOUT_S < r["_seconds"] <= hours * 3600]
    nxt = next((r for r in high if r["_seconds"] > 0), None)
    news.update(checked=True, blackout=bool(black), holiday=holiday,
                next_high=econ_calendar.public([nxt])[0] if nxt else None)
    desc = lambda rs: "; ".join(f"{r['title']} ({r['currency']}) {r['time_vn']} giờ VN" for r in rs)
    warns, msg = [], ""
    if black:
        if not allow_news:
            return news, [], "", (f"Tin mạnh trong ±15 phút: {desc(black)}. Không vào lệnh quanh tin "
                                  "(ghi đè bằng --allow-news nếu tự chịu).")
        warns.append(codes.NEWS_BLACKOUT)
        msg += f" Cảnh báo: đang trong ±15 phút quanh tin mạnh ({desc(black)}), đã ghi đè."
    if soon:
        warns.append(codes.NEWS_SOON)
        msg += f" Cảnh báo: tin mạnh sắp ra trong hạn hiệu lực: {desc(soon)}."
    if holiday:
        warns.append(codes.HOLIDAY)
        msg += " Cảnh báo: hôm nay là ngày lễ của một đồng tiền của mã: thanh khoản mỏng, dữ liệu có thể không thời gian thực."
    return news, warns, msg, ""


def to_text(res: PlanResult) -> str:
    """Khuôn trả lời của brief (chưa gồm DISCLAIMER; CLI thêm ở cuối)."""
    if not res.ok:
        return f"TỪ CHỐI [{res.reason_code}]: {res.message}"
    p, r = res.plan, res.risk
    L = [
        f"KẾ HOẠCH LỆNH — {p['symbol']} (tên trên XM)",
        f"Loại: {p['order_type']} · Hướng: {'MUA' if p['side'] == 'buy' else 'BÁN'}",
        f"Vào: {p['entry_mt5']} · SL: {p['sl_mt5']} · TP: {p['tp_mt5']}",
        f"Khối lượng: {p['lot_mt5']} lot · Lỗ nếu dính SL: {vn(r.loss_at_sl)} USD "
        f"({vn(r.loss_pct_of_buffer, 1)}% biên) · R:R {p['rr_display']}",
        f"Biên còn lại sau lệnh: {vn(floor_dp(p['buffer_after']))} USD",
        f"Hiệu lực đến: {p['expires_vn']} giờ VN = {p['expires_server']} giờ máy chủ XM — quá giờ thì bỏ",
        "Trước khi đặt: kiểm tra giá MUA/BÁN trên trang thi; lệch > 1 spread thì hỏi lại.",
    ]
    if p["shifted"]:
        L.append(f"Cảnh báo: giá XM lệch giá TradingView {vn(p['dev_spreads'], 2)} spread; "
                 f"đã dời vào/SL/TP thêm {p['deviation']} (PRICE_DEVIATION).")
    if codes.MARGIN_LIMITED in res.warnings:
        L.append("Cảnh báo: lot đã giảm cho vừa margin khả dụng (MARGIN_LIMITED).")
    if codes.BUFFER_LOW in res.warnings:
        L.append("Cảnh báo: biên còn dưới 30%, chỉ nên giảm hoặc đóng vị thế (BUFFER_LOW, đã ghi đè).")
    if res.message != "Kế hoạch lệnh hợp lệ.":
        L.append(res.message[len("Kế hoạch lệnh hợp lệ."):].strip())
    if not p["server_time_verified"]:
        L.append("Lưu ý: giờ máy chủ XM chưa xác nhận; đối chiếu đồng hồ trên trang thi.")
    return "\n".join(L)
