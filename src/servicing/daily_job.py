"""
Daily servicing batch processor enforcing BR-06, BR-07, BR-08, BR-09, and BR-12 precedence,
plus optional multi-aggregator priority split sweeps.
Owner: Adona Mariya Salu (2460313)
"""

from __future__ import annotations

from decimal import Decimal
from typing import List, Tuple

from src.models import (
    DailyLedgerEntry,
    DailySettlementEvent,
    LoanAccount,
    LoanStatus,
    RuleConstants as RC,
    ZERO,
    floor_rupee,
    money,
)


TERMINAL_STATUSES = {
    LoanStatus.DEFAULT,
    LoanStatus.CLOSED_PAID,
    LoanStatus.EARLY_PAYOFF,
    LoanStatus.RENEWED,
    LoanStatus.REFINANCED,
}


class ServicingEngine:
    """Executes daily sweeps, mid-term true-ups, weekly minimums, delinquency, and term tracking."""

    @staticmethod
    def _compute_daily_sweep(
        loan: LoanAccount,
        event: DailySettlementEvent,
    ) -> Tuple[Decimal, Decimal, Decimal]:
        """
        BR-06 + Stretch Goal (Multi-aggregator priority split sweeps):
        Sweeps floor(holdback * net_settlement), capped at remaining balance.
        Zero or negative net settlements sweep Rs 0.
        """
        if loan.status in TERMINAL_STATUSES or loan.remaining_balance <= ZERO:
            return ZERO, ZERO, ZERO

        if event.net_settlement <= ZERO:
            return ZERO, ZERO, ZERO

        raw_sweep = floor_rupee(loan.holdback_pct * event.net_settlement)
        total_sweep = min(raw_sweep, loan.remaining_balance)
        if total_sweep <= ZERO:
            return ZERO, ZERO, ZERO

        # Multi-aggregator split sweep: prioritize primary aggregator, then secondary
        if event.primary_net is not None or event.secondary_net is not None:
            avail_primary = max(ZERO, event.primary_net or ZERO)
            avail_secondary = max(ZERO, event.secondary_net or ZERO)
            p_sweep = min(total_sweep, floor_rupee(avail_primary))
            s_sweep = min(total_sweep - p_sweep, floor_rupee(avail_secondary))
            # Assign any residual rupee from combined rounding to primary
            residual = total_sweep - (p_sweep + s_sweep)
            if residual > ZERO:
                p_sweep += residual
            return money(total_sweep), money(p_sweep), money(s_sweep)

        return money(total_sweep), money(total_sweep), ZERO

    def run_daily_cycle(
        self,
        loan: LoanAccount,
        event: DailySettlementEvent,
    ) -> DailyLedgerEntry:
        """
        BR-12 Strict Daily Precedence:
          0. Apply pending next-day holdback from prior day's true-up (if any)
          1. Daily Settlement Sweep (BR-06)
          2. Mid-Term True-Up Check on Day 60 and every 30 days after (BR-08)
          3. Minimum Weekly Payment Check on Mondays (BR-07)
          4. Delinquency Escalation: 2w -> WATCH, 4w -> DEFAULT (BR-09)
          5. Term Tracking: day > expected_term + 60 -> REVIEW flag (BR-12)
        """
        flags: List[str] = []

        if loan.status in TERMINAL_STATUSES:
            entry = DailyLedgerEntry(
                loan_id=loan.loan_id,
                merchant_id=loan.merchant_id,
                day_index=event.day_index,
                event_date=event.event_date,
                net_settlement=event.net_settlement,
                sweep_amount=ZERO,
                primary_sweep=ZERO,
                secondary_sweep=ZERO,
                mandate_debit=ZERO,
                fee_charged=ZERO,
                cumulative_collected=loan.cumulative_collected,
                remaining_balance=loan.remaining_balance,
                holdback_in_force=loan.holdback_pct,
                status=loan.status,
                flags=["TERMINAL_NO_SWEEP"],
            )
            loan.ledger.append(entry)
            return entry

        # Activate any holdback change scheduled from yesterday's true-up ("from the next day")
        if loan.pending_next_day_holdback is not None:
            loan.holdback_pct = loan.pending_next_day_holdback
            loan.pending_next_day_holdback = None
            flags.append(f"BR-08:HOLDBACK_UPDATED_{int(loan.holdback_pct * 100)}PCT")

        # Snapshot prior calendar week sweeps before Monday's new week begins
        is_monday = event.event_date.weekday() == 0
        prior_week_sweeps = loan.current_week_sweeps
        prior_week_days = loan.current_week_days
        if is_monday and event.day_index > 1:
            loan.current_week_sweeps = ZERO
            loan.current_week_days = 0

        loan.current_day = event.day_index

        # -------------------------------------------------------------------
        # STEP 1: Daily Settlement Sweep (BR-06)
        # -------------------------------------------------------------------
        sweep, p_sweep, s_sweep = self._compute_daily_sweep(loan, event)
        if event.net_settlement <= ZERO:
            flags.append("BR-06:ZERO_OR_NEG_SETTLEMENT")

        loan.cumulative_collected = money(loan.cumulative_collected + sweep)
        loan.current_week_sweeps = money(loan.current_week_sweeps + sweep)
        loan.current_week_days += 1

        if loan.remaining_balance == ZERO:
            loan.status = LoanStatus.CLOSED_PAID
            flags.append("CAP_REACHED_CLOSED")

        # -------------------------------------------------------------------
        # STEP 2: True-Up Check — Day 60 and every 30 days after (BR-08)
        # -------------------------------------------------------------------
        if (
            loan.status in {LoanStatus.ACTIVE, LoanStatus.WATCH}
            and event.day_index >= RC.TRUEUP_FIRST_DAY
            and (event.day_index - RC.TRUEUP_FIRST_DAY) % RC.TRUEUP_INTERVAL_DAYS == 0
        ):
            planned = (loan.repayment_cap / Decimal(loan.expected_term_days)) * Decimal(event.day_index)
            if loan.cumulative_collected > planned * RC.TRUEUP_FAST_THRESHOLD:
                new_hb = max(RC.MIN_HOLDBACK, loan.holdback_pct - RC.TRUEUP_ADJUSTMENT)
                if new_hb != loan.holdback_pct:
                    loan.pending_next_day_holdback = new_hb
                    flags.append(f"BR-08:TRUEUP_FAST_NEXT_DAY_{int(new_hb * 100)}PCT")
            elif loan.cumulative_collected < planned * RC.TRUEUP_SLOW_THRESHOLD:
                new_hb = min(RC.MAX_HOLDBACK, loan.holdback_pct + RC.TRUEUP_ADJUSTMENT)
                if new_hb != loan.holdback_pct:
                    loan.pending_next_day_holdback = new_hb
                    flags.append(f"BR-08:TRUEUP_SLOW_NEXT_DAY_{int(new_hb * 100)}PCT")

        # -------------------------------------------------------------------
        # STEP 3: Minimum Weekly Payment on Mondays (BR-07)
        # -------------------------------------------------------------------
        mandate_debit = ZERO
        fee_charged = ZERO
        if (
            is_monday
            and event.day_index > 1
            and prior_week_days > 0
            and loan.status in {LoanStatus.ACTIVE, LoanStatus.WATCH}
        ):
            min_weekly = loan.expected_weekly_amount * RC.WEEKLY_MIN_RATIO
            if prior_week_sweeps < min_weekly:
                shortfall = min(money(min_weekly - prior_week_sweeps), loan.remaining_balance)
                if event.mandate_debit_success:
                    mandate_debit = shortfall
                    loan.cumulative_collected = money(loan.cumulative_collected + mandate_debit)
                    flags.append("BR-07:WEEKLY_MIN_MANDATE_DEBITED")
                    if loan.remaining_balance == ZERO:
                        loan.status = LoanStatus.CLOSED_PAID
                        flags.append("CAP_REACHED_CLOSED")
                else:
                    fee_charged = RC.MANDATE_BOUNCE_FEE
                    loan.unpaid_fees = money(loan.unpaid_fees + fee_charged)
                    loan.missed_weeks += 1
                    flags.append("BR-07:MANDATE_FAILED_FEE_500")
                    if event.is_bank_holiday:
                        flags.append("BR-07:MONDAY_HOLIDAY_MANDATE_FAIL")

        # -------------------------------------------------------------------
        # STEP 4: Delinquency Escalation (BR-09)
        # -------------------------------------------------------------------
        if loan.status in {LoanStatus.ACTIVE, LoanStatus.WATCH}:
            if loan.missed_weeks >= RC.DEFAULT_MISSED_WEEKS:
                rem = loan.remaining_balance
                penalty = money(rem * RC.DEFAULT_PENALTY_RATE)
                loan.demand_amount = money(rem + penalty + loan.unpaid_fees)
                loan.status = LoanStatus.DEFAULT
                flags.append(f"BR-09:DEFAULT_DEMAND_{loan.demand_amount}")
            elif loan.missed_weeks >= RC.WATCH_MISSED_WEEKS:
                if loan.status != LoanStatus.WATCH:
                    flags.append("BR-09:ESCALATED_TO_WATCH")
                loan.status = LoanStatus.WATCH

        # -------------------------------------------------------------------
        # STEP 5: Term Tracking (BR-12)
        # -------------------------------------------------------------------
        if (
            loan.status in {LoanStatus.ACTIVE, LoanStatus.WATCH}
            and event.day_index > loan.expected_term_days + RC.TERM_EXTENSION_GRACE_DAYS
        ):
            flags.append("BR-12:TERM_EXTENSION_REVIEW")

        entry = DailyLedgerEntry(
            loan_id=loan.loan_id,
            merchant_id=loan.merchant_id,
            day_index=event.day_index,
            event_date=event.event_date,
            net_settlement=event.net_settlement,
            sweep_amount=sweep,
            primary_sweep=p_sweep,
            secondary_sweep=s_sweep,
            mandate_debit=mandate_debit,
            fee_charged=fee_charged,
            cumulative_collected=loan.cumulative_collected,
            remaining_balance=loan.remaining_balance,
            holdback_in_force=loan.holdback_pct,
            status=loan.status,
            flags=flags,
        )
        loan.ledger.append(entry)
        return entry
