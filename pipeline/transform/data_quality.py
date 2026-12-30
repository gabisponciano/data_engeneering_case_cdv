"""Treat null values, duplicates and invalid wind data."""

import logging

from duckdb import DuckDBPyConnection

logger = logging.getLogger(__name__)

COLUMNS = {
    "usi": "*",
    "detail": "* REPLACE (if(flg_dadoventoinvalido = 1, NULL, val_ventoverificado) AS val_ventoverificado)",
}

CLEAN_SQL = """
CREATE OR REPLACE VIEW clean_{dataset} AS
SELECT DISTINCT ON (id_ons, din_instante) {columns}
FROM raw_{dataset}
WHERE id_ons IS NOT NULL AND din_instante IS NOT NULL
"""


def clean_data(connection: DuckDBPyConnection) -> None:
    """Create views without null keys, duplicates or invalid wind."""
    logger.info("Starting data cleaning")
    for dataset, columns in COLUMNS.items():
        connection.execute(CLEAN_SQL.format(dataset=dataset, columns=columns))
        logger.info("Created: clean_%s", dataset)
