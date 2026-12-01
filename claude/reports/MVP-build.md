# MVP build — báo cáo điều phối

Ngày: 2026-12-01 · Trạng thái: **DỪNG trước Bước A — thiếu tài liệu đầu vào**

## Lý do dừng

Các tệp yêu cầu đọc trước **không có trong repo** (đã kiểm tra nhánh `main`,
`claude/nice-wozniak-xypzqr`, `chore/reset-keep-oracle-deploy` và lịch sử git):

| Tệp | Có trong repo? |
|---|---|
| `claude/00-to-chuc-phien-chat.md` | Không |
| `claude/01-lo-trinh-mvp.md` | Không |
| `claude/decisions.md` | Không |
| `claude/reviews/MVP-plan.md` | Không |
| `claude/briefs/US-02.md`, `US-03.md`, `US-04.md`, `US-13.md` | Không |

README nhắc các tài liệu này nằm trong *project "XM Trading"* trên claude.ai — phiên
cloud này không đọc được tri thức của project đó. Google Drive cũng không có bản nào.
Nguồn duy nhất đọc được là tài liệu User Stories (claude.ai/artifact/DkfRptxQ98bN2bwpfQeM6u),
có AC gốc của US-02/03/04/13.

Không tự dựng lại brief vì việc chính của Bước A là sửa theo **mục 8 của `MVP-plan.md`**,
**các quyết định ngày 2026-12-01 trong `decisions.md`** và **mục 6.2 của review**
(phạm vi sửa `deploy.yml`). Đoán các nội dung này rồi code và merge vào `main`
(mỗi lần merge tự deploy lên Oracle) là đi ngược tài liệu đã chốt.

## Cần bạn làm

Commit thư mục `claude/` (đủ 8 tệp trên) vào `main`, hoặc dán nội dung vào phiên này,
rồi bảo tôi chạy tiếp. Tôi sẽ bắt đầu lại từ Bước A (US-13 → US-04 → US-02 → US-03).

## PR

Chưa mở PR nào. Chưa đổi code, chưa đụng `deploy.yml`.
