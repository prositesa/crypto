"""Measure the same strict targets without cache variants to classify dependency."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-theme-01a20b61/proposal-v2"
OUT = ROOT / "baseline-static"
OUT.mkdir(exist_ok=False)
paths = ["src/trader_dash/assets.py", "src/trader_dash/app.py", "tests/unit/dash/test_http_static.py"]
source_before = {name: (REPO / name).read_bytes() for name in paths}
environment = dict(os.environ)
environment["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
argv = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *paths]
run = subprocess.run(argv, cwd=REPO, env=environment, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
shadow = (ROOT / "static/mypy.stdout.txt").read_bytes()
before_errors = [line.strip() for line in run.stdout.decode("utf-8", errors="replace").splitlines() if ": error:" in line]
after_errors = [line.strip() for line in shadow.decode("utf-8", errors="replace").splitlines() if ": error:" in line]
expected_fragment = 'src\\trader\\sys\\service\\server.py:484: error: Argument 3 to "_public_request"'
matched = len(before_errors) == len(after_errors) == 1 and before_errors == after_errors and expected_fragment in before_errors[0]
for name, raw in source_before.items():
    if (REPO / name).read_bytes() != raw:
        raise RuntimeError("Actual source moved during baseline static comparison")
proof = {"status": "STRICT_MYPY_RED1_IDENTICAL_IN_BASELINE_AND_CACHE_VARIANT" if matched else "DEPENDENCY_COMPARISON_UNPROVEN", "base": "5284c8f038ff469b2bb88ed15a385cbc4ca0495d", "baseline_exit": run.returncode, "variant_exit": 1, "same_targets": paths, "same_strict_configuration_and_environment": True, "intentional_differences": ["variant uses three exact prepared shadow files", "each run uses its own fresh empty metadata cache"], "baseline_errors": before_errors, "variant_errors": after_errors, "same_exact_error": matched, "source_before": {name: hashlib.sha256(raw).hexdigest() for name, raw in source_before.items()}, "interpretation": "Unjoined Core public dispatcher still accepts only three request families in its annotation, while the current shared wire includes five. Source public2 adoption is pending; no CSS/type regression or accepted full static graph is inferred.", "runtime_runs": 0, "windows_product_tests": False, "no_source_or_gate_waiver": True}
(ROOT / "BASELINE-STATIC.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
if not matched:
    raise RuntimeError("Keep any different/new baseline error unresolved")
