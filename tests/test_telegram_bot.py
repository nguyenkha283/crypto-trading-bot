"""Test app/telegram_bot.py (US-18) — KHÔNG dùng mạng: máy chủ Telegram giả, runner CLI giả hoặc tv/lịch/Yahoo giả."""
import json
import logging
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app import DISCLAIMER, econ_calendar, history, telegram_bot as tb, tv
from tests.test_tv import fake as tv_fake

TOKEN = "123456:ABC-secretTOKENvalue_xyz"
CHAT = "4242"
WED_VN_0730 = datetime(2026, 12, 2, 0, 30, tzinfo=timezone.utc)   # thứ Tư 07:30 giờ VN
SAT_VN_0730 = datetime(2026, 12, 5, 0, 30, tzinfo=timezone.utc)   # thứ Bảy
OPEN_NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)      # thứ Tư, mở
CLOSED_NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)    # thứ Bảy, đóng


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("test gọi mạng thật")
    monkeypatch.setattr("urllib.request.urlopen", boom)
    monkeypatch.setattr(history, "_http_get", boom)


class FakeTelegram:
    """Thay `fetch(url, body, timeout)` của Api: hàng đợi update, ghi lại tin gửi đi."""

    def __init__(self):
        self.updates, self.sent, self.calls, self.fail = [], [], [], []

    def msg(self, uid, text, chat=CHAT):
        self.updates.append({"update_id": uid, "message": {"chat": {"id": int(chat)}, "text": text}})

    def __call__(self, url, body, timeout):
        assert url.startswith("https://api.telegram.org/bot" + TOKEN + "/")
        method, payload = url.rsplit("/", 1)[1], json.loads(body)
        self.calls.append((method, payload, timeout))
        if self.fail:
            exc = self.fail.pop(0)
            if exc is not None:
                raise exc
        if method == "getUpdates":
            res = [u for u in self.updates if u["update_id"] >= payload["offset"]]
            return json.dumps({"ok": True, "result": res}).encode()
        if method == "sendMessage":
            self.sent.append(payload)
            return json.dumps({"ok": True, "result": {}}).encode()
        raise AssertionError(method)


def make(tmp_path, runner=None, **kw):
    ft = FakeTelegram()
    bot = tb.Bot(tb.Api(TOKEN, ft), CHAT, tmp_path / "st.json", runner or (lambda argv: (0, "OK " + " ".join(argv))), **kw)
    return ft, bot


# ---------------------------------------------------------------- lọc chat
def test_chat_filter_ignores_other_chats_and_logs_one_line(tmp_path, caplog):
    ft, bot = make(tmp_path)
    ft.msg(1, "/scan", chat="999")
    ft.msg(2, "/scan")
    with caplog.at_level(logging.WARNING, logger="xmbot.telegram"):
        bot.poll_once()
    assert len(ft.sent) == 1 and ft.sent[0]["chat_id"] == CHAT
    warns = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warns) == 1 and "999" in warns[0].getMessage()


# ---------------------------------------------------------------- phân tích lệnh
@pytest.mark.parametrize("text,argv", [
    ("/scan", [["scan", "--top", "5"]]),
    ("/scan@MyBot", [["scan", "--top", "5"]]),
    ("/phantich gold", [["tv", "--symbol", "GOLD"], ["news-calendar", "--symbol", "GOLD", "--hours", "24"],
                        ["prob", "--symbol", "GOLD"]]),
    ("/kehoach GOLD buy 2650 2640 2670 2650.5 2650.2 5000 5000",
     [["plan", "--symbol", "GOLD", "--side", "buy", "--entry=2650", "--sl=2640", "--tp=2670", "--tv-price=2650.5",
       "--xm-price=2650.2", "--equity=5000", "--peak=5000"]]),
    ("/open eurusd sell 0.1 1.1 1.11 1.09", [["pos-open", "--symbol", "EURUSD", "--side", "sell", "--lot=0.1", "--entry=1.1",
                                              "--sl=1.11", "--tp=1.09"]]),
    ("/open GOLD buy 0.1 2650", [["pos-open", "--symbol", "GOLD", "--side", "buy", "--lot=0.1", "--entry=2650"]]),
    ("/close 3 2655.5", [["pos-close", "--id=3", "--price=2655.5"]]),
    ("/danhmuc", [["pos-list"]]),
    ("/goiy", [["pos-advice"]]),
    ("/goiy 2", [["pos-advice", "--id=2"]]),
])
def test_command_parsing_calls_cli_functions(text, argv):
    calls = []
    out = tb.handle(text, lambda a: (calls.append(a), (0, "x"))[1])
    assert calls == argv and out


