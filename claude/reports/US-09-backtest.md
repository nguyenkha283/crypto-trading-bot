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
| GBPUSD | h4h1 | 04/04/24–04/12/26 | 289 | 82/207/0 | 28,4% | 1,85 | 35,1% | **-0,191** | 18 | 68,2 | 812,52 | 19,8% | không |
| USDJPY | full | 17/09–04/12/26 | 35 | 11/24/0 | 31,4% | 1,93 | 34,2% | **-0,080** | 8 | 9,2 | 844,19 | 19,0% | không |
| USDJPY | h4h1 | 04/04/24–04/12/26 | 433 | 140/293/0 | 32,3% | 1,99 | 33,5% | **-0,034** | 13 | 62,4 | 1 912,56 | 19,9% | không |
| AUDUSD | full | 17/09–05/12/26 | 9 (FEW_TRADES) | 4/5/0 | 44,4% | 1,72 | 36,7% | **+0,210** | 2 | 2,3 | 1 023,96 | 11,0% | không |
| AUDUSD | h4h1 | 04/04/24–05/12/26 | 216 | 65/151/0 | 30,1% | 1,75 | 36,4% | **-0,174** | 10 | 50,2 | 932,75 | 19,8% | không |

"Hòa vốn" = 1/(1+thắng TB): tỉ lệ thắng cần có để kỳ vọng = 0 khi thua luôn là -1 R. Mọi ca "Hết giờ" = 0 (SL/TP luôn bị chạm trong 120 giờ).

Gộp 5 mã (trung bình có trọng số theo số lệnh, tính từ bảng trên):
- `h4h1`: 1 711 lệnh, kỳ vọng **-0,141 R/lệnh**, sai số chuẩn xấp xỉ 0,032 (ước lượng từ tỉ lệ thắng và thắng TB, vì không có độ lệch chuẩn thật trong đầu ra).
- `full`: 136 lệnh, kỳ vọng **-0,028 R/lệnh**, sai số chuẩn xấp xỉ 0,119.

### Đọc mô phỏng tài khoản thi (equity 1 000 USD, lot = `risk.calc_lot` 25% biên, làm tròn xuống lot_step)
- **Không mã nào bị loại** (equity < 0,8 × đỉnh), nhưng đây là hệ quả của luật lot, không phải bằng chứng quy tắc an toàn: mỗi lệnh thua chỉ mất ≤ 25% biên còn lại nên biên co dần mà không về 0 (gần ~800 USD thì `calc_lot` từ chối `LOT_BELOW_MIN`). Cột `sim_skipped` trong JSON đếm các lệnh bị bỏ vì vậy (vd. EURUSD h4h1: 245/266). Tài khoản "kẹt" ở ~800 USD (sụt ~19,8%) là kết cục thường gặp ở chế độ h4h1.
- USDJPY h4h1 cuối 1 912 USD là may mắn theo đường đi (chuỗi thắng sớm khi lot còn lớn), không phải lợi thế: kỳ vọng của nó vẫn âm (-0,034 R).
- Equity chỉ đổi khi lệnh đóng (không tính lỗ thả nổi trong lệnh).

## Kiểm đối chiếu điểm rating (`python scripts/check_rating.py`, 06/12 ~09:45 UTC, Chủ nhật: thị trường đóng, cả hai bên ở giá đóng cửa thứ Sáu)
Điểm tái tạo trên nến 1h đã đóng gần nhất (Yahoo) so với `Recommend.*|60` của máy quét:

| Mã | All (tự tính / TV / chênh) | MA | Other | bias tự tính / TV |
|---|---|---|---|---|
| GOLD | +0,479 / +0,445 / +0,033 | +0,867 / +0,800 | +0,091 / +0,091 | up / up: KHỚP |
| EURUSD | +0,045 / -0,112 / +0,158 | 0,000 / -0,133 | +0,091 / -0,091 | flat / down: LỆCH |
| GBPUSD | +0,097 / +0,067 / +0,031 | +0,286 / +0,133 | -0,091 / 0,000 | flat / flat: KHỚP |
| USDJPY | +0,045 / -0,224 / +0,270 | 0,000 / -0,267 | +0,091 / -0,182 | flat / down: LỆCH |
| AUDUSD | -0,221 / -0,512 / +0,291 | -0,714 / -0,933 | +0,273 / -0,091 | down / down: KHỚP |

