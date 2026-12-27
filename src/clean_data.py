"""
Zippto Night Owl - Data Cleaning & SQLite ETL Pipeline
Cleans raw orders.csv (city spellings, UTC->IST timestamps, test orders,
duplicate order_ids, and -R refund linkage) and loads all tables into zippto.db.
"""

import json
import sqlite3
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "zippto.db"

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def build_database() -> dict:
    orders = pd.read_csv(BASE_DIR / "orders.csv", low_memory=False)
    customers = pd.read_csv(BASE_DIR / "customers.csv")
    stores = pd.read_csv(BASE_DIR / "stores.csv")
    riders = pd.read_csv(BASE_DIR / "riders.csv")
    exp = pd.read_csv(BASE_DIR / "experiment_assignment.csv")
    rider_costs = pd.read_csv(BASE_DIR / "cost_rider_by_hour.csv")
    with open(BASE_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    # Track raw counts for M1
    raw_rows = len(orders)
    raw_utc_rows = int((orders["source_system"] == "legacy_pos").sum())
    raw_dup_order_ids = int(orders["order_id"].duplicated(keep="first").sum())
    raw_exact_dups = int(orders.duplicated(keep="first").sum())
    raw_test_rows = int((orders["is_test"] == True).sum())

    # 1. Standardize city names
    orders["city_clean"] = (
        orders["city"].astype(str).str.strip().str.lower().map(CITY_MAP)
    )
    if orders["city_clean"].isnull().any():
        raise ValueError("Unmapped city values found!")

    # 2. Convert timestamps to IST (legacy_pos is UTC, app is IST)
    ts = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns, Asia/Kolkata]")
    utc_mask = orders["source_system"] == "legacy_pos"
    ts.loc[utc_mask] = pd.to_datetime(
        orders.loc[utc_mask, "created_at"], utc=True
    ).dt.tz_convert("Asia/Kolkata")
    ts.loc[~utc_mask] = pd.to_datetime(
        orders.loc[~utc_mask, "created_at"]
    ).dt.tz_localize("Asia/Kolkata")
    orders["ts_ist"] = ts
    orders["created_at_ist"] = orders["ts_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
    orders["hour_ist"] = orders["ts_ist"].dt.hour
    orders["date_ist"] = orders["ts_ist"].dt.strftime("%Y-%m-%d")
    orders["is_night"] = orders["hour_ist"].isin([0, 1, 2, 3]).astype(int)

    launch_dt = pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")
    start_dt = pd.Timestamp("2026-08-03 00:00:00", tz="Asia/Kolkata")
    orders["since_launch"] = (orders["ts_ist"] >= launch_dt).astype(int)
    orders["week_num"] = ((orders["ts_ist"] - start_dt).dt.days // 7) + 1

    # 3. Remove test orders & deduplicate by order_id
    clean_orders = orders[orders["is_test"] == False].copy()
    clean_orders = clean_orders.drop_duplicates(subset=["order_id"], keep="first").copy()

    # 4. Separate DELIVERED and REFUNDED, link -R refunds to base order_id
    delivered = clean_orders[clean_orders["status"] == "DELIVERED"].copy()
    refunds = clean_orders[clean_orders["status"] == "REFUNDED"].copy()
    refunds["base_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)

    ref_agg = (
        refunds.groupby("base_order_id", as_index=False)["gmv"]
        .sum()
        .rename(columns={"base_order_id": "order_id", "gmv": "refund_gmv"})
    )
    delivered = delivered.merge(ref_agg, on="order_id", how="left")
    delivered["refund_gmv"] = delivered["refund_gmv"].fillna(0.0)
    delivered["net_gmv"] = delivered["gmv"] + delivered["refund_gmv"]
    delivered["on_time"] = (
        delivered["delivered_minutes"] <= delivered["promised_minutes"]
    ).astype(int)

    # Merge rider cost & experiment group for convenience
    delivered = delivered.merge(
        rider_costs, left_on="hour_ist", right_on="hour", how="left"
    ).drop(columns=["hour"])
    delivered = delivered.merge(
        exp[["customer_id", "experiment_group"]], on="customer_id", how="left"
    )

    gm = float(cost_sheet["gross_margin_on_goods"])
    pkg = float(cost_sheet["packaging_cost_per_order"])
    delivered["net_revenue"] = gm * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"]
    delivered["packaging_cost"] = pkg
    delivered["cm_pre_store"] = (
        delivered["net_revenue"] - delivered["rider_cost_per_order"] - delivered["packaging_cost"]
    )

    def hour_band(h: int) -> str:
        if 0 <= h < 4:
            return "00-04 (Night)"
        if 4 <= h < 8:
            return "04-08 (Early Morning)"
        if 8 <= h < 12:
            return "08-12 (Morning)"
        if 12 <= h < 16:
            return "12-16 (Afternoon)"
        if 16 <= h < 20:
            return "16-20 (Evening)"
        return "20-24 (Late Evening)"

    delivered["hour_band"] = delivered["hour_ist"].apply(hour_band)

    # Drop non-serializable tz-aware datetime before writing to SQLite
    delivered_db = delivered.drop(columns=["ts_ist"])
    raw_db = orders[
        [
            "order_id", "customer_id", "store_id", "rider_id", "city",
            "created_at", "source_system", "status", "gmv", "discount",
            "delivery_fee", "promo_code", "promised_minutes",
            "delivered_minutes", "is_test",
        ]
    ]

    if DB_PATH.exists():
        DB_PATH.unlink()

    with sqlite3.connect(DB_PATH) as conn:
        raw_db.to_sql("raw_orders", conn, index=False)
        delivered_db.to_sql("delivered_orders", conn, index=False)
        refunds[
            ["order_id", "base_order_id", "customer_id", "store_id", "city_clean", "created_at_ist", "gmv", "since_launch", "is_night"]
        ].to_sql("refund_orders", conn, index=False)
        customers.to_sql("customers", conn, index=False)
        stores.to_sql("stores", conn, index=False)
        riders.to_sql("riders", conn, index=False)
        exp.to_sql("experiment_assignment", conn, index=False)
        rider_costs.to_sql("cost_rider_by_hour", conn, index=False)

        conn.execute("CREATE INDEX idx_deliv_launch_night ON delivered_orders(since_launch, is_night)")
        conn.execute("CREATE INDEX idx_deliv_city ON delivered_orders(city_clean)")
        conn.execute("CREATE INDEX idx_deliv_cust ON delivered_orders(customer_id)")

    summary = {
        "raw_rows": raw_rows,
        "raw_utc_rows": raw_utc_rows,
        "raw_dup_order_ids": raw_dup_order_ids,
        "raw_exact_dups": raw_exact_dups,
        "raw_test_rows": raw_test_rows,
        "clean_delivered_rows": len(delivered_db),
        "clean_refund_rows": len(refunds),
    }
    return summary


if __name__ == "__main__":
    stats = build_database()
    print("Database built successfully:", DB_PATH)
    for k, v in stats.items():
        print(f"  {k}: {v:,}")
