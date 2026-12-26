# Zippto Night Owl — Final Analytics Report

**Case Question:** Zippto launched midnight-to-04:00 IST grocery delivery in 4 cities 8 weeks ago (`28 September 2026`), waiving the `INR 25` delivery fee for a random half of customers. The CFO suspects nights burn cash; Growth believes nights build a habit. What does the data show?

**Bottom Line:** Both perspectives hold partial truth, and the current blanket policy burns cash unnecessarily. Nights lost **`-INR 631,513`** over 8 weeks (**`-INR 21.52/order`**), driven by two levers: **(1) the `INR 0` free-delivery subsidy** (`-INR 32.91/order`, `82.1%` of total losses, whose `+14.85%` demand lift decayed completely to **`-0.03%`** by Week 16) and **(2) low store-night density in Gurugram and Hyderabad** (`22.6–23.4` orders/store-night vs. `37.1` paid-delivery break-even). Meanwhile, under paid delivery (`INR 25` fee), **Bengaluru (`+INR 10.58/order`) and Mumbai (`+INR 4.31/order`) are already contribution-margin positive**, and night users exhibit a strong **nighttime repeat rate (`85.72%`)**—though **zero daytime habit spillover** (`+0.95%` experimental lift, `p = 0.275`; DiD `-0.053` orders/user, `p = 0.089`). Zippto should restore the `INR 25` night delivery fee, continue Night Owl in Bengaluru and Mumbai, and pause or consolidate Gurugram and Hyderabad.

---

## 1. Data Quality & Cleaning Summary

Raw `orders.csv` contains **340,249 rows** across 16 weeks (`3 Aug – 22 Nov 2026 IST`). Five planted real-world issues were resolved before analysis (detailed breakdown in [data_quality_report.md](data_quality_report.md)):

| Step | Cleaning Step | Rows Before | Removed | Rows After | Key Audit Detail |
|---|---|---:|---:|---:|---|
| 0 | Raw `orders.csv` | 340,249 | 0 | 340,249 | `321,328` DELIVERED, `10,128` REFUNDED, `8,793` CANCELLED |
| 1 | Standardize city spellings | 340,249 | 0 | 340,249 | `102,359` rows normalized from 13 variants (`BLR`, `Bombay`, `Gurgaon`, `Hyd`, whitespace/case) to 4 cities |
| 2 | Convert UTC to IST | 340,249 | 0 | 340,249 | `102,224` `legacy_pos` UTC timestamps (`...Z`) shifted `+05:30` to IST |
| 3 | Deduplicate `order_id` | 340,249 | 3,702 | 336,547 | `1,133` exact full-row + `2,569` cross-system/spelling duplicates (`3,685` non-test) |
| 4 | Remove QA test orders | 336,547 | 900 | 335,647 | `is_test = True` (`C_TEST_QA`, `INR 1.00`; `917` raw minus `17` duplicate test rows) |
| 5 | Link & separate `-R` refunds | 335,647 | 10,005 | 325,642 | Negative GMV rows stamped `+360 min` (+6h) after parent order; linked 1:1 via `order_id` |
| 6 | Exclude `CANCELLED` | 325,642 | 8,661 | **316,981** | Cleaned `DELIVERED` order dataset across all 16 weeks |

**Why UTC & Refund-Lag Fixes Were Critical:**
- Pre-launch (`Weeks 1–8`), converting `legacy_pos` from UTC to IST reduces `00:00–05:59 IST` delivered orders to **0**, confirming stores were closed overnight prior to Week 9.
- Because `-R` refund rows carry a `+6h` lag, filtering refunds by their own timestamp misclassifies **`1,459` evening day-order refunds** as night refunds and pushes **`1,357` actual night-order refunds** into daytime hours (plus `33` pre-launch orders across the launch boundary). Linking refunds by `base_order_id` eliminates this bias completely.

---

## 2. Unit Economics Build-Up (Since Launch, Weeks 9–16)

