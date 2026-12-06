"""US-17: gợi ý đóng lệnh. Không mạng: tv và lịch tin đều giả; danh mục nằm trong thư mục tạm."""
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from app import cli, codes, econ_calendar as ec, exits, portfolio as pf, tv as tv_mod

CFG = exits.ExitConfig()  # 30 phút, 0,25 ATR, 1R, 30%
ATR = 4  # ngưỡng gần = 0,25 x 4 = 1,0
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)


def pos(side="buy", entry="100", sl="90", tp="120", hist=None):
    return {"id": 1, "symbol": "GOLD", "side": side, "lot": "0.01", "entry": entry, "sl": sl, "tp": tp,
            "sl_history": hist or [], "closed_utc": None}


def tvd(price, h4="flat", h1="flat", sup=(), res=(), realtime=True):
    return {"price": price, "atr_h1": ATR, "realtime": realtime, "update_mode": "streaming", "market": "open",
            "bias": {"h4": h4, "h1": h1, "m15": "flat"}, "score": {"h4": 0.0, "h1": 0.0, "m15": 0.0},
            "supports": list(sup), "resistances": list(res)}


def codes_of(adv):
    return [a.code for a in adv]


def get(adv, code):
    return next((a for a in adv if a.code == code), None)


def ev(p, t, news=(), buf=None, cfg=CFG):
    return exits.evaluate(p, t, list(news) if news is not None else None, cfg, buf)


# ---------- từng quy tắc, biên đúng ngưỡng ----------

@pytest.mark.parametrize("price,fires", [(91, True), (91.01, False), (90, True), (89, True)])
def test_near_sl_boundary_buy(price, fires):
    a = get(ev(pos(), tvd(price)), codes.NEAR_SL)
    assert (a is not None) == fires
    if a:
        assert a.action == exits.CHECK and "Không khuyên dời SL ra xa" in a.reason
        assert "sl_distance_atr" in a.numbers


@pytest.mark.parametrize("price,fires", [(109, True), (108.99, False), (110, True)])
def test_near_sl_boundary_sell(price, fires):
    p = pos("sell", sl="110", tp="80")
    assert (get(ev(p, tvd(price)), codes.NEAR_SL) is not None) == fires


@pytest.mark.parametrize("price,fires", [(119, True), (118.99, False), (120, True), (121, True)])
def test_near_target_tp_boundary(price, fires):
    a = get(ev(pos(), tvd(price)), codes.NEAR_TARGET)
    assert (a is not None) == fires
    if a:
        assert a.action == exits.PARTIAL and "tp_distance_atr" in a.numbers


def test_near_target_sell_tp():
    p = pos("sell", sl="110", tp="80")
    assert get(ev(p, tvd(81)), codes.NEAR_TARGET) is not None
    assert get(ev(p, tvd(81.01)), codes.NEAR_TARGET) is None


@pytest.mark.parametrize("price,fires", [(104, True), (103.99, False)])
def test_near_target_opposing_level_buy(price, fires):
    a = get(ev(pos(tp=None), tvd(price, res=[105.0])), codes.NEAR_TARGET)
    assert (a is not None) == fires
    if a:
        assert a.numbers["level_distance_atr"] == 0.25


def test_near_target_opposing_level_sell_uses_supports():
    p = pos("sell", sl="110", tp=None)
    assert get(ev(p, tvd(96, sup=[95.0])), codes.NEAR_TARGET) is not None
    assert get(ev(p, tvd(96, res=[95.0])), codes.NEAR_TARGET) is None  # cản cùng phía không tính


def test_near_target_level_ignored_when_losing():
    assert get(ev(pos(tp=None), tvd(99, res=[100.5])), codes.NEAR_TARGET) is None


@pytest.mark.parametrize("price,fires", [(110, True), (109.99, False), (115, True)])
def test_profit_lock_boundary(price, fires):
    a = get(ev(pos(), tvd(price)), codes.PROFIT_LOCK)
    assert (a is not None) == fires
    if a:
        assert a.action == exits.MOVE_BE and a.numbers["breakeven_sl"] == 100.0 and a.numbers["profit_r"] >= 1.0


