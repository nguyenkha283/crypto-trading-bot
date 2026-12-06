"""Test US-01: scan_many, `scan`, mã mới (SPEC_UNVERIFIED). KHÔNG mạng: máy quét, lịch tin, đệm đều giả."""
import contextlib
import dataclasses
import io
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app import backtest as bt_mod, cli, codes, econ_calendar as ec, scan, session, tv
from app.instruments import InstrumentsConfig, load_config
from app.plan import plan
from app.risk import calc_lot

UTC = timezone.utc
OPEN_NOW = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)     # thứ Tư
CLOSED_NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)   # thứ Bảy


@pytest.fixture(autouse=True)
def no_network(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise AssertionError("test gọi mạng thật")
    monkeypatch.setattr("urllib.request.urlopen", boom)
    monkeypatch.setattr(ec, "CACHE_DIR", tmp_path / "cal")


def row(price, atr, h4=0.5, h1=0.3, m15=0.0, s1=None, r1=None, mode="streaming"):
    r = dict.fromkeys(tv.COLUMNS)
    r.update({"close": price, "ATR|60": atr, "RSI|240": 60.0, "RSI|60": 55.5, "RSI|15": 50.0,
              "Recommend.All|240": h4, "Recommend.All|60": h1, "Recommend.All|15": m15,
              "Pivot.M.Classic.S1|15": s1, "Pivot.M.Classic.R1|15": r1, "update_mode": mode, "time": 1796338800})
    return r


# EURUSD-kiểu: giá 1.1, ATR 0.004 -> SL 1.09700 (hỗ trợ 1.099 - 0.002), TP 1.108: R:R = 0.00781 / 0.00319
def fx(**kw):
    base = dict(price=1.1, atr=0.004, s1=1.099, r1=1.108)
    base.update(kw)
    return row(**base)


def make_fetch(table, seen=None):
    """table: {ticker: row dict}. Mã không có trong bảng thì không có dòng (giống máy quét thật)."""
    def f(url, body):
        j = json.loads(body)
        if seen is not None:
            seen.append((url, j["symbols"]["tickers"]))
        data = [{"s": t, "d": [table[t][c] for c in tv.COLUMNS]} for t in j["symbols"]["tickers"] if t in table]
        return json.dumps({"totalCount": len(data), "data": data}).encode()
    return f


def cal_with(*evs):
    return ec.Calendar([ec.Event(t, c, i, when, "", "") for (t, c, i, when) in evs], 0, OPEN_NOW)


def equal_spread_cfg():
    """EURUSD/GBPUSD/AUDUSD cùng spread_ref để R:R bằng nhau khi mức giá giống nhau (kiểm khóa 2 và 3)."""
    cfg = load_config()
    insts = dict(cfg.instruments)
    for s in ("GBPUSD", "AUDUSD"):
        insts[s] = dataclasses.replace(insts[s], spread_ref=insts["EURUSD"].spread_ref)
    return InstrumentsConfig(cfg.account_type, cfg.verified, cfg.verified_on, insts)


def run_scan(table, syms, now=OPEN_NOW, cal=None, cfg=None, **kw):
    cfg = cfg or equal_spread_cfg()
    cal = cal if cal is not None else cal_with()
    return scan.scan_symbols(cfg, syms, now=now, cal=cal, tv_fetch=make_fetch(table), **kw)


# ---------- tv.scan_many ----------

def test_scan_many_groups_by_screener_one_request_each():
    cfg, seen = load_config(), []
    insts = [cfg.instruments[s] for s in ("EURUSD", "GBPUSD", "GOLD", "SILVER", "BTCUSD", "US30", "OIL")]
    table = {t: fx() for t in ("FX_IDC:EURUSD", "FX_IDC:GBPUSD", "TVC:GOLD", "TVC:SILVER", "BITSTAMP:BTCUSD",
                               "OANDA:US30USD", "FX:USOIL")}
    out = tv.scan_many(insts, make_fetch(table, seen))
    assert all(isinstance(v, dict) for v in out.values()) and set(out) == {i.symbol for i in insts}
    by = {u.split("/")[3]: t for u, t in seen}
    assert len(seen) == 3 and set(by) == {"forex", "cfd", "crypto"}   # một yêu cầu cho mỗi screener
    assert by["forex"] == ["FX_IDC:EURUSD", "FX_IDC:GBPUSD"] and by["crypto"] == ["BITSTAMP:BTCUSD"]
    assert sorted(by["cfd"]) == ["FX:USOIL", "OANDA:US30USD", "TVC:GOLD", "TVC:SILVER"]


def test_scan_many_missing_ticker_and_group_failure_are_isolated():
    cfg = load_config()
    insts = [cfg.instruments[s] for s in ("EURUSD", "GBPUSD", "GOLD")]
    out = tv.scan_many(insts, make_fetch({"FX_IDC:EURUSD": fx()}))
    assert isinstance(out["EURUSD"], dict)
    assert isinstance(out["GBPUSD"], tv.NoData) and isinstance(out["GOLD"], tv.NoData)

    def f(url, body):
        if "/cfd/" in url:
            raise OSError("down")
        return make_fetch({"FX_IDC:EURUSD": fx()})(url, body)
    out = tv.scan_many(insts, f)
    assert isinstance(out["EURUSD"], dict) and isinstance(out["GOLD"], tv.NoData)


def test_scan_many_matches_rows_by_ticker_not_position():
    cfg = load_config()
    insts = [cfg.instruments[s] for s in ("EURUSD", "GBPUSD")]
    a, b = fx(price=1.1), fx(price=1.3)

    def f(url, body):
        d = [{"s": "FX_IDC:GBPUSD", "d": [b[c] for c in tv.COLUMNS]}, {"s": "FX_IDC:EURUSD", "d": [a[c] for c in tv.COLUMNS]}]
        return json.dumps({"data": d}).encode()
    out = tv.scan_many(insts, f)
    assert out["EURUSD"]["close"] == 1.1 and out["GBPUSD"]["close"] == 1.3


# ---------- scan: lọc ứng viên ----------

def test_candidate_fields_and_known_answer():
    p = run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"])
    assert p["candidates_total"] == 1 and p["excluded"] == []
    c = p["candidates"][0]
    assert (c["symbol"], c["side"], c["conclusion"]) == ("EURUSD", "buy", "TĂNG")
    assert c["entry_mt5"] == "1.10000" and c["sl_mt5"] == "1.09700" and c["tp_mt5"] == "1.10800"
    assert c["rr_display"] == "2,44" and c["rr"] == 2.4482
    assert c["score"] == {"h4": 0.5, "h1": 0.3, "m15": 0.0} and c["atr_h1"] == 0.004
    assert c["spec_verified"] is True and c["lot_note"] is None and c["backtest"] is None
    assert c["edge_status"] == "unproven" and c["news_next_high"] is None and c["reasons"]
    assert all(isinstance(r, str) for r in c["reasons"])
    for k in ("symbol side conclusion score entry_mt5 sl_mt5 tp_mt5 rr_display atr_h1 news_next_high "
              "spec_verified backtest edge_status reasons").split():
        assert k in c
    # đúng quy tắc skill: cùng giá trị với plan.sl_offset và plan.rr_ok
    from app import plan as pm
    assert pm.sl_offset("EURUSD", "buy", "1.099", "0.004")["sl_mt5"] == c["sl_mt5"]


def test_sell_side():
    t = fx(h4=-0.5, h1=-0.3, s1=1.092, r1=1.101)  # kháng cự gần 1.101 (SL), hỗ trợ 1.092 (TP)
    p = run_scan({"FX_IDC:EURUSD": t}, ["EURUSD"])
    c = p["candidates"][0]
    assert c["side"] == "sell" and c["conclusion"] == "GIẢM"
    assert c["sl_mt5"] == "1.10300" and c["tp_mt5"] == "1.09200"


def test_tp_is_nearest_level_with_rr_ok():
    r = fx()
    r["Pivot.M.Classic.R2|15"] = 1.1075   # R:R = (0.0075-0.00019)/0.00319 = 2.29 -> vẫn >= 1,5 nên TP là mức GẦN hơn
    r["Pivot.M.Classic.R1|15"] = 1.104    # R:R = (0.004-0.00019)/0.00319 = 1.19 < 1,5 -> bỏ qua
    p = run_scan({"FX_IDC:EURUSD": r}, ["EURUSD"])
    assert p["candidates"][0]["tp_mt5"] == "1.10750"


def test_excluded_reasons_do_not_break_scan():
    table = {
        "FX_IDC:EURUSD": fx(),
        "FX_IDC:GBPUSD": fx(h4=0.0, h1=0.0),                    # ĐỨNG NGOÀI
        "FX_IDC:AUDUSD": fx(r1=1.103),                          # TP gần: R:R thấp
        "TVC:GOLD": fx(mode="delayed_streaming_600"),           # không realtime
        # USDJPY: không có dòng -> NO_DATA
    }
    p = run_scan(table, ["EURUSD", "GBPUSD", "AUDUSD", "GOLD", "USDJPY"])
    assert [c["symbol"] for c in p["candidates"]] == ["EURUSD"]
    ex = {e["symbol"]: e["reason_code"] for e in p["excluded"]}
    assert ex == {"GBPUSD": "STAND_ASIDE", "AUDUSD": "RR_TOO_LOW", "GOLD": "DATA_DELAYED", "USDJPY": "NO_DATA"}
    assert all(e["reason"] for e in p["excluded"])


def test_no_resistance_or_support_excluded():
    p = run_scan({"FX_IDC:EURUSD": fx(r1=None)}, ["EURUSD"])
    assert p["candidates"] == [] and p["excluded"][0]["reason_code"] == "RR_TOO_LOW"
    assert "TP" in p["excluded"][0]["reason"]
    p = run_scan({"FX_IDC:EURUSD": fx(s1=None)}, ["EURUSD"])
    assert "SL" in p["excluded"][0]["reason"]


def test_market_closed_excluded_but_btc_is_24_7():
    table = {"FX_IDC:EURUSD": fx(), "BITSTAMP:BTCUSD": row(44000.0, 800.0, s1=43500.0, r1=45500.0)}
    p = run_scan(table, ["EURUSD", "BTCUSD"], now=CLOSED_NOW)
    assert [e["symbol"] for e in p["excluded"]] == ["EURUSD"] and p["excluded"][0]["reason_code"] == "MARKET_CLOSED"
    assert [c["symbol"] for c in p["candidates"]] == ["BTCUSD"]
    assert session.market_status("BTCUSD", CLOSED_NOW) == "open" and session.market_status("EURUSD", CLOSED_NOW) == "closed"


def test_all_closed_gives_no_candidates():
    p = run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], now=CLOSED_NOW)
    assert p["candidates"] == [] and p["candidates_total"] == 0


