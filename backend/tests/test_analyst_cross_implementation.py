"""Cross-implementation consistency — Analyst reconciliation (§2).

Three modules ship in ``analyst_intelligence``. Their responsibilities
are separate and are pinned by this file:

- ``core.analyze`` — CANONICAL intelligence engine. Candle-based
  (completed 1m OHLC candles), implements the Master Build Directive
  §3 output contract exactly, and is the engine the §8 harness chain
  (Analyst -> pipeline -> Strategy B gate -> paper bridge) consumes.
- ``analyst.Analyst`` — tape-point service. The live PRICE tape is a
  stream of (timestamp, price) points, not OHLC candles; this service
  consumes that shape, building on the prototype kernel. It never
  feeds the pipeline or the bridge.
- ``range_detection`` — the Phase 1 prototype kernel (swing / touch /
  break rules). ``analyst.py`` builds on it directly; ``core.py``
  re-implements the same rules for candle input ("preserved", per its
  docstring).

Both engines implement the SAME pivot / touch / break rules. One
documented convention differs, at the edge of the series:

- core treats every supplied FULLY-CONSTITUTED bucket as completed:
  the final full 15m bar can confirm a pivot at index len-2 and can
  touch or break a range. (§2B correction, Dec 2, 2026: a trailing
  bucket built from fewer than 15 1m candles is provably incomplete
  and is now excluded by core as still-forming — see
  test_section2_corrections.py. Every fixture in this file uses full
  buckets, so the pinned convention below is unchanged.)
- analyst treats the final 15m bar as DEVELOPING (correct for a live
  tape, whose last bucket is still forming) and excludes it from
  confirmed structure.

On data whose structure completes BEFORE the final bar, the two
engines reach identical conclusions (tests 1-5). Where the final bar
is load-bearing, they differ by exactly that one-bar confirmation
lag — pinned explicitly in test 6 so the difference is a deliberate,
visible act, never a silent drift. Neither engine's behavior was
changed to manufacture agreement.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from analyst_intelligence.analyst import Analyst
from analyst_intelligence.core import analyze as core_analyze

T0 = (1_700_000_000 // 900) * 900
FLAT_TRAILING = (105.0, 105.0, 105.0, 105.0)


# ---------------------------------------------------------------------------
# Equivalent-information builders
# ---------------------------------------------------------------------------

def _candles_from_specs(specs, trailing=True):
    """1m OHLC candles aggregating exactly to the given 15m specs
    (same waypoint construction as the §8 harness fixture), plus an
    optional flat trailing 15m bar."""
    bars = []
    i = 0

    def add(o, h, l, c, v=50):
        nonlocal i
        bars.append({"time": T0 + i * 60, "open": o, "high": h,
                     "low": l, "close": c, "volume": v})
        i += 1

    for (o, h, l, c) in specs:
        if c >= o:
            wps = [(0, o), (5, l + 0.25), (10, h - 0.25), (15, c)]
        else:
            wps = [(0, o), (5, h - 0.25), (10, l + 0.25), (15, c)]
        pts = []
        for (m0, p0), (m1, p1) in zip(wps, wps[1:]):
            for k in range(m0, m1):
                pts.append(round(p0 + (p1 - p0) * (k - m0) / (m1 - m0), 4))
        pts.append(round(c, 4))
        for k in range(15):
            oo, cc = pts[k], pts[k + 1]
            add(oo, min(max(oo, cc) + 0.25, h),
                max(min(oo, cc) - 0.25, l), cc)
    if trailing:
        for _ in range(15):
            add(105.0, 105.0, 105.0, 105.0)
    return bars


def _points_from_specs(specs):
    """Tape points reproducing the same 15m bars (the unit tests'
    bars_to_points convention: open, high, low, close, then flat)."""
    points = []
    for k, (o, h, l, c) in enumerate(specs):
        base = T0 + k * 900
        pts = [(base, o), (base + 60, h), (base + 120, l),
               (base + 180, c)]
        pts += [(base + 240 + 60 * j, c) for j in range(11)]
        points.extend(pts)
    return points


def _both(specs):
    """Run both engines on equivalent information. The tape side gets
    one extra trailing bar because the tape service treats its final
    bar as developing; the candle side gets the same trailing bar as
    flat candles, which touch and break nothing."""
    candles = _candles_from_specs(specs, trailing=True)
    core = core_analyze(candles, now_ts=candles[-1]["time"] + 30,
                        instrument="MNQ")
    points = _points_from_specs(list(specs) + [FLAT_TRAILING])
    tape = Analyst().analyze(points, now_ts=T0 + (len(specs) + 1) * 900)
    return core, tape


# ---------------------------------------------------------------------------
# Scenarios — the §8 harness range, and the unit fixtures' shapes
# ---------------------------------------------------------------------------

RANGE_SPECS = [
    (106.0, 106.25, 103.0, 103.5), (103.5, 104.0, 100.5, 101.0),
    (101.0, 101.5, 99.75, 100.5), (100.5, 106.0, 100.25, 105.5),
    (105.5, 110.25, 105.0, 109.5), (109.5, 109.5, 102.0, 102.5),
    (102.5, 103.0, 99.75, 100.5), (100.5, 106.0, 100.5, 105.5),
    (105.5, 110.25, 105.0, 109.5), (109.5, 109.75, 103.0, 103.5),
    (103.5, 107.0, 101.0, 106.5), (106.5, 108.0, 101.5, 101.5),
    (101.5, 106.0, 100.75, 105.5), (105.5, 107.5, 102.0, 102.5),
    (101.0, 101.25, 99.8, 100.2), (100.0, 104.25, 99.5, 104.0),
]

ONE_SIDED_SPECS = [
    (103.0, 104.0, 102.0, 103.0), (103.0, 106.0, 103.0, 105.0),
    (105.0, 110.0, 104.0, 107.0), (107.0, 108.0, 104.0, 105.0),
    (105.0, 106.0, 103.0, 104.0), (106.0, 109.5, 105.5, 108.0),
    (108.0, 108.5, 106.0, 106.0), (106.0, 109.75, 106.0, 107.0),
    (107.0, 108.0, 106.5, 107.0),
]

CLEAR_RANGE_SPECS = [
    (103.0, 104.0, 102.0, 103.0), (103.0, 106.0, 103.0, 105.0),
    (105.0, 110.0, 104.0, 107.0), (107.0, 107.0, 101.0, 102.0),
    (102.0, 105.0, 100.0, 101.0), (104.0, 109.5, 103.0, 108.0),
    (108.0, 108.5, 100.5, 102.0), (105.0, 109.75, 104.0, 106.0),
    (106.0, 106.5, 101.0, 103.0),
]
BROKEN_SPECS = CLEAR_RANGE_SPECS + [(108.0, 112.0, 107.0, 111.5)]

TRENDING_SPECS = [(100.0 + 3 * i + 0.5, 100.0 + 3 * i + 2,
                   100.0 + 3 * i, 100.0 + 3 * i + 1.5) for i in range(10)]

DEVELOPING_SPECS = [  # the pre-fix oscillation's aggregated 15m bars
    (105.0, 105.25, 102.25, 102.5), (102.5, 102.75, 99.75, 100.0),
    (100.0, 105.25, 99.75, 105.0), (105.0, 110.25, 104.75, 110.0),
    (110.0, 110.25, 104.75, 105.0), (105.0, 105.25, 99.75, 100.0),
    (100.0, 105.25, 99.75, 105.0), (105.0, 110.25, 104.75, 110.0),
    (110.0, 110.25, 104.75, 105.0), (105.0, 105.25, 99.75, 100.0),
    (101.0, 101.25, 99.8, 100.2), (100.0, 103.25, 99.6, 103.0),
]


# ---------------------------------------------------------------------------
# Agreement on equivalent completed information
# ---------------------------------------------------------------------------

def test_active_range_agrees_on_boundaries_and_proposal():
    core, tape = _both(RANGE_SPECS)
    assert core["range"]["state"] == "ACTIVE"
    assert tape["range_state"] == "ACTIVE"
    assert core["range"]["high"] == tape["range_high"] == 110.25
    assert core["range"]["low"] == tape["range_low"] == 99.75
    assert core["recommendation"] == "PROPOSE_FOR_REVIEW"
    assert tape["recommendation"] == "PROPOSE_FOR_REVIEW"
    # Same confirmed pivots from the shared kernel rules.
    assert [(s["bar_index"], s["price"]) for s in core["swing_highs"]] == \
        [(s["index"], s["price"]) for s in tape["swing_highs"]]
    assert [(s["bar_index"], s["price"]) for s in core["swing_lows"]] == \
        [(s["index"], s["price"]) for s in tape["swing_lows"]]


def test_one_sided_range_rejected_by_both():
    core, tape = _both(ONE_SIDED_SPECS)
    assert core["range"]["state"] != "ACTIVE"
    assert tape["range_state"] != "ACTIVE"
    assert core["recommendation"] != "PROPOSE_FOR_REVIEW"
    assert tape["recommendation"] != "PROPOSE_FOR_REVIEW"


def test_broken_range_agrees_broken_and_no_proposal():
    core, tape = _both(BROKEN_SPECS)
    assert core["range"]["state"] in ("BROKEN", "INVALIDATED")
    assert tape["range_state"] in ("BROKEN", "INVALIDATED")
    assert core["recommendation"] != "PROPOSE_FOR_REVIEW"
    assert tape["recommendation"] != "PROPOSE_FOR_REVIEW"
    assert tape["range_high"] is None  # a broken range is withdrawn


def test_trending_market_no_range_from_either():
    core, tape = _both(TRENDING_SPECS)
    assert core["range"]["state"] != "ACTIVE"
    assert tape["range_state"] != "ACTIVE"
    assert core["recommendation"] != "PROPOSE_FOR_REVIEW"
    assert tape["recommendation"] != "PROPOSE_FOR_REVIEW"


def test_plateau_construction_proposed_by_neither():
    """The pre-fix oscillation's aggregated bars, transcribed exactly:
    every top is a two-bar plateau at the SAME extreme (110.25), which
    the strict pivot rule rejects — in exact arithmetic this data has
    NO confirmable swing pair at all. (The original leg-built fixture
    appeared to have pivots only because its 1/3-point step made the
    plateau bars differ by floating-point accumulation noise; its
    DEVELOPING read was construction noise, not market structure —
    part of the fix-loop item #1 category-A finding.) Both engines
    agree on the exact data: no pair, no range, no proposal."""
    core, tape = _both(DEVELOPING_SPECS)
    assert core["range"]["state"] == "NONE"
    assert core["range"]["evidence"]["reason"] == "NO_SWING_PAIR"
    assert tape["range_state"] != "ACTIVE"
    assert core["recommendation"] != "PROPOSE_FOR_REVIEW"
    assert tape["recommendation"] != "PROPOSE_FOR_REVIEW"


# ---------------------------------------------------------------------------
# Pinned divergence — the final-bar convention, and nothing else
# ---------------------------------------------------------------------------

def test_final_bar_convention_divergence_is_exactly_as_documented():
    """CLEAR_RANGE crowding: the second high pivot (109.75, bar 7) is
    confirmable only by the final bar, and the range's second high
    touch also lives there. The tape service, excluding its final
    bar as developing, pairs the older pivots (110 / 100) and
    proposes; the candle engine, treating the supplied series as
    completed, pairs the most recent pivots (109.75 / 100), finds
    the high side one touch short, and waits. Both agree the market
    is ranging; they differ by exactly the one-bar confirmation lag
    at the series edge. Any change to either side of this pin is a
    deliberate semantic decision, not a refactor."""
    core, tape = _both(CLEAR_RANGE_SPECS)
    assert tape["range_state"] == "ACTIVE"
    assert tape["range_high"] == 110.0 and tape["range_low"] == 100.0
    assert tape["recommendation"] == "PROPOSE_FOR_REVIEW"
    assert core["range"]["state"] == "DEVELOPING"
    assert core["range"]["high"] == 109.75 and core["range"]["low"] == 100.0
    assert core["range"]["touches_high"] == 1
    assert core["recommendation"] == "WAIT"
