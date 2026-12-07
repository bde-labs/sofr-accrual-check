from datetime import date
from decimal import Decimal
from typing import List, Tuple

from .days import Cal
from .load import Case
from .model import Result, fail

STEP_TOLERANCE = Decimal("0.00000001")


def index_on(case: Case, day: date) -> Decimal:
    if case.index is None or day not in case.index:
        raise fail(case.path, "SOFR index missing for %s" % day.isoformat())
    return case.index[day]


def index_result(case: Case) -> Result:
    ratio = index_on(case, case.end) / index_on(case, case.start)
    days = (case.end - case.start).days
    rate = (ratio - 1) * Decimal(360) / days * Decimal(100)
    final = case.notional * (ratio - 1)
    return Result(rate, final, final, days, [])


def index_steps(case: Case) -> List[Tuple[date, date, Decimal, Decimal]]:
    """For each pair of supplied index dates: (earlier, later, stated later value, recomputed value)."""
    cal = Cal(case)
    if case.index is None:
        return []
    dates = sorted(case.index)
    for day in dates:
        if not cal.is_business(day):
            raise fail(case.path, "sofr_index date %s is not a business day" % day.isoformat())
    out: List[Tuple[date, date, Decimal, Decimal]] = []
    for before, after in zip(dates, dates[1:]):
        value = case.index[before]
        for day, weight in cal.intervals(before, after):
            value *= 1 + case.rate_on(day) / Decimal(100) * weight / Decimal(360)
        out.append((before, after, case.index[after], value))
    return out
