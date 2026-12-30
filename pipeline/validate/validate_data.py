"""Validate the final data and report the result of every check."""

import logging

from duckdb import DuckDBPyConnection

logger = logging.getLogger(__name__)

EXPECTED_SCHEMA = {
    "raw_usi": {
        "id_ons": "VARCHAR",
        "din_instante": "TIMESTAMP",
        "val_geracao": "DOUBLE",
        "val_geracaolimitada": "DOUBLE",
        "val_disponibilidade": "DOUBLE",
        "val_geracaoreferencia": "DOUBLE",
        "cod_razaorestricao": "VARCHAR",
        "cod_origemrestricao": "VARCHAR",
    },
    "raw_detail": {
        "id_ons": "VARCHAR",
        "ceg": "VARCHAR",
        "id_ons_conjuntousina": "VARCHAR",
        "din_instante": "TIMESTAMP",
        "val_ventoverificado": "DOUBLE",
        "flg_dadoventoinvalido": "INTEGER",
        "val_geracaoverificada": "DOUBLE",
        "val_disponibilidade": "DOUBLE",
        "val_geracaoreferencia": "DOUBLE",
    },
}

VIOLATIONS_SQL = {
    "rule: negative SPE generation": "FROM fact_spe_generation WHERE generation < 0",
    "rule: negative complex generation": "FROM fact_complex_restriction WHERE generation < 0",
    "rule: wind speed outside 0-40 m/s": "FROM fact_spe_generation WHERE wind_speed NOT BETWEEN 0 AND 40",
    "rule: limited above reference generation": "FROM fact_complex_restriction WHERE limited_generation > reference_generation",
    "integrity: SPE rows without dim_spe": "FROM fact_spe_generation ANTI JOIN dim_spe USING (spe_id)",
    "integrity: SPE rows without dim_complex": "FROM fact_spe_generation ANTI JOIN dim_complex USING (complex_id)",
    "integrity: SPE rows without dim_time": "FROM fact_spe_generation ANTI JOIN dim_time USING (time_id)",
    "integrity: complex rows without dim_complex": "FROM fact_complex_restriction ANTI JOIN dim_complex USING (complex_id)",
    "integrity: complex rows without dim_time": "FROM fact_complex_restriction ANTI JOIN dim_time USING (time_id)",
}

COMPLETENESS_SQL = """
WITH period AS (
    SELECT date_diff('minute', min(time_id), max(time_id)) / 30 + 1 AS half_hours FROM dim_time
)
SELECT projeto, round(100 * count(time_id) / (count(DISTINCT spe_id) * any_value(half_hours)), 2)
FROM dim_spe
LEFT JOIN fact_spe_generation USING (spe_id)
CROSS JOIN period
GROUP BY projeto
ORDER BY projeto
"""


def validate_data(connection: DuckDBPyConnection, min_completeness: float) -> None:
    """Run every check and log its result, as a warning when it fails."""
    logger.info("Starting validation")
    results = []
    for table, expected in EXPECTED_SCHEMA.items():
        actual = {name: dtype for name, dtype, *_ in connection.execute(f"DESCRIBE {table}").fetchall()}
        wrong = [column for column, dtype in expected.items() if actual.get(column) != dtype]
        results.append((f"schema: wrong columns in {table}", wrong, not wrong))
    for check, sql in VIOLATIONS_SQL.items():
        violations = connection.execute(f"SELECT count(*) {sql}").fetchone()[0]
        results.append((check, violations, violations == 0))
    for projeto, percentage in connection.execute(COMPLETENESS_SQL).fetchall():
        results.append((f"completeness: {projeto} (%)", percentage, percentage >= min_completeness))
    for check, value, passed in results:
        logger.log(logging.INFO if passed else logging.WARNING, "%s = %s", check, value)
