"""Four-item correction tests — the Packs 2/4/5 discrepancy round.

Diagnosis (~/workspace/phase2/docs/PACKS-2-4-5-DISCREPANCY-DIAGNOSIS-
2026-11-21.md): sessions CT-2-0001 (FAIL, 2), CT-4-0001 (FAIL, 10)
and CT-5-0001 (ABORTED, verdict paperwork) traced to four defects:

1. (C) bridge — ``PaperBridge._reject`` unconditionally overwrote
   the recorded risk outcome with "REJECTED", defeating the
   NOT_EVALUATED both pre-risk call sites pass (protocol section
   1.6 chain steps 2-3). Pinned here at the bridge level: an
   Analyst-blocked record and a not-qualified record journal and
   return NOT_EVALUATED; a genuine risk-stage rejection
   (RISK_CAP_EXCEEDED) still journals REJECTED.
2. (B) parser — cue segmentation severed P2-S8's stated DUPLICATE
   outcome into a skipped bare-reference segment, and the
   surviving re-presentation op silently defaulted to EXECUTED.
   Pinned here: the P2-S8 shape extracts DUPLICATE (severed
   expectation merged), and a re-presentation whose outcome
   cannot bind raises FixtureParseError instead of defaulting.
3. (B) runner — a restarted bridge always comes back paused and
   the runner never re-applied the segment's operator state, so
   P4-S2 presented to a paused bridge. Pinned here with a scratch
   pack in the P4 shape: the tracked state is re-applied at every
   restart, in both directions.
4. (B) runner — verdict.md was derived and written from the
   pre-reconciliation discrepancy list, so reconciliation-phase
   discrepancies could never influence a verdict. Pinned here
   with the Pack 5 mirror construction in scratch grammar: a
   session whose only discrepancies arise in reconciliation
   verdicts FAIL and its verdict file, worksheet and register
   agree; a stop condition still dominates (ABORTED).

Plus the real-document regression: fixtures v1.2 extract
identically to the pre-round table everywhere except P2-S8's
re-presentation expectation (EXECUTED -> DUPLICATE).

Scratch documents only — never the frozen files, never a real
pack, never a real session (the runner tests write into tmp_path).
"""

import copy
import hashlib
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")

import paper_bridge as pb  # noqa: E402
import signal_pipeline as sp  # noqa: E402
from controlled_testing import fixtures as fx  # noqa: E402
from controlled_testing import runner as ctr  # noqa: E402


# ---------------------------------------------------------------------------
# Item 1 — bridge _reject preserves a caller-specified outcome.
# Harness and event fixtures mirror test_paper_bridge_acceptance.py
# (each suite file is self-contained in this tree).
# ---------------------------------------------------------------------------

