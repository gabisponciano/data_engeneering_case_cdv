"""Pipeline tests."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

import duckdb
import pytest

from main import parse_month
from pipeline.extract.extract_data import download_file, extract_data
from pipeline.transform.build_star_schema import build_star_schema
from pipeline.transform.data_quality import clean_data
from pipeline.transform.filter_spes import filter_spes
from pipeline.transform.join_datasets import join_datasets
from pipeline.transform.quality_report import write_quality_report
from pipeline.validate.validate_data import EXPECTED_SCHEMA, validate_data


def test_extract_data_crosses_year(tmp_path: Path) -> None:
    """Both datasets are requested for each month across a year change."""
    with patch("pipeline.extract.extract_data.download_file", side_effect=lambda url, path: path.touch()):
        files = extract_data(parse_month("2025-12"), parse_month("2026-01"), tmp_path)
    assert {table: [path.stem for path in paths] for table, paths in files.items()} == {
        "raw_usi": ["RESTRICAO_COFF_EOLICA_2025_12", "RESTRICAO_COFF_EOLICA_2026_01"],
        "raw_detail": ["RESTRICAO_COFF_EOLICA_DETAIL_2025_12", "RESTRICAO_COFF_EOLICA_DETAIL_2026_01"],
    }


@pytest.mark.parametrize(
    ("failure", "attempts"), [(TimeoutError(), 3), (HTTPError("", 503, "", {}, None), 3), (HTTPError("", 404, "", {}, None), 1)]
)
@patch("pipeline.extract.extract_data.time.sleep")
@patch("pipeline.extract.extract_data.urlopen")
def test_download_retries(urlopen: MagicMock, sleep: MagicMock, failure: OSError, attempts: int, tmp_path: Path) -> None:
    """Transient failures are retried, and a file that never downloads does not raise."""
    urlopen.side_effect = failure
    download_file("url", tmp_path / "file")
    assert urlopen.call_count == attempts

    response = MagicMock(headers={"Last-Modified": "Tue, 29 Dec 2026 22:08:43 GMT"})
    response.read.return_value = b"data"
    success = MagicMock()
    success.__enter__.return_value = response
    urlopen.side_effect = [TimeoutError(), success]
    download_file("url", tmp_path / "file")
    assert (tmp_path / "file").read_bytes() == b"data"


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


def test_build_star_schema() -> None:
    """Rebuilding keeps one row per SPE with its latest ceg, and orphans are rejected."""
    with duckdb.connect() as connection:
        connection.execute("""
            CREATE TABLE joined_detail AS
            SELECT 'S1' AS spe, 'Name' AS nom_usina, ceg, 'Mode' AS nom_modalidadeoperacao, 'P1' AS projeto,
                'C1' AS id_ons_conjuntousina, 'Complex' AS nom_conjuntousina, 'NE' AS id_subsistema, 'BA' AS id_estado,
                din_instante, 5.0 AS val_ventoverificado, 1.0 AS val_geracaoverificada, 2.0 AS val_disponibilidade,
                3.0 AS val_geracaoreferencia
            FROM (VALUES ('old', TIMESTAMP '2026-01-01 00:00'), ('new', TIMESTAMP '2026-01-01 00:30')) AS t(ceg, din_instante);
            CREATE TABLE filtered_usi AS
            SELECT 'C1' AS id_ons, TIMESTAMP '2026-01-01 00:00' AS din_instante, 1.0 AS val_geracao,
                NULL AS val_geracaolimitada, 2.0 AS val_disponibilidade, 3.0 AS val_geracaoreferencia,
                NULL AS cod_razaorestricao, NULL AS cod_origemrestricao;
        """)
        build_star_schema(connection)
        build_star_schema(connection)
        spes = connection.execute("SELECT spe_id, ceg FROM dim_spe").fetchall()
        facts = connection.execute("SELECT count(*) FROM fact_spe_generation").fetchone()
        with pytest.raises(duckdb.ConstraintException):
            connection.execute("INSERT INTO fact_spe_generation (spe_id, time_id) VALUES ('S9', '2026-01-01 00:00')")
    assert spes == [("S1", "new")]
    assert facts == (2,)


def test_validate_data(caplog: pytest.LogCaptureFixture) -> None:
    """Every check fails on broken data."""
    with duckdb.connect() as connection:
        for table, columns in EXPECTED_SCHEMA.items():
            connection.execute(f"CREATE TABLE {table} ({', '.join(f'{column} VARCHAR' for column in columns)})")
        connection.execute("""
            CREATE TABLE dim_spe AS SELECT 'S1' AS spe_id, 'P1' AS projeto;
            CREATE TABLE dim_complex AS SELECT 'C1' AS complex_id;
            CREATE TABLE dim_time AS
            FROM (VALUES (TIMESTAMP '2026-01-01 00:00'), (TIMESTAMP '2026-01-01 01:00')) AS t(time_id);
            CREATE TABLE fact_spe_generation AS
            FROM (VALUES ('S1', 'C1', TIMESTAMP '2026-01-01 00:00', -1, 50), ('S9', NULL, NULL, 1, 5))
            AS t(spe_id, complex_id, time_id, generation, wind_speed);
            CREATE TABLE fact_complex_restriction AS
            SELECT 'C9' AS complex_id, NULL::TIMESTAMP AS time_id, -1 AS generation,
                5 AS limited_generation, 3 AS reference_generation;
        """)
        validate_data(connection, 95)
    assert [record.levelname for record in caplog.records] == ["WARNING"] * 12
