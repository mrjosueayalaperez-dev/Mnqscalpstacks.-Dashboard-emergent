"""Enforcer v3 (founder Dec 22, 2026): "answers still easy, A1/A5
need attention generic, need more intelligence, voice no much
character." Agent questions route AI-first with a deep grounded
fallback: why per agent (status/records/classifications/note),
silent + unratified detection, COMPLIANT/OK_DELAYED healthy,
what-it-means + next step. Paper gates untouched."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import trader_intelligence as ti  # noqa: E402


def _agent(aid, status, records, **kw):
    a = {"agent_id": aid,
         "label": {"en": f"{aid} label", "es": f"{aid} etiqueta"},
         "status": status, "record_count": records,
         "classifications": kw.pop("classifications", {}),
         "note": kw.pop("note", ""), "last_records": []}
    a.update(kw)
    return a


def _digest():
    return {"generated_at": "2026-12-22T07:17:47Z",
            "agents": [
                _agent("A1", "ATTENTION", 1,
                       classifications={"DIRECTOR_BRIEF": 1}),
                _agent("A2", "OK", 4),
                _agent("A5", "OK", 0,
                       thresholds_status="PROPOSED_UNRATIFIED",
                       note="Thresholds PROPOSED, not ratified."),
                _agent("A6", "OK_DELAYED", 1),
                _agent("A8", "DISCREPANCY", 7,
                       classifications={"DISCREPANCY": 3,
                                        "CONFIRMED": 4},
                       discrepancy_detail={
                           "by_check": {"cycle_coverage": 1}}),
                _agent("A9", "COMPLIANT", 1),
            ],
            "sources": [], "operator_state": "PAPER flat",
            "journal_recent": [], "signed_reports": {}}


def test_attention_set_true_why():
    ids = [a["agent_id"] for a in ti.attention_agents(_digest())]
    # A5 silent+unratified counts; A6 OK_DELAYED/A9 COMPLIANT healthy.
    assert ids == ["A1", "A5", "A8"], ids


def test_deep_answer_grounded_en_es():
    for lang, needles in (
            ("en", ["Real attention", "SILENT", "unratified",
                    "DISCREPANCY×3", "What it means", "WAIT",
                    "explain A8"]),
            ("es", ["Atención real", "SILENCIOSO", "sin ratificar",
                    "Qué significa", "ESPERAR"])):
        text = "\n".join(ti.deep_attention_lines(_digest(), lang))
        for n in needles:
            assert n in text, (lang, n, text)
        assert "A9" not in text.split("\n")[0]


def test_agent_questions_ai_first():
    for q in ("Which agents need attention?",
              "¿Qué agentes necesitan atención?",
              "What does A5 say?", "Explain A8"):
        assert ti.route_decision(q, "moment", "enforcer", []) == \
            "ai_first", q
    # Exact facts stay deterministic.
    assert ti.route_decision("What are the risk caps?", "moment",
                             "enforcer", []) == "scripted_exact_fact"


def test_prompt_v3_character_and_structure():
    p = ti.ai_system_prompt("watch", "en", "watch")
    for n in ("ENFORCER V3", "verdict", "WHY", "never just",
              "COMPLIANT", "never a directional", "Paper"):
        assert n.lower() in p.lower(), n


def test_scripted_fallback_deep_not_generic():
    a = ti.scripted_answer("watch", "Which agents need attention?",
                           _digest(), "en")
    assert "SILENT" in a and "What it means" in a
    assert "Agents needing attention: A1=ATTENTION" not in a
