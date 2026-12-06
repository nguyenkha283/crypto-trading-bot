# US-14 — Báo cáo review (Opus)

Review `origin/phase2...origin/us-14` (6f81a77) trong worktree riêng, 06/12.

## Kết luận: ĐẠT
- pytest 266 passed trên 3.10 và 3.12; test chạy với chặn socket hoàn toàn: không có kết nối nào.
- `plan --no-news-check` cho kết quả giống từng byte với `phase2` (6 ca: OK json/text, RR_TOO_LOW, BREACHED, PRICE_DEVIATION, UNSUPPORTED_SYMBOL).
- Mặc định khi mất mạng: `plan` ok + `NEWS_UNKNOWN`, thoát 0; `news-calendar` `NO_DATA`, thoát 2.
- AC1–AC4: ĐẠT. Giờ -05:00/-04:00 quanh đổi giờ Mỹ đúng (ngày mang múi giờ riêng); biên ±15 phút đóng hai đầu, không có khe hở; đệm hỏng/tương lai bị bỏ; `data/cache/` đã bỏ qua trong git.

## Phát hiện và cách xử lý (commit sửa sau review)
| # | Mức | Nội dung | Xử lý |
|---|---|---|---|
| 1 | nên sửa | Skill nêu tin gây `NEWS_BLACKOUT` từ `news.next_high` (là tin kế tiếp, có thể khác tin gây chặn) | Skill chỉ đọc `message` |
| 2 | nên sửa | Ngày lễ đặt `realtime=false` → skill âm thầm từ chối mọi kế hoạch cả ngày; cảnh báo `HOLIDAY` không bao giờ tới | Quyết định: ngày lễ **chỉ cảnh báo**, `realtime` giữ nghĩa độ mới dữ liệu |
| 3 | nên sửa | "Hôm nay" so theo ngày -05:00 → báo nhầm ngày lễ sang hôm sau 06:00–12:00 giờ VN | So **ngày UTC**; test với Italian Bank Holiday 08/12 |
| 4 | nhỏ | JSON lồng quá sâu → `RecursionError` lọt | Bắt trong `parse` → `CalendarError`; có test |
| 5 | nhỏ | Nguồn chỉ có tuần hiện tại, hạn hiệu lực qua tuần sau vẫn `checked: true` | Ghi là giới hạn đã biết (decisions.md) |
| 6 | nhỏ | `minutes_from_now` làm tròn xuống → tin cách < 1 phút bị skill bỏ | Skill lọc `>= 0` |
| 7 | nhỏ | `.gitignore` sẽ xung đột với us-09 (`data/`) | Giữ `data/` khi merge |

Sau sửa: pytest 268 passed trên 3.10 và 3.12.
