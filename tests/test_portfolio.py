"""US-11: danh mục lệnh ghi tay. Không mạng; tệp luôn nằm trong thư mục tạm."""
import json
import os
import subprocess
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

from app import cli, codes, portfolio as pf, tv as tv_mod
from app.risk import calc_lot

ROOT = Path(__file__).resolve().parent.parent
GOLD = dict(symbol="GOLD", side="buy", lot="0.044", entry="2650.5", sl="2640", tp="2670")


@pytest.fixture
def pfile(tmp_path):
    return tmp_path / "sub" / "portfolio.json"


def err(fn, *a, **k):
    with pytest.raises(pf.PortfolioError) as e:
        fn(*a, **k)
    return e.value.code


def test_open_close_list(pfile):
    q = pf.open_position(**GOLD, note="thử", p=pfile)
    assert q["id"] == 1 and q["sl"] == "2640" and q["closed_utc"] is None
    q2 = pf.open_position("EURUSD", "sell", "0.01", "1.1", "1.102", None, p=pfile)
    assert q2["id"] == 2 and q2["tp"] is None
    assert [x["id"] for x in pf.list_positions(p=pfile)] == [1, 2]
    c = pf.close_position(1, "2661.2", p=pfile)
    assert c["closed_utc"] and c["close_price"] == "2661.2"
    # 10,7 x 100 x 0,044 = 47,08 (không spread)
    assert D(c["result_usd"]) == D("47.08")
    assert [x["id"] for x in pf.list_positions(p=pfile)] == [2]
    assert [x["id"] for x in pf.list_positions(include_closed=True, p=pfile)] == [1, 2]
    # id không tái sử dụng sau khi đóng
    assert pf.open_position(**GOLD, p=pfile)["id"] == 3


def test_close_loss_and_sell(pfile):
    pf.open_position(**GOLD, p=pfile)
    pf.open_position("GOLD", "sell", "0.01", "2650", "2660", None, p=pfile)
    assert D(pf.close_position(1, "2640", p=pfile)["result_usd"]) == D("-46.20")   # 10,5 x 100 x 0,044
    assert D(pf.close_position(2, "2640", p=pfile)["result_usd"]) == D("10.00")    # bán lãi 10 x 100 x 0,01


def test_usdxxx_pnl_uses_calculator(pfile):
    pf.open_position("USDJPY", "buy", "0.1", "150", "149", None, p=pfile)
    c = pf.close_position(1, "151", p=pfile)
    ref = calc_lot("USDJPY", 1e6, 1e6, 150, 151, spread=0).loss_per_lot * D("0.1")
    assert D(c["result_usd"]) == ref.quantize(D("0.01")) and D(c["result_usd"]) > 0


def test_validation(pfile):
    assert err(pf.open_position, "XYZ", "buy", "0.1", "1", "0.9", p=pfile) == codes.UNSUPPORTED_SYMBOL
    assert err(pf.open_position, "SILVER", "buy", "0.1", "30", "29", p=pfile) == codes.SPEC_UNVERIFIED
    assert err(pf.open_position, "GOLD", "buy", "0.0445", "2650", "2640", p=pfile) == codes.BAD_INPUT   # sai lot_step
    assert err(pf.open_position, "GOLD", "buy", "0.005", "2650", "2640", p=pfile) == codes.BAD_INPUT    # < min_lot
    assert err(pf.open_position, "GOLD", "buy", "0.05", "2650", "2660", p=pfile) == codes.BAD_INPUT     # SL sai phía
    assert err(pf.open_position, "GOLD", "sell", "0.05", "2650", "2640", p=pfile) == codes.BAD_INPUT
    assert err(pf.open_position, "GOLD", "buy", "0.05", "2650", "2640", "2600", p=pfile) == codes.BAD_INPUT  # TP sai phía
    assert err(pf.open_position, "GOLD", "up", "0.05", "2650", "2640", p=pfile) == codes.BAD_INPUT
    assert err(pf.open_position, "GOLD", "buy", "nan", "2650", "2640", p=pfile) == codes.BAD_INPUT
    assert not pfile.exists()  # đầu vào sai không tạo tệp


