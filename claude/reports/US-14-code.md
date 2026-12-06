# US-14 — Báo cáo code: lịch kinh tế, cảnh báo và chặn quanh tin mạnh

Nhánh `us-14` (từ `phase2`). Ngày chạy thật: 06/12/2026.

## Đã làm
- `app/econ_calendar.py` (module mạng thứ ba): tải `https://nfs.faireconomy.media/ff_calendar_thisweek.json`, đệm `data/cache/` (TTL 1 giờ, `data/cache/` trong `.gitignore`), `fetch` tiêm được (mặc định `None`, giải lúc gọi), bắt `URLError`, `http.client.HTTPException`, `OSError`, `TimeoutError`, `ValueError` thành `CalendarError`. Sự kiện hỏng bị bỏ và đếm; lịch rỗng/HTML/toàn hỏng là `CalendarError` (không đoán).
- `config/instruments.yaml` + `app/instruments.py`: trường bắt buộc `currencies` (thiếu/sai thì `InstrumentConfigError` nêu `<MÃ>.currencies`).
- `app/cli.py`: lệnh `news-calendar --symbol --hours --json` (key `news_calendar`, lỗi nguồn là `NO_DATA`, thoát 2); `plan` thêm `--allow-news`, `--no-news-check`, JSON `plan.news` (hoặc `news` cấp ngoài khi bị từ chối).
- `app/plan.py`: kiểm lịch sau các luật cũ, trước khi trả ok. `NEWS_BLACKOUT` (High, đúng ±15 phút vẫn chặn), `NEWS_SOON` (High trong (now+15 phút, hạn hiệu lực]), `HOLIDAY`, `NEWS_UNKNOWN`.
- `app/tv.py`: `HOLIDAY` + `realtime: false` khi hôm nay là ngày lễ; lịch lỗi thì bỏ qua yên lặng.
- `app/codes.py`, skill `xm-analyst` (dòng `Tin sắp ra:`, xử lý 4 mã mới).

## Chạy thật (cloud, 06/12/2026 ~16:48 giờ VN)
Lệnh: `uv run python -m app.cli news-calendar --symbol EURUSD` (thoát 0)

```
EURUSD (EUR/USD) — lịch kinh tế, lấy lúc 16:48 06/12 (giờ VN)
Không có tin High/Medium/Holiday trong khoảng này.
0 tin High/Medium/Holiday trong 24 giờ tới (và 1 giờ trước).
Gợi ý — bạn tự quyết định và tự đặt lệnh trên trang thi.
```

Chủ nhật, tin EUR/USD đầu tiên của tuần cách hơn 24 giờ nên 0 tin là đúng. Với `--hours 72`:

```
EURUSD (EUR/USD) — lịch kinh tế, lấy lúc 16:48 06/12 (giờ VN)
20:30 07/12 · High · EUR · ECB President-Designate Hernandez de Cos Speaks (1661 phút)
14:03 08/12 · Holiday · EUR · Italian Bank Holiday (2714 phút)
16:10 09/12 · Medium · EUR · ECB President Lagarde Speaks (4281 phút)
3 tin High/Medium/Holiday trong 72 giờ tới (và 1 giờ trước).
```

Lần gọi `--json` ngay sau đó dùng đệm (cùng `fetched_utc` 2026-12-06T09:48:22Z, không tải lại).

## Pytest
- Python 3.10: `266 passed`
- Python 3.12: `266 passed`
(Thêm `tests/test_econ_calendar.py` và `tests/fixtures/ff_calendar_sample.json`.)

## Sửa test cũ (không làm yếu test)
- `tests/test_tv.py`: test "chỉ module mạng" cho phép thêm `econ_calendar.py`; helper `_cli` giả lịch lỗi để `tv` không gọi mạng.
- `tests/test_plan.py`, `tests/test_cli_plan.py`: truyền `news_check=False` / `--no-news-check` (hành vi MVP giữ nguyên).

## Lệch so với brief
- `tv.analyze` có tham số `holiday_check` mặc định `False`; chỉ CLI bật. Lý do: test cũ gọi `analyze` trực tiếp và cấm mạng.
- Khi `tv` báo `HOLIDAY`, `realtime` là false nhưng không thêm `DATA_DELAYED` (đúng chữ brief); skill vẫn chặn lập kế hoạch vì yêu cầu `tv.realtime` true.
- `NEWS_SOON` chỉ tính tin sau now+15 phút (tin trong ±15 phút là `NEWS_BLACKOUT`; khi `--allow-news` thì cảnh báo `NEWS_BLACKOUT`).
- `news-calendar` lấy thêm 1 giờ trước `now` (để thấy tin vừa ra); `plan` chỉ xét 15 phút trước.
- Lịch quá hạn đệm mà tải lỗi thì báo lỗi, không dùng đệm cũ.
