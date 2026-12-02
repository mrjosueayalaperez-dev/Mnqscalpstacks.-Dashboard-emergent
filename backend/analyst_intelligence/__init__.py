"""M&Q AI Intelligence Analyst package (isolated; not wired into the
live server).

Canonical entry point: ``analyze`` (core.py — candle-based market
structure service built to the Master Build Directive, Dec 2, 2026).
Also included: analyst.py (tape-point service extending the offline
prototype), range_detection.py (the integrated Dec 2 prototype),
risk_gate.py (independent Strategy B validation), config.py
(fail-safe configuration status).
"""

from .core import analyze  # noqa: F401
from .analyst import Analyst  # noqa: F401
from .core import analyze  # noqa: F401
from .risk_gate import evaluate as evaluate_risk_gate  # noqa: F401
