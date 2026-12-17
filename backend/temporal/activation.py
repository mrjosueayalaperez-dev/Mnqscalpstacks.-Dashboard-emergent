"""Temporal activation guardrails: env validation + usage-budget guard.

Pure stdlib on purpose: the API image does not install temporalio (see
backend/requirements.txt vs backend/temporal/requirements.txt), so anything
imported on the API path must not import temporalio. config.py / worker.py
(worker-only) and ingest_client.py (lazy temporalio imports) build on this.

Founder rules encoded here (Dec 16-17, 2026):
- Paper only. Nothing here enables Temporal: TEMPORAL_ENABLED stays false
  until the founder flips it after the worker is proven (docs/TEMPORAL-ACTIVATION.md).
- The $150 is Temporal infrastructure credit, NOT trading capital. No
  purchases/upgrades: the guard estimates consumption against a credit
  budget, alerts at 50/75/90%, and refuses new workflow starts at 100%
  so credits are never silently exhausted into a paid overage.
- Secret values are never logged or returned; problems name variables only.
"""
import json
import logging
import os
import threading
from datetime import datetime, timezone
from typing import Dict, List, Mapping, Optional

log = logging.getLogger("temporal.activation")

TRUE = ("1", "true", "yes")
DEFAULT_TASK_QUEUE = "mnq-birthcell-main"
CLOUD_SUFFIX = ".tmprl.cloud"


def _truthy(env: Mapping[str, str], key: str) -> bool:
    return env.get(key, "").strip().lower() in TRUE


def temporal_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    """API-side switch. Default OFF; only exact true-ish values enable."""
    return _truthy(env if env is not None else os.environ, "TEMPORAL_ENABLED")


def worker_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    """Worker-process switch, separate from the API switch so the worker can
    be proven (heartbeat) while the API still uses the synchronous path.
    Default OFF: a deployed-but-unapproved worker must not poll."""
    return _truthy(env if env is not None else os.environ, "TEMPORAL_WORKER_ENABLED")


def task_queue(env: Optional[Mapping[str, str]] = None) -> str:
    env = env if env is not None else os.environ
    return env.get("TEMPORAL_TASK_QUEUE", "").strip() or DEFAULT_TASK_QUEUE


def is_cloud_address(address: str) -> bool:
    return CLOUD_SUFFIX in address


def validate_env(env: Optional[Mapping[str, str]] = None, *, require_worker: bool = False) -> List[str]:
    """Return activation problems (variable names only, never values).

    Empty list = safe to connect. Local dev defaults (localhost/default)
    pass only when nothing cloud-shaped is configured; any cloud signal
    (tmprl.cloud address or an API key) triggers the full cloud checklist
    so a half-configured deploy fails loud instead of polling the wrong
    namespace or sending a key over plaintext.
    """
    env = env if env is not None else os.environ
    problems: List[str] = []
    address = env.get("TEMPORAL_ADDRESS", "").strip()
    namespace = env.get("TEMPORAL_NAMESPACE", "").strip()
    api_key = env.get("TEMPORAL_API_KEY", "").strip()
    cert = env.get("TEMPORAL_TLS_CERT_PATH", "").strip()
    key = env.get("TEMPORAL_TLS_KEY_PATH", "").strip()
    cloud = is_cloud_address(address) or bool(api_key)

    if require_worker and not worker_enabled(env):
        problems.append("TEMPORAL_WORKER_ENABLED is not true (worker stays off until founder activation)")
    if bool(cert) != bool(key):
        problems.append("TEMPORAL_TLS_CERT_PATH and TEMPORAL_TLS_KEY_PATH must be set together (mTLS pair)")
    if cloud:
        if not address:
            problems.append("TEMPORAL_ADDRESS is required for Temporal Cloud (<namespace>.<account>.tmprl.cloud:7233)")
        elif not is_cloud_address(address):
            problems.append("TEMPORAL_API_KEY is set but TEMPORAL_ADDRESS is not a Temporal Cloud endpoint (*.tmprl.cloud:7233)")
        elif ":" not in address.rsplit(".", 1)[-1]:
            problems.append("TEMPORAL_ADDRESS must include the port (…tmprl.cloud:7233)")
        if not namespace or namespace == "default":
            problems.append("TEMPORAL_NAMESPACE must be the Cloud namespace (<namespace>.<account>), not 'default'")
        if not _truthy(env, "TEMPORAL_TLS"):
            problems.append("TEMPORAL_TLS must be true for Temporal Cloud")
        if not api_key and not (cert and key):
            problems.append("TEMPORAL_API_KEY (or mTLS cert/key paths) is required for Temporal Cloud")
    if address and "://" in address:
        problems.append("TEMPORAL_ADDRESS is host:port, not a URL (drop the scheme)")
    return problems


