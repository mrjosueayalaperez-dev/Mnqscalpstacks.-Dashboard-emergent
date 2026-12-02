"""Session runner for the Controlled Paper-Testing Protocol v1.2.

Implements the design in
``~/workspace/phase2/docs/SESSION-HARNESS-DESIGN-2026-11-21.md``
(section references below are to that note and to the protocol):

* **HashGate** (design section 4.1) — before anything is
  provisioned, the SHA-256 of the supplied protocol and fixture
  files must equal the values in the runner's configuration. A
  mismatch aborts with NO session directory, NO register line, and
  ZERO bridge constructions: the run never became a session.
* **FixtureLoader** — step tables are parsed from the fingerprinted
  fixture document itself at run time (``fixtures.py``); the runner
  holds no copy of any fixture value or expectation.
* **SessionProvisioner** — allocates the session ID from the
  register (``CT-<pack>-<seq>``, never reused), creates the session
  directory and its fresh journal/signal databases. A fresh segment
  (Fixtures F.5) is a new pair of databases in a subdirectory.
* **StepExecutor** — performs the design section 3 mapping: Step 0
  and Step R through the real seams, then each step's parsed
  operations in order, capturing every return value, status
  snapshot, and journal delta as it goes.
* **EvidenceAssembler** — writes the protocol section 7.2 evidence
  pack incrementally (header, action log, snapshots as steps
  complete; journal/tape exports, verdict, and worksheet at the
  end). The discrepancy record and the verdict are flushed BEFORE
  the reconciliation worksheet (design section 5, rule 3).
* **Reconciler** — the section 5.1 trace, the money reconciliation,
  and the journal-vs-status count comparison. The verdict is
  derived mechanically: PASS requires a completed trace, zero
  discrepancies, and the explicit "no discrepancies" statement;
  any untraced or mismatched item is a FAIL; a protocol section 9
  stop condition is an ABORTED with the condition named.

Integrity rules (design section 5), structural in this code:

* The runner opens the protocol/fixtures files read-only and has
  no write path to them.
* The runner's only state-touching operations are the ones the
  protocol and fixtures themselves disclose: resume/pause
  (``set_automation_paused``), COOLDOWN-RESET
  (``_operator_state["last_order_at"] = 0.0`` — the acceptance
  suite's own fixture state control, applied only where the
  fixtures name it and logged at every use), INJECT-TAPE-CLEAR
  (Pack 3 Step 4), INJECT-MIRROR-CRASH (Pack 5 Step 1), and the
  P5-S4 status construction (Fixtures v1.3 section 2.3: a
  temporary ``_signal_store_path`` override on the segment's
  existing bridge instance, restored in a ``finally`` block,
  with the six frozen before-and-after assertions evaluated
  around it). There
  is NO code path here that writes ``daily_pnl``,
  ``max_daily_loss``, ``max_daily_trades``, or any other engine
  safety state; the daily-loss gate is part of the system under
  test and is never reset, raised, or bypassed.
* SIMULATED TIME enters only through the fixture seams (record
  timestamps, price stamps, tick instants, restart instants) via
  the session clock; WALL-CLOCK RECORDING METADATA (the runner's
  own physical instants, the journal's ``_now_iso()`` stamps) is
  captured and labeled, never used as scenario time.

This build does NOT activate the protocol and authorizes no
session. It starts no server process and makes no network call.
"""

import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, time as dt_time, timezone
from pathlib import Path
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controlled_testing import fixtures as fx  # noqa: E402

ET = ZoneInfo("America/New_York")
BANNER_LABEL = "WALL-CLOCK RECORDING METADATA"


# ---------------------------------------------------------------------------
# Configuration and pre-flight
# ---------------------------------------------------------------------------


@dataclass
class RunnerConfig:
    protocol_path: str
    fixtures_path: str
    protocol_sha256: str
    fixtures_sha256: str
    output_root: str
    dashboard_tip: Optional[str] = None
    command_tip: Optional[str] = None
    analyst_sha256: Optional[str] = None


class HashGateError(Exception):
    """A supplied document's fingerprint differs from the
    configuration. Raised before any provisioning (design 4.1)."""


class PreflightError(Exception):
    """A supplied document cannot be parsed into what the runner
    needs. Raised before any provisioning: fail closed."""


class UnsupportedStep(Exception):
    """A frozen step yields no executable operations from the
    fixture document (its inputs are not frozen there). The
    session stops; the reason is recorded verbatim."""


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_backend():
    """Import the shipped backend modules the suites import, under
    the acceptance suite's offline pattern (a placeholder MONGO_URL
    set before server is first imported; never contacted)."""
    os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")
    import paper_bridge as pb
    from signal_contract import SignalValidationError
    from signal_pipeline import SignalPipeline, SignalStore
    return pb, SignalStore, SignalPipeline, SignalValidationError


#: The panel suite's Node driver for the shipped Batch 1 status
#: validator (``tests/test_paper_bridge_panel.py``), reused verbatim
#: in shape: the runner requires the shipped
#: ``paperBridgeStatusValidation.js`` and maps each case payload to
#: its classification and violated rules.
_NODE_DRIVER = """
const fs = require("fs");
const { validatePaperBridgeStatus } = require(process.argv[2]);
const cases = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const out = cases.map((c) => {
  const v = validatePaperBridgeStatus(c.payload);
  return { name: c.name, classification: v.classification,
           rules: v.violations.map((x) => x.rule) };
});
console.log(JSON.stringify(out));
"""


# ---------------------------------------------------------------------------
# Session clock — SIMULATED TIME only
# ---------------------------------------------------------------------------


class SessionClock:
    """The session's injectable clock. Starts at 09:30 ET on the
    declared simulated session date and advances only to instants
    the runner injects from the fixtures (record timestamps,
    supplied-price stamps, tick instants, restart instants)."""

    def __init__(self, session_date_iso: str):
        d = datetime.fromisoformat(session_date_iso).date()
        self._now = datetime.combine(d, dt_time(9, 30), tzinfo=ET)

    def now_fn(self) -> datetime:
        return self._now

    def set(self, instant: datetime) -> None:
        if instant is not None:
            self._now = instant

    def iso(self) -> str:
        return self._now.isoformat()


# ---------------------------------------------------------------------------
# Evidence assembly (protocol section 7.2, mapped to files)
# ---------------------------------------------------------------------------


class EvidenceAssembler:
    def __init__(self, session_dir: Path):
        self.dir = session_dir
        (session_dir / "snapshots").mkdir(parents=True, exist_ok=True)
        self._log_path = session_dir / "action-log.md"
        self._log_path.write_text(
            "# Session action log\n\nAppended per action as the "
            "session runs; never reconstructed after the fact.\n",
            encoding="utf-8")

    def append_action_log(self, text: str) -> None:
        with open(self._log_path, "a", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())

    def write_header(self, text: str) -> None:
        (self.dir / "header.md").write_text(text, encoding="utf-8")

    def append_header(self, text: str) -> None:
        with open(self.dir / "header.md", "a", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())

    def save_snapshot(self, name: str, envelope: dict) -> str:
        rel = f"snapshots/{name}.json"
        (self.dir / rel).write_text(
            json.dumps(envelope, indent=2, default=str), encoding="utf-8")
        return rel

    def write_json(self, name: str, payload) -> None:
        (self.dir / name).write_text(
            json.dumps(payload, indent=2, default=str), encoding="utf-8")

    def write_text(self, name: str, text: str) -> None:
        (self.dir / name).write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# Observations
# ---------------------------------------------------------------------------


@dataclass
class OpObservation:
    step_id: str
    op_index: int
    kind: str
    detail: str = ""
    result_status: Optional[str] = None
    result_reason: Optional[str] = None
    disposition: Optional[str] = None
    risk_outcome: Optional[str] = None
    planned_risk: Optional[dict] = None
    exit_entry: Optional[dict] = None
    raised: Optional[str] = None
    journal_slice: List[dict] = field(default_factory=list)
    snapshot_rel: Optional[str] = None


@dataclass
class SessionResult:
    session_id: Optional[str]
    pack_no: int
    verdict: str                       # PASS | FAIL | ABORTED
    discrepancies: List[str] = field(default_factory=list)
    session_dir: Optional[str] = None
    aborted_reason: Optional[str] = None


def _fmt_money(v: float) -> str:
    return f"{v:+.2f}"


# ---------------------------------------------------------------------------
# The runner
# ---------------------------------------------------------------------------


