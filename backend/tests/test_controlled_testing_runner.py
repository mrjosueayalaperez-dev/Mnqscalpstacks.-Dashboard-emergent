"""Tests for the controlled-testing session runner
(``controlled_testing/runner.py`` + ``controlled_testing/fixtures.py``).

Every test runs against SCRATCH fixture/protocol documents written
into a temp directory in the frozen documents' own grammar — never
the frozen files, never a real pack, never a real session. The
scratch mini-pack (Pack 9) has three steps: one execution closed by
a bracket take-profit, one risk-cap rejection, and one scheduled
time exit.
"""

import hashlib
import json
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")

from controlled_testing import fixtures as fx  # noqa: E402
from controlled_testing import runner as ctr  # noqa: E402


SCRATCH_PROTOCOL = """# Controlled Paper-Testing Protocol — SCRATCH v0.1

## 7.5 The banner

> CONTROLLED PAPER TEST — SIMULATED TIME — NO LIVE ORDERS

End of scratch protocol.
"""

SCRATCH_FIXTURES = """# Controlled Paper-Testing Fixtures — FIXTURE SPECIFICATION v0.1 (SCRATCH)

## F.0 Constants and conventions

| Constant | Value |
|---|---|
| B paper risk cap | $369.00 |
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

## F.9 Pack 9 — SCRATCH MINI-PACK

**P9-S1 — LONG to target.**
Record: `signal_id "CT-P9-S1"` · `STRATEGY_B` / `"MQU-SB-001 v1.0"` · `data_timestamp 2026-11-23T15:05:00-05:00` · classification LONG / `"qualified"` · market_state: price 20000.00, range_high 20075.25, range_low 19920.00, vwap {19980.00, `"price above VWAP"`}, bias_5m `"aligned"` · risk: proposed_entry 20000.00, structural_stop 19924.75, stop_distance_points 75.25.
Arithmetic: stop 75.25 pts = **301 ticks** → planned risk 301 × $0.50 + $4.00 + $1.00 = **$155.50 ≤ $369.00**, within cap. Target = range_high 20075.25 (301 ticks).
Supplied prices: 20040.00 @ `2026-11-23T15:12:00-05:00`; 20075.25 @ `2026-11-23T15:20:00-05:00`.
Expected closure: bracket take-profit at 20075.25; realized (20075.25 − 20000.00) × $2.00 = **+$150.50**; cumulative **+$150.50**.

**P9-S2 — risk-cap rejection.**
Before this step, `reset_cooldown()` is applied.
Record: `signal_id "CT-P9-S2"` · `STRATEGY_B` / `"MQU-SB-001 v1.0"` · `data_timestamp 2026-11-23T15:30:00-05:00` · classification LONG / `"qualified"` · market_state: price 20100.00, range_high 20175.25, range_low 20020.00, vwap {20080.00, `"price above VWAP"`}, bias_5m `"aligned"` · risk: proposed_entry 20100.00, structural_stop 19917.75, stop_distance_points 182.25.
Expected: rejection reason `RISK_CAP_EXCEEDED`; the planned-risk breakdown is stop_ticks 729, stop_dollars 364.50, est_fees 4.00, est_slippage 1.00, total 369.50, cap_dollars 369.00, within_cap: false; cumulative unchanged (+$150.50).

**P9-S3 — scheduled time exit.**
Before this step, `reset_cooldown()` is applied.
Record: `signal_id "CT-P9-S3"` · `STRATEGY_B` / `"MQU-SB-001 v1.0"` · `data_timestamp 2026-11-23T15:40:00-05:00` · classification LONG / `"qualified"` · market_state: price 20200.00, range_high 20275.25, range_low 20195.00, vwap {20180.00, `"price above VWAP"`}, bias_5m `"aligned"` · risk: proposed_entry 20200.00, structural_stop 20124.75, stop_distance_points 75.25.
Supplied prices: 20210.00 @ `2026-11-23T15:55:00-05:00`.
Scheduler tick: `tick_time_exit(2026-11-23T16:00:00-05:00)`.
Expected closure: exit reason `TIME_EXIT`; mechanism: "SCHEDULED"; price_age_seconds: 300.0; price_basis: "SUPPLIED_TAPE"; staleness_threshold: "NOT_SET"; realized **+$20.00**; cumulative **+$170.50**.
"""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write_docs(tmp_path: Path, fixtures_text: str = SCRATCH_FIXTURES,
                protocol_text: str = SCRATCH_PROTOCOL):
    proto = tmp_path / "protocol.md"
    fixt = tmp_path / "fixtures.md"
    proto.write_text(protocol_text, encoding="utf-8")
    fixt.write_text(fixtures_text, encoding="utf-8")
    return proto, fixt


