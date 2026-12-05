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
    assert r["margin"] == 321.75 and r["verified"] is True and isinstance(r["lot"], float)
    assert j["warnings"] == []


def test_usdjpy():
    code, j = run("--symbol", "USDJPY", "--equity", "1000", "--peak", "1000", "--entry", "150.00",
                  "--sl", "149.50", "--spread", "0")
    r = j["risk"]
    assert code == 0 and r["lot"] == 0.149 and r["loss_per_lot"] == 334.45
    assert r["loss_at_sl"] == 49.83 and r["margin"] == 149


def test_margin_limited():
    code, j = run("--symbol", "GOLD", "--equity", "1000", "--peak", "1000", "--entry", "3575",
                  "--sl", "3570", "--free-margin", "200")
    assert code == 0 and j["reason_code"] == "MARGIN_LIMITED" and "MARGIN_LIMITED" in j["warnings"]
    assert j["risk"]["lot"] == 0.055 and j["risk"]["margin"] == 196.63


def test_breach_refused_exit_2():
    code, j = run("--symbol", "GOLD", "--equity", "800", "--peak", "1000", "--entry", "3575", "--sl", "3570")
    assert code == 2 and j["ok"] is False and j["reason_code"] == "BREACHED" and j["risk"]["lot"] == 0


def test_us03_case_and_peak_raised_buffer_low():
    code, j = run("--symbol", "GOLD", "--equity", "1040", "--peak", "1060", "--entry", "3575.3", "--sl", "3565")
    r = j["risk"]
    assert code == 0 and r["lot"] == 0.044 and r["buffer"] == 192 and r["buffer_pct"] == 90.56
    assert r["loss_at_sl"] == 47.74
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
    assert code == 0 and "Lot: 0.04" in out and "192,00" in out and "90,56%" in out
    p = subprocess.run([sys.executable, "-m", "app.cli", "risk", "--help"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    assert "BÁN (bid)" in p.stdout and "đệm bảo thủ" in p.stdout and "GIÁ HIỆN TẠI" in p.stdout


BASE = ["--symbol", "GOLD", "--equity", "1000", "--peak", "1000", "--entry", "3575", "--sl", "3570"]


def test_cli_bad_input_refused():
    for extra in (["--open-risk", "-100"], ["--spread", "-4"], ["--spread", "-5"],
                  ["--risk-pct", "0"], ["--risk-pct", "-5"], ["--risk-pct", "250"], ["--initial", "0"]):
        code, j = run(*BASE, *extra)
        assert code == 1 and j["reason_code"] == "BAD_INPUT" and j["ok"] is False, extra
    code, j = run("--symbol", "GOLD", "--equity", "0", "--peak", "0", "--entry", "3575", "--sl", "3570",
                  "--initial", "0")
    assert code == 1 and j["reason_code"] == "BAD_INPUT"


def test_cli_huge_value_refused_json():
    code, j = run(*BASE[:2], "--equity", "1e26", "--peak", "1000", "--entry", "3575", "--sl", "3570")
    assert code == 1 and j["ok"] is False and j["reason_code"] == "BAD_INPUT"
    assert "quá lớn" in j["message"]


def test_cli_arg_errors_json_exit_1():
    for bad in ("nan", "inf", "abc"):
        cmd = [sys.executable, "-m", "app.cli", "risk", "--symbol", "GOLD", "--equity", bad, "--peak", "1000",
               "--entry", "3575", "--sl", "3570", "--json"]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        j = json.loads(p.stdout)
        assert p.returncode == 1 and j["reason_code"] == "BAD_INPUT" and j["ok"] is False
        assert j["schema_version"] == "1" and j["warnings"] == []
    p = subprocess.run([sys.executable, "-m", "app.cli", "risk", "--json"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 1 and json.loads(p.stdout)["reason_code"] == "BAD_INPUT"


def test_cli_config_error_json(monkeypatch, tmp_path):
    import app.instruments as ins
    from app import cli
    bad = tmp_path / "b.yaml"
    bad.write_text("account_type: Standard\nverified: false\nverified_on: null\nsymbols:\n  GOLD: {quote_type: XXXUSD}\n")
    monkeypatch.setattr(ins, "DEFAULT_PATH", bad)
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(["risk", *BASE, "--json"])
    j = json.loads(buf.getvalue())
    assert code == 1 and j["reason_code"] == "CONFIG_ERROR" and "GOLD" in j["message"]
    assert j["risk"] is None and j["disclaimer"]


def test_cli_arg_error_json_has_risk_and_disclaimer():
    code, j = run("--symbol", "GOLD", "--equity", "abc", "--peak", "1000", "--entry", "3575", "--sl", "3570")
    assert code == 1 and j["risk"] is None and j["disclaimer"]


def test_display_rounds_down_toward_safety():
    code, j = run("--symbol", "GOLD", "--equity", "859.999", "--peak", "1000", "--entry", "3575", "--sl", "3570")
    r = j["risk"]
    assert "BUFFER_LOW" in j["warnings"] and r["buffer"] == 59.99 and r["buffer_pct"] == 29.99
    p = subprocess.run([sys.executable, "-m", "app.cli", "risk", "--symbol", "GOLD", "--equity", "859.999",
                        "--peak", "1000", "--entry", "3575", "--sl", "3570"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    assert "59,99 USD (29,99% biên)" in p.stdout
