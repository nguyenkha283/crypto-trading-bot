# Quy tắc cho Claude Code trong repo này

Repo: bot hỗ trợ thi demo XM. Bot chỉ gợi ý; người dùng tự đặt lệnh bằng tay trên trang thi.
Code Python nằm trong `app/`, test trong `tests/`. Chạy test: `pytest -q`.

## Luật cứng
1. Không mở trang XM bằng trình duyệt hay bất kỳ công cụ nào; không đăng nhập, đọc dữ liệu hay đặt lệnh trên XM.
2. Lot, R:R, độ lệch giá chỉ lấy từ `python -m app.cli`, không tự nhẩm.
3. Không có dữ liệu thì nói là không có; không bịa số.
