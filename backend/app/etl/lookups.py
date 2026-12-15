"""In-memory lookup tables (natural code -> surrogate key) used during ETL."""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    DimBusinessUnit,
    DimCustomer,
    DimProduct,
    DimRegion,
    DimSalesChannel,
    DimSupplier,
)

# Extra free-text spellings seen in source systems -> canonical channel code
CHANNEL_EXTRA_ALIASES = {
    "web": "ONLINE", "website": "ONLINE", "online": "ONLINE", "e-commerce": "ONLINE",
    "store": "STORE", "retail": "STORE", "in-store": "STORE", "shop": "STORE",
    "app": "APP", "mobile": "APP", "android": "APP", "ios": "APP",
    "market": "MARKET", "marketplace": "MARKET",
}


@dataclass
class Lookups:
    region_key: dict[str, int] = field(default_factory=dict)        # code -> key
    region_alias: dict[str, str] = field(default_factory=dict)      # lower text -> code
    bu_key: dict[str, int] = field(default_factory=dict)
    bu_alias: dict[str, str] = field(default_factory=dict)
    channel_key: dict[str, int] = field(default_factory=dict)
    channel_alias: dict[str, str] = field(default_factory=dict)
    supplier_key: dict[str, int] = field(default_factory=dict)
    product: dict[str, tuple[int, float, int]] = field(default_factory=dict)  # code -> (key, unit_cost, bu_key)
    customer: dict[str, tuple[int, int | None]] = field(default_factory=dict)  # code -> (key, region_key)
    region_code_by_key: dict[int, str] = field(default_factory=dict)

    @classmethod
    def load(cls, session: Session) -> "Lookups":
        lk = cls()
        for key, code, name in session.execute(
            select(DimRegion.region_key, DimRegion.region_code, DimRegion.region_name)
        ):
            lk.region_key[code] = key
            lk.region_code_by_key[key] = code
            lk.region_alias[code.lower()] = code
            lk.region_alias[name.lower()] = code
        for key, code, name in session.execute(
            select(DimBusinessUnit.business_unit_key, DimBusinessUnit.business_unit_code,
                   DimBusinessUnit.business_unit_name)
        ):
            lk.bu_key[code] = key
            lk.bu_alias[code.lower()] = code
            lk.bu_alias[name.lower()] = code
        for key, code, name in session.execute(
            select(DimSalesChannel.channel_key, DimSalesChannel.channel_code, DimSalesChannel.channel_name)
        ):
            lk.channel_key[code] = key
            lk.channel_alias[code.lower()] = code
            lk.channel_alias[name.lower()] = code
        for alias, code in CHANNEL_EXTRA_ALIASES.items():
            if code in lk.channel_key:
                lk.channel_alias.setdefault(alias, code)
        for key, code in session.execute(select(DimSupplier.supplier_key, DimSupplier.supplier_code)):
            lk.supplier_key[code] = key
        for key, code, cost, bu in session.execute(
            select(DimProduct.product_key, DimProduct.product_code, DimProduct.unit_cost,
                   DimProduct.business_unit_key)
        ):
            lk.product[code] = (key, float(cost), bu)
        for key, code, region in session.execute(
            select(DimCustomer.customer_key, DimCustomer.customer_code, DimCustomer.region_key)
        ):
            lk.customer[code] = (key, region)
        return lk
