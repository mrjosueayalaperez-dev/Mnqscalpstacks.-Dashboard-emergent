"""Activities wrapping PaperLedger. Local-drill store; production wiring
(Mongo transaction) is a shadow-phase decision, contract fixed by v2 §4."""
from temporalio import activity
from temporal.activities.paper_ledger import PaperLedger, gap_exit_record

LEDGER = PaperLedger()  # replaced by durable store at shadow wiring

@activity.defn
async def reserve_risk(p: dict) -> dict:
    return LEDGER.reserve(p["signal_id"], float(p["planned_risk"]), p.get("session_date", ""),
                          p.get("state", {}))
@activity.defn
async def execute_paper(p: dict) -> dict:
    return LEDGER.fill(p["signal_id"], float(p["entry_price"]))
@activity.defn
async def book_exit(p: dict) -> dict:
    if p.get("gap"):
        rec = gap_exit_record(**p["gap"])
        return LEDGER.book_exit(p["signal_id"], rec["actual_exit_price"],
                                rec["classification"], rec["pnl"], rec)
    return LEDGER.book_exit(p["signal_id"], float(p["exit_price"]),
                            p.get("exit_classification", "TIME_EXIT"), float(p.get("pnl", 0)))
@activity.defn
async def persist_agent_report(p: dict) -> dict:
    return {"agent_id": p["agent_id"], **LEDGER.agent_report(p["cycle_id"], p["agent_id"], p["envelope"])}
@activity.defn
async def read_operator_state(p: dict) -> dict:
    return p.get("state", {"automation_paused": True, "kill_switch": False})
