"""MNQ Intelligence Agent A2 — Market Data Intelligence (branch build).

Pure, read-only feed/receiver observer emitting A3 evidence records.
See market_data.py for the snapshot contract and classifications.
"""

from .market_data import CLASSIFICATIONS, evaluate_cycle

__all__ = ["CLASSIFICATIONS", "evaluate_cycle"]
