# WATER OS model_start_v1 — data dictionary

Per-column provenance. `data_source` categories:
- `NASA` — NASA POWER API (gridded model output: MERRA-2 / CERES, 0.5 x 0.625 deg). NOT station measurements.
- `raster-derived (script-declared)` — team scripts say real soil rasters; raster files not in the archive, origin NOT re-verified.
- `simulated` — random draws in the team's scripts (seeds noted). NOT measurements.
- `computed` — calculated by formula from the columns above (never measured).
- `reference-based assumption` — crop calendar / Kc values from the cited references, with the flagged choices named in README_MODEL_START.md.
- `build metadata` — written by this build.

| Column | Unit | data_source | Notes |
|---|---|---|---|
| field_id | - | simulated | team soil-raster pixel index; pixels stand in for fields |
| date | date | reference-based assumption | wheat 2024-11-15..2025-04-28 (regional study, day-explicit); rice 2025-05-01..2025-09-27 (FAO-56 Mediterranean month = May; DAY 1 is a simulation choice) |
| crop_name | - | simulated | team random Rice/Wheat per pixel (seed 10) |
| latitude, longitude | deg | raster-derived (script-declared) | pixel centroids, Kafr El-Sheikh region |
| area_ha | ha | simulated | team uniform random 3-20 (seed 42) |
| temperature | deg C | NASA | T2M daily mean of hourly values |
| tmax_c, tmin_c | deg C | NASA | T2M_MAX / T2M_MIN, max/min of the day's hourly values (gridded model output, not a station reading) |
| humidity | % | NASA | RH2M daily mean |
| rainfall | mm/day | NASA | PRECTOTCORR (bias-corrected by NASA); near zero in-season |
| wind_speed | m/s | NASA | WS2M, already at 2 m height |
| solar_radiation | MJ/m2/day | NASA | ALLSKY_SFC_SW_DWN (CERES) |
| clay_pct, sand_pct, silt_pct | % | raster-derived (script-declared) | copied unchanged from team dataset via snapshot_v1 |
| days_since_planting | days | computed | 1-based within the season calendar above |
| growth_stage | - | computed | Initial/Development/Mid-Season/Late-Season from the declared stage lengths (30/65/40/30 wheat; 30/30/60/30 rice) |
| kc_coefficient | - | reference-based assumption | daily FAO-56 curve (see README), stored rounded to 2 dp. Wheat 0.30/1.15/0.50 (regional study); rice 1.15/1.20/0.90 (FAO-56 Tables 12+14, flagged choices) |
| et0_mm_day | mm/day | computed | FAO-56 Penman-Monteith from POWER T2M_MAX/T2M_MIN; validated against FAO-56 Example 18; elevation 4.96 m; Ra/Rso from field latitude |
| net_radiation_mj_m2_day | MJ/m2/day | computed | ET0 intermediate |
| extraterrestrial_radiation_mj_m2_day | MJ/m2/day | computed | from field latitude + day of year (FAO-56 Eq. 21-25) |
| water_requirement_mm_day | mm/day | computed | = kc_coefficient x et0_mm_day (exact on all rows). Crop evapotranspiration (ETc) ONLY: excludes land preparation, percolation/seepage, ponding. NOT actual irrigation demand |
| water_requirement_m3_ha_day | m3/ha/day | computed | = 10 x mm/day (exact on all rows) |
| effective_rainfall_mm_day | mm/day | computed | = rainfall; assumes ALL rain effective (fraction 1.0, unverified parameter); near zero in-season |
| net_irrigation_mm_day | mm/day | computed | = max(ETc - effective rain, 0); ETc-basis only, same scope caveat |
| processing_date, source_system, etl_job_name | - | build metadata | fixed timestamp 2026-11-23 06:40:00; 'instinct-reference-benchmark'; 'model_start_v1_build' |
| season | - | build metadata | Winter (wheat) / Summer (rice) |

## Recorded limitations (not modeled)
1. Salinity: known northern Nile Delta stressor; no salinity variable exists in the source data. Do not model it from current inputs.
2. ETc is not total rice water need: see README (land prep, percolation, ponding excluded; actual daily irrigation demand unavailable from present evidence).
3. POWER-grid vs station difference: monthly mean ET0 of the 2025 POWER grid vs CLIMWAT Sakha station climatology (1971-2000) differs +18-51% in Mar-Sep; not corrected (no matched observations).
