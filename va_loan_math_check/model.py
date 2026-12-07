from datetime import date
from decimal import Decimal
from typing import Dict, List, NamedTuple, Optional, Tuple

MAX_FILE_BYTES = 200000
MAX_LOANS = 100
TYPES = (
    "purchase", "construction", "cash_out_refi", "irrrl", "assumption",
    "vendee", "manufactured_home", "nadl_purchase", "nadl_irrrl", "direct_3711",
)
OBLIGORS = ("active_duty_veteran", "reservist", "other")
USES = ("initial", "subsequent")
EXEMPTIONS = ("none", "compensation", "dic_surviving_spouse", "pre_discharge_rating", "purple_heart")
FEE_TABLES = ("current", "hr9237")
STATED_KEYS = (
    "fee_pct", "fee", "note_amount", "guaranty", "remaining_entitlement", "required_down_payment", "residual_guideline",
)
TIER_TYPES = ("purchase", "construction")
D = Decimal
ZERO = D(0)
TOLERANCE = D("0.01")
PCT_TOLERANCE = D("0.005")
HR_START = date(2026, 10, 1)
HR_LABEL = "H.R. 9237 as passed by the House, not law; a Senate substitute is reported to delete these rows"
HR_NOTE = "H.R. 9237 (passed House 2026-11-11) would change this row; not law"


class InputError(Exception):
    pass


class Tables(NamedTuple):
    cll: Dict[int, Decimal]
    basis: int


class Residual(NamedTuple):
    state: str
    family: int
    military: bool
    reduction: Decimal
    income: Optional[Decimal]
    dti: Optional[Decimal]
    tax_free: bool


class Loan(NamedTuple):
    id: str
    closing: date
    type: str
    obligor: str
    use: str
    exemption: str
    evidence: Optional[date]
    fee_financed: bool
    price: Optional[Decimal]
    value: Optional[Decimal]
    down: Optional[Decimal]
    amount: Decimal
    flat: Optional[Decimal]
    used: Optional[Decimal]
    stated: Dict[str, Decimal]
    residual: Optional[Residual]


class Document(NamedTuple):
    tables: Tables
    loans: List[Loan]


class Finding(NamedTuple):
    file: str
    loan: str
    check: str
    severity: str
    message: str


class LoanResult(NamedTuple):
    findings: List[Finding]
    figures: List[Tuple[str, str]]