def test_whole_fetch_failure_all_no_data():
    def boom(url, body):
        raise OSError("down")
    p = scan.scan_symbols(equal_spread_cfg(), ["EURUSD", "GOLD"], now=OPEN_NOW, cal=cal_with(), tv_fetch=boom)
    assert p["candidates"] == [] and [e["reason_code"] for e in p["excluded"]] == ["NO_DATA", "NO_DATA"]


def test_garbage_row_excluded_not_crash():
    r = fx()
    r["close"] = "abc"
    p = run_scan({"FX_IDC:EURUSD": r, "FX_IDC:GBPUSD": fx()}, ["EURUSD", "GBPUSD"])
    assert [c["symbol"] for c in p["candidates"]] == ["GBPUSD"]
    assert p["excluded"][0]["symbol"] == "EURUSD" and p["excluded"][0]["reason_code"] == "NO_DATA"


# ---------- tin ----------

def test_news_blackout_excludes_symbol():
    soon = OPEN_NOW + timedelta(minutes=10)
    cal = cal_with(("NFP", "USD", "High", soon))
    p = run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], cal=cal)
    assert p["candidates"] == [] and p["excluded"][0]["reason_code"] == codes.NEWS_BLACKOUT
    assert "NFP" in p["excluded"][0]["reason"]
    # đúng 15 phút vẫn chặn; 16 phút thì không
    cal = cal_with(("NFP", "USD", "High", OPEN_NOW + timedelta(minutes=15)))
    assert run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], cal=cal)["candidates"] == []
    cal = cal_with(("NFP", "USD", "High", OPEN_NOW + timedelta(minutes=16)))
    c = run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], cal=cal)["candidates"][0]
    assert c["news_next_high"]["title"] == "NFP" and c["news_next_high"]["minutes_from_now"] == 16


