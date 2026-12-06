# US-15: kết quả chạy thật `prob` cho 5 mã MVP

Ngày chạy: 06/12/2026. Lệnh: `uv run python -m app.cli prob --symbol <MÃ>` (không `--side`: cả hai chiều).
Dữ liệu: nến 1h Yahoo từ đệm `data/cache` (đệm do lần tải trước, nến cuối 04-05/12; dùng như đệm còn mới). Quy tắc: `config/strategy.yaml` hiện hành (baseline, `unproven`).

**Thống kê quá khứ, không phải dự báo.** Mọi số dưới đây là kết quả lệnh CLI in ra, chép nguyên.

Quy ước: biên độ đo bằng bội số ATR H1 lúc bắt đầu; mỗi giờ một cửa sổ nên các mẫu chồng lấn nhau (n lớn hơn số quan sát độc lập); phân vị nội suy tuyến tính;
tỷ lệ chạm TP = lệnh `tp` / n (hết giờ không tính là chạm TP); Wilson 95%; kỳ vọng = R ròng trung bình ± 1 SE.

## Biên độ giá (p50 / p80 / p95, bội ATR H1)

| Mã | Khoảng dữ liệu | Giờ tới | n | \|đóng cửa đổi\| | cao-thấp | tăng |
|---|---|---|---|---|---|---|
| GOLD (GC=F) | 2024-07-16 → 2026-12-04 | 4h | 12678 | 0.7 / 1.54 / 2.83 | 1.79 / 2.71 / 4.27 | 51.7% |
| GOLD | | 24h | 10615 | 2.0 / 4.14 / 7.26 | 4.73 / 6.79 / 9.82 | 53.3% |
| EURUSD | 2024-02-19 → 2026-12-04 | 4h | 16634 | 0.79 / 1.75 / 3.33 | 1.87 / 2.98 / 4.78 | 47.7% |
| EURUSD | | 24h | 13603 | 2.34 / 4.7 / 8.12 | 5.37 / 7.58 / 11.5 | 45.8% |
| GBPUSD | 2024-02-19 → 2026-12-04 | 4h | 16675 | 0.8 / 1.79 / 3.32 | 1.9 / 3.04 / 4.72 | 50.1% |
| GBPUSD | | 24h | 13671 | 2.44 / 4.97 / 8.28 | 5.47 / 7.75 / 11.15 | 49.8% |
| USDJPY | 2024-02-19 → 2026-12-04 | 4h | 16541 | 0.71 / 1.53 / 2.82 | 1.8 / 2.68 / 4.35 | 52.9% |
| USDJPY | | 24h | 13510 | 2.06 / 4.33 / 8.02 | 4.85 / 7.17 / 11.3 | 56.8% |
| AUDUSD | 2024-02-19 → 2026-12-05 | 4h | 16719 | 0.8 / 1.69 / 3.04 | 1.9 / 2.82 / 4.27 | 49.5% |
| AUDUSD | | 24h | 13746 | 2.24 / 4.46 / 7.19 | 5.17 / 7.22 / 10.0 | 48.9% |

## Biên độ ngày UTC (đơn vị giá, ~60 ngày lịch gần nhất, bỏ ngày < 8 nến)

| Mã | Số ngày | Trung vị | p80 | Hôm nay |
|---|---|---|---|---|
| GOLD | 41 | 84.7 | 129.9 | chưa có nến hôm nay (Chủ nhật) |
| EURUSD | 43 | 0.00555 | 0.0079 | chưa có nến hôm nay |
| GBPUSD | 43 | 0.00618 | 0.00916 | chưa có nến hôm nay |
| USDJPY | 43 | 0.752 | 1.07 | chưa có nến hôm nay |
| AUDUSD | 43 | 0.00441 | 0.00643 | chưa có nến hôm nay |

## Tín hiệu của quy tắc hiện hành (backtest h4h1, cả hai chiều)

| Mã | n lệnh | Chạm TP trước SL | Wilson 95% | Kỳ vọng R ± 1 SE | edge_status |
|---|---|---|---|---|---|
| GOLD | 507 | 29,8% | 26,0-33,9% | -0,107 ± 0,062 | unproven |
| EURUSD | 266 | 24,4% | 19,7-29,9% | -0,302 ± 0,076 | unproven |
| GBPUSD | 291 | 28,5% | 23,6-34,0% | -0,186 ± 0,076 | unproven |
| USDJPY | 433 | 32,3% | 28,1-36,9% | -0,034 ± 0,068 | unproven |
| AUDUSD | 216 | 30,1% | 24,4-36,5% | -0,174 ± 0,086 | unproven |

Cả 5 mã đều đủ >= 30 lệnh (không `FEW_TRADES`). Kỳ vọng đều không dương: quy tắc hiện hành vẫn **chưa chứng minh có lợi thế** (khớp US-09/US-10).
Đây là thống kê quá khứ của quy tắc, không phải xác suất thắng của một lệnh cụ thể sắp đặt.

## Ghi chú kỹ thuật

- Cửa sổ biên độ chấp nhận khoảng thủng <= 2 giờ giữa hai nến liên tiếp (nghỉ 1 giờ mỗi ngày của hợp đồng tương lai GC=F), bỏ cuối tuần. Lúc đầu quy tắc "liền nhau tuyệt đối" làm 24h của GOLD chỉ còn 184 mẫu nên đã nới như vậy.
- Biên độ ngày của GOLD tính trên hợp đồng tương lai COMEX, xấp xỉ giá giao ngay; ngày < 8 nến 1h (mẩu Chủ nhật) bị bỏ, nên thường 41-43 ngày trong 60 ngày lịch.
- `plan` chỉ đọc đệm (không mạng): đệm vắng thì `history: null` và cảnh báo `HISTORY_UNAVAILABLE`. `prob` mới là lệnh tải và lưu đệm.
