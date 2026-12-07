# group02 – JCF Medallion Pipeline Schema Documentation & Data Dictionary

## 1. Architecture

Our pipeline moves the JCF data through three layers (Bronze, Silver, Gold), each stored as its own schema in one DuckDB file (`group02_jcf.duckdb`):

```
jcf_data (raw files)  ->  group02_bronze  ->  group02_silver  ->  group02_gold  ->  group02_jcf_analytics_app.py
csv, json, duckdb         raw data +          cleaned data,       star schema +      Streamlit app with
                          audit columns       unnested JSON,      analytics views    Bronze, Silver and
                                              SCD Type 2 history                     Gold tabs
```

Each layer also saves a parquet copy of its tables in `jcf_bronze/`, `jcf_silver/` and `jcf_gold/`.

**Run order:**
1. `group02_JCF-2.Bronze.ipynb`
2. `group02_JCF-3.Silver.ipynb`
3. `group02_JCF-4.Gold.ipynb`
4. `group02_JCF-5.Validation.ipynb`
5. `streamlit run group02_jcf_analytics_app.py`

Setup was done manually: we put the three raw files in `group02_data/` ourselves. The Bronze notebook creates the three schemas (`CREATE SCHEMA IF NOT EXISTS`), and the Silver notebook creates the parquet output folders (`os.makedirs`), so the pipeline can be rebuilt from scratch just by deleting the `.duckdb` file and running the notebooks in order.

---

## 2. Bronze Layer – `group02_bronze`

The Bronze layer is where the raw data is added. Data is loaded with no cleaning. Every data table has two audit columns added:
- `ingested_at` (TIMESTAMP): when the row was loaded
- `source_filename` (VARCHAR): which file (or database table) it came from

| Table | Source | Rows | Notes |
|---|---|---|---|
| b_traffic_fines | jcf_traffic_fines.csv | 20 | All columns stored as text (VARCHAR) so values like `"$15,000"` and the original headers are kept |
| b_division_crime_stats | jcf_division_crime_stats.json | 8 | `stats_2025` and `stats_2026` kept nested as STRUCT columns (not flattened) |
| b_wanted_persons | jcf_persons_operational.duckdb (raw_wanted_persons) | 7 | Copied as-is |
| b_missing_persons | jcf_persons_operational.duckdb (raw_missing_persons) | 5 | Copied as-is |
| b_cdc_person_status_events | jcf_persons_operational.duckdb (cdc_person_status_events) | 5 | The CDC change log of status updates |
| load_history | pipeline | 5 | Records each file loaded (source_name, file_name, load_timestamp, records_loaded). Used to skip files that were already processed |
| pipeline_run_history | pipeline | 1 per run | run_id, run_timestamp, status, records_processed |

---

## 3. Silver Layer – `group02_silver`

The Silver layer cleans the raw data, sets proper data types, flattens the JSON and tracks status history.

| Table | Rows | What it holds |
|---|---|---|
| s_traffic_fines | 20 | cons_num (INTEGER), offence_description, fine_amount_jmd (DECIMAL), demerit_points (INTEGER), mca_flag (BOOLEAN), section_of_rta, source_filename. The `$` signs, commas and extra spaces are removed from the fine amount before converting it to a number. Rows missing the offence number or fine amount are dropped (phantom rows). |
| s_division_crime_stats | 96 | division, stat_year, crime_category, incident_count. The nested JSON is unnested in two levels: first one row per division per year, then one row per crime category (8 divisions x 2 years x 6 categories = 96 rows). Done with lookup tables for the years and categories, `CROSS JOIN` and `CASE`. |
| s_division_crime_totals | 16 | division, stat_year, grand_total (published), computed_total (our sum), total_check_passed, pct_change_total. The percentage text (e.g. `"-24.5%"`) is converted to a number. |
| s_wanted_persons | 7 | Text trimmed, statuses in upper case, names keep their original case |
| s_missing_persons | 5 | Same cleaning as wanted persons |
| s_cdc_person_status_events | 5 | Cleaned CDC events. A previous_status of `'NONE'` is stored as NULL |
| cdc_audit | 5 | Permanent record of every status change detected: audit_id, source_name, business_key, change_type, previous_value, current_value, source_event_id, run_id, detected_timestamp |
| s_person_history | 17 rows (13 people) | The SCD Type 2 history table (see below) |

### s_person_history (SCD Type 2)

