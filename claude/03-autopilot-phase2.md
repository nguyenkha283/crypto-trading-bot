# Autopilot Phase 2 — bot khuyến nghị nhiều mã

Người dùng 06/12: "Lập kế hoạch để tự động hoàn thiện luôn giai đoạn 2. Tôi không tham gia vào quá trình phát triển cho đến khi có sản phẩm trải nghiệm được."
→ Phiên điều phối tự chạy hết, **không hỏi giữa chừng**, chỉ dừng ở các điểm dừng ghi bên dưới. Tài liệu này là nguồn sự thật cho mọi phiên/agent sau (kể cả sau khi rút gọn ngữ cảnh).

## Đích (sản phẩm trải nghiệm được)
Trên máy Windows, ở nhánh `phase2`, người dùng hỏi Claude Code:
- "khuyến nghị hôm nay" → bot quét danh sách mã, xếp hạng, đưa top cơ hội MUA/BÁN kèm lý do, xác suất lịch sử, tin sắp ra;
- "phân tích US500", "kế hoạch EURJPY, equity …, đỉnh …, giá XM …" cho mọi mã trong danh sách;
- "tin tức GOLD" → tóm tắt tin có nguồn.
Mọi con số vẫn từ `python -m app.cli`; luật −20% và 25% biên giữ nguyên.

## Nhánh
- `main` = MVP, **không đụng** cho tới khi MVP xong (người dùng chạy thử 3.1 trên `main`). Ngoại lệ: việc MVP (spread, sửa lỗi 3.1) vẫn làm trên `main`.
- `phase2` = nhánh tích hợp. Mỗi story: nhánh `us-xx` tách từ `phase2`, PR vào `phase2`, squash merge.
- Sau mỗi lần sửa trên `main` (MVP), merge `main` vào `phase2` để không lệch.
- Gộp `phase2` vào `main` chỉ khi MVP đạt "MVP xong" **và** người dùng đã trải nghiệm Phase 2.

## Quy trình mỗi story (như autopilot MVP)
1. Điều phối viết brief `claude/briefs/US-xx.md` ("đã chốt", theo quyết định mặc định bên dưới), commit lên `phase2`.
2. Implementer (Sonnet) code trên `us-xx`, test không mạng, chạy pytest 3.10 + 3.12, chạy thật trên cloud nếu story có dữ liệu, ghi báo cáo `claude/reports/US-xx-*.md`.
3. Reviewer (Opus, chưa thấy quá trình code) đọc brief + diff, tự chạy pytest, ĐẠT / KHÔNG ĐẠT từng AC.
4. ĐẠT + pytest xanh → squash merge vào `phase2`, một dòng `claude/decisions.md`.
5. KHÔNG ĐẠT → implementer sửa; 2 lần vẫn không đạt → debugger (Opus) một lần; vẫn không → bỏ qua story đó, ghi lý do vào báo cáo cuối, làm story kế (không dừng cả phase trừ khi story bị bỏ là A hoặc C).

## Story và thứ tự
| # | Story | Nội dung | Phụ thuộc |
|---|---|---|---|
| 1 | **US-09** Backtest | Dữ liệu lịch sử (Yahoo), điểm rating tái tạo, backtest quy tắc hiện tại 5 mã, mô phỏng tài khoản thi | — (đang làm) |
| 2 | **US-10** Cải tiến quy tắc (có điều kiện) | Chỉ khi US-09 cho kỳ vọng ≤ 0 hoặc < 30 lệnh: thử một số biến thể quy tắc có giới hạn (ngưỡng bias, bộ lọc ATR/giờ phiên, R:R tối thiểu, chỉ H4+H1) bằng **walk-forward** (chọn trên 2/3 đầu, kiểm trên 1/3 cuối). Chọn biến thể chỉ khi kỳ vọng ngoài mẫu > 0 với ≥ 30 lệnh; không có → giữ quy tắc cũ và gắn nhãn "chưa chứng minh có lợi thế" ở mọi khuyến nghị | US-09 |
| 3 | **US-14** Lịch kinh tế | ForexFactory `nfs.faireconomy.media/ff_calendar_thisweek.json` (chỉ tuần hiện tại), tin High của các đồng tiền trong mã → `plan` từ chối `NEWS_BLACKOUT` trong ±15 phút (có cờ ghi đè), cảnh báo `NEWS_SOON` tới hết hạn hiệu lực, `HOLIDAY` chỉ cảnh báo; lệnh `news-calendar` | — |
| 4 | **US-01** Nhiều mã + quét khuyến nghị | Mở rộng `instruments.yaml`; lệnh `scan` quét danh sách, xếp hạng theo quy tắc (đã qua US-09/10), kèm kết quả backtest của mã; skill "khuyến nghị hôm nay" | US-09, US-14 |
| 5 | **US-15** Xác suất lịch sử | Gắn vào mỗi kế hoạch: tần suất chạm TP trước SL của tín hiệu cùng loại trên mã đó (từ backtest), biên độ ATR ngày; ghi rõ "thống kê quá khứ, không phải dự báo" | US-09 |
| 6 | **US-16** Tin tức chữ | Skill: Claude dùng WebSearch tóm tắt tin 24 giờ về mã/đồng tiền, **mỗi ý kèm nguồn**, mục "Bối cảnh" tách khỏi số; không đổi kết luận/kế hoạch | US-01 |
| 7 | **US-11** Danh mục lệnh đang mở | Người dùng nhập lệnh bằng tay (lệnh CLI / Telegram `/open`, `/close`); lưu JSON trên máy chạy; tính lãi/lỗ thả nổi theo giá TradingView (ghi rõ ≠ giá XM), rủi ro mở (`open_risk` tự tính cho `plan`) | US-01 |
| 8 | **US-17** Khuyến nghị đóng lệnh | Quy tắc viết sẵn: xu hướng đảo chiều (conclusion ngược hướng), tin High sắp ra trong N phút, giá chạm vùng cản, biên < 30%; mỗi khuyến nghị kèm lý do + `edge_status`; backtest quy tắc thoát bằng hạ tầng US-09 | US-11, US-14 |
| 9 | **US-18** Bot Telegram trên Oracle | Dịch vụ systemd, **long polling** (không mở cổng), chỉ nhận lệnh từ `chat_id` của người dùng; lệnh: `/scan`, `/phantich MÃ`, `/kehoach MÃ equity đỉnh giáXM`, `/open`, `/close`, `/danhmuc`; lịch quét định kỳ gửi cảnh báo (tin sắp ra, khuyến nghị đóng lệnh). Không LLM trên máy chủ (không tốn API); token bot nằm trong `.env` trên Oracle, không commit. Kiểm trước: máy quét TradingView/Yahoo/ForexFactory có chặn IP Oracle không | US-11, US-17 |
| 10 | Tích hợp | Cập nhật skill + README nhánh `phase2`, báo cáo `claude/reports/Phase2-build.md`, hướng dẫn tạo bot Telegram (BotFather) và deploy tay lên Oracle | tất cả |

