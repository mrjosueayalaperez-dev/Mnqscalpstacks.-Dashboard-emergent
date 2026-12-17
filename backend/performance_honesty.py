"""Performance-surface honesty helpers (Dec 17, 2026).

Seeded/fabricated performance must never be presented as real. The
/public/seed-demo route was already removed (410); the remaining hole
was /backtests/seed-demo, which inserted a fabricated 69.9% win-rate
"DEMO · HYPOTHETICAL" backtest that /public/backtests then served to
the /performance page. These pure helpers let the server (a) refuse
seeding and (b) exclude any already-seeded demo/hypothetical rows
from public surfaces, while keeping genuinely recorded backtests —
still labeled hypothetical/unverified, never live results.
"""
from typing import Any, Dict, List, Tuple

SEEDED_MARKERS = ("demo", "hypothetical", "seed", "placeholder",
                  "fabricated", "sample data", "not a real")


def is_seeded_backtest(row: Dict[str, Any]) -> bool:
    """True if a backtest row carries seeded/demo markers anywhere honest
    labeling would have put them (name, notes, source, flags)."""
    if not isinstance(row, dict):
        return True
    if row.get("is_demo") or row.get("is_test") or row.get("seeded"):
        return True
    if str(row.get("source", "")).lower() in ("demo", "seed", "test", "random"):
        return True
    text = " ".join(str(row.get(k, "")) for k in
                    ("strategy_name", "notes", "data_mode")).lower()
    return any(marker in text for marker in SEEDED_MARKERS)


def public_backtests(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """Return (kept rows labeled hypothetical/unverified, excluded count)."""
    kept, excluded = [], 0
    for row in rows or []:
        if is_seeded_backtest(row):
            excluded += 1
            continue
        kept_row = dict(row)
        kept_row["data_mode"] = "HYPOTHETICAL_BACKTEST"
        kept_row["is_verified"] = bool(row.get("is_verified"))
        kept_row["is_live"] = False
        kept_row["disclaimer_en"] = (
            "Hypothetical backtest — not live trading results and not "
            "proof of performance.")
        kept_row["disclaimer_es"] = (
            "Backtest hipotético — no son resultados reales ni prueba "
            "de rendimiento.")
        kept.append(kept_row)
    return kept, excluded
