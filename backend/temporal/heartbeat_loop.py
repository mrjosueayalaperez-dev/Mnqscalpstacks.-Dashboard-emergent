"""Worker self-heartbeat loop (Dec 28, 2026 Priority Repair).

Defect this fixes: the only HeartbeatWorkflow starter was the manual
one-shot ``temporal.start_heartbeat`` CLI. Nothing re-ran it, so the
Mongo heartbeat proof went stale on Dec 18 and could never satisfy the
e2e-proof "<24h fresh" rule again without a human remembering to run
the CLI daily -- even if the worker was polling fine. Stale proof then
reads CONFIGURED_NOT_PROVEN forever and cannot distinguish "worker
down" from "nobody ran the manual heartbeat".

The worker now starts a HeartbeatWorkflow through Temporal itself on
an interval (default every 6h, first run immediately at worker start).
Proof is still written by the heartbeat *activity* executing on the
task queue, so a fresh proof means the worker genuinely polled and
completed a run -- this loop never writes the proof doc directly and
cannot fabricate freshness for a dead worker.

Paper only. No orders, no broker. Interval is founder-tunable via
TEMPORAL_HEARTBEAT_INTERVAL_SECONDS (0 disables; values under the
5-minute floor are clamped so a typo cannot burn Temporal actions).
Each heartbeat is one small workflow (~4/day at the default). The caller
checks the usage budget BEFORE starting it (heartbeat_budget_refusal,
same check-then-record pattern as ingest/correlation clients) and charges
the estimate after; an exhausted budget skips the heartbeat and the proof
stays stale -- the honest signal -- instead of spending past the cap.
"""
import asyncio
import logging
import os
from typing import Awaitable, Callable, Mapping, Optional

log = logging.getLogger("temporal.heartbeat_loop")

DEFAULT_INTERVAL_SECONDS = 6 * 3600
MIN_INTERVAL_SECONDS = 300


def heartbeat_interval_seconds(env: Optional[Mapping[str, str]] = None) -> int:
    """Seconds between self-heartbeats; 0 = disabled.

    Unset/invalid -> default. Explicit 0 (or negative) disables.
    Positive values below the floor clamp up to it.
    """
    env = os.environ if env is None else env
    raw = str(env.get("TEMPORAL_HEARTBEAT_INTERVAL_SECONDS", "")).strip()
    if not raw:
        return DEFAULT_INTERVAL_SECONDS
    try:
        value = int(float(raw))
    except ValueError:
        log.warning("TEMPORAL_HEARTBEAT_INTERVAL_SECONDS=%r invalid; "
                    "using default %ds", raw, DEFAULT_INTERVAL_SECONDS)
        return DEFAULT_INTERVAL_SECONDS
    if value <= 0:
        return 0
    return max(value, MIN_INTERVAL_SECONDS)


def heartbeat_budget_refusal(budget, workflow_id: str) -> Optional[str]:
    """None if a heartbeat workflow may start, else the refusal reason.

    Mirrors ingest_client/correlation_client: budget.check() first, and a
    workflow id already charged (seen) is never refused, so a retry of an
    already-recorded heartbeat cannot be blocked by its own charge.
    """
    refusal = budget.check()
    if refusal and not budget.seen(workflow_id):
        return refusal
    return None


async def run_heartbeat_loop(
    starter: Callable[[], Awaitable[object]],
    interval_seconds: int,
    *,
    sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    max_runs: Optional[int] = None,
) -> int:
    """Run ``starter`` immediately, then every interval. Returns run count.

    A failed heartbeat (Temporal unreachable, activity error) is logged
    and retried next interval -- it never kills the worker, and the
    proof simply stays stale, which is the honest signal. Cancellation
    propagates so worker shutdown is clean.
    """
    if interval_seconds <= 0:
        log.info("temporal self-heartbeat disabled "
                 "(TEMPORAL_HEARTBEAT_INTERVAL_SECONDS=0); proof will "
                 "only refresh on manual start_heartbeat runs")
        return 0
    runs = 0
    while True:
        try:
            await starter()
            runs += 1
        except asyncio.CancelledError:
            raise
        except Exception as e:  # proof stays stale; that is the signal
            log.warning("temporal self-heartbeat failed (%s: %s); "
                        "proof not refreshed, retry in %ds",
                        type(e).__name__, e, interval_seconds)
            runs += 1
        if max_runs is not None and runs >= max_runs:
            return runs
        await sleep(interval_seconds)
