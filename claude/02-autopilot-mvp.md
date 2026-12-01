# Autopilot MVP — một phiên Claude Code tự làm đến bản thử nghiệm đầu tiên

Thay cho việc chép prompt qua lại giữa S8 → S1 → S2 → S3 ở bước 1.3 và giai đoạn 2 của lộ trình. Một phiên điều phối chạy hết; việc code và review giao cho subagent với model phù hợp.

Mọi tài liệu nằm trong thư mục `claude/` **của repo này** (bản gốc). Phiên không cần đọc project claude.ai.

## Cách mở

1. Mở **Claude Code** (trên web hoặc trên máy) với repo `nguyenkha283/crypto-trading-bot`, nhánh `main`.
2. Model phiên chính: **Opus 5.5, effort medium**.
3. Dán nguyên khối "Prompt autopilot" bên dưới.
4. Trong lúc phiên chạy, bạn làm song song các việc tay ở cuối tài liệu.

## Prompt autopilot

> Bạn là điều phối viên tự động của project XM Trading. Mục tiêu: hoàn thành bước 1.3 và giai đoạn 2 của `claude/01-lo-trinh-mvp.md`, tức 4 story MVP được merge vào `main`, mà không cần tôi chép prompt qua lại. Mọi tài liệu ở thư mục `claude/` trong repo (bản gốc).
>
> **Đọc trước:** `claude/00-to-chuc-phien-chat.md`, `claude/01-lo-trinh-mvp.md`, `claude/decisions.md`, `claude/reviews/MVP-plan.md`, 4 tệp `claude/briefs/US-*.md`.
>
> **Hiện trạng repo (đúng như dự kiến, không phải lỗi):** ngoài `claude/`, repo chỉ còn khung deploy Oracle (`.github/workflows/deploy.yml`, `deploy/`, README, `requirements.txt` rỗng). Chưa có `app/`, `tests/`, `config/`. Toàn bộ code MVP do bạn tạo mới. Repo trống **không** phải lý do để dừng.
>
> **GitHub Actions đã hết lượt dùng:** CI và deploy tự động trên GitHub **không chạy**. Vì vậy:
> - Cổng chất lượng là **test chạy ngay trong phiên này** (`pytest -q`, trên Python 3.10 và 3.12 nếu có, ít nhất một bản ≥ 3.10) **cộng** agent review ĐẠT. Không chờ CI trên PR.
> - Vẫn tạo `.github/workflows/ci.yml` theo brief US-13 để dùng khi Actions có lại lượt.
> - MVP chạy trên máy tôi (D1 = A), không có gì chạy trên Oracle, nên **deploy Oracle không cần cho MVP**. Chỉ khi một PR đổi `requirements.txt` hoặc `deploy/` mà tôi muốn máy Oracle đồng bộ, thì ghi vào báo cáo đúng câu lệnh ở mục "Deploy tay" của tài liệu này.
>
> **Bước A — chốt brief (1.3).** Sửa 4 brief theo danh sách mục 8 của `claude/reviews/MVP-plan.md` và mọi quyết định từ 2026-11-29 trở đi trong `claude/decisions.md`. Thứ tự làm: **US-13 → US-04 → US-02 → US-03**. Ghi brief đã sửa đè lên tệp cũ, đổi trạng thái thành "đã chốt", commit thẳng lên `main` (chỉ tài liệu). Xong bước A thì **đi tiếp ngay** sang bước B.
>
> **Bước B — với từng story, theo thứ tự trên:**
> 1. Nếu có plugin crew: chạy `/crew:init-project` một lần, rồi dùng `/crew:plan-feature` cho story. Nếu không: tự giao việc bằng subagent — code cho agent model **Sonnet** (effort medium), việc máy móc cho **Haiku**, review cho agent model **Opus** (effort high).
> 2. Agent code làm trên nhánh `us-xx`, viết test theo mọi AC và ca kiểm tra trong brief, chạy `pytest` trong phiên, mở PR vào `main`, ghi `claude/reports/US-xx-code.md` (kèm kết quả pytest) trên cùng nhánh.
> 3. Agent review (Opus, chưa thấy quá trình code) đọc brief + diff, **tự chạy lại pytest**, đối chiếu từng AC, ghi `claude/reports/US-xx-test.md` với kết luận ĐẠT / KHÔNG ĐẠT từng AC.
> 4. ĐẠT và pytest xanh → **tự merge** (squash), ghi một dòng vào `claude/decisions.md`. Không chờ workflow deploy (nó sẽ không chạy).
> 5. KHÔNG ĐẠT → giao lại agent code sửa. Sau **2 lần** vẫn không đạt → giao một agent gỡ lỗi (Opus, effort xhigh) một lần. Vẫn không đạt → **dừng**, báo tôi.
>
> **Luật cứng:**
> - Không viết code đăng nhập, đọc hay đặt lệnh trên XM; không thêm công cụ tự động hóa trình duyệt (US-13).
> - Không commit khóa bí mật. Không đổi trạng thái public/private của repo (tôi tự làm).
> - Chỉ sửa `.github/workflows/deploy.yml` đúng như review mục 6.2 (job test chạy trước deploy, ghim `appleboy/ssh-action` theo SHA), trong story US-13.
> - Python: code chạy được trên 3.10 trở lên.
> - Thông số hợp đồng trong `config/instruments.yaml` để mặc định Standard, ghi `verified: false`; spread chưa đo (GBPUSD, USDJPY, AUDUSD) để giá trị ước lượng kèm `verified: false`.
> - Test tuân thủ (US-13) quét cả thư mục `claude/`; tài liệu này có nhắc tên thư viện bị cấm, nên loại trừ thư mục `claude/` khỏi mẫu **thư viện** (vẫn quét mẫu **tên miền**), hoặc dùng dấu `compliance: allow` như review đề xuất.
> - Việc cần máy hoặc tài khoản của tôi (chạy tradingview-mcp với TradingView thật, mở XM, SSH vào Oracle): không làm, ghi vào danh sách việc tay.
> - Chỉ dừng hỏi tôi ở bước B5, hoặc gặp một quyết định không đảo ngược được mà tài liệu chưa trả lời; khi đó ghi lý do vào `claude/reports/MVP-build.md` rồi dừng.
>
> **Kết thúc:** ghi `claude/reports/MVP-build.md` gồm: 4 PR và trạng thái, kết quả pytest cuối trên `main`, các thay đổi so với brief, **hướng dẫn cài trên Windows từng bước** (Python, uv, mở Claude Code tại repo, duyệt MCP), **danh sách kiểm tra tay cho bước 3.1** (bảng lệch giá XM ↔ TV, so "lỗ nếu dính SL" với MT5, chạy thử 3 mã), và mục **"Deploy Oracle"**: có cần deploy không, nếu có thì dán câu lệnh ở mục "Deploy tay". Cập nhật `claude/01-lo-trinh-mvp.md`: đánh dấu 1.3 và 2.1–2.4 xong.

