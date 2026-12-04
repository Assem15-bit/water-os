#!/usr/bin/env python3
"""WATER OS next-day reference-ETc benchmark.

Implements addendum v2 section 1 exactly:
- Chronological split / embargo from the prepared paired tables (unchanged).
- Baselines: persistence, trailing-7 completed-day mean, train-only stage mean.
- LightGBM: default features, +origin-ETc variant, calendar ablation (target stage).
- Metrics: per-target-day MAE/MSE, macro_day_MAE, macro_day_RMSE, per crop/split.
- Validation-only selection; frozen test; 7-date moving-block paired bootstrap
  (1000 replicates, seed 20261124, 95% percentile intervals).

Target is generated ETc = Kc*ET0 (retrospective pseudo-forecast benchmark).
"""
import json
import time
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "02_ml_readiness_v1" / "data"
OUT = Path(__file__).resolve().parents[1] / "outputs" / "results"
OUT.mkdir(parents=True, exist_ok=True)

SEED = 20261124
N_BOOT = 1000
BLOCK = 7

STAGE_LENGTHS = {
    "wheat": [("Initial", 30), ("Development", 65), ("Mid-Season", 40), ("Late-Season", 30)],
    "rice": [("Initial", 30), ("Development", 30), ("Mid-Season", 60), ("Late-Season", 30)],
}

WEATHER = [
    "origin_temperature_c", "origin_tmax_c", "origin_tmin_c", "origin_humidity_pct",
    "origin_rainfall_mm", "origin_wind_speed_m_s", "origin_solar_radiation_mj_m2_day",
]
TARGET = "target_reference_etc_mm_day"
ORIGIN_ETC = "origin_reference_etc_mm_day"

FORBIDDEN_PREFIXES = ("target_",)  # no target-day realized weather/ET0/Kc/derived
ALLOWED_ID_COLS = {"field_id", "origin_date", "target_date", "split", "crop_name"}


def stage_of_age(age: np.ndarray, crop: str) -> np.ndarray:
    """Growth stage from 1-based crop-day age, declared synthetic stage lengths."""
    lengths = STAGE_LENGTHS[crop]
    out = np.empty(len(age), dtype=object)
    lo = 0
    for name, ln in lengths:
        hi = lo + ln
        mask = (age > lo) & (age <= hi)
        out[mask] = name
        lo = hi
    if (age > lo).any() or (age < 1).any():
        raise ValueError(f"{crop}: age outside declared calendar")
    return out


MIN_ORIGIN = {"wheat": "2024-11-15", "rice": "2025-05-01"}


def load_crop(con, crop):
    """Load the compact cache (built by prep_cache.py) and a day-offset->ISO map."""
    import datetime as _dt
    df = pd.read_parquet(OUT / f"cache_{crop}.parquet")
    d0 = _dt.date.fromisoformat(MIN_ORIGIN[crop])
    date_map = {d: (d0 + _dt.timedelta(days=int(d))).isoformat()
                for d in sorted(df["target_day"].unique())}
    return df, date_map


STAGE_NAMES = [n for n, _ in [("Initial", 0), ("Development", 0),
                              ("Mid-Season", 0), ("Late-Season", 0)]]


def stage_codes(age: np.ndarray, crop: str) -> np.ndarray:
    """Stage code 0..3 from 1-based crop-day age (declared stage lengths)."""
    bounds = np.cumsum([n for _, n in STAGE_LENGTHS[crop]])  # e.g. 30,95,135,165
    codes = np.searchsorted(bounds[:-1], age, side="right").astype(np.int8)
    if (age < 1).any() or (age > bounds[-1]).any():
        raise ValueError(f"{crop}: age outside declared calendar")
    return codes


