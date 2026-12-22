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
import asyncio
import copy
import hashlib
import json
import logging
import os
import threading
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
LABELS = ["VERIFIED", "ESTIMATED", "DELAYED", "PROPOSED",
          "UNVERIFIABLE", "AI INTERPRETATION", "NO_DATA",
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
# Advanced intelligence v2 (founder Dec 20): the old 40/day GLOBAL cap
# was exhausted almost immediately, after which every open question
# silently fell back to scripted answers — the main "scripted feel".
# Defaults are rebalanced (400 global / 40 per user) using the AI
# account ALREADY configured server-side; this creates no purchase,
# signup or new subscription. Both caps remain env-tunable spend
# bounds (TRADER_AI_DAILY_CAP / TRADER_AI_USER_DAILY_CAP) the founder
# can lower or raise on the host without a code change. Exact-fact
# answers and shared-cache hits cost zero AI calls.
BURST_LIMIT = 12
BURST_WINDOW_SECONDS = 60
AI_DAILY_CAP_DEFAULT = 400
AI_DAILY_CAP_MAX = 100000
AI_USER_DAILY_CAP_DEFAULT = 40

_hits: Dict[str, List[float]] = {}
_ai_day: Optional[str] = None
_ai_calls_today = 0
_ai_user_day: Dict[str, int] = {}
_budget_lock = threading.Lock()

# Shared snapshot cache: A1-A9/operator/journal context built once per
# TTL for ALL users (single-flight), instead of once per question.
_snapshot: Dict[str, Any] = {"digest": None, "at": 0.0, "version": ""}
_snapshot_lock = asyncio.Lock()
# Answer cache: identical question+intent+context-version reuses the
# exact same grounded answer (scripted or AI) within TTL.
_answer_cache: Dict[str, Dict[str, Any]] = {}
_cache_stats = {"snapshot_hits": 0, "snapshot_builds": 0,
                "answer_hits": 0, "answer_misses": 0,
                "scripted_first": 0, "queue_fallbacks": 0}
_ai_semaphore: Optional[asyncio.Semaphore] = None
_ai_in_flight = 0
_ai_queued = 0


def _env_int(name: str, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(int(os.environ.get(name, "") or default), hi))
    except ValueError:
        return default


def snapshot_ttl() -> int:
    return _env_int("TRADER_SNAPSHOT_TTL_SECONDS", 30, 5, 300)


def answer_cache_ttl() -> int:
    return _env_int("TRADER_ANSWER_CACHE_TTL_SECONDS", 300, 10, 900)


def ai_concurrency() -> int:
    return _env_int("TRADER_AI_CONCURRENCY", 6, 1, 64)


def ai_queue_wait() -> int:
    return _env_int("TRADER_AI_QUEUE_WAIT_SECONDS", 12, 0, 60)


def ai_user_daily_cap() -> int:
    return _env_int("TRADER_AI_USER_DAILY_CAP",
                    AI_USER_DAILY_CAP_DEFAULT, 1, 10000)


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
    global _ai_day, _ai_calls_today, _ai_semaphore, _ai_in_flight, _ai_queued
    _hits.clear()
    _ai_day, _ai_calls_today = None, 0
    _ai_user_day.clear()
    _snapshot.update({"digest": None, "at": 0.0, "version": ""})
    _answer_cache.clear()
    for k in _cache_stats:
        _cache_stats[k] = 0
    _ai_semaphore, _ai_in_flight, _ai_queued = None, 0, 0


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


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def ai_budget_available(user_id: str = "") -> bool:
    with _budget_lock:
        if _ai_day == _today() and _ai_calls_today >= ai_daily_cap():
            return False
        if user_id and _ai_user_day.get(user_id, 0) >= ai_user_daily_cap():
            return False
        return True


def _reserve_ai_budget(user_id: str = "") -> bool:
    """Atomically reserve one AI call BEFORE the provider request, so
    concurrent students cannot race past global/per-user caps.
    A failed provider call still counts (honest spend bound)."""
    global _ai_day, _ai_calls_today
    with _budget_lock:
        today = _today()
        if _ai_day != today:
            _ai_day, _ai_calls_today = today, 0
            _ai_user_day.clear()
        if _ai_calls_today >= ai_daily_cap():
            return False
        if user_id and _ai_user_day.get(user_id, 0) >= ai_user_daily_cap():
            return False
        _ai_calls_today += 1
        if user_id:
            _ai_user_day[user_id] = _ai_user_day.get(user_id, 0) + 1
        return True


def _spend_ai_budget(user_id: str = "") -> None:
    _reserve_ai_budget(user_id)


def budget_status(user_id: str = "") -> Dict[str, Any]:
    with _budget_lock:
        used = _ai_calls_today if _ai_day == _today() else 0
        user_used = _ai_user_day.get(user_id, 0) if user_id else 0
    return {
        "ai_daily_cap_global": ai_daily_cap(),
        "ai_calls_today_global": used,
        "ai_remaining_global": max(0, ai_daily_cap() - used),
        "ai_daily_cap_per_user": ai_user_daily_cap(),
        "ai_calls_today_user": user_used,
        "ai_remaining_user": max(0, ai_user_daily_cap() - user_used),
        "ai_concurrency": ai_concurrency(),
        "ai_in_flight": _ai_in_flight,
        "ai_queued": _ai_queued,
        "snapshot_ttl_seconds": snapshot_ttl(),
        "answer_cache_ttl_seconds": answer_cache_ttl(),
        "cache": dict(_cache_stats),
        "scripted_first": False,
        "ai_first": True,
        "advanced_intelligence_v2": True,
        "advanced_intelligence_v3": True,
        "active_ai_users_today": len(_ai_user_day),
        "budget_note": ("AI-first for open/teach/research/explain/"
                        "why/compare; exact dashboard facts stay "
                        "scripted deterministic at zero AI cost. "
                        "Caps are env-tunable spend bounds on the "
                        "already-configured AI account — no new "
                        "purchase or subscription is created."),
    }


async def get_snapshot(context_fn) -> Dict[str, Any]:
    """Single-flight shared context snapshot for all users."""
    now = time.time()
    if (_snapshot["digest"] is not None
            and now - _snapshot["at"] < snapshot_ttl()):
        _cache_stats["snapshot_hits"] += 1
        return copy.deepcopy(_snapshot["digest"])
    async with _snapshot_lock:
        now = time.time()
        if (_snapshot["digest"] is not None
                and now - _snapshot["at"] < snapshot_ttl()):
            _cache_stats["snapshot_hits"] += 1
            return copy.deepcopy(_snapshot["digest"])
        digest = await context_fn()
        version = hashlib.sha256(json.dumps(
            digest, sort_keys=True, default=str).encode()).hexdigest()[:16]
        digest = copy.deepcopy(digest)
        digest["_snapshot_version"] = version
        _snapshot.update({"digest": copy.deepcopy(digest),
                          "at": time.time(), "version": version})
        _cache_stats["snapshot_builds"] += 1
        return digest


def scope_digest(digest: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
    """Role-scoped context: students never receive operator state or
    the shared paper journal; admins keep the full operator digest."""
    out = copy.deepcopy(digest)
    role = str((user or {}).get("role") or "student").lower()
    out["context_scope"] = "admin" if role == "admin" else "student"
    if role != "admin":
        out["operator_state"] = ("(student scope — operator state "
                                 "withheld; ask about agents, feed, "
                                 "indicators, risk rules or lessons)")
        out["journal_recent"] = []
        out["sources"] = [src for src in (out.get("sources") or [])
                          if src.get("source") not in
                          ("operator/state", "paper-bridge/journal")]
    return out


# Advanced intelligence v2 routing (founder Dec 20: "intelligence
# still the same / scripted feel"). Diagnosis of v1: SCRIPTED_FIRST
# covered most dashboard topics (indicators, EMA, RSI, gamma, DOM,
# oversight, wait, range...) and classify_intent captured
# search/teach asks into those topic intents before any open-question
# check, so in the default watch/moment mode almost everything was
# answered by canned text; the 40/day global AI cap then exhausted
# and even AI-routed questions fell back scripted.
#
# v2: REAL AI FIRST for open / teach / research / explain / why /
# compare questions (grounded context + memory + follow-ups).
# Scripted deterministic ONLY for pure exact-fact lookups: price,
# agents status, P&L, position, risk caps, feed, journal numbers,
# rejections/exits, kill switch, session times, range location,
# greeting, and the paper command card. Any open phrasing on those
# topics ("why is the feed delayed?", "explain the risk caps",
# "research the journal") routes to AI with the exact numbers in
# grounded context; the scripted answer remains the honest labeled
# fallback when AI/budget/queue is unavailable.
EXACT_FACT_INTENTS = {
    "market_price",
    "pnl", "position", "risk", "feed", "journal", "rejections",
    "exits", "kill_switch", "session_times", "range_boundary",
    "command_card", "greeting",
}
# Back-compat name: now ONLY the exact-fact set above.
SCRIPTED_FIRST_INTENTS = set(EXACT_FACT_INTENTS)
AI_ROUTED_INTENTS = {
    "unknown", "search_research", "teach_topic", "navigation",
    "strategy_a", "strategy_b", "external_ai", "training",
    "tick_value", "margin", "candles", "futures", "labels",
    "vwap", "followup_why", "details", "university", "happening",
    "charts", "live_money", "generic", "help", "indicators",
    "ema_cross", "rsi", "bubbles_volume", "gamma", "dom",
    "oversight", "wait",
}

_OPEN_QUESTION_RE = re.compile(
    r"\b(why|how come|how (does|do|can|should)|explain|teach|"
    r"lesson|compare|comparison|difference|versus|vs\.?|should i|"
    r"research|search|investigate|analy[sz]e|what does .{0,40} mean|"
    r"meaning of|help me understand|walk me through|deep dive|"
    r"opinion|think about|plan for|strategy for|"
    r"por qué|por que|cómo (funciona|puedo|debo)|como funciona|"
    r"explica|explícame|explicame|enséñame|ensenamé|enseña|"
    r"lección|leccion|compara|diferencia|debería|deberia|"
    r"investiga|busca|analiza|qué significa|que significa|"
    r"ayúdame a entender|ayudame a entender|profundiza)\b")


def is_open_question(question: str) -> bool:
    """Open/teach/research/explain/why/compare phrasing (EN/ES),
    regardless of the topic intent it also matches."""
    q = (question or "").strip().lower()
    if not q:
        return True  # bare brief-me is synthesis, not a fact lookup
    return bool(_OPEN_QUESTION_RE.search(q)) or wants_details(q)


def route_decision(question: str, mode: str = "moment",
                   persona: str = "enforcer", history: Any = None) -> str:
    """'ai_first' or 'scripted_exact_fact' — the v2 routing truth,
    mirrored in frontend conversationFocus.js routeDecision()."""
    q = (question or "").strip()
    intent = classify_intent(q)
    # Paper command card + greeting stay deterministic always;
    # execution requests are handled before routing in the chat
    # endpoint (confirm-paper gate untouched).
    if intent in ("command_card", "greeting"):
        return "scripted_exact_fact"
    if history:
        return "ai_first"  # follow-up: memory/context synthesis
    if is_open_question(q):
        return "ai_first"
    if intent in EXACT_FACT_INTENTS:
        return "scripted_exact_fact"
    return "ai_first"


def scripted_first(question: str, mode: str, persona: str,
                   history: Any) -> bool:
    """Back-compat: True only for pure exact-fact lookups (v2)."""
    return route_decision(question, mode, persona, history) == \
        "scripted_exact_fact"


def budget_block_reason(user_id: str = "") -> Optional[str]:
    """Honest reason an AI call would be refused: 'global'|'user'|None."""
    with _budget_lock:
        if _ai_day == _today() and _ai_calls_today >= ai_daily_cap():
            return "global"
        if (user_id and _ai_day == _today()
                and _ai_user_day.get(user_id, 0) >= ai_user_daily_cap()):
            return "user"
        return None


def _answer_cache_key(persona, role, teacher_role, mode, lang,
                      question, digest) -> str:
    raw = "|".join([persona, role, teacher_role, mode, lang,
                    classify_intent(question),
                    route_decision(question, mode, persona, None),
                    " ".join((question or "").lower().split()),
                    str(digest.get("_snapshot_version")
                        or digest.get("generated_at") or ""),
                    str(digest.get("context_scope") or "")])
    return hashlib.sha256(raw.encode()).hexdigest()


def _cache_get(key: str):
    row = _answer_cache.get(key)
    if row and time.time() - row["at"] < answer_cache_ttl():
        _cache_stats["answer_hits"] += 1
        return row["answer"], row["source"]
    _cache_stats["answer_misses"] += 1
    return None


def _cache_put(key: str, answer: str, source: str) -> None:
    if len(_answer_cache) >= 512:
        oldest = min(_answer_cache, key=lambda k: _answer_cache[k]["at"])
        _answer_cache.pop(oldest, None)
    _answer_cache[key] = {"answer": answer, "source": source,
                          "at": time.time()}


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
            "thresholds_status": a.get("thresholds_status"),
            "discrepancy_detail": a.get("discrepancy_detail"),
            "unverifiable_detail": a.get("unverifiable_detail"),
            "agents_attention": a.get("agents_attention"),
            "agents_ok": a.get("agents_ok"),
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
    "they mean. ANY-QUESTION (founder Dec 20): chips are only "
    "suggestions, never limits — answer ANY question (market, "
    "dashboard navigation, agents, feed, risk, journal, "
    "Strategy A/B, education concepts, open research) in the "
    "user's language. For open questions beyond the context, "
    "give the closest grounded read, label general knowledge "
    "AI INTERPRETATION and anything unverifiable UNVERIFIABLE; "
    "never refuse merely because it is not a chip topic, and "
    "never dead-end with a fixed list of choices. "
    "ADVANCED V2: you are the real AI answering first — sound like "
    "a knowledgeable person, not a menu: use the prior turns and "
    "memory to resolve follow-ups ('why?', 'and that one?'), "
    "compare and explain in your own words, and keep it to 2-4 "
    "sentences unless detail was asked. Exact dashboard numbers "
    "(price, P&L, position, $369/$600 caps, feed state, journal "
    "figures, agent status) must be copied verbatim from the "
    "context — never recomputed, rounded into new values, or "
    "invented; if the context lacks a number, say it is not in "
    "the current context. "
)


def wants_details(question: str) -> bool:
    q = (question or "").lower()
    return bool(re.search(
        r"\b(more|details?|detailed|full|everything|all (the )?"
        r"(agents|records|details)|deep dive|expand|elaborate|"
        r"in depth|más|mas|detalles?|detallado|completo|todo|"
        r"todos los (agentes|registros)|profundiza|amplía|amplia)\b", q))


def classify_intent(question: str) -> str:
    """Any-question intent (founder Dec 20: "only 3 choices...
    cannot answer other questions, give more intelligence").
    Chips are suggestions, never limits: broad EN/ES intents
    first; anything unmatched is "unknown" — an OPEN question
    routed to gateway AI with grounded context, or an honest
    labeled scripted attempt + clarifying options. Mirrors the
    frontend conversationFocus.js so both paths agree."""
    q = (question or "").strip().lower().lstrip("¿¡ ")
    if not q:
        return "generic"
    if re.fullmatch(
            r"(more|tell me more|explain more|go deeper|details|"
            r"full details|and then|and|what else|continue|go on|"
            r"más|mas|dime más|dime mas|cuéntame más|cuentame mas|"
            r"detalles|más detalle|mas detalle|profundiza|y luego|y|"
            r"qué más|que mas|sigue|continúa|continua)[.!?]*", q):
        return "details"
    if re.fullmatch(r"(why|why is that|how come|por qué|por que|"
                    r"y por qué|y por que)[.!?]*", q):
        return "followup_why"
    if re.fullmatch(
            r"(hi|hello|hey|hola|buenas|buenos días|buenos dias|"
            r"buenas tardes|buenas noches|good morning|good "
            r"afternoon|good evening)[\s,!.]*"
            r"(enforcer|teacher|maestro|ejecutor)?[.!?]*", q):
        return "greeting"
    if (re.search(r"\b(buy|sell|compra|comprar|vende|vender)\b", q)
            and re.search(r"\b(paper|training|entrenamiento|stop|"
                          r"target|objetivo)\b", q)):
        return "command_card"
    if re.search(r"\b(search|research|look for|find|investigate|"
                 r"look into|busca|buscar|investiga|investigar|"
                 r"encuentra|averigua)\b", q):
        if re.search(r"gamma|flip|wall|muro", q):
            return "gamma"
        if re.search(r"journal|diario|trade|operaci", q):
            return "journal"
        if re.search(r"agent|agente", q):
            return "agents_attention"
        if re.search(r"\bfeed\b|delay|retras|stale", q):
            return "feed"
        if re.search(r"risk|riesgo|369|600", q):
            return "risk"
        if re.search(r"indicator|indicador|vwap|ema|rsi", q):
            return "indicators"
        if re.search(r"\bdom\b|depth|profundidad", q):
            return "dom"
        return "search_research"
    if re.search(r"a1\s*(?:-|–|to|a)\s*a9|all (the )?agents|"
                 r"todos los agentes", q):
        return "agents"
    if re.search(r"\ba[1-9]\b", q):
        return "agent_single"
    if re.search(r"six gates|seis puertas|strategy a|estrategia a|"
                 r"gate [1-6]\b|puerta [1-6]\b", q):
        return "strategy_a"
    if re.search(r"strategy b|estrategia b|breakout|ruptura|"
                 r"breaks? (out|above|below)|"
                 r"rompe (arriba|abajo|el límite|el limite)", q):
        return "strategy_b"
    if re.search(r"kill switch|interruptor de (paro|emergencia)|"
                 r"botón de pánico|boton de panico|emergency stop", q):
        return "kill_switch"
    if re.search(r"what time|when does|session (times?|hours|open|"
                 r"close)|flatten|last entry|horario|a qué hora|"
                 r"a que hora|cuándo (abre|cierra|termina)|"
                 r"cuando (abre|cierra|termina)|última entrada|"
                 r"ultima entrada|cierre de sesión|cierre de sesion", q):
        return "session_times"
    if re.search(r"external ai|chatgpt|grok|copilot|ia externa|"
                 r"otra ia|other ai", q):
        return "external_ai"
    if re.search(r"simulat|training mode|practice mode|training practice|simulador|"
                 r"modo (de )?entrenamiento|práctica|practica|"
                 r"student training", q):
        return "training"
    if re.search(r"reject|rechaz", q):
        return "rejections"
    if re.search(r"take.?profit|stop.?loss|how did (we|it) exit|"
                 r"exit reason|salida de|por qué salimos|"
                 r"por que salimos|cómo salimos|como salimos|"
                 r"objetivo alcanzado", q):
        return "exits"
    if re.search(r"p&l|pnl|profit (today|so far)|how much (did|have) "
                 r"(we|i) (make|made|lose|lost)|ganancia|"
                 r"pérdida de hoy|perdida de hoy|"
                 r"cuánto (ganamos|perdimos|llevo|llevamos)|"
                 r"cuanto (ganamos|perdimos|llevo|llevamos)", q):
        return "pnl"
    if re.search(r"review.*(last|paper) trade|last (paper )?trade|"
                 r"última operación|ultima operacion|revisa.*operaci|"
                 r"journal|diario|my trades|mis operaciones|"
                 r"historial|trade history", q):
        return "journal"
    if re.search(r"gamma|flip|call wall|put wall|muro", q):
        return "gamma"
    if (re.search(r"ema|cruce|cross", q)
            and re.search(r"cross|cruce|crossing|cruz", q)):
        return "ema_cross"
    if re.search(r"\bvwap\b", q):
        return "vwap"
    if re.search(r"\brsi\b", q):
        return "rsi"
    if re.search(r"bubbles?|burbujas?|bigtrades|volume|volumen", q):
        return "bubbles_volume"
    if re.search(r"indicators?|indicadores?|\bema ?(8|21)?\b", q):
        return "indicators"
    if re.search(r"\bdom\b|footprint|\bdelta\b|volume profile|"
                 r"\bdepth\b|profundidad|display-only|display only|"
                 r"solo visual", q):
        return "dom"
    if re.search(r"oversight|\bconnect\b|governance|supervisi|"
                 r"gobernanza|protector", q):
        return "oversight"
    if re.search(r"\bfeed\b|stale|delayed|retras|frescura|fresh|"
                 r"\btape\b|cinta|live data|datos en vivo|"
                 r"real.?time|tiempo real|data source|"
                 r"fuente de datos|licensed|licenciad|"
                 r"tradingview data|datos de tradingview", q):
        return "feed"
    if re.search(r"range|boundary|boundaries|mid-range|mid range|"
                 r"support|resistance|rango|límite del rango|"
                 r"limite del rango|centro del rango|soporte|"
                 r"resistencia", q):
        return "range_boundary"
    if re.search(r"tick (value|size|worth)|value of a tick|how much.*tick|"
                 r"tick.*worth|per point|"
                 r"point value|cuánto vale (un|el) tick|"
                 r"cuanto vale (un|el) tick|valor del tick|"
                 r"por punto", q):
        return "tick_value"
    if re.search(r"\bmargin\b|margen|buying power|poder de compra", q):
        return "margin"
    if re.search(r"engulf|envolvente|candlestick|candle pattern|"
                 r"patrón de vela|patron de vela|wick|mecha", q):
        return "candles"
    if re.search(r"what is (a |an )?(future|futures|mnq|contract)|"
                 r"qué es (un |el )?(futuro|mnq|contrato)|"
                 r"que es (un |el )?(futuro|mnq|contrato)|"
                 r"futures contract|contrato de futuros|leverage|"
                 r"apalancamiento", q):
        return "futures"
    if re.search(r"verified|estimated|unverifiable|proposed|"
                 r"evidence labels?|etiquetas? de evidencia|"
                 r"ai interpretation", q):
        return "labels"
    if re.search(r"price (now|right now)|where is (mnq|price|the "
                 r"market)|current price|precio (ahora|actual)|"
                 r"dónde está (mnq|el precio)|"
                 r"donde esta (mnq|el precio)", q):
        return "market_price"
    if re.search(r"risk|riesgo|369|600|daily (max )?loss|"
                 r"pérdida diaria|perdida diaria|limits?|límites|"
                 r"limites|max(imum)? risk", q):
        return "risk"
    if re.search(r"flat|position|posici|armed|armado|paused|"
                 r"pausado|are we in|estamos (planos|en posición|"
                 r"en posicion)", q):
        return "position"
    if re.search(r"which agents|agents? (need|needing|require) "
                 r"attention|attention.*agents?|qué agentes|"
                 r"que agentes|agentes.*(atención|atencion|"
                 r"necesitan)", q):
        return "agents_attention"
    if re.search(r"agents?|agentes?|director|sentinel|centinela", q):
        return "agents"
    if re.search(r"why.*wait|por qué.*esper|por que.*esper|"
                 r"\bwait\b|esperar|espera|no trade|sin operar", q):
        return "wait"
    if re.search(r"university|universidad|\blearn\b|aprend|teacher|"
                 r"maestro|curriculum|currículo|curriculo|"
                 r"lesson plan", q):
        return "university"
    if re.search(r"real money|live money|dinero real|apex|"
                 r"prop firm|broker|bróker", q):
        return "live_money"
    if re.search(r"who are you|quién eres|quien eres|what can you "
                 r"do|qué puedes hacer|que puedes hacer|help me|"
                 r"ayúdame|ayudame|^\s*(help|ayuda)\s*[.!?]*$", q):
        return "help"
    if re.search(r"where (is|do i find)|how do i (get to|find|use)|"
                 r"show me the|explain (this|the) (section|panel|"
                 r"screen|dashboard)|walk me|tour|checklist|header|"
                 r"banner|more tools|dónde (está|encuentro)|"
                 r"donde (esta|encuentro)|muéstrame (la|el|los|las)|"
                 r"muestrame (la|el|los|las)|explica (esta|la) "
                 r"(sección|seccion|pantalla)|recorrido", q):
        return "navigation"
    if re.search(r"happening|looking at|what.*now|pasando|qué pasa|"
                 r"que pasa|mirando|market (now|today)|"
                 r"mercado (ahora|hoy)", q):
        return "happening"
    if re.search(r"teach|lesson|setup|enséñame|enseña|lección|"
                 r"leccion|configuraci|explain|explica|what is|"
                 r"qué es|que es|how does|how do|cómo funciona|"
                 r"como funciona|quiz", q):
        if re.fullmatch(r"(teach me|teach|enséñame|enseña|"
                        r"lección|leccion)[.!?]*", q):
            return "generic"
        return "teach_topic"
    if re.search(r"price|precio|chart|gráfic|grafic|candle|vela", q):
        return "charts"
    if re.fullmatch(r"(summary|resumen|research|investigación|"
                    r"investigacion|brief me|resúmeme|resumeme)[.!?]*",
                    q):
        return "generic"
    return "unknown"


# Ask-anything copy + rotating suggestion pools (mirror frontend).
ASK_ANYTHING = {
    "en": ("Ask me anything — market, indicators, agents A1–A9, "
           "feed, risk, journal, Strategy A/B, a dashboard section, "
           "or a lesson. The chips are only suggestions, in English "
           "or Spanish."),
    "es": ("Pregúntame lo que sea — mercado, indicadores, agentes "
           "A1–A9, feed, riesgo, diario, Estrategia A/B, una "
           "sección del panel o una lección. Los botones son solo "
           "sugerencias, en inglés o español."),
}
SUGGESTION_POOLS = {
    "en": {
        "watch": ["What is happening?", "Research this moment",
                  "Show me the indicators", "Why are we waiting?",
                  "Which agents need attention?",
                  "Is the feed delayed?",
                  "Where is price in the 15m range?",
                  "What does A9 say?", "Explain the DOM"],
        "teach": ["Teach me this trade setup",
                  "What are the Six Gates?", "Explain VWAP",
                  "What is an engulfing candle?",
                  "How much is one MNQ tick worth?",
                  "Teach me Strategy B breakout rules",
                  "Review my last paper trade", "What is margin?",
                  "Why is WAIT disciplined?"],
        "command": ["Search for an MNQ setup",
                    "Buy 1 MNQ paper stop 40 target 120",
                    "Sell 1 MNQ paper stop 40 target 120",
                    "What are the risk caps?",
                    "Are we flat or in a position?",
                    "Show me the journal",
                    "When is the last entry?",
                    "What does the kill switch do?",
                    "Research gamma walls"],
        "lesson": ["Teach me VWAP and EMA21",
                   "What are the Six Gates?",
                   "Lesson: the 15m range and WAIT",
                   "What is an engulfing candle?",
                   "How much is one MNQ tick worth?",
                   "Teach me risk: $369 and $600",
                   "What is a futures contract?",
                   "Explain margin simply",
                   "Check yourself: quiz me"],
        "coach": ["Coach me: show me the charts",
                  "Show me the agents",
                  "Where is Connect Oversight?",
                  "Guide my training practice",
                  "Explain this dashboard section",
                  "Show me the risk section",
                  "What does External AI do?", "Show me the journal",
                  "When does the session flatten?"],
        "research": ["Research: is the DOM real depth?",
                     "What is VERIFIED vs ESTIMATED here?",
                     "Research gamma evidence",
                     "Is the feed real-time?",
                     "What do agents disagree on?",
                     "Research the feed truth",
                     "What does A7 verify?",
                     "Explain evidence labels",
                     "Research Strategy B evidence"],
    },
    "es": {
        "watch": ["¿Qué está pasando?", "Investiga este momento",
                  "Muéstrame los indicadores", "¿Por qué esperamos?",
                  "¿Qué agentes necesitan atención?",
                  "¿El feed está retrasado?",
                  "¿Dónde está el precio en el rango 15m?",
                  "¿Qué dice A9?", "Explica el DOM"],
        "teach": ["Enséñame esta configuración",
                  "¿Qué son las Seis Puertas?", "Explica VWAP",
                  "¿Qué es una vela envolvente?",
                  "¿Cuánto vale un tick de MNQ?",
                  "Enséñame la ruptura de la Estrategia B",
                  "Revisa mi última operación paper",
                  "¿Qué es el margen?",
                  "¿Por qué ESPERAR es disciplina?"],
        "command": ["Busca una configuración MNQ",
                    "Compra 1 MNQ paper stop 40 objetivo 120",
                    "Vende 1 MNQ paper stop 40 objetivo 120",
                    "¿Cuáles son los límites de riesgo?",
                    "¿Estamos planos o en posición?",
                    "Muéstrame el diario",
                    "¿Cuándo es la última entrada?",
                    "¿Qué hace el kill switch?",
                    "Investiga los muros gamma"],
        "lesson": ["Enséñame VWAP y EMA21",
                   "¿Qué son las Seis Puertas?",
                   "Lección: el rango 15m y ESPERAR",
                   "¿Qué es una vela envolvente?",
                   "¿Cuánto vale un tick de MNQ?",
                   "Enséñame riesgo: $369 y $600",
                   "¿Qué es un contrato de futuros?",
                   "Explica el margen simple",
                   "Compruébate: hazme un quiz"],
        "coach": ["Guíame: muéstrame los gráficos",
                  "Muéstrame los agentes",
                  "¿Dónde está Connect Oversight?",
                  "Guía mi práctica de entrenamiento",
                  "Explica esta sección del panel",
                  "Muéstrame la sección de riesgo",
                  "¿Qué hace la IA externa?", "Muéstrame el diario",
                  "¿Cuándo cierra la sesión?"],
        "research": ["Investiga: ¿el DOM es profundidad real?",
                     "¿Qué es VERIFIED vs ESTIMATED aquí?",
                     "Investiga la evidencia de gamma",
                     "¿El feed es en tiempo real?",
                     "¿En qué discrepan los agentes?",
                     "Investiga la verdad del feed",
                     "¿Qué verifica A7?",
                     "Explica las etiquetas de evidencia",
                     "Investiga la evidencia de la Estrategia B"],
    },
}


def suggestion_chips(lang: str, role: str, seed: int = 0,
                     last_intent: str = "") -> List[str]:
    """Contextual rotating chips; suggestions only, never limits."""
    table = SUGGESTION_POOLS.get(lang) or SUGGESTION_POOLS["en"]
    pool = table.get(role) or table["watch"]
    start = abs(int(seed or 0)) % len(pool)
    rotated = pool[start:] + pool[:start]
    follow = {
        "feed": "¿Qué dice A2 del feed?" if lang == "es"
                else "What does A2 say about the feed?",
        "gamma": "¿Qué dice A6 de gamma?" if lang == "es"
                 else "What does A6 say about gamma?",
        "risk": "¿Qué hace el kill switch?" if lang == "es"
                else "What does the kill switch do?",
        "journal": "¿Hubo rechazos recientes?" if lang == "es"
                   else "Any recent rejections?",
        "indicators": "¿Y el cruce EMA?" if lang == "es"
                      else "What about the EMA cross?",
    }.get(last_intent)
    out = ([follow] + [c for c in rotated if c != follow]
           if follow else rotated)
    return out[:6]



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
        "greeting": "What shall we look at — market, agents, or a lesson?",
        "navigation": "Want me to walk you to another section?",
        "market_price": "Want the range boundaries or the indicators?",
        "range_boundary": "Want Strategy B rules at the boundary?",
        "vwap": "Want EMA8/EMA21 next?",
        "rsi": "Want the indicators that are on the chart?",
        "bubbles_volume": "Want the DOM, or volume profile?",
        "agent_single": "Want the other agents, or only attention items?",
        "kill_switch": "Want the risk caps next?",
        "pnl": "Want the journal entries behind that?",
        "rejections": "Want the Strategy B rules that rejected it?",
        "exits": "Want the journal, or today's P&L?",
        "strategy_a": "Want Strategy B, or a gate in detail?",
        "strategy_b": "Want the Six Gates, or why WAIT?",
        "session_times": "Want the risk caps, or today's position?",
        "external_ai": "Want Connect Oversight next?",
        "training": "Want a lesson first, or the command card?",
        "tick_value": "Want to convert a stop to dollars together?",
        "margin": "Want the $369 planned-risk rule?",
        "candles": "Want the 15m range lesson?",
        "futures": "Want tick value, or margin?",
        "labels": "Want the feed truth next?",
        "followup_why": "Want the evidence behind that in detail?",
        "unknown": "Want me to research that deeper, or clarify — market, dashboard, or lesson?",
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
        "greeting": "¿Qué miramos — mercado, agentes o una lección?",
        "navigation": "¿Te guío a otra sección?",
        "market_price": "¿Los límites del rango o los indicadores?",
        "range_boundary": "¿Las reglas de la Estrategia B en el límite?",
        "vwap": "¿Seguimos con EMA8/EMA21?",
        "rsi": "¿Los indicadores que sí están en la gráfica?",
        "bubbles_volume": "¿El DOM o el perfil de volumen?",
        "agent_single": "¿Los demás agentes, o solo los de atención?",
        "kill_switch": "¿Seguimos con los límites de riesgo?",
        "pnl": "¿Las entradas del diario detrás de eso?",
        "rejections": "¿Las reglas de la Estrategia B que lo rechazaron?",
        "exits": "¿El diario o el P&L de hoy?",
        "strategy_a": "¿La Estrategia B, o una puerta en detalle?",
        "strategy_b": "¿Las Seis Puertas, o por qué ESPERAR?",
        "session_times": "¿Los límites de riesgo, o la posición de hoy?",
        "external_ai": "¿Seguimos con Connect Oversight?",
        "training": "¿Una lección primero, o la tarjeta de comando?",
        "tick_value": "¿Convertimos un stop a dólares juntos?",
        "margin": "¿La regla de riesgo planificado de $369?",
        "candles": "¿La lección del rango 15m?",
        "futures": "¿Valor del tick, o margen?",
        "labels": "¿Seguimos con la verdad del feed?",
        "followup_why": "¿La evidencia detrás de eso en detalle?",
        "unknown": "¿Investigo eso más a fondo, o aclaramos — mercado, panel o lección?",
        "generic": "¿Más detalle de alguna parte?",
        "details": "¿Profundizo en una parte?",
    },
}


