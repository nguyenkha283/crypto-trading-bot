"""Danh mục lệnh đang mở do NGƯỜI DÙNG GHI TAY (US-11). Bot không đọc gì từ XM.

- Không mạng: giá TradingView và ATR do nơi gọi truyền vào (`mark`).
- Tệp `data/portfolio.json` (đổi bằng biến môi trường XMBOT_PORTFOLIO), ghi nguyên tử (tệp tạm + os.replace).
  Tệp hỏng -> CONFIG_ERROR, KHÔNG ghi đè, KHÔNG xóa.
- Mọi số tiền lấy từ `risk.calc_lot` (loss_per_lot), không có công thức tiền riêng ở đây.
- Rủi ro mở tính TỪ GIÁ VÀO người dùng nhập tới SL, đã gồm đệm spread của `calc_lot`. Lệnh đang lãi mà SL chưa dời
  thì rủi ro thật (từ giá hiện tại) lớn hơn con số này đúng bằng phần lãi thả nổi.
- Lệnh không SL: không cộng số nào, rủi ro "không giới hạn" (NO_SL).
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import tempfile
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Dict, List, Optional

from . import codes
from .instruments import Instrument, InstrumentsConfig, load_config
from .risk import calc_lot

D = Decimal
SCHEMA = 1
ENV_VAR = "XMBOT_PORTFOLIO"
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "portfolio.json"
PRICE_SOURCE = "TradingView (khác giá XM, có thể lệch spread)"
MAX_ABS = D("1e9")
_BIG = D("1000000")  # equity/đỉnh giả chỉ để calc_lot không chặn trước khi ra loss_per_lot (không dùng làm số liệu)
_POS_KEYS = ("id", "symbol", "side", "lot", "entry", "sl", "tp", "opened_utc", "note",
             "closed_utc", "close_price", "result_usd")


class PortfolioError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def path() -> Path:
    p = os.environ.get(ENV_VAR)
    return Path(p) if p else DEFAULT_PATH


def exists(p: Optional[Path] = None) -> bool:
    return Path(p or path()).exists()


# ---------- lưu trữ ----------

def _bad_file(p, why):
    return PortfolioError(codes.CONFIG_ERROR,
                          f"Tệp danh mục {p} hỏng ({why}). Không tự sửa/xóa: kiểm tra hoặc đổi tên tệp rồi chạy lại.")


def load(p: Optional[Path] = None) -> dict:
    """Đọc danh mục; tệp chưa có -> danh mục rỗng. Tệp hỏng -> PortfolioError(CONFIG_ERROR)."""
    p = Path(p or path())
    if not p.exists():
        return {"schema_version": SCHEMA, "next_id": 1, "positions": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise _bad_file(p, f"không đọc được: {e}")
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA:
        raise _bad_file(p, "sai schema_version")
    nid, poss = data.get("next_id"), data.get("positions")
    if isinstance(nid, bool) or not isinstance(nid, int) or nid < 1 or not isinstance(poss, list):
        raise _bad_file(p, "thiếu next_id/positions")
    seen = set()
    for q in poss:
        if not isinstance(q, dict) or any(k not in q for k in _POS_KEYS):
            raise _bad_file(p, "một lệnh thiếu trường")
        try:
            if not D(str(q["lot"])).is_finite() or not D(str(q["entry"])).is_finite():
                raise InvalidOperation
            for k in ("sl", "tp", "close_price", "result_usd"):
                if q[k] is not None and not D(str(q[k])).is_finite():
                    raise InvalidOperation
        except (InvalidOperation, ValueError):
            raise _bad_file(p, f"lệnh {q.get('id')} có số không hợp lệ")
        if q["side"] not in ("buy", "sell") or isinstance(q["id"], bool) or not isinstance(q["id"], int) \
                or q["id"] in seen or q["id"] >= nid:
            raise _bad_file(p, f"lệnh {q.get('id')} sai id/hướng")
        seen.add(q["id"])
    return data


def save(data: dict, p: Optional[Path] = None) -> None:
    """Ghi nguyên tử: tệp tạm cùng thư mục + fsync + os.replace."""
    p = Path(p or path())
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, p)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    except OSError as e:
        raise PortfolioError(codes.CONFIG_ERROR, f"Không ghi được tệp danh mục {p}: {e}")


# ---------- tiền: chỉ qua risk.calc_lot ----------

def _loss_per_lot(sym: str, a: Decimal, b: Decimal, spread, cfg: InstrumentsConfig) -> Decimal:
    """USD mất/lot khi giá đi từ a tới b (calc_lot: loss_per_lot; spread=None -> spread_ref, 0 -> không đệm)."""
    r = calc_lot(sym, _BIG, _BIG, a, b, spread=spread, config=cfg)
    if r.loss_per_lot is None:
        raise PortfolioError(r.reason_code, r.message)
    return r.loss_per_lot


def _d(name: str, v) -> Decimal:
    try:
        x = D(str(v))
    except (InvalidOperation, ValueError):
        raise PortfolioError(codes.BAD_INPUT, f"{name} không phải số: {v!r}")
    if not x.is_finite() or abs(x) > MAX_ABS or x <= 0:
        raise PortfolioError(codes.BAD_INPUT, f"{name} phải là số hữu hạn > 0 (và không quá lớn)")
    return x


def _inst(symbol, cfg: InstrumentsConfig) -> Instrument:
    sym = str(symbol).strip().upper()
    inst = cfg.instruments.get(sym)
    if inst is None or inst.quote_type == "CROSS":
        raise PortfolioError(codes.UNSUPPORTED_SYMBOL, f"Mã {sym} không hỗ trợ.")
    if not inst.spec_verified:
        raise PortfolioError(codes.SPEC_UNVERIFIED, f"Mã {sym} chưa có Specification thật (spec_verified: false): "
                             "không ghi lệnh/tính tiền cho mã này.")
    return inst


def _s(x: Optional[Decimal]) -> Optional[str]:
    return None if x is None else format(x, "f")


def _now(now) -> str:
    now = now or _dt.datetime.now(_dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=_dt.timezone.utc)
    return now.astimezone(_dt.timezone.utc).isoformat(timespec="seconds")


# ---------- thao tác ----------

def open_position(symbol, side, lot, entry, sl=None, tp=None, note="", *, now=None, p=None,
                  config: Optional[InstrumentsConfig] = None) -> dict:
    cfg = config or load_config()
    inst = _inst(symbol, cfg)
    side = str(side).strip().lower()
    if side not in ("buy", "sell"):
        raise PortfolioError(codes.BAD_INPUT, "side phải là buy hoặc sell")
    with localcontext() as ctx:
        ctx.prec = 40
        lot, entry = _d("lot", lot), _d("entry", entry)
        sl = None if sl is None else _d("sl", sl)
        tp = None if tp is None else _d("tp", tp)
        if lot < inst.min_lot or lot % inst.lot_step != 0:
            raise PortfolioError(codes.BAD_INPUT, f"lot {lot} không hợp lệ: tối thiểu {inst.min_lot}, bước {inst.lot_step}.")
        buy = side == "buy"
        if sl is not None and not (sl < entry if buy else sl > entry):
            raise PortfolioError(codes.BAD_INPUT, "SL sai phía: lệnh mua cần SL < vào, lệnh bán cần SL > vào.")
        if tp is not None and not (tp > entry if buy else tp < entry):
            raise PortfolioError(codes.BAD_INPUT, "TP sai phía: lệnh mua cần TP > vào, lệnh bán cần TP < vào.")
    data = load(p)  # tệp hỏng -> CONFIG_ERROR trước khi ghi gì
    pos = {"id": data["next_id"], "symbol": inst.symbol, "side": side, "lot": _s(lot), "entry": _s(entry),
           "sl": _s(sl), "tp": _s(tp), "opened_utc": _now(now), "note": str(note or ""),
           "closed_utc": None, "close_price": None, "result_usd": None}
    data["positions"].append(pos)
    data["next_id"] += 1
    save(data, p)
    return pos


def result_usd(pos: dict, price, cfg: InstrumentsConfig) -> Decimal:
    """Lãi/lỗ USD của lệnh nếu giá về `price`: loss_per_lot(vào -> price, không spread) x lot, dấu theo hướng."""
    with localcontext() as ctx:
        ctx.prec = 40
        entry, price, lot = D(pos["entry"]), D(str(price)), D(pos["lot"])
        if price == entry:
            return D(0)
        mag = lot * _loss_per_lot(pos["symbol"], entry, price, D(0), cfg)
        up = price > entry
        return mag if (up == (pos["side"] == "buy")) else -mag


def close_position(pid, price, *, now=None, p=None, config: Optional[InstrumentsConfig] = None) -> dict:
    cfg = config or load_config()
    price = _d("price", price)
    data = load(p)
    pos = next((q for q in data["positions"] if q["id"] == pid), None)
    if pos is None:
        raise PortfolioError(codes.POSITION_NOT_FOUND, f"Không có lệnh id {pid} trong danh mục.")
    if pos["closed_utc"] is not None:
        raise PortfolioError(codes.POSITION_NOT_FOUND, f"Lệnh id {pid} đã đóng rồi.")
    _inst(pos["symbol"], cfg)
    res = result_usd(pos, price, cfg)
    pos.update(closed_utc=_now(now), close_price=_s(price), result_usd=_s(res.quantize(D("0.01"))))
    save(data, p)
    return pos


def list_positions(*, include_closed=False, p=None) -> List[dict]:
    return [q for q in load(p)["positions"] if include_closed or q["closed_utc"] is None]


def open_risk_usd(positions: List[dict], config: Optional[InstrumentsConfig] = None) -> dict:
    """Tổng USD mất nếu mọi SL bị chạm (từ giá vào, có đệm spread của calc_lot).
    Lệnh không SL: unlimited=True, không cộng số nào (`usd` chỉ là phần của các lệnh CÓ SL)."""
    cfg = config or load_config()
    total, no_sl, per = D(0), [], {}
    with localcontext() as ctx:
        ctx.prec = 40
        for q in positions:
            if q["closed_utc"] is not None:
                continue
            if q["sl"] is None:
                no_sl.append(q["id"])
                continue
            _inst(q["symbol"], cfg)
            per[q["id"]] = D(q["lot"]) * _loss_per_lot(q["symbol"], D(q["entry"]), D(q["sl"]), None, cfg)
            total += per[q["id"]]
    return {"usd": total, "unlimited": bool(no_sl), "no_sl_ids": no_sl, "per_position": per,
            "basis": "từ giá vào tới SL, gồm spread"}


def mark(positions: List[dict], prices: Dict[str, Optional[dict]], config: Optional[InstrumentsConfig] = None) -> List[dict]:
    """Lãi/lỗ thả nổi ước tính theo giá TradingView. prices: {mã: {"price": x, "atr_h1": y}} hoặc None/thiếu
    (-> floating_usd None + NO_DATA, không bịa). Khoảng cách tới SL/TP theo ATR H1 (dương = chưa tới, âm = đã vượt)."""
    cfg = config or load_config()
    out = []
    with localcontext() as ctx:
        ctx.prec = 40
        for q in positions:
            if q["closed_utc"] is not None:
                continue
            m = {"id": q["id"], "symbol": q["symbol"], "side": q["side"], "price_source": PRICE_SOURCE,
                 "price": None, "floating_usd": None, "atr_h1": None, "sl_distance_atr": None,
                 "tp_distance_atr": None, "reason_code": codes.OK}
            pr = prices.get(q["symbol"])
            try:
                price = D(str(pr["price"])) if pr else None
                atr = D(str(pr["atr_h1"])) if pr and pr.get("atr_h1") is not None else None
                if price is not None and (not price.is_finite() or price <= 0):
                    price = None
            except (InvalidOperation, ValueError, KeyError, TypeError):
                price = atr = None
            if price is None:
                m["reason_code"] = codes.NO_DATA
                out.append(m)
                continue
            m["price"] = price
            m["floating_usd"] = result_usd(q, price, cfg)
            if atr is not None and atr.is_finite() and atr > 0:
                m["atr_h1"] = atr
                buy = q["side"] == "buy"
                if q["sl"] is not None:
                    sl = D(q["sl"])
                    m["sl_distance_atr"] = ((price - sl) if buy else (sl - price)) / atr
                if q["tp"] is not None:
                    tp = D(q["tp"])
                    m["tp_distance_atr"] = ((tp - price) if buy else (price - tp)) / atr
            if q["sl"] is None:
                m["reason_code"] = codes.NO_SL
            out.append(m)
    return out
