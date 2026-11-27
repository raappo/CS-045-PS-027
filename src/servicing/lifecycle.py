"""
Loan lifecycle commands: Early Payoff (BR-10), Renewal & External Refinance (BR-11).
Owner: Adona Mariya Salu (2460313)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from src.models import (
    LoanAccount,
    LoanStatus,
    Merchant,
    RuleConstants as RC,
    ZERO,
    money,
)
from src.origination.underwriter import UnderwritingEngine
from src.servicing.ledger import create_loan_from_offer


@dataclass(frozen=True)
class PayoffQuote:
    loan_id: str
    day_index: int
    remaining_balance: Decimal
    uncollected_factor_share: Decimal
    discount_rate: Decimal
    discount_amount: Decimal
    unpaid_fees: Decimal
    net_payoff_amount: Decimal


@dataclass(frozen=True)
class RenewalResult:
    approved: bool
    reason: str
    old_loan_id: str
    old_balance_netted: Decimal
    new_loan: LoanAccount | None = None
    net_cash_to_merchant: Decimal = ZERO


class LifecycleEngine:
    """Processes early payoff settlements, renewals, and external lender refinances."""

    def __init__(self, underwriter: UnderwritingEngine | None = None) -> None:
        self.underwriter = underwriter or UnderwritingEngine()

    @staticmethod
    def quote_early_payoff(loan: LoanAccount, day_index: int) -> PayoffQuote:
        """
        BR-10: Before day 90 (< 90), discount 50% of remaining uncollected factor portion
        (pro rata); on or after day 90 (>= 90), discount 25%.
        """
        if loan.status not in {LoanStatus.ACTIVE, LoanStatus.WATCH}:
            raise ValueError(f"Loan {loan.loan_id} in status {loan.status} cannot be paid off early.")

        rem = loan.remaining_balance
        total_factor = money(loan.repayment_cap - loan.advance_amount)
        uncollected_factor = money(total_factor * (rem / loan.repayment_cap)) if loan.repayment_cap > ZERO else ZERO

        discount_rate = (
            RC.DISCOUNT_BEFORE_90
            if day_index < RC.EARLY_PAYOFF_CUTOFF_DAY
            else RC.DISCOUNT_FROM_90
        )
        discount_amt = money(uncollected_factor * discount_rate)
        net_payoff = money(rem - discount_amt + loan.unpaid_fees)

        return PayoffQuote(
            loan_id=loan.loan_id,
            day_index=day_index,
            remaining_balance=rem,
            uncollected_factor_share=uncollected_factor,
            discount_rate=discount_rate,
            discount_amount=discount_amt,
            unpaid_fees=loan.unpaid_fees,
            net_payoff_amount=net_payoff,
        )

    def execute_early_payoff(self, loan: LoanAccount, day_index: int) -> PayoffQuote:
        """Settle loan early and close account."""
        quote = self.quote_early_payoff(loan, day_index)
        loan.cumulative_collected = loan.repayment_cap
        loan.unpaid_fees = ZERO
        loan.status = LoanStatus.EARLY_PAYOFF
        loan.notes.append(
            f"BR-10: Early payoff on day {day_index} for Rs {quote.net_payoff_amount:,.2f} "
            f"(discount Rs {quote.discount_amount:,.2f} at {int(quote.discount_rate * 100)}%)."
        )
        return quote

    def process_renewal(
        self,
        existing_loan: LoanAccount,
        merchant: Merchant,
        new_loan_id: str,
        renewal_date: date,
    ) -> RenewalResult:
        """
        BR-11: Renewal allowed when >= 60% of cap is collected and loan is not WATCH/DEFAULT.
        New advance nets off the remaining balance of the old loan at zero discount.
        """
        if existing_loan.status != LoanStatus.ACTIVE:
            return RenewalResult(
                approved=False,
                reason=f"BR-11: Renewal blocked because loan status is {existing_loan.status.value} (must be ACTIVE, no WATCH).",
                old_loan_id=existing_loan.loan_id,
                old_balance_netted=existing_loan.remaining_balance,
            )

        if existing_loan.collection_ratio < RC.RENEWAL_MIN_COLLECTED_RATIO:
            pct = (existing_loan.collection_ratio * Decimal("100")).quantize(Decimal("0.01"))
            return RenewalResult(
                approved=False,
                reason=f"BR-11: Collected {pct}% is below 60.00% renewal threshold.",
                old_loan_id=existing_loan.loan_id,
                old_balance_netted=existing_loan.remaining_balance,
            )

        offer = self.underwriter.generate_offer(merchant, is_refinance=False)
        if not offer.eligible:
            return RenewalResult(
                approved=False,
                reason=f"BR-11: Merchant failed re-underwriting: {'; '.join(offer.rejection_reasons)}",
                old_loan_id=existing_loan.loan_id,
                old_balance_netted=existing_loan.remaining_balance,
            )

        old_rem = existing_loan.remaining_balance
        net_cash = money(offer.net_disbursed - old_rem)
        if net_cash < ZERO:
            return RenewalResult(
                approved=False,
                reason=f"BR-11: New net disbursal Rs {offer.net_disbursed:,.2f} does not cover old balance Rs {old_rem:,.2f}.",
                old_loan_id=existing_loan.loan_id,
                old_balance_netted=old_rem,
            )

        # Settle old loan at 0% discount and activate renewed loan
        existing_loan.cumulative_collected = existing_loan.repayment_cap
        existing_loan.status = LoanStatus.RENEWED
        existing_loan.notes.append(
            f"BR-11: Renewed into {new_loan_id}; netted remaining balance Rs {old_rem:,.2f} at 0% discount."
        )

        new_loan = create_loan_from_offer(new_loan_id, offer, renewal_date)
        new_loan.notes.append(
            f"BR-11: Renewal facility netting Rs {old_rem:,.2f} from {existing_loan.loan_id}; "
            f"net cash disbursed Rs {net_cash:,.2f}."
        )
        return RenewalResult(
            approved=True,
            reason="BR-11: Renewal approved and disbursed.",
            old_loan_id=existing_loan.loan_id,
            old_balance_netted=old_rem,
            new_loan=new_loan,
            net_cash_to_merchant=net_cash,
        )

    def process_refinance(
        self,
        merchant: Merchant,
        new_loan_id: str,
        disbursal_date: date,
        has_payoff_letter: bool,
        external_payoff_amount: Decimal,
    ) -> RenewalResult:
        """
        BR-11: Refinance from another lender requires a payoff letter and caps advance at 1.0x monthly avg.
        """
        if not has_payoff_letter:
            return RenewalResult(
                approved=False,
                reason="BR-11: Refinance rejected — valid external lender payoff letter is required.",
                old_loan_id="EXTERNAL",
                old_balance_netted=ZERO,
            )

        offer = self.underwriter.generate_offer(merchant, is_refinance=True)
        if not offer.eligible:
            return RenewalResult(
                approved=False,
                reason=f"BR-11: Refinance underwriting failed: {'; '.join(offer.rejection_reasons)}",
                old_loan_id="EXTERNAL",
                old_balance_netted=money(external_payoff_amount),
            )

        ext_payoff = money(external_payoff_amount)
        net_cash = money(offer.net_disbursed - ext_payoff)
        if net_cash < ZERO:
            return RenewalResult(
                approved=False,
                reason=f"BR-11: Refinance net disbursal Rs {offer.net_disbursed:,.2f} < external payoff Rs {ext_payoff:,.2f}.",
                old_loan_id="EXTERNAL",
                old_balance_netted=ext_payoff,
            )

        new_loan = create_loan_from_offer(new_loan_id, offer, disbursal_date)
        new_loan.notes.append(
            f"BR-11: External refinance settled payoff letter Rs {ext_payoff:,.2f}; "
            f"net cash to merchant Rs {net_cash:,.2f}."
        )
        return RenewalResult(
            approved=True,
            reason="BR-11: External refinance approved (1.0x monthly cap applied).",
            old_loan_id="EXTERNAL",
            old_balance_netted=ext_payoff,
            new_loan=new_loan,
            net_cash_to_merchant=net_cash,
        )
