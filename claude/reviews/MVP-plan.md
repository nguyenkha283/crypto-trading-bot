# Review kế hoạch MVP: US-04, US-13, US-02, US-03

**Phiên:** S1 · Kiến trúc MVP · 28/11/2026 · **Người đọc:** S8 (bước 1.3) và bạn
**Đã đọc:** `00-to-chuc-phien-chat.md`, `01-lo-trinh-mvp.md`, `decisions.md`, 4 brief; repo `crypto-trading-bot` (commit `13c1e7e`); mã nguồn `atilaahmettaner/tradingview-mcp` (commit `47efd9a`, bản 0.9.0).

## Tóm tắt

1. **D1 = A** (Claude Code + tradingview-mcp trên máy bạn), kèm 4 điều kiện ở mục 1. Không làm B. Sau này nếu cần dùng trên điện thoại thì làm **bot Telegram tính lot chạy trên Oracle** (gọi là C), không làm B.
2. **Phải sửa trước khi code** (mức Nghiêm trọng):
   - Skill đặt ở `skills/xm-analyst/` sẽ không được Claude Code nạp. Phải là `.claude/skills/xm-analyst/SKILL.md`.
   - `open_risk` và "đỉnh equity" chưa được định nghĩa theo equity thả nổi, nên bot có thể tính biên rộng hơn thực tế.
   - Số trong kế hoạch lệnh viết kiểu Việt (`3.575,30`, `0,04`). Gõ y vậy vào MT5 là sai lệnh.
   - Thông số hợp đồng chưa đối chiếu trên **tài khoản thi**. Nếu đó là tài khoản Micro thì lot lệch 100 lần.
   - Chưa có quy tắc nào cấm bot bịa số khi MCP lỗi hoặc không có dữ liệu.
3. **Đổi thứ tự:** làm US-13 trước US-04, để CI và test tuân thủ chạy ngay từ PR đầu tiên và không còn tranh chấp ai tạo `app/__init__.py`.
4. **Hai câu hỏi US-02:** dùng `TVC:GOLD` (tradingview-mcp vốn đã ép GOLD/XAUUSD về mã này). **Có**, nên thêm "giá XM hiện tại": tùy chọn ở US-02, **bắt buộc** ở US-03.
5. **Lịch:** vòng kế tiếp bắt đầu khoảng 02/12, mà vẫn phải code xong 4 story và chạy thử 2–3 ngày, nên rất sát. Đề xuất: không dùng lượt miễn phí số 1 nếu chưa qua cổng 3.2, chuyển sang vòng sau.

---

## 1. Quyết định D1: chọn A

**Lý do chọn A:**
- Trong MVP không có gì cần chạy 24/7. Lõi an toàn (US-04) là Python thuần, phần phân tích cần người hỏi.
- B có thêm rủi ro mà bảng chưa nêu: TradingView hay từ chối hoặc giới hạn IP máy chủ. Chính mã nguồn tradingview-mcp có module proxy (Webshare) và ghi chú rằng trên bản hosted, câu trả lời từng cũ tới khoảng 1 giờ mà vẫn ghi "real-time". Máy Oracle là IP trung tâm dữ liệu nên nhiều khả năng gặp đúng chuyện này. IP nhà bạn an toàn hơn.
- B còn phải mở cổng HTTPS có xác thực cho connector claude.ai. Không có xác thực thì ai có URL cũng dùng được, và IP Oracle càng dễ bị TradingView chặn.

