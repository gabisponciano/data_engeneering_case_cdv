"""Build the star schema from the joined data."""

import logging

from duckdb import DuckDBPyConnection

logger = logging.getLogger(__name__)

CREATE_SQL = """
DROP TABLE IF EXISTS fact_spe_generation;
DROP TABLE IF EXISTS fact_complex_restriction;
DROP TABLE IF EXISTS dim_spe;
DROP TABLE IF EXISTS dim_complex;
DROP TABLE IF EXISTS dim_time;

CREATE TABLE dim_spe (
    spe_id VARCHAR PRIMARY KEY,
    spe_name VARCHAR,
    ceg VARCHAR,
    operation_mode VARCHAR,
    projeto VARCHAR
);

CREATE TABLE dim_complex (
    complex_id VARCHAR PRIMARY KEY,
    complex_name VARCHAR,
    projeto VARCHAR,
    subsystem VARCHAR,
    state VARCHAR
);

CREATE TABLE dim_time (
    time_id TIMESTAMP PRIMARY KEY,
    date DATE,
    year INTEGER,
    month INTEGER,
    day INTEGER,
    hour INTEGER
);

CREATE TABLE fact_spe_generation (
    spe_id VARCHAR REFERENCES dim_spe,
    complex_id VARCHAR REFERENCES dim_complex,
    time_id TIMESTAMP REFERENCES dim_time,
    wind_speed DOUBLE,
    generation DOUBLE,
    availability DOUBLE,
    reference_generation DOUBLE,
    PRIMARY KEY (spe_id, time_id)
);

CREATE TABLE fact_complex_restriction (
    complex_id VARCHAR REFERENCES dim_complex,
    time_id TIMESTAMP REFERENCES dim_time,
    generation DOUBLE,
    limited_generation DOUBLE,
    availability DOUBLE,
    reference_generation DOUBLE,
    restriction_reason VARCHAR,
    restriction_origin VARCHAR,
    PRIMARY KEY (complex_id, time_id)
);
"""

INSERT_SQL = """
INSERT INTO dim_spe
SELECT
    spe,
    max_by(nom_usina, din_instante),
    max_by(ceg, din_instante),
    max_by(nom_modalidadeoperacao, din_instante),
    max_by(projeto, din_instante)
FROM joined_detail
GROUP BY spe;

INSERT INTO dim_complex
SELECT
    id_ons_conjuntousina,
    max_by(nom_conjuntousina, din_instante),
    max_by(projeto, din_instante),
    max_by(id_subsistema, din_instante),
    max_by(id_estado, din_instante)
FROM joined_detail
GROUP BY id_ons_conjuntousina;

INSERT INTO dim_time
SELECT din_instante, din_instante::DATE, year(din_instante), month(din_instante), day(din_instante), hour(din_instante)
FROM (SELECT din_instante FROM joined_detail UNION SELECT din_instante FROM filtered_usi);

INSERT INTO fact_spe_generation
SELECT
    spe,
    id_ons_conjuntousina,
    din_instante,
    val_ventoverificado,
    val_geracaoverificada,
    val_disponibilidade,
    val_geracaoreferencia
FROM joined_detail;

INSERT INTO fact_complex_restriction
SELECT
    id_ons,
    din_instante,
    val_geracao,
    val_geracaolimitada,
    val_disponibilidade,
    val_geracaoreferencia,
    cod_razaorestricao,
    cod_origemrestricao
FROM filtered_usi;
"""


def build_star_schema(connection: DuckDBPyConnection) -> None:
    """Recreate and fill the dimension and fact tables."""
    logger.info("Starting star schema")
    connection.execute(CREATE_SQL)
    connection.execute(INSERT_SQL)
    logger.info("Created: star schema")
