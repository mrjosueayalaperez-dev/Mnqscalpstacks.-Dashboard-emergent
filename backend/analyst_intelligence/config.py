"""Fail-safe configuration status for the webhook/Analyst surfaces.

Directive §6: missing or invalid configuration must FAIL SAFELY and
must never expose a secret value. This module reports only NAMES and
booleans — it never returns, logs, or prints a configured value.
"""

from __future__ import annotations

import os
from typing import Dict, List

# Names only. Values are read for presence, never surfaced.
REQUIRED_WEBHOOK_ENV = ("SIGNAL_WEBHOOK_SECRET",)
OPTIONAL_ENV = ("PIPELINE_INGEST_ENABLED", "UPSTREAM_WEBHOOK_URL",
                "EMERGENT_WEBHOOK_SECRET", "TV_DATA_MODE")


def config_status(env=None) -> Dict:
    """Return presence booleans for known configuration names.

    Missing SIGNAL_WEBHOOK_SECRET => webhook surface DISABLED (the
    backend answers 503, fail-closed — see server._verify_webhook_secret).
    """
    env = os.environ if env is None else env
    missing: List[str] = [n for n in REQUIRED_WEBHOOK_ENV if not env.get(n)]
    return {
        "required": {n: bool(env.get(n)) for n in REQUIRED_WEBHOOK_ENV},
        "optional": {n: bool(env.get(n)) for n in OPTIONAL_ENV},
        "missing_required": missing,
        "webhook_surface": "DISABLED_FAIL_CLOSED" if missing else "ENABLED",
        "values_exposed": False,
    }
