import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ["--symbol", "GOLD", "--side", "buy", "--entry", "3575.3", "--sl", "3565", "--tp", "3597",
        "--tv-price", "3575.0", "--xm-price", "3575.4", "--equity", "1040", "--peak", "1060",
        "--now", "2026-11-28T23:40:00+07:00"]


def run(args, cmd="plan", js=True):
    extra = ["--no-news-check"] if cmd == "plan" else []  # US-14: test không gọi mạng
    p = subprocess.run([sys.executable, "-m", "app.cli", cmd, *args, *extra] + (["--json"] if js else []),
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    return p.returncode, (json.loads(p.stdout) if js else p.stdout)


def over(**kv):
    a = list(BASE)
    for k, v in kv.items():
        i = a.index("--" + k.replace("_", "-"))
        a[i + 1] = v
    return a


def test_main():
    code, j = run(BASE)
    assert code == 0 and j["ok"] and j["schema_version"] == "1" and j["reason_code"] == "OK"
    p = j["plan"]
    assert p["order_type"] == "MARKET" and p["lot_mt5"] == "0.044" and p["lot"] == 0.044
    assert p["loss_at_sl"] == 47.74 and p["rr_display"] == "1,94" and p["buffer_after"] == 144.26
    assert p["entry_mt5"] == "3575.30" and p["sl_mt5"] == "3565.00" and p["tp_mt5"] == "3597.00"
    assert p["expires_vn"] == "03:40 29/11" and p["expires_server"] == "22:40 28/11"
    assert p["shifted"] is False and p["dev_spreads"] == 0.727 and p["deviation"] == 0.4
    assert p["risk"]["lot"] == 0.044 and p["risk"]["buffer"] == 192
    assert j["disclaimer"] and j["warnings"] == ["HISTORY_UNAVAILABLE"]  # đệm rỗng khi test (conftest)


def test_matches_risk_cli():
    _, j = run(BASE)
    code, r = run(["--symbol", "GOLD", "--equity", "1040", "--peak", "1060", "--entry", "3575.3", "--sl", "3565"],
                  cmd="risk")
    assert j["plan"]["risk"] == r["risk"]


def test_text_output():
    code, out = run(BASE, js=False)
    assert code == 0
    assert "Vào: 3575.30 · SL: 3565.00 · TP: 3597.00" in out and "R:R 1,94" in out
    assert out.rstrip().endswith("Gợi ý — bạn tự quyết định và tự đặt lệnh trên trang thi.")


def test_missing_xm_price():
    a = [x for x in BASE]
    i = a.index("--xm-price")
    del a[i:i + 2]
    code, j = run(a)
    assert code == 1 and j["reason_code"] == "BAD_INPUT" and j["ok"] is False and j["plan"] is None


def test_shift_and_refuse():
    code, j = run(over(xm_price="3576.1"))
    assert code == 0 and j["plan"]["shifted"] and "PRICE_DEVIATION" in j["warnings"]
    assert j["plan"]["entry"] == 3576.4 and j["plan"]["deviation"] == 1.1
    code, j = run(over(xm_price="3577.2"))  # 4 spread
    assert code == 2 and j["reason_code"] == "PRICE_DEVIATION" and not j["ok"] and j["plan"] is None


def test_refusals_exit_2():
    code, j = run(over(sl="3580"))
    assert code == 2 and j["reason_code"] == "BAD_LEVELS"
    code, j = run(over(tp="3580"))
    assert code == 2 and j["reason_code"] == "RR_TOO_LOW" and "R:R" in j["message"]
    code, j = run(over(symbol="XYZ"))
    assert code == 2 and j["reason_code"] == "UNSUPPORTED_SYMBOL"
    code, j = run(over(equity="800", peak="1000"))
    assert code == 2 and j["reason_code"] == "BREACHED" and j["plan"] is None and j["risk"]["buffer"] == 0


def test_order_flags():
    code, j = run(over(entry="3574", sl="3563", tp="3600") )
    assert j["plan"]["order_type"] == "BUY LIMIT"
    code, j = run(over(entry="3574", sl="3563", tp="3600") + ["--order", "market"])
    assert code == 2 and j["reason_code"] == "PRICE_DEVIATION"


def test_buffer_low_override():
    a = over(equity="850", peak="1000", entry="3575.3", sl="3570", tp="3590")
    code, j = run(a)
    assert code == 2 and j["reason_code"] == "BUFFER_LOW"
    code, j = run(a + ["--allow-low-buffer"])
    assert code == 0 and j["ok"] and "BUFFER_LOW" in j["warnings"]


def test_margin_limited_ok_true():
    code, j = run(BASE + ["--free-margin", "100"])
    assert code == 0 and j["ok"] and j["reason_code"] == "MARGIN_LIMITED"


def test_summer_expiry():
    code, j = run(over(now="2026-07-10T10:00:00+07:00"))
    assert j["plan"]["expires_vn"] == "14:00 10/07" and j["plan"]["expires_server"] == "10:00 10/07"
    assert j["plan"]["server_offset_hours"] == 3


def test_formats_eurusd_usdjpy():
    code, j = run(["--symbol", "EURUSD", "--side", "buy", "--entry", "1.0974", "--sl", "1.0950", "--tp", "1.1030",
                   "--tv-price", "1.0974", "--xm-price", "1.0974", "--equity", "1000", "--peak", "1000"])
    assert code == 0 and j["plan"]["entry_mt5"] == "1.09740"
    code, j = run(["--symbol", "USDJPY", "--side", "buy", "--entry", "150", "--sl", "149.5", "--tp", "151",
                   "--tv-price", "150", "--xm-price", "150", "--equity", "1000", "--peak", "1000"])
    assert code == 0 and j["plan"]["entry_mt5"] == "150.000"


def test_bad_input():
    code, j = run(over(entry="abc"))
    assert code == 1 and j["reason_code"] == "BAD_INPUT"
    code, j = run(BASE + ["--valid-hours", "0"])
    assert code == 1 and j["reason_code"] == "BAD_INPUT"


def test_sl_offset_cli():
    code, j = run(["--symbol", "GOLD", "--side", "buy", "--level", "3565", "--atr-h1", "6"], cmd="sl-offset")
    assert code == 0 and j["ok"] and j["sl_offset"]["sl"] == 3562 and j["sl_offset"]["sl_mt5"] == "3562.00"
    code, j = run(["--symbol", "GOLD", "--side", "sell", "--level", "3590", "--atr-h1", "0"], cmd="sl-offset")
    assert code == 1 and j["reason_code"] == "BAD_INPUT"


def test_rr_object_and_dev_mt5():
    code, j = run(over(tp="3580"))
    assert code == 2 and j["rr"]["rr_display"] and isinstance(j["rr"]["rr"], float)
    code, j = run(["--symbol", "EURUSD", "--side", "buy", "--entry", "1.0974", "--sl", "1.0950", "--tp", "1.1030",
                   "--tv-price", "1.09740", "--xm-price", "1.09741", "--equity", "1000", "--peak", "1000"])
    assert j["plan"]["dev_mt5"] == "0.00001"
    code, d = run(["--symbol", "EURUSD", "--tv-price", "1.09740", "--xm-price", "1.09741"], cmd="deviation")
    assert d["deviation"]["dev_mt5"] == "0.00001"


def test_cross_refused():
    code, j = run(over(symbol="EURGBP"))
    assert code == 2 and j["reason_code"] == "UNSUPPORTED_SYMBOL"
