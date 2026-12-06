"""Chỉ báo kỹ thuật và điểm Recommend.All TÁI TẠO từ chuỗi nến (Python thuần, không mạng).

Số kiểu `float` (không phải Decimal): chỉ báo là thống kê trên hàng chục nghìn nến, cần nhanh; sai số
float (~1e-15) không đổi được dấu của một quy tắc mua/bán trừ khi hai vế bằng nhau tuyệt đối (khi đó là 0 điểm).
Giá/tiền trong backtest vẫn dùng Decimal (xem app/backtest.py).

Quy tắc mua/bán từng chỉ báo: thư viện MIT `tradingview-ta` 3.3.0 (`tradingview_ta/technicals.py`, lớp `Compute`,
tác giả deathlyface, viết lại từ bundle technicals của TradingView): MA, RSI, Stoch, CCI20, ADX, AO, Mom, MACD.
Thư viện KHÔNG có quy tắc cho Stoch RSI, Williams %R, Bull Bear Power, Ultimate Oscillator: bốn quy tắc đó
viết theo mô tả công khai của TradingView (xem hàm _vote_*; riêng Bull Bear Power chọn chiều theo cột Rec.BBPower
của máy quét), độ khớp kiểm bằng scripts/check_rating.py.

Cách tính điểm (TradingView "Technical Ratings"): mỗi chỉ báo +1 / 0 / -1; điểm nhóm = trung bình các phiếu
của nhóm (chỉ báo chưa đủ nến để tính thì không có phiếu); Recommend.All = trung bình (điểm MA, điểm dao động).

Mọi chuỗi trả về cùng độ dài với đầu vào; None = chưa đủ nến. Mọi giá trị tại chỉ số i chỉ dùng nến <= i
(không nhìn trước). Trung bình EMA/RMA mồi bằng SMA như Pine Script (ta.ema, ta.rma).
"""
from __future__ import annotations

from typing import List, NamedTuple, Optional, Sequence, Tuple

Series = List[Optional[float]]
MIN_BARS = 200  # SMA/EMA 200 cần 200 nến; ít hơn thì không có điểm


class Bar(NamedTuple):
    t: int   # giờ MỞ nến, epoch giây UTC
    o: float
    h: float
    l: float
    c: float
    v: float = 0.0


# ---------- khối cơ bản ----------

def _start(x: Sequence) -> int:
    """Chỉ số của giá trị khác None đầu tiên (len(x) nếu không có)."""
    for i, v in enumerate(x):
        if v is not None:
            return i
    return len(x)


def sma(x: Sequence[Optional[float]], n: int) -> Series:
    out: Series = [None] * len(x)
    s = _start(x)
    acc = 0.0
    for i in range(s, len(x)):
        acc += x[i]
        if i - s >= n:
            acc -= x[i - n]
        if i - s >= n - 1:
            out[i] = acc / n
    return out


def ema(x: Sequence[Optional[float]], n: int) -> Series:
    """alpha = 2/(n+1); giá trị đầu = SMA n nến đầu."""
    out: Series = [None] * len(x)
    s = _start(x)
    if len(x) - s < n:
        return out
    a = 2.0 / (n + 1)
    prev = sum(x[s:s + n]) / n
    out[s + n - 1] = prev
    for i in range(s + n, len(x)):
        prev = a * x[i] + (1 - a) * prev
        out[i] = prev
    return out


def rma(x: Sequence[Optional[float]], n: int) -> Series:
    """Trung bình Wilder: alpha = 1/n; giá trị đầu = SMA n nến đầu (như Pine ta.rma)."""
    out: Series = [None] * len(x)
    s = _start(x)
    if len(x) - s < n:
        return out
    prev = sum(x[s:s + n]) / n
    out[s + n - 1] = prev
    for i in range(s + n, len(x)):
        prev = (prev * (n - 1) + x[i]) / n
        out[i] = prev
    return out


def wma(x: Sequence[Optional[float]], n: int) -> Series:
    out: Series = [None] * len(x)
    s = _start(x)
    den = n * (n + 1) / 2
    for i in range(s + n - 1, len(x)):
        out[i] = sum(x[i - n + 1 + k] * (k + 1) for k in range(n)) / den
    return out


def _roll(x: Sequence[float], n: int, fn) -> Series:
    return [fn(x[i - n + 1:i + 1]) if i >= n - 1 else None for i in range(len(x))]


