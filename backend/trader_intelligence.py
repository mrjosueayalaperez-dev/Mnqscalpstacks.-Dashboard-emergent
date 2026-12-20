"""THE ENFORCER (Trader Intelligence) — dashboard half of the two-intelligences project
(founder-approved Dec 19, 2026).

The Teacher intelligence lives separately in M&Q University. THE
ENFORCER is three-in-one under one distinct avatar (founder Dec 19,
2026): 1 TEACH (school/deep lesson), 2 WATCH (dashboard/market watch
+ research), 3 COMMAND (search / buy / sell desk). It answers
conversational questions (EN/ES) in summary, research, tour, moment,
teach and command modes — grounded ONLY
in real backend read surfaces:

  * GET /api/agent-context cycle (A1 Director + A2-A9 agents),
  * signed agent reports status from that same cycle,
  * gamma context (A6, delayed/supporting),
  * paper-bridge journal rows (read-only),
  * operator state text supplied by server.py (paper position/P&L).

Hard rules, by construction:
  * Paper/education only. ``trade_permission`` is always False; this
    chat module exposes NO arm/flatten/order/risk-approval endpoint
    and imports no execution path. A buy/sell command is explained
    here, never executed here: the frontend prepares a 1 MNQ paper/
    training card and only an explicit confirmation may submit it to
    the isolated training ledger. No broker, no Apex, no live money.
  * AI is optional and server-side only: server.py injects an
    ``ai_fn`` that uses keys ALREADY in the backend env (Analyst
    OpenAI/OpenRouter, or the gated Copilot providers). No key ever
    reaches the frontend; no new spend/signup is created here.
  * When AI is unavailable (no key, flag off, cap hit, provider
    error) the answer is a deterministic composition of the real
    context, labeled ``SCRIPTED/CONTEXT`` — never dressed as AI and
    never inventing prices, signals, or agent records.
  * Rate-limited per user (burst + daily AI cap) to bound cost.
  * Real-money trading is a future, separately gated program; this
    surface says so and grants nothing toward it.
"""
import logging
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

MODES = ("summary", "research", "tour", "moment", "teach", "command")
ROLES = ("teach", "watch", "command")
# TEACHER three intelligences (founder Dec 19, 2026): distinct
# navy/gold character beside the emerald Enforcer, education-only.
PERSONAS = ("enforcer", "teacher")
TEACHER_ROLES = ("lesson", "coach", "research")
SOURCE_AI = "AI"
SOURCE_SCRIPTED = "SCRIPTED/CONTEXT"

# Four amendments (Dec 19, 2026): permissions / labels / sources /
# availability. Read-only by construction (no write tools exist);
# Teacher scope is education-only; every answer carries source
# attribution with as_of and honest freshness labels; when AI or a
# source is unavailable the labeled SCRIPTED/CONTEXT fallback states
# the absence — never fabricates.
PERMISSIONS = {
    "read_only": True,
    "write_tools": False,
    "trade_permission": False,
    "teacher_scope": "education-only",
    "teacher_roles": ["lesson", "coach", "research"],
    "teacher_trade_permission": False,
    "enforcer_roles": ["teach", "watch", "command"],
    "command_scope": "paper_training_confirmation_only",
    "live_execution": False,
}
LABELS = ["DELAYED", "ESTIMATED", "UNVERIFIABLE", "NO_DATA",
          "SCRIPTED/CONTEXT"]


def gateway_enabled() -> bool:
    """GATEWAY_ENABLED default-off: backend Trader/gateway routes are
    registered only when the founder enables them on the backend
    host. The dashboard frontend falls back to labeled
    SCRIPTED/CONTEXT over existing read surfaces meanwhile."""
    return os.environ.get("GATEWAY_ENABLED", "").strip().lower() in (
        "1", "true", "yes", "on")

DISCLAIMER = {
    "en": ("Education and paper practice only — not financial advice, "
           "not a trade signal, and no live order can be placed from "
           "here. Command records only a confirmed 1 MNQ paper/"
           "training entry in the isolated ledger."),
    "es": ("Solo educación y práctica paper — no es asesoramiento "
           "financiero, no es una señal de operación y desde aquí no "
           "se puede colocar ninguna orden real. Comando solo registra "
           "una entrada paper/entrenamiento confirmada de 1 MNQ en el "
           "libro aislado."),
}

# Per-user burst limit (all answers) and daily AI-call cap (spend bound).
BURST_LIMIT = 12
BURST_WINDOW_SECONDS = 60
AI_DAILY_CAP_DEFAULT = 40
AI_DAILY_CAP_MAX = 100

_hits: Dict[str, List[float]] = {}
_ai_day: Optional[str] = None
_ai_calls_today = 0


def normalize_language(value: Any) -> str:
    return "es" if str(value or "en").strip().lower().startswith("es") else "en"


def normalize_mode(value: Any) -> str:
    mode = str(value or "moment").strip().lower()
    return mode if mode in MODES else "moment"


def normalize_persona(value: Any) -> str:
    return "teacher" if str(value or "").strip().lower() == "teacher" else "enforcer"


def normalize_teacher_role(value: Any) -> str:
    role = str(value or "").strip().lower()
    return role if role in TEACHER_ROLES else "lesson"


def normalize_role(value: Any, mode: str = "moment") -> str:
    role = str(value or "").strip().lower()
    if role in ROLES:
        return role
    if mode == "teach":
        return "teach"
    if mode == "command":
        return "command"
    return "watch"


def ai_daily_cap() -> int:
    try:
        val = int(os.environ.get("TRADER_AI_DAILY_CAP", "") or AI_DAILY_CAP_DEFAULT)
    except ValueError:
        val = AI_DAILY_CAP_DEFAULT
    return max(1, min(val, AI_DAILY_CAP_MAX))


def reset_for_tests() -> None:
    global _ai_day, _ai_calls_today
    _hits.clear()
    _ai_day, _ai_calls_today = None, 0


def check_rate_limit(user_id: str, now: Optional[float] = None) -> bool:
    """True when the request may proceed. Sliding burst window."""
    now = time.time() if now is None else now
    bucket = [t for t in _hits.get(user_id, []) if now - t < BURST_WINDOW_SECONDS]
    if len(bucket) >= BURST_LIMIT:
        _hits[user_id] = bucket
        return False
    bucket.append(now)
    _hits[user_id] = bucket
    return True


def ai_budget_available() -> bool:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return _ai_day != today or _ai_calls_today < ai_daily_cap()


def _spend_ai_budget() -> None:
    global _ai_day, _ai_calls_today
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if _ai_day != today:
        _ai_day, _ai_calls_today = today, 0
    _ai_calls_today += 1


# ---------------------------------------------------------------- context

def _agent(ctx: Dict[str, Any], agent_id: str) -> Dict[str, Any]:
    for a in ctx.get("agents") or []:
        if isinstance(a, dict) and a.get("agent_id") == agent_id:
            return a
    return {}