def _config(tmp_path: Path, proto: Path, fixt: Path, **overrides):
    cfg = ctr.RunnerConfig(
        protocol_path=str(proto), fixtures_path=str(fixt),
        protocol_sha256=_sha(proto.read_text(encoding="utf-8")),
        fixtures_sha256=_sha(fixt.read_text(encoding="utf-8")),
        output_root=str(tmp_path / "out"))
    for key, value in overrides.items():
        setattr(cfg, key, value)
    return cfg


def _run_mini_pack(tmp_path: Path, fixtures_text: str = SCRATCH_FIXTURES):
    proto, fixt = _write_docs(tmp_path, fixtures_text)
    cfg = _config(tmp_path, proto, fixt)
    result = ctr.SessionRunner(cfg).run_pack(9)
    return result, Path(cfg.output_root), proto, fixt


# ---------------------------------------------------------------------------
# Parser coverage on the scratch document (the frozen grammar)
# ---------------------------------------------------------------------------


def test_parser_reads_scratch_fixtures():
    spec = fx.parse_fixtures(SCRATCH_FIXTURES)
    assert spec.version == "0.1"
    assert spec.session_date_iso == "2026-11-23"
    assert spec.profile == {"risk_cap_dollars": 369.0,
                            "est_fees_round_trip_dollars": 4.0,
                            "est_slippage_dollars": 1.0}
    pack = spec.packs[9]
    assert [s.step_id for s in pack.steps] == ["P9-S1", "P9-S2", "P9-S3"]
    rec = pack.records["CT-P9-S1"]
    assert rec.strategy_id == "STRATEGY_B"
    assert rec.strategy_version == "MQU-SB-001 v1.0"
    assert rec.direction == "LONG"
    assert rec.qualification_status == "qualified"
    assert rec.proposed_entry == 20000.00
    assert rec.structural_stop == 19924.75
    assert rec.range_high == 20075.25 and rec.range_low == 19920.00
    record = rec.assemble(spec.skeleton)
    assert record["source_event_id"] == "CT-P9-S1-EVT"
    assert record["idempotency_key"] == "CT-P9-S1-IDEM"
    assert record["received_timestamp"] == "2026-11-23T15:05:30-05:00"
    assert record["session"] == "RTH"
    s1, s2, s3 = pack.steps
    assert [op.kind for op in s1.ops] == ["PRESENT", "PRICE", "PRICE"]
    assert [op.kind for op in s2.ops] == ["COOLDOWN_RESET", "PRESENT"]
    assert [op.kind for op in s3.ops] == [
        "COOLDOWN_RESET", "PRESENT", "PRICE", "TICK"]
    assert s2.ops[1].present_exp.reason == "RISK_CAP_EXCEEDED"
    assert s2.ops[1].present_exp.planned_breakdown["total"] == 369.50
    assert s3.ops[-1].close_exp.exit_reason == "TIME_EXIT"
    assert s3.ops[-1].close_exp.price_age_seconds == 300.0
    assert s1.cumulative_after == 150.50
    assert s2.cumulative_after == 150.50
    assert s3.cumulative_after == 170.50


def test_protocol_extracts_from_scratch_protocol():
    extracts = fx.parse_protocol_extracts(SCRATCH_PROTOCOL)
    assert extracts["banner"] == \
        "CONTROLLED PAPER TEST — SIMULATED TIME — NO LIVE ORDERS"


