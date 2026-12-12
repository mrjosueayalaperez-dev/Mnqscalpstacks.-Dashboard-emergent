"""MNQ Intelligence Agent A2 — Market Data Intelligence.

A pure, read-only observer of the feed and receiver state.
``evaluate_cycle`` consumes ONE snapshot of plain dicts shaped exactly
like the deployed surfaces it judges:

- ``snapshot["feed"]`` — the dashboard feed's state, mirroring
  ``market_feed``: ``bars`` (the ``_minute_bars`` shape: ``{time``
  epoch seconds, ``open, high, low, close, volume}`` — Yahoo NQ=F,
  delayed ~10 minutes, E-mini volume), ``bars_fetched_at`` (epoch of
  the last successful fetch that set the cache, or None), and ``tick``
  (the ``get_last()`` snapshot shape: ``{price, source, stale,
  fetched_at, market_state, ...}``) or None.
- ``snapshot["candles"]`` — the ``GET /api/operator/candles``
  response shape (``{last_bar_time, stale, source, candles}``), or
  None. Used only as a cross-check surface: disagreements between the
  surface's own stale flag and A2's measured delay are recorded in
  the verdict record's ``disagreements``, never resolved silently.
- ``snapshot["receiver"]`` — the ``GET /api/signals/receiver-status``
  response shape (``{receiver_live, last_inbound{ts, ok, ...},
  last_success, last_failure, never_received}``), or None.
- ``snapshot["now"]`` — the evaluation instant (aware datetime or
  epoch seconds). A2 never reads a wall clock: replayed incidents
  evaluate exactly as recorded.
- ``snapshot["instrument"]`` — optional; defaults to "MNQ".

It returns A3 evidence records (eight-agent spec §A3 envelope) and
nothing else. It performs no I/O, mutates no input, and imports
nothing outside the Python standard library — structurally, there is
no path from this module to an order, a bridge write, or a trade
permission. A2 judges the data, never the market (spec §A2): no
price analysis, no pattern claims, no market interpretation.

Classifications (spec §A2 output taxonomy):
FRESH | DELAYED-WITHIN-TOLERANCE | STALE | GAP | SOURCE-DOWN, plus
UNVERIFIABLE for a mandated check whose inputs do not exist — filed
at confidence 0.0 with the reason (spec cap for unmeasurable sources
is 0.50). The TradingView (CME) leg is always UNVERIFIABLE from this
backend: no machine-readable TradingView feed reaches it, so true
live MNQ prints cannot be verified here and are never fabricated.
"""

from __future__ import annotations

from datetime import datetime, time as dt_time, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from . import config as cfg

ET = ZoneInfo("America/New_York")

CLASSIFICATIONS = (
    "FRESH", "DELAYED-WITHIN-TOLERANCE", "STALE", "GAP",
    "SOURCE-DOWN", "UNVERIFIABLE",
)


# ---------------------------------------------------------------------------
# Record construction (eight-agent spec §A3 envelope)
# ---------------------------------------------------------------------------

def _record(*, now: datetime, watched_condition: str, classification: str,
            data_source: str, data_label: str, timeframe: str,
            observation: Dict[str, Any], evidence_refs: List[str],
            confidence: float, confidence_basis: str, uncertainty: str,
            disagreements: Optional[List[str]] = None,
            instrument: str = "MNQ") -> Dict[str, Any]:
    """One A3 evidence record. ``data_label``, ``evidence_refs`` and
    ``uncertainty`` are always present (spec §A3: a record missing any
    of them is malformed). ``observation`` carries measured values in
    numbers (interface contract §1.1), never adjectives in place of
    values."""
    return {
        "agent_id": "A2",
        "timestamp_et": now.astimezone(ET).isoformat(),
        "timestamp_utc": now.astimezone(timezone.utc).isoformat(),
        "instrument": instrument,
        "timeframe": timeframe,
        "data_source": data_source,
        "data_label": data_label,
        "observation": dict(observation),
        "classification": classification,
        "evidence_refs": list(evidence_refs),
        "confidence": confidence,
        "confidence_basis": confidence_basis,
        "uncertainty": uncertainty,
        "disagreements": list(disagreements or []),
        "status_rung": "BUILT",
        # A2 provenance (interface contract §1.2 / §5):
        "watched_condition": watched_condition,
        "source_feed": data_source,
        "engine_version": cfg.ENGINE_VERSION,
        "session_basis": cfg.SESSION_BASIS,
    }


