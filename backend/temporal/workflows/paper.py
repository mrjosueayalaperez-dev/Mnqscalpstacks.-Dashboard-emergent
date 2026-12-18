"""Three durable paper workflows (v2 spec §2). PAPER ONLY, broker disabled.
Deterministic workflow code: all I/O via activities, timers via workflow.sleep.
NOT registered in worker.py — no deploy/shadow/cutover without founder word.
"""
from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy
with workflow.unsafe.imports_passed_through():
    from temporal.activities.paper_activities import (
        reserve_risk, execute_paper, book_exit, persist_agent_report, read_operator_state)
_T = timedelta(seconds=30); _R = RetryPolicy(maximum_attempts=5)

@workflow.defn
class PaperExecutionWorkflow:
    """id paper-exec-{signal_id}, starter uses REJECT_DUPLICATE."""
    @workflow.run
    async def run(self, p: dict) -> dict:
        r = await workflow.execute_activity(reserve_risk, p, start_to_close_timeout=_T, retry_policy=_R)
        if r.get("rejected"): return {"verdict": "REJECTED", "reason": r["rejected"], "paper_only": True}
        f = await workflow.execute_activity(execute_paper, p, start_to_close_timeout=_T, retry_policy=_R)
        # Exit monitoring: 1-min checks bounded by flatten timer (§3.1).
        await workflow.sleep(timedelta(minutes=int(p.get("monitor_minutes", 1))))
        e = await workflow.execute_activity(book_exit, p, start_to_close_timeout=_T, retry_policy=_R)
        return {"verdict": "EXECUTED", "reservation": r, "fill": f, "exit": e, "paper_only": True,
                "broker": "NOT_CONNECTED"}

@workflow.defn
class AgentCycleWorkflow:
    """id agent-cycle-{date}-{HHMM}-{input_hash[:12]}; A1-A9 failure-isolated."""
    @workflow.run
    async def run(self, p: dict) -> dict:
        results = []
        for agent in p["agents"]:  # child fan-out point; sequential local drill
            try:
                results.append(await workflow.execute_activity(
                    persist_agent_report, {"cycle_id": p["cycle_id"], **agent},
                    start_to_close_timeout=_T, retry_policy=_R))
            except Exception as exc:  # failure isolation per agent
                results.append({"agent_id": agent.get("agent_id"), "status": "FAILED", "error": str(exc)})
        return {"cycle_id": p["cycle_id"], "reports": results, "trade_permission": False}

@workflow.defn
class PaperSessionWorkflow:
    """id paper-session-{date}-{day|evening}; never self-approves."""
    def __init__(self): self.kill = False; self.paused = True
    @workflow.signal
    def kill_switch(self): self.kill = True
    @workflow.signal
    def pause(self): self.paused = True
    @workflow.run
    async def run(self, p: dict) -> dict:
        # Recovery order §3.2: operator state first, before any entry.
        state = await workflow.execute_activity(read_operator_state, p, start_to_close_timeout=_T, retry_policy=_R)
        if state.get("kill_switch") or self.kill:
            return {"verdict": "KILL_FLATTEN_FIRST", "entries_blocked": True, "paper_only": True}
        await workflow.sleep(timedelta(minutes=int(p.get("session_minutes", 1))))
        return {"verdict": "SESSION_COMPLETE", "state": state, "paper_only": True}
