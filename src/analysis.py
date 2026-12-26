import json
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns


ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
TABLES_DIR = ROOT_DIR / "outputs" / "tables"
FIGURES_DIR = ROOT_DIR / "outputs" / "figures"


def load_processed():
    delivered = pd.read_parquet(PROCESSED_DIR / "delivered_orders.parquet")
    cleaned = pd.read_parquet(PROCESSED_DIR / "orders_cleaned.parquet")
    store_nights = pd.read_parquet(PROCESSED_DIR / "store_nights.parquet")
    customers = pd.read_csv(ROOT_DIR / "customers.csv")
    experiment = pd.read_csv(ROOT_DIR / "experiment_assignment.csv")
    stores = pd.read_csv(ROOT_DIR / "stores.csv")
    raw_orders = pd.read_csv(ROOT_DIR / "orders.csv")
    with open(TABLES_DIR / "data_quality_audit.json", "r", encoding="utf-8") as f:
        dq_audit = json.load(f)
    return delivered, cleaned, store_nights, customers, experiment, stores, raw_orders, dq_audit


def parse_sql_queries(sql_path: Path) -> list[dict]:
    text = sql_path.read_text(encoding="utf-8")
    blocks = []
    current_label = None
    current_lines = []
    for line in text.splitlines():
        if line.strip().startswith("-- Q"):
            if current_label and current_lines:
                blocks.append({"label": current_label, "sql": "\n".join(current_lines).strip()})
                current_lines = []
            current_label = line.strip().lstrip("- ").strip()
        elif current_label is not None:
            current_lines.append(line)
    if current_label and current_lines:
        blocks.append({"label": current_label, "sql": "\n".join(current_lines).strip()})
    return blocks


