"""Render stabilization (Dec 24, 2026): journal/execution indexes +
frontend poll in-flight guards. Paper only; no strategy, risk, P&L,
order, or cadence change. Companion to the bounded journal-window
work (PR #155) — disjoint files, no duplicated logic.

Run: python -m pytest backend/tests/test_render_stabilization_dec24.py
(or plain python3; asserts only, no fastapi needed.)
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = (ROOT / "backend" / "paper_bridge.py").read_text()


def _index_statements():
    stmts = re.findall(r"CREATE INDEX IF NOT EXISTS [^;]+;", BRIDGE)
    return [s for s in stmts if "dec24" not in s and (
        "idx_bridge_journal_kind_seq" in s
        or "idx_bridge_executions_" in s)]


def _seeded_db(with_indexes):
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE bridge_journal (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
            signal_id TEXT, kind TEXT NOT NULL, entry TEXT NOT NULL);
        CREATE TABLE bridge_executions (
            signal_id TEXT PRIMARY KEY, status TEXT NOT NULL,
            strategy_id TEXT, record TEXT NOT NULL, review TEXT,
            risk_decision TEXT, order_entry TEXT, exit_entry TEXT,
            reason TEXT, created_ts TEXT NOT NULL,
            updated_ts TEXT NOT NULL);
        """)
    rows = []
    for i in range(3000):
        rows.append(("2026-12-24T18:00:00+00:00", f"s{i}", "REJECTION",
                     json.dumps({"reason": "NOT_QUALIFIED"})))
    for i in range(20):
        rows.append(("2026-12-24T18:00:00+00:00", f"e{i}", "EXECUTION",
                     json.dumps({"action": "BUY"})))
        rows.append(("2026-12-24T18:00:00+00:00", f"e{i}", "EXIT",
                     json.dumps({"pnl": 1.0, "daily_pnl": 97.5})))
    rows.append(("2026-12-24T18:00:00+00:00", "bad", "REJECTION",
                 "not json"))  # malformed rows must never break init
    conn.executemany(
        "INSERT INTO bridge_journal(ts, signal_id, kind, entry)"
        " VALUES (?, ?, ?, ?)", rows)
    for i in range(200):
        conn.execute(
            "INSERT INTO bridge_executions VALUES"
            " (?, 'CLOSED', 'B', '{}', NULL, NULL, '{}', '{}', NULL,"
            "  ?, ?)", (f"x{i}", f"2026-12-24T{i % 24:02d}:00:00",
                        f"2026-12-24T{i % 24:02d}:00:00"))
    if with_indexes:
        for stmt in _index_statements():
            conn.execute(stmt)
    conn.commit()
    return conn


def test_indexes_declared_and_idempotent():
    stmts = _index_statements()
    names = {re.search(r"idx_\w+", s).group(0) for s in stmts}
    assert names == {
        "idx_bridge_journal_kind_seq",
        "idx_bridge_executions_strategy_updated",
        "idx_bridge_executions_created",
        "idx_bridge_executions_status_created",
    }, names
    conn = _seeded_db(with_indexes=True)
    for stmt in stmts:  # second init (restart) is a no-op
        conn.execute(stmt)
    # No json_extract expression index: malformed entry would fail init.
    assert "json_extract(entry" not in " ".join(stmts)


def test_kind_window_query_uses_index_and_matches_unindexed():
    q = ("SELECT seq, kind FROM bridge_journal WHERE kind = ?"
         " ORDER BY seq DESC LIMIT 200")
    plain = _seeded_db(with_indexes=False)
    indexed = _seeded_db(with_indexes=True)
    for kind in ("EXECUTION", "EXIT", "REJECTION"):
        assert plain.execute(q, (kind,)).fetchall() == \
            indexed.execute(q, (kind,)).fetchall()
    plan = " ".join(str(r) for r in indexed.execute(
        "EXPLAIN QUERY PLAN " + q, ("EXECUTION",)))
    assert "idx_bridge_journal_kind_seq" in plan, plan
    assert "SCAN bridge_journal" not in plan.replace(
        "SCAN bridge_journal USING", ""), plan


def test_status_execution_queries_use_indexes_and_match():
    queries = [
        ("SELECT signal_id FROM bridge_executions"
         " WHERE strategy_id = ? ORDER BY updated_ts DESC LIMIT 1",
         ("B",)),
        ("SELECT signal_id FROM bridge_executions"
         " ORDER BY created_ts DESC LIMIT 50", ()),
        ("SELECT signal_id FROM bridge_executions"
         " WHERE status = 'OPEN' ORDER BY created_ts DESC LIMIT 1", ()),
    ]
    plain = _seeded_db(with_indexes=False)
    indexed = _seeded_db(with_indexes=True)
    for q, params in queries:
        assert plain.execute(q, params).fetchall() == \
            indexed.execute(q, params).fetchall()
        plan = " ".join(str(r) for r in indexed.execute(
            "EXPLAIN QUERY PLAN " + q, params))
        assert "idx_bridge_executions_" in plan, (q, plan)


def test_frontend_pollers_never_stack():
    checks = {
        "frontend/src/components/operator/PaperBridgePanel.js":
            ["inFlight.current", "setInterval(refresh, 5000)"],
        "frontend/src/components/dashboard/SignalAlertsPanel.js":
            ["if (inFlight) return", "setInterval(poll, 30000)"],
        "frontend/src/components/dashboard/DomPanel.js":
            ["busy.position", "setInterval(loadPosition, 10000)"],
        "frontend/src/components/analyst/useAnalystPanelProps.js":
            ["if (inFlight) return", "setInterval(load, refreshMs)"],
    }
    for rel, needles in checks.items():
        src = (ROOT / rel).read_text()
        for needle in needles:
            assert needle in src, (rel, needle)


if __name__ == "__main__":
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("all render-stabilization tests pass")
    sys.exit(0)
