# US-01 — Nhiều mã + `scan` (báo cáo code)

Nhánh `us-01` (từ `phase2` + brief). Ngày chạy: 06/12/2026 (Chủ nhật). Mọi số dưới đây lấy từ lần gọi thật trong phiên này.

## 1. Bảng kiểm mã bằng gọi thật

Cách kiểm: POST `https://scanner.tradingview.com/<screener>/scan` (nhiều ticker một yêu cầu) và GET Yahoo chart API (`1h/730d` và `15m/60d`, có User-Agent).
"Trả về" = có dòng dữ liệu với `close`, `ATR|60`, `Recommend.All|*`, pivot. `update_mode` = `streaming` là thời gian thực; `delayed_*` là trễ.

| Mã | TV ticker (screener) | TV kết quả | Yahoo | Yahoo kết quả (1h / 15m) | Quyết định |
|---|---|---|---|---|---|
| GOLD | TVC:GOLD (cfd) | streaming | GC=F | 13746 / 4460 nến | giữ (MVP) |
| EURUSD, GBPUSD, USDJPY, AUDUSD | FX_IDC (forex) | streaming (đã kiểm ở MVP) | `<MÃ>=X` | OK (MVP) | giữ (MVP) |
| EURGBP | FX_IDC:EURGBP (forex) | streaming, close 0.83357 | EURGBP=X | 17287 / 5591 | giữ (chéo, đã có từ MVP) |
| USDCAD | FX_IDC:USDCAD (forex) | streaming, close 1.42317 | USDCAD=X | 17339 / 5572 | giữ |
| USDCHF | FX_IDC:USDCHF (forex) | streaming, close 0.85258 | USDCHF=X | 17226 / 5564 | giữ |
| NZDUSD | FX_IDC:NZDUSD (forex) | streaming, close 0.5379 | NZDUSD=X | 17336 / 5599 | giữ |
| EURJPY | FX_IDC:EURJPY (forex) | streaming, close 173.98 | EURJPY=X | 17273 / 5587 | giữ |
| GBPJPY | FX_IDC:GBPJPY (forex) | streaming, close 208.608 | GBPJPY=X | 17269 / 5589 | giữ |
| AUDJPY | FX_IDC:AUDJPY (forex) | streaming, close 105.79 | AUDJPY=X | 17275 / 5590 | giữ |
| SILVER | TVC:SILVER (cfd) | streaming, close 46.32 | SI=F | 13741 / 4456 | giữ (Yahoo là hợp đồng tương lai COMEX; `XAGUSD=X` trả 404) |
| OIL (WTI) | FX:USOIL (cfd) | streaming, close 83.043 | CL=F | 13585 / 4460 | giữ (`TVC:USOIL`, `OANDA:WTICOUSD`, `CAPITALCOM:OIL_CRUDE`... không có dòng) |
| US30 | OANDA:US30USD (cfd) | streaming, close 50751.5 | YM=F | 13706 / 4456 | giữ. `^DJI` có nến nhưng chỉ 7 nến 1h/ngày: backtest (ngày hợp lệ >= 8 nến) ra 0 lệnh nên dùng YM=F |
| GER40 | OANDA:DE30EUR (cfd) | streaming, close 25844.8, ATR H1 62.30 (gọi lại 06/12 10:18 UTC, sau review) | ^GDAXI | 6557 / 2041 | giữ. Đổi từ `TVC:DEU40` (DAX tiền mặt, chỉ cập nhật giờ Xetra nên bị coi nhầm là realtime). `^GDAXI` là chỉ số tiền mặt, KHÔNG cùng công cụ với CFD DE30EUR: backtest chỉ xấp xỉ |
| BTCUSD | BITSTAMP:BTCUSD (crypto) | streaming, close 44737.27 | BTC-USD | 17475 / 5706 | giữ (BINANCE:BTCUSDT, COINBASE:BTCUSD, KRAKEN:BTCUSD cũng có) |
| **US500** | không có nguồn thời gian thực | `SP:SPX` 7297.07 = `delayed_streaming_600`; `CME_MINI:ES1!` delayed 600 s | ^GSPC, ES=F có nến | OK | **BỎ** |
| **US100** | không có nguồn thời gian thực | `NASDAQ:NDX` `delayed_streaming_900`; `CME_MINI:NQ1!` delayed 600 s | ^NDX, NQ=F có nến | OK | **BỎ** |

Lý do bỏ US500/US100: đã thử hơn 100 ticker (TVC, OANDA, CAPITALCOM, FOREXCOM, PEPPERSTONE, FXCM, FX, ICMARKETS, BLACKBULL, VANTAGE, EIGHTCAP, SKILLING, SAXO, IG, XTB, CMC, TICKMILL, SP, NASDAQ, CME_MINI...
trên các screener forex/cfd/global/america/crypto). Chỉ có nguồn trễ 10 đến 15 phút (hoặc hợp đồng tương lai trễ), nên `realtime` luôn false và mã không bao giờ thành ứng viên; giá trễ cũng không đối chiếu được với giá XM. Không đoán ticker; có nguồn thời gian thực thì thêm lại bằng một khối YAML.

