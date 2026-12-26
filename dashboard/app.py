import json
import re
import sqlite3
from pathlib import Path
import altair as alt
import pandas as pd
import streamlit as st


ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
TABLES_DIR = ROOT_DIR / "outputs" / "tables"
SQL_PATH = ROOT_DIR / "sql" / "02_business_questions.sql"
DB_PATH = PROCESSED_DIR / "zippto.db"


st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner="Initializing local SQLite database...")
def ensure_sqlite_db() -> Path:
    if DB_PATH.exists():
        return DB_PATH
    import sys
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))
    from src.clean_data import build_clean_dataset
    build_clean_dataset()
    return DB_PATH


@st.cache_data(show_spinner=False)
def load_dashboard_data():
    ensure_sqlite_db()
    cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city_clean",
        "created_at_ist", "hour_ist", "date_ist", "week_num", "is_since_launch",
        "is_night", "period", "hour_band", "gmv", "discount", "delivery_fee",
        "promo_code", "promised_minutes", "delivered_minutes", "on_time",
        "refund_gmv", "net_gmv", "is_refunded", "rider_cost_per_order",
        "packaging_cost", "night_store_cost", "net_revenue", "total_cost",
        "contribution_margin", "contribution_margin_net_refund22",
        "contribution_margin_full_refund", "experiment_group", "night_enabled",
    ]
    delivered = pd.read_parquet(PROCESSED_DIR / "delivered_orders.parquet", columns=cols)
    store_nights = pd.read_parquet(PROCESSED_DIR / "store_nights.parquet")
    with open(TABLES_DIR / "full_analysis_summary.json", "r", encoding="utf-8") as f:
        summary = json.load(f)
    tables = {
        "dq": pd.read_csv(TABLES_DIR / "data_quality_summary.csv"),
        "q12": pd.read_csv(TABLES_DIR / "12_questions_answers.csv"),
        "exp_balance": pd.read_csv(TABLES_DIR / "exp_randomization_balance.csv"),
        "exp_metrics": pd.read_csv(TABLES_DIR / "exp_core_metrics.csv"),
        "exp_city": pd.read_csv(TABLES_DIR / "exp_lift_by_city.csv"),
        "exp_weekly": pd.read_csv(TABLES_DIR / "exp_weekly_novelty.csv"),
        "cohort_pct": pd.read_csv(TABLES_DIR / "night_cohort_retention_pct.csv"),
        "weekly_orders": pd.read_csv(TABLES_DIR / "weekly_orders_16w.csv"),
        "bonus1_buckets": pd.read_csv(TABLES_DIR / "bonus1_day_spillover_buckets.csv"),
        "bonus2_forecast": pd.read_csv(TABLES_DIR / "bonus2_night_forecast_4w.csv"),
        "ue_breakeven": pd.read_csv(TABLES_DIR / "ue_breakeven.csv"),
    }
    return delivered, store_nights, summary, tables


@st.cache_data(show_spinner=False)
def load_sql_blocks():
    text = SQL_PATH.read_text(encoding="utf-8")
    blocks = []
    cur_title = None
    cur_lines = []
    for line in text.splitlines():
        if line.strip().startswith("-- Q"):
            if cur_title and cur_lines:
                blocks.append((cur_title, "\n".join(cur_lines).strip()))
                cur_lines = []
            cur_title = line.strip().lstrip("- ").strip()
        elif cur_title is not None:
            cur_lines.append(line)
    if cur_title and cur_lines:
        blocks.append((cur_title, "\n".join(cur_lines).strip()))
    return blocks


def run_readonly_sql(query: str) -> pd.DataFrame:
    db_path = ensure_sqlite_db()
    cleaned = query.strip().rstrip(";")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, flags=re.IGNORECASE):
        raise ValueError("Only read-only SELECT / WITH queries are permitted.")
    forbidden = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|ATTACH|PRAGMA|CREATE|REPLACE)\b", re.IGNORECASE)
    if forbidden.search(cleaned):
        raise ValueError("Write or schema-modifying keywords are not allowed.")
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
        return pd.read_sql_query(cleaned, conn)


