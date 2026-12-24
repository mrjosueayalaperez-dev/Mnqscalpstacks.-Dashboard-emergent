"""Paper bridge — the operational join between the signal pipeline, the
Command Analyst, and the Stage 2 paper engine.

Phase 2 built three components that each stop, deliberately, at their own
boundary:

- ``signal_pipeline.SignalPipeline`` validates events, evaluates Strategy A
  (alert-reported Six Gates) and Strategy B (unmodified Bot B), and journals
  canonical signal records. It creates NO orders — that firewall is a
  property of the pipeline and this module does not weaken it: the bridge
  is a separate, explicit *consumer* of journaled records.
- ``app.analyst_signals.review_signal`` (Command Dashboard tree)
  deterministically reviews a canonical record and returns a disposition.
  It has no execution authority and never reclassifies.
- Stage 2's paper engine (``server._execute_order`` and its safety chain)
  executes simulated orders against the operator state and journals them
  in the operator journal schema (phase ``SIM_LOG_ONLY``).

This bridge is the missing consumer that carries ONE canonical record
through the full chain:

    canonical record → Analyst review → risk validation →
    Stage 2 simulated execution → bridge journal

Hard rules (founder directive, Nov 20, 2026 — paper-trading readiness):

- Only records the strategy layer qualified may proceed: Strategy B
  ``qualification_status == "qualified"``; Strategy A
  ``qualification_status == "qualified_alert_reported"`` (A's qualified
  state per its own alert-reported model). Direction must be LONG/SHORT.
- Only Analyst dispositions CONSISTENT or QUALIFIED_WITH_CONCERNS may
  proceed. CONTRADICTION_DETECTED / INSUFFICIENT_DATA are execution
  rejections, journaled with the review attached.
- Risk validation enforces Stage 2's own bounds — the automation gate
  (``automation_paused`` defaults True = blocked; the bridge treats it as
  a hard gate for its AUTO-origin executions, stricter than the engine's
  manual-order path), the kill switch, ``MAX_ORDER_QTY``,
  ``MAX_BRACKET_TICKS`` — plus the PAPER PROFILES below.
- STRATEGY B PAPER PROFILE (founder-approved parameters, Nov 21, 2026 —
  the ONLY auto-execution profile): automation scope is Strategy B
  only. ``PAPER_PROFILE_QTY = 1`` MNQ; the stop is the record's own
  structural stop, used exactly as recorded and never widened; the
  target is the opposite 15-minute range boundary taken from the
  record's own range fields (``market_state.range_high`` /
  ``range_low``) — never invented, and for Strategy B the bridge never
  falls back to a derived R target; a record lacking the range data
  its exit framework needs is REJECTED with ``EXIT_FRAMEWORK_MISSING``.
  Planned risk = stop ticks × $0.50 (MNQ tick value at qty 1) +
  estimated fees/slippage must be ≤ $369.00, else the setup is
  REJECTED with ``RISK_CAP_EXCEEDED`` and journaled with the full
  planned-risk breakdown. The 15:30 ET session-close rule is carried
  by THREE routes under the Amendment A1 labeling rule (below): the
  supplied-price evaluator (a B position still open when a supplied
  price update is stamped ≥ 15:30 ET on the position's session date
  closes at that update's price, ``TIME_EXIT``), the scheduled exit,
  and restart recovery.
- AMENDMENT A1 TIME EXIT (founder-authorized Nov 21, 2026 — the
  Render readiness package's design correction, implemented here):
  two mechanisms. MECHANISM 1 — a clock-driven scheduler
  (:class:`TimeExitScheduler`, driven by ``tick(now)``) fires at
  15:30 ET on an open B position's session date and closes it at the
  most recent price supplied to the bridge, ``TIME_EXIT`` with
  ``mechanism: "SCHEDULED"``; a prior-session position is never the
  scheduler's case. MECHANISM 2 — a startup recovery pass runs after
  rehydration and before any new automated entry is accepted: an
  open B position whose session deadline has passed blocks new
  automated entries (journaled ``RECOVERY_BLOCK``, state-dependent)
  until it is closed — at a verifiable deadline-window price from
  the bridge's own recorded price tape (``TIME_EXIT``,
  ``recovered: true``) or, when no such price qualifies, at the
  first available price under the distinct reason
  ``LATE_EXIT_EXCEPTION`` with the full discrepancy journaled.
  LABELING RULE: ``TIME_EXIT`` is used only by Mechanism 1, by a
  qualified recovery, and by the supplied-price evaluator for a
  position this process has held continuously (never for a
  post-restart closure — a rehydrated past-deadline position is
  owned by recovery, and its closures route through it). The two
  outcomes carry distinct evidence keys (``time_exit`` vs
  ``late_exit_exception``).
- GATE 2A PARAMETERS — ADOPTED (founder decision, November 25,
  2026; evidence standard only, no operational authorization): the
  price-staleness threshold (P-A1-1) and the recovery window width
  (P-A1-2) are both 15 minutes (900 s), recorded once as
  ``GATE2A_STALENESS_THRESHOLD_SECONDS`` /
  ``GATE2A_RECOVERY_WINDOW_SECONDS`` and applied at the product
  construction seam — ``paper_bridge_api.get_bridge``, the singleton
  the server runs — so the product bridge's exit evidence now
  carries the adopted threshold with a stale/not-stale verdict
  computed from the actual price age, and its recovery pass searches
  the adopted window for a verifiable deadline price. The
  constructor parameters keep their UNSET (``None``) defaults: an
  uninjected bridge journals the price age as a plain fact with
  ``staleness_threshold: "NOT_SET"`` and no verdict, and NO recorded
  price qualifies for its recovery (always the
  ``LATE_EXIT_EXCEPTION`` path, ``recovery_failure_reason =
  "RECOVERY_WINDOW_NOT_SET"``). That uninjected state is the seam
  the test suites and the controlled-testing harness construct
  against; protocol v1.2 pins it, and amending the protocol to the
  adopted values is a separate founder/Zelator item — not done here.
- FINAL REVIEW ROUND (Nov 21, 2026) — evidence and consistency
  corrections, no doctrine or Gate 2A change: (1) every tape-priced
  exit evidence block now carries ``price_basis: "SUPPLIED_TAPE"`` —
  an explicit marker that the price is the bridge's own recorded
  supplied price, not a live market quote; a scheduled-exit price
  stamped after the deadline (negative computed age) is flagged
  ``price_stamped_after_deadline`` and its age journaled as
  computed, never clamped. (2) A scheduled exit that reaches the
  deadline with NO price on the tape books no exit — an exit cannot
  be booked without a price — and journals the miss once per process
  as ``SCHEDULED_EXIT_NO_PRICE``; the position remains open and
  visible. (3) A startup consistency check compares the engine's
  state with the bridge journal (execution entries without rows,
  engine positions no journal execution accounts for, journal
  positions that did not rehydrate); any divergence is journaled as
  ``ENGINE_BRIDGE_INCONSISTENCY`` and blocks new automated entries
  for the life of the bridge — detected and recorded, never silently
  absorbed, never silently double-executed.
- J5/J6 CORRECTION ROUND (Nov 25, 2026) — the two characterized
  gaps of the final review round, corrected under founder
  authorization; both corrections are LOCAL, pending Zelator's
  independent verdict. (J5) The bridge now consults a data-driven
  CME full-day holiday calendar (``market_calendar``): a Strategy B
  record whose session date is a listed full-day closure is
  REJECTED with ``HOLIDAY_SESSION_CLOSED`` (no session exists that
  day), and the session-keyed time-exit routes (Mechanism 1's
  scheduler and the supplied-price evaluator) stand down for a
  position whose session date is a listed holiday — the position
  remains open and visible, owned by restart recovery like any
  other past-deadline position. Early-close days are NOT in the
  table and no early-close behavior is invented. (J6) The
  consistency design gains an exit-mirror reconciliation surface:
  the Stage 2 engine journal is compared against the bridge's open
  execution — an engine-booked exit (bracket or booked close) with
  no completed bridge mirror (no EXIT journal entry, execution row
  still OPEN) is the exit-mirror crash variant the final review
  round recorded as undetected, because the booked row and the
  rehydrated position are stale together and agree with each
  other. The reconciliation runs at startup (against the engine
  journal found at construction) and before new entries (against
  this process's engine journal); a divergence is journaled as
  ``ENGINE_BRIDGE_INCONSISTENCY`` and blocks entries under the
  Item D posture — detected and recorded, never silently repaired:
  the missing mirror entry is NOT fabricated and the stale row is
  NOT quietly closed. Where the engine journal cannot be read, the
  surface renders no verdict rather than inventing one.
- STRATEGY A IS ATTENDED-ONLY (founder decision, Nov 21, 2026): an A
  record that qualifies and passes the Analyst gate is reviewed and
  journaled as ``HELD_ATTENDED_ONLY`` — the bridge never auto-executes
  it, whatever the automation state. (The legacy 1R target derivation
  is retained in code for the generic path only; no record reaches it
  under the current scope: B uses its structural target, A is held.)
  Canonical records still never carry ``risk.target`` — the contract
  forbids target / quantity / exposure while risk is UNAPPROVED — so
  every target above is a bridge-side profile parameter, disclosed as
  such in every journal entry, not a strategy rule smuggled into a
  record.
- ``risk_approval_status`` remains ``UNAPPROVED`` in every record,
  decision, and journal entry this module produces. The paper profile
  parameters are test-scoped defaults pending the founder's dollar-risk
  decisions for Strategy A and Strategy B.
- §2A CANDIDATE CORRECTION (Dec 2, 2026 — LOCAL analyst branch only,
  for founder review; NOT production doctrine and NOT an operational
  risk approval): before this correction, ``risk_approval_status``
  was only ever *stamped* into journal entries — no gate in the
  execution path consulted it, so a qualified Strategy B record
  executed (simulated) whenever automation was resumed, while
  UNAPPROVED (the Fix Loop #1 harness fill). The execution path now
  consults the operator state's ``risk_approval_status`` — the same
  operator-state field the Analyst risk gate
  (``analyst_intelligence.risk_gate.evaluate``) reads — immediately
  before simulated execution (chain step 4c). Absent an ``APPROVED``
  value there, execution is blocked with the distinct journaled
  reason ``RISK_NOT_APPROVED`` (state-dependent: re-presentation
  after a state change re-evaluates). NO production mechanism sets
  that field — no endpoint, operator control, persistence key, or
  env flag writes it (verified §2/Q2) — so a production-constructed
  bridge (``paper_bridge_api.get_bridge``, which never passes the
  test authorization below) remains blocked at this gate even after
  an operator resume. Test harnesses obtain simulated fills only
  through the explicit constructor flag
  ``test_execution_authorization=True``, bound to the test's own
  temporary state/DB paths; every execution under it is journaled
  with ``execution_authorization_basis = "TEST_SCOPED"`` alongside
  the unchanged ``risk_approval_status = "UNAPPROVED"`` stamp, so
  test authorization, operational approval, and simulated execution
  remain three distinct, auditable facts. The flag is never
  persisted and never transfers between bridge instances.
- OPERATIONAL-APPROVAL MECHANISM (Dec 2, 2026 — candidate on
  ``phase2/approval-mechanism-2026-12-02``, for founder review;
  NOT deployed): the §2/Q2 finding above — no legitimate mechanism
  could set the operator state's ``risk_approval_status`` — is
  superseded by this candidate. ``server.py`` gains two operator
  actions (``POST /operator/risk-approval/approve`` and
  ``POST /operator/risk-approval/revoke``) on the existing operator
  surface, authenticated by the same operator write key as every
  other operator control (``X-API-Key`` vs ``RETOOL_API_KEY``,
  constant-time compare, fail-closed) — the key check runs
  in-handler so rejected attempts are journaled before the HTTP
  error is raised. A grant writes ``risk_approval_status =
  "APPROVED"`` plus a ``risk_approval`` record (actor, approved_at,
  expires_at, scope, basis) into the operator state via
  :func:`grant_risk_approval`; the scope is fixed by the mechanism
  (PAPER · Strategy B · founder-approved Nov 21, 2026 paper profile
  · single session) and the expiry is capped at the session's
  15:30 ET end. Step 4c validates the record through
  :func:`evaluate_risk_approval` whenever one is present — an
  expired or out-of-scope approval rejects with
  ``RISK_NOT_APPROVED`` and an ``APPROVAL_EXPIRED`` /
  ``APPROVAL_SCOPE_MISMATCH`` check code, and an expired approval
  is transitioned back to UNAPPROVED at the gate with a journaled
  ``RISK_APPROVAL_EXPIRED`` entry. A bare ``APPROVED`` field with
  no record keeps the §2A semantics (the field alone was the gate's
  original contract, pinned by the §2A tests); the mechanism never
  grants without a record. The record's ``actor`` is an
  operator-supplied audit attestation: the write key authenticates
  the key-holder, not a named person, and no stronger identity
  claim is made anywhere in this mechanism.
- Idempotency: a ``signal_id`` can produce at most one execution. A
  repeat of an EXECUTED signal returns the existing execution record and
  is journaled as a duplicate — never a second position. A repeat of a
  signal rejected for a *deterministic* reason (not qualified, Analyst
  contradiction, missing/invalid exit framework, risk bound) likewise
  returns the existing rejection: the same record cannot evaluate
  differently. A signal rejected only for a *state-dependent* reason
  (automation paused, kill switch, a position already open, an engine
  cooldown) may be re-presented after the state changes and is then
  re-evaluated; every attempt, including the original rejection, stays
  in the journal. Since automation is paused by default, the alternative
  — state rejections being permanent — would kill every signal that
  arrives before the operator's first resume.
- Every outcome — executed, rejected (paused, contradiction, missing
  exits, bounds, duplicate, position already open, not qualified) — is
  journaled with the signal_id, the full canonical record, the Analyst
  review, and the risk decision, so any simulated trade is reproducible
  from its recorded inputs.
- Simulated fills are marked ``fill_price_source = "SIMULATED"`` (the
  tape is set from the record's own price through the same
  ``market_feed.set_live_price`` licensed-feed seam; TradingView PRICE disabled)
  and are never presented as market prices.
- The Stage 2 engine holds ONE position. The bridge therefore allows at
  most one open bridge position at a time and rejects further qualified
  signals with ``POSITION_ALREADY_OPEN`` rather than merging two
  strategies into one book. (Characterized engine limitation; see the
  readiness report §C.)

Local journal: Stage 2's operator journal is Mongo-backed
(``db.operator_orders`` via motor) and no MongoDB runs in this local
environment — Stage 2's own test suite substitutes mongomock for the
same reason. The bridge therefore (a) drives the real engine with a
mongomock-backed ``server.db`` for in-process operation, and (b) mirrors
every journal entry into a durable local SQLite journal in the SAME
operator-journal schema (extended with a ``bridge`` block), which is the
local system of record that makes restart/replay persistence possible.
In a deployed setting with a real Mongo, ``server.db`` is unchanged and
the engine's own journal is primary; the bridge mirror remains the
chain-level audit trail.

Analyst consumer loading: ``app/analyst_signals.py`` is self-contained
(no imports beyond ``__future__``), so the bridge loads it directly by
file path from the Phase 2 Command clone — no vendored copy that could
diverge, no sys.path pollution. Override with ``MQ_COMMAND_TREE``.
"""

from __future__ import annotations

import asyncio
import copy
import importlib.util
import json
import math
import os
import sqlite3
import threading
import uuid
from datetime import date as dt_date, datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from zoneinfo import ZoneInfo

import market_calendar as mc
import shadow_mode as sm
import signal_contract as sc

# ---------------------------------------------------------------------------
# Paper profile — SIMULATION PARAMETERS, not a risk approval.
# ---------------------------------------------------------------------------

#: Contracts per simulated execution under the paper profile.
PAPER_PROFILE_QTY = 1
#: Target derivation: 1R, where R is the record's own structural stop
#: distance. A profile parameter of the simulator — not a strategy rule.
PAPER_PROFILE_TARGET_R = 1.0
#: MNQ tick size in points (Stage 2 bracket math uses the same 0.25).
TICK_POINTS = 0.25

#: PRICE deviation band (G1 completion, founder green light Nov 27,
#: 2026). A supplied tape price farther than this from the last
#: ACCEPTED tape price is rejected and journaled
#: (PRICE_DEVIATION_REJECTED): never recorded on the tape, never shown
#: as the live price, never run through exit evaluation. A deviation
#: exactly AT the limit is accepted; only a deviation that EXCEEDS it
#: is rejected. The first price after startup has no reference and is
#: accepted (the finite-positive rules still apply) — it becomes the
#: reference.
#:
#: Derivation, from the system's own numbers — not an invented round
#: figure: the Stage 2 engine's largest contemplated bracket is
#: MAX_BRACKET_TICKS = 400 ticks (100 points) at derivation time
#: (raised to 6,000 ticks by founder ruling, Dec 11, 2026; this band
#: is unchanged — it guards print-to-print steps, not bracket size);
#: the largest documented
#: structural stops are 301 ticks (Strategy B, Nov 11, 2026) and 418
#: ticks (Strategy A, Nov 5, 2026); the most violent session in the
#: verified record (Nov 5, 2026) moved 669.50 points over a full 30
#: minutes, and a continuous tape prints through the book level by
#: level, so no legitimate print-to-print step approaches 250 points
#: even in a crash. The error classes this band exists to catch sit
#: orders of magnitude beyond it: an extra-digit typo (10x) is
#: ~954,000 ticks away, and a wrong-instrument print (ES vs MNQ) is
#: ~78,800 ticks away. 1,000 ticks was 2.5x the engine's maximum
#: bracket at derivation time and ~2.4x the largest documented stop:
#: wide enough never to reject
#: a legitimate print in any session in the record, tight enough to
#: catch every error class by orders of magnitude. The band is
#: print-to-print and session-independent (Globex hours widen spreads;
#: prints still step continuously).
MAX_PRICE_DEVIATION_TICKS = 1000
#: The band in points: 1,000 ticks x 0.25 = 250.00 points.
MAX_PRICE_DEVIATION_POINTS = MAX_PRICE_DEVIATION_TICKS * TICK_POINTS

#: Tape re-anchor (Dec 15, 2026 wedge): the deviation band alone can
#: wedge permanently. Rejected prices never move the reference, so
#: once the market has legitimately moved more than the band from a
#: stranded last-accepted tape price (live Dec 15: reference
#: 26,469.50 from the morning, market ~26,054 by 17:01 ET — 1,660
#: ticks out), EVERY later print rejects and no exit evaluation ever
#: runs again. The repair is narrow: only when the reference is
#: stale beyond the adopted Gate 2A threshold
#: (``GATE2A_STALENESS_THRESHOLD_SECONDS``, 900 s) may
#: ``TAPE_REANCHOR_CANDIDATES`` consecutive supplied prices that are
#: mutually within the deviation band of each other re-anchor the
#: tape — the third is accepted as the new reference, journaled
#: ``TAPE_REANCHORED``, recorded on the tape, and run through normal
#: exit evaluation. A lone (or second) out-of-band print, any print
#: against a fresh reference, and any print whose reference age
#: cannot be established still reject exactly as before. Candidate
#: state is in-memory only: a restart resets it, which only delays a
#: re-anchor by two prints.
TAPE_REANCHOR_CANDIDATES = 3

# ---------------------------------------------------------------------------
# Founder-approved Strategy B paper profile (founder decision,
# Nov 21, 2026). These are approved PAPER-trading parameters — the
# profile under which this bridge may auto-execute Strategy B records
# in simulation. They authorize no live execution of any kind.
# ---------------------------------------------------------------------------

