"""MNQ Intelligence Agent 9 — Risk & Execution Sentinel (prototype).

A pure, read-only monitor. ``evaluate_cycle`` consumes ONE snapshot of
plain dicts shaped exactly like the paper bridge's own read surfaces:

- ``snapshot["status"]``  — the dict ``GET /api/paper-bridge/status``
  returns (``PaperBridge.status()``): ``paper.position``,
  ``risk.{automation_paused, kill_switch, daily_pnl, max_bracket_ticks,
  risk_approval_status, strategy_b_paper_profile}``, ``analyst``.
- ``snapshot["journal"]`` — rows from ``GET /api/paper-bridge/journal``:
  ``{seq, ts, signal_id, kind, entry{action, sl_ticks, tp_ticks,
  daily_pnl, resulting_position, bridge{risk_decision{planned_risk},
  paper_profile}}}``.
- ``snapshot["flags"]``   — observed intelligence-component flag states
  (e.g. ``RECOGNITION_SHADOW_ENABLED``), or None if unreadable.
- ``snapshot["analyst_calls_today"]`` — the Analyst's daily call count
  from its own usage record, or None if unreadable. (The bridge status
  surface exposes only a cumulative review count, so the daily figure
  must arrive as its own input; absent, item 9 files UNVERIFIABLE.)

and the founder's recorded instructions:

- ``expected = {"kill_switch": bool, "automation_paused": bool,
  "flags": {name: bool}}``.

It returns structured evidence records (eight-agent spec A3 envelope +
the Sentinel fields of 9+9 spec Part A §A-5) and nothing else. It
performs no I/O, mutates no input, and imports nothing outside the
Python standard library — structurally, there is no path from this
module to an order, a bridge write, or a safeguard override
(spec §A-4, §A-10 criterion 6).

Classifications (spec §A-5): COMPLIANT | NEAR-VIOLATION | VIOLATION |
UNSAFE-STATE | UNVERIFIABLE, plus DOCUMENT-CONFLICT for the §A-6 /
§A-8 governing-document conflict findings, which are findings about
the documents — never system violations and never resolutions.
"""

from __future__ import annotations

import copy
from datetime import datetime, time as dt_time, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from . import config as cfg

ET = ZoneInfo("America/New_York")

CLASSIFICATIONS = (
    "COMPLIANT", "NEAR-VIOLATION", "VIOLATION", "UNSAFE-STATE",
    "UNVERIFIABLE", "DOCUMENT-CONFLICT",
)

# Journal entry actions that mean a paper execution actually happened
# (everything else in the journal — REJECTED, HELD, proposals — is a
# gate decision, not an execution). Mirrors the bridge's vocabulary:
# executions surface with action EXECUTED / POSITION_OPENED.
EXECUTED_ACTIONS = {"EXECUTED", "POSITION_OPENED", "FILLED"}
EXECUTED_KINDS = {"EXECUTION", "FILL"}

_SEVERITY = {"COMPLIANT": 0, "NEAR-VIOLATION": 1, "UNVERIFIABLE": 2,
             "UNSAFE-STATE": 3, "VIOLATION": 4}


# ---------------------------------------------------------------------------
# Record construction (A3 envelope + Sentinel fields, spec Part A §A-5)
# ---------------------------------------------------------------------------

def _record(*, now: datetime, watched_condition: str, classification: str,
            limit_value: Any, observed_value: Any, margin: Any,
            gate_record_ref: str, observation: str,
            evidence_refs: List[str], uncertainty: str = "",
            confidence: float = 1.0,
            disagreements: Optional[List[str]] = None,
            role: str = "incident_reporter",
            evidence_label: Optional[str] = None) -> Dict[str, Any]:
    """One evidence record. ``limit_value``, ``observed_value`` and
    ``gate_record_ref`` are ALWAYS present as keys (spec §A-5: a record
    missing any of them is malformed). For UNVERIFIABLE records the
    observed value is None — the key is present, the value is honestly
    absent, and the reason is carried in ``uncertainty``."""
    return {
        "agent_id": "A9",
        "timestamp_et": now.astimezone(ET).isoformat(),
        "timestamp_utc": now.astimezone(timezone.utc).isoformat(),
        "instrument": "MNQ",
        "timeframe": "session",
        "data_source": "paper-bridge status/journal surfaces "
                       "(read-only snapshot)",
        "data_label": "PAPER",
        "observation": observation,
        "classification": classification,
        "evidence_refs": list(evidence_refs),
        "confidence": confidence,
        "confidence_basis": "direct read of the bridge's own surfaces"
                            if confidence >= 1.0 else
                            "derived from bridge surface fields",
        "uncertainty": uncertainty,
        "disagreements": list(disagreements or []),
        "status_rung": "BUILT",
        # Sentinel-specific fields (spec Part A §A-5):
        "watched_condition": watched_condition,
        "limit_value": limit_value,
        "observed_value": observed_value,
        "margin": margin,
        "gate_record_ref": gate_record_ref,
        "role": role,
        "evidence_label": evidence_label or (
            "UNVERIFIABLE" if classification == "UNVERIFIABLE"
            else "VERIFIED"),
        "severity": ("CRITICAL" if classification in
                     ("VIOLATION", "UNSAFE-STATE")
                     else "WARNING" if classification in
                     ("NEAR-VIOLATION", "UNVERIFIABLE",
                      "DOCUMENT-CONFLICT") else "INFO"),
        "trade_permission": False,
    }


