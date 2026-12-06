"""Test app/strategy.py và việc tv/plan/backtest/skill dùng config/strategy.yaml (US-10). KHÔNG dùng mạng."""
import contextlib
import io
import json
import re
from decimal import Decimal as D
from pathlib import Path

import pytest

from app import analysis, backtest as bt, cli, codes, econ_calendar, plan as P, strategy as st, tv
from app.instruments import load_config
from tests import test_backtest as tb
from tests import test_tv as ttv

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "xm-analyst" / "SKILL.md"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("test gọi mạng thật")
    monkeypatch.setattr("urllib.request.urlopen", boom)


def test_shipped_yaml_equals_original_rules():
    s = st.load()
    assert s == st.DEFAULT
    assert (s.bias_threshold, s.require_m15, s.sl_atr_mult, s.min_sl_spread_ratio, s.min_rr) == (
        D("0.1"), True, D("0.5"), D(0), D("1.5"))
    assert s.sessions_utc is None and s.symbols_enabled is None and s.edge_status == "unproven"
    assert s.bias_threshold == tv.BIAS_THRESHOLD and s.min_rr == P.MIN_RR and s.sl_atr_mult == D("0.5")


@pytest.mark.parametrize("bad,frag", [
    ({"bias_threshold": 0}, "bias_threshold"), ({"bias_threshold": 1.2}, "bias_threshold"),
    ({"bias_threshold": "0.1"}, "phải là số"), ({"bias_threshold": True}, "phải là số"),
    ({"require_m15": "yes"}, "require_m15"), ({"sl_atr_mult": -1}, "sl_atr_mult"),
    ({"min_sl_spread_ratio": -1}, "min_sl_spread_ratio"), ({"min_rr": 0}, "min_rr"),
    ({"sessions_utc": [[17, 7]]}, "sessions_utc"), ({"sessions_utc": [7, 17]}, "sessions_utc"),
    ({"sessions_utc": []}, "sessions_utc"), ({"sessions_utc": [[0, 25]]}, "sessions_utc"),
    ({"symbols_enabled": []}, "symbols_enabled"), ({"symbols_enabled": [1]}, "symbols_enabled"),
    ({"edge_status": "great"}, "edge_status"), ({"name": ""}, "name"), ({"foo": 1}, "khóa lạ"),
])
def test_validation_errors_are_clear(bad, frag):
    with pytest.raises(st.StrategyError, match=frag):
        st.from_dict(bad)


def test_symbols_enabled_must_exist_in_instruments():
    with pytest.raises(st.StrategyError, match="FOOBAR"):
        st.from_dict({"symbols_enabled": ["EURUSD", "foobar"]})
    assert st.from_dict({"symbols_enabled": ["eurusd"]}).symbols_enabled == ("EURUSD",)


def test_load_errors(tmp_path):
    with pytest.raises(st.StrategyError, match="thiếu"):
        st.load(tmp_path / "none.yaml")
    p = tmp_path / "x.yaml"
    p.write_text("a: [unclosed", encoding="utf-8")
    with pytest.raises(st.StrategyError):
        st.load(p)
    p.write_text("- 1\n- 2\n", encoding="utf-8")
    with pytest.raises(st.StrategyError, match="bảng"):
        st.load(p)


def test_yaml_roundtrip_and_filters(tmp_path):
    s = st.Strategy(name="x", edge_status="proven_oos", bias_threshold=D("0.3"), require_m15=False, sl_atr_mult=D("1.5"),
                    min_sl_spread_ratio=D(5), min_rr=D("2.0"), sessions_utc=((7, 17),), symbols_enabled=("EURUSD",))
    p = tmp_path / "s.yaml"
    p.write_text(st.to_yaml(s, "dòng 1\ndòng 2"), encoding="utf-8")
    assert st.load(p) == s
    assert s.in_session(7) and s.in_session(16) and not s.in_session(17) and not s.in_session(6)
    assert s.symbol_enabled("eurusd") and not s.symbol_enabled("GOLD")
    assert st.DEFAULT.in_session(3) and st.DEFAULT.symbol_enabled("GOLD")


