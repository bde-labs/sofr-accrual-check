from datetime import date
from decimal import Decimal

from .model import rnd


def year_fraction(start: date, end: date, day_count: str) -> Decimal:
    if day_count == "ACT/360":
        return Decimal((end - start).days) / Decimal(360)
    d1 = min(start.day, 30)
    d2 = min(end.day, 30) if d1 == 30 else end.day
    return Decimal(360 * (end.year - start.year) + 30 * (end.month - start.month) + d2 - d1) / Decimal(360)


def fixed_amount(notional: Decimal, rate: Decimal, start: date, end: date, day_count: str) -> Decimal:
    return rnd(notional * rate / Decimal(100) * year_fraction(start, end, day_count), 2)


def net_amount(fixed: Decimal, floating: Decimal, payer: str) -> Decimal:
    return fixed - floating if payer == "fixed" else floating - fixed
