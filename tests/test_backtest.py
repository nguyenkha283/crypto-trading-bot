"""Test app/backtest.py và lệnh `backtest` — chuỗi tổng hợp có lời giải biết trước, KHÔNG dùng mạng."""
import json
from decimal import Decimal as D

import pytest

from app import backtest as bt, cli, codes, history, ta
from app.instruments import load_config

D0 = 20000 * 86400  # đầu ngày UTC thứ 20000
T0 = D0 + 13 * 86400  # ngày 13: từ đây rating giả cho điểm +0,5 (cả ba khung đều "up")
SP = D("0.00019")
EUR = load_config().instruments["EURUSD"]


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("test gọi mạng thật")
    monkeypatch.setattr("urllib.request.urlopen", boom)


@pytest.fixture
def fake_rating(monkeypatch):
    monkeypatch.setattr(ta, "rating_series",
                        lambda bars: [ta.Rating(0.5, 0.5, 0.5) if b.t >= T0 else None for b in bars])


def flat(t, c, half=0.002):
    return ta.Bar(t, c, c + half, c - half, c, 1.0)


def series(cont):
    """12 ngày đệm (đóng 1,1000, biên 0,004) + ngày 12 có H=1,1050, L=1,0950, C=1,1000 (pivot ngày 13:
    S1 1,0950, P 1,1000) + ngày 13 giá 1,0955 trong 4 giờ đầu; `cont` = (h, l, c) từ 04:00 ngày 13."""
    out = [flat(D0 + d * 86400 + k * 3600, 1.1) for d in range(12) for k in range(24)]
    for k in range(24):
        h, l = 1.102, 1.098
        out.append(ta.Bar(D0 + 12 * 86400 + k * 3600, 1.1, 1.105 if k == 3 else h, 1.095 if k == 5 else l, 1.1, 1.0))
    out += [flat(T0 + k * 3600, 1.0955) for k in range(4)]
    out += [ta.Bar(T0 + (4 + i) * 3600, c, h, l, c, 1.0) for i, (h, l, c) in enumerate(cont)]
    return out


QUIET = (1.0975, 1.0935, 1.0955)  # không chạm SL (1,09288) lẫn TP (1,1000)


def expected_levels(b):
    atr = D(repr(ta.atr(b)[b.index(next(x for x in b if x.t == T0 + 4 * 3600)) - 1])).quantize(D("0.000001"))
    sl = (D("1.0950") - max(SP, D("0.5") * atr)).quantize(D("0.00001"), rounding="ROUND_FLOOR")
    return sl, D("1.10000")


def first_trade(cont):
    b = series(cont + [QUIET] * 200)
    r = bt.run(EUR, b, None, "h4h1")
    return r, r.trades[0], b


