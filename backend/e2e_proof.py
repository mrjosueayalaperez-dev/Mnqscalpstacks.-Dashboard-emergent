"""End-to-end paper proof checklist (Dec 17, 2026 founder order).

Read-only truth surface: separates PROVEN from OPEN. Paper only,
broker/real-money disabled, trade_permission always False. Temporal
env flags alone never claim operational — heartbeat proof required.

Temporal correlation leg (Dec 24): PROVEN only for a journal stamp
with the deterministic workflow_id AND a genuine UUID run_id, cross-
checked against the correlation store when its DB is present on this
service. A stamp with a missing/fabricated run_id reads OPEN
(stamped_unverified), never PROVEN.
"""
import os
from typing import Any, Dict, List

from fastapi import APIRouter


def _item(key, en, es, status, evidence):
    return {"key": key, "label": {"en": en, "es": es},
            "status": status, "evidence": evidence}


def _correlation_leg(journal, env):
    """Genuine-ID proof leg; falls back to OPEN, never invents PROVEN."""
    try:
        from temporal.correlation_core import (CorrelationJournal,
                                               verify_against_store)
        import temporal_correlation as tc
        # Store cross-check only when this service is explicitly pointed
        # at the worker's correlation DB; otherwise genuine-format only.
        path = (env.get("TEMPORAL_CORRELATION_DB_PATH") or "").strip()
        store = journal_rows = None
        if path and os.path.exists(path):
            store = tc.CorrelationStore(path)
            journal_rows = CorrelationJournal(path).rows(200)
        try:
            rows = list(journal or []) + list(journal_rows or [])
            leg = verify_against_store(rows, store)
        finally:
            if store is not None:
                store.close()
        # Legacy field name kept for existing readers.
        leg["correlated_in_window"] = leg["verified_in_window"]
        return leg
    except Exception:
        return {"surface": "temporal_correlation",
                "status": "OPEN", "correlated_in_window": 0,
                "note": "Correlation module unavailable; "
                        "not claimed."}


def build_e2e_proof(status=None, journal=None, env=None, temporal_proof=None):
    status = status or {}
    journal = journal or []
    env = os.environ if env is None else env
    kinds = [e.get("kind") for e in journal]
    exits = [e.get("entry", {}) for e in journal if e.get("kind") == "EXIT"]
    reasons = [x.get("exit_reason") for x in exits]
    risk = status.get("risk", {})
    conn = status.get("connectivity", {})
    feed = conn.get("feed", {})
    paper = status.get("paper", {})
    temporal_on = str(env.get("TEMPORAL_ENABLED", "")).lower() == "true"
    worker_on = str(env.get("TEMPORAL_WORKER_ENABLED", "")).lower() == "true"
    checklist = [
        _item("signal_journaled", "Signals journaled", "Señales registradas",
              "PROVEN" if status.get("pipeline", {}).get("records_journaled") else "OPEN",
              {"records_journaled": status.get("pipeline", {}).get("records_journaled")}),
        _item("risk_checks", "Risk approval + $369/$600 caps",
              "Aprobación de riesgo + límites $369/$600",
              "PROVEN" if risk.get("risk_approval_status") == "APPROVED"
              and risk.get("max_daily_loss") == -600 else "OPEN",
              {"risk_approval_status": risk.get("risk_approval_status"),
               "max_daily_loss": risk.get("max_daily_loss"),
               "daily_pnl": risk.get("daily_pnl")}),
        _item("simulated_fill", "Simulated paper fill", "Ejecución simulada",
              "PROVEN" if "EXECUTION" in kinds else "OPEN",
              {"executions_in_window": kinds.count("EXECUTION"),
               "position": paper.get("position")}),
        _item("stop_exit", "Stop-loss exit", "Salida por stop",
              "PROVEN" if "STOP_LOSS" in reasons else "OPEN",
              {"exit_reasons_in_window": reasons}),
        _item("target_exit", "Take-profit exit", "Salida por objetivo",
              "PROVEN" if "TAKE_PROFIT" in reasons else "OPEN",
              {"note": "Never claim proven until TAKE_PROFIT journals live."}),
        _item("time_exit", "Time flatten exit", "Salida por hora",
              "PROVEN" if "TIME_EXIT" in reasons else "OPEN",
              {"exit_reasons_in_window": reasons}),
        _item("broker_disabled", "Broker / real money disabled",
              "Broker / dinero real desactivado",
              "PROVEN" if conn.get("provider") == "NOT_CONNECTED" else "OPEN",
              {"provider": conn.get("provider")}),
        _item("feed_truth", "Feed truth labeled", "Fuente de precios etiquetada",
              "DELAYED_SUPPLIED" if feed.get("live_feed") is False else "OPEN",
              {"price_basis": feed.get("price_basis"),
               "live_feed": feed.get("live_feed"),
               "price_age_seconds": feed.get("price_age_seconds")}),
        _item("temporal", "Temporal orchestration", "Orquestación Temporal",
              "PROVEN" if temporal_on and temporal_proof
              and temporal_proof.get("fresh") else
              "CONFIGURED_NOT_PROVEN" if temporal_on else "OPEN",
              {"temporal_enabled": temporal_on, "worker_flag_on_this_service": worker_on,
               "heartbeat_proof": temporal_proof,
               "note": "PROVEN only with fresh (<24h) worker heartbeat proof in Mongo."}),
    ]
    proven = sum(1 for c in checklist if c["status"] == "PROVEN")
    temporal_correlation = _correlation_leg(journal, env)
    return {"status": "OK", "paper_only": True, "trade_permission": False,
            "temporal_correlation": temporal_correlation,
            "broker_disabled": conn.get("provider") == "NOT_CONNECTED",
            "checklist": checklist, "proven": proven,
            "total": len(checklist),
            "verdict": "END_TO_END_PAPER_PROVEN" if proven == len(checklist)
                       else "IN_PROGRESS_NOT_100",
            "note": "OPEN items are not operational claims.",
            "note_es": "Los puntos OPEN no son afirmaciones operativas."}


def build_e2e_proof_router() -> APIRouter:
    router = APIRouter(tags=["e2e-proof"])

    @router.get("/e2e-proof")
    async def e2e_proof_route() -> Dict[str, Any]:
        status, journal = None, []
        try:
            import paper_bridge_api as _pb
            bridge = _pb.get_bridge()
            status = bridge.status()
            journal = (_pb.read_journal_rows(bridge.db_path, 200)
                       .get("journal", {}).get("entries", []))
        except Exception:
            pass
        proof = None
        try:
            from temporal.heartbeat_proof import read_proof
            proof = read_proof()
        except Exception:
            pass
        return build_e2e_proof(status=status, journal=journal,
                               temporal_proof=proof)

    return router
