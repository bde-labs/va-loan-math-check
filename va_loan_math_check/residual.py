from decimal import Decimal
from typing import List, Optional, Tuple

from .calc import money
from .model import D, Residual

# 38 CFR 36.4340(e): monthly residual income by family size (1 to 5) and region (Northeast, Midwest, South, West).
REGION_NAMES = ("Northeast", "Midwest", "South", "West")
REGION_STATES = (
    "CT ME MA NH NJ NY PA RI VT",
    "IL IN IA KS MI MN MO NE ND OH SD WI",
    "AL AR DE DC FL GA KY LA MD MS NC OK PR SC TN TX VA WV",
    "AK AZ CA CO HI ID MT NV NM OR UT WA WY",
)
LOW = (
    (390, 382, 382, 425), (654, 641, 641, 713), (788, 772, 772, 859), (888, 868, 868, 967), (921, 902, 902, 1004),
)
HIGH = (
    (450, 441, 441, 491), (755, 738, 738, 823), (909, 889, 889, 990), (1025, 1003, 1003, 1117), (1062, 1039, 1039, 1158),
)
LOW_MAX = D(79999)
HIGH_MIN = D(80000)
Notes = List[Tuple[str, str]]


def region_of(state: str) -> Optional[int]:
    for index, names in enumerate(REGION_STATES):
        if state in names.split():
            return index
    return None


def guideline(res: Residual, amount: Decimal) -> Tuple[Optional[Decimal], str, Notes]:
    notes: Notes = []
    region = region_of(res.state)
    if region is None:
        notes.append(("warning", "state %s is in none of the four regions of 38 CFR 36.4340(e)(3)" % res.state))
        return None, "", notes
    if LOW_MAX < amount < HIGH_MIN:
        notes.append(("warning", "loan amount falls between the printed bands (79,999 and below, 80,000 and above); no guideline is computed"))
        return None, "", notes
    table, extra = (LOW, 75) if amount <= LOW_MAX else (HIGH, 80)
    size = min(res.family, 7)
    if res.family > 7:
        notes.append(("warning", "family size %d is above seven; the rule stops at seven, so the seven-member figure is used" % res.family))
    figure = D(table[min(size, 5) - 1][region] + max(0, size - 5) * extra)
    label = "%s, family size %d, %s band" % (REGION_NAMES[region], size, "80,000 and above" if amount >= HIGH_MIN else "79,999 and below")
    if res.military:
        if res.reduction < 5:
            notes.append(("error", "military_reduction_pct %s is below the 5 percent minimum" % res.reduction.normalize()))
        figure = figure * (D(100) - res.reduction) / D(100)
        label += ", military reduction %s%%" % res.reduction.normalize()
    return figure, label, notes


def supervisor_notes(res: Residual, figure: Decimal) -> Notes:
    notes: Notes = []
    income = res.income
    if income is not None and income < figure:
        notes.append(("info", "approval needs supervisor justification: residual income %s is below the guideline %s" % (money(income), money(figure))))
    if income is not None and res.dti is not None and res.dti > D(41) and not res.tax_free and income < figure * D("1.20"):
        notes.append(("info", "approval needs supervisor justification: DTI %s is above 41 and residual income %s is below 1.20 x the guideline" % (money(res.dti), money(income))))
    return notes
