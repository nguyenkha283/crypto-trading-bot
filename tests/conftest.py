"""Đệm backtest của `scan` (US-01) luôn trỏ vào thư mục tạm khi test: không ghi/đọc data/cache thật."""
import pytest

from app import backtest


@pytest.fixture(autouse=True)
def _isolated_backtest_cache(monkeypatch, tmp_path_factory):
    monkeypatch.setattr(backtest, "CACHE_DIR", tmp_path_factory.mktemp("bt_cache"))


@pytest.fixture(autouse=True)
def _isolated_history_cache(monkeypatch, tmp_path_factory):
    """Đệm nến Yahoo (US-15: `plan` đọc đệm) trỏ vào thư mục tạm rỗng: test không đọc data/cache thật."""
    from app import history
    monkeypatch.setattr(history, "CACHE_DIR", tmp_path_factory.mktemp("hist_cache"))