Screener thêm vào `app/tv.py` (`SCREENERS`): `OANDA` -> `cfd`, `FX` -> `cfd`, `BITSTAMP` -> `crypto` (đã có `TVC` -> `cfd`, `FX_IDC` -> `forex`). Nhóm theo screener, mỗi screener một POST (`tv.scan_many`).
Ghi chú: `FX:USOIL` thuộc sàn `FX` (FXCM) của TradingView, không phải CFD của XM: đây là giá tham chiếu. Giá XM thật phải đối chiếu bằng `deviation` như mọi mã.

## 2. Quyết định thiết kế

- `config/instruments.yaml`: thêm cờ cấp mã `spec_verified` (5 mã MVP `true`, mọi mã khác `false`). Mã mới: `contract_size/lot_step/min_lot: null`. `digits` và `spread_ref` của mã mới là ước lượng (`spread_verified: false`).
  `instruments.py` chỉ cho null khi `spec_verified: false`; `true` mà null thì lỗi cấu hình nêu tên mã + trường.
- `quote_type` mới: `INDEX` (US30, GER40), `CRYPTO` (BTCUSD); SILVER/OIL là `XXXUSD`; EURJPY/GBPJPY/AUDJPY `CROSS`; USDCAD/USDCHF `USDXXX`; NZDUSD `XXXUSD`.
- `SPEC_UNVERIFIED` (mới trong `codes.py`): `risk` và `plan` từ chối, thoát 2, câu "chụp Specification mã này trên app XM để mở tính lot". Thứ tự: mã chéo vẫn `UNSUPPORTED_SYMBOL` trước (quy đổi lỗ mã chéo chưa làm trong story này).
- `session.py`: BTCUSD luôn mở (24/7); chỉ số/dầu/bạc dùng lịch forex xấp xỉ (chưa tính nghỉ giữa phiên).
- `backtest`: ghi đệm `data/cache/backtest_<MÃ>.json` khi chạy `--mode h4h1` không có `--days` (module `backtest.write_cache/read_cache`). Mã chưa có Spec: không mô phỏng tài khoản (`sim_*` = null), thống kê R vẫn có. Backtest mã chéo vẫn `UNSUPPORTED_SYMBOL` (chưa đổi).
- `scan` (`app/scan.py`): xem docstring đầu tệp cho khóa xếp hạng: (1) R:R theo quy tắc skill (TP gần nhất cho R:R >= 1,5, làm tròn xuống 2 chữ số như `plan`), (2) |điểm H4| + |điểm H1|, (3) không có tin High trong 4 giờ tới (không kiểm được lịch thì coi là không đạt), rồi tên mã.
  Loại với lý do: `STAND_ASIDE`, `MARKET_CLOSED`, `DATA_DELAYED`, `NEWS_BLACKOUT`, `RR_TOO_LOW` (không có mức SL/TP hoặc R:R < 1,5), `NO_DATA`. `edge_status` = `unproven` (hằng `scan.EDGE_UNPROVEN`, US-10 thay sau).
- Mã chéo vẫn quét được nhưng có `lot_note` "mã chéo: chưa hỗ trợ tính lot"; lệnh `tv` vẫn từ chối mã chéo như MVP (test cũ), `scan` thì không.
- Module mạng cho phép: không đổi (`scan.py` không import urllib; chỉ gọi qua `tv`, `econ_calendar`).
- `tests/conftest.py` mới: đệm backtest trỏ thư mục tạm khi test.
- Test cũ phải sửa (đổi yêu cầu, không nới): `test_instruments` (danh sách mã, vòng lặp Spec chỉ cho mã `spec_verified` và EURGBP), `test_tv::test_unknown_exchange_is_config_error` (dùng sàn giả `NOSUCHEXCHANGE` vì `OANDA` nay được hỗ trợ).

## 3. Kết quả backtest h4h1 thật (đệm cho scan, ~2 năm, Yahoo)

| Mã | Lệnh | Kỳ vọng (R) |
|---|---|---|
| GOLD | 507 | -0.1069 |
| EURUSD | 266 | -0.3017 |
| GBPUSD | 289 | -0.1907 |
| USDJPY | 433 | -0.0343 |
| AUDUSD | 216 | -0.1738 |
| USDCAD | 550 | -0.3002 |
| USDCHF | 343 | -0.2395 |
| NZDUSD | 98 | -0.0339 |
| SILVER | 388 | -0.0443 |
| OIL | 380 | -0.1647 |
| US30 | 418 | -0.0447 |
| GER40 | OANDA:DE30EUR (cfd) | streaming, close 25844.8, ATR H1 62.30 (gọi lại 06/12 10:18 UTC, sau review) | ^GDAXI | 6557 / 2041 | giữ. Đổi từ `TVC:DEU40` (DAX tiền mặt, chỉ cập nhật giờ Xetra nên bị coi nhầm là realtime). `^GDAXI` là chỉ số tiền mặt, KHÔNG cùng công cụ với CFD DE30EUR: backtest chỉ xấp xỉ |
| BTCUSD | 440 | -0.0524 |

