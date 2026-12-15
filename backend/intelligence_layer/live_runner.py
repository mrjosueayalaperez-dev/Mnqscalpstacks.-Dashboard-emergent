"""Strategy B recognition — LIVE shadow wiring (Intelligence Layer Step 3).

Step 2 shipped the recognition engine as a batch API
(:func:`intelligence_layer.recognition.run_shadow_session`): correct,
journaled, flag-gated — but with no live consumer. Nothing in the
server imported it, so with ``RECOGNITION_SHADOW_ENABLED`` on, the
deployed engine recognized nothing: the flag lit a room nobody was in.

This module is the missing wiring, and it is deliberately the smallest
honest version of it:

* :class:`RecognitionLiveRunner` periodically takes the bars the paper
  system has recorded for the current session (the server's recorded
  1m bar buffer — the same bars ``/operator/candles`` serves), slices
  them to the current session date, and runs them through the engine
  with the lines-and-news context attached as evidence (the PR #41
  seam: context rides inside every event, is never read by the
  recognition logic, and never changes a decision).
* Events are appended to the SAME separate recognition shadow store
  (:class:`RecognitionShadowStore`). The runner is **idempotent**:
  the batch entry point mints a fresh ``event_id`` per run, so the
  runner dedups on a deterministic key — (session_date, ts, kind,
  side, failed_rule_id) — against what the store already holds for
  the session. Re-running the same bars adds zero events. (If the
  context attached to an already-journaled event would differ on a
  later run, the first-journaled version stands: context is evidence,
  and the decisions it annotates are identical by the seam's contract.)
* The range is NOT supplied. The governing spec (MQU-SB-001) derives
  it from the session's opening block; feeding the lines engine's
  prior-session lines in as the recognition range is a separate,
  founder-gated step (Lines + News evidence §6) and is not done here.
  The computed lines ride as context evidence only.
* Failure discipline mirrors the Stage 1 shadow pattern in
  ``paper_bridge.py``: with the flag off the runner is disabled and
  constructs no store and creates no file; a spec the engine refuses
  fails closed at construction (SpecError — the caller decides what
  that means; the server loop logs it and the runner stays dark); and
  ANY failure inside a run is caught and returned as an error summary
  — ``run_once`` never raises, so a shadow failure can never break
  the paper path. This module holds no reference to the paper bridge,
  its journal, any position, or any order path.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import (Any, Awaitable, Callable, Dict, List, Optional,
                    Sequence)
from zoneinfo import ZoneInfo

from . import recognition as rec
from .spec import STRATEGY_B_SPEC_FILE, load_spec

logger = logging.getLogger(__name__)

_ET = ZoneInfo("America/New_York")


def adapt_bars(raw_bars: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalize recorded bars to the engine's shape ({ts, open, high,
    low, close}). Accepts engine bars (``ts`` as datetime or ISO
    string) and the server feed's bars (``time`` as epoch seconds,
    the market_feed buffer shape). Bars missing a timestamp or any
    OHLC field are dropped — the recognizer never sees a partial bar.

    Volume (Stage 4, contract OI-2): when a raw bar carries a numeric
    ``volume``, it is carried through as an optional ``volume`` key —
    the A5 classifier (intelligence_layer.volcandle) reads it. Bars
    without volume (or with a non-numeric volume) produce exactly the
    pre-Stage-4 output: no ``volume`` key, nothing else changed. The
    recognizer ignores the key entirely. Feed volume is delayed
    E-mini NQ=F volume, never MNQ volume — the labeling lives on the
    A5 records that consume it, per the interface contract."""
    out: List[Dict[str, Any]] = []
    for bar in raw_bars or []:
        try:
            if "ts" in bar:
                ts = bar["ts"]
                if not isinstance(ts, datetime):
                    ts = datetime.fromisoformat(str(ts))
            elif "time" in bar:
                ts = datetime.fromtimestamp(float(bar["time"]), _ET)
            else:
                continue
            adapted = {"ts": ts, "open": float(bar["open"]),
                       "high": float(bar["high"]), "low": float(bar["low"]),
                       "close": float(bar["close"])}
            vol = bar.get("volume")
            if vol is not None:
                try:
                    adapted["volume"] = float(vol)
                except (TypeError, ValueError):
                    pass  # non-numeric volume: omit, never fabricate
            out.append(adapted)
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out, key=lambda b: b["ts"])


