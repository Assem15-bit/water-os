"""Rerun only bounded correctness checks; no policy/season execution."""
from pathlib import Path
import hashlib
import json
import platform
import subprocess
import sys
import importlib.metadata

R = Path(__file__).resolve().parent
hashes = json.loads((R/'verification/baseline_hashes.json').read_text())
for name, expected in hashes.items():
    actual = hashlib.sha256((R/'baseline_v4'/name).read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit('Baseline modified: '+name)
result = subprocess.run([sys.executable,'-m','unittest','discover','-v'],cwd=R,
                        capture_output=True,text=True)
(R/'verification/unit_tests.txt').write_text(result.stdout+result.stderr)
if result.returncode:
    print(result.stdout+result.stderr)
    raise SystemExit(result.returncode)
result = subprocess.run([sys.executable,'-m','tests.check_first_day_identity'],cwd=R,
                        capture_output=True,text=True)
(R/'verification/first_day_stdout.txt').write_text(result.stdout+result.stderr)
if result.returncode:
    print(result.stdout+result.stderr)
    raise SystemExit(result.returncode)
env = {'python':platform.python_version(), 'platform':platform.platform()}
for name in ['duckdb','pandas','numpy']:
    env[name] = importlib.metadata.version(name)
(R/'verification/environment.json').write_text(json.dumps(env,indent=2))
print('PASS: 37 executable test methods, including 2000 seeded single-day fixtures.')
print('PASS: 6 first-day reference identity checks, covering 12 zone-days only.')
print(f'PASS: {len(hashes)} baseline files match preserved v4 hashes.')
print('No full-season/policy comparison, optimizer, training or AWS execution.')
