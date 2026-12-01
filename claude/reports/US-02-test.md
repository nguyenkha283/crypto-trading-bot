# US-02 — Báo cáo kiểm thử

- **Story:** US-02 — Phân tích đa khung một mã
- **Nhánh:** `us-02` · **PR:** https://github.com/nguyenkha283/crypto-trading-bot/pull/4
- **Ngày:** 2026-12-01 · **Người kiểm:** agent review (Opus, high), worktree riêng, chưa thấy quá trình code; đối chiếu mã nguồn tradingview-mcp-server 0.8.1 (chỉ đọc)

## Vòng 1 (commit `863f875`) — KHÔNG ĐẠT
pytest 103 passed (3.10, 3.12). Blocker:
- **B1:** tradingview-mcp 0.8.1 khi TradingView lỗi/chặn âm thầm trả bộ nhớ đệm cũ tới 6 giờ (`TRADINGVIEW_MCP_STALE_TTL`, mặc định 21600 s, `core/services/screener_provider.py:440-455`), vẫn ghi `"timestamp": "real-time"`.
- **B2:** SKILL.md in "real-time" dựa vào hằng số đó.
Nên sửa: N1 CLI chạy bằng Python hệ thống không có pyyaml (Claude Code không kích hoạt venv); N2 `rsi` là object, `atr.value`/pivot có thể null. Nhỏ: `dev_spreads` 2 chữ số, mã viết thường. → Trả lại agent code sửa (lần 1).

## Vòng 2 (commit `71fdef7`) — ĐẠT
| Mục vòng 1 | Đã sửa | Bằng chứng |
|---|---|---|
| B1 | Có | `.mcp.json` có `env.TRADINGVIEW_MCP_STALE_TTL = "0"`; `_cache_get_stale()` trả `None` khi `stale_ttl <= 0` → hết lượt thử lại thì báo lỗi, không trả số cũ; test kiểm |
| B2 | Có | Dòng đầu khuôn: "lấy lúc HH:MM (giờ gọi công cụ), độ trễ: không rõ (công cụ không báo)"; xin giá BÁN XM khi thiếu |
| N1 | Có | Mọi lệnh trong SKILL.md là `uv run python -m app.cli …` (khớp quy tắc cho phép); README `uv venv` + `uv pip install -r requirements.txt`; đã thử trên bản sao sạch |
| N2 | Có | `rsi.value`; `atr.value` null → không có mức; bỏ pivot null |
| nhỏ | Có | `dev_spreads` 3 chữ số; `market`/`deviation` nhận mã viết thường |

### pytest
Python 3.10: `104 passed` · Python 3.12: `104 passed`.

### Đối chiếu tên trường với mã nguồn 0.8.1
`timeframes["4h"/"1h"/"15m"].bias` (Bullish/Bearish/Neutral), khung lỗi `{"error": …}`, `atr.value`, `rsi.value`, `support_resistance.{pivot, support_1..3, resistance_1..3}` (Pivot.M.Classic), `price_data.current_price`, sàn `TVC`/`FX_IDC` hợp lệ — đều khớp. 0.8.1 không có `delayed`/`data_age_seconds`.

### AC
| AC | Kết luận | Bằng chứng |
|---|---|---|
| 1. Kết luận theo `conclude`, có lý do | ĐẠT | 27 tổ hợp có test; SKILL cấm dùng `recommendation`/`alignment` của công cụ |
| 2. 2–3 hỗ trợ/kháng cự, lọc 2 × ATR H1 | ĐẠT (code) | biên đúng 2×ATR giữ, vượt bỏ, tối đa 3 mỗi phía; dữ liệu thật cần kiểm tay |
| 3. Điều kiện làm nhận định sai | ĐẠT | dòng "Sai khi" có hướng dẫn |
| 4. Giờ lấy dữ liệu + cờ độ trễ; đóng cửa / lệch > 3 spread đánh dấu | ĐẠT (lệch brief, đã ghi `decisions.md`) | 0.8.1 không báo độ trễ → ghi "không rõ"; tắt đệm cũ; kiểm dữ liệu cũ bằng `deviation`; đóng cửa → dừng; REJECT → không đưa mức |
| 5. GOLD, EURUSD, USDJPY | ĐẠT (code) | YAML có `tv_symbol`/`tv_exchange`; dữ liệu thật cần kiểm tay |
| 6. Chống bịa số | ĐẠT | mục "Chống bịa số" phủ lỗi, sai mã, null, MCP không chạy, đóng cửa |
| 7. Không gọi XM; `.mcp.json` chỉ `tradingview` | ĐẠT | test US-13 xanh; ghim `==0.8.1`, `--python 3.12` |

`risk` không đổi (so 6 lệnh giữa `main` và `us-02`). Luật cứng đạt.

### Phát hiện vòng 2
- nên sửa — câu "real-time" cũ trong `US-02-code.md` → **đã sửa** (điều phối).
- nên sửa — ghi quyết định AC4 / `STALE_TTL=0` vào `decisions.md` → **đã ghi** khi merge.
- nhỏ — SKILL chưa nói gì về `resolved_exchange`/`resolution_note`; "Sai khi" khi `levels` rỗng; `bias` Neutral cũng xuất hiện khi thiếu dữ liệu (ánh xạ `flat`, thận trọng). Để sau.

## Kiểm tra tay (bước 3.1, máy người dùng)
1. Duyệt máy chủ MCP `tradingview` lần đầu; `uvx … tradingview-mcp-server==0.8.1` chạy được trên Windows.
2. Làm theo README rồi `uv run python -m app.cli market --symbol GOLD --json` ra JSON; Claude Code không hỏi quyền lệnh này.
3. "phân tích GOLD / EURUSD / USDJPY": đúng khuôn, mọi số khớp công cụ/CLI.
4. **Rủi ro chính:** `coin_analysis(GOLD, TVC, 1h)` và `(EURUSD, FX_IDC, 1h)` có `atr.value` khác null không — nếu luôn null, skill không bao giờ đưa mức giá.
5. Pivot `Pivot.M.Classic` có nằm trong 2 × ATR H1 không — nếu thường không, cần chốt lại nguồn mức.
6. Tắt MCP / sai mã → nói không có dữ liệu, không đưa mức giá.
7. Giá XM lệch > 3 spread → đánh dấu, không có Hỗ trợ/Kháng cự; thiếu giá XM → có dòng xin giá bid.
8. Ghi 10–20 cặp (bid XM, giá TVC:GOLD) qua các phiên để chốt ngưỡng lệch.
9. Đối chiếu giờ mở/đóng và giờ nghỉ GOLD thật với `app/session.py`.
10. Hỏi cuối tuần → "thị trường đang đóng".

Kết luận chung: ĐẠT
