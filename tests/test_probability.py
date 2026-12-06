"""Test US-15 (app/probability.py, lệnh `prob`, `plan.history`, cột lịch sử của `scan`). KHÔNG mạng: nến giả, đáp án tính tay."""
import contextlib
import io
import json
import math

import pytest

from app import backtest as bt, cli, codes, history, probability as pb, ta
from app.instruments import load_config

BASE = 19700 * 86400  # đầu ngày UTC
H = 3600


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("test gọi mạng thật")
    monkeypatch.setattr("urllib.request.urlopen", boom)
    monkeypatch.setattr(history, "_http_get", boom)


@pytest.fixture
def atr1(monkeypatch):
    """ATR cố định = 1 để biên độ đo bằng bội ATR có đáp án tính tay."""
    monkeypatch.setattr(ta, "atr", lambda bars, n=14: [1.0] * len(bars))


def bars_from(closes, t0=BASE, half=0.5):
    return [ta.Bar(t0 + i * H, c, c + half, c - half, c, 1.0) for i, c in enumerate(closes)]


def run_cli(args, monkeypatch=None):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(args)
    return code, buf.getvalue()


# ---------- phân vị, Wilson ----------

def test_percentile_linear_interpolation():
    s = [1, 2, 3, 4, 5]  # rank = (n-1) x q/100: p50 -> 2 -> 3 ; p80 -> 3,2 -> 4 + 0,2 ; p95 -> 3,8 -> 4 + 0,8
    assert pb.percentile(s, 50) == 3
    assert pb.percentile(s, 80) == pytest.approx(4.2)
    assert pb.percentile(s, 95) == pytest.approx(4.8)
    assert pb.percentile([7], 95) == 7


def test_wilson_hand_values():
    # 50/100: p = 0,5; d = 1 + 1,96²/100 = 1,038416; tâm = (0,5 + 0,019208)/d = 0,5;
    # nửa rộng = 1,96 x sqrt(0,0025 + 3,8416/40000)/d = 1,96 x 0,0509 5/d = 0,096169
    lo, hi = pb.wilson(50, 100)
    assert lo == pytest.approx(0.403831, abs=1e-5) and hi == pytest.approx(0.596169, abs=1e-5)
    # 0/30: cận dưới 0; cận trên = z²/(n + z²) = 3,8416/33,8416 = 0,113518
    lo, hi = pb.wilson(0, 30)
    assert lo == 0.0 and hi == pytest.approx(0.113518, abs=1e-5)
    # đối xứng: 30/30
    lo, hi = pb.wilson(30, 30)
    assert hi == 1.0 and lo == pytest.approx(1 - 0.113518, abs=1e-5)
    with pytest.raises(ValueError):
        pb.wilson(5, 0)


# ---------- move_stats ----------

def test_move_stats_trending_series(atr1):
    b = bars_from([100 + i for i in range(100)])  # tăng đều 1/giờ, ATR giả = 1
    m = pb.move_stats(b, (4, 24), now_ts=BASE + 100 * H)
    m4, m24 = m["4h"], m["24h"]
    assert m4["n"] == 96 and m24["n"] == 76
    assert m4["abs_close_move_atr"] == {"p50": 4.0, "p80": 4.0, "p95": 4.0}   # |c[i+4]-c[i]| = 4
    assert m4["range_atr"] == {"p50": 4.0, "p80": 4.0, "p95": 4.0}           # (c[i+4]+0,5) - (c[i+1]-0,5) = 4
    assert m4["up_rate_pct"] == 100.0
    assert m24["abs_close_move_atr"]["p50"] == 24.0 and m24["range_atr"]["p95"] == 24.0