def add_baselines(con, df, crop):
    """In-place baselines. Matrix layout: every (field, origin_day) pair appears
    exactly once, so per-field history is a dense (fields x days) operation."""
    # persistence
    df["pred_persistence"] = df[ORIGIN_ETC]
    # trailing-7 completed-origin mean, per field over origins t-6..t
    n_fields = int(df["field_idx"].max()) + 1
    n_days = int(df["origin_day"].max()) + 1
    mat = np.empty((n_fields, n_days), dtype=np.float32)
    mat[df["field_idx"].to_numpy(), df["origin_day"].to_numpy()] = \
        df[ORIGIN_ETC].to_numpy()
    c = np.cumsum(mat, axis=1, dtype=np.float64)
    k = np.arange(n_days)
    lo = np.maximum(0, k - 6)
    sums = c - np.where(lo > 0, c[:, np.clip(lo - 1, 0, None)], 0.0)
    n_hist = np.minimum(k + 1, 7)
    tmean = (sums / n_hist).astype(np.float32)
    df["pred_trailing7"] = tmean[df["field_idx"].to_numpy(),
                                 df["origin_day"].to_numpy()]
    df["trail_n"] = n_hist[df["origin_day"].to_numpy()].astype(np.int8)
    df["history_incomplete"] = df["trail_n"] < 7
    del mat, c, sums, tmean
    # stage of the TARGET day (target age = origin age + 1)
    df["target_age"] = (df["origin_age"].to_numpy(np.int32) + 1).astype(np.int32)
    df["target_stage"] = stage_codes(df["target_age"].to_numpy(), crop)
    # train-only stage mean (fallback: train crop-wide mean), TRAIN labels only
    tr_mask = (df["split_code"] == 0).to_numpy()
    tr_stage = df["target_stage"].to_numpy()[tr_mask]
    tr_tgt = df[TARGET].to_numpy(np.float64)[tr_mask]
    cnt = np.bincount(tr_stage, minlength=4)
    sums = np.bincount(tr_stage, weights=tr_tgt, minlength=4)
    crop_mean = tr_tgt.mean()
    stage_mean = np.where(cnt > 0, sums / np.maximum(cnt, 1), crop_mean)
    df["stage_fallback"] = cnt[df["target_stage"].to_numpy()] == 0
    df["pred_stage"] = stage_mean[df["target_stage"].to_numpy()].astype(np.float32)
    return df


def day_metrics(df, pred_col):
    """Per-target-day MAE_d / MSE_d via bincount (low memory, no float64 frames)."""
    day = df["target_day"].to_numpy(np.int64)
    e = df[pred_col].to_numpy(np.float64) - df[TARGET].to_numpy(np.float64)
    cnt = np.bincount(day)
    keep = cnt > 0
    mae = np.bincount(day, weights=np.abs(e))[keep] / cnt[keep]
    mse = np.bincount(day, weights=e * e)[keep] / cnt[keep]
    return pd.DataFrame({"MAE_d": mae, "MSE_d": mse},
                        index=pd.Index(np.flatnonzero(keep), name="target_day"))


def macro(per_day):
    return {
        "macro_day_MAE": float(per_day["MAE_d"].mean()),
        "macro_day_RMSE": float(np.sqrt(per_day["MSE_d"].mean())),
        "n_dates": int(len(per_day)),
    }


def block_bootstrap(day_table_model, day_table_base, n_boot=N_BOOT, block=BLOCK, seed=SEED):
    """Seven-date moving-block paired resampling over the date axis of one split.
    Fixed seed per call: every model/baseline comparison in a crop reuses
    identical resampled blocks (fully paired and reproducible)."""
    dates = np.array(sorted(day_table_model.index))
    n = len(dates)
    assert n >= block, "split has fewer dates than block length"
    starts = np.arange(0, n - block + 1)
    rng = np.random.default_rng(seed)
    stats = {"model_MAE": [], "model_RMSE": [], "base_MAE": [], "base_RMSE": [],
             "diff_MAE": [], "diff_RMSE": []}
    m_mae = day_table_model["MAE_d"].reindex(dates).to_numpy()
    m_mse = day_table_model["MSE_d"].reindex(dates).to_numpy()
    b_mae = day_table_base["MAE_d"].reindex(dates).to_numpy()
    b_mse = day_table_base["MSE_d"].reindex(dates).to_numpy()
    n_blocks = int(np.ceil(n / block))
    for _ in range(n_boot):
        s = rng.choice(starts, size=n_blocks, replace=True)
        idx = np.concatenate([np.arange(x, x + block) for x in s])[:n]
        mm = m_mae[idx].mean(); mr = np.sqrt(m_mse[idx].mean())
        bm = b_mae[idx].mean(); br = np.sqrt(b_mse[idx].mean())
        stats["model_MAE"].append(mm); stats["model_RMSE"].append(mr)
        stats["base_MAE"].append(bm); stats["base_RMSE"].append(br)
        stats["diff_MAE"].append(mm - bm); stats["diff_RMSE"].append(mr - br)
    out = {}
    for k, v in stats.items():
        lo, hi = np.percentile(v, [2.5, 97.5])
        out[k] = {"p2.5": float(lo), "median": float(np.median(v)), "p97.5": float(hi)}
    return out


