# US-11 — Danh mục lệnh ghi tay (báo cáo code)

Nhánh `us-11` (từ `phase2` sau US-01). Không chạm XM: lệnh do người dùng tự đặt trên trang thi rồi tự ghi vào bot.

## Đã làm
- `app/portfolio.py` (không mạng): `open_position`, `close_position`, `list_positions`, `open_risk_usd`, `mark`, `load/save`.
  - Tệp `data/portfolio.json` (đổi bằng `XMBOT_PORTFOLIO`), `schema_version` 1, `next_id` tăng dần (không tái sử dụng id).
  - Ghi nguyên tử: tệp tạm cùng thư mục + fsync + `os.replace`; lỗi giữa chừng không để tệp tạm. Tệp hỏng/sai schema -> `CONFIG_ERROR`, không ghi đè, không xóa.
  - Kiểm đầu vào: mã `spec_verified` (không thì `SPEC_UNVERIFIED`; mã lạ/chéo `UNSUPPORTED_SYMBOL`), lot theo `min_lot`/`lot_step`, SL/TP đúng phía -> `BAD_INPUT`.
  - Mọi số tiền qua `risk.calc_lot` (`loss_per_lot`); không có công thức tiền mới. P/L = `loss_per_lot(vào -> giá, spread=0)` x lot, dấu theo hướng. Rủi ro SL = `loss_per_lot(vào -> SL, spread mặc định)` x lot (giống `risk` cho cùng tham số).
  - Lệnh không SL: `NO_SL`, `open_risk_unlimited: true`, không cộng số cho lệnh đó.
- CLI: `pos-open`, `pos-close`, `pos-list [--all] [--json]` (tv gọi mỗi mã một lần; mã lỗi -> `floating_usd: null` + `NO_DATA` cho mã đó). Mã mới `NO_SL`, `POSITION_NOT_FOUND` trong `codes.py`.
- `plan`: `--open-risk` mặc định None. Gõ tay -> `open_risk_source: "flag"`; bỏ trống + có tệp -> lấy từ danh mục (`"portfolio"`); không tệp -> 0 (`"none"`, hành vi cũ). Danh mục có lệnh không SL và không có cờ tay -> từ chối `NO_SL` (exit 2).
- Skill `xm-analyst`: mục "Danh mục lệnh" (danh mục / ghi lệnh / đóng lệnh).
- `tests/conftest.py`: autouse trỏ `XMBOT_PORTFOLIO` vào thư mục tạm (test không bao giờ đụng `data/portfolio.json` thật).

## Quyết định cần biết
1. (Sửa sau review) Rủi ro mở mỗi lệnh = max(từ giá vào, từ giá hiện tại TradingView) tới SL, sàn 0; `plan` lấy giá qua `tv`, thiếu giá -> `OPEN_RISK_UNKNOWN` (nhập `--open-risk` tay). `plan` JSON/chữ có `open_risk_usd`, `open_risk_basis`, `open_risk_source`. Thêm `pos-sl` (lịch sử `sl_history`), `load()` kiểm mã trong config (CONFIG_ERROR), 458 test pass 3.10 + 3.12.
2. `--sl` của `pos-open` là tùy chọn (brief nói lệnh không SL phải được báo `NO_SL`); thiếu SL thì cảnh báo to.
3. `plan` từ chối `NO_SL` khi danh mục có lệnh không SL (không bịa số rủi ro); `--open-risk` tay vẫn ghi đè và không đọc tệp.
4. `result_usd` chưa gồm phí/swap; làm tròn 0,01.

## Kiểm thử
- `pytest -q`: 452 passed trên Python 3.10 và 3.12 (430 cũ + 22 test mới ở `tests/test_portfolio.py`).
- Chạy thật (tệp tạm, giá TradingView thật, 06/12): mở GOLD/EURUSD/GOLD không SL -> `pos-list` (thả nổi theo TradingView, rủi ro mở 52,80 USD + KHÔNG GIỚI HẠN do lệnh #3) -> `pos-close --id 1 --price 3795.5` = +24,20 USD -> `pos-list --all`; `pos-close --id 9` -> `POSITION_NOT_FOUND` (exit 2); SILVER -> `SPEC_UNVERIFIED` (exit 2); `plan` với lệnh không SL -> `NO_SL`, `open_risk_source: portfolio`.

```
#1 GOLD buy 0.044 lot · vào 3790 · SL 3780 · TP 3815 · thả nổi ước tính 22,18 USD (giá TradingView 3795.04, không phải giá XM) · tới SL 0,66 ATR · tới TP 0,87 ATR
#2 EURUSD sell 0.02 lot · vào 1.0850 · SL 1.0880 · TP không có · thả nổi ước tính 4,76 USD (giá TradingView 1.08262, không phải giá XM) · tới SL 4,22 ATR · tới TP -
#3 GOLD buy 0.01 lot · vào 3792 · SL KHÔNG CÓ · TP không có · thả nổi ước tính 3,04 USD (giá TradingView 3795.04, không phải giá XM) · tới SL - · tới TP -
Rủi ro mở nếu mọi SL chạm: 52,80 USD (từ giá vào, gồm spread) + KHÔNG GIỚI HẠN do lệnh không SL id 3 (NO_SL)
```
