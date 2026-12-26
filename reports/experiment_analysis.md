# Free-Delivery Experiment Readout

## 1. Experiment Design & Randomization Integrity

In Week 9 (`28 September 2026`), all **`42,000`** customers were assigned to either **`free_delivery`** (`21,098` users, `50.23%`, `INR 0` night delivery fee) or **`control`** (`20,902` users, `49.77%`, `INR 25` night delivery fee). Daytime orders (`06:00–23:59 IST`) remained at `INR 15` delivery fee for both groups.

### Balance & Sample Ratio Checks
- **Sample Ratio Check:** `21,098` vs. `20,902` (`50.23%` vs. `49.77%`, chi-square = `0.91`, `p = 0.3389`) — passes 50/50 split check.
- **City Distribution:** Chi-square across the 4 cities = `2.41` (`p = 0.4925`) — fully balanced.
- **Pre-Launch Behavioral Balance (Weeks 1–8):**

| Pre-Launch Metric (W1–W8) | Control Mean | Free Delivery Mean | Diff | Std. Mean Diff | Welch p-value |
|---|---:|---:|---:|---:|---:|
| Pre-launch orders / user | 3.4141 | 3.4076 | -0.0065 | -0.0021 | 0.8257 |
| Pre-launch GMV / user (INR) | 1,972.91 | 1,961.78 | -11.13 | -0.0061 | 0.5337 |
| Pre-launch discount / user (INR) | 40.53 | 40.24 | -0.30 | -0.0050 | 0.6093 |
| Signup tenure pre-launch (days) | 256.57 | 253.62 | -2.95 | -0.0255 | 0.0088 |

*Note on `signup_days`:* Although a minor `-2.95` day (`-0.0255 SD`) tenure difference reached nominal `p = 0.0088` due to large N, OLS regression controlling for city, signup tenure, and pre-launch orders produces a virtually identical treatment estimate (`0.09683`, `SE = 0.01512`) vs. unadjusted (`0.09658`, `SE = 0.01511`).

---

## 2. Intent-to-Treat (ITT) & Order-Level Impact (Weeks 9–16)

| Metric | Control (`n=20,902`) | Free Delivery (`n=21,098`) | Diff [95% CI] | Lift (%) | Welch p-value |
|---|---:|---:|---:|---:|---:|
| Night conversion rate (any order) | 21.18% | 21.53% | +0.35 pp [-0.43, +1.14] | +1.67% | 0.3773 |
| **Night orders / assigned user** | **0.6501** | **0.7467** | **+0.0966 [+0.0670, +0.1262]** | **+14.85%** | **1.66e-10** |
| Night GMV / assigned user (INR) | 308.51 | 355.09 | +46.57 [+32.03, +61.11] | +15.10% | 3.47e-10 |
| Night net revenue / user (INR) | 82.56 | 76.36 | -6.20 [-9.67, -2.73] | -7.51% | 0.0005 |
| Night contribution margin / user (INR) | -5.41 | -24.58 | -19.17 [-20.50, -17.84] | -354.6% worse | 4.88e-174 |
| Day orders / user (W9–W16 spillover) | 3.4213 | 3.4539 | +0.0326 [-0.0260, +0.0912] | +0.95% | 0.2752 |
| Night orders / ordering user (frequency) | 3.0703 | 3.4685 | +0.3982 [+0.3291, +0.4674] | +12.97% | 2.17e-29 |
| Repeat rate among night users (>=2) | 83.26% | 88.11% | +4.85 pp [+3.41, +6.30] | +5.83% | 5.34e-11 |
| Night AOV (INR / order) | 474.54 | 475.54 | +0.99 [-4.19, +6.18] | +0.21% | 0.7072 |
| Night CM / order (INR) | -8.31 | -32.91 | -24.60 [-25.89, -23.31] | -295.8% worse | 9.31e-299 |
| Night on-time rate (%) | 80.26% | 80.36% | +0.10 pp [-0.81, +1.02] | +0.13% | 0.8225 |

**Key Mechanism:** Free delivery did **not** meaningfully expand the user base (conversion `21.53%` vs. `21.18%`, `p = 0.377`) or change basket size (`INR 475.54` vs. `474.54`, `p = 0.707`). Instead, it pushed existing night adopters to order slightly more often (`3.47` vs. `3.07` orders) while forfeiting `INR 25/order` in delivery fee revenue—reducing net revenue per user by `7.51%` and blowing up night CM losses by `3.5x`.

---

## 3. Novelty Effect Decay Across Weeks 9–16

| Week | Control Orders | Free Delivery Orders | Control / User | Free / User | Lift (%) [95% CI] | p-value |
|---:|---:|---:|---:|---:|---:|---:|
| 9 | 1,659 | 2,287 | 0.0794 | 0.1084 | **+36.57%** [+28.02%, +45.13%] | 5.61e-17 |
| 10 | 1,649 | 2,117 | 0.0789 | 0.1003 | **+27.19%** [+18.90%, +35.48%] | 1.31e-10 |
| 11 | 1,779 | 2,012 | 0.0851 | 0.0954 | **+12.05%** [+4.29%, +19.80%] | 0.0023 |
| 12 | 1,652 | 1,908 | 0.0790 | 0.0904 | **+14.42%** [+6.47%, +22.38%] | 0.0004 |
| 13 | 1,675 | 1,863 | 0.0801 | 0.0883 | **+10.19%** [+2.31%, +18.07%] | 0.0112 |
| 14 | 1,703 | 1,934 | 0.0815 | 0.0917 | **+12.51%** [+4.68%, +20.34%] | 0.0017 |
| 15 | 1,711 | 1,856 | 0.0819 | 0.0880 | **+7.47%** [-0.37%, +15.31%] | 0.0620 |
| **16** | **1,761** | **1,777** | **0.0843** | **0.0842** | **-0.03%** [-7.50%, +7.44%] | **0.9940** |

Linear trend regression of weekly lift shows a steep, statistically significant decay of **`-4.26 percentage points per week`** (`R^2 = 0.814`, `p = 0.0022`). By Week 16, free delivery and control orders per user converged (`0.0842` vs. `0.0843`), proving the cumulative `+14.85%` lift was a transient launch-novelty effect.

---

## 4. Could the Experiment Result Be Wrong? (Walkthrough Critical Review)

1. **Aggregate Horizon Bias:** Reporting only the 8-week cumulative lift (`+14.85%`) overstates steady-state demand lift because Weeks 9–10 (`+36.6%` / `+27.2%`) pull up an effect that has fallen to `0%` by Week 16.
2. **SUTVA / Network Interference:** Both groups share the same 16 dark stores and 240 riders (`60/city`). In practice, free delivery surged Week 9 demand (`2,287` vs. `1,659`), though night on-time rate (`80.36%` vs. `80.26%`) and store-night averages showed minimal congestion dilution.
3. **Price Elasticity Asymmetry on Removal:** Users habituated to `INR 0` may experience a temporary negative shock ("sticker shock") when `INR 25` is introduced, even though `control` users maintained `~0.084` orders/user/week and `33.5%` Week-9-to-16 cohort retention without any subsidy.