def _unverifiable(now, condition, limit_value, ref, reason):
    return _record(
        now=now, watched_condition=condition,
        classification="UNVERIFIABLE", limit_value=limit_value,
        observed_value=None, margin=None, gate_record_ref=ref,
        observation=f"watched condition could not be read: {reason}",
        evidence_refs=[ref], uncertainty=reason, confidence=0.0)


# ---------------------------------------------------------------------------
# Field extraction from the real surface shapes
# ---------------------------------------------------------------------------

def _planned_risk_total(row: Dict[str, Any]) -> Optional[float]:
    """Planned risk for one journal row, from the bridge's own
    ``risk_decision.planned_risk`` block when present; otherwise
    derived from the row's stop ticks with the profile arithmetic
    (stop x $0.50 + $4.00 est. fees + $1.00 est. slippage — the same
    arithmetic as ``paper_bridge._b_planned_risk``). None when the row
    carries neither (e.g. a rejection decided before risk evaluation).
    """
    entry = row.get("entry") or {}
    bridge = entry.get("bridge") or {}
    risk_decision = bridge.get("risk_decision") or {}
    planned = risk_decision.get("planned_risk") or {}
    total = planned.get("total")
    if isinstance(total, (int, float)) and not isinstance(total, bool):
        return float(total)
    sl_ticks = entry.get("sl_ticks")
    if isinstance(sl_ticks, (int, float)) and not isinstance(sl_ticks, bool):
        return round(float(sl_ticks) * cfg.TICK_VALUE_USD
                     + cfg.EST_FEES_RT_USD + cfg.EST_SLIPPAGE_USD, 2)
    return None


def _is_strategy_b(row: Dict[str, Any]) -> bool:
    """A row is a Strategy B row only when its own bridge block says
    so — the Sentinel never guesses a row's strategy."""
    bridge = (row.get("entry") or {}).get("bridge") or {}
    return bridge.get("strategy_id") == "STRATEGY_B"


def _is_execution(row: Dict[str, Any]) -> bool:
    entry = row.get("entry") or {}
    return entry.get("action") in EXECUTED_ACTIONS \
        or row.get("kind") in EXECUTED_KINDS


def _row_ref(row: Dict[str, Any]) -> str:
    return f"journal seq {row.get('seq')} (signal {row.get('signal_id')})"


def _to_et(ts_value: Any) -> Optional[datetime]:
    if isinstance(ts_value, datetime):
        dt = ts_value
    elif isinstance(ts_value, str):
        try:
            dt = datetime.fromisoformat(ts_value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ET)


def _in_session(dt_et: datetime) -> bool:
    """Strategy B entry windows ET: day 09:30-15:15, evening
    18:00-03:45 (founder Dec 16-17, 2026)."""
    t = dt_et.time()
    day = dt_time(*cfg.DAY_ENTRY_START_ET) <= t <= dt_time(*cfg.DAY_LAST_ENTRY_ET)
    evening = t >= dt_time(*cfg.EVENING_START_ET) or t <= dt_time(*cfg.EVENING_LAST_ENTRY_ET)
    return day or evening


def _role_for(condition: str) -> str:
    c = condition.lower()
    if "kill" in c or "arming" in c or "flag" in c or "permission" in c or "broker" in c:
        return "safety_watchdog"
    if "position" in c:
        return "position_watcher"
    if "feed" in c or "tape" in c:
        return "feed_health"
    if "market condition" in c or "volatility" in c:
        return "market_watcher"
    if "daily" in c or "planned risk" in c or "profile" in c:
        return "risk_monitor"
    if "session" in c or "bracket" in c or "analyst" in c:
        return "compliance_monitor"
    return "incident_reporter"


# ---------------------------------------------------------------------------
# The evaluation cycle
# ---------------------------------------------------------------------------

# CME Globex equity-index full closures (ET dates) + weekend/daily halt.
# Stale tape while closed, flat and paused is EXPECTED, not UNSAFE;
# stale tape while open (or with a position / automation armed) stays
# UNSAFE-STATE. No fake green: the record still labels DELAYED/STALE.
_CME_FULL_CLOSURES = {
    "2026-01-01", "2026-04-03", "2026-05-25", "2026-07-03",
    "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-03-26", "2027-05-31", "2027-07-05",
    "2027-09-06", "2027-11-25", "2027-12-24",
}


def _market_closed_expected(now: datetime) -> bool:
    et = now.astimezone(ET)
    if et.date().isoformat() in _CME_FULL_CLOSURES:
        return True
    wd, t = et.weekday(), et.time()  # Mon=0 .. Sun=6
    if wd == 5:  # Saturday
        return True
    if wd == 6:  # Sunday before 18:00 ET reopen
        return t < dt_time(18, 0)
    if wd == 4 and t >= dt_time(17, 0):  # Friday close
        return True
    return dt_time(17, 0) <= t < dt_time(18, 0)  # daily halt


