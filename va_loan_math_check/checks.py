from decimal import Decimal
from typing import List, Optional, Tuple

from .calc import (
    CAP_144, HUNDRED, cll_formula, down_payments, down_tier, exemption_applies, fee_row, guaranty,
    money, remaining_entitlement,
)
from .model import (
    HR_LABEL, HR_NOTE, HR_START, PCT_TOLERANCE, TIER_TYPES, TOLERANCE, ZERO,
    Finding, Loan, LoanResult, Tables,
)
from .residual import guideline, region_of, supervisor_notes


class Sink:
    def __init__(self, path: str, loan: Loan) -> None:
        self.path = path
        self.loan = loan
        self.findings: List[Finding] = []
        self.figures: List[Tuple[str, str]] = []

    def add(self, check: str, severity: str, message: str) -> None:
        self.findings.append(Finding(self.path, self.loan.id, check, severity, message))

    def fig(self, name: str, value: Decimal) -> None:
        self.figures.append((name, money(value)))


def near(left: Optional[Decimal], right: Decimal, tolerance: Decimal = TOLERANCE) -> bool:
    return left is not None and abs(left - right) <= tolerance


def fee_checks(out: Sink, table: str) -> None:
    loan = out.loan
    base = loan.amount
    tier = down_tier(loan.price, loan.down) if loan.price is not None and loan.down is not None else None
    row = fee_row(loan, tier, table)
    if table == "hr9237":
        out.add("funding-fee", "info", "fee table hr9237: " + HR_LABEL)
    elif loan.closing >= HR_START and loan.type in ("irrrl", "assumption"):
        out.add("funding-fee", "info", HR_NOTE)
    if row is None:
        out.add("funding-fee", "error", "no fee row for obligor %s on loan type %s" % (loan.obligor, loan.type))
        return
    exempt, why = exemption_applies(loan)
    if loan.exemption == "purple_heart" and not exempt:
        out.add("funding-fee", "info", "exemption not applied: " + why)
    rate = ZERO if exempt else row[0]
    fee = base * rate / HUNDRED
    note = base + fee if loan.fee_financed else base
    out.fig("fee_pct", rate)
    out.fig("fee", fee)
    out.fig("note_amount", note)
    stated = loan.stated
    later = rate * (base + fee) / HUNDRED
    other_rate: Optional[Decimal] = None
    if loan.price is not None and loan.down is not None and not exempt:
        other_tier = down_tier(base, loan.down)
        other_row = fee_row(loan, other_tier, table)
        if other_tier != tier and other_row is not None:
            other_rate = other_row[0]
    hints: List[str] = []
    if fee > ZERO and near(stated.get("fee"), later):
        hints.append("fee computed on a loan that already includes the financed fee")
    if other_rate is not None and (
        near(stated.get("fee_pct"), other_rate, PCT_TOLERANCE) or near(stated.get("fee"), base * other_rate / HUNDRED)
    ):
        hints.append("down payment measured against the loan, not the price")
    tail = "".join("; " + h for h in hints)
    if "fee_pct" in stated and not near(stated["fee_pct"], rate, PCT_TOLERANCE):
        out.add("funding-fee", "error", "stated fee_pct %s differs from expected %s (%s)%s" % (money(stated["fee_pct"]), money(rate), row[1], tail))
    if "fee" in stated and not near(stated["fee"], fee):
        out.add("funding-fee", "error", "stated fee %s differs from expected %s (%s%% of %s)%s" % (money(stated["fee"]), money(fee), money(rate), money(base), tail))
    if "note_amount" in stated and not near(stated["note_amount"], note):
        out.add("funding-fee", "error", "stated note_amount %s differs from expected %s" % (money(stated["note_amount"]), money(note)))
    if loan.flat is not None and loan.type not in ("irrrl", "nadl_irrrl"):
        financed = fee if loan.fee_financed else ZERO
        cap = (base + financed) / HUNDRED
        if loan.flat > cap:
            out.add("funding-fee", "error", "lender_flat_charge %s exceeds 1%% of the loan plus financed fee, %s; this base includes the financed fee, the funding-fee base does not" % (money(loan.flat), money(cap)))


