"""Đệm backtest của `scan` (US-01) luôn trỏ vào thư mục tạm khi test: không ghi/đọc data/cache thật."""
import pytest

from app import backtest


@pytest.fixture(autouse=True)
def _isolated_backtest_cache(monkeypatch, tmp_path_factory):
    monkeypatch.setattr(backtest, "CACHE_DIR", tmp_path_factory.mktemp("bt_cache"))
