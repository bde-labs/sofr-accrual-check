from decimal import Decimal
from typing import List, Tuple

from .days import Cal
from .index import index_result
from .load import Case
from .model import Result, Term, rnd

HUNDRED = Decimal(100)
DAYS_IN_YEAR = Decimal(360)


def terms_for(case: Case, cal: Cal, convention: str) -> Tuple[List[Term], int]:
    """(rate date, percent rate, weight in days) per business day, and the days the rate is annualized over."""
    k = case.lookback if convention.startswith("lookback") else 0
    start, end = case.start, case.end
    if convention in ("lookback_shift", "lookback_shift_period_weighted"):
        start, end = cal.back(start, k), cal.back(end, k)
    lock = cal.back(end, case.lockout) if convention == "lockout" and case.lockout > 0 else None
    out: List[Term] = []
    for day, weight in cal.intervals(start, end):
        source = day
        if convention == "lookback_no_shift":
            source = cal.back(day, k)
        elif lock is not None and day >= lock:
            source = lock
        out.append((source, case.rate_on(source), weight))
    return out, (end - start).days


def compound(case: Case, convention: str) -> Result:
    if convention == "index_ratio":
        return index_result(case)
    terms, days = terms_for(case, Cal(case), convention)
    product = Decimal(1)
    balance = case.notional
    for _, rate, weight in terms:
        product *= 1 + rate / HUNDRED * weight / DAYS_IN_YEAR
        balance += rnd(balance * rate / HUNDRED * weight / DAYS_IN_YEAR, 2)
    rate = (product - 1) * DAYS_IN_YEAR / days * HUNDRED
    final, daily = case.notional * (product - 1), balance - case.notional
    if convention == "lookback_shift_period_weighted":
        days = (case.end - case.start).days
        final = daily = case.notional * rate / HUNDRED * days / DAYS_IN_YEAR
    return Result(rate, final, daily, days, terms)


def expected_interest(case: Case, result: Result) -> Decimal:
    return rnd(result.daily if case.rounding == "daily_cents" else result.final, 2)
