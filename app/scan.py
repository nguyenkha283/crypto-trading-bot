"""Quét danh sách mã và xếp hạng cơ hội MUA/BÁN theo quy tắc viết sẵn (US-01). Không mạng trực tiếp:
dữ liệu đến từ tv (máy quét), econ_calendar (lịch tin) và đệm backtest (app/backtest.py). Không tính lot (cần equity).

Ứng viên = kết luận TĂNG/GIẢM + thị trường mở + realtime + có mức cản phía SL và mức TP cho R:R >= 1,5
(đúng quy tắc skill: SL = plan.sl_offset từ mức cản gần nhất; TP = mức cản gần nhất theo hướng lệnh cho R:R >= 1,5,
plan.rr_ok) + không NEWS_BLACKOUT (tin High trong ±15 phút).

KHÓA XẾP HẠNG (viết sẵn, giảm dần theo thứ tự ưu tiên; hòa hết thì xếp theo tên mã):
  1. R:R của kế hoạch theo quy tắc skill (làm tròn xuống 2 chữ số như `plan` hiển thị): cao hơn xếp trước.
  2. |điểm H4| + |điểm H1| (cùng chiều vì kết luận đã yêu cầu H4 và H1 cùng chiều): lớn hơn xếp trước.
  3. Không có tin High trong 4 giờ tới (kiểm được lịch và không có): xếp trước; có tin hoặc không kiểm được lịch: sau.
"""
from __future__ import annotations

import datetime as _dt
from decimal import Decimal
from typing import List, Optional, Sequence

from . import analysis, backtest as bt_mod, codes, econ_calendar, plan as plan_mod, probability, session, strategy as strategy_mod, tv, walkforward
from .fmt import floor_dp, mt5_num, vn
from .instruments import Instrument, InstrumentsConfig

D = Decimal
DEFAULT_TOP = 5
HIGH_NEWS_WINDOW_H = 4
LOOKAHEAD_H = 24
EDGE_UNPROVEN = "unproven"  # mặc định; edge_status thật lấy từ config/strategy.yaml (US-10), chỉ áp cho mã đã walk-forward
RANK_KEY = ("R:R theo quy tắc skill (cao trước)", "|điểm H4| + |điểm H1| (cao trước)",
            "không có tin High trong 4 giờ tới (có trước)", "tên mã (A-Z)")
SIDE = {analysis.UP_CONCLUSION: "buy", analysis.DOWN_CONCLUSION: "sell"}


def _excl(sym: str, code: str, reason: str) -> dict:
    return {"symbol": sym, "reason_code": code, "reason": reason}


def _news(sym: str, now: _dt.datetime, cal, cfg: InstrumentsConfig):
    """-> (next_high public | None, blackout rows, có High trong 4 giờ?, kiểm được lịch?)."""
    if cal is None:
        return None, [], False, False
    rows = econ_calendar.events(sym, now, LOOKAHEAD_H, plan_mod.BLACKOUT_S / 3600, cal=cal, config=cfg)
    high = [r for r in rows if r["impact"] == "High"]
    black = [r for r in high if abs(r["_seconds"]) <= plan_mod.BLACKOUT_S]
    nxt = next((r for r in high if r["_seconds"] > 0), None)
    soon = any(0 < r["_seconds"] <= HIGH_NEWS_WINDOW_H * 3600 for r in high)
    return (econ_calendar.public([nxt])[0] if nxt else None), black, soon, True


def _levels(inst: Instrument, side: str, d: dict, cfg: InstrumentsConfig):
    """-> (entry, sl, tp, rr, mức cản SL, ghi chú lỗi). Quy tắc skill: TP gần nhất cho R:R >= 1,5."""
    entry, atr = D(d["price_mt5"]), D(str(d["atr_h1"]))
    sup = [D(x) for x in d["supports_mt5"]]
    res = [D(x) for x in d["resistances_mt5"]]
    near, far = (sup, res) if side == "buy" else (res, sup)
    if not near:
        return None, None, None, None, None, "không có mức cản phía SL trong 2 x ATR H1"
    if not far:
        return None, None, None, None, None, "không có mức TP theo hướng lệnh trong 2 x ATR H1"
    sl = plan_mod.sl_offset(inst.symbol, side, near[0], atr, cfg)["sl"]
    for tp in far:  # gần giá nhất trước
        if plan_mod.rr_ok(entry, sl, tp, inst.spread_ref):
            num, den = plan_mod.rr_parts(entry, sl, tp, inst.spread_ref)
            return entry, sl, tp, num / den, near[0], ""
    return None, None, None, None, None, "không mức TP nào cho R:R >= 1,5"