## Deploy tay (khi GitHub Actions hết lượt)

Chạy trên máy bạn (PowerShell hoặc terminal), thay `<user>` và `<ip-oracle>` bằng giá trị trong GitHub Secrets `ORACLE_USER` / `ORACLE_HOST`:

```bash
ssh <user>@<ip-oracle> "cd ~/crypto-trading-bot && git fetch origin main && git reset --hard origin/main && bash deploy/install.sh"
```

Lệnh làm đúng như workflow deploy: đồng bộ code theo `main`, cài thư viện, cài và khởi động lại dịch vụ trong `deploy/systemd/`. Không đụng `.env`, `data/`, `logs/`.

**Lưu ý khi chuyển repo sang private:** máy Oracle đang `git fetch` qua HTTPS không cần đăng nhập. Sau khi repo private, lệnh trên sẽ lỗi xác thực. Trước khi chuyển, cần cài **deploy key chỉ đọc** cho máy Oracle (tạo khóa SSH trên Oracle, thêm khóa công khai vào GitHub → repo → Settings → Deploy keys, rồi `git remote set-url origin git@github.com:nguyenkha283/crypto-trading-bot.git`).

## Việc bạn làm song song (không chặn autopilot, nhưng chặn bước 3.1)

| # | Việc |
|---|---|
| 1 | Chụp *Specification* (Thông số) của GOLD, EURUSD, GBPUSD, USDJPY, AUDUSD **trên tài khoản thi**; ghi loại tài khoản (Standard/Micro…) và tên mã có hậu tố không |
| 2 | Đo spread GBPUSD, USDJPY, AUDUSD như đã làm với EURUSD |
| 3 | Xem bảng điều khiển cuộc thi có hiện đỉnh equity / drawdown không |
| 4 | Chạy `python3 --version` trên máy Oracle |
| 5 | Chuyển repo sang private (đã chốt 29/11): **cài deploy key cho Oracle trước** (mục Deploy tay) |

Có kết quả 1–2 thì cập nhật `config/instruments.yaml` (đổi `verified: true`).
