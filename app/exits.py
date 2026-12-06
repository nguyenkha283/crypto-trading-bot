"""Gợi ý giữ / cân nhắc đóng / dời SL cho lệnh đang mở (US-17). Thuần Python, KHÔNG mạng, không đọc đồng hồ.

Dữ liệu (`tv_data` = `TvResult.data`, `news` = hàng của `econ_calendar.events`, `buffer_pct`) do nơi gọi truyền vào.
Chỉ là gợi ý quản lý rủi ro: người dùng tự quyết. Quy tắc cố định:
- Dữ liệu không thời gian thực (DATA_DELAYED) hoặc không có (NO_DATA): KHÔNG gợi ý, nói rõ lý do.
- Không bao giờ khuyên dời SL ra xa giá; chỉ khuyên dời về hòa vốn (phía có lợi) và chỉ khi nó gần giá hơn SL hiện tại.
- Mỗi gợi ý có `edge_status` của chính quy tắc (config/exit_rules.yaml), lý do và số liệu.
- Khoảng cách chỉ là chênh giá (không phải tiền); mọi số tiền vẫn chỉ lấy từ `pos-list`/`plan`.
Thứ tự gợi ý cố định: TREND_REVERSED, NEWS_SOON, NEAR_TARGET, NEAR_SL, PROFIT_LOCK, MARGIN_LOW (rồi các dòng SKIPPED).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import yaml

from . import codes

D = Decimal
CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "exit_rules.yaml"
EDGE_STATUSES = ("unproven", "proven_oos")
RULES = (codes.TREND_REVERSED, codes.NEWS_SOON, codes.NEAR_TARGET, codes.NEAR_SL, codes.PROFIT_LOCK, codes.MARGIN_LOW)
KEYS = ("news_minutes", "near_atr", "profit_lock_r", "margin_low_pct", "edge_status")
MAX_ABS = D("1e12")

# hành động
CLOSE = "CLOSE_CONSIDER"      # cân nhắc đóng
CLOSE_OR_BE = "CLOSE_OR_BE"   # cân nhắc đóng hoặc dời SL về hòa vốn
PARTIAL = "PARTIAL_OR_CLOSE"  # cân nhắc chốt một phần/đóng
CHECK = "CHECK"               # nhắc kiểm tra, không dời SL ra xa
MOVE_BE = "MOVE_SL_BREAKEVEN"
REDUCE = "REDUCE"             # cân nhắc giảm lệnh
HOLD = "HOLD"
NONE = "NONE"                 # không gợi ý (dữ liệu trễ / không có)
SKIPPED = "SKIPPED"           # quy tắc không kiểm được (thiếu equity/đỉnh, thiếu lịch tin)


class ExitConfigError(Exception):
    """exit_rules.yaml thiếu/sai tham số."""


@dataclass(frozen=True)
class ExitConfig:
    news_minutes: Decimal = D(30)
    near_atr: Decimal = D("0.25")
    profit_lock_r: Decimal = D(1)
    margin_low_pct: Decimal = D(30)
    edge_status: Dict[str, str] = field(default_factory=lambda: {r: "unproven" for r in RULES})


@dataclass
class Advice:
    code: str
    action: str
    reason: str
    numbers: Dict[str, Any] = field(default_factory=dict)
    edge_status: str = "unproven"

    def to_dict(self) -> dict:
        return {"code": self.code, "action": self.action, "reason": self.reason, "numbers": dict(self.numbers),
                "edge_status": self.edge_status}


def _num(d: dict, key: str, hi: Decimal, default: Decimal) -> Decimal:
    v = d.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float, Decimal)):
        raise ExitConfigError(f"exit_rules.yaml: {key} phải là số, nhận {v!r}")
    try:
        x = D(str(v))
    except InvalidOperation:
        raise ExitConfigError(f"exit_rules.yaml: {key} không phải số: {v!r}")
    if not x.is_finite() or x <= 0 or x > hi:
        raise ExitConfigError(f"exit_rules.yaml: {key} phải trong (0; {hi}], nhận {v!r}")
    return x


def from_dict(d: Any) -> ExitConfig:
    if not isinstance(d, dict):
        raise ExitConfigError("exit_rules.yaml: nội dung phải là một bảng khóa: giá trị")
    unknown = sorted(set(d) - set(KEYS))
    if unknown:
        raise ExitConfigError(f"exit_rules.yaml: khóa lạ {unknown}; hợp lệ: {list(KEYS)}")
    base = ExitConfig()
    es = d.get("edge_status", {})
    if not isinstance(es, dict):
        raise ExitConfigError("exit_rules.yaml: edge_status phải là bảng {mã quy tắc: unproven|proven_oos}")
    bad = sorted(str(k) for k in set(es) - set(RULES))
    if bad:
        raise ExitConfigError(f"exit_rules.yaml: edge_status có quy tắc lạ {bad}; hợp lệ: {list(RULES)}")
    status = dict(base.edge_status)
    for k, v in es.items():
        if v not in EDGE_STATUSES:
            raise ExitConfigError(f"exit_rules.yaml: edge_status.{k} phải thuộc {EDGE_STATUSES}, nhận {v!r}")
        status[k] = v
    return ExitConfig(news_minutes=_num(d, "news_minutes", D(1440), base.news_minutes),
                      near_atr=_num(d, "near_atr", D(10), base.near_atr),
                      profit_lock_r=_num(d, "profit_lock_r", D(100), base.profit_lock_r),
                      margin_low_pct=_num(d, "margin_low_pct", D(100), base.margin_low_pct), edge_status=status)


def load(path=None) -> ExitConfig:
    p = Path(path) if path else CONFIG_PATH
    try:
        with open(p, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except yaml.YAMLError as e:
        raise ExitConfigError(f"exit_rules.yaml không đọc được: {e}") from e
    except FileNotFoundError as e:
        raise ExitConfigError(f"thiếu {p}") from e
    return from_dict(data)


# ---------- quy tắc ----------

def _dec(v) -> Optional[Decimal]:
    try:
        x = D(str(v))
    except (InvalidOperation, ValueError):
        return None
    return x if x.is_finite() and abs(x) <= MAX_ABS else None


def _r2(x: Decimal) -> float:
    return float(x.quantize(D("0.01"), rounding=ROUND_HALF_UP))


def _fl(x: Decimal) -> float:
    return float(x)


def _original_sl(pos: dict) -> Optional[Decimal]:
    """SL gốc (R cố định theo SL lúc vào): `from` của lần dời SL đầu tiên, nếu chưa dời thì SL hiện tại."""
    hist = pos.get("sl_history") or []
    src = hist[0].get("from") if hist else pos.get("sl")
    return None if src is None else _dec(src)


def evaluate(position: dict, tv_data: Optional[dict], news: Optional[Sequence[dict]], cfg: ExitConfig,
             buffer_pct: Optional[Decimal] = None) -> List[Advice]:
    """Gợi ý cho MỘT lệnh đang mở.

    position: một phần tử của danh mục (chuỗi số như pos-open ghi). tv_data: `TvResult.data` hoặc None (không có dữ liệu).
    news: hàng của `econ_calendar.events` (có impact, minutes_from_now/_seconds, title, currency) hoặc None (không kiểm được lịch).
    buffer_pct: % biên còn lại (từ `risk.buffer_stats`) hoặc None (không có equity/đỉnh -> bỏ MARGIN_LOW, nói rõ)."""
    es = cfg.edge_status
    if not isinstance(tv_data, dict):
        return [Advice(codes.NO_DATA, NONE, "Không có dữ liệu TradingView cho mã này: không gợi ý (không đoán).", {})]
    if not tv_data.get("realtime"):
        return [Advice(codes.DATA_DELAYED, NONE,
                       "Dữ liệu TradingView không phải thời gian thực (hoặc thị trường đóng): không gợi ý đóng lệnh.",
                       {"update_mode": tv_data.get("update_mode"), "market": tv_data.get("market")})]
    price, atr = _dec(tv_data.get("price")), _dec(tv_data.get("atr_h1"))
    entry = _dec(position.get("entry"))
    if price is None or atr is None or entry is None or price <= 0 or atr <= 0 or entry <= 0:
        return [Advice(codes.NO_DATA, NONE, "Thiếu giá/ATR H1 hợp lệ: không gợi ý (không đoán).", {})]
    buy = position["side"] == "buy"
    sgn = 1 if buy else -1
    sl = _dec(position["sl"]) if position.get("sl") is not None else None
    tp = _dec(position["tp"]) if position.get("tp") is not None else None
    profit = sgn * (price - entry)  # > 0: đang lãi (chênh giá)
    near = cfg.near_atr * atr
    out: List[Advice] = []

    def add(code, action, reason, numbers):
        out.append(Advice(code, action, reason, numbers, es.get(code, "unproven")))

    # TREND_REVERSED
    bias = tv_data.get("bias") or {}
    against = "down" if buy else "up"
    if bias.get("h4") == against and bias.get("h1") == against:
        add(codes.TREND_REVERSED, CLOSE,
            f"H4 và H1 cùng ngược chiều lệnh {position['side']} (H4 {bias['h4']}, H1 {bias['h1']}): cân nhắc đóng.",
            {"bias_h4": bias["h4"], "bias_h1": bias["h1"], "score_h4": (tv_data.get("score") or {}).get("h4"),
             "score_h1": (tv_data.get("score") or {}).get("h1")})

    # NEWS_SOON
    skipped: List[Advice] = []
    if news is None:
        skipped.append(Advice(codes.NEWS_SOON, SKIPPED, "Không kiểm được lịch tin (NEWS_UNKNOWN): bỏ qua NEWS_SOON.", {}, es[codes.NEWS_SOON]))
    else:
        lim = cfg.news_minutes * 60
        soon = []
        for e in news:
            secs = _dec(e["_seconds"]) if "_seconds" in e else None
            if secs is None and e.get("minutes_from_now") is not None:
                m = _dec(e["minutes_from_now"])
                secs = None if m is None else m * 60
            if e.get("impact") == "High" and secs is not None and 0 <= secs <= lim:
                soon.append((secs, e))
        if soon:
            secs, e = min(soon, key=lambda x: x[0])
            # hòa vốn chỉ khi đang lãi và SL hiện tại còn ở phía lỗ của giá vào (SL mới sẽ gần giá hơn SL cũ)
            can_be = profit > 0 and (sl is None or sgn * (entry - sl) > 0)
            mins = int(secs // 60)
            add(codes.NEWS_SOON, CLOSE_OR_BE if can_be else CLOSE,
                f"Tin High {e.get('currency')} \"{e.get('title')}\" sau {mins} phút (trong {cfg.news_minutes.normalize():f} phút): "
                + ("cân nhắc đóng hoặc dời SL về hòa vốn." if can_be else "cân nhắc đóng (không dời SL ra xa)."),
                {"minutes_to_news": mins, "currency": e.get("currency"), "title": e.get("title"),
                 **({"breakeven_sl": _fl(entry)} if can_be else {})})

    # NEAR_TARGET: TP, hoặc (khi đang lãi) mức cản/hỗ trợ ngược chiều
    nums: Dict[str, Any] = {"atr_h1": _fl(atr), "threshold_atr": _fl(cfg.near_atr)}
    hit = False
    why = []
    if tp is not None:
        d_tp = sgn * (tp - price)
        nums["tp_distance"], nums["tp_distance_atr"] = _fl(d_tp), _r2(d_tp / atr)
        if d_tp <= near:
            hit = True
            why.append("giá đã tới/vượt TP" if d_tp <= 0 else f"giá cách TP {_r2(d_tp / atr)} ATR")
    if profit > 0:
        lv = [_dec(x) for x in (tv_data.get("resistances") if buy else tv_data.get("supports")) or []]
        ds = [sgn * (x - price) for x in lv if x is not None and sgn * (x - price) >= 0]
        if ds:
            d_lv = min(ds)
            nums["level_distance"], nums["level_distance_atr"] = _fl(d_lv), _r2(d_lv / atr)
            if d_lv <= near:
                hit = True
                why.append(f"giá cách vùng {'cản' if buy else 'hỗ trợ'} ngược chiều {_r2(d_lv / atr)} ATR")
    if hit:
        add(codes.NEAR_TARGET, PARTIAL, f"Sát mục tiêu (≤ {cfg.near_atr.normalize():f} ATR H1): " + "; ".join(why)
            + ": cân nhắc chốt một phần/đóng.", nums)

    # NEAR_SL / NO_SL
    if sl is None:
        add(codes.NO_SL, CHECK, "Lệnh không có SL: rủi ro không giới hạn; tự kiểm trên trang thi (bot không đề xuất mức).", {})
    else:
        d_sl = sgn * (price - sl)
        if d_sl <= near:
            add(codes.NEAR_SL, CHECK,
                ("Giá đã tới/vượt SL" if d_sl <= 0 else f"Giá cách SL {_r2(d_sl / atr)} ATR (≤ {cfg.near_atr.normalize():f})")
                + ": kiểm tra lệnh. Không khuyên dời SL ra xa.",
                {"sl_distance": _fl(d_sl), "sl_distance_atr": _r2(d_sl / atr), "atr_h1": _fl(atr),
                 "threshold_atr": _fl(cfg.near_atr)})

    # PROFIT_LOCK: lãi >= profit_lock_r x R, SL gốc cố định; chỉ khi SL hiện tại còn ở phía lỗ của giá vào
    sl0 = _original_sl(position)
    if sl is not None and sl0 is None:  # lệnh ban đầu không có SL: không có R để so
        skipped.append(Advice(codes.PROFIT_LOCK, SKIPPED,
                              "Lệnh ban đầu không có SL (không có R gốc): bỏ qua PROFIT_LOCK.", {}, es[codes.PROFIT_LOCK]))
    if sl0 is not None and sl is not None and sgn * (entry - sl0) > 0:
        r_dist = abs(entry - sl0)
        mult = profit / r_dist
        if mult >= cfg.profit_lock_r and sgn * (entry - sl) > 0:
            add(codes.PROFIT_LOCK, MOVE_BE,
                f"Lãi thả nổi {_r2(mult)} R (≥ {cfg.profit_lock_r.normalize():f} R): cân nhắc dời SL về hòa vốn {entry:f} "
                "(SL mới gần giá hơn SL hiện tại).",
                {"profit_r": _r2(mult), "r_distance": _fl(r_dist), "breakeven_sl": _fl(entry), "current_sl": _fl(sl)})

    # MARGIN_LOW
    if buffer_pct is None:
        skipped.append(Advice(codes.MARGIN_LOW, SKIPPED,
                              "Chưa có --equity và --peak: bỏ qua MARGIN_LOW (không đoán biên còn lại).", {}, es[codes.MARGIN_LOW]))
    elif buffer_pct < cfg.margin_low_pct:
        add(codes.MARGIN_LOW, REDUCE,
            f"Biên còn lại {_r2(buffer_pct)}% đỉnh (< {cfg.margin_low_pct.normalize():f}%): cân nhắc giảm lệnh.",
            {"buffer_pct": _r2(buffer_pct), "threshold_pct": _fl(cfg.margin_low_pct)})

    if not out:
        out.append(Advice(codes.HOLD, HOLD, "Không có tín hiệu đóng theo quy tắc.",
                          {"price": _fl(price), "atr_h1": _fl(atr)}, "unproven"))
    return out + skipped