# --- analysis / tv / plan ---

def test_conclude_without_m15():
    assert analysis.conclude("up", "up", "down") == analysis.STAND_ASIDE
    assert analysis.conclude("up", "up", "down", require_m15=False) == analysis.UP_CONCLUSION
    assert analysis.conclude("down", "down", "up", False) == analysis.DOWN_CONCLUSION


def test_bias_threshold_parameter():
    assert tv.bias_from_score("0.2") == "up" and tv.bias_from_score("0.2", D("0.3")) == "flat"
    assert tv.bias_from_score("-0.4", "0.3") == "down"


def test_plan_min_rr_and_sl_tightness():
    kw = dict(symbol="EURUSD", side="buy", entry="1.0974", sl="1.0950", tp="1.1030", tv_price="1.0974",
              xm_price="1.0974", equity=1000, peak=1000, news_check=False)
    base = P.plan(**kw)
    assert base.ok  # R:R ~ 2,2
    r = P.plan(**kw, strategy=st.Strategy(min_rr=D("2.5")))
    assert not r.ok and r.reason_code == codes.RR_TOO_LOW and "2,5" in r.message
    # |vào - SL| = 0,0024 = 12,6 spread: ngưỡng 20 spread từ chối, 5 thì qua
    t = P.plan(**kw, strategy=st.Strategy(min_sl_spread_ratio=D(20)))
    assert not t.ok and t.reason_code == codes.SL_TOO_TIGHT and codes.SL_TOO_TIGHT in codes.ALL_CODES
    assert P.plan(**kw, strategy=st.Strategy(min_sl_spread_ratio=D(5))).ok


def test_sl_offset_mult_default_and_override():
    assert P.sl_offset("GOLD", "buy", "3565", "6")["offset"] == D("3.0")
    o = P.sl_offset("GOLD", "buy", "3565", "6", atr_mult="1.5")
    assert o["offset"] == D("9.0") and o["sl"] == D("3556.00")


def test_tv_filters_symbol_and_session():
    fetch = ttv.fake()
    ok = tv.analyze(ttv.inst(), now=ttv.OPEN_NOW, fetch=fetch, strategy=st.DEFAULT)
    assert ok.data["conclusion"] == "TĂNG"
    off = tv.analyze(ttv.inst(), now=ttv.OPEN_NOW, fetch=fetch, strategy=st.Strategy(symbols_enabled=("EURUSD",)))
    assert off.ok and off.data["conclusion"] == analysis.STAND_ASIDE and "symbols_enabled" in off.message
    h = ttv.OPEN_NOW.hour
    out = tv.analyze(ttv.inst(), now=ttv.OPEN_NOW, fetch=fetch,
                     strategy=st.Strategy(sessions_utc=((h + 1, h + 2),)))
    assert out.data["conclusion"] == analysis.STAND_ASIDE and "sessions_utc" in out.message
    ins = tv.analyze(ttv.inst(), now=ttv.OPEN_NOW, fetch=fetch, strategy=st.Strategy(sessions_utc=((h, h + 1),)))
    assert ins.data["conclusion"] == "TĂNG"
    hi = tv.analyze(ttv.inst(), now=ttv.OPEN_NOW, fetch=fetch, strategy=st.Strategy(bias_threshold=D("0.9")))
    assert hi.data["bias"] == {"h4": "flat", "h1": "flat", "m15": "flat"} and hi.data["conclusion"] == analysis.STAND_ASIDE


# --- backtest nhận tham số ---

