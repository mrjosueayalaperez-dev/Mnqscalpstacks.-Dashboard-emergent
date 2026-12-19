"""Dec 19, 2026 dashboard gap fixes — authored assertions.

1. Public GET /api/health: minimal five-field PAPER payload, no
   secrets/internals (source assertions; importing server.py would
   pull Mongo/auth wiring, so the handler shape is asserted on text).
2. /api/market/context payload (market_context._build_context, pure):
   as_of/stale/source-delay label present, pos_in_day_pct clamped to
   0-100, inconsistent range flagged.
3. Risk status automated_entries label: never NOT BLOCKED while
   paused and/or UNAPPROVED (source assertions on paper_bridge.py,
   whose status() needs the full bridge harness to execute).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import market_context as mc  # noqa: E402

BACKEND = os.path.join(os.path.dirname(__file__), "..")


def _source(name):
    with open(os.path.join(BACKEND, name), encoding="utf-8") as fh:
        return fh.read()


def _series(current=105.0, today_high=110.0, today_low=100.0,
            regular_market_time=1_700_000_000):
    return {
        "meta": {"regularMarketPrice": current,
                 "regularMarketTime": regular_market_time},
        "timestamps": [1_699_900_000, 1_700_000_000],
        "opens": [98.0, 101.0],
        "highs": [102.0, today_high],
        "lows": [95.0, today_low],
        "closes": [100.0, current],
        "volumes": [1000, 1200],
    }


# --- 2. market context -------------------------------------------------

def test_market_context_freshness_fields_present_and_fresh():
    ctx = mc._build_context(_series(), now_epoch=1_700_000_300)
    assert ctx["as_of"] is not None
    assert ctx["as_of_epoch"] == 1_700_000_000
    assert ctx["age_seconds"] == 300.0
    assert ctx["stale"] is False
    assert "DELAYED" in ctx["source_delay"]
    assert "not real-time" in ctx["delay_label"]
    assert ctx["source"] == "yahoo:NQ=F (10d daily)"  # backward compat


def test_market_context_stale_when_old_or_undated():
    old = mc._build_context(_series(), now_epoch=1_700_000_000 + 901)
    assert old["stale"] is True
    undated = _series(regular_market_time=None)
    undated["timestamps"] = []
    ctx = mc._build_context(undated, now_epoch=1_700_000_000)
    assert ctx["as_of"] is None
    assert ctx["stale"] is True


def test_pos_in_day_pct_clamped_and_inconsistency_flagged():
    above = mc._build_context(
        _series(current=115.0), now_epoch=1_700_000_000)
    assert above["pos_in_day_pct"] == 100.0
    assert above["pos_in_day_pct_raw"] == 150.0
    assert above["pos_in_day_pct_clamped"] is True
    assert above["range_inconsistent"] is True

    below = mc._build_context(
        _series(current=95.0), now_epoch=1_700_000_000)
    assert below["pos_in_day_pct"] == 0.0
    assert below["range_inconsistent"] is True

    inside = mc._build_context(_series(), now_epoch=1_700_000_000)
    assert inside["pos_in_day_pct"] == 50.0
    assert inside["pos_in_day_pct_clamped"] is False
    assert inside["range_inconsistent"] is False


# --- 1. public health ----------------------------------------------------

def test_public_health_endpoint_minimal_paper_payload():
    src = _source("server.py")
    assert '@api_router.get("/health", tags=["public"])' in src
    handler = src.split('@api_router.get("/health"', 1)[1].split(
        "\n# Watchlist Routes", 1)[0]
    for field in ('"status": "ok"', '"environment": "PAPER"',
                  '"paper_only": True', '"automation_paused"',
                  '"position_flat"'):
        assert field in handler
    # No secrets or internals leak through the public probe.
    for forbidden in ("MONGO", "SECRET", "API_KEY", "balance",
                      "daily_pnl", "account", "Depends"):
        assert forbidden not in handler


# --- 3. automated_entries label -------------------------------------------

def test_automated_entries_never_not_blocked_when_paused_or_unapproved():
    src = _source("paper_bridge.py")
    assert '"BLOCKED_PAUSED_OR_UNAPPROVED"' in src
    assert "_paused_or_unapproved" in src
    # NOT BLOCKED survives only as the final all-gates-clear branch,
    # after recovery / inconsistency / paused-or-unapproved / kill.
    block = src.split("_automated_entries = (", 1)[1][:800]
    assert block.index("RECOVERY PENDING") < block.index("NOT BLOCKED")
    assert block.index("INCONSISTENCY") < block.index("NOT BLOCKED")
    assert block.index("BLOCKED_PAUSED_OR_UNAPPROVED") < \
        block.index("NOT BLOCKED")
    assert block.index("BLOCKED_KILL_SWITCH") < block.index("NOT BLOCKED")
    # Backward-compatible field name in the status payload.
    assert '"automated_entries": _automated_entries,' in src
