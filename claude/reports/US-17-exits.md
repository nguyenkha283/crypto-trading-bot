# US-17 - Gợi ý đóng lệnh `pos-advice` và backtest quy tắc thoát (06/12/2026)

## Đã làm
- `app/exits.py` (không mạng): `evaluate(position, tv_data, news, cfg, buffer_pct=None) -> [Advice{code, action, reason, numbers, edge_status}]`.
  Thứ tự cố định: TREND_REVERSED, NEWS_SOON, NEAR_TARGET, NEAR_SL (hoặc NO_SL), PROFIT_LOCK, MARGIN_LOW, rồi các dòng SKIPPED. Không có gì -> HOLD.
  Dữ liệu trễ / thị trường đóng -> chỉ `DATA_DELAYED` (không gợi ý); không có dữ liệu -> chỉ `NO_DATA`.
- `config/exit_rules.yaml`: ngưỡng (30 phút, 0,25 ATR, 1 R, 30%) và `edge_status` từng quy tắc; giá trị sai -> `ExitConfigError` -> `CONFIG_ERROR` (thoát 1).
- CLI `pos-advice [--id N] [--equity E --peak P] [--json]`, khóa JSON `pos_advice` (danh sách; mỗi phần tử có `edge_status` của quy tắc vào lệnh (US-10), `advice[]` và `disclaimer`).
- `risk.buffer_stats` (tách từ `calc_lot`, một chỗ tính % biên) dùng cho MARGIN_LOW. Không có `--equity`/`--peak` -> MARGIN_LOW là `SKIPPED` và message nói rõ. Chỉ có một trong hai -> BAD_INPUT.
- Lịch tin lỗi -> cảnh báo `NEWS_UNKNOWN`, NEWS_SOON là `SKIPPED` (không đoán).
- `app/exit_backtest.py` (`python -m app.exit_backtest`, đọc đệm CSV, không tải khi đã có đệm). Skill: một mục "Khuyến nghị đóng lệnh".
- Test: `tests/test_exits.py` (65), `tests/test_exit_backtest.py` (7): mọi quy tắc ở đúng biên, thứ tự ổn định, dữ liệu trễ/không có, CLI với tv và lịch giả.

## Quyết định thiết kế (diễn giải brief)
- Khoảng cách chỉ là chênh giá (không tiền); `R` = |vào - SL GỐC| (SL trước lần dời đầu, lấy từ `sl_history`).
- PROFIT_LOCK chỉ khi SL hiện tại còn ở phía lỗ của giá vào; NEWS_SOON chỉ kèm "dời về hòa vốn" khi đang lãi và SL còn ở phía lỗ: không bao giờ ra xa.
- NEAR_TARGET: phần "gần TP" luôn xét; phần "gần cản/hỗ trợ ngược chiều" chỉ xét khi lệnh đang lãi (khuyên chốt một phần khi đang lỗ là vô nghĩa). Đây là chỗ khác nhẹ so với chữ của brief.
- Biên ngưỡng: `<=` cho khoảng cách (đúng ngưỡng vẫn nhắc), tin trong [0; 30] phút (tin đã qua không tính), MARGIN_LOW `<` 30% (khớp BUFFER_LOW).
- `edge_status` mỗi gợi ý lấy từ config theo quy tắc; quy tắc chưa backtest là `unproven`.

## Backtest quy tắc thoát (số thật, chạy 06/12/2026)
Lệnh: `python -m app.exit_backtest`. Đệm Yahoo 1h của 5 mã (GOLD, EURUSD, GBPUSD, USDJPY, AUDUSD), chế độ `h4h1`, chia tại **2025-12-30T00:00Z** (cùng mốc US-10), 2 lệnh vắt qua mốc bị bỏ.
Lệnh vào = lệnh của quy tắc gốc (đúng 1103 lệnh trong mẫu, 608 ngoài mẫu như US-10, kỳ vọng ròng -0,157 / -0,112 R; tự kiểm đi-lại không quy tắc ra đúng R từng lệnh: 0 lệch).
So SO CẶP từng lệnh (delta = R có quy tắc thoát - R thoát gốc). SE của delta = độ lệch chuẩn / căn n.