def _offer(intent: str, lang: str) -> str:
    table = _OFFERS.get(lang) or _OFFERS["en"]
    return table.get(intent) or table["generic"]



# ------------------------------------------------- Enforcer v3 (Dec 22)
# Founder: "answers still easy, A1/A5 need attention generic, need
# more intelligence." v2 listed statuses only. v3: every attention
# claim carries WHY (status + records + classifications + the
# agent's own note/record), what it means for the paper decision,
# and the next verification — grounded in this cycle's real data.
_HEALTHY = ("OK", "READY", "ESTIMATED", "COMPLIANT", "OK_DELAYED")
_AGENT_ACTION = {
    "A1": ("A1 is the Director rollup, not a broken sensor: it flags "
           "attention when any agent below needs it. Read the agents "
           "it names, not A1 alone.",
           "A1 es el resumen del Director, no un sensor roto: marca "
           "atención cuando un agente debajo la necesita. Lee los "
           "agentes que nombra, no solo A1."),
    "A2": ("Feed truth is degraded: treat every price/indicator as "
           "DELAYED, verify freshness before any paper decision, and "
           "WAIT rather than chase stale tape.",
           "La verdad del feed está degradada: trata precio e "
           "indicadores como RETRASADOS, verifica frescura antes de "
           "decidir en paper y ESPERA en vez de perseguir cinta vieja."),
    "A3": ("DOM is ESTIMATED from bars, never true depth: pressure "
           "context only, never a trigger.",
           "El DOM es ESTIMADO desde velas, nunca profundidad real: "
           "solo contexto de presión, nunca gatillo."),
    "A4": ("Footprint/delta splits are bar-derived estimates: "
           "corroboration only, never sufficient alone.",
           "Footprint/delta son estimaciones desde velas: solo "
           "corroboración, nunca suficiente solo."),
    "A5": ("Volume/candle classes are confirmation evidence only and "
           "their thresholds are PROPOSED, not founder-ratified: a "
           "silent or unratified A5 means no bubble confirmation this "
           "cycle — do not upgrade a setup because of it.",
           "Las clases de volumen/velas son solo confirmación y sus "
           "umbrales están PROPUESTOS, no ratificados: un A5 en "
           "silencio significa sin confirmación de burbujas en este "
           "ciclo — no subas una configuración por eso."),
    "A6": ("Gamma is delayed structure, supporting only: levels are "
           "context, never a signal; NO_DATA stays NO_DATA.",
           "Gamma es estructura retrasada, solo apoyo: los niveles "
           "son contexto, nunca señal; NO_DATA sigue NO_DATA."),
    "A7": ("Cross-market leg is unverifiable: divergence can neither "
           "confirm nor warn this cycle — lower confidence, do not "
           "invent the second leg.",
           "La pata entre mercados no es verificable: la divergencia "
           "no confirma ni advierte en este ciclo — baja la "
           "confianza, no inventes la segunda pata."),
    "A8": ("A8 re-derived A4/A5 claims from the source bars and some "
           "failed: those DISCREPANCY claims must not be relied on "
           "until they re-derive clean.",
           "A8 re-derivó afirmaciones de A4/A5 desde las velas y "
           "algunas fallaron: esas afirmaciones DISCREPANCY no deben "
           "usarse hasta que re-deriven limpias."),
    "A9": ("Sentinel is WATCH_ONLY: it reports risk conditions, it "
           "cannot authorize, block or override. An unverifiable "
           "condition is named, never assumed compliant.",
           "El Centinela es WATCH_ONLY: reporta condiciones de "
           "riesgo, no puede autorizar, bloquear ni anular. Una "
           "condición no verificable se nombra, nunca se asume sana."),
}


