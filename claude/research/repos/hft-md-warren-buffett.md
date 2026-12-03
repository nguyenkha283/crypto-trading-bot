# Đánh giá: hft.md/warren-buffett

**Ngày:** 03/12/2026 · **Người đánh giá:** S0 · **Nguồn:** https://hft.md/warren-buffett/

## Trang này là gì
Trang tưởng niệm kiêm bộ công cụ về Warren Buffett trên hft.md (trang giáo dục quant, có quảng cáo). Nội dung chính:
- **Master prompt** bắt AI phân tích cổ phiếu theo checklist 8 bước kiểu Buffett: vòng tròn năng lực, mô hình kinh doanh, lợi thế cạnh tranh (moat), số liệu tài chính, ban lãnh đạo, giá so với giá trị, rủi ro, tâm lý.
- 12 prompt nhỏ (moat, owner earnings, giá trị nội tại…), một tệp `SKILL.md` "buffett-lens" (CC0).
- Danh sách 8 skill và 12 agent mã nguồn mở của bên thứ ba (giấy phép khác nhau).
- Kho thư Buffett 1977–2024, video đại hội cổ đông (link ra ngoài).
- Quảng cáo ebook "Build a trading system with Claude" (không ghi giá).

## Có dùng được cho bot XM không
**Gần như không, về nội dung.** Buffett là đầu tư giá trị dài hạn vào cổ phiếu, dựa trên báo cáo tài chính doanh nghiệp. Bot của mình phục vụ cuộc thi 1 tuần, forex và vàng, đòn bẩy 1:100, xếp hạng theo equity cuối kỳ. Không có báo cáo tài chính, không có moat, khung thời gian lệch hoàn toàn.

**Phần mượn được (nhỏ):**
1. **Cách viết skill theo checklist có thứ tự.** `buffett-lens/SKILL.md` buộc AI đi qua từng bước cố định trước khi kết luận. Skill `xm-analyst` đã theo hướng này (quy tắc kết luận viết sẵn); có thể tham khảo cách họ ép AI nêu "điều làm nhận định sai" và "khi nào đứng ngoài".
2. **Tinh thần "đứng ngoài là một lựa chọn".** Khớp với luật hiện có: ĐỨNG NGOÀI thì không ra kế hoạch; biên < 30% thì từ chối lệnh mới.
3. **Danh sách agent để tham khảo kiến trúc** (không dùng trực tiếp): `virattt/ai-hedge-fund` (nhiều agent "nhà phân tích" tranh luận, cùng ý tưởng với TradingAgents); `Lumiwealth/lumibot` (khung backtest/giao dịch có hỗ trợ forex qua broker, nhưng nặng hơn `backtesting.py` đã chọn cho US-09).

**Không nên dùng:**
- Các agent/skill bên thứ ba có giấy phép "No licence" hoặc "Custom licence": không được phép sao chép.
- Không tải hay chạy repo nào trong danh sách nếu chưa đọc code; nhiều repo nhỏ, ít người dùng.

## Đề xuất
- Không thêm việc nào vào lộ trình MVP.
- Khi làm US-09 (backtest), nếu cần so sánh khung, xem nhanh `lumibot` cạnh `backtesting.py`.
- Ebook "Build a trading system with Claude": chỉ đáng xem nếu miễn phí; nội dung chưa rõ.

## Ghi chú
Trang ghi Buffett mất ngày 01/12/2026, thọ 96 tuổi; S0 chưa kiểm chứng thông tin này, không ảnh hưởng tới dự án.
