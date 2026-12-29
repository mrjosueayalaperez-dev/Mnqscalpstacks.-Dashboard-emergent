"""Run: cd backend && python -m temporal.worker

Activation-ready, not activated: refuses to poll unless
TEMPORAL_WORKER_ENABLED=true and the env checklist passes
(docs/TEMPORAL-ACTIVATION.md). Paper only — workflows here ingest/display
signals; nothing routes orders.

Signal correlation (Dec 24): SignalCorrelationWorkflow + its activity
register ONLY when TEMPORAL_CORRELATION_ENABLED=true (default off,
shadow observe-only; docs/TEMPORAL-CORRELATION-WORKER-2026-12-24.md).
With the flag off the worker registers exactly what it did before.

Self-heartbeat (Dec 28): the worker starts a HeartbeatWorkflow through
Temporal every TEMPORAL_HEARTBEAT_INTERVAL_SECONDS (default 6h, 0
disables) so the Mongo heartbeat proof stays <24h fresh while the
worker genuinely polls. Previously only the manual start_heartbeat
CLI ran it, so proof went stale Dec 18 and e2e-proof could never
read fresh again. The proof doc is still written by the heartbeat
activity on the task queue — never by this process directly.
"""
import asyncio
import logging
import socket
from datetime import datetime, timezone

from temporalio.worker import Worker

from temporal.activation import get_budget, task_queue, validate_env
from temporal.activities import tv_ingest as tv_acts
from temporal.activities.heartbeat import heartbeat_activity
from temporal.config import TemporalConfigError, connect
from temporal.correlation_core import correlation_enabled, correlation_registration, storage_status
from temporal.heartbeat_loop import (
    heartbeat_budget_refusal,
    heartbeat_interval_seconds,
    run_heartbeat_loop,
)
from temporal.shadow import shadow_enabled, shadow_registration
from temporal.workflows.heartbeat import HeartbeatWorkflow
from temporal.workflows.tv_ingest import TvIngestWorkflow

log = logging.getLogger("temporal.worker")


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    problems = validate_env(require_worker=True)
    if problems:
        raise TemporalConfigError("worker not activation-ready: " + "; ".join(problems))
    log.info("usage budget status at startup: %s", get_budget().status())
    client = await connect()
    queue = task_queue()
    shadow_wfs, shadow_acts = shadow_registration()  # [] unless TEMPORAL_SHADOW_ENABLED
    log.info("shadow mode: %s (observe-only, shadow_ collections, no broker)",
             "ENABLED" if shadow_enabled() else "off (default)")
    corr_wfs, corr_acts = correlation_registration()  # [] unless TEMPORAL_CORRELATION_ENABLED
    _storage = storage_status()
    log.info("signal correlation: %s (shadow observe-only, genuine workflow/run IDs, no orders)%s",
             "ENABLED" if _storage["ready"] else "off/blocked (fail-closed)",
             "" if _storage["ready"] or not correlation_enabled()
             else f" blockers={_storage['blockers']}")
    worker = Worker(
        client, task_queue=queue,
        workflows=[HeartbeatWorkflow, TvIngestWorkflow, *shadow_wfs, *corr_wfs],
        activities=[heartbeat_activity, tv_acts.validate_and_price, tv_acts.persist_signal,
                    tv_acts.notify_discord, tv_acts.write_audit, *shadow_acts, *corr_acts],
        identity=f"mnq-paper-worker@{socket.gethostname()}",
    )
    log.info("worker started: namespace=%s task_queue=%s identity=%s — polling (paper only)",
             client.namespace, queue, worker.identity if hasattr(worker, "identity") else "mnq-paper-worker")

    async def _start_heartbeat():
        wf_id = "heartbeat-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        budget = get_budget()
        refusal = heartbeat_budget_refusal(budget, wf_id)
        if refusal:
            # Budget exhausted: skip, never spend past the cap. Proof stays
            # stale (honest signal); next interval retries.
            log.warning("self-heartbeat %s skipped: usage budget "
                        "exhausted (%s); proof not refreshed", wf_id, refusal)
            return {"ok": False, "skipped": "USAGE_BUDGET_EXHAUSTED",
                    "detail": refusal}
        result = await client.execute_workflow(
            HeartbeatWorkflow.run, "worker-self-heartbeat",
            id=wf_id, task_queue=queue)
        budget.record(wf_id)  # charge the estimate; duplicate ids no-op
        log.info("self-heartbeat %s completed: %s", wf_id, result)
        return result

    heartbeat_task = asyncio.create_task(
        run_heartbeat_loop(_start_heartbeat, heartbeat_interval_seconds()))
    try:
        await worker.run()
    except asyncio.CancelledError:
        log.info("worker shutdown requested; in-flight activities finish or retry on next start")
        raise
    finally:
        heartbeat_task.cancel()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.getLogger("temporal.worker").info("worker stopped by operator")
