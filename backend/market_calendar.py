"""CME full-day holiday calendar — the session-day table the paper
bridge consults before treating a date as a trading session.

Data-driven by design: the calendar is a plain table of dates, one
entry per full-day closure, so a future year is added by extending
the table — never by editing logic. The bridge's session-day rule
(final-review correction J5, Nov 25, 2026) is: a date listed here is
NOT a session day. Dates not listed are session days (subject to the
bridge's other rules); this module knows nothing about weekends —
weekend handling is the bridge's existing session-date arithmetic,
unchanged.

FULL-DAY CLOSURES ONLY. Several CME holidays carry modified hours
(an early halt / early close) rather than a full closure for some
products; those dates are listed here only where the tasking for
this calendar designates the US day session as closed, and NO
early-close behavior of any kind is encoded — a date is either a
full-day closure in this table or it is an ordinary session day.

Source: CME Group's published holiday schedule ("Holiday and
Trading Hours", cmegroup.com/trading-hours.html), 2026 calendar
year — New Year's Day (Thu Jan 1), Martin Luther King Jr. Day
(Mon 19 Jan), Presidents Day (Mon Feb 16), Good Friday (Fri Apr 3),
Memorial Day (Mon May 25), Juneteenth (Fri Jun 19), Independence
Day observed (Fri Jul 3), Labor Day (Mon Sep 7), Thanksgiving Day
(Thu Nov 26), Christmas Day (Fri Dec 25). The table is a recorded
snapshot of that published schedule for the bridge's session-day
decisions; it is extended year by year as CME publishes.
"""

from __future__ import annotations

from datetime import date, datetime, time as dt_time, timezone
from typing import Dict, Optional, Union
from zoneinfo import ZoneInfo

ET_ZONE = ZoneInfo("America/New_York")

#: CME full-day closures by calendar year: {date: holiday name}.
CME_FULL_DAY_HOLIDAYS: Dict[date, str] = {
    # --- 2026 (CME Group published holiday schedule) ---
    date(2026, 1, 1): "New Year's Day",
    date(2026, 1, 19): "Martin Luther King Jr. Day",
    date(2026, 2, 16): "Presidents Day",
    date(2026, 4, 3): "Good Friday",
    date(2026, 5, 25): "Memorial Day",
    date(2026, 6, 19): "Juneteenth",
    date(2026, 7, 3): "Independence Day (observed)",
    date(2026, 9, 7): "Labor Day",
    date(2026, 11, 26): "Thanksgiving Day",
    date(2026, 12, 25): "Christmas Day",
}


def _as_date(d: Union[date, datetime]) -> date:
    return d.date() if isinstance(d, datetime) else d


def is_cme_full_day_holiday(d: Union[date, datetime]) -> bool:
    """True when ``d`` is a listed CME full-day closure — i.e. NOT
    a session day for the bridge's session-day logic."""
    return _as_date(d) in CME_FULL_DAY_HOLIDAYS


def cme_holiday_name(d: Union[date, datetime]) -> Optional[str]:
    """The holiday's name when ``d`` is a listed full-day closure,
    else None — for journal evidence, so a refusal names the day."""
    return CME_FULL_DAY_HOLIDAYS.get(_as_date(d))


def _as_et(now: datetime) -> datetime:
    """Aware ET instant; naive input is read as UTC (never local)."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(ET_ZONE)


def ny_rth_open(now: datetime) -> bool:
    """NY regular session Mon-Fri 09:30-16:00 ET (DST-correct via
    ZoneInfo), excluding listed full-day closures. This is the RTH
    label only -- CME Globex hours are wider (see cme_globex_open)."""
    et = _as_et(now)
    return (et.weekday() < 5 and not is_cme_full_day_holiday(et)
            and dt_time(9, 30) <= et.time() < dt_time(16, 0))


def cme_globex_open(now: datetime) -> bool:
    """CME Globex equity-index session: Sun 18:00 ET through Fri
    17:00 ET with the daily 17:00-18:00 ET halt, excluding listed
    full-day closures. Early-close/modified holiday hours are NOT
    encoded (see module docstring) -- callers must not read True on
    a modified-hours holiday as proof of a full session."""
    et = _as_et(now)
    if is_cme_full_day_holiday(et):
        return False
    wd, t = et.weekday(), et.time()
    if wd == 5:  # Saturday
        return False
    if wd == 6:  # Sunday before 18:00 reopen
        return t >= dt_time(18, 0)
    if wd == 4 and t >= dt_time(17, 0):  # Friday close
        return False
    return not (dt_time(17, 0) <= t < dt_time(18, 0))
