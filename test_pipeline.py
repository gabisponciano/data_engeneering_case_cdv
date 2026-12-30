"""Pipeline tests."""

import json
from pathlib import Path
from unittest.mock import patch

import duckdb
import pytest

from main import parse_month
from pipeline.extract.extract_data import extract_data
from pipeline.transform.data_quality import clean_data
from pipeline.transform.filter_spes import filter_spes
from pipeline.transform.join_datasets import join_datasets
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


def test_quality_report(tmp_path: Path) -> None:
    """Null keys, duplicates, invalid wind and join losses are reported."""
    with duckdb.connect() as connection:
        for table in ("raw_usi", "raw_detail"):
            connection.execute(f"""
                CREATE TABLE {table} AS
                FROM (VALUES ('A', 1, 5.0, 0), ('A', 1, 5.0, 0), ('A', 2, 9.0, 1), (NULL, 3, 5.0, 0))
                AS t(id_ons, din_instante, val_ventoverificado, flg_dadoventoinvalido)
            """)
        clean_data(connection)
        rows = connection.execute("FROM clean_detail ORDER BY din_instante").fetchall()
        connection.execute("""
            CREATE TABLE filtered_detail AS
            FROM (VALUES ('S1', 'C1', 1), ('S1', 'C1', 2)) AS t(spe, id_ons_conjuntousina, din_instante);
            CREATE TABLE filtered_usi AS FROM (VALUES ('C1', 1), ('C1', 3)) AS t(id_ons, din_instante);
        """)
        join_datasets(connection)
        joined = connection.execute("SELECT din_instante, usi_id_ons FROM joined_detail ORDER BY 1").fetchall()
        write_quality_report(connection, tmp_path / "report.json")
        discarded = connection.execute(
            "SELECT item, value FROM quality_report WHERE dataset = 'detail' AND metric LIKE 'discarded%'"
        ).fetchall()
    assert rows == [("A", 1, 5.0, 0), ("A", 2, None, 1)]
    assert discarded == [("null key", 1), ("duplicate", 1), ("invalid wind flag", 1)]
    assert joined == [(1, "C1"), (2, None)]
    report = json.loads((tmp_path / "report.json").read_text())
    assert [row["value"] for row in report if row["dataset"] == "join"] == [1, 1, 1]


def test_filter_spes(caplog: pytest.LogCaptureFixture) -> None:
    """Only listed SPEs and their complexes are kept, with projeto."""
    with duckdb.connect() as connection:
        connection.execute("""
            CREATE TABLE raw_spes AS
            FROM (VALUES ('P1', 'S1', '000001-1'), ('P1', 'S2', '000002-2')) AS t(projeto, spe, ceg);
            CREATE TABLE clean_detail AS
            FROM (VALUES ('EOL.CV.BA.000001-1.01', 'C1'), ('EOL.CV.BA.000009-9.01', 'C9'))
            AS t(ceg, id_ons_conjuntousina);
            CREATE TABLE clean_usi AS FROM (VALUES ('C1'), ('C9')) AS t(id_ons);
        """)
        filter_spes(connection)
        detail = connection.execute("SELECT projeto, spe FROM filtered_detail").fetchall()
        usi = connection.execute("FROM filtered_usi").fetchall()
    assert detail == [("P1", "S1")]
    assert usi == [("C1",)]
    assert "S2" in caplog.text
