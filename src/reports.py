"""
Merchant Ledger, Performance Report, and Portfolio Ageing output generators.
Owner: Adona Mariya Salu (2460313)
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path
from typing import Dict, List

from src.models import LoanAccount, LoanStatus, ZERO, money


def export_merchant_ledger_csv(loan: LoanAccount, out_path: str | Path) -> None:
    """Write daily ledger rows for a single loan to CSV."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "loan_id", "merchant_id", "day_index", "date", "net_settlement",
            "sweep_amount", "primary_sweep", "secondary_sweep", "mandate_debit",
            "fee_charged", "cumulative_collected", "remaining_balance",
            "holdback_in_force", "status", "flags",
        ])
        for row in loan.ledger:
            writer.writerow([
                row.loan_id,
                row.merchant_id,
                row.day_index,
                row.event_date.isoformat(),
                f"{row.net_settlement:.2f}",
                f"{row.sweep_amount:.2f}",
                f"{row.primary_sweep:.2f}",
                f"{row.secondary_sweep:.2f}",
                f"{row.mandate_debit:.2f}",
                f"{row.fee_charged:.2f}",
                f"{row.cumulative_collected:.2f}",
                f"{row.remaining_balance:.2f}",
                f"{row.holdback_in_force:.2f}",
                row.status.value,
                ";".join(row.flags),
            ])


def format_performance_report(loans: List[LoanAccount]) -> str:
    """Summarize portfolio disbursals, collections, fees, and status counts."""
    total_advance = sum((l.advance_amount for l in loans), ZERO)
    total_cap = sum((l.repayment_cap for l in loans), ZERO)
    total_collected = sum((l.cumulative_collected for l in loans), ZERO)
    total_remaining = sum((l.remaining_balance for l in loans), ZERO)
    total_orig_fees = sum((l.origination_fee for l in loans), ZERO)
    total_bounce_fees = sum((l.unpaid_fees for l in loans), ZERO)

    status_counts: Dict[str, int] = {}
    for l in loans:
        status_counts[l.status.value] = status_counts.get(l.status.value, 0) + 1

    lines = [
        "================ PORTFOLIO PERFORMANCE REPORT ================",
        f"Total Facilities        : {len(loans)}",
        f"Total Sanctioned Adv    : Rs {money(total_advance):,.2f}",
        f"Total Repayment Cap     : Rs {money(total_cap):,.2f}",
        f"Total Collected         : Rs {money(total_collected):,.2f}",
        f"Total Remaining Balance : Rs {money(total_remaining):,.2f}",
        f"Origination Fees Earned : Rs {money(total_orig_fees):,.2f}",
        f"Mandate Bounce Fees     : Rs {money(total_bounce_fees):,.2f}",
        "Status Breakdown        : " + ", ".join(f"{k}={v}" for k, v in sorted(status_counts.items())),
        "==============================================================",
    ]
    return "\n".join(lines)


def format_portfolio_ageing(loans: List[LoanAccount]) -> str:
    """Bucket outstanding receivables by delinquency & term ageing."""
    buckets = {
        "CURRENT_ACTIVE": ZERO,
        "WATCH_2_MISSED_WEEKS": ZERO,
        "DEFAULT_4_MISSED_WEEKS": ZERO,
        "EXTENDED_PAST_TERM": ZERO,
    }
    counts = {k: 0 for k in buckets}

    for l in loans:
        if l.status == LoanStatus.DEFAULT:
            buckets["DEFAULT_4_MISSED_WEEKS"] += l.demand_amount
            counts["DEFAULT_4_MISSED_WEEKS"] += 1
        elif l.status == LoanStatus.WATCH:
            buckets["WATCH_2_MISSED_WEEKS"] += l.remaining_balance
            counts["WATCH_2_MISSED_WEEKS"] += 1
        elif l.status == LoanStatus.ACTIVE:
            if l.current_day > l.expected_term_days:
                buckets["EXTENDED_PAST_TERM"] += l.remaining_balance
                counts["EXTENDED_PAST_TERM"] += 1
            else:
                buckets["CURRENT_ACTIVE"] += l.remaining_balance
                counts["CURRENT_ACTIVE"] += 1

    lines = [
        "================ PORTFOLIO AGEING REPORT =====================",
        f"{'Bucket':<28} | {'Count':>5} | {'Exposure (Rs)':>18}",
        "-" * 58,
    ]
    for bucket, exposure in buckets.items():
        lines.append(f"{bucket:<28} | {counts[bucket]:>5} | {money(exposure):>18,.2f}")
    lines.append("==============================================================")
    return "\n".join(lines)