#: Pre-registered expected injected artifacts — D2 Option C, ADOPTED
#: by the founder Nov 28, 2026 (protocol amendment note D2, with §6
#: applying literally: all packs' consecutive counts restarted at
#: adoption). Origin: Pack 5 completion proposal, Nov 21, 2026,
#: section 3.4. Zelator's source-and-test inspection of this
#: implementation remains open as a verification step. Keyed by
#: (pack_no, segment label). For a registered
#: construction, the reconciliation EXPECTATION is the frozen signature
#: below — not the generic count-equality rule: the reconciler compares
#: the observed signature element by element, an exact match is
#: reconciled and displayed under "Expected injected artifacts", and
#: ANY deviation is a discrepancy, exactly as before. The fail rule is
#: unchanged; the expectation is what is pre-registered. Prospective
#: only: this table is never applied to a session that already ran.
EXPECTED_INJECTED_ORPHANS = {
    (5, "A"): {
        "signal_id": "CT-FX-P5-S1",
        "follow_on_signal_id": "CT-FX-P5-S1B",
        "follow_on_reason": "ENGINE_BRIDGE_INCONSISTENCY",
        "exec_journal": 1,
        "booked": 0,
    },
}


def _entry_signal_id(journal_item) -> Optional[str]:
    """The signal a journal item is attributed to: the entry's bridge
    attribution, falling back to the journal row's own signal_id."""
    return ((journal_item["entry"].get("bridge") or {}).get("signal_id")
            or journal_item.get("signal_id"))