@pytest.mark.parametrize("text", [
    "/kehoach", "/kehoach GOLD", "/kehoach GOLD buy 1 2 3", "/kehoach GOLD hold 1 2 3 4 5 6 7",
    "/kehoach GOLD buy 1 2 3 4 5 6 7 --no-news-check", "/phantich", "/phantich A B", "/phantich ;rm",
    "/open GOLD", "/close x 1", "/close 1", "/goiy abc",
])
def test_bad_arguments_reply_syntax_and_run_nothing(text):
    out = tb.handle(text, lambda a: pytest.fail("không được gọi CLI"))
    assert out.startswith("Cú pháp")


def test_kehoach_without_args_shows_syntax_with_example():
    assert "/kehoach MÃ buy|sell" in tb.handle("/kehoach", None)


def test_help_and_unknown_and_plain_text():
    assert "/phantich" in tb.handle("/help", None)
    assert "Lệnh không có" in tb.handle("/xyz", None)
    assert "/help" in tb.handle("chào", None)


def test_cli_refusal_text_is_forwarded_not_invented(tmp_path):
    ft, bot = make(tmp_path, runner=lambda argv: (2, "TỪ CHỐI [SPEC_UNVERIFIED]: mã chưa có Specification thật."))
    ft.msg(1, "/kehoach GOLD buy 1 2 3 4 5 6 7")
    bot.poll_once()
    assert "SPEC_UNVERIFIED" in ft.sent[0]["text"]


def test_handler_crash_gets_generic_reply(tmp_path):
    def boom(argv):
        raise RuntimeError("hỏng")
    ft, bot = make(tmp_path, runner=boom)
    ft.msg(1, "/scan")
    bot.poll_once()
    assert "Lỗi nội bộ" in ft.sent[0]["text"] and DISCLAIMER in ft.sent[0]["text"]


# ---------------------------------------------------------------- cắt tin + miễn trừ
def test_chunking_at_4096_and_every_chunk_has_disclaimer():
    body = "\n".join(f"dòng {i} " + "x" * 80 for i in range(200)) + "\n" + DISCLAIMER
    chunks = tb.chunk_text(body)
    assert len(chunks) > 1
    assert all(len(c) <= 4096 and c.endswith(DISCLAIMER) and c.count(DISCLAIMER) == 1 for c in chunks)
    joined = "".join(c.replace("\n" + DISCLAIMER, "") for c in chunks)
    assert joined.replace("\n", "") == body.replace(DISCLAIMER, "").strip().replace("\n", "")


def test_chunking_without_newlines_and_short_message():
    c = tb.chunk_text("y" * 10000)
    assert all(len(x) <= 4096 for x in c) and sum(x.replace(DISCLAIMER, "").count("y") for x in c) == 10000
    assert tb.chunk_text("ngắn") == ["ngắn\n" + DISCLAIMER]


def test_long_reply_is_sent_in_several_messages(tmp_path):
    ft, bot = make(tmp_path, runner=lambda argv: (0, "a\n" * 5000))
    ft.msg(1, "/scan")
    bot.poll_once()
    assert len(ft.sent) >= 3 and all(len(m["text"]) <= 4096 for m in ft.sent)


# ---------------------------------------------------------------- offset
def test_offset_persisted_and_used_after_restart(tmp_path):
    ft, bot = make(tmp_path)
    ft.msg(10, "/help")
    ft.msg(11, "/help")
    bot.poll_once()
    assert json.loads((tmp_path / "st.json").read_text())["offset"] == 12
    assert bot.api.call("getUpdates", {"offset": 0}) is not None
    bot2 = tb.Bot(tb.Api(TOKEN, ft), CHAT, tmp_path / "st.json", lambda a: (0, "x"))
    n = len(ft.sent)
    bot2.poll_once()
    assert ft.calls[-1][1]["offset"] == 12 and ft.calls[-1][1]["timeout"] == 50 and len(ft.sent) == n  # không xử lý lại


