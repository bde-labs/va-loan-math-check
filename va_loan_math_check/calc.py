from datetime import date
from decimal import Decimal
from typing import Dict, Optional, Tuple

from .model import D, HR_START, TIER_TYPES, ZERO, Loan

# Closing-date windows of the 38 U.S.C. 3729(b)(2) table: 0 before 2020-01-01, 1 from 2020-01-01,
# 2 from 2023-04-07, 3 from 2034-06-09.
WINDOW_STARTS = (date(2020, 1, 1), date(2023, 4, 7), date(2034, 6, 9))
TIERED: Dict[str, Tuple[str, str, str, str]] = {
    "initial_0": ("2.15", "2.30", "2.15", "1.40"),
    "subsequent_0": ("3.30", "3.60", "3.30", "1.25"),
    "down5": ("1.50", "1.65", "1.50", "0.75"),
    "down10": ("1.25", "1.40", "1.25", "0.50"),
}
ROW_NAMES = {
    "initial_0": "initial 0-down", "subsequent_0": "subsequent 0-down", "down5": "5-down", "down10": "10-down",
}
RESERVIST_BEFORE_2020 = {"initial_0": "2.40", "down5": "1.75", "down10": "1.50"}
FLAT = {
    "irrrl": "0.50", "direct_3711": "1.00", "manufactured_home": "1.00", "nadl_purchase": "1.25",
    "nadl_irrrl": "0.50", "assumption": "0.50", "vendee": "2.25",
}
ANY_OBLIGOR = ("assumption", "vendee")
HUNDRED = D(100)
CAP_144 = D(144000)
FULL = D(36000)
QUARTER = D("0.25")


def money(value: Decimal) -> str:
    text = format(value.normalize(), "f") if value != ZERO else "0"
    if "." not in text:
        return text + ".00"
    if len(text.split(".")[1]) < 2:
        return text + "0"
    return text


def down_tier(price: Decimal, down: Decimal) -> str:
    if down * 10 >= price:
        return "down10"
    if down * 20 >= price:
        return "down5"
    return "zero"


def window(closing: date) -> int:
    return sum(1 for start in WINDOW_STARTS if closing >= start)


def fee_row(loan: Loan, tier: Optional[str], table: str) -> Optional[Tuple[Decimal, str]]:
    if loan.obligor == "other" and loan.type not in ANY_OBLIGOR:
        return None
    if loan.type in FLAT:
        rate = D(FLAT[loan.type])
        if table == "hr9237" and loan.closing >= HR_START:
            if loan.type == "irrrl":
                rate = D("1.42")
            elif loan.type == "assumption":
                rate = D("1.0")
        return rate, loan.type
    key = tier if tier in ("down5", "down10") else ("initial_0" if loan.use == "initial" else "subsequent_0")
    if loan.type not in TIER_TYPES and key in ("down5", "down10"):
        key = "initial_0" if loan.use == "initial" else "subsequent_0"
    spot = window(loan.closing)
    text = TIERED[key][spot]
    if spot == 0 and loan.obligor == "reservist" and key in RESERVIST_BEFORE_2020:
        text = RESERVIST_BEFORE_2020[key]
    return D(text), ROW_NAMES[key]


def exemption_applies(loan: Loan) -> Tuple[bool, str]:
    if loan.exemption == "none":
        return False, ""
    if loan.exemption != "purple_heart":
        return True, loan.exemption
    if loan.obligor != "active_duty_veteran":
        return False, "purple_heart needs an active duty obligor"
    if loan.evidence is not None and loan.evidence > loan.closing:
        return False, "purple_heart evidence date %s is after closing" % loan.evidence.isoformat()
    return True, loan.exemption


def tier_cap(amount: Decimal) -> Decimal:
    if amount <= D(45000):
        return amount / 2
    if amount <= D(56250):
        return D(22500)
    if amount <= CAP_144:
        return min(FULL, amount * D("0.4"))
    return amount * QUARTER


def remaining_entitlement(amount: Decimal, used: Decimal, cll: Decimal) -> Decimal:
    base = FULL if amount <= CAP_144 else cll * QUARTER
    return max(ZERO, base - used)


def guaranty(kind: str, amount: Decimal, used: Decimal, cll: Decimal) -> Decimal:
    cap = tier_cap(amount)
    if amount > CAP_144 and (kind == "irrrl" or used == ZERO):
        return cap
    return max(ZERO, min(cap, remaining_entitlement(amount, used, cll)))


def cll_formula(amount: Decimal, used: Decimal, cll: Decimal) -> Tuple[Decimal, Decimal]:
    left = max(ZERO, cll * QUARTER - used)
    return left, max(ZERO, min(tier_cap(amount), left))


def down_payments(price: Decimal, value: Decimal, left: Decimal, full: bool) -> Tuple[Decimal, Decimal, Decimal]:
    cash = max(ZERO, price - value)
    if full:
        return ZERO, ZERO, cash
    low = min(price, value)
    reading_a = max(ZERO, QUARTER * (low - 4 * left))
    reading_b = max(ZERO, (QUARTER * low - left) / D("1.25"))
    return reading_a, reading_b, cash
