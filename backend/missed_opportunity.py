"""Strategy B missed-opportunity intelligence (Dec 24, 2026). Paper only.

Reuses post_session_auditor.classify_event (#125) and
signal_alerts.BLOCKED_REASONS (#146); coordinated investigate verdicts
(#126) are mirrored as labels, not duplicated. Read-only: Enforcer
presents per-session review, Connect audits evidence packet draft-only.
Preserve Strategy B, $369/-$600 untouched, canPlaceOrders=false,
autoApply=false. Delayed tape != verified live truth.
"""
from __future__ import annotations
import hashlib, json
from collections import Counter, defaultdict
from typing import Any, Dict, List
try:
    from post_session_auditor import classify_event, RISK_CAP, DAILY_LIMIT
    from signal_alerts import BLOCKED_REASONS
except ImportError:  # package import
    from .post_session_auditor import classify_event, RISK_CAP, DAILY_LIMIT
    from .signal_alerts import BLOCKED_REASONS

CAUSES = ("RULE", "DATA", "RECOGNITION", "UNVERIFIABLE")
# Mechanical reason -> cause. Risk/pause/position = rule correctly applied
# (not a violation to weaken); stale/bad feed = DATA; qualified setup not
# recognised/acted = RECOGNITION; unknown = UNVERIFIABLE, never invented.
_REASON_CAUSE = {
 "AUTOMATION_PAUSED":"RULE","POSITION_ALREADY_OPEN":"RULE",
 "RISK_NOT_APPROVED":"RULE","RISK_CAP_EXCEEDED":"RULE",
 "KILL_SWITCH":"RULE","DAILY_MAX_LOSS":"RULE","NOT_QUALIFIED":"RULE",
 "STALE_RANGE":"DATA","STALE_FEED":"DATA","FEED_STALE":"DATA",
 "BAD_DATA":"DATA","MISSING_DATA":"DATA","PROXY_DATA":"DATA",
 "RECOGNITION_FAILURE":"RECOGNITION","MISSED_QUALIFIED":"RECOGNITION",
 "LATE_RECOGNITION":"RECOGNITION","NO_SIGNAL":"RECOGNITION",
}
def cause_for(reason, classification):
    if classification == "invalid_entry":
        return "DATA"  # far/stale target or over-cap levels in evidence
    return _REASON_CAUSE.get(str(reason or "").upper(), "UNVERIFIABLE")

def _reason(ev):
    e = ev.get("entry", ev) if isinstance(ev, dict) else {}
    return e.get("reason") or ((e.get("bridge") or {}).get("risk_decision") or {}).get("reason")

def _session(ev):
    e = ev.get("entry", {}) if isinstance(ev, dict) else {}
    return str(ev.get("session_date") or e.get("session_date") or str(ev.get("ts") or "")[:10] or "unknown")

def _agents_for(ev, reports):
    """Join agent reports by signal_id or seq; explicit missingEvidence."""
    sid, seq = ev.get("signal_id"), ev.get("seq")
    hits = [r for r in reports if (sid and r.get("signal_id") == sid) or (seq is not None and r.get("seq") == seq)]
    agents = sorted({str(r.get("agent_id") or r.get("agent")) for r in hits if r.get("agent_id") or r.get("agent")})
    return agents, ([] if agents else ["agent_attribution"])

def review_session(events: List[Dict[str, Any]], agent_reports=None, feed_label="delayed"):
    reports = agent_reports or []
    sessions = defaultdict(list)
    for ev in events:
        c = classify_event(ev)
        reason = _reason(ev)
        # Qualified-but-blocked per #146 counts as missed even if auditor
        # labelled it correctly_skipped for non-paused reasons.
        missed = c["classification"] == "missed_opportunity" or (
            ev.get("kind") == "REJECTION" and str(reason or "") in BLOCKED_REASONS)
        agents, missing = _agents_for(ev, reports)
        if c["classification"] == "unverifiable":
            missing = sorted(set(missing + ["classification_evidence"]))
        sessions[_session(ev)].append({
            **c, "seq": ev.get("seq"), "reason": reason, "missed": missed,
            "cause": cause_for(reason, c["classification"]),
            "contributing_agents": agents, "missingEvidence": missing,
            "verdict": ("MISSED_QUALIFIED_BLOCKED" if missed else
                        "CORRECTLY_SKIPPED" if c["classification"] == "correctly_skipped" else
                        "EXECUTED" if c["classification"] == "valid_entry" else "NO_EVIDENCE"),
        })
    out = {}
    for day, rows in sorted(sessions.items()):
        missed = [r for r in rows if r["missed"]]
        out[day] = {
            "counts": dict(Counter(r["classification"] for r in rows)),
            "missed_count": len(missed),
            "missed_by_cause": dict(Counter(r["cause"] for r in missed)),
            "rows": rows,
            "enforcer_summary_en": f"{len(missed)} missed qualified entr{'y' if len(missed)==1 else 'ies'}; causes {dict(Counter(r['cause'] for r in missed))}. Risk controls unchanged.",
            "enforcer_summary_es": f"{len(missed)} entradas calificadas perdidas; causas {dict(Counter(r['cause'] for r in missed))}. Controles de riesgo sin cambios.",
        }
    packet = {"surface":"missed_opportunity_intelligence","environment":"PAPER",
      "paper_only":True,"canPlaceOrders":False,"can_place_orders":False,
      "autoApply":False,"strategy":"B","risk_cap_per_trade":RISK_CAP,
      "daily_max_loss":DAILY_LIMIT,"feed_label":feed_label,
      "verified_real_time": feed_label in ("cme_real_time","live_cme"),
      "note":"Delayed tape judged against journal truth only; proposals require founder evidence + tap, never weaken risk.",
      "sessions":out}
    packet["connect_evidence_packet"] = connect_packet(packet)
    return packet

def connect_packet(review):
    """Draft-only packet for M&Q AI Connect independent audit. 0 live."""
    core = {k: review[k] for k in ("surface","environment","sessions","feed_label")}
    digest = hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()
    return {"destination":"M&Q AI Connect","status":"DRAFT_ONLY_NOT_LIVE",
      "live_connected":0,"sha256":digest,"canPlaceOrders":False,"autoApply":False,
      "audit_question":"Independently audit Enforcer missed-opportunity findings; flag rule/data/recognition disagreements with evidence.",
      "requires":"Zelator PASS or founder override before live registration"}
