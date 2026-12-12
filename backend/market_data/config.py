"""Market Data agent (A2) governing values — CONFIG, each with its source.

Every value below is taken from its governing document or from the
deployed code it describes, never inferred. Where the spec and the
deployed code use different vocabularies, both are recorded and the
difference is filed as an open item in the build evidence — this file
does not silently reconcile them.
"""

# --- Sources (eight-agent spec §A2, source table) ------------------------

#: The dashboard's machine-readable price source: Yahoo Finance NQ=F,
#: 1-minute bars. NQ (E-mini) and MNQ (Micro) trade at the same price;
#: the volume in these bars is E-MINI volume, never MNQ volume.
DASHBOARD_SOURCE_NAME = "dashboard feed (Yahoo NQ=F)"
DASHBOARD_SOURCE_LABEL = "DELAYED-ESTIMATE"  # spec §A2, required label

#: The founder's TradingView (CME) leg: real-time MNQ1! on his paid
#: data. No machine-readable TradingView feed reaches this backend —
#: the leg depends on the founder's signed-in session (eight-agent
#: roster audit, data gap 7). A2 can therefore only file it
#: UNVERIFIABLE; it never fabricates a verdict for it.
TRADINGVIEW_SOURCE_NAME = "TradingView (CME)"
TRADINGVIEW_SOURCE_LABEL = "LIVE-CME"  # spec §A2, required label

#: The signals receiver (TradingView alert webhook -> paper pipeline).
#: Its status surface is a PAPER pipeline surface (Sentinel precedent:
#: bridge surfaces carry the PAPER label). The alert feed's own data
#: label depends on TV_DATA_MODE (market_feed.tv_data_mode, default
#: "delayed") and is not verifiable from the receiver surface itself —
#: every receiver record states that in its uncertainty field.
RECEIVER_SOURCE_NAME = "signals receiver (TradingView webhook)"
RECEIVER_SOURCE_LABEL = "PAPER"

# --- Freshness bands (spec §A2 evidence requirements) --------------------
#
# Spec: "a 'fresh' verdict requires a bar time within the freshness
# threshold of wall-clock time for that source's known delay", and
# confidence is "a function of measured delay vs. the source's stated
# delay". The deployed feed code supplies the two numbers:
#
# * stated delay ~600s — market_feed.py module docstring: "Yahoo
#   Finance CME endpoint returns DELAYED NQ futures (typically ~10
#   minutes)"; spec §A2 source table: "1m bars, delayed ~10 min".
# * display-stale threshold 900s — market_feed.BARS_DISPLAY_STALE_SECONDS,
#   the age beyond which the served window is reported stale to clients.

#: The Yahoo source's stated delay, in seconds (~10 minutes).
STATED_DELAY_SECONDS = 600.0

#: Beyond this newest-bar age the window is stale (mirrors
#: market_feed.BARS_DISPLAY_STALE_SECONDS = 900.0).
STALE_THRESHOLD_SECONDS = 900.0

#: measured delay <= STATED_DELAY_SECONDS            -> FRESH
#: STATED_DELAY < measured delay <= STALE_THRESHOLD  -> DELAYED-WITHIN-TOLERANCE
#: measured delay > STALE_THRESHOLD                  -> STALE
#: (GAP outranks the two in-tolerance bands and is outranked by STALE;
#:  SOURCE-DOWN outranks everything — see market_data.py precedence.)

#: A newest bar further in the future than this is a source/clock
#: anomaly, not freshness: the verdict files UNVERIFIABLE.
FUTURE_BAR_TOLERANCE_SECONDS = 60.0

# --- Receiver health ------------------------------------------------------

#: server.py /signals/receiver-status: receiver_live is true when the
#: last inbound signal event is younger than 15 minutes.
RECEIVER_LIVE_CUTOFF_SECONDS = 900.0

# --- Session (MQU-SB-001 session as data) ---------------------------------
#
# The Strategy B session is 09:30-16:00 ET (spec-as-data; the same
# window server.py uses for its in-RTH check). Gap detection is scoped
# to this window: a missing minute inside it is an output (spec §A2:
# "silently accepting a feed gap" is prohibited); minutes outside the
# session are not A2's gap business.

SESSION_START_ET = (9, 30)   # 09:30 AM ET
SESSION_END_ET = (16, 0)     # 4:00 PM ET

# --- Confidence (spec §A2) -------------------------------------------------

#: "any unmeasurable source is reported at confidence <= 0.50 with the
#: reason". A2 files unmeasurable checks at 0.0 (Sentinel precedent for
#: UNVERIFIABLE), which satisfies the cap.
UNMEASURABLE_CONFIDENCE_CAP = 0.50

#: Confidence for verdicts measured directly from bar timestamps or
#: the receiver's own surface fields.
DIRECT_MEASUREMENT_CONFIDENCE = 0.95

#: Confidence for a SOURCE-DOWN verdict (absence measured directly,
#: cause not decided by A2).
SOURCE_DOWN_CONFIDENCE = 0.90

# --- Identity ---------------------------------------------------------------

ENGINE_VERSION = "market-data-agent A2 v0.1 (branch market-data-agent)"

#: Session basis stated on every record (interface contract §2).
SESSION_BASIS = "ET session 09:30-16:00, bars named by bucket start"
