"""Kiểm đối chiếu (US-09): điểm Recommend tái tạo (app/ta.py, nến 1h Yahoo) so với máy quét TradingView.

Chạy: python scripts/check_rating.py [--markdown]
So điểm tính trên nến 1h đã đóng có close gần close máy quét nhất (trong 8 nến cuối, bỏ nến h == l) với Recommend.All|60, Recommend.MA|60, Recommend.Other|60 của máy quét
cho 5 mã, in bảng chênh lệch và tỉ lệ khớp bias (up/down/flat, ngưỡng ±0,1). Nguồn giá khác nhau (Yahoo vs
FX_IDC/TVC) và máy quét tính trên nến đang chạy nên không đòi khớp tuyệt đối.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import history, ta, tv  # noqa: E402
from app.instruments import load_config  # noqa: E402

SYMBOLS = ("GOLD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD")
COLS = ["Recommend.All|60", "Recommend.MA|60", "Recommend.Other|60", "close"]


def scan(inst):
    body = json.dumps({"symbols": {"tickers": [f"{inst.tv_exchange}:{inst.tv_symbol}"]}, "columns": COLS}).encode()
    raw = tv._http_post(tv.SCAN_URL.format(screener=tv.SCREENERS[inst.tv_exchange]), body)
    return dict(zip(COLS, json.loads(raw)["data"][0]["d"]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--markdown", action="store_true")
    a = ap.parse_args()
    cfg = load_config()
    rows, agree, n = [], 0, 0
    for s in SYMBOLS:
        inst = cfg.instruments[s]
        try:
            bars = history.load_bars(inst.yahoo_symbol, "1h", max_age_s=0)
            ratings = ta.rating_series(bars)
            sc = scan(inst)
            # căn nến Yahoo theo máy quét: bỏ nến cuối rác (h == l, mẩu cuối tuần), rồi lấy nến trong 8 nến
            # cuối có close gần `close` của máy quét nhất
            cand = [i for i in range(len(bars) - 8, len(bars)) if bars[i].h > bars[i].l and ratings[i] is not None]
            idx = min(cand, key=lambda i: abs(bars[i].c - sc["close"]))
            r = ratings[idx]
        except Exception as e:  # báo thẳng lỗi, không bịa số
            rows.append((s, f"LỖI: {type(e).__name__}: {e}"))
            continue
        if r is None or sc["Recommend.All|60"] is None:
            rows.append((s, "không có điểm"))
            continue
        mine = (r.all, r.ma, r.other)
        theirs = (sc["Recommend.All|60"], sc["Recommend.MA|60"], sc["Recommend.Other|60"])
        b1, b2 = tv.bias_from_score(mine[0]), tv.bias_from_score(theirs[0])
        n += 1
        agree += b1 == b2
        rows.append((s, mine, theirs, b1, b2, bars[idx].t, len(bars) - 1 - idx))
    for row in rows:
        if len(row) == 2:
            print(row[0], row[1])
            continue
        s, m, t, b1, b2, bt_, back = row
        print(f"{s}: bar_open={bt_} (lùi {back} nến) All {m[0]:+.3f} vs {t[0]:+.3f} (d {m[0]-t[0]:+.3f}) | "
              f"MA {m[1]:+.3f} vs {t[1]:+.3f} (d {m[1]-t[1]:+.3f}) | "
              f"Other {m[2]:+.3f} vs {t[2]:+.3f} (d {m[2]-t[2]:+.3f}) | bias {b1} vs {b2} {'KHỚP' if b1 == b2 else 'LỆCH'}")
    print(f"Khớp bias: {agree}/{n}")
    return 0 if n else 1


if __name__ == "__main__":
    sys.exit(main())