def test_move_stats_mixed_distribution(atr1):
    b = bars_from([100 + i % 5 for i in range(104)])  # chu kỳ 0..4; i = 0..99 -> n = 100 với 4h
    m4 = pb.move_stats(b, (4,), now_ts=BASE + 104 * H)["4h"]
    # c[i+4]-c[i] = +4 khi i%5 == 0 (20 mẫu), còn lại -1 (80 mẫu): |.| = 80 lần 1 rồi 20 lần 4
    # p50 = 1 ; p80: rank 79,2 -> 1 + 0,2 x (4-1) = 1,6 ; p95: rank 94,05 -> 4
    assert m4["n"] == 100
    assert m4["abs_close_move_atr"] == {"p50": 1.0, "p80": 1.6, "p95": 4.0}
    assert m4["up_rate_pct"] == 20.0
    # cao-thấp của 4 nến kế: i%5 in (0, 4) -> 4 (40 mẫu), còn lại 5 (60 mẫu) => 40 lần 4 rồi 60 lần 5: p50 = p80 = p95 = 5
    assert m4["range_atr"] == {"p50": 5.0, "p80": 5.0, "p95": 5.0}


def test_move_stats_no_lookahead(atr1):
    base = [100 + i % 5 for i in range(104)]
    now = BASE + 104 * H
    ref = pb.move_stats(bars_from(base), (4, 24), now)
    wild = bars_from(base + [1000, -5, 3000, 7] + [1.0] * 50)  # nến sau now_ts: không được ảnh hưởng
    assert pb.move_stats(wild, (4, 24), now) == ref
    # nến đang chạy (giờ đóng > now_ts) cũng bị bỏ
    assert pb.move_stats(wild, (4, 24), now - 1) == pb.move_stats(bars_from(base[:103]), (4, 24), now - 1)


def test_move_stats_gap_windows_skipped_and_few_samples(atr1):
    b = bars_from([100 + i for i in range(60)])
    del b[30:32]  # thủng 2 nến (khoảng 3 giờ > 2 giờ). 60 nến -> 56 cửa sổ 4h (bắt đầu 0..55); bỏ: bắt đầu ở nến mất (30, 31),
    # kết thúc ở nến mất (26, 27), và vắt qua chỗ thủng (28, 29) -> 50
    m = pb.move_stats(b, (4,), BASE + 60 * H)["4h"]
    assert m["n"] == 50 and m["abs_close_move_atr"]["p50"] == 4.0
    c = bars_from([100 + i for i in range(60)])
    del c[30]  # thủng 1 giờ (ngày nghỉ ngắn kiểu hợp đồng tương lai) vẫn được chấp nhận: chỉ mất cửa sổ bắt đầu/kết thúc ở nến mất
    assert pb.move_stats(c, (4,), BASE + 60 * H)["4h"]["n"] == 54
    few = pb.move_stats(bars_from([100 + i for i in range(20)]), (4, 24), BASE + 20 * H)
    assert few["4h"] == {"n": 16, "status": "FEW_SAMPLES"} and few["24h"] == {"n": 0, "status": "FEW_SAMPLES"}


def test_move_stats_requires_now_and_valid_horizon(atr1):
    with pytest.raises(ValueError):
        pb.move_stats(bars_from([1.0] * 50), (4,), None)
    with pytest.raises(ValueError):
        pb.move_stats(bars_from([1.0] * 50), (0,), BASE + 50 * H)


# ---------- daily_range ----------

def day_bars(k, lo, hi, n=24):
    """Ngày k: n nến, một nến có đỉnh hi, một nến có đáy lo."""
    out = []
    for h in range(n):
        out.append(ta.Bar(BASE + k * 86400 + h * H, 100, hi if h == 1 else 100.5, lo if h == 2 else 99.5, 100, 1.0))
    return out


def test_daily_range_hand_values():
    b = []
    for k in range(25):                 # ngày 0..24, biên độ = k + 1 (1..25)
        b += day_bars(k, 99.0, 99.0 + k + 1)
    b += day_bars(25, 99.0, 102.0, n=6)  # hôm nay: 6 nến đã đóng, biên 3
    now = BASE + 25 * 86400 + 6 * H
    d = pb.daily_range(b, now)
    # 25 ngày: trung vị = giá trị thứ 13 = 13 ; p80: rank 19,2 -> 20 + 0,2 x 1 = 20,2 ; hôm nay 3 -> 3/13 = 23,1%
    assert d == {"n_days": 25, "median": 13.0, "p80": 20.2, "today_range": 3.0, "today_pct_of_median": 23.1}
    # chưa có nến hôm nay
    d2 = pb.daily_range(b[:-6], BASE + 25 * 86400)
    assert d2["today_range"] is None and d2["today_pct_of_median"] is None and d2["median"] == 13.0


