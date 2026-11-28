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

from datetime import date, datetime
from typing import Dict, Optional, Union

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
