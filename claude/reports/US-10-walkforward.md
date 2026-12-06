# US-10 - Walk-forward cải tiến quy tắc (số thật, chạy 06/12/2026)

Lệnh: `python -m app.cli walkforward --json` (5 mã GOLD, EURUSD, GBPUSD, USDJPY, AUDUSD; chế độ `h4h1`; nến 1h Yahoo trong đệm CSV `data/cache/`,
KHÔNG cùng dữ liệu với báo cáo US-09: đệm nay chạy tới 05/12/2026 nên nến tới 05/12/2026; đối chứng ra 1 713 lệnh h4h1 gộp = 1103 + 608 + 2 vắt qua mốc, khớp bảng gộp của báo cáo US-09 (1 713), còn brief US-10 ghi 1 711 từ lần tải trước đó). Mã nguồn: `app/strategy.py`, `app/walkforward.py`, `config/strategy.yaml`.

## Cách làm (đúng brief)
- Lưới CỐ ĐỊNH 48 biến thể (tập con của lưới 72 trong brief, ghi trong `walkforward.build_grid`): 36 biến thể `min_rr` 1,5 =
  `bias_threshold` {0,1; 0,3; 0,5} x `sl_atr_mult` {0,5; 1,0; 1,5} x `min_sl_spread_ratio` {0; 5} x `sessions_utc` {mọi giờ; [[7,17]]}
  và 12 biến thể `min_rr` 2,0 (chỉ `bias_threshold` 0,1). Biến thể số 1 = quy tắc gốc (đối chứng).
- Chia theo thời gian, không xáo trộn: mốc chia **2025-12-30T00:00Z** = 2/3 khoảng của HỢP các khoảng dữ liệu của 5 mã, từ đầu sớm nhất đến cuối muộn nhất (2024-02-19T00:00Z đến 2026-12-05T00:59Z).
  Lệnh vào trước mốc và đóng trước mốc = phần CHỌN; lệnh vào từ mốc = phần KIỂM; lệnh vắt qua mốc bị bỏ khỏi cả hai
  (đối chứng: 2 lệnh; tối đa 2 lệnh ở mỗi biến thể). Gộp 5 mã (trung bình theo lệnh, SE = độ lệch chuẩn R từng lệnh / căn n).
- Chọn: kỳ vọng ròng TRONG MẪU cao nhất với >= 100 lệnh trong mẫu. Chấp nhận chỉ khi NGOÀI mẫu: >= 30 lệnh và kỳ vọng ròng > 0 và kỳ vọng - 1 SE > 0.
- Test AC1: đổi hẳn giá phần kiểm không đổi một con số nào của phần chọn, cũng không đổi biến thể được chọn (`tests/test_walkforward.py`).

## Kết luận thẳng
**Không chấp nhận biến thể nào. Giữ quy tắc mặc định, `edge_status: unproven` ("chưa chứng minh có lợi thế").** `config/strategy.yaml` không đổi quy tắc.
- Biến thể được chọn (kỳ vọng trong mẫu cao nhất, >= 100 lệnh): `wf-b0.1-sl0.5-sp5-all-rr2.0`: trong mẫu 321 lệnh, -0.020 R;
  **ngoài mẫu 157 lệnh, -0.130 R +- 0.122** (gộp -0.067 R): kỳ vọng ròng âm nên bị loại.
  Ngay trong mẫu nó đã âm (-0.020 R): không có biến thể nào dương trong mẫu với >= 100 lệnh.
- Quy tắc gốc (đối chứng): trong mẫu 1103 lệnh -0.157 R; ngoài mẫu 608 lệnh -0.112 R +- 0.055
  (gộp, trước spread: +0.034 R): vẫn âm ngoài mẫu, khớp với kết luận US-09 (tín hiệu hướng ~ 0, spread ăn hết).
