"""Dataset definitions: how each source file is validated, cleaned and mapped.

Every dataset follows the same template (see `DatasetProcessor.process`):

1. Check that all required columns exist (otherwise the file fails with a
   clear message listing the missing columns).
2. Trim whitespace / convert null-like tokens ("", "N/A", "null") to NULL.
3. Remove exact duplicate rows, then duplicate business keys (keep first).
4. Dataset-specific cleaning: parse dates & money, standardise text, impute.
5. Business validation: each failing row gets ONE rejection reason and is
   stored in `etl_rejected_record` for review.
6. Return rows ready to load + data quality metrics.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from app.core.exceptions import ETLError
from app.etl import cleaning as c
from app.etl.lookups import Lookups

MIN_VALID_DATE = date(2015, 1, 1)

EXPENSE_CATEGORIES = {"salaries": "Salaries", "rent": "Rent", "marketing": "Marketing", "logistics": "Logistics",
                      "utilities": "Utilities", "it & software": "IT & Software", "it": "IT & Software"}
CUSTOMER_TYPES = {"consumer": "Consumer", "b2c": "Consumer", "individual": "Consumer",
                  "small business": "Small Business", "sme": "Small Business",
                  "corporate": "Corporate", "enterprise": "Corporate", "b2b": "Corporate"}
MOVEMENT_TYPES = {"RECEIPT", "SHIPMENT", "ADJUSTMENT", "RETURN", "OPENING"}


class RowTracker:
    """Collects rejection reasons, fixes and imputations for each row."""

    def __init__(self, index: pd.Index):
        self.reason = pd.Series([None] * len(index), index=index, dtype=object)
        self.fixed = pd.Series(False, index=index)
        self.imputations: dict[str, int] = {}
        self.format_fixes: dict[str, int] = {}

    def reject(self, mask: pd.Series, reason: str) -> None:
        mask = mask.fillna(False).astype(bool) & self.reason.isna()
        self.reason[mask] = reason

    def fix(self, mask: pd.Series, name: str) -> None:
        mask = mask.fillna(False).astype(bool)
        n = int(mask.sum())
        if n:
            self.format_fixes[name] = self.format_fixes.get(name, 0) + n
            self.fixed |= mask

    def impute(self, mask: pd.Series, field_name: str) -> None:
        mask = mask.fillna(False).astype(bool)
        n = int(mask.sum())
        if n:
            self.imputations[field_name] = self.imputations.get(field_name, 0) + n
            self.fixed |= mask

    @property
    def valid(self) -> pd.Series:
        return self.reason.isna()


@dataclass
class TransformResult:
    records: pd.DataFrame
    rejected: pd.DataFrame
    metrics: dict = field(default_factory=dict)
    rows_read: int = 0
    exact_duplicates: int = 0
    key_duplicates: int = 0
    completeness_before: float = 100.0
    completeness_after: float = 100.0
    validity_before: float = 100.0
    validity_after: float = 100.0


class DatasetProcessor:
    name: str = ""
    label: str = ""
    order: int = 0  # load order: dimensions first
    required_columns: list[str] = []
    optional_columns: list[str] = []
    natural_key: str = ""
    column_aliases: dict[str, str] = {}
    target_table: str = ""
    target_key: str = ""  # natural key column name in the target table
    upsert: bool = False  # dimensions are upserted (SCD type 1); facts are insert-only

    def process(self, raw: pd.DataFrame, lookups: Lookups) -> TransformResult:
        if raw is None or raw.empty:
            raise ETLError(f"The {self.label} file contains no data rows.")
        df = c.normalize_columns(raw, self.column_aliases)
        missing = [col for col in self.required_columns if col not in df.columns]
        if missing:
            raise ETLError(
                f"{self.label} file is missing required column(s): {', '.join(missing)}. "
                f"Found columns: {', '.join(map(str, df.columns))}.",
                {"missing_columns": missing, "found_columns": list(map(str, df.columns))},
            )
        keep = self.required_columns + [col for col in self.optional_columns if col in df.columns]
        df = c.strip_and_nullify(df[keep])
        for col in self.optional_columns:
            if col not in df.columns:
                df[col] = np.nan
        df.index = pd.RangeIndex(start=2, stop=len(df) + 2)  # line number in the source file (row 1 = header)
        rows_read = len(df)
        completeness_before = c.completeness_pct(df, self.required_columns)

        # De-duplication
        exact_dupe = df.duplicated(keep="first")
        df = df[~exact_dupe]
        key_dupe = df[self.natural_key].notna() & df.duplicated(subset=[self.natural_key], keep="first")
        df = df[~key_dupe]
        raw_copy = df.copy()

        tracker = RowTracker(df.index)
        tracker.reject(df[self.natural_key].isna(), f"Missing {self.natural_key}")
        records = self.transform(df, tracker, lookups)

        valid = tracker.valid
        clean_rows = int(valid.sum())
        as_is_rows = int((valid & ~tracker.fixed).sum())
        rejected = raw_copy.loc[~valid].copy()
        rejected.insert(0, "_reason", tracker.reason[~valid])

        reason_counts = tracker.reason.dropna().value_counts().to_dict()
        metrics = {
            "imputations": tracker.imputations,
            "format_fixes": tracker.format_fixes,
            "rejection_reasons": {str(k): int(v) for k, v in reason_counts.items()},
            "null_counts_before": {col: int(raw_copy[col].isna().sum()) for col in self.required_columns},
        }
        return TransformResult(
            records=records.loc[valid[valid].index.intersection(records.index)],
            rejected=rejected,
            metrics=metrics,
            rows_read=rows_read,
            exact_duplicates=int(exact_dupe.sum()),
            key_duplicates=int(key_dupe.sum()),
            completeness_before=completeness_before,
            completeness_after=c.completeness_pct(df.loc[valid], self.required_columns),
            validity_before=round(100.0 * as_is_rows / rows_read, 2) if rows_read else 100.0,
            validity_after=round(100.0 * clean_rows / len(df), 2) if len(df) else 100.0,
        )

    # Implemented by each dataset: must write cleaned values back into `df`
    # (so completeness_after can be measured) and return target-table records.
    def transform(self, df: pd.DataFrame, t: RowTracker, lk: Lookups) -> pd.DataFrame:  # pragma: no cover
        raise NotImplementedError

    # Helpers shared by datasets --------------------------------------------
    @staticmethod
    def _dates(df, col, t: RowTracker, required=True, allow_future=False, label=None):
        label = label or col
        parsed, bad = c.parse_dates(df[col])
        if required:
            t.reject(df[col].isna(), f"Missing {label}")
        t.reject(bad, f"Unparseable {label}")
        today = date.today()
        out_of_range = parsed.map(lambda d: d is not None and (d < MIN_VALID_DATE or (not allow_future and d > today)))
        t.reject(out_of_range, f"{label} outside allowed range")
        t.fix(df[col].notna() & ~bad & ~c.is_iso_date(df[col]), f"{label}_format_normalized")
        df[col] = parsed
        return parsed

    @staticmethod
    def _numbers(df, col, t: RowTracker, required=True, label=None):
        label = label or col
        parsed, bad = c.parse_numbers(df[col])
        if required:
            t.reject(df[col].isna(), f"Missing {label}")
        t.reject(bad, f"Non-numeric {label}")
        t.fix(df[col].notna() & ~bad & ~c.is_plain_number(df[col]), f"{label}_format_normalized")
        df[col] = parsed
        return parsed

    @staticmethod
    def _canonical(df, col, aliases: dict[str, str], t: RowTracker, label=None, required=True):
        label = label or col
        mapped = c.map_with_aliases(df[col], aliases)
        if required:
            t.reject(df[col].isna(), f"Missing {label}")
        t.reject(df[col].notna() & mapped.isna(), f"Unknown {label}")
        t.fix(df[col].notna() & mapped.notna() & (df[col].astype("string") != mapped.astype("string")),
              f"{label}_standardized")
        df[col] = mapped
        return mapped


# ---------------------------------------------------------------------------
# Dimension datasets
# ---------------------------------------------------------------------------

class RegionsDataset(DatasetProcessor):
    name, label, order = "regions", "Regions", 1
    required_columns = ["region_code", "region_name"]
    optional_columns = ["hub_city", "country"]
    natural_key = "region_code"
    target_table, target_key, upsert = "dim_region", "region_code", True

    def transform(self, df, t, lk):
        df["region_code"] = df["region_code"].astype("string").str.upper().astype(object)
        df["region_name"] = c.title_text(df["region_name"])
        t.reject(df["region_name"].isna(), "Missing region_name")
        df["country"] = df["country"].fillna("India")
        return pd.DataFrame({"region_code": df["region_code"], "region_name": df["region_name"],
                             "hub_city": df["hub_city"], "country": df["country"]})


class BusinessUnitsDataset(DatasetProcessor):
    name, label, order = "business_units", "Business units", 2
    required_columns = ["business_unit_code", "business_unit_name"]
    natural_key = "business_unit_code"
    target_table, target_key, upsert = "dim_business_unit", "business_unit_code", True

    def transform(self, df, t, lk):
        df["business_unit_code"] = df["business_unit_code"].astype("string").str.upper().astype(object)
        t.reject(df["business_unit_name"].isna(), "Missing business_unit_name")
        return pd.DataFrame({"business_unit_code": df["business_unit_code"],
                             "business_unit_name": df["business_unit_name"]})


class ChannelsDataset(DatasetProcessor):
    name, label, order = "sales_channels", "Sales channels", 3
    required_columns = ["channel_code", "channel_name"]
    optional_columns = ["is_online"]
    natural_key = "channel_code"
    target_table, target_key, upsert = "dim_sales_channel", "channel_code", True

    def transform(self, df, t, lk):
        df["channel_code"] = df["channel_code"].astype("string").str.upper().astype(object)
        online = df["is_online"].astype("string").str.lower().isin(["true", "1", "yes", "y"])
        return pd.DataFrame({"channel_code": df["channel_code"], "channel_name": df["channel_name"],
                             "is_online": online.astype(bool)})


class SuppliersDataset(DatasetProcessor):
    name, label, order = "suppliers", "Suppliers", 4
    required_columns = ["supplier_id", "supplier_name", "lead_time_days"]
    optional_columns = ["country"]
    natural_key = "supplier_id"
    column_aliases = {"supplier_code": "supplier_id"}
    target_table, target_key, upsert = "dim_supplier", "supplier_code", True

    def transform(self, df, t, lk):
        df["supplier_id"] = df["supplier_id"].astype("string").str.upper().astype(object)
        lead = self._numbers(df, "lead_time_days", t)
        t.reject(lead.notna() & (lead <= 0), "Non-positive lead_time_days")
        t.reject(df["supplier_name"].isna(), "Missing supplier_name")
        return pd.DataFrame({"supplier_code": df["supplier_id"], "supplier_name": df["supplier_name"],
                             "country": df["country"],
                             "contracted_lead_time_days": lead.fillna(0).astype(int)})


class ProductsDataset(DatasetProcessor):
    name, label, order = "products", "Products", 5
    required_columns = ["product_id", "product_name", "category", "business_unit_code", "list_price", "unit_cost"]
    optional_columns = ["subcategory", "supplier_id", "reorder_point"]
    natural_key = "product_id"
    column_aliases = {"product_code": "product_id", "price": "list_price", "cost": "unit_cost"}
    target_table, target_key, upsert = "dim_product", "product_code", True

    def transform(self, df, t, lk):
        df["product_id"] = df["product_id"].astype("string").str.upper().astype(object)
        original_cat = df["category"].copy()
        df["category"] = c.title_text(df["category"])
        t.fix(original_cat.notna() & (original_cat.astype("string") != df["category"].astype("string")),
              "category_standardized")
        t.reject(df["product_name"].isna(), "Missing product_name")
        t.reject(df["category"].isna(), "Missing category")
        bu = self._canonical(df, "business_unit_code", lk.bu_alias, t, "business unit")
        price = self._numbers(df, "list_price", t)
        cost = self._numbers(df, "unit_cost", t)
        t.reject(price.notna() & (price <= 0), "Non-positive list_price")
        t.reject(cost.notna() & (cost < 0), "Negative unit_cost")
        sub_missing = df["subcategory"].isna()
        t.impute(sub_missing, "subcategory")
        df["subcategory"] = df["subcategory"].fillna("Unspecified")
        supplier_code = df["supplier_id"].astype("string").str.upper()
        t.reject(supplier_code.notna() & ~supplier_code.isin(list(lk.supplier_key)), "Unknown supplier_id")
        reorder, _ = c.parse_numbers(df["reorder_point"])
        return pd.DataFrame({
            "product_code": df["product_id"], "product_name": df["product_name"], "category": df["category"],
            "subcategory": df["subcategory"],
            "business_unit_key": bu.map(lk.bu_key),
            "supplier_key": supplier_code.map(lk.supplier_key).astype(object),
            "list_price": price.round(2), "unit_cost": cost.round(2),
            "reorder_point": reorder.fillna(0).round().astype(int), "is_active": True,
        })


class CustomersDataset(DatasetProcessor):
    name, label, order = "customers", "Customers", 6
    required_columns = ["customer_id", "customer_name", "customer_type", "region_code"]
    optional_columns = ["email", "city", "signup_date"]
    natural_key = "customer_id"
    column_aliases = {"customer_code": "customer_id", "region": "region_code", "segment": "customer_type"}
    target_table, target_key, upsert = "dim_customer", "customer_code", True

    def transform(self, df, t, lk):
        df["customer_id"] = df["customer_id"].astype("string").str.upper().astype(object)
        t.reject(df["customer_name"].isna(), "Missing customer_name")
        ctype = self._canonical(df, "customer_type", CUSTOMER_TYPES, t, "customer_type")
        region = self._canonical(df, "region_code", lk.region_alias, t, "region")
        email_clean = df["email"].astype("string").str.strip().str.lower()
        t.fix(df["email"].notna() & (df["email"].astype("string") != email_clean), "email_normalized")
        t.reject(email_clean.notna() & ~email_clean.str.contains(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", regex=True).fillna(False),
                 "Invalid email")
        df["email"] = email_clean.astype(object)
        signup = self._dates(df, "signup_date", t, required=False, label="signup_date")
        return pd.DataFrame({
            "customer_code": df["customer_id"], "customer_name": df["customer_name"], "email": df["email"],
            "customer_type": ctype, "region_key": region.map(lk.region_key), "city": df["city"],
            "signup_date": signup,
        })


# ---------------------------------------------------------------------------
# Fact datasets
# ---------------------------------------------------------------------------

class SalesDataset(DatasetProcessor):
    name, label, order = "sales", "Sales transactions", 10
    required_columns = ["transaction_id", "transaction_date", "customer_id", "product_id", "sales_channel",
                        "quantity", "unit_price"]
    optional_columns = ["region", "discount_pct"]
    natural_key = "transaction_id"
    column_aliases = {"date": "transaction_date", "order_date": "transaction_date", "channel": "sales_channel",
                      "qty": "quantity", "price": "unit_price", "discount": "discount_pct"}
    target_table, target_key = "fact_sales", "transaction_id"

    def transform(self, df, t, lk):
        df["transaction_id"] = df["transaction_id"].astype("string").str.upper().astype(object)
        sale_date = self._dates(df, "transaction_date", t, label="transaction_date")
        # IDs: strip already done; standardise case
        df["customer_id"] = df["customer_id"].astype("string").str.upper().astype(object)
        df["product_id"] = df["product_id"].astype("string").str.upper().astype(object)
        t.reject(df["customer_id"].isna(), "Missing customer_id")
        t.reject(df["customer_id"].notna() & ~df["customer_id"].isin(list(lk.customer)), "Unknown customer_id")
        t.reject(df["product_id"].isna(), "Missing product_id")
        t.reject(df["product_id"].notna() & ~df["product_id"].isin(list(lk.product)), "Unknown product_id")
        channel = self._canonical(df, "sales_channel", lk.channel_alias, t, "sales_channel")

        qty = self._numbers(df, "quantity", t)
        t.reject(qty.notna() & (qty <= 0), "Non-positive quantity")
        t.reject(qty.notna() & (qty != qty.round()), "Fractional quantity")
        price = self._numbers(df, "unit_price", t)
        t.reject(price.notna() & (price <= 0), "Non-positive unit_price")

        # Discount: '15%' or 15 -> 0.15; missing -> 0 (no discount recorded)
        parsed = df["discount_pct"].map(c.parse_discount)
        discount = pd.Series([p[0] for p in parsed], index=df.index, dtype=float)
        t.fix(pd.Series([p[1] for p in parsed], index=df.index), "discount_percent_converted")
        t.reject(df["discount_pct"].notna() & discount.isna(), "Non-numeric discount_pct")
        missing_disc = df["discount_pct"].isna()
        t.impute(missing_disc, "discount_pct (missing -> 0)")
        discount = discount.where(~missing_disc, 0.0)
        t.reject((discount < 0) | (discount >= 1), "discount_pct out of range")
        df["discount_pct"] = discount

        # Region: standardise text; if missing, impute customer's home region
        region_text = df["region"].copy()
        region = c.map_with_aliases(region_text, lk.region_alias)
        t.reject(region_text.notna() & region.isna(), "Unknown region")
        t.fix(region_text.notna() & region.notna() & (region_text.astype("string") != region.astype("string")),
              "region_standardized")
        cust_region = df["customer_id"].map(lambda code: lk.region_code_by_key.get(lk.customer.get(code, (None, None))[1]))
        needs_impute = region_text.isna()
        t.impute(needs_impute & cust_region.notna(), "region (from customer)")
        region = region.where(~needs_impute, cust_region)
        t.reject(region.isna(), "Missing region")
        df["region"] = region

        product = df["product_id"].map(lk.product)
        unit_cost = product.map(lambda p: p[1] if isinstance(p, tuple) else np.nan)
        gross = (qty * price).round(2)
        net = (gross * (1 - discount)).round(2)
        cost = (qty * unit_cost).round(2)
        return pd.DataFrame({
            "transaction_id": df["transaction_id"],
            "date_key": sale_date.map(lambda d: int(d.strftime("%Y%m%d")) if d else None),
            "customer_key": df["customer_id"].map(lambda code: lk.customer.get(code, (None,))[0]),
            "product_key": product.map(lambda p: p[0] if isinstance(p, tuple) else None),
            "region_key": region.map(lk.region_key),
            "business_unit_key": product.map(lambda p: p[2] if isinstance(p, tuple) else None),
            "channel_key": channel.map(lk.channel_key),
            "quantity": qty, "unit_price": price.round(2), "discount_pct": discount.round(4),
            "gross_amount": gross, "net_revenue": net, "cost_amount": cost, "profit": (net - cost).round(2),
            "_date": sale_date,
        })


class InventoryDataset(DatasetProcessor):
    name, label, order = "inventory", "Inventory movements", 11
    required_columns = ["movement_id", "movement_date", "product_id", "movement_type", "quantity"]
    optional_columns = ["supplier_id", "unit_cost", "expected_date"]
    natural_key = "movement_id"
    target_table, target_key = "fact_inventory", "movement_id"

    def transform(self, df, t, lk):
        df["movement_id"] = df["movement_id"].astype("string").str.upper().astype(object)
        mdate = self._dates(df, "movement_date", t, label="movement_date")
        df["product_id"] = df["product_id"].astype("string").str.upper().astype(object)
        t.reject(df["product_id"].notna() & ~df["product_id"].isin(list(lk.product)), "Unknown product_id")

        mtype_raw = df["movement_type"].astype("string")
        mtype = mtype_raw.str.strip().str.upper()
        t.fix(mtype_raw.notna() & (mtype_raw != mtype), "movement_type_standardized")
        t.reject(mtype.notna() & ~mtype.isin(list(MOVEMENT_TYPES)), "Unknown movement_type")
        df["movement_type"] = mtype.astype(object)

        qty = self._numbers(df, "quantity", t)
        t.reject(qty.notna() & (qty == 0), "Zero quantity")
        # Sign convention: inbound positive, shipments negative. Fix sign errors.
        inbound = mtype.isin(["RECEIPT", "RETURN", "OPENING"]).fillna(False).astype(bool)
        outbound = (mtype == "SHIPMENT").fillna(False).astype(bool)
        wrong_sign = (inbound & (qty < 0)) | (outbound & (qty > 0))
        t.fix(wrong_sign, "quantity_sign_corrected")
        qty = qty.where(~inbound, qty.abs()).where(~outbound, -qty.abs())

        product = df["product_id"].map(lk.product)
        cost, bad_cost = c.parse_numbers(df["unit_cost"])
        t.reject(bad_cost, "Non-numeric unit_cost")
        missing_cost = df["unit_cost"].isna()
        t.impute(missing_cost & product.notna(), "unit_cost (from product master)")
        cost = cost.where(~missing_cost, product.map(lambda p: p[1] if isinstance(p, tuple) else np.nan))

        supplier = df["supplier_id"].astype("string").str.upper()
        t.reject(supplier.notna() & ~supplier.isin(list(lk.supplier_key)), "Unknown supplier_id")
        expected, bad_exp = c.parse_dates(df["expected_date"])
        t.reject(bad_exp, "Unparseable expected_date")
        delay = pd.Series(
            [(m - e).days if (m is not None and e is not None) else None for m, e in zip(mdate, expected)],
            index=df.index, dtype=object,
        )
        is_receipt = (mtype == "RECEIPT").fillna(False).astype(bool)
        return pd.DataFrame({
            "movement_id": df["movement_id"],
            "date_key": mdate.map(lambda d: int(d.strftime("%Y%m%d")) if d else None),
            "product_key": product.map(lambda p: p[0] if isinstance(p, tuple) else None),
            "supplier_key": supplier.map(lk.supplier_key).astype(object),
            "movement_type": df["movement_type"], "quantity": qty, "unit_cost": cost.round(2),
            "expected_date": expected.where(is_receipt, None),
            "delay_days": delay.where(is_receipt, None),
            "_date": mdate,
        })


class ExpensesDataset(DatasetProcessor):
    name, label, order = "expenses", "Operational expenses", 12
    required_columns = ["expense_id", "expense_date", "region", "business_unit", "category", "amount"]
    optional_columns = ["description"]
    natural_key = "expense_id"
    column_aliases = {"expense_category": "category", "region_code": "region", "business_unit_code": "business_unit"}
    target_table, target_key = "fact_expenses", "expense_id"

    def transform(self, df, t, lk):
        df["expense_id"] = df["expense_id"].astype("string").str.upper().astype(object)
        edate = self._dates(df, "expense_date", t, label="expense_date")
        region = self._canonical(df, "region", lk.region_alias, t, "region")
        bu = self._canonical(df, "business_unit", lk.bu_alias, t, "business unit")
        cat = self._canonical(df, "category", EXPENSE_CATEGORIES, t, "expense category")
        amount = self._numbers(df, "amount", t)
        t.reject(amount.notna() & (amount <= 0), "Non-positive amount")
        return pd.DataFrame({
            "expense_id": df["expense_id"],
            "date_key": edate.map(lambda d: int(d.strftime("%Y%m%d")) if d else None),
            "region_key": region.map(lk.region_key), "business_unit_key": bu.map(lk.bu_key),
            "expense_category": cat, "amount": amount.round(2), "description": df["description"],
            "_date": edate,
        })


DATASETS: dict[str, DatasetProcessor] = {
    p.name: p for p in [
        RegionsDataset(), BusinessUnitsDataset(), ChannelsDataset(), SuppliersDataset(), ProductsDataset(),
        CustomersDataset(), SalesDataset(), InventoryDataset(), ExpensesDataset(),
    ]
}

# Keywords used to guess the dataset from a file name when not given explicitly
_FILENAME_HINTS = [
    ("business_unit", "business_units"), ("channel", "sales_channels"), ("region", "regions"),
    ("supplier", "suppliers"), ("product", "products"), ("customer", "customers"),
    ("inventory", "inventory"), ("movement", "inventory"), ("expense", "expenses"),
    ("sales", "sales"), ("transaction", "sales"),
]


def detect_dataset_type(filename: str) -> str | None:
    name = filename.lower()
    for hint, dataset in _FILENAME_HINTS:
        if hint in name:
            return dataset
    return None
