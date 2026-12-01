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


def test_mcp_json_pinned():
    j = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))
    assert list(j["mcpServers"]) == ["tradingview"]
    s = j["mcpServers"]["tradingview"]
    assert s["command"] == "uvx"
    assert s["args"] == ["--python", "3.12", "--from", "tradingview-mcp-server==0.8.1", "tradingview-mcp"]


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
    for needle in ("multi_timeframe_analysis", "coin_analysis", "conclude", "levels", "deviation",
                   "python -m app.cli market", "config/instruments.yaml", "tv_symbol", "tv_exchange",
                   "Chống bịa số", "không đưa mức giá", "Cấm", "trình duyệt", "Bullish", "Bearish",
                   "Neutral", "bias", "atr.value", "delayed", "GMT+7", DISCLAIMER):
        assert needle in t, needle
    for section in ("Kết luận:", "Lý do:", "Hỗ trợ:", "Kháng cự:", "Sai khi:", "Giá XM:", "Lưu ý:",
                    "giá TradingView có thể lệch giá XM; đối chiếu trên trang thi."):
        assert section in t, section
    # market phải được gọi trước khi lấy dữ liệu
    assert t.index("python -m app.cli market") < t.index("multi_timeframe_analysis(")
    assert t.rstrip().endswith("`" + DISCLAIMER + "`")


def test_readme_windows_section():
    t = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("Windows", "Python 3.12", "astral.sh/uv/install.ps1", "uv venv",
                   "uv pip install -r requirements.txt", "tradingview", "phân tích GOLD"):
        assert needle in t, needle
