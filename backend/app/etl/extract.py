"""Extract step: read CSV / Excel files into DataFrames of raw strings."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.core.exceptions import ETLError

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def read_source_file(path: Path) -> pd.DataFrame:
    """Read everything as text (dtype=str) so the transform step controls parsing.

    Reading as strings keeps the original values (e.g. '₹1,299.00', '05/03/2024')
    intact for validation and for storing rejected rows exactly as received.
    """
    path = Path(path)
    if not path.exists():
        raise ETLError(f"Source file not found: {path.name}")
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ETLError(f"Unsupported file type '{ext}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")
    try:
        if ext == ".csv":
            df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        else:
            df = pd.read_excel(path, dtype=str, keep_default_na=False, engine="openpyxl")
    except pd.errors.EmptyDataError as exc:
        raise ETLError(f"{path.name} is empty.") from exc
    except UnicodeDecodeError as exc:
        raise ETLError(f"{path.name} is not valid UTF-8 text. Re-save the file as UTF-8 CSV.") from exc
    except Exception as exc:  # corrupt Excel, parser errors, ...
        raise ETLError(f"Could not read {path.name}: {exc}") from exc
    if df.empty:
        raise ETLError(f"{path.name} has a header but no data rows.")
    return df
