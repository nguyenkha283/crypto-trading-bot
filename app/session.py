"""Giờ thị trường theo lớp tài sản (XẤP XỈ, UTC, giờ mùa đông; giờ hè XM/CFD dịch ~1 giờ và CHƯA xử lý).

Lớp (`session` trong config/instruments.yaml):
- fx: đóng thứ Sáu 22:00 UTC đến Chủ nhật 22:00 UTC.
- metal (GOLD, SILVER): như fx, thêm nghỉ hằng ngày 22:00-23:00 UTC.
- energy (OIL), index_us (US30): nghỉ hằng ngày 21:00-22:00 UTC; đóng từ thứ Sáu 21:00 đến Chủ nhật 23:00 UTC.
- index_eu (GER40, CFD): bảo thủ, chỉ mở thứ Hai-thứ Sáu 07:00-21:00 UTC (không xác minh được giờ CFD chính xác).
- crypto (BTCUSD): luôn mở.
Không chắc thì chọn ĐÓNG: đánh dấu nhầm là thời gian thực mới là hướng nguy hiểm.
"""
from __future__ import annotations

from datetime import datetime, timezone

OPEN = "open"
CLOSED = "closed"
NOTE = ("Xấp xỉ theo giờ mùa đông (UTC): forex đóng từ thứ Sáu 22:00 đến Chủ nhật 22:00; GOLD/SILVER nghỉ hằng ngày 22:00-23:00; "
        "OIL/US30 nghỉ hằng ngày 21:00-22:00, đóng từ thứ Sáu 21:00 đến Chủ nhật 23:00; GER40 chỉ tính mở thứ Hai-thứ Sáu 07:00-21:00 "
        "(bảo thủ); BTCUSD mở 24/7. Giờ hè chưa xử lý.")


def _kind(symbol: str, kind):
    if kind is not None:
        return kind
    from .instruments import load_config  # gọi theo tên mã: tra lớp trong config (mã lạ -> fx)
    inst = load_config().instruments.get(symbol.upper())
    return inst.session if inst else "fx"


def market_status(symbol: str, now_utc: datetime, kind: str = None) -> str:
    """'open' hoặc 'closed'. now_utc không có múi giờ được coi là UTC. `kind` = lớp session (mặc định tra theo mã)."""
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    kind = _kind(symbol, kind)
    t = now_utc.astimezone(timezone.utc)
    wd, hour = t.weekday(), t.hour  # 0 = thứ Hai ... 4 = thứ Sáu, 5 = thứ Bảy, 6 = Chủ nhật
    if kind == "crypto":
        return OPEN
    if kind == "index_eu":
        return OPEN if wd <= 4 and 7 <= hour < 21 else CLOSED
    if kind in ("energy", "index_us"):
        if wd == 5 or (wd == 4 and hour >= 21) or (wd == 6 and hour < 23) or hour == 21:
            return CLOSED
        return OPEN
    if wd == 5 or (wd == 4 and hour >= 22) or (wd == 6 and hour < 22):
        return CLOSED
    if kind == "metal" and hour == 22:
        return CLOSED
    return OPEN
