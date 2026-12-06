# US-09 — Backtest quy tắc hiện tại (số thật, chạy 06/12/2026 trên cloud)

Lệnh: `python -m app.cli backtest --symbol <MÃ> --mode full|h4h1 --json` (nguồn: Yahoo chart API, tải 06/12; đệm CSV trong `data/cache/`, không commit).
Dữ liệu: 1h từ 19/02/2024 (GOLD `GC=F`: 16/07/2024) đến 04/12/2026; 15m từ 14/09/2026 (GOLD: 27/09/2026) đến 04/12/2026
(`range=60d` của Yahoo thực tế trả ~80 ngày). Số nến sau khi bỏ nến null: GC=F 13 746 (1h) / 4 460 (15m); EURUSD 17 264 / 5 587; GBPUSD 17 267 / 5 588; USDJPY 17 168 / 5 569; AUDUSD 17 334 / 5 599.

## Bảng kết quả (R = lãi/lỗ chia rủi ro 1 lệnh, đã trừ spread_ref)

| Mã | Chế độ | Khoảng | Lệnh | Thắng/Thua/Hết giờ | Tỉ lệ thắng | Thắng TB (R) | Hòa vốn | Kỳ vọng (R) | Thua liên tiếp | Sụt R | Equity cuối (USD) | Sụt TK | Bị loại |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| GOLD | full | 30/09–04/12/26 | 47 | 15/32/0 | 31,9% | 2,10 | 32,3% | **-0,012** | 9 | 12,5 | 947,51 | 17,3% | không |
| GOLD | h4h1 | 29/08/24–04/12/26 | 507 | 151/356/0 | 29,8% | 2,00 | 33,4% | **-0,107** | 16 | 75,6 | 822,06 | 18,8% | không |
| EURUSD | full | 17/09–04/12/26 | 25 (FEW_TRADES) | 8/17/0 | 32,0% | 1,93 | 34,2% | **-0,063** | 5 | 5,0 | 835,00 | 17,0% | không |
| EURUSD | h4h1 | 04/04/24–04/12/26 | 266 | 65/201/0 | 24,4% | 1,86 | 35,0% | **-0,302** | 14 | 85,0 | 802,00 | 19,8% | không |
| GBPUSD | full | 17/09–04/12/26 | 20 (FEW_TRADES) | 7/13/0 | 35,0% | 1,75 | 36,3% | **-0,036** | 4 | 4,0 | 860,15 | 14,8% | không |
| GBPUSD | h4h1 | 04/04/24–04/12/26 | 291 | 83/208/0 | 28,5% | 1,85 | 35,0% | **-0,186** | 18 | 67,3 | 812,53 | 19,8% | không |
| USDJPY | full | 17/09–04/12/26 | 35 | 11/24/0 | 31,4% | 1,93 | 34,2% | **-0,080** | 8 | 9,2 | 844,19 | 19,0% | không |
| USDJPY | h4h1 | 04/04/24–04/12/26 | 433 | 140/293/0 | 32,3% | 1,99 | 33,5% | **-0,034** | 13 | 62,4 | 1 912,56 | 19,9% | không |
| AUDUSD | full | 17/09–05/12/26 | 9 (FEW_TRADES) | 4/5/0 | 44,4% | 1,72 | 36,7% | **+0,210** | 2 | 2,3 | 1 023,96 | 11,0% | không |
| AUDUSD | h4h1 | 04/04/24–05/12/26 | 216 | 65/151/0 | 30,1% | 1,75 | 36,4% | **-0,174** | 10 | 50,2 | 932,75 | 19,8% | không |

"Hòa vốn" = 1/(1+thắng TB): tỉ lệ thắng cần có để kỳ vọng = 0 khi thua luôn là -1 R. Mọi ca "Hết giờ" = 0 (SL/TP luôn bị chạm trong 120 giờ).

