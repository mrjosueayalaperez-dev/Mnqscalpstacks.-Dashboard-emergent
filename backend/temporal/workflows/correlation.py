"""SignalCorrelationWorkflow: shadow observe-only correlation. PAPER ONLY.

Started by correlation_client with the deterministic id
``mnq-paper-<signal_id>`` (REJECT_DUPLICATE + USE_EXISTING), so one
signal maps to exactly one workflow run; duplicate deliveries attach
to the original run and never execute twice, including across worker
restarts (Temporal replays history; the activity is idempotent).

The genuine IDs persisted are this workflow's own server-assigned
workflow.info().workflow_id / run_id — never client-supplied labels.
Nothing here routes orders or touches risk/arming.
"""
from datetime import timedelta
from typing import Any, Dict

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from temporal.activities.correlation import observe_signal_correlation

_T = timedelta(seconds=10)


@workflow.defn
class SignalCorrelationWorkflow:
    @workflow.run
    async def run(self, p: Dict[str, Any]) -> Dict[str, Any]:
        info = workflow.info()
        result = await workflow.execute_activity(
            observe_signal_correlation,
            {"event": p.get("event") or {},
             "workflow_id": info.workflow_id, "run_id": info.run_id},
            start_to_close_timeout=_T,
            retry_policy=RetryPolicy(maximum_attempts=5))
        return {**result, "workflow_id": info.workflow_id,
                "run_id": info.run_id, "paper_only": True,
                "can_place_orders": False}
