"""Load raw ONS files into DuckDB."""

import logging
from pathlib import Path

from duckdb import DuckDBPyConnection

logger = logging.getLogger(__name__)

RAW_FILES = {
    "raw_usi": "RESTRICAO_COFF_EOLICA_2*.parquet",
    "raw_detail": "RESTRICAO_COFF_EOLICA_DETAIL_*.parquet",
}


def load_data(connection: DuckDBPyConnection, raw_dir: Path) -> None:
    """Recreate each raw table from its parquet files."""
    for table, pattern in RAW_FILES.items():
        connection.execute(f"CREATE OR REPLACE TABLE {table} AS FROM read_parquet(?)", [str(raw_dir / pattern)])
        logger.info("Loaded: %s", table)
