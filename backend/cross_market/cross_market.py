"""A7 Cross-Market Intelligence — family-correct comparison engine.

Pure functions over plain-dict inputs. No I/O, no imports beyond the
standard library and this package, no mutation of inputs, and no path
to the paper bridge, the signal pipeline, or any execution surface.

Governing rules implemented here, each traceable to its source:

1. **Ten-to-one family rule (founder standing rule).** A comparison
   pair must belong to one instrument family — NQ with MNQ, ES with
   MES. A cross-family pair (ES vs. MNQ and every other cross) is
   refused structurally by :class:`CrossFamilyComparisonRefused`
   before any bar is read. There is no code path around the refusal:
   ``compare_pair`` validates the pair first, always.

2. **Same timestamp (Zelator, Dec 8, 2026; SPEC §A7 evidence rule).**
   Divergence claims cite both instruments' values at the SAME
   timestamp. Bars are matched on bucket-start epoch (interface
   contract §2.2). If the requested comparison instant — or any
   overlap at all — is missing from either leg, the result is an
   UNVERIFIABLE record naming what is missing, never a comparison.

3. **Same label (Zelator, Dec 8, 2026; SPEC §A7).** A divergence
   conclusion is reliance-grade only when both legs carry the same
   ``data_label``. Mixed labels still produce a record — the SPEC
   requires the mismatch to be named at reduced confidence — but the
   record is stamped ``reliance: NOT_RELIANCE_GRADE``.

4. **Warning semantics (founder Gate 5 pattern; SPEC §A7).**
   Divergence is context that can counsel patience. Every record
   carries an explicit warning block: ``WARNING_ONLY``,
   ``auto_reject: False``, ``feeds_execution: False``. This package
   emits evidence records; nothing here can reject, gate, or trigger
   anything.

5. **News proximity (SPEC §A7).** From the approved calendar only,
   in the parsed shape of ``intelligence_layer.news_calendar``
   (``{date, time_et, name, tier, source}``). No calendar supplied
   means UNCOVERED — never CLEAR (SPEC §A7 failure rule: no approved
   coverage → news risk is unknown, not clear).

Output is one A3 evidence record (interface contract §1.1) per call:
the compared pair, both legs' values at matched timestamps, the
divergence measure, per-leg provenance, and the news-proximity state.
"""

from __future__ import annotations

import copy
from datetime import date, datetime, time as dt_time, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from . import config as cfg

ET = ZoneInfo("America/New_York")

_TIMEFRAME_SECONDS = {"1m": 60, "5m": 300, "15m": 900}


class CrossFamilyComparisonRefused(ValueError):
    """A comparison pair violates the ten-to-one family rule.

    Raised before any bar is read. Cross-family comparison (ES vs.
    MNQ and every other cross) is a category error under the
    founder's standing rule, not a weaker comparison — so it is
    refused, never computed and never downgraded into a record.
    """


# ---------------------------------------------------------------------------
# Pair validation — the structural refusal
# ---------------------------------------------------------------------------

def family_of(instrument: str) -> Optional[str]:
    """The ten-to-one family an instrument belongs to, or None."""
    for family, members in cfg.FAMILIES.items():
        if instrument in members:
            return family
    return None


def validate_pair(instrument_a: str, instrument_b: str) -> str:
    """Return the shared family of a pair, or refuse the comparison.

    Raises CrossFamilyComparisonRefused for any cross-family pair and
    for any instrument outside the family registry, and ValueError
    for an instrument paired with itself (not a comparison).
    """
    if instrument_a == instrument_b:
        raise ValueError(
            f"not a comparison pair: {instrument_a!r} against itself")
    fam_a = family_of(instrument_a)
    fam_b = family_of(instrument_b)
    if fam_a is None or fam_b is None:
        unknown = instrument_a if fam_a is None else instrument_b
        raise CrossFamilyComparisonRefused(
            f"instrument {unknown!r} is in no ten-to-one family registry "
            f"entry; comparison refused")
    if fam_a != fam_b:
        raise CrossFamilyComparisonRefused(
            f"cross-family comparison refused: {instrument_a} (family "
            f"{fam_a}) vs. {instrument_b} (family {fam_b}) — the "
            f"ten-to-one rule permits only NQ vs. MNQ or ES vs. MES, "
            f"never a cross-family pair")
    return fam_a


