# Bot phân tích & gợi ý giao dịch — cuộc thi demo XM

Bot phân tích thị trường và gợi ý kế hoạch lệnh cho cuộc thi demo XM (chỉ Demo Weekly).
Bot **chỉ gợi ý**; mọi lệnh do người dùng tự đặt bằng tay trên trang thi. Bot không đăng nhập,
đọc hay đặt lệnh trên XM.

- User stories: https://claude.ai/artifact/DkfRptxQ98bN2bwpfQeM6u
- Cách làm việc giữa các phiên Claude: `claude/00-to-chuc-phien-chat.md`; lộ trình: `claude/01-lo-trinh-mvp.md`; quyết định: `claude/decisions.md`

## Trạng thái

MVP gồm: tính lot an toàn (`risk`), phân tích đa khung (`tv`, `conclude`, `levels`, `market`, `deviation`) và kế hoạch lệnh
(`plan`, `sl-offset`), kèm kỹ năng Claude Code `xm-analyst`. Phần deploy lên Oracle vẫn giữ nguyên.

## Dùng trên Windows (phân tích bằng Claude Code)

Phần này dành cho máy Windows của người dùng. Dữ liệu TradingView lấy bằng lệnh `tv` của CLI (máy quét công khai,
miễn phí, không cần khóa hay máy chủ MCP; gói `tradingview-mcp-server` cũ đã bị gỡ khỏi PyPI).

1. Cài Python 3.12 từ python.org, tick **Add python.exe to PATH** khi cài.
2. Cài uv, mở PowerShell và chạy:
   `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
3. Tải repo: `git clone https://github.com/nguyenkha283/crypto-trading-bot` rồi `cd crypto-trading-bot`.
4. Tạo môi trường và cài thư viện: `uv venv`, sau đó `uv pip install -r requirements.txt`.
5. Mở Claude Code tại thư mục repo (không cần duyệt máy chủ MCP nào).
6. Kỹ năng gọi CLI bằng `uv run python -m app.cli ...` nên **không cần kích hoạt môi trường ảo**.
   Kiểm tra nhanh: `uv run python -m app.cli market --symbol GOLD --json` và
   `uv run python -m app.cli tv --symbol GOLD --json` (giá, ATR H1, xu hướng H4/H1/M15, kết luận, hỗ trợ/kháng cự).
7. Hỏi thử: "phân tích GOLD", "phân tích EURUSD", "phân tích USDJPY". Kỹ năng `xm-analyst`
   (`.claude/skills/xm-analyst/SKILL.md`) sẽ gọi `uv run python -m app.cli tv` để lấy dữ liệu TradingView, kết luận
   và lọc mức giá, rồi trả lời theo khuôn cố định. Có giá XM (giá bán) thì thêm vào câu hỏi để kiểm lệch giá.

Các lệnh CLI dùng được riêng: `uv run python -m app.cli tv|conclude|levels|market|deviation|risk|plan|sl-offset ... --json`.
Hỏi kế hoạch: "kế hoạch GOLD, equity 1040, đỉnh 1060, giá XM 3575.4" (giá XM là giá BÁN, bắt buộc). Kỹ năng trả về
loại lệnh, vào/SL/TP và lot (gõ y nguyên vào trang thi), R:R, lỗ nếu dính SL, biên còn lại và hạn hiệu lực giờ VN và giờ máy chủ XM.
Bot chỉ gợi ý; bạn tự đặt lệnh trên trang thi.

## Deploy lên Oracle

Đẩy code lên `main` → GitHub Actions SSH vào máy Oracle, đồng bộ code và chạy
`deploy/install.sh`. Script cài thư viện trong `requirements.txt` rồi cài và khởi động lại
mọi dịch vụ trong `deploy/systemd/`. Hướng dẫn cài lần đầu: `deploy/README.md`.