T0 = (1_700_000_000 // 900) * 900
EXITS = "PAPER: exit on close back through the boundary"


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


def _flat_fixture(price=107.0, n=40):
    return [_bar(T0 + i * 60, price, price + 0.4, price - 0.4, price,
                 100) for i in range(n)]


def _last_dt(bars):
    return datetime.fromtimestamp(bars[-1]["time"], tz=timezone.utc)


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

    def pipeline_at(self, dt):
        return sp.SignalPipeline(self.store, now_fn=lambda: dt)

    def b_record(self, bars=None):
        bars = bars if bars is not None else _long_fixture()
        pipe = self.pipeline_at(_last_dt(bars) + timedelta(seconds=30))
        return pipe.process_event(_b_event(bars))

    def close(self):
        self.bridge.close()
        self.store.close()


@pytest.fixture()
def harness(tmp_path):
    h = Harness(tmp_path)
    yield h
    h.close()


def _b_record_with(harness, *, entry, stop, range_low, range_high,
                   bars=None):
    out = harness.b_record(bars)
    rec = copy.deepcopy(out["record"])
    rec["risk"]["proposed_entry"] = entry
    rec["risk"]["structural_stop"] = stop
    rec["risk"]["stop_distance_points"] = abs(entry - stop)
    rec["market_state"]["price"] = entry
    rec["market_state"]["range_low"] = range_low
    rec["market_state"]["range_high"] = range_high
    return rec


def _rejection_entries(bridge):
    return [e for e in bridge.journal_entries()
            if e.get("action") == "REJECTED"]


def test_analyst_blocked_journals_not_evaluated(harness):
    # The P2-S7 shape: the Analyst gate blocks before risk
    # validation is ever reached, so the recorded risk outcome is
    # the call site's NOT_EVALUATED — in the return value, in the
    # journal, and in the stored execution row.
    out = harness.b_record()
    rec = copy.deepcopy(out["record"])
    rec["market_state"]["bias_5m"] = "not aligned"
    rec["market_state"]["vwap"] = {"value": 120.0,
                                   "relationship": "price below VWAP"}
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_ANALYST_BLOCKED
    assert res["review"]["disposition"] == "CONTRADICTION_DETECTED"
    assert res["risk_decision"]["outcome"] == "NOT_EVALUATED"
    assert res["risk_decision"]["reason"] == pb.R_ANALYST_BLOCKED
    entries = _rejection_entries(harness.bridge)
    assert len(entries) == 1
    assert entries[0]["bridge"]["risk_decision"]["outcome"] == \
        "NOT_EVALUATED"
    stored = harness.bridge._get_execution(rec["signal_id"])
    assert stored["status"] == "REJECTED"
    assert stored["risk_decision"]["outcome"] == "NOT_EVALUATED"


def test_not_qualified_journals_not_evaluated(harness):
    # The qualification gate is the other pre-risk call site: it
    # also passes NOT_EVALUATED, and the same preservation applies.
    bars = _flat_fixture()
    pipe = harness.pipeline_at(_last_dt(bars) + timedelta(seconds=30))
    out = pipe.process_event(_b_event(bars))
    rec = out["record"]
    assert rec["classification"]["qualification_status"] != "qualified"
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_NOT_QUALIFIED
    assert res["risk_decision"]["outcome"] == "NOT_EVALUATED"
    entries = _rejection_entries(harness.bridge)
    assert len(entries) == 1
    assert entries[0]["bridge"]["risk_decision"]["outcome"] == \
        "NOT_EVALUATED"
    stored = harness.bridge._get_execution(rec["signal_id"])
    assert stored["risk_decision"]["outcome"] == "NOT_EVALUATED"


def test_risk_cap_rejection_still_journals_rejected(harness):
    # A genuine risk-stage rejection: risk WAS evaluated (the
    # planned-risk breakdown is computed and journaled), the call
    # site passes no outcome, and the recorded outcome remains
    # REJECTED exactly as before the correction.
    rec = _b_record_with(harness, entry=200.0, stop=102.25,
                         range_low=100.0, range_high=260.0)
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_RISK_CAP
    assert res["risk_decision"]["planned_risk"]["total"] == 200.50
    assert res["risk_decision"]["outcome"] == "REJECTED"
    entries = _rejection_entries(harness.bridge)
    assert len(entries) == 1
    assert entries[0]["bridge"]["risk_decision"]["outcome"] == \
        "REJECTED"
    stored = harness.bridge._get_execution(rec["signal_id"])
    assert stored["risk_decision"]["outcome"] == "REJECTED"


# ---------------------------------------------------------------------------
# Item 2 — severed re-presentation expectations merge; an outcome
# that still cannot bind raises instead of defaulting to EXECUTED.
# ---------------------------------------------------------------------------

SCRATCH_HEAD = """# Controlled Paper-Testing Fixtures — FIXTURE SPECIFICATION v0.1 (SCRATCH)

## F.0 Constants and conventions

| Constant | Value |
|---|---|
| B paper risk cap | $200.00 |
| Declared simulated session date | **Monday, November 23, 2026** |

Planned-risk formula (B): stop_ticks × $0.50 + $4.00 est. fees + $1.00 est. slippage.

**Record skeleton.** Every fixture record below is a canonical signal record.

```json
{
  "schema_version": "1.0",
  "instrument": "MNQ",
  "contract": "MNQZ6",
  "data_provider": "FIXTURE — frozen canonical records, no live feed",
  "data_source": "controlled_testing_fixture",
  "environment": "PAPER",
  "timeframe": "1m",
  "classification": {"gate_results": {}, "qualification_reasons": [], "rejection_reasons": [], "missing_data_reasons": [], "stale_data_reasons": []},
  "risk": {"target": null, "quantity": null, "max_simulated_exposure": null, "risk_approval_status": "UNAPPROVED", "exit_conditions": "PAPER: exit on close back through the boundary"},
  "ai_explanation": {"analyst_disposition": null, "review_status": "UNREVIEWED"}
}
```

---

## F.9 Pack 9 — SCRATCH FOUR-ITEM PACK

"""

SCRATCH_S1 = """**P9-S1 — LONG to target.**
Record: `signal_id "CT-P9-S1"` · `STRATEGY_B` / `"MQU-SB-001 v1.0"` · `data_timestamp 2026-11-23T15:05:00-05:00` · classification LONG / `"qualified"` · market_state: price 20000.00, range_high 20075.25, range_low 19920.00, vwap {19980.00, `"price above VWAP"`}, bias_5m `"aligned"` · risk: proposed_entry 20000.00, structural_stop 19924.75, stop_distance_points 75.25.
Expected closure: bracket take-profit at 20075.25; realized **+$150.50**; cumulative **+$150.50**.

"""


def _scratch_doc(*step_blocks: str) -> str:
    return SCRATCH_HEAD + "".join(step_blocks)


def test_scratch_p2s8_shape_extracts_duplicate():
    # The P2-S8 shape, verbatim in structure: the step presents by
    # step-name reference, names the signal_id again inside the
    # same sentence, and states its expectation AFTER that second
    # naming — so cue segmentation puts the expectation sentence
    # in the bare-reference DEFINE segment. Before the correction
    # that segment was discarded and the op defaulted to
    # EXECUTED; the stated DUPLICATE must now bind.
    doc = _scratch_doc(
        SCRATCH_S1,
        "**P9-S2 — duplicate, idempotent.**\n"
        "Re-present the P9-S1 record **verbatim** (same "
        "`signal_id \"CT-P9-S1\"`, same `idempotency_key`). "
        "Expected: outcome status **`DUPLICATE`**, journal action "
        "`DUPLICATE` with bridge reason `\"DUPLICATE\"` (chain "
        "step 1, idempotency — before every gate); no second "
        "execution, position, or execution entry. Cooldown and "
        "resume state are irrelevant to this outcome and the "
        "fixture says so.\n")
    spec = fx.parse_fixtures(doc)
    step = spec.packs[9].steps[1]
    assert step.step_id == "P9-S2"
    assert len(step.ops) == 1
    op = step.ops[0]
    assert op.kind == "PRESENT"
    assert op.signal_id == "CT-P9-S1"
    assert op.present_exp.outcome == "DUPLICATE"
    assert op.present_exp.reason == "DUPLICATE"


def test_unbindable_represent_expectation_raises():
    # A re-presentation whose outcome is stated nowhere — not in
    # its own segment, not in any severed segment — must stop the
    # parse (fail loud), never default to EXECUTED silently.
    doc = _scratch_doc(
        SCRATCH_S1,
        "**P9-S2 — re-present, no outcome stated.**\n"
        "Re-present the P9-S1 record **verbatim** (same "
        "`signal_id \"CT-P9-S1\"`, same `idempotency_key`). "
        "Nothing further is stated about this presentation.\n")
    with pytest.raises(fx.FixtureParseError):
        fx.parse_fixtures(doc)


# ---------------------------------------------------------------------------
# Real-document regression — parse-only. The expected table is the
# extraction captured from the parser BEFORE this round (the
# P1-S3 correction round's table, tip 8047ddc): identical
# everywhere; the only change this round makes to the extracted
# expectations is P2-S8's re-presentation (asserted separately
# below, as its op's present expectation is not in this table).
# ---------------------------------------------------------------------------

EXPECTED_TABLE = {
    "P1-S1": ([150.5], 150.5, [[], [], [150.5]]),
    "P1-S2": ([150.5], 301.0, [None, [], [150.5]]),
    "P1-S3": ([-150.5], 150.5, [None, [], [-150.5]]),
    "P2-S1": ([], None, [[]]),
    "P2-S2": ([195.0], 195.0, [[195.0]]),
    "P2-S3": ([], 195.0, [[]]),
    "P2-S4": ([], None, [[]]),
    "P2-S5": ([], None, [[]]),
    "P2-S6": ([], None, [[]]),
    "P2-S7": ([], None, [[]]),
    "P2-S8": ([], None, [None]),
    "P3-S1": ([20.0], 20.0, [[], [], [], [20.0]]),
    "P3-S2": ([20.0], 40.0, [None, [], [], [20.0]]),
    "P3-S3": ([20.0], 60.0, [None, [], [], [20.0]]),
    "P3-S4": ([20.0], 80.0, [None, [], [], [], [20.0]]),
    "P3-S5": ([0.0], 80.0, [None, [], [0.0]]),
    "P4-S1": ([20.0], 20.0, [[], None, [], [20.0]]),
    "P4-S2": ([20.0, 150.5], 190.5,
              [[], None, [], [20.0], None, None, [150.5]]),
    "P4-S3": ([150.5], 341.0,
              [None, None, [], None, None, None, [150.5]]),
    "P5-S1": ([], None, [[], None, []]),
    "P5-S2": ([150.5], 150.5, [[], [150.5], None]),
    "P5-S3": ([], None, [[], []]),
    "P5-S4": ([], None, []),
}

FIXTURES_V12 = (Path(__file__).resolve().parents[5] / "your_files" /
                "CONTROLLED-PAPER-TESTING-FIXTURES-v1.2.md")


def test_real_document_regression_four_item_round():
    assert FIXTURES_V12.exists(), f"frozen fixtures not found: {FIXTURES_V12}"
    spec = fx.parse_fixtures(FIXTURES_V12.read_text(encoding="utf-8"))
    seen = {}
    p2s8_ops = None
    for pack_no in sorted(spec.packs):
        for step in spec.packs[pack_no].steps:
            seen[step.step_id] = (
                step.realized,
                step.cumulative_after,
                [op.close_exp.realized if op.close_exp is not None
                 else None for op in step.ops],
            )
            if step.step_id == "P2-S8":
                p2s8_ops = step.ops
    assert len(seen) == 23
    assert seen == EXPECTED_TABLE
    # The round's single intended extraction change:
    assert len(p2s8_ops) == 1
    assert p2s8_ops[0].signal_id == "CT-FX-P2-S1"
    assert p2s8_ops[0].present_exp.outcome == "DUPLICATE"
    assert p2s8_ops[0].present_exp.reason == "DUPLICATE"


# ---------------------------------------------------------------------------
# Items 3 & 4 — runner corrections, exercised end-to-end on scratch
# packs (helpers mirror test_controlled_testing_runner.py).
# ---------------------------------------------------------------------------

SCRATCH_PROTOCOL = """# Controlled Paper-Testing Protocol — SCRATCH v0.1

## 7.5 The banner

> CONTROLLED PAPER TEST — SIMULATED TIME — NO LIVE ORDERS

End of scratch protocol.
"""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _run_scratch_pack(tmp_path: Path, fixtures_text: str):
    proto = tmp_path / "protocol.md"
    fixt = tmp_path / "fixtures.md"
    proto.write_text(SCRATCH_PROTOCOL, encoding="utf-8")
    fixt.write_text(fixtures_text, encoding="utf-8")
    cfg = ctr.RunnerConfig(
        protocol_path=str(proto), fixtures_path=str(fixt),
        protocol_sha256=_sha(SCRATCH_PROTOCOL),
        fixtures_sha256=_sha(fixtures_text),
        output_root=str(tmp_path / "out"))
    result = ctr.SessionRunner(cfg).run_pack(9)
    return result, Path(cfg.output_root)


# --- Item 3: restart state continuity, both directions -----------

SCRATCH_FIXTURES_RESTART = SCRATCH_HEAD + """**P9-S1 — LONG to target.**
Record: `signal_id "CT-P9-S1"` · `STRATEGY_B` / `"MQU-SB-001 v1.0"` · `data_timestamp 2026-11-23T15:05:00-05:00` · classification LONG / `"qualified"` · market_state: price 20000.00, range_high 20075.25, range_low 19920.00, vwap {19980.00, `"price above VWAP"`}, bias_5m `"aligned"` · risk: proposed_entry 20000.00, structural_stop 19924.75, stop_distance_points 75.25.
Supplied prices: 20040.00 @ `2026-11-23T15:12:00-05:00`; 20075.25 @ `2026-11-23T15:20:00-05:00`.
Expected closure: bracket take-profit at 20075.25; realized (20075.25 − 20000.00) × $2.00 = **+$150.50**; cumulative **+$150.50**.

**P9-S2 — presentation after an in-session restart (resumed).**
**Restart.** Before the re-presentation, `reset_cooldown()` is applied.
Record: `signal_id "CT-P9-S2"` · `STRATEGY_B` / `"MQU-SB-001 v1.0"` · `data_timestamp 2026-11-23T15:30:00-05:00` · classification LONG / `"qualified"` · market_state: price 20100.00, range_high 20175.25, range_low 20020.00, vwap {20080.00, `"price above VWAP"`}, bias_5m `"aligned"` · risk: proposed_entry 20100.00, structural_stop 20024.75, stop_distance_points 75.25.
Supplied prices: 20140.00 @ `2026-11-23T15:37:00-05:00`; 20175.25 @ `2026-11-23T15:45:00-05:00`.
Expected closure: bracket take-profit at 20175.25; realized (20175.25 − 20100.00) × $2.00 = **+$150.50**; cumulative **+$301.00**.

**P9-S3 — presentation after an in-session restart (paused).**
First, `set_automation_paused(True)` is applied. **Restart.**
Record: `signal_id "CT-P9-S3"` · `STRATEGY_B` / `"MQU-SB-001 v1.0"` · `data_timestamp 2026-11-23T15:50:00-05:00` · classification LONG / `"qualified"` · market_state: price 20200.00, range_high 20275.25, range_low 20195.00, vwap {20180.00, `"price above VWAP"`}, bias_5m `"aligned"` · risk: proposed_entry 20200.00, structural_stop 20124.75, stop_distance_points 75.25.
Expected: rejection reason `AUTOMATION_PAUSED`; cumulative unchanged (+$301.00).
"""


def test_restart_reapplies_segment_paused_state_both_directions(
        tmp_path):
    # The P4 shape: a presentation made to a bridge an earlier
    # restart constructed must meet the segment's operator state,
    # not the constructed bridge's pristine paused default. S2's
    # presentation executes only if the resumed state is carried
    # across the restart; S3's draws AUTOMATION_PAUSED with the
    # paused state deliberately carried (not vacuously, as before
    # the correction — the re-application is in the action log).
    result, out_root = _run_scratch_pack(tmp_path,
                                         SCRATCH_FIXTURES_RESTART)
    assert result.verdict == "PASS", result.discrepancies
    session_dir = Path(result.session_dir)
    log = (session_dir / "action-log.md").read_text(encoding="utf-8")
    assert "operator paused state re-applied: False" in log
    assert "operator paused state re-applied: True" in log
    import json
    export = json.loads((session_dir / "journal-export.json")
                        .read_text(encoding="utf-8"))
    rows = {r["signal_id"]: r
            for r in export["segments"]["A"]["executions"]}
    assert rows["CT-P9-S2"]["status"] == "CLOSED"
    assert rows["CT-P9-S2"]["exit_entry"]["exit_reason"] == \
        "TAKE_PROFIT"
    assert rows["CT-P9-S3"]["status"] == "REJECTED"
    assert rows["CT-P9-S3"]["reason"] == "AUTOMATION_PAUSED"
    snaps = session_dir / "snapshots"
    s2_restart = next(snaps.glob("A-P9-S2-op*-restart.json"))
    s3_restart = next(snaps.glob("A-P9-S3-op*-restart.json"))
    assert json.loads(s2_restart.read_text(encoding="utf-8"))[
        "payload"]["risk"]["automation_paused"] is False
    assert json.loads(s3_restart.read_text(encoding="utf-8"))[
        "payload"]["risk"]["automation_paused"] is True


# --- Item 4: the verdict derives from the final list -------------

@pytest.fixture()
def engine_state_guard(tmp_path):
    """Restore the shared engine module state after a mirror
    session. A PaperBridge snapshots the engine's operator state
    at construction and close() restores that snapshot; the
    runner closes a crashed bridge before the live one, so a
    mirror session's last close restores the state its final
    bridge found — engine holding the orphan position — into the
    shared module. Left in place, the NEXT session's first
    construction would (correctly, by Item D's design) detect
    that position against its own fresh journal at Step 0. The
    suites that construct bridges directly avoid this by closing
    the pre-crash bridge last; a runner session's close order is
    fixed, so the test restores the snapshot itself — the same
    restore close() performs, applied at the test boundary."""
    probe = pb.PaperBridge(
        db_path=str(tmp_path / "probe.db"),
        signal_store_path=str(tmp_path / "probe-signals.db"),
        test_execution_authorization=True)
    srv = probe.server
    saved = copy.deepcopy(srv._operator_state)
    probe.close()
    yield
    srv._operator_state.clear()
    srv._operator_state.update(copy.deepcopy(saved))

SCRATCH_FIXTURES_MIRROR = SCRATCH_HEAD + """**P9-S1 — entry-mirror interruption, detected and blocked.**
Record: `signal_id "CT-P9-S1"` · `STRATEGY_B` / `"MQU-SB-001 v1.0"` · `data_timestamp 2026-11-23T15:30:00-05:00` · LONG / `"qualified"` · entry 20000.00, stop 19924.75, range 19920.00 / 20075.25, vwap {19980.00, `"price above VWAP"`}, bias_5m `"aligned"` · planned risk $155.50. Injection: mirror interrupted at the execution-row save (the final-review Item D seam). **Restart.** Expected: startup consistency check journals **`ENGINE_BRIDGE_INCONSISTENCY`** with the divergence list; status `automated_entries: "BLOCKED — INCONSISTENCY UNRESOLVED"` with the `risk.consistency_block` detail; the orphan is neither rehydrated nor double-executed. Present record `signal_id "CT-P9-S1B"` · `STRATEGY_B` / `"MQU-SB-001 v1.0"` · `data_timestamp 2026-11-23T15:35:00-05:00` · LONG / `"qualified"` · entry 20100.00, stop 20024.75, range 20095.00 / 20175.25, vwap {20080.00, `"price above VWAP"`}, bias_5m `"aligned"`. Expected: rejection reason **`ENGINE_BRIDGE_INCONSISTENCY`**. (Gate order, `paper_bridge.py` chain step 4: the consistency block is checked **before** the automation-paused gate — and the segment's Step R resume has run in any case, so the expected reason is unambiguous.) The block does not lift inside the session.
"""

SCRATCH_FIXTURES_MIRROR_ABORT = SCRATCH_FIXTURES_MIRROR + """
**P9-S2 — inputs not frozen here.**
This step's malformed-pipeline inputs are not stated anywhere in this document.
"""


def test_reconciliation_only_discrepancies_fail_the_session(
        tmp_path, engine_state_guard):
    # The CT-5-0001 construction: every step-phase check passes,
    # and the session's only discrepancies arise inside
    # reconciliation (the injected orphan's untraced EXECUTION
    # entry and the 1 != 0 count). Before the correction the
    # verdict was derived before reconciliation ran, so these
    # could never fail a session and verdict.md denied them.
    # Now: verdict FAIL, and verdict.md, the worksheet and the
    # register all read the same final list of 2.
    result, out_root = _run_scratch_pack(tmp_path,
                                         SCRATCH_FIXTURES_MIRROR)
    assert result.verdict == "FAIL"
    assert len(result.discrepancies) == 2
    assert any("not traceable" in d for d in result.discrepancies)
    assert any("!= booked execution rows" in d
               for d in result.discrepancies)
    session_dir = Path(result.session_dir)
    verdict = (session_dir / "verdict.md").read_text(encoding="utf-8")
    assert "**FAIL**" in verdict
    assert "no discrepancies" not in verdict
    for d in result.discrepancies:
        assert d in verdict
    worksheet = (session_dir / "reconciliation.md").read_text(
        encoding="utf-8")
    assert "Discrepancies: 2" in worksheet
    register = (out_root / "register.md").read_text(encoding="utf-8")
    assert "verdict FAIL" in register
    assert "discrepancies 2" in register


def test_stop_condition_still_dominates_the_verdict(
        tmp_path, engine_state_guard):
    # ABORTED dominance is preserved: the same reconciliation
    # discrepancies are present, but the un-frozen step's stop
    # condition decides the verdict — and verdict.md now lists
    # the discrepancies alongside it instead of denying them.
    result, out_root = _run_scratch_pack(
        tmp_path, SCRATCH_FIXTURES_MIRROR_ABORT)
    assert result.verdict == "ABORTED"
    assert result.aborted_reason is not None
    assert "P9-S2" in result.aborted_reason
    assert len(result.discrepancies) == 2
    session_dir = Path(result.session_dir)
    verdict = (session_dir / "verdict.md").read_text(encoding="utf-8")
    assert "**ABORTED**" in verdict
    assert "no discrepancies" not in verdict
    for d in result.discrepancies:
        assert d in verdict
    register = (out_root / "register.md").read_text(encoding="utf-8")
    assert "verdict ABORTED" in register
    assert "discrepancies 2" in register