def _lag(x: Sequence, k: int) -> list:
    return [None] * min(k, len(x)) + list(x[:max(0, len(x) - k)])


def _sub(a, b) -> Series:
    return [None if p is None or q is None else p - q for p, q in zip(a, b)]


# ---------- chỉ báo ----------

def true_range(bars: Sequence[Bar]) -> Series:
    out: Series = []
    for i, b in enumerate(bars):
        out.append(b.h - b.l if i == 0 else max(b.h - b.l, abs(b.h - bars[i - 1].c), abs(b.l - bars[i - 1].c)))
    return out


def atr(bars: Sequence[Bar], n: int = 14) -> Series:
    """ATR kiểu RMA (Wilder) như TradingView."""
    return rma(true_range(bars), n)


def rsi(close: Sequence[float], n: int = 14) -> Series:
    up = [0.0] + [max(close[i] - close[i - 1], 0.0) for i in range(1, len(close))]
    dn = [0.0] + [max(close[i - 1] - close[i], 0.0) for i in range(1, len(close))]
    # nến đầu không có thay đổi: bỏ khỏi chuỗi để RMA mồi bằng n thay đổi thật
    ru, rd = rma([None] + up[1:], n), rma([None] + dn[1:], n)
    out: Series = []
    for u, d in zip(ru, rd):
        if u is None or d is None:
            out.append(None)
        else:
            out.append(100.0 if d == 0 else 100.0 - 100.0 / (1.0 + u / d))
    return out


def stoch(bars: Sequence[Bar], n: int = 14, k_smooth: int = 3, d_smooth: int = 3) -> Tuple[Series, Series]:
    """(%K đã làm mượt, %D)."""
    hh, ll = _roll([b.h for b in bars], n, max), _roll([b.l for b in bars], n, min)
    raw: Series = [None if hh[i] is None else (50.0 if hh[i] == ll[i] else 100.0 * (bars[i].c - ll[i]) / (hh[i] - ll[i]))
                   for i in range(len(bars))]
    k = sma(raw, k_smooth)
    return k, sma(k, d_smooth)


def stoch_rsi(close: Sequence[float], rsi_n: int = 14, stoch_n: int = 14, k_smooth: int = 3, d_smooth: int = 3):
    r = rsi(close, rsi_n)
    s = _start(r)
    raw: Series = [None] * len(r)
    for i in range(s + stoch_n - 1, len(r)):
        w = r[i - stoch_n + 1:i + 1]
        hi, lo = max(w), min(w)
        raw[i] = 0.0 if hi == lo else 100.0 * (r[i] - lo) / (hi - lo)
    k = sma(raw, k_smooth)
    return k, sma(k, d_smooth)


def cci(bars: Sequence[Bar], n: int = 20) -> Series:
    tp = [(b.h + b.l + b.c) / 3.0 for b in bars]
    m = sma(tp, n)
    out: Series = [None] * len(bars)
    for i in range(n - 1, len(bars)):
        md = sum(abs(v - m[i]) for v in tp[i - n + 1:i + 1]) / n
        out[i] = 0.0 if md == 0 else (tp[i] - m[i]) / (0.015 * md)
    return out


def adx(bars: Sequence[Bar], n: int = 14) -> Tuple[Series, Series, Series]:
    """(ADX, +DI, -DI), làm mượt RMA như Pine ta.dmi."""
    pdm: Series = [None]
    mdm: Series = [None]
    for i in range(1, len(bars)):
        up, dn = bars[i].h - bars[i - 1].h, bars[i - 1].l - bars[i].l
        pdm.append(up if up > dn and up > 0 else 0.0)
        mdm.append(dn if dn > up and dn > 0 else 0.0)
    tr = [None] + true_range(bars)[1:]
    atr_, rp, rm = rma(tr, n), rma(pdm, n), rma(mdm, n)
    pdi: Series = [None if a is None or a == 0 else 100.0 * p / a for p, a in zip(rp, atr_)]
    mdi: Series = [None if a is None or a == 0 else 100.0 * m / a for m, a in zip(rm, atr_)]
    dx: Series = []
    for p, m in zip(pdi, mdi):
        dx.append(None if p is None or m is None else (0.0 if p + m == 0 else 100.0 * abs(p - m) / (p + m)))
    return rma(dx, n), pdi, mdi


