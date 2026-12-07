import io
import json
import os
import unittest
from typing import Any, Dict, List, Optional, Tuple

from va_loan_math_check.checks import check_loan
from va_loan_math_check.cli import main
from va_loan_math_check.load import parse_document
from va_loan_math_check.model import Finding, LoanResult

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")
NL = chr(10)
TABLES: Dict[str, Any] = {"cll_one_unit": {"2026": "832750", "2027": "855400"}, "cll_unit_basis": 1}


def buy(**kw: Any) -> Dict[str, Any]:
    loan: Dict[str, Any] = {
        "id": "L-1", "closing_date": "2026-06-01", "type": "purchase", "obligor": "active_duty_veteran", "use": "initial",
        "purchase_price": "200000", "reasonable_value": "200000", "down_payment": "10000", "base_loan_amount": "190000",
        "fee_financed": False, "exemption": "none",
    }
    loan.update(kw)
    return loan


def plain(kind: str, base: str, **kw: Any) -> Dict[str, Any]:
    loan: Dict[str, Any] = {
        "id": "L-1", "closing_date": "2026-06-01", "type": kind, "obligor": "active_duty_veteran", "use": "initial",
        "base_loan_amount": base,
    }
    loan.update(kw)
    return loan


def payload(loans: List[Dict[str, Any]], tables: Optional[Dict[str, Any]] = None) -> bytes:
    return json.dumps({"tables": tables or TABLES, "loans": loans}).encode("utf-8")


def check(loan: Dict[str, Any], table: str = "current", tables: Optional[Dict[str, Any]] = None) -> LoanResult:
    document = parse_document(payload([loan], tables))
    return check_loan("t.json", document.tables, document.loans[0], table)


def fig(result: LoanResult, name: str) -> str:
    return dict(result.figures)[name]


def of(result: LoanResult, check_id: str, severity: str) -> List[Finding]:
    return [f for f in result.findings if f.check == check_id and f.severity == severity]


def guar(base: str, **kw: Any) -> str:
    return fig(check(plain("cash_out_refi", base, entitlement_used_unrestored="0", **kw)), "guaranty")


