"""Đọc và kiểm tra config/instruments.yaml -> Instrument.

Mọi số tiền/giá là Decimal. Lỗi cấu hình nêu rõ tên mã + trường.
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Dict, Optional, Tuple

import yaml

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config" / "instruments.yaml"
# XXXUSD/USDXXX: cặp có USD; CROSS: cặp chéo (chưa hỗ trợ tính lot); INDEX: chỉ số CFD; CRYPTO: tiền mã hóa CFD.
# INDEX/CRYPTO chỉ dùng để quét (US-01); tính lot cần Spec thật (spec_verified: true) và quy đổi tiền tệ riêng.
QUOTE_TYPES = ("XXXUSD", "USDXXX", "CROSS", "INDEX", "CRYPTO")
SESSIONS = ("fx", "metal", "energy", "index_us", "index_eu", "crypto")  # lớp giờ giao dịch, app/session.py
SPEC_FIELDS = ("contract_size", "lot_step", "min_lot")


class InstrumentConfigError(ValueError):
    """Cấu hình mã giao dịch thiếu trường hoặc sai kiểu."""


@dataclass(frozen=True)
class Instrument:
    symbol: str
    quote_type: str
    contract_size: Optional[Decimal]  # None khi spec_verified false và chưa có Spec thật
    lot_step: Optional[Decimal]
    min_lot: Optional[Decimal]
    digits: int
    spread_ref: Decimal
    spread_verified: bool
    tv_symbol: str
    tv_exchange: str
    currencies: Tuple[str, ...]
    yahoo_symbol: str = ""  # mã Yahoo cho dữ liệu lịch sử (backtest, US-09)
    session: str = "fx"
    spec_verified: bool = True  # đã đối chiếu Spec (contract_size/lot_step/min_lot) trên app XM; false thì risk/plan từ chối


@dataclass(frozen=True)
class InstrumentsConfig:
    account_type: str
    verified: bool
    verified_on: Optional[str]
    instruments: Dict[str, Instrument]


def _num(sym: str, field: str, v) -> Decimal:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise InstrumentConfigError(f"{sym}.{field}: cần là số, nhận {v!r}")
    d = Decimal(str(v))
    if d <= 0:
        raise InstrumentConfigError(f"{sym}.{field}: phải > 0, nhận {v!r}")
    return d


def _str(sym: str, field: str, v) -> str:
    if not isinstance(v, str) or not v:
        raise InstrumentConfigError(f"{sym}.{field}: cần là chuỗi không rỗng, nhận {v!r}")
    return v


def _currencies(sym: str, v) -> Tuple[str, ...]:
    ok = (isinstance(v, list) and v and all(isinstance(c, str) and len(c) == 3 and c.isalpha() and c.isupper()
                                            for c in v) and len(set(v)) == len(v))
    if not ok:
        raise InstrumentConfigError(f"{sym}.currencies: cần là danh sách mã tiền 3 chữ HOA không trùng, nhận {v!r}")
    return tuple(v)


def _parse_instrument(sym: str, raw) -> Instrument:
    if not isinstance(raw, dict):
        raise InstrumentConfigError(f"{sym}: mục mã phải là một bảng trường")
    for f in ("quote_type", "contract_size", "lot_step", "min_lot", "digits", "spec_verified", "session",
              "spread_ref", "spread_verified", "tv_symbol", "tv_exchange", "currencies", "yahoo_symbol"):
        if f not in raw:
            raise InstrumentConfigError(f"{sym}.{f}: thiếu trường")
    qt = _str(sym, "quote_type", raw["quote_type"])
    if qt not in QUOTE_TYPES:
        raise InstrumentConfigError(f"{sym}.quote_type: phải là một trong {QUOTE_TYPES}, nhận {qt!r}")
    digits = raw["digits"]
    if isinstance(digits, bool) or not isinstance(digits, int) or digits < 0:
        raise InstrumentConfigError(f"{sym}.digits: cần là số nguyên >= 0, nhận {digits!r}")
    sv = raw["spread_verified"]
    if not isinstance(sv, bool):
        raise InstrumentConfigError(f"{sym}.spread_verified: cần là true/false, nhận {sv!r}")
    ses = raw["session"]
    if ses not in SESSIONS:
        raise InstrumentConfigError(f"{sym}.session: phải là một trong {SESSIONS}, nhận {ses!r}")
    spv = raw["spec_verified"]
    if not isinstance(spv, bool):
        raise InstrumentConfigError(f"{sym}.spec_verified: cần là true/false, nhận {spv!r}")
    spec = {}
    for f in SPEC_FIELDS:
        # Spec chưa đối chiếu được để null (không đoán); đã đối chiếu thì bắt buộc là số > 0
        spec[f] = None if (raw[f] is None and not spv) else _num(sym, f, raw[f])
    return Instrument(
        symbol=sym,
        quote_type=qt,
        contract_size=spec["contract_size"],
        lot_step=spec["lot_step"],
        min_lot=spec["min_lot"],
        digits=digits,
        spread_ref=_num(sym, "spread_ref", raw["spread_ref"]),
        spread_verified=sv,
        tv_symbol=_str(sym, "tv_symbol", raw["tv_symbol"]),
        tv_exchange=_str(sym, "tv_exchange", raw["tv_exchange"]),
        currencies=_currencies(sym, raw["currencies"]),
        yahoo_symbol=_str(sym, "yahoo_symbol", raw["yahoo_symbol"]),
        spec_verified=spv,
        session=ses,
    )


def load_config(path=None) -> InstrumentsConfig:
    p = Path(path) if path else DEFAULT_PATH
    with open(p, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise InstrumentConfigError(f"{p}: tệp rỗng hoặc sai cấu trúc")
    for f in ("account_type", "verified", "verified_on", "symbols"):
        if f not in data:
            raise InstrumentConfigError(f"(đầu tệp).{f}: thiếu trường")
    if not isinstance(data["account_type"], str):
        raise InstrumentConfigError("(đầu tệp).account_type: cần là chuỗi")
    if not isinstance(data["verified"], bool):
        raise InstrumentConfigError("(đầu tệp).verified: cần là true/false")
    vo = data["verified_on"]
    if isinstance(vo, (datetime.date, datetime.datetime)):
        vo = vo.isoformat()
    if vo is not None and not isinstance(vo, str):
        raise InstrumentConfigError("(đầu tệp).verified_on: cần là ngày hoặc null")
    if not isinstance(data["symbols"], dict):
        raise InstrumentConfigError("(đầu tệp).symbols: cần là bảng mã")
    insts = {str(s): _parse_instrument(str(s), r) for s, r in data["symbols"].items()}
    return InstrumentsConfig(data["account_type"], data["verified"], vo, insts)