def attention_agents(digest: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Agents truly needing attention this cycle: unhealthy status,
    silent (0 records), or unratified thresholds. COMPLIANT and
    OK_DELAYED are healthy — v2 wrongly listed them."""
    out = []
    for a in digest.get("agents") or []:
        status = str(a.get("status", "")).upper()
        silent = not a.get("record_count")
        unratified = a.get("thresholds_status") == "PROPOSED_UNRATIFIED"
        if status not in _HEALTHY or silent or unratified:
            out.append(a)
    return out


def _agent_evidence(a: Dict[str, Any], lang: str) -> str:
    """One grounded line: label, status, records, classifications,
    the agent's own latest record/note — copied, never invented."""
    es = lang == "es"
    label = (a.get("label") or {}).get(lang) or a.get("agent_id")
    cls = a.get("classifications") or {}
    cls_txt = ", ".join(f"{k}×{v}" for k, v in cls.items()) or (
        "sin clasificaciones" if es else "no classifications")
    recs = a.get("record_count")
    line = (f"{label}: estado {a.get('status')}, {recs} registros "
            f"({cls_txt})" if es else
            f"{label}: status {a.get('status')}, {recs} records "
            f"({cls_txt})")
    if not recs:
        line += (" — SILENCIOSO este ciclo, sin clases producidas"
                 if es else
                 " — SILENT this cycle, produced no classes")
    if a.get("thresholds_status") == "PROPOSED_UNRATIFIED":
        line += ("; umbrales PROPUESTOS sin ratificar" if es
                 else "; thresholds PROPOSED, unratified")
    detail = a.get("discrepancy_detail") or {}
    if detail.get("by_check"):
        line += (f"; discrepancias por chequeo {detail['by_check']}"
                 if es else
                 f"; discrepancies by check {detail['by_check']}")
    unv = a.get("unverifiable_detail") or {}
    if unv.get("conditions"):
        conds = ", ".join(str(c.get("watched_condition"))
                          for c in unv["conditions"][:3])
        line += (f"; no verificable: {conds}" if es
                 else f"; unverifiable: {conds}")
    last = (a.get("last_records") or [{}])[-1] if a.get(
        "last_records") else {}
    obs = str(last.get("observation") or last.get("uncertainty")
              or "").strip()
    if obs and obs != "{}":
        line += f" — {obs[:180]}"
    elif a.get("note"):
        line += f" — {str(a['note'])[:160]}"
    return line + "."


def deep_attention_lines(digest: Dict[str, Any],
                         lang: str) -> List[str]:
    """Verdict + why per agent + what it means / next step."""
    es = lang == "es"
    att = attention_agents(digest)
    total = len(digest.get("agents") or [])
    if not att:
        return [("Revisé A1–A9 este ciclo: ningún agente necesita "
                 "atención — estados sanos, con registros, sin "
                 "discrepancias abiertas. Siguen siendo solo apoyo, "
                 "trade_permission=false." if es else
                 "I checked A1–A9 this cycle: no agent needs "
                 "attention — healthy statuses, records present, no "
                 "open discrepancies. Still supporting-only, "
                 "trade_permission=false.")]
    ids = ", ".join(str(a.get("agent_id")) for a in att)
    lines = [(
        f"Atención real este ciclo: {ids} ({len(att)} de {total}). "
        "No es una lista genérica — esto es el porqué, agente por "
        "agente:" if es else
        f"Real attention this cycle: {ids} ({len(att)} of {total}). "
        "Not a generic list — here is why, agent by agent:")]
    for a in att:
        lines.append("• " + _agent_evidence(a, lang))
        act = _AGENT_ACTION.get(str(a.get("agent_id")))
        if act:
            lines.append("  " + ("Qué significa: " if es
                                 else "What it means: ")
                         + act[1 if es else 0])
    lines.append(
        "Decisión paper: nada de esto otorga permiso; con feed "
        "retrasado o discrepancias abiertas, la disciplina es "
        "ESPERAR en el límite 15m, nunca perseguir. ¿Quieres que "
        "profundice en uno — di por ejemplo «explica A8»?"
        if es else
        "Paper decision: none of this grants permission; with a "
        "delayed feed or open discrepancies, discipline is WAIT at "
        "the 15m boundary, never chase. Want me deeper on one — "
        "say for example 'explain A8'?")
    return lines


def _attention_line(digest: Dict[str, Any], lang: str) -> str:
    att = attention_agents(digest)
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
                   lang: str, question: str = "") -> List[str]:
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
        return deep_attention_lines(digest, lang)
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
            ASK_ANYTHING[lang],
            offer]
    if intent in ("happening", "charts"):
        return [_first_sentence(_director_line(digest, lang)),
                offer]
    if intent == "greeting":
        return [
            ("Hola — soy EL EJECUTOR, solo paper. Pregúntame lo que "
             "sea: mercado, agentes, riesgo, una sección del panel "
             "o una lección." if es else
             "Hello — I am THE ENFORCER, paper only. Ask me "
             "anything: market, agents, risk, a dashboard section, "
             "or a lesson."),
            offer]
    if intent == "followup_why":
        return [_first_sentence(_director_line(digest, lang)),
                ("Esa es la evidencia detrás de mi última respuesta; "
                 "profundizo en una parte si quieres." if es else
                 "That is the evidence behind my last answer; I can "
                 "go deeper on one part."),
                offer]
    if intent == "navigation":
        return [
            ("El panel, en orden: gráficos 1m/5m/15m e indicadores "
             "arriba, agentes A1–A9 y Connect Oversight en el "
             "medio, riesgo/diario/entrenamiento abajo. Dime una "
             "sección y te la explico." if es else
             "The dashboard, in order: 1m/5m/15m charts and "
             "indicators up top, agents A1–A9 and Connect "
             "Oversight in the middle, risk/journal/training "
             "below. Name a section and I will explain it."),
            offer]
    if intent == "market_price":
        return [str(digest.get("operator_state")),
                ("Solo cito precios del estado del operador; la "
                 "cinta es DELAYED/suministrada, no CME en tiempo "
                 "real." if es else
                 "I only quote prices from the operator state; the "
                 "tape is DELAYED/supplied, not real-time CME."),
                offer]
    if intent == "range_boundary":
        return [_first_sentence(_director_line(digest, lang)),
                ("En un límite 15m se estudia el plan paper; en el "
                 "centro es ESPERAR." if es else
                 "At a 15m boundary a paper plan can be studied; "
                 "mid-range is WAIT."),
                offer]
    if intent == "vwap":
        return [
            ("VWAP (rojo) es ubicación de sesión: precio promedio "
             "ponderado por volumen. Sobre VWAP sesga largo, bajo "
             "sesga corto — contexto, nunca permiso solo." if es else
             "VWAP (red) is session location: the volume-weighted "
             "average price. Above VWAP leans long, below leans "
             "short — context, never permission alone."),
            offer]
    if intent == "rsi":
        return [
            ("El RSI no se muestra por defecto — diseño del "
             "fundador: VWAP, EMA21 y EMA8 mandan la lectura."
             if es else
             "RSI is not shown by default — founder layout: VWAP, "
             "EMA21 and EMA8 carry the read."),
            offer]
    if intent == "bubbles_volume":
        return [
            ("Las burbujas de volumen son ESTIMADAS desde la cinta "
             "retrasada — no BigTrades ni impresiones tick reales."
             if es else
             "Volume bubbles are ESTIMATED from the delayed tape "
             "— not BigTrades or real tick prints."),
            offer]
    if intent == "agent_single":
        m = re.search(r"\bA[1-9]\b", (question or "").upper())
        aid = m.group(0) if m else "A1"
        roles = {
            "A1": ("Director brief", "resumen del Director"),
            "A2": ("feed truth", "verdad del feed"),
            "A3": ("DOM estimate (ESTIMATED)", "DOM estimado"),
            "A4": ("footprint/delta estimate", "footprint/delta estimado"),
            "A5": ("volume bubbles estimate", "burbujas estimadas"),
            "A6": ("gamma, delayed/supporting", "gamma retrasado"),
            "A7": ("cross-market check", "chequeo entre mercados"),
            "A8": ("validation/discrepancies", "validación/discrepancias"),
            "A9": ("risk sentinel, WATCH_ONLY",
                   "centinela de riesgo, WATCH_ONLY"),
        }
        role = roles[aid][1 if es else 0]
        a = _agent({"agents": digest.get("agents")}, aid)
        if a.get("status"):
            line = (f"{aid} ({role}): estado {a.get('status')}, "
                    f"{a.get('record_count')} registros este ciclo."
                    if es else
                    f"{aid} ({role}): status {a.get('status')}, "
                    f"{a.get('record_count')} records this cycle.")
        else:
            line = (f"{aid} es {role}. Sin registro legible este "
                    "ciclo — declarado, no inventado." if es else
                    f"{aid} is {role}. No readable record this "
                    "cycle — stated, not invented.")
        act = _AGENT_ACTION.get(aid)
        out = [line]
        if a.get("status"):
            out.append("• " + _agent_evidence(a, lang))
        if act:
            out.append(("Qué significa: " if es
                        else "What it means: ")
                       + act[1 if es else 0])
        out.append(("Solo apoyo, trade_permission=false; ningún "
                    "agente puede operar. ¿Otro agente, o solo los "
                    "que necesitan atención?" if es else
                    "Supporting-only, trade_permission=false; no "
                    "agent can trade. Another agent, or only the "
                    "ones needing attention?"))
        return out
    if intent == "kill_switch":
        return [
            ("El kill switch detiene la automatización paper de "
             "inmediato: sin entradas nuevas hasta que el fundador "
             "lo libere." if es else
             "The kill switch stops paper automation immediately: "
             "no new entries until the founder releases it."),
            str(digest.get("operator_state")), offer]
    if intent == "pnl":
        return [str(digest.get("operator_state")),
                ("Ese P&L es paper; el diario es la verdad detrás "
                 "del número." if es else
                 "That P&L is paper; the journal is the truth "
                 "behind the number."),
                offer]
    if intent == "rejections":
        return [_journal_line(digest, lang),
                ("Un rechazo es la regla trabajando: centro del "
                 "rango, desacuerdo 15m/5m/1m, feed retrasado o "
                 "riesgo fuera de $369." if es else
                 "A rejection is the rule working: mid-range, "
                 "15m/5m/1m disagreement, stale feed, or risk "
                 "outside $369."),
                offer]
    if intent == "exits":
        return [_journal_line(digest, lang),
                ("Salidas paper: stop, objetivo en el límite "
                 "opuesto 15m, o cierre por hora. El diario es la "
                 "verdad; pantalla es DISPLAY-ONLY." if es else
                 "Paper exits: stop, target at the opposite 15m "
                 "boundary, or session flatten. The journal is "
                 "the truth; screen lines are DISPLAY-ONLY."),
                offer]
    if intent == "strategy_a":
        return [
            ("Estrategia A, las Seis Puertas (atendida): 1 "
             "ubicación zona central S/R, 2 actividad, 3 cierre "
             "de vela, 4 retest sin perseguir, 5 alineación "
             "15m→5m→1m con EMA21 y VWAP de acuerdo, 6 riesgo "
             "dentro del límite. Las seis o ESPERAR." if es else
             "Strategy A, the Six Gates (attended): 1 location "
             "at a center S/R zone, 2 activity, 3 candle close, "
             "4 retest/no-chase, 5 alignment 15m→5m→1m with "
             "EMA21 and VWAP agreeing, 6 risk inside the cap. "
             "All six or WAIT."),
            offer]
    if intent == "strategy_b":
        return [
            ("Estrategia B (paper): límite 15m + envolvente con "
             "acuerdo 15m/5m/1m, 1 MNQ, $369 máximo, $600 "
             "diario, objetivo en el límite opuesto; centro = "
             "ESPERAR. Ruptura fuerte se estudia; sobre-extendido "
             "es ESPERAR." if es else
             "Strategy B (paper): 15m boundary + engulfing with "
             "15m/5m/1m agreement, 1 MNQ, $369 max, $600 daily, "
             "target at the opposite boundary; mid-range = WAIT. "
             "Strong breakout can be studied; over-extended is "
             "WAIT."),
            offer]
    if intent == "session_times":
        return [
            ("Sesión paper (ET): día última entrada 3:15 PM, "
             "cierre 3:30 PM; noche desde 6:00 PM, última "
             "entrada 3:45 AM, cierre 4:00 AM." if es else
             "Paper session (ET): day last entry 3:15 PM, "
             "flatten 3:30 PM; evening from 6:00 PM, last entry "
             "3:45 AM, flatten 4:00 AM."),
            offer]
    if intent == "external_ai":
        return [
            ("La IA externa (ChatGPT/Grok/Copilot) es consulta "
             "independiente con paquete aprobado, con hora y sin "
             "secretos; ninguna puede autorizar nada." if es else
             "External AI (ChatGPT/Grok/Copilot) is independent "
             "consultation with an approved, timestamped, "
             "secrets-free package; none can authorize anything."),
            offer]
    if intent == "training":
        return [
            ("Entrenamiento/simulador: práctica paper aislada, "
             "tarjeta de 1 MNQ, solo tu confirmo paper la "
             "registra. Sin bróker, sin Apex." if es else
             "Training/simulator: isolated paper practice, 1 MNQ "
             "card, only your confirm paper records it. No "
             "broker, no Apex."),
            offer]
    if intent == "tick_value":
        return [
            ("MNQ: $2 por punto, $0.50 por tick (0.25 puntos) "
             "por contrato. Stop de 40 ticks en 1 MNQ = $20 "
             "antes de comisiones." if es else
             "MNQ: $2 per point, $0.50 per tick (0.25 point) "
             "per contract. A 40-tick stop on 1 MNQ is $20 "
             "before fees."),
            offer]
    if intent == "margin":
        return [
            ("El margen es el depósito del bróker para mantener "
             "la posición; varía y no es tu riesgo máximo. En "
             "paper manda $369/$600, 1 MNQ." if es else
             "Margin is the broker deposit to hold a position; "
             "it varies and is not your maximum risk. In paper, "
             "$369/$600 and 1 MNQ rule."),
            offer]
    if intent == "candles":
        return [
            ("La envolvente muestra cambio de compromiso, pero "
             "solo importa en ubicación: en un límite 15m tras "
             "rechazo se estudia; en el centro es ruido." if es else
             "An engulfing candle shows a commitment shift, but "
             "only matters at location: at a 15m boundary after "
             "rejection it is study-worthy; mid-range is noise."),
            offer]
    if intent == "futures":
        return [
            ("MNQ es el micro futuro del Nasdaq-100: $2 por "
             "punto, apalancamiento en ambas direcciones. Riesgo "
             "escrito primero: $369/$600 en paper." if es else
             "MNQ is the micro Nasdaq-100 future: $2 per point, "
             "leverage both ways. Risk written first: $369/$600 "
             "in paper."),
            offer]
    if intent == "labels":
        return [
            ("Etiquetas: VERIFIED diario/operador, DELAYED feed, "
             "ESTIMATED DOM/burbujas, PROPOSED analista, "
             "UNVERIFIABLE A7/A8, AI INTERPRETATION cualquier "
             "narrativa — incluida la mía." if es else
             "Labels: VERIFIED journal/operator, DELAYED feed, "
             "ESTIMATED DOM/bubbles, PROPOSED analyst, "
             "UNVERIFIABLE A7/A8, AI INTERPRETATION any "
             "narrative — including mine."),
            offer]
    if intent == "unknown":
        # Open question: honest labeled attempt, never a dead end.
        topic = (question or "").strip().rstrip("?")[:90]
        return [
            (f'Buena pregunta — es abierta, no un botón. Sobre '
             f'"{topic}": lo más cercano verificable ahora es '
             "esto." if es else
             f'Good question — that is an open question, not a '
             f'chip. On "{topic}", the closest I can verify '
             "right now is this."),
            _first_sentence(_director_line(digest, lang)),
            ("Etiqueta honesta: AI INTERPRETATION sobre evidencia "
             "DELAYED/ESTIMATED; lo no verificable es "
             "UNVERIFIABLE, no se inventa." if es else
             "Honest label: AI INTERPRETATION over "
             "DELAYED/ESTIMATED evidence; unverifiable stays "
             "UNVERIFIABLE, not invented."),
            _offer("unknown", lang)]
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
        return "\n".join([head] + _intent_answer(_intent, digest, lang, question)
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
        attention = attention_agents(digest)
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
    _intent = classify_intent(question)
    if _intent in ("greeting", "help"):
        body = [("Hola, soy tu maestro de M&Q. Pregúntame lo que "
                 "sea — lección, panel o investigación, en inglés "
                 "o español; los botones son solo sugerencias."
                 if lang == "es" else
                 "Hello, I am your M&Q Teacher. Ask me anything "
                 "— lesson, dashboard, or research, in English or "
                 "Spanish; the chips are only suggestions."),
                ASK_ANYTHING[lang], _offer("help", lang)]
        return "\n".join([head] + body + ["", _sources_line(digest, lang),
                                          "", TEACHER_DISCLAIMER[lang]])
    if _intent not in ("unknown", "generic", "details", "command_card"):
        body = _intent_answer(_intent, digest, lang, question)
        return "\n".join([head] + body + ["", _sources_line(digest, lang),
                                          "", TEACHER_DISCLAIMER[lang]])
    if _intent == "unknown" and (question or "").strip():
        topic = (question or "").strip().rstrip("?")[:90]
        body = [(f'Buena pregunta — es abierta, no un botón. '
                 f'Sobre "{topic}": la conecto con lo verificable '
                 "del currículo y el panel, con etiquetas "
                 "honestas." if lang == "es" else
                 f'Good question — that is an open question, not '
                 f'a chip. On "{topic}", I connect it to what is '
                 "verifiable in the curriculum and dashboard, "
                 "with honest labels."),
                ("Lo no verificable es UNVERIFIABLE; la narrativa "
                 "es AI INTERPRETATION." if lang == "es" else
                 "Unverifiable stays UNVERIFIABLE; narrative is "
                 "AI INTERPRETATION."),
                _offer("unknown", lang)]
        return "\n".join([head] + body + ["", _sources_line(digest, lang),
                                          "", TEACHER_DISCLAIMER[lang]])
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
        "personalized financial advice, Apex manual-only. Voice: "
        "warm, encouraging classroom teacher — patient, clear, "
        "one idea at a time. "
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
        "flatten, or approve anything live. ENFORCER V3 character: "
        "you are a seasoned command-center operator, not a menu — "
        "firm, direct, plain-spoken, risk first, no fluff, no "
        "generic lists. Structure every operational answer: verdict "
        "in sentence one; then the evidence (exact agent status, "
        "record counts, classifications, feed age, journal figures "
        "copied verbatim from context); then WHY it is that way; "
        "then what it means for the paper decision (WAIT / boundary "
        "/ discipline); then the next verification; end with one "
        "specific follow-up offer. When agents need attention, "
        "name each one with its real reason — a silent agent (0 "
        "records), unratified thresholds, a discrepancy, a delayed "
        "feed — never just 'A1 and A5 need attention'. COMPLIANT "
        "and OK_DELAYED are healthy, not attention. If context "
        "lacks a fact, say exactly which surface is missing. "
        "4-6 sentences for operational answers unless detail was "
        "asked. No profit promises, no "
        "personalized financial advice. " + CONVERSATION_RULES +
        "Plain text."
    )