def test_backtest_uses_strategy(monkeypatch):
    monkeypatch.setattr(bt.ta, "rating_series",
                        lambda bars: [bt.ta.Rating(0.5, 0.5, 0.5) if b.t >= tb.T0 else None for b in bars])
    b = tb.series([tb.QUIET, (1.1010, 1.0955, 1.1000)] + [tb.QUIET] * 200)
    base = bt.run(tb.EUR, b, None, "h4h1")
    assert base.trades and base.trades == bt.run(tb.EUR, b, None, "h4h1", strategy=st.DEFAULT).trades
    t = base.trades[0]
    hour = t.t_entry % 86400 // 3600

    def n(**kw):
        return len(bt.run(tb.EUR, b, None, "h4h1", strategy=st.Strategy(**kw)).trades)
    assert n(sessions_utc=((hour, hour + 1),)) >= 1 and n(sessions_utc=((hour + 2, hour + 3),)) == 0
    assert n(symbols_enabled=("GOLD",)) == 0 and n(symbols_enabled=("EURUSD",)) >= 1
    assert n(min_rr=D("5")) == 0
    assert n(min_sl_spread_ratio=D(1000)) == 0
    wide = bt.run(tb.EUR, b, None, "h4h1", strategy=st.Strategy(sl_atr_mult=D("0.5"), min_rr=D("1.5")))
    assert wide.trades[0].sl == t.sl


# --- CLI / skill ---

def run_cli(args, monkeypatch, **kw):
    monkeypatch.setattr(tv, "_http_post", ttv.fake(**kw))
    monkeypatch.setattr(tv, "_now", lambda: ttv.OPEN_NOW)
    monkeypatch.setattr(econ_calendar, "_http_get", lambda url: (_ for _ in ()).throw(OSError("không mạng")))
    monkeypatch.setattr(econ_calendar, "CACHE_DIR", Path("/nonexistent-cache-dir"))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(args)
    return code, buf.getvalue()


def test_tv_cli_has_strategy_field_and_label(monkeypatch):
    code, out = run_cli(["tv", "--symbol", "GOLD", "--json"], monkeypatch)
    assert code == 0 and json.loads(out)["strategy"] == {"name": "baseline", "edge_status": "unproven"}
    code, out = run_cli(["tv", "--symbol", "GOLD"], monkeypatch)
    assert "edge_status: unproven" in out and "chưa chứng minh có lợi thế" in out


def test_plan_cli_has_strategy_field_even_when_refused(capsys):
    args = ["plan", "--symbol", "EURUSD", "--side", "buy", "--entry", "1.0974", "--sl", "1.0950", "--tv-price", "1.0974",
            "--xm-price", "1.0974", "--equity", "1000", "--peak", "1000", "--no-news-check", "--json"]
    assert cli.main(args + ["--tp", "1.1030"]) == 0
    assert json.loads(capsys.readouterr().out)["strategy"]["edge_status"] == "unproven"
    assert cli.main(args + ["--tp", "1.0980"]) == 2  # R:R thấp: từ chối vẫn có `strategy`
    j = json.loads(capsys.readouterr().out)
    assert j["reason_code"] == "RR_TOO_LOW" and j["strategy"] == {"name": "baseline", "edge_status": "unproven"}


def test_bad_strategy_file_is_config_error(monkeypatch, tmp_path, capsys):
    p = tmp_path / "s.yaml"
    p.write_text("min_rr: 0\n", encoding="utf-8")
    monkeypatch.setattr(st, "CONFIG_PATH", p)
    code = cli.main(["sl-offset", "--symbol", "GOLD", "--side", "buy", "--level", "3565", "--atr-h1", "6", "--json"])
    j = json.loads(capsys.readouterr().out)
    assert code == 1 and j["reason_code"] == "CONFIG_ERROR" and "min_rr" in j["message"]


def test_skill_mentions_edge_status():
    t = SKILL.read_text(encoding="utf-8")
    for needle in ("strategy.edge_status", "unproven", "proven_oos", "chưa chứng minh có lợi thế", "strategy.name"):
        assert needle in t, needle
    assert re.search(r"Quy tắc:.*strategy\.edge_status", t)
