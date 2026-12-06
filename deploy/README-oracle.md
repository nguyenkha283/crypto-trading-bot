# Triển khai bot Telegram (US-18) lên Oracle Always Free

Bot chạy bằng **long polling**: máy Oracle chỉ gọi ra ngoài tới `api.telegram.org`, **không mở cổng nào**, không webhook.
Không dùng LLM, không API trả phí. Bot chỉ gợi ý; bạn tự đặt lệnh trên trang thi. Bot không bao giờ truy cập XM.

> Mọi bước dưới đây là việc **tay của bạn** (liên quan tài khoản và khóa bí mật). Claude không làm hộ.

**Chi phí hằng tháng: 0 đồng** (VM Always Free của Oracle, Telegram Bot API miễn phí, các nguồn dữ liệu đều công khai).

## 1. Tạo bot với BotFather và lấy token

1. Trong Telegram, tìm `@BotFather`, gửi `/newbot`.
2. Đặt tên hiển thị, rồi đặt username (phải kết thúc bằng `bot`).
3. BotFather trả về **token** dạng `123456789:AAH...`. Giữ bí mật: ai có token là điều khiển được bot. Không dán vào chat/GitHub.
   Lộ token thì gửi `/revoke` cho BotFather để đổi.

## 2. Lấy chat_id của bạn

1. Mở bot vừa tạo trong Telegram và gửi một tin bất kỳ (vd. `hi`).
2. Cách nên dùng: nhắn `@userinfobot` trong Telegram, nó trả về `Id: 123456789`. Số đó là `TELEGRAM_CHAT_ID`.
3. Cách khác (không khuyến nghị): mở `https://api.telegram.org/bot<TOKEN>/getUpdates` và tìm `"chat":{"id":...}`.
   Cảnh báo: cách này đưa token vào lịch sử trình duyệt; xong nên xóa lịch sử hoặc `/revoke` token.
4. Bot chỉ trả lời đúng chat_id này; tin từ chat khác bị bỏ qua.

## 3. Tạo VM Oracle Always Free (Ubuntu)

1. Đăng ký/đăng nhập Oracle Cloud, chọn tạo **Compute instance**.
2. Image: **Ubuntu 22.04 hoặc 24.04**. Shape: loại **Always Free** (VM.Standard.E2.1.Micro hoặc Ampere A1 trong hạn mức free).
3. Thêm SSH public key của bạn, tạo VM, ghi lại IP công khai.
4. Không cần mở cổng nào ngoài SSH (22). Bot không lắng nghe cổng.
5. SSH vào: `ssh ubuntu@<IP>` (user mặc định của Ubuntu là `ubuntu`, một user thường, không phải root).

## 4. Cài uv và Python

```bash
sudo apt update && sudo apt install -y git curl
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.local/bin/env 2>/dev/null || export PATH="$HOME/.local/bin:$PATH"
uv --version
```
`uv` tự tải Python khi chạy; dự án cần Python 3.10 trở lên.

## 5. Tải mã nguồn (chọn một cách)

- **Repo công khai** (đơn giản nhất):
  ```bash
  cd ~ && git clone https://github.com/nguyenkha283/crypto-trading-bot && cd crypto-trading-bot
  git checkout phase2   # bỏ dòng này khi Phase 2 đã gộp vào main
  ```
- **Repo riêng tư, dùng deploy key**: trên VM chạy `ssh-keygen -t ed25519 -f ~/.ssh/xmbot_deploy -N ""`, thêm nội dung
  `~/.ssh/xmbot_deploy.pub` vào GitHub: repo > Settings > Deploy keys (chỉ đọc). Rồi:
  ```bash
  GIT_SSH_COMMAND="ssh -i ~/.ssh/xmbot_deploy" git clone git@github.com:nguyenkha283/crypto-trading-bot.git
  ```
  (Để `git pull` sau này chạy được, thêm `Host github.com` + `IdentityFile ~/.ssh/xmbot_deploy` vào `~/.ssh/config`.)

Quyết định công khai hay riêng tư là của bạn. Repo không chứa khóa bí mật nào (`.env` không được commit).

