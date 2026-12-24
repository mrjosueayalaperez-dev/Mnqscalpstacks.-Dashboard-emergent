"""Paper signal alerts derived from the execution journal (Dec 24, 2026).

Founder report: the system executes paper trades but he receives no
signals. Diagnosis: the only outbound channel (Discord) is
unconfigured on Render (discord_configured=false) and the paper
bridge execution path never called notifications at all — executions
and exits journaled silently, while the journal endpoint's 200-row
cap is flooded by NOT_QUALIFIED rejections (197 of latest 200).

This module is pure/read-only: it turns journal rows into visible
alerts. EXECUTION and EXIT always alert. REJECTION alerts only when
a qualified setup was blocked (risk/paused/position/cap) — routine
NOT_QUALIFIED evaluations are counted, not alerted, so the feed is
not buried. Nothing here places orders or re-enables TradingView
auto-execution (410 human-read only, PR #119). Paper only.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

# Rejection reasons that mean "a real setup existed but did not trade".
BLOCKED_REASONS = frozenset({
    "RISK_NOT_APPROVED", "AUTOMATION_PAUSED", "POSITION_ALREADY_OPEN",
    "RISK_CAP_EXCEEDED", "KILL_SWITCH", "DAILY_MAX_LOSS",
})

LABELS = {
    "en": {"EXECUTION": "PAPER ENTRY", "EXIT": "PAPER EXIT",
           "BLOCKED": "QUALIFIED — BLOCKED"},
    "es": {"EXECUTION": "ENTRADA PAPER", "EXIT": "SALIDA PAPER",
           "BLOCKED": "CALIFICADA — BLOQUEADA"},
}


def _num(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def alert_from_row(row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    kind = str(row.get("kind") or "")
    entry = row.get("entry") or {}
    reason = str(entry.get("reason") or "")
    if kind == "REJECTION":
        if reason not in BLOCKED_REASONS:
            return None
        kind = "BLOCKED"
    elif kind not in ("EXECUTION", "EXIT"):
        return None
    pos = entry.get("resulting_position") or {}
    return {
        "id": f"journal:{row.get('signal_id')}:{row.get('seq')}",
        "seq": row.get("seq"), "ts": row.get("ts"), "kind": kind,
        "action": entry.get("action"), "symbol": entry.get("symbol") or "MNQ",
        "fill_price": _num(entry.get("fill_price")),
        "sl_price": _num(entry.get("sl_price")),
        "tp_price": _num(entry.get("tp_price")),
        "daily_pnl": _num(entry.get("daily_pnl")),
        "reason": reason or None,
        "side": pos.get("side"), "qty": pos.get("qty"),
        "label_en": LABELS["en"][kind], "label_es": LABELS["es"][kind],
        "paper_only": True, "can_place_orders": False,
    }


def build_signal_alerts(rows: List[Dict[str, Any]], limit: int = 50,
                        discord_configured: bool = False) -> Dict[str, Any]:
    alerts, routine = [], 0
    for row in rows:
        a = alert_from_row(row)
        if a:
            alerts.append(a)
        elif str(row.get("kind")) == "REJECTION":
            routine += 1
    alerts.sort(key=lambda a: a["seq"] or 0, reverse=True)
    return {
        "surface": "paper_signal_alerts", "environment": "PAPER",
        "data_label": "PAPER · delayed tape · not live CME",
        "alerts": alerts[: max(1, min(int(limit), 200))],
        "routine_rejections_not_alerted": routine,
        "discord_configured": bool(discord_configured),
        "discord_note_en": ("Discord alerts ON" if discord_configured else
            "Discord OFF: founder sets DISCORD_WEBHOOK_URL on Render himself (never in chat)"),
        "discord_note_es": ("Alertas Discord ACTIVAS" if discord_configured else
            "Discord APAGADO: el fundador pone DISCORD_WEBHOOK_URL en Render (nunca en chat)"),
        "can_place_orders": False,
    }
