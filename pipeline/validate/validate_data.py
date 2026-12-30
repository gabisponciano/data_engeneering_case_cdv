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
