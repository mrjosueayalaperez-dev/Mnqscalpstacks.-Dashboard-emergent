"""Stale-range halt + session refresh (Dec 21, 2026 founder-approved).

Fixture mirrors Dec 20-21 night: supplied range 26,818.75-27,333 while
price traded ~28,200. That must never qualify a short toward 26,818.75.
"""
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import bot_b
import strategy_engine as eng

ET = ZoneInfo("America/New_York")


def _bars(start_et, minutes, price_fn):
    t0 = int(start_et.timestamp())
    bars = []
    for i in range(minutes):
        p = price_fn(i)
        bars.append({"time": t0 + i * 60, "open": p, "high": p + 2,
                     "low": p - 2, "close": p, "volume": 10})
    return bars


def test_stale_range_halts_when_no_session_bars():
    # Only 20 minutes of bars: <2 completed session 15m bars -> halt.
    start = datetime(2026, 12, 21, 18, 0, tzinfo=ET)
    bars = _bars(start, 20, lambda i: 28200.0)
    out = eng.evaluate_strategy_b(
        bars, range_high=27333.0, range_low=26818.75,
        risk_limit_dollars=369, approved=True, exit_conditions="x")
    assert out["fire"] is False
    assert "STALE_RANGE" in out["trigger"]
    assert "ALTO RANGO OBSOLETO" in out["trigger"]
    assert out["range_state"]["halted"] is True
    assert out["rules"]["R9"] is False


def test_stale_range_refreshes_from_session():
    # Evening session bars around 28,100-28,300; supplied range stale.
    start = datetime(2026, 12, 21, 18, 0, tzinfo=ET)
    bars = _bars(start, 180, lambda i: 28100.0 + (i % 60))
    out = eng.evaluate_strategy_b(
        bars, range_high=27333.0, range_low=26818.75,
        risk_limit_dollars=369, approved=True, exit_conditions="x")
    rs = out.get("range_state") or {}
    assert rs.get("source") in ("session_refresh", "swing_tiers"), out
    assert rs["operative_low"] >= 28090
    assert rs["supplied_low"] == 26818.75
    assert rs["promotion_logged"] is True


def test_fresh_range_unchanged():
    start = datetime(2026, 12, 21, 18, 0, tzinfo=ET)
    bars = _bars(start, 180, lambda i: 28100.0 + (i % 60))
    out = eng.evaluate_strategy_b(
        bars, range_high=28200.0, range_low=28050.0,
        risk_limit_dollars=369, approved=True, exit_conditions="x")
    rs = out.get("range_state") or {}
    # Founder Dec 22: inner 15m close range governs when available.
    assert rs.get("source") == "swing_tiers" and rs.get("setup_tier") == "INNER", out


def test_bot_b_stale_halt_no_trade_en_es():
    start = datetime(2026, 12, 21, 18, 0, tzinfo=ET)
    bars = _bars(start, 20, lambda i: 28200.0)
    rec = bot_b.evaluate_bot_b(
        bars, range_high=27333.0, range_low=26818.75,
        risk_limit_dollars=369, approved=True, exit_conditions="x")
    assert rec["classification"] == "NO TRADE"
    assert "STALE_RANGE" in rec["explanation"]
    assert rec["paper_trade"] is None