# ---------------------------------------------------------------------------
# Bar handling — the real feed shape (market_feed._build_bars)
# ---------------------------------------------------------------------------

def _index_bars(bars: Sequence[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    """Index feed-shaped bars by bucket-start epoch seconds.

    Feed shape: ``{time, open, high, low, close, volume}`` with
    ``time`` as epoch seconds naming the bucket START (contract §2.2).
    Bars missing a timestamp or any OHLC field are dropped — a leg
    never silently compares against a partial bar.
    """
    out: Dict[int, Dict[str, Any]] = {}
    for bar in bars or []:
        try:
            ts = int(bar["time"])
            out[ts] = {
                "time": ts,
                "open": float(bar["open"]),
                "high": float(bar["high"]),
                "low": float(bar["low"]),
                "close": float(bar["close"]),
                "volume": int(bar.get("volume") or 0),
            }
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _et(epoch_seconds: int) -> datetime:
    return datetime.fromtimestamp(epoch_seconds, ET)


def _iso_pair(dt: datetime) -> Tuple[str, str]:
    """(timestamp_et, timestamp_utc) ISO strings for one instant."""
    return (dt.isoformat(),
            dt.astimezone(timezone.utc).isoformat())


def _sign(value: float) -> int:
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


# ---------------------------------------------------------------------------
# News proximity — approved calendar only, parsed news_calendar shape
# ---------------------------------------------------------------------------

def news_proximity(decision_dt: datetime,
                   events: Optional[Sequence[Dict[str, Any]]],
                   before_minutes: int = cfg.NEWS_WINDOW_BEFORE_MINUTES,
                   after_minutes: int = cfg.NEWS_WINDOW_AFTER_MINUTES
                   ) -> Dict[str, Any]:
    """News-proximity state for one decision instant.

    ``events`` are parsed calendar events in the shape
    ``intelligence_layer.news_calendar.load_calendar`` returns
    (``date`` as a date, ``time_et`` as a time, plus ``name`` /
    ``tier`` / ``source``). ``events=None`` means no calendar was
    supplied at all → UNCOVERED (SPEC §A7 failure rule: news risk is
    unknown, never clear). An empty list is a supplied calendar with
    nothing seeded for the date → CLEAR for this instant, with the
    coverage caveat stated in the record's uncertainty by the caller.
    """
    if events is None:
        return {"state": cfg.NEWS_UNCOVERED, "event": None,
                "reason": "no approved calendar supplied to A7"}
    day = decision_dt.date()
    for ev in events:
        ev_date = ev.get("date")
        if isinstance(ev_date, str):
            ev_date = date.fromisoformat(ev_date)
        if ev_date != day:
            continue
        ev_time = ev.get("time_et")
        if isinstance(ev_time, str):
            hh, mm = str(ev_time).split(":")
            ev_time = dt_time(int(hh), int(mm))
        instant = datetime.combine(day, ev_time, tzinfo=ET)
        if (instant - timedelta(minutes=before_minutes)
                <= decision_dt <=
                instant + timedelta(minutes=after_minutes)):
            return {"state": cfg.NEWS_EVENT_WINDOW,
                    "event": {"name": ev.get("name"),
                              "tier": ev.get("tier"),
                              "time_et": instant.isoformat(),
                              "source": ev.get("source", "")},
                    "reason": "decision instant inside the event window "
                              "(+/-30m ENGINEERING_DEFAULT, mirroring "
                              "news_calendar.py)"}
    return {"state": cfg.NEWS_CLEAR, "event": None,
            "reason": "no seeded event window covers the decision instant"}


# ---------------------------------------------------------------------------
# The comparison
# ---------------------------------------------------------------------------

def compare_pair(leg_a: Dict[str, Any], leg_b: Dict[str, Any], *,
                 timeframe: str = "1m",
                 session_basis: str = "SPEC_SESSION",
                 at_epoch: Optional[int] = None,
                 news_events: Optional[Sequence[Dict[str, Any]]] = None
                 ) -> Dict[str, Any]:
    """Compare one family pair over their matched-timestamp window.

    Each leg is ``{instrument, bars, data_source, data_label}`` with
    bars in the market feed's shape. Returns one A3 evidence record.

    - Cross-family pairs raise CrossFamilyComparisonRefused (never a
      record, never a comparison).
    - ``at_epoch``, when given, is the comparison instant: both legs
      must carry a bar starting there, or the record is UNVERIFIABLE
      naming the missing leg. Without it, the window is the full
      overlap of the two legs; zero overlap is likewise UNVERIFIABLE.
    - The divergence measure is direction-based (config: no
      founder-approved magnitude threshold exists to apply).
    """
    inst_a = str(leg_a.get("instrument", ""))
    inst_b = str(leg_b.get("instrument", ""))
    family = validate_pair(inst_a, inst_b)  # refusal happens here, first

    bars_a = _index_bars(leg_a.get("bars") or [])
    bars_b = _index_bars(leg_b.get("bars") or [])
    label_a = str(leg_a.get("data_label", ""))
    label_b = str(leg_b.get("data_label", ""))
    tf_seconds = _TIMEFRAME_SECONDS.get(timeframe, 60)

    matched = sorted(set(bars_a) & set(bars_b))
    unverifiable_reason: Optional[str] = None
    if at_epoch is not None:
        missing = []
        if at_epoch not in bars_a:
            missing.append(inst_a)
        if at_epoch not in bars_b:
            missing.append(inst_b)
        if missing:
            unverifiable_reason = (
                f"TIMESTAMP_MISMATCH: no bar starting at the comparison "
                f"instant in leg(s): {', '.join(missing)}")
        else:
            matched = [t for t in matched if t <= at_epoch]
    if unverifiable_reason is None and not matched:
        unverifiable_reason = (
            "NO_MATCHED_TIMESTAMPS: the two legs share no bucket-start "
            "timestamp; a divergence claim requires both instruments' "
            "values at the same timestamp (SPEC §A7)")

    # The decision instant: close of the last matched bar, or — for an
    # unverifiable record — the requested instant / now-independent
    # fallback of the latest bar either leg carries.
    if matched:
        decision_dt = _et(matched[-1] + tf_seconds)
    elif at_epoch is not None:
        decision_dt = _et(at_epoch + tf_seconds)
    elif bars_a or bars_b:
        decision_dt = _et(max(list(bars_a) + list(bars_b)) + tf_seconds)
    else:
        decision_dt = _et(0)

    news = news_proximity(decision_dt, news_events)

    label_match = label_a == label_b and label_a in cfg.VALID_DATA_LABELS
    if unverifiable_reason is not None:
        classification = cfg.CLASSIFICATION_UNVERIFIABLE
        confidence = 0.0
        confidence_basis = "no comparison was made; nothing to rely on"
        observation: Dict[str, Any] = {
            "verdict": cfg.CLASSIFICATION_UNVERIFIABLE,
            "reason": unverifiable_reason,
        }
        evidence_refs: List[Dict[str, Any]] = []
        warning_active = False
    else:
        first, last = matched[0], matched[-1]
        move_a = bars_a[last]["close"] - bars_a[first]["open"]
        move_b = bars_b[last]["close"] - bars_b[first]["open"]
        spread = bars_a[last]["close"] - bars_b[last]["close"]
        sign_a, sign_b = _sign(move_a), _sign(move_b)
        if sign_a == sign_b:
            classification = cfg.DIVERGENCE_ALIGNED
        elif sign_a == 0 or sign_b == 0:
            classification = cfg.DIVERGENCE_ONE_SIDED
        else:
            classification = cfg.DIVERGENCE_DIVERGENT
        if label_match:
            confidence = cfg.CONFIDENCE_SAME_LABEL[label_a]
            confidence_basis = (
                f"same-timestamp, same-label ({label_a}) family "
                f"comparison over {len(matched)} matched bar(s)")
        else:
            confidence = cfg.CONFIDENCE_MIXED_LABEL
            confidence_basis = (
                f"mixed data labels ({label_a} vs. {label_b}): reported "
                f"at reduced confidence with the mismatch named "
                f"(SPEC §A7); not reliance-grade")
        observation = {
            "pair": f"{inst_a}/{inst_b}",
            "family": family,
            "matched_bars": len(matched),
            "window": {
                "first_bar_start_et": _et(first).isoformat(),
                "last_bar_start_et": _et(last).isoformat(),
            },
            "legs": {
                inst_a: {"open_first": bars_a[first]["open"],
                         "close_last": bars_a[last]["close"],
                         "window_move_points": move_a},
                inst_b: {"open_first": bars_b[first]["open"],
                         "close_last": bars_b[last]["close"],
                         "window_move_points": move_b},
            },
            "spread_points_at_last_matched": spread,
            "divergence_state": classification,
        }
        evidence_refs = [
            {"instrument": inst_a, "bar_start_et": _et(last).isoformat(),
             "timeframe": timeframe, "close": bars_a[last]["close"]},
            {"instrument": inst_b, "bar_start_et": _et(last).isoformat(),
             "timeframe": timeframe, "close": bars_b[last]["close"]},
        ]
        warning_active = classification == cfg.DIVERGENCE_DIVERGENT

    ts_et, ts_utc = _iso_pair(decision_dt)
    uncertainty_bits = [
        "A7 is context only: this record can counsel patience or lower "
        "confidence; it is never a trigger (SPEC §A7).",
    ]
    if not label_match and unverifiable_reason is None:
        uncertainty_bits.append(
            f"data_label mismatch between legs: {inst_a}={label_a}, "
            f"{inst_b}={label_b} — comparison is NOT reliance-grade.")
    if news["state"] == cfg.NEWS_UNCOVERED:
        uncertainty_bits.append(
            "news coverage UNCOVERED: news risk is unknown, not clear "
            "(SPEC §A7).")
    if leg_a.get("data_source") != leg_b.get("data_source"):
        uncertainty_bits.append(
            "legs come from different named sources: "
            f"{leg_a.get('data_source')} vs. {leg_b.get('data_source')}.")

    record: Dict[str, Any] = {
        "agent_id": cfg.ENGINE_ID,
        "timestamp_et": ts_et,
        "timestamp_utc": ts_utc,
        "instrument": f"{inst_a}/{inst_b}",
        "timeframe": timeframe,
        "data_source": (leg_a.get("data_source")
                        if leg_a.get("data_source") == leg_b.get("data_source")
                        else f"{leg_a.get('data_source')} | "
                             f"{leg_b.get('data_source')}"),
        "data_label": label_a if label_a == label_b else "MIXED",
        "observation": observation,
        "classification": classification,
        "evidence_refs": evidence_refs,
        "confidence": confidence,
        "confidence_basis": confidence_basis,
        "uncertainty": " ".join(uncertainty_bits),
        "disagreements": [],
        "status_rung": "BUILT",
        "provenance": {
            "source_feed": {
                inst_a: {"data_source": leg_a.get("data_source"),
                         "data_label": label_a},
                inst_b: {"data_source": leg_b.get("data_source"),
                         "data_label": label_b},
            },
            "engine_version": cfg.ENGINE_VERSION,
            "session_basis": session_basis,
            "label_match": label_match,
            "reliance": ("RELIANCE_GRADE" if label_match
                         and unverifiable_reason is None
                         else "NOT_RELIANCE_GRADE"),
        },
        "news_proximity": news,
        "warning": {
            "semantics": "WARNING_ONLY",
            "active": warning_active,
            "auto_reject": False,
            "feeds_execution": False,
            "note": "Divergence is a warning requiring extra "
                    "confirmation, never an auto-rejection and never "
                    "a trade trigger (founder Gate 5 pattern; SPEC §A7).",
        },
    }
    return copy.deepcopy(record)
