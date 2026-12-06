"""Bot Telegram (US-18): long polling `getUpdates`, không webhook, không mở cổng, không LLM.

Mọi số đến từ các hàm CLI có sẵn, gọi trong cùng tiến trình (`app.cli.main`, không shell). Lệnh lỗi
(NO_DATA, SPEC_UNVERIFIED, ...) thì gửi nguyên văn lời từ chối. Chỉ trả lời đúng TELEGRAM_CHAT_ID.
Token không bao giờ vào log/ngoại lệ (xem `redact`). Bot không chạm XM; người dùng tự đặt lệnh.
Chạy: python -m app.telegram_bot
"""
from __future__ import annotations

import contextlib
import io
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from . import DISCLAIMER, session

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "data" / "telegram_state.json"
API_URL = "https://api.telegram.org/bot{token}/{method}"
POLL_TIMEOUT_S = 50
HTTP_MARGIN_S = 15
MAX_LEN = 4096
ADVICE_EVERY = timedelta(minutes=15)
MORNING = (7, 30)
MORNING_WINDOW_H = 4          # quá 4 giờ sau 07:30 thì bỏ bản tin sáng (tránh gửi muộn sau khi tắt máy)
BACKOFF_START, BACKOFF_MAX = 2.0, 300.0
VN = timezone(timedelta(hours=7))
UTC = timezone.utc
NO_ADVICE = ("HOLD", "NONE")
SYMBOL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._]{0,19}$")
TOKEN_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]+")

log = logging.getLogger("xmbot.telegram")

HELP = (
    "Lệnh:\n"
    "/scan - quét top 5 cơ hội\n"
    "/phantich MÃ - tv + tin 24 giờ + thống kê quá khứ\n"
    "/kehoach MÃ buy|sell vào SL TP giáTV giáXM equity đỉnh - kế hoạch lệnh\n"
    "/open MÃ buy|sell lot giáVào [SL] [TP] - ghi lệnh bạn đã tự đặt\n"
    "/close ID giáĐóng - ghi đóng lệnh\n"
    "/danhmuc - danh mục lệnh mở\n"
    "/goiy [ID] - gợi ý quản lý lệnh đang mở\n"
    "/help - trợ giúp"
)
SYNTAX = {
    "phantich": "Cú pháp: /phantich MÃ (vd. /phantich GOLD)",
    "kehoach": "Cú pháp: /kehoach MÃ buy|sell giáVào SL TP giáTV giáXM equity đỉnh\n"
               "vd. /kehoach GOLD buy 2650 2640 2670 2650.5 2650.2 5000 5000\n"
               "Cờ thêm (tùy chọn): --open-risk=N --free-margin=N --valid-hours=N --allow-low-buffer --allow-news",
    "open": "Cú pháp: /open MÃ buy|sell lot giáVào [SL] [TP]",
    "close": "Cú pháp: /close ID giáĐóng",
    "goiy": "Cú pháp: /goiy [ID]",
}
PLAN_FLAGS = {"--open-risk", "--free-margin", "--valid-hours", "--allow-low-buffer", "--allow-news"}


class TelegramError(Exception):
    """Lỗi gọi Bot API; thông điệp đã được che token."""


def redact(text, token: Optional[str] = None) -> str:
    s = str(text)
    if token:
        s = s.replace(token, "<token>")
    return TOKEN_RE.sub("bot<token>", s)


class RedactFilter(logging.Filter):
    def __init__(self, token: Optional[str]):
        super().__init__()
        self.token = token

    def filter(self, record):
        record.msg = redact(record.getMessage(), self.token)
        record.args = ()
        return True


# ---------------------------------------------------------------- cấu hình / .env
def load_dotenv(path: Path, environ=None) -> None:
    """Đọc KEY=VALUE từ .env, không ghi đè biến môi trường đã có."""
    environ = os.environ if environ is None else environ
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for ln in lines:
        ln = ln.strip()
        if not ln or ln.startswith("#") or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and not environ.get(k):
            environ[k] = v