## 6. Tạo `.env`

```bash
cd ~/crypto-trading-bot
install -m 600 /dev/null .env   # tạo .env rỗng, chỉ user của bạn đọc được, TRƯỚC khi điền khóa
cat .env.example > .env
nano .env        # điền TELEGRAM_BOT_TOKEN=... và TELEGRAM_CHAT_ID=... (số, vd. 123456789)
chmod 600 .env   # chắc chắn quyền vẫn là 600
```

## 7. Chạy `check_sources.py` TRƯỚC khi cài dịch vụ

Kiểm IP Oracle có bị TradingView, Yahoo hay ForexFactory chặn không:

```bash
uv run --with-requirements requirements.txt python scripts/check_sources.py
```
Cần thấy `OK` ở cả ba dòng. Dòng `ERROR` (vd. HTTP 403/429) nghĩa là nguồn đó đang chặn IP: dừng ở đây, báo lại, đừng cài tiếp.
Ghi chú: ForexFactory có thể trả 429 tạm thời khi gọi dồn; chờ vài phút rồi chạy lại.

## 8. Bật dịch vụ systemd

Dùng script cài đặt sẵn có của repo (`deploy/install.sh`, cũng là script GitHub Actions gọi khi deploy). Script tạo `.venv`,
cài `requirements.txt`, rồi cài mọi dịch vụ trong `deploy/systemd/` (trong đó có `xm-bot.service`; user và thư mục được điền tự động):

```bash
cd ~/crypto-trading-bot
bash deploy/install.sh
systemctl status xm-bot
```
Thử: nhắn `/help` cho bot trong Telegram. Thiếu token/chat_id thì dịch vụ thoát với mã 1, log ghi rõ thiếu biến nào và
systemd không khởi động lại vô hạn (`RestartPreventExitStatus=1`); điền `.env` xong thì `sudo systemctl restart xm-bot`.

Máy Oracle đã chạy bot crypto cũ (xem `deploy/README.md`): script tự gỡ dịch vụ cũ; chỉ cần thêm hai biến Telegram vào `.env` sẵn có.

## 9. Xem log

```bash
journalctl -u xm-bot -f            # theo dõi trực tiếp
journalctl -u xm-bot --since today
```
Log không chứa token (đã che). Tin từ chat lạ chỉ để lại một dòng cảnh báo.

## 10. Cập nhật mã

- Khi Phase 2 đã gộp vào `main` và bạn bật tự động deploy (`deploy/README.md`): mỗi lần đẩy lên `main`, GitHub Actions tự
  cập nhật và khởi động lại bot.
- Trong lúc còn dùng nhánh `phase2` (trải nghiệm trước khi gộp), cập nhật tay:
  ```bash
  cd ~/crypto-trading-bot
  git pull
  bash deploy/install.sh
  journalctl -u xm-bot -n 20
  ```
  Lưu ý: workflow deploy tự động đồng bộ theo `main` (`git reset --hard origin/main`); nếu nó chạy khi máy đang ở `phase2`,
  máy sẽ quay về `main` (chưa có bot Telegram). Tạm tắt workflow hoặc chưa đặt secret cho tới khi gộp.

Trạng thái bot (offset, các cảnh báo đã gửi) nằm ở `data/telegram_state.json`, không mất khi cập nhật. Danh mục lệnh nằm ở `data/portfolio.json`.

## Lệnh trong Telegram

`/scan`, `/phantich MÃ`, `/kehoach MÃ buy|sell vào SL TP giáTV giáXM equity đỉnh`, `/open`, `/close`, `/danhmuc`, `/goiy`, `/help`.
Bot tự gửi: mỗi 15 phút khi thị trường của lệnh đang mở còn mở thì kiểm `pos-advice` và chỉ báo gợi ý MỚI khác HOLD;
07:30 giờ VN các ngày thường gửi tóm tắt `scan` và tin High hôm nay. Mọi tin kèm câu miễn trừ; mọi con số do chính các hàm
của `python -m app.cli` tính. Không có dữ liệu thì bot nói không có.