Per `cost_sheet.json` and `cost_rider_by_hour.csv`:
- `Net Revenue = 0.22 * (GMV - Discount) + Delivery Fee`
- `Contribution Margin = Net Revenue - Rider Cost - Packaging Cost (INR 7) - Night Store Cost`
- Night store cost (`INR 2,300/store-night`) applies across all `16` night-enabled stores × `56` nights = `896` store-nights (`INR 2,060,800`, with `0` zero-order store-nights; minimum `10` orders/store-night).

### Unit Economics by Hour Band (Post-Launch)

| Hour Band | Orders | Avg GMV | Avg Discount | Avg Fee | Net Revenue | Rider Cost | Pkg | Night Store Cost | **CM / Order** | Total CM (INR) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **00:00–04:00 (Night)** | 29,343 | 475.08 | 10.84 | 11.58 | 113.71 | 58.00 | 7.00 | 70.23 | **-21.52** | **-631,513** |
| 06:00–12:00 (Morning) | 30,545 | 573.51 | 11.63 | 15.00 | 138.61 | 34.00 | 7.00 | 0.00 | **+97.61** | +2,981,613 |
| 12:00–17:00 (Afternoon) | 39,435 | 579.37 | 11.73 | 15.00 | 139.88 | 34.00 | 7.00 | 0.00 | **+98.88** | +3,899,385 |
| 17:00–22:00 (Evening Peak) | 59,747 | 573.48 | 11.77 | 15.00 | 138.58 | 34.00 | 7.00 | 0.00 | **+97.58** | +5,829,943 |
| 22:00–24:00 (Late Evening) | 14,656 | 575.48 | 11.74 | 15.00 | 139.02 | 42.00 | 7.00 | 0.00 | **+90.02** | +1,319,373 |

### Night Unit Economics by City & Experiment Group

| City | Group | Orders | Orders / Store-Night | Net Rev | Variable Cost (Rider+Pkg) | Store Cost / Order | **CM / Order (Cost Sheet)** | **CM / Order (Net 22% Refund)** | **CM / Order (100% Refund)** | Total CM (INR) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Bengaluru** | `control` (INR 25) | 4,731 | 44.95* | 126.83 | 65.00 | 51.25 | **+10.58** | +7.57 | -3.11 | +50,076 |
| **Bengaluru** | `free_delivery` (INR 0) | 5,339 | 44.95* | 103.37 | 65.00 | 51.09 | **-12.72** | -15.56 | -25.64 | -67,891 |
| **Mumbai** | `control` (INR 25) | 4,067 | 40.06* | 126.93 | 65.00 | 57.63 | **+4.31** | +1.33 | -9.21 | +17,513 |
| **Mumbai** | `free_delivery` (INR 0) | 4,906 | 40.06* | 101.47 | 65.00 | 57.24 | **-20.78** | -23.67 | -33.94 | -101,935 |
| **Gurugram** | `control` (INR 25) | 2,385 | 23.39* | 126.08 | 65.00 | 98.22 | **-37.14** | -40.16 | -50.87 | -88,580 |
| **Gurugram** | `free_delivery` (INR 0) | 2,854 | 23.39* | 101.49 | 65.00 | 98.44 | **-61.95** | -64.62 | -74.11 | -176,800 |
| **Hyderabad** | `control` (INR 25) | 2,406 | 22.59* | 128.28 | 65.00 | 101.52 | **-38.24** | -40.42 | -48.14 | -92,000 |
| **Hyderabad** | `free_delivery` (INR 0) | 2,655 | 22.59* | 102.31 | 65.00 | 102.05 | **-64.74** | -67.59 | -77.69 | -171,896 |

*Combined orders/store-night across both groups per city (`4 stores × 56 nights = 224` store-nights/city).*

**Are night orders margin-positive?** **Not in aggregate (`-INR 21.52/order`)**, and **never under free delivery (`-INR 32.91/order`, requiring `61.7 orders/store-night` to break even)**. However, at the standard **`INR 25` delivery fee (`control`)**, variable margin is **`+INR 61.99/order`** (`37.1 orders/store-night` break-even), making **Bengaluru (`+INR 10.58/order`) and Mumbai (`+INR 4.31/order`) margin-positive** on the cost-sheet formula.

![Unit Economics Breakdown](../outputs/figures/fig1_unit_economics.png)

