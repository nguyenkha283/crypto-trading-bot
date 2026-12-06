"""Thống kê quá khứ gắn vào phân tích và kế hoạch (US-15). Thuần Python, KHÔNG mạng.

Mọi hàm nhận nến (`ta.Bar`) từ bên gọi; test truyền nến giả. Đây là THỐNG KÊ QUÁ KHỨ, không phải dự báo
(NOTE). Cỡ mẫu `n` luôn đi kèm; mẫu quá ít thì trả trạng thái "không đủ" và KHÔNG đưa số (luật chống bịa số).

Quy ước (ảnh hưởng số liệu):
- Biên độ đo bằng bội số ATR H1 (Wilder 14) tại nến bắt đầu; cửa sổ bắt đầu ở giá đóng cửa nến i và đi h giờ
  (phải có nến đúng h giờ sau, và trong cửa sổ không có khoảng thủng > 2 giờ giữa hai nến liên tiếp: bỏ cuối tuần/ngày
  nghỉ dài; nghỉ 1 giờ mỗi ngày của hợp đồng tương lai như GC=F vẫn được chấp nhận). Các cửa sổ CHỒNG LẤN nhau (mỗi giờ một cửa sổ),
  nên n lớn hơn số mẫu độc lập; đừng đọc n như số quan sát độc lập.
- Phân vị nội suy tuyến tính (rank = (n-1) x q/100, như numpy mặc định).
- Chỉ dùng nến ĐÃ ĐÓNG tại `now_ts` (giờ mở + 3600 <= now_ts): nến sau đó không ảnh hưởng (không nhìn trước).
- Tỷ lệ chạm TP: số lệnh `tp` / n, n gồm cả lệnh hết giờ (hết giờ không tính là chạm TP). Khoảng tin cậy Wilson 95%:
  với p = w/n, z = 1,96: tâm = (p + z²/2n) / (1 + z²/n); nửa rộng = z·sqrt(p(1-p)/n + z²/4n²) / (1 + z²/n).
- Kỳ vọng = trung bình R ròng (đã trừ spread, như backtest US-09); SE = độ lệch chuẩn mẫu / sqrt(n).
- Tỷ lệ làm tròn 1 chữ số thập phân (đơn vị %).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import analysis, backtest as bt_mod, codes, strategy as strategy_mod, ta, walkforward
from .fmt import vn
from .instruments import Instrument, InstrumentsConfig, load_config

NOTE = "Thống kê quá khứ, không phải dự báo"
H1_S = 3600
MIN_MOVE_SAMPLES = 30
MAX_GAP_S = 2 * 3600  # khoảng cách tối đa giữa hai nến liên tiếp trong một cửa sổ
MIN_DAYS = 20
DAILY_LOOKBACK_DAYS = 60
MIN_DAY_BARS = bt_mod.MIN_DAY_BARS
MIN_TRADES = bt_mod.FEW_TRADES_N
Z95 = 1.96
PCTS = (50, 80, 95)
EDGE_UNPROVEN = "unproven"


def percentile(sorted_vals: Sequence[float], q: float) -> float:
    """Phân vị q (0..100) của dãy đã sắp tăng, nội suy tuyến tính."""
    n = len(sorted_vals)
    if n == 0:
        raise ValueError("dãy rỗng")
    k = (n - 1) * q / 100.0
    lo = int(math.floor(k))
    hi = min(lo + 1, n - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def wilson(wins: int, n: int, z: float = Z95) -> Tuple[float, float]:
    """Khoảng tin cậy Wilson (tỷ lệ 0..1) cho wins/n."""
    if n <= 0 or not 0 <= wins <= n:
        raise ValueError("cần n > 0 và 0 <= wins <= n")
    p = wins / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def _pct1(x: float) -> float:
    return round(x * 100, 1)


def _pcts(vals: List[float], dp: int = 2) -> Dict[str, float]:
    s = sorted(vals)
    return {f"p{q}": round(percentile(s, q), dp) for q in PCTS}


def closed_bars(h1: Sequence[ta.Bar], now_ts: float) -> List[ta.Bar]:
    return [b for b in h1 if b.t + H1_S <= now_ts]


def move_stats(h1_bars: Sequence[ta.Bar], horizons: Sequence[int] = (4, 24), now_ts: Optional[float] = None) -> dict:
    """{ "4h": {n, abs_close_move_atr{p50,p80,p95}, range_atr{p50,p80,p95}, up_rate_pct}, "24h": ... }.
    Đơn vị = bội số ATR H1 tại nến bắt đầu. Dưới MIN_MOVE_SAMPLES mẫu: {n, status: "FEW_SAMPLES"}, không số."""
    if now_ts is None:
        raise ValueError("now_ts là bắt buộc (chỉ dùng nến đóng trước thời điểm này)")
    bars = closed_bars(h1_bars, now_ts)
    atr = ta.atr(bars)
    pos = {b.t: i for i, b in enumerate(bars)}
    out: dict = {}
    for h in horizons:
        if not isinstance(h, int) or isinstance(h, bool) or h <= 0:
            raise ValueError("horizons phải là số nguyên dương")
        mv: List[float] = []
        rg: List[float] = []
        up = 0
        for i in range(len(bars) - 1):
            a = atr[i]
            j = pos.get(bars[i].t + h * H1_S)
            if a is None or a <= 0 or j is None:
                continue
            w = bars[i + 1:j + 1]
            if any(w[k].t - (w[k - 1].t if k else bars[i].t) > MAX_GAP_S for k in range(len(w))):
                continue
            c0, c1 = bars[i].c, bars[j].c
            mv.append(abs(c1 - c0) / a)
            rg.append((max(b.h for b in w) - min(b.l for b in w)) / a)
            up += c1 > c0
        n = len(mv)
        if n < MIN_MOVE_SAMPLES:
            out[f"{h}h"] = {"n": n, "status": "FEW_SAMPLES"}
        else:
            out[f"{h}h"] = {"n": n, "abs_close_move_atr": _pcts(mv), "range_atr": _pcts(rg), "up_rate_pct": _pct1(up / n)}
    return out


def daily_range(h1_bars: Sequence[ta.Bar], now_ts: Optional[float] = None, digits: Optional[int] = None) -> dict:
    """Biên độ ngày UTC (cao - thấp, đơn vị giá) của <= 60 ngày đầy đủ gần nhất: trung vị, phân vị 80; kèm biên độ
    hôm nay đã đi và % so với trung vị (None nếu chưa có nến hôm nay). Ngày < 8 nến 1h không dùng."""
    bars = list(h1_bars) if now_ts is None else closed_bars(h1_bars, now_ts)
    if not bars:
        return {"n_days": 0, "status": "FEW_SAMPLES"}
    now_ts = bars[-1].t + H1_S if now_ts is None else now_ts
    today = int(now_ts // 86400)
    days: Dict[int, list] = {}
    for b in bars:
        e = days.setdefault(b.t // 86400, [b.h, b.l, 0])
        e[0], e[1], e[2] = max(e[0], b.h), min(e[1], b.l), e[2] + 1
    rngs = [e[0] - e[1] for d, e in sorted(days.items())
            if today - DAILY_LOOKBACK_DAYS <= d < today and e[2] >= MIN_DAY_BARS]
    if len(rngs) < MIN_DAYS:
        return {"n_days": len(rngs), "status": "FEW_SAMPLES"}
    s = sorted(rngs)
    med, p80 = percentile(s, 50), percentile(s, 80)
    r = (lambda x: round(x, digits)) if digits is not None else (lambda x: x)
    t = days.get(today)
    t_rng = None if t is None else t[0] - t[1]
    return {"n_days": len(rngs), "median": r(med), "p80": r(p80),
            "today_range": None if t_rng is None else r(t_rng),
            "today_pct_of_median": None if t_rng is None or med <= 0 else round(t_rng / med * 100, 1)}


def _side_filter(side: Optional[str], conclusion: Optional[str]) -> Optional[str]:
    if side in ("buy", "sell"):
        return side
    if side is not None:
        raise ValueError("side phải là buy, sell hoặc None")
    return {analysis.UP_CONCLUSION: "buy", analysis.DOWN_CONCLUSION: "sell"}.get(conclusion)


def stats_from_trades(trades: Sequence[bt_mod.Trade], *, side: Optional[str], edge_status: str, strategy_name: str,
                      period_from: Optional[int] = None, period_to: Optional[int] = None) -> dict:
    t = [x for x in trades if side is None or x.side == side]
    n = len(t)
    wins = sum(1 for x in t if x.outcome == "tp")
    label = {"buy": "lệnh mua", "sell": "lệnh bán"}.get(side, "cả hai chiều")
    base = {"side": side or "both", "n": n, "strategy": strategy_name, "edge_status": edge_status, "mode": "h4h1",
            "period_from": bt_mod.iso(period_from), "period_to": bt_mod.iso(period_to), "note": NOTE}
    if n < MIN_TRADES:
        return {**base, "status": codes.FEW_TRADES, "hit_rate_pct": None, "ci95_pct": None, "expectancy_r": None,
                "se_r": None, "summary": f"Thống kê quá khứ ({label}, n={n}): không đủ lệnh (< {MIN_TRADES}), không đưa tỷ lệ."}
    rs = [float(x.r) for x in t]
    m = sum(rs) / n
    se = math.sqrt(sum((x - m) ** 2 for x in rs) / (n - 1)) / math.sqrt(n)
    lo, hi = wilson(wins, n)
    hit, lo_p, hi_p = _pct1(wins / n), _pct1(lo), _pct1(hi)
    out = {**base, "status": codes.OK, "tp": wins, "sl": sum(1 for x in t if x.outcome == "sl"),
           "timeouts": sum(1 for x in t if x.outcome == "timeout"), "hit_rate_pct": hit, "ci95_pct": [lo_p, hi_p],
           "expectancy_r": round(m, 3), "se_r": round(se, 3)}
    out["summary"] = (f"Thống kê quá khứ ({label}, n={n}): chạm TP trước SL {vn(hit, 1)}% (Wilson 95%: {vn(lo_p, 1)}-{vn(hi_p, 1)}%); "
                      f"kỳ vọng {'+' if m >= 0 else '-'}{vn(abs(round(m, 3)), 3)} R ± {vn(round(se, 3), 3)} (1 SE); "
                      f"edge_status: {edge_status}.")
    return out


def signal_stats(symbol: str, side: Optional[str], conclusion: Optional[str] = None, *, h1_bars: Sequence[ta.Bar],
                 config: Optional[InstrumentsConfig] = None, strategy: Optional[strategy_mod.Strategy] = None) -> dict:
    """Backtest US-09 (h4h1, chiến lược hiện hành) trên `h1_bars`, lọc lệnh CÙNG CHIỀU `side`
    (side None: suy từ `conclusion` TĂNG/GIẢM, không có thì cả hai chiều). Ném BacktestError nếu thiếu nến."""
    cfg = config or load_config()
    sym = str(symbol).strip().upper()
    inst = cfg.instruments.get(sym)
    if inst is None:
        raise bt_mod.BacktestError(f"mã không hỗ trợ: {sym}")
    strat = strategy or strategy_mod.load()
    res = bt_mod.run(inst, h1_bars, None, "h4h1", config=cfg, strategy=strat)
    edge = strat.edge_status if sym in walkforward.SYMBOLS else EDGE_UNPROVEN
    return stats_from_trades(res.trades, side=_side_filter(side, conclusion), edge_status=edge, strategy_name=strat.name,
                             period_from=res.period_from, period_to=res.period_to)


def cached_h1(inst: Instrument, cache_dir=None) -> List[ta.Bar]:
    """Nến 1h CHỈ từ đệm CSV (data/cache), không bao giờ gọi mạng; đệm cũ vẫn dùng. Ném history.HistoryError nếu không có."""
    from . import history as hist_mod

    def _refuse(url: str) -> bytes:
        raise OSError("chỉ đọc đệm, không gọi mạng")
    return hist_mod.load_bars(inst.yahoo_symbol, "1h", fetch=_refuse, cache_dir=cache_dir, max_age_s=float("inf"))


def cached_signal_stats(symbol: str, side: Optional[str], *, cache_dir=None, config: Optional[InstrumentsConfig] = None,
                        strategy: Optional[strategy_mod.Strategy] = None) -> Optional[dict]:
    """signal_stats từ đệm; None nếu không có đệm/không đủ nến (không mạng, không ném lỗi dữ liệu)."""
    from . import history as hist_mod
    cfg = config or load_config()
    inst = cfg.instruments.get(str(symbol).strip().upper())
    if inst is None or not inst.yahoo_symbol:
        return None
    try:
        return signal_stats(inst.symbol, side, h1_bars=cached_h1(inst, cache_dir), config=cfg, strategy=strategy)
    except (hist_mod.HistoryError, bt_mod.BacktestError, OSError, ValueError):
        return None


def cache_hit_stats(cache: Optional[dict]) -> Optional[dict]:
    """Từ đệm backtest của `scan` (mọi chiều, toàn khoảng): {n, status, hit_rate_pct, ci95_pct}; None nếu đệm không có
    số lệnh thắng. Dưới 30 lệnh: FEW_TRADES, không tỷ lệ."""
    if not cache or cache.get("wins") is None:
        return None
    n, w = cache["trades"], cache["wins"]
    if n < MIN_TRADES:
        return {"side": "both", "n": n, "status": codes.FEW_TRADES, "hit_rate_pct": None, "ci95_pct": None, "note": NOTE}
    lo, hi = wilson(w, n)
    return {"side": "both", "n": n, "status": codes.OK, "hit_rate_pct": _pct1(w / n), "ci95_pct": [_pct1(lo), _pct1(hi)],
            "note": NOTE}