# ---------------------------------------------------------------- Bot API
class Api:
    """Gọi Bot API bằng urllib. `fetch(url, body, timeout) -> bytes` tiêm được để test không mạng."""

    def __init__(self, token: str, fetch: Optional[Callable[[str, bytes, float], bytes]] = None):
        self.token = token
        self._fetch = fetch or self._http

    @staticmethod
    def _http(url: str, body: bytes, timeout: float) -> bytes:
        req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    def call(self, method: str, payload: dict, timeout: float = 20) -> object:
        url = API_URL.format(token=self.token, method=method)
        try:
            raw = self._fetch(url, json.dumps(payload).encode("utf-8"), timeout)
            j = json.loads(raw)
        except urllib.error.HTTPError as e:
            raise TelegramError(f"{method}: HTTP {e.code}") from None
        except Exception as e:  # mạng, timeout, JSON hỏng: không để URL (có token) lọt ra ngoài
            raise TelegramError(f"{method}: {type(e).__name__}: {redact(e, self.token)}") from None
        if not isinstance(j, dict) or not j.get("ok"):
            desc = j.get("description") if isinstance(j, dict) else None
            raise TelegramError(f"{method}: Telegram từ chối: {redact(desc, self.token)}")
        return j.get("result")

    def get_updates(self, offset: int) -> list:
        res = self.call("getUpdates", {"offset": offset, "timeout": POLL_TIMEOUT_S, "allowed_updates": ["message"]},
                        timeout=POLL_TIMEOUT_S + HTTP_MARGIN_S)
        return res if isinstance(res, list) else []

    def send(self, chat_id: str, text: str) -> None:
        for chunk in chunk_text(text):
            self.call("sendMessage", {"chat_id": chat_id, "text": chunk, "disable_web_page_preview": True})


def chunk_text(text: str, limit: int = MAX_LEN) -> List[str]:
    """Bỏ câu miễn trừ cũ, cắt thân tin để MỖI mảnh (đã gắn miễn trừ) ≤ limit ký tự; ưu tiên cắt ở xuống dòng."""
    body = text.replace(DISCLAIMER, "").strip() or "(không có nội dung)"
    tail = "\n" + DISCLAIMER
    room = limit - len(tail)
    out = []
    while len(body) > room:
        cut = body.rfind("\n", 0, room)
        if cut < room // 2:
            cut = room
        out.append(body[:cut].rstrip())
        body = body[cut:].lstrip("\n")
    out.append(body)
    return [c + tail for c in out]


# ---------------------------------------------------------------- chạy hàm CLI trong tiến trình
def run_cli(argv: List[str]) -> Tuple[int, str]:
    """Gọi `app.cli.main(argv)` trong tiến trình (không shell); trả (mã thoát, chữ in ra)."""
    from . import cli
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
    text = out.getvalue().strip() or err.getvalue().strip() or "(không có kết quả)"
    return code, text


Runner = Callable[[List[str]], Tuple[int, str]]


def _sym(tok: str) -> Optional[str]:
    return tok.upper() if SYMBOL_RE.match(tok) else None


def parse_command(text: str) -> Tuple[Optional[str], List[str]]:
    t = (text or "").strip()
    if not t.startswith("/"):
        return None, []
    parts = t.split()
    return parts[0][1:].split("@")[0].lower(), parts[1:]


def handle(text: str, runner: Runner = run_cli) -> str:
    """Biến một tin lệnh thành chữ trả lời. Không bao giờ tự tính số."""
    cmd, args = parse_command(text)
    if cmd is None:
        return "Gõ /help để xem lệnh."
    if cmd in ("help", "start"):
        return HELP
    if cmd == "scan":
        return runner(["scan", "--top", "5"])[1]
    if cmd == "phantich":
        sym = _sym(args[0]) if len(args) == 1 else None
        if not sym:
            return SYNTAX["phantich"]
        parts = []
        for title, argv in (("TradingView", ["tv", "--symbol", sym]),
                            ("Tin 24 giờ", ["news-calendar", "--symbol", sym, "--hours", "24"]),
                            ("Thống kê quá khứ", ["prob", "--symbol", sym])):
            parts.append(f"== {title} ==\n{runner(argv)[1]}")
        return "\n\n".join(parts)
    if cmd == "kehoach":
        flags = [a for a in args if a.startswith("--")]
        pos = [a for a in args if not a.startswith("--")]
        sym = _sym(pos[0]) if pos else None
        if len(pos) != 9 or not sym or pos[1].lower() not in ("buy", "sell") or any(f.split("=")[0] not in PLAN_FLAGS for f in flags):
            return SYNTAX["kehoach"]
        names = ("--entry", "--sl", "--tp", "--tv-price", "--xm-price", "--equity", "--peak")
        argv = ["plan", "--symbol", sym, "--side", pos[1].lower()] + [f"{n}={v}" for n, v in zip(names, pos[2:])]
        return runner(argv + flags)[1]
    if cmd == "open":
        sym = _sym(args[0]) if args else None
        if not (4 <= len(args) <= 6) or not sym or args[1].lower() not in ("buy", "sell"):
            return SYNTAX["open"]
        argv = ["pos-open", "--symbol", sym, "--side", args[1].lower(), f"--lot={args[2]}", f"--entry={args[3]}"]
        if len(args) > 4:
            argv.append(f"--sl={args[4]}")
        if len(args) > 5:
            argv.append(f"--tp={args[5]}")
        return runner(argv)[1]
    if cmd == "close":
        if len(args) != 2 or not args[0].isdigit():
            return SYNTAX["close"]
        return runner(["pos-close", f"--id={args[0]}", f"--price={args[1]}"])[1]
    if cmd == "danhmuc":
        return runner(["pos-list"])[1]
    if cmd == "goiy":
        if len(args) > 1 or (args and not args[0].isdigit()):
            return SYNTAX["goiy"]
        return runner(["pos-advice"] + ([f"--id={args[0]}"] if args else []))[1]
    return "Lệnh không có. " + HELP


