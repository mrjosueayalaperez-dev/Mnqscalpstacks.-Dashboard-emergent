"""Analyst core intelligence service — M&Q AI Intelligence Analyst (Phase 2).

Deterministic, pure-stdlib market-structure intelligence over completed
1-minute candles. This service is INTELLIGENCE ONLY:

- It has NO order-creation capability of any kind. It never emits order-like
  fields (no order / qty / side / stop / target keys anywhere in its output),
  never connects to anything, performs no I/O, and mutates no globals.
- Its strongest output is ``PROPOSE_FOR_REVIEW`` — a range proposal a human
  reviews. It never sets a live range and never feeds any execution path.
- Paper / simulated context only.

Rules preserved from the Phase 1 offline prototype
(``phase2/analyst-range-detection/range_detection.py``, design brief
``ANALYST-RANGE-DETECTION-DESIGN-BRIEF-2026-12-02``):

- Pivot rule (PROPOSED): a bar is a swing HIGH iff its high is *strictly*
  greater than the highs of the ``pivot_n`` bars on each side; a swing LOW
  iff its low is *strictly* lower than the lows of the ``pivot_n`` bars on
  each side. Equal extremes do not qualify. A pivot is confirmed only once
  the ``pivot_n`` bars after it exist (no look-ahead).
- Touch (PROPOSED): the pivot bar itself is touch #1 for its side. A later
  bar touches the high side if ``high >= boundary - touch_tolerance``
  without breaking; the low side if ``low <= boundary + touch_tolerance``
  without breaking.
- Break (PROPOSED): a bar breaks the high side if ``close > boundary``;
  the low side if ``close < boundary``. A close beyond a boundary means a
  range can never remain ACTIVE.
- A range proposal that established and was later broken is withdrawn
  (INVALIDATED, or BROKEN when price closed back inside — a failed
  breakout), never silently kept.
- VWAP is CONTEXT ONLY (standing A-3 interim ruling). It is reported in
  ``vwap_context`` and mentioned in reasons, but it is structurally
  incapable of changing the recommendation: the confidence formula and the
  recommendation logic never read any VWAP value.

Extensions over the prototype (this build):

- Input is full 1-minute OHLC candles (the prototype used a price tape).
- Aggregation to 5m / 15m uses the backend slot convention
  (``slot = (ts // tf_seconds) * tf_seconds``, tf 60 / 300 / 900 — the same
  convention as ``strategy_engine.aggregate_bars``). Swings and the range
  are assessed on the 15m bars, as in the prototype and Strategy B.
  Completion (§2B correction, Dec 2, 2026): a trailing bucket built
  from fewer 1m candles than its full slot is still forming and is
  excluded from all assessments — it can never confirm a swing,
  count as a touch, or break a range. Fully-constituted buckets are
  treated as the completed candles the caller supplied.
- Session VWAP over the 1m candles uses the backend convention: cumulative
  typical price x (volume or 1). The input carries no volume, so each
  candle weighs 1 and typical price is ``(high + low + close) / 3``.
- Multi-timeframe assessments (15m / 5m / 1m), a directional context that
  reports CONFLICTING on timeframe disagreement (never a signal), a
  documented deterministic confidence formula, data-quality gating, and
  breakout / breakdown / failed-breakout evidence.

PROPOSED parameters (defaults; NOT doctrine — founder approval required
before any is treated as a trading rule; all overridable via ``config``):

- ``pivot_n`` = 2 — bars required on each side of a pivot.
- ``touch_tolerance`` = 1.0 points — how close a bar must come to a
  boundary to count as a touch.
- ``min_touches`` = 2 — touches per side (pivot counts as #1) required for
  a range to be ACTIVE.
- ``staleness_seconds`` = 300 — when ``now_ts`` is supplied, data whose
  last candle ended more than this many seconds before ``now_ts`` is STALE.
- ``propose_threshold`` = 60 — minimum confidence score for
  PROPOSE_FOR_REVIEW.

Confidence formula (deterministic; documented in README.md):

    score = data_quality_component   (OK 20 / INSUFFICIENT 5 / other 0)
          + range_component          (ACTIVE 30 / DEVELOPING 12 / other 0)
          + touch_component          (5 * min(touches on the weaker side, 4)
                                      when a range pair exists and the state
                                      is ACTIVE or DEVELOPING, else 0)
          + structure_component      (15 if market structure is confirmed,
                                      7 if any confirmed pivot exists, else 0)
          + mtf_component            (15 if the directional context is
                                      BULLISH or BEARISH, 8 if NEUTRAL,
                                      0 if CONFLICTING)
    Maximum = 100. VWAP contributes nothing, by design.

Recommendation logic (deterministic):

- Data quality MISSING / MALFORMED / STALE -> WAIT.
- Data quality INSUFFICIENT (well-formed and fresh, but too few candles to
  confirm even one pivot) -> OBSERVE. This is the "merely thin data" case:
  there is something to watch, nothing to judge yet.
- Data quality OK:
  - range ACTIVE and confidence >= propose_threshold and directional
    context is not CONFLICTING -> PROPOSE_FOR_REVIEW.
  - range ACTIVE but confidence below threshold, or directional context
    CONFLICTING -> WAIT (evidence exists but fails a requirement).
  - range DEVELOPING / BROKEN / INVALIDATED -> WAIT (partial or
    contradicted evidence — "insufficient evidence" to propose).
  - range NONE (trend or no swing pair) -> OBSERVE.

Analyst status:

- OK -> "OPERATIONAL"; INSUFFICIENT -> "LIMITED"; MISSING -> "NO_DATA";
  STALE -> "STALE_DATA"; MALFORMED -> "BAD_DATA".
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# PROPOSED default parameters (see module docstring — not doctrine)
# ---------------------------------------------------------------------------
DEFAULT_CONFIG: Dict[str, Any] = {
    "pivot_n": 2,
    "touch_tolerance": 1.0,
    "min_touches": 2,
    "staleness_seconds": 300,
    "propose_threshold": 60,
}

TF_SECONDS = {"1m": 60, "5m": 300, "15m": 900}

_REQUIRED_CANDLE_KEYS = ("time", "open", "high", "low", "close")


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
def _resolve_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    if isinstance(config, dict):
        for key in cfg:
            if key in config and config[key] is not None:
                cfg[key] = config[key]
    # Coerce / clamp defensively; a bad override falls back to the default.
    try:
        cfg["pivot_n"] = max(1, int(cfg["pivot_n"]))
    except (TypeError, ValueError):
        cfg["pivot_n"] = DEFAULT_CONFIG["pivot_n"]
    try:
        cfg["min_touches"] = max(1, int(cfg["min_touches"]))
    except (TypeError, ValueError):
        cfg["min_touches"] = DEFAULT_CONFIG["min_touches"]
    for key in ("touch_tolerance", "staleness_seconds", "propose_threshold"):
        try:
            cfg[key] = float(cfg[key])
        except (TypeError, ValueError):
            cfg[key] = float(DEFAULT_CONFIG[key])
    cfg["propose_threshold"] = int(cfg["propose_threshold"])
    return cfg


# ---------------------------------------------------------------------------
# Validation / data quality
# ---------------------------------------------------------------------------
def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(float(value))


def _validate_candles(
    candles_1m: Any,
) -> Tuple[Optional[List[Dict[str, Any]]], Optional[str]]:
    """Return (clean_candles, malformed_detail). Exactly one is not None."""
    if not isinstance(candles_1m, (list, tuple)):
        return None, "candles_1m is not a list of candle dicts"
    clean: List[Dict[str, Any]] = []
    prev_time: Optional[int] = None
    for i, c in enumerate(candles_1m):
        if not isinstance(c, dict):
            return None, f"candle {i} is not a dict"
        for key in _REQUIRED_CANDLE_KEYS:
            if key not in c:
                return None, f"candle {i} is missing key '{key}'"
            if not _is_number(c[key]):
                return None, f"candle {i} key '{key}' is not a finite number"
        t = int(c["time"])
        o, h, l, cl = (float(c["open"]), float(c["high"]),
                       float(c["low"]), float(c["close"]))
        if h < l:
            return None, f"candle {i} has high < low"
        if h < max(o, cl) or l > min(o, cl):
            return None, f"candle {i} OHLC is internally inconsistent"
        if prev_time is not None and t <= prev_time:
            return None, f"candle {i} time is not strictly ascending"
        prev_time = t
        clean.append({"time": t, "open": o, "high": h, "low": l, "close": cl})
    return clean, None


# ---------------------------------------------------------------------------
# Aggregation — backend slot convention (strategy_engine.aggregate_bars)
# ---------------------------------------------------------------------------
def _aggregate(candles: Sequence[Dict[str, Any]],
               tf_seconds: int,
               *, completed_only: bool = True) -> List[Dict[str, Any]]:
    """Aggregate 1m candles into ``tf_seconds`` bars (slot convention).

    Candle-completion contract (§2B correction, Dec 2, 2026): a
    TRAILING bucket constituted from fewer than ``tf_seconds // 60``
    1-minute candles is a still-forming (or truncated) bar. With
    ``completed_only`` (the default, used by every analysis path) it
    is EXCLUDED: an unfinished candle can never confirm a swing,
    count as a touch, or break a range. Fully-constituted buckets are
    the caller's completed candles and are treated as completed —
    completeness of an individual 1m candle itself rests on the
    caller's contract (``analyze`` documents completed 1-minute
    candles as its input; the pipeline carries that as its
    ``candle_closed`` flag). Before this correction the trailing
    partial bucket was silently treated as a completed bar."""
    if tf_seconds <= 60:
        return [dict(c) for c in candles]
    buckets: Dict[int, Dict[str, Any]] = {}
    counts: Dict[int, int] = {}
    for c in candles:
        slot = (int(c["time"]) // tf_seconds) * tf_seconds
        counts[slot] = counts.get(slot, 0) + 1
        bar = buckets.get(slot)
        if bar is None:
            buckets[slot] = {"time": slot, "open": c["open"],
                             "high": c["high"], "low": c["low"],
                             "close": c["close"]}
        else:
            bar["high"] = max(bar["high"], c["high"])
            bar["low"] = min(bar["low"], c["low"])
            bar["close"] = c["close"]
    slots = sorted(buckets)
    if completed_only and slots \
            and counts[slots[-1]] < tf_seconds // 60:
        slots = slots[:-1]
    return [buckets[k] for k in slots]


# ---------------------------------------------------------------------------
# Swings — prototype pivot rule, preserved
# ---------------------------------------------------------------------------
def _detect_pivots(bars: Sequence[Dict[str, Any]], n: int,
                   ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Confirmed pivots only. Returns (swing_highs, swing_lows), each a list
    of {"time", "price", "bar_index", "confirmed": True}."""
    highs: List[Dict[str, Any]] = []
    lows: List[Dict[str, Any]] = []
    for i in range(n, len(bars) - n):
        b = bars[i]
        left = bars[i - n:i]
        right = bars[i + 1:i + n + 1]
        if all(b["high"] > x["high"] for x in left + right):
            highs.append({"time": b["time"], "price": b["high"],
                          "bar_index": i, "confirmed": True})
        if all(b["low"] < x["low"] for x in left + right):
            lows.append({"time": b["time"], "price": b["low"],
                         "bar_index": i, "confirmed": True})
    return highs, lows


