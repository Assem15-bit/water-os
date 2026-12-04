"""Run the main WATER OS pipelines in order. Usage: python run_all.py [quick|full|benchmark]
quick = checks + rolling evaluation. full = also rebuilds next-day tables, benchmark unit tests, cache. benchmark = retrain the ML benchmark (untested, needs lots of RAM).
Re-runs write ONLY to 04_ml_benchmark_v1/outputs and 05_rolling_eval_v1/outputs. The delivered results stay untouched in each reference/ folder.
"""
import subprocess, sys, pathlib
R = pathlib.Path(__file__).resolve().parent
py = sys.executable
def run(cmd, cwd):
    print("\n>>>", " ".join(cmd), "   in", cwd.name, flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)
run([py, "prepare_data.py"], R)
mode = sys.argv[1] if len(sys.argv) > 1 else "quick"
ev = R / "03_daily_evaluator_v5"
run([py, "-m", "unittest", "discover", "-v"], ev)
run([py, "-m", "tests.check_first_day_identity"], ev)
run([py, "verify.py"], ev)
ro = R / "05_rolling_eval_v1"
for s in ["rolling_eval.py", "charts.py"]:
    run([py, s], ro)
if mode == "full":
    run([py, "prepare_data.py", "tables"], R)
    run([py, "agg.py"], ro)  # optional: rebuild daily tables from regenerated data -> outputs/regenerated_daily_*.csv
    b = R / "04_ml_benchmark_v1"
    run([py, "code/test_benchmark.py"], b)
    run([py, "code/prep_cache.py", "wheat"], b)
    run([py, "code/prep_cache.py", "rice"], b)
if mode == "benchmark":
    # Retrains the ML benchmark (4.9M rows). NOT verified by the packager: it was killed for memory on a 2 GB machine. Use 8 GB+ RAM.
    b = R / "04_ml_benchmark_v1"
    run([py, "prepare_data.py", "tables"], R)
    run([py, "code/prep_cache.py", "wheat"], b)
    run([py, "code/prep_cache.py", "rice"], b)
    run([py, "code/benchmark.py"], b)
    run([py, "code/charts.py"], b)
print("\nDONE")