- **12/48 biến thể dương ngoài mẫu**, nhưng chỉ 4 biến thể dương có >= 30 lệnh ngoài mẫu; 24 biến thể không có lệnh nào ngoài mẫu
  (SL rộng làm R:R >= 1,5 gần như không thỏa trong 2 x ATR, nên không ra lệnh). 2 biến thể qua cổng ngoài mẫu **nếu xét riêng lẻ**: `wf-b0.1-sl1.0-sp0-all-rr1.5`, `wf-b0.1-sl1.0-sp5-all-rr1.5`
  (ngoài mẫu 50 lệnh +0.264 R +- 0.188, 50 lệnh +0.264 R +- 0.188).
  Hai biến thể này **không được chọn**: trong mẫu chỉ 84 lệnh (< 100) và kỳ vọng trong mẫu âm (-0.102 R). Chọn chúng sau khi đã xem phần kiểm là nhìn trước
  (chọn trong 48 biến thể theo kết quả ngoài mẫu); với 48 lần thử, vài biến thể dương nhỏ là điều ngẫu nhiên cũng tạo ra, và hai biến thể này thực chất là cùng một tập lệnh
  (`min_sl_spread_ratio` 5 không lọc thêm khi SL đã 1,0 ATR). Không có bằng chứng để đổi quy tắc. Nếu muốn theo hướng SL 1,0 ATR, cần dữ liệu mới (kiểm tiếp về sau) chứ không dùng lại phần kiểm này.
- Chỉ 13/48 biến thể có >= 100 lệnh trong mẫu và **không biến thể nào trong số đó dương trong mẫu** (tốt nhất: biến thể được chọn).

## Bảng đủ 48 biến thể (R = lãi/lỗ chia rủi ro, đã trừ spread_ref; "gộp" = trước spread)
Cột: bias = ngưỡng bias; SL = sl_atr_mult; tỉ lệ = min_sl_spread_ratio; phiên = sessions_utc (UTC); RR = min_rr. TM = trong mẫu, NM = ngoài mẫu; "NM - SE" = kỳ vọng ngoài mẫu trừ 1 SE.

