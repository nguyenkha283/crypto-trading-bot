import datetime as dt
from decimal import Decimal as D

import pytest

from app import plan as P
from app.fmt import floor_dp, mt5_num, vn, vn_floor
from app.risk import calc_lot

NOW = dt.datetime.fromisoformat("2026-11-28T23:40:00+07:00")


def gold(**kw):
    a = dict(symbol="GOLD", side="buy", entry="3575.3", sl="3565", tp="3597", tv_price="3575.0",
             xm_price="3575.4", equity="1040", peak="1060", now=NOW, news_check=False)  # US-14: không mạng
    a.update(kw)
    return P.plan(**a)


def test_main_example():
    r = gold()
    p = r.plan
    assert r.ok and r.reason_code == "OK" and p["order_type"] == "MARKET"
    assert p["lot_mt5"] == "0.044" and r.risk.loss_at_sl == D("47.74")
    assert p["rr_display"] == "1,94" and p["buffer_after"] == D("144.26")
    assert (p["entry_mt5"], p["sl_mt5"], p["tp_mt5"]) == ("3575.30", "3565.00", "3597.00")
    assert p["expires_vn"] == "03:40 29/11" and p["expires_server"] == "22:40 28/11"
    assert p["shifted"] is False and r.warnings == []


def test_lot_equals_calc_lot():
    r = gold(open_risk=5)
    c = calc_lot("GOLD", "1040", "1060", "3575.3", "3565", open_risk=5)
    assert r.plan["lot"] == c.lot and r.risk.loss_at_sl == c.loss_at_sl


def levels_for(rr_num, rr_den_sl="9.45"):
    # entry 100, sl 90,55 (mẫu số 10,00), tp (2 chữ số) chọn để R:R = rr_num
    entry, sl = D(100), D(100) - D(rr_den_sl)
    den = D(rr_den_sl) + D("0.55")
    return entry, sl, entry + D(rr_num) * den + D("0.55")


@pytest.mark.parametrize("ratio,ok,disp", [("1.499", False, "1,49"), ("1.5", True, "1,50"), ("1.2", False, "1,20")])
def test_rr_boundary(ratio, ok, disp):
    e, s, t = levels_for(ratio)
    r = gold(entry=e, sl=s, tp=t, tv_price=e, xm_price=e, equity="100000", peak="100000")
    assert r.ok is ok
    if not ok:
        assert r.reason_code == "RR_TOO_LOW" and disp in r.message and r.plan is None
    else:
        assert r.plan["rr_display"] == disp


def test_bad_levels():
    assert gold(sl="3580").reason_code == "BAD_LEVELS"
    assert gold(tp="3570").reason_code == "BAD_LEVELS"
    assert gold(side="sell", entry="3575.3", sl="3565", tp="3597").reason_code == "BAD_LEVELS"
    assert gold(side="sell", entry="3575.3", sl="3590", tp="3580").reason_code == "BAD_LEVELS"
    r = gold(side="sell", entry="3575.3", sl="3586", tp="3554")
    assert r.ok and r.plan["side"] == "sell"


def test_unsupported_symbol():
    assert gold(symbol="FOO").reason_code == "UNSUPPORTED_SYMBOL"


def test_shift_two_spreads():
    r = gold(tv_price="3575.0", xm_price="3576.1")  # dev 1.1 = 2 spread
    p = r.plan
    assert r.ok and p["shifted"] is True and "PRICE_DEVIATION" in r.warnings
    assert p["deviation"] == D("1.1") and p["dev_spreads"] == D(2)
    assert (p["entry"], p["sl"], p["tp"]) == (D("3576.4"), D("3566.1"), D("3598.1"))
    assert p["entry_mt5"] == "3576.40" and p["order_type"] == "MARKET"
    # dời âm
    r = gold(tv_price="3576.1", xm_price="3575.0")
    assert r.plan["entry"] == D("3574.2") and r.plan["shifted"]


def test_deviation_edges():
    assert gold(xm_price="3575.55").plan["shifted"] is False  # đúng 1 spread
    assert gold(xm_price="3575.56").plan["shifted"] is True
    assert gold(xm_price="3576.65").ok  # đúng 3 spread
    r = gold(xm_price="3576.7")  # > 3 spread
    assert not r.ok and r.reason_code == "PRICE_DEVIATION" and r.plan is None
    assert gold(xm_price="3573.3").reason_code == "PRICE_DEVIATION"


