from decimal import Decimal as D
from itertools import product

import pytest

from app.analysis import conclude, filter_levels


def test_conclude_all_combos():
    for h4, h1, m15 in product(("up", "down", "flat"), repeat=3):
        if h4 == "up" and h1 == "up" and m15 != "down":
            exp = "TĂNG"
        elif h4 == "down" and h1 == "down" and m15 != "up":
            exp = "GIẢM"
        else:
            exp = "ĐỨNG NGOÀI"
        assert conclude(h4, h1, m15) == exp, (h4, h1, m15)


def test_conclude_named_cases():
    assert conclude("up", "up", "flat") == "TĂNG"
    assert conclude("up", "up", "up") == "TĂNG"
    assert conclude("up", "up", "down") == "ĐỨNG NGOÀI"  # M15 ngược chiều
    assert conclude("down", "down", "up") == "ĐỨNG NGOÀI"
    assert conclude("down", "down", "down") == "GIẢM"
    assert conclude("up", "down", "up") == "ĐỨNG NGOÀI"
    assert conclude("flat", "up", "up") == "ĐỨNG NGOÀI"


def test_conclude_bad_value():
    with pytest.raises(ValueError):
        conclude("up", "sideways", "up")


def test_filter_drops_far_levels_and_orders():
    sup, res = filter_levels(3575, [3560, 3568, 3590, 3600, 3563, 3587], 6)
    # giới hạn 12: 3563 và 3587 đúng biên, giữ; 3560, 3590, 3600 bỏ
    assert sup == [D("3568"), D("3563")]
    assert res == [D("3587")]


def test_filter_max_three_each_side_nearest_first():
    lv = [3570, 3571, 3572, 3573, 3577, 3578, 3579, 3580]
    sup, res = filter_levels(3575, lv, 10)
    assert sup == [D("3573"), D("3572"), D("3571")]
    assert res == [D("3577"), D("3578"), D("3579")]


def test_filter_just_over_limit_dropped_and_level_equal_price_ignored():
    sup, res = filter_levels("3575", ["3562.9", "3575", "3587.1"], "6")
    assert sup == [] and res == []


def test_filter_bad_input():
    for price, atr in ((0, 6), (3575, 0), (3575, -1)):
        with pytest.raises(ValueError):
            filter_levels(price, [1], atr)
