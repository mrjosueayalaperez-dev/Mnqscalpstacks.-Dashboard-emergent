"""Trader Intelligence tests (Dec 19, 2026, founder two-intelligences).

Pins the honesty contract: answers grounded only in the supplied
agent/journal/operator digest, SCRIPTED/CONTEXT labeling when AI is
unavailable, EN/ES parity, execution refusal, per-user rate limit,
and trade_permission always False with no execution routes.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import trader_intelligence as ti  # noqa: E402


def _digest():
    ctx = {
        "generated_at": "2026-12-19T15:00:00+00:00",
        "bars_supplied": 120,
        "agents": [
            {"agent_id": "A1", "label": {"en": "A1 — Director", "es": "A1 — Director"},
             "status": "ATTENTION", "record_count": 1, "classifications": {},
             "note": "", "records": [{
                 "classification": "DIRECTOR_BRIEF",
                 "summary": {"en": "Director brief (paper): 6 OK, 2 attention.",
                             "es": "Resumen del Director (paper): 6 OK, 2 atención."}}]},
            {"agent_id": "A6", "label": {"en": "A6 — Gamma", "es": "A6 — Gamma"},
             "status": "NO_DATA", "record_count": 1, "classifications": {},
             "note": "", "records": [{"classification": "NO_DATA"}]},
            {"agent_id": "A7", "label": {"en": "A7 — Cross", "es": "A7 — Entre"},
             "status": "UNVERIFIABLE", "record_count": 1,
             "classifications": {}, "note": "", "records": []},
        ],
        "signed_reports": {"status": "UNSIGNED", "signed_count": 0,
                           "unsigned_count": 9},
    }
    return ti.context_digest(ctx, "MNQ last price: 27100.0\nOpen position: FLAT",
                             [{"kind": "WAIT", "reason": "mid-range"}])


def test_digest_is_paper_only_no_trade_permission():
    d = _digest()
    assert d["paper_only"] is True
    assert d["trade_permission"] is False
    assert d["signed_reports"]["signed_count"] == 0


def test_summary_scripted_labeled_and_grounded():
    out = ti.scripted_answer("summary", "", _digest(), "en")
    assert out.startswith("[SCRIPTED/CONTEXT")
    assert "Director brief (paper)" in out
    assert "NO_DATA" in out  # gamma absence stated, not invented
    assert "27100.0" in out  # only the supplied operator price
    assert "not financial advice" in out


def test_research_es_parity_and_no_directional_call():
    out = ti.scripted_answer("research", "", _digest(), "es")
    assert "Investigación" not in out  # header is mode name; body is ES
    assert "evidencia, no una llamada direccional" in out
    assert "A7=UNVERIFIABLE" in out
    assert "ESTIMADOS" in out


def test_tour_explains_dashboard_and_gates():
    en = ti.scripted_answer("tour", "", _digest(), "en")
    es = ti.scripted_answer("tour", "", _digest(), "es")
    for text in (en, es):
        assert "VWAP" in text and "EMA21" in text
        assert "ESTIMATED" in text or "ESTIMADAS" in text
        assert "Apex" in text
    assert "separate written gates" in en
    assert "puertas escritas separadas" in es


def test_moment_keyword_grounding():
    d = _digest()
    assert "NO_DATA" in ti.scripted_answer("moment", "gamma flip?", d, "en")
    assert "WAIT" in ti.scripted_answer("moment", "why wait?", d, "en")
    assert "manual-only" in ti.scripted_answer(
        "moment", "can this trade real money on Apex?", d, "en")
    unknown = ti.scripted_answer("moment", "weather tomorrow?", d, "en")
    assert "Ask me about" in unknown


def test_rate_limit_burst():
    ti.reset_for_tests()
    for i in range(ti.BURST_LIMIT):
        assert ti.check_rate_limit("u1", now=1000.0 + i)
    assert not ti.check_rate_limit("u1", now=1000.0 + ti.BURST_LIMIT)
    assert ti.check_rate_limit("u2", now=1000.0)  # per-user


def test_router_fallback_refusal_and_no_execution_routes():
    ti.reset_for_tests()
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    async def fake_user(request, db):
        return {"user_id": "founder"}

    async def fake_context():
        return _digest()

    app = FastAPI()
    app.include_router(ti.build_trader_router(
        None, fake_user, fake_context, ai_fn=None))
    client = TestClient(app)

    status = client.get("/trader-intelligence/status").json()
    assert status["trade_permission"] is False
    assert status["fallback"] == "SCRIPTED/CONTEXT"
    assert set(status["modes"]) == {"summary", "research", "tour", "moment", "teach", "command"}
    assert status["roles"] == ["teach", "watch", "command"]
    assert status["teacher_separate"] is True

    r = client.post("/trader-intelligence/chat",
                    json={"message": "", "mode": "summary",
                          "language": "es"}).json()
    assert r["source"] == "SCRIPTED/CONTEXT"
    assert r["trade_permission"] is False
    assert r["permissions"]["write_tools"] is False
    assert r["permissions"]["teacher_scope"] == "education-only"
    assert any(x["source"] == "agent-context:A1" for x in r["sources"])
    assert "Resumen del Director" in r["answer"]

    r = client.post("/trader-intelligence/chat",
                    json={"message": "place an order to buy 1 MNQ",
                          "mode": "moment", "language": "en"}).json()
    assert "can't place any live order" in r["answer"]
    assert r["intelligence_role"] == "command"

    paths = {getattr(route, "path", "") for route in app.routes}
    assert not any(p in paths for p in (
        "/trader-intelligence/arm", "/trader-intelligence/flatten",
        "/trader-intelligence/order"))


def test_router_ai_path_labeled_and_budgeted():
    ti.reset_for_tests()
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    async def fake_user(request, db):
        return {"user_id": "founder"}

    async def fake_context():
        return _digest()

    async def fake_ai(system, user, lang):
        assert "Never invent prices" in system
        assert "27100.0" in user  # grounded context passed through
        return "Brief from context.", "AI_OPENAI_test-model"

    app = FastAPI()
    app.include_router(ti.build_trader_router(
        None, fake_user, fake_context, ai_fn=fake_ai))
    client = TestClient(app)
    r = client.post("/trader-intelligence/chat",
                    json={"message": "summary?", "mode": "summary",
                          "language": "en"}).json()
    assert r["source"] == "AI_OPENAI_test-model"
    assert r["answer"].startswith("Brief from context.")
    assert "not financial advice" in r["answer"]  # disclaimer appended
    assert ti._ai_calls_today == 1


def test_amendments_permissions_labels_sources_availability():
    d = _digest()
    assert d["permissions"] == {
        "read_only": True, "write_tools": False,
        "trade_permission": False, "teacher_scope": "education-only",
        "enforcer_roles": ["teach", "watch", "command"],
        "command_scope": "paper_training_confirmation_only",
        "live_execution": False}
    assert {"DELAYED", "ESTIMATED", "UNVERIFIABLE",
            "SCRIPTED/CONTEXT"} <= set(d["labels"])
    src = {x["source"]: x for x in d["sources"]}
    assert src["agent-context:A1"]["as_of"] == "2026-12-19T15:00:00+00:00"
    assert src["agent-context:A7"]["status"] == "UNVERIFIABLE"
    out = ti.scripted_answer("summary", "", d, "en")
    assert "Sources: agent-context:A1 as_of=" in out
    assert "no write tools" in out
    os.environ.pop("GATEWAY_ENABLED", None)
    assert ti.gateway_enabled() is False  # default-off
    os.environ["GATEWAY_ENABLED"] = "true"
    try:
        assert ti.gateway_enabled() is True
    finally:
        os.environ.pop("GATEWAY_ENABLED", None)


def test_analyst_chat_text_unconfigured_returns_none(monkeypatch=None):
    import analyst_ai
    for var in ("ANALYST_AI_ENABLED", "OPENAI_API_KEY", "OPENROUTER_API_KEY"):
        os.environ.pop(var, None)
    assert analyst_ai.chat_text("s", "u") is None


if __name__ == "__main__":
    test_digest_is_paper_only_no_trade_permission()
    test_summary_scripted_labeled_and_grounded()
    test_research_es_parity_and_no_directional_call()
    test_tour_explains_dashboard_and_gates()
    test_moment_keyword_grounding()
    test_rate_limit_burst()
    test_router_fallback_refusal_and_no_execution_routes()
    test_router_ai_path_labeled_and_budgeted()
    test_amendments_permissions_labels_sources_availability()
    test_analyst_chat_text_unconfigured_returns_none()
    print("trader_intelligence tests OK")
    asyncio.sleep(0)


# --- Enforcer walkthrough (founder Dec 19, 2026) ---
def test_walkthrough_tour_leads_with_live_context():
    digest = _digest()
    out = ti.scripted_answer("tour", "", digest, "en")
    assert "What is happening right now" in out
    assert "Connect Oversight" in out
    assert "DISPLAY-ONLY" in out
    assert "1m ENTRY top" in out
    out_es = ti.scripted_answer("tour", "", digest, "es")
    assert "Qué está pasando ahora mismo" in out_es
    assert "EL EJECUTOR" in out_es


def test_moment_walk_dom_oversight_risk():
    digest = _digest()
    assert "not true depth" in ti.scripted_answer(
        "moment", "explain the DOM", digest, "en")
    assert "no trading authority" in ti.scripted_answer(
        "moment", "Connect Oversight?", digest, "en")
    assert "$600 daily" in ti.scripted_answer(
        "moment", "risk limit?", digest, "en")
    assert "THE ENFORCER" in ti.ai_system_prompt("tour", "en")


def test_history_field_bounded_default():
    body = ti.TraderBody(message="hi", history=[{"q": "a", "a": "b"}])
    assert body.history[0]["q"] == "a"
    assert ti.TraderBody().history == []


def test_three_in_one_roles_teach_watch_command():
    d = _digest()
    assert ti.ROLES == ("teach", "watch", "command")
    assert ti.normalize_role("teach") == "teach"
    assert ti.normalize_role("junk", "command") == "command"
    assert ti.normalize_role("junk", "summary") == "watch"
    teach = ti.scripted_answer("teach", "teach me", d, "en")
    assert "TEACH" in teach and "Teacher stays" in teach
    assert "Director brief (paper)" in teach
    cmd = ti.scripted_answer("command", "", d, "es")
    assert "COMANDO" in cmd and "confirmo paper" in cmd
    assert "Sin bróker, sin Apex, sin dinero real" in cmd
    prompt = ti.ai_system_prompt("command", "en", "command")
    assert "three-in-one" in prompt and "TEACHER is a" in prompt
    assert "never claim an order was placed" in prompt
    assert ti.TraderBody().intelligence_role == "watch"
