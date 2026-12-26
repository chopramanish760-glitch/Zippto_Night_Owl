# Memorandum: Zippto Night Owl Strategic Decision

**To:** Chief Financial Officer, Zippto  
**From:** Data Analytics  
**Date:** November 2026 (Post-Week 16 Review)  
**Subject:** Retain Night Owl in Bengaluru & Mumbai at Paid Delivery Fee (INR 25); End Free-Delivery Subsidy; Pause/Consolidate Gurugram & Hyderabad  

---

## Executive Decision

**Do not shut down Night Owl uniformly, and do not continue the blanket free-delivery subsidy.**  
Zippto should immediately:
1. **End the free-delivery test (`INR 0 -> INR 25` night delivery fee)** across all cities.
2. **Continue 00:00–04:00 IST service in Bengaluru and Mumbai** (8 dark stores total), where paid-delivery unit economics are **already contribution-margin positive**.
3. **Pause or consolidate Gurugram and Hyderabad night stores** (currently 4 stores/city operating at ~23 orders/store-night vs. 37.1 break-even) until demand density justifies fixed store overhead (`INR 2,300/store-night`).

**Projected Financial Swing:** Shifting from the 8-week status quo (**`-INR 631,513`** loss, or `-INR 315.8K / 4 weeks`) to Bengaluru + Mumbai paid delivery generates **`+INR 67,564 / 4 weeks`** (`+INR 878K/year` annualized) across ~2,208 orders/week—a **`+INR 383K / 4-week` (`+INR 4.98M/year`) cash-flow improvement**.

---

## Three Core Pieces of Evidence

**1. Aggregate Night Losses Are Driven by the INR 0 Fee and Low-Density Cities, Not Broken Core Economics.**  
Across Weeks 9–16 (`29,343` night orders), Night Owl posted a contribution margin of **`-INR 21.52/order`** vs. **`+INR 97.17/order`** during the day (`cost_sheet.json` formula). However, separating paid (`control`, `INR 25` fee) from subsidized (`free_delivery`, `INR 0` fee) exposes two opposite realities:
- Under `free_delivery`, every city burns cash (**`-INR 32.91/order`** overall; `-INR 518,522` total loss = **82.1% of net night burn**), requiring `61.7 orders/store-night` just to break even.
- Under `control` (`INR 25` fee), variable margin before fixed store overhead is **`+INR 61.99/order`** (**`37.1 orders/store-night` break-even**). **Bengaluru (`+INR 10.58/order`, 45.0 orders/store-night)** and **Mumbai (`+INR 4.31/order`, 40.1 orders/store-night)** are already profitable, while **Gurugram (`-INR 37.14/order`, 23.4/night)** and **Hyderabad (`-INR 38.24/order`, 22.6/night)** account for **83.8% of total night losses**.

**2. Free Delivery's +14.85% Experiment Lift Was a Short-Lived Novelty Effect That Collapsed to Zero by Week 16.**  
Randomization across `42,000` users (`21,098` free delivery vs. `20,902` control) was well-balanced on city (`p = 0.49`) and pre-launch orders (`p = 0.83`). While free delivery lifted cumulative night orders/user by **`+14.85%`** (`0.7467` vs. `0.6501`, `p = 1.66e-10`), weekly lift decayed steadily at `-4.26 pp/week` (`p = 0.0022`): from **`+36.57%` in Week 9** and **`+27.19%` in Week 10** down to **`-0.03%` in Week 16** (`0.0842` vs. `0.0843`, `p = 0.994`). Paid control users actually showed higher Week 9 cohort retention in Week 16 (`33.5%` vs. `30.5%`).

**3. Night Users Build a Nighttime Repeat Habit (85.72%), Not a Daytime Ordering Halo.**  
Growth's hypothesis that midnight service boosts daytime ordering fails two empirical tests:
- **Experimental test:** `free_delivery` generated `+0.097` extra night orders/user yet showed no significant change in daytime orders (`3.454` vs. `3.421`, `+0.95%`, `p = 0.275`).
- **Difference-in-Differences test:** Comparing Weeks 9–16 vs. pre-launch Weeks 1–8, night adopters changed daytime ordering by `-0.015` orders/user vs. `+0.038` for non-night users (`DiD = -0.053`, `p = 0.089`). Weekly daytime order volume remained steady throughout all 16 weeks (`17,907/wk` pre vs. `18,048/wk` post), proving night orders are incremental at night rather than a daytime growth lever.

---

## Key Risks & Operational Guardrails

- **Refund Exposure Risk (Critical):** Night refund rate is **`2.72%` of GMV vs. `1.81%` during the day** (`+50%` higher). If Zippto absorbs 100% of refunded goods rather than recovering from suppliers, even Bengaluru control slips from `+INR 10.58` to `-INR 3.11/order` and Mumbai control from `+INR 4.31` to `-INR 9.21/order`. *Mitigation:* Audit night picking/cold-chain quality and restrict `NIGHT15` promo codes (`18%` usage) to baskets above `INR 650–700` (current night AOV is `INR 475` vs. `INR 575` day).
- **SLA Illusion:** Night on-time rate (`80.31%` vs. `66.58%` day) relies on relaxing the promise from `10` to `15` minutes; actual delivery averages `12.51 min` (`3.39 min` slower than day), with only `28.35%` delivered within 10 minutes.
- **Store Density Discipline:** If Gurugram or Hyderabad remains active via 1–2 consolidated hub stores instead of 4 stores, re-evaluate every 4 weeks against the `37.1 orders/store-night` break-even floor.