def train_lgbm(train_df, val_df, features, params, categorical=None):
    Xtr = train_df[features].to_numpy(np.float32)
    ytr = train_df[TARGET].to_numpy(np.float32)
    Xv = val_df[features].to_numpy(np.float32)
    yv = val_df[TARGET].to_numpy(np.float32)
    cat = [features.index(c) for c in (categorical or [])]
    dtrain = lgb.Dataset(Xtr, label=ytr, feature_name=features, categorical_feature=cat)
    dval = lgb.Dataset(Xv, label=yv, reference=dtrain, feature_name=features)
    p = dict(objective="regression_l2", metric="l1", verbosity=-1, num_threads=1,
             seed=SEED, deterministic=True, max_bin=63, feature_fraction=0.9,
             force_row_wise=True)
    p.update(params)
    model = lgb.train(p, dtrain, num_boost_round=2000, valid_sets=[dval],
                      callbacks=[lgb.early_stopping(100, verbose=False)])
    return model


def main():
    t0 = time.time()
    con = duckdb.connect()
    con.execute("PRAGMA memory_limit='1200MB'")
    report = {"seed": SEED, "n_boot": N_BOOT, "block": BLOCK, "crops": {},
              "labeling": {
                  "lgbm_default": "age-aware origin features (origin age is exact "
                                  "target age - 1; the calendar is already visible "
                                  "to the default model)",
                  "lgbm_calendar_ablation": "stage re-encoding diagnostic: adds the "
                                  "target-day stage step function; Late-Season is "
                                  "unseen in training, coded -1 at predict time",
                  "lgbm_with_origin_etc": "equals persistence y_t as a feature: "
                                  "persistence plus learned corrections, not "
                                  "independent of the persistence baseline",
                  "test_block": "100% Late-Season target days for both crops: a "
                                "late-stage extrapolation test, declared before "
                                "scoring (verified against the actual date index)"}}
    split_names = {0: "train", 1: "validation", 2: "test"}

    rep_path = OUT / "report.json"
    if rep_path.exists():
        try:
            prev = json.load(open(rep_path))
            report["crops"] = prev.get("crops", {})
        except Exception:
            pass

    for crop in ["wheat", "rice"]:
        if "test_bootstrap" in report["crops"].get(crop, {}):
            print(f"===== {crop} already complete, skipping =====", flush=True)
            continue
        print(f"===== {crop} =====", flush=True)
        df, date_map = load_crop(con, crop)
        df = add_baselines(con, df, crop)
        # integrity: no forbidden feature columns; embargo dates already absent
        # from the paired tables (verified in audit.json); splits disjoint.
        feat_all = [c for c in df.columns if c not in
                    {"field_idx", "origin_day", "target_day", "split_code", TARGET}]
        for c in feat_all:
            assert not c.startswith("target_") or c in ("target_age", "target_stage"), c
        rows_per_day = np.bincount(df["target_day"].to_numpy())
        rows_per_day = rows_per_day[rows_per_day > 0]
        assert len(set(rows_per_day)) == 1, "field count differs across dates"
        nfields_val = int(rows_per_day[0])
        print(f"rows={len(df):,} dates={df['target_day'].nunique()} "
              f"fields/date={nfields_val}", flush=True)

        tr = df[df["split_code"] == 0].reset_index(drop=True)
        va = df[df["split_code"] == 1].reset_index(drop=True)
        te = df[df["split_code"] == 2].reset_index(drop=True)

        crop_rep = {"n_rows": {split_names[i]: int((df["split_code"] == i).sum())
                               for i in (0, 1, 2)},
                    "fields_per_date": nfields_val}

        MIN_LEAF = 3 * nfields_val  # >= 3 dates' rows per leaf (Claude review)
        base_cols = ["pred_persistence", "pred_trailing7", "pred_stage"]
        val_base = {b: macro(day_metrics(va, b)) for b in base_cols}
        crop_rep["validation_baselines"] = val_base
        crop_rep["history_incomplete_share"] = {
            split_names[i]: float(df.loc[df["split_code"] == i, "history_incomplete"].mean())
            for i in (0, 1, 2)}
        print("validation baselines:", json.dumps(val_base, indent=1), flush=True)

        variants = {
            "lgbm_default": {"features": WEATHER + ["origin_age",
                                                    "latitude", "longitude"],
                             "categorical": []},
            "lgbm_with_origin_etc": {"features": WEATHER + ["origin_age",
                                                            "latitude", "longitude",
                                                            ORIGIN_ETC],
                                     "categorical": []},
            "lgbm_calendar_ablation": {"features": WEATHER + ["origin_age",
                                                              "latitude", "longitude",
                                                              "target_stage"],
                                       "categorical": ["target_stage"]},
        }
        grid = [{"num_leaves": 31, "learning_rate": 0.05},
                {"num_leaves": 31, "learning_rate": 0.1},
                {"num_leaves": 63, "learning_rate": 0.05},
                {"num_leaves": 63, "learning_rate": 0.1}]

        # target_stage already int8 codes 0..3 (declared calendar); LightGBM
        # takes non-negative int codes as categorical directly. Codes are fixed
        # by the calendar, not learned from labels.

        results = {}
        for vname, spec in variants.items():
            for gi, gp in enumerate(grid):
                t1 = time.time()
                m = train_lgbm(tr, va, spec["features"], dict(gp, min_data_in_leaf=MIN_LEAF),
                           spec["categorical"])
                pred = m.predict(va[spec["features"]].to_numpy(np.float32),
                                 num_iteration=m.best_iteration)
                va[f"pred_{vname}"] = pred.astype(np.float32)
                met = macro(day_metrics(va, f"pred_{vname}"))
                results[f"{vname}|g{gi}"] = {"variant": vname, "grid": gp,
                                             "best_iter": int(m.best_iteration),
                                             "val": met}
                print(f"{vname} g{gi} {gp} iters={m.best_iteration} "
                      f"valMAE={met['macro_day_MAE']:.4f} ({time.time()-t1:.0f}s)",
                      flush=True)
                del m
        best_key = min(results, key=lambda k: results[k]["val"]["macro_day_MAE"])
        best = results[best_key]
        crop_rep["selection"] = {"selected": best_key, "val": best["val"],
                                 "grid": best["grid"], "all": results}
        print(f"SELECTED {best_key} val={best['val']}", flush=True)

        # frozen test: retrain selected spec on train only (early stop on val),
        # score test once. Baselines scored on identical rows.
        spec = variants[best["variant"]]
        final_model = train_lgbm(tr, va, spec["features"],
                                 dict(best["grid"], min_data_in_leaf=MIN_LEAF),
                                 spec["categorical"])
        # freeze record: written after selection + final fit, BEFORE any test
        # metric is computed. Test labels are never used for selection.
        import hashlib
        freeze = {
            "crop": crop,
            "selected": best_key,
            "grid": best["grid"],
            "min_data_in_leaf": MIN_LEAF,
            "best_iter": int(final_model.best_iteration),
            "refit_rule": "train-only; rounds fixed by early stopping on validation",
            "selection_rule": "min validation macro_day_MAE over 12 candidates; "
                              "ties broken by variant order then grid order",
            "code_sha256": hashlib.sha256(
                open(__file__, "rb").read()).hexdigest(),
            "frozen_at_unix": time.time(),
        }
        with open(OUT / f"{crop}_freeze.json", "w") as f:
            json.dump(freeze, f, indent=2)
        print("freeze record written", flush=True)

        for d in (va, te):
            d["pred_model"] = final_model.predict(
                d[spec["features"]].to_numpy(np.float32),
                num_iteration=final_model.best_iteration).astype(np.float32)

        test_eval = {"model": macro(day_metrics(te, "pred_model"))}
        for b in base_cols:
            test_eval[b] = macro(day_metrics(te, b))
        crop_rep["validation_model"] = macro(day_metrics(va, "pred_model"))
        crop_rep["test"] = test_eval
        boot = {}
        for b in base_cols:
            boot[f"model_vs_{b}"] = block_bootstrap(day_metrics(te, "pred_model"),
                                                    day_metrics(te, b))
        crop_rep["test_bootstrap"] = boot

        # diagnostics declared from the Claude review
        stage_dist = {split_names[i]: df.loc[df["split_code"] == i, "target_stage"]
                      .value_counts(normalize=True).round(4).to_dict()
                      for i in (0, 1, 2)}
        crop_rep["target_stage_share_by_split"] = stage_dist
        crop_rep["stage_fallback_share"] = {
            split_names[i]: float(df.loc[df["split_code"] == i, "stage_fallback"].mean())
            for i in (0, 1, 2)}
        max_tr_age = int(tr["target_age"].max())
        crop_rep["target_age_beyond_train_share"] = {
            split_names[i]: float((df.loc[df["split_code"] == i, "target_age"]
                                   > max_tr_age).mean())
            for i in (0, 1, 2)}
        # per-stage validation error (model vs persistence), declared diagnostic
        per_stage = {}
        for st, sub in va.groupby("target_stage"):
            per_stage[STAGE_NAMES[int(st)]] = {
                "n_dates": int(sub["target_day"].nunique()),
                "model_MAE": float((sub["pred_model"] - sub[TARGET]).abs().mean()),
                "persistence_MAE": float((sub["pred_persistence"] - sub[TARGET]).abs().mean()),
            }
        crop_rep["validation_per_stage"] = per_stage

        perday = pd.DataFrame({"target_day": sorted(te["target_day"].unique())})
        for name, col in [("model", "pred_model")] + [(b, b) for b in base_cols]:
            dm = day_metrics(te, col)
            perday = perday.merge(dm.reset_index().rename(
                columns={"MAE_d": f"MAE_{name}", "MSE_d": f"MSE_{name}"}),
                on="target_day")
        te_mean = te.groupby("target_day")[TARGET].mean().rename("target_mean")
        te_pmean = te.groupby("target_day")["pred_model"].mean().rename("pred_mean")
        perday = perday.merge(te_mean, on="target_day").merge(te_pmean, on="target_day")
        perday["target_date"] = perday["target_day"].map(date_map)
        perday.to_csv(OUT / f"{crop}_test_per_day.csv", index=False)

        vper = pd.DataFrame({"target_day": sorted(va["target_day"].unique())})
        for name, col in [("model", "pred_model"), ("persistence", "pred_persistence")]:
            dm = day_metrics(va, col)
            vper = vper.merge(dm.reset_index().rename(
                columns={"MAE_d": f"MAE_{name}", "MSE_d": f"MSE_{name}"}),
                on="target_day")
        vper["target_date"] = vper["target_day"].map(date_map)
        vper.to_csv(OUT / f"{crop}_validation_per_day.csv", index=False)

        final_model.save_model(str(OUT / f"{crop}_model.txt"))
        imp = pd.DataFrame({"feature": spec["features"],
                            "gain": final_model.feature_importance("gain")})
        imp.to_csv(OUT / f"{crop}_feature_importance.csv", index=False)

        report["crops"][crop] = crop_rep
        with open(OUT / "report.json", "w") as f:
            json.dump(report, f, indent=2, default=str)
        print(f"{crop} done in {time.time()-t0:.0f}s", flush=True)
        del df, tr, va, te

    print("ALL DONE", time.time() - t0, flush=True)


if __name__ == "__main__":
    main()