(Mã chéo không chạy được backtest.) Gần như mọi mã có kỳ vọng <= 0: nhãn "chưa chứng minh có lợi thế" đúng cho gần mọi mục.

## 4. Chạy thật `scan` (cloud, 06/12/2026 10:14 UTC = 17:14 giờ VN, Chủ nhật)

Lệnh: `uv run python -m app.cli scan` (thoát 0). Kết quả nguyên văn:

```
QUÉT 17 mã lúc 17:14 06/12 (giờ VN) · 0 ứng viên, hiện top 0
Không có ứng viên đạt điều kiện.
Loại: GOLD [MARKET_CLOSED] thị trường đóng (giá là giá đóng cửa gần nhất); EURUSD [MARKET_CLOSED] ...; GBPUSD [STAND_ASIDE] kết luận ĐỨNG NGOÀI; USDJPY [STAND_ASIDE] kết luận ĐỨNG NGOÀI; AUDUSD [MARKET_CLOSED] ...; EURGBP [MARKET_CLOSED] ...; USDCAD [MARKET_CLOSED] ...; USDCHF [STAND_ASIDE] kết luận ĐỨNG NGOÀI; NZDUSD [MARKET_CLOSED] ...; EURJPY [MARKET_CLOSED] ...; GBPJPY [MARKET_CLOSED] ...; AUDJPY [MARKET_CLOSED] ...; SILVER [MARKET_CLOSED] ...; OIL [STAND_ASIDE] kết luận ĐỨNG NGOÀI; US30 [MARKET_CLOSED] ...; GER40 [MARKET_CLOSED] ...; BTCUSD [STAND_ASIDE] kết luận ĐỨNG NGOÀI
Gợi ý — bạn tự quyết định và tự đặt lệnh trên trang thi.
```

("..." = cùng câu "thị trường đóng (giá là giá đóng cửa gần nhất)", rút gọn trong báo cáo.) `scan --json`: `ok` true, `reason_code` OK, `symbols_scanned` 17, `calendar_ok` true, `candidates_total` 0, không mã nào `NO_DATA`, tức cả 17 mã có dữ liệu TradingView cùng lúc.
Chủ nhật: 12 mã có kết luận TĂNG/GIẢM nhưng bị loại `MARKET_CLOSED`; 5 mã (GBPUSD, USDJPY, USDCHF, OIL, BTCUSD) kết luận ĐỨNG NGOÀI (kiểm kết luận trước giờ mở cửa; BTCUSD mở 24/7 nên được xét như phiên mở). Không có ứng viên để trình bày: không bịa mục nào.
Lần chạy thật chưa kiểm được đường "có ứng viên" trên dữ liệu sống (cần phiên mở cửa); đường đó được test bằng dữ liệu giả trong `tests/test_scan.py`.

## 5. Kiểm thử

`pytest -q`: 3.10 và 3.12 đều xanh (số lượng ở tin nhắn bàn giao). Test mới trong `tests/test_scan.py` (không mạng): `scan_many` (nhóm theo screener, khớp theo ticker, cô lập lỗi), lọc ứng viên (mua/bán, TP gần nhất đạt R:R, ĐỨNG NGOÀI, đóng cửa, trễ, thiếu dữ liệu, dòng hỏng), `NEWS_BLACKOUT` (biên 15/16 phút), lịch lỗi, từng khóa xếp hạng và thứ tự ưu tiên giữa các khóa, `--top`, đệm backtest (thiếu/hỏng/chỉ h4h1), `SPEC_UNVERIFIED` cho `risk`/`plan`/CLI, mã chéo vẫn `UNSUPPORTED_SYMBOL`, BTC mở 24/7, CLI `scan` (JSON, văn bản, lỗi tham số, không dữ liệu), `backtest` ghi đệm, và mục "Khuyến nghị hôm nay" của skill.

## 6. Sửa sau review

- GER40 -> `OANDA:DE30EUR`; `tv.analyze` thêm chốt độ mới: nến ngày của máy quét cũ hơn 4 ngày thì `realtime=false` (fixture `test_econ_calendar` được đặt `time` mới cho ngày 08/12).
- `session` theo lớp (`fx|metal|energy|index_us|index_eu|crypto`, cấu hình `session:` trong YAML; xem `app/session.py`), test biên giờ từng lớp. Giờ mùa đông; giờ hè chưa xử lý. MVP không đổi.
- `scan` text: lịch lỗi in "không kiểm được lịch tin"; R:R ghi "(ước lượng)" khi `spread_verified` false; backtest in giờ ghi đệm.