def test_medium_news_and_other_currency_do_not_block():
    cal = cal_with(("CPI", "USD", "Medium", OPEN_NOW + timedelta(minutes=5)), ("X", "JPY", "High", OPEN_NOW + timedelta(minutes=5)))
    p = run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], cal=cal)
    assert len(p["candidates"]) == 1 and p["candidates"][0]["news_next_high"] is None


def test_calendar_unavailable_is_warning_not_block():
    p = scan.scan_symbols(equal_spread_cfg(), ["EURUSD"], now=OPEN_NOW, cal=None, cal_error=True,
                          tv_fetch=make_fetch({"FX_IDC:EURUSD": fx()}))
    assert p["calendar_ok"] is False and p["candidates"][0]["warnings"] == [codes.NEWS_UNKNOWN]


# ---------- xếp hạng ----------

def test_rank_key1_rr_first():
    table = {"FX_IDC:EURUSD": fx(r1=1.107), "FX_IDC:GBPUSD": fx(r1=1.106), "FX_IDC:AUDUSD": fx(r1=1.1079)}
    p = run_scan(table, ["EURUSD", "GBPUSD", "AUDUSD"])
    assert [c["symbol"] for c in p["candidates"]] == ["AUDUSD", "EURUSD", "GBPUSD"]
    rr = [c["rr"] for c in p["candidates"]]
    assert rr == sorted(rr, reverse=True) and len(set(rr)) == 3