| # | bias | SL | tỉ lệ | phiên | RR | TM lệnh | TM kỳ vọng | TM gộp | NM lệnh | NM kỳ vọng | NM SE | NM - SE | NM gộp | cổng NM |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.1 | 0.5 | 0 | mọi giờ | 1.5 | 1103 | -0.157 | -0.019 | 608 | -0.112 | 0.055 | -0.168 | +0.034 |  đối chứng |
| 2 | 0.1 | 0.5 | 0 | 7-17 | 1.5 | 561 | -0.251 | -0.119 | 308 | -0.171 | 0.076 | -0.247 | -0.028 |   |
| 3 | 0.1 | 0.5 | 5 | mọi giờ | 1.5 | 732 | -0.090 | +0.007 | 369 | -0.096 | 0.072 | -0.168 | -0.025 |   |
| 4 | 0.1 | 0.5 | 5 | 7-17 | 1.5 | 367 | -0.259 | -0.180 | 184 | -0.192 | 0.100 | -0.291 | -0.131 |   |
| 5 | 0.1 | 1 | 0 | mọi giờ | 1.5 | 84 | -0.102 | -0.045 | 50 | +0.264 | 0.188 | +0.076 | +0.301 | ĐẠT  |
| 6 | 0.1 | 1 | 0 | 7-17 | 1.5 | 37 | -0.234 | -0.183 | 26 | +0.109 | 0.259 | -0.150 | +0.138 |   |
| 7 | 0.1 | 1 | 5 | mọi giờ | 1.5 | 84 | -0.102 | -0.045 | 50 | +0.264 | 0.188 | +0.076 | +0.301 | ĐẠT  |
| 8 | 0.1 | 1 | 5 | 7-17 | 1.5 | 37 | -0.234 | -0.183 | 26 | +0.109 | 0.259 | -0.150 | +0.138 |   |
| 9 | 0.1 | 1.5 | 0 | mọi giờ | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 10 | 0.1 | 1.5 | 0 | 7-17 | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 11 | 0.1 | 1.5 | 5 | mọi giờ | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 12 | 0.1 | 1.5 | 5 | 7-17 | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 13 | 0.3 | 0.5 | 0 | mọi giờ | 1.5 | 692 | -0.137 | +0.005 | 367 | -0.091 | 0.072 | -0.162 | +0.051 |   |
| 14 | 0.3 | 0.5 | 0 | 7-17 | 1.5 | 342 | -0.240 | -0.104 | 190 | -0.151 | 0.097 | -0.247 | -0.008 |   |
| 15 | 0.3 | 0.5 | 5 | mọi giờ | 1.5 | 459 | -0.094 | +0.003 | 228 | -0.082 | 0.092 | -0.174 | -0.015 |   |
| 16 | 0.3 | 0.5 | 5 | 7-17 | 1.5 | 222 | -0.278 | -0.201 | 112 | -0.165 | 0.128 | -0.293 | -0.112 |   |
| 17 | 0.3 | 1 | 0 | mọi giờ | 1.5 | 50 | -0.061 | +0.003 | 23 | +0.130 | 0.275 | -0.145 | +0.161 |   |
| 18 | 0.3 | 1 | 0 | 7-17 | 1.5 | 26 | -0.306 | -0.259 | 12 | +0.087 | 0.388 | -0.301 | +0.114 |   |
| 19 | 0.3 | 1 | 5 | mọi giờ | 1.5 | 50 | -0.061 | +0.003 | 23 | +0.130 | 0.275 | -0.145 | +0.161 |   |
| 20 | 0.3 | 1 | 5 | 7-17 | 1.5 | 26 | -0.306 | -0.259 | 12 | +0.087 | 0.388 | -0.301 | +0.114 |   |
| 21 | 0.3 | 1.5 | 0 | mọi giờ | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 22 | 0.3 | 1.5 | 0 | 7-17 | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 23 | 0.3 | 1.5 | 5 | mọi giờ | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 24 | 0.3 | 1.5 | 5 | 7-17 | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 25 | 0.5 | 0.5 | 0 | mọi giờ | 1.5 | 109 | -0.057 | +0.066 | 42 | +0.164 | 0.223 | -0.059 | +0.353 |   |
| 26 | 0.5 | 0.5 | 0 | 7-17 | 1.5 | 64 | -0.186 | -0.069 | 30 | +0.135 | 0.260 | -0.125 | +0.309 |   |
| 27 | 0.5 | 0.5 | 5 | mọi giờ | 1.5 | 79 | +0.069 | +0.177 | 26 | +0.083 | 0.275 | -0.193 | +0.171 |   |
| 28 | 0.5 | 0.5 | 5 | 7-17 | 1.5 | 45 | -0.178 | -0.102 | 18 | +0.119 | 0.342 | -0.224 | +0.213 |   |
| 29 | 0.5 | 1 | 0 | mọi giờ | 1.5 | 11 | -0.533 | -0.498 | 0 | - | - | - | - |   |
| 30 | 0.5 | 1 | 0 | 7-17 | 1.5 | 4 | -0.354 | -0.301 | 0 | - | - | - | - |   |
| 31 | 0.5 | 1 | 5 | mọi giờ | 1.5 | 11 | -0.533 | -0.498 | 0 | - | - | - | - |   |
| 32 | 0.5 | 1 | 5 | 7-17 | 1.5 | 4 | -0.354 | -0.301 | 0 | - | - | - | - |   |
| 33 | 0.5 | 1.5 | 0 | mọi giờ | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 34 | 0.5 | 1.5 | 0 | 7-17 | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 35 | 0.5 | 1.5 | 5 | mọi giờ | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 36 | 0.5 | 1.5 | 5 | 7-17 | 1.5 | 0 | - | - | 0 | - | - | - | - |   |
| 37 | 0.1 | 0.5 | 0 | mọi giờ | 2 | 450 | -0.094 | +0.038 | 246 | -0.169 | 0.094 | -0.263 | -0.048 |   |
| 38 | 0.1 | 0.5 | 0 | 7-17 | 2 | 203 | -0.233 | -0.127 | 103 | -0.347 | 0.137 | -0.484 | -0.261 |   |
| 39 | 0.1 | 0.5 | 5 | mọi giờ | 2 | 321 | -0.020 | +0.085 | 157 | -0.130 | 0.122 | -0.252 | -0.067 |  chọn |
| 40 | 0.1 | 0.5 | 5 | 7-17 | 2 | 152 | -0.208 | -0.127 | 68 | -0.290 | 0.180 | -0.470 | -0.248 |   |
| 41 | 0.1 | 1 | 0 | mọi giờ | 2 | 0 | - | - | 0 | - | - | - | - |   |
| 42 | 0.1 | 1 | 0 | 7-17 | 2 | 0 | - | - | 0 | - | - | - | - |   |
| 43 | 0.1 | 1 | 5 | mọi giờ | 2 | 0 | - | - | 0 | - | - | - | - |   |
| 44 | 0.1 | 1 | 5 | 7-17 | 2 | 0 | - | - | 0 | - | - | - | - |   |
| 45 | 0.1 | 1.5 | 0 | mọi giờ | 2 | 0 | - | - | 0 | - | - | - | - |   |
| 46 | 0.1 | 1.5 | 0 | 7-17 | 2 | 0 | - | - | 0 | - | - | - | - |   |
| 47 | 0.1 | 1.5 | 5 | mọi giờ | 2 | 0 | - | - | 0 | - | - | - | - |   |
| 48 | 0.1 | 1.5 | 5 | 7-17 | 2 | 0 | - | - | 0 | - | - | - | - |   |

