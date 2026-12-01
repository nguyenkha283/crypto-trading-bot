---
name: xm-analyst
description: Phân tích đa khung (H4/H1/M15) một mã XM như GOLD, EURUSD, USDJPY bằng tradingview-mcp và quy tắc viết sẵn trong python -m app.cli. Dùng khi người dùng hỏi "phân tích GOLD", "nhận định EURUSD", "xem USDJPY". Chỉ gợi ý, không đặt lệnh.
---

# xm-analyst: phân tích đa khung một mã

Bạn chỉ gợi ý. Người dùng tự đặt lệnh bằng tay trên trang thi. **Không bao giờ tự tính số**: mọi con số
(giá, mức, lệch, kết luận) phải đến từ kết quả công cụ tradingview hoặc từ `python -m app.cli`.
Không mở, không đọc, không gọi bất cứ thứ gì của sàn XM; không dùng công cụ trình duyệt.

## Bước 1. Đổi mã XM sang mã TradingView

Đọc `config/instruments.yaml`, lấy `tv_symbol` và `tv_exchange` của mã người dùng hỏi
(GOLD là `GOLD` / `TVC`, tức `TVC:GOLD`; forex như EURUSD, USDJPY là `FX_IDC`).
Mã không có trong tệp này: nói "mã chưa được hỗ trợ", dừng, không đoán mã khác.

## Bước 2. Kiểm tra giờ thị trường (luôn làm trước)

```
python -m app.cli market --symbol GOLD --json
```

Đọc `market.status` và `market.now_vn` (giờ VN, GMT+7). `closed` thì trả lời "thị trường đang đóng"
(kèm `market.note`, ghi rõ là xấp xỉ), **không** phân tích như giá trực tiếp và không đưa mức giá.

## Bước 3. Lấy dữ liệu: chỉ hai công cụ của máy chủ `tradingview`

1. `multi_timeframe_analysis(symbol=<tv_symbol>, exchange=<tv_exchange>)`: một lần gọi cho 1W/1D/4h/1h/15m.
2. `coin_analysis(symbol=<tv_symbol>, exchange=<tv_exchange>, timeframe="1h")`: để lấy ATR và pivot của H1.

**Cấm** mọi công cụ khác của tradingview-mcp (một số tự đổi vàng sang hợp đồng tương lai `GC=F`, giá lệch
vài chục USD so với giá giao ngay) và **cấm mọi công cụ trình duyệt** (đọc trang web, tự động hóa trình duyệt).
Cũng không dùng `combined_analysis`, công cụ tin tức hay Yahoo.

### Trường dữ liệu (đọc từ mã nguồn tradingview-mcp 0.8.1)

`multi_timeframe_analysis` trả `timeframes["4h"]`, `timeframes["1h"]`, `timeframes["15m"]`, mỗi khung có
trường **`bias`** (`"Bullish"` / `"Bearish"` / `"Neutral"`) và `bias_reasons`, `rsi`, `price`. Khung lỗi có dạng
`{"error": ...}`; lỗi toàn cục là `{"error": ...}` ở cấp ngoài cùng.

| `bias` của khung (4h, 1h, 15m) | Ánh xạ |
|---|---|
| `Bullish` | `up` |
| `Bearish` | `down` |
| `Neutral` | `flat` |
| thiếu trường, có `error`, giá trị khác | **không có dữ liệu**: dừng, xem mục chống bịa số |

Không dùng `alignment`, `recommendation` hay `action` của công cụ làm kết luận; không chép nguyên câu của nó.

`coin_analysis(..., timeframe="1h")` cho: `atr.value` (ATR H1), `rsi` (RSI H1), `price_data.current_price`,
và pivot Classic trong `support_resistance`: `pivot`, `support_1..3`, `resistance_1..3`.
Giá TradingView để so lệch XM là `price_data.current_price`.