def test_rank_key2_trend_strength_when_rr_equal():
    table = {"FX_IDC:EURUSD": fx(h4=0.3, h1=0.3), "FX_IDC:GBPUSD": fx(h4=0.9, h1=0.5), "FX_IDC:AUDUSD": fx(h4=0.6, h1=0.5)}
    p = run_scan(table, ["EURUSD", "GBPUSD", "AUDUSD"])
    assert len({c["rr_display"] for c in p["candidates"]}) == 1
    assert [c["symbol"] for c in p["candidates"]] == ["GBPUSD", "AUDUSD", "EURUSD"]


def test_rank_key3_no_high_news_in_4h_when_rr_and_strength_equal():
    cal = cal_with(("BoE", "GBP", "High", OPEN_NOW + timedelta(hours=2)))   # chỉ GBPUSD
    table = {s: fx() for s in ("FX_IDC:EURUSD", "FX_IDC:GBPUSD", "FX_IDC:AUDUSD")}
    p = run_scan(table, ["GBPUSD", "AUDUSD", "EURUSD"], cal=cal)
    assert [c["symbol"] for c in p["candidates"]] == ["AUDUSD", "EURUSD", "GBPUSD"]   # GBPUSD có tin <= 4 giờ: xuống cuối
    # tin High ở 5 giờ thì không tính là "trong 4 giờ": hòa hết, xếp theo tên mã
    cal = cal_with(("BoE", "GBP", "High", OPEN_NOW + timedelta(hours=5)))
    p = run_scan(table, ["GBPUSD", "AUDUSD", "EURUSD"], cal=cal)
    assert [c["symbol"] for c in p["candidates"]] == ["AUDUSD", "EURUSD", "GBPUSD"]
    cal = cal_with(("BoE", "EUR", "High", OPEN_NOW + timedelta(hours=1)))
    p = run_scan(table, ["GBPUSD", "AUDUSD", "EURUSD"], cal=cal)
    assert [c["symbol"] for c in p["candidates"]] == ["AUDUSD", "GBPUSD", "EURUSD"]


def test_rank_key_priority_order():
    """R:R thắng sức mạnh xu hướng; sức mạnh thắng tin."""
    cal = cal_with(("BoE", "GBP", "High", OPEN_NOW + timedelta(hours=1)))
    table = {"FX_IDC:EURUSD": fx(h4=0.9, h1=0.9, r1=1.106), "FX_IDC:GBPUSD": fx(h4=0.2, h1=0.2)}
    p = run_scan(table, ["EURUSD", "GBPUSD"], cal=cal)
    assert [c["symbol"] for c in p["candidates"]] == ["GBPUSD", "EURUSD"]


def test_top_limits_output_not_total():
    table = {s: fx() for s in ("FX_IDC:EURUSD", "FX_IDC:GBPUSD", "FX_IDC:AUDUSD")}
    p = run_scan(table, ["EURUSD", "GBPUSD", "AUDUSD"], top=2)
    assert p["candidates_total"] == 3 and len(p["candidates"]) == 2 and p["top"] == 2


# ---------- mã mới: Spec, backtest ----------

