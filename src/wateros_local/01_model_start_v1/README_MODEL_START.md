# WATER OS model_start_v1 — reference-based ETc simulation benchmark

Frozen 2026-11-23 after all checks passed. This is a SEPARATE deliverable: the
original team dataset and snapshot_v1 are NOT modified. No training was run.

Grain: one row per (field_id, date); unique, gapless within each season.

| Season | Crop | Fields | Days | Dates | Rows |
|---|---|---|---|---|---|
| Winter | Wheat | 30,150 | 165 | 2024-11-15 -> 2025-04-28 | 4,974,750 |
| Summer | Rice | 30,264 | 150 | 2025-05-01 -> 2025-09-27 | 4,539,600 |

Total: 60,414 fields, 9,514,350 rows.

## Target scope (read first)

`water_requirement_mm_day` / `water_requirement_m3_ha_day` is daily crop
evapotranspiration (ETc) from a reference-based simulation. It is NOT actual
irrigation demand and NOT a measurement. Actual daily rice irrigation demand
(land preparation + percolation + ponding included) is UNAVAILABLE from the
present daily field evidence; the seasonal Egyptian figures below are
reference checks only, not a basis for invented daily values. Do not present
model outputs trained on this target as actual water-demand predictions.

## Crop calendars and Kc schedules (reference-based assumptions, each flagged)

