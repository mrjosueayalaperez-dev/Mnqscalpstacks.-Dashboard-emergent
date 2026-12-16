"""Operational-approval mechanism tests (Dec 2, 2026) — candidate on
``phase2/approval-mechanism-2026-12-02``. LOCAL only.

The §2A review (FINAL DIRECTIVE §2/Q2) proved no legitimate
mechanism could set the operator state's ``risk_approval_status``:
the step-4c gate consulted a field nothing could write. This suite
proves the mechanism that closes that gap:

  helpers (paper_bridge.grant/revoke/evaluate_risk_approval)
    - fresh/missing state evaluates NOT_APPROVED;
    - the §2A field-only contract is preserved (bare APPROVED field,
      no record — the shape the §2A tests pin);
    - a mechanism grant validates (actor, basis, scope, expiry) and
      its expiry is capped at the session's 16:00 ET end;
    - invalid grants raise and leave the state untouched.

  gate (step 4c, through a production-like DEFAULT bridge)
    - granted + paused: the qualified record stops at the PAUSE gate
      (approval never bypasses pause);
    - granted + resumed: the SAME record executes, journaled with
      execution_authorization_basis="OPERATIONAL_RISK_APPROVAL" and
      risk_approval_check="APPROVED";
    - kill switch still precedes the approval gate;
    - revoke returns the gate to RISK_NOT_APPROVED;
    - an expired approval rejects APPROVAL_EXPIRED, is transitioned
      back to UNAPPROVED at the gate, and the transition is
      journaled exactly once (RISK_APPROVAL_EXPIRED);
    - an out-of-scope or malformed approval record rejects with its
      own check code.

  endpoints (server.py /operator/risk-approval/approve|revoke)
    - happy path: state written, approval persisted, grant journaled
      with actor/approved_at/expires_at/scope/basis;
    - unauthenticated attempts (wrong key, missing key, key not
      configured) are rejected AND journaled;
    - malformed and out-of-scope attempts are rejected AND
      journaled, state untouched;
    - revoke journals the full transition incl. the revoked record.

  isolation
    - a test-scoped harness bridge cannot write an operational
      approval anywhere: its fills stay TEST_SCOPED, and close()
      restores the ambient operator state exactly.

Offline, temp-dir / in-memory state only — the §8 harness pattern.
The server module's db is rebound to an in-memory mongomock for the
endpoint tests and restored afterwards; no live server, no network.
"""

import asyncio
import copy
import importlib.util
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from starlette.requests import Request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402
import server as srv  # noqa: E402
from paper_bridge import ET_ZONE  # noqa: E402


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


e2e = _load("e2e_harness_for_mechanism", "test_analyst_e2e_harness.py")


def _qualified_record(harness):
    bars = e2e._acceptance_long_bars()
    rec = harness.qualified_record(
        e2e._recorded_shape_analysis(), bars, approved=True)
    assert rec["classification"]["qualification_status"] == "qualified"
    return rec


# Fixed session morning for gate tests: Wed Dec 2, 2026, 10:00 ET.
T0_ET = datetime(2026, 12, 2, 10, 0, tzinfo=ET_ZONE)
BASIS = "Founder authorization, Dec 2, 2026 — Session 1 (paper)"


def _pinned_bridge(tmp_path, cell):
    return pb.PaperBridge(
        db_path=str(tmp_path / "bridge.db"),
        signal_store_path=str(tmp_path / "signals.db"),
        now_fn=lambda: cell["now"])


# ---------------------------------------------------------------------------
# Helpers — pure state transitions
# ---------------------------------------------------------------------------

def test_evaluate_fresh_and_missing_state():
    now = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)
    assert pb.evaluate_risk_approval({}, now)[:2] == \
        (False, pb.APPROVAL_CHECK_NOT_APPROVED)
    pristine = {"risk_approval_status": "UNAPPROVED", "risk_approval": None}
    assert pb.evaluate_risk_approval(pristine, now)[:2] == \
        (False, pb.APPROVAL_CHECK_NOT_APPROVED)


def test_evaluate_field_only_contract_preserved():
    """§2A semantics: a bare APPROVED field with no record is
    approved on the field alone (the §2A tests pin this shape). The
    mechanism never grants this way — it always writes a record."""
    now = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)
    ok, check, record = pb.evaluate_risk_approval(
        {"risk_approval_status": "APPROVED"}, now)
    assert ok is True
    assert check == pb.APPROVAL_CHECK_FIELD_ONLY
    assert record is None


