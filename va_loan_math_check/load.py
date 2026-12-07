import json
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

from .model import (
    D, EXEMPTIONS, MAX_LOANS, OBLIGORS, STATED_KEYS, TIER_TYPES, TYPES, USES, ZERO,
    Document, InputError, Loan, Residual, Tables,
)

AMOUNT_CHARS = "0123456789."
ID_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."
LOAN_KEYS = (
    "id", "closing_date", "type", "obligor", "use", "purchase_price", "reasonable_value", "down_payment",
    "base_loan_amount", "unpaid_balance", "fee_financed", "exemption", "purple_heart_evidence_date",
    "lender_flat_charge", "entitlement_used_unrestored", "stated", "state", "family_size", "military_nearby_base",
    "military_reduction_pct", "residual_income", "dti_pct", "dti_excess_due_to_tax_free_income",
)
RESIDUAL_KEYS = LOAN_KEYS[LOAN_KEYS.index("state"):]
UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def amount(value: Any, label: str) -> Decimal:
    if not isinstance(value, str) or not value:
        raise InputError("%s must be a decimal string such as 1250.00" % label)
    if value.startswith("-"):
        raise InputError("%s must not be negative" % label)
    if any(c not in AMOUNT_CHARS for c in value) or value.count(".") > 1 or len(value) > 18:
        raise InputError("%s must be a decimal string such as 1250.00" % label)
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        raise InputError("%s is not a number" % label)
    return parsed


def positive(value: Any, label: str) -> Decimal:
    parsed = amount(value, label)
    if parsed <= ZERO:
        raise InputError("%s must be above 0" % label)
    return parsed


def need(raw: Dict[str, Any], key: str) -> Any:
    if key not in raw:
        raise InputError("missing required key %s" % key)
    return raw[key]


def choice(value: Any, key: str, allowed: Tuple[str, ...]) -> str:
    if value not in allowed:
        raise InputError("unknown %s %s (use %s)" % (key, value, ", ".join(allowed)))
    return str(value)


def day_of(value: Any, label: str) -> date:
    if not isinstance(value, str) or len(value) != 10:
        raise InputError("%s must be an ISO date such as 2026-06-01" % label)
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise InputError("%s is not a valid date" % label)


def only_keys(raw: Dict[str, Any], allowed: Tuple[str, ...]) -> None:
    for key in raw:
        if key not in allowed:
            raise InputError("unknown key %s" % key)


def parse_tables(raw: Any) -> Tables:
    if not isinstance(raw, dict):
        raise InputError("tables must be an object")
    only_keys(raw, ("cll_one_unit", "cll_unit_basis"))
    limits = need(raw, "cll_one_unit")
    if not isinstance(limits, dict) or not 1 <= len(limits) <= 50:
        raise InputError("tables.cll_one_unit must map 1 to 50 years to limits")
    cll: Dict[int, Decimal] = {}
    for year, value in limits.items():
        if len(year) != 4 or any(c not in "0123456789" for c in year):
            raise InputError("tables.cll_one_unit key %s must be a four-digit year" % year)
        cll[int(year)] = positive(value, "tables.cll_one_unit." + year)
    basis = need(raw, "cll_unit_basis")
    if isinstance(basis, bool) or not isinstance(basis, int) or not 1 <= basis <= 4:
        raise InputError("tables.cll_unit_basis must be a whole number from 1 to 4")
    return Tables(cll, basis)


def flag(raw: Dict[str, Any], key: str) -> bool:
    value = raw.get(key, False)
    if not isinstance(value, bool):
        raise InputError("%s must be true or false" % key)
    return value


def parse_residual(raw: Dict[str, Any]) -> Optional[Residual]:
    if "state" not in raw:
        for key in RESIDUAL_KEYS:
            if key in raw:
                raise InputError("%s needs state" % key)
        return None
    state = raw["state"]
    if not isinstance(state, str) or len(state) != 2 or any(c not in UPPER for c in state):
        raise InputError("state must be a two-letter upper-case code such as TX")
    family = need(raw, "family_size")
    if isinstance(family, bool) or not isinstance(family, int) or not 1 <= family <= 20:
        raise InputError("family_size must be a whole number from 1 to 20")
    reduction = amount(raw.get("military_reduction_pct", "5"), "military_reduction_pct")
    if reduction > D(100):
        raise InputError("military_reduction_pct must be 0 to 100")
    income = amount(raw["residual_income"], "residual_income") if "residual_income" in raw else None
    dti = amount(raw["dti_pct"], "dti_pct") if "dti_pct" in raw else None
    if dti is not None and income is None:
        raise InputError("dti_pct needs residual_income")
    return Residual(state, family, flag(raw, "military_nearby_base"), reduction, income, dti, flag(raw, "dti_excess_due_to_tax_free_income"))