def test_daily_range_ignores_fragment_days_and_few_days():
    b = []
    for k in range(25):
        b += day_bars(k, 99.0, 99.0 + k + 1, n=7 if k == 3 else 24)  # ngày 3 chỉ 7 nến: bỏ
    d = pb.daily_range(b, BASE + 25 * 86400)
    assert d["n_days"] == 24
    assert pb.daily_range(b[:5 * 24], BASE + 5 * 86400) == {"n_days": 4, "status": "FEW_SAMPLES"}
    assert pb.daily_range([], BASE) == {"n_days": 0, "status": "FEW_SAMPLES"}


def test_daily_range_no_lookahead():
    b = []
    for k in range(25):
        b += day_bars(k, 99.0, 99.0 + k + 1)
    ref = pb.daily_range(b, BASE + 25 * 86400)
    assert pb.daily_range(b + day_bars(25, 0.0, 1e6), BASE + 25 * 86400) == ref


# ---------- thống kê tín hiệu ----------

def trade(side, outcome, r, t=0):
    return bt.Trade(side, t, t + H, bt.D(1), bt.D(1), bt.D(1), bt.D(1), outcome, bt.D(str(r)))


def trades40():
    return ([trade("buy", "tp", 1.5)] * 16 + [trade("buy", "sl", -1)] * 24)


def test_stats_from_trades_hand_values():
    s = pb.stats_from_trades(trades40(), side="buy", edge_status="unproven", strategy_name="baseline")
    n, w, z = 40, 16, 1.96
    p = w / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d                              # công thức Wilson viết lại độc lập
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    assert s["status"] == "OK" and s["n"] == 40 and s["tp"] == 16 and s["sl"] == 24
    assert s["hit_rate_pct"] == 40.0
    assert s["ci95_pct"] == [round((centre - half) * 100, 1), round((centre + half) * 100, 1)]
    # tay: tâm = (0,4 + 0,048020)/1,09604 = 0,408700 ; nửa rộng = 1,96 x sqrt(0,006 + 0,0006002)/1,09604 = 0,14527
    assert s["ci95_pct"] == [26.3, 55.4]
    # kỳ vọng = (16 x 1,5 - 24)/40 = 0 ; ss = 16 x 2,25 + 24 x 1 = 60 ; SE = sqrt(60/39/40) = 0,196
    assert s["expectancy_r"] == 0.0 and s["se_r"] == pytest.approx(math.sqrt(60 / 39 / 40), abs=1e-3)
    assert s["summary"].startswith("Thống kê quá khứ (lệnh mua, n=40): chạm TP trước SL 40,0% (Wilson 95%: 26,3-55,4%)")
    assert s["note"] == "Thống kê quá khứ, không phải dự báo" and s["edge_status"] == "unproven"


def test_few_trades_gives_no_rates():
    s = pb.stats_from_trades(trades40()[:12] + [trade("buy", "sl", -1)] * 17, side=None, edge_status="unproven",
                             strategy_name="baseline")   # 29 lệnh
    assert s["n"] == 29 and s["status"] == codes.FEW_TRADES
    assert s["hit_rate_pct"] is None and s["ci95_pct"] is None and s["expectancy_r"] is None and s["se_r"] is None
    assert "không đủ lệnh" in s["summary"] and "%" not in s["summary"]
    s30 = pb.stats_from_trades([trade("buy", "sl", -1)] * 30, side=None, edge_status="unproven", strategy_name="x")
    assert s30["status"] == "OK" and s30["hit_rate_pct"] == 0.0 and s30["ci95_pct"][0] == 0.0