def test_new_symbol_candidate_marked_needs_spec_and_cross_not_supported():
    cfg = load_config()
    table = {"FX_IDC:USDCAD": fx(), "FX_IDC:EURJPY": row(170.0, 0.2, s1=169.95, r1=170.39)}
    p = scan.scan_symbols(cfg, ["USDCAD", "EURJPY"], now=OPEN_NOW, cal=cal_with(), tv_fetch=make_fetch(table))
    by = {c["symbol"]: c for c in p["candidates"]}
    assert by["USDCAD"]["spec_verified"] is False and by["USDCAD"]["lot_note"] == "cần Spec để tính lot"
    assert "chéo" in by["EURJPY"]["lot_note"]
    assert "lot" not in by["USDCAD"]            # scan không tính lot


def test_backtest_cache_attached_and_label(tmp_path):
    bt_mod.write_cache("EURUSD", {"mode": "h4h1", "trades": 120, "expectancy_r": 0.21, "period_from": "a", "period_to": "b"},
                       OPEN_NOW, tmp_path)
    p = run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], backtest_dir=tmp_path)
    c = p["candidates"][0]
    assert c["backtest"]["expectancy_r"] == 0.21 and c["backtest"]["trades"] == 120
    assert scan.unproven_label(c) is True                      # edge_status = unproven
    assert scan.unproven_label({**c, "edge_status": "proven_oos"}) is False
    assert scan.unproven_label({**c, "edge_status": "proven_oos", "backtest": {**c["backtest"], "expectancy_r": -0.1}}) is True
    assert scan.unproven_label({**c, "edge_status": "proven_oos", "backtest": {**c["backtest"], "trades": 29}}) is True
    assert scan.unproven_label({**c, "edge_status": "proven_oos", "backtest": None}) is True


def test_backtest_cache_missing_or_corrupt_is_null(tmp_path):
    assert run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], backtest_dir=tmp_path)["candidates"][0]["backtest"] is None
    (tmp_path / "backtest_EURUSD.json").write_text("{not json", encoding="utf-8")
    assert run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], backtest_dir=tmp_path)["candidates"][0]["backtest"] is None
    (tmp_path / "backtest_EURUSD.json").write_text(json.dumps({"generated_utc": "x", "backtest": {"mode": "h4h1", "trades": "9", "expectancy_r": 0}}), encoding="utf-8")
    assert bt_mod.read_cache("EURUSD", tmp_path) is None


def test_only_h4h1_cache_is_read(tmp_path):
    bt_mod.write_cache("EURUSD", {"mode": "full", "trades": 5, "expectancy_r": 1.0}, OPEN_NOW, tmp_path)
    assert bt_mod.read_cache("EURUSD", tmp_path) is None


def test_to_text_has_ranked_lines_and_labels():
    p = run_scan({"FX_IDC:EURUSD": fx(), "FX_IDC:GBPUSD": fx(h4=0, h1=0)}, ["EURUSD", "GBPUSD"])
    t = scan.to_text(p)
    assert "1. EURUSD MUA" in t and "R:R 2,44" in t and "chưa chứng minh có lợi thế" in t and "GBPUSD [STAND_ASIDE]" in t


# ---------- SPEC_UNVERIFIED ----------

NEW_SYMS = ["USDCAD", "USDCHF", "NZDUSD", "SILVER", "OIL", "US30", "GER40", "BTCUSD"]


@pytest.mark.parametrize("sym", NEW_SYMS)
def test_risk_refuses_unverified_spec(sym):
    r = calc_lot(sym, 1000, 1000, 100, 99)
    assert not r.ok and r.reason_code == codes.SPEC_UNVERIFIED and r.lot == 0
    assert "Specification" in r.message and "app XM" in r.message


@pytest.mark.parametrize("sym", ["EURJPY", "GBPJPY", "AUDJPY", "EURGBP"])
def test_cross_still_unsupported(sym):
    assert calc_lot(sym, 1000, 1000, 100, 99).reason_code == codes.UNSUPPORTED_SYMBOL


@pytest.mark.parametrize("sym", ["USDCAD", "SILVER", "BTCUSD"])
def test_plan_refuses_unverified_spec(sym):
    r = plan(sym, "buy", 100, 99, 103, 100, 100, 1000, 1000, now=OPEN_NOW, news_check=False)
    assert not r.ok and r.reason_code == codes.SPEC_UNVERIFIED and r.plan is None


