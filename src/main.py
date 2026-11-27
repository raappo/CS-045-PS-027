"""
Command-file driven CLI entrypoint for PS-027 MCA & RBF Engine.
Owner: Adona Mariya Salu (2460313)
"""

from __future__ import annotations

import argparse
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, List

from src.models import DailySettlementEvent, LoanAccount, OfferSheet, money
from src.origination.ingestor import load_merchants
from src.origination.offer import format_offer_sheet
from src.origination.underwriter import UnderwritingEngine
from src.reports import (
    export_merchant_ledger_csv,
    format_performance_report,
    format_portfolio_ageing,
)
from src.servicing.daily_job import ServicingEngine
from src.servicing.ledger import create_loan_from_offer
from src.servicing.lifecycle import LifecycleEngine


def load_daily_events(events_path: str | Path) -> Dict[str, List[DailySettlementEvent]]:
    """Load post-disbursal daily settlement events grouped by merchant_id."""
    events_by_merchant: Dict[str, List[DailySettlementEvent]] = {}
    with Path(events_path).open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            mid = row["merchant_id"].strip()
            p_raw = row.get("primary_net", "").strip()
            s_raw = row.get("secondary_net", "").strip()
            evt = DailySettlementEvent(
                merchant_id=mid,
                day_index=int(row["day_index"]),
                event_date=date.fromisoformat(row["event_date"].strip()),
                net_settlement=money(Decimal(row["net_settlement"].strip())),
                primary_net=money(Decimal(p_raw)) if p_raw else None,
                secondary_net=money(Decimal(s_raw)) if s_raw else None,
                is_bank_holiday=row.get("is_bank_holiday", "false").strip().lower() == "true",
                mandate_debit_success=row.get("mandate_debit_success", "true").strip().lower() != "false",
            )
            events_by_merchant.setdefault(mid, []).append(evt)

    for ev_list in events_by_merchant.values():
        ev_list.sort(key=lambda e: e.day_index)
    return events_by_merchant


