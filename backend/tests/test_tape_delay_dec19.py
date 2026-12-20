"""Tape-delay fix (Dec 19, 2026) + lawful-feed ruling (Dec 20, 2026).

TradingView PRICE ingestion is DISABLED (display-only, Terms \u00a73);
only a licensed API source (massive:live) may label REAL-TIME, and
supplied prices name their caller. These tests pin: measured delay
from the print's own timestamp, STALE (not "DELAYED 10m") for old
prints, bar upsert + Yahoo merge not rolling fresher bars back, and
freshness/exit gates judging print age rather than fetch time.
"""
import time

import pytest


@pytest.fixture()
def mf(monkeypatch):
    import market_feed
    monkeypatch.setattr(market_feed, "_minute_bars", [])
    monkeypatch.setitem(market_feed._live_override, "price", None)
    monkeypatch.setitem(market_feed._live_override, "ts", 0.0)
    monkeypatch.setitem(market_feed._live_override, "as_of", 0.0)
    monkeypatch.setitem(market_feed._live_override, "source", "supplied:live")
    monkeypatch.setitem(market_feed._last_tick, "source", "yahoo:NQ=F")
    monkeypatch.setitem(market_feed._last_tick, "price", 28000.0)
    monkeypatch.delenv("TV_DATA_MODE", raising=False)
    return market_feed


def test_yahoo_measured_delay_label(mf, monkeypatch):
    monkeypatch.setitem(mf._last_tick, "price_as_of", time.time() - 600)
    s = mf.get_last()
    assert s["data_label"] == "DELAYED ~10m"
    assert 590 <= s["delay_seconds"] <= 615
    assert s["stale"] is False


def test_weekend_print_is_stale_not_delayed_10m(mf, monkeypatch):
    # Friday print re-served Saturday with a fresh fetch: honest STALE.
    monkeypatch.setitem(mf._last_tick, "price_as_of", time.time() - 86400)
    monkeypatch.setitem(mf._last_tick, "fetched_at", time.time())
    s = mf.get_last()
    assert s["data_label"].startswith("STALE")
    assert s["stale"] is True
    assert mf.exit_monitor_price(s) is None


def test_licensed_bar_upsert_and_measured_realtime(mf, monkeypatch):
    bar_t = int(time.time()) // 60 * 60
    mf.set_live_price(28010.25, bar={"time": bar_t * 1000, "open": 28000,
                                     "high": 28012, "low": 27999,
                                     "close": 28010.25, "volume": 42},
                      source="massive:live")
    s = mf.get_last()
    assert s["source"] == "massive:live"
    assert s["data_label"] == "REAL-TIME"
    assert s["price_as_of"] == bar_t
    bars = mf.get_bars()
    assert len(bars) == 1 and bars[0]["close"] == 28010.25
    # Same forming bar updates in place, widening the range.
    mf.set_live_price(28020.0, bar={"time": bar_t, "open": 28000,
                                    "high": 28021, "low": 27999,
                                    "close": 28020.0, "volume": 50},
                      source="massive:live")
    bars = mf.get_bars()
    assert len(bars) == 1 and bars[0]["high"] == 28021 and bars[0]["volume"] == 50


def test_old_licensed_print_stays_delayed(mf, monkeypatch):
    # Bar-open ~10m old: label must not claim REAL-TIME even for a
    # licensed source, and TV_DATA_MODE=realtime grants nothing.
    monkeypatch.setenv("TV_DATA_MODE", "realtime")
    bar_t = int(time.time()) - 600
    mf.set_live_price(28010.0, bar={"time": bar_t, "close": 28010.0},
                      source="massive:live")
    s = mf.get_last()
    assert s["data_label"] == "DELAYED ~10m"
    assert s["data_mode"] == "delayed"


def test_yahoo_merge_keeps_fresher_tv_bars(mf):
    now = int(time.time())
    mf._minute_bars[:] = [{"time": now - 60, "open": 1, "high": 2, "low": 1,
                           "close": 2, "volume": 1}]
    yahoo = [{"time": now - 660, "open": 1, "high": 1, "low": 1,
              "close": 1, "volume": 1}]
    merged = mf._merge_bars(yahoo)
    assert [b["time"] for b in merged] == [now - 660, now - 60]


def test_snapshot_freshness_uses_print_time_not_fetch_time():
    from strategy_engine import snapshot_freshness
    now = time.time()
    fresh, reason = snapshot_freshness(
        {"price_as_of": now - 86400, "fetched_at": now})
    assert fresh is False and reason == "stale_timestamp"
    fresh, _ = snapshot_freshness(
        {"price_as_of": now - 600, "fetched_at": now})
    assert fresh is True


def test_measured_labels_normalize_to_delayed_kind():
    import notifications
    assert notifications.normalize_feed_label("DELAYED ~10m") == "delayed"
    assert notifications.normalize_feed_label("STALE · 1.0d old") == "delayed"


def test_parse_yahoo_regular_market_time(mf):
    payload = {"chart": {"result": [{
        "meta": {"regularMarketPrice": 28000.0, "previousClose": 27900.0,
                 "regularMarketTime": 1797700000},
        "timestamp": [1797699900],
        "indicators": {"quote": [{"open": [1], "high": [2], "low": [1],
                                  "close": [28000.0], "volume": [5]}]},
    }]}}
    data = mf._parse_yahoo_response(payload)
    assert data["price_as_of"] == 1797700000
