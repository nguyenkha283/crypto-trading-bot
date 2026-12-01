# US-02 — báo cáo code (S2)

## Đã làm
- `app/analysis.py`: `conclude`, `filter_levels` (Decimal; đúng 2 x ATR thì giữ; tối đa 3 mỗi phía, gần nhất trước).
- `app/session.py`: `market_status` (xấp xỉ, UTC; GOLD nghỉ 22:00-23:00 UTC).
- `app/price_check.py`: `deviation` (OK <= 1 spread, WARN <= 3, REJECT > 3; đúng 1 = OK, đúng 3 = WARN).
- `app/cli.py`: thêm `conclude`, `levels`, `market`, `deviation`; `risk` không đổi. JSON theo hợp đồng US-04, khối lồng tên theo lệnh.
  Mã thoát: 0 ok (kể cả WARN), 1 đầu vào/cấu hình sai, 2 mã không hỗ trợ hoặc REJECT (`PRICE_DEVIATION`).
- `.mcp.json` (đúng nội dung brief), `.claude/skills/xm-analyst/SKILL.md`, mục Windows trong `README.md`.
- Test: `tests/test_analysis.py`, `test_session.py`, `test_price_check.py`, `test_cli_analysis.py`, `test_skill_mcp.py`.

## Trường tradingview-mcp 0.8.1 (đọc từ wheel, không chạy)
- `multi_timeframe_analysis` -> `timeframes["4h"|"1h"|"15m"].bias` = `Bullish`/`Bearish`/`Neutral` -> up/down/flat. Khung lỗi: `{"error": ...}`.
  (Bias 4h: giá/EMA20/EMA50; 1h: giá so EMA20; 15m: EMA9 so EMA20 — do công cụ tính.)
- `coin_analysis(timeframe="1h")` -> `atr.value`, `rsi`, `price_data.current_price`, `support_resistance.{pivot,support_1..3,resistance_1..3}` (pivot Classic).
- **Không có** `delayed` hay `data_age_seconds` trong 0.8.1. Chỉ `coin_analysis.timestamp` = chuỗi cố định `"real-time"`; `multi_timeframe_analysis` không có timestamp. SKILL.md ghi giờ lấy dữ liệu = `market.now_vn` và xử lý `delayed`/`data_age_seconds` nếu có (phòng bản sau).

## Pytest
- Python 3.10: 103 passed
- Python 3.12: 103 passed

## Lệch so với brief
- Cờ real-time/delayed: công cụ không cung cấp đo độ trễ thật (xem trên); skill ghi "real-time" theo nhãn công cụ hoặc "không rõ".
- `market` trả `ok=true` kể cả khi `closed` (trạng thái nằm ở `market.status`); không thêm mã lý do mới.
- `levels` chặn giá trị > 1e12 và price/ATR <= 0 là BAD_INPUT.

## Kiểm tra tay (bước 3.1, máy người dùng)
1. Claude Code duyệt máy chủ `tradingview`; `uvx` chạy được bản 0.8.1 với Python 3.12.
2. "phân tích GOLD / EURUSD / USDJPY": đúng khuôn, số khớp CLI, có `bias` ở cả 3 khung.
3. Kiểm `TVC:GOLD` thật có trả `bias`, `atr.value`, `support_resistance` (đúng tên trường).
4. Tắt MCP hoặc đặt sai mã rồi hỏi: phải nói không có dữ liệu, không đưa mức giá.
5. Đưa giá XM lệch > 3 spread: phải bị đánh dấu và không đưa mức.
6. Đối chiếu giờ mở/đóng thực tế (giờ hè/đông) rồi chỉnh `session.py`.
