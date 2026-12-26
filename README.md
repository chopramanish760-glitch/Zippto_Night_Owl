# Zippto Night Owl — Midnight Delivery Case Study

Data-driven financial and experimental evaluation of Zippto's **Night Owl** (`00:00–04:00 IST`) grocery delivery launch across **Bengaluru, Mumbai, Gurugram, and Hyderabad** (`16` weeks, `340,249` raw order rows, `42,000` experiment users).

---

## Key Conclusion

- **Do not kill Night Owl everywhere—and end the blanket `INR 0` delivery subsidy immediately.**
- Overall night contribution margin is **`-INR 21.52/order`** (`-INR 631,513` 8-week loss), vs. **`+INR 97.17/order`** during daytime hours.
- **Why nights lose money:**
  1. `free_delivery` (`INR 0` fee) drives **82.1%** of net night losses (`-INR 32.91/order`), while its **`+14.85%`** experiment lift decayed from **`+36.57%` in Week 9** to **`-0.03%` in Week 16** (pure novelty effect).
  2. **Gurugram (`-INR 50.65/order`)** and **Hyderabad (`-INR 52.14/order`)** operate at ~23 orders/store-night—well below the **`37.1 orders/store-night`** paid-delivery break-even.
- **Where nights work:** Under the **`INR 25` delivery fee (`control`)**, **Bengaluru (`+INR 10.58/order`)** and **Mumbai (`+INR 4.31/order`)** are already contribution-margin positive, and night customers repeat at **`85.72%`** (though night ordering creates **no daytime order lift**, `p = 0.275`).
- **Action Plan:** Restore the `INR 25` fee, keep Bengaluru & Mumbai (`+INR 67.6K / 4 weeks`), and pause or consolidate Gurugram & Hyderabad (`~INR 4.98M/year` cash-flow swing).

---

## Repository Structure

```text
round2/
├── orders.csv, customers.csv, stores.csv, riders.csv   # Original dataset (preserved untouched)
├── experiment_assignment.csv, cost_rider_by_hour.csv, cost_sheet.json, questions.md
├── src/
│   ├── clean_data.py              # Cleaning pipeline, parquet & SQLite builder
│   └── analysis.py                # Unit economics, experiment readout, forecasting, SQL cross-checks, figures
├── sql/
│   ├── 01_data_cleaning.sql       # Audit & standardization SQL
│   ├── 02_business_questions.sql  # Executable SQL for all 12 business questions
│   └── 03_unit_economics_and_experiment.sql
├── notebooks/
│   └── zippto_night_owl_analysis.ipynb  # Executed end-to-end analysis notebook
├── dashboard/
│   └── app.py                     # Interactive Streamlit dashboard + Ask-the-Data SQL assistant
├── reports/
│   ├── cfo_memo.md / cfo_memo.pdf # 1-page CFO decision memo
│   ├── final_report.md / final_report.pdf
│   ├── data_quality_report.md     # Data quality & cleaning audit
│   └── experiment_analysis.md     # Experiment & novelty readout
├── outputs/
│   ├── tables/                    # Verified CSV & JSON outputs
│   └── figures/                   # High-res matplotlib charts
├── tests/
│   └── test_pipeline.py           # Pipeline & conservation invariant tests
└── requirements.txt
```

---

## Methodology Summary

1. **Data Cleaning (`src/clean_data.py`):**
   - Normalized `102,359` non-canonical city rows (`13` raw variants -> `4` cities).
   - Converted `102,224` `legacy_pos` UTC timestamps (`...Z`) by `+05:30` to IST.
   - Removed `3,702` duplicate `order_id` rows (`1,133` exact + `2,569` cross-system/spelling duplicates) and `900` unique `is_test=True` orders (`917` raw).
   - Linked all `10,005` `-R` refund rows (stamped `+6h` after parent order) 1:1 to their parent `DELIVERED` order, and excluded `8,661` `CANCELLED` rows -> **`316,981` cleaned delivered orders**.
2. **Unit Economics & SQL Verification (`src/analysis.py`, `sql/02_business_questions.sql`):**
   - Built complete `896` store-night grid (`16` night-enabled stores × `56` nights × `INR 2,300/night`) and verified exact parity between Python and SQLite across all 12 questions.
3. **Experiment & Demand Forecasting:**
   - Verified randomization balance (`SRM p = 0.339`, city `p = 0.493`), measured ITT/converter CIs, weekly novelty decay slope (`-4.26 pp/week`, `p = 0.0022`), Difference-in-Differences daytime spillover (`p = 0.089`), and 4-week Damped Holt demand forecast (`1.53%` backtest MAPE).

---

## Setup & Usage

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Re-run cleaning, analysis, and verification tests:**
   ```bash
   python src/clean_data.py
   python src/analysis.py
   python tests/test_pipeline.py
   ```

3. **Launch the interactive Streamlit dashboard:**
   ```bash
   streamlit run dashboard/app.py
   ```

---

## Original Dataset Reference (v1.1)
- `orders.csv`: `340,249` raw rows over 16 weeks (`3 August 2026` onward) with `source_system`, `status`, `gmv`, `discount`, `delivery_fee`, `promo_code`, `promised_minutes`, `delivered_minutes`, and `is_test`.
- `customers.csv`, `stores.csv`, `riders.csv`: customer (`42,000`), store (`28`, `16` night-enabled), and rider (`240`) dimensions.
- `experiment_assignment.csv`: customer-level random split (`free_delivery` vs. `control`).
- `cost_sheet.json` & `cost_rider_by_hour.csv`: `22%` gross margin on `(GMV - discount)`, `INR 7` packaging, `INR 2,300/store-night`, and hourly rider payout (`INR 58` night, `INR 42` late night, `INR 34` day).