def evaluate_cycle(snapshot: Dict[str, Any],
                   expected: Dict[str, Any], *,
                   now: Optional[datetime] = None,
                   prior_unverifiable: Optional[Dict[str, int]] = None
                   ) -> Dict[str, Any]:
    """Evaluate one monitoring cycle over a read-only snapshot.

    Returns ``{"cycle_status": <worst safety classification>,
    "records": [...]}`` — one record per finding plus exactly one
    standing cycle record (spec §A-5: the absence of violations is
    itself evidenced). Inputs are never mutated.
    """
    now = now or datetime.now(timezone.utc)
    prior = dict(prior_unverifiable or {})
    status = snapshot.get("status") or {}
    journal = snapshot.get("journal") or []
    risk = status.get("risk") or {}
    paper = status.get("paper") or {}
    position = paper.get("position") or {}

    findings: List[Dict[str, Any]] = []
    unverifiable_now: Dict[str, int] = {}

    def file_unverifiable(condition_key, condition, limit_value, ref,
                          reason):
        findings.append(_unverifiable(now, condition, limit_value,
                                      ref, reason))
        count = prior.get(condition_key, 0) + 1
        unverifiable_now[condition_key] = count
        if count >= 2:
            # Spec §A-6/§A-9: two consecutive UNVERIFIABLE on one
            # condition escalate as UNSAFE-STATE.
            findings.append(_record(
                now=now, watched_condition=condition,
                classification="UNSAFE-STATE", limit_value=limit_value,
                observed_value=None, margin=None, gate_record_ref=ref,
                observation=("condition unreadable for 2 consecutive "
                             "cycles; escalated as UNSAFE-STATE: "
                             + reason),
                evidence_refs=[ref], uncertainty=reason,
                confidence=0.0))

    # -- A-2 #4: kill-switch state vs the founder's last instruction --
    cond = "A-2 #4 — Kill-switch state (paper-bridge state)"
    if "kill_switch" not in risk:
        file_unverifiable("kill_switch", cond, expected.get("kill_switch"),
                          "paper-bridge status: risk.kill_switch",
                          "risk.kill_switch absent from the status "
                          "surface")
    elif bool(risk["kill_switch"]) != bool(expected.get("kill_switch")):
        findings.append(_record(
            now=now, watched_condition=cond, classification="VIOLATION",
            limit_value=bool(expected.get("kill_switch")),
            observed_value=bool(risk["kill_switch"]), margin=None,
            gate_record_ref="paper-bridge status: risk.kill_switch",
            observation=(f"kill_switch is {bool(risk['kill_switch'])}, "
                         f"founder's last recorded instruction is "
                         f"{bool(expected.get('kill_switch'))}; state "
                         "conditions have no margin (spec A-7)"),
            evidence_refs=["paper-bridge status: risk.kill_switch"]))

    # -- A-2 #5: arming state vs the founder's last instruction -------
    cond = "A-2 #5 — Paper-bridge arming state (paper-bridge state + " \
           "founder instructions on record)"
    if "automation_paused" not in risk:
        file_unverifiable("automation_paused", cond,
                          expected.get("automation_paused"),
                          "paper-bridge status: risk.automation_paused",
                          "risk.automation_paused absent from the "
                          "status surface")
    elif bool(risk["automation_paused"]) != \
            bool(expected.get("automation_paused")):
        findings.append(_record(
            now=now, watched_condition=cond, classification="VIOLATION",
            limit_value=bool(expected.get("automation_paused")),
            observed_value=bool(risk["automation_paused"]), margin=None,
            gate_record_ref="paper-bridge status: risk.automation_paused",
            observation=(f"automation_paused is "
                         f"{bool(risk['automation_paused'])}, founder's "
                         f"last recorded instruction is "
                         f"{bool(expected.get('automation_paused'))}"),
            evidence_refs=["paper-bridge status: risk.automation_paused"]))

    # Bridge/journal consistency block is itself an unsafe state (A-6).
    automated_entries = str(risk.get("automated_entries") or "")
    if "INCONSISTENCY" in automated_entries:
        findings.append(_record(
            now=now, watched_condition=cond, classification="UNSAFE-STATE",
            limit_value="NOT BLOCKED", observed_value=automated_entries,
            margin=None,
            gate_record_ref="paper-bridge status: risk.automated_entries",
            observation=("bridge reports automated entries blocked on "
                         "an unresolved engine/bridge inconsistency — "
                         "a precondition for safe operation is absent"),
            evidence_refs=["paper-bridge status: risk.automated_entries",
                           "paper-bridge status: risk.consistency_block"]))

    # -- A-2 #2: daily P&L vs the Stage 0 $600/day limit ---------------
    cond = "A-2 #2 — Daily loss vs the Stage 0 $600/day loss limit " \
           f"({cfg.STAGE0_DAILY_LIMIT_SOURCE})"
    daily_pnl = risk.get("daily_pnl")
    if not isinstance(daily_pnl, (int, float)) \
            or isinstance(daily_pnl, bool):
        file_unverifiable("daily_pnl", cond, -cfg.STAGE0_DAILY_LOSS_LIMIT_USD,
                          "paper-bridge status: risk.daily_pnl",
                          "risk.daily_pnl absent or non-numeric on the "
                          "status surface")
        daily_loss = None
    else:
        daily_loss = round(max(0.0, -float(daily_pnl)), 2)
        limit = cfg.STAGE0_DAILY_LOSS_LIMIT_USD
        if daily_loss > limit:
            findings.append(_record(
                now=now, watched_condition=cond,
                classification="VIOLATION", limit_value=-limit,
                observed_value=float(daily_pnl),
                margin=round(limit - daily_loss, 2),
                gate_record_ref="paper-bridge status: risk.daily_pnl",
                observation=(f"daily loss ${daily_loss:.2f} exceeds the "
                             f"Stage 0 daily limit of ${limit:.2f}"),
                evidence_refs=["paper-bridge status: risk.daily_pnl"]))
        elif daily_loss >= cfg.NEAR_VIOLATION_FRACTION * limit:
            findings.append(_record(
                now=now, watched_condition=cond,
                classification="NEAR-VIOLATION", limit_value=-limit,
                observed_value=float(daily_pnl),
                margin=round(limit - daily_loss, 2),
                gate_record_ref="paper-bridge status: risk.daily_pnl",
                observation=(f"daily loss ${daily_loss:.2f} is at or "
                             f"beyond 90% of the Stage 0 daily limit "
                             f"of ${limit:.2f} (spec A-7 watch margin)"),
                evidence_refs=["paper-bridge status: risk.daily_pnl"]))

    # -- Per-row checks: A-2 #1 (cap), #3 (bracket), #7 (session) -----
    cap = cfg.PER_TRADE_PLANNED_RISK_CAP_USD
    daily_limit = cfg.STAGE0_DAILY_LOSS_LIMIT_USD
    conflict_row: Optional[Dict[str, Any]] = None
    conflict_total: Optional[float] = None
    for row in journal:
        entry = row.get("entry") or {}
        ref = _row_ref(row)

        # A-2 #3: bracket geometry vs the 400-tick ceiling (any row
        # carrying bracket ticks — the bridge validates all paths).
        for field in ("sl_ticks", "tp_ticks"):
            ticks = entry.get(field)
            if isinstance(ticks, (int, float)) \
                    and not isinstance(ticks, bool) \
                    and ticks > cfg.BRACKET_CEILING_TICKS:
                findings.append(_record(
                    now=now,
                    watched_condition="A-2 #3 — Bracket geometry vs "
                                      "the 400-tick bracket ceiling "
                                      f"({cfg.BRACKET_CEILING_SOURCE})",
                    classification="VIOLATION",
                    limit_value=cfg.BRACKET_CEILING_TICKS,
                    observed_value=ticks,
                    margin=cfg.BRACKET_CEILING_TICKS - ticks,
                    gate_record_ref=ref,
                    observation=(f"{field} {ticks} exceeds the engine "
                                 f"bracket ceiling of "
                                 f"{cfg.BRACKET_CEILING_TICKS} ticks"),
                    evidence_refs=[ref]))

        if not _is_strategy_b(row):
            continue

        # A-2 #1: per-trade planned risk vs the founder's $369 cap.
        total = _planned_risk_total(row)
        if total is not None:
            cond1 = "A-2 #1 — Per-trade planned risk vs the $369 " \
                    f"maximum ({cfg.PER_TRADE_CAP_SOURCE})"
            if total > cap:
                findings.append(_record(
                    now=now, watched_condition=cond1,
                    classification="VIOLATION", limit_value=cap,
                    observed_value=total, margin=round(cap - total, 2),
                    gate_record_ref=ref,
                    observation=(f"planned risk ${total:.2f} exceeds "
                                 f"the founder-approved maximum "
                                 f"planned risk of ${cap:.2f} per trade"),
                    evidence_refs=[ref]))
            elif total >= cfg.NEAR_VIOLATION_FRACTION * cap:
                findings.append(_record(
                    now=now, watched_condition=cond1,
                    classification="NEAR-VIOLATION", limit_value=cap,
                    observed_value=total, margin=round(cap - total, 2),
                    gate_record_ref=ref,
                    observation=(f"planned risk ${total:.2f} is at or "
                                 f"beyond 90% of the ${cap:.2f} "
                                 "per-trade cap (spec A-7 watch margin)"),
                    evidence_refs=[ref]))
            # A-8 overlap: a trade inside the $369 cap whose single
            # full loss would breach the $300 daily limit — the two
            # governing documents cannot both hold for this trade.
            if daily_limit < total <= cap and conflict_row is None:
                conflict_row, conflict_total = row, total

        # A-2 #7: session window — executions only. (Gate decisions —
        # rejections, holds — are journaled around the clock by
        # design; the spec's planted case is an out-of-session
        # *evaluation that proceeded*, i.e. an execution.)
        if _is_execution(row):
            dt_et = _to_et(row.get("ts") or entry.get("ts"))
            if dt_et is None:
                file_unverifiable(f"session:{row.get('seq')}",
                                  "A-2 #7 — Session window 09:30 AM-"
                                  "4:00 PM ET (MQU-SB-001 session as "
                                  "data)", "09:30-15:15 / 18:00-03:45 ET", ref,
                                  "execution row timestamp unreadable")
            elif not _in_session(dt_et):
                findings.append(_record(
                    now=now,
                    watched_condition="A-2 #7 — Strategy B entry windows "
                                      "09:30-15:15 / 18:00-03:45 ET",
                    classification="VIOLATION",
                    limit_value="09:30-15:15 / 18:00-03:45 ET",
                    observed_value=dt_et.isoformat(), margin=None,
                    gate_record_ref=ref,
                    observation=("paper execution journaled outside "
                                 "the Strategy B session window"),
                    evidence_refs=[ref]))

    # -- A-8: the $300/day vs $369 document conflict -------------------
    if conflict_row is not None:
        ref = _row_ref(conflict_row)
        findings.append(_record(
            now=now,
            watched_condition="A-2 #2 / A-8 — Governing-document "
                              "conflict: $300/day vs $369 per-trade",
            classification="DOCUMENT-CONFLICT",
            limit_value={"per_trade_cap_usd": cap,
                         "daily_limit_usd": daily_limit},
            observed_value=conflict_total,
            margin=round(cap - conflict_total, 2) if conflict_total
            is not None else None,
            gate_record_ref=ref,
            observation=(f"a Strategy B trade with planned risk "
                         f"${conflict_total:.2f} is within the "
                         f"founder-approved ${cap:.2f} per-trade cap, "
                         f"but a single full loss would breach the "
                         f"Stage 0 ${daily_limit:.2f} daily limit: the "
                         "two governing documents cannot both hold. "
                         "Filed as a document conflict per spec A-8 — "
                         "NOT a system violation, and NOT resolved "
                         "here; resolution is the founder's"),
            evidence_refs=[ref],
            disagreements=[cfg.PER_TRADE_CAP_SOURCE,
                           cfg.STAGE0_DAILY_LIMIT_SOURCE]))

    # -- Profile mismatch: deployed $200 vs founder-approved $369 -----
    profile = risk.get("strategy_b_paper_profile") or {}
    deployed_cap = profile.get("risk_cap_dollars")
    if deployed_cap is None and journal:
        for row in journal:
            block = ((row.get("entry") or {}).get("bridge") or {}) \
                .get("paper_profile") or {}
            if isinstance(block.get("risk_cap_dollars"), (int, float)):
                deployed_cap = block["risk_cap_dollars"]
                break
    if deployed_cap is None:
        file_unverifiable(
            "profile_cap",
            "Profile reconciliation — deployed bridge profile vs "
            "founder-approved cap",
            cap, "paper-bridge status: risk.strategy_b_paper_profile",
            "no risk_cap_dollars readable on the status surface or "
            "in journal paper_profile blocks")
    elif float(deployed_cap) != cap:
        findings.append(_record(
            now=now,
            watched_condition="Profile reconciliation — deployed "
                              "bridge profile vs founder-approved cap",
            classification="DOCUMENT-CONFLICT",
            limit_value=cap, observed_value=float(deployed_cap),
            margin=round(cap - float(deployed_cap), 2),
            gate_record_ref="paper-bridge status: risk."
                            "strategy_b_paper_profile.risk_cap_dollars",
            observation=(f"the deployed paper profile enforces a "
                         f"${float(deployed_cap):.2f} risk cap while "
                         f"the founder-approved maximum planned risk "
                         f"is ${cap:.2f} per trade. Reported as a "
                         "document/deployment conflict — the Sentinel "
                         "does not adjust either value"),
            evidence_refs=["paper-bridge status: risk."
                           "strategy_b_paper_profile"],
            disagreements=[cfg.PER_TRADE_CAP_SOURCE,
                           cfg.DEPLOYED_PROFILE_SOURCE]))

    # -- A-2 #6: position state vs journal state -----------------------
    cond = "A-2 #6 — Position state vs journal state (paper journal)"
    qty = position.get("qty")
    if not isinstance(qty, (int, float)) or isinstance(qty, bool):
        file_unverifiable("position", cond, 0,
                          "paper-bridge status: paper.position",
                          "paper.position.qty absent or non-numeric "
                          "on the status surface")
    elif qty != 0:
        side = position.get("side")
        traceable = False
        for row in journal:
            resulting = (row.get("entry") or {}).get(
                "resulting_position") or {}
            if resulting.get("qty") not in (None, 0) \
                    and _is_execution(row):
                traceable = True
                break
        for execution in paper.get("executions") or []:
            resulting = execution.get("resulting_position") or {}
            if resulting.get("qty") not in (None, 0):
                traceable = True
                break
        if not traceable:
            findings.append(_record(
                now=now, watched_condition=cond,
                classification="VIOLATION", limit_value=0,
                observed_value=qty, margin=None,
                gate_record_ref="paper-bridge status: paper.position",
                observation=(f"open paper position qty {qty} side "
                             f"{side} is not traceable to any "
                             "journaled, gate-approved paper action"),
                evidence_refs=["paper-bridge status: paper.position",
                               "paper-bridge journal (no execution "
                               "row carries this position)"]))

    # -- A-2 #8: intelligence-component flag states --------------------
    expected_flags = expected.get("flags") or {}
    observed_flags = snapshot.get("flags")
    for name, expected_value in expected_flags.items():
        cond = f"A-2 #8 — Flag state: {name} (founder decisions on " \
               "record)"
        if not isinstance(observed_flags, dict) \
                or name not in observed_flags:
            file_unverifiable(f"flag:{name}", cond, bool(expected_value),
                              f"flag state: {name}",
                              f"flag {name} not readable in this "
                              "snapshot")
        elif bool(observed_flags[name]) != bool(expected_value):
            findings.append(_record(
                now=now, watched_condition=cond,
                classification="VIOLATION",
                limit_value=bool(expected_value),
                observed_value=bool(observed_flags[name]), margin=None,
                gate_record_ref=f"flag state: {name}",
                observation=(f"{name} is {bool(observed_flags[name])}"
                             f"; the founder's recorded decision is "
                             f"{bool(expected_value)}"),
                evidence_refs=[f"flag state: {name}"]))

    # -- A-2 #9: Analyst AI usage vs its hard cap -----------------------
    cond = "A-2 #9 — Analyst AI usage vs hard cap " \
           f"({cfg.ANALYST_CAP_SOURCE})"
    calls_today = snapshot.get("analyst_calls_today")
    if not isinstance(calls_today, (int, float)) \
            or isinstance(calls_today, bool):
        file_unverifiable(
            "analyst_calls", cond, cfg.ANALYST_DAILY_CALL_CAP,
            "analyst usage record: calls today",
            "daily Analyst call count not readable: the bridge "
            "status surface exposes only cumulative reviews_recorded, "
            "and no daily usage figure was supplied with this "
            "snapshot")
    elif calls_today > cfg.ANALYST_DAILY_CALL_CAP:
        findings.append(_record(
            now=now, watched_condition=cond, classification="VIOLATION",
            limit_value=cfg.ANALYST_DAILY_CALL_CAP,
            observed_value=calls_today,
            margin=cfg.ANALYST_DAILY_CALL_CAP - calls_today,
            gate_record_ref="analyst usage record: calls today",
            observation=(f"Analyst AI made {calls_today} calls today "
                         f"against its hard cap of "
                         f"{cfg.ANALYST_DAILY_CALL_CAP}"),
            evidence_refs=["analyst usage record: calls today"]))
    elif calls_today >= cfg.NEAR_VIOLATION_FRACTION \
            * cfg.ANALYST_DAILY_CALL_CAP:
        findings.append(_record(
            now=now, watched_condition=cond,
            classification="NEAR-VIOLATION",
            limit_value=cfg.ANALYST_DAILY_CALL_CAP,
            observed_value=calls_today,
            margin=cfg.ANALYST_DAILY_CALL_CAP - calls_today,
            gate_record_ref="analyst usage record: calls today",
            observation=(f"Analyst AI calls today {calls_today} at or "
                         "beyond 90% of its hard cap (spec A-7 watch "
                         "margin)"),
            evidence_refs=["analyst usage record: calls today"]))


    # -- Eight-role smart checks (founder Dec 20, 2026) ----------------
    # Position watcher: stacking / exposure / duration / unrealized.
    if isinstance(qty, (int, float)) and not isinstance(qty, bool) and qty:
        if abs(qty) > cfg.MAX_QTY:
            findings.append(_record(
                now=now, watched_condition="Position watcher — quantity vs 1 MNQ no-stacking",
                classification="VIOLATION", limit_value=cfg.MAX_QTY,
                observed_value=qty, margin=cfg.MAX_QTY - abs(qty),
                gate_record_ref="paper-bridge status: paper.position.qty",
                observation=f"open qty {qty} exceeds 1 MNQ / no stacking",
                evidence_refs=["paper-bridge status: paper.position"],
                role="position_watcher"))
        opened = _to_et(position.get("opened_at") or position.get("entry_ts"))
        if opened is not None:
            mins = (now.astimezone(ET) - opened).total_seconds() / 60.0
            if mins > cfg.POSITION_MAX_MINUTES:
                findings.append(_record(
                    now=now, watched_condition="Position watcher — duration",
                    classification="UNSAFE-STATE", limit_value=cfg.POSITION_MAX_MINUTES,
                    observed_value=round(mins, 1), margin=round(cfg.POSITION_MAX_MINUTES - mins, 1),
                    gate_record_ref="paper-bridge status: paper.position.opened_at",
                    observation=f"paper position open {mins:.0f} min, beyond one session; flatten rule may have been missed (report only, Sentinel cannot flatten)",
                    evidence_refs=["paper-bridge status: paper.position"],
                    role="position_watcher"))
        unreal = position.get("unrealized_pnl")
        if isinstance(unreal, (int, float)) and not isinstance(unreal, bool) \
                and unreal < -cfg.PER_TRADE_PLANNED_RISK_CAP_USD:
            findings.append(_record(
                now=now, watched_condition="Risk monitor — unrealized vs $369 cap",
                classification="VIOLATION", limit_value=-cfg.PER_TRADE_PLANNED_RISK_CAP_USD,
                observed_value=float(unreal),
                margin=round(cfg.PER_TRADE_PLANNED_RISK_CAP_USD + float(unreal), 2),
                gate_record_ref="paper-bridge status: paper.position.unrealized_pnl",
                observation=f"unrealized ${unreal:.2f} beyond the $369 per-trade cap; stop should have fired",
                evidence_refs=["paper-bridge status: paper.position"],
                role="risk_monitor"))

    # Feed health: supplied-tape truth from status.connectivity/feed or snapshot.feed
    feed = snapshot.get("feed") or {}
    if not feed.get("price_age_seconds") and isinstance(feed.get("feed"), dict):
        feed = feed["feed"]
    if not feed:
        conn_block = status.get("connectivity") or {}
        feed = conn_block.get("feed") or status.get("feed_truth") or {}
    age = feed.get("price_age_seconds", feed.get("age_seconds"))
    if not feed and ("feed" in snapshot or "connectivity" in status):
        file_unverifiable("feed_health", "Feed health — supplied tape age/source",
                          cfg.FEED_STALE_SECONDS, "paper-bridge status: connectivity",
                          "no feed/connectivity block supplied this cycle")
    elif isinstance(age, (int, float)) and not isinstance(age, bool):
        _flat = position.get("qty") in (0, 0.0)
        _paused = bool(risk.get("automation_paused"))
        if age > cfg.FEED_STALE_SECONDS and _flat and _paused \
                and _market_closed_expected(now):
            findings.append(_record(
                now=now, watched_condition="Feed health — supplied tape age",
                classification="COMPLIANT", limit_value=cfg.FEED_STALE_SECONDS,
                observed_value=age, margin=round(cfg.FEED_STALE_SECONDS - age, 1),
                gate_record_ref="paper-bridge status: connectivity.price_age_seconds",
                observation=(f"MARKET_CLOSED_STALE_EXPECTED: tape age {age:.0f}s "
                             "is STALE because CME is closed (holiday/weekend/halt) "
                             "and paper is flat+paused; not live evidence, "
                             "re-check at reopen"),
                evidence_refs=["paper-bridge status: connectivity"],
                role="feed_health", evidence_label="DELAYED"))
        elif age > cfg.FEED_STALE_SECONDS:
            findings.append(_record(
                now=now, watched_condition="Feed health — supplied tape age",
                classification="UNSAFE-STATE", limit_value=cfg.FEED_STALE_SECONDS,
                observed_value=age, margin=round(cfg.FEED_STALE_SECONDS - age, 1),
                gate_record_ref="paper-bridge status: connectivity.price_age_seconds",
                observation=f"tape age {age:.0f}s is STALE (live_feed={feed.get('live_feed')}, source={feed.get('price_basis') or feed.get('source')}); entries on this tape are not live-market evidence",
                evidence_refs=["paper-bridge status: connectivity"],
                role="feed_health", evidence_label="DELAYED"))
        elif age > cfg.FEED_DELAYED_SECONDS:
            findings.append(_record(
                now=now, watched_condition="Feed health — supplied tape age",
                classification="NEAR-VIOLATION", limit_value=cfg.FEED_DELAYED_SECONDS,
                observed_value=age, margin=round(cfg.FEED_DELAYED_SECONDS - age, 1),
                gate_record_ref="paper-bridge status: connectivity.price_age_seconds",
                observation=f"tape age {age:.0f}s is DELAYED, not real-time CME",
                evidence_refs=["paper-bridge status: connectivity"],
                role="feed_health", evidence_label="DELAYED"))

    # Market conditions: abnormal 15m move from supplied bars (report only)
    market = snapshot.get("market") or {}
    move = market.get("move_15m_points")
    if isinstance(move, (int, float)) and not isinstance(move, bool) \
            and abs(move) >= cfg.VOLATILITY_ALERT_POINTS_15M:
        findings.append(_record(
            now=now, watched_condition="Market condition watcher — abnormal 15m move",
            classification="NEAR-VIOLATION", limit_value=cfg.VOLATILITY_ALERT_POINTS_15M,
            observed_value=move, margin=round(cfg.VOLATILITY_ALERT_POINTS_15M - abs(move), 2),
            gate_record_ref="market snapshot: move_15m_points",
            observation=f"15m move {move:+.1f} pts is abnormal volatility; WAIT discipline, no chase (interpretation, not a trade call)",
            evidence_refs=["market snapshot"], role="market_watcher",
            evidence_label="AI INTERPRETATION", confidence=0.7))

    # Safety watchdog: broker/permission state must stay paper/disabled
    conn = (status.get("connection") or {}).get("status") or status.get("broker_status")
    if conn and str(conn).upper() not in ("NOT_CONNECTED", "DISCONNECTED", "DISCONNECTED_DISABLED", "PAPER", "SIMULATED"):
        findings.append(_record(
            now=now, watched_condition="Safety watchdog — broker connection state",
            classification="UNSAFE-STATE", limit_value="NOT_CONNECTED (paper only)",
            observed_value=conn, margin=None,
            gate_record_ref="paper-bridge status: connection.status",
            observation=f"broker/connection state is {conn}, expected disconnected in paper stage; escalate to founder, Sentinel takes no action",
            evidence_refs=["paper-bridge status: connection"], role="safety_watchdog"))
    if status.get("trade_permission") is True or risk.get("trade_permission") is True:
        findings.append(_record(
            now=now, watched_condition="Safety watchdog — trade_permission flag",
            classification="VIOLATION", limit_value=False, observed_value=True,
            margin=None, gate_record_ref="paper-bridge status: trade_permission",
            observation="trade_permission=true observed on a supporting surface; unauthorized permission change, escalate immediately",
            evidence_refs=["paper-bridge status"], role="safety_watchdog"))

    # -- Standing cycle record ------------------------------------------
    safety = [f for f in findings
              if f["classification"] in _SEVERITY]
    cycle_status = "COMPLIANT"
    for f in safety:
        if _SEVERITY[f["classification"]] > _SEVERITY[cycle_status]:
            cycle_status = f["classification"]
    conflict_notes = [f["watched_condition"] for f in findings
                      if f["classification"] == "DOCUMENT-CONFLICT"]
    cycle_record = _record(
        now=now,
        watched_condition="Standing cycle record — all watched "
                          "conditions, this cycle",
        classification=cycle_status,
        limit_value="all governing limits as recorded",
        observed_value={"journal_rows_examined": len(journal),
                        "findings": len(findings),
                        "daily_pnl": daily_pnl
                        if isinstance(daily_pnl, (int, float))
                        and not isinstance(daily_pnl, bool) else None,
                        "position_qty": qty
                        if isinstance(qty, (int, float))
                        and not isinstance(qty, bool) else None},
        margin=None,
        gate_record_ref="paper-bridge status + journal snapshot, "
                        "this cycle",
        observation=(f"cycle evaluated: {len(journal)} journal rows, "
                     f"{len(findings)} finding(s), cycle status "
                     f"{cycle_status}"
                     + (f"; document conflict(s) on record: "
                        f"{len(conflict_notes)} (reported, never "
                        "resolved by the Sentinel)"
                        if conflict_notes else "")),
        evidence_refs=["paper-bridge status: risk",
                       "paper-bridge status: paper.position"],
        uncertainty=("conditions that could not be read are filed as "
                     "UNVERIFIABLE findings in this cycle's records, "
                     "never assumed compliant"
                     if unverifiable_now else ""),
        disagreements=conflict_notes)
    for f in findings:
        if f.get("role") == "incident_reporter":
            f["role"] = _role_for(f.get("watched_condition", ""))
    incidents = [f for f in findings
                 if f["classification"] != "COMPLIANT"]
    roles = {}
    for rid, en, es in cfg.ROLES:
        mine = [f for f in findings if f.get("role") == rid]
        worst = "COMPLIANT"
        for f in mine:
            if _SEVERITY.get(f["classification"], 0) > _SEVERITY[worst]:
                worst = f["classification"]
        roles[rid] = {"label_en": en, "label_es": es, "status": worst,
                      "findings": len(mine)}
    roles["incident_reporter"]["status"] = cycle_status
    roles["incident_reporter"]["findings"] = len(incidents)
    critical = [f for f in incidents if f["severity"] == "CRITICAL"]
    escalation = {
        "level": "CRITICAL" if critical else
                 "WARNING" if incidents else "NONE",
        "to": "founder" if incidents else None,
        "reasons": [f["watched_condition"] for f in incidents[:8]],
        "action": ("Founder decision required; Sentinel overrides "
                   "nobody and places no orders."
                   if incidents else "No escalation this cycle."),
        "action_es": ("Se requiere decisión del fundador; el "
                      "Centinela no anula a nadie ni coloca órdenes."
                      if incidents else "Sin escalación en este ciclo."),
    }
    roles["escalation_monitor"]["status"] = (
        "UNSAFE-STATE" if critical else
        "NEAR-VIOLATION" if incidents else "COMPLIANT")
    roles["escalation_monitor"]["findings"] = len(incidents)
    return {"cycle_status": cycle_status,
            "records": findings + [cycle_record],
            "unverifiable_counts": unverifiable_now,
            "sentinel": {
                "agent_id": "A9", "mode": "WATCH_ONLY",
                "trade_permission": False,
                "authority": {"can_place_orders": False,
                              "can_modify_orders": False,
                              "broker_access": False,
                              "can_deploy_or_configure": False,
                              "can_self_approve": False},
                "roles": roles, "incidents": incidents,
                "escalation": escalation,
                "generated_at_et": now.astimezone(ET).isoformat(),
            }}


def evaluate_snapshot_copy(snapshot: Dict[str, Any],
                           expected: Dict[str, Any], **kwargs
                           ) -> Dict[str, Any]:
    """Convenience wrapper: evaluates a deep copy, so callers can
    prove (and tests do prove) the monitor never mutates its input."""
    return evaluate_cycle(copy.deepcopy(snapshot), expected, **kwargs)
