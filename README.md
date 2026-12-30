# Wind constrained-off pipeline

ELT pipeline over public ONS data about wind farms whose generation was limited by the grid operator. It downloads the last 6 months, keeps the 48 Casa dos Ventos SPEs, and loads a validated star schema into DuckDB.

**Data collected on 2026-12-30**, covering 2026-07-01 to 2026-12-29. The figures below refer to this collection.

## Quick start

Requires [Git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs Python and the dependencies.

```bash
git clone https://github.com/gabisponciano/data_engeneering_case_cdv.git
cd data_engeneering_case_cdv
uv run main.py
```

The first run downloads about 125 MB. Later runs download only the months that ONS changed.

| Option | Default | Description |
|---|---|---|
| `--start` | 5 months before `--end` | First month, `YYYY-MM` |
| `--end` | Current month | Last month, `YYYY-MM` |
| `--output-dir` | `data` | Folder for the raw files, database and report |
| `--min-completeness` | `95` | Completeness percentage below which a project raises a warning |

Results: `data/ons.duckdb` (all tables) and `data/quality_report.json`. Validation results go to the log.

Run the tests with `uv run --with pytest python -m pytest`.

## Pipeline flow

![Pipeline flow: ONS data and the SPE list are extracted, loaded into DuckDB, transformed with SQL and validated](docs/pipeline_flow.png)

- **Idempotent:** every table is recreated on each run, so running twice does not duplicate data.
- **Resilient:** timeouts, connection failures and 5xx errors are tried 3 times. A month that still fails is logged as a warning and the pipeline continues.

## Project structure

```text
.
├── main.py                      # Entry point: reads the options and runs every step
├── pipeline/                    # Pipeline code, one folder per stage
│   ├── extract/                 # Gets the data from ONS
│   │   └── extract_data.py      # Downloads new or changed months, with retry
│   ├── load/                    # Puts the raw data into DuckDB, unchanged
│   │   └── load_data.py         # Creates the raw_* tables
│   ├── transform/               # Transforms the data with SQL inside DuckDB
│   │   ├── data_quality.py      # Handles null keys, duplicates and invalid wind
│   │   ├── filter_spes.py       # Keeps the 48 SPEs and their complexes, adds projeto
│   │   ├── join_datasets.py     # Joins each SPE with its complex
│   │   ├── build_star_schema.py # Creates the dimension and fact tables
│   │   └── quality_report.py    # Reports nulls, discarded records and join losses
│   └── validate/                # Checks the final result
│       └── validate_data.py     # Schema, business rules, completeness and integrity
├── data/                        # Input list and pipeline outputs
│   ├── spes_casa_dos_ventos.csv # Input: the 48 SPEs and their projects
│   ├── raw/                     # Generated: ONS parquet files (not in Git)
│   ├── ons.duckdb               # Generated: database with all tables (not in Git)
│   └── quality_report.json      # Generated: data quality report
├── docs/                        # Images used in this README
├── test_pipeline.py             # Automated tests
├── pyproject.toml               # Project metadata and dependencies
└── uv.lock                      # Exact dependency versions
```

## Basic concepts

| Term | Meaning |
|---|---|
| **Constrained-off** | The wind farm could generate more, but the grid operator limits it |
| **SPE** | Company that owns a single wind farm. The most detailed level in the data |
| **Complex** (*conjunto*) | Group of SPEs sharing the same grid connection. Restrictions are recorded at this level |
| **Project** (*projeto*) | Casa dos Ventos grouping of SPEs. Here, each project matches one complex |
| **CEG core** | Part of the ANEEL code that identifies a wind farm: `037102-5` in `EOL.CV.BA.037102-5.01` |
| **Limited generation** | Generation cap set by the operator. Null when there is no restriction |
| **Reference generation** | Estimate of what could have been generated |
| **ELT** | Load the raw data into the database first, then transform it there with SQL |
| **Star schema** | Fact tables with the measurements, linked to dimension tables with their context |
| **Grain** | What one row of a fact table represents |

## Data model

| Table | One row per | Primary key | Foreign keys | Rows |
|---|---|---|---|---|
| `dim_spe` | SPE | `spe_id` | | 48 |
| `dim_complex` | Complex | `complex_id` | | 7 |
| `dim_time` | Half-hour | `time_id` | | 8,736 |
| `fact_spe_generation` | SPE and half-hour | `spe_id`, `time_id` | `spe_id`, `complex_id`, `time_id` | 415,824 |
| `fact_complex_restriction` | Complex and half-hour | `complex_id`, `time_id` | `complex_id`, `time_id` | 61,152 |

- **`fact_spe_generation` metrics:** wind speed, generation, availability and reference generation.
- **`fact_complex_restriction` metrics:** generation, limited generation, availability and reference generation, plus the restriction reason and origin.
- **Hierarchy:** `projeto` is an attribute of `dim_spe` and `dim_complex`, and each SPE fact row points to its complex.

Keys are declared in the `CREATE TABLE` statements, so DuckDB rejects duplicate and orphan rows.

## Design decisions

### Join key and losses

SPE and complex data are joined with a `LEFT JOIN` on:

```text
detail.id_ons_conjuntousina = usi.id_ons  AND  detail.din_instante = usi.din_instante
```

`id_ons` alone does not work: it identifies the SPE in one dataset and the complex in the other. The left join keeps SPE rows without a match, so losses are visible. There were none:

| Loss | Result |
|---|---|
| SPEs from the list not found | 0 of 48 |
| SPE rows without a complex | 0 of 415,824 |
| Complex rows without an SPE | 0 of 61,152 |

### Fact grain

Half-hour is the finest grain ONS publishes. It can be summed by day or project, but totals cannot be broken down again.

There are two facts because restrictions are measured per complex, not per SPE. In a single table, complex values would repeat for every SPE: the generation of project TGR would add up to 20.8 million MWh instead of 1.8 million.

### Slowly changing dimensions

- **Type 1 (implemented):** dimensions keep the latest value. The full CEG of LUZ17 changed on 2026-11-01 while its core stayed the same, which looks like a registry correction, so its history is not kept.
- **Type 2 (not needed yet):** `dim_spe` would need it if an SPE moved to another project, to keep past results under the old one. No SPE changed project or complex in this period.

### Data quality

- **Null keys and duplicates** are dropped. None were found.
- **Other nulls** are kept because they have meaning: replacing a null limited generation with 0 would look like a full shutdown.
- **Invalid wind** becomes null, but the row stays. The flag is about the wind measurement, and dropping the 1,501 flagged rows of these SPEs would lose 23,146 MWh of generation.

## Known data issues

- **Limited above reference generation:** 7,997 of 27,087 restricted half-hours (29.5%) break this rule in the ONS data. It is logged as a warning and does not stop the pipeline.
- **TGR completeness is 96.66%:** RAF11 starts on 2026-07-16 and LUZ17 on 2026-08-28. The other projects have 100%.
- **The two datasets disagree at times:** in 14.6% of the half-hours, all before October, the complex generation differs from the sum of its SPEs by more than 0.1 MW. The total difference is 0.55%.

## Next steps

With more time, I would:

1. Investigate with ONS the two inconsistencies above.
2. Add a metric for the energy lost to restrictions, by project and reason.
3. Reload only the months that changed, instead of recreating every table.
4. Run the tests automatically on each push.
