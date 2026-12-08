# Decision Log — Team CS-045 (PS-027)

1. **DL-01:** Selected Python 3.11+ over Java 17+ to leverage native `decimal.Decimal` precision, concise CSV/JSON ingestion, and rapid rule inspection during viva.
2. **DL-02:** Represented all monetary values using `Decimal` quantized with `ROUND_HALF_UP` (and `ROUND_FLOOR` for daily sweeps) to eliminate binary floating-point drift across 150-day ledgers.
3. **DL-03:** Partitioned the codebase into `origination/` (Aditya) and `servicing/` (Adona) around clean dataclasses in `models.py` so underwriting and post-disbursal batch logic remain decoupled.
4. **DL-04:** Computed Coefficient of Variation (`CV = population_std / mean`) over the 6 aggregated monthly settlement totals so intra-week Sunday dips do not artificially inflate merchant volatility.
5. **DL-05:** Treated CV band boundaries (`0.15`, `0.30`, `0.45`) as upper-inclusive (`<= 0.15`, `<= 0.30`, `<= 0.45`) so borderline merchants receive deterministic risk pricing.
6. **DL-06:** Evaluated expected term (`cap / (holdback * avg_daily_settlement)`) using exact `Decimal` division before stepping holdback so a boundary value of `270.0` days stays at the `12%` default.
7. **DL-07:** Reduced the advance amount in `Rs 1,000` increments whenever expected term exceeds `270` days even at the `20%` maximum holdback ceiling.
8. **DL-08:** Deducted the `2%` origination fee plus `18%` GST on that fee at disbursal while computing the repayment cap on the full sanctioned advance per standard MCA practice.
9. **DL-09:** Floored daily sweep amounts (`ROUND_FLOOR`) to whole rupees and clamped negative or zero net settlements (caused by heavy refunds) to a `Rs 0` sweep without reversing prior collections.
10. **DL-10:** Triggered mid-term true-ups strictly on `day_index >= 60` where `(day_index - 60) % 30 == 0` (`Day 60, 90, 120...`) and applied the `+/- 2%` holdback change starting `day_index + 1`.
11. **DL-11:** Used strict inequality (`collected > 1.30 * plan` and `collected < 0.70 * plan`) for true-ups so hitting `130.0%` on Day 60 leaves the holdback unchanged.
12. **DL-12:** Evaluated the weekly minimum sweep check every Monday (`weekday() == 0`) over the preceding Monday–Sunday window, treating bank-holiday NACH mandate failures identically to NSF failures (`Rs 500` fee + `1` missed week).
13. **DL-13:** Enforced the exact 5-step daily batch order (`Sweep -> True-up -> Weekly Minimum -> Delinquency -> Term Tracking`) inside a single orchestrator function (`run_daily_cycle`) to prevent state race conditions.
14. **DL-14:** Applied the `50%` uncollected factor discount strictly for `day_index < 90` and `25%` for `day_index >= 90` so an early payoff on exact Day 90 receives the `25%` discount.
15. **DL-15:** Allowed renewals at `collected >= 0.60 * cap` (inclusive) when status is `ACTIVE` (not `WATCH`/`DEFAULT`), netting the exact remaining balance at `0%` discount against the new gross advance.
16. **DL-16:** Implemented multi-aggregator priority split sweeps (optional stretch goal) so primary UPI/PG payouts are swept before secondary card aggregator payouts up to the daily sweep cap.
17. **DL-17:** Added defensive line-level validation in `src/main.py` and `load_daily_events()` so malformed command arguments, unknown merchant IDs, or lifecycle operations on unaccepted facilities log explicit `ERROR [Line N]` messages without halting batch execution.
18. **DL-18:** Implemented the second optional stretch goal (`compute_seasonality_index` bounded to `[0.50, 1.50]`) so prior-year seasonal spikes shorten expected repayment term while defaulting to `1.00` when prior-year data is omitted.