**Điều kiện kèm theo A:**
1. **Ghim phiên bản và Python.** tradingview-mcp cập nhật rất nhanh (commit mới nhất đúng ngày 28/11) và **không hỗ trợ Python 3.14**. `.mcp.json` phải chạy qua `uvx` với Python 3.12 và một phiên bản cố định của gói `tradingview-mcp-server`; lệnh dạng `uvx --python 3.12 --from tradingview-mcp-server==<bản> tradingview-mcp`. S2 đối chiếu README để lấy đúng cú pháp và kiểm tra bản đó có trên PyPI.
2. **Máy bạn phải bật trong giờ thi.** Ở bước 3.1, ghi lại mình có cần dùng trên điện thoại không. Nếu có thì đó là lý do làm C, không phải B.
3. **Bàn giao giữa các phiên khi chạy cục bộ.** Phiên Claude Code trên Windows không đọc/ghi được tài liệu project claude.ai, nên S6 sẽ không ghi được `claude/journal/…`. Chọn một trong hai: S6 ghi nhật ký vào thư mục `journal/` trong repo (gitignore hoặc commit, bạn chọn) rồi dán tóm tắt cho S8; hoặc ghi nhật ký trong một chat claude.ai riêng. S2/S3 nên mở bằng Claude Code trên web gắn với project này, như phiên S1, để đọc được brief.
4. **Thêm `.claude/settings.json`** (xem US-13) để S6 không bị hỏi quyền mỗi lần gọi `python -m app.cli`, và để chặn các công cụ trình duyệt.

**Phương án C cho giai đoạn sau** (thay cho B): một dịch vụ Telegram trên Oracle, chỉ gọi ra ngoài (long polling), **không mở cổng nào**. Dịch vụ nhận lệnh kiểu `/lot GOLD 1040 1060 3575 3565` rồi trả kết quả `risk.calc_lot`. Không cần LLM, không cần TradingView. Khi đang thi trên điện thoại, phần quan trọng nhất là tính lot, và C cho đúng phần đó với ít rủi ro nhất. `.env.example` đã có sẵn biến Telegram (US-07).

> **Cần bạn chốt:** A cho MVP, C khi cần dùng trên điện thoại. S8 ghi vào `decisions.md` ở bước 1.3.

---

## 2. Trả lời 2 câu hỏi cuối US-02

### 2.1 Mã TradingView nào cho GOLD sát giá XM nhất?

**Dùng `TVC:GOLD`.** Lý do:
- Trong tradingview-mcp, `GOLD`, `XAUUSD`, `XAU`, kể cả mã hợp đồng tương lai `GC1!`, đều bị **ép cứng** về `TVC:GOLD` (`core/utils/validators.py`). Muốn dùng `OANDA:XAUUSD` thì phải lách cơ chế đó, mà công cụ chính lại yêu cầu "bare ticker, no exchange prefix". Không đáng.
- `TVC:GOLD` là giá giao ngay (CFD), cùng loại với GOLD của XM. **Tránh** COMEX `GC1!`/`GC=F` (hợp đồng tương lai, thường cao hơn giá giao ngay vài chục USD). Một số công cụ khác của tradingview-mcp (smart money, giá Yahoo) tự đổi vàng sang `GC=F`, nên skill **chỉ được dùng** `multi_timeframe_analysis` và `coin_analysis`.
- Trong `config/instruments.yaml`, tách thành 2 trường `tv_symbol` và `tv_exchange` (công cụ nhận `symbol` và `exchange` riêng): GOLD → `GOLD` / `TVC`; EURUSD → `EURUSD` / `FX_IDC` (cách tradingview-mcp tự định tuyến forex). **US-04 tạo tệp này, nên sửa brief US-04 luôn.**
- Kiểm bằng số liệu thật ở bước 3.1: ghi 10–20 cặp (giá BÁN trên XM, giá TV) vào các phiên Á, Âu, Mỹ. Nếu trung vị |lệch| ≤ 1 spread (0,55 USD) thì giữ. Nếu lệch ổn định một chiều thì dùng cơ chế bù lệch ở 2.2.

### 2.2 Có nên thêm tham số "giá XM hiện tại"?

