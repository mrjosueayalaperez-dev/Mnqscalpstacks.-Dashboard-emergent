"""Starter: start/attach SignalCorrelationWorkflow for one paper signal.

Shadow observe-only, OFF unless TEMPORAL_CORRELATION_ENABLED=true (and
the worker separately gated by TEMPORAL_WORKER_ENABLED). Duplicate
deliveries attach to the existing run (REJECT_DUPLICATE +
USE_EXISTING) and are not charged twice against the usage budget —
same pattern as ingest_client. The returned run_id is the genuine
server-assigned handle.run_id; if Temporal does not supply one the
result is labeled UNPROVEN, never filled in locally.
"""
from typing import Any, Dict, Optional

from temporal import correlation_core as core
from temporal.activation import get_budget, task_queue

import temporal_correlation as tc


async def start_correlation(event: Dict[str, Any], client=None,
                            env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Start or attach to the correlation workflow for event['signal_id'].

    Returns {outcome: STARTED|ATTACHED_DUPLICATE|DISABLED|REJECTED,
    workflow_id, run_id, proof: GENUINE|UNPROVEN, ...}. Raises only on
    transport failure when a real client is used (caller decides);
    with an injected client the same code path is unit-testable.
    """
    if not core.correlation_enabled(env):
        return {"outcome": "DISABLED", "paper_only": True,
                "can_place_orders": False,
                "note": "TEMPORAL_CORRELATION_ENABLED is not true; "
                        "nothing started, nothing claimed."}
    storage = core.storage_status(env)
    if not storage["ready"]:
        return {"outcome": "REJECTED", "reason": "STORAGE_NOT_RESTART_SAFE",
                "blockers": storage["blockers"], "paper_only": True,
                "can_place_orders": False,
                "note": "Explicit TEMPORAL_CORRELATION_DB_PATH and "
                        "TEMPORAL_USAGE_STATE_PATH on mounted persistent "
                        "storage required; nothing started."}
    verdict = tc.validate_event(event)
    if not verdict["ok"]:
        return {"outcome": "REJECTED", "reason": verdict["reason"],
                "paper_only": True, "can_place_orders": False}
    wf_id = verdict["workflow_id"]
    budget = get_budget()
    refusal = budget.check()
    if refusal and not budget.seen(wf_id):
        return {"outcome": "REJECTED", "reason": "USAGE_BUDGET_EXHAUSTED",
                "detail": refusal, "workflow_id": wf_id,
                "paper_only": True, "can_place_orders": False}

    from temporalio.common import WorkflowIDConflictPolicy, WorkflowIDReusePolicy
    from temporalio.exceptions import WorkflowAlreadyStartedError

    from temporal.workflows.correlation import SignalCorrelationWorkflow

    if client is None:
        from temporal.config import connect
        client = await connect()
    attached = False
    try:
        handle = await client.start_workflow(
            SignalCorrelationWorkflow.run, {"event": event},
            id=wf_id, task_queue=task_queue(env),
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
            id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING)
    except WorkflowAlreadyStartedError:
        handle = client.get_workflow_handle(wf_id)
        attached = True
    budget.record(wf_id)  # no-op charge for duplicate ids
    run_id = getattr(handle, "run_id", None) or getattr(
        handle, "result_run_id", None)
    genuine = core.is_genuine_run_id(run_id)
    return {"outcome": "ATTACHED_DUPLICATE" if attached else "STARTED",
            "signal_id": verdict["signal_id"], "workflow_id": wf_id,
            "run_id": run_id if genuine else None,
            "proof": "GENUINE" if genuine else "UNPROVEN",
            "paper_only": True, "can_place_orders": False}
