"""Star-schema data warehouse tables.

Dimensions describe *who / what / where / when*; facts hold the measurable
events (sales, inventory movements, expenses). Every fact row references its
dimensions through integer surrogate keys, which keeps joins fast and lets us
change descriptive attributes without touching the facts.

Natural (business) keys such as `transaction_id` are UNIQUE: the ETL uses them
for incremental loading and to prevent duplicate ingestion.
"""
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

# ---------------------------------------------------------------------------
# Dimensions
# ---------------------------------------------------------------------------


class DimDate(Base):
    __tablename__ = "dim_date"

    date_key: Mapped[int] = mapped_column(Integer, primary_key=True)  # YYYYMMDD
    full_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False)
    year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    quarter: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    month_name: Mapped[str] = mapped_column(String(10), nullable=False)
    year_month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)  # 2025-03
    week_of_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    day_of_month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 1=Mon..7=Sun
    day_name: Mapped[str] = mapped_column(String(10), nullable=False)
    is_weekend: Mapped[bool] = mapped_column(Boolean, nullable=False)

    __table_args__ = (
        CheckConstraint("month BETWEEN 1 AND 12", name="ck_dim_date_month"),
        CheckConstraint("quarter BETWEEN 1 AND 4", name="ck_dim_date_quarter"),
    )


class DimRegion(Base):
    __tablename__ = "dim_region"

    region_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    region_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    region_name: Mapped[str] = mapped_column(String(60), nullable=False)
    hub_city: Mapped[str | None] = mapped_column(String(60))
    country: Mapped[str] = mapped_column(String(60), nullable=False, default="India")


class DimBusinessUnit(Base):
    __tablename__ = "dim_business_unit"

    business_unit_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_unit_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    business_unit_name: Mapped[str] = mapped_column(String(80), nullable=False)


class DimSalesChannel(Base):
    __tablename__ = "dim_sales_channel"

    channel_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    channel_name: Mapped[str] = mapped_column(String(60), nullable=False)
    is_online: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class DimSupplier(Base):
    __tablename__ = "dim_supplier"

    supplier_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    supplier_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    supplier_name: Mapped[str] = mapped_column(String(120), nullable=False)
    country: Mapped[str | None] = mapped_column(String(60))
    contracted_lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (CheckConstraint("contracted_lead_time_days > 0", name="ck_supplier_lead_time"),)


class DimProduct(Base):
    __tablename__ = "dim_product"

    product_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    product_name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    subcategory: Mapped[str | None] = mapped_column(String(60))
    business_unit_key: Mapped[int] = mapped_column(
        ForeignKey("dim_business_unit.business_unit_key"), nullable=False, index=True
    )
    supplier_key: Mapped[int | None] = mapped_column(ForeignKey("dim_supplier.supplier_key"), index=True)
    list_price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    unit_cost: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    reorder_point: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        CheckConstraint("list_price > 0", name="ck_product_price_positive"),
        CheckConstraint("unit_cost >= 0", name="ck_product_cost_nonneg"),
    )


class DimCustomer(Base):
    __tablename__ = "dim_customer"

    customer_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str | None] = mapped_column(String(160))
    customer_type: Mapped[str] = mapped_column(String(30), nullable=False)  # Consumer / Corporate / Small Business
    region_key: Mapped[int | None] = mapped_column(ForeignKey("dim_region.region_key"), index=True)
    city: Mapped[str | None] = mapped_column(String(60))
    signup_date: Mapped[date | None] = mapped_column(Date)


# ---------------------------------------------------------------------------
# Facts
# ---------------------------------------------------------------------------


class FactSales(Base):
    """One row per sales transaction line (grain: transaction)."""

    __tablename__ = "fact_sales"

    sales_key: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    transaction_id: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    date_key: Mapped[int] = mapped_column(ForeignKey("dim_date.date_key"), nullable=False)
    customer_key: Mapped[int] = mapped_column(ForeignKey("dim_customer.customer_key"), nullable=False)
    product_key: Mapped[int] = mapped_column(ForeignKey("dim_product.product_key"), nullable=False)
    region_key: Mapped[int] = mapped_column(ForeignKey("dim_region.region_key"), nullable=False)
    business_unit_key: Mapped[int] = mapped_column(
        ForeignKey("dim_business_unit.business_unit_key"), nullable=False
    )
    channel_key: Mapped[int] = mapped_column(ForeignKey("dim_sales_channel.channel_key"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    discount_pct: Mapped[float] = mapped_column(Numeric(5, 4), nullable=False, default=0)
    gross_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    net_revenue: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    cost_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    profit: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    etl_run_id: Mapped[int | None] = mapped_column(ForeignKey("etl_run.id", ondelete="SET NULL"))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_sales_quantity_positive"),
        CheckConstraint("unit_price > 0", name="ck_sales_price_positive"),
        CheckConstraint("discount_pct >= 0 AND discount_pct < 1", name="ck_sales_discount_range"),
        Index("ix_fact_sales_date", "date_key"),
        Index("ix_fact_sales_customer", "customer_key"),
        Index("ix_fact_sales_product", "product_key"),
        Index("ix_fact_sales_region_date", "region_key", "date_key"),
        Index("ix_fact_sales_bu", "business_unit_key"),
        Index("ix_fact_sales_channel", "channel_key"),
    )


class FactInventory(Base):
    """One row per inventory movement at the central distribution centre.

    quantity is signed: receipts/returns are positive, shipments/adjustments
    (shrinkage, damage) are negative. Current stock = SUM(quantity).
    """

    __tablename__ = "fact_inventory"

    inventory_key: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    movement_id: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    date_key: Mapped[int] = mapped_column(ForeignKey("dim_date.date_key"), nullable=False)
    product_key: Mapped[int] = mapped_column(ForeignKey("dim_product.product_key"), nullable=False)
    supplier_key: Mapped[int | None] = mapped_column(ForeignKey("dim_supplier.supplier_key"))
    movement_type: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    expected_date: Mapped[date | None] = mapped_column(Date)  # receipts only
    delay_days: Mapped[int | None] = mapped_column(Integer)  # receipts only (actual - expected)
    etl_run_id: Mapped[int | None] = mapped_column(ForeignKey("etl_run.id", ondelete="SET NULL"))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('RECEIPT','SHIPMENT','ADJUSTMENT','RETURN','OPENING')",
            name="ck_inventory_movement_type",
        ),
        CheckConstraint("quantity <> 0", name="ck_inventory_quantity_nonzero"),
        Index("ix_fact_inventory_product_date", "product_key", "date_key"),
        Index("ix_fact_inventory_type", "movement_type"),
    )


class FactExpenses(Base):
    __tablename__ = "fact_expenses"

    expense_key: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    expense_id: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    date_key: Mapped[int] = mapped_column(ForeignKey("dim_date.date_key"), nullable=False)
    region_key: Mapped[int] = mapped_column(ForeignKey("dim_region.region_key"), nullable=False)
    business_unit_key: Mapped[int] = mapped_column(
        ForeignKey("dim_business_unit.business_unit_key"), nullable=False
    )
    expense_category: Mapped[str] = mapped_column(String(40), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    description: Mapped[str | None] = mapped_column(String(200))
    etl_run_id: Mapped[int | None] = mapped_column(ForeignKey("etl_run.id", ondelete="SET NULL"))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_expense_amount_positive"),
        Index("ix_fact_expenses_date", "date_key"),
        Index("ix_fact_expenses_region_bu", "region_key", "business_unit_key"),
    )
