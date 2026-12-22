"""Two setups, two boundary agents (founder Dec 22, 2026).

INNER middle setup: current-session completed 15m CLOSE range high/low.
OUTER Mark 2: farther previous-day swing high/low.
TOP_LINE / BOTTOM_LINE agents report both lines. Paper gates unchanged
($369 supplied risk limit in fixtures; no live/broker path touched).
"""
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import strategy_engine as eng

ET = ZoneInfo("America/New_York")


def _slot_bars(start_et, slot_closes):
    """1m bars; each 15m slot closes at the given price."""
    bars = []
    t0 = int(start_et.timestamp())
    for s_idx, close in enumerate(slot_closes):
        for m in range(15):
            i = s_idx * 15 + m
            p = close
            bars.append({"time": t0 + i * 60, "open": p, "high": p + 2,
                         "low": p - 2, "close": p, "volume": 10})
    return bars


def _prev_day():
    # Dec 21 day session: swing high close 28300, swing low close 27900.
    closes = [28000.0] * 26
    closes[4] = 28100.0; closes[5] = 28300.0; closes[6] = 28100.0
    closes[14] = 28000.0; closes[15] = 27900.0; closes[16] = 28000.0
    return _slot_bars(datetime(2026, 12, 21, 9, 30, tzinfo=ET), closes)


def _today(last_close=28150.0):
    # Dec 22 morning: inner 15m closes 28050..28150, then current slot.
    closes = [28050.0, 28100.0, 28150.0, 28100.0, 28080.0, 28120.0,
              28100.0, 28090.0, 28110.0, 28100.0, last_close]
    return _slot_bars(datetime(2026, 12, 22, 9, 30, tzinfo=ET), closes)


def test_agents_report_inner_and_outer_lines():
    today = _today()
    bars_15 = eng.aggregate_bars(today, 900)
    tiers = eng.swing_boundaries(bars_15, today[-1]["time"], _prev_day() + today)
    assert tiers["inner"]["high"] == 28150.0
    assert tiers["inner"]["low"] == 28050.0
    assert tiers["inner"]["basis"] == "15m_close_range"
    assert tiers["outer"]["high"] >= 28300.0
    assert tiers["outer"]["low"] <= 27900.0
    assert tiers["outer"]["basis"] == "previous_day_swing"
    assert tiers["outer"]["source_date_et"] == "2026-12-21"
    agents = {a["agent"]: a for a in tiers["agents"]}
    assert agents["TOP_LINE"]["outer_high"] == tiers["outer"]["high"]
    assert agents["BOTTOM_LINE"]["inner_low"] == 28050.0


def test_inner_setup_governs_at_inner_line():
    today = _today(last_close=28150.0)
    out = eng.evaluate_strategy_b(
        today, range_high=28200.0, range_low=28000.0,
        risk_limit_dollars=369, approved=True, exit_conditions="x",
        history_bars=_prev_day() + today)
    rs = out["range_state"]
    assert rs["setup_tier"] == "INNER", out
    assert rs["operative_high"] == 28150.0 and rs["operative_low"] == 28050.0


def test_outer_setup_governs_at_outer_line():
    today = _today(last_close=27950.0)
    for b in today[-15:]:
        b["low"] = 27890.0  # test the previous-day swing low line
    out = eng.evaluate_strategy_b(
        today, range_high=28200.0, range_low=28000.0,
        risk_limit_dollars=369, approved=True, exit_conditions="x",
        history_bars=_prev_day() + today)
    rs = out["range_state"]
    assert rs["setup_tier"] == "OUTER", out
    assert rs["operative_low"] <= 27900.0
    assert rs["operative_high"] >= 28300.0


def test_no_history_outer_is_none_not_invented():
    today = _today()
    tiers = eng.swing_boundaries(eng.aggregate_bars(today, 900), today[-1]["time"])
    assert tiers["outer"] is None
    assert tiers["inner"] is not None
