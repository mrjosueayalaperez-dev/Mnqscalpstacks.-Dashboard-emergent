"""Lines engine — the four Sneaky Pivot lines, computed, never supplied.

Founder requirement (Dec 5, 2026, voice call): the dashboard's
intelligence must be able to read — for itself — the previous day's
high and low and the swing high and swing low beyond them, "because it
needs to be fully operating on its own." This module is that ability:
a REAL deterministic algorithm (the founder's words) over completed
daily bars. No model, no impression, no supplied levels — the same
inputs always produce the same four lines.

Line definitions (The Rumers' "Sneaky Pivot" / Rumers Magic Lines, as
documented in ``STRATEGY-B-ORIGIN-SNEAKY-PIVOT-COMPARISON-2026-12-05.md``):

* ``range_high`` / ``range_low`` — the high and low of the last
  completed session before the target session date.
* ``swing_high`` — searching backward from before that session, the
  most recent daily high STRICTLY greater than ``range_high``. An
  equal high is not a swing: the source defines the swing as "the next
  high above the range high."
* ``swing_low`` — the same search downward: the most recent daily low
  STRICTLY less than ``range_low``.

Fail-closed discipline: a line that cannot be computed from the bars
given is returned as ``None`` with a per-line reason code. This module
never invents, interpolates, or defaults a level. The search is
bounded by ``lookback_sessions`` (default 60) so a swing beyond the
search horizon reports as not found rather than reaching back forever.

The output (:class:`LinesResult`) carries, for every line, the source
bar date it came from — provenance in the recognition journal's
evidence style — and :meth:`LinesResult.journal_record` renders it as
a ``LINES_COMPUTED`` journal-record dict. Pure: no IO, no writes, no
execution path of any kind.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence, Union

#: Default search horizon for the swing lines, in sessions. A named
#: parameter of :func:`compute_lines`, not a strategy rule.
DEFAULT_LOOKBACK_SESSIONS = 60

#: Reason codes (per line). ``None`` means the line was computed.
REASON_NO_PRIOR_SESSION = "NO_PRIOR_SESSION"
REASON_INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
REASON_NOT_FOUND_WITHIN_LOOKBACK = "NOT_FOUND_WITHIN_LOOKBACK"

_LINE_KEYS = ("range_high", "range_low", "swing_high", "swing_low")


def _as_date(value: Union[date, datetime, str]) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


@dataclass
class LinesResult:
    """The four lines for one target session, with full provenance."""

    target_date: str
    range_high: Optional[float]
    range_low: Optional[float]
    swing_high: Optional[float]
    swing_low: Optional[float]
    range_session_date: Optional[str]
    swing_high_source_date: Optional[str]
    swing_low_source_date: Optional[str]
    #: Per-line reason code; ``None`` for a line that was computed.
    reasons: Dict[str, Optional[str]]
    lookback_sessions: int

    @property
    def complete(self) -> bool:
        """True only when all four lines were computed."""
        return all(getattr(self, k) is not None for k in _LINE_KEYS)

    def journal_record(self) -> Dict[str, Any]:
        """Render as a ``LINES_COMPUTED`` journal-record dict, in the
        recognition journal's evidence style: every value carries the
        source bar date it was computed from, and every missing line
        carries its reason code."""
        def line(key: str, source: Optional[str]) -> Dict[str, Any]:
            return {"value": getattr(self, key), "source_date": source,
                    "reason": self.reasons[key]}

        return {
            "event_id": uuid.uuid4().hex,
            "kind": "LINES_COMPUTED",
            "origin": "LINES_ENGINE",
            "session_date": self.target_date,
            "lines": {
                "range_high": line("range_high", self.range_session_date),
                "range_low": line("range_low", self.range_session_date),
                "swing_high": line("swing_high", self.swing_high_source_date),
                "swing_low": line("swing_low", self.swing_low_source_date),
            },
            "complete": self.complete,
            "parameters": {"lookback_sessions": self.lookback_sessions},
        }


def compute_lines(daily_bars: Sequence[Dict[str, Any]],
                  target_date: Union[date, str],
                  lookback_sessions: int = DEFAULT_LOOKBACK_SESSIONS
                  ) -> LinesResult:
    """Compute the four lines for the session on ``target_date``.

    ``daily_bars`` are completed daily bars, oldest to newest, each a
    dict with ``date`` (a date or ISO date string) and ``open`` /
    ``high`` / ``low`` / ``close``. Only sessions strictly before
    ``target_date`` are used — the target session is never its own
    source. Pure and deterministic: no IO, identical on re-run.
    """
    target = _as_date(target_date)
    bars = sorted(
        ({"date": _as_date(b["date"]), "high": float(b["high"]),
          "low": float(b["low"])} for b in daily_bars),
        key=lambda b: b["date"])

    reasons: Dict[str, Optional[str]] = {k: None for k in _LINE_KEYS}
    prior_idx = [i for i, b in enumerate(bars) if b["date"] < target]
    if not prior_idx:
        for k in _LINE_KEYS:
            reasons[k] = REASON_NO_PRIOR_SESSION
        return LinesResult(target.isoformat(), None, None, None, None,
                           None, None, None, reasons, lookback_sessions)

    i = prior_idx[-1]
    range_bar = bars[i]
    range_high = range_bar["high"]
    range_low = range_bar["low"]
    range_session_date = range_bar["date"].isoformat()

    swing_high: Optional[float] = None
    swing_low: Optional[float] = None
    swing_high_src: Optional[str] = None
    swing_low_src: Optional[str] = None
    if i == 0:
        # The range session is the oldest bar available: there is no
        # earlier session to search for a swing.
        reasons["swing_high"] = REASON_INSUFFICIENT_HISTORY
        reasons["swing_low"] = REASON_INSUFFICIENT_HISTORY
    else:
        examined = 0
        j = i - 1
        while j >= 0 and examined < lookback_sessions:
            bar = bars[j]
            if swing_high is None and bar["high"] > range_high:
                swing_high = bar["high"]
                swing_high_src = bar["date"].isoformat()
            if swing_low is None and bar["low"] < range_low:
                swing_low = bar["low"]
                swing_low_src = bar["date"].isoformat()
            if swing_high is not None and swing_low is not None:
                break
            examined += 1
            j -= 1
        if swing_high is None:
            reasons["swing_high"] = REASON_NOT_FOUND_WITHIN_LOOKBACK
        if swing_low is None:
            reasons["swing_low"] = REASON_NOT_FOUND_WITHIN_LOOKBACK

    return LinesResult(target.isoformat(), range_high, range_low,
                       swing_high, swing_low, range_session_date,
                       swing_high_src, swing_low_src, reasons,
                       lookback_sessions)