def _unverifiable(now, condition, source, label, timeframe, reason,
                  instrument="MNQ"):
    return _record(
        now=now, watched_condition=condition,
        classification="UNVERIFIABLE", data_source=source,
        data_label=label, timeframe=timeframe,
        observation={}, evidence_refs=[condition],
        confidence=0.0,
        confidence_basis="unmeasurable from A2's permitted inputs "
                         "(spec cap for unmeasurable sources: "
                         f"{cfg.UNMEASURABLE_CONFIDENCE_CAP})",
        uncertainty=reason, instrument=instrument)


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------

def _coerce_now(snapshot: Dict[str, Any]) -> Optional[datetime]:
    """The evaluation instant as an aware datetime, or None."""
    raw = snapshot.get("now")
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(float(raw), tz=timezone.utc)
    if isinstance(raw, str):
        parsed = _parse_iso(raw)
        return parsed
    return None


def _parse_iso(value: Any) -> Optional[datetime]:
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _bar_epoch(bar: Any) -> Optional[float]:
    if not isinstance(bar, dict):
        return None
    t = bar.get("time")
    if isinstance(t, (int, float)):
        return float(t)
    return None


def _et(epoch: float) -> datetime:
    return datetime.fromtimestamp(epoch, tz=ET)


_SESSION_START = dt_time(*cfg.SESSION_START_ET)
_SESSION_END = dt_time(*cfg.SESSION_END_ET)


def _in_session(epoch: float, session_date) -> bool:
    dt = _et(epoch)
    return dt.date() == session_date and _SESSION_START <= dt.time() < _SESSION_END


# ---------------------------------------------------------------------------
# Session gap detection
# ---------------------------------------------------------------------------

def _session_gaps(bars: List[Dict[str, Any]], session_date) -> Dict[str, Any]:
    """Missing 1-minute buckets strictly inside the observed in-session
    range for ``session_date``. Leading/trailing absence is coverage /
    staleness (the freshness verdict's business), not a gap: a gap is a
    hole between two bars the feed did deliver."""
    starts = sorted({int(e) for e in
                     (_bar_epoch(b) for b in bars)
                     if e is not None and _in_session(e, session_date)})
    if len(starts) < 2:
        return {"evaluable": False, "bars_in_session": len(starts),
                "missing_count": 0, "missing_minutes_et": [],
                "first_bar_et": None, "last_bar_et": None}
    present = set(starts)
    missing = [t for t in range(starts[0], starts[-1] + 1, 60)
               if t not in present]
    return {
        "evaluable": True,
        "bars_in_session": len(starts),
        "missing_count": len(missing),
        "missing_minutes_et": [_et(t).isoformat() for t in missing],
        "first_bar_et": _et(starts[0]).isoformat(),
        "last_bar_et": _et(starts[-1]).isoformat(),
    }


# ---------------------------------------------------------------------------
# Feed verdict (dashboard feed — Yahoo NQ=F)
# ---------------------------------------------------------------------------

_FRONT_MONTH_UNCERTAINTY = (
    "Yahoo symbol NQ=F is the continuous front month; the specific "
    "contract month is source-declared, not independently verified "
    "by A2. Bar volume is E-mini (NQ) volume, not MNQ volume.")


