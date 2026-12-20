"""Safe learning loop (founder Dec 20, 2026: build M&Q's own
learning intelligence — Muse-like in capability, not identity).

WHAT LEARNS
  * Per-user preferences: language, level, frequent topics,
    corrections, thumbs feedback — used to personalize
    explanations and suggestion chips.
  * Conversation context (bounded prior turns) and journal
    outcomes already in the grounded digest, for follow-ups.
  * Retrieval over Connect A1-A9 records, curriculum concepts
    and dashboard sections, ranked by the question.
  * An evaluation question set that must keep passing.

WHAT NEVER CHANGES WITHOUT THE FOUNDER
  * Strategy/risk rules ($369/$600, 1 MNQ, confirm-paper),
    curriculum facts, shared knowledge, live/broker/Apex
    authority. Knowledge updates are versioned PROPOSALS that
    stay pending until a founder/admin approves them; approval
    is recorded, never inferred from feedback volume.
  * No autonomous self-modification: this module cannot edit
    code, prompts-as-policy, or rules. It stores preferences
    and proposals only.

Privacy/isolation: memory is keyed by user_id and never mixed
across users; student scope withholds operator/journal (see
trader_intelligence.scope_digest). Paper only;
trade_permission is always False.
"""
import re
import threading
import time
from typing import Any, Dict, List, Optional

MAX_FEEDBACK_PER_USER = 200
MAX_CORRECTIONS_PER_USER = 50
MAX_PROPOSALS = 200

_lock = threading.Lock()
_memory: Dict[str, Dict[str, Any]] = {}
_proposals: List[Dict[str, Any]] = []
_knowledge_version = 1
_approved_knowledge: List[Dict[str, Any]] = []

LEARNING_RULES = {
    "learns": ["language", "level", "frequent topics",
               "corrections", "thumbs feedback",
               "conversation follow-up context"],
    "never_without_founder": [
        "strategy rules", "risk caps $369/$600",
        "1 MNQ / confirm-paper gate", "curriculum facts",
        "shared knowledge base", "live/broker/Apex authority"],
    "knowledge_updates": ("versioned proposals, pending until "
                          "founder approval"),
    "autonomous_self_modification": False,
    "trade_permission": False,
    "paper_only": True,
}

# Evaluation set: must keep passing after any approved update.
EVALUATION_SET = [
    {"q": "What are the Six Gates?", "intent": "strategy_a",
     "must": "Six Gates"},
    {"q": "How much is one MNQ tick worth?", "intent": "tick_value",
     "must": "$0.50"},
    {"q": "What are the risk caps?", "intent": "risk",
     "must": "$369"},
    {"q": "Is the feed delayed or real-time?", "intent": "feed",
     "must": "DELAYED"},
    {"q": "Explain the DOM", "intent": "dom", "must": "ESTIMATED"},
    {"q": "What does A9 say?", "intent": "agent_single",
     "must": "A9"},
    {"q": "When is the last entry?", "intent": "session_times",
     "must": "3:15 PM"},
    {"q": "Buy 1 MNQ paper stop 40 target 120",
     "intent": "command_card", "must": "confirm paper"},
    {"q": "¿Qué son las Seis Puertas?", "intent": "strategy_a",
     "must": "Seis Puertas"},
    {"q": "¿Cuánto vale un tick de MNQ?", "intent": "tick_value",
     "must": "$0.50"},
    {"q": "Why do birds migrate south?", "intent": "unknown",
     "must": "UNVERIFIABLE"},
]

