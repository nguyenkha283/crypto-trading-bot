from decimal import Decimal

import pytest
import yaml

from app.instruments import InstrumentConfigError, load_config


def test_default_yaml_header_and_symbols():
    cfg = load_config()
    assert cfg.account_type == "Standard"
    assert cfg.verified is True
    assert str(cfg.verified_on) == "2026-12-05"
    mvp = {"GOLD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD"}
    new = {"EURGBP", "USDCAD", "USDCHF", "NZDUSD", "EURJPY", "GBPJPY", "AUDJPY", "SILVER", "OIL", "US30", "GER40", "BTCUSD"}
    assert set(cfg.instruments) == mvp | new
    assert {s for s, i in cfg.instruments.items() if i.spec_verified} == mvp
    for s in new - {"EURGBP"}:  # mã mới: Spec để null, không đoán
        i = cfg.instruments[s]
        assert (i.contract_size, i.lot_step, i.min_lot) == (None, None, None) and not i.spread_verified


def test_fields_and_tv_mapping():
    i = load_config().instruments
    assert i["GOLD"].contract_size == Decimal(100) and i["GOLD"].digits == 2
    assert (i["GOLD"].tv_symbol, i["GOLD"].tv_exchange) == ("GOLD", "TVC")
    assert (i["EURUSD"].tv_symbol, i["EURUSD"].tv_exchange) == ("EURUSD", "FX_IDC")
    assert i["USDJPY"].digits == 3 and i["USDJPY"].quote_type == "USDXXX"
    assert i["EURGBP"].quote_type == "CROSS"
    assert i["EURUSD"].spread_ref == Decimal("0.00019") and i["EURUSD"].spread_verified
    assert i["GOLD"].spread_ref == Decimal("0.55") and i["GOLD"].spread_verified
    for s in ("GBPUSD", "USDJPY", "AUDUSD"):
        assert i[s].spread_verified is False
    for s, inst in i.items():  # Spec thật 05/12: bước 0.001, tối thiểu 0.01 (EURGBP chưa đối chiếu)
        if not inst.spec_verified and s != "EURGBP":
            continue
        assert inst.lot_step == (Decimal("0.01") if s == "EURGBP" else Decimal("0.001"))
        assert inst.min_lot == Decimal("0.01")
    assert i["AUDUSD"].spread_ref >= Decimal("0.00023")  # không thấp hơn spread tối thiểu XM


def _write(tmp_path, mutate):
    data = yaml.safe_load(open("config/instruments.yaml", encoding="utf-8"))
    mutate(data)
    p = tmp_path / "i.yaml"
    p.write_text(yaml.safe_dump(data), encoding="utf-8")
    return p


def test_missing_field_names_symbol_and_field(tmp_path):
    p = _write(tmp_path, lambda d: d["symbols"]["GOLD"].pop("contract_size"))
    with pytest.raises(InstrumentConfigError, match=r"GOLD\.contract_size"):
        load_config(p)


def test_wrong_type_names_symbol_and_field(tmp_path):
    p = _write(tmp_path, lambda d: d["symbols"]["EURUSD"].update(spread_ref="abc"))
    with pytest.raises(InstrumentConfigError, match=r"EURUSD\.spread_ref"):
        load_config(p)


def test_spec_null_only_allowed_when_unverified(tmp_path):
    p = _write(tmp_path, lambda d: d["symbols"]["GOLD"].update(contract_size=None))
    with pytest.raises(InstrumentConfigError, match=r"GOLD\.contract_size"):
        load_config(p)
    p = _write(tmp_path, lambda d: d["symbols"]["USDCAD"].update(spec_verified=True))
    with pytest.raises(InstrumentConfigError, match=r"USDCAD\.contract_size"):
        load_config(p)
    p = _write(tmp_path, lambda d: d["symbols"]["USDCAD"].pop("spec_verified"))
    with pytest.raises(InstrumentConfigError, match=r"USDCAD\.spec_verified"):
        load_config(p)