def test_corrupt_state_file_starts_fresh(tmp_path):
    (tmp_path / "st.json").write_text("{hỏng")
    ft, bot = make(tmp_path)
    assert bot.state == {}


# ---------------------------------------------------------------- khử trùng cảnh báo
def advice_json(items):
    return json.dumps({"ok": True, "pos_advice": items})


def item(pid, code, action="CLOSE_CONSIDER", sym="GOLD"):
    return {"id": pid, "symbol": sym, "side": "buy", "advice": [
        {"code": code, "action": action, "reason": "lý do", "numbers": {"n": 1}, "edge_status": "unproven"}]}


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def scheduler(tmp_path, results):
    """results: list JSON trả về lần lượt cho pos-advice."""
    seq = iter(results)

    def runner(argv):
        assert argv == ["pos-advice", "--json"]
        return 0, next(seq)
    clk = Clock(OPEN_NOW)
    ft, bot = make(tmp_path, runner=runner, clock=clk, open_symbols=lambda: ["GOLD"])
    return ft, bot, clk


def test_advice_dedup_by_position_and_code_and_persist(tmp_path):
    a = advice_json([item(1, "TREND_FLIP"), item(2, "HOLD", "HOLD")])
    b = advice_json([item(1, "TREND_FLIP"), item(1, "NEWS_SOON") ])
    ft, bot, clk = scheduler(tmp_path, [a, a, b, a])
    bot.tick()
    assert len(ft.sent) == 1 and "TREND_FLIP" in ft.sent[0]["text"] and "HOLD" not in ft.sent[0]["text"]
    clk.t = OPEN_NOW.replace(minute=5)
    bot.tick()                                     # chưa tới 15 phút: không chạy lại
    assert len(ft.sent) == 1
    clk.t = OPEN_NOW.replace(minute=16)
    bot.tick()                                     # cùng gợi ý: không gửi lại
    assert len(ft.sent) == 1
    assert json.loads((tmp_path / "st.json").read_text())["sent_advice"] == ["1:TREND_FLIP"]
    # khởi động lại: trạng thái bền, vẫn không gửi lại
    seq2 = iter([a])
    bot2 = tb.Bot(tb.Api(TOKEN, ft), CHAT, tmp_path / "st.json", lambda argv: (0, next(seq2)), clock=clk,
                  open_symbols=lambda: ["GOLD"])
    clk.t = OPEN_NOW.replace(minute=40)
    bot2.tick()
    assert len(ft.sent) == 1