class UsageBudget:
    """Estimated-action budget against the infrastructure credit.

    The API records one estimated charge per NEW workflow id (duplicates
    attach to the existing workflow and are not double-counted). This is
    an estimate, not Temporal's meter: the founder verifies real usage in
    the Temporal Cloud console (docs/TEMPORAL-ACTIVATION.md). State is
    kept in memory and, when TEMPORAL_USAGE_STATE_PATH is set, persisted
    atomically so a restart does not reset the count. Without a state
    path a restart resets the estimate — that limitation is logged, and
    TEMPORAL_BUDGET_FAIL_CLOSED=true refuses starts when state cannot be
    persisted.
    """

    ALERT_THRESHOLDS = (0.50, 0.75, 0.90)

    def __init__(self, env: Optional[Mapping[str, str]] = None):
        env = env if env is not None else os.environ
        self.credit_budget_usd = float(env.get("TEMPORAL_CREDIT_BUDGET_USD") or 150.0)
        # Verify against the console plan page before activation; the guard
        # math is only as good as this rate. 0 disables the dollar estimate
        # and falls back to the raw action cap below.
        self.rate_usd_per_million = float(env.get("TEMPORAL_ACTION_RATE_USD_PER_MILLION") or 0.0)
        self.max_actions = int(env.get("TEMPORAL_MONTHLY_ACTION_BUDGET") or 0)
        # One TvIngestWorkflow run: start + validate/persist/notify/audit
        # activities + timers/retries headroom. Tune from console usage.
        self.actions_per_workflow = int(env.get("TEMPORAL_EST_ACTIONS_PER_WORKFLOW") or 12)
        self.state_path = env.get("TEMPORAL_USAGE_STATE_PATH", "").strip() or None
        self.fail_closed = _truthy(env, "TEMPORAL_BUDGET_FAIL_CLOSED")
        self._lock = threading.Lock()
        self._month = self._current_month()
        self._actions = 0
        self._seen_ids: List[str] = []
        self._alerted: List[float] = []
        self._load()

    @staticmethod
    def _current_month() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m")

    @property
    def action_budget(self) -> int:
        if self.max_actions > 0:
            return self.max_actions
        if self.rate_usd_per_million > 0 and self.credit_budget_usd > 0:
            return int(self.credit_budget_usd / self.rate_usd_per_million * 1_000_000)
        return 0  # no budget configured -> guard records but never blocks

    def _load(self) -> None:
        if not self.state_path:
            log.warning("temporal usage budget: TEMPORAL_USAGE_STATE_PATH unset; "
                        "estimate resets on restart (console usage is the truth)")
            return
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, ValueError):
            return
        if state.get("month") == self._month:
            self._actions = int(state.get("actions") or 0)
            self._seen_ids = list(state.get("seen_ids") or [])[-5000:]
            self._alerted = [float(x) for x in state.get("alerted") or []]

    def _persist(self) -> bool:
        if not self.state_path:
            return not self.fail_closed
        tmp = f"{self.state_path}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"month": self._month, "actions": self._actions,
                           "seen_ids": self._seen_ids[-5000:], "alerted": self._alerted}, f)
            os.replace(tmp, self.state_path)
            return True
        except OSError as e:
            log.error("temporal usage budget: cannot persist state (%s)", type(e).__name__)
            return not self.fail_closed

    def _roll_month(self) -> None:
        month = self._current_month()
        if month != self._month:
            self._month, self._actions, self._seen_ids, self._alerted = month, 0, [], []

    def status(self) -> Dict[str, object]:
        budget = self.action_budget
        return {
            "month": self._month,
            "estimated_actions": self._actions,
            "action_budget": budget or None,
            "fraction_used": round(self._actions / budget, 4) if budget else None,
            "credit_budget_usd": self.credit_budget_usd,
            "estimated_spend_usd": (round(self._actions / 1_000_000 * self.rate_usd_per_million, 4)
                                    if self.rate_usd_per_million else None),
            "persisted": bool(self.state_path),
        }

    def seen(self, workflow_id: str) -> bool:
        """True if this id was already charged (duplicate delivery)."""
        with self._lock:
            self._roll_month()
            return workflow_id in self._seen_ids

    def check(self) -> Optional[str]:
        """None if a new workflow may start, else the refusal reason."""
        with self._lock:
            self._roll_month()
            if self.fail_closed and not self._persist():
                return ("temporal usage budget state cannot be persisted and "
                        "TEMPORAL_BUDGET_FAIL_CLOSED=true; refusing new workflow starts")
            budget = self.action_budget
            if budget and self._actions + self.actions_per_workflow > budget:
                return ("temporal usage budget exhausted for %s (estimated %d/%d actions); "
                        "refusing new workflow starts to protect the infrastructure credit — "
                        "verify real usage in the Temporal Cloud console" % (self._month, self._actions, budget))
            return None

    def record(self, workflow_id: str) -> bool:
        """Charge one workflow start. Returns False for a duplicate id
        (already charged) or when fail-closed persistence fails."""
        with self._lock:
            self._roll_month()
            if workflow_id in self._seen_ids:
                return False
            self._seen_ids.append(workflow_id)
            self._actions += self.actions_per_workflow
            budget = self.action_budget
            if budget:
                frac = self._actions / budget
                for threshold in self.ALERT_THRESHOLDS:
                    if frac >= threshold and threshold not in self._alerted:
                        self._alerted.append(threshold)
                        log.warning("temporal usage budget ALERT: %.0f%% of estimated monthly "
                                    "action budget used (%d/%d, month %s) — check Temporal Cloud "
                                    "console usage before credits run out",
                                    threshold * 100, self._actions, budget, self._month)
            return self._persist()


_budget: Optional[UsageBudget] = None


def get_budget() -> UsageBudget:
    global _budget
    if _budget is None:
        _budget = UsageBudget()
    return _budget


def reset_budget() -> None:
    global _budget
    _budget = None