def compute_and_verify_12_questions(delivered, raw_orders, experiment, store_nights):
    post = delivered[delivered["is_since_launch"]].copy()
    night_post = post[post["is_night"]].copy()
    day_post = post[~post["is_night"]].copy()

    # Python calculations
    q1 = int(len(delivered))
    q2_df = (
        post.groupby("city_clean")
        .agg(
            delivered_orders=("order_id", "count"),
            gross_gmv=("gmv", "sum"),
            refunded_gmv=("refund_gmv", "sum"),
            net_gmv=("net_gmv", "sum"),
        )
        .sort_values("net_gmv", ascending=False)
        .reset_index()
    )
    q2_df["rank"] = np.arange(1, len(q2_df) + 1)

    q3 = float(100.0 * len(night_post) / len(post))
    q4_night = float(night_post["gmv"].mean())
    q4_day = float(day_post["gmv"].mean())
    q5_night = float(100.0 * night_post["on_time"].mean())
    q5_day = float(100.0 * day_post["on_time"].mean())

    # Q6 includes all store-nights (even zero-order nights)
    total_store_cost = float(store_nights["fixed_store_cost"].sum())
    q6_night = float(
        (
            (night_post["net_revenue"] - night_post["rider_cost_per_order"] - night_post["packaging_cost"]).sum()
            - total_store_cost
        )
        / len(night_post)
    )
    q6_day = float(day_post["contribution_margin"].mean())
    q6_night_net22 = float(night_post["contribution_margin_net_refund22"].mean())
    q6_day_net22 = float(day_post["contribution_margin_net_refund22"].mean())
    q6_night_fullref = float(night_post["contribution_margin_full_refund"].mean())
    q6_day_fullref = float(day_post["contribution_margin_full_refund"].mean())

    city_store_costs = store_nights.groupby("city")["fixed_store_cost"].sum()
    q7_df = (
        night_post.groupby("city_clean")
        .agg(
            night_orders=("order_id", "count"),
            var_cm_sum=("net_revenue", "sum"),
            rider_sum=("rider_cost_per_order", "sum"),
            pkg_sum=("packaging_cost", "sum"),
        )
    )
    q7_df["store_cost_sum"] = q7_df.index.map(city_store_costs)
    q7_df["cm_per_night_order"] = (
        q7_df["var_cm_sum"] - q7_df["rider_sum"] - q7_df["pkg_sum"] - q7_df["store_cost_sum"]
    ) / q7_df["night_orders"]
    q7_df = q7_df.sort_values("cm_per_night_order")

    cust_night_counts = night_post.groupby("customer_id")["order_id"].count()
    q8 = float(100.0 * (cust_night_counts >= 2).mean())

    q9_night = float(100.0 * night_post["refund_gmv"].sum() / night_post["gmv"].sum())
    q9_day = float(100.0 * day_post["refund_gmv"].sum() / day_post["gmv"].sum())

    q10_all = int(raw_orders.duplicated(subset=["order_id"]).sum())
    q10_non_test = int(raw_orders[~raw_orders["is_test"]].duplicated(subset=["order_id"]).sum())
    q10_exact = int(raw_orders.duplicated().sum())
    q11 = int((raw_orders["source_system"] == "legacy_pos").sum())

    grp_users = experiment.groupby("experiment_group")["customer_id"].count()
    grp_orders = night_post.groupby("experiment_group")["order_id"].count()
    q12_ctrl = float(grp_orders["control"] / grp_users["control"])
    q12_free = float(grp_orders["free_delivery"] / grp_users["free_delivery"])
    q12_lift = float((q12_free / q12_ctrl - 1.0) * 100.0)

    # Execute SQL queries against SQLite and verify exact agreement
    queries = parse_sql_queries(ROOT_DIR / "sql" / "02_business_questions.sql")
    sql_results = {}
    with sqlite3.connect(PROCESSED_DIR / "zippto.db") as conn:
        for q in queries:
            q_num = q["label"].split(":")[0]
            sql_results[q_num] = pd.read_sql_query(q["sql"], conn)

    # Assertions matching Python and SQL
    assert int(sql_results["Q1"].iloc[0, 0]) == q1
    assert np.allclose(sql_results["Q2"]["net_gmv"].values, q2_df["net_gmv"].values, atol=0.05)
    assert np.isclose(float(sql_results["Q3"]["night_order_share_pct"].iloc[0]), round(q3, 4), atol=1e-4)
    assert np.isclose(float(sql_results["Q4"].set_index("period").loc["Night", "aov_gmv"]), round(q4_night, 2), atol=0.01)
    assert np.isclose(float(sql_results["Q4"].set_index("period").loc["Day", "aov_gmv"]), round(q4_day, 2), atol=0.01)
    assert np.isclose(float(sql_results["Q5"].set_index("period").loc["Night", "on_time_pct"]), round(q5_night, 2), atol=0.01)
    assert np.isclose(float(sql_results["Q5"].set_index("period").loc["Day", "on_time_pct"]), round(q5_day, 2), atol=0.01)
    assert np.isclose(float(sql_results["Q6"].set_index("period").loc["Night", "contribution_margin_per_order"]), round(q6_night, 2), atol=0.01)
    assert np.isclose(float(sql_results["Q6"].set_index("period").loc["Day", "contribution_margin_per_order"]), round(q6_day, 2), atol=0.01)
    assert sql_results["Q7"].iloc[0]["city"] == q7_df.index[0]
    assert np.isclose(float(sql_results["Q8"]["night_repeat_rate_pct"].iloc[0]), round(q8, 2), atol=0.01)
    assert np.isclose(float(sql_results["Q9"].set_index("period").loc["Night", "refund_rate_pct"]), round(q9_night, 2), atol=0.01)
    assert np.isclose(float(sql_results["Q9"].set_index("period").loc["Day", "refund_rate_pct"]), round(q9_day, 2), atol=0.01)
    assert int(sql_results["Q10"]["duplicate_order_rows_removed"].iloc[0]) == q10_all
    assert int(sql_results["Q11"]["raw_utc_rows_by_source"].iloc[0]) == q11
    sql_q12 = sql_results["Q12"].set_index("experiment_group")
    assert np.isclose(float(sql_q12.loc["control", "night_orders_per_user"]), round(q12_ctrl, 4), atol=1e-4)
    assert np.isclose(float(sql_q12.loc["free_delivery", "night_orders_per_user"]), round(q12_free, 4), atol=1e-4)
    assert np.isclose(float(sql_q12["lift_pct"].iloc[0]), round(q12_lift, 2), atol=0.01)

    answers = {
        "q1_delivered_orders_16w": q1,
        "q2_net_gmv_by_city": q2_df.to_dict(orient="records"),
        "q3_night_share_pct": round(q3, 4),
        "q3_night_orders": int(len(night_post)),
        "q3_total_post_orders": int(len(post)),
        "q4_aov_night": round(q4_night, 2),
        "q4_aov_day": round(q4_day, 2),
        "q5_ontime_night_pct": round(q5_night, 2),
        "q5_ontime_day_pct": round(q5_day, 2),
        "q6_cm_night": round(q6_night, 2),
        "q6_cm_day": round(q6_day, 2),
        "q6_cm_night_net22_sensitivity": round(q6_night_net22, 2),
        "q6_cm_day_net22_sensitivity": round(q6_day_net22, 2),
        "q6_cm_night_full_refund_sensitivity": round(q6_night_fullref, 2),
        "q6_cm_day_full_refund_sensitivity": round(q6_day_fullref, 2),
        "q7_worst_city": str(q7_df.index[0]),
        "q7_worst_city_cm": round(float(q7_df["cm_per_night_order"].iloc[0]), 2),
        "q7_city_table": q7_df.reset_index().round(2).to_dict(orient="records"),
        "q8_night_repeat_rate_pct": round(q8, 2),
        "q8_night_customers": int(len(cust_night_counts)),
        "q8_repeat_customers": int((cust_night_counts >= 2).sum()),
        "q9_refund_rate_night_pct": round(q9_night, 2),
        "q9_refund_rate_day_pct": round(q9_day, 2),
        "q10_duplicates_removed_total": q10_all,
        "q10_duplicates_removed_non_test": q10_non_test,
        "q10_duplicates_exact_rows": q10_exact,
        "q11_raw_utc_rows": q11,
        "q12_control_night_orders_per_user": round(q12_ctrl, 4),
        "q12_free_delivery_night_orders_per_user": round(q12_free, 4),
        "q12_lift_pct": round(q12_lift, 2),
    }

    q_summary_rows = [
        {"q_num": 1, "question": "Delivered orders after cleaning (all 16 weeks)", "answer": f"{q1:,}"},
        {"q_num": 2, "question": "Net GMV by city since launch (ranked)", "answer": "; ".join([f"#{r['rank']} {r['city_clean']}: INR {r['net_gmv']:,.2f}" for r in answers["q2_net_gmv_by_city"]])},
        {"q_num": 3, "question": "Share of orders since launch that are night (%)", "answer": f"{q3:.2f}% ({len(night_post):,} / {len(post):,})"},
        {"q_num": 4, "question": "Average order value (GMV) since launch", "answer": f"Night: INR {q4_night:.2f} | Day: INR {q4_day:.2f}"},
        {"q_num": 5, "question": "On-time % since launch", "answer": f"Night: {q5_night:.2f}% (15-min SLA) | Day: {q5_day:.2f}% (10-min SLA)"},
        {"q_num": 6, "question": "Contribution margin per order since launch", "answer": f"Night: -INR {abs(q6_night):.2f} | Day: INR {q6_day:.2f}"},
        {"q_num": 7, "question": "City with most negative contribution margin per night order", "answer": f"{answers['q7_worst_city']} (-INR {abs(answers['q7_worst_city_cm']):.2f}/order)"},
        {"q_num": 8, "question": "Night repeat rate (>=2 night orders since launch)", "answer": f"{q8:.2f}% ({answers['q8_repeat_customers']:,} / {answers['q8_night_customers']:,})"},
        {"q_num": 9, "question": "Refund rate (refunded GMV % of GMV) since launch", "answer": f"Night: {q9_night:.2f}% | Day: {q9_day:.2f}%"},
        {"q_num": 10, "question": "Duplicate order rows removed", "answer": f"{q10_all:,} ({q10_non_test:,} non-test; {q10_exact:,} exact-row)"},
        {"q_num": 11, "question": "Raw rows with timestamps in UTC", "answer": f"{q11:,} (all legacy_pos)"},
        {"q_num": 12, "question": "Experiment: night orders/assigned user & % lift", "answer": f"Free Delivery: {q12_free:.4f} vs Control: {q12_ctrl:.4f} (+{q12_lift:.2f}% lift)"},
    ]
    pd.DataFrame(q_summary_rows).to_csv(TABLES_DIR / "12_questions_answers.csv", index=False)
    q2_df.to_csv(TABLES_DIR / "q2_city_net_gmv.csv", index=False)
    return answers


