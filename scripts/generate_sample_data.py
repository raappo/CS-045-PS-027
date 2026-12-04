"""
Generates deterministic 10-merchant sample dataset for PS-027:
  - data/sample_merchants.json (10 merchants)
  - data/settlement_history.csv (180 days x 10 merchants = 1,800 rows)
  - data/daily_events.csv (150 days x 10 merchants = 1,500 rows)
  - data/commands.txt (25 lifecycle & reporting commands)
"""

from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from src.models import money


DATA_DIR = Path("data")


MERCHANTS = [
    {
        "merchant_id": "M01",
        "business_name": "Kaveri Supermart Pvt Ltd",
        "business_age_months": 36,
        "primary_aggregator": "RAZORPAY_UPI",
        "secondary_aggregator": "PINE_POS",
        # CV = 0.0108 (<= 0.15 -> 1.12); fast collections trigger Day 60 -2% true-up & renewal
        "monthly_totals": ["600000", "610000", "590000", "605000", "595000", "600000"],
    },
    {
        "merchant_id": "M02",
        "business_name": "Deccan Spice Kitchens",
        "business_age_months": 28,
        "primary_aggregator": "PAYTM_UPI",
        "secondary_aggregator": "HDFC_POS",
        # Declining last 3m -> BR-02 uses lower 3m avg; early payoff on Day 75 (< 90 -> 50% discount)
        "monthly_totals": ["700000", "700000", "700000", "400000", "400000", "400000"],
    },
    {
        "merchant_id": "M03",
        "business_name": "Malabar Handloom & Textiles",
        "business_age_months": 42,
        "primary_aggregator": "CASHFREE_UPI",
        "secondary_aggregator": "ICICI_POS",
        # Mid CV ~0.22 (1.18 factor); early payoff on EXACT Day 90 (Edge Case 5 -> 25% discount)
        "monthly_totals": ["400000", "600000", "420000", "580000", "410000", "590000"],
    },
    {
        "merchant_id": "M04",
        "business_name": "Nandi Auto Spares & Service",
        "business_age_months": 30,
        "primary_aggregator": "PHONEPE_PG",
        "secondary_aggregator": "AXIS_POS",
        # EXACT CV = 0.1500 (Edge Case 1 -> 1.12 factor); Day 60 exact 130% plan check (Edge Case 4)
        "monthly_totals": ["575000", "575000", "575000", "425000", "425000", "425000"],
    },
    {
        "merchant_id": "M05",
        "business_name": "Vembanad Coastal Exports",
        "business_age_months": 24,
        "primary_aggregator": "RAZORPAY_UPI",
        "secondary_aggregator": "SBI_POS",
        # EXACT CV = 0.4500 (Edge Case 1 -> 1.25 factor); slow collections -> Day 60 +2% true-up
        "monthly_totals": ["725000", "725000", "725000", "275000", "275000", "275000"],
    },
    {
        "merchant_id": "M06",
        "business_name": "Kovai Precision Toolings",
        "business_age_months": 19,
        "primary_aggregator": "PAYU_UPI",
        "secondary_aggregator": "KOTAK_POS",
        # 4 consecutive Rs 0 weeks + Monday bank holiday mandate failure -> WATCH (2w) -> DEFAULT (4w)
        "monthly_totals": ["300000", "310000", "290000", "305000", "295000", "300000"],
    },
    {
        "merchant_id": "M07",
        "business_name": "Bengaluru Artisanal Cloud Bakery",
        "business_age_months": 22,
        "primary_aggregator": "RAZORPAY_UPI",
        "secondary_aggregator": "PINE_POS",
        # Negative net settlement from refunds (Edge Case 8) + renewal at >= 60% cap
        "monthly_totals": ["450000", "460000", "440000", "455000", "445000", "450000"],
    },
    {
        "merchant_id": "M08",
        "business_name": "Coimbatore Tex & Apparel Mills",
        "business_age_months": 60,
        "primary_aggregator": "CASHFREE_UPI",
        "secondary_aggregator": "HDFC_POS",
        # High volume -> Rs 25L cap (BR-02) + 11% holdback (BR-04) + External Refinance test (BR-11)
        "monthly_totals": ["3000000", "3100000", "2950000", "3050000", "2900000", "3000000"],
    },
    {
        "merchant_id": "M09",
        "business_name": "Trichy Digital Mobile Hub",
        "business_age_months": 18,
        "primary_aggregator": "PHONEPE_PG",
        "secondary_aggregator": "ICICI_POS",
        # INELIGIBLE (BR-01): Month 3 dips to Rs 50,000 (< 40% of Rs 2,50,000 avg = Rs 1,00,000)
        "monthly_totals": ["290000", "290000", "50000", "290000", "290000", "290000"],
    },
    {
        "merchant_id": "M10",
        "business_name": "Salem Heritage Crafts",
        "business_age_months": 15,
        "primary_aggregator": "PAYTM_UPI",
        "secondary_aggregator": "AXIS_POS",
        # INELIGIBLE (BR-03): CV = 0.5000 (> 0.45 max threshold)
        "monthly_totals": ["750000", "750000", "750000", "250000", "250000", "250000"],
    },
]


