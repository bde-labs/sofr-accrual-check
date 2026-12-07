import contextlib
import io
import os
import unittest
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sofr_accrual_check.checks import audit
from sofr_accrual_check.cli import main
from sofr_accrual_check.days import Cal
from sofr_accrual_check.index import index_steps
from sofr_accrual_check.load import Case, parse_case
from sofr_accrual_check.model import Finding, InputError, fmt, rnd
from sofr_accrual_check.rates import compound, expected_interest, terms_for

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "samples")

# Daily SOFR (percent) for the January and June-July 2019 test periods, restated as test inputs.
RATES: Dict[str, str] = {
    "2019-01-04": "2.45", "2019-01-07": "2.41", "2019-01-08": "2.42",
    "2019-01-09": "2.45", "2019-01-10": "2.43", "2019-01-11": "2.41",
    "2019-01-14": "2.4", "2019-01-15": "2.46", "2019-01-16": "2.43",
    "2019-01-17": "2.41", "2019-01-18": "2.42", "2019-06-24": "2.39",
    "2019-06-25": "2.41", "2019-06-26": "2.43", "2019-06-27": "2.42",
    "2019-06-28": "2.5", "2019-07-01": "2.42", "2019-07-02": "2.51",
    "2019-07-03": "2.56", "2019-07-05": "2.59", "2019-07-08": "2.48",
    "2019-07-09": "2.45", "2019-07-10": "2.46", "2019-07-11": "2.41",
    "2019-07-12": "2.36",
}


def case_data(start: str, end: str, convention: str, notional: str = "10000000", **over: Any) -> Dict[str, Any]:
    period = {"start": start, "end": end, "notional": notional, "convention": convention, "lookback_days": 0,
              "lockout_days": 0, "lockout_anchor": "period_end", "payment_delay_days": 0,
              "rounding": "final_only", "rate_decimals": 5}
    data: Dict[str, Any] = {"calendar": {"business_days": sorted(RATES)}, "sofr": dict(RATES), "sofr_index": None,
                            "period": period, "swap": None, "stated": None}
    for key, value in over.items():
        if key in period:
            period[key] = value
        else:
            data[key] = value
    return data


def make(start: str, end: str, convention: str, notional: str = "10000000", **over: Any) -> Case:
    return parse_case("t.json", case_data(start, end, convention, notional, **over))


def run(data: Dict[str, Any]) -> List[Finding]:
    return audit(parse_case("t.json", data))


def has(found: List[Finding], severity: str, part: str) -> bool:
    return any(f.severity == severity and part in f.message for f in found)


def errors(found: List[Finding]) -> int:
    return len([f for f in found if f.severity == "error"])


def stated(**kw: Optional[str]) -> Dict[str, Optional[str]]:
    out: Dict[str, Optional[str]] = {"rate": None, "interest": None, "payment_date": None, "fixed_amount": None, "net_settlement": None}
    out.update(kw)
    return out


