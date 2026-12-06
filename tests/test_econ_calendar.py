"""Test app/econ_calendar.py, `plan` với lịch tin, `tv` ngày lễ và lệnh `news-calendar` (US-14).

KHÔNG dùng mạng: phản hồi được giả lập; đệm ghi vào thư mục tạm.
"""
import contextlib
import http.client
import io
import json
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from app import cli, codes, econ_calendar as ec, instruments, plan as P, tv
from tests.test_tv import fake as _tv_fake


def tv_fake(**kw):
    # nến ngày của máy quét phải mới (dưới 4 ngày) so với HOLIDAY_DAY, nếu không realtime=false (US-01)
    return _tv_fake(row={"time": 1796688000}, **kw)

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = (ROOT / "tests" / "fixtures" / "ff_calendar_sample.json").read_bytes()
NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)  # thứ Tư
ECB_NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)  # ECB (EUR, High) 08:30-05:00 = 13:30Z


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """Cấm mạng thật, đệm vào thư mục tạm, đồng hồ đệm cố định."""
    def boom(*a, **k):
        raise AssertionError("test gọi mạng thật")
    monkeypatch.setattr("urllib.request.urlopen", boom)
    monkeypatch.setattr(ec, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(ec, "_now", lambda: NOW)


def raw_events(*evs):
    return json.dumps([{"forecast": "", "previous": "", **e} for e in evs]).encode()


def ev(title, cur, impact, when, **kw):
    return {"title": title, "country": cur, "impact": impact, "date": when.astimezone(timezone.utc).isoformat(), **kw}


def get(raw, seen=None):
    def f(url):
        if seen is not None:
            seen.append(url)
        if isinstance(raw, BaseException):
            raise raw
        return raw
    return f


# ---------- phân tích JSON ----------

def test_parse_fixture_ok_and_timezone():
    evs, dropped = ec.parse(FIXTURE)
    assert len(evs) == 20 and dropped == 0
    ecb = next(e for e in evs if e.title.startswith("ECB President"))
    assert ecb.time_utc.isoformat() == "2026-12-07T13:30:00+00:00"  # -05:00 -> UTC


def test_events_filter_currency_impact_and_vn_time():
    cal = ec.Calendar(*ec.parse(FIXTURE), NOW)
    rows = ec.events("EURUSD", ECB_NOW, 24, cal=cal)
    titles = {r["title"] for r in rows}
    assert "ECB President-Designate Hernandez de Cos Speaks" in titles
    assert {r["currency"] for r in rows} <= {"EUR", "USD"}
    assert {r["impact"] for r in rows} <= {"High", "Medium", "Holiday"}  # không có Low
    ecb = next(r for r in rows if r["title"].startswith("ECB"))
    assert ecb["time_utc"] == "2026-12-07T13:30:00+00:00" and ecb["time_vn"] == "20:30 07/12"
    assert ecb["minutes_from_now"] == 90
    assert "Holiday" in {r["impact"] for r in rows}  # Italian Bank Holiday (EUR) 08/12 trong 24 giờ
    gold = ec.events("GOLD", ECB_NOW, 24, cal=cal)
    assert all(r["currency"] == "USD" for r in gold)
    assert [r["time_utc"] for r in rows] == sorted(r["time_utc"] for r in rows)


def test_events_window_back_and_ahead():
    cal = ec.Calendar(*ec.parse(FIXTURE), NOW)
    after = ECB_NOW + timedelta(hours=2)  # 14:00Z, ECB đã qua 30 phút
    assert not any(r["title"].startswith("ECB") for r in ec.events("EURUSD", after, 1, 0, cal=cal))
    back = [r for r in ec.events("EURUSD", after, 1, 1, cal=cal) if r["title"].startswith("ECB")]
    assert back and back[0]["minutes_from_now"] == -30


def test_parse_drops_broken_events_and_counts():
    good = {"title": "CPI", "country": "USD", "impact": "High", "date": "2026-12-10T08:30:00-05:00",
            "forecast": "0.3%", "previous": "0.2%"}
    bad = [{"title": "", "country": "USD", "impact": "High", "date": "2026-12-10T08:30:00-05:00"},
           {"title": "x", "country": "USD", "impact": "Huge", "date": "2026-12-10T08:30:00-05:00"},
           {"title": "x", "country": "usd", "impact": "High", "date": "2026-12-10T08:30:00-05:00"},
           {"title": "x", "country": "USD", "impact": "High", "date": "không phải ngày"},
           {"title": "x", "country": "USD", "impact": "High", "date": "2026-12-10T08:30:00"},  # thiếu múi giờ
           {"title": "x", "country": "USD", "impact": "High", "date": 5},
           {"title": "x", "country": "USD", "impact": "High", "date": "2026-12-10T08:30:00-05:00", "forecast": 3},
           "chuỗi", 7, None, ["a"]]
    evs, dropped = ec.parse(json.dumps([good] + bad))
    assert [e.title for e in evs] == ["CPI"] and dropped == len(bad) and evs[0].forecast == "0.3%"


@pytest.mark.parametrize("raw", [b"[]", b"{}", b'{"a":1}', b"<html>blocked</html>", b"", b"\xff\xfe", b"null",
                                 b'[{"title":"x"}]', b"[1,2]"])
def test_parse_unusable_raises(raw):
    with pytest.raises(ec.CalendarError):
        ec.parse(raw)


@pytest.mark.parametrize("exc", [urllib.error.URLError("down"), TimeoutError(), OSError("reset"),
                                 http.client.IncompleteRead(b""), http.client.BadStatusLine("x"),
                                 http.client.RemoteDisconnected("x"), ValueError("x"),
                                 urllib.error.HTTPError("u", 404, "nf", None, None)])
def test_load_network_errors(exc):
    with pytest.raises(ec.CalendarError):
        ec.load(get(exc))
    assert not (ec.CACHE_DIR / ec.CACHE_FILE).exists()  # lỗi không được đệm


def test_load_html_not_cached():
    with pytest.raises(ec.CalendarError):
        ec.load(get(b"<html>"))
    assert not (ec.CACHE_DIR / ec.CACHE_FILE).exists()


def test_default_fetch_resolved_at_call_time(monkeypatch):
    seen = []
    monkeypatch.setattr(ec, "_http_get", get(FIXTURE, seen))
    assert ec.load().events and seen == [ec.CALENDAR_URL]
    assert ec.CALENDAR_URL == "https://nfs.faireconomy.media/ff_calendar_thisweek.json"


# ---------- đệm TTL ----------

def test_cache_ttl(monkeypatch):
    seen = []
    f = get(FIXTURE, seen)
    c1 = ec.load(f)
    assert not c1.from_cache and len(seen) == 1
    monkeypatch.setattr(ec, "_now", lambda: NOW + timedelta(minutes=59))
    c2 = ec.load(f)
    assert c2.from_cache and len(seen) == 1 and len(c2.events) == len(c1.events)
    assert c2.fetched_utc == NOW  # giờ tải thật, không phải giờ đọc đệm
    monkeypatch.setattr(ec, "_now", lambda: NOW + timedelta(minutes=61))
    assert not ec.load(f).from_cache and len(seen) == 2


def test_cache_corrupt_is_ignored():
    ec.CACHE_DIR.mkdir(parents=True)
    (ec.CACHE_DIR / ec.CACHE_FILE).write_text("{hỏng", encoding="utf-8")
    seen = []
    assert ec.load(get(FIXTURE, seen)).events and len(seen) == 1


def test_cache_future_timestamp_is_ignored():
    ec.CACHE_DIR.mkdir(parents=True)
    (ec.CACHE_DIR / ec.CACHE_FILE).write_text(
        json.dumps({"fetched_utc": (NOW + timedelta(hours=5)).isoformat(), "raw": FIXTURE.decode()}), encoding="utf-8")
    seen = []
    assert not ec.load(get(FIXTURE, seen)).from_cache and len(seen) == 1


# ---------- currencies trong instruments.yaml ----------

def test_currencies_for_each_symbol():
    exp = {"GOLD": ("USD",), "EURUSD": ("EUR", "USD"), "GBPUSD": ("GBP", "USD"), "USDJPY": ("USD", "JPY"),
           "AUDUSD": ("AUD", "USD"), "EURGBP": ("EUR", "GBP")}
    for sym, cur in exp.items():
        assert ec.currencies_for(sym) == cur


@pytest.mark.parametrize("mut", [lambda i: i.pop("currencies"), lambda i: i.update(currencies=[]),
                                 lambda i: i.update(currencies="USD"), lambda i: i.update(currencies=["usd"]),
                                 lambda i: i.update(currencies=["USD", "USD"])])
def test_currencies_config_errors(tmp_path, mut):
    data = yaml.safe_load((ROOT / "config" / "instruments.yaml").read_text(encoding="utf-8"))
    mut(data["symbols"]["GOLD"])
    p = tmp_path / "i.yaml"
    p.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(instruments.InstrumentConfigError, match="GOLD.currencies"):
        instruments.load_config(p)


# ---------- plan ----------

def gold(now=NOW, **kw):
    a = dict(symbol="GOLD", side="buy", entry="3575.3", sl="3565", tp="3597", tv_price="3575.0",
             xm_price="3575.4", equity="1040", peak="1060", now=now)
    a.update(kw)
    (ec.CACHE_DIR / ec.CACHE_FILE).unlink(missing_ok=True)  # mỗi lần gọi một lịch mới, không dính đệm lần trước
    return P.plan(**a)


def usd_high(minutes, title="CPI m/m", cur="USD", impact="High"):
    return raw_events(ev(title, cur, impact, NOW + timedelta(minutes=minutes)))


def other_event():  # tin xa, để lịch không rỗng
    return ev("Far", "JPY", "Low", NOW + timedelta(days=2))


@pytest.mark.parametrize("minutes,blocked", [(15, True), (16, False), (0, True), (-15, True), (-16, False), (1, True)])
def test_blackout_boundary(minutes, blocked):
    r = gold(news_fetch=get(usd_high(minutes)))
    if blocked:
        assert not r.ok and r.reason_code == codes.NEWS_BLACKOUT and r.plan is None
        assert "CPI m/m" in r.message and r.news["blackout"] is True and r.news["checked"] is True
    else:
        assert r.ok and codes.NEWS_BLACKOUT not in r.warnings and r.news["blackout"] is False


def test_blackout_overridden_by_allow_news():
    r = gold(news_fetch=get(usd_high(10)), allow_news=True)
    assert r.ok and r.warnings.count(codes.NEWS_BLACKOUT) == 1 and r.plan["news"]["blackout"] is True
    assert "CPI m/m" in r.message


def test_blackout_only_for_high_and_own_currency():
    assert gold(news_fetch=get(usd_high(5, impact="Medium"))).ok
    assert gold(news_fetch=get(usd_high(5, cur="EUR"))).ok  # GOLD chỉ có USD
    r = gold(news_fetch=get(usd_high(5, cur="EUR")), symbol="EURUSD", tv_price="1.0", xm_price="1.0",
             entry="1.0", sl="0.99", tp="1.02")
    assert not r.ok and r.reason_code == codes.NEWS_BLACKOUT  # EURUSD có EUR


def test_news_soon_within_validity_only():
    r = gold(news_fetch=get(usd_high(120, "FOMC Statement")), valid_hours=4)
    assert r.ok and codes.NEWS_SOON in r.warnings and "FOMC Statement" in r.message
    assert "giờ VN" in r.message and r.plan["news"]["next_high"]["title"] == "FOMC Statement"
    assert r.plan["news"]["next_high"]["time_vn"] == "19:00 02/12"  # 12:00Z + 7
    r2 = gold(news_fetch=get(usd_high(300)), valid_hours=4)  # sau hạn hiệu lực: không cảnh báo
    assert r2.ok and codes.NEWS_SOON not in r2.warnings and r2.plan["news"]["next_high"]["title"] == "CPI m/m"
    r3 = gold(news_fetch=get(usd_high(240)), valid_hours=4)  # đúng hạn: vẫn cảnh báo
    assert codes.NEWS_SOON in r3.warnings


def test_holiday_warning():
    hol = raw_events(ev("Bank Holiday", "USD", "Holiday", NOW + timedelta(hours=9)), other_event())
    r = gold(news_fetch=get(hol))  # 19:00Z cùng ngày (múi giờ nguồn UTC ở đây)
    assert r.ok and codes.HOLIDAY in r.warnings and r.plan["news"]["holiday"] is True
    other_day = raw_events(ev("Bank Holiday", "USD", "Holiday", NOW + timedelta(days=1)))
    r2 = gold(news_fetch=get(other_day))
    assert codes.HOLIDAY not in r2.warnings and r2.plan["news"]["holiday"] is False
    wrong_cur = raw_events(ev("Bank Holiday", "EUR", "Holiday", NOW))
    assert codes.HOLIDAY not in gold(news_fetch=get(wrong_cur)).warnings


def test_news_unknown_does_not_refuse():
    r = gold(news_fetch=get(OSError("down")))
    assert r.ok and codes.NEWS_UNKNOWN in r.warnings and "Không kiểm được lịch tin" in r.message
    assert r.plan["news"] == {"checked": False, "blackout": False, "next_high": None, "holiday": False}
    assert "Không kiểm được lịch tin" in P.to_text(r)
    assert not gold(news_fetch=get(b"<html>")).news["checked"]


def test_no_news_check_never_touches_calendar():
    def boom(url):
        raise AssertionError("không được gọi lịch")
    r = gold(news_check=False, news_fetch=boom)
    assert r.ok and r.news is None and "news" not in r.plan and r.warnings == []
    assert r.message == "Kế hoạch lệnh hợp lệ."


def test_news_check_runs_after_other_rules():
    # luật cũ (BAD_LEVELS) từ chối trước, không gọi lịch
    def boom(url):
        raise AssertionError("không được gọi lịch")
    r = gold(sl="3600", news_fetch=boom)
    assert r.reason_code == codes.BAD_LEVELS


# ---------- CLI ----------

def run_cli(args, monkeypatch, raw=FIXTURE, now=NOW):
    monkeypatch.setattr(ec, "_http_get", get(raw))
    monkeypatch.setattr(ec, "_now", lambda: now)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(args)
    return code, buf.getvalue()


PLAN_ARGS = ["plan", "--symbol", "GOLD", "--side", "buy", "--entry", "3575.3", "--sl", "3565", "--tp", "3597",
             "--tv-price", "3575.0", "--xm-price", "3575.4", "--equity", "1040", "--peak", "1060",
             "--now", NOW.isoformat(), "--json"]


def test_cli_plan_blackout_and_allow(monkeypatch):
    code, out = run_cli(PLAN_ARGS, monkeypatch, usd_high(10))
    j = json.loads(out)
    assert code == 2 and j["reason_code"] == "NEWS_BLACKOUT" and not j["ok"] and j["plan"] is None
    assert j["news"]["blackout"] is True
    code, out = run_cli(PLAN_ARGS + ["--allow-news"], monkeypatch, usd_high(10))
    j = json.loads(out)
    assert code == 0 and j["ok"] and "NEWS_BLACKOUT" in j["warnings"] and j["plan"]["news"]["blackout"] is True


def test_cli_plan_default_checks_calendar_and_flag_skips(monkeypatch):
    code, out = run_cli(PLAN_ARGS, monkeypatch, usd_high(120))
    j = json.loads(out)
    assert code == 0 and "NEWS_SOON" in j["warnings"] and j["plan"]["news"]["checked"] is True
    assert j["plan"]["news"]["next_high"]["title"] == "CPI m/m"
    code, out = run_cli(PLAN_ARGS + ["--no-news-check"], monkeypatch, OSError("không được gọi"))
    j = json.loads(out)
    assert code == 0 and j["warnings"] == ["HISTORY_UNAVAILABLE"] and "news" not in j["plan"]  # US-15: không có đệm nến lịch sử


def test_cli_plan_unknown_calendar(monkeypatch):
    code, out = run_cli(PLAN_ARGS, monkeypatch, OSError("down"))
    j = json.loads(out)
    assert code == 0 and "NEWS_UNKNOWN" in j["warnings"] and j["plan"]["news"]["checked"] is False
    assert "Không kiểm được lịch tin" in j["message"]


def test_cli_news_calendar_json(monkeypatch):
    code, out = run_cli(["news-calendar", "--symbol", "eurusd", "--json"], monkeypatch, now=ECB_NOW)
    j = json.loads(out)
    nc = j["news_calendar"]
    assert code == 0 and j["ok"] and j["schema_version"] == "1" and j["disclaimer"]
    assert nc["symbol"] == "EURUSD" and nc["currencies"] == ["EUR", "USD"] and nc["source"] == ec.SOURCE
    assert nc["fetched_utc"] == ECB_NOW.isoformat()
    e = nc["events"][0]
    assert set(e) == {"title", "currency", "impact", "time_utc", "time_vn", "minutes_from_now", "forecast", "previous"}
    assert nc["next_high"]["title"].startswith("ECB") and nc["next_high"]["time_vn"] == "20:30 07/12"
    assert nc["holiday_today"] is False


def test_cli_news_calendar_holiday_today_and_hours(monkeypatch):
    day = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
    code, out = run_cli(["news-calendar", "--symbol", "EURUSD", "--json"], monkeypatch, now=day)
    j = json.loads(out)
    assert code == 0 and j["news_calendar"]["holiday_today"] is True and "HOLIDAY" in j["warnings"]
    code, out = run_cli(["news-calendar", "--symbol", "GOLD", "--hours", "1", "--json"], monkeypatch, now=ECB_NOW)
    assert code == 0 and json.loads(out)["news_calendar"]["events"] == []
    for bad in ("0", "169", "-1", "abc"):
        code, out = run_cli(["news-calendar", "--symbol", "GOLD", "--hours", bad, "--json"], monkeypatch)
        assert code == 1 and json.loads(out)["reason_code"] == "BAD_INPUT"


@pytest.mark.parametrize("raw", [OSError("down"), b"<html>", b"[]"])
def test_cli_news_calendar_no_data_exit_2(monkeypatch, raw):
    code, out = run_cli(["news-calendar", "--symbol", "EURUSD", "--json"], monkeypatch, raw)
    j = json.loads(out)
    assert code == 2 and not j["ok"] and j["reason_code"] == "NO_DATA" and j["news_calendar"] is None


def test_cli_news_calendar_text_and_unsupported(monkeypatch):
    code, out = run_cli(["news-calendar", "--symbol", "EURUSD"], monkeypatch, now=ECB_NOW)
    assert code == 0 and "20:30 07/12 · High · EUR · ECB President" in out and "90 phút" in out
    code, out = run_cli(["news-calendar", "--symbol", "FOO", "--json"], monkeypatch)
    assert code == 2 and json.loads(out)["reason_code"] == "UNSUPPORTED_SYMBOL"
    code, out = run_cli(["news-calendar", "--json"], monkeypatch)
    j = json.loads(out)
    assert code == 1 and j["reason_code"] == "BAD_INPUT" and "news_calendar" in j


# ---------- tv: HOLIDAY ----------

HOLIDAY_DAY = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)  # thứ Ba, thị trường mở; Italian Bank Holiday (EUR)