def _developing_pivots(bars: Sequence[Dict[str, Any]], n: int,
                       ) -> Dict[str, Optional[Dict[str, Any]]]:
    """Unconfirmed pivot candidates in the last n bars: a bar that is a
    strict extreme against the n bars before it and every bar after it so
    far. Reported only inside market_structure['developing'] — never in the
    confirmed swing lists."""
    out: Dict[str, Optional[Dict[str, Any]]] = {"swing_high": None,
                                                "swing_low": None}
    start = max(n, len(bars) - n)
    for i in range(start, len(bars)):
        b = bars[i]
        left = bars[i - n:i]
        right = bars[i + 1:]
        if left and all(b["high"] > x["high"] for x in left) and \
                all(b["high"] > x["high"] for x in right):
            cand = {"time": b["time"], "price": b["high"], "bar_index": i,
                    "confirmed": False}
            if out["swing_high"] is None or \
                    cand["price"] > out["swing_high"]["price"]:
                out["swing_high"] = cand
        if left and all(b["low"] < x["low"] for x in left) and \
                all(b["low"] < x["low"] for x in right):
            cand = {"time": b["time"], "price": b["low"], "bar_index": i,
                    "confirmed": False}
            if out["swing_low"] is None or \
                    cand["price"] < out["swing_low"]["price"]:
                out["swing_low"] = cand
    return out


