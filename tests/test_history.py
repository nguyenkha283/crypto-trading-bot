"""Test app/history.py — KHÔNG dùng mạng: phản hồi Yahoo được giả lập."""
import http.client
import json
import urllib.error

import pytest

from app import history
from app.ta import Bar


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("test gọi mạng thật")
    monkeypatch.setattr("urllib.request.urlopen", boom)


def chart(ts, o, h, l, c, v=None):
    q = {"open": o, "high": h, "low": l, "close": c}
    if v is not None:
        q["volume"] = v
    return json.dumps({"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [q]}}], "error": None}}).encode()


RAW = chart([3600, 7200, 10800, 14400], [1.0, 1.1, None, 1.3], [1.2, 1.2, 1.3, 1.4], [0.9, 1.0, 1.1, 1.2],
            [1.1, None, 1.2, 1.3], [5, 6, 7, None])


def test_parse_drops_null_bars_no_interpolation():
    b = history.parse_chart(RAW)
    assert b == [Bar(3600, 1.0, 1.2, 0.9, 1.1, 5.0), Bar(14400, 1.3, 1.4, 1.2, 1.3, 0.0)]


@pytest.mark.parametrize("raw", [b"not json", b"{}", json.dumps({"chart": {"result": None}}).encode(),
                                 chart([1], [1.0], [1.0], [1.0], [1.0]).replace(b'"low"', b'"x"')])
def test_parse_bad_shapes(raw):
    with pytest.raises(history.HistoryError):
        history.parse_chart(raw)


def test_load_url_cache_and_open_bar_dropped(tmp_path):
    seen = []

    def fetch(url):
        seen.append(url)
        return RAW
    kw = dict(fetch=fetch, cache_dir=tmp_path, now=14400 + 3600)
    b = history.load_bars("EURUSD=X", "1h", "730d", **kw)
    assert seen == ["https://query1.finance.yahoo.com/v8/finance/chart/EURUSD%3DX?interval=1h&range=730d"]
    assert [x.t for x in b] == [3600, 14400]
    assert history.load_bars("EURUSD=X", "1h", "730d", **kw) == b and len(seen) == 1  # từ đệm CSV
    short = history.load_bars("EURUSD=X", "1h", "730d", fetch=fetch, cache_dir=tmp_path, now=14400 + 100)
    assert [x.t for x in short] == [3600] and len(seen) == 1  # nến 14400 chưa đóng
    import time
    history.load_bars("EURUSD=X", "1h", "730d", fetch=fetch, cache_dir=tmp_path, now=time.time() + 7 * 3600)
    assert len(seen) == 2  # đệm quá 6 giờ -> tải lại


@pytest.mark.parametrize("exc", [urllib.error.URLError("x"), urllib.error.HTTPError("u", 429, "m", {}, None),
                                 http.client.IncompleteRead(b""), TimeoutError(), OSError("x")])
def test_network_errors_become_history_error(exc, tmp_path):
    def fetch(url):
        raise exc
    with pytest.raises(history.HistoryError):
        history.load_bars("GC=F", "1h", fetch=fetch, cache_dir=tmp_path)


def test_empty_result_is_error(tmp_path):
    with pytest.raises(history.HistoryError):
        history.load_bars("GC=F", "1h", fetch=lambda u: chart([], [], [], [], []), cache_dir=tmp_path)


def test_forming_bar_never_written_to_cache(tmp_path):
    history.load_bars("EURUSD=X", "1h", "730d", fetch=lambda u: RAW, cache_dir=tmp_path, now=14400 + 100)
    (f,) = list(tmp_path.glob("*.csv"))
    rows = f.read_text().strip().splitlines()[1:]
    assert [int(r.split(",")[0]) for r in rows] == [3600]  # nến mở 14400 chưa đóng: không có trong CSV
