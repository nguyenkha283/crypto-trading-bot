import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(*args, js=True):
    cmd = [sys.executable, "-m", "app.cli", "risk", *args] + (["--json"] if js else [])
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    return p.returncode, (json.loads(p.stdout) if js else p.stdout)


def test_gold_basic():
    code, j = run("--symbol", "GOLD", "--equity", "1000", "--peak", "1000", "--entry", "3575", "--sl", "3570")
    assert code == 0 and j["ok"] is True and j["schema_version"] == "1" and j["reason_code"] == "OK"
    r = j["risk"]
    assert r["lot"] == 0.09 and r["buffer"] == 200 and r["buffer_pct"] == 100
    assert r["budget"] == 50 and r["loss_per_lot"] == 555 and r["loss_at_sl"] == 49.95
    assert r["margin"] == 321.75 and r["verified"] is False and isinstance(r["lot"], float)
    assert j["warnings"] == []


def test_usdjpy():
    code, j = run("--symbol", "USDJPY", "--equity", "1000", "--peak", "1000", "--entry", "150.00",
                  "--sl", "149.50", "--spread", "0")
    r = j["risk"]
    assert code == 0 and r["lot"] == 0.14 and r["loss_per_lot"] == 334.45
    assert r["loss_at_sl"] == 46.82 and r["margin"] == 140


def test_margin_limited():
    code, j = run("--symbol", "GOLD", "--equity", "1000", "--peak", "1000", "--entry", "3575",
                  "--sl", "3570", "--free-margin", "200")
    assert code == 0 and j["reason_code"] == "MARGIN_LIMITED" and "MARGIN_LIMITED" in j["warnings"]
    assert j["risk"]["lot"] == 0.05 and j["risk"]["margin"] == 178.75


def test_breach_refused_exit_2():
    code, j = run("--symbol", "GOLD", "--equity", "800", "--peak", "1000", "--entry", "3575", "--sl", "3570")
    assert code == 2 and j["ok"] is False and j["reason_code"] == "BREACHED" and j["risk"]["lot"] == 0


def test_us03_case_and_peak_raised_buffer_low():
    code, j = run("--symbol", "GOLD", "--equity", "1040", "--peak", "1060", "--entry", "3575.3", "--sl", "3565")
    r = j["risk"]
    assert code == 0 and r["lot"] == 0.04 and r["buffer"] == 192 and r["buffer_pct"] == 90.57
    assert r["loss_at_sl"] == 43.4
    code, j = run("--symbol", "GOLD", "--equity", "850", "--peak", "800", "--entry", "3575", "--sl", "3570")
    assert "PEAK_RAISED" in j["warnings"] and "BUFFER_LOW" in j["warnings"]


def test_unsupported_symbol():
    code, j = run("--symbol", "EURGBP", "--equity", "1000", "--peak", "1000", "--entry", "0.85", "--sl", "0.84")
    assert code == 2 and j["reason_code"] == "UNSUPPORTED_SYMBOL"


def test_exact_multiple_risk_pct():
    code, j = run("--symbol", "EURUSD", "--equity", "1000", "--peak", "1000", "--entry", "1.1000",
                  "--sl", "1.0980", "--spread", "0", "--risk-pct", "7", "--free-margin", "100000")
    assert j["risk"]["lot"] == 0.07


def test_text_output_and_help():
    code, out = run("--symbol", "GOLD", "--equity", "1040", "--peak", "1060", "--entry", "3575.3",
                    "--sl", "3565", js=False)
    assert code == 0 and "Lot: 0.04" in out and "192,00" in out and "90,57%" in out
    p = subprocess.run([sys.executable, "-m", "app.cli", "risk", "--help"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    assert "BÁN (bid)" in p.stdout and "đệm bảo thủ" in p.stdout and "GIÁ HIỆN TẠI" in p.stdout
