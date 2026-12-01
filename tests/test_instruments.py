from decimal import Decimal

import pytest
import yaml

from app.instruments import InstrumentConfigError, load_config


def test_default_yaml_header_and_symbols():
    cfg = load_config()
    assert cfg.account_type == "Standard"
    assert cfg.verified is False
    assert cfg.verified_on is None
    assert set(cfg.instruments) == {"GOLD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "EURGBP"}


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
    for inst in i.values():
        assert inst.lot_step == Decimal("0.01") and inst.min_lot == Decimal("0.01")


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
