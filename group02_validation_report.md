# group02 – JCF Medallion Pipeline: Validation Report

**Course:** AAI4002 – Data Engineering Capstone **Group:** group02 (MinionBots) **Warehouse:** `group02_jcf.duckdb` 

## 1. Purpose

This report shows that the pipeline processes the JCF data correctly at every layer, with no silent failures. It covers the three validation queries required in Section 5 of the project specification (Query Suites A, B and C), plus extra integrity checks we built into each notebook.

## 2. How the tests were run

1. The warehouse file `group02_jcf.duckdb` was deleted so the pipeline started from an empty database.
2. The notebooks were run top to bottom in order: `group02_bronze.ipynb`, `group02_Silver.ipynb`,z `Group02_Gold.ipynb`.
3. Each validation query is found in the output section of each notebook (Output of last cell in eah notebook)

## 3. Required validation tests
### Test 1 – Bronze Metadata Audit Verification (Query Suite A)

**What it checks:** that the raw CSV and JSON files were landed in Bronze with no rows lost, and that the `ingested_at` audit column was filled in.

```sql
SELECT 'b_traffic_fines' AS table_name, COUNT(*) AS row_count, MAX(ingested_at) AS latest_ingest
FROM group02_bronze.b_traffic_fines
UNION ALL
SELECT 'b_division_crime_stats', COUNT(*), MAX(ingested_at)
FROM group02_bronze.b_division_crime_stats;
```

**Result:**

| table\_name | row\_count | 
| --- | --- |
| b\_traffic\_fines | 20 | 
| b\_division\_crime\_stats | 8 | 

**Expected:** 20 traffic fine rows from the csv and 8 crime stat rows (one per division in the JSON).

**Outcome: PASS.** Both row counts match the source files exactly, so no raw data was lost. `latest_ingest` is filled in, which proves the audit column was attached during loading.

### Test 2 – Silver SCD Type 2 History & Timeline Integrity (Query Suite B)

**What it checks:** that CDC status events were applied correctly as SCD Type 2 history, with old versions expired and new versions inserted.

```sql
SELECT person_id, person_name, current_status, valid_from, valid_to, is_current
FROM group02_silver.s_person_history
WHERE person_name IN ('DAVE EDWARDS', 'Tiana Williams')
ORDER BY person_id, valid_from ASC;
```

**Result:**

| person\_id | person\_name | current\_status | valid\_from | valid\_to | is\_current |
| --- | --- | --- | --- | --- | --- |
| 101 | DAVE EDWARDS | WANTED | 2026-01-10 00:00:00 | 2026-03-01 09:30:00 | False |
| 101 | DAVE EDWARDS | APPREHENDED | 2026-03-01 09:30:00 | 9999-12-31 23:59:59 | True |
| 201 | Tiana Williams | MISSING | 2026-02-05 00:00:00 | 2026-03-04 11:00:00 | False |
| 201 | Tiana Williams | LOCATED\_SAFE | 2026-03-04 11:00:00 | 9999-12-31 23:59:59 | True |

**Expected:** two versions per person. The first holds the initial status and is closed at the time of the CDC event. The second holds the new status and is still open.

**Outcome: PASS.**

- Each person has exactly one current row (`is_current = True`).
- The old version's `valid_to` equals the new version's `valid_from` exactly, so there are no gaps or overlaps in the timeline.
- Open versions use the high date `9999-12-31 23:59:59`.
- Names keep their original case (`DAVE EDWARDS`, `Tiana Williams`), which is why the query's exact-match filter works.

### Test 3 – Gold Window Analytics & Dense Rank Verification (Query Suite C)

**What it checks:** that the Gold fact table supports ranking with window functions.

```sql
WITH RankedDivisions AS (
 SELECT division, murder_2026,
 RANK() OVER (ORDER BY murder_2026 DESC) AS rk,
 DENSE_RANK() OVER (ORDER BY murder_2026 DESC) AS drk
 FROM group02_gold.fact_divisional_crime
)
SELECT * FROM RankedDivisions ORDER BY rk;
```

