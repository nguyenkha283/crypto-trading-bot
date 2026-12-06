"""Tham số quy tắc ra lệnh (US-10): đọc `config/strategy.yaml`, kiểm tham số, báo lỗi rõ. Thuần Python, không mạng.

Mặc định (`DEFAULT`) = quy tắc gốc của bot. `tv`, `plan`/`sl-offset` và `backtest` đọc từ đây.
`edge_status`: `unproven` (chưa có bằng chứng ngoài mẫu) hoặc `proven_oos` (biến thể đã qua walk-forward).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Optional, Tuple

import yaml

D = Decimal
CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "strategy.yaml"
EDGE_STATUSES = ("unproven", "proven_oos")
KEYS = ("name", "edge_status", "bias_threshold", "require_m15", "sl_atr_mult", "min_sl_spread_ratio",
        "min_rr", "sessions_utc", "symbols_enabled")


class StrategyError(Exception):
    """strategy.yaml thiếu/sai tham số."""


@dataclass(frozen=True)
class Strategy:
    name: str = "baseline"
    edge_status: str = "unproven"
    bias_threshold: Decimal = D("0.1")
    require_m15: bool = True
    sl_atr_mult: Decimal = D("0.5")
    min_sl_spread_ratio: Decimal = D(0)
    min_rr: Decimal = D("1.5")
    sessions_utc: Optional[Tuple[Tuple[int, int], ...]] = None
    symbols_enabled: Optional[Tuple[str, ...]] = None

    def public(self) -> dict:
        """Trường `strategy` trong JSON của tv/plan."""
        return {"name": self.name, "edge_status": self.edge_status}

    def in_session(self, hour_utc: int) -> bool:
        return self.sessions_utc is None or any(a <= hour_utc < b for a, b in self.sessions_utc)

    def symbol_enabled(self, symbol: str) -> bool:
        return self.symbols_enabled is None or str(symbol).upper() in self.symbols_enabled


DEFAULT = Strategy()


def _num(d: dict, key: str, lo: Decimal, hi: Decimal, lo_open: bool, default: Decimal) -> Decimal:
    v = d.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float, Decimal)):
        raise StrategyError(f"strategy.yaml: {key} phải là số, nhận {v!r}")
    try:
        x = D(str(v))
    except InvalidOperation:
        raise StrategyError(f"strategy.yaml: {key} không phải số: {v!r}")
    if not x.is_finite() or x > hi or (x <= lo if lo_open else x < lo):
        rng = f"({lo}; {hi}]" if lo_open else f"[{lo}; {hi}]"
        raise StrategyError(f"strategy.yaml: {key} phải trong {rng}, nhận {v!r}")
    return x


def _sessions(v: Any):
    if v is None:
        return None
    if not isinstance(v, (list, tuple)) or not v:
        raise StrategyError("strategy.yaml: sessions_utc phải là null hoặc danh sách [[giờ bắt đầu, giờ kết thúc], ...]")
    out = []
    for s in v:
        ok = (isinstance(s, (list, tuple)) and len(s) == 2
              and all(isinstance(x, int) and not isinstance(x, bool) for x in s))
        if not ok or not (0 <= s[0] < s[1] <= 24):
            raise StrategyError(f"strategy.yaml: sessions_utc phần tử {s!r} phải là [bắt đầu, kết thúc] "
                                "với 0 <= bắt đầu < kết thúc <= 24 (giờ UTC, số nguyên)")
        out.append((int(s[0]), int(s[1])))
    return tuple(out)


def from_dict(d: Any) -> Strategy:
    if not isinstance(d, dict):
        raise StrategyError("strategy.yaml: nội dung phải là một bảng khóa: giá trị")
    unknown = sorted(set(d) - set(KEYS))
    if unknown:
        raise StrategyError(f"strategy.yaml: khóa lạ {unknown}; hợp lệ: {list(KEYS)}")
    name = d.get("name", DEFAULT.name)
    if not isinstance(name, str) or not name.strip():
        raise StrategyError("strategy.yaml: name phải là chuỗi không rỗng")
    edge = d.get("edge_status", DEFAULT.edge_status)
    if edge not in EDGE_STATUSES:
        raise StrategyError(f"strategy.yaml: edge_status phải thuộc {EDGE_STATUSES}, nhận {edge!r}")
    m15 = d.get("require_m15", True)
    if not isinstance(m15, bool):
        raise StrategyError(f"strategy.yaml: require_m15 phải là true/false, nhận {m15!r}")
    syms = d.get("symbols_enabled")
    if syms is not None:
        if not isinstance(syms, (list, tuple)) or not syms or not all(isinstance(s, str) and s.strip() for s in syms):
            raise StrategyError("strategy.yaml: symbols_enabled phải là null hoặc danh sách mã không rỗng")
        syms = tuple(s.strip().upper() for s in syms)
        from .instruments import load_config  # trì hoãn import: chỉ cần khi có symbols_enabled
        known = load_config().instruments
        bad = [x for x in syms if x not in known]
        if bad:
            raise StrategyError(f"strategy.yaml: symbols_enabled có mã không có trong config/instruments.yaml: {bad}")
    return Strategy(
        name=name.strip(), edge_status=edge,
        bias_threshold=_num(d, "bias_threshold", D(0), D(1), True, DEFAULT.bias_threshold),
        require_m15=m15,
        sl_atr_mult=_num(d, "sl_atr_mult", D(0), D(10), True, DEFAULT.sl_atr_mult),
        min_sl_spread_ratio=_num(d, "min_sl_spread_ratio", D(0), D(1000), False, DEFAULT.min_sl_spread_ratio),
        min_rr=_num(d, "min_rr", D(0), D(20), True, DEFAULT.min_rr),
        sessions_utc=_sessions(d.get("sessions_utc")), symbols_enabled=syms)


def load(path=None) -> Strategy:
    p = Path(path) if path else CONFIG_PATH
    try:
        with open(p, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except yaml.YAMLError as e:
        raise StrategyError(f"strategy.yaml không đọc được: {e}") from e
    except FileNotFoundError as e:
        raise StrategyError(f"thiếu {p}") from e
    return from_dict(data)


def _yaml_num(x: Decimal) -> str:
    return format(x.normalize(), "f")


def to_yaml(s: Strategy, comment: str = "") -> str:
    """Nội dung strategy.yaml cho biến thể `s` (dùng khi walk-forward chấp nhận)."""
    sess = "null" if s.sessions_utc is None else "[" + ", ".join(f"[{a}, {b}]" for a, b in s.sessions_utc) + "]"
    syms = "null" if s.symbols_enabled is None else "[" + ", ".join(s.symbols_enabled) + "]"
    head = "".join(f"# {ln}\n" for ln in comment.splitlines())
    return (head + f"name: {s.name}\nedge_status: {s.edge_status}\n"
            f"bias_threshold: {_yaml_num(s.bias_threshold)}\nrequire_m15: {'true' if s.require_m15 else 'false'}\n"
            f"sl_atr_mult: {_yaml_num(s.sl_atr_mult)}\nmin_sl_spread_ratio: {_yaml_num(s.min_sl_spread_ratio)}\n"
            f"min_rr: {_yaml_num(s.min_rr)}\nsessions_utc: {sess}\nsymbols_enabled: {syms}\n")
