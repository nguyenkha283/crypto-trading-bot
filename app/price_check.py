"""Đối chiếu giá TradingView với giá XM (giá BÁN/bid). US-03 dùng lại module này."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from . import codes
from .instruments import InstrumentsConfig, load_config

OK, WARN, REJECT = "OK", "WARN", "REJECT"
WARN_SPREADS = Decimal(1)
REJECT_SPREADS = Decimal(3)


class UnsupportedSymbol(ValueError):
    pass


@dataclass(frozen=True)
class Deviation:
    symbol: str
    tv_price: Decimal
    xm_price: Decimal
    dev: Decimal           # xm - tv
    spread_ref: Decimal
    dev_spreads: Decimal   # |dev| / spread_ref
    level: str             # OK | WARN | REJECT


def deviation(symbol: str, tv_price, xm_price, config: InstrumentsConfig = None) -> Deviation:
    cfg = config or load_config()
    inst = cfg.instruments.get(symbol)
    if inst is None:
        raise UnsupportedSymbol(f"mã {symbol!r} không có trong config/instruments.yaml")
    tv, xm = Decimal(str(tv_price)), Decimal(str(xm_price))
    for name, v in (("tv_price", tv), ("xm_price", xm)):
        if not v.is_finite() or v <= 0:
            raise ValueError(f"{name} phải > 0")
    dev = xm - tv
    spreads = abs(dev) / inst.spread_ref
    level = OK if spreads <= WARN_SPREADS else WARN if spreads <= REJECT_SPREADS else REJECT
    return Deviation(symbol, tv, xm, dev, inst.spread_ref, spreads, level)


def reason_for(level: str) -> str:
    return codes.PRICE_DEVIATION if level != OK else codes.OK
