"""Test app/walkforward.py (US-10): lưới cố định, quy tắc chấp nhận, không nhìn trước, ghi strategy.yaml. KHÔNG dùng mạng."""
import json
import math
import random
from decimal import Decimal as D

import pytest

from app import backtest as bt, cli, strategy as st, ta, walkforward as wf
from app.instruments import load_config

CFG = load_config()
EUR = CFG.instruments["EURUSD"]
T_START = 20000 * 86400


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("test gọi mạng thật")
    monkeypatch.setattr("urllib.request.urlopen", boom)


def walk(n=3200, seed=7, tail_shift=None, split=None):
    """Chuỗi giá ngẫu nhiên có xu hướng chậm (đủ cho vài chục lệnh). tail_shift: từ giờ `split` trở đi đổi
    hẳn đường giá (dùng cho test không nhìn trước)."""
    rnd = random.Random(seed)
    out, px = [], 1.1
    for i in range(n):
        t = T_START + i * 3600
        drift = 0.0004 * math.sin(i / 90.0)
        o = px
        c = o + drift + rnd.gauss(0, 0.0007)
        if tail_shift is not None and t >= split:
            c = o + tail_shift * math.cos(i / 40.0) + random.Random(i).gauss(0, 0.002)
        hi, lo = max(o, c) + abs(rnd.gauss(0, 0.0004)), min(o, c) - abs(rnd.gauss(0, 0.0004))
        out.append(ta.Bar(t, o, hi, lo, c, 1.0))
        px = c
    return out


def S(**kw):
    return st.Strategy(**kw)


# --- lưới ---

def test_grid_is_fixed_small_and_unique():
    g = wf.build_grid()
    assert len(g) == 48 <= wf.MAX_GRID
    assert len({v.name for v in g}) == 48
    assert [v.name for v in g] == [v.name for v in wf.build_grid()]  # cố định
    assert wf._is_baseline(g[0])  # biến thể đầu = quy tắc gốc (đối chứng)
    assert sum(wf._is_baseline(v) for v in g) == 1
    assert {float(v.min_rr) for v in g} == {1.5, 2.0}
    assert all(v.require_m15 and v.symbols_enabled is None for v in g)


# --- quy tắc chấp nhận ---

def stt(n, exp, se, gross=0.0):
    return wf.Stats(n, exp, se, gross, 0)


@pytest.mark.parametrize("s,ok", [
    (stt(30, 0.20, 0.10), True),
    (stt(29, 0.20, 0.01), False),    # thiếu lệnh
    (stt(100, 0.0, 0.01), False),    # kỳ vọng = 0
    (stt(100, -0.05, 0.01), False),  # kỳ vọng âm
    (stt(100, 0.10, 0.10), False),   # kỳ vọng - 1 SE = 0 (không > 0)
    (stt(100, 0.10, 0.11), False),   # kỳ vọng - 1 SE < 0
    (stt(100, 0.10, 0.099), True),
    (stt(0, None, None), False),
    (stt(30, 0.5, None), False),
])
def test_acceptance_rule(s, ok):
    assert wf.passes_oos(s) is ok


def test_stats_se_from_trades():
    s = wf.stats([1.0, -1.0, 1.0, -1.0], [2.0, -1.0, 2.0, -1.0], 2)
    assert s.n == 4 and s.exp == 0 and s.gross == 0.5
    assert s.se == pytest.approx(math.sqrt(4 / 3) / 2)
    assert wf.stats([], [], 0).exp is None and wf.stats([1.0], [1.0], 1).se is None


def vr(name, in_n, in_exp, oos_n, oos_exp, oos_se):
    return wf.VariantResult(S(name=name), stt(in_n, in_exp, 0.05), stt(oos_n, oos_exp, oos_se))


def test_select_uses_only_in_sample_and_min_trades():
    rs = [vr("a", 150, 0.01, 40, -0.5, 0.1), vr("b", 99, 0.9, 40, 0.9, 0.01),  # b: quá ít lệnh trong mẫu
          vr("c", 300, 0.03, 10, -9, 1), vr("d", 300, 0.03, 10, 9, 1)]
    assert wf.select(rs).strategy.name == "c"  # hòa: biến thể đứng trước; ngoài mẫu không ảnh hưởng
    assert wf.select([vr("x", 99, 0.5, 50, 1, 0.1)]) is None


def fake_eval(results):
    return lambda preps, grid, split, cfg: results


def run_with(monkeypatch, results, grid=None):
    monkeypatch.setattr(wf, "evaluate", fake_eval(results))
    bars = walk(400)
    return wf.run(["EURUSD"], lambda inst: bars, config=CFG, grid=grid or [r.strategy for r in results])


def test_run_accepts_only_selected_variant_passing_oos(monkeypatch):
    # b có ngoài mẫu đẹp nhưng không được chọn (trong mẫu thấp hơn a): không được chấp nhận
    a = vr("a", 200, 0.05, 40, 0.30, 0.10)
    b = vr("b", 200, 0.02, 40, 0.90, 0.05)
    res = run_with(monkeypatch, [a, b])
    assert res["selected"] == "a" and res["accepted"] is True and res["edge_status"] == "proven_oos"
    assert res["positive_oos"] == 2 and res["passing_oos"] == ["a", "b"]


@pytest.mark.parametrize("oos_n,oos_exp,oos_se,why", [
    (29, 0.5, 0.01, "29 lệnh"), (60, -0.1, 0.05, "không dương"), (60, 0.05, 0.08, "1 SE")])
def test_run_rejects_failing_oos(monkeypatch, oos_n, oos_exp, oos_se, why):
    res = run_with(monkeypatch, [vr("a", 200, 0.05, oos_n, oos_exp, oos_se)])
    assert res["accepted"] is False and res["edge_status"] == "unproven" and why in res["reason"]
    assert wf.apply(res, path="/nonexistent/never-written.yaml") is None  # không ghi gì


