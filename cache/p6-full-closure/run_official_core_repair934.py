from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tarfile
import time

root = Path("C:/Users/NSDAA/CRYPTO")
repo = Path("C:/Users/NSDAA/.codex/worktrees/p6-native-validation/CRYPTO")
base = root / ".cache/p6-full-closure"
frozen = base / "account-custody-v1/core-startup-recovery/native-repair-934"
manifest = json.loads((frozen / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == "93409f4e79a931c18eae80b56bee3b863560b0ea"
assert manifest["archive_sha256"] == "18f1703c66b63e683e8c51c2a2ed12c979ee75c58ad71a3b8b4a32cb25ead989"
assert len(sys.argv) == 2 and sys.argv[1] in ("arch", "changed", "old")
phase = sys.argv[1]
ready_path = base / "account-custody-v1/core-startup-recovery/temporary-collision/nonce-source-repair/ready-static.json"
ready = json.loads(ready_path.read_text(encoding="utf-8"))
choices = {
    "arch": (
        5,
        json.loads((base / "account-custody-v1/production-first-selector-packet.json").read_text(encoding="utf-8"))["scopes"][0][1][:5],
    ),
    "changed": (8, ready["selectors"]["new_failed_temporary"] + ready["selectors"]["IR15"]),
    "old": (22, ready["selectors"]["old_affected_factory_nodeids"]),
}
count, selected = choices[phase]
label = f"P6-ARM-CORE-{phase.upper()}-934"
evidence = base / f"account-custody-v1/core-startup-recovery/official-arm-{phase}-934"
assert not evidence.exists()
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(["git", *args], cwd=repo, encoding="utf-8").strip()
def identity():
    assert git("rev-parse", "HEAD") == manifest["head"]
    assert git("status", "--porcelain") == ""
    assert sha(frozen / "frozen.zip") == manifest["archive_sha256"]
    for name, pin in manifest["files"].items():
        assert sha(repo / name) == pin, name
identity()
assert sha(ready_path) == "1140e15ba7256cd83800cb19a5c133936178b8e0c368e5e05a885ce2c7869879"
sys.dont_write_bytecode = True
def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
variant = base / "account-custody-v1/core-startup-recovery/source-repair/selector-variant-v1/frozen_native_ir15_selectors.py"
assert sha(variant) == "e9bb8050eac39bd563a2186fdddfd2c62805a0c26838574d484e11f3a50fb084"
# Extract only the exact already-qualified preflight definition. The cached
# command-line runner intentionally dispatches at module scope, so it is not an
# importable library. No tests or other runner code are imported/executed here.
variant_ast = ast.parse(variant.read_text(encoding="utf-8"), filename=str(variant))
functions = [node for node in variant_ast.body if isinstance(node, ast.FunctionDef) and node.name == "preflight"]
assert len(functions) == 1
namespace = {"ast": ast, "re": re}
exec(compile(ast.Module(body=functions, type_ignores=[]), str(variant), "exec"), namespace)
namespace["preflight"](repo, selected)
assert len(selected) == len(set(selected))
assert all("test_native_noreplace_collision_preserves_existing_target_and_owned_source" not in item for item in selected)
gate = load_module("root_official_gate_934", repo / "scripts/linux_gate.py")
assert sha(repo / "scripts/linux_gate.py") == manifest["files"]["scripts/linux_gate.py"]
names = gate.snapshot_files(repo)
assert set(names) == set(manifest["files"])
accepted = [name for name in names if gate.snapshot_refusal(name) is None]
refused = {name: gate.snapshot_refusal(name) for name in names if gate.snapshot_refusal(name) is not None}
assert refused == {"deploy/router/bootstrap.toml": "secret name"}
evidence.mkdir()
job = gate.RouterJob("pytest", "B", tuple(selected))
counts = gate.write_pack(repo, names, evidence / "expected-pack.tar.gz",
                         gate.job_document(label, job, venv=gate.venv_key(repo)))
assert counts["files"] == len(accepted) == 2016 and counts["skipped"] == 0
with tarfile.open(evidence / "expected-pack.tar.gz") as archive:
    members = [m for m in archive if m.isfile() and m.name.startswith("work/")]
    assert {m.name[5:] for m in members} == set(accepted)
    for member in members:
        stream = archive.extractfile(member)
        assert stream is not None
        assert hashlib.sha256(stream.read()).hexdigest() == manifest["files"][member.name[5:]]
result = {
    "state": "RUNNING", "head": manifest["head"], "zip": manifest["archive_sha256"],
    "tracked_files": 2017, "expected_pack_counts": counts, "refused": refused,
    "expected_pack_sha256": sha(evidence / "expected-pack.tar.gz"),
    "selectors": selected, "expected_cases": count, "literal_AST_preflight": True,
    "reserved_request_absent": True, "target": "trader-test trader@172.31.0.3 official router-pytest B",
    "qualification_basis": "Actual unchanged official runner strict report plus external clean HEAD/all2017 file SHA/ZIP before+after; linked-worktree summary.head is known metadata-only unknown. Same external-source method independently qualified417a for28f; current batch review still pending.",
    "pack_caveat": "Expected pack validates all2016 Git-derived payload members/job/venv. No retained actual-upload archive hash claim; execution identity relies on byteheld unmodified official snapshot/pack implementation and clean external source before/after.",
    "scope": phase, "source_basis": "Clean detached managed validation copy934, canonical cache/memory only",
    "limits": "Synthetic role DATA under native test UID1000; no Core1001/Root1120/cross-container RO/P0/auth/provider/phase/release/deployment. No emulation, RouterOS or product-container test.",
}
result_path = evidence / "result.json"
def save():
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
save()
print(json.dumps({"state": "RUNNING", "phase": phase, "head": manifest["head"], "cases": count}), flush=True)
log = evidence / "official-router.log"
start = time.perf_counter()
with log.open("w", encoding="utf-8", newline="\n") as stream:
    completed = subprocess.run(
        [sys.executable, "-I", str(repo / "scripts/linux_gate.py"), "router-pytest",
         "--leg", "B", "--label", label, "--", *selected],
        cwd=repo, stdout=stream, stderr=subprocess.STDOUT, check=False)
identity()
runs = sorted((repo / ".cache/linux-gate" / label).glob("run-*/summary.json"))
summary = json.loads(runs[-1].read_text(encoding="utf-8")) if runs else {}
reports = [step["report"] for step in summary.get("steps", {}).values() if "report" in step]
execution_green = bool(
    completed.returncode == 0 and summary.get("verdict") == "GREEN"
    and summary.get("machine") == "aarch64" and summary.get("python") == "3.14.8"
    and summary.get("findings") == [] and summary.get("router", {}).get("host") == "trader@172.31.0.3"
    and summary.get("router", {}).get("removed") is True and summary.get("pack") == counts
    and len(reports) == 1 and set(reports[0].get("outcomes", {})) == {"passed"}
    and reports[0]["outcomes"]["passed"] == count and reports[0].get("deselected") == 0
    and reports[0].get("failures") == [] and reports[0].get("skips") == {}
    and reports[0].get("exit_status") == 0
)
qualified = execution_green and summary.get("head") in {"unknown", manifest["head"]}
if runs:
    copied = evidence / "official-results"
    shutil.copytree(runs[-1].parent, copied)
    for path in runs[-1].parent.rglob("*"):
        if path.is_file():
            assert sha(path) == sha(copied / path.relative_to(runs[-1].parent))
result.update(
    state="QUALIFIED_EXTERNAL_SOURCE_FOCUSED_TARGET" if qualified else "RED_OR_UNQUALIFIED_TARGET",
    qualified=qualified, actual_official_execution_green=execution_green,
    external_source_before_after_held=True, official_summary_unchanged=True,
    independent_current_review_pending=True, exit=completed.returncode,
    seconds=time.perf_counter() - start, summary=summary, log_sha256=sha(log),
    production_acceptance=False)
save()
print(json.dumps({key: result[key] for key in ("state", "qualified", "exit", "seconds", "log_sha256")}), flush=True)
print(log.read_text(encoding="utf-8")[-6500:], flush=True)
raise SystemExit(0 if qualified else 1)