### Winter wheat — source: regional Kafr El-Sheikh study
Swelam (ICARDA) & El-Marsafawy (ARC) et al., Misr J. Ag. Eng. 36(1):87-104,
2019 (https://mel.cgiar.org/reporting/download/hash/f1ef1ad6ca2beadb89e50ffe5194fbf9):
- Sowing 15 November (day-explicit in the source) -> harvest 28 April; 165 days.
- Stage lengths Initial/Development/Mid/Late = 30/65/40/30 days.
- Kc ini/mid/end = 0.30/1.15/0.50 (the study's locally calibrated values).
  FLAG: FAO-56 Table 12 winter wheat Kc ini is 0.4 (frozen) / 0.7 (non-frozen);
  the study's 0.30 is study-specific. We use the study's schedule because it is
  the local Kafr El-Sheikh source; it is still a simulation assumption, not a
  measurement of these fields.

### Summer rice — source: FAO-56 (verified against the published tables)
FAO-56 ch. 6 (https://www.fao.org/4/X0490E/x0490e0b.htm), exact rows:
- Table 11, rice, "Tropics; Mediterranean": 150 days total, stages 30/30/60/30,
  planting "Dec; May" -> for the Mediterranean, May. The table gives the MONTH
  only. FLAG: 1 May is our simulation start-day choice (season ends 27 Sep);
  the source supports the month, not the day.
- Table 12, rice Kc: ini 1.05, mid 1.20, end 0.90-0.60.
- FLAG: Kc ini = 1.15 per Table 14. Checked against the actual input (see
  validation_model_start_v1.md section 6): rice-season mean 2 m wind 2.88 m/s,
  mean RH 51.7%; the 1.15 cell (arid/semi-arid x moderate wind) sits next to
  cells giving 1.05-1.20. This is an explicit scenario assumption consistent
  with the input, NOT a measured site calibration. FLAG: Kc end 0.90 is the
  TOP of the Table 12 range; likewise a documented choice, not measured.

### Kc daily curve (both crops)
FAO-56 piecewise curve (not stage constants): constant ini Kc over Initial;
linear ramp ini->mid over Development; constant mid Kc over Mid-Season; linear
decline mid->end over Late-Season. Stored rounded to 2 decimals;
water_requirement = kc_coefficient x et0_mm_day holds exactly on every row.

## Weather and ET0
- NASA POWER daily, point 31.1107, 30.9388 (gridded model output: MERRA-2 /
  CERES; NOT station measurements). Archives: raw/power/weather_2024_full.parquet
  and weather_2025_full.parquet (hashed in manifest; the underlying CSVs are in
  the snapshot_v1 package raw/power/).
- ET0: FAO-56 Penman-Monteith from T2M_MAX/T2M_MIN (code/et0.py, validated
  against FAO-56 Example 18, all intermediates match); elevation 4.96 m from
  the POWER response header; Ra/Rso from each field's latitude.

### Documented difference to keep in view (not corrected)
Snapshot ET0 (2025 POWER grid) vs CLIMWAT Sakha station climatology
(1971-2000), monthly: Jan +1%, Feb +2%, Mar +18%, Apr +23%, May +51%, Jun +43%,
Jul +47%, Aug +37%, Sep +36% (metric: monthly mean ET0; scope: single grid
point vs Sakha station; periods differ). The rice season sits inside the
high-difference months: our rice ETc averages 8.59 mm/day vs measured actual
ET 6.0-6.1 mm/day at ARC Sakha (2012-13). Treat rice magnitudes as
reference-benchmark values, not local truth. No bias correction is applied:
there are no matched station observations to ground one.

## Seasonal totals and reference figures (different quantity kinds; descriptive only)

| Quantity | Kind | Wheat | Rice |
|---|---|---|---|
| This dataset, seasonal ETc per field (mean), 2025 POWER grid | computed ETc | 4,457 m3/ha (445.7 mm / 165 d) | 12,890 m3/ha (1,289.0 mm / 150 d) |
| This dataset, net irrigation (ETc - rain) per field (mean) | computed | 4,336 m3/ha | 12,641 m3/ha |
| CAPMAS 2012, Delta field water duty (Tables 12/15, catalog 236) | official assessed seasonal duty, 2012 | 3,595 m3/ha | 9,424 m3/ha |
| Regional study IWR (CROPWAT, station climatology; NET/GROSS UNSTATED) | published estimate | 5,600 m3/ha | 11,548 (120 d) / 15,746 (150 d) m3/ha |
| ARC FCRI via press, Nov 2026 | seasonal consumption, varieties differ | - | traditional ~20,200; new ~11,900 m3/ha |
| ARC Sakha measured (2012-13) | station measurement | - | actual ET 6.0-6.1 mm/day |

These are four different quantity kinds over different periods and bases.
They are shown side by side for orientation only; no agreement percentage is
computed between them.

## What is deliberately NOT in this dataset
- available_water_liters / water_status: team random draws (seed 42, uniform
  800k-1.8M L/day), about 4 orders of magnitude below computed demand. Noise,
  not data; dropped rather than extended with fresh random draws.
- Legacy audit columns (snapshot_v1 keeps those; there is no original row to
  audit for the extended dates here).
- Salinity: a known northern Delta stressor with no variable in the source
  data. Recorded as a limitation; NOT modeled.
- Any actual irrigation-demand values: none exist in the evidence; none were
  invented.

## Field attributes
The team's 60,414 soil-raster pixels stand in for fields. latitude/longitude
and clay/sand/silt are raster-derived (script-declared, not re-verified);
crop assignment (Rice/Wheat per pixel, seed 10) and area_ha (uniform 3-20,
seed 42) are team random draws: simulated, flagged in the data dictionary.

## Versioning
model_start_v1 is frozen. Checks that passed before freezing: zero nulls in
computed columns; zero duplicate (field_id, date); water_requirement
identities exact on all rows; stage day-counts match the declared calendars
(30/65/40/30 and 30/30/60/30); ET0 identical to snapshot_v1 on overlapping
field-dates within snapshot_v1's 4-decimal storage rounding.
Any change (e.g. real sowing dates, a named variety, a new weather source)
means a NEW version (model_start_v2) with affected results rerun. v1 stays
byte-identical (see sha256sums.txt).

## ML-use cautions (read before training)
- Weather is ONE grid point shared by all fields: rows from the same date
  share identical weather and near-identical ET0. A random row-wise split
  leaks near-duplicates; split by date blocks or by season.
- Never feed et0_mm_day, kc_coefficient or any water_requirement_*/net column
  as inputs when water_requirement is the target: the target is Kc x ET0
  exactly, so that model's skill is perfect and meaningless.
- This target is a reference-based ETc simulation. Skill on it is NOT
  validated prediction of actual irrigation demand.
Full detail: validation_model_start_v1.md section 7.

## Package contents
- data/model_start_v1_{winter,summer}.parquet - the dataset (above)
- data/source_fields.parquet - deduplicated field attributes (60,414 rows),
  the builder's field input; byte-content identical to the team attributes
- raw/power/weather_{2024,2025}_full.parquet - parsed NASA POWER archives
- raw/climwat/ - official FAO CLIMWAT 2.0 extracted Egyptian station rows +
  extraction method note (validation section 3 evidence)
- validation_model_start_v1.md - all checks computed on THESE parquets
- data_dictionary_model_start_v1.md - per-column data_source
- code/ - the exact builder + ET0 implementation
- manifest.json, sha256sums.txt

## Reproduce (self-contained: everything needed is in this package)
    WATEROS_ROOT=<unzipped package dir> python3 code/build_model_start_v1.py

Dependencies: python3, duckdb, numpy, pandas. No randomness in the build.
Verified from a clean directory: both parquets reproduce content-exact.
