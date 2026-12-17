"""Independent Validator (A8) governing values — CONFIG, each with
its governing source. Every value below is taken from its governing
document, never inferred: the eight-agent spec (2026-12-07, §A3
shared evidence format, §A4 agent A8) and the Footprint & Delta /
Volume & Candle Interface Contract (2026-12-08). Where a value is an
engineering interpretation rather than a governed number, it is
labeled ENGINEERING_CHOICE and reported in the build's evidence note.
"""

# --- Verdict vocabulary --------------------------------------------------

#: Per-claim verdicts, eight-agent spec §A4 (A8): "validation record
#: per cycle: CONFIRMED | DISCREPANCY (+values) | UNVERIFIABLE
#: (+reason) per checked claim." This is the canonical vocabulary
#: carried in each verdict record's ``classification`` field.
VERDICTS = ("CONFIRMED", "DISCREPANCY", "UNVERIFIABLE")

#: The build task's wording used AGREE | DISAGREE | UNVERIFIABLE for
#: the same three verdicts. Rather than silently pick one vocabulary,
#: every verdict record carries BOTH: ``classification`` in the spec
#: vocabulary above (canonical) and ``verdict_alias`` in the task
#: wording. The divergence is flagged in the evidence note for
#: ratification; the mapping itself is exact and total.
VERDICT_ALIASES = {"CONFIRMED": "AGREE", "DISCREPANCY": "DISAGREE",
                   "UNVERIFIABLE": "UNVERIFIABLE"}

# --- The shared evidence envelope (contract §1.1) ------------------------

#: Fields every A3 evidence record must carry (contract §1.1, from
#: eight-agent spec §A3). A record missing ``data_label``,
#: ``evidence_refs``, or ``uncertainty`` is malformed per spec §A3;
#: this validator treats ANY missing required field as a DISCREPANCY
#: against the governing format.
REQUIRED_ENVELOPE_FIELDS = (
    "agent_id", "timestamp_et", "timestamp_utc", "instrument",
    "timeframe", "data_source", "data_label", "observation",
    "classification", "evidence_refs", "confidence",
    "confidence_basis", "uncertainty", "disagreements", "status_rung",
)

#: ``confidence_basis`` is required as its own key: contract §1.1
#: defines the confidence field as "number 0.00-1.00 + basis line",
#: and the house envelope shape established by the A9 Sentinel
#: carries the basis as a sibling ``confidence_basis`` key. Flagged
#: in the evidence note as an interpretation.

#: Legal ``data_label`` values (contract §1.1 / spec §A2). A label is
#: never upgraded beyond what the named source supports.
DATA_LABELS = ("LIVE-CME", "DELAYED-ESTIMATE", "PAPER", "NOT-PURCHASED")

#: Legal ``status_rung`` values (contract §1.1 / spec §A0.3 ladder).
STATUS_RUNGS = ("BUILT", "TESTED", "DEPLOYED", "OPERATIONAL",
                "INDEPENDENTLY VALIDATED")

#: Legal timeframes (contract §1.1).
TIMEFRAMES = ("1m", "5m", "15m", "session")

# --- Provenance (contract §1.2, §5, §3.5) --------------------------------

#: The only bar-derived buy/sell estimator either validated agent may
#: use (contract §3.5, rule 1). A record containing split values must
#: name it in its provenance; A8 re-derives under this name only,
#: from its own re-implementation in ``validator.py``.
ESTIMATOR_NAME = "ESTIMATOR_CLOSE_POSITION_V1"
ESTIMATOR_SOURCE = (
    "Interface Contract 2026-12-08 §3.5: ESTIMATOR_CLOSE_POSITION_V1 "
    "is the only bar-derived split either agent may use")

# --- Confidence caps (contract §5.3) -------------------------------------

#: A4 records whose inputs are bar-derived estimates (spec §A4).
CAP_BAR_DERIVED = 0.70
#: Anything derived from the DOM tape ladder (contract §5.4).
CAP_LADDER_DERIVED = 0.60
#: A classification resting on an unmeasurable source (spec §A2's
#: rule, applied per contract §5.3).
CAP_UNMEASURABLE_SOURCE = 0.50
CAPS_SOURCE = (
    "Interface Contract 2026-12-08 §5.3: A4 bar-derived <= 0.70; "
    "ladder-derived <= 0.60; unmeasurable source <= 0.50")

#: The binding honesty words for ladder-derived data (contract §5.4):
#: any record consuming ladder data carries "tape ladder — estimated"
#: in its ``uncertainty`` field and ``data_label: DELAYED-ESTIMATE``.
LADDER_LABEL_SOURCE = (
    "Interface Contract 2026-12-08 §5.4: ladder-derived records "
    "carry 'tape ladder — estimated' and DELAYED-ESTIMATE")

# --- Session and timestamp semantics (contract §2) ------------------------

#: Session membership is by bar start: [09:30, 16:00) ET
#: (contract §2.4, from the governing spec-as-data session block).
SESSION_START_ET = (9, 30)    # 09:30 AM ET
SESSION_END_ET = (16, 0)      # 4:00 PM ET
# Founder ruling Dec 16, 2026 (PR #56): the paper evening session
# re-arms 18:00 ET, last entry 03:45, flatten 04:00 ET. Bars starting
# in [18:00, 24:00) or [00:00, 04:00) ET are therefore in-session;
# before this, every evening bar was filed DISCREPANCY against a
# day-only session definition the founder had superseded.
EVENING_START_ET = (18, 0)    # 6:00 PM ET
EVENING_END_ET = (4, 0)       # 4:00 AM ET (wraps midnight)
SESSION_SOURCE = (
    "Interface Contract 2026-12-08 §2.4: session [09:30, 16:00) ET, "
    "membership by bar start; bars named by bucket start (§2.2); "
    "plus founder Dec 16, 2026 evening session [18:00, 04:00) ET "
    "(PR #56)")

#: Timeframe durations in minutes, for bar-close / knowability math.
TIMEFRAME_MINUTES = {"1m": 1, "5m": 5, "15m": 15}

# --- Numeric comparison ----------------------------------------------------

#: Absolute tolerance when comparing a claimed split value against
#: the re-derived value. ENGINEERING_CHOICE: split values are
#: volumes; 0.01 accepts float-rounding in honest records while any
#: economically meaningful tamper or allocation error exceeds it by
#: orders of magnitude. Flagged in the evidence note.
VALUE_TOLERANCE = 0.01

# --- Stale-as-fresh detection (spec §A4 A2 rule, applied by A8) -----------

#: How long the newest source bar's close may lag a record's decision
#: instant before the record is stale-as-fresh (unless the record
#: itself discloses staleness). The dashboard feed's known delay is
#: ~10 minutes (contract §5.1); the DELAYED-ESTIMATE tolerance adds
#: grace above it. LIVE-CME is real-time, so its tolerance is short.
#: ENGINEERING_CHOICE values, flagged in the evidence note; the RULE
#: (fresh requires bar time within the source's known-delay threshold)
#: is spec §A4 (A2)'s, and stale-as-fresh is one of A8's three
#: planted-error classes (spec §A4, A8 testing criteria).
STALE_TOLERANCE_SECONDS = {"DELAYED-ESTIMATE": 900, "LIVE-CME": 120}
STALE_SOURCE = (
    "Eight-agent spec §A4 (A2): a fresh verdict requires a bar time "
    "within the freshness threshold for that source's known delay; "
    "dashboard feed known delay ~10 min (contract §5.1)")
