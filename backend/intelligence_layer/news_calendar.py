"""News calendar — the scheduled-news awareness of a human operator.

Founder requirement (Dec 5, 2026, voice call): the dashboard should
identify the news — know what is scheduled to happen — "like it's a
human operating it." A human operator checks the day's economic
calendar before the session. This module is that check, as a REAL
deterministic algorithm: a maintained data file of scheduled
high-impact events (``data/news_calendar.json``) plus pure lookups
over it. No scraping, no model, no impression.

BOUNDARY — flag + journal ONLY: this module annotates. It must never
block, gate, delay, or alter any recognition, paper, or risk decision.
Whether a news window should ever change behavior is a founder spec
decision for a later step; here, a window is a fact recorded in the
journal, nothing more.

The calendar is a MAINTAINED FILE: it covers only the sessions someone
has seeded into it (see the file's own ``coverage`` note). Keeping it
fed is an operational task, stated plainly — an empty result means
"nothing seeded for that date," never "nothing is scheduled."
"""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, time as dt_time, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

DATA_FILE = Path(__file__).resolve().parent / "data" / "news_calendar.json"

#: News-window widths around Tier 1 events. ENGINEERING_DEFAULT — a
#: placeholder width chosen by engineering, NOT a founder rule and not
#: part of any strategy spec. The founder sets the real width (and
#: whether windows ever gate anything) as a spec decision.
DEFAULT_WINDOW_BEFORE_MINUTES = 30
DEFAULT_WINDOW_AFTER_MINUTES = 30

TIER1 = 1


class NewsCalendarError(Exception):
    """The calendar file is unreadable or malformed. Fail closed."""


def _as_date(value: Union[date, datetime, str]) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def load_calendar(path: Optional[Union[str, Path]] = None) -> List[Dict[str, Any]]:
    """Load and validate the maintained calendar file. Returns events
    as dicts with parsed ``date`` (date) and ``time_et`` (time) plus
    ``name`` / ``tier`` / ``source``. Fail closed on any defect."""
    p = Path(path) if path is not None else DATA_FILE
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise NewsCalendarError(f"news calendar unreadable: {p}: {exc}") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("events"), list):
        raise NewsCalendarError(f"news calendar malformed: {p}: no events list")
    events: List[Dict[str, Any]] = []
    for i, ev in enumerate(raw["events"]):
        try:
            hh, mm = str(ev["time_et"]).split(":")
            events.append({
                "date": date.fromisoformat(str(ev["date"])),
                "time_et": dt_time(int(hh), int(mm)),
                "name": str(ev["name"]),
                "tier": int(ev["tier"]),
                "source": str(ev.get("source", "")),
            })
        except (KeyError, TypeError, ValueError) as exc:
            raise NewsCalendarError(
                f"news calendar event {i} malformed in {p}: {exc}") from exc
    return sorted(events, key=lambda e: (e["date"], e["time_et"]))


def _event_record(ev: Dict[str, Any]) -> Dict[str, Any]:
    return {"date": ev["date"].isoformat(),
            "time_et": ev["time_et"].strftime("%H:%M"),
            "name": ev["name"], "tier": ev["tier"]}


def _resolve(events: Optional[Sequence[Dict[str, Any]]]
             ) -> List[Dict[str, Any]]:
    return list(events) if events is not None else load_calendar()


def events_on(day: Union[date, str],
              events: Optional[Sequence[Dict[str, Any]]] = None
              ) -> List[Dict[str, Any]]:
    """All seeded events on ``day``, in ET time order."""
    d = _as_date(day)
    return [_event_record(e) for e in _resolve(events) if e["date"] == d]


def events_between(start: Union[date, str], end: Union[date, str],
                   events: Optional[Sequence[Dict[str, Any]]] = None
                   ) -> List[Dict[str, Any]]:
    """All seeded events from ``start`` through ``end`` (inclusive),
    in date then ET time order."""
    d1, d2 = _as_date(start), _as_date(end)
    return [_event_record(e) for e in _resolve(events)
            if d1 <= e["date"] <= d2]


def news_window_status(ts: datetime,
                       before_minutes: int = DEFAULT_WINDOW_BEFORE_MINUTES,
                       after_minutes: int = DEFAULT_WINDOW_AFTER_MINUTES,
                       events: Optional[Sequence[Dict[str, Any]]] = None
                       ) -> Dict[str, Any]:
    """Is ``ts`` inside a news window around a Tier 1 event?

    A window runs from ``before_minutes`` before a Tier 1 event's
    scheduled ET time to ``after_minutes`` after it (both bounds
    inclusive). Tier 2 events never open a window. The widths are
    ENGINEERING_DEFAULTs (see the module constants) — a founder spec
    decision, not a rule. Flag only: the result is a fact for the
    journal, never a gate.
    """
    ts_et = ts.astimezone(ET) if ts.tzinfo is not None \
        else ts.replace(tzinfo=ET)
    result: Dict[str, Any] = {
        "in_window": False,
        "event": None,
        "window_start": None,
        "window_end": None,
        "parameters": {
            "before_minutes": before_minutes,
            "after_minutes": after_minutes,
            "parameter_status": "ENGINEERING_DEFAULT",
        },
    }
    for ev in _resolve(events):
        if ev["tier"] != TIER1:
            continue
        at = datetime.combine(ev["date"], ev["time_et"], tzinfo=ET)
        start = at - timedelta(minutes=before_minutes)
        end = at + timedelta(minutes=after_minutes)
        if start <= ts_et <= end:
            result.update({
                "in_window": True,
                "event": _event_record(ev),
                "window_start": start.isoformat(),
                "window_end": end.isoformat(),
            })
            return result
    return result


def news_brief(day: Union[date, str],
               events: Optional[Sequence[Dict[str, Any]]] = None
               ) -> Dict[str, Any]:
    """The pre-session brief record for ``day``: the day's seeded
    events in ET order, as a ``NEWS_BRIEF`` journal-record dict — the
    algorithm's equivalent of the operator's morning calendar check."""
    d = _as_date(day)
    day_events = events_on(d, events)
    return {
        "event_id": uuid.uuid4().hex,
        "kind": "NEWS_BRIEF",
        "origin": "NEWS_CALENDAR",
        "session_date": d.isoformat(),
        "events": day_events,
        "tier1_count": sum(1 for e in day_events if e["tier"] == TIER1),
        "source": "intelligence_layer/data/news_calendar.json "
                  "(maintained file — seeded sessions only)",
    }
