"""
Underwriting engine implementing BR-01 through BR-05, BR-11 refinance cap,
and Stretch Goal 2 (seasonality adjustment using same-month prior-year settlements).
Owner: Aditya V J (2460311)
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple

from src.models import (
    Merchant,
    OfferSheet,
    RuleConstants as RC,
    ZERO,
    money,
)


class UnderwritingEngine:
    """Evaluates merchant eligibility, sizes advances, prices risk, and calibrates holdback."""

    @staticmethod
    def compute_monthly_cv(monthly_totals: List[Decimal]) -> Decimal:
        """Compute Coefficient of Variation (population std / mean) across monthly totals."""
        if not monthly_totals:
            return Decimal("9.9999")
        n = Decimal(len(monthly_totals))
        mean = sum(monthly_totals, ZERO) / n
        if mean <= ZERO:
            return Decimal("9.9999")

        variance = sum(((x - mean) ** 2 for x in monthly_totals), ZERO) / n
        std_dev = variance.sqrt()
        cv = std_dev / mean
        return cv.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    @staticmethod
    def compute_seasonality_index(
        same_month_prior_year: Decimal,
        prior_year_monthly_avg: Decimal,
    ) -> Decimal:
        """
        Stretch Goal 2: Compute seasonal adjustment factor from same-month prior-year
        settlements relative to prior-year monthly average (bounded to [0.50, 1.50]).
        """
        if prior_year_monthly_avg <= ZERO or same_month_prior_year <= ZERO:
            return Decimal("1.0000")
        raw_idx = same_month_prior_year / prior_year_monthly_avg
        clamped = max(Decimal("0.5000"), min(Decimal("1.5000"), raw_idx))
        return clamped.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    def check_eligibility(self, merchant: Merchant) -> List[str]:
        """BR-01: Validate history length, monthly average, single-month floor, and business age."""
        reasons: List[str] = []
        monthly_totals = merchant.monthly_totals()

        if len(monthly_totals) < RC.MIN_HISTORY_MONTHS or len(merchant.history) < RC.MIN_HISTORY_DAYS:
            reasons.append(
                f"BR-01: Insufficient history ({len(monthly_totals)} months / {len(merchant.history)} days; "
                f"requires >= {RC.MIN_HISTORY_MONTHS} months / {RC.MIN_HISTORY_DAYS} days)."
            )

        if merchant.business_age_months < RC.MIN_BUSINESS_AGE_MONTHS:
            reasons.append(
                f"BR-01: Business age {merchant.business_age_months}m < {RC.MIN_BUSINESS_AGE_MONTHS}m minimum."
            )

        six_avg = merchant.six_month_avg()
        if six_avg < RC.MIN_AVG_MONTHLY_SETTLEMENT:
            reasons.append(
                f"BR-01: 6-month avg monthly settlement Rs {six_avg:,.2f} < Rs {RC.MIN_AVG_MONTHLY_SETTLEMENT:,.2f}."
            )

        if six_avg > ZERO and monthly_totals:
            floor_amt = money(six_avg * RC.MIN_SINGLE_MONTH_RATIO)
            for idx, m_total in enumerate(monthly_totals, start=1):
                if m_total < floor_amt:
                    reasons.append(
                        f"BR-01: Month {idx} settlement Rs {m_total:,.2f} < 40% of 6-month avg (Rs {floor_amt:,.2f})."
                    )

        return reasons

    @staticmethod
    def determine_factor_rate(cv: Decimal) -> Optional[Decimal]:
        """BR-03: Map monthly settlement CV to risk-band factor rate (upper-inclusive)."""
        if cv <= RC.CV_BAND_1_MAX:
            return RC.FACTOR_BAND_1
        if cv <= RC.CV_BAND_2_MAX:
            return RC.FACTOR_BAND_2
        if cv <= RC.CV_BAND_3_MAX:
            return RC.FACTOR_BAND_3
        return None

    @staticmethod
    def size_advance(merchant: Merchant, is_refinance: bool = False) -> Decimal:
        """BR-02 (and BR-11 refinance cap): Size advance from lower of 6m vs last 3m average."""
        six_avg = merchant.six_month_avg()
        three_avg = merchant.last_three_month_avg()
        base_monthly = min(six_avg, three_avg)

        multiplier = RC.REFINANCE_MULTIPLIER if is_refinance else RC.ADVANCE_MULTIPLIER
        raw_advance = money(base_monthly * multiplier)
        return min(raw_advance, RC.MAX_ADVANCE_CAP)

    @staticmethod
    def solve_holdback_and_term(
        advance: Decimal,
        factor_rate: Decimal,
        avg_daily_settlement: Decimal,
        seasonality_index: Decimal = Decimal("1.00"),
    ) -> Tuple[Decimal, Decimal, Decimal, int]:
        """
        BR-04: Start at 12% holdback; keep expected term within [120, 270] days by stepping
        holdback in 1% increments within [8%, 20%], then reducing advance if still outside.
        Applies optional prior-year seasonality index to expected daily collections.
        """
        effective_daily = avg_daily_settlement * seasonality_index
        if effective_daily <= ZERO:
            raise ValueError("Effective daily settlement must be positive to compute expected term.")

        def calc_exact_term(adv: Decimal, hb: Decimal) -> Decimal:
            cap = money(adv * factor_rate)
            return cap / (hb * effective_daily)

        holdback = RC.DEFAULT_HOLDBACK
        exact_term = calc_exact_term(advance, holdback)

        # Case 1: Term > 270 days -> increase holdback in 1% steps up to 20%
        while exact_term > Decimal(RC.MAX_EXPECTED_TERM_DAYS) and holdback < RC.MAX_HOLDBACK:
            holdback = (holdback + RC.HOLDBACK_STEP).quantize(Decimal("0.01"))
            exact_term = calc_exact_term(advance, holdback)

        # Case 2: Term < 120 days -> decrease holdback in 1% steps down to 8%
        while exact_term < Decimal(RC.MIN_EXPECTED_TERM_DAYS) and holdback > RC.MIN_HOLDBACK:
            holdback = (holdback - RC.HOLDBACK_STEP).quantize(Decimal("0.01"))
            exact_term = calc_exact_term(advance, holdback)

        # Case 3: Still > 270 days at 20% holdback -> reduce advance in Rs 1,000 steps
        curr_advance = advance
        min_viable_advance = Decimal("10000.00")
        while exact_term > Decimal(RC.MAX_EXPECTED_TERM_DAYS) and curr_advance > min_viable_advance:
            curr_advance = max(min_viable_advance, curr_advance - RC.ADVANCE_STEP_REDUCTION)
            exact_term = calc_exact_term(curr_advance, holdback)

        final_cap = money(curr_advance * factor_rate)
        term_days = int(exact_term.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return curr_advance, final_cap, holdback, term_days

    @staticmethod
    def compute_fees_and_apr(
        advance: Decimal,
        factor_rate: Decimal,
        expected_term_days: int,
    ) -> Tuple[Decimal, Decimal, Decimal, Decimal]:
        """BR-05: Compute 2% origination fee, 18% GST, net disbursed, and effective APR %."""
        orig_fee = money(advance * RC.ORIGINATION_FEE_RATE)
        gst = money(orig_fee * RC.GST_RATE)
        net_disbursed = money(advance - orig_fee - gst)

        if expected_term_days <= 0:
            apr_pct = ZERO
        else:
            raw_apr = ((factor_rate - Decimal("1")) / Decimal(expected_term_days)) * Decimal("365") * Decimal("100")
            apr_pct = raw_apr.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        return orig_fee, gst, net_disbursed, apr_pct

    def generate_offer(self, merchant: Merchant, is_refinance: bool = False) -> OfferSheet:
        """Execute full origination pipeline and emit an OfferSheet tagged with rule IDs."""
        six_avg = merchant.six_month_avg()
        three_avg = merchant.last_three_month_avg()
        cv = self.compute_monthly_cv(merchant.monthly_totals())

        reasons = self.check_eligibility(merchant)
        factor = self.determine_factor_rate(cv)
        if factor is None:
            reasons.append(f"BR-03: Monthly settlement CV {cv} exceeds maximum 0.45 threshold.")

        if reasons:
            return OfferSheet(
                merchant_id=merchant.merchant_id,
                eligible=False,
                triggered_rules=["BR-01", "BR-03"],
                rejection_reasons=reasons,
                six_month_avg=six_avg,
                last_three_month_avg=three_avg,
                monthly_cv=cv,
                is_refinance=is_refinance,
            )

        assert factor is not None
        sized_advance = self.size_advance(merchant, is_refinance=is_refinance)
        final_advance, cap, holdback, term_days = self.solve_holdback_and_term(
            advance=sized_advance,
            factor_rate=factor,
            avg_daily_settlement=merchant.avg_daily_settlement(),
            seasonality_index=merchant.prior_year_seasonal_index,
        )
        orig_fee, gst, net_disbursed, apr_pct = self.compute_fees_and_apr(
            advance=final_advance,
            factor_rate=factor,
            expected_term_days=term_days,
        )

        rules = ["BR-01", "BR-02", "BR-03", "BR-04", "BR-05"]
        if merchant.prior_year_seasonal_index != Decimal("1.00"):
            rules.append("STRETCH-SEASONALITY")
        if is_refinance:
            rules.append("BR-11")

        return OfferSheet(
            merchant_id=merchant.merchant_id,
            eligible=True,
            triggered_rules=rules,
            six_month_avg=six_avg,
            last_three_month_avg=three_avg,
            monthly_cv=cv,
            advance_amount=final_advance,
            factor_rate=factor,
            repayment_cap=cap,
            holdback_pct=holdback,
            expected_term_days=term_days,
            origination_fee=orig_fee,
            gst_amount=gst,
            net_disbursed=net_disbursed,
            effective_apr_pct=apr_pct,
            is_refinance=is_refinance,
        )