---

## 3. The 12 Business Questions — Verified Answers & SQL Queries

All 12 answers were verified independently in Python and SQLite ([sql/02_business_questions.sql](../sql/02_business_questions.sql)).

| # | Business Question | Verified Answer | SQL Query Reference |
|---:|---|---|---|
| **1** | Delivered orders after cleaning (all 16 weeks) | **316,981** | `Q1` |
| **2** | Net GMV (GMV minus refunds) by city since launch, ranked | **#1 Bengaluru:** `INR 32,123,771.74` (`58,749` orders)<br>**#2 Mumbai:** `INR 29,164,027.49` (`53,326` orders)<br>**#3 Gurugram:** `INR 17,017,372.66` (`31,009` orders)<br>**#4 Hyderabad:** `INR 16,815,852.52` (`30,642` orders) | `Q2` |
| **3** | Share of orders since launch that are night (%) | **16.89%** (`29,343 / 173,726`; exact `16.8904%`) | `Q3` |
| **4** | Average order value (GMV) of night and day orders since launch | **Night:** `INR 475.08` · **Day:** `INR 575.30` | `Q4` |
| **5** | On-time % (delivered <= promised minutes) since launch | **Night:** `80.31%` (`15-min SLA`, mean `12.51 min`)<br>**Day:** `66.58%` (`10-min SLA`, mean `9.12 min`) | `Q5` |
| **6** | Contribution margin per order since launch (cost sheet literal; refund sensitivities in notes) | **Night:** **`-INR 21.52`** · **Day:** **`+INR 97.17`**<br>*(Net 22% refund: `-24.36` vs `+94.88`; Full refund write-off: `-34.44` vs `+86.76`)* | `Q6` |
| **7** | City with most negative contribution margin per night order | **Hyderabad (`-INR 52.14/order`)**, closely followed by Gurugram (`-INR 50.65`), Mumbai (`-INR 9.41`), Bengaluru (`-INR 1.77`) | `Q7` |
| **8** | Night repeat rate (% of night customers with >= 2 night orders since launch) | **85.72%** (`7,687 / 8,968` night customers) | `Q8` |
| **9** | Refund rate (refunded GMV as % of GMV) since launch | **Night:** `2.72%` (`INR 378,998 / 13.94M`)<br>**Day:** `1.81%` (`INR 1,503,783 / 83.06M`) | `Q9` |
| **10** | Duplicate order rows removed | **3,702** total duplicate `order_id` rows (`1,133` exact + `2,569` cross-system/spelling; `3,685` non-test duplicates) | `Q10` |
| **11** | Raw rows with timestamps stamped in UTC | **102,224** (`source_system = 'legacy_pos'`, all ending `Z`) | `Q11` |
| **12** | Experiment: night orders per assigned user & % lift since launch | **Free Delivery:** `0.7467` (`15,754 / 21,098`)<br>**Control:** `0.6501` (`13,589 / 20,902`)<br>**Lift:** **`+14.85%`** (`+0.0966`, 95% CI `[+0.0670, +0.1262]`, `p = 1.66e-10`) | `Q12` |

### SQL Queries for All 12 Questions

