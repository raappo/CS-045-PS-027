"""
Unit tests for Aditya's Origination & Underwriting Engine (BR-01 through BR-05 + Edge Cases).
Owner: Aditya V J (2460311)
"""

from datetime import date, timedelta
from decimal import Decimal

from src.models import HistoricalSettlement, Merchant, money
from src.origination.offer import format_offer_sheet
from src.origination.underwriter import UnderwritingEngine


def make_merchant(
    monthly_amounts: list[Decimal],
    age_months: int = 24,
    merchant_id: str = "M_TEST",
) -> Merchant:
    """Helper to build a Merchant with 30 days per month from monthly totals."""
    history: list[HistoricalSettlement] = []
    start = date(2026, 1, 1)
    day_counter = 1
    for m_idx, m_total in enumerate(monthly_amounts, start=1):
        daily = (m_total / Decimal("30")).quantize(Decimal("0.01"))
        running = Decimal("0.00")
        for d in range(1, 31):
            amt = daily if d < 30 else (m_total - running)
            running += amt
            history.append(
                HistoricalSettlement(
                    merchant_id=merchant_id,
                    day_num=day_counter,
                    month_index=m_idx,
                    settlement_date=start + timedelta(days=day_counter - 1),
                    net_settlement=money(amt),
                )
            )
            day_counter += 1
    return Merchant(
        merchant_id=merchant_id,
        business_name=f"Business {merchant_id}",
        business_age_months=age_months,
        history=history,
    )


def test_br01_eligibility_rejections():
    engine = UnderwritingEngine()

    m_low = make_merchant([Decimal("80000")] * 6)
    offer_low = engine.generate_offer(m_low)
    assert not offer_low.eligible
    assert any("BR-01" in r and "6-month avg" in r for r in offer_low.rejection_reasons)

    m_dip = make_merchant([
        Decimal("220000"), Decimal("230000"), Decimal("240000"),
        Decimal("70000"), Decimal("220000"), Decimal("220000"),
    ])
    offer_dip = engine.generate_offer(m_dip)
    assert not offer_dip.eligible
    assert any("Month 4" in r for r in offer_dip.rejection_reasons)

    m_young = make_merchant([Decimal("300000")] * 6, age_months=11)
    offer_young = engine.generate_offer(m_young)
    assert not offer_young.eligible
    assert any("Business age" in r for r in offer_young.rejection_reasons)


def test_br02_advance_sizing_uses_lower_of_6m_and_3m_and_caps_at_25_lakh():
    engine = UnderwritingEngine()

    m_declining = make_merchant([
        Decimal("400000"), Decimal("400000"), Decimal("400000"),
        Decimal("200000"), Decimal("200000"), Decimal("200000"),
    ])
    offer = engine.generate_offer(m_declining)
    assert offer.eligible
    assert offer.advance_amount == Decimal("240000.00")

    m_whale = make_merchant([Decimal("3000000")] * 6)
    offer_whale = engine.generate_offer(m_whale)
    assert offer_whale.eligible
    assert offer_whale.advance_amount == Decimal("2500000.00")


def test_br03_edge_case_cv_exact_015_and_045():
    engine = UnderwritingEngine()
    assert engine.determine_factor_rate(Decimal("0.15")) == Decimal("1.12")
    assert engine.determine_factor_rate(Decimal("0.1501")) == Decimal("1.18")
    assert engine.determine_factor_rate(Decimal("0.30")) == Decimal("1.18")
    assert engine.determine_factor_rate(Decimal("0.45")) == Decimal("1.25")
    assert engine.determine_factor_rate(Decimal("0.4501")) is None


def test_br04_edge_case_exact_270_days_keeps_12_percent_holdback():
    engine = UnderwritingEngine()
    adv, cap, hb, term = engine.solve_holdback_and_term(
        advance=Decimal("270000.00"),
        factor_rate=Decimal("1.12"),
        avg_daily_settlement=Decimal("9333.333333333333333333333333"),
    )
    assert hb == Decimal("0.12")
    assert term == 270


def test_br04_holdback_steps_and_advance_reduction():
    engine = UnderwritingEngine()

    # High-volume merchant capped at Rs 25,00,000 -> term at 12% is 116.67d (< 120d) -> steps down to 11%
    m_high_vol = make_merchant([Decimal("6000000")] * 6)
    offer_high = engine.generate_offer(m_high_vol)
    assert offer_high.eligible
    assert offer_high.holdback_pct == Decimal("0.11")
    assert offer_high.expected_term_days == 127

    # High advance vs low daily settlement -> steps holdback up to 20% and reduces advance
    adj_adv, adj_cap, adj_hb, adj_term = engine.solve_holdback_and_term(
        advance=Decimal("1000000.00"),
        factor_rate=Decimal("1.25"),
        avg_daily_settlement=Decimal("15000.00"),
    )
    assert adj_hb == Decimal("0.20")
    assert adj_adv == Decimal("648000.00")
    assert adj_term == 270


def test_br05_fees_gst_and_effective_apr():
    engine = UnderwritingEngine()
    m = make_merchant([Decimal("500000")] * 6)
    offer = engine.generate_offer(m)
    assert offer.advance_amount == Decimal("600000.00")
    assert offer.origination_fee == Decimal("12000.00")
    assert offer.gst_amount == Decimal("2160.00")
    assert offer.net_disbursed == Decimal("585840.00")
    assert offer.effective_apr_pct > Decimal("0.00")
    rendered = format_offer_sheet(offer)
    assert "BR-01, BR-02, BR-03, BR-04, BR-05" in rendered
