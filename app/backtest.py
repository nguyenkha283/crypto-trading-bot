"""Backtest quy tắc ra lệnh hiện tại của bot trên nến lịch sử (US-09). Thuần Python, không mạng.

Mô phỏng đúng quy tắc của skill, không nhìn trước: tại mỗi lần ĐÓNG nến H1, bias H4 (nến H4 gộp từ 1h, chỉ
nến đã đóng), H1, M15 (nến 15m đã đóng gần nhất) lấy từ điểm tái tạo (app/ta.py), ngưỡng ±0,1
(tv.bias_from_score) -> analysis.conclude. Mức = pivot Classic NGÀY (H/L/C ngày UTC trước đó), lọc
analysis.filter_levels với ATR H1. SL = plan.sl_offset, TP = mức cản đầu tiên theo hướng có R:R >= 1,5
(plan.rr_ok). Lot của tài khoản mô phỏng = risk.calc_lot (lot làm tròn xuống theo lot_step).

Quy ước (ghi rõ vì ảnh hưởng số liệu):
- Giá nến Yahoo coi là giá bid. Vào = close nến H1 vừa đóng. Spread chỉ tính vào R (như plan), không dịch giá.
- Một nến chạm cả SL và TP -> tính THUA. Nến mở gap qua SL vẫn khớp đúng SL (lạc quan; không mô phỏng trượt giá).
- Giữ tối đa 120 giờ, quá thì đóng ở close. Hết dữ liệu mà lệnh chưa xong thì bỏ lệnh (không tính).
- Nến H4 gộp từ 1h theo mốc 00/04/08/12/16/20 UTC (không phải mốc phiên của TradingView).
- Ngày pivot theo UTC; ngày có < 8 nến 1h (vd. mẩu Chủ nhật của forex) không dùng làm "ngày trước".
- Tham số quy tắc (ngưỡng bias, M15, SL, R:R tối thiểu, phiên, mã) lấy từ config/strategy.yaml (US-10) hoặc tham số
  `strategy`; phiên tính theo giờ UTC của thời điểm vào lệnh (giờ đóng nến H1).
- Tài khoản mô phỏng: equity chỉ đổi khi lệnh đóng; bỏ lệnh nếu calc_lot từ chối (vd. LOT_BELOW_MIN; không
  áp luật biên < 30% của plan để thấy rủi ro bị loại); sau khi bị loại (equity < 0,8 x đỉnh) thì dừng mô phỏng tài khoản, thống kê R vẫn chạy tiếp.
"""
from __future__ import annotations

import bisect
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
import os
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import analysis, plan as plan_mod, risk, strategy as strategy_mod, ta, tv
from .instruments import Instrument, InstrumentsConfig, load_config

D = Decimal
H1_S, M15_S, H4_S = 3600, 900, 14400
MAX_HOLD_S = 120 * 3600
MIN_DAY_BARS = 8
FEW_TRADES_N = 30
INITIAL_EQUITY = D(1000)
MODES = ("full", "h4h1")
# XMBOT_CACHE_DIR: đổi thư mục đệm (test chạy subprocess dùng để không đọc data/cache thật)
CACHE_DIR = Path(os.environ.get("XMBOT_CACHE_DIR") or Path(__file__).resolve().parent.parent / "data" / "cache")
CACHE_MODE = "h4h1"  # chỉ kết quả h4h1 toàn khoảng được ghi/đọc làm đệm cho `scan` (US-01)


class BacktestError(Exception):
    """Thiếu dữ liệu hoặc tham số sai."""


@dataclass
class Trade:
    side: str
    t_entry: int
    t_exit: int
    entry: Decimal
    sl: Decimal
    tp: Decimal
    exit_price: Decimal
    outcome: str  # "tp" | "sl" | "timeout"
    r: Decimal
    lot: Decimal = D(0)
    pnl: Decimal = D(0)


@dataclass
class BacktestResult:
    symbol: str
    mode: str
    bars: int
    period_from: Optional[int]
    period_to: Optional[int]
    trades: List[Trade] = field(default_factory=list)
    sim_equity_end: Decimal = INITIAL_EQUITY
    sim_max_drawdown_pct: Decimal = D(0)
    sim_breached: bool = False
    sim_breached_on: Optional[int] = None
    sim_skipped: int = 0


