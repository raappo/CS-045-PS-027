"""
Unit tests for Adona's Servicing & Lifecycle Engine (BR-06 through BR-12 + Edge Cases).
Owner: Adona Mariya Salu (2460313)
"""

from datetime import date, timedelta
from decimal import Decimal

from src.models import (
    DailySettlementEvent,
    LoanAccount,
    LoanStatus,
    OfferSheet,
    money,
)
from src.servicing.daily_job import ServicingEngine
from src.servicing.ledger import create_loan_from_offer
from src.servicing.lifecycle import LifecycleEngine
from tests.test_underwriting import make_merchant


def sample_loan(
    advance: Decimal = Decimal("100000.00"),
    factor: Decimal = Decimal("1.20"),
    holdback: Decimal = Decimal("0.10"),
    term_days: int = 120,
    disbursal: date = date(2026, 1, 5),  # Monday
) -> LoanAccount:
    cap = money(advance * factor)
    offer = OfferSheet(
        merchant_id="M01",
        eligible=True,
        triggered_rules=["BR-01", "BR-02", "BR-03", "BR-04", "BR-05"],
        advance_amount=advance,
        factor_rate=factor,
        repayment_cap=cap,
        holdback_pct=holdback,
        expected_term_days=term_days,
        origination_fee=money(advance * Decimal("0.02")),
        gst_amount=money(advance * Decimal("0.0036")),
        net_disbursed=money(advance * Decimal("0.9764")),
    )
    return create_loan_from_offer("LN-001", offer, disbursal)


def test_br06_daily_sweep_floor_negative_refunds_and_split_priority():
    engine = ServicingEngine()
    loan = sample_loan(holdback=Decimal("0.12"))

    # Day 1: Rs 10,009.90 * 12% = 1201.188 -> floored to Rs 1201
    e1 = engine.run_daily_cycle(
        loan,
        DailySettlementEvent(
            merchant_id="M01",
            day_index=1,
            event_date=date(2026, 1, 5),
            net_settlement=Decimal("10009.90"),
            primary_net=Decimal("800.00"),
            secondary_net=Decimal("9209.90"),
        ),
    )
    assert e1.sweep_amount == Decimal("1201.00")
    assert e1.primary_sweep == Decimal("800.00")
    assert e1.secondary_sweep == Decimal("401.00")

    # Day 2 (Edge Case 8): Refunds make net settlement negative (-Rs 2,500) -> sweeps Rs 0
    e2 = engine.run_daily_cycle(
        loan,
        DailySettlementEvent(
            merchant_id="M01",
            day_index=2,
            event_date=date(2026, 1, 6),
            net_settlement=Decimal("-2500.00"),
        ),
    )
    assert e2.sweep_amount == Decimal("0.00")
    assert loan.cumulative_collected == Decimal("1201.00")


def test_br07_and_br09_zero_week_monday_holiday_fail_and_default():
    engine = ServicingEngine()
    # Cap = 120,000, Term = 120 -> Weekly expected = 7,000 -> 50% min = 3,500
    loan = sample_loan(advance=Decimal("100000.00"), factor=Decimal("1.20"), term_days=120)
    start = date(2026, 1, 5)  # Monday

    # Simulate 4 weeks of Rs 0 settlements (Edge Case 3) with failing Monday NACH mandates (incl. holiday Edge Case 7)
    for day in range(1, 30):
        curr_date = start + timedelta(days=day - 1)
        is_mon_holiday = curr_date.weekday() == 0 and day == 8
        engine.run_daily_cycle(
            loan,
            DailySettlementEvent(
                merchant_id="M01",
                day_index=day,
                event_date=curr_date,
                net_settlement=Decimal("0.00"),
                is_bank_holiday=is_mon_holiday,
                mandate_debit_success=False,
            ),
        )
        if day == 15:
            # 2 missed weeks -> WATCH
            assert loan.missed_weeks == 2
            assert loan.status == LoanStatus.WATCH
        if day == 29:
            # 4 missed weeks -> DEFAULT with +5% penalty on 120,000 + 2,000 fees = 128,000
            assert loan.missed_weeks == 4
            assert loan.status == LoanStatus.DEFAULT
            assert loan.demand_amount == Decimal("128000.00")