def _lot_note(inst: Instrument) -> Optional[str]:
    if inst.quote_type == "CROSS":
        return "mã chéo: chưa hỗ trợ tính lot"
    if not inst.spec_verified:
        return "cần Spec để tính lot"
    return None


def scan_symbols(cfg: InstrumentsConfig, symbols: Optional[Sequence[str]] = None, *, now: _dt.datetime,
                 top: int = DEFAULT_TOP, tv_fetch=None, cal=None, cal_error: bool = False,
                 backtest_dir=None, strategy=None) -> dict:
    """Quét. `cal` = econ_calendar.Calendar (None + cal_error=True nếu không lấy được). Trả dict payload."""
    strat = strategy or strategy_mod.load()
    syms = list(symbols) if symbols else list(cfg.instruments)
    insts = [cfg.instruments[s] for s in syms]
    raw = tv.scan_many(insts, tv_fetch)
    cands: List[dict] = []
    excluded: List[dict] = []
    for inst in insts:
        sym = inst.symbol
        try:
            item = _one(inst, raw.get(sym), now, cal, cfg, backtest_dir, strat)
        except tv.UnsupportedExchange as e:
            excluded.append(_excl(sym, codes.CONFIG_ERROR, f"lỗi cấu hình: {e}"))
            continue
        except (ValueError, ArithmeticError, KeyError, TypeError, LookupError) as e:
            excluded.append(_excl(sym, codes.NO_DATA, f"không xử lý được dữ liệu ({type(e).__name__})"))
            continue
        if "excluded" in item:
            excluded.append(item["excluded"])
        else:
            cands.append(item)
    cands.sort(key=lambda c: (-c["_rr2"], -c["_strength"], not c["_no_high_4h"], c["symbol"]))
    for c in cands:
        for k in [k for k in c if k.startswith("_")]:
            del c[k]
    return {
        "generated_utc": now.astimezone(_dt.timezone.utc).isoformat(),
        "generated_vn": now.astimezone(tv.VN).strftime("%H:%M %d/%m"),
        "symbols_scanned": len(insts), "top": top, "rank_key": list(RANK_KEY),
        "calendar_ok": cal is not None and not cal_error,
        "candidates_total": len(cands), "candidates": cands[:top], "excluded": excluded,
    }


def _one(inst: Instrument, pre, now, cal, cfg: InstrumentsConfig, backtest_dir, strat) -> dict:
    sym = inst.symbol
    r = tv.analyze(inst, now=now, prefetched=pre, strategy=strat)
    if not r.ok:
        return {"excluded": _excl(sym, r.reason_code, r.message)}
    d = r.data
    if d["conclusion"] not in SIDE:
        return {"excluded": _excl(sym, "STAND_ASIDE", f"kết luận {d['conclusion']}")}
    if d["market"] != session.OPEN:
        return {"excluded": _excl(sym, "MARKET_CLOSED", "thị trường đóng (giá là giá đóng cửa gần nhất)")}
    if not d["realtime"]:
        return {"excluded": _excl(sym, codes.DATA_DELAYED, f"dữ liệu không thời gian thực (update_mode={d['update_mode']!r})")}
    side = SIDE[d["conclusion"]]
    nxt, black, soon, cal_ok = _news(sym, now, cal, cfg)
    if black:
        b = "; ".join(f"{x['title']} ({x['currency']}) {x['time_vn']} giờ VN" for x in black)
        return {"excluded": _excl(sym, codes.NEWS_BLACKOUT, f"tin mạnh trong ±15 phút: {b}")}
    entry, sl, tp, rr, sl_level, why = _levels(inst, side, d, cfg)
    if rr is None:
        return {"excluded": _excl(sym, codes.RR_TOO_LOW, why)}
    rr2 = floor_dp(rr, 2)
    dg = inst.digits
    sc = d["score"]
    strength = abs(D(str(sc["h4"]))) + abs(D(str(sc["h1"])))
    bt = bt_mod.read_cache(sym, backtest_dir)
    b = d["bias"]
    reasons = [
        f"Xu hướng H4/H1/M15: {b['h4']}/{b['h1']}/{b['m15']} (điểm {sc['h4']}/{sc['h1']}/{sc['m15']}) → {d['conclusion']}",
        f"SL ngoài {'hỗ trợ' if side == 'buy' else 'kháng cự'} {mt5_num(sl_level, dg)} thêm max(spread, 0,5 x ATR H1 {d['atr_h1']}); "
        f"TP tại mức cản {mt5_num(tp, dg)}",
        f"R:R {vn(rr2, 2)} (đã trừ spread {inst.spread_ref}{'' if inst.spread_verified else ', spread ước lượng'})",
    ]
    warnings = []
    if not cal_ok:
        warnings.append(codes.NEWS_UNKNOWN)
        reasons.append("không kiểm được lịch tin (NEWS_UNKNOWN)")
    if d["rsi"].get("h1") is not None:
        reasons.append(f"RSI H1 {d['rsi']['h1']}")
    return {
        "symbol": sym, "side": side, "conclusion": d["conclusion"], "score": dict(sc),
        "entry_mt5": mt5_num(entry, dg), "sl_mt5": mt5_num(sl, dg), "tp_mt5": mt5_num(tp, dg),
        "rr": float(floor_dp(rr, 4)), "rr_display": vn(rr2, 2), "rr_estimated": not inst.spread_verified, "atr_h1": d["atr_h1"],
        "news_next_high": nxt, "spec_verified": inst.spec_verified, "lot_note": _lot_note(inst),
        "backtest": ({"expectancy_r": bt["expectancy_r"], "trades": bt["trades"], "mode": bt["mode"],
                      "generated_utc": bt["generated_utc"]} if bt else None),
        "history": probability.cache_hit_stats(bt),  # US-15: tỷ lệ chạm TP lịch sử (mọi chiều) từ đệm backtest, hoặc None
        "edge_status": strat.edge_status if sym in walkforward.SYMBOLS else EDGE_UNPROVEN, "source": d["source"], "fetched_vn": d["fetched_vn"],
        "reasons": reasons, "warnings": warnings,
        "_rr2": rr2, "_strength": strength, "_no_high_4h": cal_ok and not soon,
    }


