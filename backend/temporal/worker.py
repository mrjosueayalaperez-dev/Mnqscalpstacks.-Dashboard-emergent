"""Run: cd backend && python -m temporal.worker

Activation-ready, not activated: refuses to poll unless
TEMPORAL_WORKER_ENABLED=true and the env checklist passes
(docs/TEMPORAL-ACTIVATION.md). Paper only — workflows here ingest/display
signals; nothing routes orders.
"""
import asyncio
import logging
import socket

from temporalio.worker import Worker

from temporal.activation import get_budget, task_queue, validate_env
from temporal.activities import tv_ingest as tv_acts
from temporal.activities.heartbeat import heartbeat_activity
from temporal.config import TemporalConfigError, connect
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
    worker = Worker(
        client, task_queue=queue,
        workflows=[HeartbeatWorkflow, TvIngestWorkflow],
        activities=[heartbeat_activity, tv_acts.validate_and_price, tv_acts.persist_signal,
                    tv_acts.notify_discord, tv_acts.write_audit],
        identity=f"mnq-paper-worker@{socket.gethostname()}",
    )
    log.info("worker started: namespace=%s task_queue=%s identity=%s — polling (paper only)",
             client.namespace, queue, worker.identity if hasattr(worker, "identity") else "mnq-paper-worker")
    try:
        await worker.run()
    except asyncio.CancelledError:
        log.info("worker shutdown requested; in-flight activities finish or retry on next start")
        raise


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.getLogger("temporal.worker").info("worker stopped by operator")