def test_grant_validates_and_caps_expiry_at_session_end():
    state = {}
    now = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)  # 10:00 ET
    record = pb.grant_risk_approval(
        state, actor="founder", basis=BASIS, now=now,
        expires_at=now + timedelta(days=3))  # caller asks for 3 days
    assert state["risk_approval_status"] == "APPROVED"
    assert state["risk_approval"] is record
    assert record["actor"] == "founder"
    assert record["basis"] == BASIS
    assert record["scope"] == pb.RISK_APPROVAL_SCOPE
    # Capped: 15:30 ET on Dec 2 == 20:30 UTC (Dec 13 ruling; evening
    # session Dec 16 caps 04:00 ET) — never the 3 days asked.
    assert record["expires_at"] == "2026-12-02T20:30:00+00:00"
    assert record["approved_at"] == "2026-12-02T15:00:00+00:00"
    ok, check, _ = pb.evaluate_risk_approval(state, now)
    assert (ok, check) == (True, pb.APPROVAL_CHECK_OK)


def test_grant_rejects_invalid_input_and_leaves_state_untouched():
    now = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)
    for kwargs in ({"actor": "", "basis": BASIS},
                   {"actor": "  ", "basis": BASIS},
                   {"actor": "founder", "basis": ""},
                   {"actor": "founder", "basis": BASIS,
                    "expires_at": "not-a-timestamp"},
                   {"actor": "founder", "basis": BASIS,
                    "expires_at": now - timedelta(hours=1)}):
        state = {}
        with pytest.raises(ValueError):
            pb.grant_risk_approval(state, now=now, **kwargs)
        assert state == {}  # nothing written on a rejected grant


def test_grant_after_session_end_is_born_expired_and_rejected():
    state = {}
    now = datetime(2026, 12, 2, 22, 30, tzinfo=timezone.utc)  # 17:30 ET
    with pytest.raises(ValueError):
        pb.grant_risk_approval(state, actor="founder", basis=BASIS, now=now)
    assert state == {}


def test_evaluate_expired_and_scope_mismatch_and_invalid_record():
    now = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)
    state = {}
    pb.grant_risk_approval(state, actor="founder", basis=BASIS, now=now,
                           expires_at=now + timedelta(minutes=30))
    later = now + timedelta(minutes=31)
    assert pb.evaluate_risk_approval(state, later)[:2] == \
        (False, pb.APPROVAL_CHECK_EXPIRED)

    state2 = {}
    record = pb.grant_risk_approval(state2, actor="founder", basis=BASIS,
                                    now=now)
    record["scope"] = {**record["scope"], "environment": "LIVE"}
    assert pb.evaluate_risk_approval(state2, now)[:2] == \
        (False, pb.APPROVAL_CHECK_SCOPE_MISMATCH)

    state3 = {}
    record3 = pb.grant_risk_approval(state3, actor="founder", basis=BASIS,
                                     now=now)
    record3["basis"] = ""
    assert pb.evaluate_risk_approval(state3, now)[:2] == \
        (False, pb.APPROVAL_CHECK_RECORD_INVALID)


def test_revoke_returns_prior_record_and_resets_state():
    now = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)
    state = {}
    granted = pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                                     now=now)
    prior = pb.revoke_risk_approval(state)
    assert prior == granted
    assert state["risk_approval_status"] == "UNAPPROVED"
    assert state["risk_approval"] is None
    assert pb.evaluate_risk_approval(state, now)[:2] == \
        (False, pb.APPROVAL_CHECK_NOT_APPROVED)
    assert pb.revoke_risk_approval(state) is None  # idempotent


# ---------------------------------------------------------------------------
# Gate — step 4c through a production-like DEFAULT bridge
# ---------------------------------------------------------------------------

def test_granted_approval_stops_at_pause_then_executes_on_resume(tmp_path):
    h = e2e.Harness(tmp_path)
    rec = _qualified_record(h)
    h.close()

    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                               now=cell["now"])
        # Approval does NOT bypass the pause gate (pause precedes 4c).
        assert b.automation_paused is True
        res = b.execute_record(rec)
        assert res["status"] == "REJECTED"
        assert res["reason"] == pb.R_AUTOMATION_PAUSED
        # Resume (temp state only): the same record now passes 4c on
        # the operational approval and executes — simulated.
        b.set_automation_paused(False)
        res2 = b.execute_record(rec)
        assert res2["status"] == "EXECUTED"
        assert res2["risk_decision"]["risk_approval_check"] == \
            pb.APPROVAL_CHECK_OK
        assert res2["risk_decision"]["execution_authorization_basis"] == \
            "OPERATIONAL_RISK_APPROVAL"
        assert res2["order"]["fill_price_source"] == "SIMULATED"
    finally:
        b.close()


