"""CLI: python -m app.cli risk ... (mã thoát 0 = ok, 1 = lỗi đầu vào/cấu hình, 2 = bị từ chối)."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

from . import DISCLAIMER, codes
from . import analysis, backtest as bt_mod, econ_calendar, exits as exits_mod, history as hist_mod, plan as plan_mod, portfolio as pf_mod, price_check, probability as prob_mod, scan as scan_mod, session, tv as tv_mod
from . import strategy as strategy_mod, ta as ta_mod, walkforward as wf_mod
from .fmt import mt5_num, vn
from .instruments import InstrumentConfigError, load_config
from .risk import RiskResult, buffer_stats, calc_lot

RISK_HELP = """\
Quy ước giá: entry, sl và giá hiện tại đều là giá BÁN (bid) trên XM.
--spread (đơn vị giá, không phải pip; mặc định = spread_ref của mã) được cộng vào
lỗ/lot như một đệm bảo thủ (đúng cho lệnh mua, dư an toàn cho lệnh bán), không bỏ.
--open-risk là tổng mức equity sẽ giảm TÍNH TỪ GIÁ HIỆN TẠI (không phải từ giá vào)
nếu mọi lệnh đang mở chạm SL; lệnh đang lãi mà SL chưa dời thì mất cả phần lãi thả nổi.
peak = max(peak, equity, initial). % biên = biên / (0,2 x peak).
"""


class ArgError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # không in usage/thoát 2: để main trả BAD_INPUT, mã thoát 1
        raise ArgError(message)


def _dec(s: str) -> Decimal:
    try:
        d = Decimal(s)
    except (InvalidOperation, ValueError):
        raise argparse.ArgumentTypeError(f"không phải số: {s!r}")
    if not d.is_finite():
        raise argparse.ArgumentTypeError(f"không phải số hữu hạn: {s!r}")
    return d


def _levels(s: str):
    parts = [x.strip() for x in s.split(",") if x.strip()]
    if not parts:
        raise argparse.ArgumentTypeError("danh sách mức giá rỗng")
    return [_dec(x) for x in parts]


def _iso(s: str) -> datetime:
    try:
        t = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"không phải thời gian ISO 8601: {s!r}")
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(prog="python -m app.cli", description="Công cụ tính toán của bot (chỉ gợi ý).")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("risk", help="Tính lot an toàn theo luật -20%%",
                       description=RISK_HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    r.add_argument("--symbol", required=True)
    r.add_argument("--equity", type=_dec, required=True)
    r.add_argument("--peak", type=_dec, required=True)
    r.add_argument("--entry", type=_dec, required=True, help="giá bán (bid)")
    r.add_argument("--sl", type=_dec, required=True, help="giá bán (bid)")
    r.add_argument("--open-risk", type=_dec, default=Decimal(0),
                   help="USD equity sẽ giảm TỪ GIÁ HIỆN TẠI nếu mọi lệnh đang mở chạm SL (mặc định 0)")
    r.add_argument("--free-margin", type=_dec, default=None, help="mặc định = equity")
    r.add_argument("--risk-pct", type=_dec, default=Decimal(25), help="%% biên còn lại cho mỗi lệnh (mặc định 25)")
    r.add_argument("--initial", type=_dec, default=Decimal(1000), help="vốn đầu vòng (mặc định 1000)")
    r.add_argument("--max-margin-pct", type=_dec, default=Decimal(100),
                   help="%% free margin tối đa được dùng (mặc định 100)")
    r.add_argument("--spread", type=_dec, default=None,
                   help="đơn vị giá; đệm bảo thủ cộng vào lỗ/lot (mặc định spread_ref của mã)")
    r.add_argument("--json", action="store_true", help="in JSON theo hợp đồng schema_version 1")

    trend = ("up", "down", "flat")
    c = sub.add_parser("conclude", help="Kết luận đa khung từ xu hướng H4/H1/M15")
    for tf in ("h4", "h1", "m15"):
        c.add_argument(f"--{tf}", choices=trend, required=True)
    lv = sub.add_parser("levels", help="Lọc hỗ trợ/kháng cự theo 2 x ATR H1")
    lv.add_argument("--price", type=_dec, required=True)
    lv.add_argument("--atr-h1", type=_dec, required=True)
    lv.add_argument("--levels", type=_levels, required=True, help="các mức cách nhau bằng dấu phẩy")
    m = sub.add_parser("market", help="Thị trường đang mở hay đóng (xấp xỉ)")
    m.add_argument("--symbol", required=True)
    m.add_argument("--now", type=_iso, default=None, help="ISO 8601 (mặc định: bây giờ, UTC)")
    d = sub.add_parser("deviation", help="Lệch giá XM (bid) so với giá TradingView")
    d.add_argument("--symbol", required=True)
    d.add_argument("--tv-price", type=_dec, required=True)
    d.add_argument("--xm-price", type=_dec, required=True, help="giá bán (bid) trên XM")
    pl = sub.add_parser("plan", help="Kế hoạch lệnh: lot, R:R, bù lệch giá, loại lệnh, hạn hiệu lực")
    pl.add_argument("--symbol", required=True)
    pl.add_argument("--side", choices=("buy", "sell"), required=True)
    pl.add_argument("--entry", type=_dec, required=True, help="giá bán (bid), hệ giá TradingView")
    pl.add_argument("--sl", type=_dec, required=True)
    pl.add_argument("--tp", type=_dec, required=True)
    pl.add_argument("--tv-price", type=_dec, required=True)
    pl.add_argument("--xm-price", type=_dec, required=True, help="BẮT BUỘC: giá bán (bid) trên XM")
    pl.add_argument("--equity", type=_dec, required=True)
    pl.add_argument("--peak", type=_dec, required=True)
    pl.add_argument("--open-risk", type=_dec, default=None,
                    help="USD rủi ro các lệnh đang mở; bỏ trống = lấy từ danh mục (pos-open) nếu có tệp, không thì 0")
    pl.add_argument("--free-margin", type=_dec, default=None)
    pl.add_argument("--valid-hours", type=_dec, default=Decimal(4))
    pl.add_argument("--order", choices=("auto", "market"), default="auto")
    pl.add_argument("--allow-low-buffer", action="store_true", help="vẫn ra kế hoạch khi biên < 30%%")
    pl.add_argument("--now", type=_iso, default=None, help="ISO 8601 (mặc định: bây giờ)")
    pl.add_argument("--allow-news", action="store_true",
                    help="ghi đè NEWS_BLACKOUT (tin High trong ±15 phút): chỉ còn cảnh báo")
    pl.add_argument("--no-news-check", action="store_true",
                    help="không gọi lịch kinh tế (chạy không mạng: test, dùng tay)")
    t = sub.add_parser("tv", help="Lấy dữ liệu TradingView (máy quét công khai) và kết luận đa khung")
    t.add_argument("--symbol", required=True, help="mã XM, vd. GOLD")
    t.add_argument("--json", action="store_true")
    nc = sub.add_parser("news-calendar", help="Tin kinh tế High/Medium/Holiday của các đồng tiền của mã")
    nc.add_argument("--symbol", required=True)
    nc.add_argument("--hours", type=_dec, default=Decimal(24), help="số giờ tới (mặc định 24)")
    nc.add_argument("--json", action="store_true")
    so = sub.add_parser("sl-offset", help="SL ngoài mức cản thêm max(spread, 0,5 x ATR H1)")
    so.add_argument("--symbol", required=True)
    so.add_argument("--side", choices=("buy", "sell"), required=True)
    so.add_argument("--level", type=_dec, required=True, help="mức hỗ trợ (buy) hoặc kháng cự (sell) gần nhất")
    so.add_argument("--atr-h1", type=_dec, required=True)
    bt = sub.add_parser("backtest", help="Backtest quy tắc hiện tại trên nến lịch sử Yahoo (US-09)")
    bt.add_argument("--symbol", required=True)
    bt.add_argument("--mode", choices=bt_mod.MODES, required=True,
                    help="full = H4+H1+M15 (chỉ ~60 ngày có 15m); h4h1 = bỏ M15 (~2 năm)")
    bt.add_argument("--days", type=int, default=None, help="chỉ xét N ngày gần nhất")
    sc = sub.add_parser("scan", help="Quét nhiều mã, xếp hạng cơ hội MUA/BÁN theo quy tắc viết sẵn (US-01)")
    sc.add_argument("--symbols", default=None, help="danh sách mã cách nhau bằng dấu phẩy (mặc định: mọi mã trong YAML)")
    sc.add_argument("--top", type=int, default=scan_mod.DEFAULT_TOP, help="số ứng viên in ra (mặc định 5)")
    wf = sub.add_parser("walkforward", help="Walk-forward lưới 48 biến thể quy tắc (US-10): chọn 2/3 đầu, kiểm 1/3 cuối")
    wf.add_argument("--symbols", default=",".join(wf_mod.SYMBOLS), help="các mã cách nhau bằng dấu phẩy (mặc định 5 mã MVP)")
    wf.add_argument("--apply", action="store_true",
                    help="nếu biến thể được CHẤP NHẬN thì ghi vào config/strategy.yaml (mặc định: không ghi gì)")
    po = sub.add_parser("pos-open", help="Ghi lại một lệnh bạn đã tự đặt trên trang thi (bot không đọc gì từ XM)")
    po.add_argument("--symbol", required=True)
    po.add_argument("--side", choices=("buy", "sell"), required=True)
    po.add_argument("--lot", type=_dec, required=True)
    po.add_argument("--entry", type=_dec, required=True, help="giá vào thực tế trên XM, bạn tự nhập")
    po.add_argument("--sl", type=_dec, default=None, help="bỏ trống = lệnh không SL (NO_SL, rủi ro không giới hạn)")
    po.add_argument("--tp", type=_dec, default=None)
    po.add_argument("--note", default="")
    po.add_argument("--now", type=_iso, default=None, help="ISO 8601 (mặc định: bây giờ)")
    pc = sub.add_parser("pos-close", help="Ghi đóng một lệnh trong danh mục")
    pc.add_argument("--id", type=int, required=True)
    pc.add_argument("--price", type=_dec, required=True, help="giá đóng thực tế trên XM, bạn tự nhập")
    pc.add_argument("--now", type=_iso, default=None, help="ISO 8601 (mặc định: bây giờ)")
    ps = sub.add_parser("pos-sl", help="Dời SL của một lệnh đang mở (trailing/hòa vốn); giữ lịch sử đổi SL")
    ps.add_argument("--id", type=int, required=True)
    ps.add_argument("--sl", type=_dec, required=True, help="SL mới (phía lãi của giá vào được phép)")
    ps.add_argument("--now", type=_iso, default=None, help="ISO 8601 (mặc định: bây giờ)")
    pli = sub.add_parser("pos-list", help="Danh mục lệnh mở + lãi/lỗ thả nổi (giá TradingView) + rủi ro mở")
    pli.add_argument("--all", action="store_true", help="gồm cả lệnh đã đóng")
    pa = sub.add_parser("pos-advice", help="Gợi ý giữ / cân nhắc đóng / dời SL cho lệnh đang mở theo quy tắc viết sẵn (US-17)")
    pa.add_argument("--id", type=int, default=None, help="chỉ một lệnh (mặc định: mọi lệnh đang mở)")
    pa.add_argument("--equity", type=_dec, default=None, help="cần cùng --peak để kiểm MARGIN_LOW")
    pa.add_argument("--peak", type=_dec, default=None)
    pb = sub.add_parser("prob", help="Thống kê quá khứ: biên độ giá, biên độ ngày, tỷ lệ chạm TP của tín hiệu (US-15)")
    pb.add_argument("--symbol", required=True)
    pb.add_argument("--side", choices=("buy", "sell"), default=None, help="chỉ tính lệnh cùng chiều (mặc định: cả hai)")
    for sp in (c, lv, m, d, pl, so, bt, sc, wf, pb, po, pc, ps, pli, pa):
        sp.add_argument("--json", action="store_true", help="in JSON theo hợp đồng schema_version 1")
    return p


SAFE_FIELDS = ("buffer", "buffer_pct", "budget")


def _num(v, dp: int, down: bool = False, ceil: bool = False):
    """Decimal -> số JSON với dp chữ số. down=True: làm tròn XUỐNG (về phía an toàn)
    cho biên/ngân sách; mặc định làm tròn half-up (lỗ, margin, ...)."""
    if v is None:
        return None
    q = Decimal(1).scaleb(-dp)
    return float(v.quantize(q, rounding=ROUND_CEILING if ceil else ROUND_FLOOR if down else ROUND_HALF_UP))


def _fl(v) -> Decimal:
    """Cắt xuống 2 chữ số cho bản chữ."""
    return v.quantize(Decimal("0.01"), rounding=ROUND_FLOOR)


def to_json(res: RiskResult) -> dict:
    ls = abs(res.lot_step.as_tuple().exponent)
    return {
        "schema_version": codes.SCHEMA_VERSION,
        "ok": res.ok,
        "reason_code": res.reason_code,
        "message": res.message,
        "warnings": list(res.warnings),
        "disclaimer": DISCLAIMER,
        "risk": {
            "symbol": res.symbol,
            "equity": _num(res.equity, 2),
            "peak": _num(res.peak, 2),
            "buffer": _num(res.buffer, 2, down=True),
            "buffer_pct": _num(res.buffer_pct, 2, down=True),
            "budget": _num(res.budget, 2, down=True),
            "loss_per_lot": _num(res.loss_per_lot, 2),
            "lot": _num(res.lot, ls),
            "loss_at_sl": _num(res.loss_at_sl, 2),
            "loss_pct_of_buffer": _num(res.loss_pct_of_buffer, 2),
            "margin": _num(res.margin, 2),
            "free_margin": _num(res.free_margin, 2),
            "spread": float(res.spread) if res.spread is not None else None,
            "verified": res.verified,
        },
    }


def to_text(res: RiskResult) -> str:
    L = []
    if res.buffer is not None:
        L.append(f"Đỉnh equity: {vn(res.peak)} USD")
        L.append(f"Biên còn lại: {vn(_fl(res.buffer))} USD ({vn(_fl(res.buffer_pct))}% biên)")
    if res.budget is not None:
        L.append(f"Ngân sách rủi ro: {vn(_fl(res.budget))} USD")
    if res.ok:
        L.append(f"Lot: {mt5_num(res.lot, abs(res.lot_step.as_tuple().exponent))}")
        L.append(f"Lỗ nếu dính SL: {vn(res.loss_at_sl)} USD ({vn(res.loss_pct_of_buffer)}% biên)")
        L.append(f"Margin: {vn(res.margin)} USD")
        L.append(f"Ghi chú: {res.message}")
    else:
        L.append(f"TỪ CHỐI [{res.reason_code}]: {res.message}")
    if codes.PEAK_RAISED in res.warnings:
        L.append("Cảnh báo: đỉnh nhập thấp hơn đỉnh thực tế, đã nâng lên (PEAK_RAISED).")
    if codes.BUFFER_LOW in res.warnings:
        L.append("Cảnh báo: biên còn dưới 30%, chỉ nên giảm vị thế.")
    if res.symbol and res.buffer is not None and not res.verified:
        L.append("Cảnh báo: thông số hợp đồng chưa đối chiếu (verified: false).")
    L.append(DISCLAIMER)
    return "\n".join(L)


def _err_json(code: str, msg: str, key: str = "risk") -> dict:
    return {"schema_version": codes.SCHEMA_VERSION, "ok": False, "reason_code": code,
            "message": msg, "warnings": [], "disclaimer": DISCLAIMER, key: None}


def _fail(code: str, msg: str, want_json: bool, key: str = "risk", exit_code: int = 1) -> int:
    if want_json:
        print(json.dumps(_err_json(code, msg, key), ensure_ascii=False, indent=2))
    else:
        print(f"Lỗi [{code}]: {msg}", file=sys.stderr)
    return exit_code  # mã 2 chỉ dành cho "bị từ chối"


NEW_CMDS = ("conclude", "levels", "market", "deviation", "tv", "news-calendar")
PLAN_CMDS = {"plan": "plan", "sl-offset": "sl_offset"}
MAX_ABS = Decimal("1e12")


def _envelope(key: str, ok: bool, code: str, msg: str, warnings, payload: dict) -> dict:
    return {"schema_version": codes.SCHEMA_VERSION, "ok": ok, "reason_code": code, "message": msg,
            "warnings": list(warnings), "disclaimer": DISCLAIMER, key: payload}


def _emit(j: dict, text: str, want_json: bool) -> None:
    print(json.dumps(j, ensure_ascii=False, indent=2) if want_json else text + "\n" + DISCLAIMER)


def _strategy_line(strat) -> str:
    """Dòng nhãn quy tắc ở cuối bản chữ của tv/plan: chưa chứng minh thì nói thẳng."""
    note = ("chưa chứng minh có lợi thế (backtest US-09: kỳ vọng ròng âm; walk-forward US-10: không biến thể nào qua cổng ngoài mẫu)"
            if strat.edge_status == "unproven" else "đã qua walk-forward ngoài mẫu; thống kê quá khứ, không phải bảo đảm")
    return f"\nQuy tắc: {strat.name} · edge_status: {strat.edge_status} — {note}."


def _vn_time(t: datetime) -> str:
    return t.astimezone(timezone(timedelta(hours=7))).strftime("%H:%M %d/%m")


def _run_new(a) -> int:
    key, js = a.cmd.replace("-", "_"), a.json
    if getattr(a, "symbol", None):
        a.symbol = a.symbol.strip().upper()
    try:
        if key == "conclude":
            res = analysis.conclude(a.h4, a.h1, a.m15)
            payload = {"h4": a.h4, "h1": a.h1, "m15": a.m15, "conclusion": res}
            _emit(_envelope(key, True, codes.OK, f"Kết luận: {res}", [], payload),
                  f"Kết luận: {res} (H4 {a.h4}, H1 {a.h1}, M15 {a.m15})", js)
            return 0
        if key == "levels":
            if abs(a.price) > MAX_ABS or abs(a.atr_h1) > MAX_ABS or any(abs(x) > MAX_ABS for x in a.levels):
                raise ValueError("giá trị quá lớn")
            sup, res = analysis.filter_levels(a.price, a.levels, a.atr_h1)
            maxd = analysis.ATR_MULT * a.atr_h1
            payload = {"price": float(a.price), "atr_h1": float(a.atr_h1), "max_distance": float(maxd),
                       "supports": [float(x) for x in sup], "resistances": [float(x) for x in res]}
            warns = []
            msg = "Đã lọc mức giá cách giá <= 2 x ATR H1."
            if not sup and not res:
                msg = "Không còn mức nào trong 2 x ATR H1: không đưa mức giá."
            fmt = lambda xs: ", ".join(mt5_num(x, max(0, -x.as_tuple().exponent)) for x in xs) or "không có"
            _emit(_envelope(key, True, codes.OK, msg, warns, payload),
                  f"Hỗ trợ: {fmt(sup)} · Kháng cự: {fmt(res)}\n{msg}", js)
            return 0
        cfg = load_config()
        if a.symbol not in cfg.instruments:
            return _fail(codes.UNSUPPORTED_SYMBOL, f"Mã không hỗ trợ: {a.symbol!r}", js, key, 2)
        if key == "tv":
            inst = cfg.instruments[a.symbol]
            if inst.quote_type == "CROSS":
                return _fail(codes.UNSUPPORTED_SYMBOL, f"Mã chéo chưa hỗ trợ: {a.symbol}", js, key, 2)
            strat = strategy_mod.load()
            try:
                r = tv_mod.analyze(inst, holiday_check=True, strategy=strat)
            except tv_mod.UnsupportedExchange as e:
                return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)
            if js:
                j = _envelope(key, r.ok, r.reason_code, r.message, r.warnings, r.data)
                j["strategy"] = strat.public()
                print(json.dumps(j, ensure_ascii=False, indent=2))
            else:
                print(tv_mod.to_text(r) + _strategy_line(strat) + "\n" + DISCLAIMER)
            return 0 if r.ok else 2
        if key == "news_calendar":
            return _news_calendar(a, key, cfg)
        if key == "market":
            now = a.now or datetime.now(timezone.utc)
            inst = cfg.instruments[a.symbol]
            st = session.market_status(a.symbol, now, inst.session)
            payload = {"symbol": a.symbol, "status": st, "now_utc": now.astimezone(timezone.utc).isoformat(),
                       "now_vn": _vn_time(now), "tv_symbol": inst.tv_symbol, "tv_exchange": inst.tv_exchange,
                       "note": session.NOTE}
            msg = "Thị trường đang mở." if st == session.OPEN else "Thị trường đang đóng."
            _emit(_envelope(key, True, codes.OK, msg, [], payload),
                  f"{a.symbol}: {st} · {payload['now_vn']} (giờ VN)\n{msg} {session.NOTE}", js)
            return 0
        # deviation
        if abs(a.tv_price) > MAX_ABS or abs(a.xm_price) > MAX_ABS:
            raise ValueError("giá trị quá lớn")
        dv = price_check.deviation(a.symbol, a.tv_price, a.xm_price, cfg)
    except price_check.UnsupportedSymbol as e:
        return _fail(codes.UNSUPPORTED_SYMBOL, str(e), js, key, 2)
    except (InstrumentConfigError, strategy_mod.StrategyError, OSError) as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)
    except ValueError as e:
        return _fail(codes.BAD_INPUT, f"Đầu vào không hợp lệ: {e}", js, key)
    payload = {"symbol": dv.symbol, "tv_price": float(dv.tv_price), "xm_price": float(dv.xm_price),
               "dev": float(dv.dev), "dev_mt5": mt5_num(dv.dev, cfg.instruments[dv.symbol].digits),
               "spread_ref": float(dv.spread_ref),
               "dev_spreads": float(dv.dev_spreads.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)),
               "level": dv.level}
    ok = dv.level != price_check.REJECT
    warns = [codes.PRICE_DEVIATION] if dv.level == price_check.WARN else []
    msg = {price_check.OK: "Lệch giá bình thường.",
           price_check.WARN: "Lệch giá 1-3 spread: cảnh báo.",
           price_check.REJECT: "Lệch giá > 3 spread: dữ liệu lệch hoặc cũ, hỏi lại sau 1-2 phút."}[dv.level]
    text = (f"lệch = giá XM - giá TV = {dv.dev} ({payload['dev_spreads']} spread) · mức {dv.level}\n{msg}")
    _emit(_envelope(key, ok, price_check.reason_for(dv.level), msg, warns, payload), text, js)
    return 0 if ok else 2


def _news_calendar(a, key: str, cfg) -> int:
    js = a.json
    if not (0 < a.hours <= 168):
        raise ValueError("--hours phải trong khoảng (0; 168]")
    try:
        cal = econ_calendar.load()
    except econ_calendar.CalendarError as e:
        return _fail(codes.NO_DATA, f"Không có dữ liệu: {e}. Không đưa tin nào.", js, key, 2)
    now = econ_calendar._now()
    rows = econ_calendar.events(a.symbol, now, float(a.hours), 1, cal=cal, config=cfg)
    hol = econ_calendar.holiday_today(a.symbol, now, cal=cal, config=cfg)
    nxt = next((r for r in rows if r["impact"] == "High" and r["_seconds"] > 0), None)
    pub = econ_calendar.public(rows)
    payload = {"symbol": a.symbol, "currencies": list(cfg.instruments[a.symbol].currencies),
               "source": econ_calendar.SOURCE, "fetched_utc": cal.fetched_utc.isoformat(), "events": pub,
               "next_high": econ_calendar.public([nxt])[0] if nxt else None, "holiday_today": hol}
    warns = [codes.HOLIDAY] if hol else []
    msg = (f"{len(pub)} tin High/Medium/Holiday trong {a.hours.normalize():f} giờ tới (và 1 giờ trước)."
           + (f" Bỏ {cal.dropped} sự kiện hỏng." if cal.dropped else ""))
    L = [f"{a.symbol} ({'/'.join(payload['currencies'])}) — lịch kinh tế, lấy lúc {_vn_time(cal.fetched_utc)} (giờ VN)"]
    L += [f"{e['time_vn']} · {e['impact']} · {e['currency']} · {e['title']} ({e['minutes_from_now']} phút)"
          for e in pub] or ["Không có tin High/Medium/Holiday trong khoảng này."]
    if hol:
        L.append("Hôm nay là ngày lễ của một đồng tiền của mã (HOLIDAY).")
    L.append(msg)
    _emit(_envelope(key, True, codes.OK, msg, warns, payload), "\n".join(L), js)
    return 0


def _run_plan(a) -> int:
    key, js = PLAN_CMDS[a.cmd], a.json
    a.symbol = a.symbol.strip().upper()
    try:
        strat = strategy_mod.load()
        if a.cmd == "sl-offset":
            o = plan_mod.sl_offset(a.symbol, a.side, a.level, a.atr_h1, atr_mult=strat.sl_atr_mult)
            dg = o["digits"]
            payload = {"symbol": o["symbol"], "side": o["side"], "level": float(o["level"]),
                       "atr_h1": float(o["atr_h1"]), "spread": float(o["spread"]),
                       "offset": float(o["offset"]), "sl": float(o["sl"]), "sl_mt5": o["sl_mt5"]}
            mult = vn(strat.sl_atr_mult.normalize(), 1)
            msg = "SL = mức cản " + ("trừ" if a.side == "buy" else "cộng") + f" max(spread, {mult} x ATR H1), làm tròn ra xa giá."
            _emit(_envelope(key, True, codes.OK, msg, [], payload),
                  f"SL: {o['sl_mt5']} (đệm {o['offset']} = max(spread {o['spread']}, {mult} x ATR {o['atr_h1']}))", js)
            return 0
        open_risk, open_src, open_basis = a.open_risk, "flag", "nhập tay (--open-risk)"
        if open_risk is None:
            open_risk, open_src, open_basis = Decimal(0), "none", "không có danh mục"
            if pf_mod.exists():  # US-11: mặc định lấy rủi ro mở từ danh mục, tính từ GIÁ HIỆN TẠI (định nghĩa của risk.py)
                pcfg = load_config()
                opens = pf_mod.list_positions()
                orisk = pf_mod.open_risk_usd(opens, pcfg, _fetch_prices(opens, pcfg))
                open_basis = orisk["basis"]
                bad = None
                if orisk["unlimited"]:
                    bad = (codes.NO_SL, f"Danh mục có lệnh không SL (id {', '.join(map(str, orisk['no_sl_ids']))}): rủi ro mở không "
                           "giới hạn, không tính được lot. Đặt SL/đóng lệnh đó, hoặc tự nhập --open-risk.")
                elif orisk["unknown_ids"]:
                    bad = (codes.OPEN_RISK_UNKNOWN, f"Không có giá hiện tại (TradingView) của lệnh id {', '.join(map(str, orisk['unknown_ids']))}: "
                           "không tính được rủi ro mở, không đoán. Hãy tự nhập --open-risk bằng tay.")
                if bad:
                    j = _envelope(key, False, bad[0], bad[1], [bad[0]], None)
                    j.update(open_risk_source="portfolio", open_risk_usd=None, open_risk_basis=open_basis)
                    print(json.dumps(j, ensure_ascii=False, indent=2) if js else f"TỪ CHỐI [{bad[0]}]: {bad[1]}\n" + DISCLAIMER)
                    return 2
                open_risk, open_src = orisk["usd"], "portfolio"
        res = plan_mod.plan(a.symbol, a.side, a.entry, a.sl, a.tp, a.tv_price, a.xm_price, a.equity,
                            a.peak, open_risk=open_risk, free_margin=a.free_margin,
                            valid_hours=a.valid_hours, order=a.order,
                            allow_low_buffer=a.allow_low_buffer, now=a.now,
                            news_check=not a.no_news_check, allow_news=a.allow_news, strategy=strat)
    except pf_mod.PortfolioError as e:
        return _fail(e.code, e.message, js, key, 1 if e.code in (codes.BAD_INPUT, codes.CONFIG_ERROR) else 2)
    except price_check.UnsupportedSymbol as e:
        return _fail(codes.UNSUPPORTED_SYMBOL, str(e), js, key, 2)
    except (InstrumentConfigError, strategy_mod.StrategyError, OSError) as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)
    except ValueError as e:
        return _fail(codes.BAD_INPUT, f"Đầu vào không hợp lệ: {e}", js, key)
    if res.risk is not None and res.reason_code in (codes.BAD_INPUT, codes.CONFIG_ERROR):
        return _fail(res.reason_code, res.message, js, key)
    payload = None
    if res.plan is not None:
        p, r = res.plan, to_json(res.risk)["risk"]
        payload = {
            "symbol": p["symbol"], "side": p["side"], "order_type": p["order_type"],
            "entry": float(p["entry"]), "sl": float(p["sl"]), "tp": float(p["tp"]),
            "entry_mt5": p["entry_mt5"], "sl_mt5": p["sl_mt5"], "tp_mt5": p["tp_mt5"],
            "lot": r["lot"], "lot_mt5": p["lot_mt5"],
            "rr": float(p["rr"].quantize(Decimal("0.0001"), rounding=ROUND_FLOOR)),
            "rr_display": p["rr_display"],
            "loss_at_sl": r["loss_at_sl"], "loss_pct_of_buffer": r["loss_pct_of_buffer"],
            "buffer_after": _num(p["buffer_after"], 2, down=True),
            "deviation": float(p["deviation"]), "dev_mt5": p["dev_mt5"],
            "dev_spreads": _num(p["dev_spreads"], 3),
            "shifted": p["shifted"], "spread": float(p["spread"]), "valid_hours": float(p["valid_hours"]),
            "expires_vn": p["expires_vn"], "expires_server": p["expires_server"],
            "server_offset_hours": p["server_offset_hours"], "server_time_verified": p["server_time_verified"],
            "risk": r,
        }
        if p.get("news") is not None:
            payload["news"] = p["news"]
        hist = prob_mod.cached_signal_stats(p["symbol"], p["side"], strategy=strat)  # US-15: chỉ đọc đệm, không mạng
        payload["history"] = hist
        if hist is None:
            res.warnings = list(res.warnings) + [codes.HISTORY_UNAVAILABLE]
        elif hist["status"] == codes.FEW_TRADES:
            res.warnings = list(res.warnings) + [codes.FEW_TRADES]
    j = _envelope(key, res.ok, res.reason_code, res.message, res.warnings, payload)
    j["strategy"] = strat.public()
    j["open_risk_source"] = open_src
    j["open_risk_usd"] = float(open_risk.quantize(Decimal("0.01"), rounding=ROUND_CEILING))  # làm tròn LÊN: không đánh giá thấp
    j["open_risk_basis"] = open_basis
    if res.extra:
        j["rr"] = {"rr": float(res.extra["rr"].quantize(Decimal("0.0001"), rounding=ROUND_FLOOR)),
                   "rr_display": res.extra["rr_display"]}
    if payload is None and res.news is not None:
        j["news"] = res.news
    if payload is None and res.risk is not None:
        j["risk"] = to_json(res.risk)["risk"]
    if js:
        print(json.dumps(j, ensure_ascii=False, indent=2))
    else:
        risk_line = (f"\nRủi ro mở đã dùng để tính lot: {vn(open_risk.quantize(Decimal('0.01'), rounding=ROUND_CEILING))} USD "
                     f"(nguồn: {open_src}; cơ sở: {open_basis}).")
        hl = ""
        if payload is not None:
            h = payload["history"]
            hl = "\n" + (h["summary"] + " " + prob_mod.NOTE + "." if h else
                         "Thống kê quá khứ: không đủ dữ liệu (HISTORY_UNAVAILABLE: không có đệm nến lịch sử).")
        print(plan_mod.to_text(res) + risk_line + hl + _strategy_line(strat) + "\n" + DISCLAIMER)
    return 0 if res.ok else 2


def _fetch_prices(opens, cfg) -> dict:
    """{mã: {"price", "atr_h1", "delayed"} | None} từ `tv` (TradingView), mỗi mã một lần; lỗi một mã -> None (NO_DATA)."""
    prices = {}
    for sym in dict.fromkeys(q["symbol"] for q in opens):
        try:
            r = tv_mod.analyze(cfg.instruments[sym])
        except tv_mod.UnsupportedExchange:
            r = None
        prices[sym] = ({"price": r.data["price"], "atr_h1": r.data["atr_h1"], "delayed": codes.DATA_DELAYED in r.warnings}
                       if r is not None and r.ok else None)
    return prices


def _pos_json(q: dict) -> dict:
    out = dict(q)
    for k in ("lot", "entry", "sl", "tp", "close_price", "result_usd"):
        out[k] = None if q[k] is None else float(Decimal(q[k]))
    return out


def _run_pos(a) -> int:
    key, js = a.cmd.replace("-", "_"), a.json
    try:
        if a.cmd == "pos-open":
            cfg = load_config()
            q = pf_mod.open_position(a.symbol, a.side, a.lot, a.entry, a.sl, a.tp, a.note, now=a.now, config=cfg)
            warns = [codes.NO_SL] if q["sl"] is None else []
            msg = f"Đã ghi lệnh id {q['id']} (bạn tự đặt trên trang thi; bot không đọc gì từ XM)."
            if warns:
                msg += " Lệnh KHÔNG có SL (NO_SL): rủi ro không giới hạn."
            _emit(_envelope(key, True, codes.OK, msg, warns, {"position": _pos_json(q)}),
                  msg + f"\n{q['symbol']} {q['side']} {q['lot']} lot · vào {q['entry']} · SL {q['sl'] or 'không có'} · TP {q['tp'] or 'không có'}", js)
            return 0
        if a.cmd == "pos-close":
            cfg = load_config()
            q = pf_mod.close_position(a.id, a.price, now=a.now, config=cfg)
            msg = f"Đã ghi đóng lệnh id {q['id']} tại {q['close_price']}: kết quả ước tính {vn(q['result_usd'])} USD (chưa gồm phí/swap)."
            _emit(_envelope(key, True, codes.OK, msg, [], {"position": _pos_json(q)}), msg, js)
            return 0
        if a.cmd == "pos-sl":
            cfg = load_config()
            q0 = next((q for q in pf_mod.list_positions() if q["id"] == a.id), None)
            pr = _fetch_prices([q0], cfg).get(q0["symbol"]) if q0 else None
            q = pf_mod.move_sl(a.id, a.sl, price=pr["price"] if pr else None, now=a.now, config=cfg)
            warns = [] if pr else [codes.NO_DATA]
            msg = f"Đã dời SL lệnh id {q['id']}: {q['sl_history'][-1]['from'] or 'không có'} -> {q['sl']} (bạn tự dời trên trang thi)."
            if warns:
                msg += " Không có giá TradingView nên không kiểm được SL đúng phía giá hiện tại (NO_DATA): tự kiểm."
            _emit(_envelope(key, True, codes.OK, msg, warns, {"position": _pos_json(q)}), msg, js)
            return 0
        return _pos_list(a, key)
    except pf_mod.PortfolioError as e:
        return _fail(e.code, e.message, js, key, 1 if e.code in (codes.BAD_INPUT, codes.CONFIG_ERROR) else 2)
    except (InstrumentConfigError, OSError) as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)


def _pos_list(a, key: str) -> int:
    js = a.json
    cfg = load_config()
    allp = pf_mod.list_positions(include_closed=a.all)
    opens = [q for q in allp if q["closed_utc"] is None]
    prices = _fetch_prices(opens, cfg)  # mỗi mã một lần gọi tv; lỗi một mã không ảnh hưởng mã khác
    warns = [codes.DATA_DELAYED] if any(v and v["delayed"] for v in prices.values()) else []
    marks = {m["id"]: m for m in pf_mod.mark(opens, prices, cfg)}
    risk = pf_mod.open_risk_usd(opens, cfg, prices)
    if risk["unknown_ids"]:
        warns.append(codes.OPEN_RISK_UNKNOWN)
    if risk["unlimited"]:
        warns.append(codes.NO_SL)
    if any(m["reason_code"] == codes.NO_DATA for m in marks.values()):
        warns.append(codes.NO_DATA)
    items = []
    for q in allp:
        it = _pos_json(q)
        m = marks.get(q["id"])
        if m is not None:
            dg = cfg.instruments[q["symbol"]].digits
            it["mark"] = {"price": _num(m["price"], dg), "price_source": m["price_source"],
                          "floating_usd": _num(m["floating_usd"], 2), "atr_h1": _num(m["atr_h1"], dg + 1),
                          "sl_distance_atr": _num(m["sl_distance_atr"], 2), "tp_distance_atr": _num(m["tp_distance_atr"], 2),
                          "reason_code": m["reason_code"]}
            it["risk_at_sl_usd"] = _num(risk["per_position"].get(q["id"]), 2, ceil=True)
        items.append(it)
    known = [m["floating_usd"] for m in marks.values() if m["floating_usd"] is not None]
    payload = {"positions": items, "open_count": len(opens), "price_source": pf_mod.PRICE_SOURCE,
               "open_risk_usd": _num(risk["usd"], 2, ceil=True), "open_risk_unlimited": risk["unlimited"],
               "no_sl_ids": risk["no_sl_ids"], "open_risk_unknown_ids": risk["unknown_ids"], "open_risk_basis": risk["basis"],
               "floating_total_usd": _num(sum(known, Decimal(0)), 2) if known else None,
               "floating_complete": len(known) == len(marks)}
    msg = f"{len(opens)} lệnh đang mở."
    if not js:
        L = [f"Danh mục: {len(opens)} lệnh đang mở (bạn tự ghi; bot không đọc gì từ XM)"]
        for it, raw in zip(items, allp):  # bản chữ dùng chuỗi gốc người dùng nhập (không qua float)
            m = it.get("mark")
            head = f"#{raw['id']} {raw['symbol']} {raw['side']} {raw['lot']} lot · vào {raw['entry']} · SL {raw['sl'] or 'KHÔNG CÓ'} · TP {raw['tp'] or 'không có'}"
            if m is None:
                L.append(f"{head} · ĐÃ ĐÓNG tại {raw['close_price']}: {vn(raw['result_usd'])} USD")
                continue
            fl = "NO_DATA (không có giá TradingView)" if m["floating_usd"] is None else f"{vn(m['floating_usd'])} USD"
            d = lambda v: "-" if v is None else f"{vn(v)} ATR"
            L.append(f"{head} · thả nổi ước tính {fl} (giá TradingView {m['price'] if m['price'] is not None else '-'}, "
                     f"không phải giá XM) · tới SL {d(m['sl_distance_atr'])} · tới TP {d(m['tp_distance_atr'])}")
        L.append(f"Rủi ro mở nếu mọi SL chạm: {vn(risk['usd'].quantize(Decimal('0.01'), rounding=ROUND_CEILING))} USD ({risk['basis']})"
                 + (f" · THIẾU giá hiện tại của lệnh id {', '.join(map(str, risk['unknown_ids']))} (OPEN_RISK_UNKNOWN): số này chưa đủ tin" if risk["unknown_ids"] else "")
                 + (f" + KHÔNG GIỚI HẠN do lệnh không SL id {', '.join(map(str, risk['no_sl_ids']))} (NO_SL)" if risk["unlimited"] else ""))
        if payload["floating_total_usd"] is not None:
            L.append(f"Tổng thả nổi ước tính: {vn(payload['floating_total_usd'])} USD" + ("" if payload["floating_complete"] else " (thiếu mã NO_DATA)"))
        L.append(f"Nguồn giá thả nổi: {pf_mod.PRICE_SOURCE}.")
        print("\n".join(L) + "\n" + DISCLAIMER)
        return 0
    print(json.dumps(_envelope(key, True, codes.OK, msg, warns, payload), ensure_ascii=False, indent=2))
    return 0


def _run_advice(a) -> int:
    key, js = "pos_advice", a.json
    try:
        if (a.equity is None) != (a.peak is None):
            raise ValueError("--equity và --peak phải đi cùng nhau")
        buf = None
        if a.equity is not None:
            if not (0 < a.equity <= MAX_ABS and 0 < a.peak <= MAX_ABS):
                raise ValueError("--equity và --peak phải là số hữu hạn > 0")
            buf = buffer_stats(a.equity, a.peak)[2]
    except ValueError as e:
        return _fail(codes.BAD_INPUT, f"Đầu vào không hợp lệ: {e}", js, key)
    try:
        xc = exits_mod.load()
        strat = strategy_mod.load()
        cfg = load_config()
        opens = pf_mod.list_positions()
        if a.id is not None:
            opens = [q for q in opens if q["id"] == a.id]
            if not opens:
                return _fail(codes.POSITION_NOT_FOUND, f"Không có lệnh đang mở id {a.id} trong danh mục.", js, key, 2)
    except exits_mod.ExitConfigError as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)
    except strategy_mod.StrategyError as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)
    except pf_mod.PortfolioError as e:
        return _fail(e.code, e.message, js, key, 1 if e.code in (codes.BAD_INPUT, codes.CONFIG_ERROR) else 2)
    except (InstrumentConfigError, OSError) as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)
    missing = sorted({q["symbol"] for q in opens} - set(cfg.instruments))
    if missing:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: mã {missing} trong danh mục không có trong config/instruments.yaml.", js, key)
    warns = []
    tvs, news_rows, cal = {}, {}, None
    for sym in dict.fromkeys(q["symbol"] for q in opens):  # mỗi mã một lần gọi tv / lịch
        try:
            r = tv_mod.analyze(cfg.instruments[sym])
            tvs[sym] = r.data if r.ok else None
        except tv_mod.UnsupportedExchange:
            tvs[sym] = None
    if opens:
        try:
            cal = econ_calendar.load()
            now = econ_calendar._now()
            for sym in tvs:
                news_rows[sym] = econ_calendar.events(sym, now, float(xc.news_minutes) / 60, 0, cal=cal, config=cfg)
        except econ_calendar.CalendarError:
            warns.append(codes.NEWS_UNKNOWN)
    items = []
    for q in opens:
        adv = exits_mod.evaluate(q, tvs[q["symbol"]], news_rows.get(q["symbol"]), xc, buf)
        items.append({"id": q["id"], "symbol": q["symbol"], "side": q["side"], "lot": q["lot"], "entry": q["entry"],
                      "sl": q["sl"], "tp": q["tp"], "price": (tvs[q["symbol"]] or {}).get("price"),
                      "price_source": pf_mod.PRICE_SOURCE, "edge_status": strat.edge_status,
                      "advice": [x.to_dict() for x in adv], "disclaimer": DISCLAIMER})
    for c in (codes.DATA_DELAYED, codes.NO_DATA):
        if any(x["code"] == c for it in items for x in it["advice"]):
            warns.append(c)
    msg = f"{len(items)} lệnh đang mở." if items else "Không có lệnh đang mở."
    if buf is None and items:
        msg += " Chưa có --equity/--peak: bỏ qua MARGIN_LOW."
    if not js:
        L = [f"Gợi ý cho {len(items)} lệnh đang mở (chỉ là gợi ý quản lý rủi ro; bạn tự quyết và tự thao tác trên trang thi)"]
        for it in items:
            L.append(f"#{it['id']} {it['symbol']} {it['side']} {it['lot']} lot · vào {it['entry']} · SL {it['sl'] or 'KHÔNG CÓ'} · "
                     f"TP {it['tp'] or 'không có'} · giá TradingView {it['price'] if it['price'] is not None else '-'}"
                     f" · quy tắc vào lệnh: edge_status {it['edge_status']}")
            for x in it["advice"]:
                nums = ", ".join(f"{k}={v}" for k, v in x["numbers"].items())
                L.append(f"  - [{x['code']}] {x['action']} · edge_status {x['edge_status']}: {x['reason']}" + (f" ({nums})" if nums else ""))
        L.append(msg)
        print("\n".join(L) + "\n" + DISCLAIMER)
        return 0
    print(json.dumps(_envelope(key, True, codes.OK, msg, warns, items), ensure_ascii=False, indent=2))
    return 0


def _run_backtest(a) -> int:
    key, js = "backtest", a.json
    sym = a.symbol.strip().upper()
    try:
        if a.days is not None and a.days <= 0:
            raise ValueError("--days phải > 0")
        cfg = load_config()
        inst = cfg.instruments.get(sym)
        if inst is None or inst.quote_type == "CROSS":
            return _fail(codes.UNSUPPORTED_SYMBOL, f"Mã không hỗ trợ: {sym!r}", js, key, 2)
        try:
            h1 = hist_mod.load_bars(inst.yahoo_symbol, "1h")
            m15 = hist_mod.load_bars(inst.yahoo_symbol, "15m") if a.mode == "full" else None
            res = bt_mod.run(inst, h1, m15, a.mode, days=a.days, config=cfg)
        except (hist_mod.HistoryError, bt_mod.BacktestError) as e:
            r = _envelope(key, False, codes.NO_DATA, f"Không có dữ liệu: {e}. Không đưa số liệu.", [], None)
            print(json.dumps(r, ensure_ascii=False, indent=2) if js else f"TỪ CHỐI [NO_DATA]: {r['message']}\n{DISCLAIMER}")
            return 2
    except (InstrumentConfigError, strategy_mod.StrategyError, OSError) as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)
    except ValueError as e:
        return _fail(codes.BAD_INPUT, f"Đầu vào không hợp lệ: {e}", js, key)
    st = bt_mod.summarize(res)
    if not inst.spec_verified:  # chưa có Spec: không mô phỏng tài khoản (cần lot thật); thống kê R vẫn đúng
        st.update(sim_equity_end=None, sim_max_drawdown_pct=None, sim_breached=None, sim_breached_on=None,
                  sim_skipped=None)
    src = f"Yahoo {inst.yahoo_symbol}"
    if inst.yahoo_symbol.endswith("=F"):
        src += " (hợp đồng tương lai, xấp xỉ giá giao ngay)"
    elif inst.yahoo_symbol.startswith("^"):
        src += " (chỉ số, xấp xỉ giá CFD)"
    payload = {"symbol": sym, "mode": a.mode, "data_source": src,
               "period_from": bt_mod.iso(res.period_from), "period_to": bt_mod.iso(res.period_to), **st}
    if a.mode == bt_mod.CACHE_MODE and a.days is None:  # đệm cho `scan` (US-01)
        bt_mod.write_cache(sym, payload, datetime.now(timezone.utc))
    warns = [codes.FEW_TRADES] if st["trades"] < bt_mod.FEW_TRADES_N else []
    msg = f"{st['trades']} lệnh mô phỏng."
    if warns:
        msg += f" Dưới {bt_mod.FEW_TRADES_N} lệnh: số liệu chưa đủ tin (FEW_TRADES)."
    if js:
        print(json.dumps(_envelope(key, True, codes.OK, msg, warns, payload), ensure_ascii=False, indent=2))
    else:
        L = [f"{sym} · chế độ {a.mode} · nguồn {src}",
             f"Khoảng: {payload['period_from']} -> {payload['period_to']} · {st['bars']} nến H1 xét",
             f"Lệnh: {st['trades']} (thắng {st['wins']}, thua {st['losses']}, hết giờ {st['timeouts']})",
             f"Tỉ lệ thắng: {st['win_rate']} (hòa vốn: {st['breakeven_win_rate']}) · kỳ vọng: {st['expectancy_r']} R · "
             f"thắng TB: {st['avg_win_r']} R",
             f"Chuỗi thua dài nhất: {st['max_consecutive_losses']} · sụt R lớn nhất: {st['max_drawdown_r']}",
             (f"Tài khoản mô phỏng: equity cuối {st['sim_equity_end']} USD · sụt lớn nhất {st['sim_max_drawdown_pct']}% · "
              f"bị loại: {'có, ' + str(st['sim_breached_on']) if st['sim_breached'] else 'không'}"
              if inst.spec_verified else "Tài khoản mô phỏng: không chạy (mã chưa có Specification, SPEC_UNVERIFIED)"), msg]
        print("\n".join(L) + "\n" + DISCLAIMER)
    return 0


def _prob_text(p: dict) -> str:
    src = p["source"]
    L = [f"{p['symbol']} · nguồn {src['yahoo_symbol']} {src['interval']} · {src['from']} -> {src['to']}",
         "Biên độ giá theo số giờ tới (bội số ATR H1 tại lúc bắt đầu; cửa sổ chồng lấn nhau):"]
    for k, m in p["moves"].items():
        if "status" in m:
            L.append(f"  {k}: n={m['n']}, không đủ mẫu (FEW_SAMPLES)")
            continue
        c, r = m["abs_close_move_atr"], m["range_atr"]
        L.append(f"  {k} (n={m['n']}): |đóng cửa đổi| p50/p80/p95 = {c['p50']}/{c['p80']}/{c['p95']} ATR · "
                 f"cao-thấp p50/p80/p95 = {r['p50']}/{r['p80']}/{r['p95']} ATR · tăng {m['up_rate_pct']}%")
    d = p["daily_range"]
    if "status" in d:
        L.append(f"Biên độ ngày: n={d['n_days']} ngày, không đủ mẫu (FEW_SAMPLES)")
    else:
        t = "chưa có nến hôm nay" if d["today_range"] is None else (
            f"hôm nay đã đi {d['today_range']} = {d['today_pct_of_median']}% trung vị")
        L.append(f"Biên độ ngày UTC ({d['n_days']} ngày): trung vị {d['median']} · p80 {d['p80']} · {t}")
    sg = p["signal"]
    L.append(sg["summary"] if sg else "Thống kê tín hiệu: không đủ dữ liệu để chạy backtest.")
    L.append(p["note"])
    return "\n".join(L)


def _run_prob(a) -> int:
    key, js = "prob", a.json
    sym = a.symbol.strip().upper()
    try:
        cfg = load_config()
        inst = cfg.instruments.get(sym)
        if inst is None or inst.quote_type == "CROSS":
            return _fail(codes.UNSUPPORTED_SYMBOL, f"Mã không hỗ trợ: {sym!r}", js, key, 2)
        strat = strategy_mod.load()
        try:
            if not inst.yahoo_symbol:
                raise hist_mod.HistoryError(f"mã {sym} không có yahoo_symbol")
            h1 = hist_mod.load_bars(inst.yahoo_symbol, "1h")
        except hist_mod.HistoryError as e:
            r = _envelope(key, False, codes.NO_DATA, f"Không có dữ liệu: {e}. Không đưa số liệu.", [], None)
            print(json.dumps(r, ensure_ascii=False, indent=2) if js else f"TỪ CHỐI [NO_DATA]: {r['message']}\n{DISCLAIMER}")
            return 2
        now_ts = datetime.now(timezone.utc).timestamp()
        try:
            sig = prob_mod.signal_stats(sym, a.side, h1_bars=h1, config=cfg, strategy=strat)
        except bt_mod.BacktestError:
            sig = None
        closed = prob_mod.closed_bars(h1, now_ts)
        atr = ta_mod.atr(closed)[-1] if closed else None
        payload = {
            "symbol": sym,
            "source": {"yahoo_symbol": inst.yahoo_symbol, "interval": "1h", "from": bt_mod.iso(closed[0].t) if closed else None,
                       "to": bt_mod.iso(closed[-1].t + 3600) if closed else None},
            "atr_h1_now": None if atr is None else round(atr, inst.digits + 1),
            "moves": prob_mod.move_stats(h1, (4, 24), now_ts),
            "daily_range": prob_mod.daily_range(h1, now_ts, inst.digits),
            "signal": sig, "note": prob_mod.NOTE,
        }
    except (InstrumentConfigError, strategy_mod.StrategyError, OSError) as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)
    warns = [codes.FEW_TRADES] if sig is not None and sig["status"] == codes.FEW_TRADES else []
    msg = prob_mod.NOTE + "."
    if js:
        print(json.dumps(_envelope(key, True, codes.OK, msg, warns, payload), ensure_ascii=False, indent=2))
    else:
        print(_prob_text(payload) + "\n" + DISCLAIMER)
    return 0


def _run_scan(a) -> int:
    key, js = "scan", a.json
    try:
        if a.top <= 0:
            raise ValueError("--top phải > 0")
        cfg = load_config()
        syms = None
        if a.symbols is not None:
            syms = list(dict.fromkeys(x.strip().upper() for x in a.symbols.split(",") if x.strip()))
            if not syms:
                raise ValueError("--symbols rỗng")
            bad = [x for x in syms if x not in cfg.instruments]
            if bad:
                return _fail(codes.UNSUPPORTED_SYMBOL, f"Mã không hỗ trợ: {', '.join(bad)}", js, key, 2)
        now = tv_mod._now()
        try:
            cal, cal_error = econ_calendar.load(), False
        except econ_calendar.CalendarError:
            cal, cal_error = None, True
        p = scan_mod.scan_symbols(cfg, syms, now=now, top=a.top, cal=cal, cal_error=cal_error)
    except (InstrumentConfigError, OSError) as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)
    except ValueError as e:
        return _fail(codes.BAD_INPUT, f"Đầu vào không hợp lệ: {e}", js, key)
    warns = [] if p["calendar_ok"] else [codes.NEWS_UNKNOWN]
    no_data = p["candidates_total"] == 0 and len(p["excluded"]) == p["symbols_scanned"] and all(
        e["reason_code"] == codes.NO_DATA for e in p["excluded"])
    if no_data:  # không mã nào có dữ liệu: không đưa gì, không giả vờ "không có ứng viên"
        ok, code, msg = False, codes.NO_DATA, "Không có dữ liệu: máy quét không trả dữ liệu cho mã nào. Không đưa khuyến nghị."
    else:
        ok, code = True, codes.OK
        msg = (f"{p['candidates_total']} ứng viên trên {p['symbols_scanned']} mã." if p["candidates_total"]
               else f"Không có ứng viên nào đạt điều kiện trên {p['symbols_scanned']} mã.")
    j = _envelope(key, ok, code, msg, warns, p)
    if js:
        print(json.dumps(j, ensure_ascii=False, indent=2))
    else:
        print((scan_mod.to_text(p) if ok else f"TỪ CHỐI [{code}]: {msg}") + "\n" + DISCLAIMER)
    return 0 if ok else 2


def _run_walkforward(a) -> int:
    key, js = "walkforward", a.json
    syms = [x.strip().upper() for x in a.symbols.split(",") if x.strip()]
    try:
        res = wf_mod.run(syms, lambda inst: hist_mod.load_bars(inst.yahoo_symbol, "1h"))
        applied = wf_mod.apply(res) if a.apply else None
    except hist_mod.HistoryError as e:
        r = _envelope(key, False, codes.NO_DATA, f"Không có dữ liệu: {e}. Không đưa số liệu.", [], None)
        print(json.dumps(r, ensure_ascii=False, indent=2) if js else f"TỪ CHỐI [NO_DATA]: {r['message']}\n{DISCLAIMER}")
        return 2
    except wf_mod.WalkforwardError as e:
        return _fail(codes.BAD_INPUT, f"Đầu vào không hợp lệ: {e}", js, key)
    except (InstrumentConfigError, OSError) as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", js, key)
    res.pop("_results")
    res["applied"] = applied is not None
    msg = (f"{res['grid_size']} biến thể, {res['positive_oos']} dương ngoài mẫu. "
           + ("Chấp nhận: " + res["selected"] if res["accepted"] else "Không chấp nhận biến thể nào; giữ mặc định (edge_status unproven)."))
    if js:
        print(json.dumps(_envelope(key, True, codes.OK, msg, [], res), ensure_ascii=False, indent=2))
        return 0
    f = lambda s: "-" if s["expectancy_r"] is None else f"{s['n']:>4} {s['expectancy_r']:+.3f}" + (f"±{s['se']:.3f}" if s['se'] is not None else "")
    L = [f"Walk-forward {res['mode']} · {', '.join(res['symbols'])} · dữ liệu {res['data_from']} -> {res['data_to']} · chia tại {res['split_at']}",
         "id | trong mẫu (lệnh, R±SE) | ngoài mẫu (lệnh, R±SE)"]
    L += [f"{v['id']} | {f(v['in_sample'])} | {f(v['out_of_sample'])}" for v in res["variants"]]
    L += [f"Chọn (trong mẫu cao nhất, >= {wf_mod.MIN_IS_TRADES} lệnh): {res['selected'] or 'không có'}", res["reason"], msg]
    print("\n".join(L) + "\n" + DISCLAIMER)
    return 0


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    want_json = "--json" in args
    try:
        a = build_parser().parse_args(args)
    except ArgError as e:
        key = (args[0].replace("-", "_") if args and (args[0] in NEW_CMDS or args[0] in ("backtest", "scan", "walkforward", "pos-open", "pos-close", "pos-sl", "pos-list", "pos-advice", "prob")) else
               PLAN_CMDS.get(args[0], "risk") if args else "risk")
        return _fail(codes.BAD_INPUT, f"Tham số không hợp lệ: {e}", want_json, key)
    if a.cmd in NEW_CMDS:
        return _run_new(a)
    if a.cmd in PLAN_CMDS:
        return _run_plan(a)
    if a.cmd in ("pos-open", "pos-close", "pos-sl", "pos-list"):
        return _run_pos(a)
    if a.cmd == "pos-advice":
        return _run_advice(a)
    if a.cmd == "backtest":
        return _run_backtest(a)
    if a.cmd == "scan":
        return _run_scan(a)
    if a.cmd == "walkforward":
        return _run_walkforward(a)
    if a.cmd == "prob":
        return _run_prob(a)
    h = Decimal(100)
    try:
        res = calc_lot(a.symbol, a.equity, a.peak, a.entry, a.sl, open_risk=a.open_risk,
                       free_margin=a.free_margin, risk_pct=a.risk_pct / h, initial=a.initial,
                       max_margin_pct=a.max_margin_pct / h, spread=a.spread)
    except (InstrumentConfigError, OSError, ValueError) as e:
        return _fail(codes.CONFIG_ERROR, f"Lỗi cấu hình: {e}", a.json)
    if a.json:
        print(json.dumps(to_json(res), ensure_ascii=False, indent=2))
    else:
        print(to_text(res))
    if res.ok:
        return 0
    # BAD_INPUT/CONFIG_ERROR luôn thoát 1; 2 chỉ dành cho từ chối nghiệp vụ
    return 1 if res.reason_code in (codes.BAD_INPUT, codes.CONFIG_ERROR) else 2


if __name__ == "__main__":
    sys.exit(main())
