from pathlib import Path
import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
validation = Path("C:/Users/NSDAA/.codex/worktrees/p6-native-validation/CRYPTO")
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
manifest = json.loads((root / ".cache/p6-census1/manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == "e96f12edad0b475d2f15c7af0a1c8cb7c4244931" and manifest["file_count"] == 2029
assert manifest["archive_sha256"] == "4cd7ca68f926080abedcec4fdea80ca0373aee4b7a7fe076fb75baa43b7b7c35"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
ready_path = base / "native-census-diagnostic-source/READY.json"
assert sha(ready_path) == "dd107c9597eb53c0ff54772dc01532c4bf6cea68bc8f586ebdc5ce117d0551d7"
ready = json.loads(ready_path.read_text(encoding="utf-8"))
def identity():
    assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=validation, text=True).strip() == manifest["head"]
    assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=validation, text=True).strip()
    assert all(sha(validation / name) == pin for name, pin in manifest["files"].items())
identity()
tool = root / ".cache/p6-full-closure/frozen_native.py"
assert sha(tool) == "367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b"
fn = next(n for n in ast.parse(tool.read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef) and n.name == "preflight")
scope = {"ast": ast, "re": re}
exec(compile(ast.Module(body=[fn], type_ignores=[]), "<pure-diagnostic-selector>", "exec"), scope)
scope["preflight"](validation, [ready["selector"]])
out = base / "native-census-diagnostic-source/native-arm1-dispatch2"
out.mkdir(exist_ok=False)
log_path, result_path = out / "raw.log", out / "result.json"
label = "P6-CENSUS-DIAG1-e96f-D2"
command = [sys.executable, "-I", "-B", "-X", "utf8", str(validation / "scripts/linux_gate.py"), "router-pytest", "--leg", "B", "--label", label, "--", ready["selector"]]
result = {"state": "RUNNING_DIAGNOSTIC_ONLY", "qualified": False, "source": {k:v for k,v in manifest.items() if k != "files"}, "command": command, "source_before_held": True, "phase_ready": False}
result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"state": "RUNNING_DIAGNOSTIC_ONLY", "selector": ready["selector"], "source": manifest["head"]}), flush=True)
with log_path.open("wb") as stream:
    completed = subprocess.run(command, cwd=validation, stdout=stream, stderr=subprocess.STDOUT, check=False)
try:
    identity()
    result["source_after_held"] = True
except BaseException:
    result["source_after_held"] = False
result.update(exit=completed.returncode, log_sha256=sha(log_path))
reports = sorted((validation / ".cache/linux-gate" / label).glob("run-*/summary.json"))
if reports:
    shutil.copytree(reports[-1].parent, out / "official-reports")
    result["summary"] = json.loads((out / "official-reports/summary.json").read_text(encoding="utf-8"))
raw = log_path.read_text(encoding="utf-8")
observations = []
for line in raw.splitlines():
    if line.startswith("{"):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if type(row) is dict and row.get("status") == "NATIVE_OWN_CENSUS_DIAGNOSTIC":
            observations.append(row)
result.update(state="DIAGNOSTIC_OBSERVATIONS_ONLY" if observations else "DIAGNOSTIC_INFRA_OR_UNQUALIFIED", qualified=False, observations=observations, no_native_phase_acceptance=True, actual_summary_metadata_unmodified=True)
result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({key: result.get(key) for key in ("state", "exit", "source_after_held", "log_sha256", "observations")}), flush=True)
print(raw[-4000:], flush=True)
raise SystemExit(1)
