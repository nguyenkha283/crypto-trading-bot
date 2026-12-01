---
type: [software]
engine: python>=3.10      # code chạy trên 3.10+; kiểm trên 3.10 và 3.12
budget: can-bang          # tiet-kiem | can-bang | chat-luong
docs: none                # không có docs/; tài liệu điều phối nằm ở claude/ (bản gốc)
ceo_repo: ""
verify:
  code:
    - uv run --python 3.10 --with-requirements requirements.txt --with-requirements requirements-dev.txt pytest -q
    - uv run --python 3.12 --with-requirements requirements.txt --with-requirements requirements-dev.txt pytest -q
---
# Project conventions
- Tài liệu điều phối: `claude/` (00-to-chuc-phien-chat, 01-lo-trinh-mvp, 02-autopilot-mvp, decisions, briefs/, reviews/, reports/).
- Luật cứng: `CLAUDE.md` (do US-13 tạo) — không chạm XM, không công cụ trình duyệt, số chỉ lấy từ `python -m app.cli`.
- `app/` là Python thuần: không mạng, không LLM, thời gian hiện tại truyền vào làm tham số. Tiền dùng `Decimal`.
- Chỉ skill `.claude/skills/xm-analyst/` chạm MCP (`tradingview`).
- Mỗi story: nhánh `us-xx`, PR vào `main`, báo cáo `claude/reports/US-xx-code.md` / `-test.md`.
- GitHub Actions hết lượt: cổng merge = pytest trong phiên (3.10 + 3.12) + review Opus ĐẠT.
- Chưa có linter/typecheck (ruff, mypy) — chưa thêm trong MVP.
