#!/usr/bin/env python3
"""Charts for the WATER OS ETc benchmark results (from results/*.csv + report.json)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "outputs" / "results"
CH = Path(__file__).resolve().parents[1] / "outputs" / "charts"
CH.mkdir(parents=True, exist_ok=True)

rep = json.load(open(OUT / "report.json"))

CROP_LABEL = {"wheat": "Wheat", "rice": "Rice"}

for crop in ["wheat", "rice"]:
    cp = rep["crops"][crop]
    test = pd.read_csv(OUT / f"{crop}_test_per_day.csv", parse_dates=["target_date"])
    val = pd.read_csv(OUT / f"{crop}_validation_per_day.csv", parse_dates=["target_date"])

    # 1. per-date test MAE: model vs baselines
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(test["target_date"], test["MAE_pred_persistence"], label="Persistence (tomorrow = today)",
            color="#888", lw=1.8)
    ax.plot(test["target_date"], test["MAE_pred_trailing7"], label="Trailing 7-day mean",
            color="#c9a227", lw=1.4)
    ax.plot(test["target_date"], test["MAE_pred_stage"], label="Stage mean (train-only)",
            color="#b0b0d0", lw=1.2, ls="--")
    ax.plot(test["target_date"], test["MAE_model"], label="LightGBM (selected)", color="#c0392b", lw=2.2)
    ax.set_title(f"{CROP_LABEL[crop]} - daily forecast error on frozen test days (mm/day, lower is better)")
    ax.set_xlabel("Forecast target day")
    ax.set_ylabel("Mean absolute error across fields (mm/day)")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(CH / f"{crop}_test_daily_mae.png", dpi=150)
    plt.close(fig)

    # 2. predicted vs actual daily mean
    fig, ax = plt.subplots(figsize=(6, 5.5))
    ax.scatter(test["target_mean"], test["pred_mean"], s=42, color="#2c7fb8", alpha=0.85)
    lo = min(test["target_mean"].min(), test["pred_mean"].min()) * 0.97
    hi = max(test["target_mean"].max(), test["pred_mean"].max()) * 1.03
    ax.plot([lo, hi], [lo, hi], color="#888", ls="--", lw=1, label="Perfect forecast")
    ax.set_xlabel("Actual reference ETc (mm/day)")
    ax.set_ylabel("Model forecast (mm/day)")
    ax.set_title(f"{CROP_LABEL[crop]} - forecast vs actual, frozen test days")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(CH / f"{crop}_test_pred_vs_actual.png", dpi=150)
    plt.close(fig)

    # 3. validation + test daily MAE (model vs persistence) across time
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(val["target_date"], val["MAE_persistence"], color="#888", lw=1.5,
            label="Persistence")
    ax.plot(val["target_date"], val["MAE_model"], color="#2c7fb8", lw=1.8,
            label="LightGBM - validation (used for tuning)")
    ax.plot(test["target_date"], test["MAE_model"], color="#c0392b", lw=2.0,
            label="LightGBM - frozen test")
    ax.set_title(f"{CROP_LABEL[crop]} - daily error: validation then frozen test")
    ax.set_xlabel("Forecast target day")
    ax.set_ylabel("Mean absolute error (mm/day)")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(CH / f"{crop}_val_test_daily_mae.png", dpi=150)
    plt.close(fig)

    # 4. summary bars with bootstrap CI (test)
    names = ["Persistence", "Trailing 7-day mean", "Stage mean", "LightGBM"]
    keys = ["pred_persistence", "pred_trailing7", "pred_stage", "model"]
    maes = [cp["test"][k]["macro_day_MAE"] for k in keys]
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    colors = ["#888", "#c9a227", "#b0b0d0", "#c0392b"]
    bars = ax.bar(names, maes, color=colors)
    ci = cp["test_bootstrap"]["model_vs_pred_persistence"]
    ax.errorbar([3], [maes[3]],
                yerr=[[maes[3] - ci["model_MAE"]["p2.5"]],
                      [ci["model_MAE"]["p97.5"] - maes[3]]],
                fmt="none", ecolor="black", capsize=6, lw=1.5,
                label="Block-bootstrap interval (protocol output, exploratory diagnostic)")
    for b, v in zip(bars, maes):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.01, f"{v:.3f}",
                ha="center", fontsize=10)
    ax.set_ylabel("macro daily MAE (mm/day)")
    ax.set_title(f"{CROP_LABEL[crop]} - frozen test: model vs baselines")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), framealpha=0.95)
    ax.grid(alpha=0.25, axis="y")
    fig.tight_layout()
    fig.savefig(CH / f"{crop}_test_summary.png", dpi=150)
    plt.close(fig)

print("charts done")
