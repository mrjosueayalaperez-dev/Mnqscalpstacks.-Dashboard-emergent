"""D2 Option C — pre-registered injected-orphan signature (candidate).

The Pack 5 Segment A construction deliberately injects an
entry-mirror interruption: the bridge journals the orphan's EXECUTION
entry, the row save is interrupted, the restart journals
ENGINE_BRIDGE_INCONSISTENCY and blocks. Behaviorally perfect — yet
the generic reconciliation rules count 2 discrepancies (the orphan's
EXECUTION entry is untraceable; journal EXECUTION 1 != booked rows 0),
so Pack 5 could never read PASS.

Option C (Pack 5 completion proposal, Nov 21, 2026, section 3.4)
changes the EXPECTATION, not the fail rule: the exact signature is
pre-registered, the reconciler compares element by element, an exact
match is reconciled under "Expected injected artifacts", and ANY
deviation is a discrepancy. These tests pin both directions —
including the parser-safety direction the decision package required:
a shortfall or deviation must never silently manufacture an
expectation. Founder ruling and Zelator review are still pending;
this is the drafted amendment, regression-tested.
"""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

from controlled_testing import fixtures as fx  # noqa: E402
from controlled_testing import runner as ctr  # noqa: E402

ORPHAN = "CT-FX-P5-S1"
FOLLOW_ON = "CT-FX-P5-S1B"


def _runner():
    r = ctr.SessionRunner.__new__(ctr.SessionRunner)
    r.discrepancies = []
    r.expected_artifacts = []
    return r


def _journal(orphan_id=ORPHAN, inconsistency=True, extra_exec=None):
    items = [
        {"seq": 1, "ts": "t1", "signal_id": orphan_id, "kind": "EXECUTION",
         "entry": {"bridge": {"signal_id": orphan_id}}},
    ]
    if inconsistency:
        items.append(
            {"seq": 2, "ts": "t2", "signal_id": orphan_id,
             "kind": "ENGINE_BRIDGE_INCONSISTENCY",
             "entry": {"bridge": {"signal_id": orphan_id}}})
    items.append(
        {"seq": 3, "ts": "t3", "signal_id": FOLLOW_ON, "kind": "REJECTION",
         "entry": {"bridge": {"signal_id": FOLLOW_ON}}})
    if extra_exec is not None:
        items.append(
            {"seq": 4, "ts": "t4", "signal_id": extra_exec,
             "kind": "EXECUTION",
             "entry": {"bridge": {"signal_id": extra_exec}}})
    return items


def _rows(follow_reason="ENGINE_BRIDGE_INCONSISTENCY"):
    return [{
        "signal_id": FOLLOW_ON, "status": "REJECTED",
        "strategy_id": "STRATEGY_B", "record": {},
        "review": {"disposition": "CONSISTENT"},
        "risk_decision": {"outcome": "REJECTED"},
        "order_entry": None, "exit_entry": None,
        "reason": follow_reason,
    }]


def _final_status(journal, rows, daily_pnl=0.0, block=True,
                  position_side=None):
    return {
        "paper": {"executions": list(rows),
                  "journal_entries": len(journal),
                  "position": {"side": position_side}},
        "risk": {"consistency_block": {"detail": "x"} if block else None,
                 "daily_pnl": daily_pnl},
    }


def _reconcile(runner, pack_no=5, journal=None, rows=None,
               final_status="default"):
    journal = _journal() if journal is None else journal
    rows = _rows() if rows is None else rows
    if final_status == "default":
        final_status = _final_status(journal, rows)
    pack = fx.PackSpec(pack_no=pack_no, title="stub", steps=[],
                       records={ORPHAN: None, FOLLOW_ON: None})
    seg_state = {0: {"label": "A", "presented": [FOLLOW_ON],
                     "snapshots": [("rel", final_status)]
                     if final_status is not None else [],
                     "db_path": "/nonexistent"}}
    export = {"A": {"executions": rows, "journal": journal}}
    return runner._reconcile(None, pack, seg_state, export, "sha")


# -- the exact signature reconciles -------------------------------------------

def test_exact_signature_is_not_a_discrepancy():
    r = _runner()
    worksheet = _reconcile(r)
    assert r.discrepancies == []
    assert "Expected injected artifacts" in worksheet
    assert "EXACT MATCH" in worksheet
    assert len(r.expected_artifacts) == 1


# -- every deviation direction stays a discrepancy ------------------------------

def test_second_unregistered_orphan_stays_discrepancy():
    r = _runner()
    worksheet = _reconcile(r, journal=_journal(extra_exec="CT-FX-P5-S9"))
    assert r.discrepancies != []
    assert "EXACT MATCH" not in worksheet
    assert "DEVIATION" in worksheet


def test_wrong_orphan_identity_stays_discrepancy():
    r = _runner()
    _reconcile(r, journal=_journal(orphan_id="CT-FX-P5-XX"))
    assert r.discrepancies != []
    assert r.expected_artifacts == []


def test_missing_inconsistency_evidence_stays_discrepancy():
    r = _runner()
    _reconcile(r, journal=_journal(inconsistency=False))
    assert any("EXECUTION entries (1) != booked" in d
               for d in r.discrepancies)


def test_follow_on_not_blocked_stays_discrepancy():
    r = _runner()
    _reconcile(r, rows=_rows(follow_reason="AUTOMATION_PAUSED"))
    assert r.discrepancies != []


def test_nonzero_money_stays_discrepancy():
    journal = _journal()
    rows = _rows()
    r = _runner()
    _reconcile(r, journal=journal, rows=rows,
               final_status=_final_status(journal, rows, daily_pnl=10.0))
    assert r.discrepancies != []
    assert r.expected_artifacts == []


def test_open_position_stays_discrepancy():
    journal = _journal()
    rows = _rows()
    r = _runner()
    _reconcile(r, journal=journal, rows=rows,
               final_status=_final_status(journal, rows,
                                          position_side="LONG"))
    assert r.discrepancies != []


def test_missing_final_status_cannot_manufacture_expectation():
    r = _runner()
    _reconcile(r, final_status=None)
    assert r.discrepancies != []
    assert r.expected_artifacts == []


def test_unregistered_pack_gets_ordinary_rules():
    r = _runner()
    _reconcile(r, pack_no=4)
    assert any("EXECUTION entries (1) != booked" in d
               for d in r.discrepancies)
    assert r.expected_artifacts == []
