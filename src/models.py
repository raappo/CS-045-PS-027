"""
Core domain models, enumerations, and business rule constants for PS-027.
Owner: Aditya V J (2460311) — Shared contract with Adona Mariya Salu (2460313).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from enum import Enum
from typing import Dict, List, Optional


PAISE = Decimal("0.01")
RUPEE = Decimal("1")
ZERO = Decimal("0.00")


def money(value: Decimal | int | str) -> Decimal:
    """Quantize monetary values to 2 decimal places using ROUND_HALF_UP."""
    return Decimal(str(value)).quantize(PAISE, rounding=ROUND_HALF_UP)


def floor_rupee(value: Decimal) -> Decimal:
    """Round sweep amounts down to the nearest whole rupee (BR-06)."""
    if value <= ZERO:
        return ZERO
    return value.quantize(RUPEE, rounding=ROUND_FLOOR)


class RuleConstants:
    # BR-01: Eligibility
    MIN_HISTORY_MONTHS = 6
    MIN_HISTORY_DAYS = 180
    MIN_AVG_MONTHLY_SETTLEMENT = Decimal("100000.00")  # Rs 1 lakh
    MIN_SINGLE_MONTH_RATIO = Decimal("0.40")           # 40% of 6-month avg
    MIN_BUSINESS_AGE_MONTHS = 12

    # BR-02: Advance Sizing & Refinance Cap
    ADVANCE_MULTIPLIER = Decimal("1.20")
    REFINANCE_MULTIPLIER = Decimal("1.00")
    MAX_ADVANCE_CAP = Decimal("2500000.00")            # Rs 25 lakh
    ADVANCE_STEP_REDUCTION = Decimal("1000.00")

    # BR-03: Risk Band CV Thresholds & Factor Rates
    CV_BAND_1_MAX = Decimal("0.15")
    FACTOR_BAND_1 = Decimal("1.12")
    CV_BAND_2_MAX = Decimal("0.30")
    FACTOR_BAND_2 = Decimal("1.18")
    CV_BAND_3_MAX = Decimal("0.45")
    FACTOR_BAND_3 = Decimal("1.25")

    # BR-04: Holdback & Expected Term Bounds
    DEFAULT_HOLDBACK = Decimal("0.12")
    MIN_HOLDBACK = Decimal("0.08")
    MAX_HOLDBACK = Decimal("0.20")
    HOLDBACK_STEP = Decimal("0.01")
    MIN_EXPECTED_TERM_DAYS = 120
    MAX_EXPECTED_TERM_DAYS = 270

    # BR-05: Fees & Tax
    ORIGINATION_FEE_RATE = Decimal("0.02")               # 2%
    GST_RATE = Decimal("0.18")                           # 18% on fee

    # BR-07: Minimum Weekly Payment
    WEEKLY_MIN_RATIO = Decimal("0.50")                   # 50% of expected weekly
    MANDATE_BOUNCE_FEE = Decimal("500.00")               # Rs 500

    # BR-08: Mid-Term True-Up
    TRUEUP_FIRST_DAY = 60
    TRUEUP_INTERVAL_DAYS = 30
    TRUEUP_FAST_THRESHOLD = Decimal("1.30")              # > 130% of plan
    TRUEUP_SLOW_THRESHOLD = Decimal("0.70")              # < 70% of plan
    TRUEUP_ADJUSTMENT = Decimal("0.02")                  # +/- 2 percentage points

    # BR-09: Delinquency
    WATCH_MISSED_WEEKS = 2
    DEFAULT_MISSED_WEEKS = 4
    DEFAULT_PENALTY_RATE = Decimal("0.05")               # +5% on remaining cap

    # BR-10: Early Payoff Discounts
    EARLY_PAYOFF_CUTOFF_DAY = 90                         # < 90 vs >= 90
    DISCOUNT_BEFORE_90 = Decimal("0.50")                 # 50%
    DISCOUNT_FROM_90 = Decimal("0.25")                   # 25%

    # BR-11: Renewal Eligibility
    RENEWAL_MIN_COLLECTED_RATIO = Decimal("0.60")        # >= 60% of cap

    # BR-12: Term Extension Review
    TERM_EXTENSION_GRACE_DAYS = 60                       # expected_term + 60


class LoanStatus(str, Enum):
    OFFERED = "OFFERED"
    REJECTED = "REJECTED"
    ACTIVE = "ACTIVE"
    WATCH = "WATCH"
    DEFAULT = "DEFAULT"
    CLOSED_PAID = "CLOSED_PAID"
    EARLY_PAYOFF = "EARLY_PAYOFF"
    RENEWED = "RENEWED"
    REFINANCED = "REFINANCED"


@dataclass(frozen=True)
class HistoricalSettlement:
    """Single day of pre-origination settlement history (180 days total)."""
    merchant_id: str
    day_num: int                 # 1..180
    month_index: int             # 1..6 (each 30-day period)
    settlement_date: date
    net_settlement: Decimal      # After MDR and refunds


@dataclass
class Merchant:
    """Merchant applicant profile with 6 months of daily settlement history."""
    merchant_id: str
    business_name: str
    business_age_months: int
    primary_aggregator: str = "UPI_PG"
    secondary_aggregator: str = "CARD_POS"
    history: List[HistoricalSettlement] = field(default_factory=list)
    prior_year_seasonal_index: Decimal = Decimal("1.00")

    def monthly_totals(self) -> List[Decimal]:
        """Return ordered totals for months 1..6."""
        buckets: Dict[int, Decimal] = {}
        for item in self.history:
            buckets[item.month_index] = buckets.get(item.month_index, ZERO) + item.net_settlement
        return [money(buckets[m]) for m in sorted(buckets.keys())]

    def six_month_avg(self) -> Decimal:
        totals = self.monthly_totals()
        if not totals:
            return ZERO
        return money(sum(totals, ZERO) / Decimal(len(totals)))

    def last_three_month_avg(self) -> Decimal:
        totals = self.monthly_totals()
        recent = totals[-3:] if len(totals) >= 3 else totals
        if not recent:
            return ZERO
        return money(sum(recent, ZERO) / Decimal(len(recent)))

    def avg_daily_settlement(self) -> Decimal:
        if not self.history:
            return ZERO
        total = sum((h.net_settlement for h in self.history), ZERO)
        return total / Decimal(len(self.history))


@dataclass
class OfferSheet:
    """Underwriting decision & commercial terms printed with rule IDs."""
    merchant_id: str
    eligible: bool
    triggered_rules: List[str]
    rejection_reasons: List[str] = field(default_factory=list)
    six_month_avg: Decimal = ZERO
    last_three_month_avg: Decimal = ZERO
    monthly_cv: Decimal = ZERO
    advance_amount: Decimal = ZERO
    factor_rate: Decimal = ZERO
    repayment_cap: Decimal = ZERO
    holdback_pct: Decimal = ZERO
    expected_term_days: int = 0
    origination_fee: Decimal = ZERO
    gst_amount: Decimal = ZERO
    net_disbursed: Decimal = ZERO
    effective_apr_pct: Decimal = ZERO
    is_refinance: bool = False


@dataclass
class DailySettlementEvent:
    """Post-disbursal daily settlement event from payment aggregators."""
    merchant_id: str
    day_index: int               # 1..150 post-disbursal
    event_date: date
    net_settlement: Decimal      # Total net payout after MDR & refunds
    primary_net: Optional[Decimal] = None
    secondary_net: Optional[Decimal] = None
    is_bank_holiday: bool = False
    mandate_debit_success: bool = True


@dataclass
class DailyLedgerEntry:
    """Immutable daily audit record produced by the servicing batch job."""
    loan_id: str
    merchant_id: str
    day_index: int
    event_date: date
    net_settlement: Decimal
    sweep_amount: Decimal
    primary_sweep: Decimal
    secondary_sweep: Decimal
    mandate_debit: Decimal
    fee_charged: Decimal
    cumulative_collected: Decimal
    remaining_balance: Decimal
    holdback_in_force: Decimal
    status: LoanStatus
    flags: List[str] = field(default_factory=list)


@dataclass
class LoanAccount:
    """Active MCA/RBF facility state tracked across daily sweeps and lifecycle events."""
    loan_id: str
    merchant_id: str
    disbursal_date: date
    advance_amount: Decimal
    factor_rate: Decimal
    repayment_cap: Decimal
    holdback_pct: Decimal
    expected_term_days: int
    origination_fee: Decimal
    gst_amount: Decimal
    net_disbursed: Decimal
    status: LoanStatus = LoanStatus.ACTIVE
    cumulative_collected: Decimal = ZERO
    unpaid_fees: Decimal = ZERO
    demand_amount: Decimal = ZERO
    current_day: int = 0
    missed_weeks: int = 0
    current_week_sweeps: Decimal = ZERO
    current_week_days: int = 0
    pending_next_day_holdback: Optional[Decimal] = None
    ledger: List[DailyLedgerEntry] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    @property
    def remaining_balance(self) -> Decimal:
        rem = self.repayment_cap - self.cumulative_collected
        return money(rem if rem > ZERO else ZERO)

    @property
    def collection_ratio(self) -> Decimal:
        if self.repayment_cap <= ZERO:
            return ZERO
        return self.cumulative_collected / self.repayment_cap

    @property
    def expected_weekly_amount(self) -> Decimal:
        if self.expected_term_days <= 0:
            return ZERO
        return (self.repayment_cap / Decimal(self.expected_term_days)) * Decimal("7")
