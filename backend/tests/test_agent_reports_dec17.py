"""Signed agent reports + agent-gap honesty tests (Dec 17, 2026).

Pins: A6 gamma unified into the cycle, A5 thresholds labeled
PROPOSED_UNRATIFIED, A8 discrepancy detail, A9 analyst-count input
(the UNVERIFIABLE root cause) + unverifiable detail, and per-role
Connect-format signed reports that fail closed unsigned/tampered.
Paper/watch only; trade_permission False everywhere.
"""
import base64
import hashlib
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import agent_reports  # noqa: E402
from agent_context_api import build_agent_context  # noqa: E402

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 17, 10, 35, tzinfo=ET)


def _bars(minutes=65):
    start = datetime(2026, 12, 17, 9, 30, tzinfo=ET)
    bars, price = [], 26800.0
    for i in range(minutes):
        price += 0.5 if i % 3 else -0.25
        bars.append({"time": int((start + timedelta(minutes=i)).timestamp()),
                     "open": price, "high": price + 1.0, "low": price - 1.0,
                     "close": price + 0.25, "volume": 100 + i})
    return bars


def _status():
    return {"risk": {"kill_switch": False, "automation_paused": True,
                     "automated_entries": "NOT BLOCKED", "daily_pnl": 0.0,
                     "strategy_b_paper_profile": {
                         "profile": "STRATEGY_B_PAPER", "qty": 1,
                         "risk_cap_dollars": 369.0}},
            "paper": {"position": {"qty": 0}}}


def _by_id(ctx):
    return {a["agent_id"]: a for a in ctx["agents"]}


def test_a6_gamma_unified_and_a5_thresholds_proposed():
    ctx = build_agent_context(
        bars=_bars(), bars_fetched_at=NOW.timestamp(), status=_status(),
        journal=[], analyst_calls_today=0, now=NOW,
        gamma={"status": "OK_DELAYED", "source": "flashalpha",
               "spot": 610.0, "gamma_flip": 605.0, "call_wall": 620.0,
               "put_wall": 600.0, "attempts": []})
    agents = _by_id(ctx)
    assert agents["A6"]["status"] == "OK_DELAYED"
    assert agents["A6"]["records"][0]["gamma_flip"] == 605.0
    assert agents["A6"]["trade_permission"] is False
    assert agents["A5"]["thresholds_status"] == "PROPOSED_UNRATIFIED"
    assert "PROPOSED" in agents["A5"]["thresholds_label"]["en"]
    assert "PROPUESTOS" in agents["A5"]["thresholds_label"]["es"]


def test_a8_discrepancy_and_a9_unverifiable_detail():
    ctx = build_agent_context(
        bars=_bars(), bars_fetched_at=NOW.timestamp(), status=_status(),
        journal=[], analyst_calls_today=0, now=NOW)
    agents = _by_id(ctx)
    detail = agents["A8"]["discrepancy_detail"]
    assert "by_check" in detail and detail["meaning"]["es"]
    a9 = agents["A9"]
    assert a9["unverifiable_detail"]["analyst_calls_today_supplied"] == 0
    # Analyst-cap condition is now readable: no UNVERIFIABLE for it.
    reasons = " ".join(c["reason"] for c in
                       a9["unverifiable_detail"]["conditions"])
    assert "Analyst" not in reasons


def test_signed_reports_unsigned_without_seed(monkeypatch):
    monkeypatch.setenv("MQCONNECT_KEYS_DIR", "/nonexistent-mqkeys")
    for role in agent_reports.ROLE_BY_AGENT.values():
        monkeypatch.delenv(
            "MQCONNECT_SEED_" + role.upper().replace("-", "_"),
            raising=False)
    ctx = build_agent_context(bars=[], status=_status(), journal=[],
                              analyst_calls_today=0, now=NOW)
    signed = ctx["signed_reports"]
    assert signed["trade_permission"] is False
    assert signed["signed_count"] == 0
    assert len(signed["reports"]) == 9
    for report in signed["reports"]:
        assert report["signed"] is False
        assert report["signature"] is None
        assert report["fingerprint"]  # pinned public fingerprint shown
        assert report["unsigned_reason"]["en"]
        assert report["unsigned_reason"]["es"]
        assert report["report"]["trade_permission"] is False
        assert agent_reports.verify_signed_report(report) is False


