#!/usr/bin/env python3
"""One-pass compact cache builder for the benchmark.

Reads the raw paired parquet for ONE crop and writes
benchmark/results/cache_<crop>.parquet with primitive dtypes:
  field_idx int32, origin_day int32, target_day int32 (days from first origin),
  split_code int8 (0 train, 1 val, 2 test), origin_age int32,
  latitude/longitude float32, origin_weather float32 x7,
  origin_reference_etc float32, target_reference_etc float32.
Plain scans + one hash join on the 30k field mapping; no window functions.
Run per crop in its own process:  python3 prep_cache.py wheat
"""
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "02_ml_readiness_v1" / "data"
OUT = Path(__file__).resolve().parents[1] / "outputs" / "results"

WEATHER = [
    "origin_temperature_c", "origin_tmax_c", "origin_tmin_c", "origin_humidity_pct",
    "origin_rainfall_mm", "origin_wind_speed_m_s", "origin_solar_radiation_mj_m2_day",
]
MIN_ORIGIN = {"wheat": "2024-11-15", "rice": "2025-05-01"}


def main(crop):
    OUT.mkdir(parents=True, exist_ok=True)
    p = DATA / f"{crop}_next_day_reference.parquet"
    out = OUT / f"cache_{crop}.parquet"
    con = duckdb.connect()
    con.execute("PRAGMA memory_limit='700MB'")
    con.execute(f"PRAGMA temp_directory='{OUT}/tmp_spill'")
    fields = con.execute(
        f"SELECT DISTINCT field_id FROM '{p}' ORDER BY 1").fetchdf()
    fields["field_idx"] = range(len(fields))
    con.register("field_map", fields)
    d0 = MIN_ORIGIN[crop]
    q = f"""
      SELECT m.field_idx::INTEGER field_idx,
             (origin_date - DATE '{d0}')::INTEGER origin_day,
             (target_date - DATE '{d0}')::INTEGER target_day,
             CASE split WHEN 'train' THEN 0 WHEN 'validation' THEN 1 ELSE 2 END::TINYINT split_code,
             origin_days_since_planting::INTEGER origin_age,
             latitude::FLOAT latitude, longitude::FLOAT longitude,
             {', '.join(c + '::FLOAT ' + c for c in WEATHER)},
             origin_reference_etc_mm_day::FLOAT origin_reference_etc_mm_day,
             target_reference_etc_mm_day::FLOAT target_reference_etc_mm_day
      FROM '{p}' t JOIN field_map m ON t.field_id = m.field_id
    """
    con.execute(f"""COPY ({q}) TO '{out}' (FORMAT PARQUET, COMPRESSION ZSTD,
                    ROW_GROUP_SIZE 500000)""")
    n = con.execute(f"SELECT count(*) FROM '{out}'").fetchone()[0]
    print(crop, "cached rows:", n, "->", out)


if __name__ == "__main__":
    main(sys.argv[1])
