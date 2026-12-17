"""Temporal activation prep: env checklist, usage-budget guard, restart /
duplicate / replay behaviour. Paper only; nothing here enables Temporal.

The activation-module tests are pure stdlib (no temporalio needed, matching
the API image). Workflow-level duplicate/replay tests use the time-skipping
test server like test_temporal_tv_ingest.py.
"""
import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from temporal.activation import (  # noqa: E402
    UsageBudget,
    temporal_enabled,
    validate_env,
    worker_enabled,
)

CLOUD = {
    "TEMPORAL_ADDRESS": "mnq-paper.acct1.tmprl.cloud:7233",
    "TEMPORAL_NAMESPACE": "mnq-paper.acct1",
    "TEMPORAL_TLS": "true",
    "TEMPORAL_API_KEY": "test-key-not-a-secret",
    "TEMPORAL_TASK_QUEUE": "mnq-birthcell-main",
}


# ---------- switches default OFF ----------
def test_switches_default_off():
    assert temporal_enabled({}) is False
    assert worker_enabled({}) is False
    assert temporal_enabled({"TEMPORAL_ENABLED": "false"}) is False
    assert temporal_enabled({"TEMPORAL_ENABLED": "true"}) is True
    assert worker_enabled({"TEMPORAL_WORKER_ENABLED": "yes"}) is True


# ---------- env checklist ----------
def test_local_dev_defaults_pass_without_cloud_signals():
    assert validate_env({}) == []
    assert validate_env({"TEMPORAL_ADDRESS": "localhost:7233",
                         "TEMPORAL_NAMESPACE": "default"}) == []


def test_cloud_env_complete_passes():
    assert validate_env(CLOUD) == []
    assert validate_env({**CLOUD, "TEMPORAL_WORKER_ENABLED": "true"},
                        require_worker=True) == []


def test_worker_gate_blocks_unapproved_worker():
    problems = validate_env(CLOUD, require_worker=True)
    assert any("TEMPORAL_WORKER_ENABLED" in p for p in problems)


@pytest.mark.parametrize("drop,needle", [
    ("TEMPORAL_ADDRESS", "TEMPORAL_ADDRESS"),
    ("TEMPORAL_TLS", "TEMPORAL_TLS"),
    ("TEMPORAL_API_KEY", "TEMPORAL_API_KEY"),
])
def test_cloud_missing_pieces_fail_loud(drop, needle):
    env = {k: v for k, v in CLOUD.items() if k != drop}
    if drop == "TEMPORAL_API_KEY":
        env = {**env}  # address alone still signals cloud
    problems = validate_env(env)
    assert any(needle in p for p in problems), problems


def test_cloud_default_namespace_and_url_address_rejected():
    problems = validate_env({**CLOUD, "TEMPORAL_NAMESPACE": "default"})
    assert any("TEMPORAL_NAMESPACE" in p for p in problems)
    problems = validate_env({**CLOUD, "TEMPORAL_ADDRESS": "https://mnq-paper.acct1.tmprl.cloud:7233"})
    assert any("not a URL" in p for p in problems)


def test_api_key_with_local_address_rejected_no_plaintext_key():
    problems = validate_env({"TEMPORAL_ADDRESS": "localhost:7233",
                             "TEMPORAL_API_KEY": "test-key-not-a-secret"})
    assert any("not a Temporal Cloud endpoint" in p for p in problems)


def test_mtls_pair_must_be_complete_and_can_replace_api_key():
    problems = validate_env({**CLOUD, "TEMPORAL_TLS_CERT_PATH": "/tmp/cert.pem"})
    assert any("must be set together" in p for p in problems)
    env = {k: v for k, v in CLOUD.items() if k != "TEMPORAL_API_KEY"}
    env.update({"TEMPORAL_TLS_CERT_PATH": "/tmp/cert.pem",
                "TEMPORAL_TLS_KEY_PATH": "/tmp/key.pem"})
    assert validate_env(env) == []


def test_problems_never_contain_secret_values():
    problems = validate_env({**CLOUD, "TEMPORAL_TLS": "false"})
    assert problems and all("test-key-not-a-secret" not in p for p in problems)


# ---------- usage-budget guard ----------
def _budget(tmp_path=None, **over):
    env = {"TEMPORAL_MONTHLY_ACTION_BUDGET": "120",
           "TEMPORAL_EST_ACTIONS_PER_WORKFLOW": "12",
           "TEMPORAL_CREDIT_BUDGET_USD": "150"}
    if tmp_path is not None:
        env["TEMPORAL_USAGE_STATE_PATH"] = str(tmp_path / "usage.json")
    env.update(over)
    return UsageBudget(env)