def test_kill_switch_still_precedes_approval_gate(tmp_path):
    h = e2e.Harness(tmp_path)
    rec = _qualified_record(h)
    h.close()

    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                               now=cell["now"])
        b.set_automation_paused(False)
        state["kill_switch"] = True
        res = b.execute_record(rec)
        assert res["status"] == "REJECTED"
        assert res["reason"] == pb.R_KILL_SWITCH
        state["kill_switch"] = False
        assert b.execute_record(rec)["status"] == "EXECUTED"
    finally:
        b.close()


def test_revoked_approval_rejects_at_gate(tmp_path):
    h = e2e.Harness(tmp_path)
    rec = _qualified_record(h)
    h.close()

    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                               now=cell["now"])
        prior = pb.revoke_risk_approval(state)
        assert prior["actor"] == "founder"
        b.set_automation_paused(False)
        res = b.execute_record(rec)
        assert res["status"] == "REJECTED"
        assert res["reason"] == pb.R_RISK_NOT_APPROVED
        assert res["risk_decision"]["risk_approval_check"] == \
            pb.APPROVAL_CHECK_NOT_APPROVED
    finally:
        b.close()


def test_expired_approval_rejects_transitions_and_journals_once(tmp_path):
    h = e2e.Harness(tmp_path)
    rec = _qualified_record(h)
    h.close()

    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                               now=cell["now"],
                               expires_at=T0_ET + timedelta(minutes=30))
        b.set_automation_paused(False)
        cell["now"] = T0_ET + timedelta(minutes=31)  # past the expiry
        res = b.execute_record(rec)
        assert res["status"] == "REJECTED"
        assert res["reason"] == pb.R_RISK_NOT_APPROVED
        assert res["risk_decision"]["risk_approval_check"] == \
            pb.APPROVAL_CHECK_EXPIRED
        # Lazy expiry transition: state cleared at the gate.
        assert state["risk_approval_status"] == "UNAPPROVED"
        assert state["risk_approval"] is None
        expired_entries = [e for e in b.journal_entries()
                           if e.get("action") == "RISK_APPROVAL_EXPIRED"]
        assert len(expired_entries) == 1
        entry = expired_entries[0]
        assert entry["actor"] == "founder"
        assert entry["basis"] == BASIS
        assert entry["scope"] == pb.RISK_APPROVAL_SCOPE
        assert entry["expires_at"] is not None
        # Re-presentation: plain NOT_APPROVED now; no second expiry
        # transition is journaled.
        res2 = b.execute_record(rec)
        assert res2["risk_decision"]["risk_approval_check"] == \
            pb.APPROVAL_CHECK_NOT_APPROVED
        assert len([e for e in b.journal_entries()
                    if e.get("action") == "RISK_APPROVAL_EXPIRED"]) == 1
    finally:
        b.close()


def test_out_of_scope_approval_record_rejects_at_gate(tmp_path):
    h = e2e.Harness(tmp_path)
    rec = _qualified_record(h)
    h.close()

    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        record = pb.grant_risk_approval(state, actor="founder",
                                        basis=BASIS, now=cell["now"])
        record["scope"] = {**record["scope"], "environment": "LIVE"}
        b.set_automation_paused(False)
        res = b.execute_record(rec)
        assert res["status"] == "REJECTED"
        assert res["reason"] == pb.R_RISK_NOT_APPROVED
        assert res["risk_decision"]["risk_approval_check"] == \
            pb.APPROVAL_CHECK_SCOPE_MISMATCH
    finally:
        b.close()


def test_malformed_approval_record_rejects_at_gate(tmp_path):
    h = e2e.Harness(tmp_path)
    rec = _qualified_record(h)
    h.close()

    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        record = pb.grant_risk_approval(state, actor="founder",
                                        basis=BASIS, now=cell["now"])
        record["basis"] = ""  # audit fields are part of validity
        b.set_automation_paused(False)
        res = b.execute_record(rec)
        assert res["status"] == "REJECTED"
        assert res["reason"] == pb.R_RISK_NOT_APPROVED
        assert res["risk_decision"]["risk_approval_check"] == \
            pb.APPROVAL_CHECK_RECORD_INVALID
    finally:
        b.close()


# ---------------------------------------------------------------------------
# Endpoints — the authenticated operator surface (in-memory db)
# ---------------------------------------------------------------------------

TEST_KEY = "test-operator-write-key"


