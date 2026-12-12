"""A4 governing values — CONFIG, each with its governing source.

Values are taken from their governing documents, never inferred:
the adopted eight-agent spec (SPEC), the spec-as-data session block,
and the Footprint/VolCandle interface contract (Dec 8, 2026, cited as
CONTRACT). Where no governing value exists (absorption parameters),
the value is declared here as an ENGINEERING_DEFAULT and labeled as
such in every record it touches — the contract §3.3 treatment for
unversioned defaults, applied to A4. Nothing in this module upgrades
an engineering default into a founder-approved value (CONTRACT §5.6).
"""

# --- Identity -----------------------------------------------------------

AGENT_ID = "A4"
ENGINE_VERSION = "footprint-delta-agent 0.1.0 (branch build, not deployed)"

# --- The shared estimator (CONTRACT §3.5) -------------------------------

#: The ONLY bar-derived buy/sell split either A4 or A5 may use.
#: Identical formula in OrderFlowChart.js (buyFrac) and domLadder.js
#: (buyFraction). If the formula ever changes, the name versions.
ESTIMATOR_NAME = "ESTIMATOR_CLOSE_POSITION_V1"

# --- Session (CONTRACT §2.4; spec-as-data `session` block) --------------

TIMEZONE_NAME = "America/New_York"
SESSION_OPEN = "09:30"          # bars before the open are not evaluated
SESSION_END = "16:00"           # membership: 09:30 <= bar_start < 16:00 ET
SESSION_BASIS = "SPEC_SESSION"  # CONTRACT §2.4 — not CALENDAR_DAY_APPROX

# --- Sources and labels (CONTRACT §5.1) ---------------------------------

DATA_SOURCE_DASHBOARD = "dashboard feed (Yahoo NQ=F)"
DATA_LABEL_DASHBOARD = "DELAYED-ESTIMATE"

# --- Confidence (CONTRACT §5.3; SPEC §A4) --------------------------------

#: Hard cap on any A4 record whose inputs are bar-derived estimates.
CONFIDENCE_CAP_A4 = 0.70
#: Delayed dashboard estimates sit below the cap: the splits are
#: estimator output over a ~10-minute-delayed feed whose volume is the
#: E-mini contract's (CONTRACT §3.4, §5.3).
CONFIDENCE_BY_LABEL = {
    "DELAYED-ESTIMATE": 0.60,
    "LIVE-CME": 0.70,
}
CONFIDENCE_BASIS_BY_LABEL = {
    "DELAYED-ESTIMATE": (
        "bar-derived estimator splits over a ~10-minute-delayed feed "
        "with E-mini volume; below the 0.70 A4 cap (SPEC A4)"),
    "LIVE-CME": (
        "bar-derived estimator splits over a live CME feed; at the "
        "0.70 A4 cap (SPEC A4) — splits remain estimates, never "
        "exchange-reported bid/ask"),
}
#: Absorption candidates rest on unpinned parameters (below), so they
#: are reported at the unmeasurable-source ceiling of CONTRACT §5.3.
CONFIDENCE_ABSORPTION = 0.50
CONFIDENCE_INSUFFICIENT = 0.0

# --- Footprint / profile geometry (as built in OrderFlowChart.js) --------

#: Price cells per footprint bar (FE FootprintView: cells = 5).
FOOTPRINT_CELLS = 5
#: Base cell weight 1.0; the close cell carries weight
#: 1.0 + CLOSE_CELL_EXTRA_WEIGHT (FE: `1 + (i === closeCell ? 1.5 : 0)`).
#: CONTRACT §1.4 paraphrases this as "weight 1.5 for the close cell";
#: the code's arithmetic governs the as-built mapping — see the build
#: evidence note's discrepancy entry. Weights are normalized per bar.
CLOSE_CELL_EXTRA_WEIGHT = 1.5
#: Volume-profile rows over the input window's high-low span
#: (FE VolumeProfileView: N = 22).
PROFILE_ROWS = 22
#: Tick size, points (spec-as-data instrument block).
TICK_SIZE = 0.25

# --- Absorption parameters — ENGINEERING_DEFAULT, UNPINNED ----------------
#
# SPEC §A4 names absorption ("effort against price with no progress")
# as an A4 responsibility and requires every claim to cite the price
# level, the effort measure, and the price-progress measure over the
# same window. NO numeric absorption threshold exists in the spec, the
# spec-as-data, or the code (the A4 analogue of CONTRACT OI-3). The
# parameters below are therefore declared engineering defaults: every
# absorption record cites ABSORPTION_PARAMS_VERSION and names the
# unpinned status in its uncertainty field. They are not founder-
# approved and must not be presented as such (CONTRACT §5.6).

ABSORPTION_PARAMS_VERSION = "ENGINEERING_DEFAULT_V1 (unpinned)"
#: Rolling window of consecutive 1m session bars per absorption test.
ABSORPTION_WINDOW_BARS = 3
#: Effort: |sum of bar deltas over the window| as a share of the
#: window's total volume must reach this share (one-sided effort).
ABSORPTION_EFFORT_MIN_SHARE = 0.50
#: Progress: |last close - first open| over the same window, in ticks,
#: must not exceed this (effort produced no price progress).
ABSORPTION_PROGRESS_MAX_TICKS = 2.0

# --- Mandatory uncertainty statements (CONTRACT §3.4, §3.5) --------------

UNCERTAINTY_ESTIMATOR = (
    "buy/sell splits are estimates from ESTIMATOR_CLOSE_POSITION_V1, "
    "never exchange-reported bid/ask")
UNCERTAINTY_EMINI_VOLUME = "volume is E-mini NQ volume, not MNQ volume"
UNCERTAINTY_DELAYED = (
    "dashboard feed delayed ~10 minutes (DELAYED-ESTIMATE)")
UNCERTAINTY_ABSORPTION_PARAMS = (
    "absorption parameters are ENGINEERING_DEFAULT_V1 (unpinned): no "
    "spec threshold exists for absorption; the flag is a candidate for "
    "review, not a validated classification")