def test_br08_trueup_exact_130_percent_boundary_and_next_day_cut():
    engine = ServicingEngine()
    # Cap = 120,000, Term = 120 -> Daily plan = 1,000/day -> Day 60 plan = 60,000
    # 130% of 60,000 = 78,000 exact (Edge Case 4: must NOT reduce holdback)
    loan_exact = sample_loan(advance=Decimal("100000.00"), factor=Decimal("1.20"), holdback=Decimal("0.10"), term_days=120)
    start = date(2026, 1, 5)
    for d in range(1, 62):
        # Sweep Rs 1,300/day for 60 days = Rs 78,000 (exact 130.0%)
        net = Decimal("13000.00") if d <= 60 else Decimal("10000.00")
        entry = engine.run_daily_cycle(
            loan_exact,
            DailySettlementEvent(merchant_id="M01", day_index=d, event_date=start + timedelta(days=d - 1), net_settlement=net),
        )
        if d == 61:
            assert entry.holdback_in_force == Decimal("0.10")

    # Now test > 130% (Rs 1,310/day -> 78,600 on Day 60) -> reduces holdback by 2% to 8% starting Day 61
    loan_fast = sample_loan(advance=Decimal("100000.00"), factor=Decimal("1.20"), holdback=Decimal("0.10"), term_days=120)
    for d in range(1, 62):
        net = Decimal("13100.00") if d <= 60 else Decimal("10000.00")
        entry = engine.run_daily_cycle(
            loan_fast,
            DailySettlementEvent(merchant_id="M01", day_index=d, event_date=start + timedelta(days=d - 1), net_settlement=net),
        )
        if d == 61:
            assert entry.holdback_in_force == Decimal("0.08")


def test_br10_early_payoff_before_and_on_exact_day_90():
    lifecycle = LifecycleEngine()

    # Cap = 120,000, Advance = 100,000 -> Factor portion = 20,000
    # Collected = 60,000 (50%) -> Remaining = 60,000 -> Uncollected factor = 10,000
    loan_d89 = sample_loan()
    loan_d89.cumulative_collected = Decimal("60000.00")
    q89 = lifecycle.quote_early_payoff(loan_d89, day_index=89)
    assert q89.discount_rate == Decimal("0.50")
    assert q89.discount_amount == Decimal("5000.00")
    assert q89.net_payoff_amount == Decimal("55000.00")

    # Edge Case 5: Exact Day 90 receives 25% discount
    loan_d90 = sample_loan()
    loan_d90.cumulative_collected = Decimal("60000.00")
    q90 = lifecycle.execute_early_payoff(loan_d90, day_index=90)
    assert q90.discount_rate == Decimal("0.25")
    assert q90.discount_amount == Decimal("2500.00")
    assert q90.net_payoff_amount == Decimal("57500.00")
    assert loan_d90.status == LoanStatus.EARLY_PAYOFF


def test_br11_renewal_exact_60_percent_and_watch_block_and_refinance():
    lifecycle = LifecycleEngine()
    merchant = make_merchant([Decimal("500000")] * 6, merchant_id="M01")

    # Edge Case 6: Exact 60% collected (72,000 / 120,000) -> approved, nets 48,000 at 0% discount
    loan_ok = sample_loan()
    loan_ok.cumulative_collected = Decimal("72000.00")
    res_ok = lifecycle.process_renewal(loan_ok, merchant, "LN-002", date(2026, 4, 1))
    assert res_ok.approved
    assert res_ok.old_balance_netted == Decimal("48000.00")
    assert loan_ok.status == LoanStatus.RENEWED

    # WATCH status blocks renewal even at 70% collected
    loan_watch = sample_loan()
    loan_watch.cumulative_collected = Decimal("84000.00")
    loan_watch.status = LoanStatus.WATCH
    res_watch = lifecycle.process_renewal(loan_watch, merchant, "LN-003", date(2026, 4, 1))
    assert not res_watch.approved

    # External refinance requires payoff letter and caps advance at 1.0x monthly avg (Rs 5,00,000)
    refi_no_ltr = lifecycle.process_refinance(merchant, "LN-004", date(2026, 4, 1), False, Decimal("100000"))
    assert not refi_no_ltr.approved

    refi_ok = lifecycle.process_refinance(merchant, "LN-004", date(2026, 4, 1), True, Decimal("100000"))
    assert refi_ok.approved
    assert refi_ok.new_loan is not None
    assert refi_ok.new_loan.advance_amount == Decimal("500000.00")
