# Phase 2: báo cáo xây dựng (autopilot, xong 06/12/2026)

Nhánh `phase2`. `main` chỉ nhận một sửa lỗi MVP (`--help` bị lỗi do ký tự `%`), đã gộp ngược vào `phase2`.
Phase 2 **chưa gộp vào `main`**: chờ bạn trải nghiệm.

## Kết quả kiểm thử cuối
- `pytest -q` trên `phase2`: **623 passed** trên Python 3.10 và 3.12, chạy cả khi có và khi không có `data/cache` thật.
- GitHub Actions hết phút, nên cổng kiểm là pytest chạy trong phiên.
- Mỗi story qua một vòng review bằng Opus (riêng US-16 do điều phối tự kiểm vì thay đổi nhỏ). Các lỗi phải sửa đều đã sửa trước khi gộp.

## Các story (PR vào `phase2`)
| Story | PR | Nội dung | Ghi chú review |
|---|---|---|---|
| US-14 | #7 | Lịch kinh tế ForexFactory; `plan` chặn ±15 phút quanh tin High (`NEWS_BLACKOUT`), cảnh báo `NEWS_SOON`/`HOLIDAY`/`NEWS_UNKNOWN` | |
| US-09 | #8 | Nến lịch sử Yahoo, chỉ báo TA, backtest quy tắc hiện tại | Kết luận: không có lợi thế |
| US-10 | #9 | `config/strategy.yaml`, walk-forward 48 biến thể | Không biến thể nào qua cổng ngoài mẫu |
| US-01 | #10 | 17 mã, `scan`, giờ thị trường theo lớp tài sản, kiểm độ mới của nến | GER40 đổi sang CFD; giờ nghỉ của dầu/chỉ số/kim loại |
| US-15 | #12 | `prob`: biên độ giá, biên độ ngày, tỷ lệ chạm TP trước SL (Wilson 95%) | Số liệu tính lại độc lập, khớp |
| US-11 | #11 | Danh mục lệnh ghi tay `pos-open/close/sl/list`; `plan` tự lấy rủi ro mở | Rủi ro mở = max(từ giá vào, từ giá hiện tại) tới SL |
| US-16 | #13 | Mục "Bối cảnh tin tức" trong skill (WebSearch, mỗi ý có nguồn) | |
| US-17 | #14 | `pos-advice`: gợi ý giữ/đóng/dời SL theo `config/exit_rules.yaml`; backtest quy tắc thoát | Cả hai quy tắc kiểm được đều `unproven` |
| US-18 | #15 | Bot Telegram long polling, `scripts/check_sources.py`, hướng dẫn Oracle | Mỗi lệnh chạy tối đa một lần khi gửi tin lỗi |

## Điều quan trọng nhất: bot chưa có lợi thế
- **Backtest US-09** (5 mã, 1.713 lệnh): kỳ vọng ròng −0,141 R. Trước spread kỳ vọng ≈ 0. Khoản lỗ đến từ spread so với SL hẹp.
- **Walk-forward US-10:** 48 biến thể, không biến thể nào đạt cùng lúc: ≥30 lệnh ngoài mẫu, kỳ vọng > 0 và kỳ vọng − 1 SE > 0.
- **Thống kê US-15:** cả 5 mã MVP có kỳ vọng âm. Ví dụ GOLD: 507 lệnh, chạm TP trước SL 29,8%, kỳ vọng −0,107 R ± 0,062. EURUSD: 266 lệnh, 24,4%, −0,302 R ± 0,076.
- **Quy tắc thoát US-17:**
  - TREND_REVERSED chỉ tác động 5 lệnh ngoài mẫu.
  - PROFIT_LOCK cho kết quả âm.
  - Cả hai là `unproven`.

Vì vậy mọi khuyến nghị đều ghi `edge_status: unproven`. Hãy dùng bot để giữ kỷ luật: lot an toàn, tránh tin mạnh, không để lệnh không SL, nhắc dời SL.
Đừng coi bot là nguồn tín hiệu thắng.