## Quyết định mặc định (người dùng ủy quyền; ghi vào decisions.md)
- **Danh sách mã** (US-01): forex majors GOLD, EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF, NZDUSD; crosses EURJPY, GBPJPY, EURGBP, AUDJPY; kim loại SILVER; dầu (WTI); chỉ số US500, US100, US30, GER40; crypto BTCUSD.
  Mã TradingView / Yahoo do implementer tra và **kiểm bằng gọi thật**; mã không có dữ liệu thì bỏ khỏi danh sách và ghi lại.
- **Spec mã mới chưa đối chiếu** (luật "không bịa số"): phân tích, xếp hạng, xác suất chạy cho mọi mã; **`plan` và `risk` từ chối `SPEC_UNVERIFIED`** cho mã có `verified: false` ở cấp mã, kèm câu "chụp Specification mã này để mở tính lot". Không điền contract size đoán. 5 mã MVP đã đối chiếu.
- Mã chéo (EURJPY…): quy đổi lỗ sang USD bằng giá cặp USD tương ứng lấy cùng lúc từ máy quét (khi Spec đã đối chiếu).
- Khuyến nghị luôn kèm: kỳ vọng backtest của mã (R/lệnh, số lệnh), nhãn "chưa chứng minh có lợi thế" nếu ≤ 0 hoặc < 30 lệnh, và câu miễn trừ.
- Không dùng dịch vụ trả phí, không khóa API. Nguồn chết → `NO_DATA`, không thay nguồn khác âm thầm.

## Chi phí (người dùng hỏi 06/12)
Mục tiêu 0 đồng ngoài gói Claude: Oracle Always Free, Telegram Bot API, máy quét TradingView, Yahoo, ForexFactory đều miễn phí.
Máy chủ **không chạy LLM** (gói Claude không kèm API; gọi API là tốn tiền). Phần cần Claude (tóm tắt tin chữ US-16, hỏi đáp tự do) chỉ chạy trong Claude Code trên máy người dùng; trên Telegram dùng lệnh có cú pháp cố định và tin dạng tiêu đề + liên kết.
Bot không đọc được lệnh trên XM (luật cứng 1) → danh mục lệnh do người dùng nhập.

## Điểm dừng (chỉ những chỗ này mới hỏi người dùng)
- Cần tiền, khóa API, hay tài khoản của người dùng (ngoại lệ đã biết, để cuối cùng: token bot Telegram từ BotFather và deploy SSH lên Oracle do người dùng làm theo hướng dẫn).
- Một thay đổi phải đụng `main` ngoài việc MVP.
- US-09 hoặc US-01 bị bỏ sau debugger.
- Việc MVP đến hạn (ảnh spread thứ Hai) → xử lý trên `main` trước, rồi tiếp Phase 2.

## Kết thúc
`claude/reports/Phase2-build.md`: PR từng story, pytest cuối trên `phase2` (3.10 + 3.12), kết quả backtest và kết luận có lợi thế hay không, mã nào cần Spec, **hướng dẫn trải nghiệm** (`git checkout phase2`, các câu hỏi mẫu), giới hạn. Cập nhật Phase 2 trong `claude/01-lo-trinh-mvp.md`. Báo người dùng một lần khi xong.