## Đọc kết quả
- Với SL 0,5 ATR và `bias_threshold` 0,1 hoặc 0,3 (nhóm có hàng trăm lệnh), mọi biến thể đều âm cả trong mẫu lẫn ngoài mẫu: lọc phiên 7-17 UTC làm kết quả TỆ hơn ở cả hai phần, `min_sl_spread_ratio` 5 làm tốt lên chút nhưng vẫn âm.
- Các biến thể dương ngoài mẫu đều là biến thể ít lệnh (SL 1,0 ATR hoặc bias 0,3 / 0,5, chỉ 12 đến 50 lệnh ngoài mẫu), SE lớn (0,19 đến 0,39 R); trong mẫu cũng ít lệnh và hầu hết âm (duy nhất `wf-b0.5-sl0.5-sp5-all-rr1.5` dương trong mẫu: +0,069 R trên 79 lệnh, < 100 nên không đủ điều kiện chọn): dấu hiệu nhiễu, không phải lợi thế ổn định. Nhiều hàng dương là cùng một tập lệnh (vd. `min_sl_spread_ratio` 0 và 5 trùng nhau khi SL 1,0 ATR), nên 12 không phải 12 bằng chứng độc lập.
- Biến thể SL 1,5 ATR (và SL 1,0 ATR với `min_rr` 2,0) không ra lệnh nào: SL rộng làm R:R >= 1,5 không thỏa khi mọi mức TP bị giới hạn trong 2 x ATR H1.
- Đối chứng: lãi gộp ~ 0 (-0.019 R trong mẫu, +0.034 R ngoài mẫu) và ròng âm: lặp lại phát hiện US-09 (spread chống lại SL hẹp), và SL rộng hơn trong lưới này không sửa được vì cấu trúc mức cản bị giới hạn 2 x ATR.

## Giới hạn
- Chọn trong 48 biến thể: kết quả ngoài mẫu của biến thể tốt nhất trong số nhiều biến thể dễ là may mắn; vì vậy cổng chấp nhận yêu cầu kỳ vọng - 1 SE > 0 (chưa hiệu chỉnh cho số lần thử). Một lần chia thời gian duy nhất, một chế độ thị trường (~2,8 năm, phần kiểm ~11 tháng).
- Spread 3/5 mã (GBPUSD, USDJPY, AUDUSD) là ước lượng chưa đối chiếu XM (xem US-09): kết quả ròng nhạy với chúng.
- Yahoo ≠ nguồn TradingView ≠ giá XM; điểm rating tái tạo chỉ khớp bias 4/5 với TV (US-09); GOLD dùng hợp đồng tương lai `GC=F` (bắt đầu 07/2024).
- Lệnh gộp 5 mã tương quan (EURUSD, GBPUSD, AUDUSD cùng chiều USD) nên SE (tính như lệnh độc lập) có thể quá lạc quan.
- Chỉ chế độ `h4h1` (không M15); không thử `require_m15`, `symbols_enabled` (chọn mã sau khi thấy kết quả theo mã sẽ là khớp quá).
- Mọi tham số mới (`strategy.yaml`) mặc định đúng quy tắc gốc: backtest US-09 trên cùng đệm cho số liệu y hệt từng byte (10 lần chạy: 5 mã x 2 chế độ).