**Khớp bias: 3/5 (60%)**. Điểm tự tính cao hơn TV ở 4/5 mã (chênh +0,03 đến +0,29), thiên về trung lập/tăng. Các con số của TV đều là bội của 1/15 (MA) và 1/11 (dao động), xác nhận số chỉ báo mỗi nhóm đúng như brief.
Chẩn đoán thêm (so giá trị chỉ báo thô, chạy tay một lần, không lưu thành script): RSI, Stoch, CCI, ADX, AO, Momentum, MACD, EMA/SMA 200, Hull MA 9, Ichimoku base tính ra sát giá TV (lệch do khác nguồn giá/nến Yahoo vs FX_IDC/TVC). Hai điểm khác biệt về quy tắc:
- `Rec.Ichimoku|60` của TV = 0 ở cả 5 mã, trong khi quy tắc theo brief ("base line so với close") cho ±1 ở nhiều mã: TV dùng quy tắc Ichimoku đầy đủ hơn mà thư viện `tradingview-ta` không có. Chưa sửa (brief chỉ định quy tắc đó); ảnh hưởng tối đa 1/15 = 0,067 điểm MA.
- Bull Bear Power: thư viện không có quy tắc; đã chọn chiều ngược xu hướng (mua khi BBP<0 và tăng, bán khi BBP>0 và giảm) vì khớp cột `Rec.BBPower|60` ở cả 5 mã; chiều ban đầu tôi đoán (theo xu hướng) lệch ở EURUSD. Quy tắc Stoch RSI, Williams %R, UO suy từ mô tả công khai; `Rec.*` của TV nhất quán với chúng ở 5 mã nhưng 5 mẫu là ít.
Không khớp hoàn toàn là điều đã dự kiến (khác nguồn giá, khác mốc nến, máy quét tính trên nến đang chạy). Hệ quả: backtest chạy trên bản **xấp xỉ** của điểm TV, không phải điểm TV thật; điểm tái tạo có xu hướng lệch lên so với TV.

## Giới hạn
- GOLD dùng `GC=F` (hợp đồng tương lai COMEX), không phải giá giao ngay XAUUSD; có nhiều nến null bị bỏ; nến có mốc lệch phút (:59).
- Nguồn giá Yahoo ≠ nguồn TradingView (FX_IDC/TVC) ≠ giá XM; volume forex của Yahoo = 0 nên VWMA không có phiếu với forex (nhóm MA còn 14 chỉ báo).
- H4 gộp từ 1h theo mốc UTC 00/04/…/20, không theo mốc phiên của TradingView.
- M15 chỉ có ~80 ngày: chế độ `full` có ít lệnh (9 đến 47), không kết luận được; 3/5 mã dưới 30 lệnh hoặc sát ngưỡng.
- Không mô phỏng trượt giá, tin tức, gap qua SL (khớp đúng SL), swap; giá nến coi là bid; spread chỉ tính vào R bằng `spread_ref` (3 mã chưa đối chiếu). Nến chạm cả SL và TP tính thua (bảo thủ).
- Pivot ngày theo UTC (ngày < 8 nến 1h không dùng làm "ngày trước").
- Mô phỏng tài khoản bỏ lệnh khi `calc_lot` từ chối, không áp luật biên < 30% của `plan` (để thấy rủi ro bị loại).
- Quá khứ không bảo đảm tương lai; mẫu 2 năm, một chế độ thị trường.

## Kết luận thẳng
**Quy tắc hiện tại KHÔNG có kỳ vọng dương và không đủ tin để dùng như một lợi thế.**
- Chế độ `h4h1` (mẫu lớn, 1 711 lệnh, 2 năm): 4/5 mã âm rõ (-0,11 đến -0,30 R/lệnh), USDJPY gần 0 (-0,03); gộp -0,14 R/lệnh, lệch ~4 sai số chuẩn dưới 0. Tỉ lệ thắng 24–32% thấp hơn mức hòa vốn 33–36% ở mọi mã. Nói cách khác, mỗi lệnh mất trung bình ~14% rủi ro, chưa tính phí ngoài spread.
- Chế độ `full` (M15 có mặt): kỳ vọng gộp -0,03 ± 0,12 R, tức là không phân biệt được với 0 (và cũng không phân biệt được với âm); AUDUSD +0,21 R chỉ từ 9 lệnh là nhiễu. Việc thêm M15 làm kỳ vọng bớt âm hơn nhưng mẫu quá ngắn (một chế độ thị trường 11 tuần) để tin.
- Với luật -20% và lot 25% biên, tài khoản thi không bị loại trong mô phỏng nhưng thường co về ~800 USD rồi kẹt ở lot tối thiểu: đó không phải điểm cộng.
- Lưu ý chất lượng: điểm tái tạo chỉ khớp bias 3/5 với TV, nên đây là kiểm tra bản xấp xỉ của quy tắc, không phải bằng chứng cuối cùng về điểm TV thật. Nhưng không có dấu hiệu nào trong dữ liệu cho thấy sửa sai số đó sẽ biến kỳ vọng -0,14 R thành dương.