def test_advice_new_code_sent_and_condition_cleared_can_realert(tmp_path):
    a = advice_json([item(1, "TREND_FLIP")])
    cleared = advice_json([item(1, "HOLD", "HOLD")])
    ft, bot, clk = scheduler(tmp_path, [a, a.replace("TREND_FLIP", "NEWS_SOON"), cleared, a])
    for m in (0, 16, 32, 48):
        clk.t = OPEN_NOW.replace(minute=m % 60, hour=10 + m // 60)
        bot.tick()
    codes_sent = [m["text"] for m in ft.sent]
    assert len(codes_sent) == 3 and "NEWS_SOON" in codes_sent[1] and "TREND_FLIP" in codes_sent[2]


def test_advice_none_keeps_state_and_failed_send_is_retried(tmp_path):
    a = advice_json([item(1, "TREND_FLIP")])
    nodata = advice_json([item(1, "NO_DATA", "NONE")])
    ft, bot, clk = scheduler(tmp_path, [a, a, nodata, a])
    ft.fail = [RuntimeError("down")]               # sendMessage đầu thất bại
    with pytest.raises(tb.TelegramError):
        bot.tick()
    assert "sent_advice" not in bot.state          # chưa gửi được: chưa đánh dấu
    clk.t = OPEN_NOW.replace(minute=16)
    bot.tick()
    assert len(ft.sent) == 1
    clk.t = OPEN_NOW.replace(minute=32)
    bot.tick()                                     # NONE: giữ trạng thái
    clk.t = OPEN_NOW.replace(minute=48)
    bot.tick()
    assert len(ft.sent) == 1


def test_advice_skipped_when_market_closed_or_no_positions(tmp_path):
    ft, bot, clk = scheduler(tmp_path, [])
    clk.t = CLOSED_NOW
    bot.tick()                                     # runner sẽ StopIteration nếu bị gọi
    bot._open_symbols = lambda: []
    clk.t = OPEN_NOW
    bot.tick()
    assert ft.sent == []


# ---------------------------------------------------------------- bản tin 07:30
class Ev:
    def __init__(self, impact, hour, cur="USD", title="NFP"):
        self.impact, self.currency, self.title = impact, cur, title
        self.time_utc = datetime(2026, 12, 2, hour, 30, tzinfo=timezone.utc)


class Cal:
    events = [Ev("High", 13), Ev("Medium", 14, title="khác"), Ev("High", 2, "EUR", "ngày khác")]


Cal.events[2].time_utc = datetime(2026, 12, 3, 13, 30, tzinfo=timezone.utc)


def test_morning_digest_weekday_once_per_day(tmp_path):
    ft, bot = make(tmp_path, runner=lambda argv: (0, "SCAN " + " ".join(argv)), open_symbols=lambda: [],
                   calendar_loader=lambda: Cal)
    bot.tick(WED_VN_0730 - timedelta_min(1))
    assert ft.sent == []
    bot.tick(WED_VN_0730)
    assert len(ft.sent) == 1
    t = ft.sent[0]["text"]
    assert "SCAN scan --top 5" in t and "20:30 USD NFP" in t and "khác" not in t and "ngày khác" not in t
    bot.tick(WED_VN_0730 + timedelta_min(5))
    assert len(ft.sent) == 1                       # đã gửi hôm nay
    bot2 = tb.Bot(tb.Api(TOKEN, ft), CHAT, tmp_path / "st.json", lambda a: (0, "x"), open_symbols=lambda: [],
                  calendar_loader=lambda: Cal)
    bot2.tick(WED_VN_0730 + timedelta_min(9))
    assert len(ft.sent) == 1                       # bền qua khởi động lại


def timedelta_min(m):
    from datetime import timedelta
    return timedelta(minutes=m)


def test_morning_digest_skipped_on_weekend_and_when_too_late(tmp_path):
    ft, bot = make(tmp_path, open_symbols=lambda: [], calendar_loader=lambda: Cal)
    bot.tick(SAT_VN_0730)
    bot.tick(WED_VN_0730 + timedelta_min(60 * 5))
    assert ft.sent == []


def test_morning_digest_calendar_error_says_no_data(tmp_path):
    def bad():
        raise econ_calendar.CalendarError("down")
    ft, bot = make(tmp_path, open_symbols=lambda: [], calendar_loader=bad)
    bot.tick(WED_VN_0730)
    assert "NO_DATA" in ft.sent[0]["text"]


# ---------------------------------------------------------------- vòng lặp sống sót
def test_loop_survives_network_errors_with_backoff(tmp_path):
    ft, bot = make(tmp_path, open_symbols=lambda: [])
    sleeps = []
    bot.sleep = sleeps.append
    ft.fail = [urllib.error.URLError("down"), TimeoutError(), ConnectionResetError("rst"), None]
    ft.msg(1, "/help")
    n = []
    bot.run(should_stop=lambda: (n.append(1), len(n) > 5)[1])
    assert sleeps[:3] == [2.0, 4.0, 8.0]           # giãn cách tăng dần
    assert len(ft.sent) == 1                       # sau khi mạng về vẫn xử lý lệnh
    assert bot.state["offset"] == 2


def test_backoff_is_capped_and_resets(tmp_path):
    ft, bot = make(tmp_path, open_symbols=lambda: [])
    sleeps = []
    bot.sleep = sleeps.append
    ft.fail = [OSError("x")] * 12
    n = []
    bot.run(should_stop=lambda: (n.append(1), len(n) > 14)[1])
    assert max(sleeps) == tb.BACKOFF_MAX


def test_loop_survives_tick_and_send_errors(tmp_path):
    def boom():
        raise RuntimeError("lịch hỏng")
    ft, bot = make(tmp_path, open_symbols=boom)
    bot.sleep = lambda s: None
    ft.msg(1, "/help")
    ft.fail = [None, OSError("send fail")]         # getUpdates ok, sendMessage lỗi -> vòng vẫn sống
    n = []
    bot.run(should_stop=lambda: (n.append(1), len(n) > 3)[1])
    assert len(n) > 3


# ---------------------------------------------------------------- thiếu token / .env
def test_missing_token_exits_1_with_clear_message(monkeypatch, capsys, tmp_path):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(tb, "ROOT", tmp_path)       # không có .env
    assert tb.main([]) == 1
    err = capsys.readouterr().err
    assert "TELEGRAM_BOT_TOKEN" in err and "TELEGRAM_CHAT_ID" in err and ".env" in err


def test_missing_chat_id_only_exits_1(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(tb, "ROOT", tmp_path)
    assert tb.main([]) == 1
    err = capsys.readouterr().err
    assert "TELEGRAM_CHAT_ID" in err and TOKEN not in err


def test_load_dotenv_does_not_override_env(tmp_path):
    p = tmp_path / ".env"
    p.write_text("# c\nTELEGRAM_BOT_TOKEN=\"abc\"\nTELEGRAM_CHAT_ID=77\nEMPTY=\n")
    env = {"TELEGRAM_CHAT_ID": "keep"}
    tb.load_dotenv(p, env)
    assert env == {"TELEGRAM_BOT_TOKEN": "abc", "TELEGRAM_CHAT_ID": "keep"}
    tb.load_dotenv(tmp_path / "nope", env)


def test_env_example_and_gitignore():
    root = Path(__file__).resolve().parent.parent
    ex = (root / ".env.example").read_text()
    assert "TELEGRAM_BOT_TOKEN=\n" in ex and "TELEGRAM_CHAT_ID=\n" in ex
    assert ".env" in (root / ".gitignore").read_text().splitlines()


# ---------------------------------------------------------------- che token
@pytest.mark.parametrize("exc", [
    urllib.error.URLError(f"lỗi https://api.telegram.org/bot{TOKEN}/getUpdates"),
    OSError(f"cannot reach /bot{TOKEN}/sendMessage"),
    urllib.error.HTTPError(f"https://api.telegram.org/bot{TOKEN}/getUpdates", 502, "bad", None, None),
])
def test_token_never_in_exception_or_log(exc, caplog, tmp_path):
    ft, bot = make(tmp_path, open_symbols=lambda: [])
    ft.fail = [exc]
    bot.sleep = lambda s: None
    with pytest.raises(tb.TelegramError) as ei:
        bot.api.get_updates(0)
    assert TOKEN not in str(ei.value) and "bot123456" not in str(ei.value) and ei.value.__cause__ is None
    ft.fail = [exc]
    n = []
    with caplog.at_level(logging.DEBUG):
        bot.run(should_stop=lambda: (n.append(1), len(n) > 1)[1])
    assert TOKEN not in caplog.text and "ABC-secret" not in caplog.text


def test_telegram_not_ok_response_is_error_without_token():
    api = tb.Api(TOKEN, lambda u, b, t: json.dumps({"ok": False, "description": f"Unauthorized {TOKEN}"}).encode())
    with pytest.raises(tb.TelegramError) as ei:
        api.call("getMe", {})
    assert TOKEN not in str(ei.value)


def test_redact_helpers_and_log_filter():
    assert TOKEN not in tb.redact(f"x https://api.telegram.org/bot{TOKEN}/y", TOKEN)
    assert "bot123456:ABC" not in tb.redact("/bot123456:ABC-secretTOKENvalue_xyz/")
    rec = logging.LogRecord("n", logging.ERROR, "f", 1, "url %s", (f"/bot{TOKEN}/x",), None)
    tb.RedactFilter(TOKEN).filter(rec)
    assert TOKEN not in rec.getMessage()


# ---------------------------------------------------------------- xuyên suốt: /phantich GOLD qua CLI thật, mạng giả
def test_phantich_gold_end_to_end_with_fake_transport(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tv, "_http_post", tv_fake())
    monkeypatch.setattr(tv, "_now", lambda: OPEN_NOW)
    monkeypatch.setattr(econ_calendar, "_http_get", lambda url: (_ for _ in ()).throw(OSError("không mạng")))
    monkeypatch.setattr(econ_calendar, "CACHE_DIR", tmp_path / "no-cache")
    monkeypatch.setattr(history, "_http_get", lambda url: (_ for _ in ()).throw(OSError("không mạng")))
    ft = FakeTelegram()
    bot = tb.Bot(tb.Api(TOKEN, ft), CHAT, tmp_path / "st.json")
    ft.msg(1, "/phantich GOLD")
    bot.poll_once()
    text = "\n".join(m["text"] for m in ft.sent)
    assert "3575.04" in text and "TĂNG" in text and DISCLAIMER in text
    assert all(len(m["text"]) <= 4096 for m in ft.sent)
    with capsys.disabled():
        print("\n----- SAMPLE /phantich GOLD -----\n" + text + "\n----- END -----")


def test_real_cli_runner_returns_refusal_text_for_bad_symbol():
    code, text = tb.run_cli(["tv", "--symbol", "ZZZ"])
    assert code != 0 and "ZZZ" in text or "UNSUPPORTED" in text


def test_bot_module_has_no_shell_or_subprocess():
    src = (Path(tb.__file__)).read_text(encoding="utf-8")
    for w in ("subprocess", "os.system", "shell=True", "http.server", "socketserver", "setWebhook"):
        assert w not in src


# ---------------------------------------------------------------- vòng đánh giá: at-most-once, bản tin sáng, chat_id
def test_command_runs_once_when_send_fails_and_queue_continues(tmp_path):
    runs = []
    ft, bot = make(tmp_path, runner=lambda argv: (runs.append(argv), (0, "ok"))[1])
    ft.updates.append({"update_id": 1, "message": {"chat": {"id": int(CHAT)}, "text": "/open GOLD buy 0.1 2650"}})
    ft.msg(2, "/help")
    ft.fail = [None, OSError("send1"), OSError("send2")]   # getUpdates ok, rồi hai lần gửi lỗi
    for _ in range(3):
        bot.poll_once()
    assert [a[0] for a in runs] == ["pos-open"]             # chạy đúng một lần
    assert bot.state["offset"] == 3 and ft.sent == []
    ft.msg(3, "/help")
    bot.poll_once()
    assert len(ft.sent) == 1 and "Lệnh:" in ft.sent[0]["text"]   # hàng đợi vẫn chạy tiếp


def test_morning_attempt_marker_limits_retries(tmp_path):
    runs = []
    ft, bot = make(tmp_path, runner=lambda argv: (runs.append(argv), (0, "S"))[1], open_symbols=lambda: [],
                   calendar_loader=lambda: Cal)
    ft.fail = [OSError("x")] * 5
    with pytest.raises(tb.TelegramError):
        bot.tick(WED_VN_0730)
    assert len(runs) == 1 and "last_morning" not in bot.state
    bot.tick(WED_VN_0730 + timedelta_min(1))               # chưa đủ 10 phút: không chạy lại scan
    assert len(runs) == 1
    with pytest.raises(tb.TelegramError):
        bot.tick(WED_VN_0730 + timedelta_min(11))          # thử lại lần 2 (gửi vẫn lỗi)
    assert len(runs) == 2
    bot.tick(WED_VN_0730 + timedelta_min(30))              # hết lượt
    assert len(runs) == 2


@pytest.mark.parametrize("bad", ["@mybot", "12ab", "1.5", "abc"])
def test_invalid_chat_id_exits_1(monkeypatch, capsys, tmp_path, bad):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", bad)
    monkeypatch.setattr(tb, "ROOT", tmp_path)
    assert tb.main([]) == 1
    err = capsys.readouterr().err
    assert "TELEGRAM_CHAT_ID" in err and "số nguyên" in err and TOKEN not in err
