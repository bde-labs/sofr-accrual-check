from bisect import bisect_left, bisect_right
from datetime import date, timedelta
from typing import List, Tuple

from .load import Case
from .model import fail


class Cal:
    def __init__(self, case: Case) -> None:
        self.path = case.path
        self.days = case.bdays

    def need(self, ok: bool, what: str) -> None:
        if not ok:
            raise fail(self.path, "calendar is too short for %s" % what)

    def is_business(self, day: date) -> bool:
        i = bisect_left(self.days, day)
        return i < len(self.days) and self.days[i] == day

    def back(self, day: date, k: int) -> date:
        """The business day k business days before day; for a day that is not a business day, k counts the business days before it."""
        i = bisect_left(self.days, day)
        self.need(0 <= i - k < len(self.days), "a shift of %d business days from %s" % (k, day.isoformat()))
        return self.days[i - k]

    def intervals(self, start: date, end: date) -> List[Tuple[date, int]]:
        """Each business day that covers part of [start, end) with the calendar days it covers."""
        first = bisect_right(self.days, start) - 1
        self.need(first >= 0 and self.days[-1] >= end, "the period %s to %s" % (start.isoformat(), end.isoformat()))
        out: List[Tuple[date, int]] = []
        i = first
        while self.days[i] < end:
            low = max(self.days[i], start)
            high = min(self.days[i + 1], end)
            out.append((self.days[i], (high - low).days))
            i += 1
        return out

    def forward(self, day: date, n: int) -> date:
        """The date n business days after day; day itself when n is 0."""
        current = day
        for _ in range(n):
            i = bisect_right(self.days, current)
            self.need(i < len(self.days), "a payment date %d business days after %s" % (n, day.isoformat()))
            current = self.days[i]
        return current


def span(start: date, end: date) -> int:
    return (end - start).days


def plus_days(day: date, n: int) -> date:
    return day + timedelta(days=n)
