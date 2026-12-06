"""US-17: backtest quy tắc thoát (app/exit_backtest.py). Nến tổng hợp, KHÔNG mạng, KHÔNG đọc data/cache thật."""
import math
import random
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from app import backtest as bt, exit_backtest as xb, strategy as st, ta
from app.instruments import load_config

CFG = load_config()
EUR = CFG.instruments["EURUSD"]
T0 = 20000 * 86400


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("test gọi mạng thật")
    monkeypatch.setattr("urllib.request.urlopen", boom)


def walk(n=3200, seed=7):
    rnd = random.Random(seed)
    out, px = [], 1.1
    for i in range(n):
        o = px
        c = o + 0.0004 * math.sin(i / 90.0) + rnd.gauss(0, 0.0007)
        out.append(ta.Bar(T0 + i * 3600, o, max(o, c) + abs(rnd.gauss(0, 0.0004)), min(o, c) - abs(rnd.gauss(0, 0.0004)), c, 1.0))
        px = c
    return out


def test_rewalk_without_rules_reproduces_baseline_trades():
    pre = bt.prepare(EUR, walk(), None, "h4h1")
    res = bt.run(EUR, pre.h1, None, "h4h1", config=CFG, strategy=st.DEFAULT, prepared=pre)
    assert len(res.trades) >= 20
    for tr in res.trades:
        assert xb.walk_trade(pre, tr, False, False, st.DEFAULT) == (tr.r, tr.outcome)
        # có quy tắc thì R luôn hữu hạn và thoát không muộn hơn
        r, o = xb.walk_trade(pre, tr, True, True, st.DEFAULT)
        assert o in ("tp", "sl", "timeout", "trend", "be") and r > D(-2)


def test_run_structure_and_determinism():
    loader = lambda inst: walk()
    a = xb.run(["EURUSD"], loader, config=CFG)
    b = xb.run(["EURUSD"], loader, config=CFG)
    assert a == b and a["baseline_mismatch"] == 0
    assert [v["rule"] for v in a["variants"]] == ["TREND_REVERSED", "PROFIT_LOCK", "TREND_REVERSED+PROFIT_LOCK"]
    for v in a["variants"]:
        assert v["edge_status"] in ("unproven", "proven_oos")
        assert v["in_sample"]["n"] + v["out_of_sample"]["n"] > 0
        if not v["passes_oos"]:
            assert v["edge_status"] == "unproven"


# ---------- từng quy tắc trên nến dựng tay ----------

def fake_pre(bars, r1=None, r4=None, e4=None):
    n = len(bars)
    return SimpleNamespace(inst=EUR, h1=bars, times=[b.t for b in bars], r1=r1 or [None] * n, r4=r4 or [], e4=e4 or [])


def bar(i, o, h, l, c):
    return ta.Bar(T0 + i * 3600, o, h, l, c, 1.0)


def buy_trade(t_entry):
    return bt.Trade("buy", t_entry, t_entry + 99 * 3600, D("1.1000"), D("1.0990"), D("1.1030"), D("1.1030"), "tp", D(0))


def test_profit_lock_moves_sl_to_breakeven_from_next_bar():
    # nến 0 đóng ở 1,1012 (>= 1R = 0,0010) -> SL về 1,1000; nến 1 chạm 1,0999 -> thoát hòa vốn (chỉ mất spread);
    # nến 2 lên TP: thoát gốc thắng
    bars = [bar(0, 1.1000, 1.1015, 1.1000, 1.1012), bar(1, 1.1012, 1.1013, 1.0999, 1.1005), bar(2, 1.1005, 1.1040, 1.1004, 1.1035)]
    pre, tr = fake_pre(bars), buy_trade(T0)
    r0, o0 = xb.walk_trade(pre, tr, False, False, st.DEFAULT)
    assert o0 == "tp" and r0 > 0
    r, o = xb.walk_trade(pre, tr, False, True, st.DEFAULT)
    num, den = (abs(tr.tp - tr.entry) - EUR.spread_ref), abs(tr.entry - tr.sl) + EUR.spread_ref
    assert o == "be" and r == -EUR.spread_ref / den and r > D(-1)


