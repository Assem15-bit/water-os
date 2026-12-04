"""WATER OS model_start_v1 builder: reference-based ETc simulation benchmark.

Separate deliverable. Original team dataset and snapshot_v1 are NOT modified.
Grain: one row per (field_id, date). No randomness in this build.

Season calendars (reference-based, documented in README_MODEL_START.md):
  Wheat: 2024-11-15 -> 2025-04-28 (165 d), stages 30/65/40/30,
         Kc ini/dev->mid/end = 0.30/1.15/0.50
         (Swelam et al. 2019, Misr J. Ag. Eng. 36(1), regional Kafr El-Sheikh study)
  Rice:  2025-05-01 -> 2025-09-27 (150 d), stages 30/30/60/30,
         Kc ini 1.15 (FAO-56 Table 14 arid/semi-arid moderate-wind adjustment
         of Table 12's 1.05), mid 1.20, end 0.90 (top of FAO-56 Table 12 range
         0.90-0.60). Plant month May = FAO-56 Table 11 Mediterranean; day 1 May
         is a simulation choice (FAO-56 gives month only).
Kc daily curve: FAO-56 fig. 36 style piecewise (ini constant, linear ramp over
Development, Mid constant, linear decline over Late-Season). Stored rounded to
2 dp; ETc = stored_kc * ET0 (exact identity on every row).

Weather: NASA POWER daily, point 31.1107, 30.9388 (gridded model output,
MERRA-2 / CERES, not station measurements). 2024 + 2025 archives.
ET0: FAO-56 Penman-Monteith from T2M_MAX/T2M_MIN (code/et0.py, validated
against FAO-56 Example 18); elevation 4.96 m from the POWER response header;
Ra/Rso from field latitude.

Fields: the team's 60,414 soil-raster pixels stand in for fields; attributes
(lat, lon, area_ha, clay/sand/silt) are in data/source_fields.parquet
(deduplicated from the team dataset via snapshot_v1; byte-content identical).
Crop
assignment (Rice/Wheat per pixel) and area_ha are team random draws
(simulated; flagged in the data dictionary).
NOT carried into this dataset: available_water_liters / water_status (team
random draws, seed 42, ~4 orders of magnitude below computed demand; noise,
not data). Also no legacy audit columns (there is no original row to audit
for the new dates).
"""
import os, sys, datetime
import numpy as np
import pandas as pd
import duckdb

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from et0 import et0_from_daily_full, test_et0

ROOT = os.environ.get('WATEROS_ROOT', '.')
FIELDS = os.path.join(ROOT, 'data/source_fields.parquet')  # deduplicated field attributes (included)
W24 = os.path.join(ROOT, 'raw/power/weather_2024_full.parquet')
W25 = os.path.join(ROOT, 'raw/power/weather_2025_full.parquet')
OUT = os.path.join(ROOT, 'out')
ELEVATION_M = 4.96

SEASONS = {
    'Winter': dict(crop='Wheat', start=datetime.date(2024, 11, 15), days=165,
                   stage_lens=[('Initial', 30), ('Development', 65), ('Mid-Season', 40), ('Late-Season', 30)],
                   kc=(0.30, 1.15, 0.50),
                   season_filter='Winter'),
    'Summer': dict(crop='Rice', start=datetime.date(2025, 5, 1), days=150,
                   stage_lens=[('Initial', 30), ('Development', 30), ('Mid-Season', 60), ('Late-Season', 30)],
                   kc=(1.15, 1.20, 0.90),
                   season_filter='Summer'),
}

COLS = ['field_id','date','crop_name','latitude','longitude','area_ha',
        'temperature','tmax_c','tmin_c','humidity','rainfall','wind_speed','solar_radiation',
        'clay_pct','sand_pct','silt_pct','days_since_planting','growth_stage','kc_coefficient',
        'et0_mm_day','net_radiation_mj_m2_day','extraterrestrial_radiation_mj_m2_day',
        'water_requirement_mm_day','water_requirement_m3_ha_day',
        'effective_rainfall_mm_day','net_irrigation_mm_day',
        'processing_date','source_system','etl_job_name','season']

def kc_curve(day, stage_lens, kc):
    li, ld, lm, ll = [n for _, n in stage_lens]
    ki, km, ke = kc
    if day <= li: return ki
    if day <= li + ld: return ki + (km - ki) * (day - li) / ld
    if day <= li + ld + lm: return km
    return km + (ke - km) * (day - li - ld - lm) / ll

def stage_of(day, stage_lens):
    acc = 0
    for name, n in stage_lens:
        acc += n
        if day <= acc: return name
    raise ValueError(day)