| Quy tắc | Phần | Lệnh | Gốc R | Có quy tắc R | delta R | SE | Số lần quy tắc thoát |
|---|---|---|---|---|---|---|---|
| TREND_REVERSED | trong mẫu | 1103 | -0,1574 | -0,1555 | +0,0019 | 0,0008 | 7 |
| TREND_REVERSED | ngoài mẫu | 608 | -0,1124 | -0,1092 | +0,0031 | 0,0015 | 5 |
| PROFIT_LOCK (1 R -> hòa vốn) | trong mẫu | 1103 | -0,1574 | -0,1604 | -0,0030 | 0,0158 | 160 |
| PROFIT_LOCK | ngoài mẫu | 608 | -0,1124 | -0,1206 | -0,0082 | 0,0210 | 83 |
| Cả hai | trong mẫu | 1103 | -0,1574 | -0,1586 | -0,0012 | 0,0158 | 166 |
| Cả hai | ngoài mẫu | 608 | -0,1124 | -0,1185 | -0,0062 | 0,0210 | 87 |

## Kết luận thẳng
- **PROFIT_LOCK: không cải thiện.** Ngoài mẫu delta -0,008 R (SE 0,021): dời SL về hòa vốn cắt cả những lệnh về sau mới thắng, bù lại không đáng kể. `edge_status: unproven`.
- **TREND_REVERSED: qua cổng gốc nhưng không tin được.** Cổng gốc (đặt trước khi chạy: ngoài mẫu >= 30 lệnh, delta > 0, delta - 1 SE > 0) cho kết quả "qua" (+0,0031 R, SE 0,0015), nhưng quy tắc chỉ thoát 5 lệnh trong 608 ngoài mẫu (7 trong 1103 trong mẫu): SE nhỏ chỉ vì 603 lệnh còn lại có delta đúng bằng 0. Đó không phải bằng chứng.
  Tôi thêm vế "quy tắc phải thật sự ra tay >= 30 lần ngoài mẫu" **sau khi đã thấy kết quả** (ghi rõ trong `exit_backtest.passes`); theo cổng này nó **không qua**. Cả hai kết quả được báo, người đọc tự đánh giá. Dù sao kỳ vọng ngoài mẫu vẫn âm (-0,109 R): quy tắc này không biến chiến lược thành có lợi thế.
- Cả hai giữ `edge_status: unproven` trong `config/exit_rules.yaml`; gợi ý vẫn hiện (quản lý rủi ro) kèm nhãn.

## Giới hạn
- Không mô phỏng việc vào lại sớm khi thoát sớm (lệnh vào cố định theo quy tắc gốc); cùng giả định của US-09: giá Yahoo như bid, không trượt giá, nến chạm cả SL và TP tính thua, nến đóng làm mốc xét quy tắc.
- Bias H4/H1 là điểm tái tạo từ Yahoo (khớp TV 4/5 theo US-09), không phải điểm TradingView thật. Một lần chia, một chế độ thị trường. Spread 3/5 mã là ước lượng.
- Chỉ kiểm TREND_REVERSED và PROFIT_LOCK (đúng brief); NEWS_SOON, NEAR_TARGET, NEAR_SL, MARGIN_LOW chưa kiểm (lịch tin quá khứ không có trong đệm).
- Mẫu theo cặp có TREND_REVERSED chỉ 5 tác động: không đủ để kết luận cả hai chiều.

## Chạy thật `pos-advice` (danh mục tạm, lệnh dựng để thử; chạy ngày chủ nhật, thị trường đóng)
```
$ python -m app.cli pos-advice --equity 900 --peak 1000
#1 EURUSD buy 0.02 lot · vào 1.0500 · SL 1.0450 · TP 1.0600 · giá TradingView 1.08262 · quy tắc vào lệnh: edge_status unproven
  - [DATA_DELAYED] NONE · edge_status unproven: Dữ liệu TradingView không phải thời gian thực (hoặc thị trường đóng): không gợi ý đóng lệnh. (update_mode=streaming, market=closed)
#2 GOLD sell 0.01 lot · vào 2700 · SL 2720 · TP không có · giá TradingView 3795.04 · ...
  - [DATA_DELAYED] NONE · ...: không gợi ý đóng lệnh.
```
Đúng thiết kế: thị trường đóng nên không có gợi ý (giá vào dựng tay, lệch giá thật). Các nhánh còn lại được kiểm bằng test với tv/lịch giả (thị trường đóng nên chưa thử được gợi ý thật).

## Kiểm
`pytest -q`: 556 passed trên Python 3.10 và 3.12, cả khi có và không có `data/cache` thật (test không đọc data/ thật).
