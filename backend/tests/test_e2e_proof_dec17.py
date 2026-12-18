import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from e2e_proof import build_e2e_proof

STATUS = {"pipeline": {"records_journaled": 10},
          "risk": {"risk_approval_status": "APPROVED", "max_daily_loss": -600, "daily_pnl": 46},
          "connectivity": {"provider": "NOT_CONNECTED",
                           "feed": {"live_feed": False, "price_basis": "SUPPLIED_TAPE", "price_age_seconds": 7}},
          "paper": {"position": {"side": "LONG", "qty": 1}}}
JOURNAL = [{"kind": "EXECUTION", "entry": {}},
           {"kind": "EXIT", "entry": {"exit_reason": "STOP_LOSS"}}]

def test_proof_separates_proven_open():
    d = build_e2e_proof(STATUS, JOURNAL, env={})
    by = {c["key"]: c["status"] for c in d["checklist"]}
    assert by["simulated_fill"] == by["stop_exit"] == by["broker_disabled"] == "PROVEN"
    assert by["target_exit"] == "OPEN" and by["feed_truth"] == "DELAYED_SUPPLIED"
    assert d["verdict"] == "IN_PROGRESS_NOT_100" and d["trade_permission"] is False

def test_temporal_flag_not_operational_claim():
    d = build_e2e_proof(STATUS, JOURNAL, env={"TEMPORAL_ENABLED": "true"})
    by = {c["key"]: c["status"] for c in d["checklist"]}
    assert by["temporal"] == "CONFIGURED_NOT_PROVEN"

def test_empty_is_open_not_fabricated():
    d = build_e2e_proof({}, [], env={})
    assert d["proven"] == 0 and d["broker_disabled"] is False

def test_label_600_and_temporal_heartbeat_proof():
    fresh = {"worker_host": "srv-x", "ts": "2026-12-18T09:00:00+00:00",
             "age_seconds": 60, "fresh": True}
    d = build_e2e_proof(STATUS, JOURNAL, env={"TEMPORAL_ENABLED": "true"},
                        temporal_proof=fresh)
    by = {c["key"]: c for c in d["checklist"]}
    assert "$600" in by["risk_checks"]["label"]["en"]
    assert "$300" not in by["risk_checks"]["label"]["en"]
    assert by["temporal"]["status"] == "PROVEN"
    stale = dict(fresh, fresh=False, age_seconds=999999)
    d2 = build_e2e_proof(STATUS, JOURNAL, env={"TEMPORAL_ENABLED": "true"},
                         temporal_proof=stale)
    assert {c["key"]: c["status"] for c in d2["checklist"]}["temporal"] \
        == "CONFIGURED_NOT_PROVEN"
