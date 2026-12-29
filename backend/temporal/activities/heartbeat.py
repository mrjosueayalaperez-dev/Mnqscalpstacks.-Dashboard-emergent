"""Heartbeat activity: writes the Mongo proof doc (Dec 28 sync proof).

The doc now carries the genuine server-assigned workflow_id/run_id from
activity.info() plus the worker service's git commit (added inside
write_proof from RENDER_GIT_COMMIT), so e2e-proof can verify the worker
genuinely polled AND runs the same commit as the backend. Paper only;
touches no orders, broker, Yahoo, or Discord.
"""

import socket
from datetime import datetime, timezone

from temporalio import activity


@activity.defn
async def heartbeat_activity(note: str) -> dict:
    activity.logger.info("heartbeat ok")
    host = socket.gethostname()
    info = activity.info()
    from temporal.heartbeat_proof import write_proof

    return {
        "ok": True,
        "worker_host": host,
        "ts": datetime.now(timezone.utc).isoformat(),
        "note": note,
        "workflow_id": info.workflow_id,
        "run_id": info.workflow_run_id,
        "proof_written": write_proof(
            host, note,
            workflow_id=info.workflow_id,
            run_id=info.workflow_run_id,
        ),
    }
