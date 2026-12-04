#!/usr/bin/env python3
"""Unit checks for the benchmark's metric, stage and baseline logic.

Run: python3 code/test_benchmark.py  (from the benchmark package root's parent)
Uses small synthetic frames; does not touch the real dataset.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark import (STAGE_LENGTHS, block_bootstrap, day_metrics, macro,
                       stage_of_age)


def test_stage_of_age():
    # wheat 30/65/40/30
    ages = np.array([1, 30, 31, 95, 96, 135, 136, 165])
    got = stage_of_age(ages, "wheat")
    exp = ["Initial", "Initial", "Development", "Development",
           "Mid-Season", "Mid-Season", "Late-Season", "Late-Season"]
    assert list(got) == exp, got
    ages_r = np.array([1, 30, 31, 60, 61, 120, 121, 150])
    got_r = stage_of_age(ages_r, "rice")
    exp_r = ["Initial", "Initial", "Development", "Development",
             "Mid-Season", "Mid-Season", "Late-Season", "Late-Season"]
    assert list(got_r) == exp_r, got_r
    total_w = sum(n for _, n in STAGE_LENGTHS["wheat"])
    assert total_w == 165
    try:
        stage_of_age(np.array([166]), "wheat")
        raise AssertionError("should have raised")
    except ValueError:
        pass


def test_day_metrics_and_macro():
    df = pd.DataFrame({
        "target_day": [0, 0, 1, 1],
        "target_reference_etc_mm_day": [1.0, 3.0, 2.0, 4.0],
        "pred": [1.5, 2.5, 2.0, 5.0],
    })
    dm = day_metrics(df, "pred")
    assert np.isclose(dm.loc[0, "MAE_d"], 0.5)
    assert np.isclose(dm.loc[0, "MSE_d"], 0.25)
    assert np.isclose(dm.loc[1, "MAE_d"], 0.5)
    assert np.isclose(dm.loc[1, "MSE_d"], 0.5)
    m = macro(dm)
    assert np.isclose(m["macro_day_MAE"], 0.5)
    # sqrt(mean of MSE) not mean of per-day RMSE
    assert np.isclose(m["macro_day_RMSE"], np.sqrt(0.375))
    assert m["n_dates"] == 2


def test_block_bootstrap_shape_and_seed():
    idx = pd.date_range("2025-01-01", periods=25).astype(str)
    rng = np.random.default_rng(0)
    dm_m = pd.DataFrame({"MAE_d": rng.random(25), "MSE_d": rng.random(25)}, index=idx)
    dm_b = pd.DataFrame({"MAE_d": rng.random(25), "MSE_d": rng.random(25)}, index=idx)
    r1 = block_bootstrap(dm_m, dm_b, n_boot=50, block=7, seed=20261124)
    r2 = block_bootstrap(dm_m, dm_b, n_boot=50, block=7, seed=20261124)
    assert r1 == r2, "same seed must reproduce"
    for k in ["model_MAE", "base_MAE", "diff_MAE"]:
        assert r1[k]["p2.5"] <= r1[k]["median"] <= r1[k]["p97.5"]
    # model with zero error must beat baseline: diff interval fully negative
    dm_z = pd.DataFrame({"MAE_d": np.zeros(25), "MSE_d": np.zeros(25)}, index=idx)
    rz = block_bootstrap(dm_z, dm_b, n_boot=50, block=7, seed=1)
    assert rz["diff_MAE"]["p97.5"] < 0


def test_trailing7_manual():
    # one field, 9 origins, origin ETc = 1..9 -> trailing means known exactly
    n = 9
    df = pd.DataFrame({
        "field_id": ["f1"] * n,
        "origin_date": pd.date_range("2025-01-01", periods=n),
        "origin_reference_etc_mm_day": np.arange(1, n + 1, dtype=np.float32),
    })
    df = df.sort_values(["field_id", "origin_date"]).reset_index(drop=True)
    df["trail_n"] = (df.groupby("field_id", sort=False).cumcount() + 1).clip(upper=7)
    roll = (df.groupby("field_id", sort=False)["origin_reference_etc_mm_day"]
              .rolling(7, min_periods=1).mean().reset_index(level=0, drop=True))
    exp = [1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6]  # last up to 7 values
    assert np.allclose(roll.to_numpy(), exp), roll.to_numpy()
    assert df["trail_n"].tolist() == [1, 2, 3, 4, 5, 6, 7, 7, 7]


if __name__ == "__main__":
    test_stage_of_age()
    test_day_metrics_and_macro()
    test_block_bootstrap_shape_and_seed()
    test_trailing7_manual()
    print("all unit checks passed")