class SessionRunner:
    def __init__(self, config: RunnerConfig):
        self.cfg = config
        self.pb = None                   # set in run_pack (post-gate)
        self.SignalStore = None
        self.SignalPipeline = None
        self.SignalValidationError = None
        self.clock: Optional[SessionClock] = None
        self.discrepancies: List[str] = []
        self.stop_reason: Optional[str] = None
        self.observations: List[OpObservation] = []
        self.trace_notes: List[str] = []
        self.expected_artifacts: List[str] = []

    # -- pre-flight ---------------------------------------------------

    def _preflight(self):
        """Hash gate first (design 4.1): any mismatch aborts before
        a session directory exists. Then parse — read-only — the
        protocol extracts and the fixture specification."""
        observed_protocol = _sha256_file(self.cfg.protocol_path)
        if observed_protocol != self.cfg.protocol_sha256:
            raise HashGateError(
                f"protocol SHA-256 mismatch: configured "
                f"{self.cfg.protocol_sha256}, observed "
                f"{observed_protocol}; aborted before provisioning")
        observed_fixtures = _sha256_file(self.cfg.fixtures_path)
        if observed_fixtures != self.cfg.fixtures_sha256:
            raise HashGateError(
                f"fixtures SHA-256 mismatch: configured "
                f"{self.cfg.fixtures_sha256}, observed "
                f"{observed_fixtures}; aborted before provisioning")
        with open(self.cfg.protocol_path, encoding="utf-8") as fh:
            protocol_text = fh.read()
        extracts = fx.parse_protocol_extracts(protocol_text)
        if not extracts.get("banner"):
            raise PreflightError(
                "the section 7.5 banner could not be extracted from "
                "the supplied protocol document")
        with open(self.cfg.fixtures_path, encoding="utf-8") as fh:
            fixtures_text = fh.read()
        try:
            spec = fx.parse_fixtures(fixtures_text)
        except fx.FixtureParseError as exc:
            raise PreflightError(str(exc))
        return spec, extracts

    # -- register -----------------------------------------------------

    def _register_path(self) -> Path:
        return Path(self.cfg.output_root) / "register.md"

    def _allocate_session_id(self, pack_no: int) -> str:
        reg = self._register_path()
        seq = 0
        if reg.exists():
            with open(reg, encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith(f"CT-{pack_no}-"):
                        seq += 1
        return f"CT-{pack_no}-{seq + 1:04d}"

    def _append_register(self, line: str) -> None:
        reg = self._register_path()
        reg.parent.mkdir(parents=True, exist_ok=True)
        with open(reg, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    # -- main entry ---------------------------------------------------

    def run_pack(self, pack_no: int) -> SessionResult:
        spec, extracts = self._preflight()
        if pack_no not in spec.packs:
            raise PreflightError(
                f"pack {pack_no} is not present in the fixture "
                f"specification (packs present: "
                f"{sorted(spec.packs)})")
        pack = spec.packs[pack_no]
        if pack_no == 5 and not extracts.get("j6_exclusion"):
            raise PreflightError(
                "the J6 exclusion could not be extracted from the "
                "supplied protocol document; a Pack 5 evidence pack "
                "must quote it verbatim")

        self.pb, self.SignalStore, self.SignalPipeline, \
            self.SignalValidationError = _load_backend()
        self.clock = SessionClock(spec.session_date_iso)

        session_id = self._allocate_session_id(pack_no)
        session_dir = Path(self.cfg.output_root) / "sessions" / session_id
        session_dir.mkdir(parents=True, exist_ok=False)
        ev = EvidenceAssembler(session_dir)
        run_started = datetime.now(timezone.utc)

        pack_section = self._pack_section_text(spec.raw_text, pack_no)
        pre_reg_hash = hashlib.sha256(
            pack_section.encode("utf-8")).hexdigest()
        ev.write_header(self._header_text(
            spec, extracts, pack_no, session_id, pre_reg_hash,
            run_started))

        segments = sorted({s.segment for s in pack.steps}) or [0]
        seg_state: Dict[int, dict] = {}
        try:
            for seg_idx in segments:
                self._run_segment(ev, spec, pack, seg_idx, session_dir,
                                  seg_state)
                if self.stop_reason:
                    break
        finally:
            for st in seg_state.values():
                for bridge in st.get("crash_stack", []):
                    try:
                        bridge.close()
                    except Exception:
                        pass
                if st.get("bridge") is not None:
                    try:
                        st["bridge"].close()
                    except Exception:
                        pass
                if st.get("store") is not None:
                    try:
                        st["store"].close()
                    except Exception:
                        pass

        # Exports are read from the session's own database files,
        # read-only, after the owning bridges are closed.
        journal_export, tape_export = {}, {}
        for seg_idx, st in seg_state.items():
            label = st["label"]
            journal_export[label] = self._read_journal(st["db_path"])
            tape_export[label] = self._read_tape(st["db_path"])
        ev.write_json("journal-export.json", {
            "label": BANNER_LABEL,
            "note": "journal ts fields are the bridge's _now_iso() "
                    "stamps, reproduced verbatim; they record when "
                    "entries were written during the run, never "
                    "scenario time",
            "segments": journal_export,
        })
        ev.write_json("tape-export.json", {"segments": tape_export})
        journal_sha = _sha256_file(str(session_dir / "journal-export.json"))

        # Reconciliation runs BEFORE the verdict is derived: it
        # appends its own discrepancies to the same list the
        # verdict derives from, so the verdict, verdict.md, the
        # worksheet, and the register line all read the final
        # list — a reconciliation-phase discrepancy must be able
        # to fail a session (protocol section 5.1). The files
        # keep their narrative order (verdict.md is still written
        # before reconciliation.md; design section 5, rule 3
        # governs the record's order of authorship, not a
        # requirement to verdict from an incomplete list).
        worksheet = self._reconcile(spec, pack, seg_state,
                                      journal_export, journal_sha)
        verdict = self._derive_verdict()
        ev.write_text("verdict.md", self._verdict_text(
            session_id, pack_no, verdict))
        ev.write_text("reconciliation.md", worksheet)
        run_ended = datetime.now(timezone.utc)
        ev.append_header(
            f"\n- Run ended ({BANNER_LABEL}): "
            f"{run_ended.isoformat()}\n- Verdict: **{verdict}**\n")

        self._append_register(
            f"{session_id} | {run_started.date().isoformat()} | "
            f"pack {pack_no} (fixtures v{spec.version}) | "
            f"fixtures {self.cfg.fixtures_sha256} | "
            f"dashboard {self.cfg.dashboard_tip or 'NOT SUPPLIED'} | "
            f"command {self.cfg.command_tip or 'NOT SUPPLIED'} | "
            f"analyst {self.cfg.analyst_sha256 or 'NOT SUPPLIED'} | "
            f"verdict {verdict} | "
            f"discrepancies {len(self.discrepancies)} | "
            f"sessions/{session_id}/")
        return SessionResult(
            session_id=session_id, pack_no=pack_no, verdict=verdict,
            discrepancies=list(self.discrepancies),
            session_dir=str(session_dir),
            aborted_reason=self.stop_reason)

    # -- header / verdict text ----------------------------------------

    def _pack_section_text(self, raw_text: str, pack_no: int) -> str:
        pat = re.compile(r"(?m)^## F\.\d+\s+Pack\s+" + str(pack_no) +
                         r"\b.*$")
        m = pat.search(raw_text)
        if not m:
            return ""
        rest = raw_text[m.start():]
        nxt = re.search(r"(?m)^## ", rest[len(m.group(0)):])
        if nxt:
            rest = rest[:len(m.group(0)) + nxt.start()]
        return rest

    def _header_text(self, spec, extracts, pack_no, session_id,
                     pre_reg_hash, run_started) -> str:
        lines = [
            f"# Evidence pack — {session_id}",
            "",
            f"> {extracts['banner']}",
            "",
            f"- Session ID: {session_id} · "
            f"{run_started.date().isoformat()}",
            f"- Pack: {pack_no} (fixture specification "
            f"v{spec.version})",
            f"- Pre-registration hash (SHA-256 of the pack's "
            f"fixture section): {pre_reg_hash}",
            f"- Fixture specification SHA-256: "
            f"{self.cfg.fixtures_sha256}",
            f"- Protocol SHA-256: {self.cfg.protocol_sha256}",
            f"- Tree fingerprints: dashboard "
            f"{self.cfg.dashboard_tip or 'NOT SUPPLIED'} · command "
            f"{self.cfg.command_tip or 'NOT SUPPLIED'} · Analyst "
            f"file {self.cfg.analyst_sha256 or 'NOT SUPPLIED'}",
            f"- Declared simulated session date (SIMULATED TIME): "
            f"{spec.session_date_iso}",
            f"- Run started ({BANNER_LABEL}): "
            f"{run_started.isoformat()}",
            "",
            "## Limitations restated",
            "",
            "Evidence class: LOCAL CONTROLLED SIMULATION. "
            "Simulated time and supplied prices throughout; the "
            "Analyst exercised is the deterministic reviewer "
            "(provider NOT_CONNECTED); TIME_EXIT is a "
            "classification, not a verified market-price "
            "execution; local exact-tick scheduler behavior proves "
            "decision logic, not deployed timing accuracy; the "
            "bridge has no holiday calendar (J5 — a founder "
            "decision is required before deployment).",
        ]
        if pack_no == 5 and extracts.get("j6_exclusion"):
            lines += ["", "J6 exclusion (protocol section 4.5, "
                          "quoted verbatim):",
                      "", f"> {extracts['j6_exclusion']}"]
        elif pack_no == 5:
            lines += ["", "J6 exclusion: NOT EXTRACTED — see the "
                          "pre-flight record."]
        else:
            lines += ["", "J6 (exit-mirror crash variant) is "
                          "excluded from Pack 5 by protocol "
                          "section 4.5 and is not covered by this "
                          "pack either."]
        lines.append("")
        return "\n".join(lines)

    def _verdict_text(self, session_id, pack_no, verdict) -> str:
        lines = [f"# Verdict — {session_id} (Pack {pack_no})", "",
                 f"**{verdict}**", ""]
        if self.stop_reason:
            lines += [f"Stop condition: {self.stop_reason}", ""]
        if self.discrepancies:
            lines.append("## Discrepancies (verbatim)")
            lines.append("")
            for d in self.discrepancies:
                lines.append(f"- {d}")
        else:
            lines.append("no discrepancies")
        lines.append("")
        return "\n".join(lines)

    def _derive_verdict(self) -> str:
        if self.stop_reason:
            return "ABORTED"
        if self.discrepancies:
            return "FAIL"
        return "PASS"

    # -- segment execution --------------------------------------------

    def _snapshot(self, ev, st, name, step_label):
        payload = st["bridge"].status()
        rel = ev.save_snapshot(name, {
            "step": step_label,
            "simulated_time": self.clock.iso(),
            "wall_clock_recording_metadata":
                datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        })
        st["snapshots"].append((name, payload))
        return rel, payload

    def _construct(self, st, seg_dir: Path):
        bridge = self.pb.PaperBridge(
            db_path=str(seg_dir / "bridge.db"),
            signal_store_path=str(seg_dir / "signals.db"),
            now_fn=self.clock.now_fn,
            # Controlled testing is test-scoped by protocol: explicit
            # §2A test authorization, bound to the segment's temp DBs.
            test_execution_authorization=True)
        return bridge

    def _run_segment(self, ev, spec, pack, seg_idx, session_dir,
                     seg_state):
        label = chr(ord("A") + seg_idx)
        seg_dir = session_dir if seg_idx == 0 else \
            session_dir / f"segment-{label.lower()}"
        seg_dir.mkdir(parents=True, exist_ok=True)
        store = self.SignalStore(str(seg_dir / "signals.db"))
        st = {"label": label, "dir": seg_dir,
              "db_path": str(seg_dir / "bridge.db"),
              "bridge": None, "store": store, "crash_stack": [],
              "snapshots": [], "cumulative": 0.0, "tape_prices": [],
              "open_record": None, "presented": [],
              # The segment's operator paused state, tracked by the
              # harness (Step R and PAUSE/RESUME ops update it) and
              # re-applied to every bridge a restart constructs —
              # a constructed bridge always comes back paused, so
              # without this the state would silently reset at
              # every in-session restart.
              "paused": True}
        seg_state[seg_idx] = st
        ev.append_action_log(
            f"\n## Segment {label} — fresh journal "
            f"({seg_dir.name}/bridge.db)\n")

        st["bridge"] = self._construct(st, seg_dir)
        bridge = st["bridge"]

        # ---- Step 0 (pristine state) --------------------------------
        gate2a_ok = (bridge._staleness_threshold_seconds is None
                     and bridge._recovery_window_seconds is None)
        if seg_idx == 0:
            ev.append_header(
                f"- Gate 2A configuration assertion (Step 0, "
                f"segment A): staleness_threshold_seconds UNSET and "
                f"recovery_window_seconds UNSET: "
                f"{'CONFIRMED' if gate2a_ok else 'VIOLATED'}\n")
        rel, snap0 = self._snapshot(ev, st, f"{label}-step0", "Step 0")
        ev.append_action_log(
            f"- Step 0: CONSTRUCT over a fresh journal; status "
            f"snapshot {rel}; Gate 2A parameters UNSET: {gate2a_ok}\n")
        problems = []
        if not gate2a_ok:
            problems.append("Gate 2A parameters are not UNSET")
        risk0 = snap0["risk"]
        if risk0["automation_paused"] is not True:
            problems.append("automation_paused is not true at Step 0")
        if snap0["paper"]["position"]["side"] is not None:
            problems.append("a position is open at Step 0")
        if risk0["recovery_block"] is not None:
            problems.append("recovery_block present at Step 0")
        if risk0["consistency_block"] is not None:
            problems.append("consistency_block present at Step 0")
        if snap0["analyst"]["provider_status"] != "NOT_CONNECTED":
            problems.append("Analyst provider_status is not "
                            "NOT_CONNECTED at Step 0")
        profile = risk0["strategy_b_paper_profile"]
        for key, expected in spec.profile.items():
            if profile.get(key) != expected:
                problems.append(
                    f"strategy_b_paper_profile[{key}] is "
                    f"{profile.get(key)}, fixtures state {expected}")
        if len(bridge.journal_entries()) != 0:
            problems.append("journal baseline is not empty at Step 0")
        if problems:
            self.stop_reason = ("Step 0 deviation (protocol section "
                                "9 item 2): " + "; ".join(problems))
            return

        # ---- Step R (resume) -----------------------------------------
        bridge.set_automation_paused(False)
        st["paused"] = False
        rel, snap_r = self._snapshot(ev, st, f"{label}-stepR", "Step R")
        ev.append_action_log(
            f"- Step R: set_automation_paused(False) — the explicit "
            f"operator action; status snapshot {rel}\n")
        if snap_r["risk"]["automation_paused"] is not False:
            self.discrepancies.append(
                f"Step R (segment {label}): post-resume status shows "
                f"automation_paused="
                f"{snap_r['risk']['automation_paused']}, expected "
                f"False — harness discrepancy")

        # ---- Pack steps ----------------------------------------------
        for step in pack.steps:
            if step.segment != seg_idx:
                continue
            self._run_step(ev, spec, pack, step, st)
            if self.stop_reason:
                return

    # -- step execution -------------------------------------------------

    def _journal_count(self, st) -> int:
        return len(st["bridge"].journal_entries())

    def _run_step(self, ev, spec, pack, step, st):
        bridge = st["bridge"]
        if not step.ops:
            self.stop_reason = (
                f"step {step.step_id} yields no executable "
                f"operations from the fixture document (its inputs "
                f"are not frozen there); the step cannot be executed "
                f"as specified and the runner will not improvise one")
            ev.append_action_log(
                f"- {step.step_id}: UNSUPPORTED — {self.stop_reason}\n")
            return
        ev.append_action_log(f"\n### {step.step_id} — {step.title}\n")
        step_journal_start = self._journal_count(st)
        tape_clear_armed = step.inject_tape_clear
        mirror_armed = step.inject_mirror_crash

        for idx, op in enumerate(step.ops):
            obs = OpObservation(step_id=step.step_id, op_index=idx,
                                kind=op.kind)
            self.observations.append(obs)
            j_before = self._journal_count(st)
            if op.kind == "COOLDOWN_RESET":
                # The acceptance suite's disclosed fixture state
                # control, verbatim (design section 2): the bridge
                # itself never bypasses the cooldown.
                bridge.server._operator_state["last_order_at"] = 0.0
                obs.detail = "reset_cooldown() applied (logged)"
                ev.append_action_log(
                    f"- {step.step_id} op{idx}: COOLDOWN-RESET "
                    f"(fixture state control, logged)\n")
            elif op.kind == "PRESENT":
                self._exec_present(ev, spec, pack, step, st, op, obs,
                                   mirror_armed)
                mirror_armed = False
            elif op.kind == "PRICE":
                if tape_clear_armed:
                    self._inject_tape_clear(ev, step, st, obs)
                    tape_clear_armed = False
                self._exec_price(ev, st, op, obs)
            elif op.kind == "TICK":
                if tape_clear_armed:
                    self._inject_tape_clear(ev, step, st, obs)
                    tape_clear_armed = False
                self._exec_tick(ev, st, op, obs)
            elif op.kind == "RESTART":
                self._exec_restart(ev, spec, st, op, obs)
                bridge = st["bridge"]
            elif op.kind == "PIPELINE_EVENTS":
                self._exec_pipeline_events(ev, step, st, obs)
            elif op.kind == "PIPELINE_STATUS":
                self._exec_pipeline_status(ev, step, st, obs)
            elif op.kind == "PAUSE":
                bridge.set_automation_paused(True)
                st["paused"] = True
                obs.detail = "set_automation_paused(True)"
                ev.append_action_log(
                    f"- {step.step_id} op{idx}: PAUSE via "
                    f"set_automation_paused(True)\n")
            elif op.kind == "RESUME_ACT":
                bridge.set_automation_paused(False)
                st["paused"] = False
                obs.detail = "set_automation_paused(False)"
                ev.append_action_log(
                    f"- {step.step_id} op{idx}: RESUME via "
                    f"set_automation_paused(False)\n")
            obs.journal_slice = \
                st["bridge"].journal_entries()[j_before:]
            if op.kind != "COOLDOWN_RESET":
                name = (f"{st['label']}-{step.step_id}-op{idx:02d}-"
                        f"{op.kind.lower()}")
                obs.snapshot_rel, _snap = self._snapshot(
                    ev, st, name, f"{step.step_id} op{idx} {op.kind}")
            self._check_op(step, op, obs, st)
            if self.stop_reason:
                return
        self._check_step(ev, spec, pack, step, st, step_journal_start)

    def _inject_tape_clear(self, ev, step, st, obs):
        # Fault-injection seam (design section 2): the final-review
        # Item A construction, named here and in the action log.
        st["bridge"]._db.execute("DELETE FROM bridge_price_tape")
        st["bridge"]._db.commit()
        st["tape_prices"] = []
        obs.detail += (" INJECT-TAPE-CLEAR applied (bridge._db "
                       "DELETE FROM bridge_price_tape)")
        ev.append_action_log(
            f"- {step.step_id}: INJECT-TAPE-CLEAR — the session's "
            f"construction for the frozen empty-tape precondition "
            f"(fault-injection seam, not a bridge operation)\n")

    def _exec_present(self, ev, spec, pack, step, st, op, obs,
                      mirror_armed):
        bridge = st["bridge"]
        spec_rec = pack.records.get(op.signal_id)
        if spec_rec is None:
            self.stop_reason = (
                f"step {step.step_id}: presentation references "
                f"record {op.signal_id}, which the fixture document "
                f"does not define")
            return
        record = spec_rec.assemble(spec.skeleton)
        st["presented"].append(op.signal_id)
        if spec_rec.data_timestamp:
            self.clock.set(datetime.fromisoformat(
                spec_rec.data_timestamp))
        if mirror_armed:
            # Fault-injection seam (design section 2): the
            # final-review Item D construction — the mirror is
            # interrupted at the execution-row save; the raised
            # error is the step's expected observation, captured,
            # not swallowed.
            original = self.pb.PaperBridge._save_execution

            def _boom(self_, row):
                if row.get("status") == "OPEN":
                    raise RuntimeError(
                        "simulated process death at the execution-"
                        "row save (controlled-testing fault "
                        "injection, Fixtures F.5)")
                return original(self_, row)

            self.pb.PaperBridge._save_execution = _boom
            try:
                bridge.execute_record(record)
                obs.detail = "INJECT-MIRROR-CRASH: no error raised"
                self.discrepancies.append(
                    f"{step.step_id}: mirror-interruption injection "
                    f"was armed but execute_record did not raise — "
                    f"the injection did not take effect")
            except RuntimeError as exc:
                obs.raised = str(exc)
                obs.detail = ("INJECT-MIRROR-CRASH: RuntimeError "
                              "propagated as constructed")
                ev.append_action_log(
                    f"- {step.step_id} op{obs.op_index}: PRESENT "
                    f"{op.signal_id} under INJECT-MIRROR-CRASH — "
                    f"RuntimeError propagated (captured)\n")
            finally:
                self.pb.PaperBridge._save_execution = original
            return
        result = bridge.execute_record(record)
        obs.result_status = result.get("status")
        obs.result_reason = result.get("reason") or (
            (result.get("journal_entry") or {}).get("bridge") or {}
        ).get("reason")
        review = result.get("review") or {}
        obs.disposition = review.get("disposition")
        rd = result.get("risk_decision") or {}
        obs.risk_outcome = rd.get("outcome")
        obs.planned_risk = rd.get("planned_risk")
        obs.detail = (f"PRESENT {op.signal_id} -> "
                      f"{obs.result_status}"
                      + (f" / {obs.result_reason}"
                         if obs.result_reason else ""))
        ev.append_action_log(
            f"- {step.step_id} op{obs.op_index}: {obs.detail}\n")
        if obs.result_status == "EXECUTED":
            st["open_record"] = spec_rec
            st["tape_prices"].append(spec_rec.proposed_entry)
        if obs.result_reason == "ENGINE_BLOCKED" and not (
                op.present_exp and
                op.present_exp.reason == "ENGINE_BLOCKED"):
            self.stop_reason = (
                f"unexpected ENGINE_BLOCKED at {step.step_id} "
                f"(protocol section 9 item 5): "
                f"{(result.get('risk_decision') or {}).get('detail')}")

    def _exec_price(self, ev, st, op, obs):
        bridge = st["bridge"]
        ts = op.ts_raw
        parsed = None
        if ts is not None:
            try:
                parsed = datetime.fromisoformat(ts)
            except (ValueError, TypeError):
                parsed = None
        if parsed is not None:
            self.clock.set(parsed)
            result = bridge.on_price(op.price, ts=parsed)
        else:
            # A supplied-but-unparseable stamp is passed through as
            # the raw string, exactly as the shipped price path
            # receives it (Fixtures F.5, P5-S3).
            result = bridge.on_price(op.price, ts=ts)
        st["tape_prices"].append(op.price)
        obs.exit_entry = result
        obs.detail = (f"PRICE {op.price} @ {ts} -> "
                      + (f"exit {result.get('exit_reason')}"
                         if result else "no exit"))
        ev.append_action_log(
            f"- {obs.step_id} op{obs.op_index}: {obs.detail}\n")

    def _exec_tick(self, ev, st, op, obs):
        instant = datetime.fromisoformat(op.ts_raw)
        self.clock.set(instant)
        result = st["bridge"].tick_time_exit(instant)
        obs.exit_entry = result
        obs.detail = (f"TICK {op.ts_raw} -> "
                      + (f"exit {result.get('exit_reason')}"
                         if result else "no exit"))
        ev.append_action_log(
            f"- {obs.step_id} op{obs.op_index}: {obs.detail}\n")

    def _exec_restart(self, ev, spec, st, op, obs):
        old = st["bridge"]
        if op.ts_raw:
            self.clock.set(datetime.fromisoformat(op.ts_raw))
        if op.crash_restart:
            # A process death has no close(): construct the new
            # bridge over the same journal WITHOUT closing the old;
            # cleanup closes in the suite's order at segment end.
            st["crash_stack"].append(old)
            obs.detail = ("CRASH-RESTART (no close) at "
                          f"{self.clock.iso()}")
        else:
            old.close()
            obs.detail = f"RESTART at {self.clock.iso()}"
        st["bridge"] = self.pb.PaperBridge(
            db_path=st["db_path"],
            signal_store_path=str(st["dir"] / "signals.db"),
            now_fn=self.clock.now_fn,
            test_execution_authorization=True)
        # A constructed bridge always comes back paused — the
        # bridge's deliberate fail-closed design (the flag is
        # persisted nowhere, so it is restored in neither
        # direction). The segment's operator state is continuous
        # across an in-session restart (harness design sections
        # 3.0/3.4; the bridge's own suites re-apply it the same
        # way before presenting), so re-apply the tracked state
        # here, in both directions, as a disclosed harness action
        # of the same class as Step R.
        st["bridge"].set_automation_paused(st["paused"])
        obs.detail += ("; operator paused state re-applied: "
                       f"{st['paused']}")
        ev.append_action_log(
            f"- {obs.step_id} op{obs.op_index}: {obs.detail} "
            f"(SIMULATED TIME)\n")

    # -- P5-S4 verification probes (Fixtures v1.3 section 2) -----------

    def _exec_pipeline_events(self, ev, step, st, obs):
        """The eight frozen malformed events (v1.3 section 2.2),
        presented once each, in order, to SignalPipeline over the
        segment's own pipeline store. Every input must raise
        EXACTLY its frozen exception class — SignalValidationError
        itself for E1-E4/E6/E7, the raw parser ValueError for
        E5/E8 (an exact-type comparison: SignalValidationError
        subclasses ValueError, so an isinstance check could not
        distinguish them) — and the store must read count() = 0
        and rejection_count() = 0 after every input and after the
        set. A wrong class, a missing raise, or a nonzero store
        fact is a discrepancy, not an abort: the frozen text makes
        each probe an assertion, and the remaining probes still
        carry information."""
        probe = step.pipeline_probe
        store = st["store"]
        pipe = self.SignalPipeline(store, now_fn=self.clock.now_fn)
        lines = []
        for evspec in probe.events:
            raised_type = None
            raised_msg = ""
            try:
                pipe.process_event(copy.deepcopy(evspec.event))
            except Exception as exc:  # the class IS the observation
                raised_type = type(exc)
                raised_msg = str(exc)
            if raised_type is None:
                self._disc(
                    f"{step.step_id}: {evspec.event_id} raised no "
                    f"exception; the fixtures freeze exactly "
                    f"{evspec.expected_class} — the malformed input "
                    "was accepted")
                lines.append(f"{evspec.event_id}: NO RAISE "
                             f"(expected {evspec.expected_class})")
            else:
                expected_type = self.SignalValidationError \
                    if evspec.expected_class == "SignalValidationError" \
                    else ValueError
                if raised_type is not expected_type:
                    self._disc(
                        f"{step.step_id}: {evspec.event_id} raised "
                        f"{raised_type.__name__}, expected exactly "
                        f"{evspec.expected_class}")
                lines.append(f"{evspec.event_id}: "
                             f"{raised_type.__name__} "
                             f"(expected {evspec.expected_class})"
                             + (f" — {raised_msg}" if raised_msg
                                else ""))
            count, rejections = store.count(), store.rejection_count()
            if count != 0 or rejections != 0:
                self._disc(
                    f"{step.step_id}: after {evspec.event_id} the "
                    f"pipeline store reads count()={count}, "
                    f"rejection_count()={rejections}; the fixtures "
                    "freeze 0/0 after every input")
            lines[-1] += f"; store {count}/{rejections}"
        count, rejections = store.count(), store.rejection_count()
        if count != 0 or rejections != 0:
            self._disc(
                f"{step.step_id}: after the E1-E8 set the pipeline "
                f"store reads count()={count}, "
                f"rejection_count()={rejections}; the fixtures "
                "freeze 0/0 after the set")
        obs.detail = ("PIPELINE-EVENTS (v1.3 section 2.2): "
                      + "; ".join(lines))
        ev.append_action_log(
            f"- {step.step_id} op{obs.op_index}: {obs.detail}\n")

    def _validate_status_payload(self, payload):
        """Run the shipped Batch 1 status validator over one
        captured payload via the panel suite's Node-driver pattern.
        Returns (classification, rules, error): on success error is
        None; when the validator cannot run (no Node, missing
        file, driver failure) or its output cannot be parsed,
        classification is None and error
        says why — the caller records a discrepancy, because a
        validator that cannot run is never a silent pass (the
        draft section 4 rule)."""
        root = Path(__file__).resolve().parents[2]
        validator = root / "frontend" / "src" / "components" \
            / "operator" / "paperBridgeStatusValidation.js"
        node = shutil.which("node")
        if node is None:
            return None, [], "Node is not available on PATH"
        if not validator.exists():
            return None, [], f"validator file not found: {validator}"
        cases = [{"name": "p5-s4-status",
                  "payload": json.loads(json.dumps(payload,
                                                   default=str))}]
        try:
            with tempfile.TemporaryDirectory() as td:
                driver = Path(td) / "validator_driver.js"
                driver.write_text(_NODE_DRIVER, encoding="utf-8")
                cases_file = Path(td) / "validator_cases.json"
                cases_file.write_text(json.dumps(cases),
                                      encoding="utf-8")
                proc = subprocess.run(
                    [node, str(driver), str(validator),
                     str(cases_file)],
                    capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, [], f"validator driver failed: {exc}"
        if proc.returncode != 0:
            return None, [], (
                f"validator driver exited {proc.returncode}: "
                f"{proc.stderr.strip()[:200]}")
        try:
            rows = json.loads(proc.stdout)
            return rows[0]["classification"], rows[0]["rules"], None
        except (ValueError, IndexError, KeyError, TypeError) as exc:
            # A driver that exits 0 but emits malformed, empty, or
            # wrong-shaped output is a validator failure like any
            # other: return the error so the caller records a
            # discrepancy — never let a decode/shape exception
            # escape the runner (JSONDecodeError is a ValueError).
            return None, [], f"validator output unparsable: {exc}"

    def _exec_pipeline_status(self, ev, step, st, obs):
        """The section 2.3 status construction: on the segment's
        EXISTING bridge instance, temporarily override the signal-
        store path status() reads to the segment directory itself
        (a directory, so the store open fails and the payload
        honestly reports pipeline.error with null counts), capture
        status(), and restore the original path in a finally block
        — no second bridge is constructed (construction is not
        read-only; see the v1.3 draft Revision 2 note). The six
        frozen before-and-after assertions are evaluated here;
        each failure is a discrepancy, not an abort."""
        probe = step.pipeline_probe
        bridge = st["bridge"]
        before_journal = len(bridge.journal_entries())
        before_rows = len(bridge.status()["paper"]["executions"])
        before_state = copy.deepcopy(bridge.server._operator_state)
        original_path = bridge._signal_store_path
        payload = None
        capture_error = None
        try:
            bridge._signal_store_path = str(st["dir"])
            payload = bridge.status()
        except Exception as exc:  # surfaced as a discrepancy below
            capture_error = exc
        finally:
            bridge._signal_store_path = original_path
        after_journal = len(bridge.journal_entries())
        after_rows = len(bridge.status()["paper"]["executions"])
        after_state = copy.deepcopy(bridge.server._operator_state)

        checks = []
        # 1-3: the construction changed nothing durable.
        if after_journal != before_journal:
            self._disc(
                f"{step.step_id}: bridge journal entry count "
                f"changed across the status construction: "
                f"{before_journal} before, {after_journal} after; "
                "the fixtures freeze it unchanged")
        checks.append(f"journal {before_journal}->{after_journal}")
        if after_rows != before_rows:
            self._disc(
                f"{step.step_id}: execution-row count changed "
                f"across the status construction: {before_rows} "
                f"before, {after_rows} after; the fixtures freeze "
                "it unchanged")
        checks.append(f"rows {before_rows}->{after_rows}")
        if after_state != before_state:
            self._disc(
                f"{step.step_id}: engine operator state changed "
                "across the status construction; the fixtures "
                "freeze it deep-equal")
        checks.append("operator state "
                      + ("unchanged" if after_state == before_state
                         else "CHANGED"))
        if capture_error is not None:
            self._disc(
                f"{step.step_id}: the status construction capture "
                f"itself raised {type(capture_error).__name__}: "
                f"{capture_error}; no payload could be evaluated")
            checks.append(f"capture RAISED "
                          f"{type(capture_error).__name__}")
        elif payload is not None:
            pipe_info = payload.get("pipeline") or {}
            # 4: pipeline.error present and non-empty.
            error_val = pipe_info.get("error")
            if probe.error_present and not error_val:
                self._disc(
                    f"{step.step_id}: pipeline.error is "
                    f"{error_val!r} in the captured payload; the "
                    "fixtures freeze it present and non-empty")
            checks.append(f"pipeline.error "
                          f"{'present' if error_val else 'ABSENT'}")
            # 5: the three pipeline counts null.
            non_null = [f for f in probe.null_fields
                        if pipe_info.get(f) is not None]
            if non_null:
                self._disc(
                    f"{step.step_id}: pipeline counts "
                    f"{non_null} are not null in the captured "
                    "payload; the fixtures freeze records_journaled, "
                    "rejections_journaled and latest_signal_id null "
                    "alongside the error")
            checks.append("counts null: "
                          + ("yes" if not non_null
                             else f"NO ({non_null})"))
            # 6: the Batch 1 validator classifies the payload fresh.
            classification, rules, verr = \
                self._validate_status_payload(payload)
            if verr is not None:
                self._disc(
                    f"{step.step_id}: the Batch 1 validator could "
                    f"not be run ({verr}); assertion 6 (validator "
                    "classifies the payload fresh) is unevaluated "
                    "and therefore unmet")
                checks.append("validator UNRUNNABLE")
            elif probe.validator_fresh and classification != "fresh":
                self._disc(
                    f"{step.step_id}: the Batch 1 validator "
                    f"classifies the captured payload "
                    f"{classification!r} (rules {rules}); the "
                    "fixtures freeze 'fresh'")
                checks.append(f"validator {classification} {rules}")
            else:
                checks.append(f"validator {classification}")
            rel = ev.save_snapshot(
                f"{st['label']}-{step.step_id}-pipeline-status", {
                    "step": f"{step.step_id} status construction "
                            "(v1.3 section 2.3)",
                    "simulated_time": self.clock.iso(),
                    "wall_clock_recording_metadata":
                        datetime.now(timezone.utc).isoformat(),
                    "payload": payload,
                })
            checks.append(f"payload snapshot {rel}")
        obs.detail = ("PIPELINE-STATUS (v1.3 section 2.3): "
                      + "; ".join(checks))
        ev.append_action_log(
            f"- {step.step_id} op{obs.op_index}: {obs.detail}\n")

    # -- checks ---------------------------------------------------------

    def _disc(self, text):
        self.discrepancies.append(text)

    def _expected_fill(self, st, op, exit_reason):
        rec = st["open_record"]
        if exit_reason == "TAKE_PROFIT" and rec is not None:
            return rec.range_high if rec.direction == "LONG" \
                else rec.range_low
        if exit_reason == "STOP_LOSS" and rec is not None:
            return rec.structural_stop
        if op.kind == "PRICE":
            return op.price
        if st["tape_prices"]:
            return st["tape_prices"][-1]
        return rec.proposed_entry if rec is not None else None

    def _check_op(self, step, op, obs, st):
        if op.kind == "PRESENT" and obs.raised is None:
            exp = op.present_exp
            if exp is not None:
                if exp.outcome and obs.result_status != exp.outcome:
                    self._disc(
                        f"{step.step_id}: presentation of "
                        f"{op.signal_id} produced status "
                        f"{obs.result_status}, expected {exp.outcome}")
                if exp.reason and obs.result_reason != exp.reason:
                    self._disc(
                        f"{step.step_id}: presentation of "
                        f"{op.signal_id} produced reason "
                        f"{obs.result_reason}, expected {exp.reason}")
                if exp.disposition and \
                        obs.disposition != exp.disposition:
                    self._disc(
                        f"{step.step_id}: Analyst disposition for "
                        f"{op.signal_id} is {obs.disposition}, "
                        f"expected {exp.disposition}")
                if exp.risk_outcome and \
                        obs.risk_outcome != exp.risk_outcome:
                    self._disc(
                        f"{step.step_id}: risk outcome for "
                        f"{op.signal_id} is {obs.risk_outcome}, "
                        f"expected {exp.risk_outcome}")
                if exp.planned_breakdown is not None:
                    if obs.planned_risk != exp.planned_breakdown:
                        self._disc(
                            f"{step.step_id}: planned-risk breakdown "
                            f"for {op.signal_id} is "
                            f"{obs.planned_risk}, expected "
                            f"{exp.planned_breakdown}")
                else:
                    if exp.planned_total is not None and (
                            obs.planned_risk is None or
                            obs.planned_risk.get("total")
                            != exp.planned_total):
                        self._disc(
                            f"{step.step_id}: planned-risk total for "
                            f"{op.signal_id} is "
                            f"{(obs.planned_risk or {}).get('total')}, "
                            f"expected {exp.planned_total}")
                    if exp.planned_stop_ticks is not None and (
                            obs.planned_risk is None or
                            obs.planned_risk.get("stop_ticks")
                            != exp.planned_stop_ticks):
                        self._disc(
                            f"{step.step_id}: planned stop ticks for "
                            f"{op.signal_id} are "
                            f"{(obs.planned_risk or {}).get('stop_ticks')}"
                            f", expected {exp.planned_stop_ticks}")
            if obs.result_status == "EXECUTED" and \
                    obs.disposition not in \
                    self.pb.PROCEEDING_DISPOSITIONS:
                self._disc(
                    f"{step.step_id}: {op.signal_id} executed with "
                    f"Analyst disposition {obs.disposition}, which "
                    f"is not a proceeding disposition — chain "
                    f"inconsistency")
        if op.kind in ("PRICE", "TICK"):
            self._check_close(step, op, obs, st)
        # Status expectations anchored to this operation.
        if op.status_exp and obs.snapshot_rel:
            snap = st["snapshots"][-1][1]
            for key, expected in op.status_exp.items():
                if key == "automated_entries":
                    observed = snap["risk"]["automated_entries"]
                    if observed != expected:
                        self._disc(
                            f"{step.step_id}: status "
                            f"risk.automated_entries after "
                            f"{op.kind} is {observed!r}, expected "
                            f"{expected!r}")
                elif key == "automation_paused":
                    observed = snap["risk"]["automation_paused"]
                    if observed is not expected:
                        self._disc(
                            f"{step.step_id}: status "
                            f"automation_paused after {op.kind} is "
                            f"{observed}, expected {expected}")
                elif key == "position_open":
                    observed = snap["paper"]["position"]["side"] \
                        is not None
                    if observed is not True:
                        self._disc(
                            f"{step.step_id}: expected an open "
                            f"position after {op.kind}; status "
                            f"shows none")
                elif key == "no_recovery_entries":
                    n = len([e for e in obs.journal_slice
                             if e.get("action") == "RECOVERY_BLOCK"])
                    if n != 0:
                        self._disc(
                            f"{step.step_id}: {n} recovery journal "
                            f"entries were produced by {op.kind}, "
                            f"expected zero")

    def _check_close(self, step, op, obs, st):
        exp = op.close_exp
        if exp is None:
            return
        entry = obs.exit_entry
        effective_no_exit = exp.expect_no_exit or (
            exp.exit_reason is None and not exp.realized)
        if effective_no_exit:
            if entry is not None:
                self._disc(
                    f"{step.step_id}: {op.kind} produced an exit "
                    f"({entry.get('exit_reason')}) where the "
                    f"fixtures expect no exit")
            return
        if entry is None:
            self._disc(
                f"{step.step_id}: {op.kind} produced no exit; the "
                f"fixtures expect a closure"
                + (f" ({exp.exit_reason})" if exp.exit_reason
                   else ""))
            return
        reason = entry.get("exit_reason")
        if exp.exit_reason and reason != exp.exit_reason:
            self._disc(
                f"{step.step_id}: exit reason is {reason}, "
                f"expected {exp.exit_reason}")
        expected_fill = self._expected_fill(st, op, reason)
        if expected_fill is not None and \
                entry.get("fill_price") != expected_fill:
            self._disc(
                f"{step.step_id}: exit fill price is "
                f"{entry.get('fill_price')}, expected "
                f"{expected_fill} (derived from the fixture record "
                f"and supplied prices)")
        evidence = entry.get("time_exit") or \
            entry.get("late_exit_exception") or {}
        if exp.mechanism and evidence.get("mechanism") != exp.mechanism:
            self._disc(
                f"{step.step_id}: exit mechanism is "
                f"{evidence.get('mechanism')}, expected "
                f"{exp.mechanism}")
        if exp.price_age_seconds is not None and \
                evidence.get("price_age_seconds") \
                != exp.price_age_seconds:
            self._disc(
                f"{step.step_id}: price_age_seconds is "
                f"{evidence.get('price_age_seconds')}, expected "
                f"{exp.price_age_seconds}")
        if exp.price_basis and \
                evidence.get("price_basis") != exp.price_basis:
            self._disc(
                f"{step.step_id}: price_basis is "
                f"{evidence.get('price_basis')}, expected "
                f"{exp.price_basis}")
        if exp.staleness_threshold is not None:
            if evidence.get("staleness_threshold") \
                    != exp.staleness_threshold:
                self._disc(
                    f"{step.step_id}: staleness_threshold is "
                    f"{evidence.get('staleness_threshold')}, "
                    f"expected {exp.staleness_threshold}")
            if exp.no_stale_key and "stale" in evidence:
                self._disc(
                    f"{step.step_id}: a 'stale' key is present in "
                    f"the exit evidence although Gate 2A is UNSET")
        if exp.price_stamped_after_deadline is not None and \
                evidence.get("price_stamped_after_deadline") \
                is not True:
            self._disc(
                f"{step.step_id}: price_stamped_after_deadline is "
                f"{evidence.get('price_stamped_after_deadline')}, "
                f"expected True")
        if exp.recovery_failure_reason and \
                evidence.get("recovery_failure_reason") \
                != exp.recovery_failure_reason:
            self._disc(
                f"{step.step_id}: recovery_failure_reason is "
                f"{evidence.get('recovery_failure_reason')}, "
                f"expected {exp.recovery_failure_reason}")
        if exp.lateness_seconds is not None and \
                evidence.get("lateness_seconds") \
                != exp.lateness_seconds:
            self._disc(
                f"{step.step_id}: lateness_seconds is "
                f"{evidence.get('lateness_seconds')}, expected "
                f"{exp.lateness_seconds}")
        if exp.forbidden_time_exit_key and "time_exit" in entry:
            self._disc(
                f"{step.step_id}: the closure carries a time_exit "
                f"evidence key, which the fixtures forbid for it")
        if "stale" in evidence:
            self.stop_reason = (
                f"Gate 2A dependency (protocol section 9 item 4): "
                f"a 'stale' verdict appeared in exit evidence at "
                f"{step.step_id} although the threshold is UNSET")
        if exp.realized:
            if entry.get("exit_pnl") != exp.realized[0]:
                self._disc(
                    f"{step.step_id}: realized P&L of the closure "
                    f"is {entry.get('exit_pnl')}, expected "
                    f"{exp.realized[0]}")
        # The position is closed now; the next closure derives its
        # fill from the next open record.
        st["open_record"] = None

    def _check_step(self, ev, spec, pack, step, st, journal_start):
        entries = st["bridge"].journal_entries()[journal_start:]
        if step.recovery_events:
            observed = [
                (e.get("bridge") or {}).get("recovery_block", {})
                .get("event")
                for e in entries if e.get("action") == "RECOVERY_BLOCK"]
            if observed != step.recovery_events:
                self._disc(
                    f"{step.step_id}: recovery-block journal events "
                    f"are {observed}, expected "
                    f"{step.recovery_events}")
        if step.no_price_journal_count is not None:
            n = len([e for e in entries
                     if e.get("action") == "SCHEDULED_EXIT_NO_PRICE"])
            if n != step.no_price_journal_count:
                self._disc(
                    f"{step.step_id}: SCHEDULED_EXIT_NO_PRICE "
                    f"journal entries: {n}, expected "
                    f"{step.no_price_journal_count}")
        if step.consistency_journal_expected:
            n = len([e for e in entries
                     if e.get("action")
                     == "ENGINE_BRIDGE_INCONSISTENCY"])
            if n < 1:
                self._disc(
                    f"{step.step_id}: no ENGINE_BRIDGE_INCONSISTENCY "
                    f"journal entry was produced")
        if step.consistency_journal_absent:
            n = len([e for e in entries
                     if e.get("action")
                     == "ENGINE_BRIDGE_INCONSISTENCY"])
            if n != 0:
                self._disc(
                    f"{step.step_id}: {n} "
                    f"ENGINE_BRIDGE_INCONSISTENCY journal entries "
                    f"in a clean-restart control step, expected zero")
        if step.price_time_gap_expected:
            n = len([e for e in entries
                     if e.get("action") == "PRICE_TIME_UNPARSEABLE"])
            if n < 1:
                self._disc(
                    f"{step.step_id}: no PRICE_TIME_UNPARSEABLE "
                    f"journal entry was produced")
        exits = [e for e in entries
                 if (e.get("bridge") or {}).get("reason")
                 and e.get("fill_price") is not None
                 and (e.get("bridge") or {}).get("signal_id")]
        step_pnl = round(sum(
            e.get("exit_pnl") or 0.0 for e in entries
            if e.get("exit_pnl") is not None
            and e.get("action", "").startswith("EXIT")), 2)
        if step.realized:
            expected_sum = round(sum(step.realized), 2)
            if step_pnl != expected_sum:
                self._disc(
                    f"{step.step_id}: realized P&L summed from the "
                    f"journal closures is {_fmt_money(step_pnl)}, "
                    f"expected {_fmt_money(expected_sum)} from the "
                    f"fixtures")
        st["cumulative"] = round(st["cumulative"] + step_pnl, 2)
        if step.cumulative_after is not None and \
                st["cumulative"] != step.cumulative_after:
            self._disc(
                f"{step.step_id}: cumulative daily P&L after the "
                f"step is {_fmt_money(st['cumulative'])}, expected "
                f"{_fmt_money(step.cumulative_after)} "
                f"(pre-registered in the fixtures)")

    # -- database readers (read-only; the TAPE-READ seam) ---------------

    def _read_journal(self, db_path: str) -> dict:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT seq, ts, signal_id, kind, entry FROM "
                "bridge_journal ORDER BY seq").fetchall()
            journal = [{
                "seq": r["seq"], "ts": r["ts"],
                "signal_id": r["signal_id"], "kind": r["kind"],
                "entry": json.loads(r["entry"]),
            } for r in rows]
            erows = conn.execute(
                "SELECT signal_id, status, strategy_id, record, "
                "review, risk_decision, order_entry, exit_entry, "
                "reason FROM bridge_executions "
                "ORDER BY created_ts").fetchall()
            executions = []
            for r in erows:
                executions.append({
                    "signal_id": r["signal_id"],
                    "status": r["status"],
                    "strategy_id": r["strategy_id"],
                    "record": json.loads(r["record"]),
                    "review": json.loads(r["review"])
                    if r["review"] else None,
                    "risk_decision": json.loads(r["risk_decision"])
                    if r["risk_decision"] else None,
                    "order_entry": json.loads(r["order_entry"])
                    if r["order_entry"] else None,
                    "exit_entry": json.loads(r["exit_entry"])
                    if r["exit_entry"] else None,
                    "reason": r["reason"],
                })
            return {"journal": journal, "executions": executions}
        finally:
            conn.close()

    def _read_tape(self, db_path: str) -> list:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT seq, price, source_epoch, source_ts, "
                "recorded_ts FROM bridge_price_tape ORDER BY seq"
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    # -- reconciliation (protocol section 5.1) ----------------------------

    def _orphan_signature(self, pack, label, rows, journal,
                          final_status):
        """Evaluate the D2 Option C pre-registered signature for one
        segment. Returns (registered, ok, elements): ``registered``
        says a signature is on file for (pack, segment); ``ok`` says
        the observed construction matches it EXACTLY, element by
        element; ``elements`` carries each element's observed state
        for the worksheet. Any deviation leaves ``ok`` False and the
        ordinary discrepancy rules apply untouched."""
        reg = EXPECTED_INJECTED_ORPHANS.get((pack.pack_no, label))
        if reg is None:
            return False, False, {}
        exec_entries = [j for j in journal if j["kind"] == "EXECUTION"]
        booked = sum(1 for r in rows
                     if r["status"] in ("OPEN", "CLOSED"))
        closed_pnl = round(sum(
            (r["exit_entry"].get("exit_pnl") or 0.0)
            for r in rows
            if r["status"] == "CLOSED" and r["exit_entry"] is not None),
            2)
        status_pnl = None
        block_present = False
        no_position = False
        if final_status is not None:
            status_pnl = round(
                float(final_status["risk"]["daily_pnl"]), 2)
            block_present = \
                final_status["risk"].get("consistency_block") is not None
            no_position = \
                final_status["paper"]["position"]["side"] is None
        elements = {
            "exec_journal_count": len(exec_entries) == reg["exec_journal"],
            "booked_rows": booked == reg["booked"],
            "sole_entry_identity": (
                len(exec_entries) == 1
                and _entry_signal_id(exec_entries[0]) == reg["signal_id"]),
            "inconsistency_journaled": any(
                j["kind"] == "ENGINE_BRIDGE_INCONSISTENCY"
                for j in journal),
            "consistency_block_present": block_present,
            "follow_on_rejected": any(
                r["signal_id"] == reg["follow_on_signal_id"]
                and r["reason"] == reg["follow_on_reason"]
                for r in rows),
            "no_orphan_position": no_position,
            "money_zero": closed_pnl == 0.0 and status_pnl == 0.0,
        }
        return True, all(elements.values()), elements

    def _reconcile(self, spec, pack, seg_state, journal_export,
                   journal_sha) -> str:
        lines = ["# Reconciliation worksheet", "",
                 f"Journal export SHA-256: {journal_sha}", ""]
        presented_ids = []
        for st in seg_state.values():
            presented_ids.extend(st["presented"])
        fixture_ids = set(pack.records)

        for seg_idx, st in seg_state.items():
            label = st["label"]
            data = journal_export[label]
            rows = data["executions"]
            journal = data["journal"]
            # D2 Option C: evaluate any pre-registered injected-orphan
            # signature for this segment BEFORE the trace rules run,
            # so the two sites it governs (the untraceable-entry rule
            # and the count-equality rule) can consult the verdict.
            seg_final_status = st["snapshots"][-1][1] \
                if st["snapshots"] else None
            orphan_registered, orphan_ok, orphan_elements = \
                self._orphan_signature(pack, label, rows, journal,
                                       seg_final_status)
            orphan_reg = EXPECTED_INJECTED_ORPHANS.get(
                (pack.pack_no, label)) if orphan_registered else None
            lines.append(f"## Segment {label} — the trace")
            lines.append("")
            booked = 0
            closed_pnl = 0.0
            traced = 0
            for row in rows:
                sid = row["signal_id"]
                links = []
                if sid in fixture_ids and sid in presented_ids:
                    links.append("input record (fixture ID) ✓")
                else:
                    self._disc(
                        f"segment {label}: execution row for "
                        f"{sid} has no matching fixture input "
                        f"presentation — untraced")
                    links.append("input record ✗")
                review = row["review"]
                if row["reason"] == "NOT_QUALIFIED":
                    links.append("qualification: failed "
                                 "(NOT_QUALIFIED, before review) ✓")
                elif review is not None:
                    links.append(
                        f"qualification passed → Analyst "
                        f"disposition {review.get('disposition')} ✓")
                else:
                    self._disc(
                        f"segment {label}: {sid} reached outcome "
                        f"{row['status']} with no Analyst review "
                        f"recorded — untraced")
                    links.append("Analyst review ✗")
                rd = row["risk_decision"] or {}
                links.append(f"risk decision: {rd.get('outcome')}"
                             + (f" ({row['reason']})"
                                if row["reason"] else ""))
                if row["status"] in ("OPEN", "CLOSED"):
                    booked += 1
                    links.append("engine booking ✓")
                else:
                    links.append("engine booking: documented "
                                 "absence ✓")
                jmatch = [j for j in journal
                          if (j["entry"].get("bridge") or {})
                          .get("signal_id") == sid]
                if jmatch:
                    links.append(f"journal entries: {len(jmatch)} ✓")
                else:
                    self._disc(
                        f"segment {label}: {sid} has no journal "
                        f"entry — untraced")
                    links.append("journal entry ✗")
                if row["status"] == "CLOSED":
                    if row["exit_entry"] is not None:
                        closed_pnl = round(
                            closed_pnl
                            + (row["exit_entry"].get("exit_pnl")
                               or 0.0), 2)
                        links.append(
                            f"exit: {row['exit_entry'].get('exit_reason')}"
                            f" pnl {row['exit_entry'].get('exit_pnl')} ✓")
                    else:
                        self._disc(
                            f"segment {label}: {sid} is CLOSED "
                            f"with no exit entry — untraced")
                        links.append("exit ✗")
                traced += 1
                lines.append(f"- {sid} [{row['status']}]: "
                             + " → ".join(links))
            # Journal items not tied to an execution row must be
            # one of the known block/gap/exception kinds.
            known = {"RECOVERY_BLOCK", "ENGINE_BRIDGE_INCONSISTENCY",
                     "PRICE_TIME_GAP", "SCHEDULED_EXIT_NO_PRICE"}
            for j in journal:
                if orphan_ok and j["kind"] == "EXECUTION" \
                        and _entry_signal_id(j) \
                        == orphan_reg["signal_id"]:
                    # The pre-registered orphan's own EXECUTION entry:
                    # reconciled under "Expected injected artifacts"
                    # below — not an untraceable item. This skip is
                    # reachable only when the FULL signature matched.
                    continue
                if j["kind"] not in known and not any(
                        (j["entry"].get("bridge") or {})
                        .get("signal_id") == r["signal_id"]
                        for r in rows):
                    self._disc(
                        f"segment {label}: journal entry seq "
                        f"{j['seq']} (kind {j['kind']}) is not "
                        f"traceable to an execution or a known "
                        f"block/gap kind — untraced")
            # Counts: journal vs the segment's final status surface.
            final_status = st["snapshots"][-1][1] \
                if st["snapshots"] else None
            exec_journal = len([j for j in journal
                                if j["kind"] == "EXECUTION"])
            lines.append("")
            lines.append(f"Counts (segment {label}): journal "
                         f"EXECUTION entries {exec_journal} · "
                         f"booked rows {booked} · journal entries "
                         f"total {len(journal)} · status executions "
                         f"{len(final_status['paper']['executions']) if final_status else 'n/a'}")
            if exec_journal != booked:
                if orphan_ok:
                    # The registered signature's own count pair
                    # (1 != 0 by construction): reconciled under
                    # "Expected injected artifacts", not a discrepancy.
                    lines.append(
                        f"Counts note (segment {label}): the "
                        f"{exec_journal} != {booked} pair is the "
                        f"pre-registered injected-orphan signature — "
                        f"see \"Expected injected artifacts\" below.")
                else:
                    self._disc(
                        f"segment {label}: journal EXECUTION entries "
                        f"({exec_journal}) != booked execution rows "
                        f"({booked})")
            if final_status is not None:
                if final_status["paper"]["journal_entries"] \
                        != len(journal):
                    self._disc(
                        f"segment {label}: status journal_entries "
                        f"({final_status['paper']['journal_entries']})"
                        f" != journal export count ({len(journal)})")
                if len(final_status["paper"]["executions"]) \
                        != len(rows):
                    self._disc(
                        f"segment {label}: status executions "
                        f"({len(final_status['paper']['executions'])})"
                        f" != execution rows ({len(rows)})")
                # Money: journal closures vs the status surface.
                status_pnl = round(
                    float(final_status["risk"]["daily_pnl"]), 2)
                if status_pnl != closed_pnl:
                    self._disc(
                        f"segment {label}: status daily_pnl "
                        f"{_fmt_money(status_pnl)} != journal "
                        f"closures sum {_fmt_money(closed_pnl)}")
                lines.append(f"Money (segment {label}): journal "
                             f"closures {_fmt_money(closed_pnl)} · "
                             f"status daily_pnl "
                             f"{_fmt_money(status_pnl)}")
            # Expected injected artifacts (D2 Option C): when a
            # signature is registered for this segment, the worksheet
            # shows the raw counts, the expected counts, and the
            # element-by-element comparison — matched or deviated.
            if orphan_registered:
                lines.append("")
                lines.append(
                    f"## Expected injected artifacts (segment {label})")
                lines.append(
                    f"- Pre-registered signature (D2 Option C): "
                    f"journal EXECUTION entries "
                    f"{orphan_reg['exec_journal']} · booked rows "
                    f"{orphan_reg['booked']} · sole EXECUTION entry "
                    f"{orphan_reg['signal_id']} · "
                    f"{orphan_reg['follow_on_signal_id']} rejected "
                    f"{orphan_reg['follow_on_reason']} · money "
                    f"+0.00 / +0.00")
                for name, ok in orphan_elements.items():
                    lines.append(
                        f"- {name}: {'✓' if ok else '✗ DEVIATION'}")
                if orphan_ok:
                    lines.append(
                        "- Comparison: EXACT MATCH — reconciled as an "
                        "expected injected artifact, not a discrepancy.")
                    self.expected_artifacts.append(
                        f"segment {label}: {orphan_reg['signal_id']} "
                        f"injected-orphan signature matched exactly "
                        f"(journal EXECUTION {exec_journal} · booked "
                        f"rows {booked})")
                else:
                    lines.append(
                        "- Comparison: DEVIATION — the ordinary "
                        "discrepancy rules above apply in full; "
                        "nothing is excused by the registration.")
            # Tape check (Fixtures F.5, P5-S3): a price taped
            # without a source timestamp.
            for step in pack.steps:
                if step.segment == seg_idx and \
                        step.tape_row_without_source_ts is not None:
                    tape = self._read_tape(st["db_path"])
                    hit = [r for r in tape
                           if r["price"]
                           == step.tape_row_without_source_ts
                           and r["source_ts"] is None]
                    if not hit:
                        self._disc(
                            f"{step.step_id}: no tape row at price "
                            f"{step.tape_row_without_source_ts} "
                            f"without a source timestamp was found")
                    else:
                        lines.append(
                            f"- {step.step_id}: tape row at "
                            f"{step.tape_row_without_source_ts} "
                            f"carries no source timestamp ✓")
            lines.append("")
        lines.append("Inputs hash-match: the session ran only "
                     "after the HashGate verified the fixture "
                     "specification's SHA-256 against the "
                     "configuration; every input above was parsed "
                     "from that fingerprinted document.")
        lines.append("")
        if self.discrepancies:
            lines.append(f"Discrepancies: {len(self.discrepancies)} "
                         f"(see verdict.md, written before this "
                         f"worksheet)")
        else:
            lines.append("Discrepancies: none")
        lines.append("")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="controlled_testing.runner",
        description="Hash-gated session runner for the Controlled "
                    "Paper-Testing Protocol. Building/running this "
                    "tool does not activate the protocol; sessions "
                    "require the founder's activation decision.")
    ap.add_argument("--pack", type=int, required=True)
    ap.add_argument("--protocol", required=True)
    ap.add_argument("--fixtures", required=True)
    ap.add_argument("--protocol-sha", required=True)
    ap.add_argument("--fixtures-sha", required=True)
    ap.add_argument("--output-root", required=True)
    ap.add_argument("--dashboard-tip")
    ap.add_argument("--command-tip")
    ap.add_argument("--analyst-sha")
    args = ap.parse_args(argv)
    cfg = RunnerConfig(
        protocol_path=args.protocol, fixtures_path=args.fixtures,
        protocol_sha256=args.protocol_sha,
        fixtures_sha256=args.fixtures_sha,
        output_root=args.output_root,
        dashboard_tip=args.dashboard_tip,
        command_tip=args.command_tip,
        analyst_sha256=args.analyst_sha)
    runner = SessionRunner(cfg)
    try:
        result = runner.run_pack(args.pack)
    except (HashGateError, PreflightError) as exc:
        print(f"ABORTED before provisioning: {exc}")
        return 3
    print(f"{result.session_id}: {result.verdict}")
    for d in result.discrepancies:
        print(f"  discrepancy: {d}")
    if result.aborted_reason:
        print(f"  stop: {result.aborted_reason}")
    return {"PASS": 0, "FAIL": 1, "ABORTED": 2}[result.verdict]


if __name__ == "__main__":
    raise SystemExit(main())
