import unittest
from typing import Any

from tests.test_va_loan_math_check import check, fig, of, payload, plain, run, sample
from va_loan_math_check.load import parse_document
from va_loan_math_check.model import InputError, LoanResult


def res(base: str = "150000", **kw: Any) -> LoanResult:
    values = {"state": "TX", "family_size": 4}
    values.update(kw)
    return check(plain("cash_out_refi", base, **values))


def bad(**kw: Any) -> str:
    values = {"state": "TX", "family_size": 4}
    values.update(kw)
    try:
        parse_document(payload([plain("cash_out_refi", "150000", **values)]))
    except InputError as problem:
        return str(problem)
    return ""


class GuidelineTests(unittest.TestCase):
    def test_south_family_4_high_band(self) -> None:
        self.assertEqual(fig(res(), "residual_guideline"), "1003.00")

    def test_south_family_4_low_band(self) -> None:
        self.assertEqual(fig(res("79999"), "residual_guideline"), "868.00")

    def test_amount_in_the_gap_warns_without_a_figure(self) -> None:
        result = res("79999.50")
        self.assertEqual(len(of(result, "residual-income", "warning")), 1)
        self.assertNotIn("residual_guideline", dict(result.figures))

    def test_west_family_7(self) -> None:
        self.assertEqual(fig(res("200000", state="WA", family_size=7), "residual_guideline"), "1318.00")

    def test_family_8_warns_and_uses_seven(self) -> None:
        result = res("200000", state="WA", family_size=8)
        self.assertEqual(fig(result, "residual_guideline"), "1318.00")
        self.assertEqual(len(of(result, "residual-income", "warning")), 1)

    def test_northeast_family_2_low_band(self) -> None:
        self.assertEqual(fig(res("70000", state="NY", family_size=2), "residual_guideline"), "654.00")


class MilitaryTests(unittest.TestCase):
    def test_five_percent_reduction(self) -> None:
        self.assertEqual(fig(res(military_nearby_base=True), "residual_guideline"), "952.85")

    def test_reduction_below_five_is_error(self) -> None:
        result = res(military_nearby_base=True, military_reduction_pct="4")
        self.assertEqual(len(of(result, "residual-income", "error")), 1)
        self.assertEqual(fig(result, "residual_guideline"), "962.88")


class TerritoryTests(unittest.TestCase):
    def test_territory_warns(self) -> None:
        result = res(state="GU")
        self.assertEqual((len(of(result, "residual-income", "warning")), of(result, "residual-income", "error")), (1, []))

    def test_territory_with_stated_guideline_is_error(self) -> None:
        result = res(state="GU", stated={"residual_guideline": "900"})
        self.assertEqual(len(of(result, "residual-income", "error")), 1)


class StatedTests(unittest.TestCase):
    def test_stated_mismatch_is_error(self) -> None:
        self.assertEqual(len(of(res(stated={"residual_guideline": "868"}), "residual-income", "error")), 1)

    def test_stated_match_passes(self) -> None:
        self.assertEqual(of(res(stated={"residual_guideline": "1003.00"}), "residual-income", "error"), [])


class SupervisorTests(unittest.TestCase):
    def test_dti_42_at_120_percent_needs_no_justification(self) -> None:
        self.assertEqual(of(res(residual_income="1203.60", dti_pct="42"), "residual-income", "info"), [])

    def test_dti_42_just_under_120_percent_gets_info(self) -> None:
        found = of(res(residual_income="1203.59", dti_pct="42"), "residual-income", "info")
        self.assertEqual(len(found), 1)
        self.assertIn("approval needs supervisor justification", found[0].message)

    def test_residual_below_guideline_gets_info(self) -> None:
        self.assertEqual(len(of(res(residual_income="1000"), "residual-income", "info")), 1)

    def test_tax_free_income_excuses_high_dti(self) -> None:
        result = res(residual_income="1100", dti_pct="45", dti_excess_due_to_tax_free_income=True)
        self.assertEqual(of(result, "residual-income", "info"), [])

    def test_dti_41_is_not_above_41(self) -> None:
        self.assertEqual(of(res(residual_income="1100", dti_pct="41"), "residual-income", "info"), [])


class InputTests(unittest.TestCase):
    def test_residual_keys_need_state(self) -> None:
        loan = plain("cash_out_refi", "150000", family_size=4)
        self.assertEqual(run(payload([loan]))[0], 2)

    def test_dti_needs_residual_income(self) -> None:
        self.assertIn("dti_pct needs residual_income", bad(dti_pct="40"))

    def test_stated_guideline_needs_state(self) -> None:
        loan = plain("cash_out_refi", "150000", stated={"residual_guideline": "1003"})
        self.assertEqual(run(payload([loan]))[0], 2)

    def test_state_must_be_upper_case_code(self) -> None:
        self.assertIn("state must be a two-letter", bad(state="tx"))

    def test_loan_without_residual_block_has_no_guideline(self) -> None:
        self.assertNotIn("residual_guideline", dict(check(plain("cash_out_refi", "150000")).figures))

    def test_valid_residual_sample_exits_0(self) -> None:
        code, out, err = run(sample("valid_residual.json"))
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("files: 1, loans: 4, errors: 0, warnings: 0" + chr(10)))

    def test_fail_residual_sample_exits_1(self) -> None:
        code, out, err = run(sample("fail_residual.json"))
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.endswith("files: 1, loans: 5, errors: 3, warnings: 3" + chr(10)))


if __name__ == "__main__":
    unittest.main()
