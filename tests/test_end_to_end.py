"""
End-to-end simulation verification across all 10 merchants, 180-day history,
150-day post-disbursal events, and 25 lifecycle commands.
Owners: Aditya V J (2460311) & Adona Mariya Salu (2460313)
"""

from decimal import Decimal
from pathlib import Path

from src.main import run_simulation
from src.origination.ingestor import load_merchants
from src.origination.underwriter import UnderwritingEngine


def test_full_10_merchant_simulation(tmp_path: Path):
    merchants = load_merchants("data/sample_merchants.json", "data/settlement_history.csv")
    assert len(merchants) == 10
    for m in merchants.values():
        assert len(m.history) == 180

    uw = UnderwritingEngine()

    # Verify M04 (exact CV 0.15) and M05 (exact CV 0.45) boundary offers
    offer_m04 = uw.generate_offer(merchants["M04"])
    assert offer_m04.eligible
    assert offer_m04.monthly_cv == Decimal("0.1500")
    assert offer_m04.factor_rate == Decimal("1.12")

    offer_m05 = uw.generate_offer(merchants["M05"])
    assert offer_m05.eligible
    assert offer_m05.monthly_cv == Decimal("0.4500")
    assert offer_m05.factor_rate == Decimal("1.25")

    # Verify M08 Rs 25,00,000 cap (BR-02) and 11% holdback step (BR-04)
    offer_m08 = uw.generate_offer(merchants["M08"])
    assert offer_m08.eligible
    assert offer_m08.advance_amount == Decimal("2500000.00")
    assert offer_m08.holdback_pct == Decimal("0.12")
    assert offer_m08.expected_term_days == 233

    # Verify M09 (BR-01 single-month dip) and M10 (BR-03 CV > 0.45) rejections
    assert not uw.generate_offer(merchants["M09"]).eligible
    assert not uw.generate_offer(merchants["M10"]).eligible

    # Run full 25-command simulation
    logs = run_simulation(
        merchants_path="data/sample_merchants.json",
        history_path="data/settlement_history.csv",
        events_path="data/daily_events.csv",
        commands_path="data/commands.txt",
        output_dir=tmp_path,
    )

    assert any("ACCEPT_SKIPPED: M09" in l for l in logs)
    assert any("ACCEPT_SKIPPED: M10" in l for l in logs)
    assert any("RENEW_DECLINED: M06" in l for l in logs)
    assert any("EARLY_PAYOFF: LN-M02-01 (M02)" in l for l in logs)
    assert any("EARLY_PAYOFF: LN-M03-01 (M03)" in l for l in logs)
    assert any("RENEW_APPROVED: M01 -> LN-M01-R1" in l for l in logs)
    assert any("RENEW_APPROVED: M07 -> LN-M07-R1" in l for l in logs)
    assert any("REFINANCE_DECLINED: M08" in l for l in logs)
    assert any("REFINANCE_APPROVED: M08 -> LN-M08-REFI-OK" in l for l in logs)
    assert (tmp_path / "portfolio_summary.txt").exists()
    assert (tmp_path / "ledger_LN-M06-01_M06.csv").exists()
