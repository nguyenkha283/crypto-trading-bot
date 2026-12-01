# Tổ chức project XM Trading thành các phiên

Mỗi phiên làm một vai. Các phiên không đọc được hội thoại của nhau, nên mọi thứ được bàn giao qua **thư mục `claude/` trong repo** (bản gốc) và code trong repo.

> Từ 01/12: tài liệu nằm trong repo vì phiên Claude Code (cloud hoặc trên máy bạn) không đọc được tài liệu project claude.ai. Phiên nào cần ghi tài liệu thì chạy bằng **Claude Code với repo** và commit thay đổi trong `claude/` lên `main` (chỉ tài liệu thì commit thẳng, không cần PR).

- User stories: [User Stories — Bot phân tích & gợi ý giao dịch](https://claude.ai/artifact/DkfRptxQ98bN2bwpfQeM6u)
- Lộ trình MVP: `claude/01-lo-trinh-mvp.md` · Autopilot: `claude/02-autopilot-mvp.md`
- Repo code: [nguyenkha283/crypto-trading-bot](https://github.com/nguyenkha283/crypto-trading-bot) (đang public, sẽ chuyển private)

## 1. Repo và deploy

- Code bot nằm trong repo; khung deploy Oracle: `.github/workflows/deploy.yml`, `deploy/install.sh`.
- **Bình thường merge vào `main` = deploy lên Oracle** qua GitHub Actions. **Hiện Actions đã hết lượt**: không có CI, không tự deploy. Deploy tay bằng lệnh SSH trong `claude/02-autopilot-mvp.md`. MVP không cần deploy (bot chạy trên máy bạn).
- Thứ chạy 24/7 trên Oracle phải có tệp `deploy/systemd/<tên>.service`; xem `deploy/systemd/README.md`.
- Khóa bí mật chỉ nằm trong `.env` trên máy, không bao giờ commit. Biến mới thì thêm tên vào `.env.example`.
- Code chỉ vào `main` qua PR đã được review đạt. Ngoài autopilot (được tự merge), chỉ **S8** merge, sau khi bạn đồng ý.

## 2. Các phiên và vai trò

| # | Phiên | Việc chính | Nơi chạy | Model | Effort |
|---|---|---|---|---|---|
| S0 | **Khám phá & brainstorm** (chat gốc) | Đánh giá repo bạn gửi hoặc tự tìm, xem áp dụng được gì; brainstorm ý tưởng cùng bạn | Claude Code + web | Opus 5.5 | medium |
| S8 | **Điều phối** | Chia việc, viết brief, đọc báo cáo, quyết định merge, giữ lộ trình | Claude Code (repo) | Opus 5.5 | medium |
| S1 | **Kiến trúc & phản biện kế hoạch** | Thiết kế module, review brief của S8 trước khi code | Claude Code (repo) | Opus 5.5 | high |
| S2 | **Code** | Viết code theo brief, chạy test, mở PR | Claude Code (repo) | Sonnet 5.5 | medium |
| S3 | **Test & review code** | Viết/chạy test, review PR, viết báo cáo | Claude Code (repo) | Sonnet 5.5 (test) / Opus 5.5 (review cuối feature) | medium / high |
| S4 | **Tra cứu thông tin** | Tra luật thi, nguồn dữ liệu, tài liệu API (không đánh giá repo — việc của S0) | Chat + web search | Sonnet 5.5 | medium |
| S5 | **Chiến lược & backtest** | Thiết kế chiến lược, đọc kết quả backtest, chọn tham số | Claude Code (repo) | Opus 5.5 | high |
| S6 | **Trợ lý thi đấu** | Dùng bot trong lúc thi: phân tích nhanh, tính lot, ghi nhật ký | Claude Code trên máy bạn (repo + tradingview-mcp) | Sonnet 5.5 | low |
| S7 | **Gỡ lỗi khó** (chỉ khi cần) | Lỗi mà S2 sửa 2 lần không xong | Claude Code (repo) | Opus 5.5 (Fable 5.2 nếu vẫn kẹt) | xhigh |

Việc máy móc (đổi tên, format, boilerplate, nhập cấu hình): giao Haiku 5.5, effort low, ngay trong S2.

Trong Claude Code có thể bật plugin **crew** để tự chia việc cho subagent theo đúng cấp model ở trên. Giai đoạn 2 của MVP chạy bằng **autopilot** (`claude/02-autopilot-mvp.md`), gộp S8/S2/S3/S7 vào một phiên.

## 3. Ai làm gì

| Câu hỏi | Phiên |
|---|---|
| Ai lập kế hoạch tổng và từng feature? | S8 |
| Ai review kế hoạch? | S1 (mắt mới, không phải người viết) |
| Ai code? | S2 (hoặc agent code của autopilot) |
| Ai viết và chạy test? | S3 (hoặc agent review của autopilot) |
| Ai review code trước khi merge? | S3, chế độ Opus high, một lần mỗi feature |
| Ai đọc kết quả test và quyết định tiếp? | S8 |
| Ai merge vào `main`? | S8 sau khi bạn đồng ý; autopilot được tự merge khi đạt |
| Ai đánh giá repo mới, brainstorm ý tưởng? | S0 |
| Ý tưởng từ S0 vào kế hoạch thế nào? | S0 ghi vào `claude/ideas.md`; S8 đọc và xếp vào lộ trình khi bạn đồng ý |
| Ai quyết định chiến lược giao dịch? | Bạn, dựa trên đề xuất của S5 |
| Ai đặt lệnh? | Chỉ bạn, bằng tay trên trang thi |

## 4. Vòng làm một user story

1. **S8** viết `claude/briefs/US-xx.md`: mục tiêu, AC, file liên quan, cách kiểm tra, có chạy trên Oracle hay không.
2. **S1** đọc brief, ghi nhận xét vào `claude/reviews/US-xx-plan.md`. S8 sửa brief nếu cần.
3. **S2** code trên nhánh `us-xx`, mở PR, ghi tóm tắt vào `claude/reports/US-xx-code.md`.
4. **S3** test và review PR, ghi `claude/reports/US-xx-test.md`: đạt / không đạt từng AC, lỗi, đề xuất.
5. **S8** đọc báo cáo và chọn: merge, quay lại S2 sửa, đẩy sang S7, hoặc đổi kế hoạch. Ghi vào `claude/decisions.md`.

Luồng ý tưởng: bạn gửi repo / câu hỏi cho **S0** → S0 đánh giá, ghi `claude/research/repos/<tên>.md` → ý tưởng được bạn chọn vào `claude/ideas.md` → **S8** đưa vào lộ trình.

Nhật ký chạy thử và thi (S6): ghi vào `claude/journal/` trong repo trên máy bạn, commit sau mỗi buổi.

## 5. Quy tắc tiết kiệm usage

- Mỗi user story mở **phiên code mới** (S2, S3); không để một phiên code kéo dài nhiều feature.
- Bàn giao bằng file ngắn trong `claude/`, không dán lại cả hội thoại.
- Brief nêu đúng file cần đọc, để phiên code không quét cả repo.
- Opus chỉ dùng cho việc cần phán đoán (điều phối, kế hoạch, review cuối, chiến lược, brainstorm). Code và test thường dùng Sonnet.
- Lỗi khó: thử Sonnet tối đa 2 lần rồi mới chuyển Opus/Fable.

## 6. Câu mở đầu cho từng phiên

Dán nguyên câu, thay `US-xx` bằng story đang làm. Mọi đường dẫn `claude/…` là trong repo `nguyenkha283/crypto-trading-bot`.

**S8 — Điều phối**
> Bạn là điều phối viên project XM Trading. Đọc `claude/00-to-chuc-phien-chat.md`, `claude/01-lo-trinh-mvp.md`, `claude/decisions.md`, `claude/ideas.md` (nếu có) và các báo cáo mới trong `claude/reports/`. Tóm tắt trạng thái và bước đang ở trong lộ trình. Khi tôi nói "làm bước X" hoặc "xong bước X", làm đúng theo lộ trình: viết brief vào `claude/briefs/`, đọc báo cáo, ghi quyết định vào `claude/decisions.md`, cập nhật lộ trình khi kế hoạch đổi; commit tài liệu lên `main`. Chỉ merge PR code khi tôi đồng ý. Không viết code.

**S0 — Khám phá & brainstorm** (chat gốc; dùng câu này khi mở lại phiên mới)
> Bạn là người khám phá và bạn brainstorm của project XM Trading. Đọc `claude/00-to-chuc-phien-chat.md` và `claude/01-lo-trinh-mvp.md` để biết bối cảnh. Khi tôi gửi repo hoặc nhờ tìm repo: đọc kỹ (README, cấu trúc, giấy phép, mức độ bảo trì, dấu hiệu mã độc), đánh giá áp dụng được gì cho bot, ghi kết luận vào `claude/research/repos/<tên>.md`. Khi brainstorm: trao đổi thoải mái, phản biện thẳng; ý tưởng tôi chốt thì ghi vào `claude/ideas.md`. Không viết brief, không code, không merge.

**S1 — Kiến trúc & phản biện**
> Bạn là kiến trúc sư và người phản biện của project XM Trading. Đọc `claude/00-to-chuc-phien-chat.md` và `claude/briefs/US-xx.md`; đọc cấu trúc repo nếu cần. Tìm lỗ hổng, rủi ro, chỗ mơ hồ; đề xuất ranh giới module và phần nào cần chạy 24/7 trên Oracle. Không viết code. Ghi kết quả vào `claude/reviews/US-xx-plan.md`.

**S2 — Code**
> Bạn là lập trình viên. Đọc `claude/00-to-chuc-phien-chat.md` và `claude/briefs/US-xx.md`. Tạo nhánh `us-xx` từ `main`, chỉ làm đúng phạm vi brief, chạy `pytest`, mở PR vào `main` nhưng **không merge**. Thư viện mới thêm vào `requirements.txt`; phần chạy nền thêm `deploy/systemd/<tên>.service`; biến môi trường mới thêm vào `.env.example`, không commit khóa thật. Không sửa `.github/workflows/deploy.yml` và `deploy/install.sh` trừ khi brief yêu cầu. Tuyệt đối không viết code đăng nhập, đọc hay đặt lệnh trên XM (US-13). Xong thì ghi `claude/reports/US-xx-code.md`.

**S3 — Test & review**
> Bạn là tester và reviewer. Đọc `claude/briefs/US-xx.md`, `claude/reports/US-xx-code.md` và PR của nhánh `us-xx`. Viết và chạy test cho từng AC, review diff, kiểm tra không có khóa bí mật và không có code chạm vào XM. Kiểm tra PR không làm hỏng deploy (requirements cài được, tệp `.service` đúng mẫu). Không sửa code tính năng, không merge. Ghi `claude/reports/US-xx-test.md` với kết luận đạt / không đạt từng AC.

**S4 — Tra cứu thông tin**
> Bạn là người tra cứu cho project XM Trading. Trả lời câu hỏi tôi đưa về luật thi, nguồn dữ liệu, tài liệu API; luôn kèm nguồn. Trả kết quả ngắn gọn để tôi chuyển cho S8.

**S5 — Chiến lược & backtest**
> Bạn là chuyên gia chiến lược cho cuộc thi demo XM (1.000 USD, 1:100, bị loại khi equity giảm 20% từ đỉnh, xếp hạng theo equity cuối kỳ). Đề xuất chiến lược, đọc kết quả backtest, ghi khuyến nghị vào `claude/strategy/`. Quyết định cuối là của tôi.

**S6 — Trợ lý thi đấu** (Claude Code trên máy bạn, tại repo)
> Bạn là trợ lý trong vòng thi đang diễn ra. Dùng skill `xm-analyst` để phân tích, tính lot theo biên còn lại bằng `python -m app.cli`, ghi nhật ký lệnh vào `claude/journal/`. Chỉ gợi ý; tôi tự đặt lệnh.

**S7 — Gỡ lỗi khó**
> Bạn là người gỡ lỗi. Đọc `claude/reports/US-xx-test.md` và nhánh `us-xx`. Tìm nguyên nhân gốc, sửa tối thiểu trên chính nhánh đó, không merge. Nếu lỗi nằm ở deploy trên Oracle, chỉ ra cần xem log nào (`journalctl -u <dịch-vụ>`) và để tôi tự chạy trên máy. Ghi kết quả vào `claude/reports/US-xx-debug.md`.