def iso(t: Optional[int]) -> Optional[str]:
    return None if t is None else datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def aggregate_h4(h1: Sequence[ta.Bar]) -> List[ta.Bar]:
    """Gộp nến 1h thành H4 theo mốc UTC. Nến H4 đầu ra có t = giờ mở của khối."""
    out: List[ta.Bar] = []
    for b in h1:
        k = b.t - b.t % H4_S
        if out and out[-1].t == k:
            p = out[-1]
            out[-1] = ta.Bar(k, p.o, max(p.h, b.h), min(p.l, b.l), b.c, p.v + b.v)
        else:
            out.append(ta.Bar(k, b.o, b.h, b.l, b.c, b.v))
    return out


def _q(x: float, digits: int) -> Decimal:
    return D(repr(float(x))).quantize(D(1).scaleb(-digits))


def daily_pivots(h1: Sequence[ta.Bar], digits: int) -> Dict[int, List[Decimal]]:
    """{ngày UTC (epoch/86400) -> 7 mức S3..R3 tính từ H/L/C của ngày hợp lệ gần nhất TRƯỚC ngày đó}."""
    days: Dict[int, List] = {}
    for b in h1:
        d = b.t // 86400
        e = days.setdefault(d, [b.h, b.l, b.c, 0])
        e[0], e[1], e[2], e[3] = max(e[0], b.h), min(e[1], b.l), b.c, e[3] + 1
    valid = sorted(d for d, e in days.items() if e[3] >= MIN_DAY_BARS)
    out: Dict[int, List[Decimal]] = {}
    prev: Optional[int] = None
    for d in sorted(days):
        if prev is not None:
            hi, lo, cl = (_q(x, digits + 2) for x in days[prev][:3])
            p = (hi + lo + cl) / 3
            rg = hi - lo
            lv = [lo - 2 * (hi - p), p - rg, 2 * p - hi, p, 2 * p - lo, p + rg, hi + 2 * (p - lo)]
            out[d] = [x.quantize(D(1).scaleb(-digits)) for x in lv]
        if d in valid:
            prev = d
    return out


def simulate_exit(bars: Sequence[ta.Bar], step: int, t_entry: int, side: str, entry: Decimal, sl: Decimal,
                  tp: Decimal, spread: Decimal, digits: int,
                  times: Optional[Sequence[int]] = None) -> Optional[Tuple[str, Decimal, int, Decimal]]:
    """Đi tiếp trên `bars` (nến độ dài `step` giây) từ giờ vào lệnh. Trả (outcome, giá thoát, giờ thoát, R)
    hoặc None nếu hết dữ liệu mà chưa xong. Nến chạm cả SL và TP -> thua."""
    num, den = plan_mod.rr_parts(entry, sl, tp, spread)
    sgn = 1 if side == "buy" else -1
    fsl, ftp = float(sl), float(tp)
    deadline = t_entry + MAX_HOLD_S
    j = bisect.bisect_left(times if times is not None else [b.t for b in bars], t_entry)
    for b in bars[j:]:
        hit_sl = b.l <= fsl if side == "buy" else b.h >= fsl
        hit_tp = b.h >= ftp if side == "buy" else b.l <= ftp
        end = b.t + step
        if hit_sl:  # gồm cả trường hợp chạm cả hai: bảo thủ
            return "sl", sl, end, D(-1)
        if hit_tp:
            return "tp", tp, end, num / den
        if end >= deadline:
            px = _q(b.c, digits)
            return "timeout", px, end, (sgn * (px - entry) - spread) / den
    return None


def _levels_trade(inst: Instrument, cfg: InstrumentsConfig, side: str, entry: Decimal, atr: Decimal,
                  levels: List[Decimal], strat: strategy_mod.Strategy) -> Optional[Tuple[Decimal, Decimal]]:
    sup, res = analysis.filter_levels(entry, levels, atr)
    near, far = (sup, res) if side == "buy" else (res, sup)
    if not near or not far:
        return None
    sl = plan_mod.sl_offset(inst.symbol, side, near[0], atr, cfg, atr_mult=strat.sl_atr_mult)["sl"]
    if strat.min_sl_spread_ratio > 0 and abs(entry - sl) < strat.min_sl_spread_ratio * inst.spread_ref:
        return None
    for tp in far:  # gần giá nhất trước
        if plan_mod.rr_ok(entry, sl, tp, inst.spread_ref, strat.min_rr):
            return sl, tp
    return None