def compute_unit_economics(delivered, store_nights):
    post = delivered[delivered["is_since_launch"]].copy()
    night_post = post[post["is_night"]].copy()

    def agg_ue(df):
        return pd.Series({
            "orders": len(df),
            "avg_gmv": df["gmv"].mean(),
            "avg_discount": df["discount"].mean(),
            "avg_delivery_fee": df["delivery_fee"].mean(),
            "avg_gross_margin_goods": df["gross_margin_goods"].mean(),
            "avg_net_revenue": df["net_revenue"].mean(),
            "avg_rider_cost": df["rider_cost_per_order"].mean(),
            "avg_packaging_cost": df["packaging_cost"].mean(),
            "avg_night_store_cost": df["night_store_cost"].mean(),
            "avg_total_cost": df["total_cost"].mean(),
            "cm_per_order": df["contribution_margin"].mean(),
            "cm_per_order_net22": df["contribution_margin_net_refund22"].mean(),
            "cm_per_order_fullref": df["contribution_margin_full_refund"].mean(),
            "total_cm": df["contribution_margin"].sum(),
            "refund_rate_pct": 100.0 * df["refund_gmv"].sum() / df["gmv"].sum(),
            "on_time_pct": 100.0 * df["on_time"].mean(),
        })

    by_hour_band = post.groupby("hour_band", sort=False).apply(agg_ue, include_groups=False).reset_index()
    band_order = [
        "00:00-04:00 (Night)",
        "06:00-12:00 (Morning)",
        "12:00-17:00 (Afternoon)",
        "17:00-22:00 (Evening Peak)",
        "22:00-24:00 (Late Evening)",
    ]
    by_hour_band["hour_band"] = pd.Categorical(by_hour_band["hour_band"], categories=band_order, ordered=True)
    by_hour_band = by_hour_band.sort_values("hour_band")

    by_hour = post.groupby("hour_ist").apply(agg_ue, include_groups=False).reset_index()
    by_city_period = post.groupby(["period", "city_clean"]).apply(agg_ue, include_groups=False).reset_index()
    by_city_exp_night = night_post.groupby(["city_clean", "experiment_group"]).apply(agg_ue, include_groups=False).reset_index()
    by_exp_night = night_post.groupby("experiment_group").apply(agg_ue, include_groups=False).reset_index()
    by_store_night = night_post.groupby(["city_clean", "store_id"]).apply(agg_ue, include_groups=False).reset_index()
    by_store_night["orders_per_night"] = by_store_night["orders"] / 56.0

    # Break-even orders per store-night
    breakeven = []
    for grp, sub in night_post.groupby("experiment_group"):
        var_margin = float((sub["net_revenue"] - sub["rider_cost_per_order"] - sub["packaging_cost"]).mean())
        be_orders = 2300.0 / var_margin
        breakeven.append({
            "experiment_group": grp,
            "variable_margin_per_order": round(var_margin, 2),
            "breakeven_orders_per_store_night": round(be_orders, 2),
        })
    breakeven_df = pd.DataFrame(breakeven)

    by_hour_band.round(2).to_csv(TABLES_DIR / "ue_by_hour_band.csv", index=False)
    by_hour.round(2).to_csv(TABLES_DIR / "ue_by_hour.csv", index=False)
    by_city_period.round(2).to_csv(TABLES_DIR / "ue_by_city_period.csv", index=False)
    by_city_exp_night.round(2).to_csv(TABLES_DIR / "ue_night_by_city_exp.csv", index=False)
    by_exp_night.round(2).to_csv(TABLES_DIR / "ue_night_by_exp.csv", index=False)
    by_store_night.round(2).to_csv(TABLES_DIR / "ue_night_by_store.csv", index=False)
    breakeven_df.to_csv(TABLES_DIR / "ue_breakeven.csv", index=False)

    return {
        "by_hour_band": by_hour_band,
        "by_hour": by_hour,
        "by_city_period": by_city_period,
        "by_city_exp_night": by_city_exp_night,
        "by_exp_night": by_exp_night,
        "by_store_night": by_store_night,
        "breakeven": breakeven_df,
    }


