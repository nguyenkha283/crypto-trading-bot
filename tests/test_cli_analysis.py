import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(cmd, *args):
    p = subprocess.run([sys.executable, "-m", "app.cli", cmd, *args, "--json"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, json.loads(p.stdout)


def contract(j):
    assert j["schema_version"] == "1"
    for k in ("ok", "reason_code", "message", "warnings", "disclaimer"):
        assert k in j


def test_conclude():
    code, j = run("conclude", "--h4", "up", "--h1", "up", "--m15", "flat")
    contract(j)
    assert code == 0 and j["ok"] and j["conclude"]["conclusion"] == "TĂNG"
    code, j = run("conclude", "--h4", "up", "--h1", "up", "--m15", "down")
    assert j["conclude"]["conclusion"] == "ĐỨNG NGOÀI"
    code, j = run("conclude", "--h4", "down", "--h1", "down", "--m15", "flat")
    assert j["conclude"]["conclusion"] == "GIẢM"


def test_conclude_bad_input():
    code, j = run("conclude", "--h4", "up", "--h1", "sideways", "--m15", "flat")
    assert code == 1 and j["reason_code"] == "BAD_INPUT" and j["ok"] is False and j["conclude"] is None
    code, j = run("conclude", "--h4", "up")
    assert code == 1 and j["reason_code"] == "BAD_INPUT"


def test_levels():
    code, j = run("levels", "--price", "3575", "--atr-h1", "6", "--levels", "3560,3568,3590,3600,3581,3587")
    contract(j)
    assert code == 0 and j["ok"]
    lv = j["levels"]
    assert lv["supports"] == [3568] and lv["resistances"] == [3581, 3587]
    assert lv["max_distance"] == 12 and isinstance(lv["supports"][0], float)


def test_levels_bad_input():
    for args in (("--price", "3575", "--atr-h1", "0", "--levels", "1"),
                 ("--price", "3575", "--atr-h1", "6", "--levels", "a,b"),
                 ("--price", "3575", "--atr-h1", "6", "--levels", "")):
        code, j = run("levels", *args)
        assert code == 1 and j["reason_code"] == "BAD_INPUT" and j["ok"] is False


def test_market():
    code, j = run("market", "--symbol", "GOLD", "--now", "2026-12-02T22:30:00Z")
    contract(j)
    m = j["market"]
    assert code == 0 and m["status"] == "closed" and m["tv_symbol"] == "GOLD" and m["tv_exchange"] == "TVC"
    code, j = run("market", "--symbol", "EURUSD", "--now", "2026-12-02T12:00:00+00:00")
    assert j["market"]["status"] == "open" and j["market"]["now_vn"] == "19:00 02/12"
    code, j = run("market", "--symbol", "EURUSD", "--now", "2026-12-05T12:00:00Z")
    assert j["market"]["status"] == "closed"
    code, j = run("market", "--symbol", "GOLD")  # mặc định: bây giờ
    assert code == 0 and j["market"]["status"] in ("open", "closed")


def test_market_errors():
    code, j = run("market", "--symbol", "XYZ")
    assert code == 2 and j["reason_code"] == "UNSUPPORTED_SYMBOL" and j["market"] is None
    code, j = run("market", "--symbol", "GOLD", "--now", "hôm qua")
    assert code == 1 and j["reason_code"] == "BAD_INPUT"


def test_deviation_ok_warn_reject():
    code, j = run("deviation", "--symbol", "GOLD", "--tv-price", "3575", "--xm-price", "3575.4")
    contract(j)
    assert code == 0 and j["ok"] and j["reason_code"] == "OK" and j["warnings"] == []
    d = j["deviation"]
    assert d["dev"] == 0.4 and d["level"] == "OK" and d["spread_ref"] == 0.55
    code, j = run("deviation", "--symbol", "GOLD", "--tv-price", "3575", "--xm-price", "3576.65")
    assert code == 0 and j["ok"] and "PRICE_DEVIATION" in j["warnings"] and j["deviation"]["level"] == "WARN"
    assert j["deviation"]["dev_spreads"] == 3
    code, j = run("deviation", "--symbol", "GOLD", "--tv-price", "3575", "--xm-price", "3576.66")
    assert code == 2 and j["ok"] is False and j["reason_code"] == "PRICE_DEVIATION"
    assert j["deviation"]["level"] == "REJECT"
    code, j = run("deviation", "--symbol", "EURUSD", "--tv-price", "1.10000", "--xm-price", "1.10019")
    assert code == 0 and j["deviation"]["level"] == "OK"


def test_lowercase_symbol_and_3dp():
    code, j = run("market", "--symbol", "gold", "--now", "2026-12-02T12:00:00Z")
    assert code == 0 and j["market"]["symbol"] == "GOLD"
    code, j = run("deviation", "--symbol", "eurusd", "--tv-price", "1.10000", "--xm-price", "1.10057")
    assert code == 0 and j["deviation"]["symbol"] == "EURUSD" and j["deviation"]["dev_spreads"] == 3
    code, j = run("deviation", "--symbol", "GOLD", "--tv-price", "3575", "--xm-price", "3576.6516")
    assert code == 2 and j["deviation"]["dev_spreads"] == 3.003


def test_deviation_errors():
    code, j = run("deviation", "--symbol", "XYZ", "--tv-price", "1", "--xm-price", "1")
    assert code == 2 and j["reason_code"] == "UNSUPPORTED_SYMBOL"
    code, j = run("deviation", "--symbol", "GOLD", "--tv-price", "abc", "--xm-price", "1")
    assert code == 1 and j["reason_code"] == "BAD_INPUT" and j["deviation"] is None
    code, j = run("deviation", "--symbol", "GOLD", "--tv-price", "-1", "--xm-price", "1")
    assert code == 1 and j["reason_code"] == "BAD_INPUT"


def test_text_mode():
    p = subprocess.run([sys.executable, "-m", "app.cli", "conclude", "--h4", "up", "--h1", "up",
                        "--m15", "up"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0 and "TĂNG" in p.stdout and "Gợi ý" in p.stdout
