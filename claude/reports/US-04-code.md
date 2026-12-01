# US-04 — báo cáo code

## Đã làm
- `app/codes.py` (bộ mã + schema_version), `app/instruments.py` (đọc/kiểm tra YAML, lỗi nêu mã + trường), `app/risk.py` (`calc_lot`, toàn Decimal, lot làm tròn xuống theo `lot_step`), `app/fmt.py`, `app/cli.py` (+ `app/__main__.py`), `config/instruments.yaml`.
- CLI `python -m app.cli risk ...` có `--json`; thoát 0 khi ok, 2 khi từ chối. `--help` ghi giá bid, spread là đệm bảo thủ, `--open-risk` tính từ giá hiện tại.
- Test: `tests/test_instruments.py`, `tests/test_risk.py`, `tests/test_cli_risk.py` — đủ mọi dòng "Ca kiểm tra bắt buộc" và AC 1–8; CLI test cho vàng, USDJPY, margin, breach, US-03, mã chéo, bội số chính xác, text/help.

## pytest
- Python 3.10: `50 passed in 1.00s`
- Python 3.12: `50 passed in 0.99s` (gồm test tuân thủ US-13)

## Lệch / diễn giải so với brief
- Hàm định dạng MT5 có tên chính `mt5_num` (alias `mt5` giữ trong `fmt.py`): bộ quét US-13 cấm cụm `import mt5`, nên module khác không import tên `mt5`.
- JSON: các trường số nằm trong object `risk` (theo "Trường `risk`"); thêm khóa `disclaimer`. Trường chưa tính được (bị từ chối sớm) là `null`.
- `MARGIN_LIMITED`: `ok=true`, `reason_code="MARGIN_LIMITED"` (cũng có trong `warnings`); `reason_code="OK"` cho ca không bị giới hạn.
- `risk_pct`/`max_margin_pct` của `calc_lot` là tỷ lệ (0.25); CLI nhận phần trăm (25) và chia 100.
- Cảnh báo `verified: false` chỉ ở bản chữ, không thêm mã mới vào `warnings` JSON (bộ mã cố định); trường `risk.verified` báo trạng thái.
- Đổi tiền: tiền làm tròn 2 chữ số (half-up), lot theo lot_step (xuống), % 2 chữ số.
