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
- Python 3.10: 104 passed (sau review lần 1)
- Python 3.12: 104 passed (sau review lần 1)

## Lệch so với brief
- Cờ real-time/delayed: tradingview-mcp 0.8.1 không đo được độ trễ (xem trên); skill ghi "độ trễ: không rõ (công cụ không báo)" và kiểm dữ liệu cũ bằng `deviation` với giá bid XM; bộ đệm cũ tắt bằng `TRADINGVIEW_MCP_STALE_TTL=0`.
- `market` trả `ok=true` kể cả khi `closed` (trạng thái nằm ở `market.status`); không thêm mã lý do mới.
- `levels` chặn giá trị > 1e12 và price/ATR <= 0 là BAD_INPUT.

## Kiểm tra tay (bước 3.1, máy người dùng)
1. Claude Code duyệt máy chủ `tradingview`; `uvx` chạy được bản 0.8.1 với Python 3.12.
2. "phân tích GOLD / EURUSD / USDJPY": đúng khuôn, số khớp CLI, có `bias` ở cả 3 khung.
3. Kiểm `TVC:GOLD` thật có trả `bias`, `atr.value`, `support_resistance` (đúng tên trường).
4. Tắt MCP hoặc đặt sai mã rồi hỏi: phải nói không có dữ liệu, không đưa mức giá.
5. Đưa giá XM lệch > 3 spread: phải bị đánh dấu và không đưa mức.
6. Đối chiếu giờ mở/đóng thực tế (giờ hè/đông) rồi chỉnh `session.py`.

## Sửa sau review lần 1
- B1: `.mcp.json` thêm `env: {"TRADINGVIEW_MCP_STALE_TTL": "0"}` (tắt đệm dữ liệu cũ tới 6 giờ); test ghim kiểm giá trị này; SKILL.md nêu trong mục độ mới dữ liệu.
- B2: SKILL.md không còn in "real-time" theo hằng số của công cụ; dòng đầu khuôn ghi "lấy lúc HH:MM (giờ gọi công cụ), độ trễ: không rõ (công cụ không báo)"; thêm dòng xin giá BÁN (bid) XM khi người dùng chưa đưa; nhánh `delayed`/`data_age_seconds` chỉ áp dụng nếu bản sau báo. Test cập nhật.
- N1: SKILL.md gọi mọi CLI bằng `uv run python -m app.cli`; README giải thích không cần kích hoạt môi trường ảo và thêm lệnh kiểm tra tay.
- N2: SKILL.md dùng `rsi.value`; `atr.value` null = không có dữ liệu, bỏ pivot null trước `levels`, rỗng thì "không có mức phù hợp".
- n1: `deviation.dev_spreads` hiển thị 3 chữ số thập phân (test cập nhật).
- n3: `market` và `deviation` tự viết HOA mã (có test); SKILL.md dặn dùng mã HOA.