def resolve_natural_language_question(question: str) -> tuple[str, str, pd.DataFrame]:
    q = question.lower().strip()

    if any(k in q for k in ["duplicate", "utc", "test order", "clean", "data quality"]):
        sql = """
        SELECT
            COUNT(*) AS raw_rows,
            COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows,
            SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS utc_rows,
            SUM(CASE WHEN is_test = 1 THEN 1 ELSE 0 END) AS raw_test_rows,
            (SELECT COUNT(*) FROM delivered_orders) AS clean_delivered_orders
        FROM raw_orders;
        """.strip()
        df = run_readonly_sql(sql)
        r = df.iloc[0]
        answer = (
            f"From **{int(r['raw_rows']):,}** raw rows, we removed **{int(r['duplicate_order_rows']):,}** duplicate `order_id` rows "
            f"and **{int(r['raw_test_rows']):,}** raw QA test rows (`900` unique), converted **{int(r['utc_rows']):,}** UTC `legacy_pos` timestamps to IST, "
            f"and isolated **{int(r['clean_delivered_orders']):,}** cleaned delivered orders."
        )
        return answer, sql, df

    if any(k in q for k in ["novelty", "week 16", "decay", "experiment", "free delivery", "lift"]):
        sql = """
        WITH grp AS (
            SELECT experiment_group, COUNT(*) AS assigned_users
            FROM experiment_assignment
            GROUP BY experiment_group
        )
        SELECT
            d.week_num,
            d.experiment_group,
            COUNT(*) AS night_orders,
            ROUND(1.0 * COUNT(*) / g.assigned_users, 4) AS orders_per_user,
            ROUND(AVG(d.contribution_margin), 2) AS cm_per_order
        FROM delivered_orders d
        JOIN grp g ON d.experiment_group = g.experiment_group
        WHERE d.is_since_launch = 1 AND d.is_night = 1
        GROUP BY d.week_num, d.experiment_group, g.assigned_users
        ORDER BY d.week_num, d.experiment_group;
        """.strip()
        df = run_readonly_sql(sql)
        piv = df.pivot(index="week_num", columns="experiment_group", values="orders_per_user")
        piv["lift_pct"] = (piv["free_delivery"] / piv["control"] - 1.0) * 100.0
        w9 = piv.loc[9, "lift_pct"]
        w16 = piv.loc[16, "lift_pct"]
        answer = (
            f"Overall experiment lift in night orders/user is **+14.85%** (`0.7467` vs `0.6501`), "
            f"but weekly lift decayed from **+{w9:.2f}%** in Week 9 to **{w16:+.2f}%** in Week 16—confirming a temporary novelty effect."
        )
        return answer, sql, df

    if any(k in q for k in ["city", "hyderabad", "gurugram", "bengaluru", "mumbai", "worst", "negative"]):
        sql = """
        SELECT
            city_clean AS city,
            COUNT(*) AS night_orders,
            ROUND(SUM(net_gmv), 2) AS night_net_gmv,
            ROUND(AVG(gmv), 2) AS night_aov,
            ROUND(AVG(night_store_cost), 2) AS avg_store_cost,
            ROUND(AVG(contribution_margin), 2) AS cm_per_night_order,
            ROUND(SUM(contribution_margin), 2) AS total_night_cm
        FROM delivered_orders
        WHERE is_since_launch = 1 AND is_night = 1
        GROUP BY city_clean
        ORDER BY cm_per_night_order ASC;
        """.strip()
        df = run_readonly_sql(sql)
        worst = df.iloc[0]
        best = df.iloc[-1]
        answer = (
            f"**{worst['city']}** has the most negative night contribution margin at **-INR {abs(worst['cm_per_night_order']):.2f}/order** "
            f"(total: -INR {abs(worst['total_night_cm']):,.0f}), followed closely by Gurugram. "
            f"**{best['city']}** is closest to break-even overall at **-INR {abs(best['cm_per_night_order']):.2f}/order** "
            f"(and is **+INR 10.58/order** in the paid-delivery control group)."
        )
        return answer, sql, df

    if any(k in q for k in ["store", "dark store", "sben", "shyd", "sgur", "smum"]):
        sql = """
        SELECT
            city_clean AS city,
            store_id,
            COUNT(*) AS night_orders,
            ROUND(COUNT(*) / 56.0, 2) AS orders_per_night,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(AVG(contribution_margin), 2) AS cm_per_order,
            ROUND(SUM(contribution_margin), 2) AS total_cm
        FROM delivered_orders
        WHERE is_since_launch = 1 AND is_night = 1
        GROUP BY city_clean, store_id
        ORDER BY cm_per_order DESC;
        """.strip()
        df = run_readonly_sql(sql)
        pos = df[df["cm_per_order"] > 0]
        answer = (
            f"Only **{len(pos)}** of 16 night-enabled stores (`{', '.join(pos['store_id'].tolist())}`) is marginally positive across mixed groups "
            f"(`46.21` orders/store-night). Gurugram and Hyderabad stores average only `22.1–23.9` orders/store-night versus the `37.1` paid-delivery break-even."
        )
        return answer, sql, df

    if any(k in q for k in ["promo", "discount", "night15", "save15"]):
        sql = """
        SELECT
            period,
            COALESCE(promo_code, 'NO_PROMO') AS promo_code,
            COUNT(*) AS orders,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(AVG(discount), 2) AS avg_discount,
            ROUND(AVG(contribution_margin), 2) AS cm_per_order
        FROM delivered_orders
        WHERE is_since_launch = 1
        GROUP BY period, promo_code
        ORDER BY period DESC, orders DESC;
        """.strip()
        df = run_readonly_sql(sql)
        answer = (
            "Promo codes mirror the time window: `NIGHT15` is used exclusively on night orders (~18.1% share) "
            "and `SAVE15` exclusively on day orders (~17.9% share), with discounts averaging ~INR 60 when applied."
        )
        return answer, sql, df

    if any(k in q for k in ["cancel", "status"]):
        sql = """
        SELECT
            status,
            COUNT(*) AS cleaned_rows,
            ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM cleaned_orders), 2) AS share_pct
        FROM cleaned_orders
        GROUP BY status
        ORDER BY cleaned_rows DESC;
        """.strip()
        df = run_readonly_sql(sql)
        answer = (
            "Across the 335,647 unique non-test records, **316,981** (94.44%) were `DELIVERED`, "
            "**10,005** (2.98%) were `REFUNDED` adjustment rows, and **8,661** (2.58%) were `CANCELLED`."
        )
        return answer, sql, df

    if any(k in q for k in ["repeat", "loyal", "retention"]):
        sql = """
        WITH cust_night AS (
            SELECT customer_id, COUNT(*) AS night_orders
            FROM delivered_orders
            WHERE is_since_launch = 1 AND is_night = 1
            GROUP BY customer_id
        )
        SELECT
            COUNT(*) AS night_customers,
            SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
            ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_pct,
            ROUND(AVG(night_orders), 2) AS avg_night_orders_per_customer
        FROM cust_night;
        """.strip()
        df = run_readonly_sql(sql)
        r = df.iloc[0]
        answer = (
            f"Of **{int(r['night_customers']):,}** customers with at least one night order since launch, "
            f"**{int(r['repeat_customers']):,}** placed 2 or more (**{r['repeat_rate_pct']}%** repeat rate), "
            f"averaging **{r['avg_night_orders_per_customer']}** night orders per night customer."
        )
        return answer, sql, df

    if any(k in q for k in ["forecast", "predict", "week 17", "week 18", "next 4", "demand"]):
        sql = """
        SELECT
            week_num,
            city_clean AS city,
            COUNT(*) AS night_orders,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(AVG(contribution_margin), 2) AS cm_per_order
        FROM delivered_orders
        WHERE is_since_launch = 1 AND is_night = 1
        GROUP BY week_num, city_clean
        ORDER BY week_num, city_clean;
        """.strip()
        df = run_readonly_sql(sql)
        answer = (
            "Weeks 9–16 weekly night demand tapered from **3,946** (W9) to **3,538** (W16). "
            "Damped Holt Exponential Smoothing projects **13,892** status-quo night orders over Weeks 17–20 "
            "(`3,495 -> 3,454`/wk; backtest MAPE `1.53%`), or **8,832** profitable orders (`+INR 67,564` CM) under the Bengaluru + Mumbai paid policy."
        )
        return answer, sql, df

    if any(k in q for k in ["aov", "average order", "gmv", "delivered orders", "total orders", "share"]):
        sql = """
        SELECT
            period,
            COUNT(*) AS delivered_orders,
            ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM delivered_orders WHERE is_since_launch = 1), 2) AS order_share_pct,
            ROUND(SUM(gmv), 2) AS gross_gmv,
            ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(AVG(gmv), 2) AS aov_gmv
        FROM delivered_orders
        WHERE is_since_launch = 1
        GROUP BY period
        ORDER BY period DESC;
        """.strip()
        df = run_readonly_sql(sql)
        n_r = df[df["period"] == "Night"].iloc[0]
        d_r = df[df["period"] == "Day"].iloc[0]
        answer = (
            f"Since launch (`173,726` orders), Night accounts for **{n_r['order_share_pct']}%** (`{int(n_r['delivered_orders']):,}` orders) "
            f"at **INR {n_r['aov_gmv']:.2f} AOV**, compared to **INR {d_r['aov_gmv']:.2f} AOV** for Day (`{int(d_r['delivered_orders']):,}` orders)."
        )
        return answer, sql, df

    if any(k in q for k in ["refund", "on-time", "sla", "habit", "day"]):
        sql = """
        SELECT
            period,
            COUNT(*) AS orders,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(100.0 * AVG(CASE WHEN on_time = 1 THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
            ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct,
            ROUND(AVG(contribution_margin), 2) AS cm_per_order
        FROM delivered_orders
        WHERE is_since_launch = 1
        GROUP BY period
        ORDER BY period DESC;
        """.strip()
        df = run_readonly_sql(sql)
        n_row = df[df["period"] == "Night"].iloc[0]
        d_row = df[df["period"] == "Day"].iloc[0]
        answer = (
            f"Since launch: Night has **{n_row['on_time_pct']}%** on-time (15-min SLA vs 10-min day SLA at **{d_row['on_time_pct']}%**), "
            f"a higher refund rate (**{n_row['refund_rate_pct']}%** vs **{d_row['refund_rate_pct']}%** day), "
            f"an **85.72%** night repeat rate, and **no causal spillover onto daytime orders** (+0.95%, p = 0.28)."
        )
        return answer, sql, df

    if any(k in q for k in ["hour", "band", "midnight", "3 am", "03:00"]):
        sql = """
        SELECT
            hour_ist,
            COUNT(*) AS orders,
            ROUND(AVG(gmv), 2) AS avg_gmv,
            ROUND(AVG(net_revenue), 2) AS avg_net_rev,
            ROUND(AVG(rider_cost_per_order), 2) AS rider_cost,
            ROUND(AVG(night_store_cost), 2) AS store_cost,
            ROUND(AVG(contribution_margin), 2) AS cm_per_order
        FROM delivered_orders
        WHERE is_since_launch = 1
        GROUP BY hour_ist
        ORDER BY hour_ist;
        """.strip()
        df = run_readonly_sql(sql)
        answer = (
            "Night demand concentrates heavily in the first two hours: **00:00–01:00** (`12,281` orders, 41.9%) and **01:00–02:00** (`8,796` orders, 30.0%), "
            "dropping to `2,963` orders (10.1%) at **03:00–04:00**. All four night hours lose ~INR 21–22/order overall."
        )
        return answer, sql, df

    # Default executive summary query
    sql = """
    SELECT
        period,
        COUNT(*) AS orders,
        ROUND(SUM(net_gmv), 2) AS net_gmv,
        ROUND(AVG(gmv), 2) AS aov,
        ROUND(AVG(contribution_margin), 2) AS cm_per_order,
        ROUND(SUM(contribution_margin), 2) AS total_cm
    FROM delivered_orders
    WHERE is_since_launch = 1
    GROUP BY period
    ORDER BY period DESC;
    """.strip()
    df = run_readonly_sql(sql)
    answer = (
        "Here is the post-launch Night vs Day summary from `delivered_orders`. "
        "You can ask about **cities, stores, hourly breakdown, experiment novelty decay, refunds, data quality**, "
        "or switch to **Custom SQL** mode to run any `SELECT` query on `zippto.db`."
    )
    return answer, sql, df