**Có.** Đây là cách duy nhất kiểm được dữ liệu cũ và lệch giá:
- tradingview-mcp **không trả thời điểm của nến/giá**. Nó chỉ trả `"timestamp": "real-time"`, hoặc `"delayed"` kèm `data_age_seconds` khi phục vụ từ bộ nhớ đệm cũ (đệm 60 giây). Cuối tuần, khi thị trường đóng, giá vẫn được ghi "real-time". Vì vậy AC4 hiện tại ("dữ liệu cũ hơn 5 phút thì đánh dấu") không đo được như đang viết.
- **Quy ước:** "giá XM" = **giá BÁN (bid)** hiển thị trên XM. Biểu đồ MT5 vẽ theo giá bid.
- **US-02:** tùy chọn. Có giá XM thì in `lệch = giá XM − giá TV` (theo đơn vị giá và theo số spread).
- **US-03:** **bắt buộc**. Thiếu thì hỏi lại, không lập kế hoạch. Quy tắc do CLI tính, không để LLM tự tính:
  - |lệch| ≤ 1 spread → bình thường.
  - 1–3 spread → cảnh báo, dời mọi mức (vào/SL/TP) theo `lệch` sang hệ giá XM.
  - > 3 spread → từ chối ("dữ liệu lệch hoặc cũ, hỏi lại sau 1–2 phút").
  - Ngưỡng chỉnh lại sau bước 3.1.
- Sửa AC4 của US-02 thành: "Ghi giờ lấy dữ liệu và cờ real-time/delayed của nguồn. Delayed, hoặc thị trường đang đóng, hoặc lệch giá XM > 3 spread → đánh dấu rõ."

---

## 3. Ranh giới module

Nguyên tắc: **`app/` là Python thuần**, không mạng, không LLM, thời gian hiện tại truyền vào như tham số. **Chỉ skill** chạm vào MCP. Skill **không bao giờ** tự tính lot, R:R hay độ lệch; nó chỉ đọc JSON của CLI.

| Module | Story | Trách nhiệm | Không được |
|---|---|---|---|
| `app/__init__.py` | US-13 | `DISCLAIMER` | |
| `app/instruments.py` | US-04 | Đọc + **kiểm tra** `instruments.yaml` (thiếu trường → lỗi rõ), trả về đối tượng Instrument: loại báo giá (XXXUSD / USDXXX / chéo), `contract_size`, `lot_step`, `min_lot`, `digits`, `spread_ref` (**đơn vị giá**, không phải pip), `tv_symbol`, `tv_exchange` | đọc mạng |
| `app/risk.py` | US-04 | Biên, ngân sách, lot, margin. Dùng `Decimal` | in chữ |
| `app/plan.py` | US-03 | Kiểm logic hướng/mức, bù lệch giá XM, R:R, loại lệnh, hạn hiệu lực, các luật từ chối | gọi MCP |
| `app/fmt.py` | US-03 (US-04 dùng chung) | Hai kiểu số: chữ tiếng Việt để đọc, **số kiểu MT5** để gõ (dấu chấm thập phân, không phân tách hàng nghìn); giờ VN và giờ máy chủ XM | tính toán |
| `app/cli.py` | US-04, US-03 | Chỉ đọc tham số rồi gọi hàm và in kết quả | chứa logic |
| `.claude/skills/xm-analyst/SKILL.md` | US-02, US-03 | Gọi MCP, áp **quy tắc viết sẵn** để ra kết luận và chọn mức, gọi CLI, điền khuôn | tự nhẩm số, dùng trình duyệt |
| `CLAUDE.md` (mới, ngắn) | US-13 | 3 luật cứng: không mở trang XM bằng trình duyệt; lot/R:R chỉ lấy từ CLI; không có dữ liệu thì nói không có | |

