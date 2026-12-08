"""
Validation, malformed-input error handling, and seasonality stretch-goal tests.
Owners: Aditya V J (2460311) & Adona Mariya Salu (2460313)
"""

from decimal import Decimal
from pathlib import Path
import pytest

from src.main import run_simulation
from src.origination.ingestor import IngestionError, load_merchants
from src.origination.underwriter import UnderwritingEngine
from tests.test_underwriting import make_merchant


def test_ingestor_rejects_missing_files_and_duplicate_merchants(tmp_path: Path):
    with pytest.raises(IngestionError):
        load_merchants(tmp_path / "missing.json", "data/settlement_history.csv")

    dup_json = tmp_path / "dup.json"
    dup_json.write_text(
        '[{"merchant_id": "M1", "business_age_months": 24}, {"merchant_id": "M1", "business_age_months": 24}]',
        encoding="utf-8",
    )
    with pytest.raises(IngestionError, match="Duplicate merchant_id"):
        load_merchants(dup_json, "data/settlement_history.csv")


def test_command_runner_logs_clear_errors_for_invalid_commands(tmp_path: Path):
    bad_cmds = tmp_path / "bad_commands.txt"
    bad_cmds.write_text(
        "\n".join([
            "ACCEPT | UNKNOWN_M | LN-X | 2026-01-05",
            "EARLY_PAYOFF | M01 | 50",
            "RENEW | M01 | 60 | LN-R1 | 2026-03-06",
            "ACCEPT | M01",
            "INVALID_OP | M01",
        ]),
        encoding="utf-8",
    )

    logs = run_simulation(
        merchants_path="data/sample_merchants.json",
        history_path="data/settlement_history.csv",
        events_path="data/daily_events.csv",
        commands_path=bad_cmds,
        output_dir=tmp_path / "out",
    )

    assert any("Unknown merchant_id 'UNKNOWN_M'" in l for l in logs)
    assert any("No active loan found for EARLY_PAYOFF" in l for l in logs)
    assert any("No active loan found for RENEW" in l for l in logs)
    assert any("ACCEPT requires 4 fields" in l for l in logs)
    assert any("Unknown command 'INVALID_OP'" in l for l in logs)


def test_stretch_goal_seasonality_adjustment_from_prior_year():
    uw = UnderwritingEngine()
    # Peak festive season: same month last year was Rs 6,25,000 vs Rs 5,00,000 avg -> 1.25x index
    idx = uw.compute_seasonality_index(Decimal("625000"), Decimal("500000"))
    assert idx == Decimal("1.2500")

    m_base = make_merchant([Decimal("500000")] * 6, merchant_id="M_SEASON")
    offer_base = uw.generate_offer(m_base)

    m_peak = make_merchant([Decimal("500000")] * 6, merchant_id="M_SEASON")
    m_peak.prior_year_seasonal_index = idx
    offer_peak = uw.generate_offer(m_peak)

    # Higher seasonal velocity shortens expected repayment term (187d -> 150d)
    assert offer_peak.holdback_pct < offer_base.holdback_pct
    assert "STRETCH-SEASONALITY" in offer_peak.triggered_rules
