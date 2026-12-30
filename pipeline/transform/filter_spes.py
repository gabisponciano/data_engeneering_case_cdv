"""Keep only Casa dos Ventos SPEs and their complexes."""

import logging

from duckdb import DuckDBPyConnection

logger = logging.getLogger(__name__)

FILTER_SQL = """
CREATE OR REPLACE TABLE filtered_detail AS
SELECT raw_spes.projeto, raw_spes.spe, clean_detail.*
FROM clean_detail
JOIN raw_spes ON raw_spes.ceg = split_part(clean_detail.ceg, '.', 4);

CREATE OR REPLACE TABLE filtered_usi AS
FROM clean_usi
WHERE id_ons IN (SELECT id_ons_conjuntousina FROM filtered_detail);
"""

MISSING_SQL = "SELECT spe FROM raw_spes WHERE spe NOT IN (SELECT spe FROM filtered_detail)"


def filter_spes(connection: DuckDBPyConnection) -> None:
    """Create the filtered tables and warn about SPEs without data."""
    logger.info("Starting SPE filter")
    connection.execute(FILTER_SQL)
    logger.info("Created: filtered_detail, filtered_usi")
    missing = connection.execute(MISSING_SQL).fetchall()
    if missing:
        logger.warning("SPEs without data: %s", missing)
