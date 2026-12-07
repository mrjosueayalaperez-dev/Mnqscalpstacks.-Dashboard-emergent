"""Bar-cache staleness regression — the 2026-12-06 Sunday freeze.

Before this fix, /api/operator/candles refreshed the Yahoo bar cache only
when it was completely empty. After the Sunday-evening deploy restart, the
first fetch landed in Yahoo's empty Sunday 1d window and cached Friday's
session via the 5d fallback; the non-empty cache was then served, never
refreshed, for the entire Sunday session. These tests pin the new contract:
freshness is judged by the last successful fetch time, refresh is throttled,
and a failed fetch keeps the old bars without raising.
"""
import time

import pytest

import market_feed


def _bar(ts, close=27000.0):
    return {"time": int(ts), "open": close, "high": close, "low": close,
            "close": close, "volume": 10}


def _payload(bars):
    last = bars[-1]["close"] if bars else 0.0
    return {"price": last, "previous_close": last, "day_high": last,
            "day_low": last, "currency": "USD", "exchange": "CME",
            "market_state": "REGULAR", "bars": bars}


@pytest.fixture(autouse=True)
def _reset_feed_state():
    saved = (list(market_feed._minute_bars), market_feed._bars_fetched_at,
             market_feed._last_fetch_attempt, dict(market_feed._last_tick))
    market_feed._minute_bars[:] = []
    market_feed._bars_fetched_at = 0.0
    market_feed._last_fetch_attempt = 0.0
    yield
    market_feed._minute_bars[:] = saved[0]
    market_feed._bars_fetched_at = saved[1]
    market_feed._last_fetch_attempt = saved[2]
    market_feed._last_tick.clear()
    market_feed._last_tick.update(saved[3])


def _counting_fetch(monkeypatch, payload):
    calls = {"n": 0}

    async def fake():
        calls["n"] += 1
        return payload

    monkeypatch.setattr(market_feed, "_fetch_yahoo", fake)
    return calls


@pytest.mark.asyncio
async def test_no_refresh_when_last_fetch_is_fresh(monkeypatch):
    now = time.time()
    market_feed._minute_bars[:] = [_bar(now - 60)]
    market_feed._bars_fetched_at = now
    calls = _counting_fetch(monkeypatch, _payload([_bar(now)]))
    assert await market_feed.refresh_bars_if_stale() is False
    assert calls["n"] == 0


@pytest.mark.asyncio
async def test_refresh_when_last_fetch_is_old_replaces_bars(monkeypatch):
    now = time.time()
    friday_bar = _bar(now - 2 * 86400, close=26937.75)
    market_feed._minute_bars[:] = [friday_bar]
    market_feed._bars_fetched_at = now - 3600
    fresh = [_bar(now - 120, close=26850.0)]
    calls = _counting_fetch(monkeypatch, _payload(fresh))
    assert await market_feed.refresh_bars_if_stale() is True
    assert calls["n"] == 1
    assert market_feed.get_bars() == fresh
    assert market_feed.bars_fetch_age_seconds() < 5


@pytest.mark.asyncio
async def test_refresh_when_cache_never_fetched(monkeypatch):
    now = time.time()
    calls = _counting_fetch(monkeypatch, _payload([_bar(now - 60)]))
    assert await market_feed.refresh_bars_if_stale() is True
    assert calls["n"] == 1
    assert len(market_feed.get_bars()) == 1


@pytest.mark.asyncio
async def test_refresh_throttled_after_recent_attempt(monkeypatch):
    now = time.time()
    market_feed._minute_bars[:] = [_bar(now - 2 * 86400)]
    market_feed._bars_fetched_at = now - 3600
    market_feed._last_fetch_attempt = now
    calls = _counting_fetch(monkeypatch, _payload([_bar(now)]))
    assert await market_feed.refresh_bars_if_stale() is False
    assert calls["n"] == 0


@pytest.mark.asyncio
async def test_failed_fetch_keeps_old_bars_and_does_not_raise(monkeypatch):
    now = time.time()
    old = [_bar(now - 2 * 86400, close=26937.75)]
    market_feed._minute_bars[:] = old
    market_feed._bars_fetched_at = now - 3600
    calls = _counting_fetch(monkeypatch, None)
    assert await market_feed.refresh_bars_if_stale() is True
    assert calls["n"] == 1
    assert market_feed.get_bars() == old


def test_display_stale_flags_friday_bars_on_sunday_night():
    now = time.time()
    market_feed._minute_bars[:] = [_bar(now - 2 * 86400)]
    assert market_feed.bars_display_stale() is True


def test_display_stale_false_for_delayed_but_current_bars():
    now = time.time()
    # ~10-minute Yahoo delay is normal operation, not staleness.
    market_feed._minute_bars[:] = [_bar(now - 600)]
    assert market_feed.bars_display_stale() is False


def test_display_stale_true_when_cache_empty():
    assert market_feed.bars_display_stale() is True
    assert market_feed.last_bar_age_seconds() is None
    assert market_feed.bars_fetch_age_seconds() is None
