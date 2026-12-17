"""Env-driven Temporal client config. No secrets are hard-coded.

Activation checklist + founder-hands steps: docs/TEMPORAL-ACTIVATION.md.
Validation lives in temporal.activation (pure stdlib) so the API path can
check env without temporalio installed.
"""
import os
from typing import Optional

from temporalio.client import Client
from temporalio.service import TLSConfig

from temporal.activation import task_queue, validate_env

# Kept for existing imports; prefer task_queue() so env is read at call time.
TASK_QUEUE = task_queue()


class TemporalConfigError(RuntimeError):
    """Env is not activation-ready. Message names variables, never values."""


def _tls() -> Optional[TLSConfig]:
    if os.environ.get("TEMPORAL_TLS", "false").lower() not in ("1", "true", "yes"):
        return None
    cert = os.environ.get("TEMPORAL_TLS_CERT_PATH")
    key = os.environ.get("TEMPORAL_TLS_KEY_PATH")
    if cert and key:
        with open(cert, "rb") as c, open(key, "rb") as k:
            return TLSConfig(client_cert=c.read(), client_private_key=k.read())
    return TLSConfig()


async def connect() -> Client:
    problems = validate_env()
    if problems:
        raise TemporalConfigError("Temporal env not activation-ready: " + "; ".join(problems))
    return await Client.connect(
        os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"),
        namespace=os.environ.get("TEMPORAL_NAMESPACE", "default"),
        tls=_tls() or False,
        api_key=os.environ.get("TEMPORAL_API_KEY") or None,
    )