def eurusd():
    return instruments.load_config().instruments["EURUSD"]


def test_tv_holiday_warning_only():
    # quyết định 06/12: ngày lễ chỉ cảnh báo thanh khoản, không đổi `realtime`
    r = tv.analyze(eurusd(), now=HOLIDAY_DAY, fetch=tv_fake(ticker="FX_IDC:EURUSD"),
                   holiday_check=True, calendar_fetch=get(FIXTURE))
    assert r.ok and codes.HOLIDAY in r.warnings and r.data["realtime"] is True and r.data["holiday_today"] is True
    assert codes.DATA_DELAYED not in r.warnings and "NGÀY LỄ" in tv.to_text(r) and "real-time" in tv.to_text(r)


def test_holiday_uses_utc_date():
    # Italian Bank Holiday 2026-12-08T02:03-05:00 = 07:03Z ngày 08/12
    assert ec.holiday_today("EURUSD", datetime(2026, 12, 8, 4, 30, tzinfo=timezone.utc), fetch=get(FIXTURE))
    assert not ec.holiday_today("EURUSD", datetime(2026, 12, 9, 4, 30, tzinfo=timezone.utc), fetch=get(FIXTURE))


def test_deeply_nested_json_is_calendar_error():
    with pytest.raises(ec.CalendarError):
        ec.parse(b"[" * 200000 + b"]" * 200000)


