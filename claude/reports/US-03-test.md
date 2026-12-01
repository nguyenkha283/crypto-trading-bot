# US-03 — Báo cáo kiểm thử (kèm review cuối MVP cả 4 story)

- **Story:** US-03 — Kế hoạch lệnh (ghép US-02 + US-04)
- **Nhánh:** `us-03` (review ở `0833475`, sửa sau review ở `9d92f80`) · **PR:** https://github.com/nguyenkha283/crypto-trading-bot/pull/5
- **Ngày:** 2026-12-01 · **Người kiểm:** agent review (Opus, high), worktree riêng, chưa thấy quá trình code

## pytest
Lúc review: 145 passed trên 3.10 và 3.12. Sau sửa: **154 passed** trên 3.10 và 3.12 (điều phối chạy lại).
Fuzz 20.000 ca `plan()` (5 mã, mua/bán, lệch 0–4 spread, mức có chữ số lẻ): 0 ca lot khác `risk.calc_lot`, 0 ca R:R < 1,5 mà vẫn ok, 0 ca vượt trần 25%, 0 ca sai loại lệnh. Sau sửa, tính lại từ số kiểu MT5 sẽ gõ: 0 ca vượt trần, 0 ca R:R < 1,5 (trước sửa: 51 ca vượt trần dưới 0,01 USD).

## AC
| AC | Kết luận | Bằng chứng |
|---|---|---|
| 1. Đủ mã, loại lệnh, hướng, vào, SL, TP, lot, R:R | ĐẠT | ví dụ chính, bản chữ và JSON |
| 2. Chỉ khi R:R ≥ 1,5; in 2 chữ số | ĐẠT | so sánh chính xác `num < 1.5 × den`; 1,50 nhận, 1,49 từ chối; hiển thị cắt xuống |
| 3. Hạn hiệu lực giờ VN + giờ máy chủ | ĐẠT | 03:40 29/11 VN = 22:40 28/11 (GMT+2); tháng 7 → GMT+3; ngày đổi giờ 2026/2027 đúng quy ước; `config/xm_server_time.yaml` `verified: false` |
| 4. Giá XM bắt buộc; > 3 spread từ chối; 1–3 spread dời + cảnh báo; nhắc đối chiếu | ĐẠT | thiếu `--xm-price` → `BAD_INPUT` thoát 1; 4 spread → `PRICE_DEVIATION`; 2 và 3 spread → dời đúng `dev`, `shifted: true` |
| 5. Lot luôn từ `risk.calc_lot` | ĐẠT | test + fuzz 0 lệch |
| 6. Vào/SL/TP/lot kiểu MT5 | ĐẠT | `3575.30`, `1.09740`, `150.000`, `0.04`, cả phía bán; sau sửa, số tính = số in |
| 7. Biên < 30% → `BUFFER_LOW`, có cờ ghi đè | ĐẠT | 25% và 29,99% từ chối; `--allow-low-buffer` → ok + cảnh báo; đúng 30% không từ chối |

## Ca kiểm tra (CLI `plan --json`)
| Ca | Kỳ vọng | Quan sát |
|---|---|---|
| Buy GOLD 3575.3/3565/3597, eq 1040, đỉnh 1060, tv 3575.0, xm 3575.4, 23:40 28/11 | MARKET, 0.04, lỗ 43,40, R:R 1,94, biên sau 148,60, 03:40 VN = 22:40 máy chủ | đúng (chạy lại sau sửa: giống hệt) |
| R:R ≈ 1,2 | `RR_TOO_LOW` | "R:R 1,21 thấp hơn 1,5" |
| R:R 1,500 / 1,499 | nhận / từ chối | đúng |
| Buy sl > entry; sell tp > entry; tp == entry | `BAD_LEVELS` | đúng |
| Lệch 2 spread (mua, bán, USDJPY) | dời đúng `dev`, lot tính lại | đúng |
| Lệch 4 spread | `PRICE_DEVIATION` | đúng |
| Loại lệnh 4 kiểu + biên 1 spread | đúng | đúng |
| `--order market` cách 2 spread | `PRICE_DEVIATION` | đúng |
| USDJPY theo giá SL | lỗ/lot 347,83 → 0.13 | đúng |
| `MARGIN_LIMITED` | ok=true | đúng |
| Lỗi `calc_lot` chuyển nguyên | `BREACHED`/`BUDGET_EXHAUSTED`/`LOT_BELOW_MIN`/`UNSUPPORTED_SYMBOL` | đúng |
| `sl-offset` | SL = mức ∓ max(spread, 0,5×ATR), làm tròn ra xa giá | đúng |

