# US-04 — Báo cáo kiểm thử

- **Story:** US-04 — Tính lot an toàn theo luật −20%
- **Nhánh:** `us-04` · **PR:** https://github.com/nguyenkha283/crypto-trading-bot/pull/3
- **Ngày:** 2026-12-01 · **Người kiểm:** agent review (Opus, high), worktree riêng, chưa thấy quá trình code

## Vòng 1 (commit `4ce16fe`) — KHÔNG ĐẠT
pytest 50 passed (3.10, 3.12); 14/14 ca bắt buộc đúng số. Blocker: không kiểm tra đầu vào — `--open-risk -100` cho lot 0,27, lỗ 74,93% biên mà vẫn báo "Lot an toàn"; `--spread -4` báo lỗ sai; `--spread -5` lỗi DivisionByZero. Nên sửa: chưa chặn khoảng `risk_pct` (thư viện nhận tỷ lệ, CLI nhận %), equity/đỉnh/vốn = 0 gây crash; lỗi tham số/cấu hình không in JSON và dùng mã thoát 2; biên/ngân sách làm tròn lên khi hiển thị. → Trả lại agent code sửa (lần 1).

## Vòng 2 (commit `3ca6e2a`) — ĐẠT
Cả 5 phát hiện vòng 1 đã sửa: đầu vào âm/NaN/inf/ngoài khoảng → `BAD_INPUT`; `calc_lot(risk_pct=25)` bị chặn; lỗi tham số/cấu hình in JSON (`BAD_INPUT`/`CONFIG_ERROR`), thoát 1; biên 859,999 hiện 59,99 USD / 29,99%.

### pytest
Python 3.10: `68 passed` · Python 3.12: `68 passed` (gồm test tuân thủ US-13).

### AC
| AC | Kết luận | Bằng chứng |
|---|---|---|
| 1. Biên USD và % | ĐẠT | vàng cơ bản 200 / 100%; ca US-03 192 / 90,56% |
| 2. Rủi ro ≤ risk-pct % biên | ĐẠT | fuzz 20.000 ca: luôn `loss_at_sl + open_risk ≤ risk_pct × buffer`, margin ≤ free_margin, lot lớn nhất có thể |
| 3. Trừ open-risk (từ giá hiện tại, có trong `--help`) | ĐẠT | open-risk 50 → `BUDGET_EXHAUSTED` |
| 4. Margin 1:100, lot làm tròn xuống, Decimal | ĐẠT | free-margin 200 → 0.05 / 178,75 `MARGIN_LIMITED`; 0.07 / 0.29 / 0.57 đúng |
| 5. Biên < 30% → `BUFFER_LOW` | ĐẠT | 860 (30%) không; 850 (25%) có |
| 6. Nâng đỉnh, `PEAK_RAISED` | ĐẠT | 1100/1000 → 1100; 950/950 → 1000 |
| 7. JSON đúng hợp đồng | ĐẠT | `schema_version` "1", `ok`, `reason_code`, `message`, `warnings`, object `risk` 14 trường số |
| 8. YAML đủ trường, `verified: false`, `spread_verified` | ĐẠT | 6 mã; GBPUSD/USDJPY/AUDUSD `spread_verified: false` |

### Ca kiểm tra bắt buộc (CLI `--json`)
| Ca | Kỳ vọng | Quan sát |
|---|---|---|
| Vàng cơ bản | 0.09, lỗ 49,95, margin 321,75 | 0.09 / 49.95 / 321.75 |
| EURUSD | 0.22, margin ≈ 241,43 | 0.22 / 241.43 |
| USDJPY theo giá SL, spread 0 | 0.14, lỗ ≈ 46,82, margin 140 | 0.14 / 46.82 / 140 |
| Đỉnh mới / đỉnh < vốn đầu | 1100 / 220; 1000 / 150 | đúng, có `PEAK_RAISED` |
| Chạm ngưỡng | `BREACHED`, lot 0 | đúng |
| Lệnh đang mở 50 | `BUDGET_EXHAUSTED` | đúng |
| Lot quá nhỏ | `LOT_BELOW_MIN` + lý do | đúng |
| Margin không đủ | 0.05 / 178,75 `MARGIN_LIMITED` | đúng |
| Bội số chính xác | 0.07 / 0.29 / 0.57 | đúng |
| Biên 30% / 25% | không / có `BUFFER_LOW` | đúng |
| Ca US-03 | 0.04, lỗ 43,40, ≈ 22,6% | 0.04 / 43.4 / 22.6 (buffer_pct 90,56 do cắt xuống) |
| EURGBP / FOO | `UNSUPPORTED_SYMBOL` | đúng |
| YAML hỏng | nêu mã + trường | `CONFIG_ERROR` "GOLD.contract_size: thiếu trường" |

### Phát hiện vòng 2
- nên sửa — giá trị ≥ 1e26 gây traceback khi định dạng → **đã sửa sau review**: `calc_lot` từ chối giá trị > 1e9 (`BAD_INPUT`).
- nên sửa — cùng `BAD_INPUT` nhưng mã thoát 1 hoặc 2 → **đã sửa sau review**: `BAD_INPUT`/`CONFIG_ERROR` luôn thoát 1; 2 chỉ dành cho từ chối.
- nên sửa — ghi hợp đồng JSON mới vào `decisions.md` → điều phối ghi khi merge.
- nhỏ — JSON lỗi thiếu khóa `risk`/`disclaimer` → **đã sửa sau review**.
- nhỏ — `calc_lot` nhận chuỗi không phải số ném lỗi → **đã sửa sau review**: trả `BAD_INPUT`.
- nhỏ — `--risk-pct` 25–100 được nhận không cảnh báo (brief cho phép).

Kết luận chung: ĐẠT