```sql
-- Q1: Delivered orders (16 weeks)
SELECT COUNT(*) AS delivered_orders_16_weeks FROM delivered_orders;

-- Q2: Net GMV by city since launch, ranked
WITH city_gmv AS (
    SELECT d.city_clean AS city, COUNT(*) AS delivered_orders,
           ROUND(SUM(d.gmv), 2) AS gross_gmv,
           ROUND(SUM(COALESCE(-r.gmv, 0.0)), 2) AS refunded_gmv,
           ROUND(SUM(d.gmv) - SUM(COALESCE(-r.gmv, 0.0)), 2) AS net_gmv
    FROM delivered_orders d
    LEFT JOIN refunds r ON d.order_id = r.base_order_id
    WHERE d.created_at_ist >= '2026-09-28 00:00:00'
    GROUP BY d.city_clean
)
SELECT RANK() OVER (ORDER BY net_gmv DESC) AS city_rank, * FROM city_gmv ORDER BY city_rank;

-- Q3: Night order share (%) since launch
SELECT COUNT(*) AS total_orders_since_launch,
       SUM(CASE WHEN CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 1 ELSE 0 END) AS night_orders,
       ROUND(100.0 * SUM(CASE WHEN CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_order_share_pct
FROM delivered_orders WHERE created_at_ist >= '2026-09-28 00:00:00';

-- Q4: AOV (GMV) Night vs Day since launch
SELECT CASE WHEN CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
       COUNT(*) AS delivered_orders, ROUND(AVG(gmv), 2) AS aov_gmv
FROM delivered_orders WHERE created_at_ist >= '2026-09-28 00:00:00' GROUP BY period ORDER BY period DESC;

-- Q5: On-time % Night vs Day since launch
SELECT CASE WHEN CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
       COUNT(*) AS delivered_orders,
       ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM delivered_orders WHERE created_at_ist >= '2026-09-28 00:00:00' GROUP BY period ORDER BY period DESC;

-- Q6: Contribution margin per order Night vs Day since launch (including all 896 store-nights)
WITH post_orders AS (
    SELECT CASE WHEN CAST(strftime('%H', d.created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
           0.22 * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
           cr.rider_cost_per_order AS rider_cost, 7.0 AS packaging_cost
    FROM delivered_orders d
    JOIN cost_rider_by_hour cr ON CAST(strftime('%H', d.created_at_ist) AS INTEGER) = cr.hour
    WHERE d.created_at_ist >= '2026-09-28 00:00:00'
),
store_night_fixed AS (SELECT SUM(fixed_store_cost) AS total_night_store_cost FROM store_nights)
SELECT p.period, COUNT(*) AS delivered_orders,
       ROUND((SUM(p.net_revenue - p.rider_cost - p.packaging_cost)
              - CASE WHEN p.period = 'Night' THEN (SELECT total_night_store_cost FROM store_night_fixed) ELSE 0.0 END) / COUNT(*), 2) AS contribution_margin_per_order
FROM post_orders p GROUP BY p.period ORDER BY p.period DESC;

-- Q7: Most negative night contribution margin city
WITH night_orders AS (
    SELECT d.city_clean AS city, 0.22 * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
           cr.rider_cost_per_order AS rider_cost, 7.0 AS packaging_cost
    FROM delivered_orders d
    JOIN cost_rider_by_hour cr ON CAST(strftime('%H', d.created_at_ist) AS INTEGER) = cr.hour
    WHERE d.created_at_ist >= '2026-09-28 00:00:00' AND CAST(strftime('%H', d.created_at_ist) AS INTEGER) BETWEEN 0 AND 3
),
city_store_costs AS (SELECT city, SUM(fixed_store_cost) AS total_night_store_cost FROM store_nights GROUP BY city)
SELECT n.city, COUNT(*) AS night_orders,
       ROUND((SUM(n.net_revenue - n.rider_cost - n.packaging_cost) - c.total_night_store_cost) / COUNT(*), 2) AS cm_per_night_order
FROM night_orders n JOIN city_store_costs c ON n.city = c.city GROUP BY n.city ORDER BY cm_per_night_order ASC;

-- Q8: Night repeat rate (>=2 night orders since launch)
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS n_orders FROM delivered_orders
    WHERE created_at_ist >= '2026-09-28 00:00:00' AND CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3
    GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers, SUM(CASE WHEN n_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * SUM(CASE WHEN n_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct FROM cust_night;

-- Q9: Refund rate (refunded GMV % of GMV) Night vs Day since launch
SELECT CASE WHEN CAST(strftime('%H', d.created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
       ROUND(100.0 * SUM(COALESCE(-r.gmv, 0.0)) / SUM(d.gmv), 2) AS refund_rate_pct
FROM delivered_orders d LEFT JOIN refunds r ON d.order_id = r.base_order_id
WHERE d.created_at_ist >= '2026-09-28 00:00:00' GROUP BY period ORDER BY period DESC;

-- Q10: Duplicate order rows removed
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed FROM raw_orders;

-- Q11: Raw rows stamped in UTC
SELECT SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS raw_utc_rows FROM raw_orders;

-- Q12: Experiment night orders per assigned user and % lift
WITH grp AS (SELECT experiment_group, COUNT(*) AS assigned_users FROM experiment_assignment GROUP BY experiment_group),
     ord AS (SELECT e.experiment_group, COUNT(d.order_id) AS night_orders
             FROM experiment_assignment e LEFT JOIN delivered_orders d ON e.customer_id = d.customer_id
              AND d.created_at_ist >= '2026-09-28 00:00:00' AND CAST(strftime('%H', d.created_at_ist) AS INTEGER) BETWEEN 0 AND 3
             GROUP BY e.experiment_group),
     s AS (SELECT g.experiment_group, g.assigned_users, o.night_orders, 1.0 * o.night_orders / g.assigned_users AS rate
           FROM grp g JOIN ord o ON g.experiment_group = o.experiment_group)
SELECT experiment_group, assigned_users, night_orders, ROUND(rate, 4) AS night_orders_per_user,
       ROUND(100.0 * ((SELECT rate FROM s WHERE experiment_group='free_delivery') / (SELECT rate FROM s WHERE experiment_group='control') - 1.0), 2) AS lift_pct
FROM s ORDER BY experiment_group;
```

