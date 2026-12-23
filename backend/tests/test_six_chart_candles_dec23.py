"""Six-chart fix: ES candles are ES=F delayed, never MNQ bars relabeled."""
import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import market_feed  # noqa: E402


def test_es_cache_separate_from_mnq():
    market_feed._es_minute_bars[:] = [{"time": 1, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
    assert market_feed.get_es_bars()[0]["close"] == 1
    assert all(b["time"] != 1 or b["close"] != 1 for b in market_feed.get_bars()) or not market_feed.get_bars()
    market_feed._es_minute_bars[:] = []


def test_es_url_is_es_futures_delayed():
    assert market_feed.ES_YAHOO_URL.endswith("/ES=F")
    assert "NQ=F" in market_feed.YAHOO_URL


def test_server_symbol_guard_fails_closed():
    src = (pathlib.Path(__file__).resolve().parents[1] / "server.py").read_text()
    assert 'symbol: str = "MNQ"' in src
    assert "unsupported candle symbol" in src
    assert "yahoo:ES=F" in src
