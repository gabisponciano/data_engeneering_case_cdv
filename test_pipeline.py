"""Pipeline tests."""

import json
from pathlib import Path
from unittest.mock import patch

import duckdb

from main import parse_month
from pipeline.extract.extract_data import extract_data
from pipeline.transform.data_quality import clean_data
from pipeline.transform.quality_report import write_quality_report


def test_extract_data_crosses_year(tmp_path: Path) -> None:
    """Both datasets are requested for each month across a year change."""
    with patch("pipeline.extract.extract_data.download_file") as download:
        extract_data(parse_month("2025-12"), parse_month("2026-01"), tmp_path)
    names = [call.args[1].stem for call in download.call_args_list]
    assert names == [
        "RESTRICAO_COFF_EOLICA_2025_12",
        "RESTRICAO_COFF_EOLICA_DETAIL_2025_12",
        "RESTRICAO_COFF_EOLICA_2026_01",
        "RESTRICAO_COFF_EOLICA_DETAIL_2026_01",
    ]


def test_clean_data(tmp_path: Path) -> None:
    """Null keys, duplicates and invalid wind are discarded and reported."""
    with duckdb.connect() as connection:
        for table in ("raw_usi", "raw_detail"):
            connection.execute(f"""
                CREATE TABLE {table} AS
                FROM (VALUES ('A', 1, 5.0, 0), ('A', 1, 5.0, 0), ('A', 2, 9.0, 1), (NULL, 3, 5.0, 0))
                AS t(id_ons, din_instante, val_ventoverificado, flg_dadoventoinvalido)
            """)
        clean_data(connection)
        rows = connection.execute("FROM clean_detail ORDER BY din_instante").fetchall()
        write_quality_report(connection, tmp_path / "report.json")
        discarded = connection.execute(
            "SELECT item, value FROM quality_report WHERE dataset = 'detail' AND metric LIKE 'discarded%'"
        ).fetchall()
    assert rows == [("A", 1, 5.0, 0), ("A", 2, None, 1)]
    assert discarded == [("null key", 1), ("duplicate", 1), ("invalid wind flag", 1)]
    assert json.loads((tmp_path / "report.json").read_text())[-1]["item"] == "invalid wind flag"
