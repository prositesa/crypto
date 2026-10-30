from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tarfile
import time

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/router-clock-domain"
frozen = base / "native-first"
manifest = json.loads((frozen / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == "82ee79102060313c720e23befcf7d2ab70402ff9"
for name in ("P6-CLOCK-ARCH-FIRST-82e", "P6-CLOCK-FIRST-82e"):
    prior = json.loads((frozen / (name + "-result.json")).read_text(encoding="utf-8"))
    assert prior["qualified"] and prior["exit"] == 0, name
selected = json.loads((base / "selectors.json").read_text(encoding="utf-8"))["function_selectors"]
selected += [
    "tests/unit/service/test_brain_installation.py::test_only_actual_projection_tree_changes_existing_spec_fields_and_absent_stays_absent",
    "tests/unit/service/test_brain_installation.py::test_closed_projection_rejects_partial_mismatched_or_fabricated_rows",
]
live = json.loads((root / ".cache/p6-full-closure/parallel-closure-20261030/live-composition-adoption/native-first-selectors.json").read_text(encoding="utf-8"))
selected += live["scopes"][1][1]
selected += [
    "tests/unit/brain/test_control_worker.py::test_actual_unix_wrong_uid_is_refused_by_the_same_kernel_guard",
    "tests/unit/brain/test_control_worker.py::test_actual_caller_uid_refuses_native_start_without_provider_or_home_access",
]
assert len(selected) == len(set(selected)) == 56
for selector in selected:
    name, *parts = selector.split("::")
    parsed = ast.parse((repo / name).read_text(encoding="utf-8"))
    for part in parts:
        assert sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == part for node in parsed.body) == 1, selector
    for node in ast.walk(parsed):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
            arg = node.args[0] if node.args else next(value.value for value in node.keywords if value.arg == "argnames")
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                assert "request" not in [name.strip() for name in arg.value.split(",")], selector
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(["git", *args], cwd=repo, encoding="utf-8").strip()
def identity():
    changed = [name for name, pin in manifest["files"].items() if not (repo / name).is_file() or sha(repo / name) != pin]
    assert not changed, ("working tree differs from frozen Git source", changed[:15], len(changed))
    assert sha(frozen / "frozen.zip") == manifest["archive_sha256"]
    assert git("rev-parse", "HEAD") == manifest["head"]
    assert git("status", "--porcelain") == ""
identity()
spec = importlib.util.spec_from_file_location("root_router_qualification_gate", repo / "scripts/linux_gate.py")
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
names = gate.snapshot_files(repo)
assert set(names) == set(manifest["files"]), "ignored/untracked source selection differs; stop before remote action"
accepted = [name for name in names if gate.snapshot_refusal(name) is None]
refused = {name: gate.snapshot_refusal(name) for name in names if gate.snapshot_refusal(name) is not None}
label = "P6-CLOCK-LIVE-ARM-82e"
evidence = base / "official-router-first"
evidence.mkdir()
job = gate.RouterJob("pytest", "B", tuple(selected))
counts = gate.write_pack(repo, names, evidence / "expected-pack.tar.gz", gate.job_document(label, job, venv=gate.venv_key(repo)))
assert counts["files"] == len(accepted) and counts["skipped"] == 0
with tarfile.open(evidence / "expected-pack.tar.gz") as archive:
    members = [member for member in archive if member.isfile() and member.name.startswith("work/")]
    assert {member.name[5:] for member in members} == set(accepted)
    for member in members:
        stream = archive.extractfile(member)
        assert stream is not None
        assert hashlib.sha256(stream.read()).hexdigest() == manifest["files"][member.name[5:]], member.name
result = {
    "state": "RUNNING", "head": manifest["head"], "zip_sha256": manifest["archive_sha256"],
    "tracked_files": manifest["file_count"], "expected_pack_counts": counts, "snapshot_refusals": refused,
    "expected_pack_sha256": sha(evidence / "expected-pack.tar.gz"),
    "selectors": selected, "literal_AST_preflight": True, "reserved_request_absent": True,
    "target": "trader-test trader@172.31.0.3 only, judged by unmodified official router-pytest",
    "expected_cases": 195, "scope": "first target clock143 + livecomposition50 + actual wrong-UID/refusal2",
    "limits": "No root/P0, product-container or RouterOS operation; focused target proof is not whole-phase acceptance.",
}
(evidence / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
command = [sys.executable, "-I", str(repo / "scripts/linux_gate.py"), "router-pytest", "--leg", "B", "--label", label, "--", *selected]
print(json.dumps({"state": "RUNNING", "label": label, "head": manifest["head"], "files": counts["files"], "expected_cases": 195}), flush=True)
start = time.perf_counter()
log = evidence / "official-router.log"
with log.open("w", encoding="utf-8", newline="\n") as stream:
    completed = subprocess.run(command, cwd=repo, stdout=stream, stderr=subprocess.STDOUT, check=False)
identity()
runs = sorted((repo / ".cache/linux-gate" / label).glob("run-*/summary.json"))
summary = json.loads(runs[-1].read_text(encoding="utf-8")) if runs else {}
reports = [step["report"] for step in summary.get("steps", {}).values() if "report" in step]
qualified = (
    completed.returncode == 0 and summary.get("verdict") == "GREEN"
    and summary.get("machine") == "aarch64" and summary.get("python") == "3.14.8"
    and summary.get("head") == manifest["head"] and summary.get("findings") == []
    and summary.get("router", {}).get("host") == "trader@172.31.0.3"
    and summary.get("router", {}).get("removed") is True
    and summary.get("pack") == counts and len(reports) == 1
    and reports[0].get("outcomes") == {"passed": 195}
    and reports[0].get("deselected") == 0 and reports[0].get("failures") == []
    and reports[0].get("skips") == {} and reports[0].get("exit_status") == 0
)
if runs:
    copied = evidence / "official-results"
    shutil.copytree(runs[-1].parent, copied)
    for path in runs[-1].parent.rglob("*"):
        if path.is_file():
            assert sha(path) == sha(copied / path.relative_to(runs[-1].parent))
result.update(state="QUALIFIED_FOCUSED_TARGET_ONLY" if qualified else "RED_OR_UNQUALIFIED_TARGET", qualified=qualified, exit=completed.returncode, seconds=time.perf_counter()-start, source_before_after_held=True, summary=summary, log_sha256=sha(log), production_acceptance=False)
(evidence / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({name: result[name] for name in ("state", "qualified", "exit", "seconds", "log_sha256")}), flush=True)
print(log.read_text(encoding="utf-8")[-6500:], flush=True)
raise SystemExit(0 if qualified else 1)
