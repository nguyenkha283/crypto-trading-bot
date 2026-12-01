"""CLI: python -m app.cli risk ... (mã thoát 0 = ok, 1 = lỗi đầu vào/cấu hình, 2 = bị từ chối)."""
from __future__ import annotations

import argparse
import json
import sys
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

from . import DISCLAIMER, codes
from .fmt import mt5_num, vn
from .instruments import InstrumentConfigError
from .risk import RiskResult, calc_lot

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


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(prog="python -m app.cli", description="Công cụ tính toán của bot (chỉ gợi ý).")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("risk", help="Tính lot an toàn theo luật -20%",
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
    return p


SAFE_FIELDS = ("buffer", "buffer_pct", "budget")


def _num(v, dp: int, down: bool = False):
    """Decimal -> số JSON với dp chữ số. down=True: làm tròn XUỐNG (về phía an toàn)
    cho biên/ngân sách; mặc định làm tròn half-up (lỗ, margin, ...)."""
    if v is None:
        return None
    q = Decimal(1).scaleb(-dp)
    return float(v.quantize(q, rounding=ROUND_FLOOR if down else ROUND_HALF_UP))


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


def _err_json(code: str, msg: str) -> dict:
    return {"schema_version": codes.SCHEMA_VERSION, "ok": False, "reason_code": code,
            "message": msg, "warnings": [], "disclaimer": DISCLAIMER, "risk": None}


def _fail(code: str, msg: str, want_json: bool) -> int:
    if want_json:
        print(json.dumps(_err_json(code, msg), ensure_ascii=False, indent=2))
    else:
        print(f"Lỗi [{code}]: {msg}", file=sys.stderr)
    return 1  # mã 2 chỉ dành cho "bị từ chối"


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    want_json = "--json" in args
    try:
        a = build_parser().parse_args(args)
    except ArgError as e:
        return _fail(codes.BAD_INPUT, f"Tham số không hợp lệ: {e}", want_json)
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