def test_run_no_selection_when_too_few_in_sample(monkeypatch):
    res = run_with(monkeypatch, [vr("a", 99, 0.5, 80, 0.5, 0.01)])
    assert res["selected"] is None and res["accepted"] is False and res["edge_status"] == "unproven"


def test_run_validates_grid_and_symbols():
    bars = walk(400)
    with pytest.raises(wf.WalkforwardError):
        wf.run(["EURUSD"], lambda i: bars, config=CFG, grid=[S()] * 49)
    with pytest.raises(wf.WalkforwardError):
        wf.run(["EURGBP"], lambda i: bars, config=CFG)
    with pytest.raises(wf.WalkforwardError):
        wf.run(["EURUSD"], lambda i: bars[:10], config=CFG)


def test_apply_writes_loadable_yaml(monkeypatch, tmp_path):
    v = wf.build_grid()[10]
    a = wf.VariantResult(v, stt(200, 0.05, 0.05), stt(40, 0.30, 0.10))
    res = run_with(monkeypatch, [a])
    p = tmp_path / "strategy.yaml"
    got = wf.apply(res, path=p)
    assert v.edge_status == "unproven" and all(g.edge_status == "unproven" for g in wf.build_grid())
    assert got.edge_status == "proven_oos" and got.require_m15 is False  # h4h1 đã kiểm không có M15
    loaded = st.load(p)
    assert loaded == got
    assert "walk-forward" in p.read_text(encoding="utf-8") and "+0.3000" in p.read_text(encoding="utf-8")


# --- không nhìn trước (AC1) ---

MINI = [S(name="base"), S(name="b3", bias_threshold=D("0.3")), S(name="sl1", sl_atr_mult=D("1.0")),
        S(name="rr2", min_rr=D("2.0")), S(name="ratio", min_sl_spread_ratio=D(5))]


def prep(bars):
    return {"EURUSD": bt.prepare(EUR, bars, None, "h4h1")}


def test_changing_test_part_does_not_change_in_sample_or_selection():
    bars = walk()
    split = wf.split_time([(bars[0].t, bars[-1].t + 3600)])
    other = walk(tail_shift=0.004, split=split)
    assert [b for b in bars if b.t < split] == [b for b in other if b.t < split]
    assert bars != other
    r1 = wf.evaluate(prep(bars), MINI, split, CFG)
    r2 = wf.evaluate(prep(other), MINI, split, CFG)
    assert max(r.ins.n for r in r1) > 5  # phần chọn có lệnh thật
    assert [r.ins for r in r1] == [r2_.ins for r2_ in r2]
    assert wf.select(r1, 1).strategy.name == wf.select(r2, 1).strategy.name
    assert [r.oos for r in r1] != [r.oos for r in r2]  # phần kiểm thì đổi thật


def test_parts_never_overlap_in_time():
    bars = walk()
    split = wf.split_time([(bars[0].t, bars[-1].t + 3600)])
    pre = prep(bars)
    res = bt.run(EUR, bars, None, "h4h1", strategy=MINI[0], prepared=pre["EURUSD"])
    r = wf.evaluate(pre, [MINI[0]], split, CFG)[0]
    n_is = sum(1 for t in res.trades if t.t_exit <= split)
    n_oos = sum(1 for t in res.trades if t.t_entry >= split)
    assert (r.ins.n, r.oos.n) == (n_is, n_oos) and r.ins.n + r.oos.n + r.straddle == len(res.trades)


def test_split_is_two_thirds_by_time():
    assert wf.split_time([(0, 3 * 86400)]) == 2 * 86400
    assert wf.split_time([(0, 3 * 86400), (86400, 3 * 86400)]) == 2 * 86400


def test_gross_r():
    mk = lambda **k: bt.Trade(**{"side": "buy", "t_entry": 0, "t_exit": 1, "entry": D("1.1"), "sl": D("1.09"),
                                 "tp": D("1.13"), "exit_price": D("1.13"), "outcome": "tp", "r": D(0), **k})
    assert wf.gross_r(mk()) == pytest.approx(3.0)
    assert wf.gross_r(mk(outcome="sl", exit_price=D("1.09"))) == -1.0
    assert wf.gross_r(mk(outcome="timeout", exit_price=D("1.105"))) == pytest.approx(0.5)
    assert wf.gross_r(mk(side="sell", sl=D("1.11"), tp=D("1.07"), outcome="timeout",
                         exit_price=D("1.095"))) == pytest.approx(0.5)


# --- CLI ---

def test_cli_walkforward_json_and_no_write(monkeypatch, capsys, tmp_path):
    bars = walk(1500)
    monkeypatch.setattr("app.history.load_bars", lambda sym, itv, *a, **k: bars)
    monkeypatch.setattr(strategy_path := st, "CONFIG_PATH", tmp_path / "strategy.yaml")
    code = cli.main(["walkforward", "--symbols", "EURUSD", "--json"])
    j = json.loads(capsys.readouterr().out)
    d = j["walkforward"]
    assert code == 0 and j["ok"] and d["grid_size"] == 48 and len(d["variants"]) == 48
    assert "_results" not in d and d["applied"] is False and d["symbols"] == ["EURUSD"]
    assert not (tmp_path / "strategy.yaml").exists()  # không --apply thì không ghi
    assert strategy_path is st


def test_cli_walkforward_bad_symbol(capsys):
    code = cli.main(["walkforward", "--symbols", "FOO", "--json"])
    assert code == 1 and json.loads(capsys.readouterr().out)["reason_code"] == "BAD_INPUT"