def test_profit_lock_sell_and_uses_original_r():
    p = pos("sell", sl="110", tp="70")
    assert get(ev(p, tvd(90)), codes.PROFIT_LOCK) is not None
    assert get(ev(p, tvd(90.01)), codes.PROFIT_LOCK) is None
    # SL đã dời vào gần giá vẫn tính R theo SL GỐC (95 -> R = 5 sẽ sai); và đã ở hòa vốn thì không nhắc nữa
    moved = pos(sl="98", hist=[{"utc": "x", "from": "90", "to": "98"}])
    assert get(ev(moved, tvd(109.99)), codes.PROFIT_LOCK) is None  # 0,999 R theo SL gốc 90
    assert get(ev(moved, tvd(110)), codes.PROFIT_LOCK) is not None
    at_be = pos(sl="100", hist=[{"utc": "x", "from": "90", "to": "100"}])
    assert get(ev(at_be, tvd(115)), codes.PROFIT_LOCK) is None
    above_be = pos(sl="103", hist=[{"utc": "x", "from": "90", "to": "103"}])
    assert get(ev(above_be, tvd(115)), codes.PROFIT_LOCK) is None


def test_never_advises_moving_sl_further_away():
    # mọi gợi ý dời SL phải gần giá hơn SL hiện tại
    for p, price in ((pos(), 112), (pos("sell", sl="110", tp="70"), 88)):
        a = get(ev(p, tvd(price)), codes.PROFIT_LOCK)
        be, sl, buy = a.numbers["breakeven_sl"], float(p["sl"]), p["side"] == "buy"
        assert (be > sl) if buy else (be < sl)
    assert not any("ra xa" in a.reason and "khuyên dời" in a.reason and "Không" not in a.reason
                   for a in ev(pos(), tvd(91)))


@pytest.mark.parametrize("h4,h1,fires", [("down", "down", True), ("down", "flat", False), ("flat", "down", False),
                                          ("up", "down", False), ("up", "up", False)])
def test_trend_reversed_buy(h4, h1, fires):
    assert (get(ev(pos(), tvd(105, h4, h1)), codes.TREND_REVERSED) is not None) == fires


def test_trend_reversed_sell():
    p = pos("sell", sl="110", tp="80")
    assert get(ev(p, tvd(95, "up", "up")), codes.TREND_REVERSED).action == exits.CLOSE
    assert get(ev(p, tvd(95, "down", "down")), codes.TREND_REVERSED) is None


def row(minutes, impact="High", secs=None, cur="USD"):
    return {"title": "NFP", "currency": cur, "impact": impact, "minutes_from_now": minutes,
            "_seconds": minutes * 60 if secs is None else secs}


@pytest.mark.parametrize("secs,fires", [(1800, True), (1801, False), (0, True), (-1, False)])
def test_news_soon_boundary(secs, fires):
    a = get(ev(pos(), tvd(105), [row(0, secs=secs)]), codes.NEWS_SOON)
    assert (a is not None) == fires


def test_news_soon_only_high_and_action_depends_on_breakeven():
    assert get(ev(pos(), tvd(105), [row(10, "Medium")]), codes.NEWS_SOON) is None
    lose = get(ev(pos(), tvd(97), [row(10)]), codes.NEWS_SOON)  # đang lỗ: không có hòa vốn để dời
    assert lose.action == exits.CLOSE and "breakeven_sl" not in lose.numbers
    win = get(ev(pos(), tvd(105), [row(10)]), codes.NEWS_SOON)
    assert win.action == exits.CLOSE_OR_BE and win.numbers["breakeven_sl"] == 100.0
    already = get(ev(pos(sl="101"), tvd(105), [row(10)]), codes.NEWS_SOON)  # SL đã ở phía lãi: dời về hòa vốn sẽ là ra xa
    assert already.action == exits.CLOSE and "breakeven_sl" not in already.numbers