def _cli(args, monkeypatch, now=OPEN_NOW, table=None, fetch=None, cal_fail=True):
    monkeypatch.setattr(tv, "_http_post", fetch or make_fetch(table or {}))
    monkeypatch.setattr(tv, "_now", lambda: now)
    if cal_fail:
        monkeypatch.setattr(ec, "_http_get", lambda url: (_ for _ in ()).throw(OSError("không mạng")))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(args)
    return code, buf.getvalue()


def test_cli_risk_and_plan_spec_unverified_exit_2(monkeypatch):
    code, out = _cli(["risk", "--symbol", "SILVER", "--equity", "1000", "--peak", "1000", "--entry", "46", "--sl", "45",
                      "--json"], monkeypatch)
    assert code == 2 and json.loads(out)["reason_code"] == "SPEC_UNVERIFIED"
    code, out = _cli(["plan", "--symbol", "BTCUSD", "--side", "buy", "--entry", "44000", "--sl", "43000", "--tp", "46000",
                      "--tv-price", "44000", "--xm-price", "44000", "--equity", "1000", "--peak", "1000",
                      "--no-news-check", "--json"], monkeypatch)
    j = json.loads(out)
    assert code == 2 and j["reason_code"] == "SPEC_UNVERIFIED" and j["plan"] is None


# ---------- CLI scan ----------

def test_cli_scan_json_contract(monkeypatch):
    table = {"FX_IDC:EURUSD": fx(), "FX_IDC:GBPUSD": fx(h4=0, h1=0)}
    code, out = _cli(["scan", "--symbols", "eurusd,GBPUSD,eurusd", "--json"], monkeypatch, table=table)
    j = json.loads(out)
    assert code == 0 and j["ok"] and j["schema_version"] == "1" and j["reason_code"] == "OK" and j["disclaimer"]
    s = j["scan"]
    assert s["symbols_scanned"] == 2 and s["candidates_total"] == 1 and s["top"] == 5
    assert s["candidates"][0]["symbol"] == "EURUSD" and s["excluded"][0]["symbol"] == "GBPUSD"
    assert s["calendar_ok"] is False and j["warnings"] == ["NEWS_UNKNOWN"] and len(s["rank_key"]) == 4


def test_cli_scan_text_and_top(monkeypatch):
    table = {s: fx() for s in ("FX_IDC:EURUSD", "FX_IDC:GBPUSD")}
    code, out = _cli(["scan", "--symbols", "EURUSD,GBPUSD", "--top", "1"], monkeypatch, table=table)
    assert code == 0 and "1. " in out and "2. " not in out and "Gợi ý — bạn tự quyết định" in out


def test_cli_scan_no_candidates_is_ok(monkeypatch):
    code, out = _cli(["scan", "--symbols", "EURUSD", "--json"], monkeypatch, table={"FX_IDC:EURUSD": fx(h4=0, h1=0)})
    j = json.loads(out)
    assert code == 0 and j["ok"] and j["scan"]["candidates"] == [] and "Không có ứng viên" in j["message"]


def test_cli_scan_all_no_data_exit_2(monkeypatch):
    def boom(url, body):
        raise OSError("down")
    code, out = _cli(["scan", "--symbols", "EURUSD,GOLD", "--json"], monkeypatch, fetch=boom)
    j = json.loads(out)
    assert code == 2 and not j["ok"] and j["reason_code"] == "NO_DATA"


def test_cli_scan_bad_args(monkeypatch):
    code, out = _cli(["scan", "--symbols", "FOO", "--json"], monkeypatch)
    assert code == 2 and json.loads(out)["reason_code"] == "UNSUPPORTED_SYMBOL"
    code, out = _cli(["scan", "--top", "0", "--json"], monkeypatch)
    assert code == 1 and json.loads(out)["reason_code"] == "BAD_INPUT"
    code, out = _cli(["scan", "--top", "x", "--json"], monkeypatch)
    assert code == 1 and json.loads(out)["reason_code"] == "BAD_INPUT" and "scan" in json.loads(out)


def test_cli_scan_default_scans_all_symbols_in_config(monkeypatch):
    code, out = _cli(["scan", "--json"], monkeypatch, table={"FX_IDC:EURUSD": fx()})
    s = json.loads(out)["scan"]
    assert s["symbols_scanned"] == len(load_config().instruments) and s["candidates_total"] == 1