def context_digest(ctx: Dict[str, Any], operator_text: str,
                   journal: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compact, honest digest of the real surfaces. Values are copied,
    never derived into new prices/signals; missing stays missing."""
    agents = []
    for a in ctx.get("agents") or []:
        if not isinstance(a, dict):
            continue
        agents.append({
            "agent_id": a.get("agent_id"),
            "label": a.get("label"),
            "status": a.get("status"),
            "record_count": a.get("record_count"),
            "classifications": a.get("classifications"),
            "note": a.get("note"),
            "last_records": (a.get("records") or [])[-2:],
        })
    signed = ctx.get("signed_reports") or {}
    sources = []
    for a in agents:
        rec = (a.get("last_records") or [{}])[-1] if a.get("last_records") else {}
        sources.append({
            "source": f"agent-context:{a.get('agent_id')}",
            "status": a.get("status"),
            "as_of": rec.get("as_of") or rec.get("date")
                     or ctx.get("generated_at"),
        })
    sources.append({"source": "operator/state",
                    "status": "available" if operator_text else "UNAVAILABLE",
                    "as_of": ctx.get("generated_at")})
    sources.append({"source": "paper-bridge/journal",
                    "status": "available" if journal else "UNAVAILABLE",
                    "as_of": ctx.get("generated_at")})
    return {
        "sources": sources,
        "labels": list(LABELS),
        "permissions": dict(PERMISSIONS),
        "generated_at": ctx.get("generated_at"),
        "paper_only": True,
        "supporting_only": True,
        "trade_permission": False,
        "bars_supplied": ctx.get("bars_supplied"),
        "agents": agents,
        "signed_reports": {
            "status": signed.get("status"),
            "signed_count": signed.get("signed_count"),
            "unsigned_count": signed.get("unsigned_count"),
        },
        "operator_state": operator_text or "(operator state unavailable)",
        "journal_recent": journal[-8:],
    }


async def assemble_context(operator_text: str) -> Dict[str, Any]:
    """Run one real agent cycle + journal read. Every source is
    isolated: a failure becomes an honest absence, never a 500 and
    never a fabricated record. Mirrors agent_context_api's cycle."""
    bars, tick, fetched_at, status, journal_rows = [], None, None, None, []
    try:
        from market_feed import get_bars, get_last
        bars = get_bars()
        tick = get_last()
        fetched_at = (tick or {}).get("fetched_at")
    except Exception as exc:
        logger.warning("trader-intel feed read failed: %s", exc)
    try:
        import paper_bridge_api as _pb
        bridge = _pb.get_bridge()
        status = bridge.status()
        journal_rows = (_pb.read_journal_rows(bridge.db_path, 50)
                        .get("journal", {}).get("entries", []))
    except Exception as exc:
        logger.warning("trader-intel bridge read failed: %s", exc)
    gamma = None
    try:
        from gamma_api import _fetch_levels
        gamma = await _fetch_levels()
    except Exception as exc:
        logger.warning("trader-intel gamma read failed: %s", exc)
        gamma = {"status": "NO_DATA",
                 "attempts": [{"source": "gamma_api",
                               "result": type(exc).__name__}]}
    analyst_calls = None
    try:
        from analyst_ai import calls_today
        analyst_calls = calls_today()
    except Exception:
        pass
    from agent_context_api import build_agent_context
    ctx = build_agent_context(bars=bars, tick=tick,
                              bars_fetched_at=fetched_at, status=status,
                              journal=journal_rows, gamma=gamma,
                              analyst_calls_today=analyst_calls)
    # Journal rows are dicts from the bridge; keep only small fields.
    journal = []
    for row in journal_rows[-8:]:
        if isinstance(row, dict):
            journal.append({k: row.get(k) for k in
                            ("kind", "event", "reason", "side", "price",
                             "pnl", "created_at", "ts") if k in row})
    return context_digest(ctx, operator_text, journal)


# ------------------------------------------------------- scripted answers

_TOUR = {
    "en": [
        "Dashboard tour (paper Command Center):",
        "• Header + FREE banner: session identity and the free-education promise.",
        "• Execution strip: paper price, signal card and chart-mode switcher (Standard / Footprint / Delta / Volume Profile / DOM). DOM is an ESTIMATED tape ladder, not true depth.",
        "• MNQ Terminal: 1m ENTRY top → 5m → 15m RANGE bottom (founder layout). Red line = VWAP (location), white line = EMA21 (spine), orange = last price. Volume bubbles are ESTIMATED from bar volume — not BigTrades tick prints. Feed label says DELAYED unless a licensed real-time tape is connected; RSI is not shown by default (founder layout).",
        "• Signal engine + Agent Context: A1 Director brief over A2–A9 evidence (feed truth, DOM estimate, footprint/delta estimate, volume/candle class, gamma delayed, cross-market, validation, risk sentinel). Supporting only — no agent grants trade permission.",
        "• MNQ AI Connect Oversight: governance section — system health, agent registry/assignments, progress, trades/journal, discrepancies, audit trail. Observe-and-report only, no trading authority.",
        "• THE ENFORCER (this slot, three-in-one): 1 TEACH school/deep lesson, 2 WATCH dashboard/market + research, 3 COMMAND search/buy/sell paper confirmation only. Teacher slot opens M&Q University lessons separately. DISPLAY-ONLY entry/TP lines are not journal trades.",
        "• Checklist, journal and More Tools: discipline and review. Everything here is PAPER; real-money trading is a future program behind separate written gates (platform approval, risk limits, founder authorization); Apex evaluations stay manual-only, untouched by AI — nothing on this screen arms or places a real order.",
    ],
    "es": [
        "Recorrido del panel (Command Center paper):",
        "• Encabezado + banner FREE: identidad de la sesión y la promesa de educación gratuita.",
        "• Franja de ejecución: precio paper, tarjeta de señal y selector de gráfico (Standard / Footprint / Delta / Volume Profile / DOM). El DOM es una escalera de cinta ESTIMADA, no profundidad real.",
        "• Terminal MNQ: 1m ENTRADA arriba → 5m → 15m RANGO abajo (diseño del fundador). Línea roja = VWAP (ubicación), línea blanca = EMA21 (columna), naranja = último precio. Las burbujas de volumen son ESTIMADAS desde el volumen de la vela — no son impresiones BigTrades. La etiqueta del feed dice DELAYED salvo que haya una cinta licenciada en tiempo real; el RSI no se muestra por defecto (diseño del fundador).",
        "• Motor de señales + Contexto de Agentes: resumen del Director A1 sobre la evidencia A2–A9 (verdad del feed, DOM estimado, footprint/delta estimado, clase de volumen/vela, gamma retrasado, entre mercados, validación, centinela de riesgo). Solo apoyo — ningún agente otorga permiso para operar.",
        "• Supervisión MNQ AI Connect: sección de gobernanza — salud del sistema, registro/asignaciones de agentes, progreso, operaciones/diario, discrepancias, auditoría. Solo observa e informa, sin autoridad de operación.",
        "• EL EJECUTOR (este espacio, tres en uno): 1 ENSEÑA escuela/lección profunda, 2 VIGILA panel/mercado + investigación, 3 COMANDO buscar/comprar/vender solo confirmación paper. El espacio Teacher abre las lecciones de M&Q University por separado. Las líneas DISPLAY-ONLY no son operaciones del diario.",
        "• Checklist, diario y Más Herramientas: disciplina y revisión. Todo aquí es PAPER; operar con dinero real es un programa futuro detrás de puertas escritas separadas (aprobación de plataforma, límites de riesgo, autorización del fundador); las evaluaciones Apex siguen manuales sin IA — nada en esta pantalla arma ni coloca una orden real.",
    ],
}


def _director_line(digest: Dict[str, Any], lang: str) -> str:
    a1 = _agent({"agents": digest.get("agents")}, "A1")
    for rec in a1.get("last_records") or []:
        summary = (rec.get("summary") or {}).get(lang)
        if summary:
            return summary
    return ("Director brief unavailable this cycle." if lang == "en"
            else "Resumen del Director no disponible en este ciclo.")


def _agent_lines(digest: Dict[str, Any], lang: str) -> List[str]:
    lines = []
    for a in digest.get("agents") or []:
        label = (a.get("label") or {}).get(lang) or a.get("agent_id")
        recs = "records" if lang == "en" else "registros"
        lines.append(f"• {label}: {a.get('status')} "
                     f"({a.get('record_count')} {recs})")
    return lines


def _gamma_line(digest: Dict[str, Any], lang: str) -> str:
    a6 = _agent({"agents": digest.get("agents")}, "A6")
    rec = (a6.get("last_records") or [{}])[-1]
    if not rec or rec.get("classification") in (None, "NO_DATA"):
        return ("Gamma (A6, delayed/supporting): NO_DATA this cycle — "
                "stated, not invented." if lang == "en" else
                "Gamma (A6, retrasado/de apoyo): NO_DATA en este ciclo — "
                "se declara, no se inventa.")
    return (f"Gamma (A6, delayed/supporting): spot={rec.get('spot')} "
            f"flip={rec.get('gamma_flip')} call_wall={rec.get('call_wall')} "
            f"put_wall={rec.get('put_wall')} as_of={rec.get('as_of')}.")


def _journal_line(digest: Dict[str, Any], lang: str) -> str:
    rows = digest.get("journal_recent") or []
    if not rows:
        return ("Paper journal: no recent entries readable." if lang == "en"
                else "Diario paper: sin entradas recientes legibles.")
    kinds = ", ".join(str(r.get("kind") or r.get("event") or "?")
                      for r in rows[-5:])
    return (f"Paper journal, latest entries: {kinds}." if lang == "en"
            else f"Diario paper, entradas recientes: {kinds}.")


def _sources_line(digest: Dict[str, Any], lang: str) -> str:
    parts = [f"{src.get('source')} as_of={src.get('as_of') or 'UNAVAILABLE'}"
             f" ({src.get('status')})"
             for src in digest.get("sources") or []]
    head = "Fuentes: " if lang == "es" else "Sources: "
    tail = ("Etiquetas: DELAYED \u00b7 ESTIMATED DOM/footprint/bubbles \u00b7 "
            "UNVERIFIABLE/NO_DATA donde los agentes lo declaran \u00b7 "
            "SCRIPTED/CONTEXT. Solo lectura \u2014 sin herramientas de escritura."
            if lang == "es" else
            "Labels: DELAYED \u00b7 ESTIMATED DOM/footprint/bubbles \u00b7 "
            "UNVERIFIABLE/NO_DATA where agents state it \u00b7 "
            "SCRIPTED/CONTEXT. Read-only \u2014 no write tools.")
    return head + "; ".join(parts) + ". " + tail



# ------------------------------------------------- conversation focus
# Founder Dec 20, 2026: "Enforcer works but the answer is off track /
# too much — dumping research, journal, gamma, records." Both
# characters, EN/ES: recognize the exact question/intent (including
# search/research + its topic), direct answer first, concise spoken
# summary (~2-4 sentences), stay on topic, no journal/gamma/record
# dump unless asked, details only on request, one follow-up offer.
CONVERSATION_RULES = (
    "Conversation rules (founder Dec 20): answer the EXACT question "
    "asked — recognize its intent and, for a search/research ask, "
    "its topic — with the direct answer in the first sentence. "
    "Keep the whole answer to 2-4 short sentences (it is spoken "
    "aloud) unless the user explicitly asks for more detail, a "
    "full summary, or a tour. Stay on that one topic: do NOT dump "
    "research, journal entries, gamma levels, agent records or "
    "operator state unless the question asked for them. End with "
    "one short follow-up offer on the same topic instead of "
    "adding unasked sections. If the question is unclear, say the "
    "closest grounded read in one sentence and ask which part "
    "they mean. "
)


def wants_details(question: str) -> bool:
    q = (question or "").lower()
    return bool(re.search(
        r"\b(more|details?|detailed|full|everything|all (the )?"
        r"(agents|records|details)|deep dive|expand|elaborate|"
        r"in depth|más|mas|detalles?|detallado|completo|todo|"
        r"todos los (agentes|registros)|profundiza|amplía|amplia)\b", q))


def classify_intent(question: str) -> str:
    """Exact-question intent, specific-first (mirrors the frontend
    conversationFocus.js so both paths answer the same way)."""
    q = (question or "").strip().lower()
    if not q:
        return "generic"
    if re.fullmatch(
            r"(more|tell me more|explain more|go deeper|details|"
            r"full details|más|mas|dime más|dime mas|cuéntame más|"
            r"cuentame mas|detalles|más detalle|mas detalle|"
            r"profundiza)[.!?]*", q):
        return "details"
    if (re.search(r"\b(buy|sell|compra|comprar|vende|vender)\b", q)
            and re.search(r"\b(paper|training|entrenamiento|stop|"
                          r"target|objetivo)\b", q)):
        return "command_card"
    if re.search(r"\b(search|research|look for|find|investigate|"
                 r"busca|buscar|investiga|investigar|encuentra)\b", q):
        if re.search(r"gamma|flip|wall|muro", q):
            return "gamma"
        if re.search(r"journal|diario|trade|operaci", q):
            return "journal"
        if re.search(r"agent|agente", q):
            return "agents_attention"
        return "search_research"
    if re.search(r"ema|cruce|cross", q) and re.search(
            r"cross|cruce|crossing|cruz", q):
        return "ema_cross"
    if re.search(r"which agents|agents? (need|needing|require) "
                 r"attention|qué agentes|que agentes|"
                 r"agentes.*(atención|atencion|necesitan)", q):
        return "agents_attention"
    if re.search(r"journal|diario|last (paper )?trade|"
                 r"última operación|ultima operacion|my trades|"
                 r"mis operaciones|p&l|pnl|historial", q):
        return "journal"
    if re.search(r"gamma|flip|call wall|put wall|muro", q):
        return "gamma"
    if re.search(r"indicators?|indicadores?|\bvwap\b|"
                 r"\bema ?(8|21)?\b|bubbles?|burbujas?|\brsi\b", q):
        return "indicators"
    if re.search(r"\bdom\b|footprint|\bdelta\b|volume profile|"
                 r"\bdepth\b|profundidad|display-only", q):
        return "dom"
    if re.search(r"oversight|\bconnect\b|governance|supervisi|"
                 r"gobernanza|protector", q):
        return "oversight"
    if re.search(r"\bfeed\b|stale|delayed|retras|frescura|fresh|"
                 r"\btape\b|cinta|live data|datos en vivo", q):
        return "feed"
    if re.search(r"flat|position|posici|armed|armado|paused|"
                 r"pausado|session|sesi", q):
        return "position"
    if re.search(r"risk|riesgo|369|600|limits?|límites|limites", q):
        return "risk"
    if re.search(r"agents?|agentes?|director|sentinel|centinela|"
                 r"\ba[1-9]\b", q):
        return "agents"
    if re.search(r"why.*wait|por qué.*esper|por que.*esper|"
                 r"\bwait\b|esperar|espera|no trade|sin operar", q):
        return "wait"
    if re.search(r"teach|lesson|setup|enséñame|enseña|lección|"
                 r"leccion|configuraci", q):
        if re.fullmatch(r"(teach me|teach|enséñame|enseña|"
                        r"lección|leccion)[.!?]*", q):
            return "generic"
        return "teach_topic"
    if re.search(r"university|universidad|\blearn\b|aprend|"
                 r"teacher|maestro", q):
        return "university"
    if re.search(r"real money|live money|dinero real|apex|"
                 r"prop firm", q):
        return "live_money"
    if re.search(r"who are you|quién eres|quien eres|help|ayuda|"
                 r"can you do|puedes hacer", q):
        return "help"
    if re.search(r"happening|looking at|pasando|qué pasa|"
                 r"que pasa|mirando", q):
        return "happening"
    if re.search(r"price|precio|chart|gráfic|grafic|candle|vela", q):
        return "charts"
    if re.fullmatch(r"(summary|resumen|research|investigación|"
                    r"investigacion|tour|recorrido|brief me|"
                    r"resúmeme|resumeme)[.!?]*", q):
        return "generic"
    return "unknown"


_OFFERS = {
    "en": {
        "indicators": "Want the EMA cross or the bubbles next?",
        "ema_cross": "Want me to show the indicators on the chart?",
        "agents_attention": "Want the full agent list, or one agent in detail?",
        "agents": "Want only the ones needing attention?",
        "search_research": "Want me to research one part deeper — feed, agents, or the range?",
        "command_card": "Want me to prepare the card — say the stop and target, then confirm paper?",
        "journal": "Want today's position and P&L too?",
        "gamma": "Want the agents or the feed next?",
        "feed": "Want the indicators or the DOM next?",
        "dom": "Want the charts or the agents next?",
        "oversight": "Want the agents or the journal next?",
        "risk": "Want the journal or today's position next?",
        "position": "Want the journal entries behind that?",
        "wait": "Want me to research this moment, or show the indicators?",
        "teach_topic": "Want an example, or the full lesson?",
        "university": "Want me to open the Teacher slot?",
        "live_money": "Want the paper risk limits instead?",
        "happening": "Want agents, feed, or indicators next?",
        "charts": "Want the indicators explained?",
        "help": "What shall we look at first?",
        "unknown": "Ask me about agents, gamma, journal/position, why WAIT, or price/VWAP/EMA — which one?",
        "generic": "Want more detail on any part?",
        "details": "Want me to go deeper on one part?",
    },
    "es": {
        "indicators": "¿Seguimos con el cruce EMA o las burbujas?",
        "ema_cross": "¿Te muestro los indicadores en la gráfica?",
        "agents_attention": "¿La lista completa de agentes, o uno en detalle?",
        "agents": "¿Solo los que necesitan atención?",
        "search_research": "¿Investigo una parte más a fondo — feed, agentes o el rango?",
        "command_card": "¿Preparo la tarjeta — di el stop y el objetivo, y luego confirmo paper?",
        "journal": "¿También la posición y el P&L de hoy?",
        "gamma": "¿Seguimos con los agentes o el feed?",
        "feed": "¿Indicadores o DOM?",
        "dom": "¿Seguimos con las gráficas o los agentes?",
        "oversight": "¿Seguimos con los agentes o el diario?",
        "risk": "¿El diario o la posición de hoy?",
        "position": "¿Las entradas del diario detrás de eso?",
        "wait": "¿Investigo este momento o te muestro los indicadores?",
        "teach_topic": "¿Un ejemplo, o la lección completa?",
        "university": "¿Abro el espacio Teacher?",
        "live_money": "¿Mejor los límites de riesgo paper?",
        "happening": "¿Agentes, feed o indicadores?",
        "charts": "¿Explico los indicadores?",
        "help": "¿Qué miramos primero?",
        "unknown": "Pregúntame por agentes, gamma, diario/posición, por qué ESPERAR, o precio/VWAP/EMA — ¿cuál?",
        "generic": "¿Más detalle de alguna parte?",
        "details": "¿Profundizo en una parte?",
    },
}


def _offer(intent: str, lang: str) -> str:
    table = _OFFERS.get(lang) or _OFFERS["en"]
    return table.get(intent) or table["generic"]


def _attention_line(digest: Dict[str, Any], lang: str) -> str:
    att = [a for a in digest.get("agents") or []
           if str(a.get("status", "")).upper()
           not in ("OK", "READY", "ESTIMATED")]
    if not att:
        return ("No agents need attention this cycle." if lang == "en"
                else "Ningún agente necesita atención en este ciclo.")
    lst = ", ".join(f"{a.get('agent_id')}={a.get('status')}"
                    for a in att)
    return (f"Agents needing attention: {lst}." if lang == "en"
            else f"Agentes que necesitan atención: {lst}.")


def _first_sentence(text: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+", str(text or "").strip())
    return parts[0] if parts else str(text or "")


def _intent_answer(intent: str, digest: Dict[str, Any],
                   lang: str) -> List[str]:
    """Direct on-topic answer; only that topic's evidence."""
    es = lang == "es"
    offer = _offer(intent, lang)
    if intent == "ema_cross":
        return [
            ("El cruce EMA: la EMA8 azul cruzando sobre la EMA21 "
             "blanca muestra dirección corta alcista, y cruzando "
             "bajo, bajista — contexto, nunca permiso solo."
             if es else
             "The EMA cross: blue EMA8 crossing above white EMA21 "
             "shows short-term direction up, crossing below shows "
             "it down — context, never permission alone."),
            ("Se lee con ubicación: VWAP rojo y el límite 15m "
             "mandan; el centro sigue siendo ESPERAR." if es else
             "Read it with location: red VWAP and the 15m boundary "
             "rule; mid-range is still WAIT."),
            offer]
    if intent == "indicators":
        return [
            ("Indicadores: VWAP rojo ubicación, EMA21 blanca "
             "columna, EMA8 azul línea rápida, naranja último "
             "precio." if es else
             "Indicators: red VWAP location, white EMA21 spine, "
             "blue EMA8 fast line, orange last price."),
            ("Burbujas ESTIMADAS desde la cinta retrasada, no "
             "BigTrades; nunca dan permiso solos." if es else
             "Bubbles ESTIMATED from the delayed tape, not "
             "BigTrades; they never give permission alone."),
            offer]
    if intent in ("agents_attention", "agents"):
        return [_attention_line(digest, lang),
                ("Solo apoyo, trade_permission=false; ninguno "
                 "puede operar." if es else
                 "Supporting-only, trade_permission=false; none "
                 "of them can trade."),
                offer]
    if intent == "search_research":
        return [
            (("Investigación MNQ (evidencia, no llamada "
              "direccional): " if es else
              "MNQ research (evidence, not a directional call): ")
             + _first_sentence(_director_line(digest, lang))),
            _attention_line(digest, lang),
            ("Verifica frescura del feed y límite 15m o centro "
             "(centro = ESPERAR)." if es else
             "Verify feed freshness and 15m boundary or mid-range "
             "(mid-range = WAIT)."),
            offer]
    if intent == "command_card":
        return [
            ("Puedo preparar una tarjeta paper/entrenamiento de "
             "1 MNQ con verificaciones visibles; nada se envía "
             "hasta que digas confirmo paper." if es else
             "I can prepare a 1 MNQ paper/training card with "
             "visible risk checks; nothing is sent until you say "
             "confirm paper."),
            ("Sin bróker, sin Apex, sin dinero real; $369 "
             "máximo, $600 diario." if es else
             "No broker, no Apex, no live money; $369 max, "
             "$600 daily."),
            offer]
    if intent == "journal":
        return [_journal_line(digest, lang),
                ("Los números del diario son la verdad; las "
                 "líneas en pantalla son DISPLAY-ONLY." if es else
                 "Journal numbers are the truth; screen lines "
                 "are DISPLAY-ONLY, not trades."),
                offer]
    if intent == "gamma":
        return [_gamma_line(digest, lang),
                ("Gamma es estructura retrasada de apoyo, no una "
                 "señal." if es else
                 "Gamma is delayed supporting structure, not a "
                 "signal."),
                offer]
    if intent == "feed":
        return [_first_sentence(_director_line(digest, lang)),
                ("La cinta es DELAYED/suministrada, no CME en "
                 "tiempo real; cinta vieja = ESPERAR." if es else
                 "The tape is DELAYED/supplied, not real-time "
                 "CME; stale tape means WAIT."),
                offer]
    if intent == "dom":
        return [
            ("DOM/Footprint/Delta/Volume Profile son ESTIMADOS "
             "desde la cinta retrasada — el DOM no es profundidad "
             "real y las burbujas no son BigTrades." if es else
             "DOM/Footprint/Delta/Volume Profile are ESTIMATED "
             "from the delayed tape — DOM is not true depth and "
             "bubbles are not BigTrades."),
            offer]
    if intent == "oversight":
        return [
            ("Connect Oversight: salud, registro/asignaciones, "
             "progreso, discrepancias y auditoría — solo observa "
             "e informa, sin autoridad de operación." if es else
             "Connect Oversight: health, registry/assignments, "
             "progress, discrepancies and audit — "
             "observe-and-report only, no trading authority."),
            offer]
    if intent == "risk":
        return [
            ("Riesgo paper Estrategia B: 1 MNQ, $369 máximo por "
             "operación con comisiones, $600 pérdida diaria "
             "máxima, stop nunca ampliado, objetivo en el límite "
             "opuesto 15m." if es else
             "Strategy B paper risk: 1 MNQ, $369 max planned "
             "risk per trade incl. fees, $600 daily max loss, "
             "stop never widened, target at the opposite 15m "
             "boundary."),
            offer]
    if intent == "position":
        return [str(digest.get("operator_state")), offer]
    if intent == "wait":
        return [_first_sentence(_director_line(digest, lang)),
                ("ESPERAR disciplinado es seguir las reglas: "
                 "centro del rango, conflicto de temporalidades, "
                 "feed retrasado o riesgo fuera del límite."
                 if es else
                 "A disciplined WAIT is rule-following: "
                 "mid-range, timeframe conflict, stale feed, or "
                 "risk outside the cap."),
                offer]
    if intent == "teach_topic":
        return [
            ("Enseñanza profunda (evidencia → interpretación → "
             "riesgo → lección): límite 15m o centro (centro = "
             "ESPERAR), chequeo $369/$600, sin llamada "
             "direccional." if es else
             "Deep teaching (evidence → interpretation → risk → "
             "lesson): 15m boundary or mid-range (mid-range = "
             "WAIT), $369/$600 check, no directional call."),
            offer]
    if intent == "university":
        return [
            ("M&Q University es el espacio TEACHER: lecciones "
             "EN/ES, solo educación, sin datos de operaciones."
             if es else
             "M&Q University is the TEACHER slot: EN/ES lessons, "
             "education-only, no trade data."),
            offer]
    if intent == "live_money":
        return [
            ("Paper ahora. Dinero real: programa futuro detrás "
             "de puertas escritas separadas; Apex solo manual, "
             "sin IA." if es else
             "Paper now. Real money is a future program behind "
             "separate written gates; Apex manual-only, "
             "untouched by AI."),
            offer]
    if intent == "help":
        return [
            ("Soy EL EJECUTOR, solo paper: 1 ENSEÑA, 2 VIGILA, "
             "3 COMANDO, por voz o texto." if es else
             "I am THE ENFORCER, paper only: 1 TEACH, 2 WATCH, "
             "3 COMMAND, by voice or text."),
            offer]
    if intent in ("happening", "charts"):
        return [_first_sentence(_director_line(digest, lang)),
                offer]
    return [_first_sentence(_director_line(digest, lang)),
            _offer("unknown", lang)]


def _details_answer(digest: Dict[str, Any],
                    lang: str) -> List[str]:
    """Fuller picture — only when details were requested."""
    signed = digest.get("signed_reports") or {}
    signed_line = (
        f"Signed agent reports: {signed.get('signed_count')}/9 "
        f"({signed.get('status')})." if lang == "en" else
        f"Informes firmados: {signed.get('signed_count')}/9 "
        f"({signed.get('status')}).")
    return ([_director_line(digest, lang)]
            + _agent_lines(digest, lang)
            + [_gamma_line(digest, lang),
               _journal_line(digest, lang),
               str(digest.get("operator_state")),
               signed_line,
               _offer("details", lang)])


def scripted_answer(mode: str, question: str, digest: Dict[str, Any],
                    lang: str) -> str:
    """Deterministic SCRIPTED/CONTEXT answer composed only from the
    digest. Used whenever AI is unavailable; labeled as such."""
    head = {
        "en": f"[SCRIPTED/CONTEXT · {mode} · paper only · "
              f"generated {digest.get('generated_at')}]",
        "es": f"[SCRIPTED/CONTEXT · {mode} · solo paper · "
              f"generado {digest.get('generated_at')}]",
    }[lang]
    # Conversation focus (Dec 20): a specific question wins over
    # mode — direct on-topic answer, no dump. Details on request.
    _intent = classify_intent(question)
    if _intent == "details" or (wants_details(question)
                                 and _intent != "generic"):
        return "\n".join([head] + _details_answer(digest, lang)
                          + ["", _sources_line(digest, lang), "",
                             DISCLAIMER[lang]])
    if _intent != "generic":
        return "\n".join([head] + _intent_answer(_intent, digest, lang)
                          + ["", _sources_line(digest, lang), "",
                             DISCLAIMER[lang]])
    if mode == "teach":
        if lang == "en":
            body = [
                "TEACH — Enforcer school intelligence (Teacher stays "
                "separate in M&Q University):",
                "Deep lesson: evidence -> interpretation -> risk -> "
                "journal. First agent/feed/gamma evidence; then 15m "
                "range boundary or mid-range (mid-range = WAIT); then "
                "risk (1 MNQ, structural stop inside $369, target at "
                "the opposite boundary, $600 daily max); finally the "
                "journal lesson.",
                _director_line(digest, lang),
                "No directional call, no trade permission. Full school "
                "lessons live in the TEACHER slot.",
            ]
        else:
            body = [
                "ENSEÑA — inteligencia de escuela del Ejecutor (Teacher "
                "sigue separado en M&Q University):",
                "Lección profunda: evidencia -> interpretación -> riesgo "
                "-> diario. Primero agentes/feed/gamma; luego límite del "
                "rango 15m o centro (centro = ESPERAR); después riesgo "
                "(1 MNQ, stop estructural dentro de $369, objetivo en el "
                "límite opuesto, $600 diario máximo); por último la "
                "lección del diario.",
                _director_line(digest, lang),
                "Sin llamada direccional, sin permiso para operar. Las "
                "lecciones completas viven en el espacio TEACHER.",
            ]
        return "\n".join([head] + body + ["", _sources_line(digest, lang), "", DISCLAIMER[lang]])
    if mode == "command":
        if lang == "en":
            body = [
                "COMMAND — search / buy / sell, paper/training only:",
                "Search returns research evidence, not an order. Buy/sell "
                "only prepares a 1 MNQ card with visible risk checks; "
                "nothing is sent until the trader says confirm paper. "
                "This chat never executes. No broker, no Apex, no live money.",
                _attention_line(digest, lang),
                _offer("command_card", lang),
            ]
        else:
            body = [
                "COMANDO — buscar / comprar / vender, solo paper/entrenamiento:",
                "Buscar devuelve evidencia de investigación, no una orden. "
                "Comprar/vender solo prepara una tarjeta de 1 MNQ con "
                "verificaciones de riesgo visibles; nada se envía hasta "
                "que el trader diga confirmo paper. Este chat nunca "
                "ejecuta. Sin bróker, sin Apex, sin dinero real.",
                _attention_line(digest, lang),
                _offer("command_card", lang),
            ]
        return "\n".join([head] + body + ["", _sources_line(digest, lang), "", DISCLAIMER[lang]])
    if mode == "tour":
        live_head = ("What is happening right now:" if lang == "en"
                     else "Qué está pasando ahora mismo:")
        body = ([live_head, _director_line(digest, lang),
                 _gamma_line(digest, lang), _journal_line(digest, lang),
                 str(digest.get("operator_state")), ""] + _TOUR[lang])
        return "\n".join([head] + body + ["", _sources_line(digest, lang), "", DISCLAIMER[lang]])
    if mode == "summary":
        signed = digest.get("signed_reports") or {}
        signed_line = (
            f"Signed agent reports: {signed.get('signed_count')}/9 "
            f"({signed.get('status')})." if lang == "en" else
            f"Informes de agentes firmados: {signed.get('signed_count')}/9 "
            f"({signed.get('status')}).")
        body = [_director_line(digest, lang), ""]
        body += _agent_lines(digest, lang)
        body += ["", _gamma_line(digest, lang), _journal_line(digest, lang),
                 signed_line, "",
                 ("Operator state:" if lang == "en" else "Estado del operador:"),
                 str(digest.get("operator_state"))]
        return "\n".join([head] + body + ["", _sources_line(digest, lang), "", DISCLAIMER[lang]])
    if mode == "research":
        attention = [a for a in digest.get("agents") or []
                     if str(a.get("status", "")).upper() not in
                     ("OK", "READY", "ESTIMATED")]
        att = ", ".join(f"{a.get('agent_id')}={a.get('status')}"
                        for a in attention) or ("none" if lang == "en"
                                                 else "ninguno")
        if lang == "en":
            body = [
                "Research read (evidence, not a directional call):",
                _director_line(digest, lang),
                f"Agents needing attention: {att}.",
                "What to verify before trusting this moment: A2 feed "
                "freshness, A8 discrepancies (claims that failed "
                "re-derivation must not be relied on), A7 cross-market "
                "leg availability, and whether price is at a 15m range "
                "boundary or mid-range (mid-range = WAIT in Strategy B).",
                "DOM/footprint/volume bubbles are ESTIMATED from bars, "
                "not true depth or tick prints. Paper now; real money "
                "only behind separate written gates.",
            ]
        else:
            body = [
                "Lectura de investigación (evidencia, no una llamada direccional):",
                _director_line(digest, lang),
                f"Agentes que necesitan atención: {att}.",
                "Qué verificar antes de confiar en este momento: frescura "
                "del feed (A2), discrepancias de A8 (las afirmaciones que "
                "fallaron la re-derivación no deben usarse), disponibilidad "
                "de la pata entre mercados (A7), y si el precio está en un "
                "límite del rango de 15m o en el centro (centro = ESPERAR "
                "en la Estrategia B).",
                "DOM/footprint/burbujas de volumen son ESTIMADOS desde "
                "velas, no profundidad real ni impresiones tick. Paper "
                "ahora; dinero real solo detrás de puertas escritas separadas.",
            ]
        return "\n".join([head] + body + ["", _sources_line(digest, lang), "", DISCLAIMER[lang]])
    # moment: keyword-grounded Q&A over the digest
    q = (question or "").lower()
    parts: List[str] = []
    if re.search(r"happening|looking at|walk|tour|pasando|mirando|recorrido|qué pasa|que pasa", q):
        parts.append(_director_line(digest, lang))
        parts.append(_gamma_line(digest, lang))
        parts.append(_journal_line(digest, lang))
        parts.append(str(digest.get("operator_state")))
    if re.search(r"dom|footprint|delta|volume profile|depth|profundidad", q):
        parts.append(
            "DOM/Footprint/Delta/Volume Profile: ESTIMATED from the "
            "delayed tape — DOM is not true depth, bubbles are not "
            "BigTrades, DISPLAY-ONLY lines are not journal trades."
            if lang == "en" else
            "DOM/Footprint/Delta/Volume Profile: ESTIMADOS desde la "
            "cinta retrasada — el DOM no es profundidad real, las "
            "burbujas no son BigTrades, DISPLAY-ONLY no es del diario.")
    if re.search(r"oversight|connect|governance|supervisi|gobernanza", q):
        parts.append(
            "Connect Oversight: health, agent registry/assignments, "
            "progress, trades/journal, discrepancies, audit — "
            "observe-and-report only, no trading authority."
            if lang == "en" else
            "Connect Oversight: salud, registro/asignaciones, progreso, "
            "operaciones/diario, discrepancias, auditoría — solo "
            "observa e informa, sin autoridad de operación.")
        parts.append(_director_line(digest, lang))
    if re.search(r"risk|riesgo|369|600|limit|límite|limite", q):
        parts.append(
            "Strategy B paper risk: 1 MNQ, $369 max planned risk/trade "
            "incl. fees, $600 daily max loss, stop never widened."
            if lang == "en" else
            "Riesgo paper Estrategia B: 1 MNQ, $369 máximo por "
            "operación con comisiones, $600 pérdida diaria máxima, "
            "stop nunca ampliado.")
        parts.append(str(digest.get("operator_state")))
    if re.search(r"gamma|flip|wall", q):
        parts.append(_gamma_line(digest, lang))
    if re.search(r"journal|diario|trade|operaci|p&l|pnl|position|posici", q):
        parts.append(_journal_line(digest, lang))
        parts.append(str(digest.get("operator_state")))
    if re.search(r"agent|agente|director|summary|resumen|status|estado", q):
        parts.append(_director_line(digest, lang))
        parts += _agent_lines(digest, lang)
    if re.search(r"why|por qu|wait|esper|no trade|sin operar|signal|señal", q):
        parts.append(_director_line(digest, lang))
        parts.append(
            "A disciplined WAIT is rule-following: mid-range, timeframe "
            "conflict, stale feed, or risk that does not fit the cap all "
            "mean stand aside. No agent here grants trade permission."
            if lang == "en" else
            "Una ESPERA disciplinada es seguir las reglas: centro del "
            "rango, conflicto de temporalidades, feed retrasado o riesgo "
            "que no cabe en el límite significan quedarse fuera. Ningún "
            "agente aquí otorga permiso para operar.")
    if re.search(r"price|precio|vwap|ema|chart|gráfic|grafic", q):
        parts.append(str(digest.get("operator_state")))
        parts.append(
            "Chart match: red = VWAP (location), white = EMA21 (spine), "
            "orange = last price; volume bubbles are ESTIMATED, not "
            "BigTrades. I only quote prices present in the operator "
            "state above — if a price is not there, I do not invent it."
            if lang == "en" else
            "Gráfico: rojo = VWAP (ubicación), blanco = EMA21 (columna), "
            "naranja = último precio; las burbujas de volumen son "
            "ESTIMADAS, no BigTrades. Solo cito precios presentes en el "
            "estado del operador arriba — si un precio no está, no lo invento.")
    if re.search(r"real|live|dinero|money|apex|prop", q):
        parts.append(
            "Paper now. Real-money trading is a future program behind "
            "separate written gates: platform automation approval, risk "
            "limits, and explicit founder authorization. Apex "
            "evaluations stay manual-only and untouched by AI."
            if lang == "en" else
            "Paper ahora. Operar con dinero real es un programa futuro "
            "detrás de puertas escritas separadas: aprobación de "
            "automatización de la plataforma, límites de riesgo y "
            "autorización explícita del fundador. Las evaluaciones Apex "
            "siguen siendo solo manuales, sin IA.")
    if not parts:
        parts = [_director_line(digest, lang), _gamma_line(digest, lang),
                 _journal_line(digest, lang),
                 ("Ask me about: agents, gamma, journal/position, why "
                  "WAIT, price/VWAP/EMA, or use Summary / Research / Tour."
                  if lang == "en" else
                  "Pregúntame sobre: agentes, gamma, diario/posición, por "
                  "qué ESPERAR, precio/VWAP/EMA, o usa Resumen / "
                  "Investigación / Recorrido.")]
    return "\n".join([head] + parts + ["", _sources_line(digest, lang), "", DISCLAIMER[lang]])


TEACHER_DISCLAIMER = {
    "en": ("Education and simulation only — not financial advice, not "
           "a signal, no profit promises. Teacher trade_permission="
           "false: I never buy, sell, arm, flatten or approve "
           "anything. Execution practice crosses to THE ENFORCER "
           "Command desk (paper/training confirmation only)."),
    "es": ("Solo educación y simulación — no es asesoramiento "
           "financiero, no es una señal, sin promesas de ganancias. "
           "Teacher trade_permission=false: nunca compro, vendo, "
           "armo, cierro ni apruebo nada. La práctica de ejecución "
           "cruza a la mesa COMANDO de EL EJECUTOR (solo confirmación "
           "paper/entrenamiento)."),
}


def teacher_scripted_answer(teacher_role: str, question: str,
                            digest: Dict[str, Any], lang: str) -> str:
    """Deterministic SCRIPTED/CONTEXT Teacher answer: LESSON
    (curriculum), COACH (dashboard/training guide), RESEARCH
    (concepts with evidence labels). Education-only; an execution
    request cross-links to THE ENFORCER, never an order."""
    role = normalize_teacher_role(teacher_role)
    head = f"[SCRIPTED/CONTEXT \u00b7 TEACHER {role} \u00b7 trade_permission=false]"
    q = (question or "").lower()
    if re.search(r"^(buy|sell|close|compra|comprar|vende|vender|cierra)\b|"
                 r"\b(place|execute|arm|flatten|coloca|ejecuta|arma)\b", q):
        body = [("Buying/selling is not my job — I never place or "
                 "prepare orders. Cross to THE ENFORCER (emerald) "
                 "Command desk for paper/training practice with "
                 "explicit confirmation." if lang == "en" else
                 "Comprar/vender no es mi trabajo — nunca coloco ni "
                 "preparo órdenes. Cruza a la mesa COMANDO de EL "
                 "EJECUTOR (esmeralda) para práctica paper/"
                 "entrenamiento con confirmación explícita.")]
        return "\n".join([head] + body + ["", _sources_line(digest, lang),
                                          "", TEACHER_DISCLAIMER[lang]])
    if role == "coach":
        body = (["COACH — dashboard/training guide: ask me to show "
                 "the charts (1m/5m/15m), indicators (red VWAP, white "
                 "EMA21, orange price, ESTIMATED bubbles), DOM "
                 "(ESTIMATED, not true depth), agents A1-A9, Connect "
                 "Oversight, risk ($369/$600 paper) or journal. I "
                 "highlight the real section and coach the reading; "
                 "you press every button."]
                if lang == "en" else
                ["COACH — guía del panel/entrenamiento: pídeme mostrar "
                 "los gráficos (1m/5m/15m), indicadores (VWAP rojo, "
                 "EMA21 blanca, precio naranja, burbujas ESTIMADAS), "
                 "DOM (ESTIMADO, no profundidad real), agentes A1-A9, "
                 "Connect Oversight, riesgo ($369/$600 paper) o "
                 "diario. Resalto la sección real y guío la lectura; "
                 "tú presionas cada botón."])
    elif role == "research":
        body = (["RESEARCH — evidence labels: VERIFIED journal/"
                 "operator reads; DELAYED feed; ESTIMATED DOM/"
                 "footprint/bubbles from bars (not true depth or "
                 "BigTrades); PROPOSED analyst ideas; UNVERIFIABLE "
                 "A7/A8-failed claims; AI INTERPRETATION for any "
                 "narrative, including mine. Never upgrade a label."]
                if lang == "en" else
                ["INVESTIGACIÓN — etiquetas de evidencia: VERIFIED "
                 "diario/operador; DELAYED feed; ESTIMATED DOM/"
                 "footprint/burbujas desde velas (no profundidad real "
                 "ni BigTrades); PROPOSED ideas del analista; "
                 "UNVERIFIABLE afirmaciones A7/A8 fallidas; AI "
                 "INTERPRETATION para cualquier narrativa, incluida "
                 "la mía. Nunca mejores una etiqueta."])
    else:
        body = (["LESSON — Phase I curriculum: 1 Futures "
                 "fundamentals (MNQ $2/point, $0.50/tick) · 2 "
                 "Candlesticks in context · 3 EMA21 spine · 4 VWAP "
                 "location · 5 Market structure / 15m range "
                 "boundaries (mid-range = WAIT) · 6 Risk (1 MNQ, "
                 "$369 max planned, $600 daily, stop never widened) "
                 "· 7 Psychology/journal · 8 Simulation practice. "
                 "Ask a topic for concept -> example -> check "
                 "yourself; full lessons in M&Q University."]
                if lang == "en" else
                ["LECCIÓN — currículo Fase I: 1 Fundamentos de "
                 "futuros (MNQ $2/punto, $0.50/tick) · 2 Velas en "
                 "contexto · 3 Columna EMA21 · 4 Ubicación VWAP · 5 "
                 "Estructura / límites del rango 15m (centro = "
                 "ESPERAR) · 6 Riesgo (1 MNQ, $369 máximo "
                 "planificado, $600 diario, stop nunca ampliado) · 7 "
                 "Psicología/diario · 8 Práctica en simulación. Pide "
                 "un tema: concepto -> ejemplo -> compruébate; "
                 "lecciones completas en M&Q University."])
    return "\n".join([head] + body + ["", _sources_line(digest, lang),
                                      "", TEACHER_DISCLAIMER[lang]])


def teacher_ai_system_prompt(teacher_role: str, lang: str) -> str:
    lang_name = "Spanish" if lang == "es" else "English"
    return (
        "You are the TEACHER of M&Q University inside the Command "
        "Center dashboard: a distinct navy/gold character, warmer "
        "than THE ENFORCER (the separate emerald execution-side "
        "character). Three intelligences: 1 LESSON curriculum "
        "(Phase I: futures, candlesticks, EMA, VWAP, structure/15m "
        "range, risk $369/$600, psychology/journal, simulation; "
        "concept -> example -> check yourself), 2 COACH dashboard/"
        "training guide (explain and point at sections; the student "
        "presses every button), 3 RESEARCH concepts with evidence "
        "labels VERIFIED/ESTIMATED/DELAYED/PROPOSED/UNVERIFIABLE/"
        "AI INTERPRETATION, sources and disagreement. Active "
        "teacher_role=" + normalize_teacher_role(teacher_role) + ". "
        "Answer in " + lang_name + ". Education-only, "
        "trade_permission=false: NEVER buy, sell, prepare orders, "
        "give signals or directional calls; execution requests "
        "cross-link to THE ENFORCER Command desk. Ground claims in "
        "the JSON context and the curriculum; never invent prices, "
        "signals or agent records; label DELAYED feed and ESTIMATED "
        "DOM/footprint/bubbles honestly. No profit promises, no "
        "personalized financial advice, Apex manual-only. "
        + CONVERSATION_RULES +
        "Plain text."
    )


def ai_system_prompt(mode: str, lang: str, role: str = "watch") -> str:
    lang_name = "Spanish" if lang == "es" else "English"
    return (
        "You are THE ENFORCER, three-in-one in the M&Q Command Center: "
        "1 TEACH school/deep lesson, 2 WATCH dashboard/market + "
        "research, 3 COMMAND search/buy/sell desk. TEACHER is a "
        "separate avatar/intelligence in M&Q University, education-"
        "only. Active role=" + normalize_role(role, mode) + ". Paper/"
        "education only; name grants no live execution authority. "
        "Answer in " + lang_name + ", mode=" + mode + ". "
        "Ground every claim ONLY in the JSON context provided (agent-"
        "context A1-A9, signed-report status, gamma, paper journal, "
        "operator state). Never invent prices, signals, levels, or "
        "agent records; if the context lacks it, say so. Name data "
        "labels honestly (PAPER, DELAYED, ESTIMATED — DOM/footprint/"
        "bubbles are estimated from bars, not true depth or BigTrades "
        "tick prints). Chart match: red VWAP, white EMA21, orange last "
        "price, no RSI by default. Summary = brief the moment; "
        "walkthrough/tour = walk the trader step by step through what "
        "is happening now and each panel (charts/indicators, "
        "footprint/delta/DOM estimated, agents A1-A9, Connect "
        "Oversight governance, journal/risk, Teacher slot); "
        "research/search = evidence, disagreements (A8 discrepancies, "
        "A7 unverifiable), and what to verify — never a directional "
        "trade call; teach = evidence -> interpretation -> risk -> "
        "journal lesson, deeper than Teacher because you apply it to "
        "this dashboard/paper trades; command = explain that buy/sell "
        "only prepares a 1 MNQ paper/training card for explicit "
        "confirmation in the frontend — this chat never executes, "
        "never claim an order was placed; tour = explain the dashboard "
        "panels; moment = answer the question about right now. Paper "
        "now; real money only behind separate written gates; Apex "
        "evaluations manual-only, no broker. You cannot place, arm, "
        "flatten, or approve anything live. No profit promises, no "
        "personalized financial advice. " + CONVERSATION_RULES +
        "Plain text."
    )


class TraderBody(BaseModel):
    message: str = Field(default="", max_length=2000)
    mode: str = "moment"
    intelligence_role: str = "watch"
    # Two distinct characters, one gateway: enforcer | teacher.
    persona: str = "enforcer"
    teacher_role: str = "lesson"
    language: str = "en"
    # Prior turns [{q, a}] for conversational follow-ups; bounded.
    history: List[Dict[str, Any]] = Field(default_factory=list)


# ai_fn(system, user, lang) -> (text, source_label) or None
AiFn = Callable[[str, str, str], Awaitable[Optional[Any]]]
ContextFn = Callable[[], Awaitable[Dict[str, Any]]]


def build_trader_router(db: Any, get_current_user, context_fn: ContextFn,
                        ai_fn: Optional[AiFn] = None, logger_: Any = None
                        ) -> APIRouter:
    router = APIRouter(prefix="/trader-intelligence", tags=["ai"])
    log = logger_ or logger

    @router.get("/status")
    async def trader_status() -> Dict[str, Any]:
        """Public booleans/labels only — never key values."""
        ai_configured = False
        try:
            import analyst_ai
            ai_configured = analyst_ai.connected()
        except Exception:
            pass
        if not ai_configured:
            try:
                from copilot import copilot_enabled
                ai_configured = bool(copilot_enabled() and (
                    os.environ.get("EMERGENT_LLM_KEY")
                    or os.environ.get("XAI_API_KEY")))
            except Exception:
                pass
        return {
            "enabled": True,
            "gateway_enabled": gateway_enabled(),
            "permissions": dict(PERMISSIONS),
            "labels": list(LABELS),
            "ai_configured": ai_configured,
            "fallback": SOURCE_SCRIPTED,
            "modes": list(MODES),
            "roles": list(ROLES),
            "personas": list(PERSONAS),
            "teacher_roles": list(TEACHER_ROLES),
            "teacher_trade_permission": False,
            "teacher_separate": True,
            "paper_only": True,
            "trade_permission": False,
        }

    @router.post("/chat")
    async def trader_chat(body: TraderBody, request: Request):
        user = await get_current_user(request, db)
        user_id = str(user.get("user_id") or "unknown")
        if not check_rate_limit(user_id):
            raise HTTPException(status_code=429,
                                detail="Rate limit — wait a minute.")
        lang = normalize_language(body.language)
        mode = normalize_mode(body.mode)
        role = normalize_role(body.intelligence_role, mode)
        persona = normalize_persona(body.persona)
        teacher_role = normalize_teacher_role(body.teacher_role)
        question = (body.message or "").strip()
        digest = await context_fn()

        try:
            from copilot import is_execution_request
            execution = bool(question) and is_execution_request(question)
        except Exception:
            execution = False
        if execution and persona == "teacher":
            return {"answer": teacher_scripted_answer(
                        teacher_role, question, digest, lang),
                    "source": SOURCE_SCRIPTED, "mode": mode,
                    "persona": "teacher", "teacher_role": teacher_role,
                    "intelligence_role": role, "language": lang,
                    "paper_only": True, "trade_permission": False,
                    "permissions": dict(PERMISSIONS),
                    "labels": list(LABELS),
                    "sources": digest.get("sources") or [],
                    "generated_at": digest.get("generated_at")}
        if execution:
            text = scripted_answer("command", question, digest, lang)
            refusal = (
                "I can't place any live order — COMMAND can only "
                "prepare a 1 MNQ paper/training card in the dock for "
                "your explicit confirmation; this chat executes "
                "nothing.\n" if lang == "en" else
                "No puedo colocar ninguna orden real — COMANDO solo "
                "puede preparar una tarjeta paper/entrenamiento de "
                "1 MNQ en el panel para tu confirmación explícita; "
                "este chat no ejecuta nada.\n")
            return {"answer": refusal + text, "source": SOURCE_SCRIPTED,
                    "mode": "command", "intelligence_role": "command",
                    "language": lang, "paper_only": True,
                    "trade_permission": False,
                    "permissions": dict(PERMISSIONS),
                    "labels": list(LABELS),
                    "sources": digest.get("sources") or [],
                    "generated_at": digest.get("generated_at")}

        answer, source = None, SOURCE_SCRIPTED
        if ai_fn is not None and ai_budget_available():
            import json as _json
            hist = [
                {"q": str(h.get("q", ""))[:500],
                 "a": str(h.get("a", ""))[:1000]}
                for h in (body.history or [])[-6:]
                if isinstance(h, dict)]
            user_prompt = (
                f"MODE: {mode}\nINTENT: {classify_intent(question)}"
                f" DETAILS_REQUESTED: {wants_details(question)}\n"
                f"QUESTION: {question or '(no question — brief me)'}\n"
                f"PRIOR TURNS JSON:\n{_json.dumps(hist, default=str)[:4000]}\n"
                f"CONTEXT JSON:\n{_json.dumps(digest, default=str)[:9000]}")
            try:
                system = (teacher_ai_system_prompt(teacher_role, lang)
                          if persona == "teacher"
                          else ai_system_prompt(mode, lang, role))
                result = await ai_fn(system, user_prompt, lang)
            except Exception as exc:  # never leak provider errors/keys
                log.warning("trader-intel AI failed: %s", type(exc).__name__)
                result = None
            if result:
                text, label = result if isinstance(result, tuple) else (result, SOURCE_AI)
                if str(text).strip():
                    _spend_ai_budget()
                    answer = str(text).strip()
                    source = str(label or SOURCE_AI)
        if answer is None:
            answer = (teacher_scripted_answer(teacher_role, question,
                                              digest, lang)
                      if persona == "teacher"
                      else scripted_answer(mode, question, digest, lang))
        if source != SOURCE_SCRIPTED:
            disclaimer = (TEACHER_DISCLAIMER[lang]
                          if persona == "teacher" else DISCLAIMER[lang])
            answer = (f"{answer}\n\n{_sources_line(digest, lang)}"
                      f"\n\n{disclaimer}")
        return {"answer": answer, "source": source, "mode": mode,
                "persona": persona, "teacher_role": teacher_role,
                "intelligence_role": role,
                "language": lang, "paper_only": True,
                "trade_permission": False,
                "permissions": dict(PERMISSIONS),
                "labels": list(LABELS),
                "sources": digest.get("sources") or [],
                "generated_at": digest.get("generated_at")}

    return router