**Hợp đồng JSON giữa CLI và skill** (S8 nên đưa vào brief US-04): luôn có `ok` (true/false), `reason_code`, `schema_version`, các trường số dạng số. Bộ `reason_code` tối thiểu: `BREACHED`, `BUDGET_EXHAUSTED`, `LOT_BELOW_MIN`, `MARGIN_LIMITED`, `UNSUPPORTED_SYMBOL`, `BAD_LEVELS`, `RR_TOO_LOW`, `PRICE_DEVIATION`, `BUFFER_LOW`. Skill rẽ nhánh theo mã, không đọc câu tiếng Việt.

**Chỗ để dành cho giai đoạn sau:** `app/market/` (bộ chuyển dữ liệu gọi thẳng thư viện `tradingview-ta`, dùng cho dịch vụ chạy nền US-01/US-07) và `app/state.py` (US-11). MVP chưa tạo, chỉ cần không viết gì chặn đường đó.

---

## 4. Phần nào chạy 24/7 trên Oracle

| Giai đoạn | Chạy trên Oracle | Ghi chú |
|---|---|---|
| **MVP** | **Không có gì.** Deploy chỉ cài `requirements.txt` (pyyaml). | Brief cả 4 story ghi "Chạy trên Oracle: không", đúng. |
| Sau MVP, ưu tiên 1 | Bot Telegram tính lot (C) | Chỉ gọi ra ngoài, không mở cổng; `Restart=always`; khóa trong `.env`. |
| Sau MVP, ưu tiên 2 | Quét cơ hội + cảnh báo (US-01, US-07) | Dùng `app/market/`. Phải giới hạn tần suất gọi TradingView (IP trung tâm dữ liệu dễ bị chặn). |
| Không khuyến nghị | tradingview-mcp làm connector claude.ai (B) | Xem mục 1. |

**Trước khi có dịch vụ đầu tiên trên Oracle**, cần chặn deploy khi CI đỏ (mục 6.2). Hiện merge = deploy ngay, kể cả khi test hỏng.

---

## 5. Lỗ hổng theo từng story

Mức: 🔴 phải sửa trước khi code · 🟠 nên sửa trong brief · 🟢 nhỏ, S2 tự xử lý được.

### US-04: Tính lot an toàn

Kiểm lại số học: 4 ca vàng cơ bản, EURUSD, USDJPY margin và margin không đủ **đều đúng** theo công thức hiện tại. Ca US-03 (equity 1040, đỉnh 1060) cũng khớp: biên 192, lỗ 43,4, tức 22,6% biên.