def test_signed_report_roundtrip_and_tamper_fails(monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey)
    seed = bytes(range(32))
    public = Ed25519PrivateKey.from_private_bytes(seed).public_key(
    ).public_bytes(serialization.Encoding.Raw,
                   serialization.PublicFormat.Raw)
    fingerprint = hashlib.sha256(public).hexdigest()
    monkeypatch.setattr(agent_reports, "pinned_keys", lambda: {
        "validator": {"public_key": base64.b64encode(public).decode(),
                      "fingerprint": fingerprint, "status": "ISSUED"}})
    monkeypatch.setenv("MQCONNECT_SEED_VALIDATOR",
                       base64.b64encode(seed).decode())
    entry = {"agent_id": "A8", "status": "DISCREPANCY",
             "record_count": 7, "classifications": {"DISCREPANCY": 2}}
    envelope = agent_reports.sign_agent_report(entry, NOW.isoformat())
    assert envelope["signed"] is True
    assert envelope["role"] == "validator"
    assert agent_reports.verify_signed_report(envelope) is True
    # Connect canonical format is byte-pinned.
    assert agent_reports.canonical_bytes(
        "validator", envelope["report"]).startswith(
            b"MQCONNECT-REPORT-V1\nvalidator\n{")
    tampered = dict(envelope)
    tampered["report"] = dict(envelope["report"], status="CONFIRMED")
    assert agent_reports.verify_signed_report(tampered) is False
    # Wrong seed for the pinned fingerprint: refuse to sign.
    monkeypatch.setenv("MQCONNECT_SEED_VALIDATOR",
                       base64.b64encode(bytes([9]) * 32).decode())
    refused = agent_reports.sign_agent_report(entry, NOW.isoformat())
    assert refused["signed"] is False
    assert "does not match" in refused["unsigned_reason"]["en"]


def test_build_report_carries_connect_intake_schema():
    # Connect scripts/review_packet.py intake requires
    # {agent_id, verdict, summary, evidence[], gaps[]} signed by the
    # matching role; verdict derives from status, never upgraded.
    allowed = {"PASS", "CONDITIONAL_PASS", "FAIL", "NOT_BUILT",
               "FORMAT_ONLY", "UNVERIFIABLE", "WATCH_ONLY"}
    cases = {"A1": ("ATTENTION", "CONDITIONAL_PASS"),
             "A3": ("ESTIMATED", "FORMAT_ONLY"),
             "A5": ("OK", "CONDITIONAL_PASS"),
             "A7": ("UNVERIFIABLE", "UNVERIFIABLE"),
             "A8": ("DISCREPANCY", "CONDITIONAL_PASS")}
    for agent_id, (status, verdict) in cases.items():
        entry = {"agent_id": agent_id, "status": status,
                 "record_count": 1, "classifications": {},
                 "note": "honest note"}
        if agent_id == "A5":
            entry["thresholds_status"] = "PROPOSED_UNRATIFIED"
        report = agent_reports.build_report(entry, NOW.isoformat())
        assert report["agent_id"] == agent_id
        assert report["verdict"] == verdict in allowed
        assert report["summary"].strip()
        assert report["evidence"] and all(
            isinstance(e, str) and e.strip() for e in report["evidence"])
        assert report["gaps"] and all(
            isinstance(g, str) for g in report["gaps"])
        assert report["trade_permission"] is False
    a5 = agent_reports.build_report(
        {"agent_id": "A5", "status": "OK", "record_count": 0,
         "classifications": {}, "note": "n",
         "thresholds_status": "PROPOSED_UNRATIFIED"}, NOW.isoformat())
    assert any("PROPOSED_UNRATIFIED" in g for g in a5["gaps"])