@pytest.mark.parametrize("buf,fires", [(D("29.99"), True), (D(30), False), (D(100), False)])
def test_margin_low_boundary(buf, fires):
    a = get(ev(pos(), tvd(105), buf=buf), codes.MARGIN_LOW)
    assert (a is not None and a.action == exits.REDUCE) == fires


def test_margin_skipped_without_equity_says_so():
    a = get(ev(pos(), tvd(105), buf=None), codes.MARGIN_LOW)
    assert a.action == exits.SKIPPED and "--equity" in a.reason


def test_news_skipped_when_calendar_unknown():
    a = get(ev(pos(), tvd(105), None), codes.NEWS_SOON)
    assert a.action == exits.SKIPPED


def test_hold_when_nothing_fires():
    adv = ev(pos(), tvd(105), [], D(80))
    assert codes_of(adv) == [codes.HOLD] and "Không có tín hiệu đóng theo quy tắc" in adv[0].reason


def test_hold_not_hiding_skipped_notes():
    assert codes_of(ev(pos(), tvd(105), [], None)) == [codes.HOLD, codes.MARGIN_LOW]


def test_no_sl_is_flagged_not_invented():
    adv = ev(pos(sl=None), tvd(105), [], D(80))
    assert get(adv, codes.NO_SL).action == exits.CHECK
    assert get(adv, codes.NEAR_SL) is None and get(adv, codes.PROFIT_LOCK) is None


def test_delayed_data_gives_no_advice():
    # mọi điều kiện đều thỏa nhưng dữ liệu trễ -> chỉ DATA_DELAYED
    t = tvd(91, "down", "down", realtime=False)
    adv = ev(pos(), t, [row(5)], D(1))
    assert codes_of(adv) == [codes.DATA_DELAYED] and adv[0].action == exits.NONE


def test_no_data_gives_no_advice():
    adv = ev(pos(), None, [row(5)], D(1))
    assert codes_of(adv) == [codes.NO_DATA] and adv[0].action == exits.NONE
    assert codes_of(ev(pos(), {**tvd(100), "atr_h1": None})) == [codes.NO_DATA]


def test_stable_order_and_edge_status():
    t = tvd(91, "down", "down", res=[91.5])
    adv = ev(pos(tp="92"), t, [row(5)], D(10))
    assert codes_of(adv) == [codes.TREND_REVERSED, codes.NEWS_SOON, codes.NEAR_TARGET, codes.NEAR_SL, codes.MARGIN_LOW]
    assert codes_of(adv) == codes_of(ev(pos(tp="92"), t, [row(5)], D(10)))
    assert all(a.edge_status == "unproven" and a.reason and isinstance(a.numbers, dict) for a in adv)
    cfg = exits.from_dict({"edge_status": {"PROFIT_LOCK": "proven_oos"}})
    assert get(ev(pos(), tvd(112), cfg=cfg), codes.PROFIT_LOCK).edge_status == "proven_oos"


def test_exits_module_has_no_network():
    src = Path(exits.__file__).read_text(encoding="utf-8")
    for w in ("urllib", "http.client", "socket", "requests"):
        assert w not in src


# ---------- cấu hình ----------

def test_default_yaml_loads_and_matches_brief():
    c = exits.load()
    assert (c.news_minutes, c.near_atr, c.profit_lock_r, c.margin_low_pct) == (D(30), D("0.25"), D(1), D(30))
    assert set(c.edge_status) == set(exits.RULES)


@pytest.mark.parametrize("d", [{"near_atr": 0}, {"near_atr": -1}, {"news_minutes": "x"}, {"profit_lock_r": True},
                               {"margin_low_pct": 101}, {"zzz": 1}, {"edge_status": {"NEAR_SL": "maybe"}},
                               {"edge_status": {"FOO": "unproven"}}, {"edge_status": []}, [], None,
                               {"near_atr": float("inf")}])
