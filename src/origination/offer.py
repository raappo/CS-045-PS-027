"""
Offer sheet formatting and CLI rendering with explicit rule citations.
Owner: Aditya V J (2460311)
"""

from src.models import OfferSheet


def format_offer_sheet(offer: OfferSheet) -> str:
    """Render a deterministic, human- and parser-friendly offer summary."""
    lines = [
        f"=== OFFER SHEET: {offer.merchant_id} ===",
        f"Status          : {'ELIGIBLE' if offer.eligible else 'INELIGIBLE'}",
        f"Rules Evaluated : {', '.join(offer.triggered_rules)}",
        f"6-Month Avg     : Rs {offer.six_month_avg:,.2f}",
        f"Last 3-Mo Avg   : Rs {offer.last_three_month_avg:,.2f}",
        f"Monthly CV      : {offer.monthly_cv}",
    ]

    if not offer.eligible:
        lines.append("Rejection Reasons:")
        for reason in offer.rejection_reasons:
            lines.append(f"  - {reason}")
        return "\n".join(lines)

    hb_display = (offer.holdback_pct * 100).quantize(offer.holdback_pct)
    lines.extend(
        [
            f"Facility Type   : {'EXTERNAL_REFINANCE' if offer.is_refinance else 'STANDARD_MCA'}",
            f"Sanctioned Adv  : Rs {offer.advance_amount:,.2f}",
            f"Factor Rate     : {offer.factor_rate}x",
            f"Repayment Cap   : Rs {offer.repayment_cap:,.2f}",
            f"Holdback %      : {hb_display:.2f}%",
            f"Expected Term   : {offer.expected_term_days} days",
            f"Origination Fee : Rs {offer.origination_fee:,.2f} (2.00%)",
            f"GST on Fee      : Rs {offer.gst_amount:,.2f} (18.00%)",
            f"Net Disbursed   : Rs {offer.net_disbursed:,.2f}",
            f"Effective APR   : {offer.effective_apr_pct:.2f}%",
        ]
    )
    return "\n".join(lines)