@pytest.fixture()
def srv_env():
    from mongomock_motor import AsyncMongoMockClient
    saved_db = srv.db
    saved_state = copy.deepcopy(srv._operator_state)
    saved_key = os.environ.get("RETOOL_API_KEY")
    srv.db = AsyncMongoMockClient()["risk_approval_mechanism_test"]
    os.environ["RETOOL_API_KEY"] = TEST_KEY
    srv._operator_state["risk_approval_status"] = "UNAPPROVED"
    srv._operator_state["risk_approval"] = None
    try:
        yield srv
    finally:
        srv.db = saved_db
        srv._operator_state.clear()
        srv._operator_state.update(saved_state)
        if saved_key is None:
            os.environ.pop("RETOOL_API_KEY", None)
        else:
            os.environ["RETOOL_API_KEY"] = saved_key


def _request(body: bytes) -> Request:
    scope = {"type": "http", "method": "POST",
             "path": "/operator/risk-approval/approve", "headers": []}

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(scope, receive)


def _json_request(payload) -> Request:
    return _request(json.dumps(payload).encode())


async def _operator_entries():
    return await srv.db.operator_orders.find(
        {}, {"_id": 0}).to_list(length=100)


def _entries():
    return asyncio.run(_operator_entries())


def _approve(payload, key=TEST_KEY):
    return asyncio.run(
        srv.operator_risk_approval_approve(_json_request(payload), key))


def _revoke(payload, key=TEST_KEY):
    return asyncio.run(
        srv.operator_risk_approval_revoke(_json_request(payload), key))


def test_endpoint_approve_happy_path(srv_env):
    result = _approve({"actor": "founder", "basis": BASIS})
    assert result["ok"] is True
    assert result["risk_approval_status"] == "APPROVED"
    record = result["risk_approval"]
    assert record["actor"] == "founder"
    assert record["basis"] == BASIS
    assert record["scope"] == pb.RISK_APPROVAL_SCOPE
    # Expiry is the session's 16:00 ET end — in the future, never past it.
    now = datetime.now(timezone.utc)
    expiry = pb._approval_instant(record["expires_at"])
    assert now < expiry <= pb.risk_approval_session_end(now)
    # The gate's state was written, in the shape the gate reads.
    assert srv._operator_state["risk_approval_status"] == "APPROVED"
    ok, check, _ = pb.evaluate_risk_approval(srv._operator_state, now)
    assert (ok, check) == (True, pb.APPROVAL_CHECK_OK)
    # Persisted through the existing operator-state machinery.
    async def _doc():
        return await srv.db.operator_state.find_one({"_id": "operator"})
    doc = asyncio.run(_doc())
    assert doc["risk_approval_status"] == "APPROVED"
    assert doc["risk_approval"]["actor"] == "founder"
    # Journaled with the full audit record.
    granted = [e for e in _entries()
               if e.get("action") == "RISK_APPROVAL_GRANTED"]
    assert len(granted) == 1
    entry = granted[0]
    assert entry["actor"] == "founder"
    assert entry["basis"] == BASIS
    assert entry["scope"] == pb.RISK_APPROVAL_SCOPE
    assert entry["approved_at"] == record["approved_at"]
    assert entry["expires_at"] == record["expires_at"]
    assert entry["phase"] == "PAPER_ONLY"


def test_endpoint_unauthenticated_attempts_rejected_and_journaled(srv_env):
    with pytest.raises(HTTPException) as wrong:
        _approve({"actor": "founder", "basis": BASIS}, key="wrong-key")
    assert wrong.value.status_code == 401
    with pytest.raises(HTTPException) as missing:
        _approve({"actor": "founder", "basis": BASIS}, key=None)
    assert missing.value.status_code == 401
    assert srv._operator_state["risk_approval_status"] == "UNAPPROVED"
    rejected = [e for e in _entries()
                if e.get("action") == "RISK_APPROVAL_ATTEMPT_REJECTED"]
    assert len(rejected) == 2
    assert all(e["rejection"] == "UNAUTHENTICATED" for e in rejected)
    assert all(e["attempted_action"] == "APPROVE" for e in rejected)
    assert all(e["actor"] == "founder" for e in rejected)  # claimed, logged


def test_endpoint_key_not_configured_fails_closed_and_journals(srv_env):
    os.environ.pop("RETOOL_API_KEY", None)
    with pytest.raises(HTTPException) as exc:
        _approve({"actor": "founder", "basis": BASIS})
    assert exc.value.status_code == 503
    assert srv._operator_state["risk_approval_status"] == "UNAPPROVED"
    rejected = [e for e in _entries()
                if e.get("action") == "RISK_APPROVAL_ATTEMPT_REJECTED"]
    assert len(rejected) == 1
    assert rejected[0]["rejection"] == "WRITE_KEY_NOT_CONFIGURED"


