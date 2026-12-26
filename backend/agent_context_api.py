"""Agent context route — wires the merged-but-inert intelligence agents
(A2/A4/A5/A7/A8/A9) into one read-only dashboard surface (Dec 17, 2026).

Audit finding this closes: A2 market_data, A4 footprint_delta, A5
volcandle, A7 cross_market, A8 validator and A9 sentinel were merged
(PR #47 era) but imported nowhere outside their own tests — merged !=
wired. A6 gamma context (PRs #59-#61) is unified into this cycle: the route
fetches the cached gamma levels once and A6 reports them here, with
/api/gamma-context retained as the detailed surface.
A1 Director (director.py) summarizes the cycle and A3 DOM
(dom_context.py) serves an ESTIMATED tape ladder — never true depth.
Both are supporting only; nothing is simulated as live/depth.

GET /api/agent-context
  Runs each agent once over the dashboard's own current inputs (the
  market_feed bar cache + tick, and the paper bridge status/journal
  read surfaces) and returns a per-agent summary: status, record
  count, classifications seen, and the last few records. Every agent
  is isolated: an exception in one becomes that agent's ERROR entry,
  never a 500 for the route and never a fabricated record.

Supporting context ONLY, by construction:
  * trade_permission is always False, at the top level and per agent.
  * Nothing here arms, approves, qualifies, blocks, sizes or places
    anything. Strategy B paper rules (1 MNQ, $369/trade cap, $600
    daily max loss, session flatten times) are untouched.
  * A7 has no second-leg (NQ) bar feed connected, so it honestly
    returns its own UNVERIFIABLE record naming the missing leg.
  * A9's kill-switch expectation is the founder's standing "off";
    its arming expectation comes from the optional env
    AGENT_CONTEXT_EXPECTED_AUTOMATION_PAUSED (true/false). Without
    that env the observed arming state is used and the entry says
    so — an expectation is never silently invented.
  * Records are capped in the response; counts are exact.
"""
import asyncio
import copy
import hashlib
import json
import logging
import os
import time
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

logger = logging.getLogger(__name__)
ET = ZoneInfo("America/New_York")
MAX_RECORDS_PER_AGENT = 5

# Bilingual labels (EN/ES parity): every agent carries both.
AGENT_LABELS = {
    "A1": {"en": "A1 — Director brief (supporting)", "es": "A1 — Resumen del Director (de apoyo)"},
    "A2": {"en": "A2 — Market Data / feed truth", "es": "A2 — Datos de mercado / verdad del feed"},
    "A3": {"en": "A3 — DOM estimated tape (not true depth)", "es": "A3 — DOM cinta estimada (no profundidad real)"},
    "A4": {"en": "A4 — Footprint & delta (estimated)", "es": "A4 — Footprint y delta (estimado)"},
    "A5": {"en": "A5 — Volume & candle classification", "es": "A5 — Clasificación de volumen y velas"},
    "A6": {"en": "A6 — Gamma context (delayed, supporting)", "es": "A6 — Contexto gamma (retrasado, de apoyo)"},
    "A7": {"en": "A7 — Cross-market (NQ vs MNQ only)", "es": "A7 — Entre mercados (solo NQ vs MNQ)"},
    "A8": {"en": "A8 — Independent validation", "es": "A8 — Validación independiente"},
    "A9": {"en": "A9 — Sentinel: 8 watch/report roles (read-only)", "es": "A9 — Centinela: 8 roles de vigilancia/reporte (solo lectura)"},
}


