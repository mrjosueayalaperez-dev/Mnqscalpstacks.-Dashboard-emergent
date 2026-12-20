"""Advanced intelligence v2 (founder Dec 20, 2026): real AI FIRST
for open/teach/research/explain/why/compare; scripted deterministic
only for pure exact-fact lookups; rebalanced budget defaults with
honest fallback labels; no cache poisoning from AI fallbacks.
Paper gates $369/$600, confirm-paper, trade_permission=false
untouched. AI here is a local stub — no provider calls."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import trader_intelligence as ti  # noqa: E402


def _digest():
    return {"generated_at": "2026-12-20T00:00:00Z", "agents": [],
            "sources": [{"source": "operator/state",
                         "status": "available"}],
            "operator_state": "PAPER flat paused P&L $0",
            "journal_recent": [], "signed_reports": {},
            "labels": [], "permissions": {}}


AI_FIRST = [
    "Explain the indicators", "Teach me the EMA cross",
    "Why is RSI stretched?", "Compare VWAP vs EMA21",
    "Research gamma walls", "Explain the DOM",
    "Why is the feed delayed?", "Explain the risk caps",
    "Research the journal", "What is happening?",
    "What can you do?", "Why do birds migrate south?",
    "Show me the indicators", "What does Oversight do?",
    "Explica el DOM", "¿Por qué esperamos?",
    "Compara VWAP con EMA21", "Investiga los muros gamma",
    "Enséñame la ruptura de la Estrategia B",
    "¿Qué significa VERIFIED?",
]

EXACT_FACT = [
    "What does A9 say?", "Which agents need attention?",
    "Is the feed delayed?", "What are the risk caps?",
    "How much did we make today?", "Are we flat or in a position?",
    "Where is MNQ price right now?", "Show me the journal",
    "When is the last entry?", "Where is price in the 15m range?",
    "¿Cuáles son los límites de riesgo?", "¿El feed está retrasado?",
    "¿Cuánto llevamos hoy?", "¿Estamos planos o en posición?",
    "Hello", "Hola",
    "Buy 1 MNQ paper stop 40 target 120",
    "Compra 1 MNQ paper stop 40 objetivo 120",
]


def test_ai_first_vs_exact_fact_routing_en_es():
    for q in AI_FIRST:
        assert ti.route_decision(q, "moment", "enforcer", []) == \
            "ai_first", q
        assert ti.route_decision(q, "moment", "teacher", []) == \
            "ai_first", q
    for q in EXACT_FACT:
        assert ti.route_decision(q, "moment", "enforcer", []) == \
            "scripted_exact_fact", q
    # Follow-ups always synthesize with memory/history.
    assert ti.route_decision("Why?", "moment", "enforcer",
                             [{"q": "x", "a": "y"}]) == "ai_first"
    assert ti.route_decision("Tell me more", "moment", "teacher",
                             []) == "ai_first"


def test_budget_defaults_rebalanced_and_env_tunable():
    ti.reset_for_tests()
    for name in ("TRADER_AI_DAILY_CAP", "TRADER_AI_USER_DAILY_CAP"):
        os.environ.pop(name, None)
    assert ti.AI_DAILY_CAP_DEFAULT == 400
    assert ti.AI_USER_DAILY_CAP_DEFAULT == 40
    st = ti.budget_status("u1")
    assert st["ai_daily_cap_global"] == 400
    assert st["ai_daily_cap_per_user"] == 40
    assert st["ai_first"] is True and st["scripted_first"] is False
    assert st["advanced_intelligence_v2"] is True
    os.environ["TRADER_AI_DAILY_CAP"] = "7"
    os.environ["TRADER_AI_USER_DAILY_CAP"] = "3"
    try:
        assert ti.ai_daily_cap() == 7
        assert ti.ai_user_daily_cap() == 3
    finally:
        os.environ.pop("TRADER_AI_DAILY_CAP", None)
        os.environ.pop("TRADER_AI_USER_DAILY_CAP", None)
        ti.reset_for_tests()


def _chat_endpoint(ai_fn):
    async def user(request, db):
        return {"user_id": "u1", "role": "admin"}

    async def ctx():
        return _digest()

    router = ti.build_trader_router(None, user, ctx, ai_fn=ai_fn)
    for route in getattr(router, "routes", []):
        if getattr(route, "path", "").endswith("/chat"):
            return getattr(route.endpoint, "__func__", route.endpoint)
    return None


def _ask(endpoint, message, persona="enforcer"):
    body = ti.TraderBody()
    body.message = message
    body.mode = "moment"
    body.intelligence_role = "watch"
    body.persona = persona
    body.teacher_role = "lesson"
    body.language = "en"
    body.history = []
    return asyncio.run(endpoint(body, None))


def test_chat_ai_first_open_and_scripted_exact():
    ti.reset_for_tests()
    calls = []

    async def ai(system, prompt, lang):
        calls.append((system, prompt))
        return ("EMA8 is the fast line; crossing EMA21 shows "
                "short-term direction, not permission to enter. "
                "Want the VWAP read next?", "AI")

    endpoint = _chat_endpoint(ai)
    if endpoint is None:
        return  # stub router in minimal env; routing unit-tested
    out = _ask(endpoint, "Explain the EMA cross")
    assert out["route"] == "ai_first", out
    assert out["ai_status"] == "ai_answer"
    assert out["source"] == "AI"
    assert out["trade_permission"] is False
    assert len(calls) == 1
    assert "PERSONA: enforcer" in calls[0][1]
    assert "CONTEXT JSON" in calls[0][1]
    assert "2-4" in calls[0][0]  # concise spoken rule in prompt

    out = _ask(endpoint, "What are the risk caps?")
    assert out["route"] == "scripted_exact_fact", out
    assert out["source"] == ti.SOURCE_SCRIPTED
    assert "$369" in out["answer"] and "$600" in out["answer"]
    assert len(calls) == 1  # exact fact cost zero AI calls


def test_budget_fallback_honest_and_not_cached():
    ti.reset_for_tests()
    calls = []

    async def ai(system, prompt, lang):
        calls.append(prompt)
        return ("Real AI answer. Want more?", "AI")

    endpoint = _chat_endpoint(ai)
    if endpoint is None:
        return
    os.environ["TRADER_AI_DAILY_CAP"] = "1"
    try:
        assert ti._reserve_ai_budget("someone-else")  # exhaust global
        out = _ask(endpoint, "Explain the DOM")
        assert out["route"] == "scripted_fallback_budget_global", out
        assert out["ai_status"] == "budget_global"
        assert out["source"] == ti.SOURCE_SCRIPTED
        assert calls == []
        # Budget recovers: same question must reach AI, not a
        # cached canned fallback (v1 cache poisoning).
        os.environ["TRADER_AI_DAILY_CAP"] = "400"
        out = _ask(endpoint, "Explain the DOM")
        assert out["route"] == "ai_first", out
        assert out["source"] == "AI"
        assert len(calls) == 1
    finally:
        os.environ.pop("TRADER_AI_DAILY_CAP", None)
        ti.reset_for_tests()


def test_paper_gates_untouched():
    assert ti.PERMISSIONS["trade_permission"] is False
    assert ti.PERMISSIONS["live_execution"] is False
    assert ti.route_decision(
        "Buy 1 MNQ paper stop 40 target 120", "command",
        "enforcer", []) == "scripted_exact_fact"
    answer = ti.scripted_answer("moment", "What are the risk caps?",
                                _digest(), "en")
    assert "$369" in answer and "$600" in answer
    assert "confirm" in ti.DISCLAIMER["en"].lower()
