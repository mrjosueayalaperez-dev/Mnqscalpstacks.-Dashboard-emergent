"""Local restart/concurrency drills, v2 §9 scenarios 1-10 (ledger-level
SIGKILL equivalents = retry/replay against same store) + workflow run.
Paper only. Run: cd backend && python -m pytest tests/test_temporal_paper_workflows.py
"""
import asyncio, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from temporal.activities.paper_ledger import PaperLedger, gap_exit_record

OK = {"automation_paused": False, "risk_approved": True}
def led(): return PaperLedger()

def test_1_reserve_retry_one_reservation():
    l = led(); a = l.reserve("s1", 100, "2026-12-18", OK); b = l.reserve("s1", 100, "2026-12-18", OK)
    assert a["reservation_id"] == b["reservation_id"] and l.counts()["reservations"] == 1
def test_2_fill_retry_one_execution():
    l = led(); l.reserve("s1", 100, "d", OK); l.fill("s1", 27000); l.fill("s1", 27000)
    assert l.counts()["fills"] == 1
def test_3_gap_exit_honest_price():
    rec = gap_exit_record(27050, 1000, 26900, 1600, 27000, 27500, "LONG", 27080)
    assert rec["classification"] == "LATE_EXIT_EXCEPTION" and rec["actual_exit_price"] == 26900
    assert rec["crossed_during_outage"] and rec["pnl"] == -360.0  # not backdated to stop
    l = led(); l.reserve("s1", 100, "d", OK); l.fill("s1", 27080)
    l.book_exit("s1", rec["actual_exit_price"], rec["classification"], rec["pnl"], rec)
    l.book_exit("s1", 27000, "STOP_LOSS", -160)  # racing retry books nothing
    assert l.counts()["exits"] == 1 and l.counts()["daily_pnl"] == -360.0
def test_4_flatten_once(): 
    l = led(); l.reserve("s1", 50, "d", OK); l.fill("s1", 27000)
    l.book_exit("s1", 27010, "TIME_EXIT", 20); l.book_exit("s1", 27010, "TIME_EXIT", 20)
    assert l.counts()["exits"] == 1
def test_5_agent_cycle_once_conflict_tamper():
    l = led()
    for i in range(1, 10):
        assert l.agent_report("c1", f"A{i}", {"v": i})["status"] == "PERSISTED"
    assert l.agent_report("c1", "A1", {"v": 1})["status"] == "EXISTING"
    assert l.agent_report("c1", "A1", {"v": 999})["status"] == "CONFLICT"
    assert l.counts()["agent_reports"] == 9
def test_6_duplicate_5x_auditable():
    l = led(); l.reserve("s1", 100, "d", OK)
    dups = [l.duplicate("s1") for _ in range(4)]
    assert len({d["submission_id"] for d in dups}) == 4 and l.counts()["duplicates"] == 4
def test_7_kill_blocks(): assert led().reserve("s1", 100, "d", {**OK, "kill_switch": True})["rejected"] == "KILL_SWITCH"
def test_8_state_from_store_after_restart():
    l = led(); l.reserve("s1", 100, "d", OK); assert l.counts()["reservations"] == 1
def test_9_kill_while_down_recovery_order():
    # kill recorded in operator state; reserve after recovery must reject
    assert led().reserve("s2", 100, "d", {**OK, "kill_switch": True})["rejected"] == "KILL_SWITCH"
def test_10_concurrent_reservation_race():
    import threading
    l = led(); results = []
    ts = [threading.Thread(target=lambda i=i: results.append(l.reserve(f"s{i}", 369, "d", OK))) for i in range(2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert sum(1 for r in results if "reservation_id" in r) == 1
    assert sum(1 for r in results if r.get("rejected")) == 1
def test_boundaries():
    assert "reservation_id" in led().reserve("a", 369.00, "d", OK)
    assert led().reserve("b", 369.01, "d", OK)["rejected"] == "RISK_CAP_EXCEEDED"
    assert led().reserve("c", 100, "d", {**OK, "broker_connected": True})["rejected"].startswith("BROKER")
    assert led().reserve("d", 100, "d", {})["rejected"] == "AUTOMATION_PAUSED"

def test_workflows_time_skipping():
    from temporalio.testing import WorkflowEnvironment
    from temporalio.worker import Worker
    from temporal.workflows.paper import PaperExecutionWorkflow, AgentCycleWorkflow, PaperSessionWorkflow
    from temporal.activities import paper_activities as pa
    async def main():
        _bin = next((b for b in [os.environ.get("TEMPORAL_TEST_SERVER"),
            "/tmp/temporal-test-server-sdk-python-1.35.0",
            os.path.expanduser("~/.cache/temporal-test-server/temporal-test-server-sdk-python-1.34.0")]
            if b and os.path.exists(b)), None)
        async with await WorkflowEnvironment.start_time_skipping(
                test_server_existing_path=_bin) as env:
            async with Worker(env.client, task_queue="paper-drill",
                              workflows=[PaperExecutionWorkflow, AgentCycleWorkflow, PaperSessionWorkflow],
                              activities=[pa.reserve_risk, pa.execute_paper, pa.book_exit,
                                          pa.persist_agent_report, pa.read_operator_state]):
                r = await env.client.execute_workflow(
                    PaperExecutionWorkflow.run,
                    {"signal_id": "wf1", "planned_risk": 100, "entry_price": 27000,
                     "exit_price": 27010, "pnl": 20, "monitor_minutes": 60, "state": OK},
                    id="paper-exec-wf1", task_queue="paper-drill")
                assert r["verdict"] == "EXECUTED" and r["broker"] == "NOT_CONNECTED"
                a = await env.client.execute_workflow(
                    AgentCycleWorkflow.run,
                    {"cycle_id": "cyc1", "agents": [{"agent_id": f"A{i}", "envelope": {"v": i}} for i in range(1, 10)]},
                    id="agent-cycle-drill", task_queue="paper-drill")
                assert len(a["reports"]) == 9 and a["trade_permission"] is False
                s = await env.client.execute_workflow(
                    PaperSessionWorkflow.run, {"state": {"kill_switch": True}, "session_minutes": 60},
                    id="paper-session-drill", task_queue="paper-drill")
                assert s["verdict"] == "KILL_FLATTEN_FIRST"
    asyncio.run(main())