#: Maximum planned risk per Strategy B paper trade, in dollars,
#: INCLUDING the estimated fees and slippage below.
#: (Raised $200 -> $369 by founder decision, Dec 5, 2026.)
B_PAPER_RISK_CAP_DOLLARS = 369.00
#: MNQ tick value at quantity 1: $2.00 per point / 4 ticks per point
#: (the same $2-per-point figure Stage 2's _pnl_for_close uses).
B_PAPER_TICK_DOLLARS = 0.50
#: ESTIMATE — round-trip commissions/fees allowance for one MNQ
#: contract in the paper profile. An estimate for planning-risk
#: arithmetic only; the Stage 2 engine's fill model books zero fees.
B_PAPER_EST_FEES_RT_DOLLARS = 4.00
#: ESTIMATE — slippage allowance for the paper profile, in ticks
#: (1 tick of entry slippage + 1 tick of exit slippage).
B_PAPER_EST_SLIPPAGE_TICKS = 2
#: The slippage allowance in dollars: 2 ticks × $0.50 = $1.00.
B_PAPER_EST_SLIPPAGE_DOLLARS = B_PAPER_EST_SLIPPAGE_TICKS * B_PAPER_TICK_DOLLARS
#: Time exit: a Strategy B position still open at 3:30 PM ET on its
#: session date closes under the Amendment A1 mechanisms (module
#: docstring): the supplied-price evaluator, the clock-driven
#: scheduler (Mechanism 1), or startup recovery (Mechanism 2). This
#: bridge reads no live feed; its tape is the prices supplied to it.
B_PAPER_TIME_EXIT_ET = dt_time(15, 30)
#: Evening session (founder ruling Dec 16, 2026): keep the 15:30 ET
#: day flatten, but the system may fire back up at 18:00 ET for a
#: night session running 18:00-04:00 ET. Evening last entry 03:45 ET,
#: evening flatten 04:00 ET. 1 MNQ / $369 / $600 daily max (Dec 17 ruling).
B_PAPER_EVENING_START_ET = dt_time(18, 0)
B_PAPER_EVENING_TIME_EXIT_ET = dt_time(4, 0)
B_PAPER_EVENING_LAST_ENTRY_ET = dt_time(3, 45)
B_PAPER_DAY_LAST_ENTRY_ET = dt_time(15, 15)
#: Session-date and deadline arithmetic is done in exchange-local time.
ET_ZONE = ZoneInfo("America/New_York")

#: Gate 2A — ADOPTED by founder decision, November 25, 2026 (the
#: Amendment A1 §A1.5 candidates, taken as proposed): P-A1-1, the
#: price-staleness threshold, and P-A1-2, the recovery window width,
#: are both 15 minutes. Adoption is an EVIDENCE STANDARD ONLY — it
#: authorizes no deployment, migration, provider connection, or
#: activation. The values live here, once, and are applied at the
#: product construction seam (``paper_bridge_api.get_bridge``, the
#: singleton the server actually runs). The constructor parameters
#: themselves keep their UNSET (``None``) defaults: that uninjected
#: state is the seam the test suites and the controlled-testing
#: harness construct against, and protocol v1.2 pins it — an
#: uninjected bridge still renders no verdict, exactly as before.
GATE2A_STALENESS_THRESHOLD_SECONDS = 900.0
GATE2A_RECOVERY_WINDOW_SECONDS = 900.0


def strategy_b_paper_profile_block() -> Dict[str, Any]:
    """The founder-approved Strategy B paper profile as a plain block
    for journal entries and the status surface — stated as paper
    parameters, never as execution authority."""
    return {
        "profile": "STRATEGY_B_PAPER",
        "qty": PAPER_PROFILE_QTY,
        "risk_cap_dollars": B_PAPER_RISK_CAP_DOLLARS,
        "tick_value_dollars": B_PAPER_TICK_DOLLARS,
        "est_fees_round_trip_dollars": B_PAPER_EST_FEES_RT_DOLLARS,
        "est_slippage_ticks": B_PAPER_EST_SLIPPAGE_TICKS,
        "est_slippage_dollars": B_PAPER_EST_SLIPPAGE_DOLLARS,
        "target_rule": "opposite 15-minute range boundary, taken from"
                       " the record's own range fields",
        "stop_rule": "the record's structural stop, used exactly as"
                     " recorded; never widened to fit the cap",
        "over_cap_rule": "reject and journal (RISK_CAP_EXCEEDED)",
        "time_exit": "15:30 ET day session / 04:00 ET evening session"
                     " (18:00-04:00 ET, founder ruling Dec 16, 2026)"
                     " on the position's session date"
                     " — scheduled exit (Amendment A1 Mechanism 1);"
                     " restart recovery labels an unrecoverable"
                     " deadline exit LATE_EXIT_EXCEPTION"
                     " (Mechanism 2)",
    }


def _b_planned_risk(stop_ticks: int) -> Dict[str, Any]:
    """Planned-risk breakdown for one Strategy B paper trade:
    stop_ticks × $0.50 (tick value, qty 1) + $4.00 estimated
    round-trip fees + $1.00 estimated slippage (2 ticks), against
    the $369.00 founder-approved cap. All figures are dollars."""
    stop_dollars = round(stop_ticks * B_PAPER_TICK_DOLLARS, 2)
    total = round(stop_dollars + B_PAPER_EST_FEES_RT_DOLLARS
                  + B_PAPER_EST_SLIPPAGE_DOLLARS, 2)
    return {
        "stop_ticks": stop_ticks,
        "stop_dollars": stop_dollars,
        "est_fees": B_PAPER_EST_FEES_RT_DOLLARS,
        "est_slippage": B_PAPER_EST_SLIPPAGE_DOLLARS,
        "total": total,
        "cap_dollars": B_PAPER_RISK_CAP_DOLLARS,
        "within_cap": total <= B_PAPER_RISK_CAP_DOLLARS,
    }


def _to_et(ts) -> Optional[datetime]:
    """Normalize a supplied timestamp to an aware America/New_York
    datetime. Accepts a datetime or an ISO-8601 string; a naive value
    is read as UTC. Returns None for anything unparseable."""
    if isinstance(ts, str):
        try:
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(ts, datetime):
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(ET_ZONE)

#: Explanation source label — verbatim, never paraphrased.
PROVIDER_LABEL = sc.EXPLANATION_SOURCE_FALLBACK  # DETERMINISTIC_FALLBACK — PROVIDER_NOT_CONNECTED

#: Analyst dispositions that may proceed to risk validation/execution.
PROCEEDING_DISPOSITIONS = ("CONSISTENT", "QUALIFIED_WITH_CONCERNS")

#: qualification_status values that count as "qualified" per strategy.
QUALIFIED_STATUS = {
    sc.STRATEGY_B: "qualified",
    sc.STRATEGY_A: "qualified_alert_reported",
}

# Rejection reason codes (journaled verbatim).
R_NOT_QUALIFIED = "NOT_QUALIFIED"
R_ANALYST_BLOCKED = "ANALYST_BLOCKED"
R_AUTOMATION_PAUSED = "AUTOMATION_PAUSED"
R_KILL_SWITCH = "KILL_SWITCH_ACTIVE"
R_POSITION_OPEN = "POSITION_ALREADY_OPEN"
R_EXIT_MISSING = "EXIT_FRAMEWORK_MISSING"
R_EXIT_INVALID = "EXIT_FRAMEWORK_INVALID"
R_RISK_BOUND = "RISK_BOUND_EXCEEDED"
R_RISK_CAP = "RISK_CAP_EXCEEDED"
R_HELD_ATTENDED = "HELD_ATTENDED_ONLY"
#: §2A candidate correction (Dec 2, 2026): the operational risk
#: decision is not APPROVED — the operator state carries no
#: ``risk_approval_status == "APPROVED"`` and this bridge holds no
#: test-scoped execution authorization. Distinct from every other
#: rejection reason; state-dependent (an approval-state change makes
#: a re-presented record re-evaluate), so it is in
#: STATE_DEPENDENT_REASONS below. Same spelling as the Analyst risk
#: gate's block (``analyst_intelligence.risk_gate``).
R_RISK_NOT_APPROVED = "RISK_NOT_APPROVED"
R_ENGINE_BLOCKED = "ENGINE_BLOCKED"
R_JOURNAL_FAILED = "JOURNAL_FAILED"
#: Amendment A1 Mechanism 2: new automated entries are blocked while
#: a past-deadline Strategy B position awaits its recovery exit.
R_RECOVERY_BLOCK = "RECOVERY_BLOCK"
#: Final review round (Nov 21, 2026): the startup consistency check
#: found the Stage 2 engine's state and the bridge journal disagree
#: (Item D) — new automated entries are blocked until the divergence
#: is resolved or founder-reviewed.
R_CONSISTENCY_BLOCK = "ENGINE_BRIDGE_INCONSISTENCY"
#: J5 correction round (Nov 25, 2026): the record's session date is
#: a listed CME full-day holiday (``market_calendar``) — no session
#: exists on that date, so a Strategy B entry is refused fail-closed
#: and journaled. Deterministic for the record (its session date
#: never changes), so it is NOT in STATE_DEPENDENT_REASONS: a
#: re-presentation returns the existing rejection as a duplicate.
R_HOLIDAY_SESSION_CLOSED = "HOLIDAY_SESSION_CLOSED"

#: Exit reason for a post-deadline closure that is NOT a Mechanism 1
#: scheduled exit and NOT a qualified deadline-window recovery
#: (Amendment A1 labeling rule). Never interchangeable with TIME_EXIT.
EXIT_LATE_EXCEPTION = "LATE_EXIT_EXCEPTION"

#: Rejection reasons that depend on operator/engine STATE at presentation
#: time rather than on the record's content. A signal rejected only for
#: one of these may be re-evaluated when re-presented after the state
#: changes; every other rejection is final for that signal_id.
STATE_DEPENDENT_REASONS = frozenset({
    R_AUTOMATION_PAUSED, R_KILL_SWITCH, R_POSITION_OPEN, R_ENGINE_BLOCKED,
    R_RECOVERY_BLOCK, R_CONSISTENCY_BLOCK, R_RISK_NOT_APPROVED,
})


# ---------------------------------------------------------------------------
# Operational risk approval — the mechanism (closes the §2/Q2 gap;
# candidate on phase2/approval-mechanism-2026-12-02, Dec 2, 2026)
# ---------------------------------------------------------------------------

#: The one scope an operational risk approval can carry. It is fixed
#: by the mechanism — a caller can never widen it; a stored approval
#: whose scope differs in any field is out of scope, and the step-4c
#: gate rejects it (check code APPROVAL_SCOPE_MISMATCH).
RISK_APPROVAL_SCOPE: Dict[str, Any] = {
    "environment": "PAPER",
    "strategy": "STRATEGY_B",
    "strategy_version": sc.STRATEGY_B_VERSION,
    "profile": "STRATEGY_B_PAPER",
    "profile_basis": "founder-approved Nov 21, 2026",
    "sessions": "SINGLE",
}

#: Step-4c approval check codes, journaled on the risk decision as
#: ``risk_approval_check``.
APPROVAL_CHECK_OK = "APPROVED"
APPROVAL_CHECK_FIELD_ONLY = "APPROVED_FIELD_ONLY"
APPROVAL_CHECK_NOT_APPROVED = "NOT_APPROVED"
APPROVAL_CHECK_RECORD_INVALID = "APPROVAL_RECORD_INVALID"
APPROVAL_CHECK_SCOPE_MISMATCH = "APPROVAL_SCOPE_MISMATCH"
APPROVAL_CHECK_EXPIRED = "APPROVAL_EXPIRED"


def _approval_instant(value: Any) -> Optional[datetime]:
    """Parse an ISO timestamp into an aware UTC datetime (naive
    values are read as UTC); None when unparseable."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def risk_approval_session_end(now: datetime) -> datetime:
    """Latest expiry granted, by session window (founder Dec 16, 2026):
    day window (04:00-15:30 ET) expires 15:30 ET same day; evening
    window (18:00-04:00 ET) expires 04:00 ET next day (same day when
    granted after midnight). Between 15:30 and 18:00 no session is
    open: returns that day's 15:30 (already past, so grant rejects
    until the evening session opens at 18:00 ET)."""
    now_utc = _approval_instant(now)
    if now_utc is None:
        raise ValueError("now must be a datetime or ISO timestamp")
    et = now_utc.astimezone(ET_ZONE)
    t = et.time()
    if t >= B_PAPER_EVENING_START_ET:
        return datetime.combine(et.date() + timedelta(days=1),
                                B_PAPER_EVENING_TIME_EXIT_ET, tzinfo=ET_ZONE)
    if t < B_PAPER_EVENING_TIME_EXIT_ET:
        return datetime.combine(et.date(),
                                B_PAPER_EVENING_TIME_EXIT_ET, tzinfo=ET_ZONE)
    return datetime.combine(et.date(), B_PAPER_TIME_EXIT_ET, tzinfo=ET_ZONE)


def session_window_for_expiry(expiry: datetime) -> str:
    """'EVENING' when an approval expiry is the 04:00 ET evening
    flatten, else 'DAY' (15:30 ET)."""
    et = _approval_instant(expiry)
    if et is not None and et.astimezone(ET_ZONE).time() == \
            B_PAPER_EVENING_TIME_EXIT_ET:
        return "EVENING"
    return "DAY"


def evaluate_risk_approval(state: Dict[str, Any], now: datetime) -> tuple:
    """Validate the operator state's operational risk approval.

    Returns ``(approved, check_code, record)``. The §2A contract is
    preserved: a bare ``risk_approval_status == "APPROVED"`` field
    with NO record is approved on the field alone
    (``APPROVED_FIELD_ONLY``) — the mechanism never produces that
    shape; it always writes a record, and whenever a record IS
    present it is fully validated: actor and basis recorded,
    ``approved_at`` parseable, scope exactly
    :data:`RISK_APPROVAL_SCOPE`, and not expired at ``now``.
    """
    if state.get("risk_approval_status") != sc.RISK_APPROVED:
        return False, APPROVAL_CHECK_NOT_APPROVED, None
    record = state.get("risk_approval")
    if record is None:
        return True, APPROVAL_CHECK_FIELD_ONLY, None
    if not isinstance(record, dict) \
            or not str(record.get("actor") or "").strip() \
            or not str(record.get("basis") or "").strip() \
            or _approval_instant(record.get("approved_at")) is None:
        return False, APPROVAL_CHECK_RECORD_INVALID, record
    if record.get("scope") != RISK_APPROVAL_SCOPE:
        return False, APPROVAL_CHECK_SCOPE_MISMATCH, record
    expires = _approval_instant(record.get("expires_at"))
    now_utc = _approval_instant(now)
    if expires is None or now_utc is None:
        return False, APPROVAL_CHECK_RECORD_INVALID, record
    if now_utc >= expires:
        return False, APPROVAL_CHECK_EXPIRED, record
    return True, APPROVAL_CHECK_OK, record


def grant_risk_approval(state: Dict[str, Any], *, actor: str,
                        basis: str, now: datetime,
                        expires_at: Any = None) -> Dict[str, Any]:
    """Write an operational risk approval into the operator state.

    The mechanism's only writer of ``risk_approval_status =
    "APPROVED"``. Validates the operator-supplied fields BEFORE
    mutating anything, fixes the scope to
    :data:`RISK_APPROVAL_SCOPE`, and caps the expiry at the
    session's 15:30 ET end. Returns the stored record. Raises
    ValueError on any invalid input (callers journal the rejected
    attempt; the state is left untouched).
    """
    if isinstance(actor, (dict, list)) or isinstance(basis, (dict, list)):
        raise ValueError("actor and basis must be strings")
    actor = str(actor or "").strip()
    basis = str(basis or "").strip()
    if not actor:
        raise ValueError("actor is required")
    if len(actor) > 128:
        raise ValueError("actor is too long (max 128 chars)")
    if not basis:
        raise ValueError("basis is required (the authorization reference)")
    if len(basis) > 512:
        raise ValueError("basis is too long (max 512 chars)")
    now_utc = _approval_instant(now)
    if now_utc is None:
        raise ValueError("now must be a datetime or ISO timestamp")
    session_end = risk_approval_session_end(now_utc)
    expiry = session_end
    if expires_at is not None:
        requested = _approval_instant(expires_at)
        if requested is None:
            raise ValueError("expires_at is not a valid ISO timestamp")
        expiry = min(requested, session_end)
    if expiry <= now_utc:
        raise ValueError(
            "approval would already be expired at grant time"
            " (day session caps 15:30 ET; evening session opens"
            " 18:00 ET and caps 04:00 ET)")
    record = {
        "actor": actor,
        "approved_at": now_utc.isoformat(),
        "expires_at": expiry.astimezone(timezone.utc).isoformat(),
        "scope": copy.deepcopy(RISK_APPROVAL_SCOPE),
        "basis": basis,
    }
    state["risk_approval_status"] = sc.RISK_APPROVED
    state["risk_approval"] = record
    return record


def revoke_risk_approval(state: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Return the operator state to UNAPPROVED; returns the approval
    record that was in force (or None) so the caller can journal the
    full transition."""
    prior = state.get("risk_approval")
    state["risk_approval_status"] = sc.RISK_UNAPPROVED
    state["risk_approval"] = None
    return prior if isinstance(prior, dict) else None


