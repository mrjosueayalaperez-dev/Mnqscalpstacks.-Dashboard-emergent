"""Recognition shadow loop bar-buffer refresh — 2026-12-10 fix.

The deployed loop consumed the in-memory recorded-bar buffer without
ever refreshing it, so collection silently depended on incidental
consumers (WebSocket clients, /operator/candles polling, a gated
legacy engine) and the shadow journal collected ZERO events across
the Dec 8–9, 2026 sessions — even though the engine journals every
reviewed 15m window (NO_SETUP included) by design. A zero-event tick
also logged nothing, so the dead-quiet loop was indistinguishable
from a healthy one in the service logs.

These tests pin the fix (live_runner.run_shadow_tick, wired into
server.recognition_shadow_loop):

* an empty/stale buffer is refreshed by the tick itself, and the
  tick then recognizes over the refreshed bars (events written,
  NO_SETUP included);
* every tick logs exactly one summary line — zero-event ticks
  included;
* a refresh failure is caught, named in the summary, and never
  crashes the tick or blocks recognition over buffered bars.
"""

from __future__ import annotations

import inspect
import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import market_feed
from intelligence_layer import live_runner
from intelligence_layer.spec import STRATEGY_B_SPEC_FILE, load_spec

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 3)


def _flat_session_bars(day=DAY):
    """Recorded-buffer-shaped bars (market_feed shape): an opening
    block that sets a 27,200–27,300 range, then flat mid-range bars.
    Nothing reaches a boundary, so every reviewed window journals
    NO_SETUP."""
    start = datetime(day.year, day.month, day.day, 9, 30, tzinfo=ET)
    bars = []
    for i in range(91):  # 09:30–11:00 ET, 1m bars
        ts = start + timedelta(minutes=i)
        bar = {"time": int(ts.timestamp()), "open": 27250.0,
               "high": 27250.0, "low": 27250.0, "close": 27250.0,
               "volume": 10}
        if i == 0:
            bar["high"] = 27300.0
            bar["low"] = 27200.0
        bars.append(bar)
    return bars


@pytest.fixture()
def runner(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOGNITION_SHADOW_ENABLED", "true")
    monkeypatch.setenv("RECOGNITION_JOURNAL_DB",
                       str(tmp_path / "recognition_journal.db"))
    r = live_runner.RecognitionLiveRunner(load_spec(STRATEGY_B_SPEC_FILE))
    assert r.enabled
    yield r
    r.close()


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


def _tick_lines(caplog):
    return [r.getMessage() for r in caplog.records
            if "recognition shadow tick" in r.getMessage()]


@pytest.mark.asyncio
async def test_tick_refreshes_empty_buffer_then_recognizes(
        runner, monkeypatch, caplog):
    """Empty buffer + never fetched: the tick itself refreshes via
    the feed's staleness-aware helper, then recognizes over the
    refreshed bars — NO_SETUP events land in the store."""
    assert market_feed.get_bars() == []
    calls = {"n": 0}

    async def fake_fetch():
        calls["n"] += 1
        bars = _flat_session_bars()
        return {"price": 27250.0, "previous_close": 27250.0,
                "day_high": 27300.0, "day_low": 27200.0,
                "currency": "USD", "exchange": "CME",
                "market_state": "REGULAR", "bars": bars}

    monkeypatch.setattr(market_feed, "_fetch_yahoo", fake_fetch)
    with caplog.at_level(logging.INFO,
                         logger="intelligence_layer.live_runner"):
        summary = await live_runner.run_shadow_tick(
            runner, market_feed.refresh_bars_if_stale,
            market_feed.get_bars)
    assert calls["n"] == 1
    assert summary["refreshed"] is True
    assert summary["refresh_error"] is None
    assert summary["error"] is None
    assert summary["session_date"] == "2026-12-03"
    assert summary["events_added"] > 0
    kinds = {e["kind"] for e in runner.store.events("2026-12-03")}
    assert "NO_SETUP" in kinds
    lines = _tick_lines(caplog)
    assert len(lines) == 1
    assert "refreshed=True" in lines[0]


@pytest.mark.asyncio
async def test_zero_event_tick_still_logs_one_summary_line(
        runner, caplog):
    """A tick with no bars writes nothing — and says so, in exactly
    one log line, so it cannot be mistaken for a dead loop."""
    async def no_refresh_needed():
        return False

    with caplog.at_level(logging.INFO,
                         logger="intelligence_layer.live_runner"):
        summary = await live_runner.run_shadow_tick(
            runner, no_refresh_needed, lambda: [])
    assert summary["events_added"] == 0
    assert summary["refreshed"] is False
    assert summary["error"] is None
    lines = _tick_lines(caplog)
    assert len(lines) == 1
    assert "+0 events" in lines[0]
    assert "0 bars" in lines[0]


@pytest.mark.asyncio
async def test_refresh_failure_never_crashes_tick(runner, caplog):
    """A raising refresh is caught and named; recognition still runs
    over whatever bars are already buffered."""
    async def exploding_refresh():
        raise RuntimeError("yahoo unreachable")

    with caplog.at_level(logging.INFO,
                         logger="intelligence_layer.live_runner"):
        summary = await live_runner.run_shadow_tick(
            runner, exploding_refresh, _flat_session_bars)
    assert summary["refreshed"] is False
    assert "yahoo unreachable" in summary["refresh_error"]
    assert summary["error"] is None
    assert summary["events_added"] > 0
    lines = _tick_lines(caplog)
    assert len(lines) == 1
    assert "refresh_error=" in lines[0]
    assert "yahoo unreachable" in lines[0]


def test_server_loop_wires_the_refresh_into_the_tick():
    """The deployed loop must pass the feed's staleness-aware refresh
    into the tick — the wiring whose absence caused the zero-event
    sessions."""
    import server
    src = inspect.getsource(server.recognition_shadow_loop)
    assert "run_shadow_tick" in src
    assert "refresh_bars_if_stale" in src