def test_bad_config_values(d):
    with pytest.raises(exits.ExitConfigError):
        exits.from_dict(d)


def test_bad_yaml_file(tmp_path):
    p = tmp_path / "x.yaml"
    p.write_text("near_atr: [", encoding="utf-8")
    with pytest.raises(exits.ExitConfigError):
        exits.load(p)
    with pytest.raises(exits.ExitConfigError):
        exits.load(tmp_path / "none.yaml")


# ---------- CLI (tv và lịch giả) ----------

@pytest.fixture
def env(tmp_path, monkeypatch):
    f = tmp_path / "pf.json"
    monkeypatch.setenv(pf.ENV_VAR, str(f))
    monkeypatch.setattr(ec, "_now", lambda: NOW)
    return f


def fake_tv(table):
    def analyze(inst, *a, **k):
        v = table.get(inst.symbol)
        if v is None:
            return tv_mod.TvResult(False, codes.NO_DATA, "giả")
        return tv_mod.TvResult(True, codes.OK, "", [] if v["realtime"] else [codes.DATA_DELAYED], v)
    return analyze


def fake_cal(minutes=None):
    evs = []
    if minutes is not None:
        evs.append(ec.Event("NFP", "USD", "High", NOW + timedelta(minutes=minutes), "", ""))
    return lambda *a, **k: ec.Calendar(evs, 0, NOW)


def run(argv, capsys):
    code = cli.main(argv)
    return code, capsys.readouterr().out


