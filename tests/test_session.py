from datetime import datetime, timedelta, timezone

from app.session import market_status

UTC = timezone.utc


def t(day, h, m=0):  # 2026-11-30 là thứ Hai
    return datetime(2026, 11, 30, tzinfo=UTC) + timedelta(days=day, hours=h, minutes=m)


def test_midweek_open():
    assert market_status("EURUSD", t(2, 12)) == "open"
    assert market_status("GOLD", t(2, 12)) == "open"


def test_saturday_closed():
    assert market_status("EURUSD", t(5, 12)) == "closed"
    assert market_status("GOLD", t(5, 12)) == "closed"


def test_friday_close_boundary():
    assert market_status("EURUSD", t(4, 21, 59)) == "open"
    assert market_status("EURUSD", t(4, 22)) == "closed"


def test_sunday_reopen_boundary():
    assert market_status("EURUSD", t(6, 21, 59)) == "closed"
    assert market_status("EURUSD", t(6, 22, 1)) == "open"


def test_gold_daily_break():
    assert market_status("GOLD", t(2, 22, 30)) == "closed"
    assert market_status("GOLD", t(2, 21, 59)) == "open"
    assert market_status("GOLD", t(2, 23, 0)) == "open"
    assert market_status("EURUSD", t(2, 22, 30)) == "open"
    assert market_status("GOLD", t(6, 22, 30)) == "closed"  # Chủ nhật nghỉ 22-23h
    assert market_status("GOLD", t(6, 23, 1)) == "open"


def test_naive_is_utc_and_other_tz_converted():
    assert market_status("GOLD", datetime(2026, 12, 2, 22, 30)) == "closed"
    vn = timezone(timedelta(hours=7))
    assert market_status("EURUSD", datetime(2026, 12, 5, 12, tzinfo=vn)) == "closed"  # thứ Bảy
    assert market_status("EURUSD", datetime(2026, 12, 7, 5, 1, tzinfo=vn)) == "open"  # CN 22:01 UTC
