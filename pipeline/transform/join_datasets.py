"""Join SPE data with the restrictions of their complexes."""

import logging

from duckdb import DuckDBPyConnection

logger = logging.getLogger(__name__)

JOIN_SQL = """
CREATE OR REPLACE TABLE joined_detail AS
SELECT detail.*, COLUMNS(usi.*) AS 'usi_\\0'
FROM filtered_detail AS detail
LEFT JOIN filtered_usi AS usi
    ON usi.id_ons = detail.id_ons_conjuntousina
    AND usi.din_instante = detail.din_instante
"""


def join_datasets(connection: DuckDBPyConnection) -> None:
    """Add the complex columns, prefixed with usi_, to every SPE row."""
    logger.info("Starting join")
    connection.execute(JOIN_SQL)
    logger.info("Created: joined_detail")