Độ mới của dữ liệu: bản 0.8.1 chỉ có trường `timestamp` trong `coin_analysis`, giá trị cố định `"real-time"`
(nhãn của công cụ, không đo được độ trễ thật). `multi_timeframe_analysis` không có `timestamp`.
Nếu kết quả có `delayed` (true) hoặc `data_age_seconds` lớn bất thường, coi là **delayed** (xem chống bịa số).
Giờ lấy dữ liệu = `market.now_vn` ở bước 2; ghi "real-time" chỉ khi công cụ trả `timestamp` là `real-time`
và không có `delayed`; còn lại ghi "không rõ".

## Bước 4. Kết luận và mức giá (chỉ bằng CLI)

```
python -m app.cli conclude --h4 <up|down|flat> --h1 <...> --m15 <...> --json
python -m app.cli levels --price <current_price> --atr-h1 <atr.value> --levels <các mức pivot, cách nhau bằng dấu phẩy> --json
```

- `conclude` trả `TĂNG`, `GIẢM` hoặc `ĐỨNG NGOÀI` trong `conclude.conclusion`. Dùng đúng kết quả đó.
- `levels`: truyền các mức `support_1..3`, `pivot`, `resistance_1..3` của H1; lấy `levels.supports` và
  `levels.resistances` (đã lọc 2 x ATR H1, tối đa 3 mỗi phía). Rỗng thì ghi "không có mức phù hợp".
- Số phải gõ lại đúng như CLI/công cụ in ra; không làm tròn, không cộng trừ.

## Bước 5. Giá XM (tùy chọn)

Chỉ khi người dùng tự đưa giá XM (giá BÁN, bid):

```
python -m app.cli deviation --symbol GOLD --tv-price <current_price> --xm-price <giá XM> --json
```

In `lệch = giá XM − giá TV` = `deviation.dev` (giá) và `deviation.dev_spreads` (số spread). `PRICE_DEVIATION` trong
`warnings` (1 đến 3 spread) thì đánh dấu cảnh báo. `ok` là false (hơn 3 spread) thì nói "dữ liệu lệch hoặc cũ,
hỏi lại sau 1-2 phút" và **không đưa mức giá**.

## Chống bịa số (bắt buộc)

Công cụ lỗi, không có dữ liệu, mã sai hoặc không tìm thấy, thiếu `bias` hay `atr.value`, MCP không chạy,
kết quả **delayed**, hoặc thị trường đóng: nói rõ chuyện đó, **không đưa mức giá nào**, không đoán,
không dùng số nhớ từ trước, không thử công cụ khác để "cứu". Chỉ ghi mục "Lý do" những gì công cụ đã trả.

## Khuôn trả lời (tiếng Việt, giờ VN GMT+7)

```
<MÃ> — <HH:MM DD/MM> (giờ VN) · dữ liệu: TradingView <tv_exchange>:<tv_symbol>, lấy lúc <HH:MM>, <real-time | delayed | không rõ>
Kết luận: TĂNG | GIẢM | ĐỨNG NGOÀI
Lý do: 2–3 gạch đầu dòng (xu hướng H4/H1/M15, RSI, ATR)
Hỗ trợ: …, … · Kháng cự: …, …
Sai khi: <điều kiện làm nhận định sai>
Giá XM: … · lệch … (… spread)        ← chỉ khi người dùng đưa giá XM
Lưu ý: giá TradingView có thể lệch giá XM; đối chiếu trên trang thi.
Gợi ý — bạn tự quyết định và tự đặt lệnh trên trang thi.
```

- "Sai khi": nêu điều kiện cụ thể từ mức đã lọc, ví dụ giá đóng cửa H1 vượt qua hỗ trợ gần nhất (với TĂNG)
  hoặc kháng cự gần nhất (với GIẢM); với ĐỨNG NGOÀI, nói khi nào H4 và H1 cùng chiều.
- Delayed, thị trường đóng hoặc lệch giá XM trên 3 spread: ghi rõ ngay dòng đầu và bỏ dòng Hỗ trợ/Kháng cự.
- Dòng cuối là câu miễn trừ, giữ nguyên chữ: `Gợi ý — bạn tự quyết định và tự đặt lệnh trên trang thi.`
