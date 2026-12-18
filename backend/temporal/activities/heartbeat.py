"""No-op heartbeat activity. Touches no Mongo, Yahoo, Discord, or ATI."""
import socket
from datetime import datetime, timezone

from temporalio import activity


@activity.defn
async def heartbeat_activity(note: str) -> dict:
    activity.logger.info("heartbeat ok")
    host = socket.gethostname()
    from temporal.heartbeat_proof import write_proof
    return {
        "ok": True,
        "worker_host": host,
        "ts": datetime.now(timezone.utc).isoformat(),
        "note": note,
        "proof_written": write_proof(host, note),
    }