def test_side_filter_and_timeouts_not_hits():
    ts = [trade("buy", "tp", 1.5)] * 10 + [trade("buy", "timeout", 0.2)] * 25 + [trade("sell", "sl", -1)] * 5
    assert pb.stats_from_trades(ts, side="buy", edge_status="unproven", strategy_name="b")["n"] == 35
    assert pb.stats_from_trades(ts, side="sell", edge_status="unproven", strategy_name="b")["status"] == codes.FEW_TRADES
    s = pb.stats_from_trades(ts, side="buy", edge_status="unproven", strategy_name="b")
    assert s["tp"] == 10 and s["timeouts"] == 25 and s["hit_rate_pct"] == round(10 / 35 * 100, 1)
    assert pb._side_filter(None, "TĂNG") == "buy" and pb._side_filter(None, "GIẢM") == "sell"
    assert pb._side_filter(None, "ĐỨNG NGOÀI") is None
    with pytest.raises(ValueError):
        pb._side_filter("long", None)


def test_signal_stats_uses_backtest_and_edge_status(monkeypatch):
    res = bt.BacktestResult("GOLD", "h4h1", 10, BASE, BASE + 99 * H)
    res.trades = trades40()
    seen = {}

    def fake_run(inst, h1, m15, mode, **kw):
        seen.update(sym=inst.symbol, mode=mode, m15=m15)
        return res
    monkeypatch.setattr(bt, "run", fake_run)
    s = pb.signal_stats("gold", "buy", h1_bars=[])
    assert seen == {"sym": "GOLD", "mode": "h4h1", "m15": None} and s["n"] == 40 and s["period_from"] is not None
    assert s["edge_status"] == "unproven"
    with pytest.raises(bt.BacktestError):
        pb.signal_stats("NOPE", "buy", h1_bars=[])


# ---------- đệm: chỉ đọc, không mạng ----------

def write_cache(inst, bars, tmp_path):
    safe = "".join("_3D" if c == "=" else c for c in inst.yahoo_symbol)
    history._write_cache(tmp_path / f"{safe}_1h_730d.csv", bars)


def test_cached_signal_stats_cache_only(tmp_path):
    inst = load_config().instruments["EURUSD"]
    assert pb.cached_signal_stats("EURUSD", "buy", cache_dir=tmp_path) is None   # không có đệm, không gọi mạng (no_network)
    old = [ta.Bar(1_700_000_000 - 1_700_000_000 % H + i * H, 1.1, 1.1002, 1.0998, 1.1, 1.0) for i in range(300)]
    write_cache(inst, old, tmp_path)
    import os
    p = next(tmp_path.glob("*.csv"))
    os.utime(p, (1, 1))   # đệm rất cũ vẫn được dùng, không đi tải lại
    s = pb.cached_signal_stats("EURUSD", "buy", cache_dir=tmp_path)
    assert s is not None and s["status"] == codes.FEW_TRADES and s["n"] == 0
    assert pb.cached_signal_stats("NOPE", "buy", cache_dir=tmp_path) is None


def test_probability_module_has_no_network_imports():
    import ast
    from pathlib import Path
    tree = ast.parse((Path(__file__).resolve().parent.parent / "app" / "probability.py").read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            mods.add(n.module.split(".")[0])
    assert not mods & {"urllib", "http", "socket", "requests", "httpx", "aiohttp", "ssl"}


def test_cache_hit_stats():
    assert pb.cache_hit_stats(None) is None
    assert pb.cache_hit_stats({"trades": 50, "wins": None}) is None
    assert pb.cache_hit_stats({"trades": 12, "wins": 5}) == {
        "side": "both", "n": 12, "status": "FEW_TRADES", "hit_rate_pct": None, "ci95_pct": None, "note": pb.NOTE}
    r = pb.cache_hit_stats({"trades": 100, "wins": 50})
    assert r["hit_rate_pct"] == 50.0 and r["ci95_pct"] == [40.4, 59.6]
    assert r["side"] == "both" and r["note"] == "Thống kê quá khứ, không phải dự báo"


def test_read_cache_exposes_wins(tmp_path):
    bt.write_cache("EURUSD", {"mode": "h4h1", "trades": 40, "expectancy_r": -0.1, "wins": 16}, __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc), tmp_path)
    assert bt.read_cache("EURUSD", tmp_path)["wins"] == 16
    bt.write_cache("EURUSD", {"mode": "h4h1", "trades": 40, "expectancy_r": -0.1, "wins": 99}, __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc), tmp_path)
    assert bt.read_cache("EURUSD", tmp_path)["wins"] is None


