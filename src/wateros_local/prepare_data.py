"""Step 0. The zip ships each big data file once to stay small. This restores the copies other folders expect
and regenerates the wheat/rice next-day parquet files from the model-start data (deterministic, uses 02_ml_readiness_v1/code/build.py).
Safe to re-run.
Usage: python prepare_data.py          (copies only, seconds; needed for the evaluator checks)
       python prepare_data.py tables   (also builds the next-day wheat/rice tables, ~1 min; needed only for the ML benchmark)"""
import shutil, subprocess, sys, pathlib
R = pathlib.Path(__file__).resolve().parent
src = R / "01_model_start_v1" / "data"
for name in ["model_start_v1_summer.parquet", "model_start_v1_winter.parquet"]:
    for dst in [R / "02_ml_readiness_v1" / "source", R / "03_daily_evaluator_v5" / "baseline_v4" / "base"]:
        dst.mkdir(parents=True, exist_ok=True)
        if not (dst / name).exists():
            shutil.copy2(src / name, dst / name); print("copied", name, "->", dst.relative_to(R))
d = R / "03_daily_evaluator_v5" / "baseline_v4" / "base" / "source_fields.parquet"
if not d.exists():
    shutil.copy2(src / "source_fields.parquet", d); print("copied source_fields.parquet")
rd = R / "02_ml_readiness_v1" / "data"
if "tables" in sys.argv and not all((rd / f"{c}_next_day_reference.parquet").exists() for c in ["wheat", "rice"]):
    print("building next-day parquet files (about 1 minute)...")
    subprocess.run([sys.executable, "code/build.py"], cwd=R / "02_ml_readiness_v1", check=True)
print("data ready")