Gộp 5 mã (trung bình có trọng số theo số lệnh; bảng GBPUSD h4h1 đã cập nhật sau khi `scripts/check_rating.py` tải lại dữ liệu 1h, xem Khả năng tái lập):
- `h4h1`: 1 713 lệnh, kỳ vọng **-0,141 R/lệnh**, sai số chuẩn 0,033 (độ lệch chuẩn thật của R từng lệnh / căn số lệnh).
- `full`: 136 lệnh, kỳ vọng **-0,028 R/lệnh**, sai số chuẩn xấp xỉ 0,119.

### Đọc mô phỏng tài khoản thi (equity 1 000 USD, lot = `risk.calc_lot` 25% biên, làm tròn xuống lot_step)
- **Không mã nào bị loại** (equity < 0,8 × đỉnh), nhưng đây là hệ quả của luật lot, không phải bằng chứng quy tắc an toàn: mỗi lệnh thua chỉ mất ≤ 25% biên còn lại nên biên co dần mà không về 0 (gần ~800 USD thì `calc_lot` từ chối `LOT_BELOW_MIN`). Cột `sim_skipped` trong JSON đếm các lệnh bị bỏ vì vậy (vd. EURUSD h4h1: 245/266). Tài khoản "kẹt" ở ~800 USD (sụt ~19,8%) là kết cục thường gặp ở chế độ h4h1.
- USDJPY h4h1 cuối 1 912 USD là may mắn theo đường đi (chuỗi thắng sớm khi lot còn lớn), không phải lợi thế: kỳ vọng của nó vẫn âm (-0,034 R).
- Equity chỉ đổi khi lệnh đóng (không tính lỗ thả nổi trong lệnh).

## Kiểm đối chiếu điểm rating (`python scripts/check_rating.py`, 06/12, Chủ nhật: thị trường đóng, cả hai bên ở giá đóng cửa thứ Sáu)
Lần đầu so nến 1h cuối cùng của Yahoo, nhưng các nến cuối là mẩu cuối tuần (h == l, mốc lệch) nên lệch giả: khớp bias chỉ 3/5. Đã sửa script: bỏ nến h == l và chọn, trong 8 nến cuối, nến có close gần `close` của máy quét nhất (cột "lùi" = số nến lùi lại từ nến cuối). Kết quả sau khi căn:

| Mã | Lùi | All (tự tính / TV / chênh) | MA (tự tính / TV) | Other (tự tính / TV) | bias tự tính / TV |
|---|---|---|---|---|---|
| GOLD | 4 | +0,297 / +0,445 / -0,148 | +0,867 / +0,800 | -0,273 / +0,091 | up / up: KHỚP |
| EURUSD | 5 | +0,006 / -0,112 / +0,119 | +0,286 / -0,133 | -0,273 / -0,091 | flat / down: LỆCH |
| GBPUSD | 1 | +0,026 / +0,067 / -0,041 | +0,143 / +0,133 | -0,091 / 0,000 | flat / flat: KHỚP |
| USDJPY | 1 | -0,234 / -0,224 / -0,010 | -0,286 / -0,267 | -0,182 / -0,182 | down / down: KHỚP |
| AUDUSD | 6 | -0,474 / -0,512 / +0,038 | -0,857 / -0,933 | -0,091 / -0,091 | down / down: KHỚP |

