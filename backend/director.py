"""A1 Director — supporting session brief over the agent cycle (Dec 17, 2026).

A1 was NOT_BUILT in the agent-context cycle. This module builds it as
what it honestly is: a read-only director that summarizes what the
other supporting agents (A2-A9) reported this cycle — who is OK, who
needs attention, and what to verify next — in EN and ES.

Hard limits, by construction:
  * trade_permission is always False. The Director never arms,
    approves, qualifies, blocks, sizes, or places anything, and it
    never issues a directional trade call (no long/short verdict).
  * It invents nothing: every line derives from agent entries passed
    in. Missing/empty input yields an honest NO_DATA brief.
  * Strategy B paper rules (1 MNQ, $369/trade, $600/day) are stated,
    never changed.
"""
from typing import Any, Dict, List, Optional

ATTENTION_STATUSES = {"ERROR", "UNVERIFIABLE", "NOT_BUILT", "FORMAT_ONLY",
                      "NO_DATA", "DEGRADED", "INSUFFICIENT"}
# OK_DELAYED is healthy-with-delay-note (frontend HEALTHY set agrees);
# counting it as attention was the Dec 25 A1 false-attention bug (A6).
OK_STATUSES = {"OK", "WIRED_ELSEWHERE", "ESTIMATED", "OK_DELAYED",
               "COMPLIANT", "DELAYED-WITHIN-TOLERANCE"}


def build_director_brief(agents: Optional[List[Dict[str, Any]]] = None,
                         bars_supplied: int = 0) -> Dict[str, Any]:
    """Summarize one agent cycle. Pure: no IO, no mutation of inputs."""
    entries = [a for a in (agents or []) if isinstance(a, dict)
               and a.get("agent_id") != "A1"]
    ok = [a["agent_id"] for a in entries
          if str(a.get("status", "")).upper() in OK_STATUSES]
    attention = [{"agent_id": a.get("agent_id"),
                  "status": a.get("status")}
                 for a in entries
                 if str(a.get("status", "")).upper() in ATTENTION_STATUSES
                 or str(a.get("status", "")).upper() not in OK_STATUSES]
    total_records = sum(int(a.get("record_count") or 0) for a in entries)

    if not entries:
        cycle_status = "NO_DATA"
    elif any(str(a.get("status", "")).upper() == "ERROR" for a in entries):
        cycle_status = "DEGRADED"
    elif attention:
        cycle_status = "ATTENTION"
    else:
        cycle_status = "OK"

    att_ids = ", ".join(str(a["agent_id"]) for a in attention) or "none"
    att_ids_es = ", ".join(str(a["agent_id"]) for a in attention) or "ninguno"
    summary_en = (
        f"Director brief (paper, supporting only): {len(ok)} agent(s) OK, "
        f"{len(attention)} need attention ({att_ids}), "
        f"{total_records} record(s) over {bars_supplied} bar(s). "
        "No trade permission is granted by this brief.")
    summary_es = (
        f"Resumen del Director (paper, solo apoyo): {len(ok)} agente(s) OK, "
        f"{len(attention)} necesitan atención ({att_ids_es}), "
        f"{total_records} registro(s) sobre {bars_supplied} vela(s). "
        "Este resumen no otorga permiso para operar.")
    next_steps_en = [
        "Verify feed freshness (A2) before trusting any context.",
        "Treat DOM/footprint splits as ESTIMATED tape, not true depth.",
        "Paper only: 1 MNQ, $369 max planned risk/trade, $600 daily max loss.",
    ]
    next_steps_es = [
        "Verifique la frescura del feed (A2) antes de confiar en el contexto.",
        "Trate DOM/footprint como cinta ESTIMADA, no profundidad real.",
        "Solo paper: 1 MNQ, $369 riesgo máximo planificado/operación, "
        "$600 pérdida diaria máxima.",
    ]
    return {
        "classification": "DIRECTOR_BRIEF",
        "cycle_status": cycle_status,
        "supporting_only": True,
        "trade_permission": False,
        "paper_only": True,
        "agents_ok": ok,
        "agents_attention": attention,
        "total_records": total_records,
        "bars_supplied": bars_supplied,
        "summary": {"en": summary_en, "es": summary_es},
        "next_steps": {"en": next_steps_en, "es": next_steps_es},
    }
