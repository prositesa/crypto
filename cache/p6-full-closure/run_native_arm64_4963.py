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
claim_path = base / "CLAIM-native-ARM64-focused-current4963.json"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(claim_path) == "5fdb657787a8111ec470913d9661696fd58a808e63a03e9e60d4c7cd6d88c4bd"
claim = json.loads(claim_path.read_text(encoding="utf-8"))
manifest_path = root / ".cache/p6-clock7/manifest.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
assert manifest["head"] == claim["source"] and manifest["file_count"] == 2028
assert manifest["archive_sha256"] == claim["archive_sha256"]
def identity():
    assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=validation, text=True).strip() == claim["source"]
    assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=validation, text=True).strip()
    assert all(sha(validation / name) == pin for name, pin in manifest["files"].items())
identity()
assert sha(validation / "scripts/linux_gate.py") == "eba8004dc000fe7dad2c42c2d0ccae786370361b761f9f766899cf90a9f32261"
preflight_file = root / ".cache/p6-full-closure/frozen_native.py"
assert sha(preflight_file) == "367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b"
tree = ast.parse(preflight_file.read_text(encoding="utf-8"))
function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "preflight")
scope = {"ast": ast, "re": re}
exec(compile(ast.Module(body=[function], type_ignores=[]), "<pure-selector-preflight>", "exec"), scope)
scope["preflight"](validation, claim["selectors"])
out = base / "native-ARM64-first-4963"
out.mkdir(exist_ok=False)
result_path, log_path = out / "result.json", out / "raw.log"
command = [sys.executable, "-I", "-B", "-X", "utf8", str(validation / "scripts/linux_gate.py"), "router-pytest", "--leg", "B", "--label", "P6-CLOCK-ARM64-4963", "--", *claim["selectors"]]
result = {"state": "RUNNING", "qualified": False, "source": claim["source"], "tracked_files": 2028, "archive_sha256": claim["archive_sha256"], "claim_sha256": sha(claim_path), "command": command, "source_before_held": True, "ordinary_UID_scope_only": True, "phase_or_Root_acceptance": False}
result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"state": "RUNNING", "source": claim["source"], "selectors": len(claim["selectors"]), "expected_cases": 64, "target": "official trader-test.3 only"}), flush=True)
with log_path.open("wb") as log:
    completed = subprocess.run(command, cwd=validation, stdout=log, stderr=subprocess.STDOUT, check=False)
try:
    identity()
    result["source_after_held"] = True
except BaseException:
    result["source_after_held"] = False
result.update(exit=completed.returncode, log_sha256=sha(log_path))
reports = sorted((validation / ".cache/linux-gate/P6-CLOCK-ARM64-4963").glob("run-*/summary.json"))
if reports:
    folder = reports[-1].parent
    destination = out / "official-reports"
    shutil.copytree(folder, destination)
    summary = json.loads((destination / "summary.json").read_text(encoding="utf-8"))
    result["summary"] = summary
    result["official_report_origin"] = str(folder)
    result["official_report_copy_sha256"] = {p.relative_to(destination).as_posix(): sha(p) for p in destination.rglob("*") if p.is_file()}
    candidates = [value.get("report", {}) for name, value in summary.get("steps", {}).items() if name.startswith("pytest-B") and "report" in value]
    report = candidates[0] if len(candidates) == 1 else {}
    result["qualified"] = bool(
        completed.returncode == 0 and result["source_after_held"]
        and summary.get("verdict") == "GREEN" and summary.get("machine") == "aarch64"
        and summary.get("python") == "3.14.8" and summary.get("head") == claim["source"]
        and summary.get("router", {}).get("host") == "172.31.0.3"
        and summary.get("router", {}).get("removed") is True
        and report.get("outcomes") == {"passed": 64} and report.get("deselected") == 0
        and report.get("failures") == [] and report.get("skips") == {}
    )
result["state"] = "QUALIFIED_NATIVE_ARM64_FOCUSED_ONLY" if result["qualified"] else "RED_OR_INFRA_OR_UNQUALIFIED"
result["limits"] = "Ordinary UID1000 official target component focus. Not Root observer/group/daemon/P0/cross-container/fullphase/release acceptance. Original failures retained; outgoing tar SHA not reported by runner, no invented upload hash or stronger source extent. Generated validation runner reports copied bytewise to canonical evidence."
result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({key: result.get(key) for key in ("state", "qualified", "exit", "source_after_held", "log_sha256")}), flush=True)
print(log_path.read_text(encoding="utf-8")[-7000:], flush=True)
raise SystemExit(0 if result["qualified"] else 1)