@pytest.mark.parametrize("side,entry,sl,tp,xm,typ", [
    ("buy", "3574.0", "3563", "3600", "3575.4", "BUY LIMIT"),
    ("buy", "3577.0", "3566", "3600", "3575.4", "BUY STOP"),
    ("sell", "3577.0", "3588", "3550", "3575.4", "SELL LIMIT"),
    ("sell", "3574.0", "3585", "3550", "3575.4", "SELL STOP"),
    ("sell", "3575.4", "3586", "3555", "3575.4", "MARKET"),
])
def test_order_types(side, entry, sl, tp, xm, typ):
    r = gold(side=side, entry=entry, sl=sl, tp=tp, xm_price=xm, tv_price=xm)
    assert r.ok, r.message
    assert r.plan["order_type"] == typ


def test_order_market_refused():
    r = gold(order="market", entry="3574.2", sl="3563", tp="3600", xm_price="3575.4", tv_price="3575.4")  # 2 spread
    assert r.reason_code == "PRICE_DEVIATION" and not r.ok
    assert gold(order="market").plan["order_type"] == "MARKET"


def test_buffer_low():
    kw = dict(equity="850", peak="1000", entry="3575.3", sl="3570", tp="3590")
    r = gold(**kw)
    assert r.reason_code == "BUFFER_LOW" and not r.ok
    r2 = gold(allow_low_buffer=True, **kw)
    assert r2.ok and "BUFFER_LOW" in r2.warnings


def test_risk_refusals_propagate():
    assert gold(equity="800", peak="1000").reason_code == "BREACHED"
    assert gold(open_risk="100").reason_code == "BUDGET_EXHAUSTED"
    assert gold(sl="3000", tp="4500").reason_code == "LOT_BELOW_MIN"


def test_margin_limited_ok():
    r = gold(free_margin="100")
    assert r.ok and r.reason_code == "MARGIN_LIMITED" and "MARGIN_LIMITED" in r.warnings


def test_bad_input():
    for kw in ({"entry": "-1"}, {"valid_hours": 0}, {"side": "x"}, {"order": "y"}, {"xm_price": "nan"}):
        with pytest.raises(ValueError):
            gold(**kw)


def test_expiry_winter_and_summer():
    r = gold(now=dt.datetime.fromisoformat("2026-07-10T10:00:00+07:00"))
    assert r.plan["expires_vn"] == "14:00 10/07" and r.plan["expires_server"] == "10:00 10/07"
    assert r.plan["server_offset_hours"] == 3
    assert gold().plan["server_offset_hours"] == 2
    assert gold(valid_hours=2).plan["expires_vn"] == "01:40 29/11"


def test_dst_boundaries():
    tc = P.load_time_config()
    assert tc["verified"] is True and tc["summer_verified"] is False
    u = lambda s: dt.datetime.fromisoformat(s)
    assert P.server_offset_hours(u("2026-03-07T12:00:00+00:00"), tc) == 2
    assert P.server_offset_hours(u("2026-03-08T12:00:00+00:00"), tc) == 3  # CN thứ 2 tháng 3 2026 = 8/3
    assert P.server_offset_hours(u("2026-10-31T12:00:00+00:00"), tc) == 3
    assert P.server_offset_hours(u("2026-11-01T12:00:00+00:00"), tc) == 2  # CN đầu tháng 11 2026 = 1/11


@pytest.mark.parametrize("sym,side,e,s,t,xm,exp", [
    ("EURUSD", "buy", "1.0974", "1.0950", "1.1030", "1.0974", ("1.09740", "1.09500", "1.10300")),
    ("USDJPY", "buy", "150", "149.5", "151", "150", ("150.000", "149.500", "151.000")),
    ("GOLD", "buy", "3575.3", "3565", "3597", "3575.3", ("3575.30", "3565.00", "3597.00")),
])
def test_formats(sym, side, e, s, t, xm, exp):
    r = gold(symbol=sym, side=side, entry=e, sl=s, tp=t, tv_price=xm, xm_price=xm)
    assert r.ok, r.message
    p = r.plan
    assert (p["entry_mt5"], p["sl_mt5"], p["tp_mt5"]) == exp
    assert "," not in p["entry_mt5"] + p["lot_mt5"] and len(p["lot_mt5"].split(".")[1]) == 3
    text = P.to_text(r)
    assert f"Vào: {exp[0]} · SL: {exp[1]} · TP: {exp[2]}" in text


def test_text_template():
    t = P.to_text(gold())
    for line in ("KẾ HOẠCH LỆNH — GOLD (tên trên XM)", "Loại: MARKET · Hướng: MUA",
                 "Khối lượng: 0.044 lot · Lỗ nếu dính SL: 47,74 USD (24,9% biên) · R:R 1,94",
                 "Biên còn lại sau lệnh: 144,26 USD",
                 "Hiệu lực đến: 03:40 29/11 giờ VN = 22:40 28/11 giờ máy chủ XM — quá giờ thì bỏ",
                 "Trước khi đặt: kiểm tra giá MUA/BÁN trên trang thi; lệch > 1 spread thì hỏi lại."):
        assert line in t