def _feed_records(now: datetime, snapshot: Dict[str, Any],
                  instrument: str) -> List[Dict[str, Any]]:
    feed = snapshot.get("feed")
    if not isinstance(feed, dict):
        reason = "feed snapshot not supplied — the dashboard feed's " \
                 "state cannot be measured from this input"
        return [
            _unverifiable(now, "dashboard_feed_freshness",
                          cfg.DASHBOARD_SOURCE_NAME,
                          cfg.DASHBOARD_SOURCE_LABEL, "1m", reason,
                          instrument),
            _unverifiable(now, "session_bar_gaps",
                          cfg.DASHBOARD_SOURCE_NAME,
                          cfg.DASHBOARD_SOURCE_LABEL, "session", reason,
                          instrument),
        ]

    bars = feed.get("bars") or []
    epochs = [e for e in (_bar_epoch(b) for b in bars) if e is not None]
    fetched_at = feed.get("bars_fetched_at")
    fetch_age = (now.timestamp() - float(fetched_at)) \
        if isinstance(fetched_at, (int, float)) and fetched_at else None

    if not epochs:
        # No bars at all: the source is down from A2's vantage. A
        # successful fetch that returned zero bars (non-trading day)
        # is not distinguished from an outage by the surface — A2
        # reports the absence and does not decide the cause.
        uncertainty = (
            "no bars in the feed cache. "
            + (f"last successful fetch {fetch_age:.0f}s ago returned "
               "zero bars (non-trading day and outage are both "
               "consistent with this surface; A2 does not decide "
               "between them). "
               if fetch_age is not None else
               "no successful fetch has been recorded in this "
               "process. ")
            + _FRONT_MONTH_UNCERTAINTY)
        verdict = _record(
            now=now, watched_condition="dashboard_feed_freshness",
            classification="SOURCE-DOWN",
            data_source=cfg.DASHBOARD_SOURCE_NAME,
            data_label=cfg.DASHBOARD_SOURCE_LABEL, timeframe="1m",
            observation={"bars_in_cache": 0,
                         "fetch_age_seconds": fetch_age,
                         "last_bar_time_et": None,
                         "measured_delay_seconds": None},
            evidence_refs=["feed.bars (empty)",
                           f"bars_fetched_at={fetched_at!r}"],
            confidence=cfg.SOURCE_DOWN_CONFIDENCE,
            confidence_basis="absence measured directly from the "
                             "feed snapshot",
            uncertainty=uncertainty, instrument=instrument)
        gaps = _unverifiable(
            now, "session_bar_gaps", cfg.DASHBOARD_SOURCE_NAME,
            cfg.DASHBOARD_SOURCE_LABEL, "session",
            "no bars exist to evaluate for session gaps", instrument)
        return [verdict, gaps]

    last_bar = max(epochs)
    delay = now.timestamp() - last_bar
    last_bar_et = _et(last_bar)
    session_date = last_bar_et.date()
    gaps = _session_gaps(bars, session_date)

    if delay < -cfg.FUTURE_BAR_TOLERANCE_SECONDS:
        verdict = _unverifiable(
            now, "dashboard_feed_freshness", cfg.DASHBOARD_SOURCE_NAME,
            cfg.DASHBOARD_SOURCE_LABEL, "1m",
            f"newest bar is future-dated by {-delay:.0f}s relative "
            "to the evaluation instant — a source/clock anomaly, "
            "not freshness", instrument)
        return [verdict, _gap_record(now, gaps, session_date,
                                      instrument)]

    if delay > cfg.STALE_THRESHOLD_SECONDS:
        band = "STALE"
    elif gaps["evaluable"] and gaps["missing_count"] > 0:
        band = "GAP"
    elif delay > cfg.STATED_DELAY_SECONDS:
        band = "DELAYED-WITHIN-TOLERANCE"
    else:
        band = "FRESH"

    # Cross-check surfaces: disagreements are recorded, not resolved.
    disagreements: List[str] = []
    candles = snapshot.get("candles")
    if isinstance(candles, dict):
        c_last = candles.get("last_bar_time")
        if isinstance(c_last, (int, float)) and abs(c_last - last_bar) > 60:
            disagreements.append(
                f"candles surface last_bar_time={c_last} differs from "
                f"feed cache newest bar {int(last_bar)} by "
                f"{abs(c_last - last_bar):.0f}s")
        c_stale = candles.get("stale")
        if isinstance(c_stale, bool) and \
                c_stale != (delay > cfg.STALE_THRESHOLD_SECONDS):
            disagreements.append(
                f"candles surface stale={c_stale} disagrees with "
                f"measured delay {delay:.0f}s (threshold "
                f"{cfg.STALE_THRESHOLD_SECONDS:.0f}s)")
    tick = feed.get("tick")
    if isinstance(tick, dict) and isinstance(tick.get("stale"), bool):
        if tick["stale"] != (delay > cfg.STALE_THRESHOLD_SECONDS):
            disagreements.append(
                f"tick snapshot stale={tick['stale']} disagrees with "
                f"measured delay {delay:.0f}s")

    verdict = _record(
        now=now, watched_condition="dashboard_feed_freshness",
        classification=band,
        data_source=cfg.DASHBOARD_SOURCE_NAME,
        data_label=cfg.DASHBOARD_SOURCE_LABEL, timeframe="1m",
        observation={
            "bars_in_cache": len(epochs),
            "last_bar_time_et": last_bar_et.isoformat(),
            "measured_delay_seconds": round(delay, 1),
            "stated_delay_seconds": cfg.STATED_DELAY_SECONDS,
            "stale_threshold_seconds": cfg.STALE_THRESHOLD_SECONDS,
            "fetch_age_seconds": (round(fetch_age, 1)
                                  if fetch_age is not None else None),
            "session_gap_count": gaps["missing_count"]
            if gaps["evaluable"] else None,
        },
        evidence_refs=[
            f"newest bar {last_bar_et.isoformat()}",
            f"measured delay {delay:.0f}s vs stated "
            f"{cfg.STATED_DELAY_SECONDS:.0f}s",
        ],
        confidence=cfg.DIRECT_MEASUREMENT_CONFIDENCE,
        confidence_basis=f"measured delay {delay:.0f}s vs the "
                         f"source's stated delay "
                         f"{cfg.STATED_DELAY_SECONDS:.0f}s (spec A2)",
        uncertainty=_FRONT_MONTH_UNCERTAINTY,
        disagreements=disagreements, instrument=instrument)
    return [verdict, _gap_record(now, gaps, session_date, instrument)]


