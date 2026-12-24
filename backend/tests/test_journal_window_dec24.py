"""Bounded journal-window reads (Dec 24, 2026).

Proves _journal_rows_by_kind is bounded at the query level (newest
N rows per kind, ascending seq order preserved) and that the three
callers keep their semantics: signal-alerts identical to the old
unbounded read (alerts list + exact routine count), pnl-sessions
counters identical for dates inside the window, trade-markers
capped list identical, with window scope disclosed additively.
Paper only; reads only; no trading logic touched.
"""
import hashlib
import json
import os
import sqlite3
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def _stub(name, **attrs):
    if name not in sys.modules:
        try:
            __import__(name)
            return sys.modules[name]
        except Exception:
            mod = types.ModuleType(name)
            for k, v in attrs.items():
                setattr(mod, k, v)
            sys.modules[name] = mod
            return mod
    return sys.modules[name]


class _Router:
    def __init__(self, prefix=None, tags=None):
        self.routes = {}

    def get(self, path):
        def deco(fn):
            self.routes[("GET", path)] = fn
            return fn
        return deco

    def post(self, path):
        def deco(fn):
            self.routes[("POST", path)] = fn
            return fn
        return deco


_fastapi = _stub("fastapi", APIRouter=_Router,
                 Query=lambda default=None: default, Request=object)
if not hasattr(_fastapi, "APIRouter"):
    _fastapi.APIRouter = _Router
    _fastapi.Query = lambda default=None: default
    _fastapi.Request = object
_resp = _stub("fastapi.responses",
              JSONResponse=lambda status_code=200, content=None: content)
if not hasattr(_resp, "JSONResponse"):
    _resp.JSONResponse = lambda status_code=200, content=None: content
_stub("paper_bridge", PaperBridge=object,
      GATE2A_STALENESS_THRESHOLD_SECONDS=900,
      GATE2A_RECOVERY_WINDOW_SECONDS=900)
_stub("tv_paper_execution",
      handle_tv_paper_webhook=lambda *a, **k: (200, {}),
      tv_paper_status=lambda *a, **k: {})
_stub("signal_pipeline", default_store_path=lambda: ":memory:")

import paper_bridge_api as api  # noqa: E402
from signal_alerts import BLOCKED_REASONS, build_signal_alerts  # noqa: E402


def _make_db(path, rows):
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE bridge_journal (seq INTEGER PRIMARY KEY"
        " AUTOINCREMENT, ts TEXT NOT NULL, signal_id TEXT,"
        " kind TEXT NOT NULL, entry TEXT NOT NULL)")
    for ts, sig, kind, entry in rows:
        conn.execute(
            "INSERT INTO bridge_journal (ts, signal_id, kind, entry)"
            " VALUES (?, ?, ?, ?)",
            (ts, sig, kind,
             entry if isinstance(entry, str) else json.dumps(entry)))
    conn.commit()
    conn.close()
    return str(path)


def _seed_rows(n_routine=5000):
    rows = []
    # Old executions/exits far behind a routine-rejection flood.
    for i in range(5):
        rows.append((f"2026-12-20T10:0{i}:00+00:00", f"old-{i}",
                     "EXECUTION",
                     {"ts": f"2026-12-20T10:0{i}:00+00:00",
                      "action": "BUY", "symbol": "MNQ",
                      "fill_price": 28000.0 + i, "sl_price": 27950.0,
                      "tp_price": 28080.0, "daily_pnl": 0.0,
                      "api_key": "must-not-leak",
                      "resulting_position": {"side": "LONG", "qty": 1}}))
        rows.append((f"2026-12-20T11:0{i}:00+00:00", f"old-{i}", "EXIT",
                     {"ts": f"2026-12-20T11:0{i}:00+00:00",
                      "action": "EXIT_LONG", "fill_price": 28010.0 + i,
                      "exit_pnl": 10.0, "daily_pnl": 10.0 * (i + 1),
                      "exit_reason": "TAKE_PROFIT",
                      "resulting_position": {"side": None, "qty": 0}}))
    for i in range(n_routine):
        rows.append(("2026-12-24T09:00:00+00:00", f"r-{i}", "REJECTION",
                     {"reason": "NOT_QUALIFIED"}))
    rows.append(("2026-12-24T09:30:00+00:00", "blocked-1", "REJECTION",
                 {"reason": "AUTOMATION_PAUSED"}))
    rows.append(("2026-12-24T09:31:00+00:00", "bad-json", "REJECTION",
                 "not json{"))
    # Recent day session (Dec 24 ET = 15:00 UTC) execution + exit.
    rows.append(("2026-12-24T15:00:00+00:00", "new-1", "EXECUTION",
                 {"ts": "2026-12-24T15:00:00+00:00", "action": "BUY",
                  "symbol": "MNQ", "fill_price": 28100.0,
                  "sl_price": 28050.0, "tp_price": 28180.0,
                  "daily_pnl": 50.0,
                  "resulting_position": {"side": "LONG", "qty": 1}}))
    rows.append(("2026-12-24T15:20:00+00:00", "new-1", "EXIT",
                 {"ts": "2026-12-24T15:20:00+00:00",
                  "action": "EXIT_LONG", "fill_price": 28122.25,
                  "exit_pnl": 44.5, "daily_pnl": 97.5,
                  "exit_reason": "TAKE_PROFIT",
                  "resulting_position": {"side": None, "qty": 0}}))
    return rows