def unproven_label(c: dict) -> bool:
    """Nhãn 'chưa chứng minh có lợi thế': edge_status khác proven_oos, hoặc backtest thiếu/<= 0/< 30 lệnh."""
    bt = c.get("backtest")
    return (c.get("edge_status") != "proven_oos" or bt is None or bt["expectancy_r"] is None
            or bt["expectancy_r"] <= 0 or bt["trades"] < bt_mod.FEW_TRADES_N)


def to_text(p: dict) -> str:
    L = [f"QUÉT {p['symbols_scanned']} mã lúc {p['generated_vn']} (giờ VN) · "
         f"{p['candidates_total']} ứng viên, hiện top {len(p['candidates'])}"]
    if not p["calendar_ok"]:
        L.append("Không kiểm được lịch tin (NEWS_UNKNOWN): tự kiểm tin trước khi đặt lệnh.")
    for i, c in enumerate(p["candidates"], 1):
        n = c["news_next_high"]
        bt = c["backtest"]
        L.append(f"{i}. {c['symbol']} {'MUA' if c['side'] == 'buy' else 'BÁN'} · vào {c['entry_mt5']} · SL {c['sl_mt5']} · "
                 f"TP {c['tp_mt5']} · R:R {c['rr_display']}{' (ước lượng)' if c['rr_estimated'] else ''}")
        for r in c["reasons"]:
            L.append(f"   - {r}")
        L.append("   Backtest h4h1: " + (f"kỳ vọng {bt['expectancy_r']} R, {bt['trades']} lệnh (chạy lúc {bt['generated_utc'][:16].replace('T', ' ')} UTC)" if bt else "chưa có (chạy `backtest`)"))
        h = c.get("history")
        if not h:
            L.append("   Tỷ lệ chạm TP lịch sử: chưa có (chạy `backtest --mode h4h1`)")
        elif h["hit_rate_pct"] is None:
            L.append(f"   Tỷ lệ chạm TP lịch sử (n={h['n']}): không đủ lệnh (FEW_TRADES)")
        else:
            L.append(f"   Tỷ lệ chạm TP lịch sử (mọi chiều, n={h['n']}): {vn(h['hit_rate_pct'], 1)}% "
                     f"(Wilson 95%: {vn(h['ci95_pct'][0], 1)}-{vn(h['ci95_pct'][1], 1)}%); {probability.NOTE}")
        L.append("   Tin sắp ra: " + (f"{n['title']} ({n['currency']}) {n['time_vn']} giờ VN" if n else
                                                  "không kiểm được lịch tin" if codes.NEWS_UNKNOWN in c["warnings"] else
                                                  "không có tin High trong 24 giờ tới"))
        flags = (["chưa chứng minh có lợi thế"] if unproven_label(c) else []) + ([c["lot_note"]] if c["lot_note"] else [])
        if flags:
            L.append("   [" + "; ".join(flags) + "]")
    if not p["candidates"]:
        L.append("Không có ứng viên đạt điều kiện.")
    if p["excluded"]:
        L.append("Loại: " + "; ".join(f"{e['symbol']} [{e['reason_code']}] {e['reason']}" for e in p["excluded"]))
    return "\n".join(L)