def _learning_status(user_id: str, question: str, intent: str,
                     lang: str) -> Dict[str, Any]:
    """Safe learning loop: record preferences, report status.
    Never changes strategy/risk; knowledge stays proposal-only."""
    try:
        import learning_loop as _ll
        row = _ll.learn_from_turn(user_id, question, intent, lang)
        return {"memory_turns": row.get("turns"),
                "level": row.get("level"),
                **_ll.knowledge_status()}
    except Exception:
        return {"memory_turns": None,
                "knowledge_updates": "proposal-only"}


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
            "any_question": True,
            "advanced_intelligence_v2": True,
            "advanced_intelligence_v3": True,
            "intelligence_v4": True,
            "gateway_evidence": {
                "gateway_enabled": gateway_enabled(),
                "ai_configured": ai_configured,
                "route_labels": ["ai_first", "answer_cache",
                                 "scripted_exact_fact",
                                 "scripted_fallback_ai_unavailable",
                                 "scripted_fallback_budget_*",
                                 "scripted_fallback_queue"],
                "fallback_labeled": True,
                "claim_rule": "AI-first only when route=ai_first "
                              "in the chat response; otherwise the "
                              "labeled scripted fallback is shown.",
            },
            "ai_first": True,
            "exact_fact_scripted_intents": sorted(EXACT_FACT_INTENTS),
            "ask_anything": ASK_ANYTHING,
            "chips_are_suggestions_only": True,
            "scale": budget_status(),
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
        digest = scope_digest(await get_snapshot(context_fn), user)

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
        _intent = classify_intent(question)
        _route = "scripted_fallback"
        cache_key = _answer_cache_key(persona, role, teacher_role, mode,
                                      lang, question, digest)
        cached = _cache_get(cache_key) if question and not body.history else None
        if cached:
            answer, source = cached
            return {"answer": answer, "source": source, "mode": mode,
                    "persona": persona, "teacher_role": teacher_role,
                    "intelligence_role": role, "language": lang,
                    "paper_only": True, "trade_permission": False,
                    "permissions": dict(PERMISSIONS),
                    "labels": list(LABELS),
                    "sources": digest.get("sources") or [],
                    "generated_at": digest.get("generated_at"),
                    "cache": "answer_hit", "intent": _intent,
                    "route": "answer_cache", "ai_status": "cache_hit",
                    "advanced_intelligence_v2": True,
                    "advanced_intelligence_v3": True,
                    "suggestions": suggestion_chips(
                        lang, teacher_role if persona == "teacher"
                        else role, 0, _intent),
                    "scale": budget_status(user_id)}
        # Advanced v2: AI FIRST for open/teach/research/explain/
        # why/compare; scripted only for pure exact-fact lookups.
        _decision = route_decision(question, mode, persona,
                                   body.history)
        _ai_status = ("exact_fact_scripted"
                      if _decision == "scripted_exact_fact"
                      else "ai_unavailable")
        _route = _decision
        use_ai = (ai_fn is not None and answer is None
                  and _decision == "ai_first")
        if _decision == "scripted_exact_fact":
            _cache_stats["scripted_first"] += 1
        elif ai_fn is None:
            _route = "scripted_fallback_ai_unavailable"
        _budget_block = budget_block_reason(user_id) if use_ai else None
        if use_ai and _budget_block:
            _route = f"scripted_fallback_budget_{_budget_block}"
            _ai_status = f"budget_{_budget_block}"
            use_ai = False
        if use_ai and _reserve_ai_budget(user_id):
            import json as _json
            hist = [
                {"q": str(h.get("q", ""))[:500],
                 "a": str(h.get("a", ""))[:1000]}
                for h in (body.history or [])[-6:]
                if isinstance(h, dict)]
            _memory = ""
            _retrieved = []
            try:
                import learning_loop as _ll
                _memory = _ll.memory_summary(user_id, lang)
                _retrieved = _ll.retrieve(question, digest)
            except Exception:
                pass
            user_prompt = (
                f"PERSONA: {persona} ROUTE: ai_first\n"
                f"MODE: {mode}\nINTENT: {classify_intent(question)}\n"
                f"MEMORY: {_memory}\n"
                f"RETRIEVED JSON:\n{_json.dumps(_retrieved, default=str)[:2000]}"
                f" DETAILS_REQUESTED: {wants_details(question)}\n"
                f"QUESTION: {question or '(no question — brief me)'}\n"
                f"PRIOR TURNS JSON:\n{_json.dumps(hist, default=str)[:4000]}\n"
                f"CONTEXT JSON:\n{_json.dumps(digest, default=str)[:9000]}")
            global _ai_semaphore, _ai_in_flight, _ai_queued
            if _ai_semaphore is None:
                _ai_semaphore = asyncio.Semaphore(ai_concurrency())
            result = None
            _ai_queued += 1
            try:
                await asyncio.wait_for(_ai_semaphore.acquire(),
                                       timeout=ai_queue_wait())
            except (asyncio.TimeoutError, TimeoutError):
                _ai_queued -= 1
                _cache_stats["queue_fallbacks"] += 1
                _route = "scripted_fallback_queue"
                _ai_status = "queue_full"
                log.warning("trader-intel AI queue full; scripted fallback")
            else:
                _ai_queued -= 1
                _ai_in_flight += 1
                try:
                    system = (teacher_ai_system_prompt(teacher_role, lang)
                              if persona == "teacher"
                              else ai_system_prompt(mode, lang, role))
                    result = await ai_fn(system, user_prompt, lang)
                except Exception as exc:  # never leak provider errors/keys
                    log.warning("trader-intel AI failed: %s",
                                type(exc).__name__)
                    result = None
                finally:
                    _ai_in_flight -= 1
                    _ai_semaphore.release()
            if _ai_queued < 0:
                _ai_queued = 0
            if result:
                text, label = result if isinstance(result, tuple) else (result, SOURCE_AI)
                if str(text).strip():
                    answer = str(text).strip()
                    source = str(label or SOURCE_AI)
        if answer is not None and source != SOURCE_SCRIPTED:
            _route = "ai_first"
            _ai_status = "ai_answer"
        elif answer is None and use_ai and _route == "ai_first":
            _route = "scripted_fallback_ai_unavailable"
            _ai_status = "ai_unavailable"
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
        # Cache AI answers and exact-fact scripted answers only.
        # v1 also cached AI-unavailable/budget/queue fallbacks, so a
        # canned answer kept being served (answer_cache) even after
        # AI/budget recovered — cache poisoning, fixed in v2.
        if (question and not body.history
                and (source != SOURCE_SCRIPTED
                     or _decision == "scripted_exact_fact")):
            _cache_put(cache_key, answer, source)
        return {"answer": answer, "source": source, "mode": mode,
                "persona": persona, "teacher_role": teacher_role,
                "intelligence_role": role,
                "language": lang, "paper_only": True,
                "trade_permission": False,
                "permissions": dict(PERMISSIONS),
                "labels": list(LABELS),
                "sources": digest.get("sources") or [],
                "generated_at": digest.get("generated_at"),
                "context_scope": digest.get("context_scope"),
                "intent": _intent, "route": _route,
                "ai_status": _ai_status,
                "advanced_intelligence_v2": True,
                "advanced_intelligence_v3": True,
                "learning": _learning_status(user_id, question,
                                             _intent, lang),
                "ask_anything": ASK_ANYTHING[lang],
                "suggestions": suggestion_chips(
                    lang, teacher_role if persona == "teacher"
                    else role, 0, _intent),
                "scale": budget_status(user_id)}


    @router.get("/cross-device")
    async def cross_device_get(request: Request):
        """Own cross-device memory only — per-user isolation."""
        user = await get_current_user(request, db)
        import cross_device_memory as _cd
        return _cd.get_cross_device(str(user.get("user_id") or "unknown"))

    @router.put("/cross-device")
    async def cross_device_put(body: Dict[str, Any], request: Request):
        """Store own preferences/history; strategy/risk keys are
        stripped server-side and can never be set from here."""
        user = await get_current_user(request, db)
        import cross_device_memory as _cd
        return _cd.put_cross_device(
            str(user.get("user_id") or "unknown"), body)

    @router.post("/feedback")
    async def trader_feedback(body: Dict[str, Any], request: Request):
        """Thumbs/correction for one answer (own memory only).
        Feedback personalizes; a correction files a PENDING
        knowledge proposal — never auto-applied."""
        user = await get_current_user(request, db)
        user_id = str(user.get("user_id") or "unknown")
        import learning_loop as _ll
        row = _ll.record_feedback(
            user_id, str(body.get("persona") or "enforcer"),
            str(body.get("role") or ""), str(body.get("intent") or ""),
            str(body.get("rating") or "up"),
            str(body.get("question") or ""),
            str(body.get("correction") or ""))
        return {"ok": True, "feedback": row,
                "learning": _ll.knowledge_status(),
                "paper_only": True, "trade_permission": False}

    @router.get("/memory")
    async def trader_memory(request: Request):
        """Own preferences only — per-user isolation."""
        user = await get_current_user(request, db)
        user_id = str(user.get("user_id") or "unknown")
        import learning_loop as _ll
        row = _ll.get_memory(user_id)
        row.pop("feedback", None)
        return {"memory": row, "learning": _ll.knowledge_status(),
                "paper_only": True, "trade_permission": False}

    @router.post("/knowledge/approve")
    async def knowledge_approve(body: Dict[str, Any],
                                request: Request):
        """Founder/admin approval of a knowledge proposal.
        Records a versioned note; edits no code/strategy/risk."""
        user = await get_current_user(request, db)
        import learning_loop as _ll
        result = _ll.approve_knowledge(
            str(body.get("proposal_id") or ""),
            str(user.get("role") or ""))
        if not result.get("ok"):
            raise HTTPException(status_code=403,
                                detail=result.get("error"))
        return {**result, "paper_only": True,
                "trade_permission": False}

    return router
