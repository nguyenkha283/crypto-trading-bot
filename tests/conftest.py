"""Đệm backtest của `scan` (US-01) luôn trỏ vào thư mục tạm khi test: không ghi/đọc data/cache thật."""
import pytest

from app import backtest


@pytest.fixture(autouse=True)
def _isolated_backtest_cache(monkeypatch, tmp_path_factory):
    monkeypatch.setattr(backtest, "CACHE_DIR", tmp_path_factory.mktemp("bt_cache"))


@pytest.fixture(autouse=True)
def _isolated_portfolio(monkeypatch, tmp_path_factory):
    """US-11: không bao giờ đọc/ghi data/portfolio.json thật khi test (cả test chạy subprocess)."""
    monkeypatch.setenv("XMBOT_PORTFOLIO", str(tmp_path_factory.mktemp("pf") / "portfolio.json"))


@pytest.fixture(autouse=True)
def _isolated_history_cache(monkeypatch, tmp_path_factory):
    """Đệm nến Yahoo (US-15: `plan` đọc đệm) trỏ vào thư mục tạm rỗng: test không đọc data/cache thật."""
    from app import history
    monkeypatch.setattr(history, "CACHE_DIR", tmp_path_factory.mktemp("hist_cache"))


@pytest.fixture(autouse=True)
def _isolated_cache_env(monkeypatch, tmp_path_factory):
    """Test chạy CLI bằng subprocess không thấy monkeypatch: trỏ mọi đệm (nến, backtest, lịch tin) vào thư mục tạm rỗng."""
    monkeypatch.setenv("XMBOT_CACHE_DIR", str(tmp_path_factory.mktemp("cache_env")))