def test_cli_advice_json(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640", "2670")
    pf.open_position("EURUSD", "sell", "0.01", "1.1", "1.102")
    t = {**tvd(2660.0, "down", "down"), "atr_h1": 5.0}
    monkeypatch.setattr(tv_mod, "analyze", fake_tv({"GOLD": t}))  # EURUSD: NO_DATA
    monkeypatch.setattr(ec, "load", fake_cal(10))
    code, out = run(["pos-advice", "--json", "--equity", "1000", "--peak", "1000"], capsys)
    j = json.loads(out)
    assert code == 0 and j["ok"] and j["schema_version"] == codes.SCHEMA_VERSION
    items = j["pos_advice"]
    assert [i["id"] for i in items] == [1, 2]
    for i in items:
        assert i["edge_status"] == "unproven" and i["disclaimer"] and i["advice"]
    g = {a["code"]: a for a in items[0]["advice"]}
    assert g["TREND_REVERSED"]["edge_status"] == "unproven" and g["NEWS_SOON"]["action"] == exits.CLOSE_OR_BE
    assert g["PROFIT_LOCK"]["numbers"]["profit_r"] == 1.0
    assert [a["code"] for a in items[1]["advice"]] == [codes.NO_DATA] and codes.NO_DATA in j["warnings"]
    code, out = run(["pos-advice", "--json", "--id", "2"], capsys)
    assert [i["id"] for i in json.loads(out)["pos_advice"]] == [2]


def test_cli_advice_without_equity_skips_margin_and_says_so(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640", "2670")
    monkeypatch.setattr(tv_mod, "analyze", fake_tv({"GOLD": {**tvd(2652.0), "atr_h1": 5.0}}))
    monkeypatch.setattr(ec, "load", fake_cal())
    code, out = run(["pos-advice", "--json"], capsys)
    j = json.loads(out)
    skipped = [a for a in j["pos_advice"][0]["advice"] if a["action"] == exits.SKIPPED]
    assert code == 0 and skipped and skipped[0]["code"] == codes.MARGIN_LOW and "MARGIN_LOW" in j["message"]
    code, out = run(["pos-advice"], capsys)
    assert "[HOLD]" in out and "bỏ qua MARGIN_LOW" in out and out.rstrip().endswith("tự đặt lệnh trên trang thi.")


def test_cli_advice_margin_low_uses_risk_buffer(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640", "2670")
    monkeypatch.setattr(tv_mod, "analyze", fake_tv({"GOLD": {**tvd(2652.0), "atr_h1": 5.0}}))
    monkeypatch.setattr(ec, "load", fake_cal())
    # equity 820 / peak 1000: biên 20 / 200 = 10% < 30%
    code, out = run(["pos-advice", "--json", "--equity", "820", "--peak", "1000"], capsys)
    m = next(a for a in json.loads(out)["pos_advice"][0]["advice"] if a["code"] == codes.MARGIN_LOW)
    assert m["action"] == exits.REDUCE and m["numbers"]["buffer_pct"] == 10.0


def test_cli_advice_delayed_data(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640", "2670")
    monkeypatch.setattr(tv_mod, "analyze", fake_tv({"GOLD": {**tvd(2641.0, "down", "down", realtime=False), "atr_h1": 5.0}}))
    monkeypatch.setattr(ec, "load", fake_cal(5))
    code, out = run(["pos-advice", "--json"], capsys)
    j = json.loads(out)
    assert [a["code"] for a in j["pos_advice"][0]["advice"]] == [codes.DATA_DELAYED] and codes.DATA_DELAYED in j["warnings"]


def test_cli_advice_calendar_down_is_news_unknown(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640", "2670")
    monkeypatch.setattr(tv_mod, "analyze", fake_tv({"GOLD": {**tvd(2652.0), "atr_h1": 5.0}}))

    def boom(*a, **k):
        raise ec.CalendarError("giả")
    monkeypatch.setattr(ec, "load", boom)
    code, out = run(["pos-advice", "--json"], capsys)
    j = json.loads(out)
    assert code == 0 and codes.NEWS_UNKNOWN in j["warnings"]
    assert any(a["code"] == codes.NEWS_SOON and a["action"] == exits.SKIPPED for a in j["pos_advice"][0]["advice"])


def test_cli_advice_errors(env, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(tv_mod, "analyze", fake_tv({}))
    monkeypatch.setattr(ec, "load", fake_cal())
    code, out = run(["pos-advice", "--json"], capsys)
    j = json.loads(out)
    assert code == 0 and j["pos_advice"] == []
    code, out = run(["pos-advice", "--json", "--id", "9"], capsys)
    assert code == 2 and json.loads(out)["reason_code"] == "POSITION_NOT_FOUND"
    code, out = run(["pos-advice", "--json", "--equity", "1000"], capsys)
    assert code == 1 and json.loads(out)["reason_code"] == "BAD_INPUT"
    code, out = run(["pos-advice", "--json", "--equity", "-5", "--peak", "1000"], capsys)
    assert code == 1 and json.loads(out)["reason_code"] == "BAD_INPUT"
    bad = tmp_path / "bad.yaml"
    bad.write_text("near_atr: -1\n", encoding="utf-8")
    monkeypatch.setattr(exits, "CONFIG_PATH", bad)
    code, out = run(["pos-advice", "--json"], capsys)
    j = json.loads(out)
    assert code == 1 and j["reason_code"] == "CONFIG_ERROR" and j["pos_advice"] is None


def test_risk_buffer_stats_matches_calc_lot():
    from app.risk import buffer_stats, calc_lot
    r = calc_lot("GOLD", 900, 1000, 2650, 2640)
    peak, buf, pct = buffer_stats(900, 1000)
    assert (r.peak, r.buffer, r.buffer_pct) == (peak, buf, pct)


def test_profit_lock_skipped_note_when_no_original_sl():
    p = pos(sl="95", hist=[{"utc": "x", "from": None, "to": "95"}])
    a = get(ev(p, tvd(120)), codes.PROFIT_LOCK)
    assert a.action == exits.SKIPPED and "không có SL" in a.reason


def test_cli_advice_symbol_missing_from_config(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640", "2670")
    data = json.loads(env.read_text(encoding="utf-8"))
    data["positions"][0]["symbol"] = "XYZ"
    monkeypatch.setattr(pf, "load", lambda *a, **k: data)
    code, out = run(["pos-advice", "--json"], capsys)
    assert code == 1 and json.loads(out)["reason_code"] == "CONFIG_ERROR"