**Result:**

| division | murder\_2026 | rank | denserank |
| --- | --- | --- | --- |
| St. James | 54 | 1 | 1 |
| St. Andrew South | 47 | 2 | 2 |
| St. Ann | 33 | 3 | 3 |
| Clarendon | 29 | 4 | 4 |
| St. Catherine North | 26 | 5 | 5 |
| Westmoreland | 23 | 6 | 6 |
| Hanover | 14 | 7 | 7 |
| Kingston Central | 8 | 8 | 8 |

**Expected:** all 8 divisions ranked from highest to lowest murders in 2026, matching the source JSON.

**Outcome: PASS.** The counts match the source data. `RANK()` and `DENSE_RANK()` give the same numbers because the two divisions are never tied on murders.

St. Andrew South and St. James both have 38 murder counts so it was used to validate the difference between using rank vs dense rank

| division | count\_2026 | RANK() | DENSE\_RANK() |
| --- | --- | --- | --- |
| Kingston Central | 42 | 1 | 1 |
| St. Andrew South | 38 | 2 | 2 |
| St. James | 38 | 2 | 2 |
| Clarendon | 33 | 4 | 3 |
| St. Ann | 28 | 5 | 4 |

`RANK()` skips to 4 after the tie, while `DENSE_RANK()` continues at 3, as expected.

## 4. Additional integrity checks

Each notebook ends with `[CHECKPOINT]` lines comparing actual results with expected values. All passed.

## 4. Additional integrity checks

Each notebook ends with `[CHECKPOINT]` lines that compare the actual results with the expected values. All checks passed.

### Bronze

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| Traffic fine rows loaded | 20 | 20 | PASS |
| Crime stat rows loaded | 8 | 8 | PASS |
| Wanted person rows loaded | 7 | 7 | PASS |
| Missing person rows loaded | 5 | 5 | PASS |
| CDC event rows loaded | 5 | 5 | PASS |
| `ingested_at` and `source_filename` on every table | Present | Present | PASS |

### Silver

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| Cleaned traffic fines (`$` and commas removed, stored as DECIMAL) | 20 | 20 | PASS |
| Crime stat rows after JSON unnesting (8 divisions × 2 years × 6 categories) | 96 | 96 | PASS |
| Grand totals that don't match our calculated totals | 0 | 0 | PASS |
| Status changes recorded in `cdc_audit` | 5 | 5 | PASS |
| Person history rows | 17 | 17 | PASS |
| Current person rows | 13 | 13 | PASS |
| People with more than one current row | 0 | 0 | PASS |
| Gaps or overlaps in history dates | 0 | 0 | PASS |

### Gold

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| `fact_crime_stats` rows match Silver crime rows | 96 | 96 | PASS |
| `fact_traffic_fines` rows match Silver fine rows | 20 | 20 | PASS |
| `fact_person_case` rows match Silver persons | 13 | 13 | PASS |
| Duplicate fact keys | 0 | 0 | PASS |
| Orphan division keys | 0 | 0 | PASS |

### Data-quality finding

While reconciling the crime totals, we found that the JCF's published `grand_total` equals murder + shooting + rape + robbery + break\_in, and does **not** include persons\_injured. This holds for all 16 division-years. Our Gold layer follows the same rule (`counts_toward_grand_total = FALSE` for persons\_injured), so our totals matches.

## 5. Re-run (idempotency) check

We ran the Silver and Gold notebooks a second time without resetting the database. Row counts did not change: no CDC events were applied twice and no duplicate facts were created. This confirms the `NOT EXISTS` checks and the CDC watermark (`source_event_id`) work as intended.

## 6. Conclusion

All three required validation tests passed, along with every additional integrity check. The pipeline lands raw data without loss, cleans and unnests it correctly, tracks status changes as non-overlapping SCD Type 2 history, and produces a balanced star schema that supports the required window-function analytics.
