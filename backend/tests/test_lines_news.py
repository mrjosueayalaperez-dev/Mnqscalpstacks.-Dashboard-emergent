"""Intelligence Layer — Lines Engine + News Calendar (Dec 5, 2026).

Covers the founder's voice-call requirements (Dec 5, 2026): a REAL
deterministic algorithm that (1) computes the four Sneaky Pivot lines
itself — range high, swing high, range low, swing low — from completed
daily bars, and (2) carries the scheduled news calendar like a human
operator (seeded from the founder-approved Morning Brief edition for
Dec 7, 2026), plus the recognition seam: lines + news context rides
unchanged inside recognition evidence and changes no decision.

Lines fixtures are synthetic daily series whose four lines are known
by construction. Fail-closed cases assert None + the exact reason
code — the engine never invents a level.
"""

import os
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from intelligence_layer import lines as ln
from intelligence_layer import news_calendar as nc
from intelligence_layer import recognition as rec
from intelligence_layer.spec import STRATEGY_B_SPEC_FILE, load_spec

ET = ZoneInfo("America/New_York")


def _day(d, o, h, l, c):
    return {"date": d, "open": o, "high": h, "low": l, "close": c}


# ---------------------------------------------------------------------------
# Lines — known by construction
#
# Range session (Dec 3): high 115 / low 96 -> range lines for Dec 4.
# Swing high search backward: Dec 2 (108, no), Dec 1 (105, no),
# Nov 30 (110, no), Nov 27 (120, YES) -> 120 @ 2026-11-27.
# Swing low search backward: Dec 2 (97, not < 96), Dec 1 (92, YES)
# -> 92 @ 2026-12-01.
# ---------------------------------------------------------------------------

MAIN_SERIES = [
    _day("2026-11-25", 95.0, 100.0, 90.0, 98.0),
    _day("2026-11-27", 100.0, 120.0, 95.0, 115.0),
    _day("2026-11-30", 105.0, 110.0, 85.0, 100.0),
    _day("2026-12-01", 100.0, 105.0, 92.0, 102.0),
    _day("2026-12-02", 102.0, 108.0, 97.0, 104.0),
    _day("2026-12-03", 104.0, 115.0, 96.0, 110.0),
]


def test_lines_known_by_construction():
    r = ln.compute_lines(MAIN_SERIES, "2026-12-04")
    assert r.range_high == 115.0 and r.range_low == 96.0
    assert r.range_session_date == "2026-12-03"
    assert r.swing_high == 120.0 and r.swing_high_source_date == "2026-11-27"
    assert r.swing_low == 92.0 and r.swing_low_source_date == "2026-12-01"
    assert r.complete is True
    assert all(v is None for v in r.reasons.values())


def test_lines_journal_record_carries_provenance():
    rec_ = ln.compute_lines(MAIN_SERIES, date(2026, 12, 4)).journal_record()
    assert rec_["kind"] == "LINES_COMPUTED"
    assert rec_["session_date"] == "2026-12-04"
    assert rec_["complete"] is True
    assert rec_["lines"]["range_high"] == {
        "value": 115.0, "source_date": "2026-12-03", "reason": None}
    assert rec_["lines"]["swing_low"] == {
        "value": 92.0, "source_date": "2026-12-01", "reason": None}
    assert rec_["parameters"]["lookback_sessions"] == 60


def test_equal_high_is_not_a_swing():
    # Dec 2's high EQUALS the range high (115): strictly-greater skips
    # it, and the search still lands on Nov 27's 120.
    series = [dict(b) for b in MAIN_SERIES]
    series[4] = _day("2026-12-02", 102.0, 115.0, 97.0, 104.0)
    r = ln.compute_lines(series, "2026-12-04")
    assert r.swing_high == 120.0 and r.swing_high_source_date == "2026-11-27"


