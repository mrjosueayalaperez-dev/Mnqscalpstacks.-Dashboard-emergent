"""Fail-closed storage gate for observe-only correlation (Dec 24, 2026).

Paper only $369/-$600 untouched; shadow, no broker, can_place_orders
always False. Activation (TEMPORAL_CORRELATION_ENABLED=true) requires
explicit TEMPORAL_CORRELATION_DB_PATH + TEMPORAL_USAGE_STATE_PATH on
mounted restart-safe storage. No persistent disk on the Render worker
=> correlation must refuse to register/start, never use ephemeral
defaults.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from temporal import correlation_core as core  # noqa: E402


def _env(tmp_path, **over):
    env = {
        "TEMPORAL_CORRELATION_ENABLED": "true",
        "TEMPORAL_CORRELATION_DB_PATH": str(tmp_path / "corr.db"),
        "TEMPORAL_USAGE_STATE_PATH": str(tmp_path / "usage.json"),
        # local-test escape: tmp_path is not a mounted volume
        "TEMPORAL_CORRELATION_ALLOW_NONMOUNTED": "true",
    }
    env.update(over)
    return env


def test_disabled_by_default():
    st = core.storage_status({})
    assert st["enabled"] is False and st["ready"] is False
    assert core.correlation_registration({}) == ([], [])
    assert core.db_path({}) == ""  # no ephemeral default


def test_enabled_without_paths_fails_closed():
    st = core.storage_status({"TEMPORAL_CORRELATION_ENABLED": "true"})
    assert st["ready"] is False
    assert "DB_PATH_MISSING" in st["blockers"]
    assert "USAGE_PATH_MISSING" in st["blockers"]
    assert core.correlation_registration(
        {"TEMPORAL_CORRELATION_ENABLED": "true"}) == ([], [])


def test_relative_paths_rejected(tmp_path):
    st = core.storage_status(_env(
        tmp_path, TEMPORAL_CORRELATION_DB_PATH="data/corr.db"))
    assert st["ready"] is False
    assert "DB_PATH_NOT_ABSOLUTE" in st["blockers"]


def test_missing_parent_rejected(tmp_path):
    st = core.storage_status(_env(
        tmp_path,
        TEMPORAL_USAGE_STATE_PATH=str(tmp_path / "nope" / "usage.json")))
    assert st["ready"] is False
    assert "USAGE_PARENT_MISSING" in st["blockers"]


def test_nonmounted_storage_blocked_without_escape(tmp_path):
    env = _env(tmp_path)
    del env["TEMPORAL_CORRELATION_ALLOW_NONMOUNTED"]
    st = core.storage_status(env)
    # tmp_path may coincidentally sit under a mount on some systems;
    # when it does not, both paths must be blocked as ephemeral.
    if not core._under_mount(env["TEMPORAL_CORRELATION_DB_PATH"]):
        assert st["ready"] is False
        assert "DB_NOT_ON_MOUNTED_STORAGE" in st["blockers"]
        assert "USAGE_NOT_ON_MOUNTED_STORAGE" in st["blockers"]


def test_explicit_paths_ready_with_local_escape(tmp_path):
    st = core.storage_status(_env(tmp_path))
    assert st["ready"] is True and st["blockers"] == []
    assert st["paper_only"] is True and st["can_place_orders"] is False


def test_only_one_path_still_blocked(tmp_path):
    env = _env(tmp_path)
    del env["TEMPORAL_USAGE_STATE_PATH"]
    st = core.storage_status(env)
    assert st["ready"] is False
    assert st["blockers"] == ["USAGE_PATH_MISSING"]
