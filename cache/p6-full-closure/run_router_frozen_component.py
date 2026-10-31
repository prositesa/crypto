"""ROOT binding around the existing official router-pytest; no custom target command."""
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
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
export = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
label = sys.argv[3]
expected = int(sys.argv[4])
selectors = sys.argv[5:]
assert export.is_relative_to((root / ".cache").resolve())
assert out.is_relative_to((root / ".cache/p6-full-closure").resolve())
assert expected > 0 and selectors and re.fullmatch(r"P6-[A-Z0-9a-z-]+", label)
manifest = json.loads((export / "manifest.json").read_text(encoding="utf-8"))

def identity():
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=validation, text=True).strip()
    assert actual == manifest["head"]
    assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=validation, text=True).strip()
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=validation).decode("utf-8").split("\0")
    assert set(filter(None, tracked)) == set(manifest["files"])
    assert sha(export / "frozen.zip") == manifest["archive_sha256"]
    for name, pin in manifest["files"].items():
        assert sha(validation / name) == pin, name
        assert sha(export / "source" / name) == pin, name

identity()
tool = root / ".cache/p6-full-closure/frozen_native.py"
assert sha(tool) == "367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b"
node = next(n for n in ast.parse(tool.read_text(encoding="utf-8")).body
            if isinstance(n, ast.FunctionDef) and n.name == "preflight")
scope = {"ast": ast, "re": re}
exec(compile(ast.Module(body=[node], type_ignores=[]), "<pure-frozen-native-selector>", "exec"), scope)
scope["preflight"](validation, selectors)
assert "deploy/router/bootstrap.toml" in manifest["files"]
assert not out.exists() and not (validation / ".cache/linux-gate" / label).exists()
out.mkdir()
result_path = out / "result.json"
raw_path = out / "raw.log"
command = [sys.executable, "-I", "-B", "-X", "utf8", str(validation / "scripts/linux_gate.py"),
           "router-pytest", "--leg", "B", "--label", label, "--", *selectors]
result = {
    "state": "RUNNING_OFFICIAL_NATIVE_COMPONENT",
    "qualified": False,
    "source": {k: v for k, v in manifest.items() if k != "files"},
    "source_before_held": True,
    "command": command,
    "expected_cases": expected,
    "local_gate_sha256": manifest["files"]["scripts/linux_gate.py"],
    "phase_ready": False,
    "target_Root_or_daemon_acceptance": False,
    "metadata_limits": "Actual official head is preserved. Linked worktree may report unknown; "
                       "external localGit/alltracked/ZIP before-after binds requested source. "
                       "Official authenticated snapshot counts are checked; no outgoing tar SHA "
                       "or stronger remote source attestation is invented.",
}
result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"state": result["state"], "head": manifest["head"], "selectors": selectors}), flush=True)
with raw_path.open("wb") as stream:
    completed = subprocess.run(command, cwd=validation, stdout=stream, stderr=subprocess.STDOUT)
try:
    identity()
    result["source_after_held"] = True
except BaseException as error:
    result["source_after_held"] = False
    result["source_identity_error_type"] = type(error).__name__
reports = sorted((validation / ".cache/linux-gate" / label).glob("run-*/summary.json"))
summary = {}
if reports:
    assert len(reports) == 1
    shutil.copytree(reports[0].parent, out / "official-reports")
    summary = json.loads((out / "official-reports/summary.json").read_text(encoding="utf-8"))
steps = summary.get("steps", {})
report = steps.get("pytest-B", {}).get("report", {})
router = summary.get("router", {})
pack = summary.get("pack", {})
job = summary.get("job", {})
count = manifest["file_count"] - 1
qualified = (
    completed.returncode == 0
    and result["source_after_held"]
    and summary.get("verdict") == "GREEN"
    and summary.get("findings") == []
    and summary.get("complete") is True
    and summary.get("machine") == "aarch64"
    and summary.get("python") == "3.14.8"
    and summary.get("head") in {manifest["head"], "unknown"}
    and router.get("host") == "root@172.31.0.3"
    and router.get("removed") is True
    and job.get("mode") == "pytest" and job.get("leg") == "B" and job.get("args") == selectors
    and pack.get("files") == count and pack.get("skipped") == 0
    and pack.get("refused") == {"secret name": 1}
    and all(steps.get(name, {}).get("exit") == 0
            for name in ("snapshot", "venv", "tree-B", "install-B", "pytest-B"))
    and all(steps.get(name, {}).get("files") == count and steps.get(name, {}).get("skipped") == 0
            for name in ("snapshot", "tree-B"))
    and report.get("exit_status") == 0
    and report.get("outcomes") == {"passed": expected}
    and report.get("deselected") == 0
    and report.get("failures") == []
    and report.get("skips") == {}
)
result.update(
    exit=completed.returncode,
    state="QUALIFIED_NATIVE_COMPONENT_ONLY" if qualified else "RED_OR_UNQUALIFIED_NATIVE_COMPONENT",
    qualified=qualified,
    summary=summary,
    actual_summary_metadata_unmodified=True,
    log_sha256=sha(raw_path),
)
result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({k: result.get(k) for k in
      ("state", "exit", "qualified", "source_after_held", "log_sha256")}), flush=True)
print(raw_path.read_text(encoding="utf-8")[-5000:], flush=True)
raise SystemExit(0 if qualified else 1)
