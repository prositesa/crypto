"""Existing source-only static recipe, separately against each declared file base."""

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

PACKET = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-native-original-horizon-20261126/remaining-first-fault-r1")
VENV = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts")
OUT = PACKET / "static02"
OUT.mkdir()
baseline = json.loads((PACKET / "baseline.json").read_text(encoding="utf8"))
prior = json.loads((PACKET / "static01/report.json").read_text(encoding="utf8"))
prior_rows = {row["path"]: row for row in prior["files"]}
report = {"source_only": True, "product_runtime_executed": False, "files": []}
for row in baseline["files"]:
    base, name = Path(row["base_path"]), row["path"]
    candidate = PACKET / "candidate" / name
    raw = candidate.read_bytes()
    ast.parse(raw, filename=name)
    result = {"path": name, "base_path": str(base), "ast": True}
    if row["base_label"] == "observer":
        previous = prior_rows[name]
        assert hashlib.sha256(raw).hexdigest() == previous["candidate_sha256"]
        assert previous["format_exit"] == previous["check_exit"] == previous["mypy_exit"] == 0
        result.update(previous)
        result["reused_green_from"] = "static01/report.json; exact unchanged observer bytes and base"
        result["actual_base_file_unchanged"] = hashlib.sha256((base / name).read_bytes()).hexdigest() == row["before_sha256"]
        report["files"].append(result)
        print("observer GREEN reused", flush=True)
        continue
    for command in ("format", "check"):
        args = [str(VENV / "ruff.exe"), command, "--no-cache", "--stdin-filename", str(base / name), "-"]
        run = subprocess.run(args, input=raw, cwd=base, capture_output=True, timeout=60, check=False)
        label = OUT / (row["base_label"] + "." + command)
        label.with_suffix(label.suffix + ".stdout").write_bytes(run.stdout)
        label.with_suffix(label.suffix + ".stderr").write_bytes(run.stderr)
        result[command + "_exit"] = run.returncode
        if command == "format" and run.returncode == 0:
            assert ast.dump(ast.parse(raw)) == ast.dump(ast.parse(run.stdout))
            candidate.write_bytes(run.stdout)
            raw = run.stdout
        print(row["base_label"], command, run.returncode, flush=True)
        if run.returncode:
            print(run.stdout.decode("utf8", "replace"), run.stderr.decode("utf8", "replace"), flush=True)
    args = [str(VENV / "python.exe"), "-m", "mypy", "--strict", "--show-traceback", "--no-incremental", "--cache-dir", os.devnull, "--shadow-file", name, str(candidate), name]
    run = subprocess.run(args, cwd=base, capture_output=True, timeout=240, check=False)
    (OUT / (row["base_label"] + ".mypy.stdout")).write_bytes(run.stdout)
    (OUT / (row["base_label"] + ".mypy.stderr")).write_bytes(run.stderr)
    result["mypy_exit"] = run.returncode
    result["mypy_args"] = args
    result["candidate_sha256"] = hashlib.sha256(raw).hexdigest()
    result["actual_base_file_unchanged"] = hashlib.sha256((base / name).read_bytes()).hexdigest() == row["before_sha256"]
    report["files"].append(result)
    print(row["base_label"], "mypy", run.returncode, run.stdout.decode("utf8", "replace"), run.stderr.decode("utf8", "replace"), flush=True)
(OUT / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
raise SystemExit(next((row[k] for row in report["files"] for k in ("format_exit", "check_exit", "mypy_exit") if row[k]), 0))
