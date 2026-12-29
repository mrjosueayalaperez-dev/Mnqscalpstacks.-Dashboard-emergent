"""Worker self-heartbeat loop (Dec 28, 2026). Pure stdlib; no Temporal
server, no temporalio import -- the starter is injected."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from temporal.heartbeat_loop import (  # noqa: E402
    DEFAULT_INTERVAL_SECONDS,
    MIN_INTERVAL_SECONDS,
    heartbeat_budget_refusal,
    heartbeat_interval_seconds,
    run_heartbeat_loop,
)


def test_interval_default_and_disable():
    assert heartbeat_interval_seconds({}) == DEFAULT_INTERVAL_SECONDS
    assert heartbeat_interval_seconds(
        {"TEMPORAL_HEARTBEAT_INTERVAL_SECONDS": "0"}) == 0
    assert heartbeat_interval_seconds(
        {"TEMPORAL_HEARTBEAT_INTERVAL_SECONDS": "-5"}) == 0


def test_interval_floor_and_invalid():
    assert heartbeat_interval_seconds(
        {"TEMPORAL_HEARTBEAT_INTERVAL_SECONDS": "10"}) == MIN_INTERVAL_SECONDS
    assert heartbeat_interval_seconds(
        {"TEMPORAL_HEARTBEAT_INTERVAL_SECONDS": "3600"}) == 3600
    assert heartbeat_interval_seconds(
        {"TEMPORAL_HEARTBEAT_INTERVAL_SECONDS": "soon"}) == DEFAULT_INTERVAL_SECONDS


def test_loop_runs_immediately_then_on_interval():
    calls, sleeps = [], []

    async def starter():
        calls.append(1)
        return {"ok": True}

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    runs = asyncio.run(run_heartbeat_loop(
        starter, 3600, sleep=fake_sleep, max_runs=3))
    assert runs == 3 and len(calls) == 3 and sleeps == [3600, 3600]


def test_loop_failure_does_not_kill_worker():
    calls = []

    async def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("temporal unreachable")
        return {"ok": True}

    async def fake_sleep(seconds):
        pass

    runs = asyncio.run(run_heartbeat_loop(
        flaky, 3600, sleep=fake_sleep, max_runs=2))
    assert runs == 2 and len(calls) == 2


def test_loop_disabled_never_starts():
    calls = []

    async def starter():
        calls.append(1)

    runs = asyncio.run(run_heartbeat_loop(starter, 0, max_runs=3))
    assert runs == 0 and calls == []


def test_budget_check_before_start():
    class FakeBudget:
        def __init__(self, refusal, seen_ids=()):
            self._refusal, self._seen = refusal, set(seen_ids)
            self.checks = 0

        def check(self):
            self.checks += 1
            return self._refusal

        def seen(self, workflow_id):
            return workflow_id in self._seen

    # Budget available -> may start.
    b = FakeBudget(None)
    assert heartbeat_budget_refusal(b, "heartbeat-1") is None and b.checks == 1
    # Exhausted + unseen id -> refused before any workflow starts.
    b = FakeBudget("monthly cap reached")
    assert heartbeat_budget_refusal(b, "heartbeat-2") == "monthly cap reached"
    # Exhausted but already charged -> never refused by its own charge.
    b = FakeBudget("monthly cap reached", seen_ids={"heartbeat-3"})
    assert heartbeat_budget_refusal(b, "heartbeat-3") is None


if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)