def test_pivots_hand_values():
    day = [ta.Bar(D0 + k * 3600, 1.1, 1.2 if k == 3 else 1.15, 1.0 if k == 5 else 1.05, 1.1, 1.0) for k in range(24)]
    nxt = [ta.Bar(D0 + 86400 + k * 3600, 1.1, 1.1, 1.1, 1.1, 1.0) for k in range(24)]
    pv = bt.daily_pivots(day + nxt, 5)
    assert D0 // 86400 not in pv  # ngày đầu chưa có ngày trước
    assert pv[D0 // 86400 + 1] == [D(x) for x in ("0.80000", "0.90000", "1.00000", "1.10000", "1.20000", "1.30000", "1.40000")]


def test_pivots_skip_short_sunday_stub():
    fri = [ta.Bar(D0 + k * 3600, 1.1, 1.2, 1.0, 1.1, 1.0) for k in range(24)]
    sun = [ta.Bar(D0 + 86400 + k * 3600, 1.1, 1.1, 1.1, 1.1, 1.0) for k in range(2)]
    mon = [ta.Bar(D0 + 2 * 86400 + k * 3600, 1.1, 1.1, 1.1, 1.1, 1.0) for k in range(24)]
    pv = bt.daily_pivots(fri + sun + mon, 5)
    assert pv[D0 // 86400 + 2][3] == D("1.10000") and pv[D0 // 86400 + 2][4] == D("1.20000")  # lấy từ ngày đủ nến


def test_aggregate_h4_only_whole_blocks_by_open():
    h1 = [ta.Bar(D0 + k * 3600, k, k + 1, k - 1, k + 0.5, 1.0) for k in range(6)]
    h4 = bt.aggregate_h4(h1)
    assert [b.t for b in h4] == [D0, D0 + 14400]
    assert h4[0] == ta.Bar(D0, 0, 4, -1, 3.5, 4.0) and h4[1].o == 4 and h4[1].c == 5.5


@pytest.mark.parametrize("side,bars,outcome,px,t_exit", [
    ("buy", [(1.1050, 1.0990), (1.1110, 1.1000)], "tp", "1.1100", 2 * 3600),
    ("buy", [(1.1050, 1.0990), (1.1010, 1.0940)], "sl", "1.0950", 2 * 3600),
    ("buy", [(1.1110, 1.0940)], "sl", "1.0950", 3600),                      # chạm cả hai -> thua
    ("sell", [(1.1010, 1.0890)], "tp", "1.0900", 3600),
    ("sell", [(1.1060, 1.0890)], "sl", "1.1050", 3600),
])
def test_simulate_exit_cases(side, bars, outcome, px, t_exit):
    entry = D("1.1000")
    sl, tp = (D("1.0950"), D("1.1100")) if side == "buy" else (D("1.1050"), D("1.0900"))
    seq = [ta.Bar(i * 3600, 1.1, h, l, 1.1, 1.0) for i, (h, l) in enumerate(bars)]
    o, p, t, r = bt.simulate_exit(seq, 3600, 0, side, entry, sl, tp, SP, 5)
    assert (o, p, t) == (outcome, D(px), t_exit)
    if outcome == "sl":
        assert r == -1
    else:
        den = abs(entry - sl) + SP
        assert r == (abs(tp - entry) - SP) / den


def test_simulate_exit_timeout_and_unresolved():
    seq = [ta.Bar(i * 3600, 1.1, 1.1020, 1.0990, 1.1010, 1.0) for i in range(130)]
    o, p, t, r = bt.simulate_exit(seq, 3600, 0, "buy", D("1.1000"), D("1.0950"), D("1.1100"), SP, 5)
    assert (o, p, t) == ("timeout", D("1.10100"), 120 * 3600)
    assert r == (D("0.0010") - SP) / (D("0.0050") + SP)
    assert bt.simulate_exit(seq[:50], 3600, 0, "buy", D("1.1000"), D("1.0950"), D("1.1100"), SP, 5) is None


def test_run_win_trade_known_solution(fake_rating):
    r, t, b = first_trade([QUIET, (1.1010, 1.0955, 1.1000)])
    sl, tp = expected_levels(b)
    assert (t.side, t.entry, t.sl, t.tp, t.outcome) == ("buy", D("1.09550"), sl, tp, "tp")
    assert t.t_entry == T0 + 4 * 3600 and t.t_exit == T0 + 6 * 3600
    assert t.r == (D("0.0045") - SP) / (D("0.0605") * 0 + (t.entry - sl) + SP)
    assert 1.5 <= t.r < 1.6 and t.lot > 0 and t.pnl > 0
    assert D(0.17) < t.lot < D(0.18) and not r.sim_breached  # lỗ SL = 25% x biên 200 = 50 USD -> lot 0,177


def test_run_loss_both_and_timeout(fake_rating):
    r, t, b = first_trade([QUIET, (1.0960, 1.0920, 1.0925)])
    assert t.outcome == "sl" and t.r == -1 and t.pnl < 0 and t.t_exit == T0 + 6 * 3600
    assert D(45) < -t.pnl <= D(50)  # lỗ dính SL <= 25% x biên (200 USD)
    _, t, _ = first_trade([(1.1010, 1.0920, 1.0955)])  # một nến chạm cả TP lẫn SL
    assert t.outcome == "sl" and t.r == -1
    _, t, _ = first_trade([])  # nến yên lặng 200 giờ -> hết giờ sau 120 giờ
    assert t.outcome == "timeout" and t.t_exit == t.t_entry + 120 * 3600
    assert t.r == (0 - SP) / (t.entry - t.sl + SP)


def test_one_trade_at_a_time(fake_rating):
    r, t, _ = first_trade([QUIET, (1.1010, 1.0955, 1.1000)])
    for a, b in zip(r.trades, r.trades[1:]):
        assert b.t_entry >= a.t_exit


def test_no_lookahead_future_bars_do_not_change_past_trades(fake_rating):
    b = series([QUIET, (1.1010, 1.0955, 1.1000)] + [QUIET] * 60)
    short = bt.run(EUR, b[:-30], None, "h4h1")
    full = bt.run(EUR, b, None, "h4h1")
    far = b[:-30] + [ta.Bar(x.t, x.c * 5, x.h * 5, x.l * 5, x.c * 5, 1.0) for x in b[-30:]]
    other = bt.run(EUR, far, None, "h4h1")
    assert short.trades and full.trades[:len(short.trades) - 1] == short.trades[:-1]
    cut = b[-30].t
    assert [t for t in other.trades if t.t_exit < cut] == [t for t in full.trades if t.t_exit < cut]


def test_real_ratings_do_not_look_ahead():
    b = [ta.Bar(D0 + i * 3600, c, c + 0.002, c - 0.002, c, 1.0) for i, c in
         enumerate(1.0 + 0.0004 * i + 0.01 * ((i * 7) % 5) for i in range(900))]
    a, c = bt.run(EUR, b, None, "h4h1"), bt.run(EUR, b[:700], None, "h4h1")
    end = b[699].t - 130 * 3600
    assert [t for t in a.trades if t.t_exit < end] == [t for t in c.trades if t.t_exit < end]


def test_full_mode_needs_m15_and_few_bars_error():
    with pytest.raises(bt.BacktestError):
        bt.run(EUR, series([]), None, "full")
    with pytest.raises(bt.BacktestError):
        bt.run(EUR, series([])[:50], None, "h4h1")
    with pytest.raises(bt.BacktestError):
        bt.run(EUR, series([]), None, "x")


def test_summarize_stats():
    tr = [bt.Trade("buy", 0, 1, D(1), D(1), D(1), D(1), o, D(r)) for o, r in
          (("tp", "2"), ("sl", "-1"), ("sl", "-1"), ("timeout", "-0.5"), ("tp", "1"))]
    res = bt.BacktestResult("EURUSD", "h4h1", 10, 0, 1, tr)
    s = bt.summarize(res)
    assert (s["trades"], s["wins"], s["losses"], s["timeouts"]) == (5, 2, 2, 1)
    assert s["win_rate"] == 0.4 and s["avg_win_r"] == 1.5 and s["expectancy_r"] == 0.1
    assert s["breakeven_win_rate"] == 0.4 and s["max_consecutive_losses"] == 3
    assert s["max_drawdown_r"] == 2.5  # đỉnh 2 -> đáy -0,5


def test_account_sim_breach():
    # R < -1 chỉ xảy ra khi hết giờ ở giá rất xấu: ép một lệnh như thế để đi qua đường bị loại
    tr = [bt.Trade("buy", 0, 5, D("1.1"), D("1.09"), D("1.12"), D("1.09"), "sl", D(-1)),
          bt.Trade("buy", 10, 15, D("1.1"), D("1.09"), D("1.12"), D("1.0"), "timeout", D(-5)),
          bt.Trade("buy", 20, 25, D("1.1"), D("1.09"), D("1.12"), D("1.09"), "sl", D(-1))]
    res = bt.BacktestResult("EURUSD", "h4h1", 0, 0, 0, tr)
    bt._simulate_account(res, EUR, load_config())
    assert res.sim_breached and res.sim_breached_on == 15 and res.sim_equity_end < 800
    assert res.trades[2].lot == 0 and res.sim_max_drawdown_pct > 20  # sau khi bị loại thì dừng mô phỏng


# ---------- CLI ----------

def yahoo_json(bars):
    return json.dumps({"chart": {"result": [{"timestamp": [b.t for b in bars], "indicators": {"quote": [{
        "open": [b.o for b in bars], "high": [b.h for b in bars], "low": [b.l for b in bars],
        "close": [b.c for b in bars], "volume": [b.v for b in bars]}]}}], "error": None}}).encode()


def run_cli(args, capsys):
    code = cli.main(args)
    return code, capsys.readouterr().out


def test_cli_backtest_json_contract(fake_rating, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(history, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(history, "_http_get", lambda url: yahoo_json(series([QUIET, (1.1010, 1.0955, 1.1000)] + [QUIET] * 200)))
    code, out = run_cli(["backtest", "--symbol", "eurusd", "--mode", "h4h1", "--json"], capsys)
    j = json.loads(out)
    assert code == 0 and j["ok"] and j["reason_code"] == "OK" and j["warnings"] == [codes.FEW_TRADES]
    keys = ("symbol mode data_source period_from period_to bars trades wins losses timeouts win_rate avg_win_r "
            "expectancy_r breakeven_win_rate max_consecutive_losses max_drawdown_r sim_equity_end "
            "sim_max_drawdown_pct sim_breached sim_breached_on").split()
    assert all(k in j["backtest"] for k in keys)
    assert j["backtest"]["symbol"] == "EURUSD" and j["backtest"]["data_source"] == "Yahoo EURUSD=X"
    code, text = run_cli(["backtest", "--symbol", "EURUSD", "--mode", "h4h1"], capsys)
    assert code == 0 and "Lệnh:" in text and "FEW_TRADES" in text


def test_cli_backtest_no_data_and_bad_input(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(history, "CACHE_DIR", tmp_path)

    def boom(url):
        raise OSError("down")
    monkeypatch.setattr(history, "_http_get", boom)
    code, out = run_cli(["backtest", "--symbol", "GOLD", "--mode", "full", "--json"], capsys)
    j = json.loads(out)
    assert code == 2 and not j["ok"] and j["reason_code"] == "NO_DATA" and j["backtest"] is None
    code, out = run_cli(["backtest", "--symbol", "EURGBP", "--mode", "h4h1", "--json"], capsys)
    assert code == 2 and json.loads(out)["reason_code"] == "UNSUPPORTED_SYMBOL"
    code, out = run_cli(["backtest", "--symbol", "EURUSD", "--mode", "zzz", "--json"], capsys)
    assert code == 1 and json.loads(out)["reason_code"] == "BAD_INPUT" and "backtest" in json.loads(out)
    code, out = run_cli(["backtest", "--symbol", "EURUSD", "--mode", "h4h1", "--days", "0", "--json"], capsys)
    assert code == 1 and json.loads(out)["reason_code"] == "BAD_INPUT"


# ---------- bắt đột biến: nến tín hiệu & nến M15 chưa đóng ----------

def test_exit_walk_ignores_signal_bar():
    """Nến tín hiệu (mở trước giờ vào lệnh) có low dưới SL: không được tính vào đường đi của lệnh."""
    signal = ta.Bar(-3600, 1.1, 1.1020, 1.0940, 1.1, 1.0)
    after = [ta.Bar(0, 1.1, 1.1020, 1.0990, 1.1, 1.0), ta.Bar(3600, 1.1, 1.1110, 1.1000, 1.1, 1.0)]
    o, p, t, r = bt.simulate_exit([signal] + after, 3600, 0, "buy", D("1.1000"), D("1.0950"), D("1.1100"), SP, 5)
    assert (o, t) == ("tp", 2 * 3600)


def test_run_ignores_signal_bar_range(fake_rating):
    b = series([QUIET, (1.1010, 1.0955, 1.1000)] + [QUIET] * 200)
    i = next(k for k, x in enumerate(b) if x.t == T0 + 3 * 3600)  # nến đóng đúng giờ vào lệnh T0+4h
    b[i] = b[i]._replace(l=1.0925)  # xuyên SL (~1,0928) nhưng close vẫn 1,0955
    t = bt.run(EUR, b, None, "h4h1").trades[0]
    assert t.t_entry == T0 + 4 * 3600 and t.outcome == "tp" and t.t_exit == T0 + 6 * 3600


def quarters(h1_bars, win_hour_t=None):
    """4 nến 15m cho mỗi nến 1h (cùng biên độ); giờ `win_hour_t`: chỉ nến 15m thứ hai mới chạm TP."""
    out = []
    for x in h1_bars:
        for q in range(4):
            h = x.h
            if win_hour_t == x.t and q != 1:
                h = 1.0975
            out.append(ta.Bar(x.t + q * 900, x.c, h, x.l, x.c, 1.0))
    return out


def test_full_mode_known_answer_and_m15_no_lookahead(monkeypatch):
    """Nến 15m MỞ đúng lúc T (chưa đóng) báo 'down' (v == 99): không được dùng; nến đã đóng báo 'up'."""
    def fake(bars):
        return [None if b.t < T0 else ta.Rating(-0.5 if b.v == 99 else 0.5, 0.5, 0.5) for b in bars]
    monkeypatch.setattr(ta, "rating_series", fake)
    T = T0 + 4 * 3600
    h1 = series([QUIET, (1.1010, 1.0955, 1.1000)] + [QUIET] * 200)
    win_t = T + 3600
    m15 = quarters(h1, win_t)
    m15 = [x._replace(v=99.0) if x.t == T else x for x in m15]
    r = bt.run(EUR, h1, m15, "full")
    t = r.trades[0]
    assert (t.side, t.t_entry, t.outcome) == ("buy", T, "tp")
    assert t.t_exit == win_t + 2 * 900          # nến 15m thứ hai của giờ thắng đóng lúc +30 phút
    assert t.r == (D("0.0045") - SP) / (t.entry - t.sl + SP)
    h4 = bt.run(EUR, h1, None, "h4h1").trades[0]
    assert h4.t_exit == win_t + 3600            # cùng lệnh, nhưng đi trên nến 1h
