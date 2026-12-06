"""Quy tắc phân tích viết sẵn (Python thuần, không mạng): kết luận đa khung và lọc mức giá."""
from __future__ import annotations

from decimal import Decimal
from typing import Iterable, List, Tuple

TRENDS = ("up", "down", "flat")
UP_CONCLUSION = "TĂNG"
DOWN_CONCLUSION = "GIẢM"
STAND_ASIDE = "ĐỨNG NGOÀI"
MAX_PER_SIDE = 3
ATR_MULT = Decimal(2)


def conclude(h4: str, h1: str, m15: str, require_m15: bool = True) -> str:
    """TĂNG: H4 và H1 cùng up, M15 khác down. GIẢM: H4 và H1 cùng down, M15 khác up. Còn lại ĐỨNG NGOÀI.
    require_m15=False (strategy.yaml): bỏ qua M15 (coi như flat)."""
    for name, v in (("h4", h4), ("h1", h1), ("m15", m15)):
        if v not in TRENDS:
            raise ValueError(f"{name}: phải là một trong {TRENDS}, nhận {v!r}")
    if not require_m15:
        m15 = "flat"
    if h4 == "up" and h1 == "up" and m15 != "down":
        return UP_CONCLUSION
    if h4 == "down" and h1 == "down" and m15 != "up":
        return DOWN_CONCLUSION
    return STAND_ASIDE


def filter_levels(price, levels: Iterable, atr_h1) -> Tuple[List[Decimal], List[Decimal]]:
    """Bỏ mức cách giá > 2 x ATR H1. Trả (hỗ trợ, kháng cự): tối đa 3 mỗi phía, gần giá nhất trước.
    Mức đúng bằng giá không thuộc phía nào."""
    price, atr = Decimal(str(price)), Decimal(str(atr_h1))
    if not price.is_finite() or price <= 0:
        raise ValueError("price phải > 0")
    if not atr.is_finite() or atr <= 0:
        raise ValueError("atr_h1 phải > 0")
    limit = ATR_MULT * atr
    near = set()
    for lv in levels:
        d = Decimal(str(lv))
        if not d.is_finite():
            raise ValueError(f"mức giá không hợp lệ: {lv!r}")
        if abs(d - price) <= limit:
            near.add(d)
    sup = sorted((d for d in near if d < price), reverse=True)[:MAX_PER_SIDE]
    res = sorted(d for d in near if d > price)[:MAX_PER_SIDE]
    return sup, res
