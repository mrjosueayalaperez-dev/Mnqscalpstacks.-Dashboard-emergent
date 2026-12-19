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
                _director_line(digest, lang), _gamma_line(digest, lang),
                _journal_line(digest, lang), str(digest.get("operator_state")),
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
                _director_line(digest, lang), _gamma_line(digest, lang),
                _journal_line(digest, lang), str(digest.get("operator_state")),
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
                _director_line(digest, lang), _gamma_line(digest, lang),
                _journal_line(digest, lang), str(digest.get("operator_state")),
            ]
        else:
            body = [
                "COMANDO — buscar / comprar / vender, solo paper/entrenamiento:",
                "Buscar devuelve evidencia de investigación, no una orden. "
                "Comprar/vender solo prepara una tarjeta de 1 MNQ con "
                "verificaciones de riesgo visibles; nada se envía hasta "
                "que el trader diga confirmo paper. Este chat nunca "
                "ejecuta. Sin bróker, sin Apex, sin dinero real.",
                _director_line(digest, lang), _gamma_line(digest, lang),
                _journal_line(digest, lang), str(digest.get("operator_state")),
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
                _gamma_line(digest, lang),
                _journal_line(digest, lang),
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
                _gamma_line(digest, lang),
                _journal_line(digest, lang),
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
        "personalized financial advice. Under 300 words, plain text."
    )


class TraderBody(BaseModel):
    message: str = Field(default="", max_length=2000)
    mode: str = "moment"
    intelligence_role: str = "watch"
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
        question = (body.message or "").strip()
        digest = await context_fn()

        try:
            from copilot import is_execution_request
            execution = bool(question) and is_execution_request(question)
        except Exception:
            execution = False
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
                f"MODE: {mode}\nQUESTION: {question or '(no question — brief me)'}\n"
                f"PRIOR TURNS JSON:\n{_json.dumps(hist, default=str)[:4000]}\n"
                f"CONTEXT JSON:\n{_json.dumps(digest, default=str)[:9000]}")
            try:
                result = await ai_fn(ai_system_prompt(mode, lang, role),
                                     user_prompt, lang)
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
            answer = scripted_answer(mode, question, digest, lang)
        if source != SOURCE_SCRIPTED:
            answer = (f"{answer}\n\n{_sources_line(digest, lang)}"
                      f"\n\n{DISCLAIMER[lang]}")
        return {"answer": answer, "source": source, "mode": mode,
                "intelligence_role": role,
                "language": lang, "paper_only": True,
                "trade_permission": False,
                "permissions": dict(PERMISSIONS),
                "labels": list(LABELS),
                "sources": digest.get("sources") or [],
                "generated_at": digest.get("generated_at")}

    return router
