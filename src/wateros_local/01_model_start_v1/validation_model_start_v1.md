# WATER OS model_start_v1 — validation report

All checks computed on the FINAL delivered parquets in this package
(data/model_start_v1_winter.parquet, data/model_start_v1_summer.parquet),
2026-11-23. Every comparison states metric, scope and period. No percentage
below compares different quantity kinds.

## 1. Structural integrity (scope: full delivered dataset)

| Check | Metric | Winter (wheat) | Summer (rice) |
|---|---|---|---|
| Rows | count | 4,974,750 | 4,539,600 |
| Fields | count distinct field_id | 30,150 | 30,264 |
| Dates | min -> max | 2024-11-15 -> 2025-04-28 | 2025-05-01 -> 2025-09-27 |
| Days per field | count distinct date | 165 | 150 |
| Duplicate grain rows | count of (field_id, date) with >1 row | 0 | 0 |
| Nulls in computed columns | null count over et0_mm_day, kc_coefficient, water_requirement_* | 0 | 0 |
| Identity ETc = Kc x ET0 | rows violating | 0 | 0 |
| Identity m3 = 10 x mm | rows violating | 0 | 0 |
| Stage day-counts | distinct dates per growth_stage | Initial 30 / Development 65 / Mid-Season 40 / Late-Season 30 | Initial 30 / Development 30 / Mid-Season 60 / Late-Season 30 |

## 2. ET0 implementation vs FAO-56 worked example

Metric: daily ET0 and all intermediates; scope: code/et0.py single-day
function; reference: FAO-56 Chapter 4 Example 18
(https://www.fao.org/4/X0490E/x0490e08.htm). All checks pass, e.g. ET0 3.8803
vs published 3.88 mm/day; u2, Ra, daylight N, Rs, es, ea, Rn all match the
published intermediate values.

## 3. Weather input vs independent station climatology (CLIMWAT)

Metric: monthly mean ET0 difference in %. Scope: this dataset's weather input
(NASA POWER gridded model output, point 31.1107/30.9388, year 2025) vs CLIMWAT
2.0 Sakha station climatology (1971-2000), extracted from the official FAO
CLIMWAT database (extraction method: raw/climwat/README.md; station rows:
raw/climwat/climwat2_extracted_stations.csv). Different period AND different
basis (single grid point, one year, vs station long-term climatology): this is
a documented DIFFERENCE, not an established bias; no correction applied.

| Month | Difference |
|---|---|
| Jan | +1% |
| Feb | +2% |
| Mar | +18% |
| Apr | +23% |
| May | +51% |
| Jun | +43% |
| Jul | +47% |
| Aug | +37% |
| Sep | +36% |

Extraction cross-check: the decoded Sakha monthly ET0 matches the published
CROPWAT Sakha climatology in the regional study (Fig. 1) within ~10-15%
monthly. Consequence: the rice season sits in the high-difference months, so
rice-season ETc magnitudes run above station-based estimates (see section 5).

## 4. Reproducibility

Clean-directory rebuild (packaged code + packaged data/source_fields.parquet +
raw/power weather parquets only): both output parquets reproduced
content-exact (set-difference EXCEPT in both directions = 0 rows).
Dependencies: python3, duckdb, numpy, pandas. No randomness in the build.
ET0 identical to snapshot_v1 on overlapping field-dates within snapshot_v1's
4-decimal storage rounding.

## 5. Seasonal totals vs Egyptian reference figures (different quantity kinds; descriptive only)

Metric: seasonal per-field mean. Scope: Kafr El-Sheikh / Nile Delta. Periods
differ per row as stated. These are four different quantity kinds; they are
NOT compared by percentage.

| Quantity | Kind | Period/basis | Wheat | Rice |
|---|---|---|---|---|
| This dataset, seasonal ETc per field (mean) | computed ETc, 2025 POWER grid | 2024-11-15..2025-04-28 / 2025-05-01..2025-09-27 | 4,457 m3/ha (445.7 mm) | 12,890 m3/ha (1,289.0 mm) |
| This dataset, net irrigation (ETc - rain) | computed | same | 4,336 m3/ha | 12,641 m3/ha |
| CAPMAS official field water duty, Delta (Tables 12/15, catalog 236) | official assessed duty | 2012 | 3,595 m3/ha | 9,424 m3/ha |
| Regional study IWR (CROPWAT) | published estimate; NET/GROSS UNSTATED | station climatology | 5,600 m3/ha | 11,548 (120 d) / 15,746 (150 d) m3/ha |
| ARC FCRI via press | seasonal consumption, variety-dependent | Nov 2026 statement | - | traditional ~20,200; new ~11,900 m3/ha |
| ARC Sakha measured actual ET | station measurement | 2012-13 seasons | - | 6.0-6.1 mm/day |

Orientation note: this dataset's rice ETc averages 8.59 mm/day, above the ARC
Sakha measured 6.0-6.1 mm/day - consistent with the section 3 difference
concentrated in the rice months. Wheat ETc (4,457) sits between the 2012
official duty (3,595) and the study's IWR estimate (5,600).

## 6. Rice Kc ini scenario check against the actual input

FAO-56 Table 14 (verbatim from https://www.fao.org/4/X0490E/x0490e0b.htm):

| Humidity | light wind | moderate wind | strong wind |
|---|---|---|---|
| arid - semi-arid | 1.10 | 1.15 | 1.20 |
| sub-humid - humid | 1.05 | 1.10 | 1.15 |
| very humid | 1.00 | 1.05 | 1.10 |

This dataset's rice-season input (May-Sep 2025, POWER): mean 2 m wind 2.88 m/s
(range 1.62-4.74), mean relative humidity 51.7%. The chosen Kc ini 1.15
corresponds to the "arid/semi-arid x moderate wind" cell (also "sub-humid x
strong"); the input sits near class boundaries and neighbouring cells span
1.05-1.20. Kc ini = 1.15 is therefore an explicit SCENARIO ASSUMPTION
consistent with the input data, not a measured site calibration. Kc end 0.90
is the top of the FAO-56 Table 12 range (0.90-0.60), likewise a flagged
choice. Wheat Kc ini 0.30 comes from the regional study's local calibration
(FAO-56 Table 12 winter wheat ini is 0.4 frozen / 0.7 non-frozen).

## 7. ML-use cautions (handoff guidance, not ML execution)

- Weather is ONE grid point shared by all 60,414 fields: rows from the same
  date share identical weather and near-identical ET0 (ET0 varies only through
  field latitude). A random row-wise train/test split leaks near-duplicates
  across the split. Split by date blocks or by season, and evaluate per
  held-out period.
- Do not use et0_mm_day, kc_coefficient, or any water_requirement_*/net
  column as INPUT features when water_requirement is the target: the target is
  Kc x ET0 exactly, so such a model would report perfect but meaningless
  skill. The same applies to target-derived columns.
- Learning this target teaches the model the reference-based ETc simulation,
  NOT actual irrigation demand. Skill on this target is not validated
  prediction of real water use; actual-demand labels do not exist in the
  current evidence.