- 🔴 **`open_risk` phải tính từ giá hiện tại, không phải từ giá vào.** Equity đã gồm lãi/lỗ thả nổi. Một lệnh đang lãi 100 USD mà SL chưa dời thì nếu dính SL, equity tụt cả 100 USD lãi cộng phần lỗ gốc. Định nghĩa: `open_risk` = tổng mức equity sẽ giảm **từ bây giờ** nếu mọi lệnh đang mở chạm SL. Ghi rõ vào brief và vào phần trợ giúp của CLI.
- 🔴 **Đỉnh equity bạn nhập có thể thấp hơn đỉnh thật.** Nếu luật tính đỉnh theo equity thả nổi, đỉnh có thể đạt trong lúc bạn không nhìn màn hình, và khi đó bot tính biên rộng hơn thực tế. Cần: (a) S4 xác minh định nghĩa chính xác trong điều khoản XM (từ đỉnh equity hay từ vốn đầu; theo thời gian thực hay khi đóng lệnh); nguồn bên thứ ba chỉ ghi "ngưỡng lỗ tối đa 20%", `decisions.md` chưa ghi nguồn của luật này; (b) xem bảng điều khiển cuộc thi có hiển thị đỉnh/drawdown không, có thì lấy số đó; (c) bot bắt buộc `peak ≥ vốn đầu vòng (1.000)`.
- 🔴 **Thông số hợp đồng.** Tài khoản Micro của XM có 1 lot = 1.000 đơn vị thay vì 100.000, tức lệch 100 lần. Tên mã cũng có thể có hậu tố. Thay câu "cần đối chiếu" bằng một **cổng có kiểm tra**: trước bước 3.1, bạn mở *Specification* (Thông số) của 5 mã **trên tài khoản thi**, chụp lại, rồi S2/S8 điền `contract_size`, `min_lot`, `lot_step`, margin vào yaml. Trong yaml ghi ngày đối chiếu.
- 🟠 **Định nghĩa "%" của biên.** AC1 và AC5 chưa nói % của cái gì. Đề xuất: `buffer_pct = buffer / (0,2 × peak)`, tức 100% khi ở đỉnh. "Biên < 30%" và "23% biên" trong US-03 đều theo định nghĩa này.
- 🟠 **USDJPY: quy đổi theo giá SL, không theo giá vào.** Lỗ phát sinh lúc lệnh đóng ở SL. `quote_to_usd = 1 / sl`: đúng hơn, và an toàn hơn với lệnh mua. Ca USDJPY đổi thành: lỗ/lot ≈ 334,45 → **0,14 lot**, lỗ ≈ 46,82, margin 140. S8 chọn; giữ `1/entry` cũng chấp nhận được, nhưng ghi rõ lựa chọn.
- 🟠 **Quy ước giá.** Ghi rõ: `entry` và `sl` là giá BÁN (bid) trên XM; cộng `spread` vào loss/lot là **đệm bảo thủ** cho lệnh bán, đúng cho lệnh mua. Hiện brief không nói, S2 dễ "sửa" mất.
- 🟠 **Spread tham khảo mới đo cho EURUSD và GOLD.** GBPUSD, USDJPY, AUDUSD chưa có. Bạn đo trên XM App rồi điền; ca USDJPY trong test để spread 0 là không thực tế.
- 🟢 **Làm tròn số thực.** Ví dụ `50 / 333,33` ra `0,15000000000000002`; một số ca khác sẽ ra `0,0699999…`, cắt xuống thành 0,06. Dùng `Decimal` cho toàn bộ `risk.py`; thêm ca kiểm tra lot đúng bằng bội số `lot_step`.
- 🟢 **Margin dùng hết free margin** (ca margin không đủ ra 178,75/200) khiến mức margin còn khoảng 100%, chỉ cần lỗ nhẹ là bị gọi ký quỹ. Đề xuất trần margin = 50% free margin (tham số). Không bắt buộc cho MVP.
- 🟢 Thông tin tham khảo cho S5, không phải lỗi: với 25% biên/lệnh, sau 4 lệnh thua liên tiếp biên còn 31,6%, sau lệnh thứ 5 còn 23,7%, tức bot sẽ ngừng ra lệnh mới (xem US-03).

### US-13: Chốt chặn tuân thủ + CI

- 🔴 **Rủi ro thật nằm ở Claude, không nằm ở Python.** Với D1 = A, phiên Claude Code trên máy bạn có thể có Claude in Chrome hoặc MCP trình duyệt, và đó mới là đường "tự động hóa" thực tế. Thêm vào US-13:
  - `.claude/settings.json` từ chối các công cụ trình duyệt (`mcp__claude-in-chrome`, MCP playwright…) và cho phép sẵn `Bash(python -m app.cli …)`. S2 kiểm cú pháp quy tắc quyền trong tài liệu Claude Code.
  - Test: `.mcp.json` chỉ chứa máy chủ có trong **danh sách cho phép** (`tradingview`). Thêm máy chủ khác → fail.
  - `CLAUDE.md` có 3 luật cứng (mục 3).
