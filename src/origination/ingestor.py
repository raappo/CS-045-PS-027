"""
Data ingestion and schema validation for merchant profiles and 180-day settlement history.
Owner: Aditya V J (2460311)
"""

from __future__ import annotations

import csv
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Dict

from src.models import HistoricalSettlement, Merchant, money


class IngestionError(ValueError):
    """Raised when input merchant or settlement files fail structural validation."""


def load_merchants(
    merchants_path: str | Path,
    history_path: str | Path,
) -> Dict[str, Merchant]:
    """Load merchant profiles (JSON) and attach their 180-day settlement history (CSV)."""
    m_path = Path(merchants_path)
    h_path = Path(history_path)

    if not m_path.exists():
        raise IngestionError(f"Merchant profile file not found: {m_path}")
    if not h_path.exists():
        raise IngestionError(f"Settlement history file not found: {h_path}")

    raw_merchants = json.loads(m_path.read_text(encoding="utf-8"))
    if not isinstance(raw_merchants, list) or not raw_merchants:
        raise IngestionError("Merchant profile JSON must be a non-empty list.")

    merchants: Dict[str, Merchant] = {}
    for entry in raw_merchants:
        mid = str(entry.get("merchant_id", "")).strip()
        if not mid:
            raise IngestionError("Merchant record missing 'merchant_id'.")
        if mid in merchants:
            raise IngestionError(f"Duplicate merchant_id found: {mid}")

        age = int(entry.get("business_age_months", 0))
        if age < 0:
            raise IngestionError(f"Negative business_age_months for {mid}: {age}")

        merchants[mid] = Merchant(
            merchant_id=mid,
            business_name=str(entry.get("business_name", mid)).strip(),
            business_age_months=age,
            primary_aggregator=str(entry.get("primary_aggregator", "UPI_PG")).strip(),
            secondary_aggregator=str(entry.get("secondary_aggregator", "CARD_POS")).strip(),
        )

    with h_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        required_cols = {"merchant_id", "day_num", "settlement_date", "net_settlement"}
        if not reader.fieldnames or not required_cols.issubset(set(reader.fieldnames)):
            raise IngestionError(f"History CSV missing required columns: {required_cols}")

        for line_no, row in enumerate(reader, start=2):
            mid = row["merchant_id"].strip()
            if mid not in merchants:
                continue

            try:
                day_num = int(row["day_num"])
                s_date = date.fromisoformat(row["settlement_date"].strip())
                net_amt = money(Decimal(row["net_settlement"].strip()))
            except (ValueError, InvalidOperation) as exc:
                raise IngestionError(f"Invalid row at line {line_no} in {h_path}: {exc}") from exc

            if day_num < 1:
                raise IngestionError(f"Invalid day_num {day_num} at line {line_no}")

            month_index = int(row["month_index"]) if row.get("month_index") else ((day_num - 1) // 30) + 1
            merchants[mid].history.append(
                HistoricalSettlement(
                    merchant_id=mid,
                    day_num=day_num,
                    month_index=month_index,
                    settlement_date=s_date,
                    net_settlement=net_amt,
                )
            )

    for merchant in merchants.values():
        merchant.history.sort(key=lambda h: h.day_num)

    return merchants
