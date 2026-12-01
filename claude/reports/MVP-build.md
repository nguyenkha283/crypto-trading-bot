# MVP build — báo cáo autopilot

**Ngày:** 2026-12-01 · **Trạng thái:** ✅ xong bước 1.3 và giai đoạn 2 (2.1–2.4). 4 story đã merge vào `main`.
**Cách chạy:** một phiên điều phối (Opus) + plugin crew. Code: implementer (Sonnet, medium). Việc máy móc: grunt (Haiku). Review: reviewer (Opus, high), mỗi vòng một agent mới chưa thấy quá trình code. Không cần tới agent gỡ lỗi (Opus xhigh).

## 1. Bốn PR

| Story | PR | Kết quả review | Trạng thái |
|---|---|---|---|
| US-13 Chốt chặn tuân thủ + CI | [#2](https://github.com/nguyenkha283/crypto-trading-bot/pull/2) | ĐẠT ngay vòng 1 (7/7 AC). Điều phối sửa thêm 1 điểm "nên sửa": bộ quét bỏ sót tệp không phải UTF-8 | Đã merge (squash `a176e77`) |
| US-04 Tính lot an toàn | [#3](https://github.com/nguyenkha283/crypto-trading-bot/pull/3) | Vòng 1 KHÔNG ĐẠT: `--open-risk`/`--spread` âm làm lot vượt trần 25%. Vòng 2 ĐẠT 8/8 AC, fuzz 20.000 ca không vượt trần | Đã merge (`43f22dc`) |
| US-02 Phân tích đa khung | [#4](https://github.com/nguyenkha283/crypto-trading-bot/pull/4) | Vòng 1 KHÔNG ĐẠT: tradingview-mcp âm thầm trả dữ liệu cũ tới 6 giờ, nhãn "real-time" là hằng số. Vòng 2 ĐẠT 7/7 AC | Đã merge (`34fb0f5`) |
| US-03 Kế hoạch lệnh (kèm review cuối MVP) | [#5](https://github.com/nguyenkha283/crypto-trading-bot/pull/5) | ĐẠT ngay vòng 1 (7/7 AC). Sửa 3 điểm "nên sửa" trước khi merge, quan trọng nhất là làm tròn mức giá theo `digits` trước khi tính lot | Đã merge (`1384e88`) |

Không story nào phải dừng ở bước B5. Báo cáo chi tiết: `claude/reports/US-xx-code.md` và `US-xx-test.md`.

**pytest cuối trên `main` (`1384e88`), chạy trong phiên:** Python 3.10 `154 passed` · Python 3.12 `154 passed`.
GitHub Actions hết lượt nên CI trên GitHub không chạy. `.github/workflows/ci.yml` (3.10 + 3.12) đã sẵn để dùng khi Actions có lượt lại.

## 2. Thay đổi so với brief

- **Bước A:** ghim `tradingview-mcp-server==0.8.1`, bản mới nhất trên PyPI ngày 01/12 (review S1 nhắc 0.9.0, là bản trên repo, chưa lên PyPI). `appleboy/ssh-action` ghim theo SHA của v1.2.5.
- **Bỏ bước architect của crew:** brief đã qua review S1 và đủ chi tiết để làm kế hoạch, nên không tạo `.claude/plans/`.
- **US-13:** thư mục `claude/` chỉ được miễn mẫu thư viện **cho tệp `.md`** (brief miễn cho mọi tệp); bộ quét vẫn quét tệp không phải UTF-8.
- **US-04:**
  - Số trong JSON nằm trong object `risk`.
  - `MARGIN_LIMITED` là `reason_code` khi `ok=true`.
  - Thêm mã `BAD_INPUT` và `CONFIG_ERROR`. Mã thoát: 0 ok, 1 lỗi đầu vào/cấu hình, 2 bị từ chối.
  - `calc_lot` nhận tỷ lệ (0.25), CLI nhận phần trăm (25).
  - Biên, % biên và ngân sách hiển thị làm tròn **xuống**, nên ca US-03 hiện 90,56% thay vì 90,57%.
  - Hàm định dạng tên là `mt5_num`, vì bộ quét cấm cụm `import mt5`.
- **US-02 — AC4:** tradingview-mcp 0.8.1 **không** có `delayed`/`data_age_seconds`; review S1 mục 2.2 không đúng với bản này. Đã chốt:
  - `.mcp.json` đặt `TRADINGVIEW_MCP_STALE_TTL=0` để tắt đệm cũ tới 6 giờ.
  - Skill ghi "lấy lúc = giờ gọi công cụ, độ trễ: không rõ".
  - Dữ liệu cũ được phát hiện bằng `deviation` so với giá bid XM.
  - Skill gọi CLI bằng `uv run python -m app.cli` vì Claude Code không kích hoạt venv.
- **US-03:**
  - Thêm lệnh `sl-offset` để skill không phải tự tính SL.
  - Khi bị từ chối thì `plan: null`; `RR_TOO_LOW` có object `rr`; thêm `dev_mt5`.
  - Vào/SL/TP làm tròn theo `digits` trước khi tính (SL ra xa entry, TP về phía entry).
  - Mã chéo bị từ chối ngay bước 1.
  - Giờ hè của máy chủ XM tính xấp xỉ, đổi lúc 00:00 UTC, ghi trong `config/xm_server_time.yaml` với `verified: false`.
- **Hook tự kiểm của crew (`.claude/crew-hooks.json`) chưa bật**, vì cần bạn đồng ý. Muốn bật thì chạy lại `/crew:init-project`.

## 3. Cài trên Windows từng bước

1. **Python 3.12:** tải từ python.org (Windows installer 64-bit). Khi cài, tick **"Add python.exe to PATH"**. Kiểm tra trong PowerShell:
   ```powershell
   python --version
   ```
   Kết quả phải là 3.12.x. Không dùng 3.14, vì tradingview-mcp không hỗ trợ.
2. **Git:** nếu chưa có, cài Git for Windows từ git-scm.com.
3. **uv:** mở PowerShell và chạy:
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
   Đóng PowerShell, mở lại rồi gõ `uv --version` để kiểm tra.
4. **Lấy repo và cài thư viện:**
   ```powershell
   cd $HOME
   git clone https://github.com/nguyenkha283/crypto-trading-bot
   cd crypto-trading-bot
   uv venv
   uv pip install -r requirements.txt
   uv run python -m app.cli market --symbol GOLD --json
   ```
   Lệnh cuối phải in ra một khối JSON. Nếu báo lỗi `yaml`, chạy lại lệnh `uv pip install`.
   Sau khi repo chuyển private, `git clone` sẽ hỏi đăng nhập GitHub (Git Credential Manager mở trình duyệt).
5. **Mở Claude Code tại repo:** cài Claude Code (bản desktop, hoặc `npm install -g @anthropic-ai/claude-code`). Mở thư mục `crypto-trading-bot` trong app, hoặc chạy `claude` trong PowerShell tại thư mục đó.
6. **Duyệt MCP:** lần đầu, Claude Code hỏi có dùng máy chủ MCP `tradingview` của dự án (khai báo trong `.mcp.json`) không. Chọn **đồng ý**.
   - Lần chạy đầu, `uvx` tự tải Python 3.12 và `tradingview-mcp-server==0.8.1`, mất khoảng 1 phút.
   - Gõ `/mcp` để xem `tradingview` đã ở trạng thái *connected* chưa.
   - Lệnh `uv run python -m app.cli …` đã được cho phép sẵn trong `.claude/settings.json`. Công cụ trình duyệt bị chặn.
7. **Hỏi thử:**
   - `phân tích GOLD`
   - `phân tích EURUSD, giá XM 1.09724`
   - `kế hoạch GOLD, equity 1040, đỉnh 1060, giá XM 3575.4` (giá XM là giá **BÁN**, bắt buộc khi hỏi kế hoạch)

## 4. Danh sách kiểm tra tay cho bước 3.1

**Cổng trước khi chạy thử** (từ `claude/02-autopilot-mvp.md`):
- [ ] Gửi ảnh *Specification* của GOLD, EURUSD, GBPUSD, USDJPY, AUDUSD **trên tài khoản thi** (loại tài khoản, hậu tố tên mã, contract size, digits, min lot, lot step). Cập nhật `config/instruments.yaml` rồi đổi `verified: true` và `verified_on`.
- [ ] Đo spread GBPUSD, USDJPY, AUDUSD (đang là ước lượng, `spread_verified: false`).
- [ ] Đối chiếu đồng hồ máy chủ trên trang thi với dòng "giờ máy chủ XM" của kế hoạch (bây giờ là GMT+2) rồi đổi `verified: true` trong `config/xm_server_time.yaml`.

**Bảng lệch giá XM ↔ TV:**
- [ ] Ghi 10–20 cặp (giá BÁN trên XM, giá TradingView mà bot báo) cho GOLD và EURUSD vào phiên Á, Âu, Mỹ, vào `claude/journal/chay-thu.md`. Cách lấy: hỏi "phân tích GOLD, giá XM <giá bán>"; dòng "Giá XM … lệch …" cho ra độ lệch.
- [ ] Trung vị |lệch| ≤ 1 spread (GOLD 0,55; EURUSD 0,00019) thì giữ `TVC:GOLD`/`FX_IDC`. Nếu lệch ổn định một chiều thì báo S8 để chỉnh ngưỡng 1/3 spread.

**So "lỗ nếu dính SL" với MT5:**
- [ ] Trên tài khoản **demo thường** (không phải tài khoản thi), với 3 kế hoạch (GOLD, EURUSD, USDJPY):
  1. Mở lệnh đúng lot.
  2. Kéo SL tới `sl_mt5`.
  3. Ghi số lỗ MT5 hiển thị và so với "Lỗ nếu dính SL" của bot.
  - Lệch ≤ 1–2% thì đạt. Lệch khoảng 100 lần nghĩa là sai `contract_size` (tài khoản Micro).
- [ ] Gõ `entry_mt5`/`sl_mt5`/`tp_mt5`/`lot_mt5` y nguyên vào trang đặt lệnh, với một lệnh MARKET và một lệnh chờ. Trang phải nhận đúng số chữ số và bước lot.

**Chạy thử 3 mã** (GOLD, EURUSD, USDJPY):
- [ ] `/mcp` cho thấy `tradingview` đã kết nối; Claude Code không hỏi quyền khi gọi `uv run python -m app.cli …`.
- [ ] "phân tích …" trả đúng khuôn:
  - kết luận TĂNG/GIẢM/ĐỨNG NGOÀI;
  - 2–3 hỗ trợ/kháng cự;
  - dòng "Sai khi";
  - "độ trễ: không rõ";
  - mọi số khớp kết quả công cụ.
- [ ] **Rủi ro chính:** `atr.value` của `coin_analysis` (khung 1h) cho GOLD/TVC và EURUSD/FX_IDC phải khác null. Nếu luôn null thì bot không bao giờ đưa mức giá; báo S8.
- [ ] Đếm số mức hỗ trợ/kháng cự còn lại sau bộ lọc 2 × ATR H1. Pivot `Pivot.M.Classic` có thể là pivot tháng nằm xa giá; nếu thường chỉ còn 0–1 mức thì báo S8 để đổi nguồn mức.
- [ ] "kế hoạch …" cho cả 3 mã: skill gọi `sl-offset` rồi `plan`; có loại lệnh, vào/SL/TP/lot kiểu MT5, R:R 2 chữ số và hạn hiệu lực theo cả giờ VN lẫn giờ máy chủ.
- [ ] Các ca phải từ chối:
  - kết luận ĐỨNG NGOÀI;
  - thiếu giá XM (bot phải hỏi lại);
  - giá XM lệch > 3 spread;
  - biên < 30%;
  - hỏi vào cuối tuần (phải trả "thị trường đang đóng");
  - tắt MCP hoặc đặt sai mã (phải nói không có dữ liệu, không đưa số nào).
- [ ] Ghi gợi ý sai hoặc khó hiểu vào `claude/journal/chay-thu.md`.

**Việc song song** (từ `02-autopilot-mvp.md`): xem bảng điều khiển cuộc thi có hiện đỉnh equity/drawdown không; chạy `python3 --version` trên Oracle; cài deploy key cho Oracle **trước** khi chuyển repo private.

## 5. Deploy Oracle

**Không cần deploy cho MVP.** Bot chạy trên máy bạn (D1 = A), và `deploy/systemd/` chưa có dịch vụ nào. Trong 4 PR:
- `requirements.txt` có thêm `pyyaml`;
- `deploy.yml` thêm job `test`, cho `deploy` chạy sau `needs: test`, và ghim `appleboy/ssh-action` theo SHA;
- `deploy/` không đổi.

Nếu muốn máy Oracle đồng bộ code mới (chỉ cài thêm pyyaml, không khởi động gì), chạy trên máy bạn, thay `<user>` và `<ip-oracle>` bằng giá trị trong GitHub Secrets `ORACLE_USER` / `ORACLE_HOST`:

```bash
ssh <user>@<ip-oracle> "cd ~/crypto-trading-bot && git fetch origin main && git reset --hard origin/main && bash deploy/install.sh"
```

Khi Actions có lượt lại, mỗi lần merge vào `main` sẽ chạy `pytest` trước rồi mới deploy.
