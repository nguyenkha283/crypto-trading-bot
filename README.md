# Bot phân tích & gợi ý giao dịch — cuộc thi demo XM

Bot phân tích thị trường và gợi ý kế hoạch lệnh cho cuộc thi demo XM (chỉ Demo Weekly).
Bot **chỉ gợi ý**; mọi lệnh do người dùng tự đặt bằng tay trên trang thi. Bot không đăng nhập,
đọc hay đặt lệnh trên XM.

- User stories: https://claude.ai/artifact/DkfRptxQ98bN2bwpfQeM6u
- Cách làm việc giữa các phiên Claude: `claude/00-to-chuc-phien-chat.md`; lộ trình: `claude/01-lo-trinh-mvp.md`; quyết định: `claude/decisions.md`

## Trạng thái

MVP (nhánh `main`): tính lot an toàn (`risk`), phân tích đa khung (`tv`, `conclude`, `levels`, `market`, `deviation`) và kế hoạch lệnh
(`plan`, `sl-offset`), kèm kỹ năng Claude Code `xm-analyst`.

Phase 2 (nhánh `phase2`, chờ người dùng trải nghiệm rồi mới gộp vào `main`): 17 mã và `scan`, lịch kinh tế (`news-calendar`, chặn quanh tin mạnh),
backtest và walk-forward, thống kê quá khứ (`prob`), danh mục lệnh ghi tay (`pos-*`), gợi ý đóng lệnh (`pos-advice`), tin tức chữ trong skill
và bot Telegram chạy trên Oracle. Tóm tắt và hướng dẫn trải nghiệm: `claude/reports/Phase2-build.md`.

**Lưu ý quan trọng:** backtest và walk-forward cho thấy quy tắc hiện tại **chưa có lợi thế** (kỳ vọng ròng âm sau spread). Mọi khuyến nghị
mang nhãn `edge_status: unproven`. Bot là công cụ kỷ luật và quản lý rủi ro, không phải lời hứa lợi nhuận.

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

Danh mục lệnh ghi tay (US-11): `pos-open`, `pos-close`, `pos-sl` (dời SL), `pos-list`; tệp `data/portfolio.json` (đổi bằng `XMBOT_PORTFOLIO`). Lệnh `risk` KHÔNG đọc danh mục: bạn tự truyền `--open-risk`; chỉ `plan` tự lấy rủi ro mở từ danh mục (tính từ giá hiện tại TradingView; thiếu giá thì từ chối `OPEN_RISK_UNKNOWN`). Tệp không có khóa (một người dùng, một tiến trình mỗi lần; ghi nguyên tử).

## Nhiều mã và `scan` (Phase 2, US-01)

`uv run python -m app.cli scan [--symbols A,B] [--top 5] [--json]` quét danh sách mã, xếp hạng cơ hội MUA/BÁN theo quy tắc viết sẵn
(khóa: R:R, độ mạnh H4+H1, không có tin High trong 4 giờ), mỗi mục có lý do, backtest (đệm do lệnh `backtest --mode h4h1` ghi vào
`data/cache/backtest_<MÃ>.json`) và tin sắp ra. `scan` không tính lot. Hỏi: "khuyến nghị hôm nay".

Mã (`config/instruments.yaml`): GOLD, EURUSD, GBPUSD, USDJPY, AUDUSD (đã có Specification thật, tính lot được) và mã mới USDCAD, USDCHF, NZDUSD,
EURGBP, EURJPY, GBPJPY, AUDJPY, SILVER, OIL, US30, GER40, BTCUSD. Mã mới có `spec_verified: false`: bot quét, phân tích và backtest được,
nhưng `risk`/`plan` từ chối `SPEC_UNVERIFIED`. Mã chéo (EURGBP, EURJPY, GBPJPY, AUDJPY) chỉ được quét trong `scan`: chưa hỗ trợ `tv`, `backtest` và tính lot (`UNSUPPORTED_SYMBOL`).
US500, US100 chưa có (không tìm được nguồn TradingView thời gian thực), xem `claude/reports/US-01-code.md`.

**Mở tính lot cho mã mới:** chụp màn hình Specification của mã đó trên app XM (contract size, lot step, lot tối thiểu) và gửi cho Claude;
điền `contract_size`, `lot_step`, `min_lot`, đổi `spec_verified: true` trong `config/instruments.yaml`. Không bao giờ đoán các số này.

## Tin tức chữ (US-16)

Khi bạn hỏi Claude Code "tin tức EURUSD" hoặc "news GOLD", skill `xm-analyst` có thể tóm tắt tối đa 5 ý tin 24 giờ qua (WebSearch, tối đa 2 lượt),
mỗi ý kèm tên trang, liên kết và giờ đăng. Đây chỉ là bối cảnh: không đổi kết luận, mức giá, lot hay quyết định từ chối của CLI.
Phần này **chỉ có khi hỏi qua Claude Code**, không có trên Telegram (Telegram chỉ gửi tiêu đề lịch kinh tế). Không có WebSearch thì bỏ phần này và nói rõ.

## Bot Telegram (US-18)

`python -m app.telegram_bot` chạy long polling (không mở cổng, không LLM, chỉ trả lời `TELEGRAM_CHAT_ID`). Lệnh: `/scan`, `/phantich MÃ`,
`/kehoach MÃ buy|sell vào SL TP giáTV giáXM equity đỉnh`, `/open`, `/close`, `/danhmuc`, `/goiy`, `/help`; tự gửi gợi ý đóng lệnh mới mỗi 15 phút
và tóm tắt 07:30 giờ VN ngày thường. Cài trên Oracle: `deploy/README-oracle.md` (dịch vụ `deploy/systemd/xm-bot.service`).

## Deploy lên Oracle

Đẩy code lên `main` → GitHub Actions SSH vào máy Oracle, đồng bộ code và chạy
`deploy/install.sh`. Script cài thư viện trong `requirements.txt` rồi cài và khởi động lại
mọi dịch vụ trong `deploy/systemd/`. Hướng dẫn cài lần đầu: `deploy/README.md`.
