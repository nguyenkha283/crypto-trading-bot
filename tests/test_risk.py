from decimal import Decimal as D

import pytest

from app import codes
from app.fmt import mt5_num, vn
from app.risk import calc_lot


def test_gold_basic():
    r = calc_lot("GOLD", 1000, 1000, "3575", "3570")
    assert r.ok and r.reason_code == "OK"
    assert (r.buffer, r.buffer_pct, r.budget, r.loss_per_lot) == (200, 100, 50, 555)
    assert r.lot == D("0.09") and r.loss_at_sl == D("49.95") and r.margin == D("321.75")
    assert r.warnings == []


def test_eurusd():
    r = calc_lot("EURUSD", 1000, 1000, "1.0974", "1.0954")
    assert r.loss_per_lot == 219 and r.lot == D("0.228")
    assert round(r.margin, 2) == D("250.21")


def test_usdjpy_at_sl_price():
    r = calc_lot("USDJPY", 1000, 1000, "150.00", "149.50", spread=0)
    assert round(r.loss_per_lot, 2) == D("334.45") and r.lot == D("0.149")
    assert round(r.loss_at_sl, 2) == D("49.83") and r.margin == 149


def test_new_peak():
    r = calc_lot("GOLD", 1100, 1000, "3575", "3570")
    assert r.peak == 1100 and r.buffer == 220 and codes.PEAK_RAISED in r.warnings


def test_peak_below_initial():
    r = calc_lot("GOLD", 950, 950, "3575", "3570")
    assert r.peak == 1000 and r.buffer == 150 and codes.PEAK_RAISED in r.warnings


def test_peak_not_raised_no_warning():
    r = calc_lot("GOLD", 1040, 1060, "3575", "3570")
    assert codes.PEAK_RAISED not in r.warnings


def test_breached():
    r = calc_lot("GOLD", 800, 1000, "3575", "3570")
    assert not r.ok and r.reason_code == "BREACHED" and r.lot == 0
    r = calc_lot("GOLD", 700, 1000, "3575", "3570")
    assert r.reason_code == "BREACHED"


def test_open_risk_exhausts_budget():
    r = calc_lot("GOLD", 1000, 1000, "3575", "3570", open_risk=50)
    assert not r.ok and r.reason_code == "BUDGET_EXHAUSTED" and r.budget == 0


def test_lot_below_min():
    r = calc_lot("GOLD", 1000, 1000, "3575", "3075")
    assert not r.ok and r.reason_code == "LOT_BELOW_MIN" and r.message


def test_margin_limited():
    r = calc_lot("GOLD", 1000, 1000, "3575", "3570", free_margin=200)
    assert r.ok and r.reason_code == "MARGIN_LIMITED" and codes.MARGIN_LIMITED in r.warnings
    assert r.lot == D("0.055") and r.margin == D("196.625")


def test_margin_so_small_lot_below_min():
    r = calc_lot("GOLD", 1000, 1000, "3575", "3570", free_margin=20)
    assert not r.ok and r.reason_code == "LOT_BELOW_MIN"


@pytest.mark.parametrize("pct,lot", [(7, "0.07"), (29, "0.29"), (57, "0.57")])
def test_exact_multiple_not_cut(pct, lot):
    r = calc_lot("EURUSD", 1000, 1000, "1.1000", "1.0980", spread=0,
                 risk_pct=D(pct) / 100, max_margin_pct=1, free_margin=100000)
    assert r.loss_per_lot == 200 and r.lot == D(lot)


def test_buffer_low_boundary():
    r30 = calc_lot("GOLD", 860, 1000, "3575", "3570")
    assert r30.buffer == 60 and r30.buffer_pct == 30 and codes.BUFFER_LOW not in r30.warnings
    r25 = calc_lot("GOLD", 850, 1000, "3575", "3570")
    assert r25.buffer_pct == 25 and codes.BUFFER_LOW in r25.warnings


def test_us03_case():
    r = calc_lot("GOLD", 1040, 1060, "3575.3", "3565")
    assert r.buffer == 192 and round(r.buffer_pct, 2) == D("90.57")
    assert r.lot == D("0.044") and r.loss_at_sl == D("47.74")
    assert round(r.loss_pct_of_buffer, 2) == D("24.86")


@pytest.mark.parametrize("sym", ["EURGBP", "FOO"])
def test_unsupported(sym):
    r = calc_lot(sym, 1000, 1000, "1", "0.9")
    assert not r.ok and r.reason_code == "UNSUPPORTED_SYMBOL"


def test_bad_levels():
    assert calc_lot("GOLD", 1000, 1000, "3575", "3575").reason_code == "BAD_LEVELS"


def test_risk_pct_cap_respected():
    r = calc_lot("GOLD", 1000, 1000, "3575", "3570", risk_pct="0.10")
    assert r.loss_at_sl <= D("20") and r.lot == D("0.036")


def test_spread_override_and_default():
    assert calc_lot("GOLD", 1000, 1000, "3575", "3570").spread == D("0.55")
    assert calc_lot("GOLD", 1000, 1000, "3575", "3570", spread=0).loss_per_lot == 500


def test_all_decimal():
    r = calc_lot("GOLD", 1040, 1060, "3575.3", "3565")
    for v in (r.buffer, r.budget, r.loss_per_lot, r.lot, r.loss_at_sl, r.margin):
        assert isinstance(v, D)


def test_fmt():
    assert mt5_num(D("3575.3"), 2) == "3575.30" and mt5_num(D("0.04"), 2) == "0.04"
    assert vn(D("3575.3"), 2) == "3.575,30" and vn(D("1234567.891"), 2) == "1.234.567,89"


@pytest.mark.parametrize("kw", [
    {"open_risk": -100}, {"spread": -4}, {"spread": -5},
    {"risk_pct": 0}, {"risk_pct": -0.1}, {"risk_pct": 25}, {"max_margin_pct": 0},
    {"max_margin_pct": 50}, {"initial": 0}, {"free_margin": -1},
    {"open_risk": "nan"}, {"spread": "inf"},
])
def test_bad_input_refused(kw):
    r = calc_lot("GOLD", 1000, 1000, "3575", "3570", **kw)
    assert not r.ok and r.reason_code == "BAD_INPUT" and r.lot == 0


def test_non_numeric_string_is_bad_input():
    r = calc_lot("GOLD", "abc", 1000, "3575", "3570")
    assert not r.ok and r.reason_code == "BAD_INPUT" and r.lot == 0


def test_huge_value_refused():
    r = calc_lot("GOLD", 1e26, 1000, "3575", "3570")
    assert not r.ok and r.reason_code == "BAD_INPUT" and "quá lớn" in r.message


def test_zero_everything_clean_refusal():
    r = calc_lot("GOLD", 0, 0, "3575", "3570", initial=0)
    assert r.reason_code == "BAD_INPUT"


def test_valid_boundaries_ok():
    assert calc_lot("GOLD", 1000, 1000, "3575", "3570", risk_pct=1, max_margin_pct=1,
                    free_margin=0).reason_code == "LOT_BELOW_MIN"
    assert calc_lot("GOLD", 1000, 1000, "3575", "3570", spread=0, open_risk=0).ok
