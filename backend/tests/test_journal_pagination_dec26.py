"""Journal cursor pagination — before_seq (Dec 26, 2026).

Phase 2.1 found the complete paper journal unrecoverable through
read-only endpoints: GET /api/paper-bridge/journal clamped limit to
200 newest rows with no cursor, so older REJECTION rows were
unreachable. This adds ``before_seq`` (rows with seq < before_seq,
newest first) plus additive ``has_more`` / ``next_before_seq``
fields. STRICTLY READ-ONLY: mode=ro SELECTs only, at most
limit+1 rows materialized, Strategy B / $369 / -$600 untouched,
no execution surface changed.

Runnable under pytest or as a plain script (no pytest on the VM):
    python3 backend/tests/test_journal_pagination_dec26.py
"""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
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


def _make_db(n=10):
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE bridge_journal (seq INTEGER PRIMARY KEY"
        " AUTOINCREMENT, ts TEXT NOT NULL, signal_id TEXT,"
        " kind TEXT NOT NULL, entry TEXT NOT NULL)")
    for i in range(1, n + 1):
        kind = "REJECTION" if i % 2 == 1 else "EXECUTION"
        conn.execute(
            "INSERT INTO bridge_journal (ts, signal_id, kind, entry)"
            " VALUES (?, ?, ?, ?)",
            (f"2026-12-26T10:{i:02d}:00+00:00", f"sig-{i}", kind,
             json.dumps({"i": i, "webhook_secret": "must-not-leak"})))
    conn.commit()
    conn.close()
    return path


def _seqs(out):
    return [r["seq"] for r in out["journal"]["entries"]]


def test_no_cursor_unchanged_newest_page():
    db = _make_db(10)
    out = api.read_journal_rows(db, 3)
    j = out["journal"]
    assert _seqs(out) == [10, 9, 8]
    assert j["count"] == 3 and j["total"] == 10 and j["limit"] == 3
    assert j["kind"] is None and j["before_seq"] is None
    assert j["has_more"] is True and j["next_before_seq"] == 8


def test_cursor_walk_recovers_every_row_exactly_once():
    db = _make_db(23)
    seen, cursor, pages = [], None, 0
    while True:
        out = api.read_journal_rows(db, 5, before_seq=cursor)
        j = out["journal"]
        seen.extend(_seqs(out))
        pages += 1
        assert j["total"] == 23  # all-time, not cursor-scoped
        if not j["has_more"]:
            assert j["next_before_seq"] is None
            break
        cursor = j["next_before_seq"]
        assert pages < 10  # walk must terminate
    assert seen == list(range(23, 0, -1))  # no dupes, no gaps
    assert pages == 5


def test_cursor_is_strictly_before():
    db = _make_db(10)
    out = api.read_journal_rows(db, 200, before_seq=8)
    assert _seqs(out) == [7, 6, 5, 4, 3, 2, 1]  # 8 itself excluded
    assert out["journal"]["has_more"] is False
    assert out["journal"]["before_seq"] == 8


def test_cursor_at_or_below_first_seq_is_empty_end():
    db = _make_db(4)
    for cursor in (1, 0, -5):
        out = api.read_journal_rows(db, 50, before_seq=cursor)
        j = out["journal"]
        assert j["entries"] == [] and j["count"] == 0
        assert j["has_more"] is False and j["next_before_seq"] is None
        assert j["total"] == 4


def test_cursor_beyond_max_returns_newest_page():
    db = _make_db(6)
    out = api.read_journal_rows(db, 2, before_seq=999999)
    assert _seqs(out) == [6, 5]
    assert out["journal"]["next_before_seq"] == 5


def test_kind_filter_combines_with_cursor():
    db = _make_db(10)  # odd=REJECTION, even=EXECUTION
    seen, cursor = [], None
    while True:
        out = api.read_journal_rows(db, 2, kind="REJECTION",
                                    before_seq=cursor)
        j = out["journal"]
        assert j["total"] == 5  # kind-scoped all-time total
        assert all(r["kind"] == "REJECTION" for r in j["entries"])
        seen.extend(_seqs(out))
        if not j["has_more"]:
            break
        cursor = j["next_before_seq"]
    assert seen == [9, 7, 5, 3, 1]


def test_exact_page_boundary_has_more_false():
    db = _make_db(10)
    out = api.read_journal_rows(db, 5, before_seq=6)
    assert _seqs(out) == [5, 4, 3, 2, 1]
    assert out["journal"]["has_more"] is False  # nothing older
    assert out["journal"]["next_before_seq"] is None
    out = api.read_journal_rows(db, 10)
    assert out["journal"]["has_more"] is False


def test_limit_clamp_still_applies_with_cursor():
    db = _make_db(10)
    out = api.read_journal_rows(db, 9999, before_seq=10)
    j = out["journal"]
    assert j["limit"] == 200 and j["count"] == 9
    out = api.read_journal_rows(db, 0, before_seq=10)
    assert out["journal"]["limit"] == 1
    assert _seqs(out) == [9]
    assert out["journal"]["next_before_seq"] == 9


def test_missing_db_reads_empty_with_cursor_fields():
    out = api.read_journal_rows("/nonexistent/nope.db", 50,
                                before_seq=100)
    j = out["journal"]
    assert j["entries"] == [] and j["total"] == 0
    assert j["before_seq"] == 100 and j["has_more"] is False
    assert j["next_before_seq"] is None


def test_redaction_still_applies_on_cursor_pages():
    db = _make_db(3)
    out = api.read_journal_rows(db, 50, before_seq=3)
    for r in out["journal"]["entries"]:
        assert r["entry"]["webhook_secret"] == "[REDACTED]"


def test_read_only_proof_db_bytes_unchanged():
    db = _make_db(12)
    before = hashlib.sha256(open(db, "rb").read()).hexdigest()
    cursor = None
    while True:
        out = api.read_journal_rows(db, 4, kind="REJECTION",
                                    before_seq=cursor)
        if not out["journal"]["has_more"]:
            break
        cursor = out["journal"]["next_before_seq"]
    api.read_journal_rows(db, 200, before_seq=1)
    after = hashlib.sha256(open(db, "rb").read()).hexdigest()
    assert before == after


def test_endpoint_handler_passes_cursor_through():
    db = _make_db(10)

    class _Bridge:
        db_path = db

    old = api._bridge
    api._bridge = _Bridge()
    try:
        router = api.build_paper_bridge_router()
        handler = router.routes[("GET", "/journal")]
        out = handler(limit=3, kind=None, before_seq=8)
        assert _seqs(out) == [7, 6, 5]
        assert out["journal"]["next_before_seq"] == 5
        # Defaults keep the pre-pagination behaviour.
        out = handler()
        assert _seqs(out) == list(range(10, 0, -1))
        assert out["journal"]["limit"] == 50
    finally:
        api._bridge = old


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {name}: {exc!r}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