def test_close_not_found(pfile):
    assert err(pf.close_position, 9, "1", p=pfile) == codes.POSITION_NOT_FOUND
    pf.open_position(**GOLD, p=pfile)
    pf.close_position(1, "2650", p=pfile)
    assert err(pf.close_position, 1, "2650", p=pfile) == codes.POSITION_NOT_FOUND


@pytest.mark.parametrize("content", ["{not json", "[]", '{"schema_version": 2, "next_id": 1, "positions": []}',
                                     '{"schema_version": 1, "next_id": 1, "positions": [{"id": 1}]}', ""])
def test_corrupt_file_never_touched(pfile, content):
    pfile.parent.mkdir(parents=True)
    pfile.write_text(content, encoding="utf-8")
    assert err(pf.open_position, **GOLD, p=pfile) == codes.CONFIG_ERROR
    assert err(pf.close_position, 1, "1", p=pfile) == codes.CONFIG_ERROR
    assert err(pf.list_positions, p=pfile) == codes.CONFIG_ERROR
    assert pfile.read_text(encoding="utf-8") == content
    assert [x.name for x in pfile.parent.iterdir()] == [pfile.name]


def test_atomic_write_uses_replace_and_leaves_no_tmp(pfile, monkeypatch):
    pf.open_position(**GOLD, p=pfile)
    before = pfile.read_text(encoding="utf-8")
    real, calls = os.replace, []
    monkeypatch.setattr(os, "replace", lambda a, b: calls.append((a, b)) or real(a, b))
    pf.open_position(**GOLD, p=pfile)
    assert len(calls) == 1 and Path(calls[0][1]) == pfile
    assert json.loads(pfile.read_text(encoding="utf-8"))["schema_version"] == 1
    assert [x.name for x in pfile.parent.iterdir()] == [pfile.name]
    # lỗi giữa chừng: tệp cũ còn nguyên, không để tệp tạm
    cur = pfile.read_text(encoding="utf-8")
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(OSError("đầy đĩa")))
    assert err(pf.open_position, **GOLD, p=pfile) == codes.CONFIG_ERROR
    assert pfile.read_text(encoding="utf-8") == cur != before
    assert [x.name for x in pfile.parent.iterdir()] == [pfile.name]


def test_open_risk_matches_risk_calculator(pfile):
    pf.open_position(**GOLD, p=pfile)
    pf.open_position("EURUSD", "sell", "0.02", "1.1", "1.103", None, p=pfile)
    pf.open_position("USDJPY", "buy", "0.1", "150", "149", None, p=pfile)
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640", None, p=pfile)
    pf.close_position(4, "2650", p=pfile)  # lệnh đã đóng không tính
    r = pf.open_risk_usd(pf.list_positions(p=pfile))
    exp = D(0)
    for sym, lot, e, sl in (("GOLD", "0.044", 2650.5, 2640), ("EURUSD", "0.02", 1.1, 1.103), ("USDJPY", "0.1", 150, 149)):
        exp += D(lot) * calc_lot(sym, 1000, 1000, e, sl).loss_per_lot
    assert r["usd"].quantize(D("0.0001")) == exp.quantize(D("0.0001")) and not r["unlimited"] and r["no_sl_ids"] == []
    assert r["per_position"][1] == D("0.044") * D("1105")   # (10,5 + 0,55) x 100 x 0,044


def test_open_risk_no_sl_unlimited(pfile):
    pf.open_position(**GOLD, p=pfile)
    pf.open_position("GOLD", "buy", "0.01", "2650", None, None, p=pfile)
    r = pf.open_risk_usd(pf.list_positions(p=pfile))
    assert r["unlimited"] and r["no_sl_ids"] == [2]
    assert r["usd"] == D("0.044") * D("1105")  # không cộng số bịa cho lệnh không SL