---

## 4. Experiment Readout & Novelty Decay

Full statistical tables and balance diagnostics are documented in [experiment_analysis.md](experiment_analysis.md). Key findings:
- **Valid Randomization:** `21,098` `free_delivery` vs. `20,902` `control` (`SRM p = 0.339`, city `p = 0.493`, pre-launch orders `p = 0.826`, pre-launch GMV `p = 0.534`). Controlling for a tiny `-2.95` day signup tenure difference via OLS with `HC1` SEs gives an identical treatment effect (`+0.09683` vs. `+0.09658` night orders/user).
- **No Extensive-Margin Conversion Gain:** Night conversion was `21.53%` vs. `21.18%` (`+0.35 pp`, `p = 0.377`), and AOV was unchanged (`INR 475.54` vs. `474.54`, `p = 0.707`). All lift came from higher frequency among existing adopters (`3.47` vs. `3.07` orders), at a margin penalty of **`-INR 24.60/order`** (`-INR 19.17/assigned user`, `p = 4.88e-174`).
- **Complete Novelty Decay:** Weekly lift dropped `-4.26 pp/week` (`R^2 = 0.814`, `p = 0.0022`) from **`+36.57%` in Week 9** (`p = 5.61e-17`) to **`-0.03%` in Week 16** (`p = 0.994`). Paid `control` users maintained steadier cohort retention (`33.5%` of Week 9 cohort active in Week 16 vs. `30.5%` for `free_delivery`).

![Experiment Novelty Decay](../outputs/figures/fig2_experiment_novelty.png)

---

## 5. CFO Memo: Zippto Night Owl Strategic Decision

**To:** Chief Financial Officer, Zippto · **From:** Data Analytics · **Date:** November 2026 (Post-Week 16 Review)  
**Subject:** Retain Night Owl in Bengaluru & Mumbai at Paid Delivery Fee (INR 25); End Free-Delivery Subsidy; Pause/Consolidate Gurugram & Hyderabad *(standalone 1-page copy in [cfo_memo.pdf](cfo_memo.pdf))*

### Executive Decision

**Do not shut down Night Owl uniformly, and do not continue the blanket free-delivery subsidy.** Zippto should immediately:
1. **End the free-delivery test (`INR 0 -> INR 25` night delivery fee)** across all cities.
2. **Continue 00:00–04:00 IST service in Bengaluru and Mumbai** (8 dark stores total), where paid-delivery unit economics are **already contribution-margin positive**.
3. **Pause or consolidate Gurugram and Hyderabad night stores** (currently 4 stores/city operating at ~23 orders/store-night vs. 37.1 break-even) until demand density justifies fixed store overhead (`INR 2,300/store-night`).

