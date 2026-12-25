"""Activity: persist one shadow signal<->workflow correlation. PAPER ONLY.

Receives the genuine server-assigned workflow_id/run_id from
SignalCorrelationWorkflow (workflow.info()) and records them via
correlation_core.observe_event. Idempotent under activity retries:
the store + journal append-once make a retry a duplicate rejection,
never a second correlation or a second journal row. No orders, no
arming, no bridge-journal writes.
"""
from typing import Any, Dict

from temporalio import activity

import temporal_correlation as tc
from temporal import correlation_core as core


@activity.defn(name="observe_signal_correlation")
async def observe_signal_correlation(p: Dict[str, Any]) -> Dict[str, Any]:
    storage = core.storage_status()
    if not storage["ready"]:
        return {"outcome": "REJECTED", "reason": "STORAGE_NOT_RESTART_SAFE",
                "blockers": storage["blockers"], "paper_only": True,
                "can_place_orders": False}
    path = core.db_path()
    store = tc.CorrelationStore(path)
    journal = core.CorrelationJournal(path)
    try:
        return core.observe_event(
            store, journal, p.get("event") or {},
            workflow_id=p.get("workflow_id"), run_id=p.get("run_id"))
    finally:
        journal.close()
        store.close()