def test_mark_with_fake_prices(pfile):
    pf.open_position(**GOLD, p=pfile)
    pf.open_position("EURUSD", "sell", "0.01", "1.1", "1.102", "1.09", p=pfile)
    pf.open_position("GOLD", "sell", "0.01", "2650", None, None, p=pfile)
    ms = {m["id"]: m for m in pf.mark(pf.list_positions(p=pfile), {"GOLD": {"price": "2655.5", "atr_h1": "5"}})}
    assert ms[1]["floating_usd"] == D("5") * 100 * D("0.044") and ms[1]["price_source"] == pf.PRICE_SOURCE
    assert "TradingView" in pf.PRICE_SOURCE and "XM" in pf.PRICE_SOURCE
    assert ms[1]["sl_distance_atr"] == D("15.5") / 5 and ms[1]["tp_distance_atr"] == D("14.5") / 5
    assert ms[3]["floating_usd"] == D("-5.5") * 100 * D("0.01") and ms[3]["sl_distance_atr"] is None
    assert ms[3]["reason_code"] == codes.NO_SL
    assert ms[2]["floating_usd"] is None and ms[2]["reason_code"] == codes.NO_DATA   # EURUSD không có giá
    # vượt SL: khoảng cách âm
    m = pf.mark(pf.list_positions(p=pfile)[:1], {"GOLD": {"price": "2638", "atr_h1": "5"}})[0]
    assert m["sl_distance_atr"] == D("-0.4") and m["floating_usd"] < 0


def test_default_path_env(monkeypatch, tmp_path):
    monkeypatch.setenv(pf.ENV_VAR, str(tmp_path / "x.json"))
    assert pf.path() == tmp_path / "x.json"
    pf.open_position(**GOLD)
    assert (tmp_path / "x.json").exists()


# ---------- CLI ----------

