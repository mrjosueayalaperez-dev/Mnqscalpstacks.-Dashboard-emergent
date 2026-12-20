"""Teacher three intelligences gateway tests (Dec 19, 2026).

Run from backend/: python -m pytest tests/test_teacher_intelligence_dec19.py
Teacher = Lesson/Coach/Research, education-only,
trade_permission=false, distinct from Enforcer Teach/Watch/Command.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import trader_intelligence as ti  # noqa: E402


def _digest():
    return ti.context_digest({"agents": [], "generated_at": "2026-12-19T00:00:00Z"},
                             "paper flat", [])


def test_teacher_roles_and_permissions():
    assert ti.TEACHER_ROLES == ("lesson", "coach", "research")
    assert ti.PERMISSIONS["teacher_trade_permission"] is False
    assert ti.PERMISSIONS["trade_permission"] is False
    assert ti.normalize_persona("teacher") == "teacher"
    assert ti.normalize_persona("anything") == "enforcer"
    assert ti.normalize_teacher_role("coach") == "coach"
    assert ti.normalize_teacher_role("command") == "lesson"


def test_teacher_scripted_roles_en_es():
    for role in ti.TEACHER_ROLES:
        for lang in ("en", "es"):
            text = ti.teacher_scripted_answer(role, "teach me", _digest(), lang)
            assert "SCRIPTED/CONTEXT" in text
            assert "trade_permission=false" in text
    research = ti.teacher_scripted_answer("research", "dom?", _digest(), "en")
    assert "ESTIMATED" in research and "UNVERIFIABLE" in research
    lesson = ti.teacher_scripted_answer("lesson", "risk", _digest(), "es")
    assert "$369" in lesson and "$600" in lesson


def test_teacher_execution_cross_links_enforcer_never_orders():
    for q in ("buy 1 MNQ", "sell now", "compra 1 MNQ"):
        text = ti.teacher_scripted_answer("lesson", q, _digest(), "en")
        assert "ENFORCER" in text
        assert "trade_permission=false" in text


def test_teacher_prompt_distinct_from_enforcer():
    prompt = ti.teacher_ai_system_prompt("coach", "es")
    assert "TEACHER" in prompt and "Spanish" in prompt
    assert "trade_permission=false" in prompt
    assert "LESSON" in prompt and "COACH" in prompt and "RESEARCH" in prompt