def diff_ci_and_p(treatment_vals: pd.Series, control_vals: pd.Series, metric_name: str) -> dict:
    m_t = float(treatment_vals.mean())
    m_c = float(control_vals.mean())
    diff = m_t - m_c
    se = float(np.sqrt(treatment_vals.var(ddof=1) / len(treatment_vals) + control_vals.var(ddof=1) / len(control_vals)))
    ci_low = diff - 1.96 * se
    ci_high = diff + 1.96 * se
    t_stat, p_val = stats.ttest_ind(treatment_vals, control_vals, equal_var=False)
    _, mw_p = stats.mannwhitneyu(treatment_vals, control_vals, alternative="two-sided")
    lift_pct = (m_t / m_c - 1.0) * 100.0 if m_c != 0 else np.nan
    return {
        "metric": metric_name,
        "control_mean": round(m_c, 4),
        "free_delivery_mean": round(m_t, 4),
        "diff": round(diff, 4),
        "ci_95_low": round(ci_low, 4),
        "ci_95_high": round(ci_high, 4),
        "lift_pct": round(float(lift_pct), 2) if not np.isnan(lift_pct) else None,
        "t_stat": round(float(t_stat), 3),
        "p_value_welch": float(p_val),
        "p_value_mannwhitney": float(mw_p),
    }


