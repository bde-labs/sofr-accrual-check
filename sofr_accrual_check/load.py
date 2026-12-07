from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from .model import check_keys, fail, maybe_number, number, parse_date, read_json, whole

CONVENTIONS = ("plain", "payment_delay", "lookback_no_shift", "lookback_shift", "lookback_shift_period_weighted",
               "lockout", "index_ratio")
TOP_KEYS = ("calendar", "sofr", "sofr_index", "period", "swap", "stated")
PERIOD_KEYS = ("start", "end", "notional", "convention", "lookback_days", "lockout_days", "lockout_anchor",
               "payment_delay_days", "rounding", "rate_decimals")
SWAP_KEYS = ("fixed_rate", "fixed_day_count", "fixed_start", "fixed_end", "payer")
STATED_KEYS = ("rate", "interest", "payment_date", "fixed_amount", "net_settlement")


class Case:
    def __init__(self, path: str) -> None:
        self.path = path
        self.bdays: List[date] = []
        self.sofr: Dict[date, Decimal] = {}
        self.index: Optional[Dict[date, Decimal]] = None
        self.start = date(2000, 1, 1)
        self.end = date(2000, 1, 2)
        self.notional = Decimal(0)
        self.convention = "plain"
        self.lookback = 0
        self.lockout = 0
        self.delay = 0
        self.rounding = "final_only"
        self.decimals = 5
        self.has_swap = False
        self.fixed_rate = Decimal(0)
        self.day_count = "ACT/360"
        self.fixed_start = date(2000, 1, 1)
        self.fixed_end = date(2000, 1, 2)
        self.payer = "fixed"
        self.stated: Dict[str, Any] = {}

    def rate_on(self, day: date) -> Decimal:
        if day not in self.sofr:
            raise fail(self.path, "SOFR rate missing for %s" % day.isoformat())
        return self.sofr[day]


def date_map(path: str, raw: Any, what: str) -> Dict[date, Decimal]:
    if not isinstance(raw, dict) or len(raw) > 2000:
        raise fail(path, "%s must be an object of at most 2000 dates" % what)
    return {parse_date(path, key, what + " date"): number(path, value, what + " value", what == "sofr")
            for key, value in raw.items()}


def parse_case(path: str, obj: Any) -> Case:
    data = check_keys(path, obj, TOP_KEYS, "the file")
    case = Case(path)
    cal = check_keys(path, data["calendar"], ("business_days",), "calendar")["business_days"]
    if not isinstance(cal, list) or not 2 <= len(cal) <= 2000:
        raise fail(path, "business_days must be a list of 2 to 2000 dates")
    case.bdays = sorted(set(parse_date(path, d, "a business day") for d in cal))
    case.sofr = date_map(path, data["sofr"], "sofr")
    if data["sofr_index"] is not None:
        case.index = date_map(path, data["sofr_index"], "sofr_index")
    p = check_keys(path, data["period"], PERIOD_KEYS, "period")
    case.start = parse_date(path, p["start"], "period start")
    case.end = parse_date(path, p["end"], "period end")
    if case.end <= case.start:
        raise fail(path, "period end must be after start")
    case.notional = number(path, p["notional"], "notional")
    if p["convention"] not in CONVENTIONS:
        raise fail(path, "unknown convention")
    case.convention = p["convention"]
    case.lookback = whole(path, p["lookback_days"], "lookback_days", 0, 30)
    case.lockout = whole(path, p["lockout_days"], "lockout_days", 0, 30)
    if p["lockout_anchor"] != "period_end":
        raise fail(path, "lockout_anchor must be period_end")
    case.delay = whole(path, p["payment_delay_days"], "payment_delay_days", 0, 30)
    if p["rounding"] not in ("final_only", "daily_cents"):
        raise fail(path, "rounding must be final_only or daily_cents")
    case.rounding = p["rounding"]
    case.decimals = whole(path, p["rate_decimals"], "rate_decimals", 1, 10)
    if case.convention == "index_ratio":
        if case.index is None:
            raise fail(path, "index_ratio needs a sofr_index")
        if case.start not in case.bdays:
            raise fail(path, "index_ratio needs a business day start")
    if data["swap"] is not None:
        s = check_keys(path, data["swap"], SWAP_KEYS, "swap")
        case.has_swap = True
        case.fixed_rate = number(path, s["fixed_rate"], "fixed_rate")
        if s["fixed_day_count"] not in ("ACT/360", "30/360"):
            raise fail(path, "unknown day count")
        case.day_count = s["fixed_day_count"]
        case.fixed_start = parse_date(path, s["fixed_start"], "fixed_start")
        case.fixed_end = parse_date(path, s["fixed_end"], "fixed_end")
        if case.fixed_end <= case.fixed_start:
            raise fail(path, "fixed_end must be after fixed_start")
        if s["payer"] not in ("fixed", "floating"):
            raise fail(path, "payer must be fixed or floating")
        case.payer = s["payer"]
    if data["stated"] is not None:
        st = check_keys(path, data["stated"], STATED_KEYS, "stated")
        case.stated = {k: maybe_number(path, st[k], "stated " + k) for k in STATED_KEYS if k != "payment_date"}
        case.stated["payment_date"] = None if st["payment_date"] is None else parse_date(path, st["payment_date"], "stated payment_date")
    return case


def load_case(path: str) -> Case:
    return parse_case(path, read_json(path))