- 🟠 **Quét Markdown phải đúng cách.** Nguy cơ thật là SKILL.md hướng dẫn Claude mở URL XM, nên vẫn quét `.md` tìm tên miền. Nhưng tài liệu giải thích "không dùng Selenium" sẽ làm test fail. Đề xuất: mẫu tên miền quét **mọi** tệp; mẫu thư viện quét mọi tệp nhưng trong `.md` cho phép dòng có dấu `compliance: allow`.
- 🟠 **Mẫu bằng regex có ranh giới từ.** `my.xm` khớp nhầm `my.xml`; `xm.com` khớp nhầm mọi tên miền kết thúc bằng "xm.com". Bổ sung các mẫu: `metaapi`, `pymt5`, `mt5linux`, `webdriver`, `pyppeteer`, `browser-use`/`browser_use`, `undetected_chromedriver`. <!-- compliance: allow -->
- 🟠 **AC2 nên là test vĩnh viễn**, không phải S3 "thử rồi xóa". Hàm quét nhận thư mục gốc; test tạo tệp tạm có `import selenium` trong `tmp_path` và kiểm báo đúng tệp + dòng.
- 🟠 **Thứ tự:** làm US-13 trước US-04. US-13 tạo `requirements-dev.txt` (pytest) và `app/__init__.py`; brief "nếu US-04 đã tạo thì giữ nguyên" tự hết mơ hồ.
- 🟠 **Python:** CI dùng 3.11, nhưng chưa biết Oracle chạy `python3` bản nào (Ubuntu 22.04 là 3.10, 24.04 là 3.12). Bạn chạy `python3 --version` trên Oracle; CI dùng đúng bản đó; code nhắm ≥ 3.10.
- 🟢 Trigger `pull_request` + `push` lên nhánh khác `main` làm CI chạy 2 lần cho mỗi commit trên PR. Chỉ cần `pull_request` + `workflow_dispatch`.

### US-02: Phân tích đa khung

- 🔴 **Đường dẫn skill sai.** Claude Code nạp skill của dự án từ `.claude/skills/<tên>/SKILL.md`; thư mục `skills/` ở gốc là bố cục của plugin. Đổi ở cả US-02 và US-03.
- 🔴 **Chống bịa số.** Thêm AC: "Mọi con số trong câu trả lời đến từ kết quả công cụ. Công cụ lỗi, không có dữ liệu hoặc trả `delayed` → nói rõ, không đưa mức giá." S3 thử bằng cách tắt MCP hoặc đặt sai mã rồi hỏi "phân tích GOLD".
- 🟠 **Dùng đúng công cụ.** `multi_timeframe_analysis(symbol, exchange)` trả 1W/1D/4h/1h/15m trong **một** lần gọi, nên ít bị TradingView chặn hơn gọi `coin_analysis` 3 lần. Dùng `coin_analysis` khi cần ATR, pivot của một khung. Cấm các công cụ đổi vàng sang hợp đồng tương lai (mục 2.1).
- 🟠 **Kết luận phải theo quy tắc viết sẵn**, không theo cảm nhận của LLM, và không chép nguyên câu `recommendation` của tradingview-mcp. Gợi ý cho MVP (S5 duyệt): TĂNG khi H4 và H1 cùng tăng và M15 không giảm; GIẢM thì ngược lại; còn lại là ĐỨNG NGOÀI. Viết vào SKILL.md.
- 🟠 **Hỗ trợ/kháng cự** của tradingview-mcp là pivot Classic tính sẵn (`Pivot.M.Classic.*`), không phải đỉnh/đáy swing. Mức có thể nằm xa giá ở M15. S3 kiểm khoảng cách; mức cách giá > 2 × ATR H1 thì không dùng làm SL/TP.
- 🟠 **Thị trường đóng cửa** (cuối tuần, giờ nghỉ hằng ngày của vàng): skill phải nói "thị trường đang đóng". Nếu không, nó sẽ phân tích giá cũ như giá trực tiếp.
- 🟢 Lần đầu mở, Claude Code hỏi bạn có duyệt máy chủ MCP của dự án không. Ghi vào README.

### US-03: Kế hoạch lệnh

