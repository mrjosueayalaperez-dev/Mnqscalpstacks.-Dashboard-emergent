"""Production pipeline ingest — the wire from the TradingView webhook
route to the Phase 2 chain (SignalPipeline -> Analyst -> PaperBridge).

Built Nov 28, 2026 as the deployment phase's integration task
(Production Integration Assessment, Nov 28, 2026): the paper bridge
was already server-mounted, but the webhook route's signal actions
never called the SignalPipeline, so the validated chain governed no
production traffic.

Contract with the route (server.py `signals_tradingview`):

- **Env-flagged, default OFF.** ``PIPELINE_INGEST_ENABLED`` must be
  set to a truthy value for this module to engage. With the flag off,
  or when the alert payload carries no canonical ``pipeline`` event,
  the route behaves exactly as before — this module changes no live
  behavior until the deployment window turns it on.
- **Canonical payloads only.** A Phase 2 alert template carries the
  pipeline event verbatim under the payload's ``pipeline`` key (the
  Vercel receiver passes unknown fields through). Legacy action-only
  alerts are NOT translated: a thin alert lacks the gate/range
  evidence the pipeline contract requires, and inventing it here
  would falsify the record.
- **Receipt-time authority.** The pipeline singleton is constructed
  with its default clock — the server's own UTC clock. Receipt is
  never read from the payload (see signal_pipeline.process_event).
- **Downstream gates are the bridge's.** A recorded record is handed
  to ``PaperBridge.execute_record`` — the same call the acceptance
  harness makes — where qualification, the Analyst gate, the kill
  switch, and the automation-paused default (True) all apply. With
  the bridge at its defaults, an ingested qualified record is
  journaled and rejected AUTOMATION_PAUSED: the wire can carry
  traffic long before it can move the engine.
- **Analyst proposal pass (Dec 3, 2026).** After a canonical
  Strategy B event is processed, a separate flag
  (``ANALYST_RANGE_WIRING_ENABLED``, default OFF) gates one
  proposal pass through ``analyst_wiring``: the Analyst reads the
  bridge's recorded tape and journals a range PROPOSAL. The pass is
  proposal-only — it cannot set Bot B's parameters, approve, or
  execute — and with its flag off it performs no read and no write.
"""

from __future__ import annotations

import os
import threading
from typing import Any, Dict, Optional

import signal_contract as sc
import signal_pipeline as sp

_lock = threading.Lock()
_pipeline: Optional[sp.SignalPipeline] = None


def ingest_enabled() -> bool:
    """True only when the deployment window has turned the wire on."""
    return os.environ.get(
        "PIPELINE_INGEST_ENABLED", "").strip().lower() in (
            "1", "true", "yes", "on")


def get_pipeline() -> sp.SignalPipeline:
    """The process-wide pipeline singleton over the shared store path
    (the same signal_records.db the bridge reads)."""
    global _pipeline
    if _pipeline is None:
        with _lock:
            if _pipeline is None:
                _pipeline = sp.SignalPipeline(
                    sp.SignalStore(sp.default_store_path()))
    return _pipeline


def ingest_pipeline_event(event: Any, bridge,
                          pipeline: Optional[sp.SignalPipeline] = None
                          ) -> Dict[str, Any]:
    """Run one canonical pipeline event through the Phase 2 chain.

    Returns a small outcome dict; never raises for malformed input —
    a malformed canonical event is an INVALID outcome, journaled
    nowhere (validation errors persist nothing, by contract).
    """
    if not isinstance(event, dict) or event.get("event_kind") not in (
            "strategy_a", "strategy_b"):
        return {"status": "NOT_APPLICABLE"}
    pipe = pipeline or get_pipeline()
    try:
        out = pipe.process_event(event)
    except (sc.SignalValidationError, ValueError) as e:
        # The pipeline raises SignalValidationError for its own
        # validation failures, but a raw ValueError escapes its
        # _parse_ts for unparseable string timestamps (datetime.
        # fromisoformat) — the P5-S4 probes E5/E8 pin that exact-type
        # behavior AT THE PIPELINE, and it must not change there.
        # Under this adapter's contract both are malformed input:
        # INVALID, never raised. The try stays scoped to
        # process_event only — bridge failures below are genuine
        # operational errors and must never be masked as INVALID.
        return {"status": "INVALID", "detail": str(e)}
    result: Dict[str, Any] = {"status": out["status"]}
    rec = out.get("record") or {}
    result["signal_id"] = rec.get("signal_id")
    if out["status"] == "RECORDED":
        # Exit monitoring (Dec 15, 2026 stop failure): every recorded
        # canonical event carries the current market price, but this
        # route returned before the PRICE-action handling, so the
        # bracket-exit engine never saw a price after entry — a LONG
        # sat open through its stop (entry 26469.5, stop 26412,
        # market 26244). Feed the record's price to the bridge FIRST
        # so an existing position's stop/target/time exit evaluates
        # on this minute's print, then evaluate any new entry.
        _ms = rec.get("market_state") or {}
        _price = _ms.get("price")
        if isinstance(_price, (int, float)) and not isinstance(
                _price, bool):
            try:
                _exit = bridge.on_price(
                    float(_price), rec.get("data_timestamp"))
            except Exception as exc:  # surface, never mask as INVALID
                result["exit_error"] = str(exc)
            else:
                if _exit:
                    result["exit"] = {
                        "reason": _exit.get("exit_reason"),
                        "fill_price": _exit.get("fill_price"),
                        "pnl": _exit.get("exit_pnl"),
                    }
        res = bridge.execute_record(rec)
        result["bridge_status"] = res.get("status")
        result["reason"] = res.get("reason")
    else:
        cls = rec.get("classification") or {}
        result["rejection_status"] = cls.get("rejection_status")
    # Analyst range-proposal pass (Dec 3, 2026; analyst_wiring):
    # flag-gated and proposal-only. With ANALYST_RANGE_WIRING_ENABLED
    # off (the default) this block writes nothing and reads nothing —
    # the outcome above is the whole result, exactly as before.
    if event.get("event_kind") == "strategy_b":
        import analyst_wiring as _aw
        if _aw.wiring_enabled():
            result["analyst_proposal"] = _aw.maybe_journal_proposal(
                bridge)
    return result