def test_cli_backtest_writes_cache_for_scan(monkeypatch, tmp_path):
    from app import history
    from tests.test_backtest import series, yahoo_json, QUIET
    monkeypatch.setattr(history, "CACHE_DIR", tmp_path / "h")
    monkeypatch.setattr(bt_mod, "CACHE_DIR", tmp_path / "bt")
    monkeypatch.setattr(history, "_http_get", lambda url: yahoo_json(series([QUIET] * 200)))
    code, _ = _cli(["backtest", "--symbol", "USDCAD", "--mode", "h4h1", "--json"], monkeypatch)
    cached = bt_mod.read_cache("USDCAD", tmp_path / "bt")
    assert code == 0 and cached is not None and cached["trades"] == 0
    code, out = _cli(["backtest", "--symbol", "USDCAD", "--mode", "h4h1", "--days", "30", "--json"], monkeypatch)
    j = json.loads(out)["backtest"]
    assert code == 0 and j["sim_equity_end"] is None and j["sim_breached"] is None   # mã chưa Spec: không mô phỏng tài khoản


def test_skill_has_scan_section():
    from pathlib import Path
    t = (Path(__file__).resolve().parent.parent / ".claude" / "skills" / "xm-analyst" / "SKILL.md").read_text(encoding="utf-8")
    sec = t[t.index("## Khuyến nghị hôm nay"):t.index("## Khuôn trả lời")]
    for n in ("uv run python -m app.cli scan --json", "scan.candidates", "chưa chứng minh có lợi thế", "cần Spec để tính lot",
              "edge_status", "proven_oos", "expectancy_r", "news_next_high", "kế hoạch <MÃ>", "không tự xếp lại"):
        assert n in sec, n
    assert "python -m app.cli" not in sec.replace("uv run python -m app.cli", "")


def test_calendar_failure_text_never_says_no_news():
    p = scan.scan_symbols(equal_spread_cfg(), ["EURUSD"], now=OPEN_NOW, cal=None, cal_error=True,
                          tv_fetch=make_fetch({"FX_IDC:EURUSD": fx()}))
    t = scan.to_text(p)
    assert "Tin sắp ra: không kiểm được lịch tin" in t and "không có tin High" not in t
    ok = scan.to_text(run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"]))
    assert "không có tin High trong 24 giờ tới" in ok


def test_text_shows_estimated_rr_and_backtest_time(tmp_path):
    bt_mod.write_cache("EURUSD", {"mode": "h4h1", "trades": 50, "expectancy_r": 0.1}, OPEN_NOW, tmp_path)
    p = run_scan({"FX_IDC:EURUSD": fx()}, ["EURUSD"], backtest_dir=tmp_path)
    t = scan.to_text(p)
    assert "2026-12-02 10:00 UTC" in t
    p = run_scan({"FX_IDC:GBPUSD": fx()}, ["GBPUSD"])
    assert p["candidates"][0]["rr_estimated"] is True and "R:R 2,44 (ước lượng)" in scan.to_text(p)


def test_ger40_uses_streaming_cfd_not_cash_index():
    i = load_config().instruments["GER40"]
    assert (i.tv_exchange, i.tv_symbol, i.session) == ("OANDA", "DE30EUR", "index_eu")


def test_stale_scanner_bar_is_not_realtime():
    inst = load_config().instruments["EURUSD"]
    old = int((OPEN_NOW - timedelta(days=5)).timestamp())
    r = tv.analyze(inst, now=OPEN_NOW, fetch=make_fetch({"FX_IDC:EURUSD": dict(fx(), time=old)}))
    assert r.ok and r.data["realtime"] is False and codes.DATA_DELAYED in r.warnings
    fresh = int((OPEN_NOW - timedelta(days=3)).timestamp())
    r = tv.analyze(inst, now=OPEN_NOW, fetch=make_fetch({"FX_IDC:EURUSD": dict(fx(), time=fresh)}))
    assert r.data["realtime"] is True


def test_edge_status_from_strategy_only_for_walkforward_symbols():
    import dataclasses as dc
    from app import strategy as sm
    strat = dc.replace(sm.DEFAULT, edge_status="proven_oos")
    table = {"FX_IDC:EURUSD": fx(), "FX_IDC:USDCAD": fx()}
    p = scan.scan_symbols(load_config(), ["EURUSD", "USDCAD"], now=OPEN_NOW, cal=cal_with(), tv_fetch=make_fetch(table), strategy=strat)
    assert {c["symbol"]: c["edge_status"] for c in p["candidates"]} == {"EURUSD": "proven_oos", "USDCAD": "unproven"}