def test_tv_no_holiday_for_other_currency_or_day():
    gold_i = instruments.load_config().instruments["GOLD"]  # chỉ USD: lễ EUR không liên quan
    r = tv.analyze(gold_i, now=HOLIDAY_DAY, fetch=tv_fake(), holiday_check=True, calendar_fetch=get(FIXTURE))
    assert codes.HOLIDAY not in r.warnings and r.data["realtime"] is True
    r = tv.analyze(eurusd(), now=HOLIDAY_DAY + timedelta(days=1), fetch=tv_fake(ticker="FX_IDC:EURUSD"),
                   holiday_check=True, calendar_fetch=get(FIXTURE))
    assert codes.HOLIDAY not in r.warnings


def test_tv_calendar_failure_is_silent():
    r = tv.analyze(eurusd(), now=HOLIDAY_DAY, fetch=tv_fake(ticker="FX_IDC:EURUSD"),
                   holiday_check=True, calendar_fetch=get(OSError("down")))
    assert r.ok and r.warnings == [] and r.data["realtime"] is True


def test_tv_default_does_not_check_calendar():
    r = tv.analyze(eurusd(), now=HOLIDAY_DAY, fetch=tv_fake(ticker="FX_IDC:EURUSD"),
                   calendar_fetch=get(AssertionError("không được gọi")))
    assert r.ok and r.warnings == []


# ---------- tuân thủ ----------

def test_module_name_does_not_shadow_stdlib_calendar():
    import calendar
    assert ec.__name__ == "app.econ_calendar" and calendar.__name__ == "calendar"


def test_skill_mentions_news_flow():
    t = (ROOT / ".claude" / "skills" / "xm-analyst" / "SKILL.md").read_text(encoding="utf-8")
    for needle in ("news-calendar", "Tin sắp ra:", "NEWS_BLACKOUT", "NEWS_SOON", "HOLIDAY", "NEWS_UNKNOWN",
                   "không kiểm được lịch tin", "--allow-news"):
        assert needle in t, needle
    assert "python -m app.cli" not in t.replace("uv run python -m app.cli", "")
