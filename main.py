"""Run the wind constrained-off pipeline."""

import argparse
import logging
from datetime import date, datetime
from pathlib import Path

import duckdb

from pipeline.extract.extract_data import extract_data
from pipeline.load.load_data import load_data
from pipeline.transform.build_star_schema import build_star_schema
from pipeline.transform.data_quality import clean_data
from pipeline.transform.filter_spes import filter_spes
from pipeline.transform.join_datasets import join_datasets
from pipeline.transform.quality_report import write_quality_report


def parse_month(value: str) -> int:
    """Convert YYYY-MM to a sequential month index."""
    parsed = datetime.strptime(value, "%Y-%m")
    return parsed.year * 12 + parsed.month - 1


def main() -> None:
    """Parse arguments and run the pipeline."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=parse_month, help="YYYY-MM, default: 5 months before end")
    parser.add_argument("--end", type=parse_month, default=f"{date.today():%Y-%m}", help="YYYY-MM, default: current month")
    parser.add_argument("--output-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    start = args.end - 5 if args.start is None else args.start
    if start > args.end:
        parser.error("--start must not be after --end")
    raw_dir = args.output_dir / "raw"
    extract_data(start, args.end, raw_dir)
    with duckdb.connect(args.output_dir / "ons.duckdb") as connection:
        load_data(connection, raw_dir)
        clean_data(connection)
        filter_spes(connection)
        join_datasets(connection)
        build_star_schema(connection)
        write_quality_report(connection, args.output_dir / "quality_report.json")


if __name__ == "__main__":
    main()