# ---------- CLI ----------

def yahoo_json(bars):
    return json.dumps({"chart": {"result": [{"timestamp": [b.t for b in bars], "indicators": {"quote": [{
        "open": [b.o for b in bars], "high": [b.h for b in bars], "low": [b.l for b in bars],
        "close": [b.c for b in bars], "volume": [b.v for b in bars]}]}}], "error": None}}).encode()


def test_cli_prob_json_contract(monkeypatch):
    t0 = 1_700_000_000 - 1_700_000_000 % 86400
    bars = [ta.Bar(t0 + i * H, 1.1, 1.1 + 0.001 * (1 + i % 3), 1.1 - 0.001 * (1 + i % 2), 1.1 + 0.0005 * (i % 4 - 1.5), 1.0)
            for i in range(600)]
    monkeypatch.setattr(history, "_http_get", lambda url: yahoo_json(bars))
    code, out = run_cli(["prob", "--symbol", "eurusd", "--side", "buy", "--json"])
    j = json.loads(out)
    p = j["prob"]
    assert code == 0 and j["ok"] and j["reason_code"] == "OK" and j["schema_version"] == "1"
    assert p["symbol"] == "EURUSD" and p["note"] == "Thống kê quá khứ, không phải dự báo"
    assert set(p["source"]) == {"yahoo_symbol", "interval", "from", "to"} and p["source"]["yahoo_symbol"] == "EURUSD=X"
    assert set(p["moves"]) == {"4h", "24h"} and p["moves"]["4h"]["n"] > 100
    assert set(p["moves"]["4h"]) == {"n", "abs_close_move_atr", "range_atr", "up_rate_pct"}
    assert "median" in p["daily_range"] or "status" in p["daily_range"]
    assert p["signal"]["status"] == "FEW_TRADES" and p["signal"]["hit_rate_pct"] is None and codes.FEW_TRADES in j["warnings"]
    code, out = run_cli(["prob", "--symbol", "EURUSD"])
    assert code == 0 and "Thống kê quá khứ, không phải dự báo" in out and "Biên độ giá" in out


def test_cli_prob_no_data_and_bad_symbol(monkeypatch):
    def down(url):
        raise OSError("không mạng")
    monkeypatch.setattr(history, "_http_get", down)
    code, out = run_cli(["prob", "--symbol", "GOLD", "--json"])
    j = json.loads(out)
    assert code == 2 and j["reason_code"] == "NO_DATA" and j["prob"] is None and not j["ok"]
    code, out = run_cli(["prob", "--symbol", "ZZZ", "--json"])
    assert code == 2 and json.loads(out)["reason_code"] == "UNSUPPORTED_SYMBOL"
    code, out = run_cli(["prob", "--symbol", "GOLD", "--side", "x", "--json"])
    assert code == 1 and json.loads(out)["reason_code"] == "BAD_INPUT" and "prob" in json.loads(out)


def test_cli_prob_instrument_without_yahoo_symbol(monkeypatch):
    import dataclasses
    from app.instruments import InstrumentsConfig
    cfg = load_config()
    noy = InstrumentsConfig(cfg.account_type, cfg.verified, cfg.verified_on,
                            {**cfg.instruments, "GOLD": dataclasses.replace(cfg.instruments["GOLD"], yahoo_symbol="")})
    monkeypatch.setattr(cli, "load_config", lambda: noy)
    code, out = run_cli(["prob", "--symbol", "GOLD", "--json"])
    assert code == 2 and json.loads(out)["reason_code"] == "NO_DATA"


