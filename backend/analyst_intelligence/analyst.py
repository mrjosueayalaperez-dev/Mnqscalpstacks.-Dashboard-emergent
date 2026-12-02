"""M&Q AI Intelligence Analyst — market-structure intelligence service.

Master Build Directive, Dec 2, 2026. The Analyst is an INTELLIGENCE
component only. It never creates orders, never sizes positions, never
authorizes a trade, and never approves its own output. Its recommendation
is exactly one of OBSERVE / WAIT / PROPOSE_FOR_REVIEW.

Deterministic, stdlib-only, no network, no secrets, no broker path.
Extends the Dec 2 offline prototype (range_detection.py, integrated
verbatim) with: multi-timeframe bars (15m/5m/1m), market-structure
classification (HH/HL, LH/LL, consolidation), breakout / failed-breakout /
invalidation tracking, VWAP context from OHLC bars, data-quality gating,
and a documented evidence score.

Confirmed structure uses COMPLETED bars only. The final bar of each
timeframe series is treated as developing and excluded from confirmed
structure; it is reported separately as `developing`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from .range_detection import (Bar, Swing, detect_swings, propose_range,
                              session_vwap, vwap_position)

TF_SECONDS = {"1m": 60, "5m": 300, "15m": 900}
RECOMMENDATIONS = ("OBSERVE", "WAIT", "PROPOSE_FOR_REVIEW")
STALE_AFTER_SECONDS = 300  # PROPOSED data-quality parameter, not doctrine


def build_bars(points, tf_seconds):
    """Aggregate (ts, price) or {time, price} tape points into OHLC bars."""
    ordered = sorted(
        ((int(p["time"]), float(p["price"])) if isinstance(p, dict)
         else (int(p[0]), float(p[1]))) for p in points)
    buckets: Dict[int, Bar] = {}
    for ts, price in ordered:
        slot = (ts // tf_seconds) * tf_seconds
        b = buckets.get(slot)
        if b is None:
            buckets[slot] = Bar(time=slot, open=price, high=price,
                                low=price, close=price, points=1)
        else:
            b.high = max(b.high, price)
            b.low = min(b.low, price)
            b.close = price
            b.points += 1
    return [buckets[k] for k in sorted(buckets)]


def bars_from_ohlc(rows):
    """Build Bar objects from explicit OHLC dicts (tests / recorded data)."""
    return [Bar(time=int(r["time"]), open=float(r["open"]),
                high=float(r["high"]), low=float(r["low"]),
                close=float(r["close"]),
                points=int(r.get("points", 1))) for r in rows]


def vwap_from_bars(bars):
    """VWAP over OHLC bars: cumulative typical price x points (volume
    proxy, backend convention: volume or 1; tape bars carry points)."""
    num = den = 0.0
    for b in bars:
        w = b.points or 1
        num += ((b.high + b.low + b.close) / 3.0) * w
        den += w
    return (num / den) if den else None


def classify_structure(swings):
    """Classify structure from the confirmed swing sequence.

    Returns one of: UPTREND (HH+HL), DOWNTREND (LH+LL), RANGE
    (mixed/equal extremes), INSUFFICIENT.
    """
    highs = [s for s in swings if s.kind == "HIGH"]
    lows = [s for s in swings if s.kind == "LOW"]
    if len(highs) < 2 or len(lows) < 2:
        return "INSUFFICIENT"
    hh = highs[-1].price > highs[-2].price
    hl = lows[-1].price > lows[-2].price
    lh = highs[-1].price < highs[-2].price
    ll = lows[-1].price < lows[-2].price
    if hh and hl:
        return "UPTREND"
    if lh and ll:
        return "DOWNTREND"
    return "RANGE"


def _tf_assessment(bars, tf):
    """Per-timeframe assessment on completed bars only (last bar is
    developing and excluded from confirmed structure)."""
    completed = bars[:-1] if len(bars) > 1 else []
    swings = detect_swings(completed)
    structure = classify_structure(swings)
    bias = {"UPTREND": "bullish", "DOWNTREND": "bearish",
            "RANGE": "neutral", "INSUFFICIENT": "unknown"}[structure]
    return {
        "timeframe": tf,
        "bars_total": len(bars),
        "bars_completed": len(completed),
        "structure": structure,
        "bias": bias,
        "swings": [s.as_dict() for s in swings],
        "developing_bar": bars[-1].as_dict() if bars else None,
    }


@dataclass
class Analyst:
    """Stateless analysis service. One call = one structured result."""

    instrument: str = "MNQ"
    stale_after_seconds: int = STALE_AFTER_SECONDS

    def analyze(self, points=None, *, bars_15m=None, now_ts=None,
                source_ts=None):
        """Analyze tape points (or prebuilt 15m bars).

        points: sequence of (ts, price) / {time, price} 1m tape points.
        bars_15m: optional prebuilt 15m Bar list (5m/1m then unavailable).
        now_ts / source_ts: epoch seconds for the staleness check.
        """
        reasons_for: List[str] = []
        reasons_against: List[str] = []

        if bars_15m is not None:
            b15 = list(bars_15m)
            b5 = b1 = []
            pts = []
        else:
            pts = list(points or [])
            b15 = build_bars(pts, TF_SECONDS["15m"])
            b5 = build_bars(pts, TF_SECONDS["5m"])
            b1 = build_bars(pts, TF_SECONDS["1m"])

        # ---- data quality ---------------------------------------------
        dq_issues = []
        if not b15:
            dq_issues.append("NO_DATA")
        for b in b15:
            if b.high < b.low or b.close <= 0 or b.high <= 0:
                dq_issues.append("MALFORMED_BAR")
                break
        last_ts = b15[-1].time if b15 else None
        if now_ts is not None and last_ts is not None:
            if now_ts - last_ts > self.stale_after_seconds + TF_SECONDS["15m"]:
                dq_issues.append("STALE_DATA")
        data_quality = "OK" if not dq_issues else "DEGRADED"
        if "NO_DATA" in dq_issues or "MALFORMED_BAR" in dq_issues:
            data_quality = "INSUFFICIENT"

        # ---- per-timeframe --------------------------------------------
        a15 = _tf_assessment(b15, "15m")
        a5 = _tf_assessment(b5, "5m") if b5 else None
        a1 = _tf_assessment(b1, "1m") if b1 else None

        # ---- range intelligence (prototype engine, completed 15m) -----
        completed15 = b15[:-1] if len(b15) > 1 else []
        proposal = propose_range(completed15, points=pts or None)
        range_state = "NONE"
        range_high = range_low = None
        breakout = None
        if proposal is not None:
            range_high, range_low = proposal.range_high, proposal.range_low
            if proposal.status == "INVALIDATED":
                range_state = "INVALIDATED"
                reasons_against.append(
                    "range established then broken (close beyond boundary)")
            else:
                range_state = "ACTIVE"
                reasons_for.append(
                    "two-sided range: both boundaries tested >= 2 times "
                    "with no break")
                # breakout / failed-breakout read on the developing bar
                if b15:
                    dev = b15[-1]
                    if dev.close > range_high:
                        breakout = "BREAKOUT_UP"
                        range_state = "BROKEN"
                        reasons_against.append(
                            "developing bar closed above range high")
                    elif dev.close < range_low:
                        breakout = "BREAKDOWN"
                        range_state = "BROKEN"
                        reasons_against.append(
                            "developing bar closed below range low")
                    elif dev.high > range_high or dev.low < range_low:
                        breakout = "FAILED_BREAKOUT"
                        reasons_for.append(
                            "developing bar probed beyond a boundary and "
                            "closed back inside (failed breakout)")
        else:
            probe = propose_range(completed15, points=None)
            range_state = "DEVELOPING" if a15["structure"] == "RANGE" \
                else "NONE"
            if probe is None:
                reasons_against.append(
                    "no two-sided confirmed range (one-sided or "
                    "unconfirmed boundaries are rejected)")

        # ---- VWAP context (never a veto, never an authorization) ------
        vwap = vwap_from_bars(completed15) if completed15 else \
            session_vwap(pts)
        vpos = vwap_position(vwap, range_low, range_high) \
            if (vwap is not None and range_high is not None) else None
        last_close = b15[-1].close if b15 else None
        vwap_ctx = {
            "vwap": vwap,
            "position_vs_range": vpos,
            "price_vs_vwap": (None if (vwap is None or last_close is None)
                              else ("ABOVE" if last_close > vwap
                                    else "BELOW" if last_close < vwap
                                    else "AT")),
            "distance_points": (None if (vwap is None or last_close is None)
                                else round(last_close - vwap, 2)),
            "role": "CONTEXT_ONLY",
        }

        # ---- directional context + agreement ---------------------------
        biases = [a["bias"] for a in (a15, a5, a1)
                  if a and a["bias"] != "unknown"]
        if biases and all(b == biases[0] for b in biases) \
                and biases[0] != "neutral":
            directional = biases[0]
            agreement = "AGREE"
        elif "bullish" in biases and "bearish" in biases:
            directional = "conflicting"
            agreement = "CONFLICT"
            reasons_against.append("timeframes disagree on direction")
        elif biases:
            directional = biases[0] if biases[0] != "neutral" else "neutral"
            agreement = "PARTIAL"
        else:
            directional = "neutral"
            agreement = "UNKNOWN"

        # ---- evidence score (documented calculation) -------------------
        # score = 0.40*range_evidence + 0.30*structure_evidence
        #       + 0.20*timeframe_agreement + 0.10*data_quality
        # each component in [0,1]; see REVIEW package for the full spec.
        if proposal is not None and proposal.status == "PROPOSED":
            ev = proposal.evidence
            touches = (len(ev["high_touch_bar_times"])
                       + len(ev["low_touch_bar_times"]))
            range_ev = min(1.0, touches / 6.0)
        else:
            range_ev = 0.0
        n_swings = len(a15["swings"])
        struct_ev = min(1.0, n_swings / 4.0) \
            if a15["structure"] != "INSUFFICIENT" else 0.0
        agree_ev = {"AGREE": 1.0, "PARTIAL": 0.5, "CONFLICT": 0.0,
                    "UNKNOWN": 0.0}[agreement]
        dq_ev = {"OK": 1.0, "DEGRADED": 0.4, "INSUFFICIENT": 0.0}[data_quality]
        score = round(0.40 * range_ev + 0.30 * struct_ev
                      + 0.20 * agree_ev + 0.10 * dq_ev, 3)

        # ---- recommendation --------------------------------------------
        if data_quality == "INSUFFICIENT":
            recommendation = "WAIT"
            status = "DATA_INSUFFICIENT"
        elif data_quality == "DEGRADED":
            recommendation = "WAIT"
            status = "DATA_DEGRADED"
        elif range_state == "ACTIVE" and score >= 0.5:
            recommendation = "PROPOSE_FOR_REVIEW"
            status = "RANGE_PROPOSED"
        elif range_state in ("BROKEN", "INVALIDATED"):
            recommendation = "OBSERVE"
            status = "RANGE_NOT_ACTIVE"
        else:
            recommendation = "OBSERVE"
            status = "NO_CONFIRMED_RANGE"

        invalidating = []
        if range_state == "ACTIVE":
            invalidating = [
                f"15m close above {range_high} or below {range_low}",
                "data becomes stale or malformed",
                "timeframe conflict appears on the 15m structure",
            ]

        return {
            "timestamp": now_ts,
            "instrument": self.instrument,
            "data_quality": data_quality,
            "data_quality_issues": dq_issues,
            "market_structure": a15["structure"],
            "swing_highs": [s for s in a15["swings"]
                            if s["kind"] == "HIGH"],
            "swing_lows": [s for s in a15["swings"]
                           if s["kind"] == "LOW"],
            "range_state": range_state,
            "range_high": range_high if range_state == "ACTIVE" else None,
            "range_low": range_low if range_state == "ACTIVE" else None,
            "range_evidence": (proposal.evidence if proposal else None),
            "breakout": breakout,
            "vwap_context": vwap_ctx,
            "tf_15m": a15,
            "tf_5m": a5,
            "tf_1m": a1,
            "timeframe_agreement": agreement,
            "directional_context": directional,
            "evidence_score": score,
            "evidence_components": {
                "range": round(range_ev, 3), "structure": round(struct_ev, 3),
                "agreement": agree_ev, "data_quality": dq_ev},
            "reasons_for": reasons_for,
            "reasons_against": reasons_against,
            "invalidating_conditions": invalidating,
            "analyst_status": status,
            "recommendation": recommendation,
            # Hard guarantee, asserted by tests: this service emits no
            # executable content of any kind.
            "executable_fields_present": False,
        }
