"""Import every model so SQLAlchemy metadata (and Alembic) can see them."""
from app.models.analytics import (  # noqa: F401
    AnalyticsRun,
    Anomaly,
    CustomerSegment,
    ForecastResult,
    ModelEvaluation,
    Recommendation,
    ReportRun,
)
from app.models.operations import (  # noqa: F401
    ROLES,
    EtlFileResult,
    EtlLog,
    EtlRun,
    RejectedRecord,
    UploadedFile,
    User,
)
from app.models.warehouse import (  # noqa: F401
    DimBusinessUnit,
    DimCustomer,
    DimDate,
    DimProduct,
    DimRegion,
    DimSalesChannel,
    DimSupplier,
    FactExpenses,
    FactInventory,
    FactSales,
)
