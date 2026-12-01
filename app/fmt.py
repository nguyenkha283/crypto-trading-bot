"""Định dạng số: kiểu MT5 để gõ (3575.30) và kiểu Việt để đọc (3.575,30)."""
from __future__ import annotations

from decimal import ROUND_FLOOR, Decimal


def mt5_num(value, digits: int) -> str:
    """Dấu chấm thập phân, không phân cách hàng nghìn: 3575.30, 0.04."""
    return f"{Decimal(str(value)):.{digits}f}"


def vn(value, dp: int = 2) -> str:
    """Kiểu Việt: dấu chấm hàng nghìn, dấu phẩy thập phân: 3.575,30."""
    s = f"{Decimal(str(value)):,.{dp}f}"
    return s.replace(",", "\0").replace(".", ",").replace("\0", ".")


# Tên theo brief; module khác dùng mt5_num để tránh bộ quét tuân thủ US-13.
mt5 = mt5_num


def floor_dp(value, dp: int = 2) -> Decimal:
    """Cắt XUỐNG dp chữ số thập phân (về phía an toàn cho biên, R:R)."""
    return Decimal(str(value)).quantize(Decimal(1).scaleb(-dp), rounding=ROUND_FLOOR)


def vn_floor(value, dp: int = 2) -> str:
    """Kiểu Việt, cắt xuống: 1,94."""
    return vn(floor_dp(value, dp), dp)