def main():
    test_et0()
    con = duckdb.connect()
    weather = con.execute(f"""
        SELECT * FROM read_parquet('{W24}')
        UNION ALL SELECT * FROM read_parquet('{W25}')
    """).df()
    weather['date'] = [datetime.date(2024,1,1)+datetime.timedelta(days=int(d)-1) if y==2024
                       else datetime.date(2025,1,1)+datetime.timedelta(days=int(d)-1)
                       for y,d in zip(weather.YEAR, weather.DOY)]
    wmap = weather.set_index('date')
    os.makedirs(OUT, exist_ok=True)
    proc_ts = pd.Timestamp('2026-11-23 06:40:00')

    for season, spec in SEASONS.items():
        if os.path.exists(os.path.join(OUT, f'model_start_v1_{season.lower()}.parquet')):
            print(f'{season}: output exists, skipping build'); continue
        fields = con.execute(f"""
            SELECT field_id, crop_name, latitude, longitude, area_ha, clay_pct, sand_pct, silt_pct
            FROM '{FIELDS}' WHERE season = '{spec['season_filter']}'""").df()
        fields = fields.sort_values('field_id').reset_index(drop=True)
        assert (fields.crop_name == spec['crop']).all()
        lat = fields.latitude.to_numpy()
        frames = []
        for i in range(spec['days']):
            day = i + 1
            d = spec['start'] + datetime.timedelta(days=i)
            w = wmap.loc[d]
            kc = round(kc_curve(day, spec['stage_lens'], spec['kc']), 2)
            et0, rn, ra = et0_from_daily_full(w.T2M_MAX, w.T2M_MIN, w.RH2M, w.WS2M,
                                              w.ALLSKY_SFC_SW_DWN, lat,
                                              np.full(len(fields), float(w.DOY)), ELEVATION_M)
            etc = kc * et0
            rain = float(w.PRECTOTCORR)
            frames.append(pd.DataFrame({
                'field_id': fields.field_id, 'date': d, 'crop_name': spec['crop'],
                'latitude': fields.latitude, 'longitude': fields.longitude, 'area_ha': fields.area_ha,
                'temperature': float(w.T2M), 'tmax_c': float(w.T2M_MAX), 'tmin_c': float(w.T2M_MIN),
                'humidity': float(w.RH2M), 'rainfall': rain, 'wind_speed': float(w.WS2M),
                'solar_radiation': float(w.ALLSKY_SFC_SW_DWN),
                'clay_pct': fields.clay_pct, 'sand_pct': fields.sand_pct, 'silt_pct': fields.silt_pct,
                'days_since_planting': day, 'growth_stage': stage_of(day, spec['stage_lens']),
                'kc_coefficient': kc,
                'et0_mm_day': et0, 'net_radiation_mj_m2_day': rn,
                'extraterrestrial_radiation_mj_m2_day': ra,
                'water_requirement_mm_day': etc, 'water_requirement_m3_ha_day': etc * 10.0,
                'effective_rainfall_mm_day': rain,
                'net_irrigation_mm_day': np.maximum(etc - rain, 0.0),
                'processing_date': proc_ts, 'source_system': 'instinct-reference-benchmark',
                'etl_job_name': 'model_start_v1_build', 'season': season,
            })[COLS])
        parts_dir = os.path.join(OUT, f'parts_{season.lower()}')
        os.makedirs(parts_dir, exist_ok=True)
        # flush in chunks to stay memory-safe
        for s in range(0, len(frames), 30):
            pd.concat(frames[s:s+30], ignore_index=True).to_parquet(
                os.path.join(parts_dir, f'part-{s//30:03d}.parquet'), index=False)
        frames = None
        path = os.path.join(OUT, f'model_start_v1_{season.lower()}.parquet')
        tmp_path = path + '.tmp'
        con.execute(f"""COPY (SELECT * FROM read_parquet('{parts_dir}/part-*.parquet')
                        ORDER BY field_id, date) TO '{tmp_path}' (FORMAT PARQUET)""")
        os.replace(tmp_path, path)
        q = f"SELECT count(*) n, count(DISTINCT field_id) nf, min(date) d0, max(date) d1, sum(CASE WHEN et0_mm_day IS NULL OR water_requirement_mm_day IS NULL THEN 1 ELSE 0 END) nulls, max(CASE WHEN abs(water_requirement_mm_day - kc_coefficient*et0_mm_day) > 1e-9 OR abs(water_requirement_m3_ha_day - water_requirement_mm_day*10) > 1e-9 THEN 1 ELSE 0 END) bad_id FROM '{path}'"
        n, nf, d0, d1, nulls, bad_id = con.execute(q).fetchone()
        dup = con.execute(f"SELECT count(*) FROM (SELECT field_id, date FROM '{path}' GROUP BY 1,2 HAVING count(*)>1)").fetchone()[0]
        print(f'{season}: {n} rows, {nf} fields, {d0} -> {d1}, nulls={nulls}, dup={dup}, bad_identity={bad_id}')
        seas = con.execute(f"SELECT min(s), avg(s), max(s) FROM (SELECT sum(water_requirement_mm_day) s FROM '{path}' GROUP BY field_id)").fetchone()
        print(f'  seasonal ETc per field (mm): min {seas[0]:.1f}, mean {seas[1]:.1f}, max {seas[2]:.1f}; m3/ha mean {seas[1]*10:.0f}')
        net = con.execute(f"SELECT avg(s) FROM (SELECT sum(net_irrigation_mm_day) s FROM '{path}' GROUP BY field_id)").fetchone()[0]
        print(f'  seasonal net irrigation (ETc-rain) mm mean: {net:.1f}')
        rng = con.execute(f"SELECT min(et0_mm_day), max(et0_mm_day) FROM '{path}'").fetchone()
        print(f'  daily ET0 range: {rng[0]:.2f} - {rng[1]:.2f}')

if __name__ == '__main__':
    main()
