"""Command-line ETL runner.

Examples:
    # register every CSV/Excel file in data/raw and process them
    python scripts/run_etl.py --register-dir ../data/raw
    # just process whatever is already pending in the landing area
    python scripts/run_etl.py
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.exceptions import ConflictError  # noqa: E402
from app.core.logging_config import configure_logging  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.etl.extract import SUPPORTED_EXTENSIONS  # noqa: E402
from app.etl.pipeline import register_file, run_pending  # noqa: E402


def register_directory(session, directory: Path) -> list[int]:
    ids = []
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            ids.append(register_file(session, path).id)
        except ConflictError as exc:
            print(f"skip {path.name}: {exc.message}")
    return ids


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--register-dir", type=Path, help="Register all CSV/XLSX files in this folder first")
    parser.add_argument("--trigger", default="cli")
    args = parser.parse_args()
    configure_logging("WARNING")
    with SessionLocal() as session:
        if args.register_dir:
            register_directory(session, args.register_dir)
        run = run_pending(session, trigger=args.trigger)
        print(json.dumps({
            "run_id": run.id, "status": run.status, "duration_seconds": run.duration_seconds,
            "files": run.files_processed, "files_failed": run.files_failed, "rows_read": run.rows_read,
            "rows_loaded": run.rows_loaded, "rows_rejected": run.rows_rejected,
            "duplicates_removed": run.duplicates_removed, "rows_skipped_existing": run.rows_skipped_existing,
            "error": run.error_message,
        }, indent=2))


if __name__ == "__main__":
    main()