def test_only_equal_highs_means_no_swing():
    # Nothing strictly above 115 anywhere in the search -> fail closed.
    series = [dict(b) for b in MAIN_SERIES]
    series[1] = _day("2026-11-27", 100.0, 114.0, 95.0, 110.0)
    series[4] = _day("2026-12-02", 102.0, 115.0, 97.0, 104.0)
    r = ln.compute_lines(series, "2026-12-04")
    assert r.swing_high is None
    assert r.reasons["swing_high"] == ln.REASON_NOT_FOUND_WITHIN_LOOKBACK
    assert r.complete is False
    # The other three lines are unaffected.
    assert r.range_high == 115.0 and r.swing_low == 92.0


def test_swing_beyond_lookback_fails_closed():
    # The qualifying swing high (Nov 27) is 4 sessions back; a 2-session
    # lookback examines only Dec 2 and Dec 1 -> not found. The swing low
    # (Dec 1) is inside the same lookback and is still found.
    r = ln.compute_lines(MAIN_SERIES, "2026-12-04", lookback_sessions=2)
    assert r.swing_high is None
    assert r.reasons["swing_high"] == ln.REASON_NOT_FOUND_WITHIN_LOOKBACK
    assert r.swing_low == 92.0
    # And with the default lookback the same series finds it.
    assert ln.compute_lines(MAIN_SERIES, "2026-12-04").swing_high == 120.0


def test_insufficient_history_swings_fail_closed():
    # Only the range session exists before the target: range lines
    # compute, swings have nothing to search -> INSUFFICIENT_HISTORY.
    r = ln.compute_lines([_day("2026-12-03", 104.0, 115.0, 96.0, 110.0)],
                         "2026-12-04")
    assert r.range_high == 115.0 and r.range_low == 96.0
    assert r.swing_high is None and r.swing_low is None
    assert r.reasons["swing_high"] == ln.REASON_INSUFFICIENT_HISTORY
    assert r.reasons["swing_low"] == ln.REASON_INSUFFICIENT_HISTORY


def test_no_prior_session_fails_closed():
    r = ln.compute_lines([_day("2026-12-04", 1.0, 2.0, 0.5, 1.5)],
                         "2026-12-04")
    assert r.range_high is None and r.swing_low is None
    assert all(v == ln.REASON_NO_PRIOR_SESSION for v in r.reasons.values())
    assert r.complete is False
    assert ln.compute_lines([], "2026-12-04").range_high is None


# ---------------------------------------------------------------------------
# News calendar — seeded from Morning Brief edition-2026-12-07-APPROVED
# ---------------------------------------------------------------------------

def test_events_on_cpi_day():
    evs = nc.events_on(date(2026, 12, 10))
    assert len(evs) == 1
    assert evs[0]["time_et"] == "08:30" and evs[0]["tier"] == 1
    assert "Consumer Price Index" in evs[0]["name"]


def test_events_on_dec7_five_in_time_order():
    evs = nc.events_on("2026-12-07")
    assert [e["time_et"] for e in evs] == \
        ["10:00", "10:00", "11:00", "13:00", "15:00"]
    assert all(e["tier"] == 2 for e in evs)
    names = " ".join(e["name"] for e in evs)
    for frag in ("Quarterly Financial Report", "Employment Trends Index",
                 "Survey of Consumer Expectations", "3-Year Note Auction",
                 "Consumer Credit"):
        assert frag in names


def test_events_between_covers_the_seeded_week():
    evs = nc.events_between("2026-12-07", "2026-12-10")
    assert len(evs) == 7
    keys = [(e["date"], e["time_et"]) for e in evs]
    assert keys == sorted(keys)
    assert nc.events_on("2026-12-08") == []  # nothing seeded != nothing scheduled


def test_fomc_window_inside_and_outside():
    inside = nc.news_window_status(datetime(2026, 12, 9, 13, 45, tzinfo=ET))
    assert inside["in_window"] is True
    assert "FOMC" in inside["event"]["name"]
    assert inside["event"]["time_et"] == "14:00"
    outside = nc.news_window_status(datetime(2026, 12, 9, 9, 0, tzinfo=ET))
    assert outside["in_window"] is False and outside["event"] is None
    # The window width rides along, labeled as what it is.
    assert inside["parameters"]["parameter_status"] == "ENGINEERING_DEFAULT"
    assert inside["parameters"]["before_minutes"] == 30
    assert inside["parameters"]["after_minutes"] == 30


