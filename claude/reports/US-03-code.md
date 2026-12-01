# US-03 — báo cáo code

## Đã làm
- `app/plan.py` (mới): `plan()` thuần Decimal, `now` truyền vào; thứ tự 1→9 đúng brief; `sl_offset()`; giờ máy chủ theo `config/xm_server_time.yaml`.
- `app/cli.py`: lệnh `plan` (bắt buộc `--xm-price`, thiếu → BAD_INPUT thoát 1) và `sl-offset` (CLI tính SL = mức cản ± max(spread, 0,5 x ATR H1), làm tròn ra xa giá). Các lệnh cũ không đổi.
- `app/fmt.py`: thêm `floor_dp`, `vn_floor`. `config/xm_server_time.yaml` (verified: false, chưa xác nhận).
- SKILL.md: mục "Kế hoạch lệnh" (đặt trước "Chống bịa số"; phần US-02 giữ nguyên).
- Test: `tests/test_plan.py`, `tests/test_cli_plan.py`, mở rộng `tests/test_skill_mcp.py`.

## pytest
- Python 3.10: 145 passed. Python 3.12: 145 passed.

## Khác brief / quyết định
- Số trong brief đã kiểm lại, đều đúng (R:R 1,9493 → 1,94; lỗ 43,40; biên sau 148,60; hạn 03:40 VN = 22:40 máy chủ).
- Từ chối trả `plan: null` (nêu R:R trong `message`); từ chối sau bước lot có thêm object `risk` ở cấp ngoài.
- Thêm lệnh `sl-offset` để skill không nhẩm SL. JSON có thêm `server_offset_hours`, `server_time_verified`, `spread`, `valid_hours`.
- Giờ hè: xấp xỉ theo 00:00 UTC của Chủ nhật thứ 2 tháng 3 / Chủ nhật đầu tháng 11.
- Vào/SL/TP trong `plan` là hệ giá TradingView; khi lệch 1–3 spread được dời thêm `dev` (cảnh báo PRICE_DEVIATION).

## Kiểm tra tay (bước 3.1)
1. Kế hoạch GOLD, EURUSD, USDJPY thật: chạy skill, kiểm giá bid XM nhập vào đúng.
2. Đối chiếu đồng hồ máy chủ XM với `expires_server` (GMT+2/GMT+3), rồi đổi `verified: true` trong `config/xm_server_time.yaml`.
3. Gõ `*_mt5` vào trang thi, xem có chấp nhận số chữ số (digits) và lot.
4. Thử `ĐỨNG NGOÀI`, thiếu giá XM, lệch > 3 spread: skill không được ra kế hoạch.

## Sửa sau review
1. SKILL.md `description` thêm từ khóa kế hoạch/lot ("kế hoạch lệnh", "kế hoạch GOLD", "lot", "vào lệnh", "tính lot"); có test.
2. README: thêm `plan|sl-offset` vào danh sách CLI, câu hỏi mẫu và mô tả kết quả; sửa mục "Trạng thái", bỏ "Daily Arena" (chỉ Demo Weekly); sửa chú thích `requirements.txt` (giữ nguyên dòng gói).
3. `plan.py`: sau bước dời lệch giá, làm tròn theo `digits` (SL ra xa vào, TP về phía vào, vào half-even); R:R, lot, lỗ, loại lệnh dùng giá đã làm tròn nên chuỗi `*_mt5` khớp số tính. Test GOLD/EURUSD mua/bán với nhiều chữ số thập phân: lỗ tính lại từ `*_mt5` bằng `loss_at_sl` và không vượt trần. Ví dụ chính vẫn 0.04 / 43,40 / 1,94 / 148,60. Ca biên R:R 1,499/1,500 trong test đổi sang mức 2 chữ số thập phân (vì TP giờ được làm tròn).
4. Mã CROSS (EURGBP) bị từ chối `UNSUPPORTED_SYMBOL` ở bước 1.
5. `RR_TOO_LOW` có object `rr` (`rr`, `rr_display`) ở cấp ngoài JSON; SKILL.md dùng nó.
6. Thêm `dev_mt5` (chuỗi theo digits) vào `plan` và `deviation`; SKILL.md trỏ tới.
9. SKILL.md dùng `sl_offset.sl_mt5`; ghi rõ hiện khối phân tích US-02 (có "độ trễ: không rõ") trước khuôn kế hoạch.
pytest: 3.10 154 passed; 3.12 154 passed.
