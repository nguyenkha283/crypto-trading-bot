import json
import re
from pathlib import Path

from app.instruments import load_config

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "xm-analyst" / "SKILL.md"


def test_yaml_has_tv_fields():
    cfg = load_config()
    for sym in ("GOLD", "EURUSD", "USDJPY"):
        i = cfg.instruments[sym]
        assert i.tv_symbol and i.tv_exchange
    assert (cfg.instruments["GOLD"].tv_symbol, cfg.instruments["GOLD"].tv_exchange) == ("GOLD", "TVC")
    assert cfg.instruments["EURUSD"].tv_exchange == "FX_IDC"
    assert all(i.tv_symbol and i.tv_exchange for i in cfg.instruments.values())


def test_no_broken_mcp_server():
    # US-02b: tradingview-mcp-server bị gỡ khỏi PyPI; dữ liệu lấy bằng `app.cli tv`, không còn .mcp.json
    assert not (ROOT / ".mcp.json").exists()
    t = SKILL.read_text(encoding="utf-8")
    for gone in ("multi_timeframe_analysis", "coin_analysis", "tradingview-mcp", "atr.value", "current_price"):
        assert gone not in t, gone


def test_skill_frontmatter():
    text = SKILL.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert m
    fm = m.group(1)
    assert re.search(r"^name: xm-analyst$", fm, re.M)
    assert re.search(r"^description: \S", fm, re.M)


def test_skill_content():
    from app import DISCLAIMER
    t = SKILL.read_text(encoding="utf-8")
    for needle in ("app.cli tv --symbol", "conclude", "levels", "deviation",
                   "python -m app.cli market", "config/instruments.yaml", "tv_symbol", "tv_exchange",
                   "Chống bịa số", "không đưa mức giá", "Cấm", "trình duyệt", "NO_DATA", "DATA_DELAYED",
                   "tv.conclusion", "tv.bias", "tv.atr_h1", "tv.rsi", "tv.realtime", "tv.fetched_vn",
                   "tv.supports_mt5", "tv.resistances_mt5", "delayed", "GMT+7",
                   "uv run python -m app.cli", "bid", DISCLAIMER):
        assert needle in t, needle
    for section in ("Kết luận:", "Lý do:", "Hỗ trợ:", "Kháng cự:", "Sai khi:", "Giá XM:", "Lưu ý:",
                    "giá TradingView có thể lệch giá XM; đối chiếu trên trang thi."):
        assert section in t, section
    assert "python -m app.cli" not in t.replace("uv run python -m app.cli", "")
    assert "<real-time" not in t and "real-time |" not in t
    assert "Không bao giờ tự ghi \"real-time\" khi `tv.realtime` không phải true" in t
    # market phải được gọi trước khi lấy dữ liệu
    assert t.index("python -m app.cli market") < t.index("python -m app.cli tv --symbol")
    assert t.rstrip().endswith("`" + DISCLAIMER + "`")


def test_readme_windows_section():
    t = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("Windows", "Python 3.12", "astral.sh/uv/install.ps1", "uv venv",
                   "uv pip install -r requirements.txt", "uv run python -m app.cli market --symbol GOLD --json", "tradingview", "phân tích GOLD"):
        assert needle in t, needle


def test_skill_plan_section():
    from app import DISCLAIMER
    t = SKILL.read_text(encoding="utf-8")
    i = t.index("## Kế hoạch lệnh")
    sec = t[i:t.index("## Chống bịa số")]
    for needle in ("plan --symbol", "--xm-price", "sl-offset", "ĐỨNG NGOÀI", "không gọi `plan`", "RR_TOO_LOW",
                   "PRICE_DEVIATION", "BUFFER_LOW", "MARGIN_LIMITED", "reason_code", "`ok`", "entry_mt5", "sl_mt5",
                   "tp_mt5", "lot_mt5", "rr_display", "expires_vn", "expires_server", "Không tự nhẩm",
                   "max(spread, 0,5 x ATR H1)", "1,5", "Thiếu giá XM", "--json", "KẾ HOẠCH LỆNH", DISCLAIMER):
        assert needle in sec, needle
    # ĐỨNG NGOÀI nằm trong điều kiện không gọi plan, thị trường đóng và dữ liệu lỗi cũng vậy
    assert "ĐỨNG NGOÀI` thì không có kế hoạch, không gọi `plan`" in sec
    assert "thị trường không đóng" in sec.lower()
    assert "python -m app.cli" not in sec.replace("uv run python -m app.cli", "")
    # phần US-02 vẫn còn nguyên, và dòng cuối vẫn là câu miễn trừ
    assert t.index("## Bước 5") < i
    assert t.rstrip().endswith("`" + DISCLAIMER + "`")


def test_skill_description_triggers():
    t = SKILL.read_text(encoding="utf-8")
    desc = re.search(r"^description: (.*)$", t, re.M).group(1)
    for w in ("kế hoạch lệnh", "kế hoạch GOLD", "lot", "vào lệnh", "tính lot"):
        assert w in desc, w
    sec = t[t.index("## Kế hoạch lệnh"):t.index("## Chống bịa số")]
    for w in ("sl_offset.sl_mt5", "rr.rr_display", "dev_mt5", "tv.realtime", "tv.price_mt5", "tv.atr_h1"):
        assert w in sec, w
    r = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "plan|sl-offset" in r and "kế hoạch GOLD, equity 1040" in r
    assert "Daily Arena" not in r and "chưa có code" not in r


def test_skill_news_context_section():
    # US-16: tin chữ chỉ là bối cảnh, phải có nguồn, không đổi kết luận
    t = SKILL.read_text(encoding="utf-8")
    assert "## Bối cảnh tin tức" in t
    sec = t.split("## Bối cảnh tin tức", 1)[1].split("\n## ", 1)[0]
    assert "không bao giờ đổi kết luận, mức giá, lot hay quyết định từ chối" in sec
    assert "tên trang, liên kết, giờ đăng" in sec
    assert "tối đa 2 lượt" in sec and "Tối đa **5 ý**" in sec
    assert "Không tìm thấy tin đáng chú ý trong 24 giờ qua." in sec
    assert "Không trích số liệu giá" in sec
    assert "Không mở trang của sàn XM" in sec
    assert "WebSearch không có" in sec
    desc = re.search(r"^description: (.*)$", t, re.M).group(1)
    assert '"tin tức"' in desc and '"news"' in desc
    assert t.rstrip().endswith("`" + __import__("app").DISCLAIMER + "`")


def test_readme_news_section():
    t = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "## Tin tức chữ" in t
    assert "không có trên Telegram" in t
