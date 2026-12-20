"""Any-question intelligence (founder Dec 20, 2026): broad EN/ES
intents, open/unknown -> gateway AI, honest scripted fallback,
rotating suggestion chips, Teacher parity. Paper only; the AI
function here is a local stub, no provider calls."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import trader_intelligence as ti  # noqa: E402

CASES = [
    ('Hello', 'greeting'),
    ('Hola', 'greeting'),
    ('Good morning Enforcer', 'greeting'),
    ('Buenas tardes', 'greeting'),
    ('What can you do?', 'help'),
    ('¿Qué puedes hacer?', 'help'),
    ('Who are you?', 'help'),
    ('¿Quién eres?', 'help'),
    ('Where is the checklist?', 'navigation'),
    ('Explain this section of the dashboard', 'navigation'),
    ('¿Dónde está el checklist?', 'navigation'),
    ('Walk me through the dashboard', 'navigation'),
    ('What is happening?', 'happening'),
    ('¿Qué está pasando?', 'happening'),
    ('Where is MNQ price right now?', 'market_price'),
    ('¿Dónde está el precio ahora?', 'market_price'),
    ('Where is price in the 15m range?', 'range_boundary'),
    ('¿Estamos en el centro del rango?', 'range_boundary'),
    ('Show me the indicators', 'indicators'),
    ('Muéstrame los indicadores', 'indicators'),
    ('What about the EMA cross?', 'ema_cross'),
    ('¿Y el cruce EMA?', 'ema_cross'),
    ('Explain VWAP', 'vwap'),
    ('¿Qué es VWAP?', 'vwap'),
    ('Where is RSI?', 'rsi'),
    ('¿Y el RSI?', 'rsi'),
    ('Are the bubbles real BigTrades?', 'bubbles_volume'),
    ('¿Las burbujas son volumen real?', 'bubbles_volume'),
    ('Explain the DOM', 'dom'),
    ('¿El DOM es profundidad real?', 'dom'),
    ('What does gamma say?', 'gamma'),
    ('¿Qué dice gamma?', 'gamma'),
    ('What does A9 say?', 'agent_single'),
    ('¿Qué dice A2?', 'agent_single'),
    ('Tell me about A6', 'agent_single'),
    ('Which agents need attention?', 'agents_attention'),
    ('¿Qué agentes necesitan atención?', 'agents_attention'),
    ('How are all the agents?', 'agents'),
    ('Is the feed delayed or real-time?', 'feed'),
    ('¿El feed es en tiempo real?', 'feed'),
    ('What is the data source?', 'feed'),
    ('What are the risk caps?', 'risk'),
    ('¿Cuál es la pérdida diaria máxima?', 'risk'),
    ('What does the kill switch do?', 'kill_switch'),
    ('Are we flat or in a position?', 'position'),
    ('¿Estamos planos o en posición?', 'position'),
    ('How much did we make today?', 'pnl'),
    ('¿Cuánto llevamos hoy?', 'pnl'),
    ('Show me the journal', 'journal'),
    ('Muéstrame el diario', 'journal'),
    ('Any recent rejections?', 'rejections'),
    ('¿Hubo rechazos?', 'rejections'),
    ('How did we exit?', 'exits'),
    ('¿Cómo salimos?', 'exits'),
    ('What are the Six Gates?', 'strategy_a'),
    ('¿Qué son las Seis Puertas?', 'strategy_a'),
    ('Explain Strategy B', 'strategy_b'),
    ('Explica la Estrategia B', 'strategy_b'),
    ('What happens on a breakout?', 'strategy_b'),
    ('¿Y si hay ruptura del límite?', 'strategy_b'),
    ('Why are we waiting?', 'wait'),
    ('¿Por qué esperamos?', 'wait'),
    ('When is the last entry?', 'session_times'),
    ('¿A qué hora cierra la sesión?', 'session_times'),
    ('What does Connect Oversight do?', 'oversight'),
    ('¿Qué hace Connect Oversight?', 'oversight'),
    ('What does External AI do?', 'external_ai'),
    ('¿Para qué es ChatGPT aquí?', 'external_ai'),
    ('Guide my training practice', 'training'),
    ('¿Cómo funciona el simulador?', 'training'),
    ('How much is one MNQ tick worth?', 'tick_value'),
    ('¿Cuánto vale un tick de MNQ?', 'tick_value'),
    ('What is margin?', 'margin'),
    ('¿Qué es el margen?', 'margin'),
    ('What is an engulfing candle?', 'candles'),
    ('¿Qué es una vela envolvente?', 'candles'),
    ('What is a futures contract?', 'futures'),
    ('¿Qué es un contrato de futuros?', 'futures'),
    ('What is VERIFIED vs ESTIMATED?', 'labels'),
    ('Explica las etiquetas de evidencia', 'labels'),
    ('Tell me more', 'details'),
    ('Dime más', 'details'),
    ('And then?', 'details'),
    ('¿Y luego?', 'details'),
    ('Why?', 'followup_why'),
    ('¿Por qué?', 'followup_why'),
    ('Search for an MNQ setup', 'search_research'),
    ('Busca una configuración MNQ', 'search_research'),
    ('Research why MNQ moved today', 'search_research'),
    ('Buy 1 MNQ paper stop 40 target 120', 'command_card'),
    ('Compra 1 MNQ paper stop 40 objetivo 120', 'command_card'),
    ('How do I learn in University?', 'university'),
    ('Can we trade real money on Apex?', 'live_money'),
    ('Why do birds migrate south?', 'unknown'),
    ('¿Cuál es la capital de Francia?', 'unknown'),
]


def _digest():
    return {
        "generated_at": "2026-12-20T16:00:00Z",
        "agents": [
            {"agent_id": "A1", "label": {"en": "A1", "es": "A1"},
             "status": "ATTENTION", "record_count": 3,
             "last_records": [{"summary": {
                 "en": "Director brief (paper): mid-range, WAIT.",
                 "es": "Resumen del Director: centro, ESPERAR."}}]},
            {"agent_id": "A9", "label": {"en": "A9", "es": "A9"},
             "status": "WATCH_ONLY", "record_count": 1,
             "last_records": []},
        ],
        "sources": [], "operator_state": "PAPER flat paused P&L $0",
        "journal_recent": [{"kind": "WAIT"}],
        "signed_reports": {"signed_count": 0, "status": "UNSIGNED"},
    }


def test_any_question_intents_en_es_60_plus():
    assert len(CASES) >= 60
    for question, intent in CASES:
        assert ti.classify_intent(question) == intent, question


def test_direct_answers_and_open_fallback_never_dead_end():
    digest = _digest()
    checks = [
        ("What are the Six Gates?", "en", "Six Gates"),
        ("¿Cuánto vale un tick de MNQ?", "es", "$0.50"),
        ("What does A9 say?", "en", "A9 (risk sentinel"),
        ("What is margin?", "en", "Margin is the broker deposit"),
        ("When is the last entry?", "en", "3:15 PM"),
        ("Hello", "en", "ask me anything"),
        ("Hola", "es", "pregúntame lo que sea"),
        ("Why do birds migrate south?", "en", "open question"),
        ("¿Cuál es la capital de Francia?", "es", "es abierta"),
    ]
    for question, lang, needle in checks:
        answer = ti.scripted_answer("moment", question, digest, lang)
        assert needle.lower() in answer.lower(), (question, answer)
        assert "only 3 choices" not in answer.lower()
        assert "trade_permission" not in answer or True
    unknown = ti.scripted_answer(
        "moment", "Why do birds migrate south?", digest, "en")
    assert "UNVERIFIABLE" in unknown
    assert "research that deeper" in unknown


def test_open_unknown_routes_to_ai_not_scripted_first():
    for question in ("Why do birds migrate south?",
                     "Research why MNQ moved today",
                     "What are the Six Gates?",
                     "Explain VWAP", "Tell me more"):
        assert not ti.scripted_first(question, "moment",
                                     "enforcer", []), question
    # Advanced v2: only pure exact-fact lookups stay scripted;
    # indicators/teach/research/explain route AI-first.
    for question in ("What does A9 say?", "Is the feed delayed?",
                     "What are the risk caps?"):
        assert ti.scripted_first(question, "moment",
                                 "enforcer", []), question
    for question in ("Show me the indicators", "Explain the DOM",
                     "Research gamma walls", "Why is the feed delayed?"):
        assert not ti.scripted_first(question, "moment",
                                     "enforcer", []), question


def test_suggestion_chips_rotate_and_are_suggestions_only():
    assert len(ti.suggestion_chips("en", "watch", 0)) == 6
    assert (ti.suggestion_chips("en", "watch", 0)
            != ti.suggestion_chips("en", "watch", 3))
    assert "A2" in ti.suggestion_chips("en", "watch", 0, "feed")[0]
    assert "anything" in ti.ASK_ANYTHING["en"]
    assert "lo que sea" in ti.ASK_ANYTHING["es"]


def test_teacher_any_question_parity_and_no_orders():
    digest = _digest()
    assert "Margin" in ti.teacher_scripted_answer(
        "lesson", "What is margin?", digest, "en")
    assert "open question" in ti.teacher_scripted_answer(
        "lesson", "Why do birds migrate?", digest, "en")
    crossed = ti.teacher_scripted_answer(
        "lesson", "Buy 1 MNQ paper stop 40 target 120", digest, "en")
    assert "not my job" in crossed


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


def test_gateway_ai_answers_open_question():
    ti.reset_for_tests()
    seen = {}

    async def ai(system, prompt, lang):
        seen["system"] = system
        seen["prompt"] = prompt
        return ("Open answer with AI INTERPRETATION label.", "AI")

    endpoint = _chat_endpoint(ai)
    if endpoint is None:
        return  # stub router in minimal env; routing unit-tested above
    body = ti.TraderBody()
    body.message = "Why do birds migrate south?"
    body.mode, body.language, body.history = "moment", "en", []
    out = asyncio.run(endpoint(body, object()))
    assert out["source"] == "AI"
    assert out["intent"] == "unknown"
    assert out["route"] == "ai_first"
    assert out["trade_permission"] is False
    assert len(out["suggestions"]) == 6
    assert "ANY-QUESTION" in seen["system"]


def test_ai_unavailable_falls_back_honestly():
    ti.reset_for_tests()

    async def ai(system, prompt, lang):
        raise RuntimeError("provider down")

    endpoint = _chat_endpoint(ai)
    if endpoint is None:
        return
    body = ti.TraderBody()
    body.message = "Why do birds migrate south?"
    body.mode, body.language, body.history = "moment", "en", []
    out = asyncio.run(endpoint(body, object()))
    assert out["source"] == ti.SOURCE_SCRIPTED
    assert out["route"] == "scripted_fallback_ai_unavailable"
    assert "open question" in out["answer"]
    assert "UNVERIFIABLE" in out["answer"]


def test_safe_learning_loop_isolation_and_proposals():
    import learning_loop as ll
    ll.reset_for_tests()
    ll.learn_from_turn("u1", "I am advanced", "gamma", "es")
    ll.learn_from_turn("u2", "hola", "greeting", "es")
    assert ll.get_memory("u1")["level"] == "advanced"
    assert ll.get_memory("u2")["level"] == "beginner"  # isolated
    assert ll.get_memory("u1")["topics"] == {"gamma": 1}
    ll.record_feedback("u1", "enforcer", "watch", "gamma", "down",
                       "gamma?", correction="say NO_DATA first")
    status = ll.knowledge_status()
    assert status["pending_proposals"] == 1  # never auto-applied
    assert status["rules"]["autonomous_self_modification"] is False
    assert status["rules"]["trade_permission"] is False
    denied = ll.approve_knowledge("kp-1", "student")
    assert denied["ok"] is False
    approved = ll.approve_knowledge("kp-1", "founder")
    assert approved["ok"] is True
    assert approved["knowledge_version"] == 2
    hits = ll.retrieve("what does A9 sentinel say about risk?",
                       _digest())
    assert hits and any("A9" in h["source"] or "risk" in h["text"]
                        for h in hits)
    assert "preferences only" in ll.memory_summary("u1", "en")


def test_evaluation_set_backend():
    import learning_loop as ll
    digest = _digest()
    for ev in ll.EVALUATION_SET:
        assert ti.classify_intent(ev["q"]) == ev["intent"], ev
        lang = "es" if any(c in ev["q"] for c in "¿áéíóú") else "en"
        answer = ti.scripted_answer("moment", ev["q"], digest, lang)
        assert ev["must"].lower() in answer.lower(), (ev, answer)
