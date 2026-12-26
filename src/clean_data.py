import json
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd


ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
TABLES_DIR = ROOT_DIR / "outputs" / "tables"

LAUNCH_TS_IST = pd.Timestamp("2026-09-28 00:00:00")
WEEK1_START_IST = pd.Timestamp("2026-08-03 00:00:00")
NIGHT_HOURS = {0, 1, 2, 3}

CITY_MAPPING = {
    "Bengaluru": "Bengaluru",
    "bengaluru": "Bengaluru",
    "Bangalore": "Bengaluru",
    "BLR": "Bengaluru",
    "Mumbai": "Mumbai",
    "Bombay": "Mumbai",
    "mumbai": "Mumbai",
    "Gurugram": "Gurugram",
    "Gurgaon": "Gurugram",
    "gurugram": "Gurugram",
    "Hyderabad": "Hyderabad",
    "Hyd": "Hyderabad",
    "hyderabad": "Hyderabad",
}


def load_raw_inputs():
    orders = pd.read_csv(ROOT_DIR / "orders.csv")
    customers = pd.read_csv(ROOT_DIR / "customers.csv")
    stores = pd.read_csv(ROOT_DIR / "stores.csv")
    riders = pd.read_csv(ROOT_DIR / "riders.csv")
    experiment = pd.read_csv(ROOT_DIR / "experiment_assignment.csv")
    rider_costs = pd.read_csv(ROOT_DIR / "cost_rider_by_hour.csv")
    with open(ROOT_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)
    return orders, customers, stores, riders, experiment, rider_costs, cost_sheet


