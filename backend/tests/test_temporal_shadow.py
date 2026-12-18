import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
import mongomock
from temporal import shadow
from temporal.activities.paper_mongo_ledger import MongoPaperLedger


def test_flag_default_off():
    assert shadow.shadow_enabled({}) is False
    assert shadow.shadow_enabled({"TEMPORAL_SHADOW_ENABLED": "false"}) is False
    assert shadow.shadow_enabled({"TEMPORAL_SHADOW_ENABLED": "true"}) is True
    os.environ.pop("TEMPORAL_SHADOW_ENABLED", None)
    assert shadow.shadow_registration() == ([], [])


def test_flag_on_registers_three_workflows():
    os.environ["TEMPORAL_SHADOW_ENABLED"] = "true"
    try:
        wfs, acts = shadow.shadow_registration()
        assert [w.__name__ for w in wfs] == [
            "PaperSessionWorkflow", "PaperExecutionWorkflow", "AgentCycleWorkflow"]
        assert len(acts) == 5
    finally:
        os.environ.pop("TEMPORAL_SHADOW_ENABLED", None)


def test_shadow_writes_only_shadow_collections(monkeypatch=None):
    db = mongomock.MongoClient().db
    led = MongoPaperLedger(db, session_date="2026-12-18", prefix="shadow_")
    assert led.epoch is None
    r = led.reserve("sig1", 100.0, {"risk_approved": True, "automation_paused": False, "kill_switch": False})
    assert not r.get("rejected"), r
    led.begin_execution("sig1", epoch=None)
    led.fill("sig1", 27441.5)
    led.book_exit("sig1", 27450.0, "TIME_EXIT", 17.0)
    names = db.list_collection_names()
    assert names and all(n.startswith("shadow_") for n in names), names
