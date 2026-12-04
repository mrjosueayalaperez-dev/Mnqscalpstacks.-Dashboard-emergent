"""Stage 1 shadow mode — engine side (Dec 4, 2026).

Covers the founder-approved Stage 1 proposal §3.1:

* flag OFF (default): an APPROVED paper decision executes exactly as
  before — no shadow store is constructed, no shadow file appears,
  and the paper journal carries no shadow trace;
* flag ON: exactly one shadow intent per approved signal, carrying
  the full gate snapshot, targeting Sim101 only, in a journal file
  strictly separate from the paper journal;
* rejected / duplicate decisions emit nothing;
* intents are single-use and short-lived (consume once; repeats and
  expired intents are refused and journaled);
* host report ingest validates kind + intent linkage;
* the host-facing API is key-guarded and fails closed (503 with no
  server key, 401 on a wrong key, 409 while the flag is off).

The bridge harness mirrors test_paper_bridge_acceptance.py: real
pipeline, real Analyst consumer, real Stage 2 engine (mongomock).
"""

import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402
import shadow_api  # noqa: E402
import shadow_mode as sm  # noqa: E402
import signal_pipeline as sp  # noqa: E402

T0 = (1_700_000_000 // 900) * 900
EXITS = "PAPER: exit on close back through the boundary"


# ---------------------------------------------------------------------------
# Fixtures (mirroring the acceptance suite's deterministic shapes)
# ---------------------------------------------------------------------------

def _bar(t, o, h, l, c, v=100):
    return {"time": t, "open": o, "high": h, "low": l, "close": c,
            "volume": v}


def _long_fixture():
    bars = []
    i = 0

    def add(o, h, l, c, v):
        nonlocal i
        bars.append(_bar(T0 + i * 60, o, h, l, c, v))
        i += 1

    p = 118.0
    for _ in range(45):
        o = p; c = p - 18 / 45; add(o, o + 0.3, c - 0.3, c, 50); p = c
    for k in range(45):
        o = 99.0; c = 99.0 + (0.2 if k % 2 else -0.2)
        add(o, max(o, c) + 0.3, min(o, c) - 0.3, c, 200)
    p = 100.0
    for _ in range(15):
        o = p; c = p - 8 / 15; add(o, o + 0.3, c - 0.3, c, 300); p = c
    p = 91.0
    for k in range(15):
        o = p; c = p + 13 / 15
        add(o, c + 0.3, 85.0 if k == 0 else o - 0.3, c, 400); p = c
    return bars


def _b_event(bars, **over):
    ev = dict(
        event_kind="strategy_b", contract="MNQZ6",
        data_provider="FIXTURE — synthetic bars, no live feed",
        data_source="test_fixture", bars_1m=bars,
        range_high=130, range_low=85, risk_limit_dollars=500,
        candle_closed=True, exit_conditions=EXITS, approved=True,
    )
    ev.update(over)
    return ev


class Harness:
    def __init__(self, tmp_path):
        self.dir = tmp_path
        self.store = sp.SignalStore(str(tmp_path / "signals.db"))
        self.bridge = pb.PaperBridge(
            db_path=str(tmp_path / "bridge.db"),
            signal_store_path=str(tmp_path / "signals.db"),
            test_execution_authorization=True)

    def b_record(self):
        bars = _long_fixture()
        last = datetime.fromtimestamp(bars[-1]["time"], tz=timezone.utc)
        pipe = sp.SignalPipeline(self.store,
                                 now_fn=lambda: last + timedelta(seconds=30))
        out = pipe.process_event(_b_event(bars))
        assert out["status"] == "RECORDED"
        return out["record"]

    def execute_b(self):
        rec = self.b_record()
        self.bridge.set_automation_paused(False)
        return rec, self.bridge.execute_record(rec)

    def close(self):
        self.bridge.close()
        self.store.close()


@pytest.fixture()
def harness(tmp_path):
    h = Harness(tmp_path)
    yield h
    h.close()


def _shadow_db(tmp_path):
    return tmp_path / "shadow_journal.db"


# ---------------------------------------------------------------------------
# Flag OFF — paper behavior is untouched
# ---------------------------------------------------------------------------

def test_flag_off_by_default():
    assert sm.shadow_enabled() is False


def test_flag_off_execution_creates_no_shadow_state(harness, tmp_path,
                                                    monkeypatch):
    monkeypatch.delenv("SHADOW_MODE_ENABLED", raising=False)
    _rec, res = harness.execute_b()
    assert res["status"] == "EXECUTED"
    assert harness.bridge._shadow_store is None
    assert not _shadow_db(tmp_path).exists()
    kinds = [e.get("action") for e in harness.bridge.journal_entries()]
    assert not any(str(k).startswith("SHADOW") for k in kinds)


def test_flag_off_rejection_also_creates_nothing(harness, tmp_path,
                                                 monkeypatch):
    monkeypatch.delenv("SHADOW_MODE_ENABLED", raising=False)
    rec = harness.b_record()  # automation stays paused → rejection
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert harness.bridge._shadow_store is None
    assert not _shadow_db(tmp_path).exists()


# ---------------------------------------------------------------------------
# Flag ON — emission at the APPROVED decision only
# ---------------------------------------------------------------------------

def test_flag_on_emits_one_intent_with_gate_snapshot(harness, tmp_path,
                                                     monkeypatch):
    monkeypatch.setenv("SHADOW_MODE_ENABLED", "true")
    rec, res = harness.execute_b()
    assert res["status"] == "EXECUTED"
    assert _shadow_db(tmp_path).exists()
    store = harness.bridge._shadow_store
    assert store is not None
    pending = store.pending_intents()
    assert len(pending) == 1
    intent = pending[0]
    assert intent["signal_id"] == rec["signal_id"]
    assert intent["mode"] == "SHADOW" and intent["stage"] == "STAGE_1"
    assert intent["target_account"] == "Sim101"
    assert intent["symbol"] == "MNQ" and intent["qty"] == 1
    assert intent["direction"] == "LONG" and intent["action"] == "BUY"
    risk = res["risk_decision"]
    assert intent["structural_stop"] == risk["structural_stop"]
    assert intent["target"] == risk["target"]
    assert intent["entry_reference"] == risk["entry_reference"]
    assert intent["planned_risk"] == risk["planned_risk"]
    snap = intent["gate_snapshot"]
    assert snap["risk_decision"]["outcome"] == "EXECUTED"
    assert snap["execution_authorization_basis"] == "TEST_SCOPED"
    assert snap["risk_approval_check"] is not None
    # Founder-decided limits ride with the intent.
    assert intent["limits"]["daily_loss_limit_dollars"] == 300.00
    assert intent["limits"]["max_trades_per_day"] == 6
    assert intent["limits"]["entries_close_et"] == "15:15"
    assert intent["limits"]["flatten_deadline_et"] == "15:30"
    assert intent["limits"]["host_hard_flatten_et"] == "15:40"
    issued = datetime.fromisoformat(intent["issued_at"])
    expires = datetime.fromisoformat(intent["expires_at"])
    assert (expires - issued).total_seconds() == sm.INTENT_TTL_SECONDS


def test_flag_on_duplicate_signal_emits_no_second_intent(harness,
                                                         monkeypatch):
    monkeypatch.setenv("SHADOW_MODE_ENABLED", "true")
    rec, res = harness.execute_b()
    assert res["status"] == "EXECUTED"
    dup = harness.bridge.execute_record(rec)
    assert dup["status"] == "DUPLICATE"
    store = harness.bridge._shadow_store
    assert store.counts() == {"PENDING": 1}


def test_flag_on_rejected_decision_emits_nothing(harness, tmp_path,
                                                 monkeypatch):
    monkeypatch.setenv("SHADOW_MODE_ENABLED", "true")
    rec = harness.b_record()  # paused → rejected before approval
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert harness.bridge._shadow_store is None
    assert not _shadow_db(tmp_path).exists()


def test_journals_are_strictly_separate(harness, monkeypatch):
    monkeypatch.setenv("SHADOW_MODE_ENABLED", "true")
    rec, res = harness.execute_b()
    assert res["status"] == "EXECUTED"
    paper_entries = harness.bridge.journal_entries()
    # The paper EXECUTION entry is present, as before Stage 1 existed…
    assert any((e.get("bridge") or {}).get("signal_id")
               == rec["signal_id"] for e in paper_entries)
    # …and no paper entry is a shadow record.
    assert not any(str(e.get("action")).startswith("SHADOW")
                   for e in paper_entries)
    store = harness.bridge._shadow_store
    events = store.events(limit=50)
    kinds = [e["kind"] for e in events["entries"]]
    assert kinds == ["SHADOW_INTENT"]  # no paper EXECUTION leaks in


def test_flag_on_exit_observation_recorded(harness, monkeypatch):
    monkeypatch.setenv("SHADOW_MODE_ENABLED", "true")
    rec, res = harness.execute_b()
    assert res["status"] == "EXECUTED"
    # Drive a price through the stop (85.0) so the bracket exit fires
    # and the mirror seam runs.
    harness.bridge.on_price(80.0)
    store = harness.bridge._shadow_store
    kinds = [e["kind"] for e in store.events(limit=50)["entries"]]
    assert "PAPER_EXIT_OBSERVED" in kinds


# ---------------------------------------------------------------------------
# Store mechanics — single-use, expiry, report validation
# ---------------------------------------------------------------------------

def _synthetic_intent(store, **over):
    now = store._now()
    record = {"signal_id": over.pop("signal_id", "sig-1"),
              "strategy_id": "STRATEGY_B",
              "strategy_version": "MQU-SB-001 v1.0",
              "classification": {"classification": "LONG"}}
    risk = {"paper_profile_qty": 1, "structural_stop": 90.0,
            "target": 130.0, "entry_reference": 100.0,
            "stop_ticks": 40, "target_ticks": 120,
            "planned_risk": {"total": 25.0},
            "risk_approval_check": "APPROVED",
            "execution_authorization_basis": "TEST_SCOPED",
            "outcome": "EXECUTED"}
    intent = sm.build_intent(record=record, review={"disposition": "OK"},
                             risk=risk, order_entry={"fill_price": 100.0},
                             approval_record=None, now=now)
    intent.update(over)
    return store.emit_intent(intent)


@pytest.fixture()
def store(tmp_path):
    s = sm.ShadowStore(str(tmp_path / "shadow.db"))
    yield s
    s.close()


def test_consume_is_single_use(store):
    intent = _synthetic_intent(store)
    first = store.consume_intent(intent["intent_id"], "host-1")
    assert first["status"] == "CONSUMED"
    assert first["intent"]["signal_id"] == "sig-1"
    second = store.consume_intent(intent["intent_id"], "host-1")
    assert second == {"status": "REFUSED", "reason": "ALREADY_CONSUMED",
                      "intent_id": intent["intent_id"]}
    kinds = [e["kind"] for e in store.events(limit=50)["entries"]]
    assert "INTENT_CONSUMED" in kinds
    assert "INTENT_CONSUME_REFUSED" in kinds  # refusal is journaled


def test_consume_unknown_intent_refused(store):
    out = store.consume_intent("no-such-id", "host-1")
    assert out["status"] == "REFUSED" and out["reason"] == "UNKNOWN_INTENT"


def test_expired_intent_dies_unused(tmp_path):
    clock = {"now": datetime(2026, 12, 4, 10, 0,
                             tzinfo=sm.ET_ZONE)}
    s = sm.ShadowStore(str(tmp_path / "shadow.db"),
                       now_fn=lambda: clock["now"])
    try:
        intent = _synthetic_intent(s)
        clock["now"] = clock["now"] + timedelta(
            seconds=sm.INTENT_TTL_SECONDS + 1)
        assert s.pending_intents() == []
        assert s.counts() == {"EXPIRED": 1}
        out = s.consume_intent(intent["intent_id"], "host-1")
        assert out["status"] == "REFUSED" and out["reason"] == "EXPIRED"
    finally:
        s.close()


def test_non_simulator_intent_is_refused_at_emission(store):
    now = store._now()
    record = {"signal_id": "sig-x", "strategy_id": "STRATEGY_B",
              "classification": {"classification": "LONG"}}
    risk = {"paper_profile_qty": 1, "structural_stop": 90.0,
            "target": 130.0, "entry_reference": 100.0}
    built = sm.build_intent(record=record, review=None, risk=risk,
                            order_entry={}, approval_record=None, now=now)
    built["target_account"] = "PA-APEX-674735-01"
    with pytest.raises(ValueError):
        store.emit_intent(built)


def test_build_intent_rejects_strategy_a():
    record = {"signal_id": "sig-a", "strategy_id": "STRATEGY_A",
              "classification": {"classification": "LONG"}}
    risk = {"paper_profile_qty": 1, "structural_stop": 90.0,
            "target": 130.0, "entry_reference": 100.0}
    with pytest.raises(ValueError):
        sm.build_intent(record=record, review=None, risk=risk,
                        order_entry={}, approval_record=None,
                        now=datetime(2026, 12, 4, 10, 0,
                                     tzinfo=sm.ET_ZONE))


def test_report_ingest_validation(store):
    intent = _synthetic_intent(store)
    bad_kind = store.record_report({"kind": "ORDER_LIVE",
                                    "intent_id": intent["intent_id"]})
    assert bad_kind["status"] == "REJECTED"
    assert bad_kind["reason"] == "UNKNOWN_REPORT_KIND"
    unknown = store.record_report({"kind": "FILL",
                                   "intent_id": "no-such-id"})
    assert unknown["status"] == "REJECTED"
    assert unknown["reason"] == "UNKNOWN_INTENT"
    ok = store.record_report({"kind": "FILL",
                              "intent_id": intent["intent_id"],
                              "host_id": "host-1",
                              "detail": {"fill_price": 100.25}})
    assert ok["status"] == "RECORDED"
    settled = store.get_intent(intent["intent_id"])
    assert settled["outcome"]["kind"] == "FILL"
    hb = store.record_report({"kind": "HEARTBEAT", "host_id": "host-1"})
    assert hb["status"] == "RECORDED"  # heartbeat needs no intent


# ---------------------------------------------------------------------------
# API surface — key guard, disabled state, host flow
# ---------------------------------------------------------------------------

@pytest.fixture()
def api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import server

    store = sm.ShadowStore(str(tmp_path / "shadow.db"))
    monkeypatch.setattr(shadow_api, "_store", store)
    monkeypatch.setattr(server, "RETOOL_API_KEY", "test-key")
    client = TestClient(server.app)
    yield client, store
    store.close()


def test_api_fails_closed_without_key(api, monkeypatch):
    import server
    client, _store = api
    assert client.get("/api/shadow/status").status_code == 401
    assert client.get("/api/shadow/status",
                      headers={"X-API-Key": "wrong"}).status_code == 401
    monkeypatch.setattr(server, "RETOOL_API_KEY", "")
    assert client.get("/api/shadow/status").status_code == 503


def test_api_disabled_state(api, monkeypatch):
    client, _store = api
    monkeypatch.delenv("SHADOW_MODE_ENABLED", raising=False)
    headers = {"X-API-Key": "test-key"}
    body = client.get("/api/shadow/status", headers=headers).json()
    assert body["enabled"] is False
    assert body["target_account"] == "Sim101"
    assert client.get("/api/shadow/intents",
                      headers=headers).status_code == 409
    assert client.post("/api/shadow/reports", headers=headers,
                       json={"kind": "HEARTBEAT"}).status_code == 409


def test_api_host_flow(api, monkeypatch):
    client, store = api
    monkeypatch.setenv("SHADOW_MODE_ENABLED", "true")
    headers = {"X-API-Key": "test-key"}
    intent = _synthetic_intent(store)
    listed = client.get("/api/shadow/intents", headers=headers).json()
    assert listed["count"] == 1
    assert listed["intents"][0]["intent_id"] == intent["intent_id"]
    consumed = client.post(
        f"/api/shadow/intents/{intent['intent_id']}/consume",
        headers=headers, json={"host_id": "host-1"}).json()
    assert consumed["status"] == "CONSUMED"
    again = client.post(
        f"/api/shadow/intents/{intent['intent_id']}/consume",
        headers=headers, json={"host_id": "host-1"}).json()
    assert again["status"] == "REFUSED"
    reported = client.post("/api/shadow/reports", headers=headers, json={
        "kind": "FILL", "intent_id": intent["intent_id"],
        "host_id": "host-1", "detail": {"fill_price": 100.25}})
    assert reported.status_code == 200
    assert reported.json()["status"] == "RECORDED"
    journal = client.get("/api/shadow/journal",
                         headers=headers).json()
    kinds = [e["kind"] for e in journal["journal"]["entries"]]
    assert "REPORT_FILL" in kinds and "SHADOW_INTENT" in kinds
    limits = client.get("/api/shadow/session-limits",
                        headers=headers).json()["limits"]
    assert limits["daily_loss_limit_dollars"] == 300.00
    assert limits["max_trades_per_day"] == 6
