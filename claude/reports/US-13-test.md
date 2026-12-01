# US-13 — Báo cáo kiểm thử

- **Story:** US-13 — Chốt chặn tuân thủ + CI
- **Nhánh:** `us-13` (commit review `021a362`) so với `main`
- **PR:** https://github.com/nguyenkha283/crypto-trading-bot/pull/2
- **Ngày:** 2026-12-01
- **Người kiểm:** agent review (Opus, high), worktree riêng, chưa thấy quá trình code

## Kết quả pytest -q (chạy lại trong phiên)
- Python 3.10: `13 passed` · Python 3.12: `13 passed`
- Sau khi điều phối sửa 3 phát hiện (mục cuối): `15 passed` trên cả 3.10 và 3.12.

## Đối chiếu AC

| AC | Kết luận | Bằng chứng |
|---|---|---|
| 1. Repo hiện tại (kể cả `claude/`) qua test tuân thủ | ĐẠT | `test_repo_is_compliant`; không thêm dấu `compliance: allow` nào để lách |
| 2. Test vĩnh viễn (`import selenium` dòng 3; ranh giới tên miền; `.md` có/không dấu) | ĐẠT | `test_library_import_reported_with_file_and_line`, `test_domain_boundaries`, `test_md_allow_marker`, `test_allow_marker_only_for_md`; reviewer thử thêm nhiều biến thể ngoài repo, đúng hết <!-- compliance: allow --> |
| 3. pytest xanh trên 3.10 và 3.12 trong phiên | ĐẠT | 13/13 (sau sửa 15/15) |
| 4. `DISCLAIMER` đúng nội dung | ĐẠT | `app/__init__.py:1`, `test_disclaimer_text` |
| 5. `.claude/settings.json` chặn công cụ trình duyệt + test | ĐẠT | 6 mục deny, 4 mục allow `Bash(... -m app.cli:*)`; cú pháp quyền hợp lệ |
| 6. `.mcp.json` danh sách cho phép có ca fail | ĐẠT | `test_mcp_json_allow_list_fails_on_unknown_server` |
| 7. `deploy.yml` chỉ thêm job `test`, `needs: test`, ghim SHA | ĐẠT | SHA `0ff4204d…` khớp tag v1.2.5 (kiểm bằng `git ls-remote`) |

"Việc cần làm" 1–9: đều ĐẠT. Luật cứng (không chạm XM, không tự động hóa trình duyệt, không bí mật, tương thích 3.10): ĐẠT.

## Phát hiện
- **nên sửa** — tệp văn bản không phải UTF-8 bị bỏ qua không báo (lỗ để lách). → **Đã sửa** (điều phối): giải mã `errors="replace"`, giữ phép kiểm byte NUL cho tệp nhị phân; thêm `test_non_utf8_text_is_still_scanned`.
- **nhỏ** — `rglob` duyệt cả `.git/.venv`, chưa bỏ `node_modules/`. → **Đã sửa**: `os.walk` cắt thư mục ngay khi duyệt, thêm `node_modules`.
- **nhỏ** — miễn mẫu thư viện cho `claude/` áp cho mọi loại tệp. → **Đã sửa**: chỉ miễn cho `.md`; thêm `test_claude_dir_exemption_only_for_md`.
- **nhỏ** — `\b` không bắt `playwright_stealth`, `seleniumwire`, `from mt5 import`. Để story sau. <!-- compliance: allow -->
- **nhỏ** — thông báo lỗi in nguyên regex. Để sau.
- **nhỏ** — chưa chặn `WebFetch` tới tên miền XM (ngoài brief). Để sau.

Kết luận chung: ĐẠT