- 🔴 **Định dạng số để gõ vào MT5.** Khuôn hiện viết `3.575,30` và `0,04 lot`. Trong MT5, `3.575` nghĩa là 3,575. Dòng nào bạn sẽ gõ vào trang thi (giá vào, SL, TP, lot) phải in **kiểu MT5**: `3575.30`, `0.04`. Câu chữ tiếng Việt giữ nguyên. Thêm AC và ca kiểm tra cho việc này.
- 🔴 **Thiếu loại lệnh.** "Vào: 3.575,30" là lệnh thị trường hay lệnh chờ? Thêm trường `Loại: MARKET | BUY LIMIT | BUY STOP | SELL LIMIT | SELL STOP`, do `plan.py` suy ra từ hướng lệnh, giá vào và giá XM hiện tại. Lệnh thị trường mà giá vào lệch giá XM > 1 spread → `PRICE_DEVIATION`.
- 🟠 **Hạn hiệu lực theo giờ máy chủ.** Nếu bạn đặt hạn cho lệnh chờ trong MT5 thì phải nhập theo **giờ máy chủ XM** (GMT+2 vào mùa đông, thường GMT+3 vào mùa hè; S4 xác nhận). In cả hai: "03:40 29/11 giờ VN = 22:40 28/11 giờ máy chủ".
- 🟠 **Mâu thuẫn ở luật biên < 30%.** Lộ trình 4.2 nói "chỉ giảm vị thế", nhưng ca kiểm tra US-03 lại "ra kế hoạch kèm cảnh báo". Đề xuất: mặc định **từ chối** lệnh mở mới (`BUFFER_LOW`); có cờ ghi đè tường minh nếu bạn muốn. Bạn hoặc S5 chốt.
- 🟠 **Quy tắc chọn SL/TP** phải viết rõ trong SKILL.md. Gợi ý: SL nằm ngoài mức cản gần nhất thêm `max(spread, 0,5 × ATR H1)`; TP tại mức cản kế tiếp; không có TP nào cho R:R ≥ 1,5 → không có kế hoạch. Như vậy S3 kiểm được và kết quả lặp lại được.
- 🟢 **Hiển thị R:R 2 chữ số thập phân.** Ví dụ trong khuôn thật ra là 1,95 mà in thành "2,0". Ngược lại, R:R 1,46 in "1,5" nhưng bị từ chối, gây khó hiểu.
- 🟢 Định nghĩa "Biên còn lại sau lệnh" = biên − lỗ nếu dính SL.
- 🟢 `plan.py` nhận `now` làm tham số để test được hạn hiệu lực.

---

## 6. Rủi ro chung

### 6.1 Repo đang public
Phiên S1 đọc được repo **mà không cần quyền gì**: hệ thống trả lời đây là repo public. Trong khi đó `00-to-chuc-phien-chat.md` ghi là private. Hiện chưa lộ bí mật (không có `.env`, IP Oracle nằm trong GitHub Secrets), nhưng skill/chiến lược sau này sẽ công khai. Bạn chọn:
- **Chuyển private:** trên gói GitHub Free, repo private không có branch protection, nên phải chặn deploy trong workflow (6.2).
- **Giữ public:** dùng được branch protection "Require status checks" cho `main`; sửa lại tài liệu cho đúng.

### 6.2 Deploy không chờ CI
`deploy.yml` chạy ngay khi có push lên `main`, không phụ thuộc test. Đề xuất cho phép US-13 sửa tối thiểu `deploy.yml` (hiện brief cấm):
- thêm job `test` và cho `deploy` chạy sau `test` (`needs: test`);
- **ghim `appleboy/ssh-action` theo commit SHA** thay vì tag `@v1`, vì action này giữ khóa SSH của máy Oracle.