def compute_experiment_analysis(delivered, customers, experiment):
    pre = delivered[~delivered["is_since_launch"]].copy()
    post = delivered[delivered["is_since_launch"]].copy()
    night_post = post[post["is_night"]].copy()
    day_post = post[~post["is_night"]].copy()

    # Build user-level dataset across all 42,000 assigned users
    pre_u = pre.groupby("customer_id").agg(
        pre_orders=("order_id", "count"),
        pre_gmv=("gmv", "sum"),
        pre_discount=("discount", "sum"),
    ).reset_index()

    post_n_u = night_post.groupby("customer_id").agg(
        night_orders=("order_id", "count"),
        night_gmv=("gmv", "sum"),
        night_net_gmv=("net_gmv", "sum"),
        night_net_rev=("net_revenue", "sum"),
        night_cm=("contribution_margin", "sum"),
        night_var_cm=("net_revenue", lambda s: (s - night_post.loc[s.index, "rider_cost_per_order"] - night_post.loc[s.index, "packaging_cost"]).sum()),
    ).reset_index()

    post_d_u = day_post.groupby("customer_id").agg(
        day_orders=("order_id", "count"),
        day_gmv=("gmv", "sum"),
        day_cm=("contribution_margin", "sum"),
    ).reset_index()

    users = customers.merge(experiment, on="customer_id", how="inner")
    users = users.merge(pre_u, on="customer_id", how="left")
    users = users.merge(post_n_u, on="customer_id", how="left")
    users = users.merge(post_d_u, on="customer_id", how="left")

    num_cols = [
        "pre_orders", "pre_gmv", "pre_discount",
        "night_orders", "night_gmv", "night_net_gmv", "night_net_rev", "night_cm", "night_var_cm",
        "day_orders", "day_gmv", "day_cm",
    ]
    users[num_cols] = users[num_cols].fillna(0.0)
    users["signup_days_prelaunch"] = (pd.Timestamp("2026-09-28") - pd.to_datetime(users["signup_date"])).dt.days
    users["night_converted"] = (users["night_orders"] > 0).astype(float)
    users["night_repeat_user"] = (users["night_orders"] >= 2).astype(float)
    users["treat"] = (users["experiment_group"] == "free_delivery").astype(int)

    # 1. Randomization balance check
    ctrl = users[users["experiment_group"] == "control"]
    free = users[users["experiment_group"] == "free_delivery"]

    balance_rows = []
    for col, label in [
        ("signup_days_prelaunch", "Signup tenure before launch (days)"),
        ("pre_orders", "Pre-launch orders per user (W1-W8)"),
        ("pre_gmv", "Pre-launch GMV per user (INR)"),
        ("pre_discount", "Pre-launch discount per user (INR)"),
    ]:
        res = diff_ci_and_p(free[col], ctrl[col], label)
        pooled_sd = np.sqrt(0.5 * (free[col].var(ddof=1) + ctrl[col].var(ddof=1)))
        res["std_mean_diff"] = round(float((free[col].mean() - ctrl[col].mean()) / pooled_sd), 4)
        balance_rows.append(res)

    ct_city = pd.crosstab(users["experiment_group"], users["city"])
    chi2_city, p_city, _, _ = stats.chi2_contingency(ct_city)
    srm_stat, srm_p = stats.chisquare([len(free), len(ctrl)], f_exp=[len(users) / 2, len(users) / 2])

    balance_df = pd.DataFrame(balance_rows)
    balance_df.to_csv(TABLES_DIR / "exp_randomization_balance.csv", index=False)

    # 2. Core experiment metrics (ITT, converters, order-level)
    itt_metrics = [
        diff_ci_and_p(free["night_converted"], ctrl["night_converted"], "Night conversion rate (any order)"),
        diff_ci_and_p(free["night_orders"], ctrl["night_orders"], "Night orders per assigned user"),
        diff_ci_and_p(free["night_gmv"], ctrl["night_gmv"], "Night GMV per assigned user (INR)"),
        diff_ci_and_p(free["night_net_rev"], ctrl["night_net_rev"], "Night net revenue per assigned user (INR)"),
        diff_ci_and_p(free["night_var_cm"], ctrl["night_var_cm"], "Night variable margin excl. store cost per user (INR)"),
        diff_ci_and_p(free["night_cm"], ctrl["night_cm"], "Night contribution margin per assigned user (INR)"),
        diff_ci_and_p(free["day_orders"], ctrl["day_orders"], "Day orders per assigned user (W9-W16 spillover)"),
        diff_ci_and_p(free["day_gmv"], ctrl["day_gmv"], "Day GMV per assigned user (INR)"),
    ]

    conv_ctrl = ctrl[ctrl["night_converted"] == 1]
    conv_free = free[free["night_converted"] == 1]
    itt_metrics.append(diff_ci_and_p(conv_free["night_orders"], conv_ctrl["night_orders"], "Night orders per ordering user (frequency)"))
    itt_metrics.append(diff_ci_and_p(conv_free["night_repeat_user"], conv_ctrl["night_repeat_user"], "Repeat rate among night users (>=2 orders)"))

    np_ctrl = night_post[night_post["experiment_group"] == "control"]
    np_free = night_post[night_post["experiment_group"] == "free_delivery"]
    itt_metrics.append(diff_ci_and_p(np_free["gmv"], np_ctrl["gmv"], "Night AOV (GMV per night order, INR)"))
    itt_metrics.append(diff_ci_and_p(np_free["contribution_margin"], np_ctrl["contribution_margin"], "Night contribution margin per order (INR)"))
    itt_metrics.append(diff_ci_and_p(np_free["on_time"].astype(float), np_ctrl["on_time"].astype(float), "Night on-time rate"))
    itt_metrics.append(diff_ci_and_p(np_free["refund_gmv"], np_ctrl["refund_gmv"], "Night refunded GMV per order (INR)"))

    exp_metrics_df = pd.DataFrame(itt_metrics)
    exp_metrics_df.to_csv(TABLES_DIR / "exp_core_metrics.csv", index=False)

    # Regression-adjusted ITT check (controlling for city, signup tenure, pre-launch orders)
    ols_unadj = smf.ols("night_orders ~ treat", data=users).fit(cov_type="HC1")
    ols_adj = smf.ols("night_orders ~ treat + C(city) + signup_days_prelaunch + pre_orders", data=users).fit(cov_type="HC1")

    # City-level ITT lift
    city_exp_rows = []
    for city, sub_u in users.groupby("city"):
        sc = sub_u[sub_u["experiment_group"] == "control"]
        sf = sub_u[sub_u["experiment_group"] == "free_delivery"]
        r = diff_ci_and_p(sf["night_orders"], sc["night_orders"], f"Night orders/user ({city})")
        r["city"] = city
        r["ctrl_users"] = len(sc)
        r["free_users"] = len(sf)
        city_exp_rows.append(r)
    pd.DataFrame(city_exp_rows).to_csv(TABLES_DIR / "exp_lift_by_city.csv", index=False)

    # 3. Weekly novelty effect readout (Weeks 9 to 16)
    n_ctrl_u = len(ctrl)
    n_free_u = len(free)
    weekly_rows = []
    for wk in range(9, 17):
        w_df = night_post[night_post["week_num"] == wk]
        wc = w_df[w_df["experiment_group"] == "control"]
        wf = w_df[w_df["experiment_group"] == "free_delivery"]

        # User-level counts in week wk across all assigned users
        c_counts = users.loc[users["experiment_group"] == "control", "customer_id"].map(
            wc.groupby("customer_id")["order_id"].count()
        ).fillna(0.0)
        f_counts = users.loc[users["experiment_group"] == "free_delivery", "customer_id"].map(
            wf.groupby("customer_id")["order_id"].count()
        ).fillna(0.0)

        diff = f_counts.mean() - c_counts.mean()
        se = np.sqrt(f_counts.var(ddof=1) / n_free_u + c_counts.var(ddof=1) / n_ctrl_u)
        _, p_wk = stats.ttest_ind(f_counts, c_counts, equal_var=False)
        lift = (f_counts.mean() / c_counts.mean() - 1.0) * 100.0
        lift_se_pct = 100.0 * se / c_counts.mean()

        weekly_rows.append({
            "week_num": wk,
            "control_orders": int(len(wc)),
            "free_delivery_orders": int(len(wf)),
            "control_orders_per_user": round(float(c_counts.mean()), 4),
            "free_delivery_orders_per_user": round(float(f_counts.mean()), 4),
            "diff_orders_per_user": round(float(diff), 4),
            "lift_pct": round(float(lift), 2),
            "lift_ci95_low_pct": round(float(lift - 1.96 * lift_se_pct), 2),
            "lift_ci95_high_pct": round(float(lift + 1.96 * lift_se_pct), 2),
            "p_value": float(p_wk),
            "control_aov": round(float(wc["gmv"].mean()), 2),
            "free_delivery_aov": round(float(wf["gmv"].mean()), 2),
            "control_cm_per_order": round(float(wc["contribution_margin"].mean()), 2),
            "free_delivery_cm_per_order": round(float(wf["contribution_margin"].mean()), 2),
        })
    weekly_exp_df = pd.DataFrame(weekly_rows)
    weekly_exp_df.to_csv(TABLES_DIR / "exp_weekly_novelty.csv", index=False)

    # Test linear decay slope of weekly lift
    slope, intercept, r_val, p_slope, std_err = stats.linregress(weekly_exp_df["week_num"], weekly_exp_df["lift_pct"])

    # 4. Cohort retention matrix
    first_wk = night_post.groupby("customer_id")["week_num"].min().rename("cohort_wk")
    np_coh = night_post.merge(first_wk, on="customer_id")
    coh_counts = np_coh.groupby(["cohort_wk", "week_num"])["customer_id"].nunique().unstack(fill_value=0)
    coh_pct = (coh_counts.div(coh_counts.values.diagonal(), axis=0) * 100.0).round(2)
    coh_pct.to_csv(TABLES_DIR / "night_cohort_retention_pct.csv")

    exp_summary = {
        "n_control": int(n_ctrl_u),
        "n_free_delivery": int(n_free_u),
        "srm_chi2": round(float(srm_stat), 4),
        "srm_p_value": round(float(srm_p), 4),
        "city_balance_chi2": round(float(chi2_city), 4),
        "city_balance_p_value": round(float(p_city), 4),
        "ols_unadjusted_coef": round(float(ols_unadj.params["treat"]), 5),
        "ols_unadjusted_se": round(float(ols_unadj.bse["treat"]), 5),
        "ols_adjusted_coef": round(float(ols_adj.params["treat"]), 5),
        "ols_adjusted_se": round(float(ols_adj.bse["treat"]), 5),
        "novelty_weekly_slope_pct_per_week": round(float(slope), 2),
        "novelty_slope_p_value": round(float(p_slope), 4),
        "novelty_slope_r2": round(float(r_val ** 2), 3),
    }
    return users, exp_metrics_df, weekly_exp_df, coh_pct, exp_summary