# ---------------------------------------------------------------------------
# Structure helpers
# ---------------------------------------------------------------------------
def _last_comparison(prices: Sequence[float]) -> Optional[str]:
    """Compare the last two pivot prices: 'UP' / 'DOWN' / 'FLAT' / None."""
    if len(prices) < 2:
        return None
    if prices[-1] > prices[-2]:
        return "UP"
    if prices[-1] < prices[-2]:
        return "DOWN"
    return "FLAT"


def _sequence_label(highs_cmp: Optional[str],
                    lows_cmp: Optional[str]) -> str:
    """'HH/HL'-style summary from the last high/low comparisons."""
    h = {"UP": "HH", "DOWN": "LH", "FLAT": "EH"}.get(highs_cmp or "", "--")
    l = {"UP": "HL", "DOWN": "LL", "FLAT": "EL"}.get(lows_cmp or "", "--")
    return f"{h}/{l}"


def _bias_from_comparisons(highs_cmp: Optional[str],
                           lows_cmp: Optional[str]) -> str:
    """BULLISH / BEARISH / NEUTRAL / UNDEFINED from pivot comparisons."""
    score = {"UP": 1, "DOWN": -1, "FLAT": 0}
    parts = [score[c] for c in (highs_cmp, lows_cmp) if c is not None]
    if not parts:
        return "UNDEFINED"
    if len(parts) == 1:
        if parts[0] > 0:
            return "BULLISH"
        if parts[0] < 0:
            return "BEARISH"
        return "NEUTRAL"
    total = sum(parts)
    if total == 2:
        return "BULLISH"
    if total == -2:
        return "BEARISH"
    return "NEUTRAL"