def run_simulation(
    merchants_path: str | Path,
    history_path: str | Path,
    events_path: str | Path,
    commands_path: str | Path,
    output_dir: str | Path,
) -> List[str]:
    """Execute underwriting, daily sweeps, and command-file events end-to-end."""
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    merchants = load_merchants(merchants_path, history_path)
    events_map = load_daily_events(events_path)

    uw = UnderwritingEngine()
    servicing = ServicingEngine()
    lifecycle = LifecycleEngine(uw)

    offers: Dict[str, OfferSheet] = {}
    active_loans: Dict[str, LoanAccount] = {}
    all_loans: List[LoanAccount] = []
    event_cursors: Dict[str, int] = {mid: 0 for mid in merchants}
    logs: List[str] = []

    def advance_merchant_until_day(mid: str, target_day: int) -> None:
        loan = active_loans.get(mid)
        if not loan:
            return
        m_events = events_map.get(mid, [])
        idx = event_cursors.get(mid, 0)
        while idx < len(m_events) and m_events[idx].day_index <= target_day:
            servicing.run_daily_cycle(loan, m_events[idx])
            idx += 1
        event_cursors[mid] = idx

    # Step 1: Underwrite all merchants upfront and save offer sheets
    offer_texts: List[str] = []
    for mid, merchant in sorted(merchants.items()):
        offer = uw.generate_offer(merchant)
        offers[mid] = offer
        offer_texts.append(format_offer_sheet(offer))
    (out_root / "offer_sheets.txt").write_text("\n\n".join(offer_texts), encoding="utf-8")

    # Step 2: Execute command file
    for raw_line in Path(commands_path).read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        parts = [p.strip() for p in line.split("|")]
        cmd = parts[0].upper()

        if cmd == "ACCEPT":
            # ACCEPT | merchant_id | loan_id | disbursal_date
            mid, loan_id, d_str = parts[1], parts[2], parts[3]
            offer = offers[mid]
            if offer.eligible:
                loan = create_loan_from_offer(loan_id, offer, date.fromisoformat(d_str))
                active_loans[mid] = loan
                all_loans.append(loan)
                logs.append(f"ACCEPT: Disbursed {loan_id} to {mid} (Net Rs {loan.net_disbursed:,.2f})")
            else:
                logs.append(f"ACCEPT_SKIPPED: {mid} is ineligible.")

        elif cmd == "RUN_TO_DAY":
            # RUN_TO_DAY | merchant_id | day_index
            mid, target_day = parts[1], int(parts[2])
            advance_merchant_until_day(mid, target_day)
            logs.append(f"RUN_TO_DAY: {mid} simulated through day {target_day}.")

        elif cmd == "RUN_ALL_TO_DAY":
            # RUN_ALL_TO_DAY | day_index
            target_day = int(parts[1])
            for mid in sorted(active_loans.keys()):
                advance_merchant_until_day(mid, target_day)
            logs.append(f"RUN_ALL_TO_DAY: All active facilities simulated through day {target_day}.")

        elif cmd == "EARLY_PAYOFF":
            # EARLY_PAYOFF | merchant_id | day_index
            mid, day_idx = parts[1], int(parts[2])
            advance_merchant_until_day(mid, day_idx - 1)
            loan = active_loans[mid]
            quote = lifecycle.execute_early_payoff(loan, day_idx)
            logs.append(
                f"EARLY_PAYOFF: {loan.loan_id} ({mid}) settled on day {day_idx} for Rs {quote.net_payoff_amount:,.2f} "
                f"(discount Rs {quote.discount_amount:,.2f})."
            )

        elif cmd == "RENEW":
            # RENEW | merchant_id | day_index | new_loan_id | renewal_date
            mid, day_idx, new_loan_id, r_date = parts[1], int(parts[2]), parts[3], parts[4]
            advance_merchant_until_day(mid, day_idx)
            res = lifecycle.process_renewal(active_loans[mid], merchants[mid], new_loan_id, date.fromisoformat(r_date))
            if res.approved and res.new_loan:
                active_loans[mid] = res.new_loan
                all_loans.append(res.new_loan)
                logs.append(
                    f"RENEW_APPROVED: {mid} -> {new_loan_id}, netted Rs {res.old_balance_netted:,.2f}, "
                    f"net cash Rs {res.net_cash_to_merchant:,.2f}."
                )
            else:
                logs.append(f"RENEW_DECLINED: {mid} -> {res.reason}")

        elif cmd == "REFINANCE":
            # REFINANCE | merchant_id | new_loan_id | disbursal_date | has_payoff_letter | external_payoff
            mid, new_loan_id, d_str, has_ltr, ext_amt = (
                parts[1], parts[2], parts[3], parts[4].lower() == "true", Decimal(parts[5])
            )
            res = lifecycle.process_refinance(
                merchants[mid], new_loan_id, date.fromisoformat(d_str), has_ltr, ext_amt
            )
            if res.approved and res.new_loan:
                active_loans[mid] = res.new_loan
                all_loans.append(res.new_loan)
                logs.append(
                    f"REFINANCE_APPROVED: {mid} -> {new_loan_id}, external payoff Rs {res.old_balance_netted:,.2f}, "
                    f"net cash Rs {res.net_cash_to_merchant:,.2f}."
                )
            else:
                logs.append(f"REFINANCE_DECLINED: {mid} -> {res.reason}")

        elif cmd == "REPORT":
            # REPORT | ALL
            for loan in all_loans:
                export_merchant_ledger_csv(loan, out_root / f"ledger_{loan.loan_id}_{loan.merchant_id}.csv")
            perf = format_performance_report(all_loans)
            ageing = format_portfolio_ageing(all_loans)
            (out_root / "portfolio_summary.txt").write_text(f"{perf}\n\n{ageing}\n", encoding="utf-8")
            logs.append("REPORT: Exported all merchant ledgers and portfolio reports.")

    (out_root / "command_execution.log").write_text("\n".join(logs) + "\n", encoding="utf-8")
    return logs


def main() -> None:
    parser = argparse.ArgumentParser(description="PS-027 MCA & RBF Command-File Engine")
    parser.add_argument("--merchants", required=True, help="Path to merchant profiles JSON")
    parser.add_argument("--history", required=True, help="Path to 180-day settlement history CSV")
    parser.add_argument("--events", required=True, help="Path to post-disbursal daily events CSV")
    parser.add_argument("--commands", required=True, help="Path to lifecycle command file")
    parser.add_argument("--output-dir", default="output", help="Directory for generated ledgers & reports")
    args = parser.parse_args()

    logs = run_simulation(
        merchants_path=args.merchants,
        history_path=args.history,
        events_path=args.events,
        commands_path=args.commands,
        output_dir=args.output_dir,
    )
    for entry in logs:
        print(entry)


if __name__ == "__main__":
    main()
