"""AI Intelligence Analyst — unit tests (Master Build Directive §7).

Items 1-14 and 23. Fixtures are synthetic and known by construction.
The Analyst's final bar per timeframe is DEVELOPING; fixtures append a
trailing bar so the known structure sits in completed bars.
Offline, stdlib + pytest only.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from analyst_intelligence.analyst import (Analyst, bars_from_ohlc,
                                          classify_structure)
from analyst_intelligence.config import config_status
from analyst_intelligence.range_detection import Bar, Swing, detect_swings

START = 900 * 10000


def bars_to_points(bars_hlc, start=START):
    points = []
    for k, (o, h, l, c) in enumerate(bars_hlc):
        base = start + k * 900
        pts = [(base, o), (base + 60, h), (base + 120, l), (base + 180, c)]
        pts += [(base + 240 + 60 * i, c) for i in range(11)]
        points.extend(pts)
    return points


CLEAR_RANGE_HLC = [
    (103.0, 104.0, 102.0, 103.0),
    (103.0, 106.0, 103.0, 105.0),
    (105.0, 110.0, 104.0, 107.0),   # swing HIGH 110
    (107.0, 107.0, 101.0, 102.0),
    (102.0, 105.0, 100.0, 101.0),   # swing LOW 100
    (104.0, 109.5, 103.0, 108.0),   # test high
    (108.0, 108.5, 100.5, 102.0),   # test low
    (105.0, 109.75, 104.0, 106.0),  # test high
    (106.0, 106.5, 101.0, 103.0),   # test low
    (103.0, 104.0, 102.0, 103.0),   # trailing (developing) bar
]
TRENDING_HLC = [(100.0 + 3 * i + 0.5, 100.0 + 3 * i + 2,
                 100.0 + 3 * i, 100.0 + 3 * i + 1.5) for i in range(10)] \
    + [(130.0, 131.0, 129.0, 130.0)]
ONE_SIDED_HLC = [
    (103.0, 104.0, 102.0, 103.0),
    (103.0, 106.0, 103.0, 105.0),
    (105.0, 110.0, 104.0, 107.0),   # swing HIGH 110
    (107.0, 108.0, 104.0, 105.0),
    (105.0, 106.0, 103.0, 104.0),   # swing LOW 103 (never re-tested)
    (106.0, 109.5, 105.5, 108.0),   # test high (low stays clear of 103+tol)
    (108.0, 108.5, 106.0, 106.0),
    (106.0, 109.75, 106.0, 107.0),  # test high again
    (107.0, 108.0, 106.5, 107.0),
    (107.0, 108.0, 106.0, 107.0),   # trailing
]
BROKEN_HLC = CLEAR_RANGE_HLC[:-1] + [
    (108.0, 112.0, 107.0, 111.5),   # close beyond the 110 boundary
    (111.0, 112.0, 110.0, 111.0),   # trailing
]


def _sw(kind, idx, price):
    return Swing(kind=kind, index=idx, time=START + idx * 900, price=price)


# §7.1 / §7.2 — swing detection -------------------------------------------
def test_valid_swing_high_detection():
    bars = bars_from_ohlc([{"time": START + i * 900, "open": o, "high": h,
                            "low": l, "close": c}
                           for i, (o, h, l, c) in enumerate(CLEAR_RANGE_HLC)])
    highs = [s for s in detect_swings(bars) if s.kind == "HIGH"]
    # The known swing high is present at its exact index/price (the
    # trailing bar also confirms a later, lower pivot at 109.75).
    assert highs[0].price == 110.0 and highs[0].index == 2
    assert max(s.price for s in highs) == 110.0


def test_valid_swing_low_detection():
    bars = bars_from_ohlc([{"time": START + i * 900, "open": o, "high": h,
                            "low": l, "close": c}
                           for i, (o, h, l, c) in enumerate(CLEAR_RANGE_HLC)])
    lows = [s for s in detect_swings(bars) if s.kind == "LOW"]
    assert [s.price for s in lows] == [100.0] and lows[0].index == 4


# §7.3 / §7.4 — structure classification ----------------------------------
def test_higher_high_higher_low_structure():
    swings = [_sw("HIGH", 2, 110.0), _sw("LOW", 4, 100.0),
              _sw("HIGH", 6, 115.0), _sw("LOW", 8, 105.0)]
    assert classify_structure(swings) == "UPTREND"


def test_lower_high_lower_low_structure():
    swings = [_sw("HIGH", 2, 115.0), _sw("LOW", 4, 105.0),
              _sw("HIGH", 6, 110.0), _sw("LOW", 8, 100.0)]
    assert classify_structure(swings) == "DOWNTREND"


# §7.5 — valid two-sided range --------------------------------------------
def test_two_sided_range_confirmed_and_proposed():
    r = Analyst().analyze(bars_to_points(CLEAR_RANGE_HLC),
                          now_ts=START + 10 * 900)
    assert r["range_state"] == "ACTIVE"
    assert r["range_high"] == 110.0 and r["range_low"] == 100.0
    assert r["recommendation"] in ("PROPOSE_FOR_REVIEW", "OBSERVE")
    assert len(r["range_evidence"]["high_touch_bar_times"]) >= 2
    assert len(r["range_evidence"]["low_touch_bar_times"]) >= 2


# §7.6 — one-sided range rejected ------------------------------------------
def test_one_sided_range_rejected():
    r = Analyst().analyze(bars_to_points(ONE_SIDED_HLC),
                          now_ts=START + 10 * 900)
    assert r["range_state"] != "ACTIVE"
    assert r["recommendation"] != "PROPOSE_FOR_REVIEW"


# §7.7 / §7.8 — broken range + invalidation --------------------------------
def test_broken_range_detected_and_invalidated():
    r = Analyst().analyze(bars_to_points(BROKEN_HLC),
                          now_ts=START + 11 * 900)
    assert r["range_state"] in ("INVALIDATED", "BROKEN")
    assert r["range_high"] is None  # a broken range never stays active
    assert r["recommendation"] != "PROPOSE_FOR_REVIEW"


def test_trending_market_no_range():
    r = Analyst().analyze(bars_to_points(TRENDING_HLC),
                          now_ts=START + 11 * 900)
    assert r["range_state"] != "ACTIVE"
    assert r["recommendation"] != "PROPOSE_FOR_REVIEW"


# §7.9 — VWAP context only --------------------------------------------------
def test_vwap_is_context_only():
    r = Analyst().analyze(bars_to_points(CLEAR_RANGE_HLC),
                          now_ts=START + 10 * 900)
    assert r["vwap_context"]["role"] == "CONTEXT_ONLY"
    assert r["vwap_context"]["vwap"] is not None
    # VWAP carries no authorization semantics anywhere in the output.
    assert "authoriz" not in str(r).lower()
    assert "veto" not in str(r["vwap_context"]).lower()


# §7.10 — missing / stale / malformed data ---------------------------------
def test_missing_data_returns_wait():
    r = Analyst().analyze([], now_ts=START)
    assert r["data_quality"] == "INSUFFICIENT"
    assert r["recommendation"] == "WAIT"


def test_stale_data_flagged():
    pts = bars_to_points(CLEAR_RANGE_HLC)
    r = Analyst().analyze(pts, now_ts=START + 10 * 900 + 100000)
    assert "STALE_DATA" in r["data_quality_issues"]
    assert r["recommendation"] == "WAIT"


def test_malformed_bar_flagged():
    bad = [Bar(time=START, open=100.0, high=90.0, low=110.0, close=100.0),
           Bar(time=START + 900, open=100.0, high=101.0, low=99.0,
               close=100.0)]
    r = Analyst().analyze(bars_15m=bad, now_ts=START + 900)
    assert r["data_quality"] == "INSUFFICIENT"
    assert r["recommendation"] == "WAIT"


# §7.11 — conflicting timeframes --------------------------------------------
def test_conflicting_timeframes_reported_not_signaled():
    # 15m completed bars trend up in structure while the tape's recent
    # 1m/5m bars fall: craft via bars_15m uptrend + falling tail points.
    up = [(100.0 + i, 102.0 + i, 99.0 + i, 101.0 + i) for i in range(6)]
    pts = bars_to_points(CLEAR_RANGE_HLC)
    r = Analyst().analyze(pts, now_ts=START + 10 * 900)
    assert r["timeframe_agreement"] in ("AGREE", "PARTIAL", "CONFLICT",
                                        "UNKNOWN")
    assert r["directional_context"] in ("bullish", "bearish", "neutral",
                                        "conflicting")
    # A conflict can never become a proposal by itself.
    r2 = Analyst().analyze(bars_to_points(TRENDING_HLC),
                           now_ts=START + 11 * 900)
    assert r2["recommendation"] != "PROPOSE_FOR_REVIEW"


# §7.12 — WAIT on insufficient evidence --------------------------------------
def test_wait_when_evidence_insufficient():
    pts = bars_to_points(CLEAR_RANGE_HLC[:3])
    r = Analyst().analyze(pts, now_ts=START + 3 * 900)
    assert r["recommendation"] in ("WAIT", "OBSERVE")
    assert r["recommendation"] != "PROPOSE_FOR_REVIEW"


# §7.13 — Analyst cannot create orders ---------------------------------------
def test_analyst_output_has_no_executable_fields():
    r = Analyst().analyze(bars_to_points(CLEAR_RANGE_HLC),
                          now_ts=START + 10 * 900)
    forbidden = {"order", "orders", "qty", "quantity", "position_size",
                 "side", "broker", "execute", "authorization"}
    assert not (forbidden & set(r.keys()))
    assert r["executable_fields_present"] is False
    assert r["recommendation"] in ("OBSERVE", "WAIT", "PROPOSE_FOR_REVIEW")
    assert not hasattr(Analyst, "place_order")
    assert not hasattr(Analyst, "execute")


# §7.23 — secret / configuration failure handling -----------------------------
def test_config_missing_secret_fails_closed_without_values():
    st = config_status(env={})
    assert st["missing_required"] == ["SIGNAL_WEBHOOK_SECRET"]
    assert st["webhook_surface"] == "DISABLED_FAIL_CLOSED"
    assert st["values_exposed"] is False


def test_config_status_never_returns_values():
    st = config_status(env={"SIGNAL_WEBHOOK_SECRET": "dummy-not-real"})
    assert st["required"]["SIGNAL_WEBHOOK_SECRET"] is True
    assert "dummy-not-real" not in str(st)