def _tf_assessment(bars: Sequence[Dict[str, Any]], n: int) -> Dict[str, Any]:
    highs, lows = _detect_pivots(bars, n)
    h_cmp = _last_comparison([s["price"] for s in highs])
    l_cmp = _last_comparison([s["price"] for s in lows])
    bias = _bias_from_comparisons(h_cmp, l_cmp)
    if not highs and not lows:
        structure = "NO_CONFIRMED_PIVOTS"
    elif h_cmp is None or l_cmp is None:
        structure = "PARTIAL_PIVOTS"
    else:
        structure = _sequence_label(h_cmp, l_cmp)
    note = (f"{len(bars)} bars, {len(highs)} confirmed swing highs, "
            f"{len(lows)} confirmed swing lows; bias from the last "
            f"confirmed pivot comparisons.")
    return {"bias": bias, "structure": structure, "note": note}


# ---------------------------------------------------------------------------
# Range — prototype touch/break walk, extended with BROKEN / failed breakout
# ---------------------------------------------------------------------------
def _touches_and_break(bars: Sequence[Dict[str, Any]],
                       pivot: Dict[str, Any], kind: str,
                       tolerance: float,
                       ) -> Tuple[List[int], Optional[int]]:
    """Prototype walk. Returns (touch_indices, first_break_index).

    The pivot bar is touch #1. A later bar touches if it comes within
    ``tolerance`` of the boundary without closing beyond it. A close beyond
    the boundary is a break and ends the walk."""
    touches = [pivot["bar_index"]]
    break_index: Optional[int] = None
    boundary = pivot["price"]
    for j in range(pivot["bar_index"] + 1, len(bars)):
        b = bars[j]
        if kind == "HIGH":
            if b["close"] > boundary:
                break_index = j
                break
            if b["high"] >= boundary - tolerance:
                touches.append(j)
        else:
            if b["close"] < boundary:
                break_index = j
                break
            if b["low"] <= boundary + tolerance:
                touches.append(j)
    return touches, break_index


