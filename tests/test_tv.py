"""Test app/tv.py và lệnh `tv` — KHÔNG dùng mạng: phản hồi máy quét được giả lập."""
import ast
import http.client
import io
import json
import contextlib
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app import codes, cli, econ_calendar, tv
from app.instruments import load_config

ROOT = Path(__file__).resolve().parent.parent
OPEN_NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)    # thứ Tư, thị trường mở
CLOSED_NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)  # thứ Bảy, đóng

GOLD_ROW = {
    "close": 3575.04, "ATR|60": 6.0, "RSI|240": 61.23, "RSI|60": 55.5, "RSI|15": 48.0,
    "Recommend.All|240": 0.5, "Recommend.All|60": 0.2, "Recommend.All|15": 0.0,
    "Pivot.M.Classic.S3|15": 3500.0, "Pivot.M.Classic.S2|15": 3560.0, "Pivot.M.Classic.S1|15": 3568.0,
    "Pivot.M.Classic.Middle|15": 3572.0, "Pivot.M.Classic.R1|15": 3585.0, "Pivot.M.Classic.R2|15": 3600.0,
    "Pivot.M.Classic.R3|15": 3650.0, "update_mode": "streaming", "time": 1796338800,
}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Mọi test trong tệp này cấm mạng: lỡ gọi urlopen thật là fail ngay."""
    def boom(*a, **k):
        raise AssertionError("test gọi mạng thật")
    monkeypatch.setattr("urllib.request.urlopen", boom)


def fake(row=None, ticker="TVC:GOLD", raw=None, exc=None, seen=None):
    def f(url, body):
        if seen is not None:
            seen.append((url, json.loads(body)))
        if exc is not None:
            raise exc
        if raw is not None:
            return raw
        r = dict(GOLD_ROW, **(row or {}))
        return json.dumps({"totalCount": 1, "data": [{"s": ticker, "d": [r[c] for c in tv.COLUMNS]}]}).encode()
    return f


def inst(sym="GOLD"):
    return load_config().instruments[sym]


def test_request_shape_and_happy_path():
    seen = []
    r = tv.analyze(inst(), now=OPEN_NOW, fetch=fake(seen=seen))
    url, body = seen[0]
    assert url == "https://scanner.tradingview.com/cfd/scan"
    assert body == {"symbols": {"tickers": ["TVC:GOLD"]}, "columns": tv.COLUMNS}
    assert r.ok and r.reason_code == codes.OK and r.warnings == []
    d = r.data
    assert d["source"] == "TVC:GOLD" and d["realtime"] is True and d["market"] == "open"
    assert d["price"] == 3575.04 and d["price_mt5"] == "3575.04" and d["atr_h1"] == 6.0
    assert d["bias"] == {"h4": "up", "h1": "up", "m15": "flat"} and d["conclusion"] == "TĂNG"
    # lọc 2 x ATR = 12: 3560 (cách 15.04), 3500, 3600, 3650 bị bỏ; 3585 cách 9.96 được giữ
    assert d["supports"] == [3572.0, 3568.0] and d["resistances"] == [3585.0]
    assert d["supports_mt5"] == ["3572.00", "3568.00"] and d["resistances_mt5"] == ["3585.00"]
    assert d["max_distance"] == 12.0 and d["fetched_vn"] == "17:00 02/12"
    assert d["rsi"] == {"h4": 61.2, "h1": 55.5, "m15": 48.0}


def test_forex_screener_and_digits():
    seen = []
    row = {"close": 1.09741234, "ATR|60": 0.0012, **{f"Pivot.M.Classic.{c}|15": None for c in
                                                     ("S3", "S2", "S1", "Middle", "R1", "R2", "R3")},
           "Pivot.M.Classic.S1|15": 1.0965}
    r = tv.analyze(inst("EURUSD"), now=OPEN_NOW, fetch=fake(row, "FX_IDC:EURUSD", seen=seen))
    assert seen[0][0].endswith("/forex/scan") and r.ok
    assert r.data["price_mt5"] == "1.09741" and r.data["supports_mt5"] == ["1.09650"]
    assert r.data["resistances"] == [] and r.data["pivots"]["r1"] is None


@pytest.mark.parametrize("score,bias", [(0.1, "flat"), (-0.1, "flat"), (0.1001, "up"), (-0.1001, "down"),
                                        (0, "flat"), (1, "up"), (-1, "down")])
def test_bias_threshold(score, bias):
    assert tv.bias_from_score(score) == bias


@pytest.mark.parametrize("scores,concl", [((-0.6, -0.3, 0.05), "GIẢM"), ((0.6, -0.3, 0.0), "ĐỨNG NGOÀI"),
                                          ((0.6, 0.3, -0.5), "ĐỨNG NGOÀI")])
def test_conclusion_uses_rule(scores, concl):
    row = dict(zip(("Recommend.All|240", "Recommend.All|60", "Recommend.All|15"), scores))
    assert tv.analyze(inst(), now=OPEN_NOW, fetch=fake(row)).data["conclusion"] == concl


def test_delayed_mode_warns():
    r = tv.analyze(inst(), now=OPEN_NOW, fetch=fake({"update_mode": "delayed_streaming_900"}))
    assert r.ok and r.data["realtime"] is False and codes.DATA_DELAYED in r.warnings
    assert "không phải thời gian thực" in r.message and "DELAYED" in tv.to_text(r)


def test_market_closed_not_realtime():
    r = tv.analyze(inst(), now=CLOSED_NOW, fetch=fake())
    assert r.data["market"] == "closed" and r.data["realtime"] is False
    assert codes.DATA_DELAYED in r.warnings and "Thị trường đang đóng" in r.message
    assert "real-time" not in tv.to_text(r)


@pytest.mark.parametrize("kw", [
    dict(exc=urllib.error.URLError("down")), dict(exc=TimeoutError()), dict(exc=OSError("reset")),
    dict(exc=http.client.IncompleteRead(b"")), dict(exc=http.client.BadStatusLine("x")),
    dict(exc=http.client.RemoteDisconnected("x")), dict(raw=b"\xff\xfe"),
    dict(raw=b"<html>"), dict(raw=b'{"totalCount":0,"data":[]}'), dict(raw=b'{"error":"bad"}'),
    dict(raw=b"[]"), dict(raw=b'{"data":[{"s":"TVC:GOLD","d":[1,2]}]}'),
])
def test_no_data_cases(kw):
    r = tv.analyze(inst(), now=OPEN_NOW, fetch=fake(**kw))
    assert not r.ok and r.reason_code == codes.NO_DATA and r.data is None
    assert "Không có dữ liệu" in r.message


def test_wrong_ticker_in_reply_is_no_data():
    r = tv.analyze(inst(), now=OPEN_NOW, fetch=fake(ticker="TVC:SILVER"))
    assert r.reason_code == codes.NO_DATA


@pytest.mark.parametrize("row,field", [
    ({"close": None}, "close"), ({"close": 0}, "close"), ({"ATR|60": None}, "ATR|60"),
    ({"ATR|60": -1.0}, "ATR|60"), ({"Recommend.All|60": None}, "Recommend.All|60"),
    ({"Recommend.All|15": "x"}, "Recommend.All|15"), ({"Recommend.All|240": 2.0}, "Recommend.All|240"),
    ({"close": True}, "close"), ({"close": 1e30}, "close"), ({"ATR|60": 1e30}, "ATR|60"),
    ({"close": 1e-9}, "close"), ({"ATR|60": 0.0001}, "ATR|60"),
])
def test_missing_required_field(row, field):
    r = tv.analyze(inst(), now=OPEN_NOW, fetch=fake(row))
    assert not r.ok and r.reason_code == codes.NO_DATA and field in r.message and r.data is None


def test_nonfinite_rejected():
    raw = json.dumps({"data": [{"s": "TVC:GOLD", "d": [float("nan") if c == "close" else GOLD_ROW[c]
                                                       for c in tv.COLUMNS]}]}).encode()
    assert tv.analyze(inst(), now=OPEN_NOW, fetch=fake(raw=raw)).reason_code == codes.NO_DATA


def test_no_level_in_range():
    piv = {f"Pivot.M.Classic.{c}|15": 9000.0 for c in ("S3", "S2", "S1", "Middle", "R1", "R2", "R3")}
    r = tv.analyze(inst(), now=OPEN_NOW, fetch=fake(piv))
    assert r.ok and r.data["supports"] == [] and r.data["resistances"] == []
    assert "không đưa mức giá" in r.message


def test_out_of_range_values_dropped_not_crash():
    row = {"Pivot.M.Classic.R1|15": 1e30, "RSI|60": -5.0, "RSI|240": 1e30, "time": 1e20}
    r = tv.analyze(inst(), now=OPEN_NOW, fetch=fake(row))
    assert r.ok and r.data["pivots"]["r1"] is None and r.data["resistances"] == []
    assert r.data["rsi"]["h1"] is None and r.data["rsi"]["h4"] is None and r.data["bar_time_utc"] is None
    assert tv.analyze(inst(), now=OPEN_NOW, fetch=fake({"time": 1e13})).data["bar_time_utc"] is None


def test_unknown_exchange_is_config_error(monkeypatch):
    i = inst()
    bad = type(i)(**{**i.__dict__, "tv_exchange": "NOSUCHEXCHANGE"})
    with pytest.raises(tv.UnsupportedExchange):
        tv.analyze(bad, now=OPEN_NOW, fetch=fake())
    import app.instruments as ins
    real = ins.load_config

    def patched(path=None):
        c = real(path)
        c.instruments["GOLD"] = bad
        return c
    monkeypatch.setattr(cli, "load_config", patched)
    code, out = _cli(["tv", "--symbol", "GOLD", "--json"], monkeypatch)
    assert code == 1 and json.loads(out)["reason_code"] == "CONFIG_ERROR"


def test_cli_has_no_now_override(monkeypatch):
    code, out = _cli(["tv", "--symbol", "GOLD", "--now", "2026-12-02T10:00:00Z", "--json"], monkeypatch)
    assert code == 1 and json.loads(out)["reason_code"] == "BAD_INPUT"


def _cli(args, monkeypatch, now=OPEN_NOW, **kw):
    monkeypatch.setattr(tv, "_http_post", fake(**kw))
    monkeypatch.setattr(tv, "_now", lambda: now)
    # US-14: `tv` hỏi lịch ngày lễ; ở đây lịch "lỗi" (bỏ qua yên lặng), không dùng mạng, không ghi đệm
    monkeypatch.setattr(econ_calendar, "_http_get", lambda url: (_ for _ in ()).throw(OSError("không mạng")))
    monkeypatch.setattr(econ_calendar, "CACHE_DIR", Path("/nonexistent-cache-dir"))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(args)
    return code, buf.getvalue()


def test_cli_json_contract(monkeypatch):
    code, out = _cli(["tv", "--symbol", "gold", "--json"], monkeypatch)
    j = json.loads(out)
    assert code == 0 and j["ok"] and j["schema_version"] == "1" and j["reason_code"] == "OK"
    assert j["disclaimer"] and j["tv"]["conclusion"] == "TĂNG" and isinstance(j["tv"]["price"], float)


def test_cli_no_data_exit_2(monkeypatch):
    code, out = _cli(["tv", "--symbol", "GOLD", "--json"], monkeypatch, exc=OSError("x"))
    j = json.loads(out)
    assert code == 2 and not j["ok"] and j["reason_code"] == "NO_DATA" and j["tv"] is None


@pytest.mark.parametrize("sym", ["EURGBP", "FOO"])
def test_cli_unsupported(sym, monkeypatch):
    code, out = _cli(["tv", "--symbol", sym, "--json"], monkeypatch)
    assert code == 2 and json.loads(out)["reason_code"] == "UNSUPPORTED_SYMBOL"


def test_cli_text(monkeypatch):
    code, out = _cli(["tv", "--symbol", "GOLD"], monkeypatch)
    assert code == 0 and "Kết luận: TĂNG" in out and "real-time" in out and "Hỗ trợ: 3572.00" in out


def test_only_tv_and_history_modules_use_network():
    net = {"urllib", "http", "socket", "requests", "httpx", "aiohttp", "ssl"}
    for f in sorted((ROOT / "app").glob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                mods.add(n.module.split(".")[0])
        if f.name not in ("tv.py", "history.py", "econ_calendar.py", "telegram_bot.py"):
            assert not (mods & net), f"{f.name} dùng mạng: {mods & net}"
    assert "scanner.tradingview.com" in tv.SCAN_URL


def test_cli_closed_market_uses_real_clock(monkeypatch):
    code, out = _cli(["tv", "--symbol", "GOLD", "--json"], monkeypatch, now=CLOSED_NOW)
    j = json.loads(out)
    assert code == 0 and j["tv"]["realtime"] is False and "DATA_DELAYED" in j["warnings"]
    assert j["tv"]["fetched_vn"] == "19:00 05/12"