def _entry(agent_id: str, status: str, records: Optional[List[Dict[str, Any]]] = None,
           note: str = "", extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    records = records or []
    classifications = Counter(
        str(r.get("classification")) for r in records if isinstance(r, dict))
    entry = {
        "agent_id": agent_id,
        "label": AGENT_LABELS[agent_id],
        "status": status,
        "supporting_only": True,
        "trade_permission": False,
        "record_count": len(records),
        "classifications": dict(classifications),
        "records": records[-MAX_RECORDS_PER_AGENT:],
        "note": note,
    }
    if extra:
        entry.update(extra)
    return entry


def _run(agent_id: str, fn, note: str = "") -> Dict[str, Any]:
    """Run one agent; isolate failure as an honest ERROR entry."""
    try:
        result = fn()
        if isinstance(result, dict) and "records" in result:
            return _entry(agent_id, result.get("cycle_status") or "OK",
                          result.get("records") or [], note,
                          {k: v for k, v in result.items()
                           if k not in ("records", "cycle_status")})
        return _entry(agent_id, "OK", list(result or []), note)
    except Exception as exc:  # one agent must never 500 the route
        logger.warning("agent-context %s failed: %s", agent_id, exc)
        return _entry(agent_id, "ERROR", [],
                      f"{type(exc).__name__}: agent raised; no record fabricated.")


def build_agent_context(*, bars: Optional[List[Dict[str, Any]]] = None,
                        tick: Optional[Dict[str, Any]] = None,
                        bars_fetched_at: Optional[float] = None,
                        status: Optional[Dict[str, Any]] = None,
                        journal: Optional[List[Dict[str, Any]]] = None,
                        gamma: Optional[Dict[str, Any]] = None,
                        analyst_calls_today: Optional[float] = None,
                        now: Optional[datetime] = None) -> Dict[str, Any]:
    """Assemble one agent-context cycle from plain inputs (testable).

    Pure with respect to its arguments: no network, no writes, no
    bridge mutation. The route below supplies live read surfaces.
    """
    now = now or datetime.now(timezone.utc)
    bars = list(bars or [])
    agents: Dict[str, Dict[str, Any]] = {}

    def _a3():
        from dom_context import build_dom_context
        dom = build_dom_context(bars)
        return {"cycle_status": dom["cycle_status"], "records": [dom],
                "is_true_depth": False, "depth_available": False,
                "dom_label": dom["label"]}
    agents["A3"] = _run("A3", _a3,
                        "ESTIMATED tape ladder from 1m bars; not true "
                        "depth, no order book / Level 2 in this feed.")

    def _a2():
        from market_data import evaluate_cycle
        return evaluate_cycle({
            "now": now, "instrument": "MNQ",
            "feed": {"bars": bars, "bars_fetched_at": bars_fetched_at,
                     "tick": tick},
            "candles": None, "receiver": None})
    agents["A2"] = _run("A2", _a2,
                        "Feed freshness/gaps over the dashboard bar cache.")

    a4_records: List[Dict[str, Any]] = []

    def _a4():
        from footprint_delta.agent import FootprintDeltaAgent
        session_date = now.astimezone(ET).date().isoformat()
        records = FootprintDeltaAgent(store=None).run_session(
            bars, session_date=session_date)
        a4_records.extend(records)
        return records
    agents["A4"] = _run("A4", _a4,
                        "Bar-derived estimator splits; corroborating only, "
                        "never sufficient alone.")

    a5_records: List[Dict[str, Any]] = []

    def _a5():
        from footprint_delta.agent import adapt_bars
        from intelligence_layer.spec import STRATEGY_B_SPEC_FILE, load_spec
        from intelligence_layer.volcandle import classify_session
        records = classify_session(load_spec(STRATEGY_B_SPEC_FILE),
                                   adapt_bars(bars))
        a5_records.extend(records)
        return records
    agents["A5"] = _run("A5", _a5,
                        "Bubble/candle classes under the Strategy B spec; "
                        "confirmation evidence only. Thresholds are "
                        "PROPOSED (table PROPOSED-0.1), not founder-"
                        "ratified; classes are evidence, never permission.")
    if agents["A5"]["status"] != "ERROR":
        agents["A5"].update({
            "thresholds_status": "PROPOSED_UNRATIFIED",
            "thresholds_label": {
                "en": "Thresholds PROPOSED — awaiting founder ratification",
                "es": "Umbrales PROPUESTOS — en espera de ratificación "
                      "del fundador"}})

    def _a6():
        levels = dict(gamma or {})
        levels.pop("_mnq_price", None)
        status = str(levels.get("status") or "NO_DATA")
        record = {"classification": status,
                  "source": levels.get("source"),
                  "spot": levels.get("spot"),
                  "gamma_flip": levels.get("gamma_flip"),
                  "call_wall": levels.get("call_wall"),
                  "put_wall": levels.get("put_wall"),
                  "as_of": levels.get("as_of") or levels.get("date"),
                  "attempts": levels.get("attempts") or []}
        return {"cycle_status": status, "records": [record],
                "route": "/api/gamma-context",
                "delayed": True}
    agents["A6"] = _run("A6", _a6,
                        "Gamma levels unified into this cycle from the "
                        "cached /api/gamma-context fetch (delayed, "
                        "supporting only); NO_DATA is stated, never "
                        "fabricated.")

    def _a7():
        from cross_market.cross_market import compare_pair
        return [compare_pair(
            {"instrument": "MNQ", "bars": bars,
             "data_source": "dashboard_feed", "data_label": "DELAYED"},
            {"instrument": "NQ", "bars": [],
             "data_source": "not_connected", "data_label": "NO_DATA"})]
    agents["A7"] = _run("A7", _a7,
                        "No NQ second-leg feed is connected, so A7 "
                        "honestly reports UNVERIFIABLE naming the leg.")

    def _a8():
        from validator.validator import validate_records
        result = validate_records(bars, a4_records + a5_records, now=now)
        # Detail over the FULL cycle, before _entry caps records to the
        # last MAX_RECORDS_PER_AGENT: computing it from the capped list
        # hid discrepancies (Dec 25: 640/3/56 classifications, detail
        # showed only those in the last 5 records).
        _disc = [r for r in result.get("records", [])
                 if isinstance(r, dict)
                 and r.get("classification") == "DISCREPANCY"]
        _by_check = Counter(str(r.get("check")) for r in _disc)
        result["discrepancy_detail"] = {
            "discrepancies_total": len(_disc),
            "discrepancies_in_last_records": len(_disc),
            "detail_scope": "full_cycle",
            "records_capped_to": MAX_RECORDS_PER_AGENT,
            "by_check": dict(_by_check),
            "examples": [
                {"check": r.get("check"),
                 "checked_agent_id": r.get("checked_agent_id"),
                 "observation": str(r.get("observation"))[:240]}
                for r in _disc[:3]],
            "meaning": {
                "en": ("A8 re-derived A4/A5 claims from the source "
                       "bars; DISCREPANCY claims disagreed (see "
                       "by_check/examples and coverage counts) and "
                       "must not be relied on. Paper/watch only."),
                "es": ("A8 re-derivó las afirmaciones de A4/A5 desde "
                       "las velas fuente; las marcadas DISCREPANCY no "
                       "coincidieron (ver by_check/examples y la "
                       "cobertura) y no deben usarse. Solo paper/"
                       "observación.")}}
        return result
    agents["A8"] = _run("A8", _a8,
                        "Independent check of this cycle's A4/A5 records "
                        "against the source bars; coverage is reported. "
                        "DISCREPANCY means a claim failed re-derivation "
                        "and is not trusted — it blocks nothing and "
                        "grants nothing.")

    def _a9():
        from sentinel.sentinel import evaluate_cycle
        risk = ((status or {}).get("risk") or {})
        env_expected = os.environ.get(
            "AGENT_CONTEXT_EXPECTED_AUTOMATION_PAUSED", "").strip().lower()
        if env_expected in ("true", "1", "yes"):
            expected_paused, basis = True, "env AGENT_CONTEXT_EXPECTED_AUTOMATION_PAUSED"
        elif env_expected in ("false", "0", "no"):
            expected_paused, basis = False, "env AGENT_CONTEXT_EXPECTED_AUTOMATION_PAUSED"
        else:
            expected_paused = bool(risk.get("automation_paused", True))
            basis = ("observed state (no founder arming expectation on "
                     "record in this surface; set "
                     "AGENT_CONTEXT_EXPECTED_AUTOMATION_PAUSED to arm "
                     "this check)")
        _conn = (status or {}).get("connectivity") or {}
        feed = (_conn.get("feed") or (status or {}).get("feed_truth")
                or {})
        if not feed and tick:
            import time as _time
            fetched = tick.get("fetched_at") or bars_fetched_at
            feed = {"source": tick.get("source") or "market_feed tick",
                    "live_feed": False,
                    "price_age_seconds": (
                        round(_time.time() - fetched, 1)
                        if fetched else None)}
        move15 = None
        closes = [b.get("close") for b in bars
                  if isinstance(b, dict)
                  and isinstance(b.get("close"), (int, float))]
        if len(closes) >= 16:
            move15 = round(closes[-1] - closes[-16], 2)
        result = evaluate_cycle(
            {"status": status or {}, "journal": journal or [],
             "feed": feed, "market": {"move_15m_points": move15},
             "analyst_calls_today": analyst_calls_today},
            {"kill_switch": False, "automation_paused": expected_paused,
             "flags": {}},
            now=now)
        result["expectation_basis"] = basis
        # Full-cycle detail before the last-5 record cap (same defect
        # as A8 above): capped records hid UNVERIFIABLE conditions.
        _unv = [r for r in result.get("records", [])
                if isinstance(r, dict)
                and r.get("classification") == "UNVERIFIABLE"]
        result["unverifiable_detail"] = {
            "unverifiable_total": len(_unv),
            "unverifiable_in_last_records": len(_unv),
            "detail_scope": "full_cycle",
            "records_capped_to": MAX_RECORDS_PER_AGENT,
            "conditions": [
                {"watched_condition": r.get("watched_condition"),
                 "reason": str(r.get("uncertainty") or
                               r.get("observation"))[:240]}
                for r in _unv[:5]],
            "analyst_calls_today_supplied": analyst_calls_today,
            "meaning": {
                "en": ("Each UNVERIFIABLE condition could not be read "
                       "from the paper surfaces this cycle; the "
                       "reason is stated per condition. Supplying "
                       "the missing input (not assuming it) is the "
                       "fix."),
                "es": ("Cada condición UNVERIFIABLE no pudo leerse de "
                       "las superficies paper en este ciclo; el "
                       "motivo se indica por condición. La corrección "
                       "es aportar el dato faltante, no suponerlo.")}}
        return result
    agents["A9"] = _run("A9", _a9,
                        "Read-only watch over paper status/journal; "
                        "cannot authorize, block or override anything. "
                        "UNVERIFIABLE names the unreadable condition; "
                        "it is never assumed compliant.")

    def _a1():
        from director import build_director_brief
        brief = build_director_brief(
            [agents[k] for k in sorted(agents)], bars_supplied=len(bars))
        return {"cycle_status": brief["cycle_status"],
                "records": [brief],
                "agents_ok": brief["agents_ok"],
                "agents_attention": brief["agents_attention"]}
    agents["A1"] = _run("A1", _a1,
                        "Director brief over this cycle (EN/ES); "
                        "supporting only, no directional trade call.")

    context = {
        "status": "OK",
        "generated_at": now.isoformat(),
        "paper_only": True,
        "supporting_only": True,
        "trade_permission": False,
        "bars_supplied": len(bars),
        "agents": [agents[k] for k in sorted(agents)],
        "note": ("Context for verifying setups while testing. No agent "
                 "here grants trade permission or changes Strategy B "
                 "paper rules (1 MNQ, $369/trade, $600/day)."),
        "note_es": ("Contexto para verificar configuraciones durante "
                    "las pruebas. Ningún agente aquí otorga permiso "
                    "para operar ni cambia las reglas paper de la "
                    "Estrategia B (1 MNQ, $369/operación, $600/día)."),
    }
    try:
        from agent_reports import sign_agent_reports
        context["signed_reports"] = sign_agent_reports(context)
    except Exception as exc:  # reporting must never 500 the cycle
        logger.warning("agent signed reports failed: %s", exc)
        context["signed_reports"] = {
            "status": "ERROR", "signed_count": 0, "reports": [],
            "trade_permission": False,
            "note": "Signed-report generation failed; no signature "
                    "fabricated.",
            "note_es": "La generación de informes firmados falló; "
                       "no se fabricó ninguna firma."}
    return context


def build_agent_context_router() -> APIRouter:
    router = APIRouter(tags=["agent-context"])

    async def _cycle() -> Dict[str, Any]:
        bars, tick, fetched_at, status, journal = [], None, None, None, []
        try:
            from market_feed import get_bars, get_last
            bars = get_bars()
            tick = get_last()
            fetched_at = (tick or {}).get("fetched_at")
        except Exception as exc:
            logger.warning("agent-context feed read failed: %s", exc)
        try:
            import paper_bridge_api as _pb
            bridge = _pb.get_bridge()
            status = bridge.status()
            journal = (_pb.read_journal_rows(bridge.db_path, 200)
                       .get("journal", {}).get("entries", []))
        except Exception as exc:
            logger.warning("agent-context bridge read failed: %s", exc)
        gamma = None
        try:
            from gamma_api import _fetch_levels
            gamma = await _fetch_levels()
        except Exception as exc:
            logger.warning("agent-context gamma read failed: %s", exc)
            gamma = {"status": "NO_DATA",
                     "attempts": [{"source": "gamma_api",
                                   "result": type(exc).__name__}]}
        analyst_calls = None
        try:
            from analyst_ai import calls_today
            analyst_calls = calls_today()
        except Exception as exc:
            logger.warning("agent-context analyst usage read failed: %s",
                           exc)
        return build_agent_context(bars=bars, tick=tick,
                                   bars_fetched_at=fetched_at,
                                   status=status, journal=journal,
                                   gamma=gamma,
                                   analyst_calls_today=analyst_calls)

    # Polling diet (founder Dec 20, 1000 students): one shared cycle
    # per TTL for every dashboard, single-flight, ETag/304 so repeat
    # polls cost almost nothing. Layout/displays unchanged.
    _cache: Dict[str, Any] = {"ctx": None, "at": 0.0, "etag": ""}
    _lock = asyncio.Lock()

    def _ttl() -> int:
        try:
            return max(5, min(int(os.environ.get(
                "AGENT_CONTEXT_CACHE_TTL_SECONDS", "") or 15), 120))
        except ValueError:
            return 15

    async def _cached_cycle() -> Dict[str, Any]:
        if _cache["ctx"] is not None and time.time() - _cache["at"] < _ttl():
            return copy.deepcopy(_cache["ctx"])
        async with _lock:
            if (_cache["ctx"] is not None
                    and time.time() - _cache["at"] < _ttl()):
                return copy.deepcopy(_cache["ctx"])
            ctx = await _cycle()
            etag = hashlib.sha256(json.dumps(
                ctx, sort_keys=True, default=str).encode()).hexdigest()[:24]
            ctx["cache"] = {"ttl_seconds": _ttl(), "etag": etag,
                            "shared_snapshot": True}
            _cache.update({"ctx": copy.deepcopy(ctx),
                           "at": time.time(), "etag": etag})
            return ctx

    @router.get("/agent-context")
    async def agent_context_route(request: Request):
        ctx = await _cached_cycle()
        etag = (ctx.get("cache") or {}).get("etag", "")
        headers = {"ETag": f'"{etag}"',
                   "Cache-Control": f"private, max-age={_ttl()}"}
        if request.headers.get("if-none-match", "").strip('"') == etag and etag:
            return Response(status_code=304, headers=headers)
        return JSONResponse(ctx, headers=headers)

    @router.get("/agent-reports")
    async def agent_reports_route() -> Dict[str, Any]:
        """Per-agent Connect-signed reports for this cycle (A1-A9).

        Signed only when the founder has placed each role seed in
        this runtime; otherwise each envelope is honestly UNSIGNED.
        """
        context = await _cached_cycle()
        return context.get("signed_reports") or {
            "status": "ERROR", "signed_count": 0, "reports": [],
            "trade_permission": False}

    return router
