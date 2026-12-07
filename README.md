# sofr-accrual-check

Catch SOFR interest and swap-settlement mistakes (wrong lookback, wrong day count, wrong payment date) in made-up statements.

[![Checks](https://github.com/bde-labs/sofr-accrual-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/sofr-accrual-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/sofr-accrual-check sofr-accrual-check path/to/period.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/sofr-accrual-check
sofr-accrual-check path/to/period.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/sofr-accrual-check.git && cd sofr-accrual-check
python3 -B -m sofr_accrual_check samples/ok_lookback.json
python3 -B -m sofr_accrual_check samples/bad_convention.json
bash check
```

Output of `python3 -B -m sofr_accrual_check samples/bad_convention.json` (exit code 1):

```text
samples/bad_convention.json: compound-arrears info: plain: rate 4.36248 percent over 16 days, interest 9694.39
samples/bad_convention.json: compound-arrears error: stated rate 4.35184 but expected 4.36248 percent
samples/bad_convention.json: compound-arrears error: stated interest 9670.75 but expected 9694.39
samples/bad_convention.json: compound-arrears info: the stated figure is what lookback_no_shift with final_only would give
samples/bad_convention.json: compound-arrears error: stated payment_date 2026-12-03 but expected 2026-12-04 (end + 2 business days)
samples/bad_convention.json: swap-settlement info: fixed 18298.61 (ACT/360), floating 9694.39, net 8604.22 (payer fixed)
samples/bad_convention.json: swap-settlement error: stated fixed_amount 17708.33 but expected 18298.61
samples/bad_convention.json: swap-settlement warn: stated fixed_amount is the 30/360 value
samples/bad_convention.json: swap-settlement error: stated net_settlement 0.00 but expected 8604.22
files: 1, errors: 5, warnings: 1
```

An offline recheck of made-up SOFR-linked interest periods and swap settlements against a synthetic daily SOFR series, a business-day calendar and the figures a statement says are right. It restates the compounding methods described by the New York Fed (SOFR averages and index) and the ARRC's SOFR user's guide: compounded SOFR in arrears, the SOFR Index ratio, payment delay, lookback with and without observation shift, lockout, and net swap settlement. It is a teaching and regression aid on made-up data, not investment advice. ISDA definitions are not public, so day count, payment lag, lockout anchor and rounding are declared inputs and the tool does not assert a market standard. No real trades or counterparties; no network.

## Run

    python3 -B -m sofr_accrual_check [--json] FILE...
    bash check

Exit 0 when no finding is an error, 1 when any is, 2 for bad input or usage (including a needed SOFR rate, index or calendar date that is missing). Each FILE is a JSON object with calendar, sofr, sofr_index, period, swap and stated; see the samples folder. Rates are percent strings, a stated value of null means not stated.

## Checks

1. compound-arrears: plain and payment-delay compounding, prod(1 + SOFR x days / 360) - 1, annualized over the period days; weekends and holidays carry the prior business day's rate and the first and last factors are clipped to the period. Rounding is final_only or daily_cents. A wrong stated rate or interest also names the convention or rounding mode that would reproduce it. The payment date is the end plus the delay in business days.
2. index-ratio: rate = (index at end / index at start - 1) x 360 / days. Each pair of supplied index values is recomputed from the daily rates and must agree within 0.00000001; a warning when the ratio rate and the compounded rate differ by more than 0.00001 percentage points. The start must be a business day.
3. lookback-lockout: lookback without observation shift (rates shifted, weights from the interest period), lookback with observation shift (rates and weights from the shifted period, annualized over observation days), the period-weighted variant (the shifted rate applied to interest-period days) and lockout (the last k business days frozen at the rate k business days before the end).
4. swap-settlement: the floating amount is the period's interest, the fixed amount is notional x fixed rate x year fraction (ACT/360 or 30/360 US), and the net is fixed less floating for a fixed payer (reversed otherwise). A stated fixed amount that equals the other day count gets a warning.
5. check: runs the unit tests and the samples offline.

The tests restate the ARRC's published 2019 example periods as inputs; the sample files are synthetic.

Out of scope: Term SOFR, curve building, discounting and valuation, other overnight rates, futures, revised-rate handling, spreads and floors.

## Contributing

Bug reports, new made-up statements and rule corrections that cite the New York Fed or ARRC documents are welcome.
Open an issue at https://github.com/bde-labs/sofr-accrual-check/issues or start a thread at https://github.com/bde-labs/sofr-accrual-check/discussions.
Run `bash check` before you send a pull request; it must exit 0.