def _gap_record(now: datetime, gaps: Dict[str, Any], session_date,
                instrument: str) -> Dict[str, Any]:
    if not gaps["evaluable"]:
        return _unverifiable(
            now, "session_bar_gaps", cfg.DASHBOARD_SOURCE_NAME,
            cfg.DASHBOARD_SOURCE_LABEL, "session",
            "fewer than two in-session bars exist, so interior gaps "
            "cannot be evaluated; leading/trailing absence is "
            "coverage, judged by the freshness verdict", instrument)
    missing = gaps["missing_count"]
    return _record(
        now=now, watched_condition="session_bar_gaps",
        classification="GAP" if missing else "FRESH",
        data_source=cfg.DASHBOARD_SOURCE_NAME,
        data_label=cfg.DASHBOARD_SOURCE_LABEL, timeframe="session",
        observation={
            "session_date": session_date.isoformat(),
            "bars_in_session": gaps["bars_in_session"],
            "missing_minutes": missing,
            "first_bar_et": gaps["first_bar_et"],
            "last_bar_et": gaps["last_bar_et"],
        },
        evidence_refs=(gaps["missing_minutes_et"][:20]
                       if missing else
                       [f"session {session_date.isoformat()} interior "
                        "complete"]),
        confidence=cfg.DIRECT_MEASUREMENT_CONFIDENCE,
        confidence_basis="missing minutes counted directly against "
                         "the 1-minute grid between the first and "
                         "last in-session bars",
        uncertainty="gaps are counted only strictly inside the "
                    "observed in-session range; absence before the "
                    "first or after the last in-session bar is "
                    "coverage/staleness, not a gap. "
                    + _FRONT_MONTH_UNCERTAINTY,
        instrument=instrument)


# ---------------------------------------------------------------------------
# Receiver health (signals receiver — TradingView webhook)
# ---------------------------------------------------------------------------

def _receiver_record(now: datetime, snapshot: Dict[str, Any],
                     instrument: str) -> Dict[str, Any]:
    receiver = snapshot.get("receiver")
    if not isinstance(receiver, dict):
        return _unverifiable(
            now, "signals_receiver_health", cfg.RECEIVER_SOURCE_NAME,
            cfg.RECEIVER_SOURCE_LABEL, "session",
            "receiver status snapshot not supplied — receiver health "
            "cannot be measured from this input", instrument)

    uncertainty = (
        "the receiver surface reports ingest health, not a data "
        "label for the alert feed itself; the alert feed's label "
        "depends on TV_DATA_MODE (default delayed) and is not "
        "verified from this surface.")
    last_in = receiver.get("last_inbound")
    if receiver.get("never_received") or not isinstance(last_in, dict):
        return _record(
            now=now, watched_condition="signals_receiver_health",
            classification="SOURCE-DOWN",
            data_source=cfg.RECEIVER_SOURCE_NAME,
            data_label=cfg.RECEIVER_SOURCE_LABEL, timeframe="session",
            observation={"never_received": True,
                         "last_inbound_et": None,
                         "last_inbound_age_seconds": None},
            evidence_refs=["receiver.never_received"],
            confidence=cfg.SOURCE_DOWN_CONFIDENCE,
            confidence_basis="absence measured directly from the "
                             "receiver's own surface",
            uncertainty=uncertainty, instrument=instrument)

    ts = _parse_iso(last_in.get("ts"))
    if ts is None:
        return _unverifiable(
            now, "signals_receiver_health", cfg.RECEIVER_SOURCE_NAME,
            cfg.RECEIVER_SOURCE_LABEL, "session",
            f"last_inbound.ts {last_in.get('ts')!r} is not a "
            "parseable timestamp", instrument)
    age = (now - ts).total_seconds()
    ok = last_in.get("ok")
    if age > cfg.RECEIVER_LIVE_CUTOFF_SECONDS:
        band = "STALE"
    elif ok is False:
        band = "DELAYED-WITHIN-TOLERANCE"
    else:
        band = "FRESH"

    disagreements: List[str] = []
    live_flag = receiver.get("receiver_live")
    if isinstance(live_flag, bool) and \
            live_flag != (age <= cfg.RECEIVER_LIVE_CUTOFF_SECONDS):
        disagreements.append(
            f"receiver_live={live_flag} disagrees with measured "
            f"last-inbound age {age:.0f}s (cutoff "
            f"{cfg.RECEIVER_LIVE_CUTOFF_SECONDS:.0f}s)")
    last_fail = receiver.get("last_failure")
    last_ok = receiver.get("last_success")
    fail_ts = _parse_iso(last_fail.get("ts")) \
        if isinstance(last_fail, dict) else None
    ok_ts = _parse_iso(last_ok.get("ts")) \
        if isinstance(last_ok, dict) else None
    if fail_ts is not None and (ok_ts is None or fail_ts > ok_ts):
        disagreements.append(
            f"most recent failed ingest {fail_ts.isoformat()} is "
            "newer than the most recent successful ingest")

    return _record(
        now=now, watched_condition="signals_receiver_health",
        classification=band,
        data_source=cfg.RECEIVER_SOURCE_NAME,
        data_label=cfg.RECEIVER_SOURCE_LABEL, timeframe="session",
        observation={
            "last_inbound_et": ts.astimezone(ET).isoformat(),
            "last_inbound_age_seconds": round(age, 1),
            "live_cutoff_seconds": cfg.RECEIVER_LIVE_CUTOFF_SECONDS,
            "last_inbound_ok": ok,
            "last_inbound_status": last_in.get("status"),
            "last_inbound_action": last_in.get("action"),
            "last_inbound_source": last_in.get("source"),
        },
        evidence_refs=[f"last_inbound.ts={last_in.get('ts')}",
                       f"ingest ok={ok} status="
                       f"{last_in.get('status')}"],
        confidence=cfg.DIRECT_MEASUREMENT_CONFIDENCE,
        confidence_basis="last-inbound age measured directly from "
                         "the receiver's own status surface",
        uncertainty=uncertainty, disagreements=disagreements,
        instrument=instrument)


