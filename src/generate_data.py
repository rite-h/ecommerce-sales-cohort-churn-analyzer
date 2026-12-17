"""Synthetic e-commerce data generator.

Produces a deliberately *dirty* CSV so the cleaning pipeline has real work to do:
missing timestamps, duplicate rows, zero/negative quantities and prices,
canceled orders, inconsistent casing/whitespace, and mixed date formats.

Usage:
    python -m src.generate_data --customers 2000 --seed 42
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from src.config import RAW_CSV, RAW_DIR

CATALOG = {
    # category: (n_products, price_low, price_high, margin_low, margin_high)
    "Electronics": (12, 25, 900, 0.10, 0.25),
    "Home & Kitchen": (15, 8, 200, 0.25, 0.45),
    "Fashion": (20, 10, 150, 0.40, 0.60),
    "Beauty": (12, 5, 80, 0.50, 0.70),
    "Sports": (10, 10, 300, 0.25, 0.40),
    "Books": (15, 4, 40, 0.30, 0.45),
    "Toys": (10, 6, 90, 0.30, 0.50),
}
COUNTRIES = ["India", "USA", "UK", "Germany", "UAE", "Singapore"]
COUNTRY_P = [0.55, 0.15, 0.10, 0.08, 0.07, 0.05]


def build_catalog(rng: np.random.Generator) -> pd.DataFrame:
    rows, pid = [], 1000
    for cat, (n, plo, phi, mlo, mhi) in CATALOG.items():
        for i in range(n):
            price = round(float(rng.uniform(plo, phi)), 2)
            margin = float(rng.uniform(mlo, mhi))
            rows.append({
                "product_id": f"P{pid}",
                "product_name": f"{cat.split()[0]} Item {i + 1}",
                "category": cat,
                "unit_price": price,
                "unit_cost": round(price * (1 - margin), 2),
            })
            pid += 1
    return pd.DataFrame(rows)


def generate(n_customers: int = 2000, start: str = "2023-01-01",
             months: int = 24, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    catalog = build_catalog(rng)
    start_ts = pd.Timestamp(start)
    end_ts = start_ts + pd.DateOffset(months=months)
    total_days = (end_ts - start_ts).days

    records, order_no = [], 100000
    for c in range(n_customers):
        cust = f"C{10000 + c}"
        country = rng.choice(COUNTRIES, p=COUNTRY_P)
        # Skew signups earlier so older cohorts are larger
        signup_day = int(rng.beta(1.2, 2.0) * (total_days - 1))
        # Customer-specific behaviour
        churn_p = float(rng.beta(2, 5))                # per-order churn chance
        gap_mean = float(rng.uniform(20, 70))          # avg days between orders
        fav_cat = rng.choice(list(CATALOG))

        day = signup_day
        while day < total_days:
            order_no += 1
            n_lines = int(rng.integers(1, 4))
            ts = start_ts + pd.Timedelta(days=day,
                                         hours=int(rng.integers(8, 23)),
                                         minutes=int(rng.integers(0, 60)))
            status = rng.choice(["completed", "completed", "completed",
                                 "completed", "shipped", "cancelled", "returned"],
                                p=[.55, .15, .10, .08, .04, .05, .03])
            for _ in range(n_lines):
                pool = catalog[catalog.category == fav_cat] if rng.random() < .5 else catalog
                prod = pool.sample(1, random_state=int(rng.integers(0, 1 << 31))).iloc[0]
                records.append({
                    "order_id": f"O{order_no}",
                    "customer_id": cust,
                    "order_timestamp": ts,
                    "product_id": prod.product_id,
                    "product_name": prod.product_name,
                    "category": prod.category,
                    "quantity": int(rng.choice([1, 1, 1, 2, 2, 3, 5])),
                    "unit_price": prod.unit_price,
                    "unit_cost": prod.unit_cost,
                    "order_status": status,
                    "country": country,
                })
            if rng.random() < churn_p:
                break
            day += max(1, int(rng.exponential(gap_mean)))

    df = pd.DataFrame(records)
    return inject_dirt(df, rng)


def inject_dirt(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Corrupt a clean frame with realistic data-quality problems."""
    df = df.copy()
    n = len(df)

    def pick(frac):
        return rng.choice(n, size=int(n * frac), replace=False)

    # Mixed timestamp formats (stored as strings)
    ts = df["order_timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    alt = rng.random(n) < 0.15
    ts[alt] = df.loc[alt, "order_timestamp"].dt.strftime("%d/%m/%Y %H:%M")
    df["order_timestamp"] = ts

    df.loc[pick(0.01), "order_timestamp"] = np.nan              # missing timestamps
    df.loc[pick(0.005), "order_timestamp"] = "not_a_date"       # unparseable
    df.loc[pick(0.01), "quantity"] = 0                          # zero qty
    df.loc[pick(0.01), "quantity"] = -1                         # negative qty
    df.loc[pick(0.008), "unit_price"] = 0.0                     # zero price
    df.loc[pick(0.008), "unit_price"] = -abs(df["unit_price"].iloc[0])  # negative price
    df.loc[pick(0.01), "customer_id"] = np.nan                  # missing customer
    df.loc[pick(0.02), "category"] = df["category"].str.upper() # casing noise
    df.loc[pick(0.02), "order_status"] = df["order_status"].str.upper() + " "
    df.loc[pick(0.02), "product_name"] = "  " + df["product_name"] + "  "

    # Exact duplicate rows
    dupes = df.sample(frac=0.02, random_state=int(rng.integers(0, 1 << 31)))
    df = pd.concat([df, dupes], ignore_index=True)

    return df.sample(frac=1, random_state=int(rng.integers(0, 1 << 31))).reset_index(drop=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--customers", type=int, default=2000)
    ap.add_argument("--months", type=int, default=24)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(RAW_CSV))
    args = ap.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    df = generate(args.customers, months=args.months, seed=args.seed)
    df.to_csv(args.out, index=False)
    print(f"Wrote {len(df):,} raw rows -> {args.out}")


if __name__ == "__main__":
    main()