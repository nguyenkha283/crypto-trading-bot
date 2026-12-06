# US-09 — Báo cáo kiểm thử (review Opus)

- **Nhánh:** `us-09` (review ở `fadec8d`, sửa sau review đến `d09a488`) · diff `origin/phase2...origin/us-09`
- **Ngày:** 2026-12-06 · agent review Opus, worktree riêng, chưa thấy quá trình code

## Kết luận: ĐẠT (không lỗi chặn; 4 việc nên sửa và ghi chú nhỏ đã xử lý sau review)

| AC | Kết luận | Bằng chứng |
|---|---|---|
| 1. Test không mạng, có lời giải, không nhìn trước | ĐẠT | Chạy với socket bị chặn: xanh, không tạo `data/`. Sau review thêm test chế độ full có 15m và test nến tín hiệu chạm SL bị bỏ qua; hai đột biến (nhìn trước M15, đường thoát gồm nến tín hiệu) giờ bị test bắt |
| 2. Dùng lại conclude, filter_levels, sl_offset/R:R, calc_lot | ĐẠT | `plan.rr_parts`/`rr_ok` dùng chung |
| 3. Chỉ module mạng được phép dùng mạng | ĐẠT | `tv.py`, `history.py`, `econ_calendar.py` |
| 4. pytest 3.10 + 3.12 | ĐẠT | Review: 248/248; sau sửa và hợp nhất US-14: 314/314 cả hai bản |
| 5. Báo cáo số thật | ĐẠT | Reviewer chạy lại 10 backtest trên đệm: khớp từng số |

## Kiểm độc lập của reviewer
- Không nhìn trước: dò tay 4 lệnh (H4 chỉ khối đã đóng, pivot ngày UTC trước, vào = close nến tín hiệu, thoát từ nến kế).
- Chỉ báo cài lại độc lập (RSI, ATR RMA, Stoch, MACD, CCI, ADX, Hull, VWMA, W%R, UO): lệch ≤ 1e-9; quy tắc mua/bán trùng `tradingview_ta` 3.3.0.
- **Độ tin của kết luận:** tin được ở dạng "quy tắc hiện tại không có kỳ vọng dương, không có bằng chứng lợi thế hướng". h4h1 gộp 5 mã: ròng −0,141 ± 0,033 R, **gộp chưa trừ spread +0,001 ± 0,038 R**, mức không-lợi-thế suy từ SL/TP của chính các lệnh −0,137 R. Phần âm chủ yếu là spread so với SL hẹp (spread/(rủi ro+spread): GOLD 0,05 … AUDUSD 0,245; 3/5 spread chưa đo). Sai lệch rating không đủ đảo dấu.

## Đã sửa sau review
1. `scripts/check_rating.py` căn nến Yahoo với máy quét (bỏ nến rác cuối tuần): khớp bias 3/5 → **4/5** (EURUSD lệch: flat vs down).
2. Thêm test đột biến (chế độ full có 15m, nến tín hiệu).
3. Báo cáo thêm phân tách gộp/ròng, độ nhạy spread, tính tái lập của Yahoo, khoảng nhảy khi GC=F chuyển hợp đồng.
4. `app/history.py` không ghi nến đang chạy vào đệm (có test).
5. DISCLAIMER cho NO_DATA ở chế độ chữ.

## Ghi chú còn lại (không sửa)
- h4h1 luôn thoát trên nến 1h (ảnh hưởng không đáng kể).
- Lệnh bán kích hoạt SL/TP theo bid (MT5 theo ask) → lệnh bán hơi lạc quan, chỉ làm kết luận âm thêm chắc.
- Stoch RSI, BBP có thể thiếu điều kiện xu hướng EMA50 so với mô tả công khai của TradingView (reviewer nhớ, chưa kiểm).
