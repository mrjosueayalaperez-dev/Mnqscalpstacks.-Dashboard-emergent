"""Conversation focus tests (founder Dec 20, 2026).

"Enforcer works but the answer is off track / too much — dumping
research, journal, gamma, records." Pins backend parity with the
frontend conversationFocus.js: exact intent first (incl.
search/research topic), direct concise answer, no journal/gamma/
record dump unless asked, details only on request, one follow-up
offer, EN/ES, paper only, trade_permission always False.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import trader_intelligence as ti  # noqa: E402


def _digest():
    ctx = {
        "generated_at": "2026-12-20T13:00:00+00:00",
        "bars_supplied": 120,
        "agents": [
            {"agent_id": "A1",
             "label": {"en": "A1 — Director", "es": "A1 — Director"},
             "status": "ATTENTION", "record_count": 3,
             "classifications": {}, "note": "",
             "records": [{"classification": "DIRECTOR_BRIEF",
                          "summary": {
                              "en": "Director brief (paper): mid-range, WAIT.",
                              "es": "Resumen del Director (paper): centro, ESPERAR."}}]},
            {"agent_id": "A6",
             "label": {"en": "A6 — Gamma", "es": "A6 — Gamma"},
             "status": "NO_DATA", "record_count": 1,
             "classifications": {}, "note": "",
             "records": [{"classification": "NO_DATA"}]},
            {"agent_id": "A7",
             "label": {"en": "A7 — Cross", "es": "A7 — Entre"},
             "status": "UNVERIFIABLE", "record_count": 1,
             "classifications": {}, "note": "", "records": []},
        ],
        "signed_reports": {"status": "UNSIGNED", "signed_count": 0,
                           "unsigned_count": 9},
    }
    return ti.context_digest(
        ctx, "MNQ last price: 27100.0\nOpen position: FLAT",
        [{"kind": "WAIT", "reason": "mid-range"}])


def _body(answer):
    text = answer.split("\n", 1)[1] if answer.startswith("[") else answer
    for marker in ("\nSources:", "\nFuentes:"):
        text = text.split(marker)[0]
    return text.strip()


def test_intent_recognition_en_es():
    cases = [
        ("What about the EMA cross?", "ema_cross"),
        ("¿Y el cruce EMA?", "ema_cross"),
        ("Show me the indicators", "indicators"),
        ("Muéstrame los indicadores", "indicators"),
        ("Which agents need attention?", "agents_attention"),
        ("¿Qué agentes necesitan atención?", "agents_attention"),
        ("Search for an MNQ setup", "search_research"),
        ("Busca una configuración MNQ", "search_research"),
        ("Buy 1 MNQ paper stop 40 target 120", "command_card"),
        ("Compra 1 MNQ paper stop 40 objetivo 120", "command_card"),
        ("Show me the journal", "journal"),
        ("Muéstrame el diario", "journal"),
        ("Tell me more", "details"),
        ("Dime más", "details"),
        ("How do I learn in University?", "university"),
        ("Connect Oversight?", "oversight"),
    ]
    for question, intent in cases:
        assert ti.classify_intent(question) == intent, question
    assert ti.wants_details("EMA cross?") is False
    assert ti.wants_details("EMA cross in detail?") is True


def test_specific_answers_direct_concise_no_dump():
    d = _digest()
    asks = [
        ("moment", "What about the EMA cross?", "en", "EMA cross"),
        ("moment", "¿Y el cruce EMA?", "es", "cruce EMA"),
        ("research", "Which agents need attention?", "en",
         "Real attention this cycle"),
        ("research", "Search for an MNQ setup", "en",
         "evidence, not a directional call"),
        ("research", "Busca una configuración MNQ", "es",
         "evidencia, no llamada direccional"),
        ("command", "Buy 1 MNQ paper stop 40 target 120", "en",
         "confirm paper"),
        ("command", "Compra 1 MNQ paper stop 40 objetivo 120", "es",
         "confirmo paper"),
    ]
    for mode, question, lang, direct in asks:
        answer = ti.scripted_answer(mode, question, d, lang)
        body = _body(answer)
        assert direct in body.split("\n")[0], (question, body)
        assert "Paper journal" not in body and "Diario paper" not in body
        assert "Gamma (A6" not in body
        assert "records)" not in body and "registros)" not in body
        assert "?" in body  # one follow-up offer
        assert "SCRIPTED/CONTEXT" in answer  # labels preserved


def test_journal_and_gamma_only_when_asked():
    d = _digest()
    journal = _body(ti.scripted_answer(
        "moment", "Show me the journal", d, "en"))
    assert "Paper journal" in journal
    gamma = _body(ti.scripted_answer(
        "moment", "What does gamma say?", d, "en"))
    assert "Gamma (A6" in gamma
    assert "Paper journal" not in gamma


def test_details_only_on_request():
    d = _digest()
    body = _body(ti.scripted_answer("moment", "Tell me more", d, "en"))
    assert "records)" in body
    assert "Gamma (A6" in body
    assert "Paper journal" in body


def test_specific_question_wins_over_mode():
    d = _digest()
    body = _body(ti.scripted_answer(
        "research", "What about the EMA cross?", d, "en"))
    assert body.split("\n")[0].startswith("The EMA cross")
    assert "Research read" not in body


def test_ai_prompts_carry_conversation_rules():
    for prompt in (ti.ai_system_prompt("moment", "en", "watch"),
                   ti.teacher_ai_system_prompt("lesson", "es")):
        assert "EXACT question" in prompt
        assert "2-4 short sentences" in prompt
        assert "do NOT dump" in prompt
        assert "trade_permission=false" in prompt or \
            "no live execution authority" in prompt


def test_teacher_no_context_dump():
    d = _digest()
    research = ti.teacher_scripted_answer(
        "research", "gamma evidence", d, "en")
    assert "ESTIMATED" in research
    assert "Director brief" not in research
    assert "Paper journal" not in research