def test_tier2_events_open_no_window():
    # Dec 7 has five Tier 2 events and no Tier 1: mid-morning is calm
    # as far as windows are concerned.
    st = nc.news_window_status(datetime(2026, 12, 7, 10, 5, tzinfo=ET))
    assert st["in_window"] is False


def test_cpi_window():
    st = nc.news_window_status(datetime(2026, 12, 10, 8, 15, tzinfo=ET))
    assert st["in_window"] is True
    assert "Consumer Price Index" in st["event"]["name"]


def test_news_brief_record():
    brief = nc.news_brief(date(2026, 12, 7))
    assert brief["kind"] == "NEWS_BRIEF"
    assert brief["session_date"] == "2026-12-07"
    assert [e["time_et"] for e in brief["events"]] == \
        ["10:00", "10:00", "11:00", "13:00", "15:00"]
    assert brief["tier1_count"] == 0
    fomc_day = nc.news_brief("2026-12-09")
    assert fomc_day["tier1_count"] == 1
    assert fomc_day["events"][0]["time_et"] == "14:00"


# ---------------------------------------------------------------------------
# Seam — lines + news context rides inside recognition evidence verbatim
# ---------------------------------------------------------------------------

SEAM_DAILY = [
    _day("2026-12-01", 27000.0, 27050.0, 26950.0, 27020.0),
    _day("2026-12-02", 27020.0, 27080.0, 26800.0, 27040.0),
    _day("2026-12-03", 27040.0, 27200.0, 27000.0, 27080.0),
    _day("2026-12-04", 27080.0, 27100.0, 26900.0, 27020.0),
]


def _flat_bars(day, minutes=30, price=27000.0):
    start = datetime(day.year, day.month, day.day, 9, 30, tzinfo=ET)
    return [{"ts": start + timedelta(minutes=i), "open": price,
             "high": price + 0.5, "low": price - 0.5, "close": price}
            for i in range(minutes)]


def test_recognition_event_carries_context_verbatim():
    spec = load_spec(STRATEGY_B_SPEC_FILE)
    lines_rec = ln.compute_lines(SEAM_DAILY, "2026-12-07").journal_record()
    # The seam fixture's four lines, known by construction:
    assert lines_rec["lines"]["range_high"]["value"] == 27100.0
    assert lines_rec["lines"]["range_low"]["value"] == 26900.0
    assert lines_rec["lines"]["swing_high"]["value"] == 27200.0
    assert lines_rec["lines"]["swing_low"]["value"] == 26800.0
    context = {"lines": lines_rec, "news": nc.news_brief("2026-12-07")}

    engine = rec.RecognitionEngine(spec)
    bars = _flat_bars(date(2026, 12, 7))
    supplied = {"high": 27100.0, "low": 26900.0}
    with_ctx = engine.run_session(bars, supplied_range=supplied,
                                  session_date="2026-12-07",
                                  context=context)
    assert with_ctx, "fixture must produce at least one event"
    for ev in with_ctx:
        assert ev["context"] == context
        assert ev["context"]["lines"]["lines"]["range_high"]["value"] == 27100.0
        assert ev["context"]["news"]["kind"] == "NEWS_BRIEF"

    # No context -> no context key, and the decisions are identical.
    without = engine.run_session(bars, supplied_range=supplied,
                                 session_date="2026-12-07")
    assert all("context" not in ev for ev in without)
    strip = [{k: v for k, v in ev.items() if k != "context"}
             for ev in with_ctx]
    assert [e["kind"] for e in strip] == [e["kind"] for e in without]
    assert [e.get("failed_rule_id") for e in strip] == \
        [e.get("failed_rule_id") for e in without]