def _assess_range(bars: Sequence[Dict[str, Any]],
                  highs: List[Dict[str, Any]], lows: List[Dict[str, Any]],
                  cfg: Dict[str, Any]) -> Dict[str, Any]:
    n = cfg["pivot_n"]
    tolerance = cfg["touch_tolerance"]
    min_touches = cfg["min_touches"]
    empty_evidence: Dict[str, Any] = {
        "pivot_n": n, "min_touches_per_side": min_touches,
        "touch_tolerance_points": tolerance,
    }
    if not highs or not lows:
        return {"state": "NONE", "high": None, "low": None,
                "touches_high": 0, "touches_low": 0,
                "evidence": {**empty_evidence,
                             "reason": "NO_SWING_PAIR"}}
    sh, sl = highs[-1], lows[-1]
    if sh["price"] <= sl["price"]:
        return {"state": "NONE", "high": None, "low": None,
                "touches_high": 0, "touches_low": 0,
                "evidence": {**empty_evidence,
                             "reason": "SWING_HIGH_NOT_ABOVE_SWING_LOW"}}

    h_touches, h_break = _touches_and_break(bars, sh, "HIGH", tolerance)
    l_touches, l_break = _touches_and_break(bars, sl, "LOW", tolerance)

    # The pair coexists only until the first break of either side.
    breaks = [b for b in (h_break, l_break) if b is not None]
    first_break = min(breaks) if breaks else None
    horizon = first_break if first_break is not None else len(bars)
    h_pre = [t for t in h_touches if t < horizon]
    l_pre = [t for t in l_touches if t < horizon]
    established = len(h_pre) >= min_touches and len(l_pre) >= min_touches

    evidence: Dict[str, Any] = {
        **empty_evidence,
        "swing_high": dict(sh),
        "swing_low": dict(sl),
        "high_touch_bar_times": [bars[t]["time"] for t in h_pre],
        "low_touch_bar_times": [bars[t]["time"] for t in l_pre],
        "established_at_bar_time": None,
        "break": None,
        "failed_breakout": False,
    }
    result: Dict[str, Any] = {
        "high": sh["price"], "low": sl["price"],
        "touches_high": len(h_pre), "touches_low": len(l_pre),
        "evidence": evidence,
    }

    if not established:
        if first_break is not None:
            evidence["reason"] = "BROKEN_BEFORE_ESTABLISHMENT"
            evidence["break"] = _break_record(bars, first_break, h_break,
                                              sh, sl)
            result["state"] = "NONE"
            result["high"] = None
            result["low"] = None
            result["touches_high"] = len(h_pre)
            result["touches_low"] = len(l_pre)
        else:
            evidence["reason"] = "AWAITING_TOUCHES"
            result["state"] = "DEVELOPING"
        return result

    established_at = max(h_pre[min_touches - 1], l_pre[min_touches - 1])
    evidence["established_at_bar_time"] = bars[established_at]["time"]

    if first_break is None:
        evidence["reason"] = "ESTABLISHED_NO_BREAK"
        result["state"] = "ACTIVE"
        return result

    # Established, then broken: the range can never remain ACTIVE.
    evidence["break"] = _break_record(bars, first_break, h_break, sh, sl)
    break_bar = bars[first_break]
    broke_high = break_bar["close"] > sh["price"]
    # Failed breakout: a later bar closes back inside the range.
    returned = False
    for j in range(first_break + 1, len(bars)):
        c = bars[j]["close"]
        if broke_high and c <= sh["price"]:
            returned = True
            break
        if not broke_high and c >= sl["price"]:
            returned = True
            break
    if returned:
        evidence["failed_breakout"] = True
        evidence["reason"] = "FAILED_BREAKOUT_PRICE_RETURNED_INSIDE"
        result["state"] = "BROKEN"
    else:
        evidence["reason"] = "ESTABLISHED_THEN_BROKEN"
        result["state"] = "INVALIDATED"
    return result


def _break_record(bars: Sequence[Dict[str, Any]], break_index: int,
                  h_break: Optional[int], sh: Dict[str, Any],
                  sl: Dict[str, Any]) -> Dict[str, Any]:
    bar = bars[break_index]
    if h_break is not None and break_index == h_break:
        direction = "ABOVE"
        boundary = sh["price"]
    else:
        direction = "BELOW"
        boundary = sl["price"]
    return {"time": bar["time"], "bar_index": break_index,
            "break_direction": direction, "boundary": boundary,
            "close": bar["close"]}