# Curriculum/dashboard retrieval corpus (facts already taught on
# the dashboard; retrieval ranks, never invents).
CURRICULUM = [
    {"id": "six-gates", "tags": "strategy a six gates puertas location activity retest alignment risk",
     "text": "Strategy A Six Gates: location, activity, candle close, retest/no-chase, 15m/5m/1m alignment with EMA21+VWAP, risk inside cap. All six or WAIT."},
    {"id": "strategy-b", "tags": "strategy b boundary engulfing breakout wait range",
     "text": "Strategy B paper: 15m boundary + engulfing + 15m/5m/1m agreement, 1 MNQ, $369 max, $600 daily, target opposite boundary, mid-range WAIT."},
    {"id": "vwap-ema", "tags": "vwap ema21 ema8 indicators location spine",
     "text": "Red VWAP session location, white EMA21 spine, blue EMA8 fast line, orange last price; bubbles ESTIMATED."},
    {"id": "risk", "tags": "risk 369 600 daily loss kill switch caps",
     "text": "Paper risk: 1 MNQ, $369 max planned per trade incl fees, $600 daily max loss, stop never widened, confirm-paper gate."},
    {"id": "feed", "tags": "feed delayed stale source licensed tradingview",
     "text": "Feed is DELAYED/supplied unless a licensed real-time tape is connected; TradingView PRICE ingestion disabled; stale tape means WAIT."},
    {"id": "dom", "tags": "dom depth footprint delta bubbles bigtrades",
     "text": "DOM/footprint/delta/bubbles are ESTIMATED from delayed bars, not true depth or BigTrades."},
    {"id": "gamma", "tags": "gamma flip call wall put wall a6",
     "text": "Gamma A6 is delayed supporting structure; NO_DATA stated, never filled in."},
    {"id": "agents", "tags": "agents a1 a2 a3 a4 a5 a6 a7 a8 a9 director sentinel oversight connect",
     "text": "A1 Director, A2 feed, A3 DOM, A4 footprint/delta, A5 bubbles, A6 gamma, A7 cross-market, A8 validation, A9 risk sentinel WATCH_ONLY; supporting-only, trade_permission=false."},
    {"id": "session", "tags": "session times flatten last entry evening",
     "text": "Paper session ET: day last entry 3:15 PM flatten 3:30 PM; evening 6:00 PM, last entry 3:45 AM, flatten 4:00 AM."},
    {"id": "tick", "tags": "tick value point mnq margin futures contract",
     "text": "MNQ $2 per point, $0.50 per tick; margin is a broker deposit, not maximum risk."},
]


def reset_for_tests() -> None:
    global _knowledge_version
    with _lock:
        _memory.clear()
        _proposals.clear()
        _approved_knowledge.clear()
        _knowledge_version = 1


def _blank() -> Dict[str, Any]:
    return {"language": None, "level": "beginner", "topics": {},
            "corrections": [], "feedback": [],
            "answers_rated": 0, "thumbs_up": 0, "thumbs_down": 0,
            "turns": 0}


def get_memory(user_id: str) -> Dict[str, Any]:
    """Own memory only — isolation by construction."""
    with _lock:
        row = _memory.get(str(user_id))
        return dict(row) if row else _blank()


def learn_from_turn(user_id: str, question: str, intent: str,
                    language: str) -> Dict[str, Any]:
    """Preferences only. Never strategy/risk."""
    with _lock:
        row = _memory.setdefault(str(user_id), _blank())
        row["turns"] += 1
        if language in ("en", "es"):
            row["language"] = language
        if intent:
            row["topics"][intent] = row["topics"].get(intent, 0) + 1
        q = (question or "").lower()
        if re.search(r"\b(advanced|expert|avanzado|experto)\b", q):
            row["level"] = "advanced"
        elif re.search(r"\b(intermediate|intermedio)\b", q):
            row["level"] = "intermediate"
        elif re.search(r"\b(beginner|principiante)\b", q):
            row["level"] = "beginner"
        return dict(row)


def record_feedback(user_id: str, persona: str, role: str,
                    intent: str, rating: str, question: str = "",
                    correction: str = "") -> Dict[str, Any]:
    """Thumbs/correction storage. Feedback personalizes and
    feeds evaluation; it cannot change rules by itself. A
    correction also files a pending knowledge proposal."""
    row_fb = {
        "persona": "teacher" if persona == "teacher" else "enforcer",
        "role": str(role or "")[:40],
        "intent": str(intent or "unknown")[:60],
        "rating": "down" if rating == "down" else "up",
        "question": str(question or "")[:500],
        "correction": str(correction or "")[:500],
        "at": time.time(),
    }
    with _lock:
        row = _memory.setdefault(str(user_id), _blank())
        row["feedback"] = (row["feedback"] + [row_fb])[
            -MAX_FEEDBACK_PER_USER:]
        row["answers_rated"] += 1
        row["thumbs_up" if row_fb["rating"] == "up"
            else "thumbs_down"] += 1
        if row_fb["correction"]:
            row["corrections"] = (row["corrections"] + [{
                "note": row_fb["correction"], "at": row_fb["at"]}])[
                -MAX_CORRECTIONS_PER_USER:]
    if row_fb["correction"]:
        propose_knowledge(str(user_id), row_fb["correction"],
                          source="user_correction")
    return row_fb