def test_budget_blocks_at_cap_and_alerts_before(caplog):
    import logging
    b = _budget()
    with caplog.at_level(logging.WARNING, logger="temporal.activation"):
        for i in range(10):  # 10 * 12 = 120 = cap
            assert b.check() is None
            assert b.record(f"tv-ingest-{i}") is True
    assert b.check() is not None and "budget exhausted" in b.check()
    alerts = [r.message for r in caplog.records if "ALERT" in r.message]
    assert any("50%" in a for a in alerts)
    assert any("75%" in a for a in alerts)
    assert any("90%" in a for a in alerts)


def test_budget_duplicate_id_not_double_charged():
    b = _budget()
    assert b.record("tv-ingest-dup") is True
    assert b.record("tv-ingest-dup") is False
    assert b.status()["estimated_actions"] == 12
    assert b.seen("tv-ingest-dup") is True


def test_budget_survives_restart_with_state_path(tmp_path):
    b1 = _budget(tmp_path)
    b1.record("tv-ingest-a")
    b1.record("tv-ingest-b")
    b2 = _budget(tmp_path)  # simulated process restart
    assert b2.status()["estimated_actions"] == 24
    assert b2.seen("tv-ingest-a") is True
    assert b2.record("tv-ingest-a") is False  # duplicate after restart: no re-charge


def test_budget_dollar_estimate_from_credit_and_rate():
    b = UsageBudget({"TEMPORAL_CREDIT_BUDGET_USD": "150",
                     "TEMPORAL_ACTION_RATE_USD_PER_MILLION": "50",
                     "TEMPORAL_EST_ACTIONS_PER_WORKFLOW": "12"})
    assert b.action_budget == 3_000_000
    b.record("tv-ingest-x")
    assert b.status()["estimated_spend_usd"] == pytest.approx(0.0006)


def test_budget_unconfigured_records_but_never_blocks():
    b = UsageBudget({})
    for i in range(50):
        assert b.check() is None
        b.record(f"tv-ingest-{i}")
    assert b.status()["action_budget"] is None


def test_budget_fail_closed_when_state_unwritable(tmp_path):
    b = _budget(tmp_path, TEMPORAL_USAGE_STATE_PATH=str(tmp_path / "nope" / "usage.json"),
                TEMPORAL_BUDGET_FAIL_CLOSED="true")
    assert b.record("tv-ingest-z") is False
    assert b.check() is not None and "fail" in b.check().lower() or "persist" in b.check()


# ---------- workflow-level: duplicate + replay (needs temporalio) ----------
@pytest.mark.asyncio
async def test_duplicate_delivery_single_persist_and_replay_clean():
    """Duplicate start attaches to the original run (one persist, one notify);
    the completed history replays deterministically (restart/replay proof)."""
    pytest.importorskip("temporalio")
    from temporalio import activity
    from temporalio.testing import WorkflowEnvironment
    from temporalio.worker import Replayer, Worker

    from temporal import ingest_client
    from temporal.workflows.tv_ingest import TvIngestWorkflow

    calls = {"persist": 0, "sent": 0}

    @activity.defn(name="validate_and_price")
    async def v(p):
        return p

    @activity.defn(name="persist_signal")
    async def ps(p):
        calls["persist"] += 1
        return {"result": "created", "notify": True, "signal_id": "sig-1",
                "event": [True, "created"],
                "body": {"status": "created", "signal_id": "sig-1", "side": "long",
                         "price": p["price"], "is_test": False}}

    @activity.defn(name="notify_discord")
    async def nd(signal_id):
        calls["sent"] += 1
        return True

    @activity.defn(name="write_audit")
    async def wa(rec):
        assert "secret" not in rec

    payload = {"route": "primary", "action": "BUY", "symbol": "MNQ1!", "interval": "1",
               "price": 29900.25, "source": "pytest", "note": "", "cooldown_min": 3}
    t = f"t-{uuid.uuid4()}"
    async with await WorkflowEnvironment.start_time_skipping() as env:
        async with Worker(env.client, task_queue="mnq-birthcell-main",
                          workflows=[TvIngestWorkflow], activities=[v, ps, nd, wa]):
            first = await ingest_client.run_ingest(payload, t, client=env.client, wait=60)
            second = await ingest_client.run_ingest(payload, t, client=env.client, wait=60)
        assert first == second
        assert calls == {"persist": 1, "sent": 1}
        wf_id, _ = ingest_client.workflow_id_for(payload, t)
        history = await env.client.get_workflow_handle(wf_id).fetch_history()
        result = await Replayer(workflows=[TvIngestWorkflow]).replay_workflow(history)
        assert result.replay_failure is None
