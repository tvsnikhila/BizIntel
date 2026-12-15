"""Synthetic retail dataset generator for BizIntel.

    *** ALL DATA PRODUCED BY THIS SCRIPT IS SYNTHETIC (FAKE). ***
    The company "Meridian Retail" and every person, product and supplier are
    fictional. Any resemblance to real entities is coincidental.

What it simulates
-----------------
A retailer operating in 5 Indian regions, 5 business units, 7 product
categories and 4 sales channels over two full years (2024-01-01..2025-12-31):

* Seasonality: festive peak (Oct-Nov), year-end, category-specific seasons
  (e.g. sports in summer), weekend uplift and ~12% year-over-year growth.
* Business stories hidden in the data so the analytics have something real to
  find: the East region declines in H2-2025, a flash-sale spike on 2025-07-15,
  a marketing-expense spike (West, Aug-2025), rising logistics cost (Central),
  low-margin products, declining products, unreliable suppliers, low-stock and
  overstock situations, large inventory write-offs.
* Data quality problems (to demonstrate cleaning/validation): exact duplicate
  rows, re-sent transaction ids, missing values, mixed date formats, currency
  strings, inconsistent casing, out-of-range values, unknown product codes.

The output is fully reproducible for a given --seed.

Usage:
    python scripts/generate_data.py --out ../data/raw --seed 42 --transactions 50000
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

START_DATE = date(2024, 1, 1)
END_DATE = date(2025, 12, 31)

REGIONS = [
    # code, name, hub city, share of demand
    ("NORTH", "North", "New Delhi", 0.24),
    ("SOUTH", "South", "Bengaluru", 0.26),
    ("EAST", "East", "Kolkata", 0.15),
    ("WEST", "West", "Mumbai", 0.25),
    ("CENTRAL", "Central", "Nagpur", 0.10),
]
REGION_CITIES = {
    "NORTH": ["New Delhi", "Chandigarh", "Jaipur", "Lucknow"],
    "SOUTH": ["Bengaluru", "Chennai", "Hyderabad", "Kochi"],
    "EAST": ["Kolkata", "Bhubaneswar", "Patna", "Guwahati"],
    "WEST": ["Mumbai", "Pune", "Ahmedabad", "Surat"],
    "CENTRAL": ["Nagpur", "Bhopal", "Indore", "Raipur"],
}

BUSINESS_UNITS = [
    ("ELEC", "Consumer Electronics"),
    ("HOME", "Home & Living"),
    ("FASH", "Fashion & Beauty"),
    ("GROC", "Grocery & Essentials"),
    ("SPRT", "Sports & Outdoors"),
]

# category -> (business unit, price range INR, typical margin range, monthly seasonality[12], subcategories, nouns)
CATEGORIES = {
    "Electronics": ("ELEC", (1500, 60000), (0.12, 0.30),
                    [0.85, 0.8, 0.9, 0.9, 0.95, 0.9, 0.95, 1.0, 1.05, 1.45, 1.6, 1.25],
                    ["Mobiles", "Audio", "Laptops", "Accessories", "Wearables"],
                    ["Smartphone", "Earbuds", "Laptop", "Power Bank", "Smartwatch", "Speaker", "Tablet", "Monitor"]),
    "Home & Kitchen": ("HOME", (300, 8000), (0.25, 0.45),
                       [0.9, 0.85, 0.95, 0.95, 1.0, 0.95, 0.95, 1.0, 1.05, 1.3, 1.35, 1.2],
                       ["Cookware", "Appliances", "Decor", "Storage"],
                       ["Pressure Cooker", "Mixer Grinder", "Dinner Set", "Wall Clock", "Storage Box", "Kettle", "Lamp"]),
    "Furniture": ("HOME", (3000, 45000), (0.20, 0.38),
                  [0.9, 0.9, 1.0, 0.95, 0.95, 0.9, 0.9, 0.95, 1.0, 1.25, 1.25, 1.1],
                  ["Living Room", "Bedroom", "Office"],
                  ["Sofa", "Bookshelf", "Office Chair", "Study Table", "Bed Frame", "Wardrobe"]),
    "Apparel": ("FASH", (400, 4000), (0.35, 0.55),
                [0.95, 0.9, 1.15, 1.05, 1.0, 0.9, 0.85, 0.95, 1.0, 1.4, 1.35, 1.15],
                ["Men", "Women", "Kids"],
                ["Kurta", "T-Shirt", "Jeans", "Saree", "Jacket", "Sneakers", "Dress"]),
    "Beauty": ("FASH", (150, 2500), (0.40, 0.60),
               [1.0, 1.15, 1.0, 0.95, 1.0, 0.95, 0.95, 1.0, 1.0, 1.2, 1.3, 1.15],
               ["Skincare", "Haircare", "Fragrance"],
               ["Face Wash", "Moisturizer", "Shampoo", "Perfume", "Sunscreen", "Lip Balm"]),
    "Grocery": ("GROC", (50, 900), (0.08, 0.22),
                [1.0, 0.97, 1.0, 1.0, 1.02, 1.0, 1.02, 1.03, 1.03, 1.1, 1.12, 1.05],
                ["Staples", "Beverages", "Snacks"],
                ["Basmati Rice", "Green Tea", "Coffee", "Olive Oil", "Almonds", "Biscuits", "Atta"]),
    "Sports": ("SPRT", (300, 15000), (0.25, 0.42),
               [0.8, 0.85, 1.0, 1.25, 1.35, 1.3, 1.05, 0.95, 0.95, 1.0, 1.0, 0.85],
               ["Fitness", "Outdoor", "Team Sports"],
               ["Yoga Mat", "Dumbbells", "Cricket Bat", "Football", "Cycle", "Tent", "Badminton Racket"]),
}
PRODUCT_ADJECTIVES = ["Classic", "Pro", "Lite", "Prime", "Eco", "Max", "Urban", "Royal", "Smart", "Essential",
                      "Deluxe", "Nova", "Zen", "Vista", "Aero"]

CHANNELS = [
    ("STORE", "Retail Store", False),
    ("ONLINE", "Online Store", True),
    ("APP", "Mobile App", True),
    ("MARKET", "Marketplace", True),
]

EXPENSE_CATEGORIES = {
    # category: base monthly amount per (region share x BU)
    "Salaries": 380_000,
    "Rent": 160_000,
    "Marketing": 105_000,
    "Logistics": 95_000,
    "Utilities": 27_000,
    "IT & Software": 33_000,
}

FIRST_NAMES = ["Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Krishna", "Ishaan", "Rohan",
               "Ananya", "Diya", "Aadhya", "Saanvi", "Pari", "Anika", "Navya", "Kavya", "Meera", "Riya",
               "Karthik", "Rahul", "Priya", "Sneha", "Neha", "Vikram", "Lakshmi", "Farhan", "Zoya", "Imran",
               "Harpreet", "Gurpreet", "Joseph", "Maria", "Tenzin", "Bhavna", "Nikhil", "Pooja", "Suresh", "Divya"]
LAST_NAMES = ["Sharma", "Verma", "Iyer", "Reddy", "Nair", "Patel", "Shah", "Das", "Banerjee", "Mukherjee",
              "Singh", "Gupta", "Kumar", "Rao", "Menon", "Khan", "Fernandes", "Joshi", "Kulkarni", "Chatterjee",
              "Pillai", "Bose", "Mehta", "Agarwal", "Desai", "Naidu", "Bhat", "Sinha", "Thomas", "Ghosh"]
SUPPLIER_NAMES = ["Apex Components", "Sundaram Traders", "BlueRiver Imports", "Kaveri Textiles", "Himalaya Agro",
                  "Coastal Electronics", "Vardhman Home Goods", "Orion Sports Gear", "Lotus Beauty Labs",
                  "Deccan Furniture Works", "Ganga Foods", "Metro Wholesale Supply", "Zenith Appliances",
                  "Pinnacle Apparel", "Sahyadri Logistics Goods"]
CORP_SUFFIX = ["Pvt Ltd", "Enterprises", "Solutions", "Industries", "LLP"]


@dataclass
class GeneratedData:
    regions: pd.DataFrame
    business_units: pd.DataFrame
    channels: pd.DataFrame
    suppliers: pd.DataFrame
    products: pd.DataFrame
    customers: pd.DataFrame
    sales: pd.DataFrame
    inventory: pd.DataFrame
    expenses: pd.DataFrame
    truth: dict  # the injected "stories", for documentation and tests


# ---------------------------------------------------------------------------
# Clean data generation
# ---------------------------------------------------------------------------

def _build_dimensions(rng: np.random.Generator, n_products: int, n_customers: int):
    regions = pd.DataFrame(
        [(c, n, h, "India") for c, n, h, _ in REGIONS],
        columns=["region_code", "region_name", "hub_city", "country"],
    )
    business_units = pd.DataFrame(BUSINESS_UNITS, columns=["business_unit_code", "business_unit_name"])
    channels = pd.DataFrame(CHANNELS, columns=["channel_code", "channel_name", "is_online"])

    # Suppliers: two are deliberately unreliable (late deliveries)
    sup_rows = []
    for i, name in enumerate(SUPPLIER_NAMES, start=1):
        sup_rows.append({
            "supplier_id": f"SUP{i:03d}",
            "supplier_name": f"{name} {'Pvt Ltd' if i % 3 else 'Ltd'}",
            "country": "India" if i % 5 else "China",
            "lead_time_days": int(rng.choice([7, 10, 14, 21, 30], p=[0.2, 0.3, 0.3, 0.15, 0.05])),
            "_on_time_prob": 0.55 if name in ("BlueRiver Imports", "Sahyadri Logistics Goods") else float(rng.uniform(0.85, 0.97)),
        })
    suppliers = pd.DataFrame(sup_rows)

    # Products, spread across categories proportionally
    cat_names = list(CATEGORIES)
    cat_weights = np.array([0.16, 0.16, 0.08, 0.18, 0.12, 0.18, 0.12])
    cats = rng.choice(cat_names, size=n_products, p=cat_weights / cat_weights.sum())
    prod_rows = []
    used_names = set()
    for i, cat in enumerate(sorted(cats, key=cat_names.index), start=1):
        bu, (pmin, pmax), (mmin, mmax), _season, subcats, nouns = CATEGORIES[cat]
        # log-uniform prices look more realistic than uniform
        price = float(np.exp(rng.uniform(np.log(pmin), np.log(pmax))))
        price = round(price / 10) * 10 - 1 if price > 100 else round(price)
        margin = rng.uniform(mmin, mmax)
        name = f"{rng.choice(PRODUCT_ADJECTIVES)} {rng.choice(nouns)}"
        suffixes = iter(["Plus", "Mini", "Neo", "Air", "Ultra", "SE", "II", "X", "Go", "Max"])
        base_name = name
        while name in used_names:
            name = f"{base_name} {next(suffixes, rng.integers(2, 99))}"
        used_names.add(name)
        prod_rows.append({
            "product_id": f"P{i:04d}",
            "product_name": name,
            "category": cat,
            "subcategory": str(rng.choice(subcats)),
            "business_unit_code": bu,
            "supplier_id": f"SUP{int(rng.integers(1, len(SUPPLIER_NAMES) + 1)):03d}",
            "list_price": float(price),
            "unit_cost": round(price * (1 - margin), 2),
            # popularity: heavy-tailed so a few products dominate (Pareto principle)
            "_popularity": float(rng.pareto(1.6) + 0.3),
            "_trend": "stable",
        })
    products = pd.DataFrame(prod_rows)

    # Story: ~6% low-margin products (margin 1-6%)
    low_margin_idx = rng.choice(products.index, size=max(3, n_products // 16), replace=False)
    products.loc[low_margin_idx, "unit_cost"] = (
        products.loc[low_margin_idx, "list_price"] * (1 - rng.uniform(0.01, 0.06, len(low_margin_idx)))
    ).round(2)
    products.loc[low_margin_idx, "_trend"] = "low_margin"
    # Story: ~8% declining products (demand fades through 2025)
    remaining = products.index.difference(low_margin_idx)
    declining_idx = rng.choice(remaining, size=max(3, n_products // 12), replace=False)
    products.loc[declining_idx, "_trend"] = "declining"

    # Customers
    types = rng.choice(["Consumer", "Small Business", "Corporate"], size=n_customers, p=[0.8, 0.15, 0.05])
    reg_codes = rng.choice([r[0] for r in REGIONS], size=n_customers, p=[r[3] for r in REGIONS])
    cust_rows = []
    for i in range(n_customers):
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        if types[i] == "Consumer":
            name = f"{first} {last}"
            email = f"{first}.{last}{i}@example.com".lower()
        else:
            name = f"{last} {rng.choice(CORP_SUFFIX)}"
            email = f"accounts{i}@{last.lower()}-biz.example.com"
        # Customer lifetime window: some churn, some join late
        start_offset = int(rng.integers(-400, 600))
        lifetime = int(rng.exponential(500)) + 60
        cust_rows.append({
            "customer_id": f"C{i + 1:05d}",
            "customer_name": name,
            "email": email,
            "customer_type": types[i],
            "region_code": reg_codes[i],
            "city": str(rng.choice(REGION_CITIES[reg_codes[i]])),
            "_active_from": START_DATE + timedelta(days=start_offset),
            "_active_to": START_DATE + timedelta(days=start_offset + lifetime),
            "_activity": float(rng.lognormal(0, 1.0)) * (3 if types[i] == "Corporate" else 1),
        })
    customers = pd.DataFrame(cust_rows)
    return regions, business_units, channels, suppliers, products, customers


def _daily_volume(rng: np.random.Generator, n_transactions: int) -> pd.DataFrame:
    days = pd.date_range(START_DATE, END_DATE, freq="D")
    month_factor = np.array([0.9, 0.86, 0.95, 0.95, 0.98, 0.95, 0.97, 1.0, 1.02, 1.3, 1.38, 1.2])[days.month - 1]
    dow_factor = np.where(days.dayofweek >= 5, 1.25, 0.93)
    t = np.arange(len(days)) / 365.0
    trend = 1.12 ** t  # ~12% annual growth
    weights = month_factor * dow_factor * trend
    expected = weights / weights.sum() * n_transactions
    counts = rng.poisson(expected)
    flash_day = pd.Timestamp("2025-07-15")
    counts[days == flash_day] = counts[days == flash_day] * 4  # Story: flash sale spike
    return pd.DataFrame({"date": days, "count": counts})


def _generate_sales(rng, products, customers, n_transactions) -> pd.DataFrame:
    volume = _daily_volume(rng, n_transactions)
    dates = np.repeat(volume["date"].values, volume["count"].values)
    n = len(dates)
    dates = pd.DatetimeIndex(dates)

    # Region per transaction; East declines from Jul-2025 (Story)
    region_codes = [r[0] for r in REGIONS]
    base_w = np.array([r[3] for r in REGIONS])
    months_since_jun25 = np.clip((dates.year - 2025) * 12 + dates.month - 6, 0, None)
    east_factor = np.where(months_since_jun25 > 0, 1 - 0.07 * months_since_jun25, 1.0)  # down to ~58% by Dec
    w = np.tile(base_w, (n, 1))
    w[:, 2] *= east_factor
    w /= w.sum(axis=1, keepdims=True)
    u = rng.random(n)[:, None]
    region_idx = (u > np.cumsum(w, axis=1)).sum(axis=1)
    region = np.array(region_codes)[region_idx]

    # Customers: choose per (region, month) among customers active in that window
    cust_idx = np.empty(n, dtype=np.int64)
    period = dates.to_period("M")
    df_tmp = pd.DataFrame({"region": region, "period": period})
    active_from = pd.to_datetime(customers["_active_from"]).values
    active_to = pd.to_datetime(customers["_active_to"]).values
    for (reg, per), idx in df_tmp.groupby(["region", "period"]).indices.items():
        mstart = per.start_time.to_datetime64()
        mend = per.end_time.to_datetime64()
        mask = (customers["region_code"].values == reg) & (active_from <= mend) & (active_to >= mstart)
        pool = np.flatnonzero(mask)
        if len(pool) == 0:
            pool = np.flatnonzero(customers["region_code"].values == reg)
        p = customers["_activity"].values[pool]
        cust_idx[idx] = rng.choice(pool, size=len(idx), p=p / p.sum())

    # Products: seasonality by category, popularity, declining trend
    prod_idx = np.empty(n, dtype=np.int64)
    pop = products["_popularity"].values
    cat_season = {c: np.array(v[3]) for c, v in CATEGORIES.items()}
    for per, idx in pd.Series(np.arange(n)).groupby(period).indices.items():
        m = per.month
        months_from_start = (per.year - 2024) * 12 + per.month - 1
        season = np.array([cat_season[c][m - 1] for c in products["category"]])
        decline = np.where(products["_trend"].values == "declining",
                           np.clip(1 - 0.045 * max(0, months_from_start - 8), 0.12, 1), 1.0)
        p = pop * season * decline
        prod_idx[idx] = rng.choice(len(products), size=len(idx), p=p / p.sum())

    # Channel mix shifts online over time
    t = ((dates - pd.Timestamp(START_DATE)).days / 730.0).values
    ch_w = np.column_stack([0.50 - 0.12 * t, 0.25 + 0.05 * t, 0.15 + 0.07 * t, np.full(n, 0.10)])
    ch_w /= ch_w.sum(axis=1, keepdims=True)
    ch_idx = (rng.random(n)[:, None] > np.cumsum(ch_w, axis=1)).sum(axis=1)
    channel = np.array([c[0] for c in CHANNELS])[ch_idx]

    cat = products["category"].values[prod_idx]
    ctype = customers["customer_type"].values[cust_idx]
    qty = np.where(cat == "Grocery", rng.integers(1, 7, n), rng.choice([1, 1, 1, 2, 2, 3], n))
    qty = np.where(ctype == "Corporate", qty * rng.integers(2, 8, n), qty)
    qty = np.where(ctype == "Small Business", qty * rng.integers(1, 4, n), qty)

    list_price = products["list_price"].values[prod_idx]
    unit_price = np.round(list_price * (1 + rng.normal(0, 0.015, n)), 2)
    festive = np.isin(dates.month, [10, 11])
    disc_hi = np.select([channel == "STORE", channel == "ONLINE", channel == "APP"], [0.10, 0.22, 0.20], 0.28)
    discount = np.round(rng.uniform(0, 1, n) * disc_hi * np.where(festive, 1.3, 1.0), 2)
    discount = np.where(rng.random(n) < 0.35, 0.0, discount)  # many sales are full price

    sales = pd.DataFrame({
        "transaction_date": dates.date,
        "customer_id": customers["customer_id"].values[cust_idx],
        "product_id": products["product_id"].values[prod_idx],
        "region": region,
        "sales_channel": channel,
        "quantity": qty.astype(int),
        "unit_price": unit_price,
        "discount_pct": discount,
    })

    # Story: a handful of genuinely unusual (but valid) transactions
    bulk = rng.choice(n, size=25, replace=False)
    sales.loc[bulk, "quantity"] = rng.integers(40, 121, len(bulk))
    glitch = rng.choice(np.setdiff1d(np.arange(n), bulk), size=15, replace=False)
    sales.loc[glitch, "unit_price"] = (sales.loc[glitch, "unit_price"] * 0.1).round(2)

    sales = sales.sort_values("transaction_date", kind="stable").reset_index(drop=True)
    sales.insert(0, "transaction_id", [f"TXN{i + 1:07d}" for i in range(len(sales))])
    return sales, {"bulk_orders": sales.index[sales["quantity"] >= 40].size, "price_glitches": len(glitch)}


def _generate_inventory(rng, products, suppliers, sales):
    """Weekly simulation of a central distribution centre with a reorder policy."""
    s = sales.copy()
    s["week"] = pd.to_datetime(s["transaction_date"]).dt.to_period("W-SUN").dt.end_time.dt.normalize()
    weekly = s.groupby(["product_id", "week"])["quantity"].sum()
    weeks = pd.date_range(pd.Timestamp(START_DATE) + pd.offsets.Week(weekday=6), END_DATE, freq="W-SUN")
    sup = suppliers.set_index("supplier_id")
    rows = []
    mid = 0

    def add(d, pid, sid, mtype, qty, cost, expected=None):
        nonlocal mid
        mid += 1
        rows.append({"movement_id": f"MOV{mid:07d}", "movement_date": d.date() if hasattr(d, "date") else d,
                     "product_id": pid, "supplier_id": sid, "movement_type": mtype, "quantity": int(qty),
                     "unit_cost": cost, "expected_date": expected})

    n_prod = len(products)
    low_stock_set = set(products.sample(n=max(4, n_prod // 20), random_state=int(rng.integers(1e9)))["product_id"])
    candidates = products[~products["product_id"].isin(low_stock_set)]
    overstock_set = set(candidates.sample(n=max(4, n_prod // 24), random_state=int(rng.integers(1e9)))["product_id"])

    for prod in products.itertuples():
        demand = weekly.get(prod.product_id, pd.Series(dtype=float)).reindex(weeks, fill_value=0)
        avg_week = max(demand.mean(), 0.5)
        supplier = sup.loc[prod.supplier_id]
        lead_weeks = int(np.ceil(supplier["lead_time_days"] / 7))
        reorder_point = avg_week * (lead_weeks + 3)
        order_qty = max(int(avg_week * 10), 5)
        stock = int(avg_week * 6) + 5
        add(pd.Timestamp(START_DATE), prod.product_id, None, "OPENING", stock, prod.unit_cost)
        pipeline = []  # (arrival_week_index, qty, expected_date)
        for wi, wk in enumerate(weeks):
            # receive arrivals
            for item in [p for p in pipeline if p[0] == wi]:
                _, q, exp_date, arr_date = item
                add(arr_date, prod.product_id, prod.supplier_id, "RECEIPT", q, prod.unit_cost, exp_date)
                stock += q
            pipeline = [p for p in pipeline if p[0] != wi]
            sold = int(demand.iloc[wi])
            if sold > stock:  # emergency top-up from another warehouse (keeps stock non-negative)
                q = sold - stock + order_qty // 2
                add(wk - pd.Timedelta(days=3), prod.product_id, prod.supplier_id, "RECEIPT", q, prod.unit_cost,
                    (wk - pd.Timedelta(days=3)).date())
                stock += q
            if sold > 0:
                add(wk, prod.product_id, None, "SHIPMENT", -sold, prod.unit_cost)
                stock -= sold
            # returns (small) and shrinkage adjustments
            if sold > 4 and rng.random() < 0.12:
                r = int(max(1, sold * rng.uniform(0.02, 0.08)))
                add(wk, prod.product_id, None, "RETURN", r, prod.unit_cost)
                stock += r
            if rng.random() < 0.04 and stock > 3:
                a = -int(rng.integers(1, min(stock, 6) + 1))
                add(wk, prod.product_id, None, "ADJUSTMENT", a, prod.unit_cost)
                stock += a
            # reorder decision
            in_transit = sum(p[1] for p in pipeline)
            late_2025 = wk >= pd.Timestamp("2025-10-15")
            suppress = prod.product_id in low_stock_set and late_2025
            if stock + in_transit < reorder_point and not suppress:
                expected = wk + pd.Timedelta(days=int(supplier["lead_time_days"]))
                delay = 0 if rng.random() < supplier["_on_time_prob"] else int(rng.integers(2, 16))
                arrival = expected + pd.Timedelta(days=delay)
                arr_wi = int(np.searchsorted(weeks, arrival))
                if arr_wi < len(weeks):
                    pipeline.append((arr_wi, order_qty, expected.date(), arrival))
            if prod.product_id in overstock_set and wk == pd.Timestamp("2025-09-28"):
                q = order_qty * 6  # Story: bulk over-purchase
                add(wk, prod.product_id, prod.supplier_id, "RECEIPT", q, prod.unit_cost, wk.date())
                stock += q
        products.loc[products["product_id"] == prod.product_id, "reorder_point"] = int(round(reorder_point))

    inv = pd.DataFrame(rows)
    # Story: three large write-offs (damage/theft) - inventory anomalies
    big = rng.choice(products["product_id"], size=3, replace=False)
    for pid, d in zip(big, ["2024-08-18", "2025-03-09", "2025-11-23"]):
        mid += 1
        cost = float(products.loc[products["product_id"] == pid, "unit_cost"].iloc[0])
        inv.loc[len(inv)] = {"movement_id": f"MOV{mid:07d}", "movement_date": date.fromisoformat(d),
                             "product_id": pid, "supplier_id": None, "movement_type": "ADJUSTMENT",
                             "quantity": -int(rng.integers(60, 140)), "unit_cost": cost, "expected_date": None}
    inv = inv.sort_values(["movement_date", "movement_id"]).reset_index(drop=True)
    truth = {"low_stock_products": sorted(low_stock_set), "overstock_products": sorted(overstock_set),
             "write_off_products": sorted(big.tolist())}
    return inv, truth


def _generate_expenses(rng) -> pd.DataFrame:
    rows = []
    months = pd.date_range(START_DATE, END_DATE, freq="MS")
    bu_scale = {"ELEC": 1.2, "HOME": 1.0, "FASH": 1.0, "GROC": 0.9, "SPRT": 0.6}
    eid = 0
    for m in months:
        t = (m.year - 2024) * 12 + m.month - 1
        for rcode, _, _, share in REGIONS:
            for bu, scale in bu_scale.items():
                for cat, base in EXPENSE_CATEGORIES.items():
                    amount = base * share * scale * (1.005 ** t) * rng.normal(1, 0.05)
                    if cat == "Marketing" and m.month in (9, 10):
                        amount *= 1.6  # pre-festive campaigns
                    if cat == "Marketing" and rcode == "WEST" and m == pd.Timestamp("2025-08-01"):
                        amount *= 3.5  # Story: unexplained marketing spike
                    if cat == "Logistics" and rcode == "CENTRAL" and m >= pd.Timestamp("2025-07-01"):
                        amount *= 1.6 + 0.05 * (m.month - 7)  # Story: rising logistics cost
                    eid += 1
                    day = int(rng.integers(1, 28))
                    rows.append({
                        "expense_id": f"EXP{eid:06d}",
                        "expense_date": date(m.year, m.month, day),
                        "region": rcode,
                        "business_unit": bu,
                        "category": cat,
                        "amount": round(float(amount), 2),
                        "description": f"{cat} - {rcode.title()} - {m.strftime('%b %Y')}",
                    })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Data-quality problems (make the raw files "messy" on purpose)
# ---------------------------------------------------------------------------

def _fmt_date(d: date, style: int) -> str:
    if style == 0:
        return d.isoformat()  # 2024-03-05
    if style == 1:
        return d.strftime("%d/%m/%Y")  # 05/03/2024 (day first)
    return d.strftime("%d-%b-%Y")  # 05-Mar-2024


def _mixed_dates(rng, series: pd.Series, p=(0.7, 0.2, 0.1)) -> pd.Series:
    styles = rng.choice([0, 1, 2], size=len(series), p=p)
    return pd.Series([_fmt_date(d, s) if pd.notna(d) else None for d, s in zip(series, styles)], index=series.index)


def _money(x: float) -> str:
    return f"₹{x:,.2f}"


def _make_messy_sales(rng, sales: pd.DataFrame, products: pd.DataFrame, n_future_rows: int = 0):
    df = sales.copy().astype(object)
    n = len(df)
    log = {}

    def pick(frac):
        return rng.choice(n, size=max(1, int(n * frac)), replace=False)

    df["transaction_date"] = _mixed_dates(rng, sales["transaction_date"])
    region_variants = {"NORTH": ["North", "north", "NORTH ", " North"], "SOUTH": ["South", "south", "SOUTH"],
                       "EAST": ["East", "east ", "EAST"], "WEST": ["West", "west", "WEST "],
                       "CENTRAL": ["Central", "central", "CENTRAL"]}
    df["region"] = [rng.choice(region_variants[r]) for r in sales["region"]]
    channel_variants = {"STORE": ["Retail Store", "retail store", "Store", "STORE"],
                        "ONLINE": ["Online Store", "online", "Web", "ONLINE"],
                        "APP": ["Mobile App", "app", "APP", "mobile app"],
                        "MARKET": ["Marketplace", "marketplace", "MARKET"]}
    df["sales_channel"] = [rng.choice(channel_variants[c]) for c in sales["sales_channel"]]

    idx = pick(0.03)
    df.loc[idx, "unit_price"] = [_money(float(v)) for v in sales.loc[idx, "unit_price"]]
    log["currency_formatted_prices"] = len(idx)
    idx = pick(0.004)
    df.loc[idx, "discount_pct"] = [f"{int(round(float(v) * 100))}%" for v in sales.loc[idx, "discount_pct"]]
    idx2 = pick(0.003)
    df.loc[idx2, "discount_pct"] = [round(float(v) * 100, 1) for v in sales.loc[idx2, "discount_pct"]]
    log["discounts_as_percent_numbers"] = len(idx) + len(idx2)
    idx = pick(0.01)
    df.loc[idx, "customer_id"] = [f" {c} " for c in sales.loc[idx, "customer_id"]]

    # Missing values
    for col, frac in [("discount_pct", 0.02), ("region", 0.01), ("customer_id", 0.004), ("quantity", 0.002)]:
        idx = pick(frac)
        df.loc[idx, col] = None
        log[f"missing_{col}"] = len(idx)

    # Invalid business records
    idx = pick(0.002)
    df.loc[idx, "quantity"] = [-abs(int(q)) if pd.notna(q) else -1 for q in sales.loc[idx, "quantity"]]
    log["negative_quantity"] = len(idx)
    idx = pick(0.001)
    df.loc[idx, "unit_price"] = 0
    log["zero_price"] = len(idx)
    idx = pick(0.001)
    df.loc[idx, "transaction_date"] = [f"2027-0{rng.integers(1, 9)}-1{rng.integers(0, 9)}" for _ in idx]
    log["future_dates"] = len(idx)
    idx = pick(0.0005)
    df.loc[idx, "transaction_date"] = "31/02/2025"
    log["impossible_dates"] = len(idx)
    idx = pick(0.001)
    df.loc[idx, "product_id"] = [f"P9{rng.integers(100, 999)}" for _ in idx]
    log["unknown_products"] = len(idx)

    # Re-sent transactions: same id, slightly different values (keep first occurrence)
    resent = df.loc[pick(0.003)].copy()
    resent["quantity"] = [int(q) + 1 if isinstance(q, (int, np.integer)) and q > 0 else q for q in resent["quantity"]]
    log["conflicting_duplicate_ids"] = len(resent)
    # Exact duplicate rows
    exact = df.loc[pick(0.015)].copy()
    log["exact_duplicate_rows"] = len(exact)
    df = pd.concat([df, resent, exact], ignore_index=True)
    # Shuffle duplicates into the file while keeping a mostly chronological order
    order_key = np.arange(len(df), dtype=float)
    order_key[n:] = rng.uniform(0, n, len(df) - n)
    df = df.iloc[np.argsort(order_key, kind="stable")].reset_index(drop=True)
    return df, log


def _make_messy_simple(rng, df: pd.DataFrame, dup_frac: float, date_cols=()):
    out = df.copy().astype(object)
    for c in date_cols:
        out[c] = _mixed_dates(rng, df[c])
    dups = out.sample(n=max(1, int(len(out) * dup_frac)), random_state=int(rng.integers(1e9)))
    return pd.concat([out, dups], ignore_index=True).sample(frac=1, random_state=int(rng.integers(1e9))).reset_index(drop=True)


def generate(out_dir: Path, seed: int = 42, n_transactions: int = 50_000, n_products: int = 240,
             n_customers: int = 8_000, write_samples: bool = True) -> GeneratedData:
    rng = np.random.default_rng(seed)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    regions, bus, channels, suppliers, products, customers = _build_dimensions(rng, n_products, n_customers)
    sales, sales_truth = _generate_sales(rng, products, customers, n_transactions)
    inventory, inv_truth = _generate_inventory(rng, products, suppliers, sales)
    expenses = _generate_expenses(rng)

    # Customers sign up before their first purchase
    first_buy = pd.to_datetime(sales.groupby("customer_id")["transaction_date"].min())
    signup = []
    for cid, active_from in zip(customers["customer_id"], customers["_active_from"]):
        fb = first_buy.get(cid)
        base = fb.date() if fb is not None and not pd.isna(fb) else active_from
        signup.append(min(base, END_DATE) - timedelta(days=int(rng.integers(0, 200))))
    customers["signup_date"] = signup

    # ---- Write messy raw files ----
    regions.to_csv(out_dir / "regions.csv", index=False)
    bus.to_csv(out_dir / "business_units.csv", index=False)
    channels.to_csv(out_dir / "sales_channels.csv", index=False)

    sup_out = suppliers.drop(columns=["_on_time_prob"])
    sup_out.to_excel(out_dir / "suppliers.xlsx", index=False, sheet_name="suppliers")

    prod_out = products.drop(columns=["_popularity", "_trend"]).astype(object)
    i = rng.choice(len(prod_out), size=len(prod_out) // 5, replace=False)
    prod_out.loc[i, "category"] = [c.upper() + " " if k % 2 else c.lower() for k, c in enumerate(prod_out.loc[i, "category"])]
    i = rng.choice(len(prod_out), size=len(prod_out) // 10, replace=False)
    prod_out.loc[i, "list_price"] = [_money(float(v)) for v in prod_out.loc[i, "list_price"]]
    i = rng.choice(len(prod_out), size=max(1, len(prod_out) // 30), replace=False)
    prod_out.loc[i, "subcategory"] = None
    prod_out = pd.concat([prod_out, prod_out.sample(n=3, random_state=seed)], ignore_index=True)
    prod_out.to_csv(out_dir / "products.csv", index=False)

    cust_out = customers.drop(columns=["_active_from", "_active_to", "_activity"]).astype(object)
    i = rng.choice(len(cust_out), size=len(cust_out) // 8, replace=False)
    cust_out.loc[i, "email"] = [f"  {e.upper()} " for e in cust_out.loc[i, "email"]]
    i = rng.choice(len(cust_out), size=len(cust_out) // 10, replace=False)
    cust_out.loc[i, "customer_type"] = [t.lower() for t in cust_out.loc[i, "customer_type"]]
    i = rng.choice(len(cust_out), size=len(cust_out) // 30, replace=False)
    cust_out.loc[i, "city"] = None
    cust_out = _make_messy_simple(rng, cust_out, 0.01, date_cols=["signup_date"])
    cust_out.to_csv(out_dir / "customers.csv", index=False)

    sales_out, sales_dirty_log = _make_messy_sales(rng, sales, products)
    sales_out.to_csv(out_dir / "sales_transactions.csv", index=False)

    inv_out = inventory.astype(object)
    ship = inv_out.index[inv_out["movement_type"] == "SHIPMENT"]
    flip = rng.choice(ship, size=len(ship) // 20, replace=False)
    inv_out.loc[flip, "quantity"] = [abs(q) for q in inv_out.loc[flip, "quantity"]]  # sign errors
    variants = {"RECEIPT": ["receipt", "Receipt "], "SHIPMENT": ["shipment", "Shipment"], "RETURN": ["return"],
                "ADJUSTMENT": ["adjustment", "Adjustment"], "OPENING": ["opening"]}
    i = rng.choice(len(inv_out), size=len(inv_out) // 10, replace=False)
    inv_out.loc[i, "movement_type"] = [rng.choice(variants[t]) for t in inv_out.loc[i, "movement_type"]]
    i = rng.choice(len(inv_out), size=len(inv_out) // 100, replace=False)
    inv_out.loc[i, "unit_cost"] = None
    inv_out = _make_messy_simple(rng, inv_out, 0.01, date_cols=["movement_date"])
    inv_out.to_csv(out_dir / "inventory_movements.csv", index=False)

    exp_out = expenses.astype(object)
    i = rng.choice(len(exp_out), size=len(exp_out) // 8, replace=False)
    exp_out.loc[i, "amount"] = [_money(float(v)) for v in exp_out.loc[i, "amount"]]
    i = rng.choice(len(exp_out), size=len(exp_out) // 6, replace=False)
    exp_out.loc[i, "region"] = [r.title() for r in exp_out.loc[i, "region"]]
    bu_names = dict(BUSINESS_UNITS)
    i = rng.choice(len(exp_out), size=len(exp_out) // 6, replace=False)
    exp_out.loc[i, "business_unit"] = [bu_names[b] for b in exp_out.loc[i, "business_unit"]]
    i = rng.choice(len(exp_out), size=6, replace=False)
    exp_out.loc[i, "amount"] = [-abs(float(str(v).replace("₹", "").replace(",", ""))) for v in exp_out.loc[i, "amount"]]
    exp_out = _make_messy_simple(rng, exp_out, 0.01, date_cols=["expense_date"])
    exp_out.to_excel(out_dir / "expenses.xlsx", index=False, sheet_name="expenses")

    truth = {
        "seed": seed,
        "period": [START_DATE.isoformat(), END_DATE.isoformat()],
        "clean_sales_rows": int(len(sales)),
        "raw_sales_rows": int(len(sales_out)),
        "sales_quality_issues_injected": {k: int(v) for k, v in sales_dirty_log.items()},
        "stories": {
            "east_region_decline_from": "2025-07",
            "flash_sale_spike_day": "2025-07-15",
            "west_marketing_spike_month": "2025-08",
            "central_logistics_cost_rise_from": "2025-07",
            "unreliable_suppliers": ["BlueRiver Imports", "Sahyadri Logistics Goods"],
            "low_margin_products": sorted(products.loc[products["_trend"] == "low_margin", "product_id"].tolist()),
            "declining_products": sorted(products.loc[products["_trend"] == "declining", "product_id"].tolist()),
            **inv_truth,
            **{k: int(v) for k, v in sales_truth.items()},
        },
    }
    (out_dir / "generation_manifest.json").write_text(json.dumps(truth, indent=2))
    (out_dir / "SYNTHETIC_DATA_NOTICE.md").write_text(
        "# Synthetic data notice\n\nEvery file in this folder was produced by `backend/scripts/generate_data.py` "
        f"(seed={seed}). The company, customers, products, suppliers and all figures are **fictional**. "
        "The files intentionally contain data-quality problems (duplicates, missing values, mixed formats, "
        "invalid records) so that the ETL pipeline's cleaning and validation can be demonstrated.\n"
    )

    if write_samples:
        _write_sample_uploads(rng, out_dir.parent / "sample_uploads", products, customers, sales)

    return GeneratedData(regions, bus, channels, suppliers, products, customers, sales, inventory, expenses, truth)


def _write_sample_uploads(rng, sample_dir: Path, products, customers, sales):
    """Small files for demonstrating uploads in the UI (incremental load, Excel, failure)."""
    sample_dir.mkdir(parents=True, exist_ok=True)
    # 1. New batch: January 2026 sales + 50 rows already loaded (to show 'skipped existing')
    n_new = 1500
    days = pd.date_range("2026-01-01", "2026-01-31", freq="D")
    new = pd.DataFrame({
        "transaction_id": [f"TXN9{i:06d}" for i in range(1, n_new + 1)],
        "transaction_date": [pd.Timestamp(d).strftime("%Y-%m-%d") for d in rng.choice(days, n_new)],
        "customer_id": rng.choice(customers["customer_id"], n_new),
        "product_id": rng.choice(products["product_id"], n_new),
        "region": rng.choice([r[1] for r in REGIONS], n_new),
        "sales_channel": rng.choice(["Online Store", "Retail Store", "Mobile App", "Marketplace"], n_new),
        "quantity": rng.integers(1, 4, n_new),
    })
    price = products.set_index("product_id")["list_price"]
    new["unit_price"] = price.loc[new["product_id"]].values
    new["discount_pct"] = np.round(rng.uniform(0, 0.15, n_new), 2)
    overlap = sales.tail(50).copy()
    overlap["transaction_date"] = overlap["transaction_date"].astype(str)
    pd.concat([overlap, new], ignore_index=True).to_csv(sample_dir / "new_sales_batch_2026_01.csv", index=False)

    # 2. Excel expenses for January 2026
    rows = []
    for i, (rcode, *_rest) in enumerate(REGIONS):
        for j, cat in enumerate(EXPENSE_CATEGORIES):
            rows.append({"expense_id": f"EXP9{i}{j:03d}", "expense_date": "2026-01-15", "region": rcode,
                         "business_unit": "ELEC", "category": cat,
                         "amount": round(EXPENSE_CATEGORIES[cat] * 0.25 * float(rng.normal(1, 0.05)), 2),
                         "description": f"{cat} - Jan 2026"})
    pd.DataFrame(rows).to_excel(sample_dir / "expenses_2026_01.xlsx", index=False)

    # 3. A broken file (missing required columns) to demonstrate failure handling
    pd.DataFrame({"txn": ["X1", "X2"], "amount": [100, 200]}).to_csv(sample_dir / "broken_sales_missing_columns.csv", index=False)
    (sample_dir / "README.md").write_text(
        "# Sample upload files (synthetic)\n\n"
        "Use these on the **Data Management** page:\n\n"
        "| File | Dataset type | What it demonstrates |\n|---|---|---|\n"
        "| new_sales_batch_2026_01.csv | sales | Incremental load: 1,500 new rows; 50 rows already in the warehouse are skipped |\n"
        "| expenses_2026_01.xlsx | expenses | Excel ingestion |\n"
        "| broken_sales_missing_columns.csv | sales | Failure handling: the run reports which columns are missing |\n"
    )


def main():
    parser = argparse.ArgumentParser(description="Generate the synthetic BizIntel dataset")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "data" / "raw"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--transactions", type=int, default=50_000)
    parser.add_argument("--products", type=int, default=240)
    parser.add_argument("--customers", type=int, default=8_000)
    args = parser.parse_args()
    data = generate(Path(args.out), args.seed, args.transactions, args.products, args.customers)
    print(json.dumps({k: data.truth[k] for k in ("clean_sales_rows", "raw_sales_rows")}, indent=2))
    print(f"Files written to {args.out}")


if __name__ == "__main__":
    main()