def _last_closed(ends: List[int], t: int) -> int:
    """Chỉ số nến cuối có giờ ĐÓNG <= t (-1 nếu chưa có)."""
    return bisect.bisect_right(ends, t) - 1


@dataclass
class Prepared:
    """Phần tính trước không phụ thuộc tham số quy tắc (dùng lại giữa các biến thể ở walk-forward, US-10)."""
    inst: Instrument
    mode: str
    h1: Sequence[ta.Bar]
    m15: Optional[Sequence[ta.Bar]]
    r1: list
    r4: list
    atr1: list
    e4: List[int]
    pivots: Dict[int, List[Decimal]]
    r15: Optional[list] = None
    e15: Optional[List[int]] = None
    times: Optional[List[int]] = None  # giờ mở các nến dùng để đi tiếp tới SL/TP


def prepare(inst: Instrument, h1: Sequence[ta.Bar], m15: Optional[Sequence[ta.Bar]], mode: str) -> Prepared:
    if mode not in MODES:
        raise BacktestError(f"mode phải thuộc {MODES}")
    if mode == "full" and not m15:
        raise BacktestError("chế độ full cần nến 15m")
    if len(h1) < ta.MIN_BARS:
        raise BacktestError(f"cần ít nhất {ta.MIN_BARS} nến 1h, có {len(h1)}")
    h4 = aggregate_h4(h1)
    p = Prepared(inst, mode, h1, m15, ta.rating_series(h1), ta.rating_series(h4), ta.atr(h1),
                 [b.t + H4_S for b in h4], daily_pivots(h1, inst.digits))
    if mode == "full":
        p.r15 = ta.rating_series(m15)
        p.e15 = [b.t + M15_S for b in m15]
    p.times = [b.t for b in (m15 if mode == "full" else h1)]
    return p


