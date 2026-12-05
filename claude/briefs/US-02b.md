# Brief US-02b — Nguồn dữ liệu TradingView thay máy chủ MCP

**Trạng thái:** đã chốt (05/12, người dùng chọn "phương án 1") · **Nhánh:** `us-02b` · **Làm sau:** US-03 đã merge

## Bối cảnh
Gói `tradingview-mcp-server` trên PyPI bị tác giả đặt archived, gỡ hết bản phân phối (kể cả 0.8.1 đã ghim) → máy chủ MCP
`tradingview` trong `.mcp.json` không cài được; người dùng gặp yêu cầu trả phí. Máy quét công khai của TradingView
(`https://scanner.tradingview.com/<screener>/scan`, POST JSON, không khóa, miễn phí) trả đủ dữ liệu bot cần (kiểm 05/12).

## Việc cần làm
1. **`app/tv.py`** — module **duy nhất** của `app/` được dùng mạng, chỉ tới `scanner.tradingview.com`, thư viện chuẩn (`urllib`), timeout 10 s, không gửi thông tin cá nhân.
   - Screener theo `tv_exchange`: `TVC` → `cfd`, `FX_IDC` → `forex`; sàn khác → `CONFIG_ERROR`.
   - Cột: `close`, `ATR|60`, `RSI|240`, `RSI|60`, `RSI|15`, `Recommend.All|240`, `Recommend.All|60`, `Recommend.All|15`,
     `Pivot.M.Classic.{S3,S2,S1,Middle,R1,R2,R3}|15` (pivot Classic gần giá; hậu tố `|60` cho pivot quá xa để lọc 2×ATR H1), `update_mode`, `time`.
   - Xu hướng khung: `Recommend.All` > 0,1 → `up`; < −0,1 → `down`; còn lại `flat` (ngưỡng NEUTRAL ±0,1 của TradingView).
   - Ghép sẵn bằng quy tắc có sẵn: `analysis.conclude(h4, h1, m15)` và `analysis.filter_levels(price, pivots, atr_h1)`.
   - Thời gian thực: `update_mode == "streaming"` → `realtime: true`; khác (vd. `delayed_streaming_900`) → `realtime: false`, cảnh báo `DATA_DELAYED`.
   - Không có dữ liệu (mạng lỗi, HTTP lỗi, JSON hỏng, `totalCount` 0, thiếu `close`/`ATR|60`/một trong 3 `Recommend.All`, số không hữu hạn hoặc ≤ 0 với giá/ATR) → `ok: false`, `reason_code: NO_DATA`, thoát 2, **không có số nào**.
     Pivot null bị bỏ; không còn mức nào trong 2×ATR → `levels` rỗng (không phải lỗi).
2. **CLI** `python -m app.cli tv --symbol GOLD [--json]` theo hợp đồng JSON chung; trường `tv`: `symbol, source, screener, fetched_utc, fetched_vn, update_mode, realtime, bar_time_utc, price, price_mt5, atr_h1, rsi{h4,h1,m15}, score{h4,h1,m15}, bias{h4,h1,m15}, conclusion, pivots{s3..r3}, supports, resistances, supports_mt5, resistances_mt5, max_distance`.
   Mã mới trong `codes.py`: `NO_DATA`, `DATA_DELAYED`.
3. **Skill `xm-analyst`**: thay bước gọi công cụ MCP bằng `uv run python -m app.cli tv --symbol <MÃ> --json`; bỏ bảng ánh xạ `bias` của MCP; "lấy lúc" = `tv.fetched_vn`, cờ real-time/delayed lấy từ `tv.realtime`/`tv.update_mode`. Các bước `market`, `deviation`, kế hoạch giữ nguyên.
4. **Bỏ `.mcp.json`** (máy chủ không còn cài được). Test danh sách cho phép MCP của US-13 vẫn giữ (áp dụng nếu tệp xuất hiện lại).
5. **README**: bỏ bước duyệt máy chủ MCP; thêm kiểm nhanh `uv run python -m app.cli tv --symbol GOLD --json`.

## AC
1. `tv --json` trả đủ trường trên cho GOLD/EURUSD/USDJPY (thử thật trên cloud, ngoài pytest).
2. Test không dùng mạng: giả lập phản hồi máy quét (đủ, thiếu trường, mã sai, delayed, lỗi mạng, JSON hỏng, số không hữu hạn).
3. Ngưỡng `bias` ở biên ±0,1 đúng như trên; kết luận và mức lọc khớp `conclude`/`filter_levels`.
4. Chỉ `app/tv.py` nhập thư viện mạng (test quét `app/`).
5. Skill không còn nhắc công cụ MCP; vẫn qua test nội dung (chống bịa số, khuôn, kế hoạch).
6. `pytest -q` xanh trên 3.10 và 3.12; test tuân thủ xanh.