def daily_bars_from(bars: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Aggregate adapted 1m bars into ET daily bars (the lines
    engine's input shape: {date, open, high, low, close})."""
    days: Dict[str, Dict[str, Any]] = {}
    for bar in bars:
        day = bar["ts"].astimezone(_ET).date().isoformat()
        d = days.get(day)
        if d is None:
            days[day] = {"date": day, "open": bar["open"],
                         "high": bar["high"], "low": bar["low"],
                         "close": bar["close"]}
        else:
            d["high"] = max(d["high"], bar["high"])
            d["low"] = min(d["low"], bar["low"])
            d["close"] = bar["close"]
    return [days[k] for k in sorted(days)]


def build_context(bars: Sequence[Dict[str, Any]],
                  session_date: str) -> Optional[Dict[str, Any]]:
    """The lines-and-news context for one session: a LINES_COMPUTED
    record (four lines from prior sessions in the recorded bars) and a
    NEWS_BRIEF record (the session's seeded calendar events). Pure
    evidence — returns None on ANY failure; a missing context never
    blocks or alters recognition (the PR #41 seam contract)."""
    try:
        from .lines import compute_lines
        from .news_calendar import news_brief
        lines_record = compute_lines(daily_bars_from(bars),
                                     session_date).journal_record()
        return {"lines": lines_record, "news": news_brief(session_date)}
    except Exception as exc:  # evidence only — never fatal
        logger.warning("recognition context build failed: %r", exc)
        return None


def _dedup_key(event: Dict[str, Any]) -> tuple:
    """The deterministic identity of a recognition event. The engine
    is deterministic given (spec, bars, range, context-free logic);
    only its ``event_id`` (a fresh uuid per run) varies, so identity
    is everything else that names the decision."""
    return (event.get("session_date"), event.get("ts"), event.get("kind"),
            event.get("side"), event.get("failed_rule_id"))


class RecognitionLiveRunner:
    """Runs the recognition engine over the current session's recorded
    bars and journals new events to the shadow store, idempotently.

    Construction opens the shadow store ONLY when the flag is on
    (``open_shadow_store`` discipline): flag off → ``enabled`` is
    False, no store, no file. With the flag on, a spec the engine
    refuses raises SpecError here — fail closed, exactly as the
    engine's construction does.
    """

    def __init__(self, spec: Any = None,
                 store: Optional[rec.RecognitionShadowStore] = None,
                 store_path: Optional[str] = None):
        self.store = store if store is not None \
            else rec.open_shadow_store(store_path)
        self.enabled = self.store is not None
        self._engine: Optional[rec.RecognitionEngine] = None
        if self.enabled:
            self._engine = rec.RecognitionEngine(
                load_spec(spec) if spec is not None
                else load_spec(STRATEGY_B_SPEC_FILE))

    def run_once(self, raw_bars: Sequence[Dict[str, Any]],
                 session_date: Optional[str] = None,
                 context: Any = "auto") -> Dict[str, Any]:
        """One recognition pass over the current session in
        ``raw_bars``. Returns a summary dict; NEVER raises — a shadow
        failure is reported, never propagated (the paper path must not
        feel it). ``context``: "auto" builds the lines-and-news
        context from the same bars; pass a dict to attach it verbatim,
        or None to run without context."""
        summary: Dict[str, Any] = {"enabled": self.enabled,
                                   "events_added": 0,
                                   "events_skipped_duplicates": 0,
                                   "error": None}
        if not self.enabled:
            return summary
        try:
            bars = adapt_bars(list(raw_bars)[-2000:])  # bounded, OOM guard
            if not bars:
                summary["session_date"] = session_date
                return summary
            if session_date is None:
                session_date = bars[-1]["ts"].astimezone(_ET) \
                    .date().isoformat()
            summary["session_date"] = session_date
            # The engine recognizes ONE session; the recorded buffer
            # spans days, so slice to the session being recognized.
            session_bars = [b for b in bars
                            if b["ts"].astimezone(_ET).date().isoformat()
                            == session_date]
            summary["bars_considered"] = len(session_bars)
            summary["watermark_last_bar_ts"] = (
                session_bars[-1]["ts"].isoformat() if session_bars else None)
            if not session_bars:
                return summary
            ctx = build_context(bars, session_date) \
                if context == "auto" else context
            events = self._engine.run_session(
                session_bars, session_date=session_date, context=ctx)
            seen = {_dedup_key(e)
                    for e in self.store.events(session_date)}
            for ev in events:
                key = _dedup_key(ev)
                if key in seen:
                    summary["events_skipped_duplicates"] += 1
                    continue
                seen.add(key)
                self.store.append(ev)
                summary["events_added"] += 1
            summary["events_total_in_store"] = self.store.count()
            return summary
        except Exception as exc:  # shadow must never break paper
            logger.exception("recognition live run failed")
            summary["error"] = repr(exc)
            return summary

    def close(self) -> None:
        if self.store is not None:
            self.store.close()


async def run_shadow_tick(
        runner: RecognitionLiveRunner,
        refresh_bars: Callable[[], Awaitable[bool]],
        get_bars: Callable[[], Sequence[Dict[str, Any]]],
) -> Dict[str, Any]:
    """One recognition shadow loop tick: refresh the recorded bar
    buffer, then recognize over it, then log exactly one summary line.

    The refresh is the loop's own job (2026-12-10 fix): the loop used
    to consume the in-memory buffer without ever refreshing it, so
    collection silently depended on incidental consumers (WebSocket
    clients, candles polling, a gated legacy engine) and journaled
    zero events across the Dec 8–9 sessions. ``refresh_bars`` is the
    feed's staleness-aware, throttled refresh
    (``market_feed.refresh_bars_if_stale``): a fresh buffer costs no
    network call, and a stale one costs at most one bounded fetch.

    Failure discipline: a refresh failure is caught, named in the
    summary line, and the tick still recognizes over whatever bars
    are buffered — it never propagates. The one-line log fires on
    EVERY tick, including zero-event ticks, so a live-but-empty loop
    is distinguishable from a dead one in the service logs (before
    this fix a zero-event tick logged nothing at all).
    """
    refreshed = False
    refresh_error: Optional[str] = None
    try:
        refreshed = bool(await refresh_bars())
    except Exception as exc:  # shadow must never break paper
        refresh_error = repr(exc)
    summary = await asyncio.to_thread(runner.run_once, get_bars())
    logger.info(
        "recognition shadow tick: session %s, %s bars, +%d events "
        "(store total %s), refreshed=%s, refresh_error=%s, error=%s",
        summary.get("session_date"),
        summary.get("bars_considered", 0),
        summary.get("events_added", 0),
        summary.get("events_total_in_store"),
        refreshed, refresh_error, summary.get("error"))
    summary["refreshed"] = refreshed
    summary["refresh_error"] = refresh_error
    return summary