def test_profit_lock_not_triggered_just_below_1r():
    bars = [bar(0, 1.1000, 1.1015, 1.1000, 1.10099), bar(1, 1.1010, 1.1011, 1.0999, 1.1005), bar(2, 1.1005, 1.1040, 1.1004, 1.1035)]
    assert xb.walk_trade(fake_pre(bars), buy_trade(T0), False, True, st.DEFAULT)[1] == "tp"


def test_original_sl_still_full_loss_without_lock():
    bars = [bar(0, 1.1000, 1.1005, 1.0985, 1.0990)]
    assert xb.walk_trade(fake_pre(bars), buy_trade(T0), True, True, st.DEFAULT) == (D(-1), "sl")


def test_trend_reversed_exits_at_close_when_h4_and_h1_both_against():
    bars = [bar(0, 1.1000, 1.1004, 1.0996, 1.1002), bar(1, 1.1002, 1.1005, 1.0995, 1.0996), bar(2, 1.0996, 1.1040, 1.0995, 1.1035)]
    neg = SimpleNamespace(all=-0.5)
    pos = SimpleNamespace(all=0.5)
    e4 = [T0 - 3 * 3600 + 4 * 3600]  # một nến H4 đã đóng trước nến 0
    tr = buy_trade(T0)
    one = fake_pre(bars, r1=[pos, neg, pos], r4=[neg], e4=e4)  # chỉ H1 ngược ở nến 1, H4 cũng ngược -> thoát tại close nến 1
    r, o = xb.walk_trade(one, tr, True, False, st.DEFAULT)
    assert o == "trend" and D(-1) < r < 0
    h4_up = fake_pre(bars, r1=[pos, neg, pos], r4=[pos], e4=e4)  # H4 không ngược -> không thoát, thắng TP
    assert xb.walk_trade(h4_up, tr, True, False, st.DEFAULT)[1] == "tp"
    h1_flat = fake_pre(bars, r1=[pos, SimpleNamespace(all=-0.05), pos], r4=[neg], e4=e4)  # H1 trong ngưỡng 0,1 = flat
    assert xb.walk_trade(h1_flat, tr, True, False, st.DEFAULT)[1] == "tp"
    assert xb.walk_trade(one, tr, False, False, st.DEFAULT)[1] == "tp"  # tắt quy tắc -> thoát gốc


def test_gate_requires_oos_n_delta_se_and_enough_triggers():
    P = xb.Part
    assert xb.passes(P(40, -0.1, -0.05, 0.05, 0.02, 30))
    assert not xb.passes(P(29, -0.1, -0.05, 0.05, 0.02, 30))   # < 30 lệnh
    assert not xb.passes(P(40, -0.1, -0.15, -0.05, 0.02, 30))  # delta <= 0
    assert not xb.passes(P(40, -0.1, -0.09, 0.01, 0.02, 30))   # delta - SE <= 0
    p = P(608, -0.11, -0.109, 0.003, 0.0015, 5)               # qua cổng gốc nhưng quy tắc chỉ ra tay 5 lần
    assert xb.passes_delta(p) and not xb.passes(p)
    assert not xb.passes(P(0, None, None, None, None, 0))


def test_shipped_config_proven_only_if_backtest_passes():
    from app import exits
    cfg = exits.load()
    stub = {"TREND_REVERSED": xb.Part(608, -0.11, -0.109, 0.003, 0.0015, 5),
            "PROFIT_LOCK": xb.Part(608, -0.11, -0.12, -0.008, 0.02, 83)}  # kết quả backtest ghi trong báo cáo US-17
    for rule, status in cfg.edge_status.items():
        if status == "proven_oos":
            assert rule in stub and xb.passes(stub[rule]), rule


def test_profit_lock_threshold_comes_from_config():
    bars = [bar(0, 1.1000, 1.1015, 1.1000, 1.1012), bar(1, 1.1012, 1.1013, 1.0999, 1.1005), bar(2, 1.1005, 1.1040, 1.1004, 1.1035)]
    assert xb.walk_trade(fake_pre(bars), buy_trade(T0), False, True, st.DEFAULT, D("2"))[1] == "tp"
    assert xb.walk_trade(fake_pre(bars), buy_trade(T0), False, True, st.DEFAULT)[1] == "be"