def ao(bars: Sequence[Bar]) -> Series:
    med = [(b.h + b.l) / 2.0 for b in bars]
    return _sub(sma(med, 5), sma(med, 34))


def momentum(close: Sequence[float], n: int = 10) -> Series:
    return [None if i < n else close[i] - close[i - n] for i in range(len(close))]


def macd(close: Sequence[float], fast: int = 12, slow: int = 26, sig: int = 9) -> Tuple[Series, Series]:
    line = _sub(ema(close, fast), ema(close, slow))
    return line, ema(line, sig)


def williams_r(bars: Sequence[Bar], n: int = 14) -> Series:
    hh, ll = _roll([b.h for b in bars], n, max), _roll([b.l for b in bars], n, min)
    return [None if hh[i] is None else (-50.0 if hh[i] == ll[i] else -100.0 * (hh[i] - bars[i].c) / (hh[i] - ll[i]))
            for i in range(len(bars))]


def bull_bear_power(bars: Sequence[Bar], n: int = 13) -> Series:
    e = ema([b.c for b in bars], n)
    return [None if e[i] is None else (bars[i].h - e[i]) + (bars[i].l - e[i]) for i in range(len(bars))]


def ultimate_oscillator(bars: Sequence[Bar], a: int = 7, b: int = 14, c: int = 28) -> Series:
    bp: Series = [None]
    tr: Series = [None]
    for i in range(1, len(bars)):
        lo, hi = min(bars[i].l, bars[i - 1].c), max(bars[i].h, bars[i - 1].c)
        bp.append(bars[i].c - lo)
        tr.append(hi - lo)

    def avg(n):
        sb, st = sma(bp, n), sma(tr, n)
        return [None if x is None or y is None else (0.0 if y == 0 else x / y) for x, y in zip(sb, st)]
    aa, ab, ac = avg(a), avg(b), avg(c)
    return [None if x is None or y is None or z is None else 100.0 * (4 * x + 2 * y + z) / 7.0
            for x, y, z in zip(aa, ab, ac)]


def ichimoku_base(bars: Sequence[Bar], n: int = 26) -> Series:
    hh, ll = _roll([b.h for b in bars], n, max), _roll([b.l for b in bars], n, min)
    return [None if hh[i] is None else (hh[i] + ll[i]) / 2.0 for i in range(len(bars))]


def vwma(bars: Sequence[Bar], n: int = 20) -> Series:
    """None khi tổng volume cửa sổ = 0 (Yahoo không có volume thật cho forex)."""
    out: Series = [None] * len(bars)
    for i in range(n - 1, len(bars)):
        w = bars[i - n + 1:i + 1]
        sv = sum(b.v for b in w)
        if sv > 0:
            out[i] = sum(b.c * b.v for b in w) / sv
    return out


def hull_ma(close: Sequence[float], n: int = 9) -> Series:
    half, root = n // 2, int(n ** 0.5)
    raw = [None if a is None or b is None else 2 * a - b for a, b in zip(wma(close, half), wma(close, n))]
    return wma(raw, root)


# ---------- phiếu từng chỉ báo (+1 mua, -1 bán, 0 trung lập) ----------

def _vote_ma(ma, close):  # Compute.MA
    return 1 if ma < close else -1 if ma > close else 0


def _vote_rsi(r, r1):  # Compute.RSI
    return 1 if r < 30 and r1 < r else -1 if r > 70 and r1 > r else 0


def _vote_stoch(k, d, k1, d1):  # Compute.Stoch (cũng dùng cho Stoch RSI)
    if k < 20 and d < 20 and k > d and k1 < d1:
        return 1
    if k > 80 and d > 80 and k < d and k1 > d1:
        return -1
    return 0


def _vote_cci(c, c1):  # Compute.CCI20
    return 1 if c < -100 and c > c1 else -1 if c > 100 and c < c1 else 0


def _vote_adx(a, p, m, p1, m1):  # Compute.ADX
    if a > 20 and p1 < m1 and p > m:
        return 1
    if a > 20 and p1 > m1 and p < m:
        return -1
    return 0