**Khớp bias: 4/5 (80%)** (trước khi căn: 3/5). Với 3 mã (GBPUSD, USDJPY, AUDUSD) điểm All lệch ≤ 0,04; GOLD và EURUSD còn lệch 0,12–0,15 (GOLD là `GC=F` hợp đồng tương lai, EURUSD chọn lùi 5 nến nên có thể căn nhầm nến vì cuối tuần giá đứng yên). Số 5 mẫu là ít; chỉ nên đọc là "đủ gần để kiểm tra quy tắc", không phải "trùng TV".
Điểm của TV đều là bội của 1/15 (MA) và 1/11 (dao động), xác nhận số chỉ báo mỗi nhóm đúng brief.
Chẩn đoán thêm (so giá trị chỉ báo thô, chạy tay một lần, không lưu thành script): RSI, Stoch, CCI, ADX, AO, Momentum, MACD, EMA/SMA 200, Hull MA 9, Ichimoku base tính ra sát giá TV (lệch do khác nguồn giá/nến Yahoo vs FX_IDC/TVC). Hai điểm khác biệt về quy tắc:
- `Rec.Ichimoku|60` của TV = 0 ở cả 5 mã, trong khi quy tắc theo brief ("base line so với close") cho ±1 ở nhiều mã: TV dùng quy tắc Ichimoku đầy đủ hơn mà thư viện `tradingview-ta` không có. Chưa sửa (brief chỉ định quy tắc đó); ảnh hưởng tối đa 1/15 = 0,067 điểm MA.
- Bull Bear Power: thư viện không có quy tắc; chọn chiều ngược xu hướng (mua khi BBP<0 và tăng, bán khi BBP>0 và giảm) vì khớp cột `Rec.BBPower|60` ở 5 mã. Quy tắc Stoch RSI, Williams %R, UO suy từ mô tả công khai; `Rec.*` của TV nhất quán với chúng ở 5 mã nhưng 5 mẫu là ít.
Hệ quả: backtest chạy trên bản **xấp xỉ** của điểm TV, không phải điểm TV thật.

## Lãi gộp (không spread) so với lãi ròng, và độ nhạy với spread
Tính lại trên cùng các lệnh `h4h1` (cache 06/12), R lãi gộp = thắng |tp-vào|/|vào-sl|, thua -1 (không trừ/cộng spread); sai số chuẩn = độ lệch chuẩn R / căn số lệnh. "Nền không lợi thế" = nếu giá đi ngẫu nhiên, xác suất chạm TP trước SL là d_sl/(d_sl+d_tp) theo đúng khoảng cách SL/TP của từng lệnh; kỳ vọng ròng tương ứng sau spread.

| Mã | Lệnh | Ròng (R) | Gộp (R) | Nền không lợi thế (ròng) | spread/(rủi ro+spread) TB | spread_ref | Đã đối chiếu |
|---|---|---|---|---|---|---|---|
| GOLD | 507 | -0,107 ± 0,062 | -0,055 ± 0,066 | -0,050 | 0,050 | 0,55 | có |
| EURUSD | 266 | -0,302 ± 0,076 | -0,141 ± 0,094 | -0,189 | 0,189 | 0,00019 | có |
| GBPUSD | 291 | -0,186 ± 0,076 | +0,030 ± 0,097 | -0,194 | 0,194 | 0,00023 | **chưa** |
| USDJPY | 433 | -0,034 ± 0,068 | +0,089 ± 0,077 | -0,116 | 0,116 | 0,020 | **chưa** |
| AUDUSD | 216 | -0,174 ± 0,086 | +0,091 ± 0,114 | -0,245 | 0,245 | 0,00023 | **chưa** |
| **Gộp** | 1 713 | **-0,141 ± 0,033** | **+0,001 ± 0,038** | **-0,137** | | | |

- Gộp: ròng -0,141 ± 0,033 R; gộp (không spread) +0,001 ± 0,038 R, tức không khác 0; nền không lợi thế -0,137 R so với thực tế -0,141 R: kết quả ròng gần như đúng bằng chi phí spread chống lại SL hẹp, không có dấu hiệu tín hiệu hướng tốt hơn hay tệ hơn ngẫu nhiên.
- Spread chiếm trung bình 5% rủi ro (GOLD) đến 25% (AUDUSD) của mẫu số R. SL hẹp (khoảng 0,5 ATR H1 + mức cản sát giá) làm spread nặng với forex.
- 3/5 spread (GBPUSD, USDJPY, AUDUSD) là ước lượng chưa đối chiếu với XM: các hàng này nhạy với giá trị đó. Kết luận gộp không đổi dấu nếu spread thật thấp hơn một chút, vì lãi gộp ≈ 0 chứ không dương.
- Lưu ý: lãi gộp ở đây tính trên cùng tập lệnh đã lọc bằng R:R ≥ 1,5 có spread (bộ lọc chọn lệnh phụ thuộc spread), nên không phải một lần chạy lại hoàn toàn với spread = 0.