def run(args, env_path, js=True):
    env = {**os.environ, "XMBOT_PORTFOLIO": str(env_path)}
    p = subprocess.run([sys.executable, "-m", "app.cli", *args] + (["--json"] if js else []), cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", env=env)
    return p.returncode, (json.loads(p.stdout) if js and p.stdout.strip() else p.stdout), p.stderr


def test_cli_open_close(pfile):
    code, j, _ = run(["pos-open", "--symbol", "gold", "--side", "buy", "--lot", "0.044", "--entry", "2650.5",
                      "--sl", "2640", "--tp", "2670", "--note", "x", "--now", "2026-12-06T01:00:00Z"], pfile)
    assert code == 0 and j["ok"] and j["pos_open"]["position"]["id"] == 1 and j["warnings"] == []
    assert j["pos_open"]["position"]["opened_utc"] == "2026-12-06T01:00:00+00:00"
    code, j, _ = run(["pos-close", "--id", "1", "--price", "2661.2"], pfile)
    assert code == 0 and j["pos_close"]["position"]["result_usd"] == 47.08
    code, j, _ = run(["pos-close", "--id", "1", "--price", "2661.2"], pfile)
    assert code == 2 and j["reason_code"] == "POSITION_NOT_FOUND"


def test_cli_errors(pfile):
    code, j, _ = run(["pos-open", "--symbol", "GOLD", "--side", "buy", "--lot", "0.044", "--entry", "2650", "--sl", "2660"], pfile)
    assert code == 1 and j["reason_code"] == "BAD_INPUT"
    code, j, _ = run(["pos-open", "--symbol", "SILVER", "--side", "buy", "--lot", "0.1", "--entry", "30", "--sl", "29"], pfile)
    assert code == 2 and j["reason_code"] == "SPEC_UNVERIFIED"
    pfile.parent.mkdir(parents=True, exist_ok=True)
    pfile.write_text("{hỏng", encoding="utf-8")
    code, j, _ = run(["pos-open", "--symbol", "GOLD", "--side", "buy", "--lot", "0.044", "--entry", "2650", "--sl", "2640"], pfile)
    assert code == 1 and j["reason_code"] == "CONFIG_ERROR" and pfile.read_text(encoding="utf-8") == "{hỏng"
    code, j, _ = run(["pos-list"], pfile)
    assert code == 1 and j["reason_code"] == "CONFIG_ERROR"


def _fake_tv(prices):
    def analyze(inst, *a, **k):
        v = prices.get(inst.symbol)
        if v is None:
            return tv_mod.TvResult(False, codes.NO_DATA, "Không có dữ liệu: giả")
        return tv_mod.TvResult(True, codes.OK, "", [], {"price": v[0], "atr_h1": v[1]})
    return analyze


def test_cli_pos_list_fake_prices(pfile, monkeypatch, capsys):
    monkeypatch.setenv(pf.ENV_VAR, str(pfile))
    monkeypatch.setattr(tv_mod, "analyze", _fake_tv({"GOLD": (2655.5, 5.0)}))
    pf.open_position(**GOLD)
    pf.open_position("EURUSD", "sell", "0.01", "1.1", "1.102")
    pf.open_position("GOLD", "buy", "0.01", "2650", None)
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640")
    pf.close_position(4, "2651")
    assert cli.main(["pos-list", "--json"]) == 0
    j = json.loads(capsys.readouterr().out)
    p = j["pos_list"]
    assert j["ok"] and set(j["warnings"]) == {"NO_SL", "NO_DATA", "OPEN_RISK_UNKNOWN"}
    assert p["open_count"] == 3 and p["open_risk_unlimited"] and p["no_sl_ids"] == [3]
    assert "TradingView" in p["price_source"] and len(p["positions"]) == 3
    m = {x["id"]: x["mark"] for x in p["positions"]}
    assert m[1]["floating_usd"] == 22.0 and m[2]["floating_usd"] is None and m[2]["reason_code"] == "NO_DATA"
    assert m[3]["floating_usd"] == 5.5 and m[3]["sl_distance_atr"] is None
    exp = D("0.044") * calc_lot("GOLD", 1000, 1000, 2655.5, 2640).loss_per_lot + \
        D("0.01") * calc_lot("EURUSD", 1000, 1000, 1.1, 1.102).loss_per_lot
    assert p["open_risk_usd"] == float(exp.quantize(D("0.01"), rounding="ROUND_CEILING")) and p["open_risk_unknown_ids"] == [2]
    assert p["floating_total_usd"] == 27.5 and p["floating_complete"] is False
    assert cli.main(["pos-list", "--all"]) == 0
    out = capsys.readouterr().out
    assert "không phải giá XM" in out and "KHÔNG CÓ" in out and "ĐÃ ĐÓNG" in out and "NO_DATA" in out
    assert cli.main(["pos-list", "--all", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["pos_list"]["positions"]) == 4


# ---------- plan + open_risk (giá hiện tại, tv giả, không mạng) ----------

BASE = ["plan", "--symbol", "GOLD", "--side", "buy", "--entry", "3575.3", "--sl", "3565", "--tp", "3597",
        "--tv-price", "3575.0", "--xm-price", "3575.4", "--equity", "1040", "--peak", "1060",
        "--now", "2026-11-28T23:40:00+07:00", "--no-news-check"]


def jmain(argv, capsys):
    code = cli.main(argv + ["--json"])
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def env(pfile, monkeypatch):
    monkeypatch.setenv(pf.ENV_VAR, str(pfile))
    return pfile


def test_plan_without_file_unchanged(pfile):
    code, j, _ = run(BASE, pfile)
    assert code == 0 and j["open_risk_source"] == "none" and j["plan"]["lot_mt5"] == "0.044"
    assert j["open_risk_usd"] == 0 and j["open_risk_basis"]
    assert not pfile.exists()


def test_plan_uses_current_price_basis(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650.5", "2640")
    monkeypatch.setattr(tv_mod, "analyze", _fake_tv({"GOLD": (2650.5, 5.0)}))
    code, j = jmain(BASE, capsys)
    entry_risk = D("0.01") * calc_lot("GOLD", 1000, 1000, 2650.5, 2640).loss_per_lot
    assert code == 0 and j["open_risk_source"] == "portfolio" and "giá hiện tại" in j["open_risk_basis"]
    assert j["open_risk_usd"] == float(entry_risk.quantize(D("0.01"), rounding="ROUND_CEILING"))
    _, jf = jmain(BASE + ["--open-risk", str(entry_risk)], capsys)
    assert j["plan"] == jf["plan"] and jf["open_risk_source"] == "flag" and jf["open_risk_usd"] > 0
    # đang lãi, SL chưa dời: rủi ro thật tính từ giá hiện tại, lớn hơn cơ sở giá vào -> lot nhỏ hơn
    monkeypatch.setattr(tv_mod, "analyze", _fake_tv({"GOLD": (2660.0, 5.0)}))
    code, jp = jmain(BASE, capsys)
    cur_risk = D("0.01") * calc_lot("GOLD", 1000, 1000, 2660, 2640).loss_per_lot
    assert cur_risk > entry_risk
    assert jp["open_risk_usd"] == float(cur_risk.quantize(D("0.01"), rounding="ROUND_CEILING"))
    assert jp["plan"]["lot"] < j["plan"]["lot"]


def test_plan_text_shows_open_risk(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650.5", "2640")
    monkeypatch.setattr(tv_mod, "analyze", _fake_tv({"GOLD": (2650.5, 5.0)}))
    assert cli.main(BASE) == 0
    out = capsys.readouterr().out
    assert "Rủi ro mở đã dùng" in out and "nguồn: portfolio" in out and "cơ sở:" in out


def test_plan_trailing_sl_profit_side(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640")
    pf.move_sl(1, "2655")  # SL phía lãi của giá vào
    q = pf.list_positions()[0]
    assert q["sl"] == "2655" and q["sl_history"][0]["from"] == "2640" and q["sl_history"][0]["to"] == "2655"
    r0 = pf.open_risk_usd([q])
    assert r0["usd"] == 0  # cơ sở giá vào sàn 0
    r1 = pf.open_risk_usd([q], prices={"GOLD": {"price": 2662}})
    assert r1["usd"] == D("0.01") * calc_lot("GOLD", 1000, 1000, 2662, 2655).loss_per_lot > 0
    r2 = pf.open_risk_usd([q], prices={"GOLD": {"price": 2650}})  # giá đã dưới SL: sàn 0
    assert r2["usd"] == 0 and r2["unknown_ids"] == []


def test_plan_unknown_price_refused_but_flag_skips_tv(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650.5", "2640")
    monkeypatch.setattr(tv_mod, "analyze", _fake_tv({}))
    code, j = jmain(BASE, capsys)
    assert code == 2 and j["reason_code"] == "OPEN_RISK_UNKNOWN" and j["plan"] is None and "--open-risk" in j["message"]

    def boom(*a, **k):
        raise AssertionError("không được gọi tv khi có --open-risk")
    monkeypatch.setattr(tv_mod, "analyze", boom)
    code, j = jmain(BASE + ["--open-risk", "5"], capsys)
    assert code == 0 and j["open_risk_source"] == "flag" and j["open_risk_usd"] == 5


def test_plan_no_sl_refused_unless_flag(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650", None)
    monkeypatch.setattr(tv_mod, "analyze", _fake_tv({"GOLD": (2650.5, 5.0)}))
    code, j = jmain(BASE, capsys)
    assert code == 2 and j["reason_code"] == "NO_SL" and j["plan"] is None and j["open_risk_source"] == "portfolio"
    code, j = jmain(BASE + ["--open-risk", "5"], capsys)
    assert code == 0 and j["open_risk_source"] == "flag"


def test_plan_corrupt_portfolio(pfile):
    pfile.parent.mkdir(parents=True)
    pfile.write_text("xx", encoding="utf-8")
    code, j, _ = run(BASE, pfile)
    assert code == 1 and j["reason_code"] == "CONFIG_ERROR" and pfile.read_text(encoding="utf-8") == "xx"
    code, j, _ = run(BASE + ["--open-risk", "0"], pfile)  # cờ tay ghi đè: không đọc danh mục
    assert code == 0 and j["open_risk_source"] == "flag"


def test_unknown_symbol_in_file_is_config_error(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640")
    raw = json.loads(env.read_text(encoding="utf-8"))
    raw["positions"][0]["symbol"] = "ZZZ"
    text = json.dumps(raw)
    env.write_text(text, encoding="utf-8")
    monkeypatch.setattr(tv_mod, "analyze", _fake_tv({}))
    for argv in (["pos-list"], BASE, ["pos-sl", "--id", "1", "--sl", "2641"]):
        code, j = jmain(argv, capsys)
        assert code == 1 and j["reason_code"] == "CONFIG_ERROR" and "ZZZ" in j["message"]
    assert env.read_text(encoding="utf-8") == text


# ---------- pos-sl ----------

def test_move_sl_rules(pfile):
    pf.open_position("GOLD", "buy", "0.01", "2650", None, p=pfile)   # đang không SL: đặt SL được
    q = pf.move_sl(1, "2640", p=pfile)
    assert q["sl"] == "2640" and q["sl_history"][-1]["from"] is None
    q = pf.move_sl(1, "2652", price="2660", p=pfile)               # phía lãi của giá vào, đúng phía giá hiện tại
    assert [h["to"] for h in q["sl_history"]] == ["2640", "2652"] and q["sl_history"][-1]["from"] == "2640"
    assert err(pf.move_sl, 1, "2661", price="2660", p=pfile) == codes.BAD_INPUT   # SL trên giá hiện tại (lệnh mua)
    pf.open_position("GOLD", "sell", "0.01", "2650", "2660", p=pfile)
    assert err(pf.move_sl, 2, "2649", price="2650", p=pfile) == codes.BAD_INPUT
    assert pf.move_sl(2, "2645", price="2640", p=pfile)["sl"] == "2645"
    assert err(pf.move_sl, 9, "1", p=pfile) == codes.POSITION_NOT_FOUND
    pf.close_position(1, "2655", p=pfile)
    assert err(pf.move_sl, 1, "2640", p=pfile) == codes.POSITION_NOT_FOUND
    assert err(pf.move_sl, 2, "-1", p=pfile) == codes.BAD_INPUT
    assert pf.list_positions(p=pfile)[0]["sl_history"][0]["to"] == "2645"


def test_cli_pos_sl(env, monkeypatch, capsys):
    pf.open_position("GOLD", "buy", "0.01", "2650", "2640")
    monkeypatch.setattr(tv_mod, "analyze", _fake_tv({"GOLD": (2660.0, 5.0)}))
    code, j = jmain(["pos-sl", "--id", "1", "--sl", "2652"], capsys)
    assert code == 0 and j["warnings"] == [] and j["pos_sl"]["position"]["sl"] == 2652.0
    code, j = jmain(["pos-sl", "--id", "1", "--sl", "2670"], capsys)
    assert code == 1 and j["reason_code"] == "BAD_INPUT"
    monkeypatch.setattr(tv_mod, "analyze", _fake_tv({}))  # không có giá: cảnh báo, vẫn dời
    code, j = jmain(["pos-sl", "--id", "1", "--sl", "2655"], capsys)
    assert code == 0 and j["warnings"] == ["NO_DATA"]
    code, j = jmain(["pos-sl", "--id", "7", "--sl", "2655"], capsys)
    assert code == 2 and j["reason_code"] == "POSITION_NOT_FOUND"
    assert [h["to"] for h in pf.list_positions()[0]["sl_history"]] == ["2652", "2655"]
