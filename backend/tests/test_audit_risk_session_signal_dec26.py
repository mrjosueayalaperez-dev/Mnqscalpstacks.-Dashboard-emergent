"""Dec 26 audit: $369/-$600 authority, session OPEN/CLOSED truth,
stale/conflicting signal never actionable, six-chart identity,
journal-traced markers. Paper only; no journal writes."""
import math
import pathlib
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import market_calendar as mc  # noqa: E402
from trade_markers import build_trade_markers  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _et(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=mc.ET_ZONE)


def test_globex_closed_saturday_and_halt_open_sunday_evening():
    assert mc.cme_globex_open(_et(2026, 12, 26, 6, 41)) is False  # Sat
    assert mc.cme_globex_open(_et(2026, 12, 27, 17, 59)) is False  # Sun pre-open
    assert mc.cme_globex_open(_et(2026, 12, 27, 18, 0)) is True
    assert mc.cme_globex_open(_et(2026, 12, 28, 17, 30)) is False  # daily halt
    assert mc.cme_globex_open(_et(2026, 12, 25, 10, 0)) is False  # Christmas


def test_rth_dst_correct_and_closed_at_1600():
    # EDT (UTC-4): 13:30 UTC = 09:30 ET in July; fixed UTC-5 said 08:30.
    assert mc.ny_rth_open(datetime(2026, 7, 6, 13, 30,
                                   tzinfo=timezone.utc)) is True
    assert mc.ny_rth_open(_et(2026, 12, 28, 16, 0)) is False
    assert mc.ny_rth_open(_et(2026, 12, 26, 10, 0)) is False  # Saturday


def test_markers_duplicate_and_unidentified_executions_flagged():
    rows = [
        {"seq": 1, "kind": "EXECUTION", "signal_id": "a",
         "entry": {"action": "BUY", "symbol": "MNQ", "fill_price": 100.0,
                   "sl_price": 90.0, "tp_price": 110.0}},
        {"seq": 2, "kind": "EXECUTION", "signal_id": "a",
         "entry": {"action": "BUY", "symbol": "MNQ", "fill_price": 101.0,
                   "sl_price": 91.0, "tp_price": 111.0}},
        {"seq": 3, "kind": "EXECUTION",
         "entry": {"action": "BUY", "fill_price": float("nan"),
                   "sl_price": 90.0, "tp_price": 110.0}},
    ]
    out = build_trade_markers(rows)
    flags = [f for m in out["markers"] for f in m["flags"]]
    assert out["duplicate_or_unidentified_executions"] == 2
    assert "DUPLICATE_EXECUTION" in flags
    assert "EXECUTION_NO_SIGNAL_ID" in flags
    assert out["markers_total"] == 3  # nothing silently dropped
    orphan = [m for m in out["markers"]
              if "EXECUTION_NO_SIGNAL_ID" in m["flags"]][0]
    assert orphan["entry_price"] is None  # NaN is not a price
    assert orphan["symbol"] is None  # never invented as MNQ
    assert all(m["entry_price"] is None or math.isfinite(m["entry_price"])
               for m in out["markers"])


def test_legacy_100_retired_frontend():
    for rel in ("frontend/src/components/ExecutionHub.js",
                "frontend/src/components/SafetySentinel.js"):
        src = (ROOT / rel).read_text()
        assert "DAILY_LIMIT = -100" not in src
        assert "DAILY_LIMIT = -600" in src
    dual = (ROOT / "frontend/src/components/DualGate.js").read_text()
    assert "$369 / -$600" in dual and ">$100<" not in dual


def test_server_guards_present():
    src = (ROOT / "backend/server.py").read_text()
    assert "cme_globex_open" in src and "ny_rth_open" in src
    assert "stale/missing tape" in src
    assert "conflicting long+short" in src
    assert '"actionable"' in src and '"conflicting"' in src
    assert "unsupported candle timeframe" in src
    assert "Planned risk $" in src and "exceeds $369 cap" in src
    assert "MNQ paper only" in src


def test_six_chart_identity_labels():
    prices = (ROOT / "frontend/src/components/dashboard/"
              "sixChartPrices.js").read_text()
    assert "NQ-priced, not native MNQ" in prices
    assert "IDENTITY MISMATCH" in prices
    layout = (ROOT / "frontend/src/components/dashboard/"
              "sixChartLayout.js").read_text()
    assert "LIVE LEVELS" not in layout
    assert "NOT ACTIONABLE" in layout
