# Lộ trình MVP — Bot gợi ý giao dịch cuộc thi demo XM

**Đích đến:** dùng bot cho vòng **Demo Weekly đầu tiên** (lượt miễn phí số 1). Bạn hỏi "phân tích GOLD, equity 1.040, đỉnh 1.060" và nhận lại kế hoạch lệnh đầy đủ (hướng, giá vào, SL, TP, lot an toàn theo luật -20%). Bạn tự đặt lệnh.

**Phạm vi MVP:** US-02 (phân tích một mã), US-03 (kế hoạch lệnh), US-04 (tính lot an toàn), US-13 (không tự động giao dịch). Chi tiết AC: [User Stories](https://claude.ai/artifact/DkfRptxQ98bN2bwpfQeM6u).

**Cách dùng tài liệu này:** làm lần lượt từng bước. Mỗi bước ghi rõ làm ở phiên nào, dán câu gì, xong khi nào, và câu báo lại cho S8. Muốn biết làm gì tiếp, chỉ cần nói với S8: **"làm bước X"** hoặc **"xong bước X"**.

Repo: `nguyenkha283/crypto-trading-bot` · Câu mở đầu từng phiên: `claude/00-to-chuc-phien-chat.md` mục 6.

**Bắt đầu:** mở phiên **"S8 · Điều phối"** (Opus 5.5, medium) trong project này, dán câu mở đầu S8. Mọi câu "Dán vào S8" bên dưới gửi vào phiên đó. Repo mới hoặc ý tưởng brainstorm thì mang sang **S0**; ý tưởng đáng làm S0 ghi vào `claude/ideas.md` để S8 xếp vào kế hoạch.

**Đang ở:** bước 1.3 và giai đoạn 2 **xong 01/12** (autopilot, xem `claude/reports/MVP-build.md`). 05/12: Spec đã đối chiếu (`verified: true`, bước lot 0.001), giờ máy chủ mùa đông GMT+2 xác nhận, đòn bẩy 1:100; US-02b merge (PR #6): dữ liệu TradingView lấy bằng `python -m app.cli tv` (gói MCP cũ bị gỡ), ATR có đủ 5 mã. **Còn lại trước 3.1:** đo bid/ask GBPUSD, USDJPY, AUDUSD khi thị trường mở.

---

## Tổng quan

| Giai đoạn | Bước | Phiên chính | Kết quả |
|---|---|---|---|
| 0. Chuẩn bị | 0.1 – 0.3 ✅ | Bạn | Biết danh sách mã, lịch vòng thi, mức rủi ro |
| 1. Kế hoạch | 1.1 ✅ – 1.2 ✅ – 1.3 ✅ | S8, S1 → autopilot | 4 brief đã duyệt, chốt cách chạy bot |
| 2. Xây dựng | 2.1 – 2.4 ✅ | autopilot | Code đã merge, test xanh |
| 3. Chạy thử | 3.1 – 3.2 | S6, S8 | Thử 2–3 ngày trên demo thường, sửa lỗi |
| 4. Thi thật | 4.1 – 4.3 | Bạn, S6, S8 | Thi xong vòng 1, có bài học cho giai đoạn sau |

Thứ tự code: **US-13 → US-04 → US-02 → US-03** (đổi ngày 29/11 theo review S1).

---

## Giai đoạn 0 — Chuẩn bị ✅ xong 26/11

### 0.1 Xem thẻ cuộc thi trong XM Members Area
- [x] Mở thẻ **Demo Weekly**, đọc điều khoản.
- [x] Danh sách mã: **không thấy giới hạn** → bot không cần lọc mã theo cuộc thi.
- [x] Vòng tuần này: **16:00 25/11 – 19:00 02/12**. MVP chưa kịp cho vòng này.
- [x] Daily Arena: **không tham gia** → MVP chỉ tính cho Demo Weekly.
- [x] Spread: EURUSD 1,9 pip, GOLD 0,55 USD (trên XM vàng tên là **GOLD**).

### 0.2 Chốt mức rủi ro
- [x] Rủi ro mỗi lệnh = **25% biên còn lại**.

### 0.3 Báo lại S8
- [x] Đã báo; chi tiết trong `claude/decisions.md`.

---

## Giai đoạn 1 — Kế hoạch

### 1.1 S8 viết brief ✅ xong 28/11
Đủ 4 tệp trong `claude/briefs/`: `US-04.md`, `US-13.md`, `US-02.md`, `US-03.md`.

### 1.2 S1 review brief ✅ xong 29/11
Kết quả: `claude/reviews/MVP-plan.md`. D1 = A (xem `claude/decisions.md`).

### 1.3 Chốt brief ✅ xong 01/12 (autopilot)
Sửa 4 brief theo mục 8 của review. Xem `claude/02-autopilot-mvp.md`, bước A.

---

## Giai đoạn 2 — Xây dựng ✅ xong 01/12 (autopilot)

Xem `claude/02-autopilot-mvp.md`, bước B. Mỗi story: agent code (Sonnet) → pytest → agent review (Opus) → tự merge khi đạt.

- [x] 2.1 US-13 — Chốt chặn tuân thủ + CI
- [x] 2.2 US-04 — Tính lot an toàn
- [x] 2.3 US-02 — Phân tích một mã
- [x] 2.4 US-03 — Kế hoạch lệnh (ghép toàn bộ)

Kết quả cuối: `claude/reports/MVP-build.md` (hướng dẫn cài trên Windows + danh sách kiểm tra tay cho 3.1).

---

## Giai đoạn 3 — Chạy thử (2–3 ngày, trước vòng thi)

**Cổng vào:** thông số hợp đồng trong `config/instruments.yaml` đã đối chiếu với Specification của tài khoản thi (`verified: true`).

### 3.1 Thử trên tài khoản demo thường
**Mở phiên** "S6 · Chạy thử" — Claude Code trên máy bạn tại repo, Sonnet 5.5, low.
- [ ] Mỗi ngày hỏi bot 3–5 mã, làm theo vài gợi ý trên tài khoản **demo thường** của XM (không phải tài khoản thi).
- [ ] So giá bot đưa với giá trên XM; ghi chênh lệch (bảng lệch giá XM ↔ TV).
- [ ] So "lỗ nếu dính SL" của bot với số MT5 hiển thị khi kéo SL.
- [ ] Ghi gợi ý sai hoặc khó hiểu vào `claude/journal/chay-thu.md`.

### 3.2 S8 tổng hợp
> **Dán vào S8:** "Xong bước 3.1, đọc `claude/journal/chay-thu.md`."

S8 chia lỗi thành: sửa ngay (quay lại giai đoạn 2 với story liên quan) hoặc để giai đoạn sau. **Cổng sang giai đoạn 4:** không còn lỗi sai lot hoặc sai hướng lệnh.

---

## Giai đoạn 4 — Thi vòng đầu tiên

### 4.1 Vào thi
- [ ] Bấm **Start Competing** trên thẻ Demo Weekly ngay đầu vòng (lượt miễn phí số 1), chỉ khi đã qua cổng 3.2.
- [ ] Ghi equity ban đầu 1.000 USD vào phiên S6 mới: "S6 · Weekly vòng 1".

### 4.2 Trong vòng thi
- [ ] Trước mỗi lệnh: hỏi bot, kiểm tra giá trên trang thi, tự đặt lệnh.
- [ ] Sau mỗi lệnh: báo S6 equity mới để bot cập nhật đỉnh và biên còn lại.
- [ ] Biên còn dưới 30%: bot từ chối lệnh mở mới; chỉ giảm vị thế.

### 4.3 Tổng kết vòng
> **Dán vào S8:** "Xong vòng 1. Thứ hạng: … Equity cuối: … Đọc nhật ký S6."

S8 ghi bài học vào `claude/decisions.md` và đề xuất giai đoạn tiếp theo (thường là quét cơ hội US-01, nhật ký US-11, backtest US-09, bot Telegram tính lot C).

---

## Định nghĩa "MVP xong"
- [ ] 4 story đã merge, pytest xanh.
- [ ] Đã chạy thử ít nhất 2 ngày, không còn lỗi sai lot/hướng lệnh.
- [ ] Thi xong một vòng Demo Weekly mà không bị loại do lỗi tính lot của bot.

---

## Phase 2 — Bot khuyến nghị nhiều mã (sau khi MVP xong)

Yêu cầu người dùng 06/12: phân tích kỹ thuật nhiều mã, khuyến nghị mã mua/bán như broker, theo dõi tin tức,
xác suất biến động dựa trên lịch sử; người dùng đặt lệnh theo khuyến nghị. **Chưa làm** cho tới khi MVP xong (định nghĩa ở trên).
Luật cứng giữ nguyên: không chạm XM, mọi số do CLI tính, rủi ro mỗi lệnh ≤ 25% biên.

| Story | Nội dung | Ghi chú |
|---|---|---|
| A | Dữ liệu giá lịch sử + **backtest quy tắc `conclude`/SL/TP hiện tại** cho nhiều mã | Đề xuất làm trước: quy tắc chưa từng kiểm trên lịch sử; cần biết có lợi thế thật trước khi dựa vào khuyến nghị |
| B | Lịch kinh tế: chặn/cảnh báo ±30 phút quanh tin mạnh, ghi tin sắp ra trong phân tích | Rẻ, giảm rủi ro trượt SL |
| C | Danh sách mã mở rộng (forex chéo, kim loại, dầu, chỉ số, crypto) + lệnh quét và xếp hạng khuyến nghị | Phân tích mở rộng ngay; tính lot chỉ cho mã đã đối chiếu Spec; mã chéo cần quy đổi USD |
| D | Xác suất biến động: tần suất chạm TP trước SL, biên độ sau từng loại tin, gắn vào kế hoạch | Là thống kê quá khứ, không phải dự báo; ghi rõ trong câu trả lời |
| E | Tóm tắt tin tức chữ kèm nguồn | Mục "bối cảnh", không vào công thức ra lệnh |

**Trạng thái 06/12 (nhánh `phase2`):** đã xây xong bằng autopilot (`claude/03-autopilot-phase2.md`): US-14, US-09, US-10, US-01, US-15, US-11, US-16, US-17, US-18 (PR #7–#15), pytest 623 passed (3.10, 3.12).
Kết luận backtest/walk-forward: quy tắc hiện tại **chưa có lợi thế**, mọi khuyến nghị `edge_status: unproven`.
Báo cáo và hướng dẫn trải nghiệm: `claude/reports/Phase2-build.md`. **Tiếp theo:** người dùng trải nghiệm (Claude Code trên nhánh `phase2`, bot Telegram trên Oracle), rồi quyết định gộp `phase2` vào `main`.
