from decimal import Decimal
from typing import Callable, List

from .days import Cal
from .index import STEP_TOLERANCE, index_steps
from .load import CONVENTIONS, Case
from .model import Finding, InputError, fmt, rnd
from .rates import compound, expected_interest
from .swap import fixed_amount, net_amount

Add = Callable[[str, str, str], None]
CHECK_OF = {"plain": "compound-arrears", "payment_delay": "compound-arrears", "index_ratio": "index-ratio"}
FIFTH_DECIMAL = Decimal("0.00001")


def other_conventions(case: Case) -> List[str]:
    """Conventions and rounding modes that would reproduce the stated figure."""
    stated_interest, stated_rate = case.stated.get("interest"), case.stated.get("rate")
    found: List[str] = []
    for convention in CONVENTIONS:
        try:
            result = compound(case, convention)
        except InputError:
            continue
        for rounding in ("final_only", "daily_cents"):
            if convention == case.convention and rounding == case.rounding:
                continue
            interest = rnd(result.daily if rounding == "daily_cents" else result.final, 2)
            if stated_interest is not None:
                hit = rnd(stated_interest, 2) == interest
            else:
                hit = stated_rate is not None and rnd(stated_rate, case.decimals) == rnd(result.rate, case.decimals)
            if hit:
                found.append("%s with %s" % (convention, rounding))
                break
    return found


def check_accrual(add: Add, case: Case, check: str, interest: Decimal, rate: Decimal, days: int) -> None:
    stated = case.stated
    add(check, "info", "%s: rate %s percent over %d days, interest %s" % (case.convention, fmt(rate, case.decimals), days, interest))
    bad = False
    if stated.get("rate") is not None and rnd(stated["rate"], case.decimals) != rnd(rate, case.decimals):
        bad = True
        add(check, "error", "stated rate %s but expected %s percent" % (fmt(stated["rate"], case.decimals), fmt(rate, case.decimals)))
    if stated.get("interest") is not None and rnd(stated["interest"], 2) != interest:
        bad = True
        add(check, "error", "stated interest %s but expected %s" % (fmt(stated["interest"], 2), interest))
    if bad:
        others = other_conventions(case)
        if others:
            add(check, "info", "the stated figure is what %s would give" % ", ".join(others))
    if stated.get("payment_date") is not None:
        expected = Cal(case).forward(case.end, case.delay)
        if stated["payment_date"] != expected:
            add(check, "error", "stated payment_date %s but expected %s (end + %d business days)" % (
                stated["payment_date"].isoformat(), expected.isoformat(), case.delay))


def check_index(add: Add, case: Case, rate: Decimal) -> None:
    check = "index-ratio"
    for before, after, stated, value in index_steps(case):
        if abs(stated - value) > STEP_TOLERANCE:
            add(check, "error", "index %s to %s: stated %s but expected %s (tolerance 0.00000001)" % (
                before.isoformat(), after.isoformat(), fmt(stated, 8), fmt(value, 10)))
    plain = compound(case, "plain").rate
    if abs(rate - plain) > FIFTH_DECIMAL:
        add(check, "warn", "index-ratio rate %s and compounded rate %s differ by %s percentage points (more than 0.00001)" % (
            fmt(rate, 8), fmt(plain, 8), fmt(abs(rate - plain), 8)))


def check_swap(add: Add, case: Case, floating: Decimal) -> None:
    check = "swap-settlement"
    fixed = fixed_amount(case.notional, case.fixed_rate, case.fixed_start, case.fixed_end, case.day_count)
    net = net_amount(fixed, floating, case.payer)
    add(check, "info", "fixed %s (%s), floating %s, net %s (payer %s)" % (fixed, case.day_count, floating, net, case.payer))
    stated = case.stated.get("fixed_amount")
    if stated is not None and rnd(stated, 2) != fixed:
        add(check, "error", "stated fixed_amount %s but expected %s" % (fmt(stated, 2), fixed))
        other = "30/360" if case.day_count == "ACT/360" else "ACT/360"
        if rnd(stated, 2) == fixed_amount(case.notional, case.fixed_rate, case.fixed_start, case.fixed_end, other):
            add(check, "warn", "stated fixed_amount is the %s value" % other)
    stated = case.stated.get("net_settlement")
    if stated is not None and rnd(stated, 2) != net:
        add(check, "error", "stated net_settlement %s but expected %s" % (fmt(stated, 2), net))


def audit(case: Case) -> List[Finding]:
    out: List[Finding] = []

    def add(check: str, severity: str, message: str) -> None:
        out.append(Finding(case.path, check, severity, message))

    result = compound(case, case.convention)
    interest = expected_interest(case, result)
    check_accrual(add, case, CHECK_OF.get(case.convention, "lookback-lockout"), interest, result.rate, result.days)
    if case.convention == "index_ratio":
        check_index(add, case, result.rate)
    if case.has_swap:
        check_swap(add, case, interest)
    return out
