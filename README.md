# va-loan-math-check

Recheck VA funding fee, entitlement, down payment and residual-income numbers before they reach a borrower or a loan file.

[![Checks](https://github.com/bde-labs/va-loan-math-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/va-loan-math-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

An offline engineering demo that rechecks four pieces of VA home-loan math on made-up loans: the VA funding fee, the guaranty and remaining entitlement, the down payment lenders usually ask for, and the residual-income guideline. It reads JSON files and writes nothing.

**This is a demo on made-up data. It is not legal or financial advice. It is not a VA eligibility, entitlement-restoration, underwriting or pricing decision.** The down-payment figures are secondary-market lender conventions, not VA rules. The H.R. 9237 fee table is House-passed text, not law, unless it is enacted. County loan limits are the caller's input; nothing is downloaded.

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/va-loan-math-check va-loan-math-check FILE.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/va-loan-math-check
va-loan-math-check FILE.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/va-loan-math-check.git && cd va-loan-math-check
python3 -B -m va_loan_math_check samples/valid.json
bash check
```

Output of `python3 -B -m va_loan_math_check samples/fail.json` (exit code 1):

```text
samples/fail.json:F-1 funding-fee error: stated fee 2856.00 differs from expected 4093.60 (2.15% of 190400.00); down payment measured against the loan, not the price
samples/fail.json:F-2 funding-fee error: stated fee 2892.75 differs from expected 2850.00 (1.50% of 190000.00); fee computed on a loan that already includes the financed fee
samples/fail.json:F-3 funding-fee error: stated note_amount 180000.00 differs from expected 182250.00
samples/fail.json:F-4 funding-fee error: lender_flat_charge 1950.00 exceeds 1% of the loan plus financed fee, 1928.50; this base includes the financed fee, the funding-fee base does not
samples/fail.json:F-5 guaranty error: stated guaranty 36000.00 differs from expected 6000.00 (loan 120000.00, entitlement used 30000.00, one-unit limit 832750.00 for 2026); the stated value matches 25 percent of the county limit minus entitlement used, which applies only above $144,000 (at $144,000 or less the entitlement is $36,000 minus the amount used)
samples/fail.json:F-5 guaranty error: stated remaining_entitlement 178187.50 differs from expected 6000.00 (loan 120000.00, entitlement used 30000.00, one-unit limit 832750.00 for 2026); the stated value matches 25 percent of the county limit minus entitlement used, which applies only above $144,000 (at $144,000 or less the entitlement is $36,000 minus the amount used)
samples/fail.json:F-6 down-payment info: (a) 25% of the shortfall: 16812.50; (b) entitlement plus down payment cover 25% of the loan: 13450.00; cash for price above reasonable value: 0.00; secondary-market convention, not a VA requirement
samples/fail.json:F-6 down-payment error: stated required_down_payment 15000.00 matches neither reading, 16812.50 and 13450.00
samples/fail.json:F-7 funding-fee error: no fee row for obligor other on loan type purchase
samples/fail.json:F-1 summary: fee_pct=2.15 fee=4093.60 note_amount=190400.00
...
files: 1, loans: 7, errors: 8, warnings: 0
```

## Run it

```
python3 -B -m va_loan_math_check [--json] [--fee-table current|hr9237] FILE...
bash check
```

Each file is UTF-8 JSON, at most 200,000 bytes: `{"tables": {...}, "loans": [...]}` with 1 to 100 loans. All amounts are decimal strings; money is computed with `decimal.Decimal`. Output is one line per finding, `<file>:<loan> <check-id> <severity>: <message>`, then one `summary` line per loan, then a totals line. Exit 1 if any `error`, else 0; exit 2 with one `error:` line on stderr for invalid input.

Check ids: `funding-fee`, `guaranty`, `down-payment`, `residual-income`.

## What it checks

- **funding-fee** (38 U.S.C. 3729(b)(2), (c)): the table row by closing date, loan type, first or later use, obligor and down-payment tier. The tier is the down payment divided by the purchase price: below 5.00% is 0-down, 5.00% to below 10.00% is 5-down, 10.00% and up is 10-down. The fee is the rate times the loan before any financed fee is added. Exemptions give a fee of 0; a Purple Heart exemption applies only to an active duty obligor whose evidence is dated on or before closing. A lender flat charge is capped at 1% of the loan plus the financed fee (a different base on purpose).
- **guaranty** (38 U.S.C. 3703(a)(1), VA Circular 26-25-10): tier caps, then available entitlement. Loans of $144,000 or less use $36,000 minus entitlement used. Above $144,000 a veteran with full entitlement gets 25% of the loan; one with entitlement used gets 25% of the one-unit county limit for the closing year minus entitlement used. An IRRRL over $144,000 gets 25% regardless of entitlement.
- **down-payment**: with E the remaining entitlement and V the lower of price and reasonable value, reading (a) is 0.25 x (V - 4E) and reading (b) is (0.25 x V - E) / 1.25, both floored at 0, plus any price above reasonable value as cash. Both readings are always printed and the tool never picks one.
- **residual-income** (38 CFR 36.4340(c), (e)): an optional block (`state`, `family_size`, `military_nearby_base`, `military_reduction_pct` default 5, `residual_income`, `dti_pct`, `dti_excess_due_to_tax_free_income`, and `stated.residual_guideline`). The guideline comes from the regional tables (Northeast, Midwest, South, West; the state picks the region), the loan band (79,999 and below, or 80,000 and above) and the family size, plus $75 or $80 for each member over five up to seven. A military reduction of at least 5 percent applies when the borrower is near a base; less than 5 is an `error`. A `warning` is printed for a loan amount between 79,999 and 80,000 (no figure is computed), for a family above seven (the seven-member figure is used) and for a state or territory in no region (an `error` too if a guideline is stated). An `info` says approval needs supervisor justification when residual income is below the guideline, or when DTI is above 41 unless the excess is from tax-free income or residual income is at least 1.20 times the guideline.

## Fee table (38 U.S.C. 3729(b)(2), percent of the loan)

| Row | Before 2020-01-01 | 2020-01-01 to 2023-04-06 | 2023-04-07 to 2034-06-08 | From 2034-06-09 |
|---|---|---|---|---|
| Initial, 0-down (also cash-out refinance) | 2.15 (reservist 2.40) | 2.30 | 2.15 | 1.40 |
| Subsequent, 0-down (also cash-out refinance) | 3.30 | 3.60 | 3.30 | 1.25 |
| 5-down purchase or construction | 1.50 (reservist 1.75) | 1.65 | 1.50 | 0.75 |
| 10-down purchase or construction | 1.25 (reservist 1.50) | 1.40 | 1.25 | 0.50 |

Rows with one rate on every date: IRRRL 0.50, direct loan 1.00, manufactured home 1.00, Native American purchase 1.25, Native American IRRRL 0.50, assumption 0.50 (any obligor), vendee 2.25 (any obligor). An obligor of `other` has no row except for assumptions and vendee loans.

`--fee-table hr9237` replaces the IRRRL row with 1.42 and the assumption row with 1.0 for closings on or after 2026-10-01, and labels every loan "H.R. 9237 as passed by the House, not law; a Senate substitute is reported to delete these rows". On 2026-12-01 Congress.gov showed the bill as passed by the House on 2026-11-11 and received in the Senate on 2026-11-18.

## Limits

- No fee rounding rule was found, so the fee is the exact product and stated figures are compared with a $0.01 tolerance.
- The IRRRL fee base is the VA Form 26-8923 loan amount; this tool takes `base_loan_amount` as given.
- VA's consumer page describes the down payment as a share of the loan amount; the statute measures it against the purchase price, and this tool follows the statute.
- The residual-income tables are read from 38 CFR 36.4340(e) as of the 2026-11-24 eCFR text; the handbook's family-of-eight example was not seen in a primary source, so that case is a `warning`. The tool takes residual income and DTI as inputs and does not compute them from income and debts.
- Out of scope: the IRRRL worksheet and recoupment, entitlement restoration, county-limit lookup, FHA and conventional mortgage insurance, and Regulation Z tests.

## Sources

38 CFR 36.4340: https://www.ecfr.gov/current/title-38/chapter-I/part-36/subpart-B/section-36.4340 . 38 U.S.C. 3729 and 3703: https://www.law.cornell.edu/uscode/text/38/3729 and https://www.law.cornell.edu/uscode/text/38/3703 . VA funding fee page: https://www.va.gov/housing-assistance/home-loans/funding-fee-and-closing-costs/ . VA lender training, borrower fees and charges: https://www.benefits.va.gov/HOMELOANS/training/lender-webinar/documents/lesson3-borrower-fees-and-charges.pdf . Circular 26-25-10: https://www.benefits.va.gov/HOMELOANS/documents/circulars/26-25-10.pdf . H.R. 9237: https://www.congress.gov/bill/119th-congress/house-bill/9237 .

## Contributing

Bug reports, false positives and new sample files are welcome. Open an issue at
https://github.com/bde-labs/va-loan-math-check/issues or start a thread at
https://github.com/bde-labs/va-loan-math-check/discussions. Run `bash check` before you send a pull request.