# ---------------------------------------------------------------------------
# VWAP — context only (backend convention: typical price x (volume or 1);
# the input carries no volume, so each 1m candle weighs 1)
# ---------------------------------------------------------------------------
def _vwap_context(candles: Sequence[Dict[str, Any]],
                  range_info: Dict[str, Any]) -> Dict[str, Any]:
    if not candles:
        return {"vwap": None, "position": None, "distance_points": None,
                "alignment": "NEUTRAL"}
    total = 0.0
    for c in candles:
        total += (c["high"] + c["low"] + c["close"]) / 3.0
    vwap = total / len(candles)
    last_close = candles[-1]["close"]
    distance = round(last_close - vwap, 4)
    r_high, r_low = range_info.get("high"), range_info.get("low")
    if r_high is None or r_low is None:
        return {"vwap": round(vwap, 4), "position": None,
                "distance_points": distance, "alignment": "NEUTRAL"}
    if vwap > r_high:
        position = "ABOVE"
    elif vwap < r_low:
        position = "BELOW"
    else:
        position = "INSIDE"
    # Alignment is a context label only: session VWAP stretched outside an
    # established range conflicts with the range read; inside is neutral.
    # This label is never read by the confidence or recommendation logic.
    alignment = "NEUTRAL"
    if range_info.get("state") == "ACTIVE" and position in ("ABOVE", "BELOW"):
        alignment = "CONFLICTS"
    return {"vwap": round(vwap, 4), "position": position,
            "distance_points": distance, "alignment": alignment}


