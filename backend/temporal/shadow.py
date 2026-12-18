"""Shadow wiring (founder Dec 18: complete the shadow). PAPER ONLY.

TEMPORAL_SHADOW_ENABLED default OFF: worker registers only heartbeat +
tv-ingest, exactly as before. When true, the three paper workflows are
registered with SHADOW activities: same activity names the workflows call,
but every write goes to Mongo collections prefixed ``shadow_`` via
MongoPaperLedger(prefix='shadow_') -- no epoch, no production collections,
no PaperBridge, no broker. Observe-only: shadow verdicts never arm,
approve, flatten, or trade.
"""
import os

from temporalio import activity

from temporal.activities.paper_mongo_ledger import MongoPaperLedger, ambiguous_gap_record


def shadow_enabled(env=None) -> bool:
    env = os.environ if env is None else env
    return str(env.get("TEMPORAL_SHADOW_ENABLED", "false")).strip().lower() in ("1", "true", "yes")


def _ledger(session_date=""):
    from pymongo import MongoClient  # lazy: only when shadow actually runs
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    return MongoPaperLedger(db, session_date=session_date or "shadow", prefix="shadow_")


@activity.defn(name="reserve_risk")
async def shadow_reserve_risk(p: dict) -> dict:
    led = _ledger(p.get("session_date", ""))
    return led.reserve(p["signal_id"], float(p["planned_risk"]), p.get("state", {}),
                       payload=p.get("payload"))


@activity.defn(name="execute_paper")
async def shadow_execute_paper(p: dict) -> dict:
    led = _ledger(p.get("session_date", ""))
    led.begin_execution(p["signal_id"], epoch=None)  # shadow holds no epoch
    return led.fill(p["signal_id"], float(p["entry_price"]))


@activity.defn(name="book_exit")
async def shadow_book_exit(p: dict) -> dict:
    led = _ledger(p.get("session_date", ""))
    if p.get("gap"):
        rec = ambiguous_gap_record(**p["gap"]) if p["gap"].get("ambiguous") else p["gap"]
        return led.book_exit(p["signal_id"], float(rec["actual_exit_price"]),
                             rec["classification"], float(rec["pnl"]), rec)
    return led.book_exit(p["signal_id"], float(p["exit_price"]),
                         p.get("exit_classification", "TIME_EXIT"), float(p.get("pnl", 0)))


@activity.defn(name="persist_agent_report")
async def shadow_persist_agent_report(p: dict) -> dict:
    led = _ledger(p.get("session_date", ""))
    return {"agent_id": p["agent_id"],
            **led.agent_report(p["cycle_id"], p["agent_id"], p["envelope"])}


@activity.defn(name="read_operator_state")
async def shadow_read_operator_state(p: dict) -> dict:
    # Observe-only: report paused/kill truth, never grant approval.
    return p.get("state", {"automation_paused": True, "kill_switch": False,
                            "shadow": True, "trade_permission": False})


def shadow_registration():
    """(workflows, activities) to add when the flag is on; else ([], [])."""
    if not shadow_enabled():
        return [], []
    from temporal.workflows.paper import (AgentCycleWorkflow, PaperExecutionWorkflow,
                                          PaperSessionWorkflow)
    return ([PaperSessionWorkflow, PaperExecutionWorkflow, AgentCycleWorkflow],
            [shadow_reserve_risk, shadow_execute_paper, shadow_book_exit,
             shadow_persist_agent_report, shadow_read_operator_state])
