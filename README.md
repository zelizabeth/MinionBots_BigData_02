# group02 – JCF Medallion Pipeline (AAI4002)

A data pipeline for Jamaica Constabulary Force (JCF) data, built with DuckDB and Python. The data moves through three layers (Bronze → Silver → Gold) and can be explored in a Streamlit app.

## Project files

| File / folder | What it is |
|---|---|
| `jcf_data/` | The 3 raw source files (CSV, JSON, DuckDB) |
| `group02_bronze.ipynb` | Bronze layer: loads the raw data as-is and adds audit columns |
| `group02_Silver.ipynb` | Silver layer: cleans the data, unnests the JSON and builds the SCD Type 2 person history |
| `Group02_Gold.ipynb` | Gold layer: star schema (dimension and fact tables) and the analytics queries |
| `group02_validation.ipynb` | Runs the 3 validation tests from the assignment |
| `group02_jcf_analytics_app.py` | Streamlit app with Bronze, Silver and Gold tabs |
| `group02_schema_docs.md` | Data dictionary (every table and column) |
| `jcf_bronze/`, `jcf_silver/`, `jcf_gold/` | Parquet copies of each layer's tables (created when the notebooks run) |

## Setup

1. Install the packages:
   ```bash
   uv add duckdb pandas streamlit altair jupyter
   ```
2. Put these 3 files in the `jcf_data/` folder:
   - `jcf_traffic_fines.csv`
   - `jcf_division_crime_stats.json`
   - `jcf_persons_operational.duckdb`

## How to run

Run the notebooks **in this order**, top to bottom:

1. `group02_bronze.ipynb`
2. `group02_Silver.ipynb`
3. `Group02_Gold.ipynb`
4. `group02_validation.ipynb`

Then start the app from the project folder:
```bash
streamlit run group02_jcf_analytics_app.py
```

The database file `group02_jcf.duckdb` is created automatically the first time Bronze runs.

## Notes

- **Close each notebook's connection** (run its last cell, `duck_conn.close()`) before running the next notebook or the app. DuckDB only allows one connection to write at a time.
- **To start fresh**, delete `group02_jcf.duckdb` and run the notebooks again from Bronze.
- Each notebook ends with `[CHECKPOINT]` lines showing the expected row counts, which is a quick way to check that everything ran correctly.
- The `.duckdb` database file should not be committed to GitHub.
- group02 - JCF Medallion Pipeline Validation Report.md contains validation checks oulined by the project requirements.

## Group members

| Name | Role |
|---|---|
| Sha Morgan | Bronze layer, documentation |
| Danielle Simpson| Silver layer, CDC / SCD Type 2 |
| Michalea Banton | Gold layer, analytics |