def parse_fields(raw: Dict[str, Any], tables: Tables) -> Loan:
    only_keys(raw, LOAN_KEYS)
    closing = day_of(need(raw, "closing_date"), "closing_date")
    kind = choice(need(raw, "type"), "type", TYPES)
    obligor = choice(need(raw, "obligor"), "obligor", OBLIGORS)
    use = choice(need(raw, "use"), "use", USES)
    exemption = choice(raw.get("exemption", "none"), "exemption", EXEMPTIONS)
    evidence: Optional[date] = None
    if exemption == "purple_heart":
        evidence = day_of(need(raw, "purple_heart_evidence_date"), "purple_heart_evidence_date")
    financed = raw.get("fee_financed", False)
    if not isinstance(financed, bool):
        raise InputError("fee_financed must be true or false")
    price = value = down = None
    if kind in TIER_TYPES:
        price = positive(need(raw, "purchase_price"), "purchase_price")
        value = positive(need(raw, "reasonable_value"), "reasonable_value")
        down = amount(need(raw, "down_payment"), "down_payment")
        if down > price:
            raise InputError("down_payment is above purchase_price")
    key = "unpaid_balance" if kind == "assumption" else "base_loan_amount"
    base = positive(need(raw, key), key)
    flat = amount(raw["lender_flat_charge"], "lender_flat_charge") if "lender_flat_charge" in raw else None
    used = None
    if "entitlement_used_unrestored" in raw:
        used = amount(raw["entitlement_used_unrestored"], "entitlement_used_unrestored")
        if closing.year not in tables.cll:
            raise InputError("no tables.cll_one_unit entry for closing year %d" % closing.year)
    stated_raw = raw.get("stated", {})
    if not isinstance(stated_raw, dict):
        raise InputError("stated must be an object")
    only_keys(stated_raw, STATED_KEYS)
    stated = {k: amount(v, "stated." + k) for k, v in stated_raw.items()}
    for name in ("guaranty", "remaining_entitlement", "required_down_payment"):
        if name in stated and used is None:
            raise InputError("stated.%s needs entitlement_used_unrestored" % name)
    residual = parse_residual(raw)
    if "residual_guideline" in stated and residual is None:
        raise InputError("stated.residual_guideline needs state")
    if "required_down_payment" in stated and kind not in TIER_TYPES:
        raise InputError("stated.required_down_payment needs a purchase or construction loan")
    return Loan(str(raw["id"]), closing, kind, obligor, use, exemption, evidence, financed, price, value, down, base, flat, used, stated, residual)


def parse_loan(raw: Any, index: int, tables: Tables) -> Loan:
    if not isinstance(raw, dict):
        raise InputError("loans[%d] must be an object" % index)
    name = raw.get("id")
    if not isinstance(name, str) or not 1 <= len(name) <= 40 or any(c not in ID_CHARS for c in name):
        raise InputError("loans[%d] needs an id of 1 to 40 letters, digits, dash, underscore or dot" % index)
    try:
        return parse_fields(raw, tables)
    except InputError as problem:
        raise InputError("loan %s: %s" % (name, problem))


def parse_document(data: bytes) -> Document:
    try:
        raw = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise InputError("not valid UTF-8 JSON")
    if not isinstance(raw, dict):
        raise InputError("the document must be an object with tables and loans")
    only_keys(raw, ("tables", "loans"))
    tables = parse_tables(need(raw, "tables"))
    rows = need(raw, "loans")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_LOANS:
        raise InputError("loans must hold 1 to %d loans" % MAX_LOANS)
    loans: List[Loan] = []
    for index, row in enumerate(rows):
        loan = parse_loan(row, index, tables)
        if any(other.id == loan.id for other in loans):
            raise InputError("duplicate loan id %s" % loan.id)
        loans.append(loan)
    return Document(tables, loans)
