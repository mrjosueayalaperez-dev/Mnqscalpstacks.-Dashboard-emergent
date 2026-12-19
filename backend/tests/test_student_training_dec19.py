"""Student isolation / per-student training ledger tests (PR B, Dec 19).

Pins: session-scoped isolation (student A never sees/touches B),
action whitelist (no FLATTEN/KILL/ARM), 1 MNQ + $369 stop cap +
$600 daily lock, server-price fills only, bracket exits, reset
keeps history and touches only the caller. No operator state exists
in this module by construction.
"""
import asyncio
import os
import sys

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import student_training as st  # noqa: E402


class _Cursor:
    def __init__(self, rows):
        self.rows = rows

    def sort(self, key, direction):
        self.rows = sorted(self.rows, key=lambda r: r.get(key) or "",
                           reverse=direction < 0)
        return self

    def limit(self, n):
        self.rows = self.rows[:n]
        return self

    async def to_list(self, length=None):
        return [dict(r) for r in self.rows]


class _Collection:
    def __init__(self):
        self.docs = []

    async def find_one(self, query, projection=None):
        for d in self.docs:
            if all(d.get(k) == v for k, v in query.items()):
                return dict(d)
        return None

    async def replace_one(self, query, doc, upsert=False):
        for i, d in enumerate(self.docs):
            if all(d.get(k) == v for k, v in query.items()):
                self.docs[i] = dict(doc)
                return
        if upsert:
            self.docs.append(dict(doc))

    async def insert_one(self, doc):
        self.docs.append(dict(doc))

    def find(self, query, projection=None):
        rows = [dict(d) for d in self.docs
                if all(d.get(k) == v for k, v in query.items())]
        for r in rows:
            r.pop("_id", None)
        return _Cursor(rows)


class _DB:
    def __init__(self):
        self.cols = {}

    def __getitem__(self, name):
        return self.cols.setdefault(name, _Collection())


def _client(price_box):
    db = _DB()

    async def get_user(request, _db):
        uid = request.headers.get("x-test-user")
        if not uid:
            raise HTTPException(status_code=401, detail="Not authenticated")
        return {"user_id": uid, "role": "user"}

    async def price_fn():
        return price_box.get("price")

    app = FastAPI()
    app.include_router(st.build_student_training_router(db, get_user, price_fn),
                       prefix="/api")
    return TestClient(app), db


A = {"x-test-user": "student-a"}
B = {"x-test-user": "student-b"}


def test_isolation_between_students():
    client, db = _client({"price": 27000.0})
    r = client.post("/api/training/order", json={"action": "BUY"}, headers=A)
    assert r.status_code == 200, r.text
    assert r.json()["account"]["position"]["side"] == "LONG"
    # B is flat and has an empty ledger; A's trade is invisible to B.
    assert client.get("/api/training/me", headers=B).json()["position"]["side"] is None
    assert client.get("/api/training/ledger", headers=B).json()["count"] == 0
    assert client.get("/api/training/ledger", headers=A).json()["count"] == 1
    # B closing hits only B's (empty) account, never A's position.
    assert client.post("/api/training/order", json={"action": "CLOSE"},
                       headers=B).status_code == 400
    assert client.get("/api/training/me", headers=A).json()["position"]["side"] == "LONG"
    # A body user_id cannot steer the account.
    r = client.post("/api/training/order",
                    json={"action": "SELL", "user_id": "student-a"}, headers=B)
    assert r.status_code == 200
    assert client.get("/api/training/me", headers=A).json()["position"]["side"] == "LONG"
    assert client.get("/api/training/me", headers=B).json()["position"]["side"] == "SHORT"


