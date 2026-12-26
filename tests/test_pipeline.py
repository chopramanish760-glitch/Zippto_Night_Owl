import json
import sqlite3
import unittest
from pathlib import Path
import numpy as np
import pandas as pd


ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
TABLES_DIR = ROOT_DIR / "outputs" / "tables"


class TestZipptoPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.delivered = pd.read_parquet(PROCESSED_DIR / "delivered_orders.parquet")
        cls.cleaned = pd.read_parquet(PROCESSED_DIR / "orders_cleaned.parquet")
        cls.store_nights = pd.read_parquet(PROCESSED_DIR / "store_nights.parquet")
        cls.customers = pd.read_csv(ROOT_DIR / "customers.csv")
        cls.experiment = pd.read_csv(ROOT_DIR / "experiment_assignment.csv")
        cls.stores = pd.read_csv(ROOT_DIR / "stores.csv")
        with open(TABLES_DIR / "full_analysis_summary.json", "r", encoding="utf-8") as f:
            cls.summary = json.load(f)

    def test_cleaned_invariants(self):
        self.assertEqual(len(self.delivered), 316981)
        self.assertEqual(self.cleaned["order_id"].nunique(), len(self.cleaned))
        self.assertEqual(int(self.cleaned["is_test"].sum()), 0)
        self.assertSetEqual(set(self.delivered["city_clean"].unique()), {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"})
        self.assertTrue((self.delivered["gmv"] > 0).all())
        self.assertTrue((self.delivered["delivered_minutes"] > 0).all())
        self.assertTrue(self.delivered["created_at_ist"].notna().all())

    def test_pre_launch_has_zero_night_orders(self):
        pre = self.delivered[~self.delivered["is_since_launch"]]
        self.assertEqual(int(pre["is_night"].sum()), 0)

    def test_night_orders_only_on_night_enabled_stores(self):
        post_night = self.delivered[self.delivered["is_since_launch"] & self.delivered["is_night"]]
        self.assertTrue(post_night["night_enabled"].all())

    def test_store_night_cost_conservation(self):
        expected_total = 16 * 56 * 2300.0
        self.assertAlmostEqual(float(self.store_nights["fixed_store_cost"].sum()), expected_total, places=2)
        self.assertAlmostEqual(float(self.delivered["night_store_cost"].sum()), expected_total, places=2)

    def test_refund_link_integrity(self):
        refunds = self.cleaned[self.cleaned["status"] == "REFUNDED"]
        self.assertEqual(len(refunds), 10005)
        self.assertAlmostEqual(float(self.delivered["refund_gmv"].sum()), float((-refunds["gmv"]).sum()), places=2)

    def test_sql_database_exists_and_matches(self):
        db_path = PROCESSED_DIR / "zippto.db"
        self.assertTrue(db_path.exists())
        with sqlite3.connect(db_path) as conn:
            cnt = pd.read_sql_query("SELECT COUNT(*) AS n FROM delivered_orders", conn).iloc[0, 0]
            self.assertEqual(int(cnt), len(self.delivered))

    def test_summary_outputs_exist(self):
        for fname in [
            "12_questions_answers.csv",
            "data_quality_summary.csv",
            "ue_by_hour_band.csv",
            "ue_night_by_city_exp.csv",
            "exp_randomization_balance.csv",
            "exp_core_metrics.csv",
            "exp_weekly_novelty.csv",
            "bonus1_day_spillover_buckets.csv",
            "bonus2_night_forecast_4w.csv",
        ]:
            self.assertTrue((TABLES_DIR / fname).exists(), f"Missing {fname}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
