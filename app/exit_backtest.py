"""Backtest quy tắc thoát TREND_REVERSED và PROFIT_LOCK so với thoát gốc SL/TP (US-17). Thuần Python, không mạng
(nến do người gọi đưa vào qua `loader`; `main` đọc đệm CSV của US-09 và không bao giờ tải thêm khi đã có đệm).

Cách làm (dùng hạ tầng US-09/US-10, cùng chế độ h4h1, cùng 5 mã, cùng mốc chia 2/3 theo thời gian):
- Lệnh vào = lệnh của quy tắc gốc (`strategy.DEFAULT`) do `backtest.run` sinh ra: CÙNG tập lệnh, CÙNG điểm vào/SL/TP; chỉ đổi cách thoát.
  So SO CẶP từng lệnh: delta = R(quy tắc thoát) - R(thoát gốc). Không mô phỏng việc vào lại sớm hơn khi thoát sớm (hạn chế, ghi trong báo cáo).
- Mỗi lệnh được đi lại từng nến H1 như `backtest.simulate_exit` (nến chạm cả SL và TP -> thua; giữ tối đa 120 giờ). Sau khi nến ĐÓNG:
  * TREND_REVERSED: bias H4 (nến H4 đã đóng) và H1 cùng ngược chiều lệnh (cùng ngưỡng `bias_threshold` của quy tắc vào) -> thoát tại close nến đó.
  * PROFIT_LOCK: lãi (theo close) >= 1 R (R = |vào - SL gốc|) -> dời SL về giá vào (hòa vốn); SL mới có hiệu lực từ nến SAU.
  R tính đúng công thức của backtest: (hướng x (giá thoát - vào) - spread) / (|vào - SL| + spread).
- Phân phần: lệnh vào trước mốc và đóng (theo thoát gốc) trước mốc = TRONG MẪU; vào từ mốc = NGOÀI MẪU; lệnh vắt qua mốc bị bỏ (như walk-forward).
- Cổng chấp nhận (cùng tinh thần US-10, áp lên delta ghép cặp): NGOÀI MẪU >= 30 lệnh, delta trung bình > 0 và delta - 1 SE > 0,
  VÀ quy tắc thật sự thoát lệnh >= 30 lần ngoài mẫu (vế cuối thêm sau khi thấy kết quả, xem `passes`; cổng gốc cũng được báo).
  Không qua cổng -> `unproven`. (Cải thiện so với thoát gốc chưa phải lợi thế: vẫn nêu kỳ vọng tuyệt đối.)
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable, Dict, List, Optional, Sequence

from . import backtest as bt, exits, plan as plan_mod, strategy as strategy_mod, tv, walkforward as wf
from .instruments import InstrumentsConfig, load_config

D = Decimal
VARIANTS = (("TREND_REVERSED", True, False), ("PROFIT_LOCK", False, True), ("TREND_REVERSED+PROFIT_LOCK", True, True))
MIN_OOS_TRADES = wf.MIN_OOS_TRADES


def walk_trade(pre: bt.Prepared, tr: bt.Trade, trend: bool, lock: bool, strat: strategy_mod.Strategy,
               lock_r: Optional[Decimal] = None):
    """Đi lại một lệnh với quy tắc thoát. Trả (R, outcome); outcome thêm "trend" (thoát TREND_REVERSED), "be" (SL hòa vốn chạm)."""
    inst, h1 = pre.inst, pre.h1
    lock_r = exits.load().profit_lock_r if lock_r is None else lock_r  # ngưỡng PROFIT_LOCK từ config/exit_rules.yaml
    sgn = 1 if tr.side == "buy" else -1
    num, den = plan_mod.rr_parts(tr.entry, tr.sl, tr.tp, inst.spread_ref)
    r_dist = abs(tr.entry - tr.sl)
    sl, tp = float(tr.sl), float(tr.tp)
    entry = float(tr.entry)
    moved = False
    deadline = tr.t_entry + bt.MAX_HOLD_S
    j0 = bisect.bisect_left(pre.times, tr.t_entry)
    against = "down" if sgn > 0 else "up"
    th = strat.bias_threshold
    for k in range(j0, len(h1)):
        b = h1[k]
        hit_sl = b.l <= sl if sgn > 0 else b.h >= sl
        hit_tp = b.h >= tp if sgn > 0 else b.l <= tp
        end = b.t + bt.H1_S
        if hit_sl:
            if not moved:
                return D(-1), "sl"
            return (D(0) - inst.spread_ref) / den, "be"
        if hit_tp:
            return num / den, "tp"
        px = bt._q(b.c, inst.digits)
        if end >= deadline:
            return (sgn * (px - tr.entry) - inst.spread_ref) / den, "timeout"
        if trend and pre.r1[k] is not None:
            j4 = bt._last_closed(pre.e4, end)
            if j4 >= 0 and pre.r4[j4] is not None \
                    and tv.bias_from_score(repr(pre.r4[j4].all), th) == against \
                    and tv.bias_from_score(repr(pre.r1[k].all), th) == against:
                return (sgn * (px - tr.entry) - inst.spread_ref) / den, "trend"
        if lock and not moved and sgn * (b.c - entry) >= float(lock_r * r_dist):
            sl, moved = entry, True
    raise bt.BacktestError("hết dữ liệu giữa chừng (lệnh gốc đã xong nên không được xảy ra)")


@dataclass
class Part:
    n: int
    base: Optional[float]
    rule: Optional[float]
    delta: Optional[float]
    se: Optional[float]
    triggered: int

    def to_dict(self) -> dict:
        r = lambda v: None if v is None else round(v, 4)
        return {"n": self.n, "base_expectancy_r": r(self.base), "rule_expectancy_r": r(self.rule),
                "delta_r": r(self.delta), "delta_se": r(self.se), "exits_by_rule": self.triggered}


def _part(base: Sequence[float], rule: Sequence[float], trig: int) -> Part:
    n = len(base)
    if n == 0:
        return Part(0, None, None, None, None, 0)
    dl = [b - a for a, b in zip(base, rule)]
    m = sum(dl) / n
    se = math.sqrt(sum((x - m) ** 2 for x in dl) / (n - 1)) / math.sqrt(n) if n > 1 else None
    return Part(n, sum(base) / n, sum(rule) / n, m, se, trig)


def passes_delta(p: Part) -> bool:
    """Cổng gốc (đặt trước khi chạy): >= 30 lệnh ngoài mẫu, delta > 0, delta - 1 SE > 0."""
    return p.n >= MIN_OOS_TRADES and p.delta is not None and p.se is not None and p.delta > 0 and p.delta - p.se > 0


def passes(p: Part) -> bool:
    """Cổng cuối: cổng gốc VÀ quy tắc thật sự ra tay >= 30 lần ngoài mẫu. Thêm vế sau SAU khi thấy kết quả (TREND_REVERSED
    qua cổng gốc chỉ nhờ 5 lệnh bị thoát sớm trong 608: SE gần 0 vì hầu hết delta bằng 0, đó không phải bằng chứng); cả hai đều được báo."""
    return passes_delta(p) and p.triggered >= MIN_OOS_TRADES


def run(symbols: Sequence[str], loader: Callable, *, config: Optional[InstrumentsConfig] = None) -> dict:
    cfg = config or load_config()
    strat = strategy_mod.DEFAULT
    lock_r = exits.load().profit_lock_r
    preps, spans = {}, []
    for s in symbols:
        inst = cfg.instruments[s]
        h1 = loader(inst)
        preps[s] = bt.prepare(inst, h1, None, wf.MODE)
        spans.append((h1[0].t, h1[-1].t + bt.H1_S))
    split = wf.split_time(spans)
    acc = {v[0]: {"is": ([], [], [0]), "oos": ([], [], [0])} for v in VARIANTS}
    base_check = 0
    straddle = 0
    for sym, pre in preps.items():
        res = bt.run(pre.inst, pre.h1, pre.m15, wf.MODE, config=cfg, strategy=strat, prepared=pre)
        for tr in res.trades:
            if tr.t_entry >= split:
                part = "oos"
            elif tr.t_exit <= split:
                part = "is"
            else:
                straddle += 1
                continue
            r0, o0 = walk_trade(pre, tr, False, False, strat, lock_r)  # tự kiểm: đi lại không quy tắc phải ra đúng R gốc
            if r0 != tr.r or o0 != tr.outcome:
                base_check += 1
            for name, trend, lock in VARIANTS:
                r, o = walk_trade(pre, tr, trend, lock, strat, lock_r)
                a = acc[name][part]
                a[0].append(float(tr.r))
                a[1].append(float(r))
                a[2][0] += o in ("trend", "be")
    out = []
    for name, _, _ in VARIANTS:
        ins, oos = (_part(*acc[name][k][:2], acc[name][k][2][0]) for k in ("is", "oos"))
        out.append({"rule": name, "in_sample": ins.to_dict(), "out_of_sample": oos.to_dict(),
                    "passes_delta_gate_oos": passes_delta(oos), "passes_oos": passes(oos), "edge_status": "proven_oos" if passes(oos) else "unproven"})
    return {"mode": wf.MODE, "symbols": list(symbols), "split_at": bt.iso(split), "straddle_trades": straddle,
            "baseline_mismatch": base_check, "variants": out}


def main(argv=None) -> int:
    import json
    import sys
    from . import history as hist
    syms = list(wf.SYMBOLS)
    res = run(syms, lambda inst: hist.load_bars(inst.yahoo_symbol, "1h", max_age_s=float("inf")))
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