**Projected Financial Swing:** Shifting from the 8-week status quo (**`-INR 631,513`** loss, or `-INR 315.8K / 4 weeks`) to Bengaluru + Mumbai paid delivery generates **`+INR 67,564 / 4 weeks`** (`+INR 878K/year` annualized) across ~2,208 orders/week—a **`+INR 383K / 4-week` (`+INR 4.98M/year`) cash-flow improvement**.

### Three Core Pieces of Evidence

1. **Aggregate Night Losses Are Driven by the INR 0 Fee and Low-Density Cities, Not Broken Core Economics:** Across Weeks 9–16 (`29,343` night orders), Night Owl posted `-INR 21.52/order` vs. `+INR 97.17/order` during the day. Under `free_delivery`, every city loses cash (`-INR 32.91/order` overall; `-INR 518,522` total = **82.1% of net night burn**; `61.7 orders/store-night` break-even). Under `control` (`INR 25` fee, `37.1` orders/store-night break-even), **Bengaluru (`+INR 10.58/order`, 45.0/night)** and **Mumbai (`+INR 4.31/order`, 40.1/night)** are profitable, whereas **Gurugram (`-INR 37.14`, 23.4/night)** and **Hyderabad (`-INR 38.24`, 22.6/night)** drive **83.8% of total night losses**.
2. **Free Delivery's +14.85% Experiment Lift Was a Short-Lived Novelty Effect That Collapsed to Zero by Week 16:** Weekly lift decayed `-4.26 pp/week` (`p = 0.0022`) from **`+36.57%` (Week 9)** and **`+27.19%` (Week 10)** to **`-0.03%` (Week 16, `p = 0.994`)**, while Week 9 cohort retention in Week 16 was actually higher in `control` (`33.5%`) than in `free_delivery` (`30.5%`).
3. **Night Users Build a Nighttime Repeat Habit (85.72%), Not a Daytime Ordering Halo:** Both the randomized test (`+0.95%` day orders/user, `p = 0.275`) and Difference-in-Differences (`-0.053` day orders/user pre-vs-post, `p = 0.089`) reject daytime ordering spillover, and total weekly daytime volume stayed flat (`17,907/wk` pre vs. `18,048/wk` post).

### Key Risks & Operational Guardrails

- **Refund Exposure Risk (Critical):** Night refund rate is **`2.72%` of GMV vs. `1.81%` day**. If Zippto absorbs 100% of refunded goods rather than recovering from suppliers, Bengaluru control slips to `-INR 3.11/order` and Mumbai control to `-INR 9.21/order`. *Mitigation:* Tighten night picking/cold-chain QA and gate `NIGHT15` promos (`18%` usage) above `INR 650–700` baskets.
- **SLA Illusion:** Night on-time rate (`80.31%` vs. `66.58%` day) relies on relaxing the promise from `10` to `15` minutes (`mean 12.51 min`; only `28.35%` arrive within `10` min).
- **Store Density Discipline:** Re-evaluate any consolidated Gurugram/Hyderabad hub every 4 weeks against the `37.1 orders/store-night` break-even floor.

---

## 6. AI Usage & Verification Notes

- **Where AI Assisted:** Used for initial schema profiling, drafting SQLite DDL/queries ([sql/02_business_questions.sql](../sql/02_business_questions.sql)), scaffolding the Streamlit interactive dashboard ([dashboard/app.py](../dashboard/app.py)), and running sensitivity checks across alternative refund accounting treatments (`cost_sheet.json` gross vs. 22% goods-margin reversal vs. 100% refund write-off).
- **How Results Were Verified:**
  1. Built an automated cross-verification pipeline (`src/analysis.py`) asserting exact numerical agreement between Pandas calculations and SQLite query outputs for all 12 questions.
  2. Verified physical sanity invariants (`tests/test_pipeline.py`): zero pre-launch `00:00–05:59 IST` delivered orders after UTC->IST conversion, exact cost conservation (`16 stores × 56 nights × INR 2,300 = INR 2,060,800`), `1:1` matching of all `10,005` `-R` refund rows, and invariance between `keep='first'` and `keep='last'` deduplication.
  3. Tested Streamlit sidebar filtering via `AppTest` (confirming live Hyderabad Night KPIs equal `5,061` orders and `-INR 52.14/order`).