PLAN_ARGS = ["plan", "--symbol", "GOLD", "--side", "buy", "--entry", "3575.3", "--sl", "3565", "--tp", "3597",
             "--tv-price", "3575.0", "--xm-price", "3575.4", "--equity", "1040", "--peak", "1060",
             "--now", "2026-12-02T10:00:00+00:00", "--no-news-check", "--json"]


def test_cli_plan_history_null_without_cache_and_numbers_unchanged(monkeypatch):
    code, out = run_cli(PLAN_ARGS)
    j = json.loads(out)
    assert code == 0 and j["plan"]["history"] is None and j["warnings"] == [codes.HISTORY_UNAVAILABLE]
    code, out = run_cli(PLAN_ARGS[:-1])
    assert "HISTORY_UNAVAILABLE" in out or "không đủ dữ liệu" in out
    assert j["plan"]["lot_mt5"] and j["plan"]["rr_display"]


def test_cli_plan_history_from_cache_only(tmp_path, monkeypatch):
    inst = load_config().instruments["GOLD"]
    bars = [ta.Bar(1_700_000_000 - 1_700_000_000 % H + i * H, 2000, 2000.2, 1999.8, 2000, 1.0) for i in range(300)]
    code, out = run_cli(PLAN_ARGS)
    nocache = json.loads(out)["plan"]
    monkeypatch.setattr(history, "CACHE_DIR", tmp_path)
    write_cache(inst, bars, tmp_path)
    code, out = run_cli(PLAN_ARGS)
    j = json.loads(out)
    assert code == 0 and j["warnings"] == [codes.FEW_TRADES] and j["plan"]["history"]["status"] == codes.FEW_TRADES
    assert {k: v for k, v in j["plan"].items() if k != "history"} == {k: v for k, v in nocache.items() if k != "history"}
    for k in ("lot_mt5", "sl_mt5", "tp_mt5", "entry_mt5", "rr_display"):
        assert j["plan"][k] == nocache[k]
    assert j["plan"]["history"]["side"] == "buy" and j["plan"]["history"]["note"] == "Thống kê quá khứ, không phải dự báo"
    code, out = run_cli(PLAN_ARGS[:-1])
    assert "Thống kê quá khứ (lệnh mua, n=0)" in out


def test_cli_plan_refused_has_no_history(monkeypatch):
    args = list(PLAN_ARGS)
    args[args.index("--tp") + 1] = "3570"   # BAD_LEVELS
    code, out = run_cli(args)
    j = json.loads(out)
    assert code == 2 and j["plan"] is None and j["warnings"] == []


def test_skill_has_history_section():
    from pathlib import Path
    t = (Path(__file__).resolve().parent.parent / ".claude" / "skills" / "xm-analyst" / "SKILL.md").read_text(encoding="utf-8")
    for n in ("python -m app.cli prob", "Thống kê quá khứ (n=", "plan.history", "HISTORY_UNAVAILABLE", "FEW_TRADES",
              "xác suất thắng lệnh này"):
        assert n in t, n


def test_scan_candidate_history_from_backtest_cache(tmp_path):
    import datetime as dt
    from tests.test_scan import fx, run_scan
    from app import scan
    c = run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], backtest_dir=tmp_path)["candidates"][0]
    assert c["history"] is None
    bt.write_cache("EURUSD", {"mode": "h4h1", "trades": 100, "expectancy_r": -0.1, "wins": 50}, dt.datetime.now(dt.timezone.utc),
                   tmp_path)
    p = run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], backtest_dir=tmp_path)
    c = p["candidates"][0]
    assert c["history"] == {"side": "both", "n": 100, "status": "OK", "hit_rate_pct": 50.0,
                               "ci95_pct": [40.4, 59.6], "note": "Thống kê quá khứ, không phải dự báo"}
    assert "Wilson 95%: 40,4-59,6%" in scan.to_text(p) and c["backtest"]["trades"] == 100