def run(inst: Instrument, h1: Sequence[ta.Bar], m15: Optional[Sequence[ta.Bar]], mode: str, *,
        days: Optional[int] = None, config: Optional[InstrumentsConfig] = None,
        strategy: Optional[strategy_mod.Strategy] = None, prepared: Optional[Prepared] = None) -> BacktestResult:
    pre = prepared or prepare(inst, h1, m15, mode)
    strat = strategy or strategy_mod.load()
    cfg = config or load_config()
    dg = inst.digits
    h1, m15 = pre.h1, pre.m15
    r1, r4, atr1, e4, pivots = pre.r1, pre.r4, pre.atr1, pre.e4, pre.pivots
    r15, e15 = pre.r15, pre.e15
    th = strat.bias_threshold
    t_last = h1[-1].t + H1_S
    t_min = t_last - days * 86400 if days else None
    res = BacktestResult(inst.symbol, mode, 0, None, None)
    if not strat.symbol_enabled(inst.symbol):
        return res
    free_t = 0
    for i, b in enumerate(h1):
        T = b.t + H1_S
        if r1[i] is None or atr1[i] is None or T < free_t or (t_min is not None and T < t_min):
            continue
        j4 = _last_closed(e4, T)
        if j4 < 0 or r4[j4] is None:
            continue
        if mode == "full":
            k = _last_closed(e15, T)
            if k < 0 or r15[k] is None or T - e15[k] > H1_S:  # không có 15m gần đó (ngoài khoảng dữ liệu)
                continue
            b15 = tv.bias_from_score(repr(r15[k].all), th)
        else:
            b15 = "flat"
        res.bars += 1
        res.period_from = T if res.period_from is None else res.period_from
        res.period_to = T
        concl = analysis.conclude(tv.bias_from_score(repr(r4[j4].all), th), tv.bias_from_score(repr(r1[i].all), th),
                                  b15, strat.require_m15)
        if concl == analysis.STAND_ASIDE or not strat.in_session(T % 86400 // 3600):
            continue
        lv = pivots.get(b.t // 86400)
        atr = _q(atr1[i], dg + 1)
        if lv is None or atr <= 0:
            continue
        side = "buy" if concl == analysis.UP_CONCLUSION else "sell"
        entry = _q(b.c, dg)
        st = _levels_trade(inst, cfg, side, entry, atr, lv, strat)
        if st is None:
            continue
        sl, tp = st
        walk, step = (m15, M15_S) if mode == "full" else (h1, H1_S)
        ex = simulate_exit(walk, step, T, side, entry, sl, tp, inst.spread_ref, dg, pre.times)
        if ex is None:
            break  # hết dữ liệu giữa chừng
        outcome, px, t_ex, r = ex
        res.trades.append(Trade(side, T, t_ex, entry, sl, tp, px, outcome, r))
        free_t = t_ex
    _simulate_account(res, inst, cfg)
    return res


def _simulate_account(res: BacktestResult, inst: Instrument, cfg: InstrumentsConfig) -> None:
    eq = peak = INITIAL_EQUITY
    max_dd = D(0)
    for tr in res.trades:
        if res.sim_breached:
            break
        rk = risk.calc_lot(inst.symbol, eq, peak, tr.entry, tr.sl, config=cfg)
        if not rk.ok:
            res.sim_skipped += 1
            continue
        tr.lot = rk.lot
        tr.pnl = tr.r * rk.loss_at_sl
        eq += tr.pnl
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak)
        if eq < D("0.8") * peak:
            res.sim_breached, res.sim_breached_on = True, tr.t_exit
    res.sim_equity_end, res.sim_max_drawdown_pct = eq, max_dd * 100


def summarize(res: BacktestResult) -> dict:
    """Thống kê từ danh sách lệnh (R là Decimal; số liệu trả về là float/int để ra JSON)."""
    t = res.trades
    wins = [x for x in t if x.outcome == "tp"]
    n = len(t)
    avg_win = sum((x.r for x in wins), D(0)) / len(wins) if wins else None
    cum = peak = dd = D(0)
    streak = best = 0
    for x in t:
        cum += x.r
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
        streak = streak + 1 if x.r < 0 else 0
        best = max(best, streak)
    f = lambda v, p=4: None if v is None else round(float(v), p)
    return {
        "bars": res.bars, "trades": n, "wins": len(wins),
        "losses": sum(1 for x in t if x.outcome == "sl"), "timeouts": sum(1 for x in t if x.outcome == "timeout"),
        "win_rate": f(D(len(wins)) / n) if n else None,
        "avg_win_r": f(avg_win),
        "expectancy_r": f(sum((x.r for x in t), D(0)) / n) if n else None,
        "breakeven_win_rate": f(1 / (1 + avg_win)) if avg_win else None,
        "max_consecutive_losses": best, "max_drawdown_r": f(dd),
        "sim_equity_end": f(res.sim_equity_end, 2), "sim_max_drawdown_pct": f(res.sim_max_drawdown_pct, 2),
        "sim_breached": res.sim_breached, "sim_breached_on": iso(res.sim_breached_on),
        "sim_skipped": res.sim_skipped,
    }


def cache_path(symbol: str, cache_dir=None) -> Path:
    return Path(cache_dir or CACHE_DIR) / f"backtest_{str(symbol).upper()}.json"


def write_cache(symbol: str, payload: dict, now: datetime, cache_dir=None) -> None:
    """Ghi kết quả backtest h4h1 gần nhất để `scan` đọc (không tự chạy backtest). Lỗi ghi thì bỏ qua."""
    p = cache_path(symbol, cache_dir)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"symbol": str(symbol).upper(), "generated_utc": now.astimezone(timezone.utc).isoformat(),
                                 "backtest": payload}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def read_cache(symbol: str, cache_dir=None) -> Optional[dict]:
    """{generated_utc, expectancy_r, trades, mode, period_from, period_to} hoặc None (không có/hỏng)."""
    try:
        d = json.loads(cache_path(symbol, cache_dir).read_text(encoding="utf-8"))
        b = d["backtest"]
        trades = b["trades"]
        exp = b["expectancy_r"]
        if isinstance(trades, bool) or not isinstance(trades, int) or trades < 0:
            return None
        if exp is not None and (isinstance(exp, bool) or not isinstance(exp, (int, float))):
            return None
        if b.get("mode") != CACHE_MODE or not isinstance(d["generated_utc"], str):
            return None
        w = b.get("wins")  # US-15: số lệnh thắng (để tính tỷ lệ chạm TP); thiếu/không hợp lệ thì None
        wins = w if isinstance(w, int) and not isinstance(w, bool) and 0 <= w <= trades else None
        return {"generated_utc": d["generated_utc"], "expectancy_r": exp, "trades": trades, "mode": b["mode"],
                "period_from": b.get("period_from"), "period_to": b.get("period_to"), "wins": wins}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
