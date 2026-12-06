# US-18 — Bot Telegram (báo cáo code)

Nhánh `us-18` (từ `origin/us-18`, nền `phase2`). Chưa mở PR, chưa merge.

## Đã làm
- `app/telegram_bot.py`: long polling `getUpdates` (timeout 50 s), offset lưu ở `data/telegram_state.json` (biến `XMBOT_TELEGRAM_STATE` đổi được), lùi nhịp 2 s nhân đôi tới 300 s khi lỗi, cắt tin ở 4096 ký tự (mỗi mảnh đều có câu miễn trừ), chỉ trả lời `TELEGRAM_CHAT_ID` (chat khác: một dòng log, không trả lời), token che trong mọi log/ngoại lệ (`redact`, `RedactFilter`, `raise ... from None`).
- Lệnh gọi `app.cli.main(argv)` trong tiến trình (không shell, không subprocess): `/scan`, `/phantich MÃ` (tv + news-calendar 24 giờ + prob), `/kehoach`, `/open`, `/close`, `/danhmuc`, `/goiy`, `/help`. Lệnh lỗi: gửi nguyên văn lời từ chối của CLI.
- Lịch trong tiến trình, đồng hồ tiêm được: 15 phút một lần khi có thị trường của lệnh đang mở thì chạy `pos-advice --json`, chỉ gửi gợi ý MỚI không phải HOLD/NONE, khử trùng theo (id lệnh, mã lý do), trạng thái bền; 07:30 giờ VN ngày thường gửi `scan --top 5` + tin High hôm nay (một lần mỗi ngày, bỏ nếu trễ quá 4 giờ).
- `scripts/check_sources.py`, `deploy/xm-bot.service`, `deploy/README-oracle.md` (tiếng Việt), `.env.example` (chỉ placeholder; `.env` đã nằm trong `.gitignore`).
- `tests/test_tv.py`: thêm `telegram_bot.py` vào danh sách module được dùng mạng. `tests/test_telegram_bot.py`: 54 test.

## Lệch so với brief (cần biết)
- `/kehoach` nhận đủ tham số của `plan`: `MÃ buy|sell vào SL TP giáTV giáXM equity đỉnh [cờ]` (chín tham số vị trí). Brief ghi `MÃ equity đỉnh giáXM` nhưng `plan` bắt buộc có chiều, vào, SL, TP, giá TV; bot không tự đoán các số này. Thiếu tham số thì trả cú pháp.
- Tham số số được truyền dạng `--tên=giá trị` để giá trị không bị hiểu nhầm là cờ.

## check_sources.py (chạy thật trên máy cloud, 06/12/2026)
```
OK    TradingView scanner: GOLD 17 cột
OK    Yahoo chart: 4 nến 1d
ERROR ForexFactory: HTTPError: HTTP Error 429: Too Many Requests
```
Chạy hai lần, ForexFactory đều 429 (giới hạn tần suất của `nfs.faireconomy.media`, IP cloud dùng chung). Không bịa kết quả OK. Việc này nên chạy lại trên Oracle trước khi cài (README nhắc điều này).

## pytest
- Không có `data/cache` thật: 3.10 -> 616 passed; 3.12 -> 616 passed.
- Có `data/cache` thật (sao chép tạm vào worktree, đã xóa sau): 3.10 -> 616 passed; 3.12 -> 616 passed.

## Mẫu trả lời `/phantich GOLD` (qua máy chủ Telegram giả, tv giả; lịch và Yahoo giả "không mạng" nên hai mục sau từ chối NO_DATA)
```
== TradingView ==
GOLD — dữ liệu TradingView TVC:GOLD, lấy lúc 17:00 02/12 (giờ VN), real-time
Giá: 3575.04 · ATR H1: 6.0 · RSI H4/H1/M15: 61.2/55.5/48.0
Xu hướng H4/H1/M15: up/up/flat → Kết luận: TĂNG
Hỗ trợ: 3572.00, 3568.00 · Kháng cự: 3585.00
Kết luận: TĂNG.
Quy tắc: baseline · edge_status: unproven — chưa chứng minh có lợi thế (...)
== Tin 24 giờ ==
Lỗi [NO_DATA]: Không có dữ liệu: không lấy được lịch kinh tế (OSError). Không đưa tin nào.
== Thống kê quá khứ ==
TỪ CHỐI [NO_DATA]: Không có dữ liệu: không lấy được dữ liệu Yahoo (OSError). Không đưa số liệu.
Gợi ý — bạn tự quyết định và tự đặt lệnh trên trang thi.
```

## Chưa làm / việc tay
Không chạy bot thật (không có token). Các bước BotFather, chat_id, Oracle, `.env`, bật dịch vụ là việc của người dùng (xem `deploy/README-oracle.md`).
