"""Scale-to-1000 tests (founder Dec 20, 2026): snapshot cache,
answer cache, scripted-first, budget reservation, role scope,
concurrency queue fallback. Paper only; no provider calls."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import trader_intelligence as ti  # noqa: E402


def _digest():
    return {"generated_at": "2026-12-20T00:00:00Z", "agents": [],
            "sources": [{"source": "operator/state", "status": "available"},
                        {"source": "paper-bridge/journal",
                         "status": "available"}],
            "operator_state": "SECRET OPERATOR", "journal_recent": [{"kind": "EXIT"}],
            "signed_reports": {}, "labels": [], "permissions": {}}


def test_snapshot_single_flight_and_cache():
    ti.reset_for_tests()
    builds = 0

    async def ctx():
        nonlocal builds
        builds += 1
        await asyncio.sleep(0.01)
        return _digest()

    async def run():
        return await asyncio.gather(*[ti.get_snapshot(ctx)
                                      for _ in range(50)])
    out = asyncio.run(run())
    assert builds == 1 and len(out) == 50
    assert ti._cache_stats["snapshot_hits"] >= 49


def test_student_scope_withholds_operator_and_journal():
    scoped = ti.scope_digest(_digest(), {"role": "student"})
    assert "SECRET" not in scoped["operator_state"]
    assert scoped["journal_recent"] == []
    assert scoped["context_scope"] == "student"
    admin = ti.scope_digest(_digest(), {"role": "admin"})
    assert admin["operator_state"] == "SECRET OPERATOR"


def test_scripted_first_exact_facts_ai_for_open():
    # Advanced v2: indicators are AI-first; exact facts scripted.
    assert not ti.scripted_first("show me the indicators", "moment",
                                 "enforcer", [])
    assert not ti.scripted_first("muéstrame los indicadores", "moment",
                                 "enforcer", [])
    assert ti.scripted_first("what are the risk caps?", "moment",
                             "enforcer", [])
    assert ti.scripted_first("¿cuáles son los límites de riesgo?",
                             "moment", "enforcer", [])
    assert not ti.scripted_first("research why MNQ moved today",
                                 "research", "enforcer", [])
    assert not ti.scripted_first("tell me more", "moment",
                                 "enforcer", [{"q": "x", "a": "y"}])


def test_budget_reservation_caps():
    ti.reset_for_tests()
    os.environ["TRADER_AI_DAILY_CAP"] = "3"
    os.environ["TRADER_AI_USER_DAILY_CAP"] = "2"
    try:
        assert ti._reserve_ai_budget("u1")
        assert ti._reserve_ai_budget("u1")
        assert not ti._reserve_ai_budget("u1")  # per-user cap
        assert ti._reserve_ai_budget("u2")
        assert not ti._reserve_ai_budget("u3")  # global cap
        st = ti.budget_status("u1")
        assert st["ai_remaining_global"] == 0
        assert st["ai_remaining_user"] == 0
    finally:
        os.environ.pop("TRADER_AI_DAILY_CAP", None)
        os.environ.pop("TRADER_AI_USER_DAILY_CAP", None)
        ti.reset_for_tests()


def test_answer_cache_roundtrip():
    ti.reset_for_tests()
    key = ti._answer_cache_key("enforcer", "watch", "lesson", "moment",
                               "en", "show indicators", _digest())
    assert ti._cache_get(key) is None
    ti._cache_put(key, "answer", ti.SOURCE_SCRIPTED)
    assert ti._cache_get(key)[0] == "answer"
