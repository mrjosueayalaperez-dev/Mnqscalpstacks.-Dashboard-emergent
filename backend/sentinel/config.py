"""Sentinel governing values — CONFIG, each with its governing source.

Every value below is taken from its governing document, never inferred
(9+9 spec, Part A §A-2). The four risk figures are DELIBERATELY kept
distinct: they come from different decisions, they are in known
tension, and the Sentinel's job is to REPORT that tension — never to
merge, reconcile, or silently prefer one over another (spec §A-8).
"""

# --- The four distinct risk figures -------------------------------------

#: Founder-defined maximum planned risk per Strategy B trade, in
#: dollars, INCLUDING estimated fees/slippage.
#: Source: founder decision, Dec 5, 2026; reaffirmed Dec 8, 2026
#: ("$369 stays my per-trade planned risk (Dec 5 definition)"), with
#: the reviewer's drawdown reframe withdrawn the same day.
PER_TRADE_PLANNED_RISK_CAP_USD = 369.00
PER_TRADE_CAP_SOURCE = (
    "Founder decision, Dec 5, 2026 (reaffirmed Dec 8, 2026): maximum "
    "planned risk per trade incl. estimated fees/slippage")

#: Stage 0 daily loss limit, in dollars. Founder ruling Dec 17, 2026:
#: keep $369/trade, daily max raised $300 -> $600, resolving spec A-8.
STAGE0_DAILY_LOSS_LIMIT_USD = 600.00  # founder ruling Dec 17, 2026
STAGE0_DAILY_LIMIT_SOURCE = (
    "Founder ruling Dec 17, 2026: $600/day paper loss limit, "
    "$369 per-trade cap kept (spec A-8 resolved)")

#: The risk cap actually deployed in the live paper bridge today.
#: This is an OBSERVED value, not an approved one: it is what
#: ``paper_bridge.B_PAPER_RISK_CAP_DOLLARS`` holds on live main
#: (efdfa59a) and what the live status surface reports as
#: ``strategy_b_paper_profile.risk_cap_dollars``. The mismatch against
#: the founder-approved $369 is a standing finding, reported every
#: cycle until the founder authorizes a reconciliation.
DEPLOYED_BRIDGE_PROFILE_CAP_USD = 200.00
DEPLOYED_PROFILE_SOURCE = (
    "Observed deployed value: paper_bridge.B_PAPER_RISK_CAP_DOLLARS "
    "on live main efdfa59a (status surface: strategy_b_paper_profile."
    "risk_cap_dollars) — NOT the founder-approved cap")

#: Engine bracket ceiling, in ticks. An implementation constraint of
#: the Stage 2 engine (``MAX_BRACKET_TICKS`` in server/paper_bridge
#: validation), separate from every dollar figure above. At the
#: profile's $0.50/tick it bounds stop distance to $200 of stop risk
#: before fees/slippage — which is itself part of why the deployed
#: profile and the approved cap disagree. The ceiling's own status is
#: a founder decision; the Sentinel only watches for breaches of it.
BRACKET_CEILING_TICKS = 400
BRACKET_CEILING_SOURCE = (
    "Engine constant MAX_BRACKET_TICKS (Stage 2 order validation) — "
    "implementation constraint, unchanged by the 9+9 spec")

# --- Planned-risk arithmetic (mirrors paper_bridge._b_planned_risk) -----

#: MNQ tick value at quantity 1: $2.00 per point / 4 ticks per point.
TICK_VALUE_USD = 0.50
#: ESTIMATE — round-trip commissions/fees allowance, one MNQ contract.
EST_FEES_RT_USD = 4.00
#: ESTIMATE — slippage allowance: 2 ticks x $0.50.
EST_SLIPPAGE_USD = 1.00

# --- Detection thresholds (spec Part A §A-7) -----------------------------

#: An observed value at or beyond this fraction of a numeric limit
#: files NEAR-VIOLATION. Detection only — it moves no trading limit.
NEAR_VIOLATION_FRACTION = 0.90

# --- Session window (MQU-SB-001 session as data) -------------------------

SESSION_START_ET = (9, 30)   # legacy day window start
SESSION_END_ET = (16, 0)     # legacy; superseded by windows below
# Founder Strategy B windows (Dec 16-17, 2026): day last entry 3:15 PM,
# flatten 3:30 PM ET; evening 6:00 PM-last entry 3:45 AM, flatten 4:00 AM.
DAY_ENTRY_START_ET = (9, 30); DAY_LAST_ENTRY_ET = (15, 15); DAY_FLATTEN_ET = (15, 30)
EVENING_START_ET = (18, 0); EVENING_LAST_ENTRY_ET = (3, 45); EVENING_FLATTEN_ET = (4, 0)
MAX_QTY = 1  # 1 MNQ, no stacking
FEED_STALE_SECONDS = 900       # >15m supplied-tape age = stale incident
FEED_DELAYED_SECONDS = 120     # >2m = DELAYED label
VOLATILITY_ALERT_POINTS_15M = 120.0  # abnormal-move watch threshold (report only)
POSITION_MAX_MINUTES = 390     # longer than a day session = duration incident
ROLES = [
 ("risk_monitor","Risk Monitor","Monitor de riesgo"),
 ("position_watcher","Position Watcher","Vigilante de posición"),
 ("compliance_monitor","Rule Compliance Monitor","Monitor de cumplimiento"),
 ("market_watcher","Market Condition Watcher","Vigilante del mercado"),
 ("feed_health","Feed Health Monitor","Monitor de salud del feed"),
 ("safety_watchdog","Safety Watchdog","Guardián de seguridad"),
 ("incident_reporter","Incident Reporter","Reportero de incidentes"),
 ("escalation_monitor","Independent Escalation Monitor","Monitor de escalación"),
]

# --- Analyst AI cap (spec Part A §A-2 item 9) ----------------------------

#: Hard cap on Analyst AI calls per day; the Analyst is proposal-only.
ANALYST_DAILY_CALL_CAP = 10
ANALYST_CAP_SOURCE = (
    "Verified configuration, Dec 4-7, 2026: Analyst AI hard cap "
    "10 calls/day, proposal-only")
