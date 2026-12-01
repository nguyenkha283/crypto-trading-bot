# US-13 — Báo cáo code

## Đã làm
- `tests/compliance.py`: hàm `scan(root)` trả `list[Violation]` (tệp, dòng, mẫu); hai danh sách mẫu là hằng ở đầu tệp; ngoại lệ đúng brief (`.md` + `compliance: allow`, `claude/` và `.claude/settings.json` không quét mẫu thư viện).
- `tests/test_compliance.py`: 13 test phủ mọi AC (repo sạch, `import` thư viện ở dòng 3 trong `tmp_path`, ranh giới `my.xml`/`abcxm.com`, `.md` có/không dấu, ngoại lệ, `.mcp.json` ca fail, settings deny, DISCLAIMER).
- `app/__init__.py` (DISCLAIMER), `.claude/settings.json`, `CLAUDE.md`, `requirements.txt` (pyyaml), `requirements-dev.txt` (pytest), `.github/workflows/ci.yml`, `tests/__init__.py`.
- `deploy.yml`: chỉ thêm job `test`, `needs: test`, ghim SHA `appleboy/ssh-action` (# v1.2.5).

## Kết quả pytest -q
- Python 3.10: `13 passed in 0.05s`
- Python 3.12: `13 passed in 0.06s`

## Lệch so với brief
- Không có: các dòng tài liệu nhắc tên miền XM hiện có đã mang sẵn dấu `compliance: allow`, nên không phải thêm dấu nào.
- Chuỗi mẫu trong tệp test được ghép từ nhiều mảnh để chính tệp test không bị quét trúng.
