"""Analyst range-proposal wiring — flag-gated, proposal-only.

Built Dec 3, 2026 (Analyst wiring phase). Until now the
``analyst_intelligence`` package ran in shadow: present in the
deployed tree, never imported by the signal path. This module is the
first wire from the production ingest path to it, and it is kept
deliberately small:

- **Env-flagged, default OFF.** ``ANALYST_RANGE_WIRING_ENABLED`` must
  be set to a truthy value for a proposal pass to run. With the flag
  off, the ingest hook performs no tape read, no analysis, and no
  journal write — behavior is exactly as before.
- **Hook point.** ``pipeline_ingest.ingest_pipeline_event`` calls
  :func:`maybe_journal_proposal` after a canonical Strategy B event
  has been processed (recorded, rejected, or duplicate — the pipeline
  outcome is never altered). That is the cadence bound: at most one
  proposal pass per canonical Strategy B event, and the canonical
  alert fires at most once per minute.
- **Input.** The bridge's own durable price tape
  (``bridge_price_tape``), aggregated here into 1-minute OHLC candles
  and handed to ``analyst_intelligence.core.analyze`` — the same tape
  the founder's PRICE alert feeds, not the delayed display feed.
- **Output.** At most one ``ANALYST_RANGE_PROPOSAL`` entry in the
  bridge's durable journal per *change*: a pass journals only when
  the proposal key (range state, high, low, recommendation) differs
  from the most recent proposal entry. A pass that finds no range
  pair journals nothing. A pass that fails journals an
  ``ANALYST_RANGE_PROPOSAL_ERROR`` entry and reports the failure in
  its return value — visible, never silent, and never raised into
  the ingest path.
- **Proposal only.** A proposal entry is a record, nothing more. It
  does NOT set Bot B's active range parameters (those come from the
  canonical event, as before), does NOT approve anything (the §2A
  risk gate and the founder approval mechanism remain the only
  execution authority), does NOT execute, and writes no execution
  row. The founder's manually set range remains the only operative
  range; the proposal exists so a later phase can compare analyst
  proposals against founder ranges on real data.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

#: Journal kind for analyst range proposals (bridge_journal).
PROPOSAL_KIND = "ANALYST_RANGE_PROPOSAL"
#: Journal kind for a failed proposal pass.
PROPOSAL_ERROR_KIND = "ANALYST_RANGE_PROPOSAL_ERROR"

#: How many recent tape points one proposal pass may read. The PRICE
#: tape prints about once a minute; 2,880 points is roughly 48 hours
#: of tape — far beyond one session's 15m aggregation needs — and a
#: hard bound on the cost of a pass.
TAPE_READ_LIMIT = 2880


def wiring_enabled() -> bool:
    """True only when the deployment window has turned the wire on."""
    return os.environ.get(
        "ANALYST_RANGE_WIRING_ENABLED", "").strip().lower() in (
            "1", "true", "yes", "on")


def candles_from_tape(points: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Aggregate recorded tape points into 1-minute OHLC candles.

    ``points`` are tape rows (``price``, ``source_epoch``) in tape
    order (oldest first, as ``PaperBridge.recent_tape_points``
    returns them). Each minute bucket becomes one candle: open is
    the bucket's first print, close its last, high/low the extremes.
    Points without a usable source epoch cannot be placed in a
    bucket and are skipped. The result is strictly ascending by
    candle time — the input contract of ``core.analyze``.
    """
    buckets: Dict[int, Dict[str, Any]] = {}
    for pt in points or []:
        epoch = pt.get("source_epoch")
        price = pt.get("price")
        if epoch is None or price is None:
            continue
        slot = int(float(epoch) // 60) * 60
        p = float(price)
        cur = buckets.get(slot)
        if cur is None:
            buckets[slot] = {"time": slot, "open": p, "high": p,
                             "low": p, "close": p}
        else:
            cur["high"] = max(cur["high"], p)
            cur["low"] = min(cur["low"], p)
            cur["close"] = p
    return [buckets[k] for k in sorted(buckets)]


def _proposal_key(rng: Dict[str, Any],
                  recommendation: Optional[str]) -> list:
    """The dedup identity of a proposal: what would have to change
    for a new journal entry to carry new information."""
    return [rng.get("state"), rng.get("high"), rng.get("low"),
            recommendation]


def maybe_journal_proposal(bridge) -> Dict[str, Any]:
    """Run one proposal pass against the bridge's tape.

    Returns a small outcome dict. Never raises: the ingest path's
    own outcome must not depend on the proposal pass.
    """
    if not wiring_enabled():
        return {"status": "DISABLED"}
    try:
        points = bridge.recent_tape_points(TAPE_READ_LIMIT)
        candles = candles_from_tape(points)
        # Lazy import: with the flag off the analyst package is never
        # imported by the signal path (the shadow posture, preserved).
        from analyst_intelligence.core import analyze
        analysis = analyze(candles)
        rng = analysis.get("range") or {}
        dq = analysis.get("data_quality") or {}
        if rng.get("high") is None or rng.get("low") is None:
            return {"status": "NO_RANGE",
                    "range_state": rng.get("state"),
                    "data_quality": dq.get("status"),
                    "candles_1m": len(candles)}
        key = _proposal_key(rng, analysis.get("recommendation"))
        last = bridge.last_analyst_proposal()
        if last is not None and last.get("proposal_key") == key:
            return {"status": "UNCHANGED",
                    "range_state": rng.get("state"),
                    "range_high": rng.get("high"),
                    "range_low": rng.get("low"),
                    "recommendation": analysis.get("recommendation")}
        evidence = rng.get("evidence") or {}
        confidence = analysis.get("confidence") or {}
        # AI layer (Stage A, Dec 3 2026): reached ONLY here — a new
        # proposal is about to be journaled (dedup above guarantees
        # novelty). analyst_ai is flag-gated (ANALYST_AI_ENABLED,
        # default OFF), key-from-env only, cached, daily-capped, and
        # returns text or None; None = today's deterministic behavior.
        # The text attaches to THIS proposal entry only — it is never
        # fed to Bot B, the risk gate, approval, or execution.
        ai_analysis = None
        try:
            import analyst_ai as _ai
            if _ai.ai_enabled():
                ai_analysis = _ai.explain_analysis(analysis)
        except Exception:
            ai_analysis = None
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "kind": PROPOSAL_KIND,
            "source": "analyst_intelligence.core.analyze",
            "proposal_only": True,
            "operative": False,
            "proposal_key": key,
            "range": {
                "state": rng.get("state"),
                "high": rng.get("high"),
                "low": rng.get("low"),
                "touches_high": rng.get("touches_high"),
                "touches_low": rng.get("touches_low"),
            },
            "touch_evidence": {
                "high_touch_bar_times":
                    evidence.get("high_touch_bar_times"),
                "low_touch_bar_times":
                    evidence.get("low_touch_bar_times"),
                "established_at_bar_time":
                    evidence.get("established_at_bar_time"),
                "reason": evidence.get("reason"),
            },
            "evidence_score": {
                "score": confidence.get("score"),
                "calculation": confidence.get("calculation"),
            },
            "recommendation": analysis.get("recommendation"),
            "market_structure":
                (analysis.get("market_structure") or {}).get("label"),
            "data_quality": {
                "status": dq.get("status"),
                "candle_count": dq.get("candle_count"),
                "last_candle_time": dq.get("last_candle_time"),
            },
            "tape": {"points_read": len(points),
                     "candles_1m": len(candles)},
            "note": ("PROPOSAL ONLY — the founder's manually set range "
                     "remains the operative range; this record "
                     "approves nothing and executes nothing."),
        }
        if ai_analysis is not None:
            entry["ai_analysis"] = ai_analysis
            entry["explanation_source"] = ai_analysis["source"]
        bridge.journal_analyst_entry(PROPOSAL_KIND, entry)
        outcome = {"status": "JOURNALED",
                   "range_state": rng.get("state"),
                   "range_high": rng.get("high"),
                   "range_low": rng.get("low"),
                   "recommendation": analysis.get("recommendation")}
        if ai_analysis is not None:
            # Key present ONLY when the AI layer actually produced
            # text; flag OFF / fallback outcomes are byte-identical
            # to pre-AI wiring.
            outcome["ai_analysis"] = "AI"
        return outcome
    except Exception as exc:  # never break ingest; never stay silent
        try:
            bridge.journal_analyst_entry(PROPOSAL_ERROR_KIND, {
                "ts": datetime.now(timezone.utc).isoformat(),
                "kind": PROPOSAL_ERROR_KIND,
                "source": "analyst_intelligence.core.analyze",
                "proposal_only": True,
                "operative": False,
                "detail": str(exc),
            })
        except Exception:
            pass
        return {"status": "ERROR", "detail": str(exc)}
