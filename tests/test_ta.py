"""Test app/ta.py — chỉ báo so với giá trị tính tay trên chuỗi nhỏ; điểm rating trên chuỗi giả. Không mạng."""
import pytest

from app import ta

A = pytest.approx


def bars(hlc):
    return [ta.Bar(i * 3600, c, h, l, c, 1.0) for i, (h, l, c) in enumerate(hlc)]


def test_sma_ema_rma_hand_values():
    x = [1, 2, 3, 4, 5]
    assert ta.sma(x, 3) == [None, None, 2, 3, 4]
    assert ta.ema(x, 3) == [None, None, 2, 3, 4]          # alpha 0,5; mồi SMA = 2
    r = ta.rma(x, 3)                                       # mồi 2; (2*2+4)/3; (8/3*2+5)/3
    assert r[:2] == [None, None] and r[2] == 2 and r[3] == A(8 / 3) and r[4] == A(31 / 9)


def test_atr_rma():
    b = bars([(10, 8, 9), (11, 9, 10), (12, 10, 11), (13, 10, 12)])  # TR = 2, 2, 2, 3
    a = ta.atr(b, 3)
    assert a[:2] == [None, None] and a[2] == 2 and a[3] == A(7 / 3)


def test_rsi_wilder():
    r = ta.rsi([10, 11, 12, 11, 13], 3)  # lên 1,1,0,2 / xuống 0,0,1,0
    assert r[:3] == [None, None, None]
    assert r[3] == A(100 - 100 / 3)                       # RS = (2/3)/(1/3) = 2
    assert r[4] == A(100 - 100 / 6)                       # RS = (10/9)/(2/9) = 5


def test_stoch():
    b = bars([(10, 8, 9), (12, 9, 11), (11, 7, 8), (13, 10, 12)])
    k, d = ta.stoch(b, 3, 1, 2)
    assert k[:2] == [None, None] and k[2] == A(20.0) and k[3] == A(100 * 5 / 6)
    assert d[3] == A((20 + 100 * 5 / 6) / 2)


def test_macd_hand_values():
    line, sig = ta.macd([1, 2, 4, 7, 11], 2, 3, 2)
    e2 = [None, 1.5, 1.5 / 3 + 8 / 3, None, None]
    e2[3] = 2 / 3 * 7 + e2[2] / 3
    e2[4] = 2 / 3 * 11 + e2[3] / 3
    e3 = [None, None, 7 / 3, 0.5 * 7 + 0.5 * 7 / 3, None]
    e3[4] = 0.5 * 11 + 0.5 * e3[3]
    assert line[:2] == [None, None]
    for i in (2, 3, 4):
        assert line[i] == A(e2[i] - e3[i])
    assert sig[3] == A((line[2] + line[3]) / 2) and sig[4] == A(2 / 3 * line[4] + sig[3] / 3)


def test_cci_williams_mom_ao_ichimoku():
    b = bars([(10, 8, 9), (12, 9, 11), (11, 7, 8), (13, 10, 12)])
    assert ta.williams_r(b, 3)[3] == A(-100 * (13 - 12) / (13 - 7))
    assert ta.momentum([1, 2, 4, 7, 11], 2) == [None, None, 3, 5, 7]
    assert ta.ichimoku_base(b, 3)[3] == A((13 + 7) / 2)
    tp = [(10 + 8 + 9) / 3, (12 + 9 + 11) / 3, (11 + 7 + 8) / 3]
    m = sum(tp) / 3
    md = sum(abs(v - m) for v in tp) / 3
    assert ta.cci(b, 3)[2] == A((tp[2] - m) / (0.015 * md))


def test_vwma_zero_volume_is_none():
    b = [ta.Bar(i, 1, 1, 1, 1, 0.0) for i in range(25)]
    assert ta.vwma(b, 20)[-1] is None
    b2 = [ta.Bar(i, 1, 1, 1, float(i), 2.0) for i in range(25)]
    assert ta.vwma(b2, 20)[-1] == A(sum(range(5, 25)) / 20)


def test_votes_follow_library_rules():
    assert ta._vote_ma(1.0, 1.1) == 1 and ta._vote_ma(1.2, 1.1) == -1 and ta._vote_ma(1.1, 1.1) == 0
    assert ta._vote_rsi(25, 20) == 1 and ta._vote_rsi(75, 80) == -1 and ta._vote_rsi(50, 40) == 0
    assert ta._vote_stoch(15, 10, 8, 9) == 1 and ta._vote_stoch(85, 90, 92, 91) == -1
    assert ta._vote_cci(-150, -160) == 1 and ta._vote_cci(150, 160) == -1
    assert ta._vote_adx(25, 30, 20, 19, 21) == 1 and ta._vote_adx(25, 20, 30, 21, 19) == -1
    assert ta._vote_ao(1, -1, 0) == 1 and ta._vote_ao(-1, 1, 0) == -1
    assert ta._vote_mom(2, 1) == 1 and ta._vote_mom(1, 2) == -1
    assert ta._vote_macd(1, 0) == 1 and ta._vote_macd(0, 1) == -1


def trend(n, step):
    return [ta.Bar(i * 3600, 1 + i * step, 1 + i * step + 0.1, 1 + i * step - 0.1, 1 + i * step, 1.0) for i in range(n)]


def test_rating_uptrend_and_downtrend():
    up = ta.rating_series(trend(300, 0.01))
    assert all(r is None for r in up[:199]) and up[199] is not None
    r = up[-1]
    assert r.ma >= 0.8 and -1 <= r.all <= 1 and r.all == A((r.ma + r.other) / 2)
    dn = ta.rating_series(trend(300, -0.001))  # giá vẫn dương
    assert dn[-1].ma <= -0.8  # Hull MA chạy sát close nên có thể 0 phiếu


def test_rating_no_lookahead():
    full = trend(320, 0.01)
    for i, b in enumerate(full):  # nhiễu xác định
        full[i] = b._replace(c=b.c + ((i * 7) % 5) * 0.01)
    a = ta.rating_series(full)
    cut = ta.rating_series(full[:260])
    assert a[:260] == cut
    alt = full[:260] + [b._replace(c=b.c * 3, h=b.h * 3) for b in full[260:]]  # tương lai khác hẳn
    assert ta.rating_series(alt)[:260] == cut