def compute_bonus_analyses(delivered, users):
    # Bonus 1: Do night users order more during the day too?
    users["is_night_adopter"] = users["night_orders"] > 0
    users["day_orders_delta"] = users["day_orders"] - users["pre_orders"]
    users["day_gmv_delta"] = users["day_gmv"] - users["pre_gmv"]

    non_n = users[~users["is_night_adopter"]]
    n_ad = users[users["is_night_adopter"]]

    did_orders = diff_ci_and_p(n_ad["day_orders_delta"], non_n["day_orders_delta"], "DiD: Post minus Pre day orders/user")
    did_gmv = diff_ci_and_p(n_ad["day_gmv_delta"], non_n["day_gmv_delta"], "DiD: Post minus Pre day GMV/user")

    users["night_freq_bucket"] = pd.cut(
        users["night_orders"],
        bins=[-1, 0, 1, 3, 1000],
        labels=["0 (Non-night)", "1 (Trial)", "2-3 (Moderate)", "4+ (Heavy)"],
    )
    bucket_df = (
        users.groupby("night_freq_bucket", observed=False)
        .agg(
            users=("customer_id", "count"),
            pre_day_orders=("pre_orders", "mean"),
            post_day_orders=("day_orders", "mean"),
            delta_day_orders=("day_orders_delta", "mean"),
            pre_day_gmv=("pre_gmv", "mean"),
            post_day_gmv=("day_gmv", "mean"),
        )
        .reset_index()
    )
    bucket_df.to_csv(TABLES_DIR / "bonus1_day_spillover_buckets.csv", index=False)

    # Also check weekly total day orders pre vs post launch
    weekly_totals = (
        delivered.groupby(["week_num", "is_night"])["order_id"]
        .count()
        .unstack(fill_value=0)
        .rename(columns={False: "day_orders", True: "night_orders"})
        .reset_index()
    )
    weekly_totals["total_orders"] = weekly_totals["day_orders"] + weekly_totals["night_orders"]
    weekly_totals.to_csv(TABLES_DIR / "weekly_orders_16w.csv", index=False)

    # Bonus 2: 4-Week Night Demand Forecast (Weeks 17-20)
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    post_night = delivered[delivered["is_since_launch"] & delivered["is_night"]].copy()
    daily_night = (
        post_night.groupby(["date_ist", "city_clean"])["order_id"]
        .count()
        .unstack(fill_value=0)
        .sort_index()
    )
    daily_night["Total"] = daily_night.sum(axis=1)
    daily_night.index = pd.to_datetime(daily_night.index)

    wk_city = post_night.groupby(["week_num", "city_clean"])["order_id"].count().unstack(fill_value=0)
    wk_city["Total"] = wk_city.sum(axis=1)

    # Model A (Primary): Damped Holt Exponential Smoothing on weekly total & per-city series (W9-W16)
    city_cols = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    w_total_series = wk_city["Total"].astype(float).reset_index(drop=True)
    holt_total = ExponentialSmoothing(w_total_series, trend="add", damped_trend=True).fit()
    holt_fc = holt_total.forecast(4).values
    resid_sd_wk = float(np.std(w_total_series.values - holt_total.fittedvalues.values, ddof=1))

    # Backtest Damped Holt on W9-W14 -> forecast W15-W16
    bt_holt = ExponentialSmoothing(w_total_series.iloc[:6], trend="add", damped_trend=True).fit()
    bt_holt_fc = bt_holt.forecast(2).values
    bt_holt_mape = float(np.mean(np.abs(w_total_series.iloc[6:8].values - bt_holt_fc) / w_total_series.iloc[6:8].values) * 100.0)

    # Model B (Benchmark): Steady-state DOW average over post-novelty Weeks 12-16 (35 days)
    steady_daily = daily_night.iloc[21:].copy()
    steady_daily["dow"] = steady_daily.index.dayofweek
    future_dates = pd.date_range("2026-11-23", "2026-12-20", freq="D")
    future_df = pd.DataFrame({"date": future_dates})
    future_df["week_num"] = ((future_df["date"] - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
    future_df["dow"] = future_df["date"].dt.dayofweek

    train_bt = steady_daily.iloc[:21]
    test_bt = steady_daily.iloc[21:]
    bt_dow = train_bt.groupby("dow")["Total"].mean()
    bt_pred = test_bt["dow"].map(bt_dow)
    bt_mape_daily = float(np.mean(np.abs(test_bt["Total"] - bt_pred) / test_bt["Total"]) * 100.0)
    bt_actual_wk = test_bt.groupby(np.arange(len(test_bt)) // 7)["Total"].sum()
    bt_pred_wk = bt_pred.groupby(np.arange(len(bt_pred)) // 7).sum()
    bt_mape_weekly = float(np.mean(np.abs(bt_actual_wk - bt_pred_wk) / bt_actual_wk) * 100.0)

    for c in city_cols:
        dow_means = steady_daily.groupby("dow")[c].mean()
        future_df[c] = future_df["dow"].map(dow_means)
    future_df["Total_DOW_Baseline"] = future_df[city_cols].sum(axis=1)

    wk_forecast = future_df.groupby("week_num")[city_cols + ["Total_DOW_Baseline"]].sum().reset_index()
    # Scale city shares to Damped Holt total forecast so city columns sum cleanly to Total_Damped_Holt
    city_shares = wk_forecast[city_cols].div(wk_forecast["Total_DOW_Baseline"], axis=0)
    wk_forecast["Total_Damped_Holt"] = np.round(holt_fc, 1)
    for c in city_cols:
        wk_forecast[c] = np.round(wk_forecast["Total_Damped_Holt"] * city_shares[c], 1)
    horizons = np.arange(1, 5)
    wk_forecast["PI95_Low"] = np.round(wk_forecast["Total_Damped_Holt"] - 1.96 * resid_sd_wk * np.sqrt(horizons), 0)
    wk_forecast["PI95_High"] = np.round(wk_forecast["Total_Damped_Holt"] + 1.96 * resid_sd_wk * np.sqrt(horizons), 0)

    # Recommended scenario: Bengaluru + Mumbai only, INR 25 delivery fee (control rate scaled to full user base)
    steady_post = post_night[post_night["week_num"] >= 12]
    ctrl_ben = steady_post[steady_post["city_clean"].eq("Bengaluru") & steady_post["experiment_group"].eq("control")]
    ctrl_mum = steady_post[steady_post["city_clean"].eq("Mumbai") & steady_post["experiment_group"].eq("control")]
    n_ctrl_users = int((users["experiment_group"] == "control").sum())
    n_all_users = len(users)
    ben_ctrl_wk_all = (len(ctrl_ben) / 5.0) * (n_all_users / n_ctrl_users)
    mum_ctrl_wk_all = (len(ctrl_mum) / 5.0) * (n_all_users / n_ctrl_users)
    rec_weekly_orders = round(ben_ctrl_wk_all + mum_ctrl_wk_all, 0)
    wk_forecast["Recommended_Policy_BenMum_Paid"] = rec_weekly_orders

    # Expected 4-week CM under status quo (Week 16 mix) vs recommended policy
    ben_ctrl_cm = float(post_night[post_night["city_clean"].eq("Bengaluru") & post_night["experiment_group"].eq("control")]["contribution_margin"].mean())
    mum_ctrl_cm = float(post_night[post_night["city_clean"].eq("Mumbai") & post_night["experiment_group"].eq("control")]["contribution_margin"].mean())
    rec_weekly_cm = ben_ctrl_wk_all * ben_ctrl_cm + mum_ctrl_wk_all * mum_ctrl_cm

    wk_forecast.round(1).to_csv(TABLES_DIR / "bonus2_night_forecast_4w.csv", index=False)
    future_df.round(2).to_csv(TABLES_DIR / "bonus2_daily_forecast_28d.csv", index=False)

    bonus_summary = {
        "bonus1_did_orders": did_orders,
        "bonus1_did_gmv": did_gmv,
        "bonus1_pre_avg_day_orders_wk": round(float(weekly_totals[weekly_totals["week_num"] <= 8]["day_orders"].mean()), 1),
        "bonus1_post_avg_day_orders_wk": round(float(weekly_totals[weekly_totals["week_num"] >= 9]["day_orders"].mean()), 1),
        "bonus2_steady_state_wk12_16_mean": round(float(wk_city.loc[12:16, "Total"].mean()), 1),
        "bonus2_holt_4w_total": round(float(wk_forecast["Total_Damped_Holt"].sum()), 0),
        "bonus2_dow_4w_total": round(float(wk_forecast["Total_DOW_Baseline"].sum()), 0),
        "bonus2_holt_backtest_mape_pct": round(bt_holt_mape, 2),
        "bonus2_backtest_daily_mape_pct": round(bt_mape_daily, 2),
        "bonus2_backtest_weekly_mape_pct": round(bt_mape_weekly, 2),
        "bonus2_weekly_resid_sd": round(resid_sd_wk, 1),
        "bonus2_recommended_ben_mum_paid_per_week": float(rec_weekly_orders),
        "bonus2_recommended_ben_mum_paid_4w_cm_inr": round(float(rec_weekly_cm * 4), 2),
    }
    return bonus_summary, weekly_totals, wk_forecast, daily_night


def generate_figures(ue, exp_weekly, coh_pct, weekly_totals, wk_forecast, daily_night):
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", font_scale=1.0)

    # Figure 1: Unit Economics Waterfall / Breakdown (Night vs Day & Night by City x Group)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2))
    hb = ue["by_hour_band"].copy()
    colors_hb = ["#d62728" if v < 0 else "#1f77b4" for v in hb["cm_per_order"]]
    axes[0].barh(hb["hour_band"].astype(str), hb["cm_per_order"], color=colors_hb, alpha=0.88)
    axes[0].axvline(0, color="black", linewidth=1)
    for i, v in enumerate(hb["cm_per_order"]):
        offset = -3 if v < 0 else 2
        ha = "right" if v < 0 else "left"
        axes[0].text(v + offset, i, f"INR {v:.1f}", va="center", ha=ha, fontsize=9, fontweight="bold")
    axes[0].set_xlim(-55, 130)
    axes[0].set_title("Contribution Margin per Order by Hour Band")
    axes[0].set_xlabel("Contribution Margin (INR / order)")
    axes[0].invert_yaxis()

    ce = ue["by_city_exp_night"].copy()
    piv_ce = ce.pivot(index="city_clean", columns="experiment_group", values="cm_per_order").loc[["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]]
    x = np.arange(len(piv_ce))
    w = 0.36
    b1 = axes[1].bar(x - w / 2, piv_ce["control"], width=w, label="Control (INR 25 Fee)", color="#2ca02c", alpha=0.88)
    b2 = axes[1].bar(x + w / 2, piv_ce["free_delivery"], width=w, label="Free Delivery (INR 0 Fee)", color="#d62728", alpha=0.88)
    axes[1].axhline(0, color="black", linewidth=1)
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            va = "bottom" if h >= 0 else "top"
            dy = 1.5 if h >= 0 else -1.5
            axes[1].text(bar.get_x() + bar.get_width() / 2, h + dy, f"{h:.1f}", ha="center", va=va, fontsize=8.5, fontweight="bold")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(piv_ce.index)
    axes[1].set_ylim(-78, 24)
    axes[1].set_title("Night Contribution Margin: City x Experiment Group")
    axes[1].set_ylabel("Contribution Margin (INR / night order)")
    axes[1].legend(frameon=True)
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "fig1_unit_economics.png", dpi=200)
    plt.close()

    # Figure 2: Novelty Effect Decay (Weekly Orders/User and Lift %)
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    axes[0].plot(exp_weekly["week_num"], exp_weekly["free_delivery_orders_per_user"], marker="o", linewidth=2.2, color="#d62728", label="Free Delivery (INR 0)")
    axes[0].plot(exp_weekly["week_num"], exp_weekly["control_orders_per_user"], marker="s", linewidth=2.2, color="#1f77b4", label="Control (INR 25)")
    axes[0].set_title("Weekly Night Orders per Assigned User (Weeks 9-16)")
    axes[0].set_xlabel("Week Number")
    axes[0].set_ylabel("Night Orders / Assigned User")
    axes[0].set_ylim(0.06, 0.12)
    axes[0].legend(frameon=True)

    axes[1].plot(exp_weekly["week_num"], exp_weekly["lift_pct"], marker="o", linewidth=2.2, color="#9467bd", label="Observed Lift (%)")
    axes[1].fill_between(exp_weekly["week_num"], exp_weekly["lift_ci95_low_pct"], exp_weekly["lift_ci95_high_pct"], color="#9467bd", alpha=0.18, label="95% CI")
    axes[1].axhline(0, color="black", linestyle="--", linewidth=1)
    for _, row in exp_weekly.iterrows():
        axes[1].text(row["week_num"], row["lift_pct"] + 2.2, f"{row['lift_pct']:+.1f}%", ha="center", fontsize=8.5)
    axes[1].set_title("Free Delivery Lift Decay (Novelty Effect)")
    axes[1].set_xlabel("Week Number")
    axes[1].set_ylabel("Lift vs Control (%)")
    axes[1].set_ylim(-14, 52)
    axes[1].legend(frameon=True)
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "fig2_experiment_novelty.png", dpi=200)
    plt.close()

    # Figure 3: 16-Week Volume & 4-Week Night Forecast
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    axes[0].bar(weekly_totals["week_num"], weekly_totals["day_orders"], label="Day Orders", color="#4c78a8", alpha=0.85)
    axes[0].bar(weekly_totals["week_num"], weekly_totals["night_orders"], bottom=weekly_totals["day_orders"], label="Night Orders (00-04 IST)", color="#f58518", alpha=0.92)
    axes[0].axvline(8.5, color="black", linestyle="--", linewidth=1)
    axes[0].text(8.65, 22200, "Night Launch (W9)", fontsize=9, fontweight="bold")
    axes[0].set_title("16-Week Order Volume: Day Stability + Night Incrementality")
    axes[0].set_xlabel("Week Number")
    axes[0].set_ylabel("Delivered Orders")
    axes[0].set_ylim(0, 24500)
    axes[0].legend(frameon=True)

    hist_wk = weekly_totals[weekly_totals["week_num"] >= 9][["week_num", "night_orders"]]
    last_w16 = hist_wk.iloc[-1]
    fc_plot_x = np.concatenate([[last_w16["week_num"]], wk_forecast["week_num"].values])
    fc_plot_y = np.concatenate([[last_w16["night_orders"]], wk_forecast["Total_Damped_Holt"].values])
    axes[1].plot(hist_wk["week_num"], hist_wk["night_orders"], marker="o", linewidth=2.2, color="#1f77b4", label="Actual Night Orders (W9-W16)")
    axes[1].plot(fc_plot_x, fc_plot_y, marker="s", linestyle="--", linewidth=2.2, color="#ff7f0e", label="Damped Holt Forecast (W17-W20)")
    axes[1].fill_between(wk_forecast["week_num"], wk_forecast["PI95_Low"], wk_forecast["PI95_High"], color="#ff7f0e", alpha=0.2, label="95% Prediction Interval")
    axes[1].plot(wk_forecast["week_num"], wk_forecast["Recommended_Policy_BenMum_Paid"], marker="^", linestyle=":", linewidth=2.2, color="#2ca02c", label="Recommended: Ben+Mum Paid")
    axes[1].set_title("4-Week Night Order Forecast (Weeks 17-20)")
    axes[1].set_xlabel("Week Number")
    axes[1].set_ylabel("Weekly Night Orders")
    axes[1].set_xticks(list(range(9, 21)))
    axes[1].set_ylim(1800, 4400)
    axes[1].legend(frameon=True, fontsize=8.5)
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "fig3_volume_and_forecast.png", dpi=200)
    plt.close()


def main():
    delivered, cleaned, store_nights, customers, experiment, stores, raw_orders, dq_audit = load_processed()
    answers = compute_and_verify_12_questions(delivered, raw_orders, experiment, store_nights)
    ue = compute_unit_economics(delivered, store_nights)
    users, exp_metrics, exp_weekly, coh_pct, exp_summary = compute_experiment_analysis(delivered, customers, experiment)
    bonus_summary, weekly_totals, wk_forecast, daily_night = compute_bonus_analyses(delivered, users)
    generate_figures(ue, exp_weekly, coh_pct, weekly_totals, wk_forecast, daily_night)

    full_summary = {
        "data_quality": dq_audit,
        "twelve_questions": answers,
        "experiment_summary": exp_summary,
        "bonus_summary": bonus_summary,
    }
    with open(TABLES_DIR / "full_analysis_summary.json", "w", encoding="utf-8") as f:
        json.dump(full_summary, f, indent=2)

    print("All analysis tables, SQL cross-checks, and figures generated successfully.")
    print(pd.read_csv(TABLES_DIR / "12_questions_answers.csv").to_string(index=False))


if __name__ == "__main__":
    main()