def guaranty_checks(out: Sink, tables: Tables) -> Optional[Decimal]:
    loan = out.loan
    if loan.used is None:
        return None
    cll = tables.cll[loan.closing.year]
    if tables.basis != 1:
        out.add("guaranty", "error", "tables.cll_unit_basis is %d; the circular requires the one-unit limit (basis 1)" % tables.basis)
    left = remaining_entitlement(loan.amount, loan.used, cll)
    cover = guaranty(loan.type, loan.amount, loan.used, cll)
    out.fig("guaranty", cover)
    out.fig("remaining_entitlement", left)
    alt_left, alt_cover = cll_formula(loan.amount, loan.used, cll)
    branch = ""
    if loan.amount <= CAP_144:
        branch = "; the stated value matches 25 percent of the county limit minus entitlement used, which applies only above $144,000 (at $144,000 or less the entitlement is $36,000 minus the amount used)"
    detail = "(loan %s, entitlement used %s, one-unit limit %s for %d)" % (money(loan.amount), money(loan.used), money(cll), loan.closing.year)
    stated = loan.stated
    if "guaranty" in stated and not near(stated["guaranty"], cover):
        extra = branch if near(stated["guaranty"], alt_cover) else ""
        out.add("guaranty", "error", "stated guaranty %s differs from expected %s %s%s" % (money(stated["guaranty"]), money(cover), detail, extra))
    if "remaining_entitlement" in stated and not near(stated["remaining_entitlement"], left):
        extra = branch if near(stated["remaining_entitlement"], alt_left) else ""
        out.add("guaranty", "error", "stated remaining_entitlement %s differs from expected %s %s%s" % (money(stated["remaining_entitlement"]), money(left), detail, extra))
    return left


def down_payment_checks(out: Sink, left: Optional[Decimal]) -> None:
    loan = out.loan
    if left is None or loan.type not in TIER_TYPES or loan.price is None or loan.value is None or loan.used is None:
        return
    full = loan.used == ZERO and loan.amount > CAP_144
    reading_a, reading_b, cash = down_payments(loan.price, loan.value, left, full)
    out.fig("down_payment_a", reading_a + cash)
    out.fig("down_payment_b", reading_b + cash)
    note = "full entitlement above $144,000: the guaranty is 25 percent of the loan, so no entitlement shortfall; " if full else ""
    out.add("down-payment", "info", "%s(a) 25%% of the shortfall: %s; (b) entitlement plus down payment cover 25%% of the loan: %s; cash for price above reasonable value: %s; secondary-market convention, not a VA requirement" % (note, money(reading_a), money(reading_b), money(cash)))
    given = loan.stated.get("required_down_payment")
    if given is not None and not (near(given, reading_a + cash) or near(given, reading_b + cash)):
        out.add("down-payment", "error", "stated required_down_payment %s matches neither reading, %s and %s" % (money(given), money(reading_a + cash), money(reading_b + cash)))


def residual_checks(out: Sink) -> None:
    res = out.loan.residual
    if res is None:
        return
    figure, label, notes = guideline(res, out.loan.amount)
    given = out.loan.stated.get("residual_guideline")
    for severity, message in notes:
        out.add("residual-income", severity, message)
    if figure is None:
        if given is not None and region_of(res.state) is None:
            out.add("residual-income", "error", "stated residual_guideline %s cannot be checked: no region for state %s" % (money(given), res.state))
        return
    out.fig("residual_guideline", figure)
    if given is not None and not near(given, figure):
        out.add("residual-income", "error", "stated residual_guideline %s differs from expected %s (%s)" % (money(given), money(figure), label))
    for severity, message in supervisor_notes(res, figure):
        out.add("residual-income", severity, message)


def check_loan(path: str, tables: Tables, loan: Loan, table: str) -> LoanResult:
    out = Sink(path, loan)
    fee_checks(out, table)
    left = guaranty_checks(out, tables)
    down_payment_checks(out, left)
    residual_checks(out)
    return LoanResult(out.findings, out.figures)
