"""Chart-to-journal trade markers (founder directive Dec 24, 2026).

Every marker traces to an execution-journal row by stable id
(signal_id + journal seq). Entry/stop/TP1 come from the EXECUTION
row's recorded fill_price / sl_price / tp_price; TP2 is shown ONLY
when a journal row explicitly records a tp2 price — otherwise it is
null and labeled analytical/display-only, never invented. Exit
price/time/result come from the matched EXIT row. Incomplete or
unmatched records are flagged, never silently completed.
Paper only: 1 MNQ, $369/trade, -$600 daily; places no orders.
"""
from __future__ import annotations

import math
import math
from typing import Any, Dict, Iterable, List, Optional

LIMITS = {"paper_only": True, "can_place_orders": False,
          "contracts": 1, "max_planned_risk_per_trade": 369,
          "daily_max_loss": -600}


def _num(v: Any) -> Optional[float]:
    # NaN/inf are not prices: they must flag unavailable, never
    # serialize into a marker as a journal-traced level.
    return float(v) if isinstance(v, (int, float)) \
        and not isinstance(v, bool) and math.isfinite(v) else None


def _signal(row: Dict[str, Any], entry: Dict[str, Any]) -> Optional[str]:
    return (row.get("signal_id")
            or (entry.get("bridge") or {}).get("signal_id")
            or (entry.get("source_alert") or {}).get("signal_id")
            or entry.get("signal_id"))