# ---------------------------------------------------------------------------
# Hash gate (design section 4.1)
# ---------------------------------------------------------------------------


def test_hash_gate_aborts_before_any_provisioning(tmp_path, monkeypatch):
    import paper_bridge as pb_module

    constructions = []
    real_bridge = pb_module.PaperBridge

    class CountingBridge(real_bridge):
        def __init__(self, *a, **kw):
            constructions.append(1)
            super().__init__(*a, **kw)

    monkeypatch.setattr(pb_module, "PaperBridge", CountingBridge)
    proto, fixt = _write_docs(tmp_path)
    cfg = _config(tmp_path, proto, fixt,
                  fixtures_sha256="0" * 64)
    with pytest.raises(ctr.HashGateError):
        ctr.SessionRunner(cfg).run_pack(9)
    assert constructions == []
    out = Path(cfg.output_root)
    assert not (out / "sessions").exists()
    assert not (out / "register.md").exists()

    cfg2 = _config(tmp_path, proto, fixt, protocol_sha256="f" * 64)
    with pytest.raises(ctr.HashGateError):
        ctr.SessionRunner(cfg2).run_pack(9)
    assert constructions == []
    assert not (out / "sessions").exists()


# ---------------------------------------------------------------------------
# Mini-pack lifecycle: Step 0 / Step R sequencing + end-to-end PASS
# ---------------------------------------------------------------------------


def test_step0_and_stepR_sequencing(tmp_path):
    result, out_root, _p, _f = _run_mini_pack(tmp_path)
    session_dir = Path(result.session_dir)
    log = (session_dir / "action-log.md").read_text(encoding="utf-8")
    assert log.index("Step 0:") < log.index("Step R:")
    step0 = json.loads((session_dir / "snapshots" / "A-step0.json")
                       .read_text(encoding="utf-8"))
    assert step0["payload"]["risk"]["automation_paused"] is True
    assert step0["payload"]["paper"]["position"]["side"] is None
    assert step0["payload"]["analyst"]["provider_status"] == \
        "NOT_CONNECTED"
    step_r = json.loads((session_dir / "snapshots" / "A-stepR.json")
                        .read_text(encoding="utf-8"))
    assert step_r["payload"]["risk"]["automation_paused"] is False
    header = (session_dir / "header.md").read_text(encoding="utf-8")
    assert "Gate 2A configuration assertion" in header
    assert "CONFIRMED" in header
    assert "WALL-CLOCK RECORDING METADATA" in header


def test_mini_pack_end_to_end_pass(tmp_path):
    result, out_root, _p, _f = _run_mini_pack(tmp_path)
    assert result.verdict == "PASS", result.discrepancies
    assert result.session_id == "CT-9-0001"
    session_dir = Path(result.session_dir)
    verdict = (session_dir / "verdict.md").read_text(encoding="utf-8")
    assert "no discrepancies" in verdict
    for name in ("header.md", "action-log.md", "journal-export.json",
                 "tape-export.json", "reconciliation.md",
                 "verdict.md"):
        assert (session_dir / name).exists(), name
    export = json.loads((session_dir / "journal-export.json")
                        .read_text(encoding="utf-8"))
    assert export["label"] == "WALL-CLOCK RECORDING METADATA"
    rows = {r["signal_id"]: r
            for r in export["segments"]["A"]["executions"]}
    assert rows["CT-P9-S1"]["status"] == "CLOSED"
    assert rows["CT-P9-S1"]["exit_entry"]["exit_reason"] == \
        "TAKE_PROFIT"
    assert rows["CT-P9-S1"]["exit_entry"]["exit_pnl"] == 150.50
    assert rows["CT-P9-S2"]["status"] == "REJECTED"
    assert rows["CT-P9-S2"]["reason"] == "RISK_CAP_EXCEEDED"
    assert rows["CT-P9-S3"]["status"] == "CLOSED"
    assert rows["CT-P9-S3"]["exit_entry"]["exit_reason"] == "TIME_EXIT"
    worksheet = (session_dir / "reconciliation.md").read_text(
        encoding="utf-8")
    assert "+170.50" in worksheet
    register = (out_root / "register.md").read_text(encoding="utf-8")
    assert "CT-9-0001" in register and "verdict PASS" in register