def main():
    delivered, store_nights, summary, tables = load_dashboard_data()
    sql_blocks = load_sql_blocks()

    st.title("Zippto Night Owl — Midnight Delivery Analytics")
    st.caption("16-Week Post-Cleaning Analysis | Launch Window: Weeks 9–16 (28 Sep – 22 Nov 2026 IST)")

    # Sidebar global filters
    st.sidebar.header("Global Filters")
    since_launch_only = st.sidebar.toggle("Since Night Launch only (Weeks 9–16)", value=True)
    margin_basis = st.sidebar.selectbox(
        "Contribution Margin Basis",
        options=[
            "Cost Sheet Literal: 22% * (GMV - Discount) + Fee",
            "Net of Refunds (22% on Net GMV)",
            "Full Refund Write-off (100% Refund Deducted)",
        ],
        index=0,
    )

    cm_col_map = {
        "Cost Sheet Literal: 22% * (GMV - Discount) + Fee": "contribution_margin",
        "Net of Refunds (22% on Net GMV)": "contribution_margin_net_refund22",
        "Full Refund Write-off (100% Refund Deducted)": "contribution_margin_full_refund",
    }
    cm_col = cm_col_map[margin_basis]

    cities = sorted(delivered["city_clean"].unique().tolist())
    sel_cities = st.sidebar.multiselect("City", options=cities, default=cities)

    band_options = [
        "00:00-04:00 (Night)",
        "06:00-12:00 (Morning)",
        "12:00-17:00 (Afternoon)",
        "17:00-22:00 (Evening Peak)",
        "22:00-24:00 (Late Evening)",
    ]
    sel_bands = st.sidebar.multiselect("Hour Band", options=band_options, default=band_options)

    min_wk = 9 if since_launch_only else 1
    sel_week_range = st.sidebar.slider("Week Range", min_value=min_wk, max_value=16, value=(min_wk, 16))

    exp_options = ["control", "free_delivery"]
    sel_exp = st.sidebar.multiselect("Experiment Group", options=exp_options, default=exp_options)

    # Apply filters
    mask = (
        delivered["city_clean"].isin(sel_cities)
        & delivered["hour_band"].isin(sel_bands)
        & (delivered["week_num"] >= sel_week_range[0])
        & (delivered["week_num"] <= sel_week_range[1])
        & delivered["experiment_group"].isin(sel_exp)
    )
    if since_launch_only:
        mask = mask & delivered["is_since_launch"]

    filtered = delivered[mask].copy()

    if filtered.empty:
        st.warning("No delivered orders match the selected filter combination. Widen your filters in the sidebar.")
        st.stop()

    # Core KPI strip
    total_orders = len(filtered)
    total_gross_gmv = float(filtered["gmv"].sum())
    total_net_gmv = float(filtered["net_gmv"].sum())
    aov = float(filtered["gmv"].mean())
    cm_per_order = float(filtered[cm_col].mean())
    total_cm = float(filtered[cm_col].sum())
    on_time_pct = float(100.0 * filtered["on_time"].mean())
    cust_counts = filtered.groupby("customer_id")["order_id"].count()
    repeat_rate = float(100.0 * (cust_counts >= 2).mean())
    refund_rate = float(100.0 * filtered["refund_gmv"].sum() / total_gross_gmv)

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Delivered Orders", f"{total_orders:,}")
    k2.metric("Net GMV", f"INR {total_net_gmv / 1e6:.2f}M", f"Gross: {total_gross_gmv / 1e6:.2f}M")
    k3.metric("AOV (GMV)", f"INR {aov:.2f}")
    k4.metric("Margin / Order", f"INR {cm_per_order:.2f}", f"Total: INR {total_cm:,.0f}")
    k5.metric("Repeat Rate (>=2)", f"{repeat_rate:.2f}%", f"{len(cust_counts):,} users")
    k6.metric("On-Time %", f"{on_time_pct:.2f}%", f"Refund: {refund_rate:.2f}%")

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "Overview & Trends",
        "Unit Economics & Store Drill-Down",
        "Experiment & Novelty Effect",
        "Data Quality & 12 Questions",
        "Daytime Halo, Forecast & Ask Data",
    ])

    # TAB 1: Overview
    with tab1:
        col_l, col_r = st.columns(2)
        with col_l:
            st.subheader("Weekly Orders by Period (Night vs Day)")
            wk_df = filtered.groupby(["week_num", "period"])["order_id"].count().reset_index(name="orders")
            chart_wk = (
                alt.Chart(wk_df)
                .mark_bar()
                .encode(
                    x=alt.X("week_num:O", title="Week Number"),
                    y=alt.Y("orders:Q", title="Delivered Orders"),
                    color=alt.Color("period:N", scale=alt.Scale(domain=["Day", "Night"], range=["#4c78a8", "#f58518"])),
                    tooltip=["week_num", "period", "orders"],
                )
                .properties(height=340)
            )
            st.altair_chart(chart_wk, width="stretch")

        with col_r:
            st.subheader("Hourly Orders & Contribution Margin")
            hr_df = (
                filtered.groupby("hour_ist")
                .agg(orders=("order_id", "count"), cm_per_order=(cm_col, "mean"))
                .reset_index()
            )
            base_hr = alt.Chart(hr_df).encode(x=alt.X("hour_ist:O", title="Hour of Day (IST)"))
            bars = base_hr.mark_bar(opacity=0.8).encode(
                y=alt.Y("orders:Q", title="Delivered Orders"),
                color=alt.condition(alt.datum.cm_per_order < 0, alt.value("#d62728"), alt.value("#4c78a8")),
                tooltip=["hour_ist", "orders", alt.Tooltip("cm_per_order:Q", format=".2f")],
            )
            st.altair_chart(bars.properties(height=340), width="stretch")

        st.subheader("City & Period Performance Breakdown")
        city_tbl = (
            filtered.groupby(["city_clean", "period"])
            .agg(
                orders=("order_id", "count"),
                unique_customers=("customer_id", "nunique"),
                net_gmv=("net_gmv", "sum"),
                aov=("gmv", "mean"),
                on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
                refund_rate_pct=("refund_gmv", lambda s: 100.0 * s.sum() / filtered.loc[s.index, "gmv"].sum()),
                cm_per_order=(cm_col, "mean"),
                total_cm=(cm_col, "sum"),
            )
            .reset_index()
            .round(2)
        )
        st.dataframe(city_tbl, width="stretch", hide_index=True)

    # TAB 2: Unit Economics & Store Drill-Down
    with tab2:
        st.subheader("Margin Bridge per Order by Hour Band")
        hb_tbl = (
            filtered.groupby("hour_band")
            .agg(
                orders=("order_id", "count"),
                avg_gmv=("gmv", "mean"),
                avg_discount=("discount", "mean"),
                avg_delivery_fee=("delivery_fee", "mean"),
                avg_net_revenue=("net_revenue", "mean"),
                avg_rider_cost=("rider_cost_per_order", "mean"),
                avg_packaging_cost=("packaging_cost", "mean"),
                avg_night_store_cost=("night_store_cost", "mean"),
                cm_per_order=(cm_col, "mean"),
                total_cm=(cm_col, "sum"),
            )
            .reset_index()
            .round(2)
        )
        st.dataframe(hb_tbl, width="stretch", hide_index=True)

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Night Margin: City x Experiment Group")
            night_slice = filtered[filtered["is_night"]]
            if night_slice.empty:
                st.info("Select the 00:00-04:00 (Night) hour band to inspect night city x experiment economics.")
            else:
                ce_df = (
                    night_slice.groupby(["city_clean", "experiment_group"])
                    .agg(orders=("order_id", "count"), cm_per_order=(cm_col, "mean"), total_cm=(cm_col, "sum"))
                    .reset_index()
                    .round(2)
                )
                ce_chart = (
                    alt.Chart(ce_df)
                    .mark_bar()
                    .encode(
                        x=alt.X("city_clean:N", title="City"),
                        xOffset="experiment_group:N",
                        y=alt.Y("cm_per_order:Q", title="Contribution Margin (INR / order)"),
                        color=alt.Color(
                            "experiment_group:N",
                            scale=alt.Scale(domain=["control", "free_delivery"], range=["#2ca02c", "#d62728"]),
                        ),
                        tooltip=["city_clean", "experiment_group", "orders", "cm_per_order", "total_cm"],
                    )
                    .properties(height=330)
                )
                st.altair_chart(ce_chart, width="stretch")

        with c2:
            st.subheader("Break-Even Store-Night Density")
            st.dataframe(tables["ue_breakeven"], width="stretch", hide_index=True)
            if not night_slice.empty:
                sn_df = (
                    night_slice.groupby(["city_clean", "store_id", "date_ist"])
                    .agg(orders=("order_id", "count"), cm_sum=(cm_col, "sum"))
                    .reset_index()
                )
                store_summary = (
                    sn_df.groupby(["city_clean", "store_id"])
                    .agg(
                        active_nights=("date_ist", "count"),
                        total_orders=("orders", "sum"),
                        avg_orders_per_night=("orders", "mean"),
                        total_cm=("cm_sum", "sum"),
                    )
                    .reset_index()
                )
                store_summary["cm_per_order"] = store_summary["total_cm"] / store_summary["total_orders"]
                sc_chart = (
                    alt.Chart(store_summary.round(2))
                    .mark_circle(size=130)
                    .encode(
                        x=alt.X("avg_orders_per_night:Q", title="Avg Orders / Store-Night"),
                        y=alt.Y("cm_per_order:Q", title="Contribution Margin / Order (INR)"),
                        color="city_clean:N",
                        tooltip=["store_id", "city_clean", "total_orders", "avg_orders_per_night", "cm_per_order", "total_cm"],
                    )
                    .properties(height=240)
                )
                st.altair_chart(sc_chart, width="stretch")

        st.subheader("Store-Level Drill-Down")
        drill_city = st.selectbox("Select city for store drill-down", options=sorted(filtered["city_clean"].unique()))
        drill_df = (
            filtered[filtered["city_clean"] == drill_city]
            .groupby(["store_id", "night_enabled", "period"])
            .agg(
                orders=("order_id", "count"),
                net_gmv=("net_gmv", "sum"),
                aov=("gmv", "mean"),
                on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
                cm_per_order=(cm_col, "mean"),
                total_cm=(cm_col, "sum"),
            )
            .reset_index()
            .round(2)
        )
        st.dataframe(drill_df, width="stretch", hide_index=True)

    # TAB 3: Experiment & Novelty
    with tab3:
        st.subheader("Randomization Balance Check (All 42,000 Assigned Users)")
        st.markdown(
            f"- Sample ratio check: **21,098** `free_delivery` vs **20,902** `control` "
            f"(chi2 p = `{summary['experiment_summary']['srm_p_value']}`). "
            f"City balance chi2 p = `{summary['experiment_summary']['city_balance_p_value']}`."
        )
        st.dataframe(tables["exp_balance"].round(4), width="stretch", hide_index=True)

        st.subheader("Experiment Impact & Confidence Intervals")
        st.dataframe(tables["exp_metrics"], width="stretch", hide_index=True)

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Weekly Lift Decay (Novelty Effect)")
            wk_exp = tables["exp_weekly"]
            lift_line = (
                alt.Chart(wk_exp)
                .mark_line(point=True, color="#9467bd", strokeWidth=3)
                .encode(
                    x=alt.X("week_num:O", title="Week Number"),
                    y=alt.Y("lift_pct:Q", title="Night Orders/User Lift (%)"),
                    tooltip=["week_num", "control_orders_per_user", "free_delivery_orders_per_user", "lift_pct", "p_value"],
                )
            )
            band = alt.Chart(wk_exp).mark_area(opacity=0.2, color="#9467bd").encode(
                x="week_num:O",
                y="lift_ci95_low_pct:Q",
                y2="lift_ci95_high_pct:Q",
            )
            zero_rule = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(strokeDash=[4, 4], color="black").encode(y="y:Q")
            st.altair_chart((band + lift_line + zero_rule).properties(height=320), width="stretch")

        with c2:
            st.subheader("City-Level Night Orders/User Lift")
            st.dataframe(tables["exp_city"], width="stretch", hide_index=True)
            st.subheader("Weekly Night Cohort Retention (%)")
            st.dataframe(tables["cohort_pct"], width="stretch", hide_index=True)

    # TAB 4: Data Quality & 12 Questions
    with tab4:
        st.subheader("Data Cleaning & Audit Trail")
        st.dataframe(tables["dq"], width="stretch", hide_index=True)

        st.subheader("The 12 Business Questions (Verified Against SQLite)")
        st.dataframe(tables["q12"], width="stretch", hide_index=True)

        with st.expander("Inspect Exact SQL Queries (sql/02_business_questions.sql)"):
            for title, q_sql in sql_blocks:
                st.markdown(f"**{title}**")
                st.code(q_sql, language="sql")

    # TAB 5: Daytime Halo, Forecast & Ask the Data
    with tab5:
        b1, b2 = st.columns(2)
        with b1:
            st.subheader("Do Night Users Order More During the Day?")
            st.markdown(
                "Neither the randomized experiment (`+0.95%` day orders, `p = 0.275`) nor Difference-in-Differences "
                "(`DiD = -0.053` orders/user, `p = 0.089`) shows daytime habit spillover."
            )
            halo_long = tables["bonus1_buckets"].melt(
                id_vars=["night_freq_bucket"],
                value_vars=["pre_day_orders", "post_day_orders"],
                var_name="window",
                value_name="day_orders_per_user",
            )
            halo_chart = (
                alt.Chart(halo_long)
                .mark_bar()
                .encode(
                    x=alt.X("night_freq_bucket:N", title="Post-Launch Night Order Bucket"),
                    xOffset="window:N",
                    y=alt.Y("day_orders_per_user:Q", title="Avg Day Orders / User"),
                    color=alt.Color("window:N", scale=alt.Scale(domain=["pre_day_orders", "post_day_orders"], range=["#7f7f7f", "#4c78a8"])),
                    tooltip=["night_freq_bucket", "window", alt.Tooltip("day_orders_per_user:Q", format=".3f")],
                )
                .properties(height=250)
            )
            st.altair_chart(halo_chart, width="stretch")
            st.dataframe(tables["bonus1_buckets"].round(4), width="stretch", hide_index=True)

        with b2:
            st.subheader("4-Week Night Demand Forecast (Weeks 17–20)")
            st.markdown(
                f"Damped Holt Exponential Smoothing projects **{int(summary['bonus_summary']['bonus2_holt_4w_total']):,}** status-quo night orders "
                f"over Weeks 17–20 (`backtest MAPE = {summary['bonus_summary']['bonus2_holt_backtest_mape_pct']}%`), "
                f"vs **{int(summary['bonus_summary']['bonus2_recommended_ben_mum_paid_per_week'] * 4):,}** profitable night orders under the recommended Bengaluru+Mumbai paid policy."
            )
            hist_n = tables["weekly_orders"][tables["weekly_orders"]["week_num"] >= 9][["week_num", "night_orders"]].copy()
            hist_n["series"] = "Actual (W9-W16)"
            hist_n = hist_n.rename(columns={"night_orders": "orders"})
            fc_holt = tables["bonus2_forecast"][["week_num", "Total_Damped_Holt"]].rename(columns={"Total_Damped_Holt": "orders"}).assign(series="Damped Holt Forecast")
            fc_rec = tables["bonus2_forecast"][["week_num", "Recommended_Policy_BenMum_Paid"]].rename(columns={"Recommended_Policy_BenMum_Paid": "orders"}).assign(series="Recommended: Ben+Mum Paid")
            fc_plot = pd.concat([hist_n, fc_holt, fc_rec], ignore_index=True)
            fc_chart = (
                alt.Chart(fc_plot)
                .mark_line(point=True, strokeWidth=2.5)
                .encode(
                    x=alt.X("week_num:O", title="Week Number"),
                    y=alt.Y("orders:Q", title="Weekly Night Orders", scale=alt.Scale(domain=[1800, 4200])),
                    color=alt.Color("series:N", scale=alt.Scale(domain=["Actual (W9-W16)", "Damped Holt Forecast", "Recommended: Ben+Mum Paid"], range=["#1f77b4", "#ff7f0e", "#2ca02c"])),
                    tooltip=["week_num", "series", alt.Tooltip("orders:Q", format=",.0f")],
                )
                .properties(height=250)
            )
            st.altair_chart(fc_chart, width="stretch")
            st.dataframe(tables["bonus2_forecast"], width="stretch", hide_index=True)

        st.divider()
        st.subheader("Ask the Data (Live SQLite Query Assistant)")
        mode = st.radio("Query Mode", options=["Natural Language Question", "Custom Read-Only SQL"], horizontal=True)

        if mode == "Natural Language Question":
            presets = [
                "Which city has the worst night contribution margin?",
                "How did free delivery lift decay over weeks 9 to 16?",
                "Show night performance by individual dark store",
                "Compare night vs day refund rate and on-time SLA",
                "How many duplicates, UTC rows, and test orders were cleaned?",
                "Show hourly order volume and margin across all 24 hours",
            ]
            chosen_preset = st.selectbox("Quick Questions", options=["(Type your own below)"] + presets)
            user_q = st.text_input(
                "Ask a question about Zippto Night Owl",
                value="" if chosen_preset == "(Type your own below)" else chosen_preset,
            )
            if user_q.strip():
                ans, executed_sql, res_df = resolve_natural_language_question(user_q)
                st.success(ans)
                st.dataframe(res_df, width="stretch", hide_index=True)
                with st.expander("Executed SQL Query"):
                    st.code(executed_sql, language="sql")
        else:
            default_sql = (
                "SELECT city_clean, period, COUNT(*) AS orders, ROUND(AVG(gmv), 2) AS aov, "
                "ROUND(AVG(contribution_margin), 2) AS cm_per_order\n"
                "FROM delivered_orders\n"
                "WHERE is_since_launch = 1\n"
                "GROUP BY city_clean, period\n"
                "ORDER BY city_clean, period DESC;"
            )
            sql_input = st.text_area("Read-Only SQL (tables: delivered_orders, cleaned_orders, refunds, store_nights, stores, experiment_assignment)", value=default_sql, height=130)
            if st.button("Run SQL Query"):
                try:
                    res_df = run_readonly_sql(sql_input)
                    st.dataframe(res_df, width="stretch", hide_index=True)
                except Exception as exc:
                    st.error(f"Query error: {exc}")


if __name__ == "__main__":
    main()