def test_endpoint_malformed_and_out_of_scope_attempts_journaled(srv_env):
    with pytest.raises(HTTPException) as not_json:
        asyncio.run(srv.operator_risk_approval_approve(
            _request(b"this is not json"), TEST_KEY))
    assert not_json.value.status_code == 400
    with pytest.raises(HTTPException) as missing_fields:
        _approve({"actor": "founder"})  # no basis
    assert missing_fields.value.status_code == 400
    with pytest.raises(HTTPException) as oos:
        _approve({"actor": "founder", "basis": BASIS,
                  "scope": {**pb.RISK_APPROVAL_SCOPE,
                            "environment": "LIVE"}})
    assert oos.value.status_code == 400
    assert srv._operator_state["risk_approval_status"] == "UNAPPROVED"
    assert srv._operator_state["risk_approval"] is None
    rejected = [e for e in _entries()
                if e.get("action") == "RISK_APPROVAL_ATTEMPT_REJECTED"]
    codes = [e["rejection"] for e in rejected]
    assert codes == ["MALFORMED", "MALFORMED", "OUT_OF_SCOPE"]


def test_endpoint_revoke_journals_full_transition(srv_env):
    _approve({"actor": "founder", "basis": BASIS})
    result = _revoke({"actor": "founder", "reason": "session complete"})
    assert result["ok"] is True
    assert result["risk_approval_status"] == "UNAPPROVED"
    assert srv._operator_state["risk_approval"] is None
    revoked = [e for e in _entries()
               if e.get("action") == "RISK_APPROVAL_REVOKED"]
    assert len(revoked) == 1
    entry = revoked[0]
    assert entry["actor"] == "founder"
    assert entry["reason"] == "session complete"
    # The revoked approval's own audit identity rides along.
    assert entry["revoked_approval"]["actor"] == "founder"
    assert entry["revoked_approval"]["basis"] == BASIS
    assert entry["revoked_approval"]["scope"] == pb.RISK_APPROVAL_SCOPE
    # A revoke without a reason is malformed — and journaled.
    with pytest.raises(HTTPException) as exc:
        _revoke({"actor": "founder"})
    assert exc.value.status_code == 400
    rejected = [e for e in _entries()
                if e.get("action") == "RISK_APPROVAL_ATTEMPT_REJECTED"]
    assert len(rejected) == 1
    assert rejected[0]["attempted_action"] == "REVOKE"


# ---------------------------------------------------------------------------
# Isolation — test-scoped authorization can never become an approval
# ---------------------------------------------------------------------------

def test_test_scoped_harness_cannot_write_operational_approval(tmp_path):
    server = pb._load_server()
    ambient = copy.deepcopy(server._operator_state)

    h = e2e.Harness(tmp_path)
    try:
        assert h.bridge._test_execution_authorization is True
        # The harness's bound state carries no operational approval,
        # and nothing in the harness path writes one.
        assert h.bridge.server._operator_state.get(
            "risk_approval_status") in (None, "UNAPPROVED")
        assert h.bridge.server._operator_state.get("risk_approval") is None
        rec = _qualified_record(h)
        h.bridge.set_automation_paused(False)
        res = h.bridge.execute_record(rec)
        assert res["status"] == "EXECUTED"  # test-scoped fill, as §2A
        assert res["risk_decision"]["execution_authorization_basis"] == \
            "TEST_SCOPED"
        assert h.bridge.server._operator_state.get(
            "risk_approval_status") in (None, "UNAPPROVED")
    finally:
        h.close()
    # Ambient (production-shaped) state restored exactly — the
    # harness never touched it.
    assert server._operator_state == ambient
    assert ambient.get("risk_approval_status") in (None, "UNAPPROVED")


def test_default_bridge_has_no_test_authorization_and_no_approval(tmp_path):
    b = pb.PaperBridge(db_path=str(tmp_path / "bridge.db"),
                       signal_store_path=str(tmp_path / "signals.db"))
    try:
        assert b._test_execution_authorization is False
        state = b.server._operator_state
        assert state["risk_approval_status"] == "UNAPPROVED"
        assert state["risk_approval"] is None
        ok, check, _ = pb.evaluate_risk_approval(
            state, datetime.now(timezone.utc))
        assert (ok, check) == (False, pb.APPROVAL_CHECK_NOT_APPROVED)
        assert b.status()["risk"]["operational_risk_approval"] == \
            "UNAPPROVED"
    finally:
        b.close()