# ---------------------------------------------------------------------------
# FAIL on a corrupted expectation (the reconciliation is real)
# ---------------------------------------------------------------------------


def test_corrupted_expectation_produces_fail(tmp_path):
    corrupted = SCRATCH_FIXTURES.replace(
        "realized (20075.25 − 20000.00) × $2.00 = **+$150.50**",
        "realized (20075.25 − 20000.00) × $2.00 = **+$999.00**")
    assert corrupted != SCRATCH_FIXTURES
    result, _out, _p, _f = _run_mini_pack(tmp_path, corrupted)
    assert result.verdict == "FAIL"
    assert result.discrepancies
    verdict = Path(result.session_dir, "verdict.md").read_text(
        encoding="utf-8")
    assert "999" in verdict and "150.5" in verdict


# ---------------------------------------------------------------------------
# Integrity proofs
# ---------------------------------------------------------------------------


def test_run_leaves_fixture_and_protocol_hashes_unchanged(tmp_path):
    proto, fixt = _write_docs(tmp_path)
    before = (_sha(proto.read_text(encoding="utf-8")),
              _sha(fixt.read_text(encoding="utf-8")))
    cfg = _config(tmp_path, proto, fixt)
    result = ctr.SessionRunner(cfg).run_pack(9)
    assert result.verdict == "PASS", result.discrepancies
    after = (_sha(proto.read_text(encoding="utf-8")),
             _sha(fixt.read_text(encoding="utf-8")))
    assert before == after


def test_runner_source_has_no_safety_state_writes():
    src = Path(ctr.__file__).read_text(encoding="utf-8")
    # No assignment to the engine's safety state anywhere.
    for field_name in ("daily_pnl", "max_daily_loss",
                       "max_daily_trades"):
        assert not re.search(field_name + r"\s*=[^=]", src), field_name
        assert not re.search(field_name + r"\"\]\s*=[^=]", src), \
            field_name
    # The only _operator_state write in the runner's code is the
    # disclosed cooldown fixture control, verbatim. (The module
    # docstring also names the expression in prose; code lines are
    # identified by their statement shape.)
    writes = [ln.strip() for ln in src.splitlines()
              if ln.strip().startswith("bridge.server._operator_state[")]
    assert writes == [
        'bridge.server._operator_state["last_order_at"] = 0.0']
    fixtures_src = Path(fx.__file__).read_text(encoding="utf-8")
    assert "_operator_state" not in fixtures_src


def test_engine_safety_fields_untouched_at_runtime(tmp_path):
    result, _out, _p, _f = _run_mini_pack(tmp_path)
    assert result.verdict == "PASS", result.discrepancies
    session_dir = Path(result.session_dir)
    snapshots = sorted((session_dir / "snapshots").glob("*.json"))
    assert snapshots
    for snap_path in snapshots:
        payload = json.loads(snap_path.read_text(
            encoding="utf-8"))["payload"]
        assert payload["risk"]["max_daily_loss"] == -100.0
        assert payload["risk"]["max_daily_trades"] == 20
    export = json.loads((session_dir / "journal-export.json")
                        .read_text(encoding="utf-8"))
    journal = export["segments"]["A"]["journal"]
    exit_sum = round(sum(
        e["entry"].get("exit_pnl") or 0.0 for e in journal
        if e["entry"].get("exit_pnl") is not None
        and str(e["entry"].get("action", "")).startswith("EXIT")), 2)
    envelopes = [json.loads(p.read_text(encoding="utf-8"))
                 for p in snapshots]
    final = max(envelopes, key=lambda e: e["simulated_time"])
    assert final["payload"]["risk"]["daily_pnl"] == exit_sum == 170.50