## Khả năng tái lập
- Tải lại Yahoo trong cùng ngày có thể đổi số liệu: một lần tải lại trước đó cho AUDUSD 1h/h4h1 ra **-0,153 trên 217 lệnh** so với **-0,174 trên 216 lệnh** ở lần chạy dùng cho bảng này (do điều phối ghi nhận). Trong phiên này, `scripts/check_rating.py` tải lại 1h của 5 mã và chỉ GBPUSD h4h1 đổi (289 lệnh/-0,191 thành 291 lệnh/-0,186); một lần tải lại AUDUSD khác ngay sau đó cho lại đúng 216 lệnh/-0,174.
- Nghĩa là số liệu có độ nhiễu do nguồn dữ liệu cỡ ±0,02 R ở từng mã, nhỏ hơn sai số chuẩn nhưng không bằng 0. Đệm CSV (`data/cache/`, 6 giờ) giúp chạy lại cùng dữ liệu trong ngày nhưng không được commit; muốn tái lập hẳn cần lưu bản sao dữ liệu.

## Giới hạn
- GOLD dùng `GC=F` (hợp đồng tương lai COMEX), không phải giá giao ngay XAUUSD; có nhiều nến null bị bỏ; nến có mốc lệch phút (:59). Khi đổi hợp đồng (roll) giá nhảy một khoảng (gap) giữa hai hợp đồng mà giá giao ngay không có; chuỗi không được điều chỉnh, nên có thể sinh tín hiệu/SL/TP giả quanh ngày roll.
- Nguồn giá Yahoo ≠ nguồn TradingView (FX_IDC/TVC) ≠ giá XM; volume forex của Yahoo = 0 nên VWMA không có phiếu với forex (nhóm MA còn 14 chỉ báo).
- H4 gộp từ 1h theo mốc UTC 00/04/…/20, không theo mốc phiên của TradingView.
- M15 chỉ có ~80 ngày: chế độ `full` có ít lệnh (9 đến 47), không kết luận được; 3/5 mã dưới 30 lệnh hoặc sát ngưỡng.
- Không mô phỏng trượt giá, tin tức, gap qua SL (khớp đúng SL), swap; giá nến coi là bid; spread chỉ tính vào R bằng `spread_ref` (3 mã chưa đối chiếu). Nến chạm cả SL và TP tính thua (bảo thủ).
- Pivot ngày theo UTC (ngày < 8 nến 1h không dùng làm "ngày trước").
- Mô phỏng tài khoản bỏ lệnh khi `calc_lot` từ chối, không áp luật biên < 30% của `plan` (để thấy rủi ro bị loại).
- Quá khứ không bảo đảm tương lai; mẫu 2 năm, một chế độ thị trường.

## Kết luận thẳng
**Không có kỳ vọng dương, không có bằng chứng về lợi thế hướng; con số âm chủ yếu là spread chống lại SL hẹp.**
- Chế độ `h4h1` (1 713 lệnh, 2 năm): ròng -0,141 ± 0,033 R/lệnh (4/5 mã âm rõ, USDJPY gần 0); lãi gộp trước spread +0,001 ± 0,038 R, tức bằng 0; nền không lợi thế -0,137 R gần đúng bằng kết quả thực -0,141 R. Tỉ lệ thắng 24–32% thấp hơn mức hòa vốn 33–36%.
- Chế độ `full` (M15 có mặt): gộp -0,03 R trên 136 lệnh, sai số chuẩn xấp xỉ 0,12: không phân biệt được với 0; AUDUSD +0,21 R từ 9 lệnh là nhiễu. Mẫu 11 tuần, một chế độ thị trường.
- Với luật -20% và lot 25% biên, tài khoản thi không bị loại trong mô phỏng nhưng thường co về ~800 USD rồi kẹt ở lot tối thiểu: đó không phải điểm cộng.
- Điểm tái tạo chỉ khớp bias 4/5 với TV: đây là kiểm tra bản xấp xỉ của quy tắc. Không có dấu hiệu nào cho thấy sửa sai số đó sẽ tạo ra lợi thế hướng.
