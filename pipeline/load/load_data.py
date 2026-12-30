"""Load raw ONS files into DuckDB."""

import logging
from pathlib import Path

from duckdb import DuckDBPyConnection

logger = logging.getLogger(__name__)

SPES_FILE = "data/spes_casa_dos_ventos.csv"


def load_data(connection: DuckDBPyConnection, files: dict[str, list[Path]]) -> None:
    """Recreate the raw tables from the parquet files and the SPE list."""
    logger.info("Starting load")
    for table, paths in files.items():
        connection.execute(f"CREATE OR REPLACE TABLE {table} AS FROM read_parquet(?)", [[str(path) for path in paths]])
        logger.info("Loaded: %s", table)
    connection.execute("CREATE OR REPLACE TABLE raw_spes AS FROM read_csv(?, all_varchar = true)", [SPES_FILE])
    logger.info("Loaded: raw_spes")