def cli(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


def sample(name: str) -> str:
    return os.path.join(SAMPLES, name)


def jul(convention: str, **over: Any) -> Any:
    case = make("2019-07-01", "2019-07-09", convention, **over)
    result = compound(case, convention)
    return result.rate, expected_interest(case, result), result.days


class SofrAccrualTests(unittest.TestCase):
    def test_arrc_one_week_simple_and_compound(self) -> None:
        case = make("2019-01-07", "2019-01-14", "plain", "1000000", rate_decimals=4)
        terms, days = terms_for(case, Cal(case), "plain")
        self.assertEqual([w for _, _, w in terms], [1, 1, 1, 1, 3])
        simple = sum(rate * weight for _, rate, weight in terms) / Decimal(36000) * Decimal(1000000)
        self.assertEqual(rnd(simple, 2), Decimal("470.56"))
        self.assertEqual(fmt(simple * 360 / days / Decimal(10000), 4), "2.4200")
        result = compound(case, "plain")
        self.assertEqual(fmt(result.rate, 4), "2.4204")
        self.assertEqual(rnd(result.daily, 2), Decimal("470.63"))
        self.assertEqual(rnd(result.final, 2), Decimal("470.64"))
        good = case_data("2019-01-07", "2019-01-14", "plain", "1000000", rate_decimals=4, rounding="daily_cents",
                         stated=stated(rate="2.4204", interest="470.63"))
        self.assertEqual(errors(run(good)), 0)
        good["period"]["rounding"] = "final_only"
        found = run(good)
        self.assertTrue(has(found, "error", "stated interest 470.63 but expected 470.64"))
        self.assertTrue(has(found, "info", "plain with daily_cents"))

    def test_arrc_lookback_weights(self) -> None:
        case = make("2019-07-01", "2019-07-09", "lookback_no_shift", lookback_days=5)
        terms, _ = terms_for(case, Cal(case), "lookback_no_shift")
        self.assertEqual(terms[2], (date(2019, 6, 26), Decimal("2.43"), 2))
        shifted = make("2019-07-01", "2019-07-09", "lookback_shift", lookback_days=5)
        terms, days = terms_for(shifted, Cal(shifted), "lookback_shift")
        self.assertIn((date(2019, 6, 26), Decimal("2.43"), 1), terms)
        self.assertEqual(days, 7)

    def test_conventions_jul_2019_period(self) -> None:
        rate, interest, days = jul("plain")
        self.assertEqual((fmt(rate, 6), str(interest), days), ("2.538033", "5640.07", 8))
        rate, interest, days = jul("lookback_no_shift", lookback_days=5)
        self.assertEqual((fmt(rate, 6), str(interest)), ("2.427991", "5395.54"))
        rate, interest, days = jul("lookback_shift", lookback_days=5)
        self.assertEqual((fmt(rate, 6), str(interest), days), ("2.450426", "4764.72", 7))
        rate, interest, days = jul("lookback_shift_period_weighted", lookback_days=5)
        self.assertEqual((str(interest), days), ("5445.39", 8))
        rate, interest, days = jul("lockout", lockout_days=2)
        self.assertEqual(fmt(rate, 6), "2.551790")
        found = run(case_data("2019-07-01", "2019-07-09", "plain", lookback_days=5, stated=stated(interest="5395.54")))
        self.assertTrue(has(found, "info", "lookback_no_shift"))

    def test_weekend_and_holiday_weights(self) -> None:
        case = make("2019-07-01", "2019-07-09", "plain")
        weights = Cal(case).intervals(case.start, case.end)
        self.assertEqual([(d.day, w) for d, w in weights], [(1, 1), (2, 1), (3, 2), (5, 3), (8, 1)])
        clipped = make("2019-06-29", "2019-07-06", "plain")
        weights = Cal(clipped).intervals(clipped.start, clipped.end)
        self.assertEqual([(d.isoformat(), w) for d, w in weights][0], ("2019-06-28", 2))
        self.assertEqual([(d.isoformat(), w) for d, w in weights][-1], ("2019-07-05", 1))

    def test_index_recursion_tolerance_1e8(self) -> None:
        for stated_end, bad in (("1.00006722", 0), ("1.00006723", 0), ("1.00006725", 1)):
            data = case_data("2019-07-01", "2019-07-02", "index_ratio", sofr_index={"2019-07-01": "1.00000000", "2019-07-02": stated_end})
            found = run(data)
            self.assertEqual(len([f for f in found if "index 2019-07-01 to 2019-07-02" in f.message]), bad)
        steps = index_steps(make("2019-07-01", "2019-07-02", "index_ratio", sofr_index={"2019-07-01": "1", "2019-07-02": "1"}))
        self.assertEqual(fmt(steps[0][3], 10), "1.0000672222")

    def test_index_ratio_vs_compound_fifth_decimal(self) -> None:
        data = case_data("2019-07-01", "2019-07-09", "index_ratio", sofr_index={"2019-07-01": "1.0000000000", "2019-07-09": "1.0005640074"})
        found = run(data)
        self.assertFalse(has(found, "warn", "differ by"))
        data["sofr_index"]["2019-07-09"] = "1.0005740074"
        self.assertTrue(has(run(data), "warn", "differ by"))

    def test_index_ratio_rejects_non_business_start(self) -> None:
        with self.assertRaises(InputError):
            make("2019-07-06", "2019-07-09", "index_ratio", sofr_index={"2019-07-06": "1", "2019-07-09": "1"})
        with self.assertRaises(InputError):
            make("2019-07-01", "2019-07-09", "index_ratio")

    def test_payment_delay_business_days(self) -> None:
        cal = Cal(make("2019-07-01", "2019-07-09", "plain"))
        self.assertEqual(cal.forward(date(2019, 7, 9), 2), date(2019, 7, 11))
        self.assertEqual(cal.forward(date(2019, 7, 2), 2), date(2019, 7, 5))
        self.assertEqual(cal.forward(date(2019, 7, 9), 0), date(2019, 7, 9))
        data = case_data("2019-07-01", "2019-07-09", "payment_delay", payment_delay_days=2, stated=stated(payment_date="2019-07-11"))
        self.assertEqual(errors(run(data)), 0)
        data["stated"]["payment_date"] = "2019-07-12"
        self.assertTrue(has(run(data), "error", "stated payment_date 2019-07-12 but expected 2019-07-11"))

    def test_swap_net_act360_vs_30360(self) -> None:
        swap = {"fixed_rate": "2.5", "fixed_day_count": "ACT/360", "fixed_start": "2019-01-31", "fixed_end": "2019-03-31", "payer": "fixed"}
        data = case_data("2019-07-01", "2019-07-09", "plain", swap=swap, stated=stated(fixed_amount="40972.22", net_settlement="35332.15"))
        self.assertEqual(errors(run(data)), 0)
        data["swap"]["fixed_day_count"] = "30/360"
        found = run(data)
        self.assertTrue(has(found, "error", "stated fixed_amount 40972.22 but expected 41666.67"))
        self.assertTrue(has(found, "warn", "stated fixed_amount is the ACT/360 value"))
        data["stated"] = stated(net_settlement="36026.60")
        self.assertEqual(errors(run(data)), 0)
        data["swap"]["payer"] = "floating"
        self.assertTrue(has(run(data), "error", "stated net_settlement 36026.60 but expected -36026.60"))

    def test_missing_rate_exit_2(self) -> None:
        data = case_data("2019-07-01", "2019-07-09", "plain")
        del data["sofr"]["2019-07-03"]
        with self.assertRaises(InputError):
            run(data)
        code, out, err = cli([sample("bad_missing.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("SOFR rate missing for 2026-11-20", err)
        self.assertEqual(cli(["--bogus"])[2], "error: expected [--json] FILE..." + chr(10))
        self.assertEqual(cli([])[0], 2)

    def test_cli_clean_sample_exit_0(self) -> None:
        names = ["ok_delay_swap.json", "ok_lookback.json", "ok_index.json"]
        code, out, err = cli([sample(n) for n in names])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("files: 3, errors: 0, warnings: 0", out)

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = cli([sample("bad_convention.json"), sample("bad_index.json")])
        self.assertEqual((code, err), (1, ""))
        for part in ("lookback_no_shift with final_only", "stated payment_date", "is the 30/360 value", "index 2026-11-18 to 2026-11-25"):
            self.assertIn(part, out)
        self.assertIn("files: 2, errors: 7, warnings: 2", out)


if __name__ == "__main__":
    unittest.main()