def standardize_cities(orders: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = orders.copy()
    raw_city_counts = df["city"].value_counts(dropna=False).to_dict()
    stripped = df["city"].astype(str).str.strip()
    df["city_clean"] = stripped.replace(CITY_MAPPING)

    valid_cities = {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
    unexpected = set(df["city_clean"].unique()) - valid_cities
    if unexpected:
        raise ValueError(f"Unmapped city spellings found: {unexpected}")

    non_canonical_rows = int((df["city"] != df["city_clean"]).sum())
    audit = {
        "raw_distinct_city_values": len(raw_city_counts),
        "raw_city_value_counts": {str(k): int(v) for k, v in raw_city_counts.items()},
        "non_canonical_rows_fixed": non_canonical_rows,
        "clean_distinct_city_values": int(df["city_clean"].nunique()),
    }
    return df, audit


def convert_timestamps_to_ist(orders: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = orders.copy()
    ist_series = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")

    utc_mask = df["source_system"] == "legacy_pos"
    app_mask = df["source_system"] == "app"

    if int((~(utc_mask | app_mask)).sum()) > 0:
        raise ValueError("Unexpected source_system values encountered.")

    utc_parsed = pd.to_datetime(df.loc[utc_mask, "created_at"], utc=True)
    ist_series.loc[utc_mask] = (utc_parsed + pd.Timedelta(hours=5, minutes=30)).dt.tz_localize(None)
    ist_series.loc[app_mask] = pd.to_datetime(df.loc[app_mask, "created_at"])

    if int(ist_series.isna().sum()) > 0:
        raise ValueError("Failed to parse some created_at timestamps.")

    df["created_at_ist"] = ist_series
    df["is_utc_raw"] = utc_mask

    audit = {
        "raw_utc_rows_legacy_pos": int(utc_mask.sum()),
        "raw_utc_rows_ending_with_Z": int(df["created_at"].astype(str).str.endswith("Z").sum()),
        "raw_ist_rows_app": int(app_mask.sum()),
        "ist_min": str(df["created_at_ist"].min()),
        "ist_max": str(df["created_at_ist"].max()),
    }
    return df, audit


def build_clean_dataset():
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)

    raw_orders, customers, stores, riders, experiment, rider_costs, cost_sheet = load_raw_inputs()

    audit = {
        "raw_total_rows": int(len(raw_orders)),
        "raw_status_counts": {str(k): int(v) for k, v in raw_orders["status"].value_counts().items()},
    }

    # Step 1: Standardize city names and convert UTC timestamps to IST
    orders_std, city_audit = standardize_cities(raw_orders)
    orders_std, ts_audit = convert_timestamps_to_ist(orders_std)
    audit["city_standardization"] = city_audit
    audit["timestamp_standardization"] = ts_audit

    # Step 2: Deduplicate on order_id (exact + cross-system / spelling variants)
    exact_dup_count = int(raw_orders.duplicated().sum())
    order_id_dup_mask = orders_std.duplicated(subset=["order_id"], keep="first")
    dup_rows = orders_std[order_id_dup_mask]

    # Verify normalized business equality across all duplicated order_ids
    biz_cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city_clean",
        "created_at_ist", "status", "gmv", "discount", "delivery_fee",
        "promo_code", "promised_minutes", "delivered_minutes", "is_test",
    ]
    all_dup_candidates = orders_std[orders_std.duplicated(subset=["order_id"], keep=False)]
    remaining_conflicts = all_dup_candidates.drop_duplicates(subset=biz_cols)
    conflict_count = int(remaining_conflicts.duplicated(subset=["order_id"], keep=False).sum())
    if conflict_count != 0:
        raise ValueError(f"Found {conflict_count} conflicting order_id rows after normalization.")

    dedup_orders = orders_std[~order_id_dup_mask].copy()
    audit["deduplication"] = {
        "rows_before": int(len(orders_std)),
        "exact_full_row_duplicates": exact_dup_count,
        "cross_system_or_spelling_duplicates": int(len(dup_rows) - exact_dup_count),
        "duplicate_order_id_rows_removed": int(len(dup_rows)),
        "duplicate_rows_non_test": int((~dup_rows["is_test"]).sum()),
        "duplicate_rows_test": int(dup_rows["is_test"].sum()),
        "duplicate_rows_by_status": {str(k): int(v) for k, v in dup_rows["status"].value_counts().items()},
        "rows_after": int(len(dedup_orders)),
    }

    # Step 3: Remove QA test orders
    test_mask_raw = raw_orders["is_test"].astype(bool)
    test_mask_dedup = dedup_orders["is_test"].astype(bool)
    test_removed_df = dedup_orders[test_mask_dedup]
    cleaned_orders = dedup_orders[~test_mask_dedup].copy()

    audit["test_order_removal"] = {
        "raw_test_rows": int(test_mask_raw.sum()),
        "unique_test_orders_removed": int(test_mask_dedup.sum()),
        "test_orders_by_status": {str(k): int(v) for k, v in test_removed_df["status"].value_counts().items()},
        "rows_after": int(len(cleaned_orders)),
    }

    # Validate foreign keys against dimension tables
    if int((~cleaned_orders["customer_id"].isin(customers["customer_id"])).sum()) != 0:
        raise ValueError("Cleaned orders contain unknown customer_id values.")
    if int((~cleaned_orders["store_id"].isin(stores["store_id"])).sum()) != 0:
        raise ValueError("Cleaned orders contain unknown store_id values.")
    if int((~cleaned_orders["rider_id"].isin(riders["rider_id"])).sum()) != 0:
        raise ValueError("Cleaned orders contain unknown rider_id values.")

    # Step 4: Separate REFUNDED and CANCELLED rows from DELIVERED orders
    refunds = cleaned_orders[cleaned_orders["status"] == "REFUNDED"].copy()
    refunds["base_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
    refunds["refund_amount"] = -refunds["gmv"]

    cancelled = cleaned_orders[cleaned_orders["status"] == "CANCELLED"].copy()
    delivered = cleaned_orders[cleaned_orders["status"] == "DELIVERED"].copy()

    if int((~refunds["base_order_id"].isin(delivered["order_id"])).sum()) != 0:
        raise ValueError("Some refund rows do not match a delivered parent order.")
    if int(refunds["base_order_id"].duplicated().sum()) != 0:
        raise ValueError("Multiple refund rows found for a single base_order_id.")

    # Quantify +6h refund timestamp shift issue
    ref_parent = refunds.merge(
        delivered[["order_id", "created_at_ist"]],
        left_on="base_order_id",
        right_on="order_id",
        suffixes=("_ref", "_orig"),
    )
    lag_minutes = (ref_parent["created_at_ist_ref"] - ref_parent["created_at_ist_orig"]).dt.total_seconds() / 60.0
    orig_is_night = (ref_parent["created_at_ist_orig"] >= LAUNCH_TS_IST) & (ref_parent["created_at_ist_orig"].dt.hour.isin(NIGHT_HOURS))
    ref_is_night = (ref_parent["created_at_ist_ref"] >= LAUNCH_TS_IST) & (ref_parent["created_at_ist_ref"].dt.hour.isin(NIGHT_HOURS))

    audit["status_separation_and_refunds"] = {
        "cleaned_total_rows": int(len(cleaned_orders)),
        "delivered_orders": int(len(delivered)),
        "refund_rows_linked": int(len(refunds)),
        "cancelled_orders_excluded": int(len(cancelled)),
        "refund_lag_minutes_mean": float(lag_minutes.mean()),
        "refunds_crossing_launch_boundary": int(
            ((ref_parent["created_at_ist_orig"] < LAUNCH_TS_IST) & (ref_parent["created_at_ist_ref"] >= LAUNCH_TS_IST)).sum()
        ),
        "day_orders_with_night_refund_timestamp": int((~orig_is_night & (ref_parent["created_at_ist_orig"] >= LAUNCH_TS_IST) & ref_is_night).sum()),
        "night_orders_with_day_refund_timestamp": int((orig_is_night & ~ref_is_night).sum()),
    }

    # Step 5: Enrich delivered orders with linked refunds, time features, dimensions, and unit economics
    refund_lookup = refunds.set_index("base_order_id")["refund_amount"]
    delivered["refund_gmv"] = delivered["order_id"].map(refund_lookup).fillna(0.0)
    delivered["net_gmv"] = delivered["gmv"] - delivered["refund_gmv"]
    delivered["is_refunded"] = delivered["refund_gmv"] > 0

    delivered["hour_ist"] = delivered["created_at_ist"].dt.hour
    delivered["date_ist"] = delivered["created_at_ist"].dt.strftime("%Y-%m-%d")
    delivered["week_num"] = ((delivered["created_at_ist"] - WEEK1_START_IST).dt.days // 7) + 1
    delivered["is_since_launch"] = delivered["created_at_ist"] >= LAUNCH_TS_IST
    delivered["is_night"] = delivered["hour_ist"].isin(NIGHT_HOURS)
    delivered["period"] = np.where(delivered["is_night"], "Night", "Day")
    delivered["on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]

    # Hour bands for unit economics reporting
    def assign_hour_band(hour: int) -> str:
        if hour in (0, 1, 2, 3):
            return "00:00-04:00 (Night)"
        if 6 <= hour < 12:
            return "06:00-12:00 (Morning)"
        if 12 <= hour < 17:
            return "12:00-17:00 (Afternoon)"
        if 17 <= hour < 22:
            return "17:00-22:00 (Evening Peak)"
        return "22:00-24:00 (Late Evening)"

    delivered["hour_band"] = delivered["hour_ist"].apply(assign_hour_band)

    delivered = delivered.merge(rider_costs, left_on="hour_ist", right_on="hour", how="left").drop(columns=["hour"])
    delivered = delivered.merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")
    delivered = delivered.merge(experiment[["customer_id", "experiment_group"]], on="customer_id", how="left")

    # Build complete store-night grid (all night-enabled stores x all 56 nights since launch)
    night_store_cost_rate = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    night_stores = stores.loc[stores["night_enabled"], ["store_id", "city"]].copy()
    post_dates = pd.date_range("2026-09-28", "2026-11-22", freq="D").strftime("%Y-%m-%d").tolist()

    store_night_grid = (
        night_stores.assign(_k=1)
        .merge(pd.DataFrame({"date_ist": post_dates, "_k": 1}), on="_k")
        .drop(columns=["_k"])
    )
    night_delivered = delivered[delivered["is_since_launch"] & delivered["is_night"]]
    sn_agg = (
        night_delivered.groupby(["store_id", "date_ist"])
        .agg(
            night_orders=("order_id", "count"),
            gross_gmv=("gmv", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            net_gmv=("net_gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
        )
        .reset_index()
    )
    store_nights = store_night_grid.merge(sn_agg, on=["store_id", "date_ist"], how="left")
    for col in ["night_orders", "gross_gmv", "refund_gmv", "net_gmv", "discount", "delivery_fee"]:
        store_nights[col] = store_nights[col].fillna(0.0)
    store_nights["night_orders"] = store_nights["night_orders"].astype(int)
    store_nights["fixed_store_cost"] = night_store_cost_rate
    store_nights["store_cost_per_order"] = np.where(
        store_nights["night_orders"] > 0,
        store_nights["fixed_store_cost"] / store_nights["night_orders"],
        np.nan,
    )

    # Allocate night store cost to night orders since launch
    delivered = delivered.merge(
        store_nights[["store_id", "date_ist", "store_cost_per_order"]],
        on=["store_id", "date_ist"],
        how="left",
    )
    delivered["night_store_cost"] = np.where(
        delivered["is_since_launch"] & delivered["is_night"],
        delivered["store_cost_per_order"].fillna(0.0),
        0.0,
    )
    delivered = delivered.drop(columns=["store_cost_per_order"])

    # Unit economics columns per cost_sheet.json
    gross_margin_rate = float(cost_sheet["gross_margin_on_goods"])
    packaging_rate = float(cost_sheet["packaging_cost_per_order"])

    delivered["packaging_cost"] = packaging_rate
    delivered["gross_margin_goods"] = gross_margin_rate * (delivered["gmv"] - delivered["discount"])
    delivered["net_revenue"] = delivered["gross_margin_goods"] + delivered["delivery_fee"]
    delivered["total_cost"] = (
        delivered["rider_cost_per_order"] + delivered["packaging_cost"] + delivered["night_store_cost"]
    )
    delivered["contribution_margin"] = delivered["net_revenue"] - delivered["total_cost"]

    # Sensitivity columns for refund adjustments
    delivered["net_revenue_net_refund22"] = (
        gross_margin_rate * (delivered["net_gmv"] - delivered["discount"]) + delivered["delivery_fee"]
    )
    delivered["contribution_margin_net_refund22"] = (
        delivered["net_revenue_net_refund22"] - delivered["total_cost"]
    )
    delivered["contribution_margin_full_refund"] = (
        delivered["contribution_margin"] - delivered["refund_gmv"]
    )

    # Enrich store_nights with store-night total contribution margin
    sn_cm = (
        delivered[delivered["is_since_launch"] & delivered["is_night"]]
        .groupby(["store_id", "date_ist"])["contribution_margin"]
        .sum()
        .rename("total_cm")
        .reset_index()
    )
    store_nights = store_nights.merge(sn_cm, on=["store_id", "date_ist"], how="left")
    store_nights["total_cm"] = store_nights["total_cm"].fillna(-night_store_cost_rate)

    audit["store_nights_summary"] = {
        "night_enabled_stores": int(len(night_stores)),
        "nights_since_launch": int(len(post_dates)),
        "total_store_nights": int(len(store_nights)),
        "zero_order_store_nights": int((store_nights["night_orders"] == 0).sum()),
        "total_night_store_cost_inr": float(store_nights["fixed_store_cost"].sum()),
        "allocated_night_store_cost_inr": float(delivered["night_store_cost"].sum()),
    }

    # Build concise summary table for Data Quality report
    dq_rows = [
        {"step": "0. Raw orders.csv", "rows_before": len(raw_orders), "rows_removed": 0, "rows_after": len(raw_orders), "notes": "All raw records across 16 weeks"},
        {"step": "1. Standardize city names", "rows_before": len(raw_orders), "rows_removed": 0, "rows_after": len(raw_orders), "notes": f"{city_audit['non_canonical_rows_fixed']:,} rows normalized across 13 variants to 4 canonical cities"},
        {"step": "2. Convert UTC to IST", "rows_before": len(raw_orders), "rows_removed": 0, "rows_after": len(raw_orders), "notes": f"{ts_audit['raw_utc_rows_legacy_pos']:,} legacy_pos UTC rows shifted +05:30 to IST"},
        {"step": "3. Remove duplicate order_id rows", "rows_before": len(raw_orders), "rows_removed": audit["deduplication"]["duplicate_order_id_rows_removed"], "rows_after": audit["deduplication"]["rows_after"], "notes": f"{exact_dup_count:,} exact + {audit['deduplication']['cross_system_or_spelling_duplicates']:,} cross-system/spelling duplicates"},
        {"step": "4. Remove QA test orders", "rows_before": audit["deduplication"]["rows_after"], "rows_removed": audit["test_order_removal"]["unique_test_orders_removed"], "rows_after": audit["test_order_removal"]["rows_after"], "notes": "is_test=True (C_TEST_QA, ₹1 orders; 17 dup test rows already dropped in Step 3)"},
        {"step": "5. Link & separate REFUNDED rows", "rows_before": audit["test_order_removal"]["rows_after"], "rows_removed": len(refunds), "rows_after": len(cleaned_orders) - len(refunds), "notes": f"{len(refunds):,} -R rows (+6h lag) matched 1:1 to DELIVERED parent orders"},
        {"step": "6. Exclude CANCELLED orders", "rows_before": len(cleaned_orders) - len(refunds), "rows_removed": len(cancelled), "rows_after": len(delivered), "notes": "Final cleaned DELIVERED dataset across all 16 weeks"},
    ]
    dq_df = pd.DataFrame(dq_rows)

    # Save parquet tables
    cleaned_orders.to_parquet(PROCESSED_DIR / "orders_cleaned.parquet", index=False)
    delivered.to_parquet(PROCESSED_DIR / "delivered_orders.parquet", index=False)
    store_nights.to_parquet(PROCESSED_DIR / "store_nights.parquet", index=False)
    dq_df.to_csv(TABLES_DIR / "data_quality_summary.csv", index=False)
    with open(TABLES_DIR / "data_quality_audit.json", "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2)

    # Save SQLite database for SQL reproducibility
    db_path = PROCESSED_DIR / "zippto.db"
    if db_path.exists():
        db_path.unlink()

    with sqlite3.connect(db_path) as conn:
        raw_orders.to_sql("raw_orders", conn, index=False)

        cleaned_sql = cleaned_orders.copy()
        cleaned_sql["created_at_ist"] = cleaned_sql["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
        cleaned_sql.to_sql("cleaned_orders", conn, index=False)

        deliv_sql = delivered.copy()
        deliv_sql["created_at_ist"] = deliv_sql["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
        deliv_sql.to_sql("delivered_orders", conn, index=False)

        refunds_sql = refunds.copy()
        refunds_sql["created_at_ist"] = refunds_sql["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
        refunds_sql.to_sql("refunds", conn, index=False)

        store_nights.to_sql("store_nights", conn, index=False)
        customers.to_sql("customers", conn, index=False)
        stores.to_sql("stores", conn, index=False)
        riders.to_sql("riders", conn, index=False)
        experiment.to_sql("experiment_assignment", conn, index=False)
        rider_costs.to_sql("cost_rider_by_hour", conn, index=False)

        conn.execute("CREATE INDEX idx_deliv_launch_night ON delivered_orders(is_since_launch, is_night)")
        conn.execute("CREATE INDEX idx_deliv_city ON delivered_orders(city_clean)")
        conn.execute("CREATE INDEX idx_deliv_cust ON delivered_orders(customer_id)")
        conn.execute("CREATE INDEX idx_raw_source ON raw_orders(source_system)")
        conn.execute("CREATE INDEX idx_exp_group ON experiment_assignment(experiment_group)")

    print("Data cleaning completed successfully.")
    print(dq_df.to_string(index=False))
    return audit


if __name__ == "__main__":
    build_clean_dataset()