def run(data: bytes, *flags: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(list(flags) + ["t.json"], out, err, lambda path: data)
    return code, out.getvalue(), err.getvalue()


def sample(name: str) -> bytes:
    with open(os.path.join(SAMPLES, name), "rb") as handle:
        return handle.read()


class FeeTierTests(unittest.TestCase):
    def test_tier_measured_against_price(self) -> None:
        result = check(buy(down_payment="9600", base_loan_amount="190400", stated={"fee": "2856.00"}))
        self.assertEqual((fig(result, "fee_pct"), fig(result, "fee")), ("2.15", "4093.60"))
        found = of(result, "funding-fee", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("down payment measured against the loan, not the price", found[0].message)

    def test_fee_base_excludes_financed_fee(self) -> None:
        result = check(buy(fee_financed=True, stated={"fee": "2892.75"}))
        self.assertEqual((fig(result, "fee"), fig(result, "note_amount")), ("2850.00", "192850.00"))
        found = of(result, "funding-fee", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("fee computed on a loan that already includes the financed fee", found[0].message)

    def test_ten_down_tier(self) -> None:
        result = check(buy(down_payment="20000", base_loan_amount="180000"))
        self.assertEqual((fig(result, "fee_pct"), fig(result, "fee")), ("1.25", "2250.00"))

    def test_just_under_ten_down_is_five_down(self) -> None:
        result = check(buy(down_payment="19999", base_loan_amount="180001"))
        self.assertEqual((fig(result, "fee_pct"), fig(result, "fee")), ("1.50", "2700.015"))

class FeeDateTests(unittest.TestCase):
    def test_subsequent_before_2034_step(self) -> None:
        loan = buy(closing_date="2034-06-08", use="subsequent", purchase_price="300000", down_payment="0", base_loan_amount="300000")
        self.assertEqual(fig(check(loan), "fee"), "9900.00")

    def test_subsequent_on_2034_step(self) -> None:
        loan = buy(closing_date="2034-06-09", use="subsequent", purchase_price="300000", down_payment="0", base_loan_amount="300000")
        self.assertEqual(fig(check(loan), "fee"), "3750.00")

    def test_initial_before_2023_step(self) -> None:
        loan = buy(closing_date="2023-04-06", purchase_price="300000", down_payment="0", base_loan_amount="300000")
        self.assertEqual((fig(check(loan), "fee_pct"), fig(check(loan), "fee")), ("2.30", "6900.00"))

    def test_initial_on_2023_step(self) -> None:
        loan = buy(closing_date="2023-04-07", purchase_price="300000", down_payment="0", base_loan_amount="300000")
        self.assertEqual(fig(check(loan), "fee"), "6450.00")

    def test_reservist_before_2020(self) -> None:
        loan = buy(closing_date="2019-12-31", obligor="reservist", purchase_price="300000", down_payment="0", base_loan_amount="300000")
        self.assertEqual((fig(check(loan), "fee_pct"), fig(check(loan), "fee")), ("2.40", "7200.00"))


class OtherRowTests(unittest.TestCase):
    def test_cash_out_initial(self) -> None:
        self.assertEqual(fig(check(plain("cash_out_refi", "250000")), "fee"), "5375.00")

    def test_cash_out_subsequent(self) -> None:
        self.assertEqual(fig(check(plain("cash_out_refi", "250000", use="subsequent")), "fee"), "8250.00")

    def test_irrrl_current_table_with_info(self) -> None:
        result = check(plain("irrrl", "200000", closing_date="2026-11-02"))
        self.assertEqual(fig(result, "fee"), "1000.00")
        found = of(result, "funding-fee", "info")
        self.assertEqual(len(found), 1)
        self.assertIn("would change this row; not law", found[0].message)

    def test_irrrl_hr9237_table(self) -> None:
        result = check(plain("irrrl", "200000", closing_date="2026-11-02"), "hr9237")
        self.assertEqual(fig(result, "fee"), "2840.00")
        self.assertIn("a Senate substitute is reported to delete these rows", of(result, "funding-fee", "info")[0].message)

    def test_assumption_by_other_obligor(self) -> None:
        loan = {"id": "L-1", "closing_date": "2026-11-02", "type": "assumption", "obligor": "other", "use": "initial", "unpaid_balance": "180000"}
        self.assertEqual(fig(check(loan), "fee"), "900.00")
        self.assertEqual(fig(check(loan, "hr9237"), "fee"), "1800.00")

    def test_vendee(self) -> None:
        self.assertEqual(fig(check(plain("vendee", "150000", obligor="other")), "fee"), "3375.00")

    def test_manufactured_home(self) -> None:
        self.assertEqual(fig(check(plain("manufactured_home", "80000")), "fee"), "800.00")

    def test_nadl_purchase(self) -> None:
        self.assertEqual(fig(check(plain("nadl_purchase", "100000")), "fee"), "1250.00")

    def test_other_obligor_has_no_purchase_row(self) -> None:
        result = check(buy(obligor="other"))
        self.assertEqual(len(of(result, "funding-fee", "error")), 1)
        self.assertEqual(result.figures, [])


class ExemptionTests(unittest.TestCase):
    def test_compensation_exempt(self) -> None:
        self.assertEqual(fig(check(buy(exemption="compensation")), "fee"), "0.00")

    def test_purple_heart_day_before(self) -> None:
        loan = buy(exemption="purple_heart", purple_heart_evidence_date="2026-05-31")
        self.assertEqual(fig(check(loan), "fee"), "0.00")

    def test_purple_heart_day_after_pays_full_fee(self) -> None:
        result = check(buy(exemption="purple_heart", purple_heart_evidence_date="2026-06-02"))
        self.assertEqual(fig(result, "fee"), "2850.00")
        self.assertEqual(len(of(result, "funding-fee", "info")), 1)

    def test_purple_heart_reservist_pays_full_fee(self) -> None:
        loan = buy(obligor="reservist", exemption="purple_heart", purple_heart_evidence_date="2026-05-31")
        self.assertEqual(fig(check(loan), "fee"), "2850.00")


class FlatChargeTests(unittest.TestCase):
    def test_flat_charge_at_cap_passes(self) -> None:
        self.assertEqual(of(check(buy(fee_financed=True, lender_flat_charge="1928.50")), "funding-fee", "error"), [])

    def test_flat_charge_over_cap_is_error(self) -> None:
        found = of(check(buy(fee_financed=True, lender_flat_charge="1950.00")), "funding-fee", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("1928.50", found[0].message)


class GuarantyTierTests(unittest.TestCase):
    def test_guaranty_40000(self) -> None:
        self.assertEqual(guar("40000"), "20000.00")

    def test_guaranty_50000(self) -> None:
        self.assertEqual(guar("50000"), "22500.00")

    def test_guaranty_80000(self) -> None:
        self.assertEqual(guar("80000"), "32000.00")

    def test_guaranty_100000(self) -> None:
        self.assertEqual(guar("100000"), "36000.00")

    def test_guaranty_144000(self) -> None:
        self.assertEqual(guar("144000"), "36000.00")

    def test_guaranty_just_over_144000(self) -> None:
        self.assertEqual(guar("144000.01"), "36000.0025")

    def test_guaranty_500000(self) -> None:
        self.assertEqual(guar("500000"), "125000.00")


class PartialEntitlementTests(unittest.TestCase):
    def test_used_30000_on_120000(self) -> None:
        result = check(plain("cash_out_refi", "120000", entitlement_used_unrestored="30000"))
        self.assertEqual((fig(result, "guaranty"), fig(result, "remaining_entitlement")), ("6000.00", "6000.00"))

    def test_stated_value_names_144000_branch(self) -> None:
        result = check(plain("cash_out_refi", "120000", entitlement_used_unrestored="30000", stated={"guaranty": "36000"}))
        found = of(result, "guaranty", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("$144,000", found[0].message)

    def test_used_75000_in_2026(self) -> None:
        result = check(plain("cash_out_refi", "500000", entitlement_used_unrestored="75000"))
        self.assertEqual((fig(result, "remaining_entitlement"), fig(result, "guaranty")), ("133187.50", "125000.00"))

    def test_same_loan_in_2027(self) -> None:
        result = check(plain("cash_out_refi", "500000", entitlement_used_unrestored="75000", closing_date="2027-01-04"))
        self.assertEqual(fig(result, "remaining_entitlement"), "138850.00")

    def test_irrrl_over_144000_ignores_entitlement(self) -> None:
        result = check(plain("irrrl", "300000", entitlement_used_unrestored="200000"))
        self.assertEqual(fig(result, "guaranty"), "75000.00")

    def test_unit_basis_two_is_error(self) -> None:
        tables = {"cll_one_unit": {"2026": "832750"}, "cll_unit_basis": 2}
        result = check(plain("cash_out_refi", "500000", entitlement_used_unrestored="0"), tables=tables)
        self.assertEqual(len(of(result, "guaranty", "error")), 1)


class DownPaymentTests(unittest.TestCase):
    def two(self, **kw: Any) -> LoanResult:
        loan = buy(purchase_price="600000", reasonable_value="600000", down_payment="0", base_loan_amount="600000", entitlement_used_unrestored="75000")
        loan.update(kw)
        return check(loan)

    def test_two_readings_are_printed(self) -> None:
        result = self.two()
        self.assertEqual((fig(result, "down_payment_a"), fig(result, "down_payment_b")), ("16812.50", "13450.00"))
        self.assertIn("not a VA requirement", of(result, "down-payment", "info")[0].message)

    def test_stated_matching_one_reading_passes(self) -> None:
        self.assertEqual(of(self.two(stated={"required_down_payment": "13450.00"}), "down-payment", "error"), [])

    def test_stated_matching_neither_is_error(self) -> None:
        self.assertEqual(len(of(self.two(stated={"required_down_payment": "15000.00"}), "down-payment", "error")), 1)

    def test_price_above_value_adds_cash(self) -> None:
        result = self.two(purchase_price="610000", base_loan_amount="610000")
        self.assertEqual((fig(result, "down_payment_a"), fig(result, "down_payment_b")), ("26812.50", "23450.00"))
        self.assertIn("cash for price above reasonable value: 10000.00", of(result, "down-payment", "info")[0].message)

    def test_full_entitlement_needs_no_shortfall_down_payment(self) -> None:
        result = self.two(entitlement_used_unrestored="0")
        self.assertEqual((fig(result, "down_payment_a"), fig(result, "down_payment_b")), ("0.00", "0.00"))


class InputTests(unittest.TestCase):
    def test_valid_sample_exits_0(self) -> None:
        code, out, err = run(sample("valid.json"))
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("files: 1, loans: 7, errors: 0, warnings: 0" + NL))

    def test_fail_sample_exits_1(self) -> None:
        code, out, err = run(sample("fail.json"))
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.endswith("files: 1, loans: 7, errors: 8, warnings: 0" + NL))

    def test_invalid_json_exits_2(self) -> None:
        code, out, err = run(b"{not json")
        self.assertEqual((code, out, err), (2, "", "error: t.json: not valid UTF-8 JSON" + NL))

    def test_missing_closing_date_exits_2(self) -> None:
        loan = buy()
        del loan["closing_date"]
        code, out, err = run(payload([loan]))
        self.assertEqual((code, out, err), (2, "", "error: t.json: loan L-1: missing required key closing_date" + NL))

    def test_unknown_type_exits_2(self) -> None:
        code, out, err = run(payload([buy(type="fha")]))
        self.assertEqual(code, 2)
        self.assertIn("unknown type fha", err)

    def test_missing_cll_year_exits_2(self) -> None:
        code, out, err = run(payload([plain("cash_out_refi", "500000", closing_date="2028-02-01", entitlement_used_unrestored="0")]))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("no tables.cll_one_unit entry for closing year 2028", err)

    def test_negative_amount_exits_2(self) -> None:
        code, out, err = run(payload([buy(down_payment="-1")]))
        self.assertEqual(code, 2)
        self.assertIn("down_payment must not be negative", err)

    def test_unknown_key_exits_2(self) -> None:
        code, out, err = run(payload([buy(nickname="x")]))
        self.assertEqual(code, 2)
        self.assertIn("unknown key nickname", err)

    def test_purple_heart_needs_evidence_date(self) -> None:
        code, out, err = run(payload([buy(exemption="purple_heart")]))
        self.assertEqual(code, 2)
        self.assertIn("purple_heart_evidence_date", err)

    def test_no_files_is_a_usage_error(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        code = main(["--json"], out, err, lambda path: b"")
        self.assertEqual((code, out.getvalue(), err.getvalue()), (2, "", "error: expected [--json] [--fee-table current|hr9237] FILE..." + NL))

    def test_unknown_fee_table_is_a_usage_error(self) -> None:
        code, out, err = run(sample("valid.json"), "--fee-table", "old")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("expected [--json]", err)

    def test_nothing_prints_when_a_later_file_is_invalid(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        files = {"a.json": sample("valid.json"), "b.json": b"[]"}
        code = main(["a.json", "b.json"], out, err, lambda path: files[path])
        self.assertEqual((code, out.getvalue()), (2, ""))
        self.assertTrue(err.getvalue().startswith("error: b.json: "))

    def test_json_output_shape(self) -> None:
        code, out, err = run(sample("valid.json"), "--json", "--fee-table", "hr9237")
        data = json.loads(out)
        self.assertEqual((code, sorted(data)), (0, ["fee_table", "findings", "loans", "summary"]))
        self.assertEqual((data["fee_table"], len(data["loans"])), ("hr9237", 7))


if __name__ == "__main__":
    unittest.main()