def _vote_ao(a, a1, a2):  # Compute.AO
    if (a > 0 and a1 < 0) or (a > 0 and a1 > 0 and a > a1 and a2 > a1):
        return 1
    if (a < 0 and a1 > 0) or (a < 0 and a1 < 0 and a < a1 and a2 < a1):
        return -1
    return 0


def _vote_mom(m, m1):  # Compute.Mom
    return -1 if m < m1 else 1 if m > m1 else 0


def _vote_macd(m, s):  # Compute.MACD
    return 1 if m > s else -1 if m < s else 0


def _vote_willr(r, r1):  # mô tả công khai của TradingView (không có trong thư viện)
    return 1 if r < -80 and r > r1 else -1 if r > -20 and r < r1 else 0


def _vote_bbp(b, b1):  # không có trong thư viện; chiều ngược xu hướng, suy ra từ cột Rec.BBPower của máy quét (06/12)
    return 1 if b < 0 and b > b1 else -1 if b > 0 and b < b1 else 0


def _vote_uo(u):  # mô tả công khai của TradingView (không có trong thư viện)
    return 1 if u > 70 else -1 if u < 30 else 0


class Rating(NamedTuple):
    all: float
    ma: Optional[float]
    other: Optional[float]


def _ok(*xs) -> bool:
    return all(x is not None for x in xs)


def _mean(votes: List[int]) -> Optional[float]:
    return sum(votes) / len(votes) if votes else None


def rating_series(bars: Sequence[Bar]) -> List[Optional[Rating]]:
    """Điểm tái tạo tại MỖI nến (theo close của nến đó). None khi < MIN_BARS nến hoặc không có phiếu."""
    n = len(bars)
    close = [b.c for b in bars]
    mas = [sma(close, p) for p in (10, 20, 30, 50, 100, 200)] + [ema(close, p) for p in (10, 20, 30, 50, 100, 200)]
    mas += [ichimoku_base(bars), vwma(bars), hull_ma(close)]
    rsi_ = rsi(close)
    sk, sd = stoch(bars)
    cci_ = cci(bars)
    adx_, pdi, mdi = adx(bars)
    ao_ = ao(bars)
    mom_ = momentum(close)
    mc, ms = macd(close)
    srk, srd = stoch_rsi(close)
    wr = williams_r(bars)
    bbp = bull_bear_power(bars)
    uo = ultimate_oscillator(bars)
    out: List[Optional[Rating]] = [None] * n
    for i in range(MIN_BARS - 1, n):
        mv = [_vote_ma(s[i], close[i]) for s in mas if s[i] is not None]
        ov: List[int] = []
        if _ok(rsi_[i], rsi_[i - 1]):
            ov.append(_vote_rsi(rsi_[i], rsi_[i - 1]))
        if _ok(sk[i], sd[i], sk[i - 1], sd[i - 1]):
            ov.append(_vote_stoch(sk[i], sd[i], sk[i - 1], sd[i - 1]))
        if _ok(cci_[i], cci_[i - 1]):
            ov.append(_vote_cci(cci_[i], cci_[i - 1]))
        if _ok(adx_[i], pdi[i], mdi[i], pdi[i - 1], mdi[i - 1]):
            ov.append(_vote_adx(adx_[i], pdi[i], mdi[i], pdi[i - 1], mdi[i - 1]))
        if _ok(ao_[i], ao_[i - 1], ao_[i - 2]):
            ov.append(_vote_ao(ao_[i], ao_[i - 1], ao_[i - 2]))
        if _ok(mom_[i], mom_[i - 1]):
            ov.append(_vote_mom(mom_[i], mom_[i - 1]))
        if _ok(mc[i], ms[i]):
            ov.append(_vote_macd(mc[i], ms[i]))
        if _ok(srk[i], srd[i], srk[i - 1], srd[i - 1]):
            ov.append(_vote_stoch(srk[i], srd[i], srk[i - 1], srd[i - 1]))
        if _ok(wr[i], wr[i - 1]):
            ov.append(_vote_willr(wr[i], wr[i - 1]))
        if _ok(bbp[i], bbp[i - 1]):
            ov.append(_vote_bbp(bbp[i], bbp[i - 1]))
        if _ok(uo[i]):
            ov.append(_vote_uo(uo[i]))
        m, o = _mean(mv), _mean(ov)
        parts = [x for x in (m, o) if x is not None]
        if parts:
            out[i] = Rating(sum(parts) / len(parts), m, o)
    return out