# ---------------------------------------------------------------- trạng thái
def load_state(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(state, ensure_ascii=False, indent=1))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# ---------------------------------------------------------------- bot
class Bot:
    def __init__(self, api: Api, chat_id: str, state_path: Path = STATE_PATH, runner: Runner = run_cli,
                 clock: Callable[[], datetime] = lambda: datetime.now(UTC), sleep: Callable[[float], None] = time.sleep,
                 calendar_loader=None, open_symbols: Optional[Callable[[], List[str]]] = None):
        self.api, self.chat_id, self.path = api, str(chat_id), Path(state_path)
        self.runner, self.clock, self.sleep = runner, clock, sleep
        self.calendar_loader, self._open_symbols = calendar_loader, open_symbols
        self.state = load_state(self.path)
        self.next_advice: Optional[datetime] = None

    def _save(self) -> None:
        save_state(self.path, self.state)

    # --- nhận lệnh
    def poll_once(self) -> int:
        updates = self.api.get_updates(int(self.state.get("offset", 0)))
        for u in updates:
            self.state["offset"] = int(u["update_id"]) + 1
            self._save()          # lưu offset TRƯỚC khi chạy lệnh: mỗi lệnh chạy tối đa một lần
            self.process(u)
        return len(updates)

    def process(self, u: dict) -> None:
        msg = u.get("message") if isinstance(u, dict) else None
        if not isinstance(msg, dict):
            return
        cid = str((msg.get("chat") or {}).get("id"))
        if cid != self.chat_id:
            log.warning("Bỏ qua tin từ chat không có trong danh sách cho phép (chat_id=%s)", cid)
            return
        text = msg.get("text")
        if not isinstance(text, str):
            return
        try:
            reply = handle(text, self.runner)
        except Exception as e:  # lỗi trong hàm CLI không được làm chết vòng lặp, cũng không bịa số
            log.error("Lỗi xử lý lệnh: %s", type(e).__name__)
            reply = "Lỗi nội bộ khi xử lý lệnh; không có kết quả. Không đưa số."
        try:
            self.api.send(self.chat_id, reply)
        except Exception as e:  # gửi lỗi: ghi log (đã che token), không chạy lại lệnh
            log.error("Gửi trả lời thất bại (%s): %s", type(e).__name__, redact(e, self.api.token))

    # --- lịch định kỳ
    def _symbols_open(self) -> List[str]:
        if self._open_symbols:
            return self._open_symbols()
        from . import portfolio
        return sorted({q["symbol"] for q in portfolio.list_positions()})

    def tick(self, now: Optional[datetime] = None) -> None:
        now = now or self.clock()
        try:
            self._morning(now)
        finally:
            self._advice(now)

    def _advice(self, now: datetime) -> None:
        if self.next_advice is not None and now < self.next_advice:
            return
        syms = self._symbols_open()
        if not any(session.market_status(s, now) == session.OPEN for s in syms):
            return
        self.next_advice = now + ADVICE_EVERY
        code, text = self.runner(["pos-advice", "--json"])
        try:
            j = json.loads(text)
        except ValueError:
            return
        if not isinstance(j, dict) or not j.get("ok"):
            return
        sent = set(self.state.get("sent_advice", []))
        active, lines = set(), []
        for it in j.get("pos_advice") or []:
            real = [x for x in it["advice"] if x["action"] not in NO_ADVICE]
            if not real and any(x["action"] == "NONE" for x in it["advice"]):
                active |= {k for k in sent if k.split(":")[0] == str(it["id"])}  # không có dữ liệu: giữ trạng thái cũ
                continue
            for x in real:
                k = f"{it['id']}:{x['code']}"
                active.add(k)
                if k not in sent:
                    nums = ", ".join(f"{a}={b}" for a, b in x["numbers"].items())
                    lines.append(f"#{it['id']} {it['symbol']} {it['side']} · [{x['code']}] {x['action']} · {x['reason']}"
                                 + (f" ({nums})" if nums else "") + f" · edge_status {x['edge_status']}")
        if lines:
            self.api.send(self.chat_id, "Gợi ý MỚI cho lệnh đang mở:\n" + "\n".join(lines))
        # chỉ ghi trạng thái sau khi gửi thành công (send lỗi thì ném, lần sau gửi lại)
        self.state["sent_advice"] = sorted(active)
        self._save()

    def _morning(self, now: datetime) -> None:
        vn = now.astimezone(VN)
        day = vn.date().isoformat()
        start = vn.replace(hour=MORNING[0], minute=MORNING[1], second=0, microsecond=0)
        if vn.weekday() > 4 or self.state.get("last_morning") == day or not (start <= vn < start + timedelta(hours=MORNING_WINDOW_H)):
            return
        att = self.state.get("morning_attempt") or {}
        if att.get("day") == day:
            if att.get("n", 0) >= 2 or now < datetime.fromisoformat(att["at"]) + timedelta(minutes=10):
                return        # đã thử; chỉ thử lại tối đa 1 lần sau 10 phút
            n = att["n"] + 1
        else:
            n = 1
        self.state["morning_attempt"] = {"day": day, "n": n, "at": now.isoformat()}
        self._save()          # đánh dấu đã thử TRƯỚC khi chạy scan/gửi
        parts = ["Bản tin sáng\n== Quét top 5 ==\n" + self.runner(["scan", "--top", "5"])[1], self._high_news(now)]
        self.api.send(self.chat_id, "\n\n".join(parts))
        self.state["last_morning"] = day
        self._save()

    def _high_news(self, now: datetime) -> str:
        from . import econ_calendar
        try:
            cal = (self.calendar_loader or econ_calendar.load)()
        except econ_calendar.CalendarError:
            return "== Tin High hôm nay ==\nKhông có dữ liệu lịch tin (NO_DATA)."
        day = now.astimezone(VN).date()
        rows = sorted((e for e in cal.events if e.impact == "High" and e.time_utc.astimezone(VN).date() == day),
                      key=lambda e: e.time_utc)
        if not rows:
            return "== Tin High hôm nay ==\nKhông có tin High nào hôm nay theo lịch ForexFactory."
        return "== Tin High hôm nay (giờ VN) ==\n" + "\n".join(
            f"{e.time_utc.astimezone(VN).strftime('%H:%M')} {e.currency} {e.title}" for e in rows)

    # --- vòng lặp
    def run(self, should_stop: Callable[[], bool] = lambda: False) -> None:
        backoff = BACKOFF_START
        while not should_stop():
            try:
                self.poll_once()
                backoff = BACKOFF_START
            except Exception as e:  # mạng/Telegram/bất kỳ: giãn cách rồi thử lại, không chết
                log.error("Lỗi vòng nhận lệnh (%s): %s; thử lại sau %.0f giây", type(e).__name__, redact(e, self.api.token), backoff)
                self.sleep(backoff)
                backoff = min(backoff * 2, BACKOFF_MAX)
            try:
                self.tick()
            except Exception as e:
                log.error("Lỗi lịch định kỳ (%s): %s", type(e).__name__, redact(e, self.api.token))


def main(argv=None) -> int:
    load_dotenv(ROOT / ".env")
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if chat and not re.fullmatch(r"-?\d+", chat):
        print("Lỗi: TELEGRAM_CHAT_ID phải là số nguyên (vd. 123456789 hoặc -100123456789), không phải tên/@username. Bot không chạy.", file=sys.stderr)
        return 1
    if not token or not chat:
        miss = [n for n, v in (("TELEGRAM_BOT_TOKEN", token), ("TELEGRAM_CHAT_ID", chat)) if not v]
        print(f"Lỗi: thiếu {', '.join(miss)} trong môi trường hoặc tệp .env (xem .env.example). Bot không chạy.", file=sys.stderr)
        return 1
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for h in logging.getLogger().handlers:
        h.addFilter(RedactFilter(token))
    state = Path(os.environ.get("XMBOT_TELEGRAM_STATE") or STATE_PATH)
    log.info("Bot khởi động (long polling, chỉ trả lời một chat_id).")
    try:
        Bot(Api(token), chat, state).run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
