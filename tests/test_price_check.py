from decimal import Decimal as D

import pytest

from app.price_check import UnsupportedSymbol, deviation


def test_gold_levels_and_boundaries():
    # spread_ref GOLD = 0.55
    d = deviation("GOLD", "3575", "3575.4")
    assert d.level == "OK" and d.dev == D("0.4")
    assert deviation("GOLD", "3575", "3575.55").level == "OK"       # đúng 1 spread
    assert deviation("GOLD", "3575", "3575.56").level == "WARN"
    assert deviation("GOLD", "3575", "3576.65").level == "WARN"     # đúng 3 spread
    assert deviation("GOLD", "3575", "3576.66").level == "REJECT"
    assert deviation("GOLD", "3575", "3573.35").level == "WARN"     # âm, đúng 3 spread
    assert deviation("GOLD", "3575", "3573.34").level == "REJECT"


def test_dev_sign_and_spreads():
    d = deviation("GOLD", "3575", "3574.45")
    assert d.dev == D("-0.55") and d.dev_spreads == D(1)


def test_eurusd():
    assert deviation("EURUSD", "1.10000", "1.10019").level == "OK"
    assert deviation("EURUSD", "1.10000", "1.10057").level == "WARN"   # đúng 3 x 0.00019
    assert deviation("EURUSD", "1.10000", "1.10058").level == "REJECT"


def test_errors():
    with pytest.raises(UnsupportedSymbol):
        deviation("XYZ", 1, 1)
    with pytest.raises(ValueError):
        deviation("GOLD", 0, 1)
    with pytest.raises(ValueError):
        deviation("GOLD", 1, -1)
