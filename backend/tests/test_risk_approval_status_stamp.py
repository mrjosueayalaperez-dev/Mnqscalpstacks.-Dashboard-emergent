"""Status-stamp correction tests (Dec 3, 2026) — candidate on
``phase2/status-stamp-fix-2026-12-03``. LOCAL only.

The Dec 2 defect: ``GET /api/paper-bridge/status`` printed
``risk.risk_approval_status`` as a FIXED ``UNAPPROVED`` literal even
while a valid recorded approval stood in the operator state and the
step-4c gate's own validated read (``evaluate_risk_approval``)
reported APPROVED. The gate was sound; the display lied.

This suite pins the corrected contract: the status surface's headline
stamp reports the SAME validated verdict the gate acts on —

  - APPROVED while a valid, unexpired, in-scope approval record
    stands (and for the §2A field-only shape, which the gate also
    approves on the field alone);
  - UNAPPROVED otherwise: no approval, a revoked approval, an
    out-of-scope record, an expired record (whether or not the
    gate's lazy-expiry transition has run yet), and after that
    transition has returned the state to UNAPPROVED.

The raw operator-state value remains available, labeled as such, in
``operational_risk_approval``; the gate's behavior is untouched (the
gate cases here reuse the approval-mechanism suite's harness record
and assert the same rejections as before the fix).

Offline, temp-dir state only — the §8 harness pattern.
"""

import importlib.util
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402
from paper_bridge import ET_ZONE  # noqa: E402


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


e2e = _load("e2e_harness_for_status_stamp", "test_analyst_e2e_harness.py")


def _qualified_record(harness):
    bars = e2e._acceptance_long_bars()
    rec = harness.qualified_record(
        e2e._recorded_shape_analysis(), bars, approved=True)
    assert rec["classification"]["qualification_status"] == "qualified"
    return rec


# Fixed session morning: Wed Dec 2, 2026, 10:00 ET (the mechanism
# suite's pinned session).
T0_ET = datetime(2026, 12, 2, 10, 0, tzinfo=ET_ZONE)
BASIS = "Founder authorization, Dec 2, 2026 — Session 1 (paper)"


def _pinned_bridge(tmp_path, cell):
    return pb.PaperBridge(
        db_path=str(tmp_path / "bridge.db"),
        signal_store_path=str(tmp_path / "signals.db"),
        now_fn=lambda: cell["now"])


def test_status_stamp_unapproved_when_no_approval(tmp_path):
    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        risk = b.status()["risk"]
        assert risk["risk_approval_status"] == "UNAPPROVED"
        assert risk["operational_risk_approval"] == "UNAPPROVED"
        assert risk["risk_approval_check"] == pb.APPROVAL_CHECK_NOT_APPROVED
        assert risk["risk_approval"] is None
        assert risk["execution_authorization_basis"] is None
    finally:
        b.close()


def test_status_stamp_reflects_live_approval(tmp_path):
    """The Dec 2 defect case: a valid recorded approval stands and
    the gate validates it — the stamp must read APPROVED."""
    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                               now=cell["now"])
        risk = b.status()["risk"]
        assert risk["risk_approval_status"] == "APPROVED"
        assert risk["operational_risk_approval"] == "APPROVED"
        assert risk["risk_approval_check"] == pb.APPROVAL_CHECK_OK
        assert risk["risk_approval"]["actor"] == "founder"
        assert risk["execution_authorization_basis"] == \
            "OPERATIONAL_RISK_APPROVAL"
    finally:
        b.close()


def test_status_stamp_field_only_shape_matches_gate(tmp_path):
    """§2A semantics: a bare APPROVED field with no record is
    approved on the field alone at the gate — the stamp reports the
    same validated verdict, not the raw field blindly (the record
    cases below prove the distinction)."""
    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        state["risk_approval_status"] = "APPROVED"
        state["risk_approval"] = None
        risk = b.status()["risk"]
        assert risk["risk_approval_status"] == "APPROVED"
        assert risk["risk_approval_check"] == pb.APPROVAL_CHECK_FIELD_ONLY
    finally:
        b.close()


def test_status_stamp_unapproved_for_expired_record_before_gate(tmp_path):
    """An expired record that the gate has not yet transitioned: the
    raw field still says APPROVED, but the validated verdict — and
    therefore the stamp — is UNAPPROVED. status() is read-only: it
    must not perform the transition itself."""
    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                               now=cell["now"],
                               expires_at=T0_ET + timedelta(minutes=30))
        assert b.status()["risk"]["risk_approval_status"] == "APPROVED"
        cell["now"] = T0_ET + timedelta(minutes=31)  # past the expiry
        risk = b.status()["risk"]
        assert risk["risk_approval_status"] == "UNAPPROVED"
        assert risk["risk_approval_check"] == pb.APPROVAL_CHECK_EXPIRED
        # The raw value is still there, labeled as raw — the stamp is
        # the validated state, not the field.
        assert risk["operational_risk_approval"] == "APPROVED"
        # Read-only: no lazy transition, no journal entry from status.
        assert state["risk_approval_status"] == "APPROVED"
        assert state["risk_approval"] is not None
        assert [e for e in b.journal_entries()
                if e.get("action") == "RISK_APPROVAL_EXPIRED"] == []
    finally:
        b.close()


def test_status_stamp_unapproved_after_gate_lazy_expiry(tmp_path):
    """Full path: the expired approval reaches the step-4c gate,
    which rejects, transitions the state, and journals the expiry
    exactly once (gate behavior unchanged by this fix) — and the
    status stamp then reads UNAPPROVED on the transitioned state."""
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
        assert state["risk_approval_status"] == "UNAPPROVED"
        assert state["risk_approval"] is None
        assert len([e for e in b.journal_entries()
                    if e.get("action") == "RISK_APPROVAL_EXPIRED"]) == 1
        risk = b.status()["risk"]
        assert risk["risk_approval_status"] == "UNAPPROVED"
        assert risk["operational_risk_approval"] == "UNAPPROVED"
        assert risk["risk_approval_check"] == \
            pb.APPROVAL_CHECK_NOT_APPROVED
        assert risk["risk_approval"] is None
    finally:
        b.close()


def test_status_stamp_unapproved_for_out_of_scope_record(tmp_path):
    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        record = pb.grant_risk_approval(state, actor="founder",
                                        basis=BASIS, now=cell["now"])
        record["scope"] = {**record["scope"], "environment": "LIVE"}
        risk = b.status()["risk"]
        assert risk["risk_approval_status"] == "UNAPPROVED"
        assert risk["risk_approval_check"] == \
            pb.APPROVAL_CHECK_SCOPE_MISMATCH
        assert risk["operational_risk_approval"] == "APPROVED"
    finally:
        b.close()


def test_status_stamp_follows_revoke(tmp_path):
    cell = {"now": T0_ET}
    b = _pinned_bridge(tmp_path, cell)
    try:
        state = b.server._operator_state
        pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                               now=cell["now"])
        assert b.status()["risk"]["risk_approval_status"] == "APPROVED"
        pb.revoke_risk_approval(state)
        risk = b.status()["risk"]
        assert risk["risk_approval_status"] == "UNAPPROVED"
        assert risk["risk_approval_check"] == \
            pb.APPROVAL_CHECK_NOT_APPROVED
    finally:
        b.close()
