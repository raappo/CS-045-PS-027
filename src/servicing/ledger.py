"""
Loan facility activation and ledger formatting utilities.
Owner: Adona Mariya Salu (2460313)
"""

from __future__ import annotations

from datetime import date

from src.models import LoanAccount, LoanStatus, OfferSheet


def create_loan_from_offer(
    loan_id: str,
    offer: OfferSheet,
    disbursal_date: date,
) -> LoanAccount:
    """Activate an eligible OfferSheet into a live LoanAccount upon acceptance."""
    if not offer.eligible:
        raise ValueError(f"Cannot disburse ineligible offer for merchant {offer.merchant_id}.")

    return LoanAccount(
        loan_id=loan_id,
        merchant_id=offer.merchant_id,
        disbursal_date=disbursal_date,
        advance_amount=offer.advance_amount,
        factor_rate=offer.factor_rate,
        repayment_cap=offer.repayment_cap,
        holdback_pct=offer.holdback_pct,
        expected_term_days=offer.expected_term_days,
        origination_fee=offer.origination_fee,
        gst_amount=offer.gst_amount,
        net_disbursed=offer.net_disbursed,
        status=LoanStatus.ACTIVE,
    )