def test_fmt_helpers():
    assert mt5_num("3575.3", 2) == "3575.30" and mt5_num(D("0.04"), 2) == "0.04"
    assert vn(D("43.4")) == "43,40" and vn(D("1234.5")) == "1.234,50"
    assert floor_dp("1.499", 2) == D("1.49") and vn_floor("1.999") == "1,99"


def test_sl_offset():
    o = P.sl_offset("GOLD", "buy", "3565", "6")
    assert o["offset"] == D("3.0") and o["sl"] == D("3562.00")
    o = P.sl_offset("GOLD", "sell", "3590", "0.2")  # spread 0,55 lớn hơn 0,1
    assert o["offset"] == D("0.55") and o["sl"] == D("3590.55")
    o = P.sl_offset("EURUSD", "buy", "1.0950", "0.0005")  # 0,00025 > 0,00019
    assert o["sl"] == D("1.09475") and o["sl_mt5"] == "1.09475"
    with pytest.raises(ValueError):
        P.sl_offset("GOLD", "buy", "3565", "0")


def _recompute_loss(sym, side, r):
    """Tính lại lỗ từ chuỗi *_mt5 như người dùng gõ."""
    from decimal import Decimal as D
    p = r.plan
    e, s = D(p["entry_mt5"]), D(p["sl_mt5"])
    from app.instruments import load_config
    inst = load_config().instruments[sym]
    return D(p["lot_mt5"]) * (abs(e - s) + inst.spread_ref) * inst.contract_size


@pytest.mark.parametrize("sym,side,e,s,t,xm", [
    ("GOLD", "buy", "3575.3", "3563.5501", "3597.0009", "3575.3"),
    ("GOLD", "sell", "3575.3", "3587.0499", "3553.9991", "3575.3"),
    ("EURUSD", "buy", "1.097404", "1.095001", "1.103009", "1.0974"),
    ("EURUSD", "sell", "1.097404", "1.099899", "1.092991", "1.0974"),
])
def test_quantized_levels_match_loss(sym, side, e, s, t, xm):
    r = gold(symbol=sym, side=side, entry=e, sl=s, tp=t, tv_price=xm, xm_price=xm, equity="1000", peak="1000")
    assert r.ok, r.message
    p = r.plan
    from decimal import Decimal as D
    assert D(p["entry_mt5"]) == p["entry"] and D(p["sl_mt5"]) == p["sl"] and D(p["tp_mt5"]) == p["tp"]
    assert _recompute_loss(sym, side, r) == r.risk.loss_at_sl
    assert r.risk.loss_at_sl <= D("0.25") * r.risk.buffer
    # SL ra xa vào, TP về phía vào
    if side == "buy":
        assert p["sl"] <= D(s) and p["tp"] <= D(t)
    else:
        assert p["sl"] >= D(s) and p["tp"] >= D(t)


def test_cross_symbol_refused_first():
    r = gold(symbol="EURGBP", sl="9999")  # mức sai cũng không được làm đổi mã lý do
    assert r.reason_code == "UNSUPPORTED_SYMBOL"


def test_rr_extra_and_dev_mt5():
    e, s, t = levels_for("1.2")
    r = gold(entry=e, sl=s, tp=t, tv_price=e, xm_price=e)
    assert r.reason_code == "RR_TOO_LOW" and r.extra["rr_display"] == "1,20"
    r = gold(symbol="EURUSD", entry="1.0974", sl="1.0950", tp="1.1030", tv_price="1.09740", xm_price="1.09741")
    assert r.plan["dev_mt5"] == "0.00001"


def test_server_time_verified_winter_only():
    # Đối chiếu 05/12/2026: 03:08 VN = 22:08 (04/12) giờ máy chủ -> GMT+2 mùa đông
    tc = P.load_time_config()
    t = dt.datetime.fromisoformat("2026-12-05T03:08:00+07:00").astimezone(dt.timezone.utc)
    assert P.server_offset_hours(t, tc) == 2
    w = gold()
    assert w.plan["server_time_verified"] is True and "chưa xác nhận" not in P.to_text(w)
    s = gold(now=dt.datetime.fromisoformat("2026-07-15T10:00:00+07:00"))
    assert s.plan["server_offset_hours"] == 3 and s.plan["server_time_verified"] is False
    assert "giờ máy chủ XM chưa xác nhận" in P.to_text(s)
