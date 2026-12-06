"""Walk-forward cải tiến quy tắc (US-10). Thuần Python, không mạng (nến do người gọi đưa vào qua `loader`).

Lưới biến thể CỐ ĐỊNH, 48 tổ hợp (xem `build_grid`), chế độ h4h1 (đủ dài), gộp các mã. Chia theo THỜI GIAN, không xáo trộn:
mốc chia = 2/3 khoảng thời gian của hợp các khoảng dữ liệu của các mã; lệnh vào trước mốc và đã đóng trước mốc thuộc phần CHỌN, lệnh vào từ mốc
trở đi thuộc phần KIỂM (lệnh vắt qua mốc bị bỏ khỏi cả hai; số lệnh đó được báo). Phần chọn không dùng giá nào sau mốc.
Chọn: biến thể có kỳ vọng ròng trong mẫu cao nhất với >= 100 lệnh trong mẫu.
Chấp nhận chỉ khi NGOÀI mẫu: >= 30 lệnh và kỳ vọng ròng > 0 và kỳ vọng - 1 SE > 0 (SE = độ lệch chuẩn R từng lệnh / căn n).
Báo kết quả ngoài mẫu của MỌI biến thể để thấy bao nhiêu biến thể dương chỉ vì may mắn khi thử nhiều.
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable, Dict, List, Optional, Sequence

from . import backtest as bt, strategy as strategy_mod, ta
from .instruments import Instrument, InstrumentsConfig, load_config

D = Decimal
SYMBOLS = ("GOLD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD")  # 5 mã MVP (không phụ thuộc danh sách mã mở rộng)
MODE = "h4h1"
SPLIT_FRACTION = (2, 3)
MAX_GRID = 48
MIN_IS_TRADES = 100
MIN_OOS_TRADES = 30
SESSION_OPTIONS = (None, ((7, 17),))

Loader = Callable[[Instrument], Sequence[ta.Bar]]


class WalkforwardError(Exception):
    """Thiếu dữ liệu hoặc tham số sai."""


def _variant(bias, sl_atr, ratio, sess, rr) -> strategy_mod.Strategy:
    sess_s = "all" if sess is None else "s" + "_".join(f"{a}-{b}" for a, b in sess)
    name = f"wf-b{bias}-sl{sl_atr}-sp{ratio}-{sess_s}-rr{rr}"
    return strategy_mod.Strategy(name=name, edge_status="unproven", bias_threshold=D(bias),
                                 sl_atr_mult=D(sl_atr), min_sl_spread_ratio=D(ratio), sessions_utc=sess,
                                 min_rr=D(rr))


def build_grid() -> List[strategy_mod.Strategy]:
    """48 biến thể cố định (tập con của lưới đầy đủ 72 trong brief):
    - 36 biến thể min_rr 1,5: bias_threshold {0,1; 0,3; 0,5} x sl_atr_mult {0,5; 1,0; 1,5}
      x min_sl_spread_ratio {0; 5} x sessions_utc {null; [[7,17]]}  (biến thể đầu tiên = quy tắc gốc, làm đối chứng);
    - 12 biến thể min_rr 2,0: chỉ bias_threshold 0,1 (mọi sl_atr_mult, min_sl_spread_ratio, sessions_utc).
    require_m15 và symbols_enabled không đổi (h4h1 không dùng M15; không chọn mã sau khi đã thấy kết quả theo mã)."""
    grid = [_variant(b, s, r, ss, "1.5")
            for b in ("0.1", "0.3", "0.5") for s in ("0.5", "1.0", "1.5") for r in ("0", "5") for ss in SESSION_OPTIONS]
    grid += [_variant("0.1", s, r, ss, "2.0")
             for s in ("0.5", "1.0", "1.5") for r in ("0", "5") for ss in SESSION_OPTIONS]
    assert len(grid) <= MAX_GRID
    return grid


def gross_r(tr: bt.Trade) -> float:
    """R trước spread: thắng = |tp - vào| / |vào - sl|, thua = -1, hết giờ = (giá thoát - vào theo hướng) / |vào - sl|."""
    risk = abs(tr.entry - tr.sl)
    if tr.outcome == "tp":
        return float(abs(tr.tp - tr.entry) / risk)
    if tr.outcome == "sl":
        return -1.0
    sgn = 1 if tr.side == "buy" else -1
    return float(sgn * (tr.exit_price - tr.entry) / risk)


@dataclass
class Stats:
    n: int
    exp: Optional[float]
    se: Optional[float]
    gross: Optional[float]
    wins: int

    def to_dict(self) -> dict:
        r = lambda v: None if v is None else round(v, 4)
        return {"n": self.n, "expectancy_r": r(self.exp), "se": r(self.se), "gross_expectancy_r": r(self.gross),
                "wins": self.wins}


def stats(net: Sequence[float], gross: Sequence[float], wins: int) -> Stats:
    n = len(net)
    if n == 0:
        return Stats(0, None, None, None, 0)
    m = sum(net) / n
    se = math.sqrt(sum((x - m) ** 2 for x in net) / (n - 1)) / math.sqrt(n) if n > 1 else None
    return Stats(n, m, se, sum(gross) / n, wins)


def passes_oos(s: Stats) -> bool:
    """Quy tắc chấp nhận (ngoài mẫu): >= 30 lệnh, kỳ vọng ròng > 0, kỳ vọng - 1 SE > 0."""
    return s.n >= MIN_OOS_TRADES and s.exp is not None and s.se is not None and s.exp > 0 and s.exp - s.se > 0


@dataclass
class VariantResult:
    strategy: strategy_mod.Strategy
    ins: Stats
    oos: Stats
    straddle: int = 0

    def to_dict(self) -> dict:
        s = self.strategy
        return {"id": s.name, "bias_threshold": float(s.bias_threshold), "sl_atr_mult": float(s.sl_atr_mult),
                "min_sl_spread_ratio": float(s.min_sl_spread_ratio), "min_rr": float(s.min_rr),
                "sessions_utc": None if s.sessions_utc is None else [list(x) for x in s.sessions_utc],
                "in_sample": self.ins.to_dict(), "out_of_sample": self.oos.to_dict(), "straddle_trades": self.straddle}


def select(results: Sequence[VariantResult], min_trades: int = MIN_IS_TRADES) -> Optional[VariantResult]:
    """Biến thể có kỳ vọng TRONG MẪU cao nhất với >= min_trades lệnh; chỉ nhìn phần chọn. Hòa: biến thể đứng trước trong lưới."""
    best = None
    for r in results:
        if r.ins.n >= min_trades and r.ins.exp is not None and (best is None or r.ins.exp > best.ins.exp):
            best = r
    return best


def _is_baseline(s: strategy_mod.Strategy) -> bool:
    d = strategy_mod.DEFAULT
    return all(getattr(s, k) == getattr(d, k) for k in
               ("bias_threshold", "require_m15", "sl_atr_mult", "min_sl_spread_ratio", "min_rr", "sessions_utc",
                "symbols_enabled"))


def split_time(spans: Sequence[tuple]) -> int:
    """Mốc chia = đầu + 2/3 khoảng của HỢP các khoảng dữ liệu của mọi mã (từ đầu sớm nhất đến cuối muộn nhất), làm tròn xuống giờ."""
    lo, hi = min(a for a, _ in spans), max(b for _, b in spans)
    t = lo + (hi - lo) * SPLIT_FRACTION[0] // SPLIT_FRACTION[1]
    return t - t % bt.H1_S


def evaluate(preps: Dict[str, bt.Prepared], grid: Sequence[strategy_mod.Strategy], split: int,
             cfg: InstrumentsConfig) -> List[VariantResult]:
    out = []
    for v in grid:
        net = {"is": [], "oos": []}
        gro = {"is": [], "oos": []}
        wins = {"is": 0, "oos": 0}
        straddle = 0
        for sym, pre in preps.items():
            res = bt.run(pre.inst, pre.h1, pre.m15, MODE, config=cfg, strategy=v, prepared=pre)
            for tr in res.trades:
                if tr.t_entry >= split:
                    part = "oos"
                elif tr.t_exit <= split:
                    part = "is"
                else:
                    straddle += 1
                    continue
                net[part].append(float(tr.r))
                gro[part].append(gross_r(tr))
                wins[part] += tr.outcome == "tp"
        out.append(VariantResult(v, stats(net["is"], gro["is"], wins["is"]), stats(net["oos"], gro["oos"], wins["oos"]),
                                 straddle))
    return out


def run(symbols: Sequence[str], loader: Loader, *, config: Optional[InstrumentsConfig] = None,
        grid: Optional[Sequence[strategy_mod.Strategy]] = None) -> dict:
    """Chạy toàn bộ walk-forward; `loader(inst)` trả nến 1h đã đóng (tăng dần). Trả dict kết quả; khóa `_results`
    giữ đối tượng VariantResult (cho `apply`), phải bỏ trước khi in JSON."""
    cfg = config or load_config()
    grid = list(grid) if grid is not None else build_grid()
    if not grid or len(grid) > MAX_GRID:
        raise WalkforwardError(f"lưới phải có 1..{MAX_GRID} biến thể, có {len(grid)}")
    syms = [s.strip().upper() for s in symbols]
    if not syms or len(set(syms)) != len(syms):
        raise WalkforwardError("danh sách mã rỗng hoặc trùng")
    preps, spans = {}, []
    for s in syms:
        inst = cfg.instruments.get(s)
        if inst is None or inst.quote_type == "CROSS":
            raise WalkforwardError(f"mã không hỗ trợ: {s}")
        h1 = loader(inst)
        try:
            preps[s] = bt.prepare(inst, h1, None, MODE)
        except bt.BacktestError as e:
            raise WalkforwardError(f"{s}: {e}") from e
        spans.append((h1[0].t, h1[-1].t + bt.H1_S))
    split = split_time(spans)
    results = evaluate(preps, grid, split, cfg)
    sel = select(results)
    positive = sum(1 for r in results if r.oos.exp is not None and r.oos.exp > 0)
    passing = [r.strategy.name for r in results if passes_oos(r.oos)]
    accepted = sel is not None and passes_oos(sel.oos)
    if sel is None:
        reason = f"không biến thể nào có >= {MIN_IS_TRADES} lệnh trong mẫu: không chọn, giữ mặc định"
    elif accepted:
        reason = "biến thể được chọn qua cổng ngoài mẫu (>= 30 lệnh, kỳ vọng > 0, kỳ vọng - 1 SE > 0)"
    else:
        o = sel.oos
        why = []
        if o.n < MIN_OOS_TRADES:
            why.append(f"chỉ {o.n} lệnh ngoài mẫu (< {MIN_OOS_TRADES})")
        if o.exp is None or o.exp <= 0:
            why.append("kỳ vọng ròng ngoài mẫu không dương")
        elif o.se is not None and o.exp - o.se <= 0:
            why.append("kỳ vọng - 1 SE ngoài mẫu không dương")
        reason = "không chấp nhận: " + "; ".join(why) + "; giữ mặc định"
    return {
        "mode": MODE, "symbols": syms, "grid_size": len(grid),
        "data_from": bt.iso(min(a for a, _ in spans)), "data_to": bt.iso(max(b for _, b in spans)),
        "split_at": bt.iso(split), "split_epoch": split,
        "variants": [r.to_dict() for r in results],
        "selected": None if sel is None else sel.strategy.name,
        "accepted": accepted, "reason": reason,
        "positive_oos": positive, "passing_oos": passing,
        "baseline": next((r.to_dict() for r in results if _is_baseline(r.strategy)), None),
        "edge_status": "proven_oos" if accepted else "unproven",
        "_results": results,
    }


def apply(result: dict, path=None, today: Optional[_dt.date] = None) -> Optional[strategy_mod.Strategy]:
    """Chấp nhận -> ghi biến thể được chọn vào strategy.yaml (kèm chú thích ngày và số liệu), trả Strategy. Không thì None."""
    if not result["accepted"]:
        return None
    sel = next(r for r in result["_results"] if r.strategy.name == result["selected"])
    d = (today or _dt.datetime.now(_dt.timezone.utc).date()).isoformat()
    f = lambda s: f"{s.n} lệnh, kỳ vọng {s.exp:+.4f} R, SE {s.se:.4f}"
    comment = (f"{d}: walk-forward ({', '.join(result['symbols'])}, h4h1, chia tại {result['split_at']}) chọn {sel.strategy.name}.\n"
               f"Trong mẫu: {f(sel.ins)}. Ngoài mẫu: {f(sel.oos)}. Số biến thể thử: {result['grid_size']}, "
               f"dương ngoài mẫu: {result['positive_oos']}.")
    # Biến thể được kiểm ở chế độ h4h1 (không có M15) = bỏ qua M15: ghi require_m15 false cho đúng điều đã kiểm.
    s = dataclasses.replace(sel.strategy, require_m15=False, edge_status="proven_oos")
    p = strategy_mod.CONFIG_PATH if path is None else path
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(strategy_mod.to_yaml(s, comment))
    return s