def generate_all() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Write sample_merchants.json
    profiles_out = [
        {
            "merchant_id": m["merchant_id"],
            "business_name": m["business_name"],
            "business_age_months": m["business_age_months"],
            "primary_aggregator": m["primary_aggregator"],
            "secondary_aggregator": m["secondary_aggregator"],
        }
        for m in MERCHANTS
    ]
    (DATA_DIR / "sample_merchants.json").write_text(
        json.dumps(profiles_out, indent=2), encoding="utf-8"
    )

    # 2. Write settlement_history.csv (180 days per merchant: 2025-07-05 to 2025-12-31)
    hist_start = date(2025, 7, 5)
    with (DATA_DIR / "settlement_history.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["merchant_id", "day_num", "month_index", "settlement_date", "net_settlement"])
        for m in MERCHANTS:
            day_num = 1
            for m_idx, m_str in enumerate(m["monthly_totals"], start=1):
                m_total = Decimal(m_str)
                daily = (m_total / Decimal("30")).quantize(Decimal("0.01"))
                acc = Decimal("0.00")
                for d in range(1, 31):
                    amt = daily if d < 30 else (m_total - acc)
                    acc += amt
                    s_date = hist_start + timedelta(days=day_num - 1)
                    writer.writerow([m["merchant_id"], day_num, m_idx, s_date.isoformat(), f"{money(amt):.2f}"])
                    day_num += 1

    # 3. Write daily_events.csv (150 days post-disbursal: starting Monday 2026-01-05)
    ev_start = date(2026, 1, 5)
    with (DATA_DIR / "daily_events.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "merchant_id", "day_index", "event_date", "net_settlement",
            "primary_net", "secondary_net", "is_bank_holiday", "mandate_debit_success",
        ])

        for m in MERCHANTS:
            mid = m["merchant_id"]
            avg_daily = (sum(Decimal(x) for x in m["monthly_totals"]) / Decimal("180")).quantize(Decimal("0.01"))

            for day_idx in range(1, 151):
                curr_date = ev_start + timedelta(days=day_idx - 1)
                is_holiday = False
                mandate_ok = True
                net = avg_daily

                if mid == "M01":
                    # Strong collections (> 130% of plan by Day 60) -> triggers -2% true-up
                    net = money(avg_daily * Decimal("1.45"))
                elif mid == "M02":
                    net = money(avg_daily * Decimal("0.85"))
                elif mid == "M03":
                    net = avg_daily
                elif mid == "M04":
                    net = avg_daily
                elif mid == "M05":
                    # Slow collections (< 70% of plan on Day 60) -> triggers +2% true-up
                    net = money(avg_daily * Decimal("0.55"))
                elif mid == "M06":
                    # Days 1..29: Rs 0 settlements every day + failing Monday NACH mandates (Day 8 = holiday)
                    if day_idx <= 29:
                        net = Decimal("0.00")
                        mandate_ok = False
                        if day_idx == 8:
                            is_holiday = True
                    else:
                        net = avg_daily
                elif mid == "M07":
                    # Day 12: heavy customer refunds make net settlement negative (-Rs 3,200)
                    if day_idx == 12:
                        net = Decimal("-3200.00")
                    else:
                        net = money(avg_daily * Decimal("1.15"))
                elif mid == "M08":
                    net = avg_daily
                else:
                    net = avg_daily

                if net > Decimal("0.00"):
                    p_net = money(net * Decimal("0.60"))
                    s_net = money(net - p_net)
                else:
                    p_net = Decimal("0.00")
                    s_net = Decimal("0.00")

                writer.writerow([
                    mid,
                    day_idx,
                    curr_date.isoformat(),
                    f"{net:.2f}",
                    f"{p_net:.2f}",
                    f"{s_net:.2f}",
                    str(is_holiday).lower(),
                    str(mandate_ok).lower(),
                ])

    # 4. Write commands.txt (exactly 25 non-comment command events)
    commands = [
        "# PS-027 Command File — 25 Lifecycle & Reporting Events for Team CS-045",
        "ACCEPT | M01 | LN-M01-01 | 2026-01-05",
        "ACCEPT | M02 | LN-M02-01 | 2026-01-05",
        "ACCEPT | M03 | LN-M03-01 | 2026-01-05",
        "ACCEPT | M04 | LN-M04-01 | 2026-01-05",
        "ACCEPT | M05 | LN-M05-01 | 2026-01-05",
        "ACCEPT | M06 | LN-M06-01 | 2026-01-05",
        "ACCEPT | M07 | LN-M07-01 | 2026-01-05",
        "ACCEPT | M08 | LN-M08-01 | 2026-01-05",
        "ACCEPT | M09 | LN-M09-01 | 2026-01-05",
        "ACCEPT | M10 | LN-M10-01 | 2026-01-05",
        "RUN_TO_DAY | M06 | 15",
        "RENEW | M06 | 15 | LN-M06-R1 | 2026-01-20",
        "RUN_TO_DAY | M06 | 30",
        "RUN_ALL_TO_DAY | 60",
        "RUN_ALL_TO_DAY | 75",
        "EARLY_PAYOFF | M02 | 75",
        "RUN_ALL_TO_DAY | 90",
        "EARLY_PAYOFF | M03 | 90",
        "RUN_ALL_TO_DAY | 130",
        "RENEW | M01 | 130 | LN-M01-R1 | 2026-04-25",
        "RUN_ALL_TO_DAY | 145",
        "RENEW | M07 | 145 | LN-M07-R1 | 2026-05-20",
        "REFINANCE | M08 | LN-M08-REFI-FAIL | 2026-05-25 | false | 1500000.00",
        "REFINANCE | M08 | LN-M08-REFI-OK | 2026-05-25 | true | 1500000.00",
        "REPORT | ALL",
    ]
    (DATA_DIR / "commands.txt").write_text("\n".join(commands) + "\n", encoding="utf-8")
    print("Generated 10-merchant sample dataset in data/ successfully.")


if __name__ == "__main__":
    generate_all()