Thứ tự luật 1→9 khớp brief; mã thoát đúng hợp đồng (0 ok, 1 lỗi đầu vào/cấu hình, 2 từ chối).

## Review cuối MVP (cả 4 story)
- Tuân thủ: không có mã truy cập XM hay thư viện trình duyệt (bộ quét US-13 xanh); `.claude/settings.json` chặn 6 công cụ trình duyệt/điều khiển máy; `.mcp.json` chỉ `tradingview`, ghim 0.8.1, `TRADINGVIEW_MCP_STALE_TTL=0`; `CLAUDE.md` 3 luật cứng.
- Hợp đồng JSON thống nhất ở cả 7 lệnh (`risk, conclude, levels, market, deviation, plan, sl-offset`).
- Python 3.10: pytest xanh, ruff target py310 sạch. Không có bí mật.
- README Windows mạch lạc từ đầu đến cuối (sau sửa đã có `plan`, `sl-offset`, câu hỏi mẫu "kế hoạch …").

## Phát hiện
**Blocker:** không có.
**Nên sửa — đã sửa trước khi merge:**
1. Mô tả skill thiếu "kế hoạch" → câu hỏi kế hoạch có thể không kích hoạt skill. **Đã thêm.**
2. README thiếu `plan`/`sl-offset` và câu hỏi mẫu; còn câu cũ "chưa có code", "Daily Arena". **Đã sửa.**
3. Vào/SL/TP chưa làm tròn theo `digits` trước khi tính → số gõ có thể vượt trần < 0,01 USD. **Đã sửa** (SL ra xa, TP về phía entry; fuzz lại 0 ca vượt).
**Nhỏ — đã sửa:** mã chéo bị từ chối ngay bước 1; `RR_TOO_LOW` có trường `rr` cấu trúc; thêm `dev_mt5` (tránh `5e-05`); skill dùng `sl_offset.sl_mt5` và in khối phân tích US-02 trước khuôn kế hoạch.
**Nhỏ — để sau:** giờ hè xấp xỉ theo 00:00 UTC (lệch 1 giờ vào sáng Chủ nhật, thị trường đóng); `buffer_after` chưa trừ `open_risk` (đúng định nghĩa brief); bản chữ trộn kiểu số ở dòng "đã dời"; `WebFetch` tới tên miền XM chưa bị chặn.

## Kiểm tra tay (bước 3.1)
1. Gửi ảnh Specification tài khoản thi; sửa `config/instruments.yaml`, đổi `verified: true` (cổng bắt buộc).
2. Đối chiếu đồng hồ máy chủ trên trang thi với `expires_server`; đổi `verified: true` trong `config/xm_server_time.yaml`.
3. "kế hoạch GOLD / EURUSD / USDJPY, equity …, đỉnh …, giá XM …": skill được kích hoạt, gọi `sl-offset` rồi `plan`, số khớp JSON.
4. Gõ `entry_mt5`/`sl_mt5`/`tp_mt5`/`lot_mt5` vào trang thi (một lệnh MARKET, một lệnh chờ): trang nhận đúng số chữ số và bước lot.
5. Ca phải từ chối: ĐỨNG NGOÀI, thiếu giá XM, lệch > 3 spread, biên < 30%.
6. Đo lại spread GOLD/EURUSD/USDJPY để chỉnh `spread_ref` và ngưỡng 1/3 spread.

Kết luận chung: ĐẠT
