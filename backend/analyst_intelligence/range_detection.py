"""Analyst swing / range detection — Phase 1 OFFLINE prototype.

Implements the design brief ``ANALYST-RANGE-DETECTION-DESIGN-BRIEF-2026-12-02``:

1. Build 15-minute bars from a stream of 1-minute ``(timestamp, price)``
   points — the live PRICE-tape shape (one price per 1m bar).
2. Detect swing highs / lows on the 15m bars with a fixed pivot rule.
3. When a range is *established* (defined concretely below), emit a range
   proposal ``{range_high, range_low, evidence, status: "PROPOSED"}``.
   The Analyst only ever PROPOSES — a founder confirms or edits before any
   range is used. Nothing in this module trades, connects, or deploys.
4. Session VWAP over the 1m points, reported as context relative to the
   proposed range (ABOVE / INSIDE / BELOW). Context only — never a veto
   (standing A-3 interim ruling).

Conventions follow the dashboard backend (read-only reference):
- Bar bucketing: ``slot = (time // tf_seconds) * tf_seconds`` with
  tf_seconds 1m=60, 5m=300, 15m=900 (``strategy_engine.aggregate_bars``).
- VWAP: cumulative typical price x (volume or 1) (``market_feed``). A tape
  point has no OHLC/volume, so each 1m point is a degenerate bar with
  O=H=L=C=price and weight 1; typical price = price, so session VWAP over
  the tape is the running mean of the 1m prices, weighted 1 per bar.

ALL numeric parameters below are PROPOSED, not doctrine. They exist so the
prototype is deterministic and testable; none has founder approval as a
trading rule, and Strategy B / Grobot numerics are untouched.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple, Union

# ---------------------------------------------------------------------------
# PROPOSED parameters (not doctrine — see module docstring)
# ---------------------------------------------------------------------------
TF_15M_SECONDS = 900          # settled convention (backend tf_seconds)
PIVOT_N = 2                   # PROPOSED: bars required on each side of a pivot
MIN_TOUCHES_PER_SIDE = 2      # PROPOSED: touches needed to call a side tested
TEST_TOLERANCE_POINTS = 1.0   # PROPOSED: a bar "tests" a boundary if it comes
                              # within this many points without closing beyond

TapePoint = Union[Tuple[int, float], Dict[str, float]]


def _point_ts_price(p: TapePoint) -> Tuple[int, float]:
    if isinstance(p, dict):
        return int(p["time"]), float(p["price"])
    ts, price = p
    return int(ts), float(price)


# ---------------------------------------------------------------------------
# Bars
# ---------------------------------------------------------------------------
@dataclass
class Bar:
    time: int                 # bucket start, epoch seconds
    open: float
    high: float
    low: float
    close: float
    points: int = 1           # number of 1m tape points in this bar

    def as_dict(self) -> Dict[str, float]:
        return {"time": self.time, "open": self.open, "high": self.high,
                "low": self.low, "close": self.close, "points": self.points}


def build_bars_15m(points: Sequence[TapePoint]) -> List[Bar]:
    """Aggregate 1m (timestamp, price) tape points into 15m OHLC bars.

    Bucketing matches the backend: slot = (ts // 900) * 900. Points are
    sorted by timestamp first (the tape is expected in order; sorting is a
    defensive no-op then). Empty buckets produce no bar.
    """
    ordered = sorted((_point_ts_price(p) for p in points), key=lambda x: x[0])
    buckets: Dict[int, Bar] = {}
    for ts, price in ordered:
        slot = (ts // TF_15M_SECONDS) * TF_15M_SECONDS
        bar = buckets.get(slot)
        if bar is None:
            buckets[slot] = Bar(time=slot, open=price, high=price,
                                low=price, close=price, points=1)
        else:
            bar.high = max(bar.high, price)
            bar.low = min(bar.low, price)
            bar.close = price
            bar.points += 1
    return [buckets[k] for k in sorted(buckets)]


# ---------------------------------------------------------------------------
# Swings
# ---------------------------------------------------------------------------
@dataclass
class Swing:
    kind: str                 # "HIGH" or "LOW"
    index: int                # index into the 15m bar list
    time: int
    price: float

    def as_dict(self) -> Dict[str, object]:
        return {"kind": self.kind, "index": self.index, "time": self.time,
                "price": self.price}


def detect_swings(bars: Sequence[Bar], n: int = PIVOT_N) -> List[Swing]:
    """Pivot rule (PROPOSED): bar i is a swing HIGH iff its high is strictly
    greater than the highs of the n bars on each side; a swing LOW iff its
    low is strictly lower than the lows of the n bars on each side.

    Strict inequality: an equal high/low does not qualify. A pivot is only
    *confirmed* once the n bars after it exist, so the last n bars can never
    be reported as swings — detection is causal, no look-ahead leaks into a
    proposal beyond the confirmation lag, which is inherent to the rule.
    """
    swings: List[Swing] = []
    for i in range(n, len(bars) - n):
        left = bars[i - n:i]
        right = bars[i + 1:i + n + 1]
        b = bars[i]
        if all(b.high > x.high for x in left + right):
            swings.append(Swing("HIGH", i, b.time, b.high))
        if all(b.low < x.low for x in left + right):
            swings.append(Swing("LOW", i, b.time, b.low))
    return swings


# ---------------------------------------------------------------------------
# VWAP (context only)
# ---------------------------------------------------------------------------
def session_vwap(points: Sequence[TapePoint]) -> Optional[float]:
    """Session VWAP over the 1m tape, backend convention: cumulative
    typical price x (volume or 1). Tape points carry no volume, so each
    point weighs 1 and VWAP is the running mean of the 1m prices.
    Returns None when there are no points."""
    if not points:
        return None
    total = 0.0
    count = 0
    for p in points:
        _, price = _point_ts_price(p)
        total += price
        count += 1
    return total / count


def vwap_position(vwap: Optional[float], range_low: float,
                  range_high: float) -> Optional[str]:
    """Where VWAP sits relative to a range: ABOVE / INSIDE / BELOW.
    Pure context — this value never gates or vetoes anything."""
    if vwap is None:
        return None
    if vwap > range_high:
        return "ABOVE"
    if vwap < range_low:
        return "BELOW"
    return "INSIDE"


# ---------------------------------------------------------------------------
# Range proposal
# ---------------------------------------------------------------------------
@dataclass
class RangeProposal:
    range_high: float
    range_low: float
    status: str                       # "PROPOSED" or "INVALIDATED"
    evidence: Dict[str, object]       # swings + touch bars, for the founder
    vwap: Optional[float] = None
    vwap_position: Optional[str] = None

    def as_dict(self) -> Dict[str, object]:
        return {"range_high": self.range_high, "range_low": self.range_low,
                "status": self.status, "evidence": self.evidence,
                "vwap": self.vwap, "vwap_position": self.vwap_position}


def _touches_and_break(bars: Sequence[Bar], swing: Swing,
                       ) -> Tuple[List[int], Optional[int]]:
    """Walk bars after a swing pivot. Returns (touch_indices, break_index).

    Definitions (PROPOSED, documented in the README):
    - The pivot bar itself is touch #1 for its side.
    - A later bar TOUCHES the high side if high >= swing.price - tolerance
      and it does not break; touches the low side if
      low <= swing.price + tolerance and it does not break.
    - A bar BREAKS the high side if close > swing.price; breaks the low
      side if close < swing.price. The first break ends the walk.
    """
    touches = [swing.index]
    break_index: Optional[int] = None
    for j in range(swing.index + 1, len(bars)):
        b = bars[j]
        if swing.kind == "HIGH":
            if b.close > swing.price:
                break_index = j
                break
            if b.high >= swing.price - TEST_TOLERANCE_POINTS:
                touches.append(j)
        else:
            if b.close < swing.price:
                break_index = j
                break
            if b.low <= swing.price + TEST_TOLERANCE_POINTS:
                touches.append(j)
    return touches, break_index


def propose_range(bars: Sequence[Bar],
                  points: Optional[Sequence[TapePoint]] = None,
                  n: int = PIVOT_N) -> Optional[RangeProposal]:
    """Evaluate 15m bars for an established range.

    ESTABLISHED (PROPOSED definition): take the most recent swing HIGH and
    the most recent swing LOW. The range is established iff each side has at
    least MIN_TOUCHES_PER_SIDE touches (pivot counts as touch #1) with no
    break of that side, counting only bars up to the earlier of the two
    sides' breaks (a break of either side before the other side reached its
    touches means the pair never coexisted as a range).

    Returns:
    - None when no pair of swings qualifies (no range, trending, or
      insufficient data).
    - A proposal with status "PROPOSED" when the range established and has
      not broken as of the last bar.
    - A proposal with status "INVALIDATED" when the range established and a
      later bar closed beyond either boundary — the proposal is withdrawn,
      never confirmed.
    """
    swings = detect_swings(bars, n=n)
    highs = [s for s in swings if s.kind == "HIGH"]
    lows = [s for s in swings if s.kind == "LOW"]
    if not highs or not lows:
        return None
    sh, sl = highs[-1], lows[-1]
    if sh.price <= sl.price:
        return None

    h_touches, h_break = _touches_and_break(bars, sh)
    l_touches, l_break = _touches_and_break(bars, sl)

    # The pair coexists only until the first break of either side.
    first_break = min([b for b in (h_break, l_break) if b is not None],
                      default=None)
    horizon = first_break if first_break is not None else len(bars)
    h_ok = sum(1 for t in h_touches if t < horizon) >= MIN_TOUCHES_PER_SIDE
    l_ok = sum(1 for t in l_touches if t < horizon) >= MIN_TOUCHES_PER_SIDE
    if not (h_ok and l_ok):
        return None

    # When did it become established? The bar at which the second side
    # reached its required touches (both sides' touch lists are ordered).
    h_est = [t for t in h_touches if t < horizon][MIN_TOUCHES_PER_SIDE - 1]
    l_est = [t for t in l_touches if t < horizon][MIN_TOUCHES_PER_SIDE - 1]
    established_at = max(h_est, l_est)

    status = "PROPOSED"
    if first_break is not None and first_break > established_at:
        status = "INVALIDATED"

    evidence = {
        "swing_high": sh.as_dict(),
        "swing_low": sl.as_dict(),
        "high_touch_bar_times": [bars[t].time for t in h_touches
                                 if t < horizon],
        "low_touch_bar_times": [bars[t].time for t in l_touches
                                if t < horizon],
        "established_at_bar_time": bars[established_at].time,
        "break_bar_time": (bars[first_break].time
                           if status == "INVALIDATED" else None),
        "pivot_n": n,
        "min_touches_per_side": MIN_TOUCHES_PER_SIDE,
        "test_tolerance_points": TEST_TOLERANCE_POINTS,
    }
    vwap = session_vwap(points) if points is not None else None
    return RangeProposal(
        range_high=sh.price, range_low=sl.price, status=status,
        evidence=evidence, vwap=vwap,
        vwap_position=vwap_position(vwap, sl.price, sh.price))


# ---------------------------------------------------------------------------
# Streaming detector (the shape a read-only shadow mode would use later)
# ---------------------------------------------------------------------------
@dataclass
class RangeDetector:
    """Ingests 1m tape points incrementally; exposes the current proposal.

    Offline prototype only — nothing here is wired to any live system.
    """
    _points: List[Tuple[int, float]] = field(default_factory=list)

    def add_point(self, ts: int, price: float) -> None:
        self._points.append((int(ts), float(price)))

    def add_points(self, points: Sequence[TapePoint]) -> None:
        for p in points:
            ts, price = _point_ts_price(p)
            self._points.append((ts, price))

    @property
    def bars_15m(self) -> List[Bar]:
        return build_bars_15m(self._points)

    def swings(self) -> List[Swing]:
        return detect_swings(self.bars_15m)

    def proposal(self) -> Optional[RangeProposal]:
        return propose_range(self.bars_15m, points=self._points)

    def state(self) -> Dict[str, object]:
        """Diagnostic state, including why no proposal exists yet."""
        bars = self.bars_15m
        swings = detect_swings(bars)
        prop = propose_range(bars, points=self._points)
        if prop is not None:
            reason = "RANGE_" + prop.status
        elif len(bars) < 2 * PIVOT_N + 1:
            reason = "INSUFFICIENT_DATA"
        elif not any(s.kind == "HIGH" for s in swings) or \
                not any(s.kind == "LOW" for s in swings):
            reason = "NO_SWING_PAIR"
        else:
            reason = "NOT_ESTABLISHED"
        return {"bars_15m": len(bars), "swings": len(swings),
                "reason": reason,
                "proposal": prop.as_dict() if prop else None}