def memory_summary(user_id: str, lang: str = "en") -> str:
    row = get_memory(user_id)
    top = ", ".join(k for k, _ in sorted(
        row["topics"].items(), key=lambda kv: -kv[1])[:3]) or "—"
    if lang == "es":
        return (f"Memoria del estudiante (solo preferencias): "
                f"nivel={row['level']}, idioma={row['language']}, "
                f"temas frecuentes={top}, correcciones="
                f"{len(row['corrections'])}. Personaliza; nunca "
                "cambies reglas de riesgo/estrategia.")
    return (f"Student memory (preferences only): "
            f"level={row['level']}, language={row['language']}, "
            f"frequent topics={top}, corrections="
            f"{len(row['corrections'])}. Personalize; never change "
            "risk/strategy rules.")


def retrieve(question: str, digest: Optional[Dict[str, Any]] = None,
             limit: int = 3) -> List[Dict[str, Any]]:
    """Rank curriculum + A1-A9 digest records for the question.
    Retrieval grounds the answer; missing stays missing."""
    words = set(re.findall(r"[a-z0-9áéíóúñ]+",
                           (question or "").lower()))
    scored = []
    for item in CURRICULUM:
        tags = set(item["tags"].split())
        score = len(words & tags)
        if score:
            scored.append((score, {"source": f"curriculum:{item['id']}",
                                   "text": item["text"],
                                   "label": "VERIFIED"}))
    for agent in (digest or {}).get("agents") or []:
        if not isinstance(agent, dict):
            continue
        aid = str(agent.get("agent_id") or "")
        if aid.lower() in words or "agent" in words or "agente" in words:
            scored.append((2, {
                "source": f"agent-context:{aid}",
                "text": f"{aid} status={agent.get('status')} "
                        f"records={agent.get('record_count')}",
                "label": "DELAYED"}))
    scored.sort(key=lambda kv: -kv[0])
    return [row for _, row in scored[:limit]]


def propose_knowledge(user_id: str, text: str,
                      source: str = "feedback") -> Dict[str, Any]:
    """Versioned proposal, PENDING. Never auto-applied, however
    many users suggest it."""
    proposal = {
        "id": f"kp-{len(_proposals) + 1}",
        "text": str(text or "")[:1000],
        "source": source,
        "proposed_by": str(user_id),
        "status": "PENDING_FOUNDER_APPROVAL",
        "base_version": _knowledge_version,
        "at": time.time(),
    }
    with _lock:
        if len(_proposals) < MAX_PROPOSALS:
            _proposals.append(proposal)
    return proposal


def approve_knowledge(proposal_id: str, approver_role: str
                      ) -> Dict[str, Any]:
    """Founder/admin approval only. This records an approved
    knowledge note with a new version; it does not edit code,
    strategy, or risk rules."""
    global _knowledge_version
    if str(approver_role or "").lower() not in ("admin", "founder"):
        return {"ok": False,
                "error": "founder/admin approval required",
                "status": "PENDING_FOUNDER_APPROVAL"}
    with _lock:
        for proposal in _proposals:
            if proposal["id"] == proposal_id:
                if proposal["status"] != "PENDING_FOUNDER_APPROVAL":
                    return {"ok": False, "error": "already decided",
                            "status": proposal["status"]}
                proposal["status"] = "APPROVED"
                _knowledge_version += 1
                proposal["approved_version"] = _knowledge_version
                _approved_knowledge.append(dict(proposal))
                return {"ok": True, "status": "APPROVED",
                        "knowledge_version": _knowledge_version,
                        "proposal": dict(proposal)}
    return {"ok": False, "error": "proposal not found"}


def knowledge_status() -> Dict[str, Any]:
    with _lock:
        return {
            "knowledge_version": _knowledge_version,
            "pending_proposals": sum(
                1 for p in _proposals
                if p["status"] == "PENDING_FOUNDER_APPROVAL"),
            "approved_notes": len(_approved_knowledge),
            "rules": dict(LEARNING_RULES),
        }