def expire_risk_approval(state: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The gate's lazy expiry transition: the same state change as a
    revoke; the gate journals it as an expiry, with the expired
    record this returns."""
    return revoke_risk_approval(state)


def default_bridge_db_path() -> str:
    env = os.environ.get("PAPER_BRIDGE_DB")
    if env:
        return env
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "data", "paper_bridge.db")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _run(coro):
    """Run a coroutine from synchronous bridge code."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # Called from within a running loop (not expected for bridge use):
    # run on a dedicated thread so asyncio.run is legal.
    import threading

    box: Dict[str, Any] = {}

    def _target():
        try:
            box["value"] = asyncio.run(coro)
        except BaseException as exc:  # noqa: BLE001 - re-raised below
            box["error"] = exc

    t = threading.Thread(target=_target, daemon=True)
    t.start()
    t.join()
    if "error" in box:
        raise box["error"]
    return box.get("value")


# ---------------------------------------------------------------------------
# Analyst consumer (Command tree, loaded by file path — no vendored copy)
# ---------------------------------------------------------------------------

def _default_command_tree() -> Path:
    env = os.environ.get("MQ_COMMAND_TREE")
    if env:
        return Path(env)
    # This file: ~/workspace/phase2/dashboard/gh-clone/backend/paper_bridge.py
    # Command clone: ~/workspace/phase2/command-dashboard/gh-clone
    return Path(__file__).resolve().parents[3] / "command-dashboard" / "gh-clone"


def load_analyst_signals(command_tree: Optional[os.PathLike] = None):
    """Load ``app/analyst_signals.py`` from the Phase 2 Command clone."""
    tree = Path(command_tree) if command_tree else _default_command_tree()
    path = tree / "app" / "analyst_signals.py"
    if not path.is_file():
        raise FileNotFoundError(f"Analyst consumer not found at {path}")
    spec = importlib.util.spec_from_file_location("mq_analyst_signals", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Stage 2 engine access (dashboard tree's server.py, imported lazily)
# ---------------------------------------------------------------------------

_PRISTINE_OPERATOR_STATE: Dict[str, Any] = {
    "connection": {"broker": "NinjaTrader", "status": "DISCONNECTED",
                   "account": "Sim101"},
    "balance": 100000.00,
    "daily_pnl": 0.0,
    "daily_trades": 0,
    "max_daily_loss": -600.00,  # founder ruling Dec 17, 2026: $600 daily max (keep $369/trade)
    "max_daily_trades": 20,
    "session_started_at": "2026-11-16T00:00:00+00:00",
    "automation_paused": True,   # Stage 2 default: OFF until founder enables
    "kill_switch": False,
    "risk_approval_status": "UNAPPROVED",   # §2A gate input (mechanism below)
    "risk_approval": None,                  # approval record while APPROVED
    "last_order_at": 0.0,
    "journal_failures": 0,
    "persistence_ok": True,
    "position": {"side": None, "qty": 0, "avg_entry": 0.0,
                 "unrealized_pnl": 0.0, "sl_price": None, "tp_price": None},
}


def _load_server():
    """Import the dashboard backend's server module (Stage 2 engine).

    Mirrors Stage 2's own offline test arrangement: a placeholder
    MONGO_URL is set if unset (the motor client is lazy; the bridge
    rebinds ``server.db`` to a local mongomock database before use).
    """
    os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")
    import server  # noqa: WPS433 (deliberate lazy import)

    return server


# ---------------------------------------------------------------------------
# Amendment A1 Mechanism 1 — the scheduled-exit component
# ---------------------------------------------------------------------------

class TimeExitScheduler:
    """Clock-driven scheduler for the Strategy B 15:30 ET time exit.

    Deliberately a thin, deterministic component: the service loop
    calls :meth:`tick` periodically (the deployed wiring lives in
    server.py's loop set), and tests call it with an injected
    instant. ``tick(now)`` evaluates Mechanism 1 exactly once for
    ``now`` (a datetime or ISO-8601 string; default: the bridge's
    clock) and returns the mirrored exit entry if the scheduled exit
    fired, else None. All state and journaling live in the bridge;
    this class holds no state of its own beyond the bridge reference,
    so it cannot double-fire across callers — a fired exit closes
    the position, and a later tick finds no open position."""

    def __init__(self, bridge: "PaperBridge"):
        self._bridge = bridge

    def tick(self, now=None) -> Optional[Dict[str, Any]]:
        bridge = self._bridge
        now_et = _to_et(now) if now is not None else bridge._now_et()
        if now_et is None:
            return None
        with bridge._lock:
            return bridge._scheduled_exit_locked(now_et)


# ---------------------------------------------------------------------------
# The bridge
# ---------------------------------------------------------------------------

class PaperBridge:
    """Carries canonical signal records through review → risk → the
    Stage 2 paper engine, journaling every outcome.

    One bridge owns the Stage 2 operator state for its session: the
    prior module state is snapshotted on init and restored on
    :meth:`close`. On init, an open position recorded in the bridge
    journal is rehydrated into the engine state, so a restart over the
    same journal DB preserves positions and idempotency.
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        *,
        command_tree: Optional[os.PathLike] = None,
        signal_store_path: Optional[str] = None,
        analyst_module=None,
        server_module=None,
        staleness_threshold_seconds: Optional[float] = None,
        recovery_window_seconds: Optional[float] = None,
        now_fn: Optional[Callable[[], datetime]] = None,
        test_execution_authorization: bool = False,
    ):
        # §2A candidate correction (Dec 2, 2026): explicit TEST-SCOPED
        # execution authorization. Default False. When False, simulated
        # execution requires the operator state's risk_approval_status
        # to be APPROVED (chain step 4c) — a value no production
        # mechanism sets, so a production-constructed bridge stays
        # blocked while UNAPPROVED. When True (test harnesses only,
        # bound to the test's temporary DB/state), the bridge may
        # execute in simulation while UNAPPROVED, and every execution
        # is journaled with execution_authorization_basis="TEST_SCOPED".
        # This flag is NOT an operational risk approval, is never
        # persisted, and the production singleton in paper_bridge_api
        # never passes it.
        self._test_execution_authorization = bool(
            test_execution_authorization)
        #: Stage 1 shadow mode (Dec 4, 2026): the shadow store is
        #: created LAZILY, only when the SHADOW_MODE_ENABLED flag is
        #: on and an approved decision is emitted — with the flag off
        #: (the default) no store exists, no file is created, and
        #: paper behavior is exactly as before. See shadow_mode.py.
        self._shadow_store: Optional[sm.ShadowStore] = None
        # Gate 2A parameters (Amendment A1 §A1.5) — ADOPTED by
        # founder decision, Nov 25, 2026, at 900 s each (see the
        # GATE2A_* constants). The constructor defaults stay UNSET
        # (None): no staleness verdict is journaled, and no recorded
        # price qualifies as a verifiable deadline price for recovery.
        # The product bridge (paper_bridge_api's singleton) is
        # constructed WITH the adopted values; tests and the
        # controlled-testing harness construct uninjected bridges, or
        # inject a value explicitly to exercise a parameterized
        # branch.
        self._staleness_threshold_seconds = staleness_threshold_seconds
        self._recovery_window_seconds = recovery_window_seconds
        # Clock seam for the startup recovery pass (the pipeline's
        # now_fn pattern): returns the startup instant; tests drive
        # simulated restart times through it.
        self._now_fn = now_fn or (lambda: datetime.now(ET_ZONE))
        #: Amendment A1 Mechanism 2 state: while not None, an open
        #: past-deadline Strategy B position is unrecovered and new
        #: automated entries are blocked. Set by the startup pass.
        self._recovery_block: Optional[Dict[str, Any]] = None
        #: Final review round, Item D: while not None, the startup
        #: consistency check found the engine's state and the bridge
        #: journal in disagreement; new automated entries are blocked
        #: until the divergence is resolved or founder-reviewed.
        self._consistency_block: Optional[Dict[str, Any]] = None
        #: Final review round, Item A: (signal_id, session_date) pairs
        #: whose scheduled-exit no-price miss this process has already
        #: journaled — the fact is recorded once per process, not on
        #: every scheduler tick.
        self._no_price_miss_journaled: set = set()
        #: Tape re-anchor candidates (Dec 15, 2026 wedge): consecutive
        #: out-of-band supplied prices gathered against one stale
        #: reference, in memory only — a restart resets them, and any
        #: accepted/within-band/invalid print or reference change
        #: clears them. ``_reanchor_reference`` pins the tape row the
        #: candidates were gathered against.
        self._reanchor_candidates: list = []
        self._reanchor_reference: Optional[tuple] = None
        self.db_path = db_path or default_bridge_db_path()
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False (finding DR-26): the status endpoint
        # is served from a FastAPI threadpool thread, not the thread
        # that constructed the bridge; sqlite3 connections are
        # thread-affine by default and raised ProgrammingError there.
        # All journal/execution access is serialized through this lock.
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._init_schema()

        self.analyst = analyst_module or load_analyst_signals(command_tree)
        self._signal_store_path = signal_store_path  # for status(); optional

        # --- bind the Stage 2 engine for local operation ----------------
        self.server = server_module or _load_server()
        srv = self.server
        self._saved_state = copy.deepcopy(srv._operator_state)
        self._saved_db = srv.db
        self._saved_discord = getattr(srv, "send_discord_signal", None)

        from mongomock_motor import AsyncMongoMockClient

        srv.db = AsyncMongoMockClient()["paper_bridge_local"]

        async def _no_discord(*args, **kwargs):
            return None

        srv.send_discord_signal = _no_discord
        # Phantom-P&L fix (Dec 19, 2026): register as the engine's
        # active bridge so operator paths in server.py (manual
        # CLOSE_*, flatten, kill, reset_session) can notify this
        # journal synchronously. Without the notification a manual
        # close flattened only in memory; the execution row stayed
        # OPEN and restart recovery resurrected and re-exited it,
        # booking a duplicate +$1,018 on Dec 19.
        srv._active_paper_bridge = self

        # Fresh operator session in the engine's own default shape, then
        # rehydrate any open bridge position from the durable journal.
        srv._operator_state.clear()
        srv._operator_state.update(copy.deepcopy(_PRISTINE_OPERATOR_STATE))
        self._rehydrate()

        # Amendment A1: the scheduled-exit component (Mechanism 1)
        # and the startup recovery pass (Mechanism 2) — the pass runs
        # after rehydration and before any new automated entry can be
        # accepted (construction precedes every execute_record call).
        self.time_exit_scheduler = TimeExitScheduler(self)
        self._startup_recovery()
        # Final review round, Item D: with the engine bound and the
        # journal rehydrated, verify the two records of the system's
        # state agree — before any new automated entry is accepted.
        self._startup_consistency_check()

    # -- durable journal --------------------------------------------------

    def _init_schema(self) -> None:
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS bridge_journal (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                signal_id TEXT,
                kind TEXT NOT NULL,
                entry TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_bridge_journal_signal
                ON bridge_journal(signal_id);
            -- Render stabilization (Dec 24, 2026): the journal passed
            -- 22.5k rows (mostly routine REJECTIONs) and every
            -- kind-filtered read (bounded journal windows, latest
            -- SESSION_RESET, flat-guard witness) was a full SCAN
            -- evaluating rows newest-first until enough rare-kind
            -- rows matched. (kind, seq DESC) turns those into index
            -- SEARCHes. (No json_extract expression index: a single
            -- malformed entry would fail index creation at init.)
            -- Index
            -- creation is idempotent, runs once at bridge init over
            -- ~23k rows (measured ~0.15 s locally), and changes no
            -- journal content, order, P&L, or trading semantics.
            CREATE INDEX IF NOT EXISTS idx_bridge_journal_kind_seq
                ON bridge_journal(kind, seq DESC);
            CREATE TABLE IF NOT EXISTS bridge_executions (
                signal_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,        -- OPEN | CLOSED | REJECTED
                strategy_id TEXT,
                record TEXT NOT NULL,        -- full canonical record
                review TEXT,                 -- Analyst review (or null)
                risk_decision TEXT,          -- risk validation outcome
                order_entry TEXT,            -- operator-journal entry
                exit_entry TEXT,             -- bracket-exit entry, if any
                reason TEXT,                 -- rejection reason code
                created_ts TEXT NOT NULL,
                updated_ts TEXT NOT NULL
            );
            -- status() polls (every 5-15 s from several panels) read
            -- the latest execution per strategy and the newest 50
            -- executions; without these they scan+sort the whole
            -- executions table per poll (Dec 24, 2026).
            CREATE INDEX IF NOT EXISTS idx_bridge_executions_strategy_updated
                ON bridge_executions(strategy_id, updated_ts DESC);
            CREATE INDEX IF NOT EXISTS idx_bridge_executions_created
                ON bridge_executions(created_ts DESC);
            CREATE INDEX IF NOT EXISTS idx_bridge_executions_status_created
                ON bridge_executions(status, created_ts DESC);
            CREATE TABLE IF NOT EXISTS bridge_price_tape (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                price REAL NOT NULL,
                -- The price's own source timestamp (epoch + ISO), as
                -- supplied with the price; NULL when the price was
                -- supplied without one. Recorded durably so the
                -- Amendment A1 recovery search survives a restart:
                -- a deadline price is verifiable only from this tape.
                source_epoch REAL,
                source_ts TEXT,
                recorded_ts TEXT NOT NULL
            );
            """
        )
        self._db.commit()

    def _journal(self, kind: str, entry: Dict[str, Any]) -> Dict[str, Any]:
        # Dec 17, 2026: every journal row carries the current daily
        # P&L. Rows that omitted it (price deviation, tape re-anchor,
        # approval expiry, shadow failures...) became the LAST row
        # before a deploy restart, and rehydration read only that
        # row — resetting daily_pnl to 0 midday while a position was
        # open (+$46 erased; status then showed only the last exit).
        if not isinstance(entry.get("daily_pnl"), (int, float)) \
                or isinstance(entry.get("daily_pnl"), bool):
            entry["daily_pnl"] = self.server._operator_state["daily_pnl"]
        self._db.execute(
            "INSERT INTO bridge_journal (ts, signal_id, kind, entry)"
            " VALUES (?, ?, ?, ?)",
            (entry.get("ts") or _now_iso(),
             (entry.get("bridge") or {}).get("signal_id")
             or (entry.get("source_alert") or {}).get("signal_id"),
             kind, json.dumps(entry)),
        )
        self._db.commit()
        return entry

    def journal_entries(self, limit: int = 1000) -> list:
        # Bounded tail (OOM guard): latest `limit`, chronological.
        with self._lock:
            rows = self._db.execute(
                "SELECT entry FROM bridge_journal ORDER BY seq DESC"
                " LIMIT ?", (int(limit),)).fetchall()
            return [json.loads(r["entry"]) for r in reversed(rows)]

    # -- Stage 1 shadow mode (Dec 4, 2026) --------------------------------
    # Emission happens ONLY here, at the end of an APPROVED decision
    # (the full gate chain incl. §2A has passed and the paper
    # execution is booked). The shadow path writes intents to its own
    # journal; it never calls the engine's order path or any broker
    # path. Every failure is caught by the caller seam and journaled
    # in the PAPER journal as SHADOW_EMIT_FAILED — visible, and never
    # allowed to affect the paper execution it mirrors.

    def _shadow_store_or_create(self) -> sm.ShadowStore:
        if self._shadow_store is None:
            self._shadow_store = sm.ShadowStore(
                sm.default_shadow_db_path(self.db_path),
                now_fn=self._now_fn)
        return self._shadow_store

    def _emit_shadow_intent(self, record, review, risk, order_entry,
                            approval_record) -> None:
        intent = sm.build_intent(
            record=record, review=review, risk=risk,
            order_entry=order_entry, approval_record=approval_record,
            now=self._now_et())
        self._shadow_store_or_create().emit_intent(intent)

    def _observe_shadow_exit(self, exit_entry) -> None:
        bridge_block = exit_entry.get("bridge") or {}
        if self._shadow_store is None or not (
                self._shadow_store.has_intent_for_signal(
                    bridge_block.get("signal_id"))):
            return  # no shadow intent for this signal — nothing to mirror
        self._shadow_store.record_event(
            "PAPER_EXIT_OBSERVED", {
                "ts": _now_iso(),
                "signal_id": bridge_block.get("signal_id"),
                "action": "PAPER_EXIT_OBSERVED",
                "detail": ("the paper position for this signal closed;"
                           " recorded in the shadow journal for the"
                           " §5.1 session comparison only — the shadow"
                           " position's own lifecycle is governed by"
                           " its bracket and the 15:30/15:40 ET"
                           " flatten rules"),
                "exit_reason": exit_entry.get("exit_reason"),
                "exit_pnl": exit_entry.get("exit_pnl"),
            })

    def _get_execution(self, signal_id: str) -> Optional[Dict[str, Any]]:
        row = self._db.execute(
            "SELECT * FROM bridge_executions WHERE signal_id = ?",
            (signal_id,)).fetchone()
        if row is None:
            return None
        out = dict(row)
        for field in ("record", "review", "risk_decision", "order_entry",
                      "exit_entry"):
            out[field] = json.loads(out[field]) if out[field] else None
        return out

    def _save_execution(self, exec_row: Dict[str, Any]) -> None:
        now = _now_iso()
        self._db.execute(
            "INSERT INTO bridge_executions (signal_id, status, strategy_id,"
            " record, review, risk_decision, order_entry, exit_entry,"
            " reason, created_ts, updated_ts)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(signal_id) DO UPDATE SET status=excluded.status,"
            " review=excluded.review, risk_decision=excluded.risk_decision,"
            " order_entry=excluded.order_entry,"
            " exit_entry=excluded.exit_entry, reason=excluded.reason,"
            " updated_ts=excluded.updated_ts",
            (exec_row["signal_id"], exec_row["status"],
             exec_row.get("strategy_id"),
             json.dumps(exec_row["record"]),
             json.dumps(exec_row["review"]) if exec_row.get("review") else None,
             json.dumps(exec_row["risk_decision"])
             if exec_row.get("risk_decision") else None,
             json.dumps(exec_row["order_entry"])
             if exec_row.get("order_entry") else None,
             json.dumps(exec_row["exit_entry"])
             if exec_row.get("exit_entry") else None,
             exec_row.get("reason"),
             exec_row.get("created_ts") or now, now),
        )
        self._db.commit()

    @staticmethod
    def _session_date_for_et(et: datetime) -> dt_date:
        """Trading-session date for an ET instant (Dec 19, 2026).

        The evening session runs 18:00-04:00 ET across midnight, so
        an instant before 04:00 ET belongs to the session that
        started the previous evening; every other instant belongs
        to its own ET date (day session and that evening share one
        daily P&L / trade count — no reset runs between them)."""
        if et.time() < B_PAPER_EVENING_TIME_EXIT_ET:
            return et.date() - timedelta(days=1)
        return et.date()

    def _execution_session_date(self, exec_row) -> Optional[dt_date]:
        record = exec_row.get("record") or {}
        for stamp in (record.get("data_timestamp"),
                      exec_row.get("created_ts")):
            et = _to_et(stamp) if stamp else None
            if et is not None:
                return self._session_date_for_et(et)
        return None

    def _latest_session_reset_ts(self) -> Optional[datetime]:
        row = self._db.execute(
            "SELECT ts FROM bridge_journal WHERE kind = 'SESSION_RESET'"
            " ORDER BY seq DESC LIMIT 1").fetchone()
        return _to_et(row["ts"]) if row is not None else None

    def _flat_guard_witness(self, open_row) -> Optional[Dict[str, Any]]:
        """Dec 19, 2026 phantom-P&L guard: the newest bridge-journal
        row AFTER this OPEN execution's EXECUTION row that records a
        flat resulting position under a close/exit/reset action
        (matching signal, or no signal stamped — legacy operator
        rows), or None. Such a row proves the position was already
        closed; resurrecting it would let restart recovery book a
        second, phantom exit."""
        exec_seq_row = self._db.execute(
            "SELECT MAX(seq) AS seq FROM bridge_journal"
            " WHERE kind = 'EXECUTION' AND signal_id = ?",
            (open_row["signal_id"],)).fetchone()
        exec_seq = exec_seq_row["seq"] if exec_seq_row else None
        order_ts = _to_et((json.loads(open_row["order_entry"])
                           if open_row["order_entry"] else {})
                          .get("ts"))
        # SQL-filtered to close/exit/reset rows only, so the witness
        # is found however many analyst/rejection rows followed it,
        # without loading the whole journal (OOM guard).
        rows = self._db.execute(
            "SELECT seq, ts, signal_id, kind, entry FROM bridge_journal"
            " WHERE kind IN ('EXIT', 'SESSION_RESET')"
            " OR json_extract(entry, '$.action') LIKE 'CLOSE_%'"
            " OR json_extract(entry, '$.action') LIKE 'EXIT_%'"
            " OR json_extract(entry, '$.action')"
            " IN ('FLATTEN_ALL', 'KILL_SWITCH', 'SESSION_RESET')"
            " ORDER BY seq DESC LIMIT 50").fetchall()
        for row in rows:
            if exec_seq is not None and row["seq"] <= exec_seq:
                break
            if row["signal_id"] not in (None, open_row["signal_id"]):
                continue
            try:
                entry = json.loads(row["entry"])
            except (TypeError, ValueError):
                continue
            action = str(entry.get("action") or "")
            if not (action.startswith(("CLOSE_", "EXIT_"))
                    or action in ("FLATTEN_ALL", "SESSION_RESET",
                                  "KILL_SWITCH")):
                continue
            pos = entry.get("resulting_position") or {}
            if pos.get("side") or pos.get("qty"):
                continue
            if exec_seq is None:
                row_ts = _to_et(entry.get("ts") or row["ts"])
                if order_ts is None or row_ts is None \
                        or row_ts < order_ts:
                    continue
            return entry
        return None

    def _rehydrate(self) -> None:
        """Restore the engine position from the durable journal after a
        restart: the latest OPEN execution's resulting position and the
        journal's last daily P&L. Idempotency needs no rehydration — it
        lives in the bridge_executions primary key.

        Dec 19, 2026: daily P&L is restored FIRST (a SESSION_RESET
        row carries daily_pnl=0, so a reset survives restart instead
        of the pre-reset total resurrecting); an OPEN execution with
        a later flat close/exit/reset witness in the journal is
        marked CLOSED and NOT resurrected (flat-guard); daily_trades
        counts only executions of the CURRENT session date created
        after the latest SESSION_RESET, never all-time."""
        srv = self.server
        # Latest row CARRYING a numeric daily_pnl, not merely the
        # last row: legacy trailing rows without the field (written
        # before Dec 17, 2026) must not erase the day's P&L on a
        # deploy restart. Scan newest-first until one carries it.
        row = self._db.execute(
            "SELECT ts, json_extract(entry, '$.daily_pnl') AS daily_pnl"
            " FROM bridge_journal"
            " WHERE typeof(json_extract(entry, '$.daily_pnl'))"
            " IN ('integer', 'real')"
            " ORDER BY seq DESC LIMIT 1").fetchone()
        if row is not None:
            # Dec 23, 2026: only restore the counter if it belongs to
            # the CURRENT session date. A prior session's total must
            # never resurrect as today's after a deploy/restart —
            # day/overnight/calendar truth is journal-derived via
            # pnl_sessions; this operator counter starts at 0 for a
            # new session instead of carrying a stale merged number.
            row_et = _to_et(row["ts"])
            if row_et is not None and self._session_date_for_et(row_et) \
                    == self._session_date_for_et(self._now_et()):
                srv._operator_state["daily_pnl"] = row["daily_pnl"]
            else:
                srv._operator_state["daily_pnl"] = 0.0
        row = self._db.execute(
            "SELECT signal_id, order_entry FROM bridge_executions"
            " WHERE status = 'OPEN'"
            " ORDER BY created_ts DESC LIMIT 1").fetchone()
        if row is not None and row["order_entry"]:
            witness = self._flat_guard_witness(row)
            if witness is not None:
                open_exec = self._get_execution(row["signal_id"])
                exit_entry = copy.deepcopy(witness)
                exit_entry.setdefault(
                    "exit_reason",
                    "MANUAL_CLOSE"
                    if str(witness.get("action") or "").startswith(
                        "CLOSE_") else witness.get("action"))
                exit_entry["resulting_position"] = srv._flat_position()
                open_exec["status"] = "CLOSED"
                open_exec["exit_entry"] = exit_entry
                self._save_execution(open_exec)
                self._journal("REHYDRATE_FLAT_GUARD", {
                    "id": str(uuid.uuid4()),
                    "ts": _now_iso(),
                    "action": "REHYDRATE_FLAT_GUARD",
                    "symbol": "MNQ",
                    "resulting_position": srv._flat_position(),
                    "daily_pnl": srv._operator_state["daily_pnl"],
                    "phase": "SIM_LOG_ONLY",
                    "origin": "PAPER_BRIDGE",
                    "bridge": {
                        "signal_id": row["signal_id"],
                        "witness_action": witness.get("action"),
                        "note": "the bridge journal records this"
                                " position already flat after its"
                                " execution; it was marked CLOSED"
                                " and NOT resurrected, so restart"
                                " recovery cannot book a phantom"
                                " duplicate exit (Dec 19, 2026)",
                        "risk_approval_status": sc.RISK_UNAPPROVED,
                    },
                })
            else:
                entry = json.loads(row["order_entry"])
                pos = entry.get("resulting_position")
                if pos:
                    srv._operator_state["position"] = copy.deepcopy(pos)
        # Session-date daily_trades (Dec 19, 2026): executions of
        # the current session only, and only those created after
        # the latest SESSION_RESET — the old all-time OPEN+CLOSED
        # count labeled 12 lifetime trades as "daily".
        today = self._session_date_for_et(self._now_et())
        reset_ts = self._latest_session_reset_ts()
        count = 0
        for r in self._db.execute(
                "SELECT signal_id, status, record, created_ts"
                " FROM bridge_executions"
                " WHERE status IN ('OPEN', 'CLOSED')"):
            exec_row = {"record": json.loads(r["record"])
                        if r["record"] else {},
                        "created_ts": r["created_ts"]}
            if self._execution_session_date(exec_row) != today:
                continue
            if reset_ts is not None:
                created_et = _to_et(r["created_ts"])
                if created_et is None or created_et <= reset_ts:
                    continue
            count += 1
        srv._operator_state["daily_trades"] = int(count)

    # -- operator-close notification (Dec 19, 2026 phantom fix) -----------

    def notify_operator_close(self, *, exit_reason: str,
                              fill_price=None, exit_pnl: float = 0.0,
                              position_before=None,
                              operator_action=None
                              ) -> Dict[str, Any]:
        """Mirror an operator-path close (manual CLOSE_*, flatten,
        kill, reset, opposing order) into the bridge journal and
        mark the open execution CLOSED with this exit_entry.

        The engine has ALREADY booked the P&L and flattened; this
        books nothing again — it records the exit so a restart
        cannot resurrect the position and recovery cannot book a
        duplicate (the Dec 19, 2026 +$1,018 phantom). ``fill_price``
        is None where the operator path booked no fill (flatten /
        kill / reset): no market fill is fabricated."""
        with self._lock:
            srv = self.server
            pos_before = position_before or {}
            open_exec = self.open_execution()
            entry = {
                "id": str(uuid.uuid4()),
                "ts": _now_iso(),
                "action": f"EXIT_{pos_before.get('side')}"
                          if pos_before.get("side") else "EXIT",
                "symbol": "MNQ",
                "qty": pos_before.get("qty"),
                "order_type": exit_reason,
                "limit_price": None,
                "fill_price": (float(fill_price)
                               if fill_price is not None else None),
                "fill_price_source": ("SIMULATED"
                                      if fill_price is not None
                                      else None),
                "exit_reason": exit_reason,
                "exit_pnl": round(float(exit_pnl), 2),
                "resulting_position": srv._flat_position(),
                "daily_pnl": srv._operator_state["daily_pnl"],
                "phase": "SIM_LOG_ONLY",
                "origin": "OPERATOR",
                "operator_action": operator_action,
                "source_alert": None,
                "bridge": {
                    "signal_id": (open_exec or {}).get("signal_id"),
                    "strategy_id": (open_exec or {}).get(
                        "strategy_id"),
                    "explanation_source": PROVIDER_LABEL,
                    "risk_approval_status": sc.RISK_UNAPPROVED,
                    "reason": exit_reason,
                    "note": "operator-path close mirrored into the"
                            " bridge journal at close time; P&L was"
                            " booked once by the engine and is not"
                            " re-booked here (Dec 19, 2026)",
                },
            }
            if open_exec is not None:
                entry["source_alert"] = {
                    "signal_id": open_exec["signal_id"],
                    "strategy_id": open_exec.get("strategy_id"),
                    "source": "paper_bridge"}
            self._journal("EXIT", entry)
            if open_exec is not None:
                open_exec["status"] = "CLOSED"
                open_exec["exit_entry"] = entry
                self._save_execution(open_exec)
            if self._recovery_block is not None \
                    and self.open_execution() is None:
                self._lift_recovery_block()
            return entry

    def notify_session_reset(self) -> Dict[str, Any]:
        """Journal SESSION_RESET with daily_pnl=0 (Dec 19, 2026).

        The engine state is already zeroed by the operator control;
        this durable row is what rehydration reads after a restart,
        so the pre-reset daily P&L (phantom included) cannot
        resurrect, and daily_trades counting starts after it."""
        with self._lock:
            srv = self.server
            entry = {
                "id": str(uuid.uuid4()),
                "ts": _now_iso(),
                "action": "SESSION_RESET",
                "symbol": "MNQ",
                "resulting_position": srv._flat_position(),
                "daily_pnl": 0.0,
                "daily_trades": 0,
                "phase": "SIM_LOG_ONLY",
                "origin": "OPERATOR",
                "bridge": {
                    "signal_id": None,
                    "risk_approval_status": sc.RISK_UNAPPROVED,
                    "note": "operator reset_session: daily P&L and"
                            " trade count zeroed durably; the"
                            " journal history above this row is"
                            " preserved as evidence, never edited",
                },
            }
            return self._journal("SESSION_RESET", entry)

    # -- recorded price tape (Amendment A1) ------------------------------

    def _now_et(self) -> datetime:
        """The bridge's current instant in ET, via the clock seam."""
        et = _to_et(self._now_fn())
        return et if et is not None else datetime.now(ET_ZONE)

    def _record_tape(self, price: float,
                     source_et: Optional[datetime]) -> None:
        """Record one supplied price on the durable tape. The tape is
        the bridge's own price history: the scheduler's exit price and
        the recovery pass's verifiable-price search both read it, and
        because it lives in the journal DB it survives a restart."""
        self._db.execute(
            "INSERT INTO bridge_price_tape"
            " (price, source_epoch, source_ts, recorded_ts)"
            " VALUES (?, ?, ?, ?)",
            (float(price),
             source_et.timestamp() if source_et is not None else None,
             source_et.isoformat() if source_et is not None else None,
             _now_iso()))
        self._db.commit()

    def _last_tape(self) -> Optional[Dict[str, Any]]:
        row = self._db.execute(
            "SELECT price, source_epoch, source_ts, recorded_ts"
            " FROM bridge_price_tape"
            " ORDER BY seq DESC LIMIT 1").fetchone()
        return dict(row) if row is not None else None

    # -- feed truth labeling (Dec 17, 2026) -----------------------------
    # The status surface said LOCAL_ONLY in prose but carried no
    # last-price / source-ts / age / stale fields, and bracket exits
    # (STOP_LOSS / TAKE_PROFIT) journaled no trigger or feed evidence
    # at all — the Dec 16 stop row and the (never-yet-fired live)
    # target route were indistinguishable from a live-feed fill.
    # These helpers state the supplied-tape truth in fields a reader
    # (or a test) can check. Labeling only: no exit, price, or risk
    # behavior changes.

    def _staleness_verdict(self, age_seconds) -> Dict[str, Any]:
        """Gate 2A staleness fields for one price age. Uninjected
        bridge: threshold NOT_SET and no verdict (``stale: None``) —
        the same convention the scheduled-exit evidence uses. Age
        unknown is also ``stale: None``, never a fabricated False."""
        threshold = self._staleness_threshold_seconds
        if threshold is None:
            return {"staleness_threshold": "NOT_SET", "stale": None}
        return {
            "staleness_threshold_seconds": float(threshold),
            "stale": None if age_seconds is None
                     else bool(age_seconds > float(threshold)),
        }

    def _feed_truth_locked(self) -> Dict[str, Any]:
        """The bridge's price-feed truth at call time, from its own
        recorded tape: basis, last supplied price, its source
        timestamp, its age against the bridge clock, and the Gate 2A
        stale verdict. ``live_feed`` is always False — this bridge
        reads no market feed; prices arrive supplied by signal
        records / price updates, and a delayed source shows up here
        as age, not as a fresh-looking quote."""
        now_et = self._now_et()
        last = self._last_tape()
        truth: Dict[str, Any] = {
            "price_basis": "SUPPLIED_TAPE",
            "live_feed": False,
            "checked_at_et": now_et.isoformat(),
        }
        if last is None:
            truth.update({
                "last_price": None,
                "price_source_ts": None,
                "price_recorded_ts": None,
                "price_age_seconds": None,
                "age_basis": None,
                "label": "NO_PRICE_SUPPLIED — no price has ever been "
                         "supplied to this bridge; it reads no live "
                         "feed",
            })
            truth.update(self._staleness_verdict(None))
            return truth
        age_seconds = None
        age_basis = None
        if last.get("source_epoch") is not None:
            age_seconds = round(now_et.timestamp()
                                - float(last["source_epoch"]), 3)
            age_basis = "source_ts"
        elif last.get("recorded_ts"):
            recorded_et = _to_et(last["recorded_ts"])
            if recorded_et is not None:
                age_seconds = round(now_et.timestamp()
                                    - recorded_et.timestamp(), 3)
                age_basis = "recorded_ts"
        truth.update({
            "last_price": float(last["price"]),
            "price_source_ts": last.get("source_ts"),
            "price_recorded_ts": last.get("recorded_ts"),
            "price_age_seconds": age_seconds,
            "age_basis": age_basis,
        })
        truth.update(self._staleness_verdict(age_seconds))
        if age_seconds is None:
            age_text = "of unknown age"
        else:
            age_text = f"{age_seconds:.0f}s old"
        verdict = ("STALE" if truth["stale"] is True
                   else "not stale" if truth["stale"] is False
                   else "staleness not judged (threshold NOT_SET)"
                   if self._staleness_threshold_seconds is None
                   else "staleness unknown")
        truth["label"] = (
            "SUPPLIED_TAPE — no live feed is read by this bridge; "
            f"last supplied price is {age_text} ({verdict})")
        return truth

    def _attach_bracket_evidence(self, exit_entry, *,
                                 trigger_price, price_source_ts,
                                 price_age_seconds,
                                 position_before):
        """Attach trigger + feed evidence to a bracket exit entry
        before it is mirrored into the bridge journal, so STOP_LOSS
        and TAKE_PROFIT rows state what price crossed which bracket
        and how old that supplied price was. The engine's own journal
        row is written inside ``_check_bracket_exits`` before this
        runs; the bridge EXIT row is the joined record and carries
        the evidence. Fill model unchanged: fills AT the bracket
        price, zero slippage/fees (Stage 2 stated model)."""
        if not exit_entry \
                or exit_entry.get("order_type") != "BRACKET_EXIT":
            return exit_entry
        pos = position_before or {}
        evidence: Dict[str, Any] = {
            "trigger_price": float(trigger_price),
            "bracket_price": exit_entry.get("fill_price"),
            "sl_price": pos.get("sl_price"),
            "tp_price": pos.get("tp_price"),
            "avg_entry": pos.get("avg_entry"),
            "price_basis": "SUPPLIED_TAPE",
            "price_source_ts": price_source_ts,
            "price_age_seconds": price_age_seconds,
            "fill_basis": "fills AT the bracket price itself "
                          "(Stage 2 stated fill model: zero "
                          "slippage, zero fees); the trigger is the "
                          "supplied tape price that crossed it — the "
                          "bridge reads no market feed",
        }
        evidence.update(self._staleness_verdict(price_age_seconds))
        exit_entry["bracket_exit"] = evidence
        return exit_entry

    # -- Analyst proposal wiring seams (Dec 3, 2026) -------------------
    # Read/write seams for analyst_wiring (flag-gated, proposal-only).
    # They expose the recorded tape and the durable journal; they set
    # no parameter, approve nothing, and write no execution row.

    def recent_tape_points(self, limit: int = 2880) -> list:
        """Recent recorded tape points carrying a source timestamp,
        oldest first. Points supplied without a source timestamp
        cannot be placed in a time bucket and are excluded."""
        with self._lock:
            rows = self._db.execute(
                "SELECT price, source_epoch, source_ts"
                " FROM bridge_price_tape WHERE source_epoch IS NOT NULL"
                " ORDER BY seq DESC LIMIT ?", (int(limit),)).fetchall()
            return [dict(r) for r in reversed(rows)]

    def journal_analyst_entry(self, kind: str,
                              entry: Dict[str, Any]) -> Dict[str, Any]:
        """Journal one Analyst-wiring entry (a range PROPOSAL or its
        error record) in the durable bridge journal."""
        with self._lock:
            return self._journal(kind, entry)

    def last_analyst_proposal(self) -> Optional[Dict[str, Any]]:
        """The most recent ANALYST_RANGE_PROPOSAL journal entry, or
        None — the dedup reference for the proposal wiring."""
        with self._lock:
            row = self._db.execute(
                "SELECT entry FROM bridge_journal WHERE kind = ?"
                " ORDER BY seq DESC LIMIT 1",
                ("ANALYST_RANGE_PROPOSAL",)).fetchone()
            return json.loads(row["entry"]) if row is not None else None

    def _deadline_window_price(self, deadline: datetime
                               ) -> Optional[Dict[str, Any]]:
        """The latest tape price whose SOURCE timestamp falls inside
        the recovery window [deadline − W, deadline] — a verifiable
        deadline price (Amendment A1 §A1.3.2a: recorded by this bridge,
        with its source timestamp, in the durable journal).

        Gate 2A: W (P-A1-2) was ADOPTED at 900 s (founder decision,
        Nov 25, 2026) and is carried by the product bridge; on an
        uninjected bridge (window None) NO price qualifies, and this
        returns None unconditionally."""
        window = self._recovery_window_seconds
        if window is None:
            return None
        hi = deadline.timestamp()
        row = self._db.execute(
            "SELECT price, source_epoch, source_ts FROM bridge_price_tape"
            " WHERE source_epoch IS NOT NULL"
            " AND source_epoch >= ? AND source_epoch <= ?"
            " ORDER BY source_epoch DESC, seq DESC LIMIT 1",
            (hi - float(window), hi)).fetchone()
        return dict(row) if row is not None else None

    # -- operator controls (mirror Stage 2's control surface semantics) ---

    def set_automation_paused(self, paused: bool) -> None:
        """Explicit operator action, mirroring POST /operator/control/
        {pause|resume}. Default state is paused; unpausing is always an
        explicit act, never a side effect of processing a signal."""
        self.server._operator_state["automation_paused"] = bool(paused)

    @property
    def automation_paused(self) -> bool:
        return bool(self.server._operator_state["automation_paused"])

    def open_execution(self) -> Optional[Dict[str, Any]]:
        row = self._db.execute(
            "SELECT * FROM bridge_executions WHERE status = 'OPEN'"
            " ORDER BY created_ts DESC LIMIT 1").fetchone()
        if row is None:
            return None
        return self._get_execution(row["signal_id"])

    # -- journal entry construction (operator-journal schema + bridge) ----

    def _paper_profile_block(self, record):
        """The paper-profile block stamped into a journal entry's
        bridge section: the founder-approved Strategy B profile for B
        records; the generic simulation-parameters note otherwise."""
        if (record or {}).get("strategy_id") == sc.STRATEGY_B:
            return strategy_b_paper_profile_block()
        return {
            "qty": PAPER_PROFILE_QTY,
            "target_r": PAPER_PROFILE_TARGET_R,
            "note": "SIMULATION PARAMETERS — test-scoped defaults"
                    " pending the founder's dollar-risk decisions;"
                    " not a risk approval.",
        }

    def _base_entry(self, record, review, risk_decision, action, **kw):
        entry = {
            "id": str(uuid.uuid4()),
            "ts": _now_iso(),
            "action": action,
            "symbol": (record or {}).get("instrument") or "MNQ",
            "qty": kw.get("qty"),
            "order_type": kw.get("order_type"),
            "limit_price": None,
            "fill_price": kw.get("fill_price"),
            "fill_price_source": kw.get("fill_price_source"),
            "sl_ticks": kw.get("sl_ticks"),
            "tp_ticks": kw.get("tp_ticks"),
            "preset": kw.get("preset"),
            "sl_price": kw.get("sl_price"),
            "tp_price": kw.get("tp_price"),
            "resulting_position": copy.deepcopy(
                self.server._operator_state["position"]),
            "daily_pnl": self.server._operator_state["daily_pnl"],
            "phase": "SIM_LOG_ONLY",
            "origin": "PAPER_BRIDGE",
            "source_alert": {"signal_id": (record or {}).get("signal_id"),
                             "strategy_id": (record or {}).get("strategy_id")},
            "bridge": {
                "signal_id": (record or {}).get("signal_id"),
                "strategy_id": (record or {}).get("strategy_id"),
                "strategy_version": (record or {}).get("strategy_version"),
                "analyst_disposition": (review or {}).get("disposition"),
                "explanation_source": PROVIDER_LABEL,
                "risk_decision": risk_decision,
                "risk_approval_status": sc.RISK_UNAPPROVED,
                "execution_authorization_basis":
                    (risk_decision or {}).get(
                        "execution_authorization_basis"),
                "paper_profile": self._paper_profile_block(record),
                "reason": kw.get("reason"),
            },
        }
        return entry

    def _reject(self, record, review, risk_decision, reason, detail=None):
        risk_decision = dict(risk_decision or {})
        # A caller-specified outcome is preserved: the pre-risk
        # gates (qualification, Analyst) hand in NOT_EVALUATED
        # because risk validation was never reached for those
        # records (protocol section 1.6, chain steps 2-3). Every
        # later caller passes no outcome and records REJECTED,
        # exactly as before.
        risk_decision.setdefault("outcome", "REJECTED")
        risk_decision.update({"reason": reason, "detail": detail,
                              "risk_approval_status": sc.RISK_UNAPPROVED})
        entry = self._base_entry(record, review, risk_decision, "REJECTED",
                                 reason=reason)
        self._journal("REJECTION", entry)
        self._save_execution({
            "signal_id": record.get("signal_id"), "status": "REJECTED",
            "strategy_id": record.get("strategy_id"),
            "record": record, "review": review,
            "risk_decision": risk_decision, "order_entry": entry,
            "exit_entry": None, "reason": reason,
        })
        return {"status": "REJECTED", "reason": reason, "detail": detail,
                "signal_id": record.get("signal_id"), "review": review,
                "risk_decision": risk_decision, "journal_entry": entry}

    def _hold_attended(self, record, review):
        """Strategy A attended-only hold (founder decision, Nov 21,
        2026): the record qualified and passed the Analyst gate, so it
        is journaled with its review — but the bridge never
        auto-executes a Strategy A record, whatever the automation
        state. The hold is deterministic (a property of the strategy,
        not of operator state), so a re-presented A record returns the
        existing hold as a duplicate."""
        detail = ("Strategy A is attended-only under the founder's"
                  " Nov 21, 2026 decision: the bridge reviews and"
                  " journals A records but never auto-executes them;"
                  " any execution is the founder's attended act,"
                  " outside this bridge.")
        risk_decision = {
            "outcome": "HELD",
            "reason": R_HELD_ATTENDED,
            "detail": detail,
            "risk_approval_status": sc.RISK_UNAPPROVED,
        }
        entry = self._base_entry(record, review, risk_decision,
                                 "HELD_ATTENDED_ONLY",
                                 reason=R_HELD_ATTENDED)
        self._journal("HELD", entry)
        self._save_execution({
            "signal_id": record.get("signal_id"), "status": "HELD",
            "strategy_id": record.get("strategy_id"),
            "record": record, "review": review,
            "risk_decision": risk_decision, "order_entry": entry,
            "exit_entry": None, "reason": R_HELD_ATTENDED,
        })
        return {"status": "HELD", "reason": R_HELD_ATTENDED,
                "detail": detail,
                "signal_id": record.get("signal_id"), "review": review,
                "risk_decision": risk_decision, "journal_entry": entry}

    # -- the chain ----------------------------------------------------------

    def execute_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Carry one canonical signal record through the full chain.

        Returns an outcome dict; every outcome is journaled. Never raises
        for a business-rule rejection; raises only for a record so
        malformed it carries no signal_id (nothing to journal against).
        """
        if not isinstance(record, dict) or not record.get("signal_id"):
            raise ValueError("record carries no signal_id; nothing to"
                             " journal against")
        with self._lock:
            return self._execute_record_locked(record)

    def _execute_record_locked(self, record: Dict[str, Any]) -> Dict[str, Any]:
        record = copy.deepcopy(record)
        signal_id = record["signal_id"]

        # 1) Idempotency: a signal_id produces at most one execution.
        #    Executions and deterministic rejections are final; a
        #    state-dependent rejection falls through to re-evaluation
        #    (the earlier rejection remains in the journal).
        existing = self._get_execution(signal_id)
        if existing is not None and (
                existing["status"] in ("OPEN", "CLOSED")
                or existing.get("reason") not in STATE_DEPENDENT_REASONS):
            entry = self._base_entry(
                record, existing.get("review"),
                existing.get("risk_decision"), "DUPLICATE_SIGNAL",
                reason="DUPLICATE")
            self._journal("DUPLICATE", entry)
            return {"status": "DUPLICATE", "signal_id": signal_id,
                    "execution": existing, "journal_entry": entry}

        # 2) Qualification gate — per each strategy's own logic.
        cls = record.get("classification") or {}
        q_status = cls.get("qualification_status")
        direction = cls.get("classification")
        expected = QUALIFIED_STATUS.get(record.get("strategy_id"))
        if expected is None or q_status != expected or direction not in (
                "LONG", "SHORT"):
            # Observability (Dec 17): journal WHY, not just the status.
            # A breakout above the range reads pending_parameters_or_
            # confirmation every minute; without the failed rule/range
            # the founder cannot tell correct WAIT from a dead system.
            _ms = record.get("market_state") or {}
            _failed = [k for k, v in (cls.get("gate_results") or {}).items()
                       if v == "FAIL"]
            _reasons = cls.get("rejection_reasons") or []
            return self._reject(
                record, None, {"outcome": "NOT_EVALUATED"},
                R_NOT_QUALIFIED,
                detail=(f"qualification_status={q_status!r},"
                        f" classification={direction!r}; this bridge only"
                        f" executes records qualified under their own"
                        f" strategy's logic (expected {expected!r} for"
                        f" {record.get('strategy_id')!r});"
                        f" price={_ms.get('price')!r}"
                        f" range={_ms.get('range_low')!r}-{_ms.get('range_high')!r}"
                        f" failed_gates={_failed!r}"
                        f" reasons={_reasons!r}"))

        # 3) Analyst review — the record is reviewed exactly as emitted.
        review = self.analyst.review_signal(copy.deepcopy(record))
        if review.get("disposition") not in PROCEEDING_DISPOSITIONS:
            return self._reject(
                record, review, {"outcome": "NOT_EVALUATED"},
                R_ANALYST_BLOCKED,
                detail=(f"Analyst disposition"
                        f" {review.get('disposition')!r}; contradictions:"
                        f" {review.get('contradictions')}; missing:"
                        f" {review.get('missing_fields')}"))

        # 3b) Strategy A is attended-only (founder decision, Nov 21,
        #     2026): it has qualified and passed the Analyst gate, so
        #     it is journaled — as a hold, never an auto-execution.
        if record.get("strategy_id") == sc.STRATEGY_A:
            return self._hold_attended(record, review)

        # 4) Risk validation — Stage 2 bounds + the paper profile.
        state = self.server._operator_state
        risk: Dict[str, Any] = {
            "paper_profile_qty": PAPER_PROFILE_QTY,
            "max_order_qty": self.server.MAX_ORDER_QTY,
            "max_bracket_ticks": self.server.MAX_BRACKET_TICKS,
            "risk_approval_status": sc.RISK_UNAPPROVED,
        }
        is_b = record.get("strategy_id") == sc.STRATEGY_B
        if is_b:
            risk["strategy_b_paper_profile"] = \
                strategy_b_paper_profile_block()
            # Best-effort planned-risk computation (pure arithmetic on
            # the record's own fields, no decision taken here) so that
            # even a state-gate rejection of a B record journals the
            # breakdown. The authoritative computation — and the cap
            # decision — happens at step 4b below, once the stop has
            # been validated.
            _risk_in = record.get("risk") or {}
            _entry_peek = _risk_in.get("proposed_entry")
            if not isinstance(_entry_peek, (int, float)) \
                    or isinstance(_entry_peek, bool):
                _entry_peek = (record.get("market_state") or {}).get("price")
            _stop_peek = _risk_in.get("structural_stop")
            if isinstance(_entry_peek, (int, float)) \
                    and not isinstance(_entry_peek, bool) \
                    and isinstance(_stop_peek, (int, float)) \
                    and not isinstance(_stop_peek, bool) \
                    and abs(_entry_peek - _stop_peek) > 0:
                risk["planned_risk"] = _b_planned_risk(
                    int(round(abs(_entry_peek - _stop_peek)
                              / TICK_POINTS)))
        if is_b and self._consistency_block is None:
            # J6 correction (Nov 25, 2026): exit-mirror
            # reconciliation at the entry seam. The startup check
            # (Item D + surface (d)) covers the previous process;
            # this pass covers THIS process: an engine-booked exit
            # whose bridge mirror failed mid-session leaves the
            # execution row OPEN, and the divergence is detected
            # here — journaled, with the consistency block raised —
            # before any new entry is evaluated. A healthy state
            # passes with no journal trace.
            self._reconcile_exit_mirror_locked()
        if is_b:
            # J5 correction (Nov 25, 2026): the CME full-day
            # holiday gate. The record's session date is derived by
            # the bridge's own rule (its data timestamp, in ET).
            # A listed full-day closure is not a session day — no
            # session exists — so the entry is refused fail-closed
            # and journaled. The reason is deterministic for the
            # record (its session date never changes), so a
            # re-presentation returns this rejection as a duplicate.
            # A session date that cannot be derived cannot be
            # proven a holiday and is not refused on this ground;
            # every other gate still applies.
            session_date = self._session_date_et({"record": record})
            if session_date is not None and \
                    mc.is_cme_full_day_holiday(session_date):
                return self._reject(
                    record, review, risk, R_HOLIDAY_SESSION_CLOSED,
                    detail=(f"the record's session date"
                            f" {session_date.isoformat()} is a CME"
                            f" full-day holiday"
                            f" ({mc.cme_holiday_name(session_date)});"
                            f" no session exists on that date, so no"
                            f" Strategy B entry is accepted"
                            f" (market_calendar, J5 correction)"))
        if is_b and self._recovery_block is not None:
            # Amendment A1 Mechanism 2: a past-deadline Strategy B
            # position is unrecovered; new automated entries stay
            # blocked until its recovery exit closes it. The block is
            # state-dependent — the same record may be re-presented
            # after recovery completes and is then re-evaluated.
            return self._reject(
                record, review, risk, R_RECOVERY_BLOCK,
                detail=("a Strategy B position from session"
                        f" {self._recovery_block['session_date']} is"
                        " past its 15:30 ET deadline and has not been"
                        " closed by restart recovery; new automated"
                        " entries stay blocked until it closes"
                        " (Amendment A1 Mechanism 2)"))
        if is_b and self._consistency_block is not None:
            # Final review round, Item D: the startup consistency
            # check found the engine's state and the bridge journal
            # in disagreement. Entries stay blocked for the life of
            # this bridge — the divergence is resolved or
            # founder-reviewed, never silently absorbed. The block
            # is state-dependent: a later bridge over corrected
            # records re-evaluates on merits.
            return self._reject(
                record, review, risk, R_CONSISTENCY_BLOCK,
                detail=("the startup consistency check found the"
                        " Stage 2 engine's state and the bridge"
                        " journal in disagreement (journaled as"
                        " ENGINE_BRIDGE_INCONSISTENCY); new automated"
                        " entries stay blocked until the divergence"
                        " is resolved or founder-reviewed"))
        if state["kill_switch"]:
            return self._reject(record, review, risk, R_KILL_SWITCH)
        if state["automation_paused"]:
            return self._reject(
                record, review, risk, R_AUTOMATION_PAUSED,
                detail="automation_paused is True (Stage 2 default); an"
                       " explicit operator resume is required before any"
                       " simulated execution")
        if self.open_execution() is not None:
            return self._reject(
                record, review, risk, R_POSITION_OPEN,
                detail="the Stage 2 engine holds a single position; a"
                       " second strategy position is never merged into"
                       " the same book")

        risk_in = record.get("risk") or {}
        market = record.get("market_state") or {}
        entry_ref = risk_in.get("proposed_entry")
        if not isinstance(entry_ref, (int, float)):
            entry_ref = market.get("price")
        stop = risk_in.get("structural_stop")
        if not isinstance(stop, (int, float)) or isinstance(stop, bool):
            return self._reject(
                record, review, risk, R_EXIT_MISSING,
                detail="record carries no structural stop; without it"
                       " no planned risk can be computed and no bracket"
                       " can be set — the bridge never invents exits")
        if not isinstance(entry_ref, (int, float)) or isinstance(
                entry_ref, bool):
            return self._reject(
                record, review, risk, R_EXIT_INVALID,
                detail="record carries no numeric entry reference price")
        stop_distance = abs(entry_ref - stop)
        if stop_distance <= 0 or (direction == "LONG" and stop >= entry_ref) \
                or (direction == "SHORT" and stop <= entry_ref):
            return self._reject(
                record, review, risk, R_EXIT_INVALID,
                detail=(f"structural stop {stop} is not beyond the entry"
                        f" reference {entry_ref} for a {direction}"))
        stop_ticks = int(round(stop_distance / TICK_POINTS))
        risk.update({
            "entry_reference": entry_ref, "structural_stop": stop,
            "stop_distance_points": stop_distance,
            "stop_ticks": stop_ticks,
        })
        if is_b:
            # 4b) Founder-approved Strategy B profile (Nov 21, 2026).
            #     Target: the opposite 15-minute range boundary, from
            #     the record's OWN range fields — for a LONG the range
            #     high, for a SHORT the range low. If the record lacks
            #     the range data, the exit framework is incomplete:
            #     reject; never invent a target, and never fall back
            #     to a derived R target for Strategy B.
            # Breakout (Dec 17): measured-move target carried on the
            # record; reversal: opposite boundary. Never invented here.
            if market.get("setup_mode") == "BREAKOUT" and isinstance(
                    market.get("target_price"), (int, float)):
                target = market.get("target_price")
            else:
                target = market.get("range_high") if direction == "LONG" \
                    else market.get("range_low")
            if not isinstance(target, (int, float)) \
                    or isinstance(target, bool) \
                    or (direction == "LONG" and target <= entry_ref) \
                    or (direction == "SHORT" and target >= entry_ref):
                return self._reject(
                    record, review, risk, R_EXIT_MISSING,
                    detail=(f"Strategy B record lacks the range data"
                            f" its founder-approved exit framework"
                            f" needs: market_state.range_high="
                            f"{market.get('range_high')!r},"
                            f" range_low={market.get('range_low')!r}"
                            f" for a {direction} from {entry_ref}; the"
                            f" target must be the opposite range"
                            f" boundary taken from the record itself —"
                            f" the bridge never invents a target and"
                            f" never falls back to a derived R target"
                            f" for Strategy B"))
            target_ticks = int(round(abs(target - entry_ref)
                                     / TICK_POINTS))
            planned = _b_planned_risk(stop_ticks)
            risk.update({
                "target_ticks": target_ticks,
                "target": target,
                "target_derivation": ("measured move from broken boundary" if market.get("setup_mode") == "BREAKOUT" else "opposite 15-minute range boundary") +
                                     " from the record's own range"
                                     " fields (founder-approved"
                                     " Strategy B paper profile,"
                                     " Nov 21, 2026)",
                "planned_risk": planned,
            })
            if planned["total"] > B_PAPER_RISK_CAP_DOLLARS:
                return self._reject(
                    record, review, risk, R_RISK_CAP,
                    detail=(f"planned risk ${planned['total']:.2f}"
                            f" exceeds the founder-approved Strategy B"
                            f" paper cap of"
                            f" ${B_PAPER_RISK_CAP_DOLLARS:.2f} (stop"
                            f" ${planned['stop_dollars']:.2f} + est."
                            f" fees ${planned['est_fees']:.2f} + est."
                            f" slippage ${planned['est_slippage']:.2f});"
                            f" the setup is rejected and journaled,"
                            f" never resized — the stop is used exactly"
                            f" as recorded"))
        else:
            # Generic path (legacy paper profile): target derived at
            # 1R from the record's own structural stop. Under the
            # current founder scope no record reaches this branch —
            # Strategy B uses its structural target above and Strategy
            # A is held at step 3b — it is retained unchanged as the
            # guard for any future founder-authorized profile.
            target_ticks = int(round(
                stop_distance * PAPER_PROFILE_TARGET_R / TICK_POINTS))
            risk.update({
                "target_ticks": target_ticks,
                "target_derivation": f"{PAPER_PROFILE_TARGET_R}R from"
                                     " the record's own structural"
                                     " stop (paper-profile parameter)",
            })
        if PAPER_PROFILE_QTY > self.server.MAX_ORDER_QTY:
            return self._reject(record, review, risk, R_RISK_BOUND,
                                detail="paper profile qty exceeds"
                                       " MAX_ORDER_QTY")
        if stop_ticks > self.server.MAX_BRACKET_TICKS or \
                target_ticks > self.server.MAX_BRACKET_TICKS:
            return self._reject(
                record, review, risk, R_RISK_BOUND,
                detail=(f"bracket {max(stop_ticks, target_ticks)} ticks"
                        f" exceeds Stage 2 ceiling"
                        f" MAX_BRACKET_TICKS={self.server.MAX_BRACKET_TICKS}"))

        # 4c) Operational risk-approval gate (§2A candidate correction,
        #     Dec 2, 2026 — see the module docstring). Consulted
        #     IMMEDIATELY BEFORE simulated execution, after every other
        #     gate and the full risk validation above: the operator
        #     state's risk_approval_status — the same field the Analyst
        #     risk gate reads — must be APPROVED, or this bridge must
        #     hold an explicit test-scoped authorization. The standing
        #     state is UNAPPROVED (the field is absent from the
        #     operator state; nothing in production writes it), so a
        #     production-constructed bridge rejects here even after an
        #     operator resume. The rejection is state-dependent: a
        #     re-presented record re-evaluates if the state changes.
        #     Mechanism candidate (Dec 2, 2026): the approval is now
        #     validated through evaluate_risk_approval — whenever an
        #     approval RECORD is present it must be in scope and
        #     unexpired; an expired approval is transitioned back to
        #     UNAPPROVED here (lazy expiry) and the transition is
        #     journaled. A bare APPROVED field with no record keeps
        #     the §2A field-only semantics.
        approval_ok, approval_check, _approval_record = \
            evaluate_risk_approval(state, self._now_et())
        if approval_check == APPROVAL_CHECK_EXPIRED:
            expired = expire_risk_approval(state)
            if expired is not None:
                self._journal("RISK_APPROVAL_EXPIRED", {
                    "ts": _now_iso(),
                    "action": "RISK_APPROVAL_EXPIRED",
                    "actor": expired.get("actor"),
                    "approved_at": expired.get("approved_at"),
                    "expires_at": expired.get("expires_at"),
                    "scope": expired.get("scope"),
                    "basis": expired.get("basis"),
                    "detail": "operational risk approval expired;"
                              " operator state returned to"
                              " UNAPPROVED at the step-4c gate"
                              " (lazy expiry transition)",
                })
        operational_approval = approval_ok
        risk["risk_approval_check"] = approval_check
        if not operational_approval \
                and not self._test_execution_authorization:
            risk["execution_authorization_basis"] = None
            risk["risk_approval_consulted"] = \
                state.get("risk_approval_status") or sc.RISK_UNAPPROVED
            return self._reject(
                record, review, risk, R_RISK_NOT_APPROVED,
                detail=("operational risk approval is not APPROVED"
                        " (risk_approval_status="
                        f"{risk['risk_approval_consulted']}; approval"
                        f" check: {approval_check}); no"
                        " simulated execution may proceed on a"
                        " qualified record alone — qualification is"
                        " the Strategy B parameter approval, not an"
                        " operational risk approval — and this bridge"
                        " holds no test-scoped execution authorization"
                        " (§2A candidate correction)"))
        risk["execution_authorization_basis"] = \
            "OPERATIONAL_RISK_APPROVAL" if operational_approval \
            else "TEST_SCOPED"
        # Session window in force at execution (Dec 16, 2026): an
        # evening approval (expiry 04:00 ET) flattens 04:00 ET; a day
        # approval / test-scoped fill keeps the 15:30 ET flatten.
        _exp = _approval_instant((_approval_record or {}).get("expires_at")) \
            if operational_approval else None
        risk["session_window"] = session_window_for_expiry(_exp) \
            if _exp is not None else "DAY"
        risk["flatten_deadline_et"] = \
            _exp.astimezone(ET_ZONE).isoformat() if _exp is not None else None
        # Evening last entry 03:45 ET (mirror of day 15:15): no new
        # evening entry in the final 15 minutes before flatten.
        _now_et = self._now_et()
        if risk["session_window"] == "EVENING" and \
                B_PAPER_EVENING_LAST_ENTRY_ET <= _now_et.time() \
                < B_PAPER_EVENING_TIME_EXIT_ET:
            return self._reject(
                record, review, risk, R_RISK_NOT_APPROVED,
                detail=("evening last entry 03:45 ET has passed;"
                        " flatten is 04:00 ET"))

        # 5) Simulated execution through the real Stage 2 engine. The
        # tape is set from the record's own price via the licensed-feed seam
        # (TradingView PRICE ingestion disabled Dec 20 2026); the fill is therefore the
        # record's price, marked SIMULATED in the journal.
        srv = self.server
        srv.market_feed_set_live_price(float(entry_ref), source="supplied:paper-bridge")
        # The fill price is a price supplied to the bridge: record it
        # on the durable tape (source: the record's own data
        # timestamp) so the scheduler and the recovery pass read one
        # history.
        self._record_tape(float(entry_ref),
                          _to_et(record.get("data_timestamp")))
        order = srv.OperatorOrder(
            action="BUY" if direction == "LONG" else "SELL",
            symbol="MNQ", qty=PAPER_PROFILE_QTY, order_type="MARKET",
            sl_ticks=stop_ticks, tp_ticks=target_ticks,
            preset="STRATEGY_B_PAPER_PROFILE" if is_b
            else "PAPER_PROFILE_1R")
        try:
            result = _run(srv._execute_order(
                order, origin="AUTO",
                source_alert={"signal_id": signal_id,
                              "strategy_id": record.get("strategy_id"),
                              "source": "paper_bridge"}))
        except Exception as exc:  # engine safety chain raised (HTTPException)
            detail = getattr(exc, "detail", None) or str(exc)
            return self._reject(record, review, risk, R_ENGINE_BLOCKED,
                                detail=f"Stage 2 safety chain: {detail}")
        order_entry = copy.deepcopy(result["order"])
        order_entry["fill_price_source"] = "SIMULATED"
        order_entry["origin"] = "PAPER_BRIDGE"
        order_entry["source_alert"] = {
            "signal_id": signal_id,
            "strategy_id": record.get("strategy_id"),
            "source": "paper_bridge"}
        risk["outcome"] = "EXECUTED" if result.get("journal_ok") else \
            "EXECUTED_JOURNAL_FAILED"
        order_entry["bridge"] = {
            "signal_id": signal_id,
            "strategy_id": record.get("strategy_id"),
            "strategy_version": record.get("strategy_version"),
            "analyst_disposition": review.get("disposition"),
            "explanation_source": PROVIDER_LABEL,
            "risk_decision": risk,
            "risk_approval_status": sc.RISK_UNAPPROVED,
            # §2A: what authorized THIS simulated execution — a
            # test-scoped authorization or an operational approval.
            # Distinct from risk_approval_status above, which stays
            # UNAPPROVED for a test-scoped fill by design.
            "execution_authorization_basis":
                risk.get("execution_authorization_basis"),
            "paper_profile": self._paper_profile_block(record),
            "reason": None,
        }
        self._journal("EXECUTION", order_entry)
        self._save_execution({
            "signal_id": signal_id, "status": "OPEN",
            "strategy_id": record.get("strategy_id"),
            "record": record, "review": review, "risk_decision": risk,
            "order_entry": order_entry, "exit_entry": None,
            "reason": None,
        })
        if not result.get("journal_ok"):
            # Stage 2 finding-3 semantics: never a clean success when
            # the journal failed; the engine has already halted
            # automation. Surface it as its own outcome.
            return {"status": "EXECUTED_JOURNAL_FAILED",
                    "reason": R_JOURNAL_FAILED, "signal_id": signal_id,
                    "review": review, "risk_decision": risk,
                    "order": order_entry}
        # Stage 1 shadow mode (Dec 4, 2026): the decision is APPROVED
        # and the paper execution is booked — mirror it as a shadow
        # intent for the host agent / Sim101 path. Flag-gated; a
        # shadow failure is journaled here and NEVER changes the
        # paper outcome above.
        if sm.shadow_enabled():
            try:
                self._emit_shadow_intent(record, review, risk,
                                         order_entry, _approval_record)
            except Exception as exc:  # shadow must never break paper
                self._journal("SHADOW_EMIT_FAILED", {
                    "ts": _now_iso(), "action": "SHADOW_EMIT_FAILED",
                    "bridge": {"signal_id": signal_id,
                               "strategy_id": record.get("strategy_id")},
                    "detail": (f"shadow intent emission failed: {exc!r};"
                               " the paper execution stands; the shadow"
                               " path records the failure rather than"
                               " hiding it")})
        return {"status": "EXECUTED", "signal_id": signal_id,
                "review": review, "risk_decision": risk,
                "order": order_entry}

    # -- position lifecycle -------------------------------------------------

    def on_price(self, price: float, ts=None) -> Optional[Dict[str, Any]]:
        """Drive the Stage 2 bracket-exit engine with a tape price.

        Returns the mirrored exit entry if an exit fired, else None.
        A bracket exit fills at the bracket price (Stage 2's stated
        fill model), marked SIMULATED. ``ts`` is the price update's
        timestamp (datetime or ISO-8601 string; naive read as UTC):
        when supplied, the founder-approved Strategy B time exit is
        also evaluated — a B position still open on an update stamped
        at or after 15:30 ET on its session date closes at that
        update's price with exit reason TIME_EXIT. Without ``ts`` no
        time evaluation is possible and none is attempted.

        Amendment A1 routing: every supplied price is first recorded
        on the durable tape. While a restart-recovery block is active
        (Mechanism 2), a price that does not fire a bracket exit
        routes through recovery resolution — never through the plain
        evaluator — so a post-restart closure is labeled TIME_EXIT
        only when a verifiable deadline-window price qualifies, and
        LATE_EXIT_EXCEPTION otherwise. A ``ts`` that is supplied but
        unparseable is journaled as a PRICE_TIME_GAP (visible, never
        silent) and the price is then treated as timestamp-less.

        Deviation band / tape re-anchor: a price farther than the
        1,000-tick band from the last accepted tape price rejects
        (PRICE_DEVIATION_REJECTED) — unless that reference is stale
        beyond the Gate 2A 900 s threshold and this is the third
        consecutive supplied price mutually within the band of the
        previous candidates, in which case it is accepted as the new
        reference (journaled TAPE_REANCHORED) and evaluated normally,
        so a crossed stop fires instead of wedging on a stranded
        reference forever.
        """
        # Input validation (Nov 27, 2026), defense in depth: the HTTP
        # route already rejects invalid prices with a 422; a price
        # arriving here from any other caller that is not a finite
        # positive number (zero, negative, NaN, +/-infinity) is not a
        # real print — it is never recorded on the tape and never
        # drives an exit evaluation. NaN needs the explicit isfinite
        # check: every comparison against NaN is False, so a bare
        # ``<= 0`` guard would wave it through.
        _p = float(price)
        # The deviation decision, the re-anchor candidate state, and
        # the exit evaluation run under one lock hold: the pipeline
        # route and the background exit monitor can supply prices
        # from different threads, and candidate counting must see
        # prints in one serialized order. ``_lock`` is an RLock and
        # ``_on_price_locked`` already ran under it.
        with self._lock:
            if not math.isfinite(_p) or _p <= 0:
                # Not a real print; it also breaks any run of
                # consecutive re-anchor candidates.
                self._clear_reanchor_candidates()
                return None
            # Deviation band (G1 completion, Nov 27, 2026): a finite,
            # positive price can still be an implausible print — a
            # typo, a feed spike, a wrong instrument. A price farther
            # than MAX_PRICE_DEVIATION_POINTS from the last ACCEPTED
            # tape price is rejected and journaled
            # (PRICE_DEVIATION_REJECTED) before it can touch the tape,
            # the live-price display, or any exit evaluation. The
            # first price after startup has no reference and is
            # accepted as the reference.
            #
            # Tape re-anchor (Dec 15, 2026 wedge): that guard alone
            # wedges permanently once the market legitimately moves
            # more than the band from a stranded reference — rejected
            # prices never move it. Only when the reference is stale
            # beyond the Gate 2A 900 s threshold AND this print is the
            # third consecutive supplied price mutually within the
            # band of the previous candidates is it accepted instead:
            # journaled TAPE_REANCHORED, then recorded on the tape and
            # evaluated normally below (a crossed stop fires). Every
            # other out-of-band print rejects exactly as before.
            last = self._last_tape()
            if last is not None:
                reference = float(last["price"])
                deviation = abs(_p - reference)
                if deviation > MAX_PRICE_DEVIATION_POINTS:
                    reanchor, age, basis, candidates = \
                        self._reanchor_candidate(_p, last, ts)
                    if not reanchor:
                        self._journal_price_deviation(
                            _p, reference, deviation)
                        return None
                    self._clear_reanchor_candidates()
                    self._journal_tape_reanchored(
                        _p, reference, deviation, age, basis, candidates)
                else:
                    self._clear_reanchor_candidates()
            else:
                self._clear_reanchor_candidates()
            srv = self.server
            srv.market_feed_set_live_price(float(price), source="supplied:paper-bridge")
            return self._on_price_locked(price, ts)

    def _clear_reanchor_candidates(self) -> None:
        self._reanchor_candidates = []
        self._reanchor_reference = None

    def _tape_age_seconds(self, last: Dict[str, Any], ts):
        """Age of the last accepted tape price against this supplied
        print, as ``(age_seconds, basis)`` — or ``(None, None)`` when
        no age can be established, in which case no re-anchor is
        possible on this print.

        Basis, in order: a parseable supplied timestamp against the
        tape price's own source epoch (both market-clock); else a
        parseable supplied timestamp against the tape row's
        ``recorded_ts`` (the wall-clock instant the bridge accepted
        it — NOT NULL on every tape row); else, when the print
        carries no parseable timestamp, the bridge clock against
        ``recorded_ts`` (both wall-clock). A negative age (supplied
        stamp before the tape stamp) is returned as computed and is
        never stale."""
        supplied_et = _to_et(ts) if ts is not None else None
        recorded_et = _to_et(last.get("recorded_ts")) \
            if last.get("recorded_ts") else None
        if supplied_et is not None:
            if last.get("source_epoch") is not None:
                return (supplied_et.timestamp()
                        - float(last["source_epoch"])), "source_ts"
            if recorded_et is not None:
                return (supplied_et.timestamp()
                        - recorded_et.timestamp()), "recorded_ts"
            return None, None
        if recorded_et is not None:
            return (self._now_et().timestamp()
                    - recorded_et.timestamp()), "recorded_ts_vs_now"
        return None, None

    def _reanchor_candidate(self, price: float, last: Dict[str, Any],
                            ts):
        """Register one out-of-band supplied price as a tape
        re-anchor candidate. Returns ``(reanchor, age, basis,
        candidates)``: ``reanchor`` is True only when the reference
        is stale beyond the Gate 2A threshold and this print
        completes ``TAPE_REANCHOR_CANDIDATES`` consecutive candidates
        mutually within the deviation band. A fresh reference, or an
        age that cannot be established, clears any candidates and
        never re-anchors. A candidate inconsistent with the run so
        far (the run would span more than the band) resets the run,
        restarting it at this print. Candidates gathered against a
        different tape row (the reference moved by another route,
        e.g. an entry fill) are discarded."""
        age, basis = self._tape_age_seconds(last, ts)
        if age is None or age <= GATE2A_STALENESS_THRESHOLD_SECONDS:
            self._clear_reanchor_candidates()
            return False, age, basis, []
        reference_key = (float(last["price"]), last.get("source_epoch"),
                         last.get("recorded_ts"))
        if self._reanchor_reference != reference_key:
            self._reanchor_candidates = []
            self._reanchor_reference = reference_key
        run = self._reanchor_candidates + [price]
        if max(run) - min(run) > MAX_PRICE_DEVIATION_POINTS:
            run = [price]
        self._reanchor_candidates = run
        if len(run) >= TAPE_REANCHOR_CANDIDATES:
            return True, age, basis, list(run)
        return False, age, basis, list(run)

    def _on_price_locked(self, price: float, ts=None) -> Optional[Dict[str, Any]]:
        srv = self.server
        price = float(price)
        update_et = _to_et(ts) if ts is not None else None
        if ts is not None and update_et is None:
            self._journal_price_time_gap(ts)
        self._record_tape(price, update_et)
        position_before = dict(srv._operator_state["position"])
        exit_entry = _run(srv._check_bracket_exits(price))
        if exit_entry:
            age_seconds = None
            if update_et is not None:
                age_seconds = round(
                    self._now_et().timestamp()
                    - update_et.timestamp(), 3)
            self._attach_bracket_evidence(
                exit_entry, trigger_price=price,
                price_source_ts=update_et.isoformat()
                if update_et is not None else None,
                price_age_seconds=age_seconds,
                position_before=position_before)
        if not exit_entry:
            # Bracket levels get first claim on the update (a crossed
            # bracket fills at its own price under the engine's fill
            # model); the time rules apply to a position STILL OPEN
            # after the update's bracket evaluation.
            if self._recovery_block is not None:
                exit_entry = self._recovery_resolve_locked(
                    price, update_et)
            else:
                exit_entry = self._time_exit_locked(price, ts)
            if not exit_entry:
                return None
        return self._mirror_exit_locked(exit_entry)

    def _mirror_exit_locked(self, exit_entry: Dict[str, Any]
                            ) -> Dict[str, Any]:
        """Mirror an engine-booked exit into the bridge journal and
        mark the open execution CLOSED. If the closure resolves a
        restart-recovery block, the block lifts here — the single
        place every exit route (bracket, evaluator, scheduler,
        recovery) passes through."""
        exit_entry = copy.deepcopy(exit_entry)
        exit_entry["fill_price_source"] = "SIMULATED"
        exit_entry["origin"] = "PAPER_BRIDGE"
        open_exec = self.open_execution()
        if open_exec is not None:
            exit_entry["bridge"] = {
                "signal_id": open_exec["signal_id"],
                "strategy_id": open_exec.get("strategy_id"),
                "explanation_source": PROVIDER_LABEL,
                "risk_approval_status": sc.RISK_UNAPPROVED,
                "reason": exit_entry.get("exit_reason"),
            }
            exit_entry["source_alert"] = {
                "signal_id": open_exec["signal_id"],
                "strategy_id": open_exec.get("strategy_id"),
                "source": "paper_bridge"}
            self._journal("EXIT", exit_entry)
            open_exec["status"] = "CLOSED"
            open_exec["exit_entry"] = exit_entry
            self._save_execution(open_exec)
            # Stage 1 shadow mode: record the paper exit in the
            # shadow journal (comparison evidence only). Observation
            # only — a failure here is journaled and never affects
            # the exit it observes.
            if sm.shadow_enabled():
                try:
                    self._observe_shadow_exit(exit_entry)
                except Exception as exc:
                    try:
                        self._journal("SHADOW_EMIT_FAILED", {
                            "ts": _now_iso(),
                            "action": "SHADOW_EXIT_OBSERVE_FAILED",
                            "bridge": {
                                "signal_id": open_exec["signal_id"]},
                            "detail": (f"shadow exit observation"
                                       f" failed: {exc!r}; the paper"
                                       f" exit stands")})
                    except Exception:
                        pass
        if self._recovery_block is not None \
                and self.open_execution() is None:
            self._lift_recovery_block()
        return exit_entry

    def _journal_price_time_gap(self, raw_ts) -> None:
        """A supplied-but-unparseable price timestamp, journaled
        visibly (readiness package §5.2: the gap is part of the
        record, never silent). The price itself is still recorded on
        the tape, without a source timestamp."""
        open_exec = self.open_execution()
        entry = {
            "id": str(uuid.uuid4()),
            "ts": _now_iso(),
            "action": "PRICE_TIME_UNPARSEABLE",
            "symbol": "MNQ",
            "phase": "SIM_LOG_ONLY",
            "origin": "PAPER_BRIDGE",
            "bridge": {
                "signal_id": (open_exec or {}).get("signal_id"),
                "strategy_id": (open_exec or {}).get("strategy_id"),
                "raw_ts": str(raw_ts)[:120],
                "note": "a price update carried a timestamp that"
                        " could not be parsed; the price was"
                        " recorded on the tape without a source"
                        " timestamp and no time evaluation was"
                        " attempted for it",
                "risk_approval_status": sc.RISK_UNAPPROVED,
            },
        }
        self._journal("PRICE_TIME_GAP", entry)

    def _journal_price_deviation(self, price: float, reference: float,
                                 deviation_points: float) -> None:
        """An out-of-band supplied price, journaled visibly (G1: the
        rejection is part of the record, never silent). The price was
        NOT recorded on the tape and never evaluated; the last accepted
        tape price remains the reference for the next update."""
        open_exec = self.open_execution()
        entry = {
            "id": str(uuid.uuid4()),
            "ts": _now_iso(),
            "action": "PRICE_DEVIATION_REJECTED",
            "symbol": "MNQ",
            "phase": "SIM_LOG_ONLY",
            "origin": "PAPER_BRIDGE",
            "bridge": {
                "signal_id": (open_exec or {}).get("signal_id"),
                "strategy_id": (open_exec or {}).get("strategy_id"),
                "rejected_price": price,
                "reference_price": reference,
                "deviation_points": round(deviation_points, 2),
                "deviation_ticks": int(round(
                    deviation_points / TICK_POINTS)),
                "limit_ticks": MAX_PRICE_DEVIATION_TICKS,
                "note": "a supplied price deviated from the last"
                        " accepted tape price by more than the"
                        " deviation band; it was rejected before the"
                        " tape, the live-price display, or any exit"
                        " evaluation",
                "risk_approval_status": sc.RISK_UNAPPROVED,
            },
        }
        self._journal("PRICE_DEVIATION_REJECTED", entry)

    def _journal_tape_reanchored(self, price: float, reference: float,
                                 deviation_points: float,
                                 tape_age_seconds: float, age_basis: str,
                                 candidate_prices: list) -> None:
        """A stale-reference re-anchor, journaled visibly (Dec 15,
        2026 wedge): the last accepted tape price was stale beyond
        the Gate 2A threshold and three consecutive supplied prices
        mutually within the deviation band agreed the market had
        moved, so the third is accepted as the new reference —
        recorded on the tape and run through normal exit evaluation
        by the caller, immediately after this entry. Paper only; no
        risk approval, session, or bracket parameter changes."""
        open_exec = self.open_execution()
        entry = {
            "id": str(uuid.uuid4()),
            "ts": _now_iso(),
            "action": "TAPE_REANCHORED",
            "symbol": "MNQ",
            "phase": "SIM_LOG_ONLY",
            "origin": "PAPER_BRIDGE",
            "bridge": {
                "signal_id": (open_exec or {}).get("signal_id"),
                "strategy_id": (open_exec or {}).get("strategy_id"),
                "old_reference_price": reference,
                "new_reference_price": price,
                "candidate_prices": list(candidate_prices),
                "tape_age_seconds": round(float(tape_age_seconds), 3),
                "age_basis": age_basis,
                "staleness_threshold_seconds":
                    GATE2A_STALENESS_THRESHOLD_SECONDS,
                "deviation_points": round(deviation_points, 2),
                "deviation_ticks": int(round(
                    deviation_points / TICK_POINTS)),
                "limit_ticks": MAX_PRICE_DEVIATION_TICKS,
                "note": "the last accepted tape price was stale"
                        " beyond the Gate 2A threshold and three"
                        " consecutive supplied prices mutually within"
                        " the deviation band agreed the market had"
                        " moved; the third was accepted as the new"
                        " tape reference and evaluated normally"
                        " (paper only)",
                "risk_approval_status": sc.RISK_UNAPPROVED,
            },
        }
        self._journal("TAPE_REANCHORED", entry)

    def _session_date_et(self, exec_row) -> Optional[dt_date]:
        """The open position's session date in America/New_York,
        derived from its record's data timestamp (falling back to the
        execution's creation time)."""
        record = exec_row.get("record") or {}
        for stamp in (record.get("data_timestamp"),
                      exec_row.get("created_ts")):
            et = _to_et(stamp) if stamp else None
            if et is not None:
                return et.date()
        return None

    def _bracket_capped_close(self, price: float, default_reason: str):
        """Recovery bracket cap (Dec 19, 2026): a recovery fill may
        never book beyond the position's own bracket. The phantom
        exit filled 28,059 — above TP 27,847.25 — yet was labeled
        TIME_EXIT; had that position been genuine, the bracket
        would have exited first at TP. Returns (fill_price,
        exit_reason, cap_evidence_or_None): beyond TP the fill is
        TP labeled TAKE_PROFIT, beyond SL the fill is SL labeled
        STOP_LOSS, inside the bracket the price and the caller's
        default reason stand."""
        pos = self.server._operator_state["position"]
        side, sl, tp = pos.get("side"), pos.get("sl_price"), pos.get("tp_price")
        price = float(price)
        capped = reason = None
        if side == "LONG":
            if tp is not None and price >= tp:
                capped, reason = float(tp), "TAKE_PROFIT"
            elif sl is not None and price <= sl:
                capped, reason = float(sl), "STOP_LOSS"
        elif side == "SHORT":
            if tp is not None and price <= tp:
                capped, reason = float(tp), "TAKE_PROFIT"
            elif sl is not None and price >= sl:
                capped, reason = float(sl), "STOP_LOSS"
        if capped is None:
            return price, default_reason, None
        return capped, reason, {
            "tape_price": price,
            "bracket_price": capped,
            "capped_fill_price": capped,
            "uncapped_reason": default_reason,
            "note": "recovery tape price was beyond the position"
                    " bracket; the fill is capped at the bracket"
                    " price and labeled by the bracket that would"
                    " have exited first (Dec 19, 2026)",
        }

    def _book_close_locked(self, price: float, exit_reason: str,
                           evidence_key: str, evidence: Dict[str, Any]
                           ) -> Dict[str, Any]:
        """Close the engine's open position AT ``price`` under
        ``exit_reason``, booked through the engine's own
        P&L/journal/persist helpers in the same operator-journal
        shape as a bracket exit, with the caller's evidence block
        attached under ``evidence_key`` (``time_exit`` or
        ``late_exit_exception`` — the Amendment A1 labeling rule keeps
        the two keys, and the two reasons, distinct). Returns the
        booked entry, NOT yet mirrored into the bridge journal —
        callers pass it through :meth:`_mirror_exit_locked`."""
        srv = self.server

        async def _close_async():
            p = srv._operator_state["position"]
            pnl = srv._pnl_for_close(p["side"], p["avg_entry"],
                                     float(price), p["qty"])
            srv._operator_state["daily_pnl"] = round(
                srv._operator_state["daily_pnl"] + pnl, 2)
            entry = {
                "id": str(uuid.uuid4()),
                "ts": _now_iso(),
                "action": f"EXIT_{p['side']}",
                "symbol": "MNQ",
                "qty": p["qty"],
                "order_type": exit_reason,
                "limit_price": None,
                "fill_price": float(price),
                "exit_reason": exit_reason,
                "exit_pnl": round(pnl, 2),
                "resulting_position": srv._flat_position(),
                "daily_pnl": srv._operator_state["daily_pnl"],
                "phase": "SIM_LOG_ONLY",
                "origin": "ENGINE",
                "source_alert": None,
                evidence_key: evidence,
            }
            srv._operator_state["position"] = srv._flat_position()
            await srv._journal_operator(entry)
            await srv._persist_operator_state()
            return entry

        return _run(_close_async())

    def _open_b_position_locked(self):
        """(open execution, engine position) when a Strategy B
        position is genuinely open, else (None, None)."""
        open_exec = self.open_execution()
        if open_exec is None \
                or open_exec.get("strategy_id") != sc.STRATEGY_B:
            return None, None
        pos = self.server._operator_state["position"]
        if not pos.get("side") or not pos.get("qty"):
            return None, None
        return open_exec, pos

    def _time_exit_locked(self, price: float, ts) -> Optional[Dict[str, Any]]:
        """Founder-approved Strategy B time exit (Nov 21, 2026) —
        the supplied-price evaluator route.

        If the open position is a Strategy B position and the supplied
        price update is stamped at or after 15:30 ET on the position's
        session date, close the position AT THE UPDATE'S PRICE and
        return the exit entry (exit reason TIME_EXIT). Strategy A
        positions are unaffected (the B profile is B-only; in any
        case the bridge never holds an A position — A records are
        held, not executed). Returns None when the rule does not fire.

        Labeling (Amendment A1): this route is reached only for a
        position this process has held continuously — while a
        restart-recovery block is active, ``_on_price_locked`` routes
        through recovery resolution instead, so no post-restart
        closure is ever labeled here. The evidence carries
        ``mechanism: "SUPPLIED_PRICE"`` so the three TIME_EXIT routes
        (this evaluator, the scheduler, a qualified recovery) are
        distinguishable in the journal.
        """
        if ts is None:
            return None
        open_exec, _pos = self._open_b_position_locked()
        if open_exec is None:
            return None
        update_et = _to_et(ts)
        session_date = self._session_date_et(open_exec)
        if update_et is None or session_date is None:
            return None
        if mc.is_cme_full_day_holiday(session_date):
            # J5 correction (Nov 25, 2026): the position's session
            # date is a listed CME full-day closure — not a session
            # day, so no session deadline exists for this route to
            # fire on. The position remains open and visible; a
            # past-deadline position is restart recovery's case.
            return None
        deadline = self._deadline_for(open_exec)
        if deadline is None or update_et < deadline:
            return None
        age_seconds = round(self._now_et().timestamp()
                            - update_et.timestamp(), 3)
        evidence = {
            "rule": "flatten deadline on the position's session"
                    " (15:30 ET day session / 04:00 ET evening"
                    " session 18:00-04:00 ET, founder rulings"
                    " Nov 21 + Dec 16, 2026; Strategy B paper"
                    " profile)",
            "mechanism": "SUPPLIED_PRICE",
            "session_date": session_date.isoformat(),
            "deadline_et": deadline.isoformat(),
            "update_ts_et": update_et.isoformat(),
            "price": float(price),
            "price_source_ts": update_et.isoformat(),
            "price_age_seconds": age_seconds,
            "price_basis": "SUPPLIED_TAPE",
            "fill_basis": "the supplied update price; the"
                          " bridge reads no market feed",
        }
        evidence.update(self._staleness_verdict(age_seconds))
        return self._book_close_locked(price, "TIME_EXIT",
                                       "time_exit", evidence)

    # -- Amendment A1 Mechanism 1: the scheduled 15:30 ET exit -----------

    def _scheduled_exit_locked(self, now_et: datetime
                               ) -> Optional[Dict[str, Any]]:
        """Mechanism 1 (Amendment A1 §A1.3.1): on a scheduler tick at
        or past 15:30 ET on the open B position's OWN session date,
        close it at the most recent price supplied to the bridge.

        A prior-session position is never this mechanism's case (it
        belongs to the startup recovery pass), and while a recovery
        block is active the scheduler does not touch the position.
        Bracket exits keep priority: the engine's bracket check runs
        first at the most recent supplied price, exactly as in the
        supplied-price ordering. The exit executes regardless of the
        last price's age — staleness never blocks it (Amendment A1
        §A1.3.1); staleness is journaled as a data-quality fact: on
        the product bridge, which carries the Gate 2A-adopted
        threshold (900 s, Nov 25, 2026), the age is recorded with
        ``staleness_threshold_seconds`` and a stale/not-stale
        verdict; on an uninjected bridge, with
        ``staleness_threshold: "NOT_SET"`` and no verdict."""
        if self._recovery_block is not None:
            return None
        open_exec, _pos = self._open_b_position_locked()
        if open_exec is None:
            return None
        session_date = self._session_date_et(open_exec)
        if session_date is None:
            return None
        if mc.is_cme_full_day_holiday(session_date):
            # J5 correction (Nov 25, 2026): a listed CME full-day
            # closure is not a session day — Mechanism 1 does not
            # treat it as one and does not fire. (The entry gate
            # refuses new holiday-session records, so this guards a
            # position whose stored session date is a holiday —
            # e.g. one opened before the calendar existed. It stays
            # open and visible; restart recovery owns it.)
            return None
        deadline = self._deadline_for(open_exec)
        # Fire at/past the flatten deadline (15:30 day / 04:00
        # evening, which crosses midnight). A tick a full session
        # later is a prior-session position — restart recovery's
        # case, never the scheduler's.
        if deadline is None or now_et < deadline \
                or now_et >= deadline + timedelta(hours=12):
            return None
        last = self._last_tape()
        if last is None:
            # No price has ever been supplied to this bridge; there
            # is no honest price to close at, and an exit cannot be
            # booked without one. The deadline miss is journaled as
            # an exception fact (once per process — final review
            # round, Item A) and the position remains open and
            # visible; it is never closed at an invented price. (An
            # open position's own fill is recorded on the tape at
            # execution, so an empty tape means the tape itself was
            # lost — a state the journal must state, not absorb.)
            self._journal_scheduled_exit_no_price(
                open_exec, session_date, deadline, now_et)
            return None
        price = float(last["price"])
        position_before = dict(
            self.server._operator_state["position"])
        exit_entry = _run(self.server._check_bracket_exits(price))
        if exit_entry:
            bracket_age = None
            if last.get("source_epoch") is not None:
                bracket_age = round(now_et.timestamp()
                                    - float(last["source_epoch"]), 3)
            self._attach_bracket_evidence(
                exit_entry, trigger_price=price,
                price_source_ts=last.get("source_ts"),
                price_age_seconds=bracket_age,
                position_before=position_before)
            return self._mirror_exit_locked(exit_entry)
        age_seconds = None
        if last.get("source_epoch") is not None:
            age_seconds = round(deadline.timestamp()
                                - float(last["source_epoch"]), 3)
        evidence: Dict[str, Any] = {
            "rule": "15:30 ET on the position's session date"
                    " (founder-approved Strategy B paper profile,"
                    " Nov 21, 2026; Amendment A1 Mechanism 1)",
            "mechanism": "SCHEDULED",
            "session_date": session_date.isoformat(),
            "deadline_et": deadline.isoformat(),
            "exit_ts_et": now_et.isoformat(),
            "price": price,
            "price_source_ts": last.get("source_ts"),
            "price_age_seconds": age_seconds,
            "price_basis": "SUPPLIED_TAPE",
            "fill_basis": "the most recent price supplied to the"
                          " bridge (its recorded tape); the bridge"
                          " reads no market feed and this price is"
                          " not a live market quote",
        }
        if age_seconds is not None and age_seconds < 0:
            # The most recent tape price is stamped AFTER the
            # deadline (e.g. the position's own fill, recorded from
            # a record stamped past 15:30 ET). The computed age is
            # negative; it is journaled as computed — never clamped
            # into a plausible-looking value — and flagged here so
            # no reader mistakes the exit price for a price that
            # existed at the deadline.
            evidence["price_stamped_after_deadline"] = True
        threshold = self._staleness_threshold_seconds
        if threshold is None:
            evidence["staleness_threshold"] = "NOT_SET"
        else:
            evidence["staleness_threshold_seconds"] = float(threshold)
            evidence["stale"] = bool(
                age_seconds is not None and age_seconds > float(threshold))
        entry = self._book_close_locked(price, "TIME_EXIT",
                                        "time_exit", evidence)
        return self._mirror_exit_locked(entry)

    def _journal_scheduled_exit_no_price(
            self, open_exec, session_date, deadline: datetime,
            now_et: datetime) -> None:
        """Final review round, Item A: the 15:30 ET deadline was
        reached on the open position's session date and the bridge's
        recorded tape holds NO price at all. No exit can be booked
        without a price, so the position stays open — and the miss
        is journaled as an exception fact rather than passing
        silently on every tick. Journaled once per (signal, session)
        per process; a later process that still finds the position
        open past its deadline journals its own observation (and the
        startup recovery pass owns the position from there)."""
        key = (open_exec["signal_id"], session_date.isoformat())
        if key in self._no_price_miss_journaled:
            return
        self._no_price_miss_journaled.add(key)
        entry = {
            "id": str(uuid.uuid4()),
            "ts": _now_iso(),
            "action": "SCHEDULED_EXIT_NO_PRICE",
            "symbol": "MNQ",
            "phase": "SIM_LOG_ONLY",
            "origin": "PAPER_BRIDGE",
            "bridge": {
                "signal_id": open_exec["signal_id"],
                "strategy_id": open_exec.get("strategy_id"),
                "session_date": session_date.isoformat(),
                "deadline_et": deadline.isoformat(),
                "tick_ts_et": now_et.isoformat(),
                "note": "the 15:30 ET deadline was reached on the"
                        " position's session date, but no price has"
                        " ever been supplied to the bridge's recorded"
                        " tape; no exit was booked — an exit cannot"
                        " be booked without a price — and the"
                        " position remains open",
                "risk_approval_status": sc.RISK_UNAPPROVED,
            },
        }
        self._journal("SCHEDULED_EXIT_NO_PRICE", entry)

    def tick_time_exit(self, now=None) -> Optional[Dict[str, Any]]:
        """Drive Mechanism 1's scheduler once (see TimeExitScheduler).
        ``now`` is an injectable instant (datetime or ISO string);
        the service loop calls this with no argument."""
        return self.time_exit_scheduler.tick(now)

    # -- Amendment A1 Mechanism 2: startup recovery -----------------------

    def _deadline_for(self, open_exec) -> Optional[datetime]:
        stamped = (open_exec.get("risk_decision") or {}).get(
            "flatten_deadline_et")
        if stamped:
            parsed = _to_et(stamped)
            if parsed is not None:
                return parsed
        session_date = self._session_date_et(open_exec)
        if session_date is None:
            return None
        return datetime.combine(session_date, B_PAPER_TIME_EXIT_ET,
                                tzinfo=ET_ZONE)

    def _journal_recovery_block(self, event: str) -> None:
        block = self._recovery_block or {}
        open_exec = self.open_execution()
        record = (open_exec or {}).get("record") or {}
        risk_decision = {
            "outcome": f"RECOVERY_BLOCK_{event}",
            "reason": R_RECOVERY_BLOCK,
            "detail": ("restart recovery " + event.lower() + ": a"
                       " Strategy B position past its session"
                       " deadline is unrecovered; new automated"
                       " entries are blocked until it closes"
                       if event == "RAISED" else
                       "restart recovery lifted: the past-deadline"
                       " Strategy B position is closed; new automated"
                       " entries are evaluated on their merits again"),
            "risk_approval_status": sc.RISK_UNAPPROVED,
            "recovery_block": dict(block, event=event),
        }
        entry = self._base_entry(record, None, risk_decision,
                                 "RECOVERY_BLOCK", reason=R_RECOVERY_BLOCK)
        entry["bridge"]["recovery_block"] = dict(block, event=event)
        self._journal("RECOVERY_BLOCK", entry)

    def _lift_recovery_block(self) -> None:
        self._journal_recovery_block("LIFTED")
        self._recovery_block = None

    def _startup_recovery(self) -> None:
        """Mechanism 2 (Amendment A1 §A1.3.2): the startup
        reconciliation pass. Runs after rehydration, before any new
        automated entry is accepted.

        An open Strategy B position whose session deadline (15:30 ET
        of its session date) has already passed is detected and
        blocks new automated entries (journaled RECOVERY_BLOCK). If a
        verifiable deadline-window price exists on the recorded tape,
        the position closes immediately at that price — TIME_EXIT,
        ``recovered: true`` — and the block lifts. Otherwise the
        block persists: the position closes at the first price
        supplied after startup, as LATE_EXIT_EXCEPTION, through
        :meth:`_recovery_resolve_locked`. A position whose deadline
        has NOT passed is not this pass's case (Path 2c): no block,
        no exit — Mechanism 1 owns it when the deadline arrives."""
        with self._lock:
            open_exec, _pos = self._open_b_position_locked()
            if open_exec is None:
                return
            deadline = self._deadline_for(open_exec)
            if deadline is None or self._now_et() < deadline:
                return
            session_date = self._session_date_et(open_exec)
            self._recovery_block = {
                "signal_id": open_exec["signal_id"],
                "session_date": session_date.isoformat()
                if session_date else None,
                "deadline_et": deadline.isoformat(),
                "raised_ts": _now_iso(),
                "state": "BLOCKED — RECOVERY PENDING",
            }
            self._journal_recovery_block("RAISED")
            qualified = self._deadline_window_price(deadline)
            if qualified is not None:
                evidence = {
                    "rule": "15:30 ET on the position's session date"
                            " (founder-approved Strategy B paper"
                            " profile, Nov 21, 2026; Amendment A1"
                            " Mechanism 2)",
                    "mechanism": "RESTART_RECOVERY",
                    "recovered": True,
                    "session_date": self._recovery_block["session_date"],
                    "deadline_et": deadline.isoformat(),
                    "price": float(qualified["price"]),
                    "price_source_ts": qualified.get("source_ts"),
                    "price_basis": "SUPPLIED_TAPE",
                    "recovery_window_seconds":
                        float(self._recovery_window_seconds),
                    "fill_basis": "the latest price recorded on the"
                                  " bridge's own tape inside the"
                                  " recovery window; reproducible"
                                  " from the journal alone",
                }
                fill, reason, cap = self._bracket_capped_close(
                    float(qualified["price"]), "TIME_EXIT")
                if cap is not None:
                    evidence["bracket_cap"] = cap
                    evidence["price"] = fill
                entry = self._book_close_locked(
                    fill, reason, "time_exit", evidence)
                self._mirror_exit_locked(entry)

    def _recovery_resolve_locked(self, price: float,
                                 update_et: Optional[datetime]
                                 ) -> Optional[Dict[str, Any]]:
        """Resolve the blocked position on a newly supplied price
        (bracket exits have already had their claim on it). The
        window search runs over the whole recorded tape — including
        the price just recorded — because a verifiable deadline price
        is defined by its SOURCE timestamp, whenever it arrived. A
        qualifying price closes the position as a recovered TIME_EXIT;
        anything else closes it at THIS price as LATE_EXIT_EXCEPTION,
        with the full discrepancy journaled. The block lifts in
        :meth:`_mirror_exit_locked`."""
        open_exec, _pos = self._open_b_position_locked()
        if open_exec is None:
            return None
        deadline = self._deadline_for(open_exec)
        if deadline is None:
            return None
        qualified = self._deadline_window_price(deadline)
        if qualified is not None:
            evidence = {
                "rule": "15:30 ET on the position's session date"
                        " (founder-approved Strategy B paper profile,"
                        " Nov 21, 2026; Amendment A1 Mechanism 2)",
                "mechanism": "RESTART_RECOVERY",
                "recovered": True,
                "session_date": (self._recovery_block or {}).get(
                    "session_date"),
                "deadline_et": deadline.isoformat(),
                "price": float(qualified["price"]),
                "price_source_ts": qualified.get("source_ts"),
                "price_basis": "SUPPLIED_TAPE",
                "recovery_window_seconds":
                    float(self._recovery_window_seconds),
                "fill_basis": "the latest price recorded on the"
                              " bridge's own tape inside the recovery"
                              " window; reproducible from the journal"
                              " alone",
            }
            fill, reason, cap = self._bracket_capped_close(
                float(qualified["price"]), "TIME_EXIT")
            if cap is not None:
                evidence["bracket_cap"] = cap
                evidence["price"] = fill
            return self._book_close_locked(
                fill, reason, "time_exit", evidence)
        exit_et = update_et if update_et is not None else self._now_et()
        window = self._recovery_window_seconds
        evidence = {
            "rule": "15:30 ET on the position's session date"
                    " (founder-approved Strategy B paper profile,"
                    " Nov 21, 2026; Amendment A1 Mechanism 2)",
            "mechanism": "RESTART_RECOVERY",
            "recovered": False,
            "session_date": (self._recovery_block or {}).get(
                "session_date"),
            "deadline_et": deadline.isoformat(),
            "actual_exit_ts_et": exit_et.isoformat(),
            "exit_price": float(price),
            "price_source_ts": update_et.isoformat()
            if update_et is not None else None,
            "price_source": "the first price supplied to the bridge"
                            " after the restart",
            "price_basis": "SUPPLIED_TAPE",
            "lateness_seconds": round(
                (exit_et - deadline).total_seconds(), 3),
            "recovery_failure_reason":
                "RECOVERY_WINDOW_NOT_SET" if window is None
                else "NO_VERIFIABLE_PRICE",
            "recovery_window": "NOT_SET" if window is None
            else float(window),
            "fill_basis": "no verifiable deadline-window price"
                          " exists in the bridge's recorded tape;"
                          " the position closes at the first"
                          " available price and the discrepancy is"
                          " preserved here — this exit is never"
                          " labeled TIME_EXIT",
        }
        fill, reason, cap = self._bracket_capped_close(
            price, EXIT_LATE_EXCEPTION)
        if cap is not None:
            evidence["bracket_cap"] = cap
            evidence["exit_price"] = fill
        return self._book_close_locked(
            fill, reason, "late_exit_exception", evidence)

    # -- Final review round, Item D: engine↔journal consistency ---------

    def _startup_consistency_check(self) -> None:
        """Verify, at startup, that the Stage 2 engine's state and
        the bridge journal tell the same story — the crash boundary
        the completion build left unverified: the engine books an
        execution and the process dies before the bridge mirrors it
        (the mirror is the EXECUTION journal entry + the execution
        row). Before this check, the next startup silently erased
        the orphaned engine position: rehydration reads only the
        bridge journal, so the trade vanished from the joined record
        with no trace and entries stayed unblocked.

        Three surfaces are compared, all from durable or snapshotted
        state taken before this bridge reset the engine:

        (a) an EXECUTION entry in the bridge journal whose signal
            has NO execution row (death between the journal write
            and the row save, or between the engine booking and
            both);
        (b) an open position in the engine state this bridge found
            at construction (its init snapshot) that no OPEN journal
            execution accounts for — matched on the stable identity
            fields (side, qty, avg_entry) of the execution's
            resulting position;
        (c) an OPEN execution row whose position did not rehydrate
            into the engine (row present, engine flat).

        (d) J6 correction (Nov 25, 2026) — the exit-mirror variant
            the original three surfaces cannot see: the engine
            booked an EXIT (bracket exit or booked close) that the
            bridge never mirrored, so the execution row is still
            OPEN and the position rehydrated from that stale row —
            row and position agree with each other and both are
            stale together. The only witness is the engine journal
            itself, so this surface compares the exit entries of
            the engine journal found at construction (the saved
            ``server.db`` handle, read before this bridge rebound
            it) against the bridge's open execution: an exit booked
            at or after the open execution's order entry, while the
            row is still OPEN, was never mirrored. The same
            comparison runs before new entries against this
            process's own engine journal
            (:meth:`_reconcile_exit_mirror_locked`), so a mirror
            failure created mid-session is also detected — at the
            next entry at the latest — and not only at the next
            startup. Where the engine journal cannot be read, this
            surface renders no verdict rather than inventing one.

        Any divergence is journaled as an explicit
        ENGINE_BRIDGE_INCONSISTENCY fact and blocks new automated
        entries (the RECOVERY_BLOCK posture) for the life of this
        bridge. The block never lifts automatically: resolution is
        a founder-reviewed act, after which a fresh bridge re-runs
        this check against the corrected records. The check runs
        at construction — and, for the exit-mirror surface, again
        before new automated entries."""
        divergences = []

        # (a) EXECUTION journal entries with no execution row.
        seen_rows = set()
        # OOM guard: signal_id column only, no full-entry json.loads.
        for row in self._db.execute(
                "SELECT DISTINCT signal_id FROM bridge_journal"
                " WHERE kind = 'EXECUTION' AND signal_id IS NOT NULL"):
            signal_id = row["signal_id"]
            if not signal_id or signal_id in seen_rows:
                continue
            seen_rows.add(signal_id)
            if self._get_execution(signal_id) is None:
                divergences.append({
                    "type": "EXECUTION_JOURNAL_WITHOUT_EXECUTION_ROW",
                    "signal_id": signal_id,
                    "detail": "the bridge journal records an"
                              " execution the execution table has"
                              " no row for; the mirror was"
                              " interrupted",
                })

        open_exec = self.open_execution()

        # (b) The engine position found at construction, unaccounted.
        snap_pos = (self._saved_state or {}).get("position") or {}
        if snap_pos.get("side") and snap_pos.get("qty"):
            accounted = False
            if open_exec is not None:
                booked = (open_exec.get("order_entry") or {}).get(
                    "resulting_position") or {}
                accounted = (
                    booked.get("side") == snap_pos.get("side")
                    and booked.get("qty") == snap_pos.get("qty")
                    and abs(float(booked.get("avg_entry") or 0.0)
                            - float(snap_pos.get("avg_entry")
                                    or 0.0)) < 1e-9)
            if not accounted:
                divergences.append({
                    "type": "ENGINE_POSITION_NOT_IN_BRIDGE_JOURNAL",
                    "signal_id": (open_exec or {}).get("signal_id"),
                    "engine_position": {
                        "side": snap_pos.get("side"),
                        "qty": snap_pos.get("qty"),
                        "avg_entry": snap_pos.get("avg_entry"),
                    },
                    "detail": "the engine held an open position at"
                              " startup that no open bridge-journal"
                              " execution accounts for; it is NOT"
                              " silently erased from the record —"
                              " it is journaled here",
                })

        # (c) An OPEN row whose position did not rehydrate.
        if open_exec is not None:
            pos = self.server._operator_state["position"]
            if not pos.get("side") or not pos.get("qty"):
                divergences.append({
                    "type": "BRIDGE_JOURNAL_POSITION_NOT_IN_ENGINE",
                    "signal_id": open_exec["signal_id"],
                    "detail": "the bridge journal holds an open"
                              " execution whose position did not"
                              " rehydrate into the engine state",
                })

        # (d) J6: engine-journal exits the bridge never mirrored,
        #     read from the engine journal found at construction.
        divergences.extend(self._exit_mirror_divergences(
            open_exec, self._saved_db))

        if not divergences:
            return
        self._raise_consistency_block(divergences)

    def _raise_consistency_block(self, divergences,
                                 check_label: str = "startup consistency"
                                                    " check") -> None:
        """Journal an ENGINE_BRIDGE_INCONSISTENCY fact and raise the
        consistency block (Item D posture): the divergence is
        recorded, never silently absorbed, and the block never lifts
        automatically for the life of this bridge."""
        self._consistency_block = {
            "raised_ts": _now_iso(),
            "divergences": divergences,
            "state": "BLOCKED — INCONSISTENCY UNRESOLVED",
        }
        entry = {
            "id": str(uuid.uuid4()),
            "ts": _now_iso(),
            "action": "ENGINE_BRIDGE_INCONSISTENCY",
            "symbol": "MNQ",
            "phase": "SIM_LOG_ONLY",
            "origin": "PAPER_BRIDGE",
            "bridge": {
                "signal_id": None,
                "strategy_id": None,
                "divergences": divergences,
                "note": f"{check_label}: the Stage 2"
                        " engine's state and the bridge journal"
                        " disagree (see divergences); the divergence"
                        " is recorded, never silently absorbed, and"
                        " new automated entries are blocked until"
                        " it is resolved or founder-reviewed",
                "risk_approval_status": sc.RISK_UNAPPROVED,
            },
        }
        self._journal("ENGINE_BRIDGE_INCONSISTENCY", entry)

    # -- J6 correction (Nov 25, 2026): exit-mirror reconciliation -----

    def _engine_journal_exit_entries(self, engine_db) -> Optional[list]:
        """The exit entries recorded in an engine journal
        (``operator_orders`` on the given ``server.db`` handle), or
        None when the journal cannot be read.

        An exit entry is one the engine booked for a position
        closure: a bracket exit or a booked close — identified by a
        truthy ``exit_reason`` or an ``EXIT_*`` action. The read is
        time-bounded and every failure (an unreachable store, a
        handle of an unexpected shape) yields None: an unreadable
        journal renders NO verdict, never a fabricated one. The
        in-process journals this bridge actually uses (the local
        mongomock arrangement; a live Mongo in deployment) answer
        immediately."""
        if engine_db is None:
            return None

        async def _read():
            # OOM guard (Dec 15): query exit rows only, capped — never
            # load the whole journal (11k+ rows) into a 512MiB instance.
            cursor = engine_db.operator_orders.find(
                {"$or": [{"exit_reason": {"$exists": True, "$ne": None}},
                         {"action": {"$regex": "^EXIT_"}}]})
            docs = await asyncio.wait_for(cursor.to_list(500),
                                          timeout=5.0)
            return docs

        try:
            docs = _run(_read())
        except Exception:  # unreadable journal → no verdict
            return None
        exits = []
        for doc in docs or []:
            if not isinstance(doc, dict):
                continue
            action = doc.get("action")
            if doc.get("exit_reason") or (
                    isinstance(action, str)
                    and action.startswith("EXIT_")):
                exits.append(doc)
        return exits

    def _exit_mirror_divergences(self, open_exec, engine_db) -> list:
        """Surface (d) of the consistency design: engine-booked
        exits that the bridge never mirrored, for the bridge's one
        open execution.

        The mirror of an engine exit is atomic in the bridge's own
        flow (``_mirror_exit_locked`` journals the EXIT entry and
        marks the row CLOSED in the same locked call), so while the
        row is OPEN no exit booked for this position can have been
        mirrored. An engine exit therefore counts as unmirrored
        when its timestamp is at or after the open execution's
        order entry: an earlier exit belongs to a previous,
        already-closed position and was mirrored in its time. An
        exit whose ordering cannot be established (an unparseable
        timestamp on either side) is NOT counted — no fabricated
        verdict. Nothing here repairs anything: the missing mirror
        entry is not fabricated and the stale row is not quietly
        closed; the divergence is returned for journaling and
        blocking, exactly as the other surfaces are handled."""
        if open_exec is None:
            return []
        exits = self._engine_journal_exit_entries(engine_db)
        if not exits:
            return []
        order_ts = _to_et((open_exec.get("order_entry") or {}).get("ts"))
        if order_ts is None:
            return []
        divergences = []
        for exit_entry in exits:
            exit_ts = _to_et(exit_entry.get("ts"))
            if exit_ts is None or exit_ts < order_ts:
                continue
            divergences.append({
                "type": "ENGINE_EXIT_NOT_MIRRORED_IN_BRIDGE_JOURNAL",
                "signal_id": open_exec["signal_id"],
                "engine_exit": {
                    "action": exit_entry.get("action"),
                    "exit_reason": exit_entry.get("exit_reason"),
                    "fill_price": exit_entry.get("fill_price"),
                    "exit_pnl": exit_entry.get("exit_pnl"),
                    "ts": exit_entry.get("ts"),
                },
                "detail": "the Stage 2 engine journal records an"
                          " exit for the bridge's open position,"
                          " but the bridge journal holds no mirrored"
                          " EXIT entry and the execution row is"
                          " still OPEN — the mirror was interrupted"
                          " between the engine booking and the"
                          " bridge mirror (the exit-mirror crash"
                          " variant); the booked row and the"
                          " rehydrated position are stale together."
                          " The exit is NOT silently mirrored now"
                          " and the position is NOT silently"
                          " repaired; entries are blocked until the"
                          " divergence is resolved or"
                          " founder-reviewed",
            })
        return divergences

    def _reconcile_exit_mirror_locked(self) -> None:
        """The pre-entry seam of the exit-mirror reconciliation
        (J6): run against THIS process's engine journal
        (``server.db`` as currently bound) before a new entry is
        evaluated, while the caller holds the bridge lock. Covers
        the mirror failure created mid-session — the failure point
        itself surfaces an exception, and this pass ensures the
        divergence is also journaled and blocking before any
        further entry, not only at the next startup. A healthy
        state passes silently: no journal entry, no block."""
        if self._consistency_block is not None:
            return
        divergences = self._exit_mirror_divergences(
            self.open_execution(), self.server.db)
        if divergences:
            self._raise_consistency_block(
                divergences,
                check_label="pre-entry exit-mirror reconciliation")

    # -- status surface -----------------------------------------------------

    @staticmethod
    def _analyst_status_block(reviews: int) -> Dict[str, Any]:
        """Analyst block for the status body. Default (AI layer off
        or no key) is byte-identical to the pre-AI block. Only when
        ANALYST_AI_ENABLED is on AND OPENAI_API_KEY is present does
        it report CONNECTED with the AI explanation source naming
        the frozen model (analyst_ai, Stage A Dec 3 2026)."""
        block = {
            "consumer": "app/analyst_signals (Command tree)",
            "provider_status": "NOT_CONNECTED",
            "explanation_source": PROVIDER_LABEL,
            "reviews_recorded": reviews,
        }
        try:
            import analyst_ai as _ai
            if _ai.connected():
                sb = _ai.status_block()
                block["provider_status"] = sb["provider_status"]
                block["explanation_source"] = sb["explanation_source"]
                block["ai_model"] = sb["ai_model"]
        except Exception:
            pass
        return block

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return self._status_locked()

    def _status_locked(self) -> Dict[str, Any]:
        """Truthful joined state of the chain. Words are chosen so the
        surface can never claim LIVE / CONNECTED / EXECUTING /
        PROFITABLE: the provider is NOT_CONNECTED, the environment is
        PAPER, and every fill is SIMULATED."""
        srv = self.server
        state = srv._operator_state

        pipeline_info: Dict[str, Any] = {"records_journaled": None,
                                         "rejections_journaled": None,
                                         "latest_signal_id": None}
        if self._signal_store_path:
            try:
                from signal_pipeline import SignalStore

                store = SignalStore(self._signal_store_path)
                try:
                    pipeline_info["records_journaled"] = store.count()
                    pipeline_info["rejections_journaled"] = \
                        store.rejection_count()
                    latest = {}
                    for strat in (sc.STRATEGY_A, sc.STRATEGY_B):
                        rec = store.latest_qualified(strat, "MNQ")
                        latest[strat] = (rec or {}).get("signal_id")
                    pipeline_info["latest_qualified_signal_id"] = latest
                finally:
                    store.close()
            except Exception as exc:  # surface the failure, never hide it
                pipeline_info["error"] = str(exc)

        strategies: Dict[str, Any] = {}
        for strat in (sc.STRATEGY_A, sc.STRATEGY_B):
            row = self._db.execute(
                "SELECT signal_id, status, reason, risk_decision"
                " FROM bridge_executions WHERE strategy_id = ?"
                " ORDER BY updated_ts DESC LIMIT 1", (strat,)).fetchone()
            strategies[strat] = None if row is None else {
                "last_signal_id": row["signal_id"],
                "last_outcome": row["status"],
                "last_reason": row["reason"],
            }

        executions_total = self._db.execute(
            "SELECT COUNT(*) AS n FROM bridge_executions").fetchone()["n"]
        executions = []
        # Bounded: latest 50 only. Unbounded fetchall+json.loads over
        # 11k+ rows OOM/timeout on 512MiB (Dec 15 502 root cause).
        for row in reversed(self._db.execute(
                "SELECT signal_id, status, strategy_id, order_entry,"
                " exit_entry, reason FROM bridge_executions"
                " ORDER BY created_ts DESC LIMIT 50").fetchall()):
            executions.append({
                "signal_id": row["signal_id"],
                "strategy_id": row["strategy_id"],
                "status": row["status"],
                "reason": row["reason"],
                "order": json.loads(row["order_entry"])
                if row["order_entry"] else None,
                "exit": json.loads(row["exit_entry"])
                if row["exit_entry"] else None,
            })

        reviews = self._db.execute(
            "SELECT COUNT(*) AS n FROM bridge_executions"
            " WHERE review IS NOT NULL").fetchone()["n"]
        journal_count = self._db.execute(
            "SELECT COUNT(*) AS n FROM bridge_journal").fetchone()["n"]

        # Mechanism candidate (Dec 2, 2026): the displayed
        # authorization basis reflects the VALIDATED approval (the
        # same evaluate_risk_approval the step-4c gate uses), so an
        # expired or out-of-scope approval never displays as an
        # operational basis. operational_risk_approval below remains
        # the raw operator-state value, labeled as such.
        _approval_ok, _approval_check, _approval_rec = \
            evaluate_risk_approval(state, self._now_et())

        # Dec 19, 2026: the automated-entries label must tell the whole
        # gate truth. "NOT BLOCKED" is reserved for the one state where
        # a new automated entry could actually be evaluated: no
        # recovery/consistency block, automation not paused, kill
        # switch off, and a validated risk approval standing (or the
        # explicit test-scoped authorization, which production never
        # passes). Paused and/or UNAPPROVED reads
        # BLOCKED_PAUSED_OR_UNAPPROVED — never NOT BLOCKED.
        _paused_or_unapproved = (
            bool(state["automation_paused"])
            or (not _approval_ok
                and not self._test_execution_authorization))
        _automated_entries = (
            "BLOCKED — RECOVERY PENDING"
            if self._recovery_block is not None
            else "BLOCKED — INCONSISTENCY UNRESOLVED"
            if self._consistency_block is not None
            else "BLOCKED_PAUSED_OR_UNAPPROVED"
            if _paused_or_unapproved
            else "BLOCKED_KILL_SWITCH"
            if bool(state["kill_switch"])
            else "NOT BLOCKED")

        return {
            "surface": "paper_bridge_status",
            "environment": "PAPER",
            "data_label": "PAPER",
            "pipeline": pipeline_info,
            "strategies": strategies,
            "analyst": self._analyst_status_block(int(reviews)),
            "paper": {
                "position": copy.deepcopy(state["position"]),
                "executions": executions,
                "executions_total": int(executions_total),
                "executions_returned": len(executions),
                "fills_source": "SIMULATED",
                "journal_entries": int(journal_count),
            },
            "risk": {
                "automation_paused": bool(state["automation_paused"]),
                "kill_switch": bool(state["kill_switch"]),
                # Amendment A1 Mechanism 2 + Dec 19, 2026 label fix:
                # computed above (_automated_entries) so recovery,
                # inconsistency, paused/UNAPPROVED, and kill-switch
                # blocks all read as blocked; NOT BLOCKED only when
                # every gate is actually clear.
                "automated_entries": _automated_entries,
                "recovery_block": None if self._recovery_block is None
                else dict(
                    self._recovery_block,
                    detail="a Strategy B position from a prior"
                           " session is past its 15:30 ET deadline"
                           " and has not been closed by restart"
                           " recovery; new automated entries stay"
                           " blocked until it closes"),
                "consistency_block":
                    None if self._consistency_block is None
                    else dict(
                        self._consistency_block,
                        detail="the startup consistency check found"
                               " the Stage 2 engine's state and the"
                               " bridge journal in disagreement"
                               " (journaled as"
                               " ENGINE_BRIDGE_INCONSISTENCY); new"
                               " automated entries stay blocked"
                               " until the divergence is resolved"
                               " or founder-reviewed"),
                "daily_pnl": state["daily_pnl"],
                "daily_trades": state["daily_trades"],
                "max_daily_loss": state["max_daily_loss"],
                "max_daily_trades": state["max_daily_trades"],
                "paper_profile": {"qty": PAPER_PROFILE_QTY,
                                  "target_r": PAPER_PROFILE_TARGET_R},
                "strategy_b_paper_profile":
                    strategy_b_paper_profile_block(),
                "strategy_a_automation": "ATTENDED_ONLY — Strategy A"
                                         " records are reviewed and"
                                         " journaled as held, never"
                                         " auto-executed (founder"
                                         " decision, Nov 21, 2026)",
                "max_order_qty": srv.MAX_ORDER_QTY,
                "max_bracket_ticks": srv.MAX_BRACKET_TICKS,
                # Status-stamp correction (Dec 3, 2026): the headline
                # stamp reports the gate's VALIDATED state — the same
                # evaluate_risk_approval verdict step 4c acts on — not
                # a fixed UNAPPROVED literal (the Dec 2 defect: the
                # stamp read UNAPPROVED even while a valid approval
                # stood and the gate reported APPROVED). APPROVED only
                # while a valid, unexpired, in-scope approval stands
                # (or the §2A field-only shape holds); UNAPPROVED
                # otherwise, including an expired record before or
                # after the gate's lazy-expiry transition.
                "risk_approval_status":
                    sc.RISK_APPROVED if _approval_ok
                    else sc.RISK_UNAPPROVED,
                # §2A candidate correction: the execution gate's actual
                # inputs, stated plainly. operational_risk_approval is
                # the operator state's raw value (UNAPPROVED while
                # unset); risk_approval_check is the mechanism's
                # validated verdict on it (Dec 2, 2026 candidate).
                "operational_risk_approval":
                    state.get("risk_approval_status")
                    or sc.RISK_UNAPPROVED,
                "risk_approval_check": _approval_check,
                "risk_approval": _approval_rec,
                "execution_authorization_basis":
                    "OPERATIONAL_RISK_APPROVAL"
                    if _approval_ok
                    else "TEST_SCOPED"
                    if self._test_execution_authorization
                    else None,
            },
            "connectivity": {
                "provider": "NOT_CONNECTED",
                "market_data": "LOCAL_ONLY — no live feed is read by"
                               " this bridge; the tape is set from"
                               " signal records and supplied prices",
                # Dec 17, 2026: the prose above is now backed by
                # checkable fields — last supplied price, its
                # source timestamp, age, and stale verdict.
                "feed": self._feed_truth_locked(),
            },
        }

    # -- lifecycle ------------------------------------------------------------

    def close(self) -> None:
        """Restore the engine module state snapshotted at init."""
        srv = self.server
        if getattr(srv, "_active_paper_bridge", None) is self:
            srv._active_paper_bridge = None
        srv._operator_state.clear()
        srv._operator_state.update(self._saved_state)
        srv.db = self._saved_db
        if self._saved_discord is not None:
            srv.send_discord_signal = self._saved_discord
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False
