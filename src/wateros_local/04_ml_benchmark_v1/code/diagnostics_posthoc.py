#!/usr/bin/env python3
"""Post-hoc methodological diagnostics for the WATER OS ETc benchmark (2026-11-24 revision).

Why this file exists: the frozen protocol's 7-date moving-block bootstrap uses
non-circular starts + truncation, which weights interior dates more than edge
dates. That weighting does not match the uniform date-macro estimator reported
as the headline metric, so the protocol intervals are retained as *exploratory*
outputs only (no nominal 95% claim for the uniform estimator). This script adds
estimator-matched diagnostics, all labeled POST-HOC METHODOLOGICAL DIAGNOSTICS
(no model tuning, no re-selection, test block untouched for selection):

1. Uniform-weight circular block bootstrap (block=7, 1000 reps, seed 20261124)
   for model-minus-persistence macro-day MAE difference, both crops.
2. Wheat constant-level diagnostic (Claude review request): is the wheat
   result "near-constant output at a favorable level"? Constant baseline =
   model's own mean test prediction; prediction spread; day-over-day change
   correlation between model and actual.
3. Rice 0.310 vs 0.345 reconciliation: field-level vs daily-means day-to-day
   change on the same within-test pairs, within-date spread, and the
   validation->test boundary-day contribution.
"""
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "results"
WEATHER = ["origin_temperature_c", "origin_tmax_c", "origin_tmin_c", "origin_humidity_pct",
           "origin_rainfall_mm", "origin_wind_speed_m_s", "origin_solar_radiation_mj_m2_day"]

diag = {"label": "post-hoc methodological diagnostics (2026-11-24); no tuning, no re-selection",
        "seed": 20261124, "n_boot": 1000, "block": 7, "circular": True}

# --- 1. uniform-weight circular block bootstrap on the paired daily diff ---
diag["uniform_bootstrap"] = {}
for crop in ["wheat", "rice"]:
    d = pd.read_csv(OUT / f"{crop}_test_per_day.csv")
    diff = (d["MAE_model"] - d["MAE_pred_persistence"]).to_numpy()
    n = len(diff)
    rng = np.random.default_rng(20261124)
    reps = []
    for _ in range(1000):
        w = np.zeros(n)
        for _s in range(int(np.ceil(n / 7))):
            s = rng.integers(0, n)
            for j in range(7):
                w[(s + j) % n] += 1
        reps.append(float((diff * w).sum() / w.sum()))
    lo, hi = np.percentile(reps, [2.5, 97.5])
    diag["uniform_bootstrap"][crop] = {
        "observed_uniform_diff": float(diff.mean()),
        "replicate_median": float(np.median(reps)),
        "p2_5": float(lo), "p97_5": float(hi),
        "note": "uniform date weights match the headline estimator; still exploratory "
                "(few dependent dates), not a definitive significance claim"}

# --- 2. wheat constant-level diagnostic ---
df = pd.read_parquet(OUT / "cache_wheat.parquet")
te = df[df["split_code"] == 2]
fw = WEATHER + ["origin_age", "latitude", "longitude"]
m = lgb.Booster(model_file=str(OUT / "wheat_model.txt"))
p = m.predict(te[fw].to_numpy(np.float32))
y = te["target_reference_etc_mm_day"].to_numpy()
const = float(p.mean())
dm = pd.DataFrame({"d": te["target_day"].to_numpy(),
                   "e_m": np.abs(p - y), "e_c": np.abs(const - y)}).groupby("d").mean()
pm = pd.Series(p).groupby(te["target_day"].to_numpy()).mean()
ym = pd.Series(y).groupby(te["target_day"].to_numpy()).mean()
diag["wheat_constant_level"] = {
    "model_macro_MAE": float(dm["e_m"].mean()),
    "constant_mean_pred_value": const,
    "constant_macro_MAE": float(dm["e_c"].mean()),
    "test_pred_std": float(p.std()),
    "actual_day_to_day_change_std": float(np.diff(ym).std()),
    "pred_day_to_day_change_std": float(np.diff(pm).std()),
    "day_over_day_change_correlation": float(np.corrcoef(np.diff(pm), np.diff(ym))[0, 1]),
    "interpretation": "near-constant output at a favorable level: the model does not track "
                      "day-to-day dynamics (change correlation negative); its small edge over "
                      "its own constant mean does not establish tracking skill"}

# --- 3. rice 0.310 vs 0.345 same-pair reconciliation ---
r = pd.read_parquet(OUT / "cache_rice.parquet")
rt = r[r["split_code"] == 2].sort_values(["field_idx", "origin_day"])
chg = rt.groupby("field_idx", sort=False)["target_reference_etc_mm_day"].diff()
within = float(chg.abs().mean())
dm2 = rt.groupby("target_day")["target_reference_etc_mm_day"].mean()
spread = rt.assign(c=chg).groupby("target_day")["c"].std()
measured = 0.3453  # frozen protocol persistence macro MAE (includes boundary day)
n_days = int(rt["target_day"].nunique())
boundary_err = measured * n_days - within * (n_days - 1)
diag["rice_persistence_reconciliation"] = {
    "within_test_field_level_mean_abs_change": within,
    "within_test_daily_means_mean_abs_change": float(dm2.diff().abs().mean()),
    "within_date_spread_of_change_mean": float(spread.mean()),
    "within_date_spread_of_change_max": float(spread.max()),
    "measured_persistence_macro_MAE": measured,
    "boundary_day_implied_error": float(boundary_err),
    "interpretation": "within-test field-level and daily-means changes are identical "
                      "(within-date spread ~0.0001, negligible); the 0.310 -> 0.345 gap is "
                      "the single validation->test boundary day (~1.08 mm error), not field spread"}

with open(OUT / "diagnostics_posthoc.json", "w") as f:
    json.dump(diag, f, indent=2)
print(json.dumps(diag, indent=2))
