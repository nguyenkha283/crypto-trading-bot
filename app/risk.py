"""Tính lot an toàn theo luật -20% (bị loại khi equity < 0,8 x đỉnh).

Quy ước:
- entry, sl, giá hiện tại đều là giá BÁN (bid) trên XM. Cộng `spread` vào lỗ/lot là
  đệm bảo thủ (đúng cho lệnh mua, dư an toàn cho lệnh bán); không được bỏ.
- spread tính bằng đơn vị giá (EURUSD 0.00019, GOLD 0.55), không phải pip.
- open_risk = tổng mức equity sẽ giảm TÍNH TỪ BÂY GIỜ (từ giá hiện tại, không phải
  từ giá vào) nếu mọi lệnh đang mở chạm SL.
- peak = max(peak, equity, initial); nếu phải nâng thì cảnh báo PEAK_RAISED.
- buffer_pct = buffer / (0,2 x peak): 100% khi đang ở đỉnh.
- Toàn bộ dùng Decimal; lot làm tròn xuống theo lot_step.
- USDXXX: lỗ quy đổi sang USD theo giá SL (1/sl); mã chéo chưa hỗ trợ.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_FLOOR, Decimal, InvalidOperation, localcontext
from typing import List, Optional

from . import codes
from .fmt import mt5_num, vn
from .instruments import InstrumentsConfig, load_config

D = Decimal
BUFFER_LOW_PCT = D("30")
ZERO = D(0)
MAX_ABS = D("1e9")  # giá trị tuyệt đối tối đa cho các đầu vào số tiền/giá


@dataclass
class RiskResult:
    ok: bool
    reason_code: str
    message: str
    warnings: List[str] = field(default_factory=list)
    symbol: str = ""
    equity: Optional[Decimal] = None
    peak: Optional[Decimal] = None
    buffer: Optional[Decimal] = None
    buffer_pct: Optional[Decimal] = None
    budget: Optional[Decimal] = None
    loss_per_lot: Optional[Decimal] = None
    lot: Decimal = ZERO
    loss_at_sl: Optional[Decimal] = None
    loss_pct_of_buffer: Optional[Decimal] = None
    margin: Optional[Decimal] = None
    free_margin: Optional[Decimal] = None
    spread: Optional[Decimal] = None
    verified: bool = False
    lot_step: Decimal = D("0.01")
    digits: int = 5


def buffer_stats(equity, peak, initial=1000):
    """(peak đã nâng, biên, % biên) theo luật -20%: peak = max(peak, equity, initial); biên = equity - 0,8 x peak;
    % biên = biên / (0,2 x peak) x 100. Một chỗ duy nhất cho `calc_lot` và `exits` (MARGIN_LOW)."""
    equity, peak, initial = D(str(equity)), D(str(peak)), D(str(initial))
    peak = max(peak, equity, initial)
    buffer = equity - D("0.8") * peak
    return peak, buffer, buffer / (D("0.2") * peak) * 100


def _floor_step(x: Decimal, step: Decimal) -> Decimal:
    return (x / step).to_integral_value(rounding=ROUND_FLOOR) * step


def calc_lot(symbol, equity, peak, entry, sl, *, open_risk=0, free_margin=None,
             risk_pct="0.25", initial=1000, max_margin_pct="1", spread=None,
             config: Optional[InstrumentsConfig] = None) -> RiskResult:
    """Lot lớn nhất sao cho dính SL thì mất tối đa risk_pct x biên còn lại.

    risk_pct và max_margin_pct là tỷ lệ (0.25 = 25%). Giá là bid.
    """
    with localcontext() as ctx:
        ctx.prec = 40
        return _calc(symbol, equity, peak, entry, sl, open_risk, free_margin,
                     risk_pct, initial, max_margin_pct, spread, config)


def _calc(symbol, equity, peak, entry, sl, open_risk, free_margin, risk_pct,
          initial, max_margin_pct, spread, config) -> RiskResult:
    cfg = config or load_config()
    sym = str(symbol).upper()
    try:
        equity, peak, entry, sl = D(str(equity)), D(str(peak)), D(str(entry)), D(str(sl))
        open_risk, risk_pct = D(str(open_risk)), D(str(risk_pct))
        initial, max_margin_pct = D(str(initial)), D(str(max_margin_pct))
    except (InvalidOperation, ValueError, TypeError):
        return RiskResult(False, codes.BAD_INPUT, "Đầu vào không hợp lệ: không chuyển được thành số.",
                          symbol=sym, verified=cfg.verified)
    res = RiskResult(False, "", "", symbol=sym, equity=equity, verified=cfg.verified)

    inst = cfg.instruments.get(sym)
    if inst is None or inst.quote_type == "CROSS":
        why = "không có trong danh sách" if inst is None else "là mã chéo"
        res.reason_code = codes.UNSUPPORTED_SYMBOL
        res.message = f"Mã {sym} {why}, chưa hỗ trợ tính lot."
        return res
    if not inst.spec_verified:  # chưa có Spec thật: không bao giờ dùng contract size đoán
        res.reason_code = codes.SPEC_UNVERIFIED
        res.message = (f"Mã {sym} chưa có Specification thật (spec_verified: false): "
                       "chụp Specification mã này trên app XM để mở tính lot.")
        return res
    res.lot_step, res.digits = inst.lot_step, inst.digits

    try:
        fm_in = None if free_margin is None else D(str(free_margin))
        spr_in = None if spread is None else D(str(spread))
    except (InvalidOperation, ValueError, TypeError):
        res.equity = None
        res.reason_code = codes.BAD_INPUT
        res.message = "Đầu vào không hợp lệ: không chuyển được thành số."
        return res
    nums = [equity, peak, entry, sl, open_risk, risk_pct, initial, max_margin_pct]
    nums += [x for x in (fm_in, spr_in) if x is not None]
    bad = None
    big = [name for name, x in (("equity", equity), ("peak", peak), ("entry", entry), ("sl", sl),
                                ("open_risk", open_risk), ("free_margin", fm_in), ("spread", spr_in),
                                ("initial", initial)) if x is not None and x.is_finite() and abs(x) > MAX_ABS]
    if not all(x.is_finite() for x in nums):
        bad = "Mọi giá trị đầu vào phải là số hữu hạn."
    elif big:
        bad = f"Giá trị quá lớn: {big[0]}"
    elif open_risk < 0:
        bad = "open_risk không được âm."
    elif spr_in is not None and spr_in < 0:
        bad = "spread không được âm."
    elif not (0 < risk_pct <= 1):
        bad = "risk_pct phải trong khoảng (0; 1] (tỷ lệ, ví dụ 0.25 = 25%)."
    elif not (0 < max_margin_pct <= 1):
        bad = "max_margin_pct phải trong khoảng (0; 1] (tỷ lệ)."
    elif initial <= 0:
        bad = "initial phải > 0."
    elif fm_in is not None and fm_in < 0:
        bad = "free_margin không được âm."
    if bad:
        if big:
            res.equity = None  # không đưa giá trị quá lớn vào JSON/bản chữ
        res.reason_code = codes.BAD_INPUT
        res.message = "Đầu vào không hợp lệ: " + bad
        return res

    if entry <= 0 or sl <= 0 or entry == sl:
        res.reason_code = codes.BAD_LEVELS
        res.message = "Giá vào và SL phải > 0 và khác nhau."
        return res

    # đỉnh
    new_peak, buffer, buffer_pct = buffer_stats(equity, peak, initial)
    if new_peak > peak:
        res.warnings.append(codes.PEAK_RAISED)
    peak = new_peak
    spr = inst.spread_ref if spr_in is None else spr_in
    fm = equity if fm_in is None else fm_in
    res.peak, res.buffer, res.buffer_pct, res.spread, res.free_margin = peak, buffer, buffer_pct, spr, fm
    if buffer_pct < BUFFER_LOW_PCT:
        res.warnings.append(codes.BUFFER_LOW)

    if buffer <= 0:
        res.reason_code = codes.BREACHED
        res.message = "Equity đã chạm hoặc thấp hơn ngưỡng loại (0,8 x đỉnh): không được mở lệnh."
        return res

    budget = risk_pct * buffer - open_risk
    res.budget = budget
    if budget <= 0:
        res.reason_code = codes.BUDGET_EXHAUSTED
        res.message = "Ngân sách rủi ro đã hết (rủi ro các lệnh đang mở đã dùng hết phần cho phép)."
        return res

    quote_to_usd = D(1) / sl if inst.quote_type == "USDXXX" else D(1)
    base_to_usd = D(1) if inst.quote_type == "USDXXX" else entry
    loss_per_lot = (abs(entry - sl) + spr) * inst.contract_size * quote_to_usd
    res.loss_per_lot = loss_per_lot
    margin_per_lot = inst.contract_size * base_to_usd / D(100)  # đòn bẩy 1:100

    lot = _floor_step(budget / loss_per_lot, inst.lot_step)
    limited = False
    cap = _floor_step(max_margin_pct * fm / margin_per_lot, inst.lot_step)
    if lot > cap:
        lot, limited = cap, True

    if lot < inst.min_lot:
        res.reason_code = codes.LOT_BELOW_MIN
        res.lot = ZERO
        if limited:
            res.message = (f"Margin còn lại chỉ đủ {mt5_num(lot, 2)} lot, thấp hơn lot tối thiểu "
                           f"{mt5_num(inst.min_lot, 2)}.")
        else:
            res.message = (f"Với ngân sách {vn(budget)} USD và lỗ/lot {vn(loss_per_lot)} USD, lot tính được "
                           f"thấp hơn lot tối thiểu {mt5_num(inst.min_lot, 2)}: SL quá xa so với ngân sách.")
        return res

    res.ok = True
    res.lot = lot
    res.loss_at_sl = lot * loss_per_lot
    res.loss_pct_of_buffer = res.loss_at_sl / buffer * 100
    res.margin = lot * margin_per_lot
    if limited:
        res.reason_code = codes.MARGIN_LIMITED
        res.warnings.append(codes.MARGIN_LIMITED)
        res.message = "Lot đã giảm cho vừa margin khả dụng."
    else:
        res.reason_code = codes.OK
        res.message = "Lot an toàn theo luật -20%."
    return res
