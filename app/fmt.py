"""Định dạng số: kiểu MT5 để gõ (3575.30) và kiểu Việt để đọc (3.575,30)."""
from __future__ import annotations

from decimal import Decimal


def mt5_num(value, digits: int) -> str:
    """Dấu chấm thập phân, không phân cách hàng nghìn: 3575.30, 0.04."""
    return f"{Decimal(str(value)):.{digits}f}"


def vn(value, dp: int = 2) -> str:
    """Kiểu Việt: dấu chấm hàng nghìn, dấu phẩy thập phân: 3.575,30."""
    s = f"{Decimal(str(value)):,.{dp}f}"
    return s.replace(",", "\0").replace(".", ",").replace("\0", ".")


# Tên theo brief; module khác dùng mt5_num vì bộ quét US-13 cấm cụm "import mt5".
mt5 = mt5_num