# ---------------------------------------------------------------------------
# TradingView (CME) leg — structurally unverifiable from this backend
# ---------------------------------------------------------------------------

def _tradingview_record(now: datetime, instrument: str) -> Dict[str, Any]:
    return _unverifiable(
        now, "tradingview_live_cme_leg", cfg.TRADINGVIEW_SOURCE_NAME,
        cfg.TRADINGVIEW_SOURCE_LABEL, "1m",
        "no machine-readable TradingView feed reaches this backend; "
        "the TradingView leg depends on the founder's signed-in "
        "session (eight-agent roster audit, data gap 7). True live "
        "MNQ prints are therefore UNVERIFIABLE from A2's permitted "
        "inputs — the only machine-readable price source is the "
        "delayed Yahoo NQ=F feed, and A2 never upgrades it to live.",
        instrument)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def evaluate_cycle(snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Evaluate one snapshot and return A2's evidence records:
    feed verdict, session-gap record, receiver-health record, and
    the TradingView-leg record. Pure: no I/O, no input mutation."""
    if not isinstance(snapshot, dict):
        raise TypeError("snapshot must be a dict of surface shapes")
    instrument = snapshot.get("instrument") or "MNQ"
    now = _coerce_now(snapshot)
    if now is None:
        # Without an evaluation instant no age can be measured; every
        # time-based check files UNVERIFIABLE rather than guessing a
        # wall clock (replay determinism is a design requirement).
        anchor = datetime(1970, 1, 1, tzinfo=timezone.utc)
        reason = "evaluation instant (snapshot['now']) not supplied " \
                 "or unparseable — no age can be measured"
        return [
            _unverifiable(anchor, "dashboard_feed_freshness",
                          cfg.DASHBOARD_SOURCE_NAME,
                          cfg.DASHBOARD_SOURCE_LABEL, "1m", reason,
                          instrument),
            _unverifiable(anchor, "session_bar_gaps",
                          cfg.DASHBOARD_SOURCE_NAME,
                          cfg.DASHBOARD_SOURCE_LABEL, "session", reason,
                          instrument),
            _unverifiable(anchor, "signals_receiver_health",
                          cfg.RECEIVER_SOURCE_NAME,
                          cfg.RECEIVER_SOURCE_LABEL, "session", reason,
                          instrument),
            _tradingview_record(anchor, instrument),
        ]
    records = _feed_records(now, snapshot, instrument)
    records.append(_receiver_record(now, snapshot, instrument))
    records.append(_tradingview_record(now, instrument))
    return records
