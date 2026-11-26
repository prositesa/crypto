"""Source-only AST, format, Ruff and strict shadow Mypy for the owned candidate."""

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
PACKET = ROOT / ".cache/p5-native-original-horizon-20261126/product-r1"
VENV = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts")
baseline = json.loads((PACKET / "baseline.json").read_text(encoding="utf8"))
prior_static = json.loads((ROOT / ".cache/p5-native-original-horizon-20261126/product/static/report.json").read_text(encoding="utf8"))
prior_rows = {row["path"]: row for row in prior_static["files"]}
report = {"source_only": True, "product_runtime_executed": False, "files": []}
for row in baseline["files"]:
    name = row["path"]
    candidate = PACKET / "candidate" / name
    raw = candidate.read_bytes()
    ast.parse(raw, filename=name)
    result = {"path": name, "ast": True}
    if name.startswith("src/"):
        previous = prior_rows[name]
        assert hashlib.sha256(raw).hexdigest() == previous["candidate_sha256"]
        assert previous["format_exit"] == previous["check_exit"] == 0
        result.update(previous)
        result["reused_green_from"] = "product/static/report.json; exact unchanged bytes"
        result["tracked_source_unchanged"] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == row["before_sha256"]
        assert result["tracked_source_unchanged"]
        report["files"].append(result)
        print(name, "unchanged format/lint GREEN reused", flush=True)
        continue
    for command in ("format", "check"):
        args = [str(VENV / "ruff.exe"), command, "--no-cache", "--stdin-filename", str(ROOT / name), "-"]
        run = subprocess.run(args, input=raw, cwd=ROOT, capture_output=True, timeout=60, check=False)
        log = PACKET / "static" / (name.replace("/", "_") + "." + command)
        log.parent.mkdir(parents=True, exist_ok=True)
        log.with_suffix(log.suffix + ".stdout").write_bytes(run.stdout)
        log.with_suffix(log.suffix + ".stderr").write_bytes(run.stderr)
        result[command + "_exit"] = run.returncode
        print(name, command, run.returncode, flush=True)
        if command == "format" and run.returncode == 0:
            assert ast.dump(ast.parse(raw)) == ast.dump(ast.parse(run.stdout))
            candidate.write_bytes(run.stdout)
            raw = run.stdout
        if run.returncode:
            print(run.stdout.decode("utf8", "replace"), run.stderr.decode("utf8", "replace"), flush=True)
    result["candidate_sha256"] = hashlib.sha256(raw).hexdigest()
    result["tracked_source_unchanged"] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == row["before_sha256"]
    report["files"].append(result)
args = [str(VENV / "python.exe"), "-m", "mypy", "--strict", "--show-traceback", "--no-incremental", "--cache-dir", os.devnull]
for row in baseline["files"]:
    args += ["--shadow-file", row["path"], str(PACKET / "candidate" / row["path"])]
args += [row["path"] for row in baseline["files"]]
run = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=240, check=False)
(PACKET / "static/mypy.stdout").write_bytes(run.stdout)
(PACKET / "static/mypy.stderr").write_bytes(run.stderr)
report["mypy_exit"] = run.returncode
report["mypy_args"] = args
print("mypy", run.returncode, run.stdout.decode("utf8", "replace"), run.stderr.decode("utf8", "replace"), flush=True)
(PACKET / "static/report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
raise SystemExit(run.returncode or next((item[command + "_exit"] for item in report["files"] for command in ("format", "check") if item[command + "_exit"]), 0))
