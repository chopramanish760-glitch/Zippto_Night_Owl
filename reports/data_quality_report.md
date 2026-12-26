# Data Quality Audit & Cleaning Report

## Overview

Raw `orders.csv` contains **340,249 rows** spanning 16 weeks (`3 August 2026` to `22 November 2026 IST`, plus 6-hour lagged refund rows extending into early `23 November 2026 IST`). Five distinct real-world data issues were detected, quantified, and fixed before computing KPIs, unit economics, and experiment impacts.

| Step | Cleaning Transformation | Rows Before | Rows Removed | Rows After | Impact & Verification |
|---|---|---:|---:|---:|---|
| 0 | Raw `orders.csv` | 340,249 | 0 | 340,249 | `321,328` DELIVERED, `10,128` REFUNDED, `8,793` CANCELLED |
| 1 | Standardize city spellings | 340,249 | 0 | 340,249 | `102,359` rows (30.1%) normalized from 13 variants to 4 cities |
| 2 | Convert `legacy_pos` UTC to IST | 340,249 | 0 | 340,249 | `102,224` UTC rows (`...Z`) shifted `+05:30` to IST |
| 3 | Deduplicate on `order_id` | 340,249 | 3,702 | 336,547 | `1,133` exact + `2,569` cross-system/spelling duplicates |
| 4 | Remove QA test orders (`is_test`) | 336,547 | 900 | 335,647 | `917` raw test rows (`17` duplicate test rows dropped in Step 3) |
| 5 | Link & separate `REFUNDED` (`-R`) rows | 335,647 | 10,005 | 325,642 | Matched 1:1 to `DELIVERED` parent orders (`0` unmatched) |
| 6 | Exclude `CANCELLED` orders | 325,642 | 8,661 | **316,981** | Final cleaned `DELIVERED` order dataset (all 16 weeks) |

---

## Detailed Issue Breakdown

### 1. Mixed UTC and IST Timestamps (`source_system`)
- **Finding:** `legacy_pos` (`102,224` raw rows, 30.0%) records ISO-8601 UTC timestamps ending in `Z`, while `app` (`238,025` raw rows, 70.0%) records local IST timestamps without offset tags.
- **Why It Matters for Midnight Analysis:** Leaving `legacy_pos` in UTC misplaces orders by 5 hours 30 minutes—shifting evening orders (`18:30–22:29 UTC`, actually `00:00–03:59 IST`) out of the Night window and shifting early-morning orders (`00:00–03:59 UTC`, actually `05:30–09:29 IST`) into the Night window.
- **Verification:** After shifting `legacy_pos` by `+05:30`, pre-launch (Weeks 1–8) `DELIVERED` orders between `00:00–05:59 IST` drop to **zero** (`0` rows), and post-launch hourly distributions for `legacy_pos` and `app` align across all 24 hours (e.g., Hour 0 share: `7.18%` `legacy_pos` vs. `7.02%` `app`).

### 2. Non-Standard City Spellings & Whitespace (`city`)
- **Finding:** `13` raw city labels exist across `102,359` non-canonical rows:
  - **Bengaluru:** `Bengaluru` (`80,300`), `bengaluru ` (`11,624`, trailing space), `Bangalore` (`11,578`), `BLR` (`11,501`)
  - **Mumbai:** `Mumbai` (`72,839`), `Bombay` (`15,687`), `mumbai` (`15,577`)
  - **Gurugram:** `Gurugram` (`42,640`), `Gurgaon` (`9,228`), `gurugram` (`9,088`)
  - **Hyderabad:** `Hyderabad` (`42,111`), `hyderabad ` (`9,041`), `Hyd` (`9,035`)
- **Fix & Verification:** Trimmed whitespace and mapped all `13` values to the `4` canonical cities. Cross-table validation against `stores.csv`, `riders.csv`, and `customers.csv` showed **0 mismatches** across all `340,249` rows.

### 3. Duplicate Order Rows (`order_id`)
- **Finding:** Exact full-row deduplication (`df.duplicated()`) catches only **`1,133`** rows. However, **`3,702`** rows share a duplicate `order_id` (`3,477` `DELIVERED`, `123` `REFUNDED`, `102` `CANCELLED`; or `3,685` non-test + `17` test duplicates).
- **Root Cause:** The remaining **`2,569`** duplicates represent the same `order_id` logged across both `app` and `legacy_pos` (`1,547` pairs) or across differing city spellings (`app+app` / `legacy_pos+legacy_pos`).
- **Fix & Verification:** After city normalization and UTC-to-IST conversion, **0 pairs** had any conflict on customer, store, rider, timestamp, status, GMV, discount, delivery fee, or delivery duration (`keep='first'` and `keep='last'` produce 100% identical cleaned tables).

### 4. QA Test Orders (`is_test = True`)
- **Finding:** **`917`** raw rows (`900` unique `order_id`s: `870` `DELIVERED`, `30` `CANCELLED`, plus `17` duplicate rows) are flagged `is_test = True`. All carry `order_id` prefix `T0...`, `customer_id = 'C_TEST_QA'` (absent from `customers.csv` and `experiment_assignment.csv`), and `gmv = INR 1.00`.
- **Verification:** Checking all remaining non-test orders confirmed `0` orders with `gmv < INR 20` and `0` missing foreign keys across `customers`, `stores`, and `riders`.

### 5. Refunds as Negative Rows with +6h Lag (`status = 'REFUNDED'`)
- **Finding:** **`10,005`** unique `REFUNDED` rows (`10,128` raw before removing `123` duplicates) carry `order_id = <parent_id>-R`, negative GMV (`20%–100%` of parent GMV), `discount = 0`, `delivery_fee = 0`, and `created_at_ist` stamped **exactly `+360 minutes` (+6 hours)** after the parent order.
- **Why Linking by `order_id` Is Critical:** Because of the +6h timestamp shift:
  - **`1,357`** post-launch **night** orders (`00:00–03:59 IST`) have their `-R` refund row stamped during **day** hours (`06:00–09:59 IST`).
  - **`1,459`** post-launch **day** orders (`18:00–21:59 IST`) have their `-R` refund row stamped during **night** hours (`00:00–03:59 IST`).
  - **`33`** pre-launch evening orders (`27 Sep`) have refund rows stamped post-launch (`28 Sep`).
- **Fix:** Stripped `-R` from `order_id` and left-joined `refund_gmv = -refund.gmv` directly onto the parent `DELIVERED` order (`10,005 / 10,005` matched with `0` orphans).

### 6. Cancelled Orders (`status = 'CANCELLED'`)
- **Finding:** **`8,661`** unique non-test `CANCELLED` rows (`8,793` raw) have `delivered_minutes = NULL`. Per the brief ("delivered orders only"), cancelled orders are excluded from the `316,981` delivered orders table while retained in `orders_cleaned.parquet` for auditability.
