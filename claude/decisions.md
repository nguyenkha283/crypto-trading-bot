# Nhật ký quyết định — XM Trading

Mới nhất ở trên. Mỗi dòng: ngày · quyết định · lý do.

| Ngày | Quyết định | Lý do / ghi chú |
|---|---|---|
| 2026-12-05 | **Ngoại lệ tạm thời cho luật cứng số 1** (người dùng đồng ý "chỉ đọc" sau khi được báo rủi ro thể lệ): một phiên Claude được xem trang thi qua trình duyệt **đã đăng nhập sẵn trên máy người dùng** (Remote Control + Claude in Chrome), **chỉ đọc** 3 thông tin: Specification/margin 0.01 lot của 5 mã, giá mua/bán để tính spread, giờ máy chủ. Không bấm đặt/sửa/đóng lệnh, không nhập mật khẩu, không lưu gì từ trang ngoài 3 thông tin đó. Quyền bật tạm trên cây làm việc của phiên đó (không commit), gỡ ngay khi xong; `CLAUDE.md`, `.claude/settings.json` trên `main` giữ nguyên | Người dùng chốt; rủi ro: thể lệ XM cấm tự động hóa, chưa rõ có tính việc chỉ đọc |
| 2026-12-01 | **Giai đoạn 2 xong.** US-03 merge (PR #5): review cuối Opus ĐẠT 7/7 AC + review cả 4 story, fuzz 20.000 ca không lệch lot/trần; pytest cuối trên `main` 154 passed (3.10, 3.12). Báo cáo: `claude/reports/MVP-build.md` | Autopilot 2.4 |
| 2026-12-01 | US-03: thêm lệnh `sl-offset` (SL = mức ∓ max(spread, 0,5×ATR H1)); vào/SL/TP làm tròn theo `digits` trước khi tính (SL ra xa, TP về phía entry); giờ máy chủ XM GMT+2/+3 xấp xỉ theo lịch giờ hè Mỹ, `config/xm_server_time.yaml` `verified: false` — cổng trước 3.1 | Review US-03 |
| 2026-12-01 | **US-02 merge** (PR #4): review Opus vòng 1 KHÔNG ĐẠT (dữ liệu cũ 6 giờ âm thầm, nhãn real-time giả), vòng 2 ĐẠT 7/7 AC; pytest 104 passed trên 3.10 và 3.12 | Autopilot 2.3 |
| 2026-12-01 | AC4 US-02 lệch brief: tradingview-mcp 0.8.1 **không** có `delayed`/`data_age_seconds` (mục 2.2 review S1 không đúng với bản này), `timestamp` luôn là chuỗi "real-time". Quyết định: `.mcp.json` đặt `TRADINGVIEW_MCP_STALE_TTL=0` (tắt đệm cũ tới 6 giờ); skill ghi "lấy lúc = giờ gọi công cụ, độ trễ: không rõ"; phát hiện dữ liệu cũ bằng `deviation` với giá bid XM (bắt buộc ở US-03) | Review US-02 |
| 2026-12-01 | Skill gọi CLI bằng `uv run python -m app.cli …` (Claude Code không kích hoạt venv); README Windows: `uv venv` + `uv pip install -r requirements.txt` | Review US-02 |
| 2026-12-01 | **US-04 merge** (PR #3): review Opus vòng 1 KHÔNG ĐẠT (thiếu kiểm tra đầu vào, open-risk/spread âm vượt trần 25%), vòng 2 ĐẠT 8/8 AC, fuzz 20.000 ca không vượt trần; pytest 72 passed trên 3.10 và 3.12 | Autopilot 2.2 |
| 2026-12-01 | Hợp đồng JSON thực tế của CLI (US-03 và skill dựa vào): số nằm trong object `risk`; `MARGIN_LIMITED` là `reason_code` khi `ok=true` (skill xét `ok` trước); thêm mã `BAD_INPUT`, `CONFIG_ERROR`; mã thoát 0 = ok, 1 = lỗi đầu vào/cấu hình, 2 = từ chối; `calc_lot` nhận tỷ lệ (0.25), CLI nhận % (25); buffer/buffer_pct/budget hiển thị làm tròn xuống | Review US-04 |
| 2026-12-01 | **US-13 merge** (PR #2, squash `a176e77`): review Opus ĐẠT 7/7 AC, pytest 15 passed trên 3.10 và 3.12; điều phối đã sửa 1 phát hiện "nên sửa" (quét cả tệp không phải UTF-8) và 2 phát hiện nhỏ trước khi merge | Autopilot 2.1 |
| 2026-12-01 | **Bước 1.3 xong.** 4 brief US-13, US-04, US-02, US-03 sửa theo mục 8 review và quyết định từ 29/11, trạng thái "đã chốt". Ghim `tradingview-mcp-server==0.8.1` (bản mới nhất trên PyPI, không phải 0.9.0 như repo) và `appleboy/ssh-action` v1.2.5 theo SHA | Autopilot bước A |
| 2026-12-01 | Tài liệu điều phối chuyển vào **thư mục `claude/` trong repo** và đây là bản gốc; bản trong project claude.ai chỉ còn là bản cũ | Phiên Claude Code trên cloud và trên máy người dùng không đọc được tài liệu project |
| 2026-12-01 | GitHub Actions của tài khoản đã hết lượt → cổng merge là **pytest chạy trong phiên + agent review ĐẠT**, không chờ CI; deploy Oracle làm **tay** bằng lệnh SSH trong `claude/02-autopilot-mvp.md` khi cần (MVP không cần) | CI và deploy tự động không chạy được |
| 2026-12-01 | Trước khi chuyển repo private phải cài **deploy key chỉ đọc** cho máy Oracle | Oracle đang `git fetch` qua HTTPS không xác thực |
| 2026-12-01 | Xây MVP (bước 1.3 + giai đoạn 2) bằng **một phiên Claude Code tự chạy** theo `claude/02-autopilot-mvp.md`; được **tự merge** khi pytest xanh và agent review đạt | Người dùng không muốn chép prompt qua lại giữa các phiên |
| 2026-12-01 | USDJPY và mã USDXXX: quy đổi lỗ sang USD **theo giá SL** | Người dùng chốt theo đề xuất S1 |
| 2026-12-01 | Thông số hợp đồng tạm theo tài khoản Standard, ghi `verified: false` đến khi người dùng gửi ảnh Specification của tài khoản thi; là cổng bắt buộc trước bước 3.1 | Người dùng chốt; tránh lệch 100 lần nếu là tài khoản Micro |
| 2026-11-29 | **Bước 1.2 xong.** Review S1 ở `claude/reviews/MVP-plan.md`: 5 lỗi 🔴 phải sửa trong brief ở bước 1.3 | Theo lộ trình |
| 2026-11-29 | **D1 = A:** Claude Code + tradingview-mcp chạy trên máy người dùng. Khi cần dùng trên điện thoại thì làm **C** (bot Telegram tính lot trên Oracle, long polling, không mở cổng), không làm B | B: IP Oracle dễ bị TradingView chặn, phải mở cổng có xác thực. Người dùng chốt |
| 2026-11-29 | Thứ tự code đổi thành **US-13 → US-04 → US-02 → US-03** | CI và test tuân thủ chạy ngay từ PR đầu; hết mơ hồ ai tạo `app/__init__.py` (S1) |
| 2026-11-29 | Biên < 30%: mặc định **từ chối** lệnh mở mới (`BUFFER_LOW`), có cờ ghi đè tường minh | Người dùng chốt; thống nhất luật "chỉ giảm vị thế" ở lộ trình 4.2 |
| 2026-11-29 | Repo `crypto-trading-bot` đang public → **chuyển private** (người dùng tự làm). US-13 được sửa tối thiểu `deploy.yml`: deploy `needs: test`, ghim `appleboy/ssh-action` theo SHA | GitHub Free không có branch protection cho repo private, nên chặn deploy trong workflow |
| 2026-11-29 | Lượt miễn phí Demo Weekly số 1 **chỉ dùng khi đã qua cổng 3.2**; không ấn định vòng | 4 story chưa code, không kịp vòng sau 02/12. Người dùng chốt |
| 2026-11-28 | **Bước 1.1 xong.** Đủ 4 brief trong `claude/briefs/`: US-04, US-13, US-02, US-03, trạng thái "chờ S1 review" | Theo lộ trình |
| 2026-11-28 | US-04: sửa công thức margin. Dùng `base_to_usd` (XXXUSD/GOLD = entry, USDXXX = 1), thêm ca kiểm tra margin USDJPY và ca margin không đủ | Công thức cũ nhân với giá nên USDJPY ra margin sai khoảng 150 lần |
| 2026-11-26 | **Bước 0 xong.** Spread đo lúc 16:49 giờ VN trên XM App: EURUSD 1,9 pip (1,09724 / 1,09743); vàng 0,55 USD (3.574,79 / 3.575,34) | Dùng làm đệm SL và chi phí trong US-03, US-04 |
| 2026-11-26 | XM đặt tên vàng là **GOLD**, không phải XAUUSD; bot phải ánh xạ tên mã TradingView ↔ XM | Thấy trên XM App |
| 2026-11-26 | Biểu đồ XM hiển thị theo giờ máy chủ **GMT+2** (16:49 VN = 11:49 trên biểu đồ); bot ghi giờ theo giờ VN và nêu rõ múi giờ | Thấy trên XM App |
| 2026-11-26 | Rủi ro mỗi lệnh tối đa **25% biên còn lại** (biên = equity − 0,8 × đỉnh equity) | Người dùng chốt (bước 0.2) |
| 2026-11-26 | Không tham gia Daily Arena; MVP chỉ tính cho Demo Weekly | Người dùng chọn |
| 2026-11-26 | Demo Weekly không giới hạn danh sách mã; bot không cần lọc mã theo cuộc thi | Đã xem thẻ cuộc thi (bước 0.1) |
| 2026-11-26 | Vòng Weekly hiện tại 16:00 25/11 – 19:00 02/12; ~~MVP nhắm vòng kế tiếp~~ → xem dòng 29/11 về lượt miễn phí | Lịch trên thẻ cuộc thi |
| 2026-11-26 | Thêm phiên S8 làm điều phối; S0 chuyển sang đánh giá repo mới và brainstorm; S4 chỉ còn tra cứu thông tin | Tách việc khám phá ý tưởng khỏi việc điều phối tiến độ |
| 2026-11-25 | Dọn repo `crypto-trading-bot`, chỉ giữ tự động deploy Oracle; PR #1 đã merge, deploy chạy thành công, gỡ dịch vụ `crypto-bot` và `crypto-dashboard` | Repo dùng làm nền cho bot XM |
| 2026-11-25 | Bot chỉ phân tích và gợi ý; người dùng tự đặt lệnh | Luật thi cấm EA, tự động, copy trade |
| 2026-11-25 | Phạm vi MVP: US-02, US-03, US-04, US-13 | Đủ để thi vòng Demo Weekly đầu tiên |
