"""Bộ mã lý do / cảnh báo dùng chung cho mọi lệnh CLI (hợp đồng JSON, schema_version 1)."""

SCHEMA_VERSION = "1"

OK = "OK"
BREACHED = "BREACHED"
BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
LOT_BELOW_MIN = "LOT_BELOW_MIN"
MARGIN_LIMITED = "MARGIN_LIMITED"
UNSUPPORTED_SYMBOL = "UNSUPPORTED_SYMBOL"
BAD_LEVELS = "BAD_LEVELS"
RR_TOO_LOW = "RR_TOO_LOW"
PRICE_DEVIATION = "PRICE_DEVIATION"
BUFFER_LOW = "BUFFER_LOW"
PEAK_RAISED = "PEAK_RAISED"
BAD_INPUT = "BAD_INPUT"
CONFIG_ERROR = "CONFIG_ERROR"
NO_DATA = "NO_DATA"            # nguồn dữ liệu lỗi/thiếu: không đưa số nào
DATA_DELAYED = "DATA_DELAYED"  # cảnh báo: dữ liệu TradingView không phải thời gian thực
NEWS_BLACKOUT = "NEWS_BLACKOUT"  # từ chối: tin High của đồng tiền của mã trong ±15 phút
NEWS_SOON = "NEWS_SOON"          # cảnh báo: tin High sắp ra trong hạn hiệu lực
HOLIDAY = "HOLIDAY"              # cảnh báo: hôm nay là ngày lễ của một đồng tiền của mã
NEWS_UNKNOWN = "NEWS_UNKNOWN"    # cảnh báo: không kiểm được lịch tin
SPEC_UNVERIFIED = "SPEC_UNVERIFIED"  # từ chối: mã chưa có Specification thật (spec_verified: false)
SL_TOO_TIGHT = "SL_TOO_TIGHT"  # từ chối: |vào - SL| < min_sl_spread_ratio x spread (strategy.yaml)
FEW_TRADES = "FEW_TRADES"      # cảnh báo: backtest dưới 30 lệnh, số liệu chưa đủ tin
NO_SL = "NO_SL"                # lệnh trong danh mục không có SL: rủi ro không giới hạn, không cộng số bịa (US-11)
POSITION_NOT_FOUND = "POSITION_NOT_FOUND"  # pos-close: không có lệnh đang mở với id đó (US-11)
OPEN_RISK_UNKNOWN = "OPEN_RISK_UNKNOWN"  # không có giá hiện tại của lệnh đang mở: không tính được rủi ro mở, hãy nhập --open-risk tay (US-11)
HISTORY_UNAVAILABLE = "HISTORY_UNAVAILABLE"  # cảnh báo: không có đệm nến lịch sử cho thống kê quá khứ (US-15)

# Mã lý do gợi ý đóng lệnh (US-17, `pos-advice`); NEWS_SOON/NO_DATA/DATA_DELAYED/NO_SL dùng lại mã ở trên
TREND_REVERSED = "TREND_REVERSED"  # H4 và H1 cùng ngược chiều lệnh
NEAR_TARGET = "NEAR_TARGET"        # giá sát TP hoặc sát vùng cản ngược chiều
NEAR_SL = "NEAR_SL"                # giá sát SL
PROFIT_LOCK = "PROFIT_LOCK"        # lãi thả nổi >= 1R: gợi ý dời SL về hòa vốn
MARGIN_LOW = "MARGIN_LOW"          # biên còn lại < 30% đỉnh
HOLD = "HOLD"                      # không có tín hiệu đóng theo quy tắc
EXIT_CODES = (TREND_REVERSED, NEWS_SOON, NEAR_TARGET, NEAR_SL, PROFIT_LOCK, MARGIN_LOW, HOLD)

ALL_CODES = (
    BREACHED, BUDGET_EXHAUSTED, LOT_BELOW_MIN, MARGIN_LIMITED, UNSUPPORTED_SYMBOL,
    BAD_LEVELS, RR_TOO_LOW, PRICE_DEVIATION, BUFFER_LOW, PEAK_RAISED, BAD_INPUT, CONFIG_ERROR,
    NO_DATA, DATA_DELAYED, NEWS_BLACKOUT, NEWS_SOON, HOLIDAY, NEWS_UNKNOWN, FEW_TRADES, SL_TOO_TIGHT, SPEC_UNVERIFIED,
    NO_SL, POSITION_NOT_FOUND, OPEN_RISK_UNKNOWN,
    NO_DATA, DATA_DELAYED, NEWS_BLACKOUT, NEWS_SOON, HOLIDAY, NEWS_UNKNOWN, FEW_TRADES, SL_TOO_TIGHT, SPEC_UNVERIFIED, HISTORY_UNAVAILABLE,
)
