"""Report null percentages, discarded records and join losses."""

import logging
from pathlib import Path

from duckdb import DuckDBPyConnection

logger = logging.getLogger(__name__)

CREATE_SQL = "CREATE OR REPLACE TABLE quality_report (dataset VARCHAR, metric VARCHAR, item VARCHAR, value DOUBLE)"

DATASET_SQL = """
INSERT INTO quality_report
SELECT '{dataset}', 'null_percentage', column_name, null_percentage
FROM (SUMMARIZE raw_{dataset})
UNION ALL
SELECT '{dataset}', 'discarded_rows', 'null key', count(*)
FROM raw_{dataset}
WHERE id_ons IS NULL OR din_instante IS NULL
UNION ALL
SELECT '{dataset}', 'discarded_rows', 'duplicate', count(*) - (SELECT count(*) FROM clean_{dataset})
FROM raw_{dataset}
WHERE id_ons IS NOT NULL AND din_instante IS NOT NULL
"""

WIND_SQL = """
INSERT INTO quality_report
SELECT 'detail', 'discarded_wind_values', 'invalid wind flag', count(*)
FROM raw_detail
WHERE flg_dadoventoinvalido = 1
"""

JOIN_SQL = """
INSERT INTO quality_report
SELECT 'join', 'unmatched_rows', 'spe without complex', count(*)
FROM joined_detail
WHERE usi_id_ons IS NULL
UNION ALL
SELECT 'join', 'unmatched_spes', 'spe without complex', count(DISTINCT spe)
FROM joined_detail
WHERE usi_id_ons IS NULL
UNION ALL
SELECT 'join', 'unmatched_rows', 'complex without spe', count(*)
FROM filtered_usi
ANTI JOIN joined_detail ON usi_id_ons = filtered_usi.id_ons AND usi_din_instante = filtered_usi.din_instante
"""


def write_quality_report(connection: DuckDBPyConnection, report_path: Path) -> None:
    """Save the quality report as a table and a JSON file."""
    logger.info("Starting quality report")
    connection.execute(CREATE_SQL)
    for dataset in ("usi", "detail"):
        connection.execute(DATASET_SQL.format(dataset=dataset))
    connection.execute(WIND_SQL)
    connection.execute(JOIN_SQL)
    connection.execute("COPY quality_report TO ? (FORMAT json, ARRAY true)", [str(report_path)])
    for row in connection.execute("FROM quality_report WHERE metric <> 'null_percentage'").fetchall():
        logger.info("%s: %s (%s) = %d", *row)
    logger.info("Quality report: %s", report_path)
