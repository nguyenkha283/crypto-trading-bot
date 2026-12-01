"""Giờ thị trường (XẤP XỈ, theo UTC; giờ hè/đông sẽ chỉnh sau bước 3.1)."""
from __future__ import annotations

from datetime import datetime, timezone

OPEN = "open"
CLOSED = "closed"
NOTE = ("Xấp xỉ: forex và GOLD đóng từ thứ Sáu 22:00 UTC đến Chủ nhật 22:00 UTC; "
        "GOLD nghỉ hằng ngày 22:00-23:00 UTC.")


def market_status(symbol: str, now_utc: datetime) -> str:
    """'open' hoặc 'closed'. now_utc không có múi giờ được coi là UTC."""
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    t = now_utc.astimezone(timezone.utc)
    wd, hour = t.weekday(), t.hour  # 0 = thứ Hai ... 4 = thứ Sáu, 5 = thứ Bảy, 6 = Chủ nhật
    if wd == 5 or (wd == 4 and hour >= 22) or (wd == 6 and hour < 22):
        return CLOSED
    if symbol.upper() == "GOLD" and hour == 22:
        return CLOSED
    return OPEN