# ---------------------------------------------------------------------------
# Confidence — documented deterministic formula (see module docstring).
# VWAP is deliberately not an input: it can never move the score.
# ---------------------------------------------------------------------------
def _confidence(data_quality_status: str, range_info: Dict[str, Any],
                structure_confirmed: bool, any_pivot: bool,
                directional_context: str,
                cfg: Dict[str, Any]) -> Dict[str, Any]:
    dq = {"OK": 20, "INSUFFICIENT": 5}.get(data_quality_status, 0)
    state = range_info["state"]
    rng = {"ACTIVE": 30, "DEVELOPING": 12}.get(state, 0)
    touch = 0
    if state in ("ACTIVE", "DEVELOPING"):
        weaker = min(range_info["touches_high"], range_info["touches_low"])
        touch = 5 * min(weaker, 4)
    structure = 15 if structure_confirmed else (7 if any_pivot else 0)
    mtf = {"BULLISH": 15, "BEARISH": 15, "NEUTRAL": 8,
           "CONFLICTING": 0}[directional_context]
    score = dq + rng + touch + structure + mtf
    calculation = (
        f"score = data_quality {dq} (OK=20, INSUFFICIENT=5, else 0) "
        f"+ range {rng} (ACTIVE=30, DEVELOPING=12, else 0) "
        f"+ touches {touch} (5 x min(touches per side, 4) when a range "
        f"pair is ACTIVE/DEVELOPING, else 0) "
        f"+ structure {structure} (confirmed=15, any pivot=7, else 0) "
        f"+ mtf_agreement {mtf} (directional BULLISH/BEARISH=15, "
        f"NEUTRAL=8, CONFLICTING=0) = {score}. "
        f"VWAP contributes 0 by design (context only). "
        f"PROPOSE_FOR_REVIEW requires score >= {cfg['propose_threshold']}.")
    return {"score": int(score), "calculation": calculation}


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def analyze(candles_1m: Any, now_ts: Optional[int] = None,
            instrument: str = "MNQ",
            config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Assess market structure from completed 1-minute candles.

    ``candles_1m``: list of {"time", "open", "high", "low", "close"} dicts,
    ascending by time. Returns the fixed-contract dict documented in the
    package README. Pure, deterministic, no I/O, no order capability.

    Candle-completion contract (§2B): the input is completed 1-minute
    candles (the caller's contract). Aggregation enforces the part of
    that contract the data itself can prove: a trailing 5m/15m bucket
    built from fewer 1-minute candles than its full slot is a
    still-forming bar and is excluded from every swing / touch /
    break assessment (counted in
    ``data_quality["incomplete_trailing_bars_excluded"]`` for the 15m
    series). A fully-constituted final bucket is treated as completed,
    as supplied.
    """
    cfg = _resolve_config(config)
    n = cfg["pivot_n"]

    raw_count = len(candles_1m) if isinstance(candles_1m, (list, tuple)) else 0

    # ---- data quality -----------------------------------------------------
    if raw_count == 0:
        dq_status, dq_detail = "MISSING", "no candles supplied"
        candles: List[Dict[str, Any]] = []
        malformed = False
    else:
        cleaned, detail = _validate_candles(candles_1m)
        if cleaned is None:
            dq_status, dq_detail = "MALFORMED", str(detail)
            candles = []
            malformed = True
        else:
            candles = cleaned
            malformed = False
            dq_status, dq_detail = "OK", "candles well-formed"
    last_time: Optional[int] = candles[-1]["time"] if candles else None

    bars15: List[Dict[str, Any]] = []
    if candles and not malformed:
        if now_ts is not None:
            age = float(now_ts) - (float(last_time) + 60.0)
            if age > cfg["staleness_seconds"]:
                dq_status = "STALE"
                dq_detail = (f"last candle ended {int(age)}s before now_ts, "
                             f"beyond staleness_seconds="
                             f"{int(cfg['staleness_seconds'])}")
        bars15 = _aggregate(candles, TF_SECONDS["15m"])
        if dq_status == "OK" and len(bars15) < 2 * n + 1:
            dq_status = "INSUFFICIENT"
            dq_detail = (f"only {len(bars15)} complete 15m bars; "
                         f"{2 * n + 1} needed to confirm one pivot")

    excluded_incomplete_15m = 0
    if candles and not malformed:
        excluded_incomplete_15m = len(_aggregate(
            candles, TF_SECONDS["15m"], completed_only=False)) \
            - len(bars15)
    data_quality = {"status": dq_status, "detail": dq_detail,
                    "candle_count": raw_count, "last_candle_time": last_time,
                    "incomplete_trailing_bars_excluded":
                        excluded_incomplete_15m}
    timestamp = int(now_ts) if now_ts is not None else (last_time or 0)

    # ---- swings & structure (15m, prototype rules) ------------------------
    swing_highs: List[Dict[str, Any]] = []
    swing_lows: List[Dict[str, Any]] = []
    developing: Dict[str, Optional[Dict[str, Any]]] = {"swing_high": None,
                                                       "swing_low": None}
    if bars15:
        swing_highs, swing_lows = _detect_pivots(bars15, n)
        developing = _developing_pivots(bars15, n)
    h_cmp = _last_comparison([s["price"] for s in swing_highs])
    l_cmp = _last_comparison([s["price"] for s in swing_lows])
    structure_confirmed = len(swing_highs) >= 2 and len(swing_lows) >= 2

    # ---- range -------------------------------------------------------------
    if bars15 and dq_status in ("OK", "INSUFFICIENT"):
        range_info = _assess_range(bars15, swing_highs, swing_lows, cfg)
    else:
        range_info = {"state": "NONE", "high": None, "low": None,
                      "touches_high": 0, "touches_low": 0,
                      "evidence": {"pivot_n": n,
                                   "min_touches_per_side":
                                       cfg["min_touches"],
                                   "touch_tolerance_points":
                                       cfg["touch_tolerance"],
                                   "reason": f"DATA_{dq_status}"}}

    # ---- market structure label -------------------------------------------
    if range_info["state"] == "ACTIVE":
        ms_label = "RANGE"
    elif h_cmp == "UP" and l_cmp == "UP":
        ms_label = "UPTREND"
    elif h_cmp == "DOWN" and l_cmp == "DOWN":
        ms_label = "DOWNTREND"
    elif swing_highs or swing_lows:
        ms_label = "CONSOLIDATION"
    else:
        ms_label = "UNDEFINED"
    market_structure = {
        "label": ms_label,
        "sequence": _sequence_label(h_cmp, l_cmp),
        "confirmed": bool(structure_confirmed),
        "developing": developing,
    }

    # ---- timeframe assessments --------------------------------------------
    tf_assessments: Dict[str, Any] = {}
    for tf_name in ("15m", "5m", "1m"):
        tf_bars = _aggregate(candles, TF_SECONDS[tf_name]) if candles else []
        tf_assessments[tf_name] = _tf_assessment(tf_bars, n)

    biases = [tf_assessments[tf]["bias"] for tf in ("15m", "5m", "1m")]
    informative = [b for b in biases if b != "UNDEFINED"]
    if "BULLISH" in informative and "BEARISH" in informative:
        directional_context = "CONFLICTING"
    elif "BULLISH" in informative:
        directional_context = "BULLISH"
    elif "BEARISH" in informative:
        directional_context = "BEARISH"
    else:
        directional_context = "NEUTRAL"

    # ---- VWAP context (never read by confidence / recommendation) ---------
    vwap_context = _vwap_context(candles, range_info)

    # ---- confidence ---------------------------------------------------------
    confidence = _confidence(dq_status, range_info, structure_confirmed,
                             bool(swing_highs or swing_lows),
                             directional_context, cfg)

    # ---- reasons ------------------------------------------------------------
    reasons_for: List[str] = []
    reasons_against: List[str] = []
    if dq_status == "OK":
        reasons_for.append("data quality OK")
    else:
        reasons_against.append(f"data quality {dq_status}: {dq_detail}")
    if range_info["state"] == "ACTIVE":
        reasons_for.append(
            f"range ACTIVE between {range_info['low']} and "
            f"{range_info['high']} with {range_info['touches_high']} high "
            f"touches and {range_info['touches_low']} low touches")
    elif range_info["state"] == "DEVELOPING":
        reasons_against.append(
            f"range DEVELOPING: touches high={range_info['touches_high']} "
            f"low={range_info['touches_low']}, needs "
            f"{cfg['min_touches']} per side")
    elif range_info["state"] in ("BROKEN", "INVALIDATED"):
        reasons_against.append(
            f"range {range_info['state']}: a bar closed beyond a boundary")
        if range_info["evidence"].get("failed_breakout"):
            reasons_against.append(
                "failed breakout recorded: price closed back inside the "
                "former range after breaking it")
    if structure_confirmed:
        reasons_for.append(
            f"market structure confirmed ({market_structure['sequence']})")
    if directional_context in ("BULLISH", "BEARISH"):
        reasons_for.append(
            f"timeframes agree directionally ({directional_context})")
    elif directional_context == "CONFLICTING":
        reasons_against.append(
            "timeframes disagree: directional context CONFLICTING")
    if vwap_context["alignment"] == "CONFLICTS":
        reasons_against.append(
            "context note: session VWAP sits outside the active range "
            "(context only — this does not change the recommendation)")

    # ---- invalidating conditions -------------------------------------------
    invalidating: List[str] = []
    if range_info["state"] in ("ACTIVE", "DEVELOPING") \
            and range_info["high"] is not None:
        invalidating.append(
            f"a 15m close above {range_info['high']} invalidates the "
            f"range high")
        invalidating.append(
            f"a 15m close below {range_info['low']} invalidates the "
            f"range low")
    if range_info["state"] in ("BROKEN", "INVALIDATED"):
        invalidating.append(
            "the former range is already invalidated by a close beyond a "
            "boundary; a new swing pair must form before any new proposal")
    invalidating.append(
        "data becoming stale, malformed, or missing invalidates this "
        "assessment")
    if directional_context == "CONFLICTING":
        invalidating.append(
            "timeframe disagreement must resolve before any proposal")

    # ---- recommendation -------------------------------------------------------
    if dq_status in ("MISSING", "MALFORMED", "STALE"):
        recommendation = "WAIT"
    elif dq_status == "INSUFFICIENT":
        recommendation = "OBSERVE"
    elif range_info["state"] == "ACTIVE" \
            and confidence["score"] >= cfg["propose_threshold"] \
            and directional_context != "CONFLICTING":
        recommendation = "PROPOSE_FOR_REVIEW"
    elif range_info["state"] in ("ACTIVE", "DEVELOPING", "BROKEN",
                                 "INVALIDATED"):
        recommendation = "WAIT"
    else:
        recommendation = "OBSERVE"

    analyst_status = {"OK": "OPERATIONAL", "INSUFFICIENT": "LIMITED",
                      "MISSING": "NO_DATA", "STALE": "STALE_DATA",
                      "MALFORMED": "BAD_DATA"}[dq_status]

    return {
        "timestamp": timestamp,
        "instrument": instrument,
        "data_quality": data_quality,
        "market_structure": market_structure,
        "swing_highs": swing_highs,
        "swing_lows": swing_lows,
        "range": range_info,
        "vwap_context": vwap_context,
        "tf_assessments": tf_assessments,
        "directional_context": directional_context,
        "confidence": confidence,
        "reasons_for": reasons_for,
        "reasons_against": reasons_against,
        "invalidating_conditions": invalidating,
        "analyst_status": analyst_status,
        "recommendation": recommendation,
    }
