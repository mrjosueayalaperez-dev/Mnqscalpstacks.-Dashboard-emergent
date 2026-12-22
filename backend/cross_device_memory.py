"""Cross-device memory V4 (founder Dec 22, 2026).

Authenticated per-user preferences + conversation history so
Teacher/Enforcer continuity survives phone <-> desktop.
Preferences/history ONLY: strategy/risk/permission keys are
stripped server-side; learning can never change founder rules.
In-process store (same pattern as learning_loop); durable DB
persistence is a founder-approved follow-up, labeled as such.
Paper only, trade_permission always False.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List

_FORBIDDEN = re.compile(
    r"risk|strategy|permission|broker|live|trade|order|kill|cap|"
    r"limit|password|secret|token|key", re.I)
_LEVELS = ("beginner", "intermediate", "advanced")
_STORE: Dict[str, Dict[str, Any]] = {}


def sanitize_preferences(p: Any) -> Dict[str, Any]:
    src = p if isinstance(p, dict) else {}
    topics = {}
    for k, v in (src.get("topics") or {}).items():
        if not _FORBIDDEN.search(str(k)):
            try:
                topics[str(k)[:40]] = max(0, int(v))
            except (TypeError, ValueError):
                pass
    corrections = [
        {"note": str((c or {}).get("note") or "")[:500],
         "at": (c or {}).get("at")}
        for c in (src.get("corrections") or [])[-50:]
        if isinstance(c, dict)]
    return {
        "language": src.get("language") if src.get("language") in ("en", "es") else None,
        "level": src.get("level") if src.get("level") in _LEVELS else "beginner",
        "topics": topics,
        "corrections": corrections,
        "answersRated": max(0, int(src.get("answersRated") or 0)),
        "thumbsUp": max(0, int(src.get("thumbsUp") or 0)),
        "thumbsDown": max(0, int(src.get("thumbsDown") or 0)),
        "updated_at": src.get("updated_at"),
    }


def sanitize_history(h: Any) -> List[Dict[str, Any]]:
    out = []
    for t in (h or [])[-12:] if isinstance(h, list) else []:
        if not isinstance(t, dict):
            continue
        row = {"q": str(t.get("q") or "")[:500],
               "a": str(t.get("a") or "")[:1000],
               "who": "teacher" if t.get("who") == "teacher" else "enforcer",
               "at": t.get("at")}
        if row["q"] or row["a"]:
            out.append(row)
    return out


def get_cross_device(user_id: str) -> Dict[str, Any]:
    row = _STORE.get(str(user_id)) or {}
    return {"preferences": sanitize_preferences(row.get("preferences")),
            "history": sanitize_history(row.get("history")),
            "persistence": "in_process_authenticated",
            "paper_only": True, "trade_permission": False,
            "never_auto_changes": ["strategy", "risk limits $369/-$600",
                                   "trading permissions", "founder rules"]}


def put_cross_device(user_id: str, payload: Any) -> Dict[str, Any]:
    src = payload if isinstance(payload, dict) else {}
    _STORE[str(user_id)] = {
        "preferences": sanitize_preferences(src.get("preferences")),
        "history": sanitize_history(src.get("history")),
    }
    return get_cross_device(user_id)


def reset_for_tests() -> None:
    _STORE.clear()