| Column | Meaning |
|---|---|
| history_key | Surrogate key for each version of a person |
| person_id | The person's ID from the source |
| person_name | Name (original case kept) |
| record_type | WANTED or MISSING |
| offence | Wanted persons only |
| age | Missing persons only |
| division | Police division |
| current_status | The status during this version (e.g. WANTED, APPREHENDED) |
| valid_from | When this version started |
| valid_to | When this version ended. Current versions use `9999-12-31 23:59:59` |
| is_current | TRUE for the person's latest version only |
| change_source | BASELINE (initial load) or CDC (came from a status event) |
| source_event_id | The CDC event that created this version. Used to avoid applying the same event twice |

**How the history is built:**
1. **Initial load:** each wanted and missing person gets one open row, starting from their listed or reported date.
2. **Pending events:** find the CDC events that have not been applied yet.
3. **Expire:** close the person's current row by setting `valid_to` to the event time and `is_current` to FALSE.
4. **Insert:** add the new version with the new status, starting at the event time.

This means each person has only one current row, and each row's `valid_to` matches the next row's `valid_from`, so there are no gaps or overlaps. Re-running the notebook does not add duplicates.

---

## 4. Gold Layer – `group02_gold`

The Gold layer models the Silver data as a star schema and holds the analytics queries.

```
          dim_year      dim_crime_category
               \          /
dim_division -- fact_crime_stats              dim_traffic_offence -- fact_traffic_fines
     |    \
     |     fact_divisional_crime (one row per division)
dim_person (SCD2 versions) -- fact_person_case
```

### Dimension tables

| Table | One row per | Columns |
|---|---|---|
| dim_division | division | division_key, division_name, has_crime_stats |
| dim_crime_category | crime category | category_key, category_code, category_label, category_group, counts_toward_grand_total |
| dim_year | year | year_key, calendar_year, is_latest_year |
| dim_traffic_offence | traffic offence | offence_key, cons_num, offence_description, section_of_rta, mca_flag, penalty_tier, effective_date, expiry_date, is_current |
| dim_person | person version | person_sk (same as history_key), person details, division_key, current_status, valid_from, valid_to, is_current |

### Fact tables

| Table | Rows | One row per | Measures |
|---|---|---|---|
| fact_crime_stats | 96 | division, year and crime category | incident_count |
| fact_divisional_crime | 8 | division | each crime category for 2025 and 2026 (e.g. murder_2026), grand totals, pct_change_total |
| fact_traffic_fines | 20 | traffic offence | fine_amount_jmd, demerit_points |
| fact_person_case | 13 | person | is_resolved, case_opened_at, days_to_resolution |

### Analytics views

| View | What it answers | SQL used |
|---|---|---|
| vw_divisional_crime_ranking | Year-on-year change, each division's share of a crime category, and the ranking of divisions | CTEs, `SUM() OVER (PARTITION BY)`, `RANK()`, `DENSE_RANK()` |
| vw_fine_escalation | Running total of fines and a 3-offence moving average, ordered from lowest to highest fine | `ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`, `ROWS BETWEEN 2 PRECEDING AND CURRENT ROW`, `LAG()` |
| vw_resolution_analytics | Apprehension and case resolution percentages by division | `SUM() OVER (PARTITION BY record_type)`, `SUM() OVER ()` |
| vw_executive_kpis | The headline numbers shown on the app's KPI cards | CTEs |

**Penalty tiers:** Tier 1 is up to $10,000, Tier 2 is $10,000 to $25,000, Tier 3 is $25,000 to $50,000, and Tier 4 is over $50,000.

**Resolved statuses:** APPREHENDED and LOCATED_SAFE (LOCATED and FOUND would also count if they appeared).

---

## 5. Data Quality Notes

- The traffic fines CSV uses Windows line endings and has a blank line at the end. Fine amounts are stored as text, such as `"$175,000"`.
- `pct_change_total` arrives as text such as `"+8.8%"`, and is converted to a number in Silver.
- **Grand total finding:** the published `grand_total` for each division is murder + shooting + rape + robbery + break_in. It does **not** include persons_injured. All 16 division-years match this rule.
- Some divisions in the person records (e.g. Manchester, Kingston Western) have no crime statistics. `dim_division.has_crime_stats` flags these.
- CONS_NUM 28 and 141 describe almost the same offence under Section 121(4). Both are kept because they have different offence numbers.