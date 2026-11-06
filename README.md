# CS-045 — PS-027: Merchant Cash Advance (MCA) & Revenue-Based Financing (RBF) Engine

**Domain:** BFSI — Alternative Lending  
**Team ID:** `CS-045` (Section `6BTCS C`, Department of Computer Science and Engineering, CHRIST University)  
**Language & Runtime:** Python 3.11+ (Standard Library `decimal`, `csv`, `json`, `datetime` + `pytest`)  
**Interface:** Command-file driven CLI (no UI)

---

## Team Composition & Module Ownership

> **Team Update Note (13 Nov):** Following the department update removing *Adityan S Pillai (2460312)* from Team `CS-045`, all project modules and business rules (`BR-01` through `BR-12`) are owned by the two active team members below.

| Member | Register No. | Email | Owned Modules | Business Rules |
| :--- | :--- | :--- | :--- | :--- |
| **Aditya V J** | `2460311` | `aditya.vj@btech.christuniversity.in` | `src/models.py`, `src/origination/` (`ingestor.py`, `underwriter.py`, `offer.py`) | `BR-01` – `BR-05` |
| **Adona Mariya Salu** | `2460313` | `adona.mariya@btech.christuniversity.in` | `src/servicing/` (`daily_job.py`, `lifecycle.py`, `ledger.py`), `src/reports.py`, `src/main.py` | `BR-06` – `BR-12` |

---

## Repository Structure

- `README.md` — Setup, architecture, and CLI instructions
- `DECISION_LOG.md` — Chronological log of architectural & rule decisions
- `docs/CS-045_PS-027_Design_Document.pdf` — Glossary, UML Class & State Diagrams, `BR-01..12`, Ownership
- `scripts/generate_design_doc.py` — Reproducible PDF design document generator
- `src/models.py` — Decimal-backed domain entities, constants & state enums
- `src/origination/` — `ingestor.py`, `underwriter.py`, `offer.py` (`BR-01` to `BR-05`)
- `src/servicing/` — `daily_job.py`, `lifecycle.py`, `ledger.py` (`BR-06` to `BR-12`)
- `src/reports.py` & `src/main.py` — Command-file batch runner & portfolio reports
- `data/` — 10 synthetic merchants, 180-day history, 150-day events, and 25 lifecycle commands
- `tests/` — `test_underwriting.py`, `test_servicing.py`, and `test_end_to_end.py`

---

## How to Run

1. **Execute the Full Batch Simulation:**
   `python -m src.main --merchants data/sample_merchants.json --history data/settlement_history.csv --events data/daily_events.csv --commands data/commands.txt --output-dir output/`
2. **Run the Automated Test Suite:**
   `pytest -v`
3. **Regenerate the Design Document PDF:**
   `python scripts/generate_design_doc.py`