def build_trade_markers(rows: Iterable[Dict[str, Any]],
                        limit: int = 50) -> Dict[str, Any]:
    executions: Dict[str, Dict[str, Any]] = {}
    exits: Dict[str, Dict[str, Any]] = {}
    unmatched_exits: List[Dict[str, Any]] = []
    # Duplicate/unidentified EXECUTION rows were silently dropped
    # (comment claimed "dupes flagged below"; nothing flagged them),
    # so markers_total undercounted the journal. They are now
    # surfaced as flagged incomplete markers, never merged away.
    orphan_executions: List[Dict[str, Any]] = []
    # Duplicate/unidentified EXECUTION rows were silently dropped
    # (comment claimed "dupes flagged below"; nothing flagged them),
    # so markers_total undercounted the journal. They are now
    # surfaced as flagged incomplete markers, never merged away.
    orphan_executions: List[Dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        entry = row.get("entry") if isinstance(row.get("entry"), dict) \
            else row
        kind = str(row.get("kind") or "").upper()
        sig = _signal(row, entry)
        rec = {"seq": row.get("seq"), "ts": entry.get("ts")
               or row.get("ts"), "entry": entry, "signal_id": sig}
        if kind == "EXECUTION" and sig:
            if sig in executions:
                orphan_executions.append(
                    {**rec, "flag": "DUPLICATE_EXECUTION"})
            else:
                executions[sig] = rec  # first fill wins
        elif kind == "EXECUTION":
            orphan_executions.append(
                {**rec, "flag": "EXECUTION_NO_SIGNAL_ID"})
        elif kind == "EXIT":
            if sig and sig not in exits:
                exits[sig] = rec
            elif sig:
                unmatched_exits.append({**rec, "flag": "DUPLICATE_EXIT"})
            else:
                unmatched_exits.append({**rec, "flag": "EXIT_NO_SIGNAL_ID"})

    markers: List[Dict[str, Any]] = []
    for sig, ex in executions.items():
        e = ex["entry"]
        action = str(e.get("action") or "").upper()
        direction = ("LONG" if action in ("BUY", "LONG")
                     else "SHORT" if action in ("SELL", "SHORT")
                     else None)
        tp2 = _num(e.get("tp2_price", e.get("tp2")))
        exit_rec = exits.pop(sig, None)
        flags: List[str] = []
        if direction is None:
            flags.append("DIRECTION_UNAVAILABLE")
        if _num(e.get("fill_price")) is None:
            flags.append("ENTRY_PRICE_UNAVAILABLE")
        if _num(e.get("sl_price")) is None:
            flags.append("STOP_UNAVAILABLE")
        if _num(e.get("tp_price")) is None:
            flags.append("TP1_UNAVAILABLE")
        if tp2 is None:
            flags.append("TP2_NOT_RECORDED_ANALYTICAL_ONLY")
        if not e.get("symbol"):
            flags.append("SYMBOL_UNAVAILABLE")
        if not e.get("symbol"):
            flags.append("SYMBOL_UNAVAILABLE")
        marker: Dict[str, Any] = {
            "marker_id": f"journal:{sig}:{ex['seq']}",
            "signal_id": sig,
            "execution_seq": ex["seq"],
            "symbol": e.get("symbol") or None,
            "direction": direction,
            "entry_price": _num(e.get("fill_price")),
            "entry_time": ex["ts"],
            "stop_loss": _num(e.get("sl_price")),
            "tp1": _num(e.get("tp_price")),
            "tp2": tp2,
            "tp2_source": ("journal_recorded" if tp2 is not None
                           else "not_recorded_analytical_display_only"),
            "exit_price": None, "exit_time": None,
            "exit_reason": None, "realized_pnl": None,
            "exit_seq": None, "flags": flags,
            "complete": False,
        }
        if exit_rec is None:
            flags.append("UNMATCHED_NO_EXIT")
        else:
            x = exit_rec["entry"]
            marker.update({
                "exit_price": _num(x.get("fill_price")),
                "exit_time": exit_rec["ts"],
                "exit_reason": x.get("exit_reason")
                or x.get("order_type"),
                "realized_pnl": _num(x.get("exit_pnl",
                                            x.get("realized_pnl"))),
                "exit_seq": exit_rec["seq"],
            })
            if marker["exit_price"] is None:
                flags.append("EXIT_PRICE_UNAVAILABLE")
            if marker["realized_pnl"] is None:
                flags.append("RESULT_UNAVAILABLE")
        marker["complete"] = not [
            f for f in flags
            if f != "TP2_NOT_RECORDED_ANALYTICAL_ONLY"]
        markers.append(marker)

    for sig, exit_rec in exits.items():  # exits with no execution row
        x = exit_rec["entry"]
        markers.append({
            "marker_id": f"journal:{sig}:{exit_rec['seq']}",
            "signal_id": sig, "execution_seq": None,
                "symbol": x.get("symbol") or None,
            "direction": ("LONG" if "LONG" in str(
                x.get("action") or "").upper() else
                "SHORT" if "SHORT" in str(
                    x.get("action") or "").upper() else None),
            "entry_price": None, "entry_time": None,
            "stop_loss": None, "tp1": None, "tp2": None,
            "tp2_source": "not_recorded_analytical_display_only",
            "exit_price": _num(x.get("fill_price")),
            "exit_time": exit_rec["ts"],
            "exit_reason": x.get("exit_reason") or x.get("order_type"),
            "realized_pnl": _num(x.get("exit_pnl",
                                        x.get("realized_pnl"))),
            "exit_seq": exit_rec["seq"],
            "flags": ["UNMATCHED_NO_EXECUTION",
                      "TP2_NOT_RECORDED_ANALYTICAL_ONLY"],
            "complete": False,
        })

    for rec in orphan_executions:
        e = rec["entry"]
        markers.append({
            "marker_id": f"journal:{rec['signal_id']}:{rec['seq']}",
            "signal_id": rec["signal_id"],
            "execution_seq": rec["seq"],
            "symbol": e.get("symbol") or None,
            "direction": None,
            "entry_price": _num(e.get("fill_price")),
            "entry_time": rec["ts"],
            "stop_loss": _num(e.get("sl_price")),
            "tp1": _num(e.get("tp_price")), "tp2": None,
            "tp2_source": "not_recorded_analytical_display_only",
            "exit_price": None, "exit_time": None,
            "exit_reason": None, "realized_pnl": None,
            "exit_seq": None,
            "flags": [rec["flag"],
                      "TP2_NOT_RECORDED_ANALYTICAL_ONLY"],
            "complete": False,
        })

    markers.sort(key=lambda m: str(m.get("entry_time")
                                   or m.get("exit_time") or ""))
    capped = markers[-max(1, int(limit)):]
    return {
        "surface": "trade_markers", "environment": "PAPER",
        "source": "execution_journal_execution_exit_rows",
        "markers": capped,
        "markers_total": len(markers),
        "complete": sum(1 for m in markers if m["complete"]),
        "incomplete_or_unmatched": sum(
            1 for m in markers if not m["complete"]),
        "duplicate_or_unidentified_exits": len(unmatched_exits),
        "duplicate_or_unidentified_executions": len(orphan_executions),
        "tp2_policy": ("TP2 shown only when explicitly recorded in "
                       "the journal; otherwise analytical/"
                       "display-only and never invented."),
        **LIMITS,
    }
