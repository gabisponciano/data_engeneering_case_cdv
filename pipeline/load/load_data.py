"""Load raw ONS files into DuckDB."""

import logging
from pathlib import Path

from duckdb import DuckDBPyConnection

logger = logging.getLogger(__name__)

RAW_FILES = {
    "raw_usi": "RESTRICAO_COFF_EOLICA_2*.parquet",
    "raw_detail": "RESTRICAO_COFF_EOLICA_DETAIL_*.parquet",
}
SPES_FILE = "data/spes_casa_dos_ventos.csv"


def load_data(connection: DuckDBPyConnection, raw_dir: Path) -> None:
    """Recreate the raw tables from the parquet files and the SPE list."""
    for table, pattern in RAW_FILES.items():
        connection.execute(f"CREATE OR REPLACE TABLE {table} AS FROM read_parquet(?)", [str(raw_dir / pattern)])
        logger.info("Loaded: %s", table)
    connection.execute("CREATE OR REPLACE TABLE raw_spes AS FROM read_csv(?, all_varchar = true)", [SPES_FILE])
    logger.info("Loaded: raw_spes")