### 6.3 Lịch
Hôm nay là 28/11. Vòng hiện tại kết thúc 19:00 02/12. Để kịp vòng kế tiếp mà vẫn chạy thử 2–3 ngày, 4 story phải merge trước khoảng 30/11, mà mỗi story đi qua S1 → S2 → S3 → S8. Lượt vào lại sau khi bị loại có thể mất phí (khoảng 5 USD, theo báo chí; S4 xác nhận), nên **lượt miễn phí số 1 chỉ dùng khi đã qua cổng 3.2**. S8 cập nhật dòng "Đích đến" trong lộ trình nếu trễ.

### 6.4 Bước 3.1 cần thêm hai phép đo
1. Bảng lệch giá XM ↔ TV (mục 2.1).
2. So "lỗ nếu dính SL" của bot với số MT5 hiển thị khi kéo SL trên tài khoản demo. Đây là cách duy nhất bắt lỗi `contract_size` trước khi thi.

---

## 7. Việc cho S4 tra và việc bạn làm tay

| # | Việc | Ai | Chặn story nào |
|---|---|---|---|
| 1 | Định nghĩa chính xác luật −20%: từ đỉnh equity hay từ vốn đầu; equity thả nổi hay số dư; kiểm tra theo thời gian thực? Ghi nguồn. | S4 | US-04 |
| 2 | Bảng điều khiển cuộc thi có hiện đỉnh/drawdown không? | Bạn | US-04 |
| 3 | Loại tài khoản thi (Standard/Micro/Ultra Low), tên mã có hậu tố không, *Specification* của GOLD, EURUSD, GBPUSD, USDJPY, AUDUSD | Bạn | US-04 (trước bước 3.1) |
| 4 | Spread GBPUSD, USDJPY, AUDUSD | Bạn | US-04 |
| 5 | Giờ máy chủ XM theo mùa (GMT+2/+3) | S4 | US-03 |
| 6 | `python3 --version` trên Oracle | Bạn | US-13 |
| 7 | Repo public hay private (6.1) | Bạn | US-13 |
| 8 | Phí vào lại Demo Weekly và lịch vòng kế tiếp | S4 | Lộ trình |

---

## 8. Danh sách cho S8 sửa brief (bước 1.3)

- [ ] Lộ trình + US-13: đổi thứ tự thành **US-13 → US-04 → US-02 → US-03**.
- [ ] US-13: thêm `.claude/settings.json`, test danh sách cho phép trong `.mcp.json`, `CLAUDE.md`, mẫu dạng regex + `compliance: allow` cho `.md`, AC2 là test vĩnh viễn, bản Python khớp Oracle, cho phép sửa `deploy.yml` (job test + ghim SHA).
- [ ] US-04: định nghĩa `open_risk` (từ giá hiện tại), `peak ≥ 1000`, `buffer_pct`, quy ước giá bid, `spread_ref` theo đơn vị giá, `Decimal`, thêm `tv_exchange`, hợp đồng JSON + `reason_code`, chọn cách quy đổi USDJPY (nếu đổi thì sửa ca kiểm tra), cổng đối chiếu *Specification*.
- [ ] US-02: `.claude/skills/…`, `TVC:GOLD` / `FX_IDC`, ghim phiên bản + Python 3.12 qua uvx, chỉ dùng `multi_timeframe_analysis`/`coin_analysis`, quy tắc kết luận viết sẵn, AC chống bịa số, AC4 viết lại, xử lý thị trường đóng, giá XM tùy chọn.
- [ ] US-03: giá XM bắt buộc + bù/từ chối lệch, loại lệnh, số kiểu MT5, giờ máy chủ, luật biên < 30% (chờ bạn chốt), quy tắc SL/TP, R:R 2 chữ số thập phân.
- [ ] `00-to-chuc-phien-chat.md`: S6 chạy cục bộ thì ghi nhật ký ở đâu (mục 1, điều kiện 3); trạng thái public/private của repo.
- [ ] `decisions.md`: D1 = A (C cho điện thoại), sau khi bạn đồng ý.
