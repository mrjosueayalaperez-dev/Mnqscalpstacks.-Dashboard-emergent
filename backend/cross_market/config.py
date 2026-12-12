"""A7 Cross-Market — configuration and governing constants.

Every governing value here is labeled with its source. Values marked
ENGINEERING_DEFAULT are engineering interpretations, NOT founder
rules, and no record emitted by this package may present them as
founder-approved (interface contract §5.6 — no silent upgrades).
"""

from __future__ import annotations

#: Identity stamped into every record's provenance block.
ENGINE_ID = "A7"
ENGINE_VERSION = "cross-market-1.0"

#: The founder's ten-to-one instrument-family rule (standing rule,
#: MEMORY): comparisons are valid ONLY within a family — NQ vs. MNQ or
#: ES vs. MES, NEVER ES vs. MNQ. Each family shares one price scale
#: (the micro trades at the same price as its E-mini); the ten-to-one
#: is the contract-size ratio ($20/pt vs. $2/pt; $50/pt vs. $5/pt).
#: A cross-family pair is not a weaker comparison — it is a category
#: error, and this package refuses it structurally.
FAMILIES = {
    "NQ": ("NQ", "MNQ"),
    "ES": ("ES", "MES"),
}

#: data_label vocabulary (SPEC §A2, interface contract §1.1). A label
#: is never upgraded by this package.
VALID_DATA_LABELS = ("LIVE-CME", "DELAYED-ESTIMATE", "PAPER", "NOT-PURCHASED")

#: Divergence classification vocabulary (this package's §A7 output).
#: Direction-based over the matched window — deliberately NOT a
#: magnitude threshold: no founder-approved divergence magnitude
#: exists in any spec, and inventing one would be a silent upgrade.
DIVERGENCE_ALIGNED = "ALIGNED"
DIVERGENCE_DIVERGENT = "DIVERGENT"
DIVERGENCE_ONE_SIDED = "ONE_SIDED"
CLASSIFICATION_UNVERIFIABLE = "UNVERIFIABLE"

#: Confidence values (ENGINEERING_DEFAULT, per contract §5.3 rules):
#: a comparison is only reliance-grade when both legs carry the SAME
#: data_label from the same source class (Zelator, Dec 8, 2026:
#: same-timestamp, same-label comparison must hold before any
#: divergence conclusion is relied on). Mixed labels are reported at
#: reduced confidence with the mismatch named (SPEC §A7), never
#: silently averaged.
CONFIDENCE_SAME_LABEL = {
    "LIVE-CME": 0.70,
    "DELAYED-ESTIMATE": 0.60,
    "PAPER": 0.60,
    "NOT-PURCHASED": 0.0,
}
CONFIDENCE_MIXED_LABEL = 0.40

#: News-window widths around a scheduled event, mirroring
#: intelligence_layer/news_calendar.py's own constants.
#: ENGINEERING_DEFAULT there and here — a placeholder width chosen by
#: engineering, NOT a founder rule.
NEWS_WINDOW_BEFORE_MINUTES = 30
NEWS_WINDOW_AFTER_MINUTES = 30

#: News-proximity states (SPEC §A7 output format).
NEWS_CLEAR = "CLEAR"
NEWS_EVENT_WINDOW = "EVENT-WINDOW"
NEWS_UNCOVERED = "UNCOVERED"
