"""Freeze static CACHE packet and full-index application proof; no runtime or deletion."""

import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p7-claude-provider/continuation-20261124/b6-special-scenarios-r4/status-admission"
BASE = "f6f239c02184088cefeafcc9753ea1f789212484"
PRODUCT = "src/trader_harness/supervisor/account_control.py"
MODULE = "tests/unit/deploy/brain_special_status.py"
REGRESSION = "tests/unit/brain/test_account_status_nonzero.py"
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def blob(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def dump(name: str, data: object) -> None:
    (HERE / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def git(path: Path, *args: str) -> bytes:
    assert path == ROOT or path.resolve().is_relative_to(HERE.resolve())
    result = subprocess.run(["git", *args], cwd=path, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, check=False)
    assert result.returncode == 0, (args, result.stderr.decode("utf-8"))
    return result.stdout


def node_at(data: bytes, name: str) -> ast.AST:
    path = name.split(".")
    body = ast.parse(data).body
    for part in path:
        found = next(node for node in body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) and node.name == part)
        if isinstance(found, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            body = found.body
    return found


source = {name: (HERE / "source" / name).read_bytes() for name in (PRODUCT, MODULE, REGRESSION)}
static = json.loads((HERE / "STATIC.json").read_text(encoding="utf-8"))
assert static["verdict"] == "GREEN"
assert all(static["source"][name]["sha256"] == sha(data) for name, data in source.items())
before = (HERE / "before" / PRODUCT).read_bytes()
assert before == git(ROOT, "show", BASE + ":" + PRODUCT)
assert sha(before) == "67554c6a5d52d03a4051c5b6a59ef5ba289c7e758b028ae9e8d1ad557ff490ea"
old_tree, new_tree = ast.parse(before), ast.parse(source[PRODUCT])
old_class = next(n for n in old_tree.body if isinstance(n, ast.ClassDef) and n.name == "AccountStatusClient")
new_class = next(n for n in new_tree.body if isinstance(n, ast.ClassDef) and n.name == "AccountStatusClient")
changed = []
for index, (old, new) in enumerate(zip(old_class.body, new_class.body, strict=True)):
    if ast.dump(old) != ast.dump(new):
        assert isinstance(old, ast.FunctionDef | ast.AsyncFunctionDef)
        assert isinstance(new, ast.FunctionDef | ast.AsyncFunctionDef)
        assert old.name == new.name
        changed.append(old.name)
        new_class.body[index] = old
assert changed == ["_report", "_current_report"], changed
assert ast.dump(old_tree) == ast.dump(new_tree)
dump("AST_PROOF.json", {"base": BASE, "product_before_sha256": sha(before), "product_after_sha256": sha(source[PRODUCT]), "only_changed_methods": changed, "inverse_AST_all_original_source_held": True, "retained_v2": ["AccountStatusClient.check_current", "encode_current_status", "decode_current_status", "_close_failed_current_status"], "module_AST": "PARSED", "regression_AST": "PARSED", "runtime": "UNRUN"})

pins = []
contract_nodes = {
    PRODUCT: ("AccountStatusClient.check", "AccountStatusClient._report", "AccountStatusClient.check_current", "AccountStatusClient._current_report"),
    "src/trader_safebox/attestd/status_execution.py": ("HelperStatusExecution.execute", "HelperStatusExecution._operate", "HelperStatusExecution._preflight", "HelperStatusExecution._output", "HelperStatusExecution._collect"),
    "src/trader_safebox/attestd/status_protocol.py": ("AccountStatusRequestV1", "StatusBinding", "encode_status_request", "validate_status_binding"),
    "src/trader_safebox/attestd/helper_client.py": ("HelperClient.start_status", "HelperClient._start", "HelperClient._grant", "_request"),
    "src/trader_safebox/attestd/server.py": ("AttestServer._authenticated", "AttestServer._status_connection"),
    "src/trader_harness/supervisor/runner.py": ("BrainRunner._admit", "BrainRunner.run"),
    "src/trader_harness/supervisor/attest_client.py": ("CallContext", "AttestCallClient.execute"),
    "src/trader_harness/supervisor/invocation.py": ("_WorkPort.execute",),
    "deploy/router/brain_spawn_helper.py": ("_status_launch_timeout", "_status_timeout", "_status_result", "serve_connection"),
    "deploy/router/brain_root_policy.py": ("RootPolicy._status", "RootPolicy.render", "RootPolicy.status_timeout", "RootPolicy.status_fence"),
    "src/trader_domain/brain_cli.py": ("parse_status", "parse_claude_auth_status"),
    "src/trader_domain/brain_wire.py": ("AccountStatusCheckV1", "AccountStatusReportV1", "AccountStatusCheckV2", "AccountStatusReportV2", "RunnerHello"),
}
for name, labels in contract_nodes.items():
    data = git(ROOT, "show", BASE + ":" + name)
    for label in labels:
        node = node_at(data, label)
        pins.append({"path": name, "name": label, "source": BASE, "file_sha256": sha(data), "line": node.lineno, "end_line": node.end_lineno, "AST_sha256": sha(ast.dump(node).encode("utf-8"))})
for name, labels in {
    MODULE: ("special_fixture", "make_status_case", "status_backend", "status_runner", "status_helper_budget", "status_remaining_budget", "run_model_refusal"),
    PRODUCT: ("AccountStatusClient._report", "AccountStatusClient._current_report"),
    REGRESSION: ("_project", "test_captured_signed_out_status_exit1_retains_its_negative_state", "test_nonzero_status_cannot_promote_signed_in_success"),
}.items():
    for label in labels:
        node = node_at(source[name], label)
        pins.append({"path": name, "name": label, "source": "CACHE_PROPOSED", "file_sha256": sha(source[name]), "line": node.lineno, "end_line": node.end_lineno, "AST_sha256": sha(ast.dump(node).encode("utf-8"))})
dump("CONSUMER_PIN.json", {"format": "p7.r4.status-admission.consumer-pins.v1", "base": BASE, "source_rows": pins, "original_uncorrelated_STATUS_guard_unchanged": True, "wiring": ["status_runner->AccountStatusClient.check", "status_backend->HelperStatusExecution", "AttestServer._status_connection->HelperStatusExecution.execute", "HelperStatusExecution->HelperClient.start_status", "run_model_refusal->AttestCallClient/_WorkPort/BrainRunner.run"], "original_Root_fixed_case_owner_required_from_parent": True, "full_phase_or_authority_claim": False})

rows = [{"path": name, "new_file": name != PRODUCT, "before_sha256": sha(before) if name == PRODUCT else None, "before_blob": blob(before) if name == PRODUCT else "0" * 40, "after_sha256": sha(data), "after_blob": blob(data), "bytes": len(data)} for name, data in source.items()]
build = HERE / "patch-build"
assert not build.exists()
build.mkdir()
git(build, "init", "--quiet")
git(build, "config", "core.autocrlf", "false")
target = build / PRODUCT
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(before)
git(build, "add", "--", PRODUCT)
for name, data in source.items():
    target = build / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
git(build, "add", "-N", "--", MODULE, REGRESSION)
patch = git(build, "diff", "--full-index", "--binary", "--no-ext-diff", "--")
patch_path = HERE / "STATUS_ADMISSION.full-index.patch"
patch_path.write_bytes(patch)
proof = HERE / "apply-proof"
assert not proof.exists()
proof.mkdir()
git(proof, "init", "--quiet")
git(proof, "config", "core.autocrlf", "false")
target = proof / PRODUCT
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(before)
git(proof, "apply", "--check", str(patch_path))
git(proof, "apply", str(patch_path))
assert all((proof / name).read_bytes() == data for name, data in source.items())
git(proof, "apply", "--reverse", "--check", str(patch_path))
dump("PATCH_PROOF.json", {"base": BASE, "full_index_patch_sha256": sha(patch), "apply_check": "GREEN", "apply_three_byte_matches": True, "reverse_check_only": "GREEN", "deletion_attempted": False, "owned_proof_and_build_retained": True})
artifacts = ["STATIC.json", "AST_PROOF.json", "CONSUMER_PIN.json", "PATCH_PROOF.json", "STATUS_ADMISSION.full-index.patch", "ADOPTION.md", "INTERFACE.md", "before/" + PRODUCT, *("source/" + name for name in source)]
packet = {"format": "p7.r4.status-admission.cache-proposal.v1", "base_commit": BASE, "scope": ["S11", "S16", "S25"], "owner_scope": "disjoint CACHE child module/product hunk only; parent owns original finite-case integration", "source_paths": rows, "static": {"sources": 3, "checks": 7, "AST_Ruff_format_normal_strict_Mypy": "GREEN", "runtime_tests_executed": False}, "product_hunk": "Only AccountStatusClient._report/_current_report natural nonzero known-denial projection; all v2/context/peer/FD/clock/cleanup retained", "complete_callable_MODULE_wiring": True, "parent_original_Root_Gate_dispatch_integration_required": True, "source_adopted": False, "runtime": "UNRUN", "independent_source_review_granted": False, "qualifying": False, "whole26_B6_or_phase_accepted": False, "no_product_imports_tests_native_SSH_provider_signin_paid_RouterOS_tracked_writes_or_deletion": True, "patch": {"path": patch_path.name, "sha256": sha(patch), "apply_bytes": "3/3", "inverse_AST": "GREEN"}, "artifacts": {name: {"sha256": sha((HERE / name).read_bytes()), "bytes": (HERE / name).stat().st_size} for name in artifacts}}
dump("MANIFEST.json", packet)
print(json.dumps({"manifest": str(HERE / "MANIFEST.json"), "manifest_sha256": sha((HERE / "MANIFEST.json").read_bytes()), "patch_sha256": sha(patch), "source_paths": rows, "runtime": "UNRUN"}, indent=2))
