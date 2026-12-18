"""Workflow execution on real Temporal test-server binary, direct client.
Alternative to WorkflowEnvironment.start_time_skipping(), whose wrapper
hangs in this VM even with the binary present (verified Dec 18, 3 attempts).
This proves workflow/activity execution + history on a real server;
60-min timer time-skipping and continue-as-new remain NOT proven here.
Skips if no test-server binary cached. Paper only."""
import asyncio, os, subprocess, sys, time
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
BIN = next((b for b in [os.environ.get("TEMPORAL_TEST_SERVER"),
    "/tmp/temporal-test-server-sdk-python-1.35.0",
    os.path.expanduser("~/.cache/temporal-test-server/temporal-test-server-sdk-python-1.34.0")]
    if b and os.path.exists(b)), None)

@pytest.mark.skipif(not BIN, reason="no temporal test-server binary cached")
def test_workflows_on_real_test_server():
    proc = subprocess.Popen([BIN, "17236"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(4)
    async def main():
        from temporalio.client import Client
        from temporalio.common import WorkflowIDReusePolicy
        from temporalio.worker import Worker
        from temporal.workflows.paper import (PaperExecutionWorkflow,
            AgentCycleWorkflow, PaperSessionWorkflow)
        from temporal.activities import paper_activities as pa
        client = await asyncio.wait_for(Client.connect("127.0.0.1:17236", namespace="default"), 20)
        async with Worker(client, task_queue="paper-drill",
                workflows=[PaperExecutionWorkflow, AgentCycleWorkflow, PaperSessionWorkflow],
                activities=[pa.reserve_risk, pa.execute_paper, pa.book_exit,
                            pa.persist_agent_report, pa.read_operator_state]):
            r = await asyncio.wait_for(client.execute_workflow(PaperExecutionWorkflow.run,
                {"signal_id": "wf1", "planned_risk": 100, "entry_price": 27000,
                 "exit_price": 27010, "pnl": 20, "monitor_minutes": 0,
                 "state": {"automation_paused": False, "risk_approved": True}},
                id="paper-exec-wf1", task_queue="paper-drill"), 25)
            assert r["verdict"] == "EXECUTED" and r["broker"] == "NOT_CONNECTED"
            # duplicate workflow ID rejected (deterministic ID, T2)
            with pytest.raises(Exception):
                await client.execute_workflow(PaperExecutionWorkflow.run,
                    {"signal_id": "wf1", "planned_risk": 100, "entry_price": 27000,
                     "exit_price": 27010, "pnl": 20, "monitor_minutes": 0,
                     "state": {"automation_paused": False, "risk_approved": True}},
                    id="paper-exec-wf1", task_queue="paper-drill",
                    id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
            a = await client.execute_workflow(AgentCycleWorkflow.run,
                {"cycle_id": "cyc1", "agents": [{"agent_id": f"A{i}", "envelope": {"v": i}}
                                                for i in range(1, 10)]},
                id="agent-cycle-drill", task_queue="paper-drill")
            assert len(a["reports"]) == 9 and a["trade_permission"] is False
            s = await client.execute_workflow(PaperSessionWorkflow.run,
                {"state": {"kill_switch": True}, "session_minutes": 0},
                id="paper-session-drill", task_queue="paper-drill")
            assert s["verdict"] == "KILL_FLATTEN_FIRST"
    try:
        asyncio.run(main())
    finally:
        proc.terminate()