def test_operator_actions_rejected_and_caps_enforced():
    client, _ = _client({"price": 27000.0})
    for action in ("FLATTEN", "KILL", "ARM", "RESUME", "RESET_SESSION", "AUTO_BUY"):
        r = client.post("/api/training/order", json={"action": action}, headers=A)
        assert r.status_code == 400, action
    assert client.post("/api/training/order",
                       json={"action": "BUY", "qty": 5}, headers=A).status_code == 400
    # 739 ticks = $369.50 planned risk > $369 cap; 738 = $369 exactly.
    assert client.post("/api/training/order",
                       json={"action": "BUY", "sl_ticks": 739},
                       headers=A).status_code == 400
    r = client.post("/api/training/order",
                    json={"action": "BUY", "sl_ticks": 738, "price": 1.0},
                    headers=A)
    assert r.status_code == 200, r.text
    # Client price ignored: fill is the server price.
    assert r.json()["order"]["fill_price"] == 27000.0
    assert r.json()["order"]["planned_risk_usd"] == 369.0
    assert r.json()["account"]["operator_controls"] is False
    assert r.json()["account"]["broker_routed"] is False
    # No stacking.
    assert client.post("/api/training/order", json={"action": "BUY"},
                       headers=A).status_code == 400


def test_close_bracket_and_daily_lock():
    box = {"price": 27000.0}
    client, _ = _client(box)
    client.post("/api/training/order",
                json={"action": "BUY", "sl_ticks": 40, "tp_ticks": 40}, headers=A)
    box["price"] = 27010.0  # TP = 27000 + 40*0.25
    me = client.get("/api/training/me", headers=A).json()
    assert me["position"]["side"] is None
    assert me["daily_pnl"] == 20.0  # 10 pts * $2
    assert me["bracket_exit"]["exit_reason"] == "TAKE_PROFIT"
    # Stop-out path.
    box["price"] = 27000.0
    client.post("/api/training/order",
                json={"action": "SELL", "sl_ticks": 40, "tp_ticks": 120}, headers=A)
    box["price"] = 27010.0
    me = client.get("/api/training/me", headers=A).json()
    assert me["daily_pnl"] == 0.0
    assert me["bracket_exit"]["exit_reason"] == "STOP_LOSS"


def test_reset_keeps_history_and_requires_flat():
    client, _ = _client({"price": 27000.0})
    client.post("/api/training/order", json={"action": "BUY"}, headers=A)
    assert client.post("/api/training/reset", headers=A).status_code == 400
    client.post("/api/training/order", json={"action": "CLOSE"}, headers=A)
    before = client.get("/api/training/ledger", headers=A).json()["count"]
    r = client.post("/api/training/reset", headers=A)
    assert r.status_code == 200
    assert r.json()["account"]["daily_pnl"] == 0.0
    after = client.get("/api/training/ledger", headers=A).json()
    assert after["count"] == before + 1  # history kept, reset journaled
    assert after["entries"][0]["action"] == "TRAINING_SESSION_RESET"
    # B untouched.
    assert client.get("/api/training/ledger", headers=B).json()["count"] == 0


def test_unauthenticated_and_no_price_fail_closed():
    box = {"price": None}
    client, _ = _client(box)
    assert client.get("/api/training/me").status_code == 401
    assert client.post("/api/training/order", json={"action": "BUY"},
                       headers=A).status_code == 503
    # Account still readable with no price; no fabricated mark.
    me = client.get("/api/training/me", headers=A).json()
    assert me["mark_price"] is None
    assert me["position"]["unrealized_pnl"] is None


def test_validate_order_unit():
    assert st.validate_order(st.TrainingOrderIn(action="buy")) == "BUY"
    with pytest.raises(HTTPException):
        st.validate_order(st.TrainingOrderIn(action="FLATTEN"))
    assert st.MAX_SL_TICKS == 738
    assert asyncio.iscoroutinefunction(st.build_student_training_router) is False


def test_ledger_paths_aligned_canonical_and_alias():
    # Frontend calls GET /api/training/ledger; /api/training/me/ledger
    # is a backend alias. Both must serve the caller's own ledger and
    # neither may leak another student's rows.
    client, _ = _client({"price": 27000.0})
    client.post("/api/training/order", json={"action": "BUY"}, headers=A)
    for path in ("/api/training/ledger", "/api/training/me/ledger"):
        r = client.get(path, headers=A)
        assert r.status_code == 200, (path, r.text)
        assert r.json()["count"] == 1, path
        assert client.get(path, headers=B).json()["count"] == 0, path
        assert client.get(path).status_code == 401, path