## Mã nào tính lot được
- **Tính lot được** (đã đối chiếu Specification thật): GOLD, EURUSD, GBPUSD, USDJPY, AUDUSD.
- **Phân tích/quét được nhưng `risk`/`plan` từ chối `SPEC_UNVERIFIED`:** USDCAD, USDCHF, NZDUSD, SILVER, OIL, US30, GER40, BTCUSD.
  Gửi ảnh Specification trên app XM để mở tính lot.
- **Chỉ quét trong `scan`:** EURGBP, EURJPY, GBPJPY, AUDJPY (mã chéo).
- **Chưa có:** US500 và US100, vì không tìm được nguồn TradingView thời gian thực.

## Hướng dẫn trải nghiệm

### A. Trên Windows, qua Claude Code
Cài đặt như README phần "Dùng trên Windows", rồi chạy:
```
git fetch origin
git checkout phase2
uv pip install -r requirements.txt
```
Mở Claude Code tại thư mục repo và hỏi thử:
- "khuyến nghị hôm nay": chạy `scan` 17 mã.
- "phân tích GOLD": dữ liệu TradingView, tin sắp ra, thống kê quá khứ, bối cảnh tin tức có nguồn.
- "kế hoạch EURUSD, equity 1040, đỉnh 1060, giá XM <giá bán trên app>": tính lot, R:R, chặn khi sắp có tin.
- "ghi lệnh GOLD buy 0.044 vào 3790 SL 3780 TP 3815", rồi "danh mục", rồi "nên đóng lệnh không".
- "xác suất GOLD", "tin tức EURUSD".

Chạy thẳng bằng CLI: `uv run python -m app.cli --help`. Thử vào ngày thường khi thị trường mở. Cuối tuần, `scan` sẽ loại hầu hết các mã vì `MARKET_CLOSED`.

### B. Bot Telegram trên Oracle (việc tay của bạn)
Làm theo `deploy/README-oracle.md`:
1. Tạo bot với BotFather.
2. Lấy chat_id qua `@userinfobot`.
3. Tạo `.env` (chmod 600).
4. **Chạy `check_sources.py` trước.**
5. Chạy `bash deploy/install.sh`.
6. Nhắn `/help` cho bot.

Chi phí 0 đồng.

## Việc tay còn lại
1. **MVP:** gửi ảnh bid/ask GBPUSD, USDJPY, AUDUSD khi thị trường mở (thứ Hai). Phần này làm trên `main` trước bước thử 3.1.
2. **Telegram:** token BotFather, chat_id, triển khai lên Oracle (mục B).
3. **Nguồn dữ liệu:** chạy `check_sources.py` trên Oracle. Từ máy cloud của Claude, ForexFactory trả HTTP 429. Nếu Oracle cũng bị chặn, lịch tin sẽ báo "không kiểm được lịch tin" (`NEWS_UNKNOWN`), không im lặng.
4. **Lot cho mã mới:** ảnh Specification các mã muốn tính lot.
5. **Gộp vào `main`:** sau khi bạn trải nghiệm xong, bảo Claude gộp `phase2` vào `main`. Workflow deploy tự động chỉ theo `main`, xem lưu ý ở mục 10 của `deploy/README-oracle.md`.

## Giới hạn đã biết
- Giờ thị trường tính theo giờ mùa đông. Giờ hè chưa xử lý: đến tháng 3/2027 cần cập nhật.
- Lịch kinh tế chỉ có tuần hiện tại (nguồn không có tuần sau).
- Dữ liệu lịch sử lấy từ Yahoo:
  - GOLD dùng `GC=F` (hợp đồng tương lai), không phải giá giao ngay.
  - GER40 lấy lịch sử từ `^GDAXI` (chỉ số tiền mặt), khác với CFD dùng khi phân tích.
- Giá dùng để tính lãi/lỗ thả nổi là giá TradingView, không phải giá XM, nên có thể lệch bằng spread.
- Phần tin tức chữ chỉ có khi hỏi qua Claude Code. Telegram chỉ gửi tiêu đề lịch kinh tế. Hôm thử (Chủ nhật), không có bài nào trong 24 giờ.
- Tệp danh mục không có khóa ghi: không chạy hai tiến trình ghi cùng lúc. Bot Telegram và CLI trên cùng một máy cùng ghi được, nhưng nên tránh thao tác đồng thời.