def _unbounded(db, kinds):
    """The pre-fix read, as reference oracle."""
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    out = []
    marks = ",".join("?" for _ in kinds)
    for r in conn.execute(
            "SELECT seq, ts, signal_id, kind, entry FROM bridge_journal"
            f" WHERE kind IN ({marks}) ORDER BY seq", tuple(kinds)):
        try:
            entry = json.loads(r["entry"])
        except (TypeError, ValueError):
            continue
        out.append({"seq": int(r["seq"]), "ts": r["ts"],
                    "signal_id": r["signal_id"], "kind": r["kind"],
                    "entry": api._redact(entry)})
    conn.close()
    return out


class _Bridge:
    def __init__(self, db):
        self.db_path = db


def _handlers(db, monkeypatch=None):
    api._bridge = _Bridge(db)
    router = api.build_paper_bridge_router()
    return router.routes


def test_bounded_per_kind_and_order(tmp_path):
    db = _make_db(tmp_path / "j.db", _seed_rows())
    rows = api._journal_rows_by_kind(
        db, ("EXECUTION", "EXIT", "REJECTION"), limit=3)
    # At most 3 per kind (not 5,014); the malformed newest
    # REJECTION occupies a window slot and is skipped, as before.
    assert len(rows) == 8
    assert [r["seq"] for r in rows] == sorted(r["seq"] for r in rows)
    rej = [r for r in rows if r["kind"] == "REJECTION"]
    # Newest rejections only; malformed row skipped as before.
    assert rej[-1]["entry"]["reason"] == "AUTOMATION_PAUSED"
    assert all(r["entry"].get("api_key") != "must-not-leak"
               for r in rows)


def test_reason_filter_and_routine_count_exact(tmp_path):
    db = _make_db(tmp_path / "j.db", _seed_rows())
    blocked = api._journal_rows_by_kind(
        db, ("REJECTION",), limit=200, entry_reason_in=BLOCKED_REASONS)
    assert [r["signal_id"] for r in blocked] == ["blocked-1"]
    # 5,000 routine; malformed row excluded exactly as the old read.
    assert api._routine_rejection_count(db, BLOCKED_REASONS) == 5000


def test_signal_alerts_identical_to_unbounded(tmp_path):
    db = _make_db(tmp_path / "j.db", _seed_rows())
    routes = _handlers(db)
    got = routes[("GET", "/signal-alerts")](limit=50)
    want = build_signal_alerts(
        _unbounded(db, ("EXECUTION", "EXIT", "REJECTION")), limit=50,
        discord_configured=got["discord_configured"])
    assert got == want
    assert got["routine_rejections_not_alerted"] == 5000
    assert got["alerts"][0]["kind"] == "EXIT"
    assert got["can_place_orders"] is False


def test_pnl_sessions_counters_and_disclosure(tmp_path):
    db = _make_db(tmp_path / "j.db", _seed_rows())
    routes = _handlers(db)
    got = routes[("GET", "/pnl-sessions")](date="2026-12-24")
    assert got["day_session"]["pnl"] == 44.5
    assert got["calendar_day"]["pnl"] == 44.5
    assert got["bridge_risk_counter"]["value"] == 97.5
    assert got["journal_window"] == {
        "kinds": ["EXIT"], "max_rows_per_kind": api.PNL_EXIT_WINDOW,
        "rows_read": 6}
    assert got["can_place_orders"] is False


def test_trade_markers_capped_and_disclosed(tmp_path):
    db = _make_db(tmp_path / "j.db", _seed_rows())
    routes = _handlers(db)
    got = routes[("GET", "/trade-markers")](limit=2)
    assert [m["signal_id"] for m in got["markers"]] == ["old-4", "new-1"]
    assert got["markers"][-1]["realized_pnl"] == 44.5
    assert got["journal_window"]["max_rows_per_kind"] == \
        api.TRADE_MARKER_KIND_WINDOW
    assert got["journal_window"]["rows_read"] == 12


def test_missing_db_and_empty_kinds(tmp_path):
    missing = str(tmp_path / "nope.db")
    assert api._journal_rows_by_kind(missing, ("EXIT",)) == []
    assert api._routine_rejection_count(missing, BLOCKED_REASONS) == 0
    db = _make_db(tmp_path / "j.db", _seed_rows(3))
    assert api._journal_rows_by_kind(db, ()) == []


def test_reads_do_not_write(tmp_path):
    db = _make_db(tmp_path / "j.db", _seed_rows(50))
    before = hashlib.sha256(open(db, "rb").read()).hexdigest()
    routes = _handlers(db)
    routes[("GET", "/signal-alerts")](limit=50)
    routes[("GET", "/pnl-sessions")](date="2026-12-24")
    routes[("GET", "/trade-markers")](limit=50)
    after = hashlib.sha256(open(db, "rb").read()).hexdigest()
    assert before == after