- **Mistake Caught During Verification:** When reviewing the initial 4-week demand forecast output, the first-pass model used a flat Weeks 12–16 day-of-week average (`3,568 orders/week` with a constant `±89` prediction interval). Inspecting the plotted trajectory alongside Week 9–16 experiment decay revealed two flaws: (1) it ignored the continuing taper of `free_delivery` down toward the `control` baseline (Week 16 actual was already `3,538`), and (2) the prediction interval stayed fixed across forecast weeks `17–20` instead of widening with forecast horizon. We replaced it with Damped Holt Exponential Smoothing (`[3,495, 3,478, 3,465, 3,454]`, backtest MAPE `1.53%`) and horizon-scaled `sqrt(h)` `95%` prediction intervals. *(Separately, raw profiling also avoided two classic traps: using `df.duplicated()` alone misses `2,569` cross-system duplicates, and filtering refunds by their own `+6h`-lagged timestamp misattributes `1,459` daytime refunds as night refunds.)*

---

## 7. Follow-Up Analyses

### Daytime Ordering Spillover: Do Night Users Order More During the Day Too?
**No.** Both causal and observational tests reject Growth's daytime habit-halo hypothesis:
- **Randomized Causal Check (`free_delivery` vs. `control`):** Free delivery lifted night orders by `+14.85%` (`p = 1.66e-10`), yet daytime orders were virtually unchanged (`3.4539` vs. `3.4213`, `+0.95%`, `p = 0.2752`).
- **Difference-in-Differences (Weeks 9–16 vs. Weeks 1–8):** Night adopters (`n = 8,968`) shifted daytime orders from `3.4539` pre-launch to `3.4391` post-launch (`-0.0148`), while non-night users (`n = 33,032`) shifted from `3.3991` to `3.4373` (`+0.0382`), giving **`DiD = -0.0530` orders/user** (`95% CI [-0.1141, +0.0081]`, `p = 0.0889`). Even heavy night users (`4+` night orders, `n = 3,571`) showed `-0.0319` change in day orders.
- **Macro Incrementality:** Total weekly daytime orders held flat across all 16 weeks (`17,906.9/wk` pre vs. `18,047.9/wk` post, `+0.79%`), meaning Night Owl demand was incremental at night without cannibalizing—or boosting—daytime ordering.

### 4-Week Night Demand Forecast (Weeks 17–20)

| Week | Bengaluru | Mumbai | Gurugram | Hyderabad | **Damped Holt Total** | **95% PI** | DOW Benchmark | **Recommended (Ben+Mum Paid)** |
|---:|---:|---:|---:|---:|---:|---|---:|---:|
| 17 | 1,188 | 1,076 | 632 | 599 | **3,495** | [3,368, 3,621] | 3,568 | **2,208** |
| 18 | 1,182 | 1,071 | 629 | 596 | **3,478** | [3,299, 3,657] | 3,568 | **2,208** |
| 19 | 1,178 | 1,067 | 626 | 594 | **3,465** | [3,246, 3,684] | 3,568 | **2,208** |
| 20 | 1,174 | 1,063 | 624 | 592 | **3,454** | [3,201, 3,708] | 3,568 | **2,208** |
| **4-Wk Total** | **4,723** | **4,277** | **2,511** | **2,382** | **13,892** | — | **14,272** | **8,832 (`+INR 67,564` CM)** |

*Model validation:* Out-of-sample backtest predicting Weeks 15–16 from Weeks 9–14 yields **1.53% weekly MAPE** for Damped Holt (`0.73%` weekly MAPE / `3.24%` daily MAPE for the post-novelty DOW benchmark).

![16-Week Volume and 4-Week Night Forecast](../outputs/figures/fig3_volume_and_forecast.png)

### Interactive Query Assistant ("Ask the Data")
Implemented in the fifth tab of [dashboard/app.py](../dashboard/app.py) (`Daytime Halo, Forecast & Ask Data`), supporting both natural-language questions (routed to live read-only SQLite queries against `data/processed/zippto.db`) and custom read-only `SELECT`/`WITH` SQL queries.
