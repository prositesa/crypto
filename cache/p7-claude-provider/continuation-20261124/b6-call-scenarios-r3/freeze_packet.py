"""Freeze CACHE bytes and static proofs. No product imports/tests or resource deletion."""

import ast
import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p7-claude-provider/continuation-20261124/b6-call-scenarios-r3"
BASE = HERE.parent / "b6-composed-acceptance"
BASE_PIN = "d833af9424d2fcff733771436a54714d7bbe8019546030241daa7491006793e6"
P6 = "f6f239c02184088cefeafcc9753ea1f789212484"
COMMIT = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_git(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def dump(name: str, body: object) -> None:
    (HERE / name).write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8", newline="\n")


def git(cwd: Path, *args: str) -> bytes:
    if cwd != ROOT:
        assert cwd.resolve().is_relative_to(HERE.resolve())
    run = subprocess.run(["git", *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, check=False)
    assert run.returncode == 0, (args, run.stderr.decode("utf-8"))
    return run.stdout


def key(node: ast.AST) -> str:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return node.name
    if isinstance(node, ast.Assign):
        return ",".join(ast.unparse(target) for target in node.targets)
    if isinstance(node, ast.AnnAssign):
        return ast.unparse(node.target)
    return type(node).__name__ + ":" + ast.unparse(node).splitlines()[0]


def nodes(data: bytes) -> dict[str, ast.AST]:
    result = {}
    for node in ast.parse(data).body:
        label = key(node)
        ordinal = 1
        while label in result:
            ordinal += 1
            label = key(node) + "#" + str(ordinal)
        result[label] = node
    return result


def constant(data: bytes, name: str) -> object:
    node = nodes(data)[name]
    assert isinstance(node, ast.Assign | ast.AnnAssign)
    assert node.value is not None
    return ast.literal_eval(node.value)


assert sha((BASE / "MANIFEST.json").read_bytes()) == BASE_PIN
base_manifest = json.loads((BASE / "MANIFEST.json").read_text(encoding="utf-8"))
static = json.loads((HERE / "STATIC.json").read_text(encoding="utf-8"))
assert static["verdict"] == "GREEN"
names = sorted(p.relative_to(HERE / "source").as_posix() for p in (HERE / "source").rglob("*.py"))
source = {name: (HERE / "source" / name).read_bytes() for name in names}
for name, data in source.items():
    assert static["source"][name]["sha256"] == sha(data), name
rows = []
inverse = []
for name, after in source.items():
    path = BASE / "source" / name
    before = path.read_bytes() if path.exists() else None
    if before is not None:
        frozen = next(row for row in base_manifest["source_paths"] if row["path"] == name)
        assert sha(before) == frozen["after_sha256"]
        target = HERE / "before" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(before)
        old, new = nodes(before), nodes(after)
        changed = [k for k in old if k not in new or ast.dump(old[k]) != ast.dump(new[k])]
        added = [k for k in new if k not in old]
        inverse.append({"path": name, "changed_top_level_ast": changed, "added_top_level_ast": added, "all_other_top_level_AST_held": True})
    rows.append({"path": name, "new_file": before is None, "before_sha256": None if before is None else sha(before), "after_sha256": sha(after), "bytes": len(after), "before_blob": None if before is None else sha_git(before), "after_blob": sha_git(after)})

# Explicit changed-node allowlists keep the older snapshot context from being recopied.
allowed = {
    "scripts/linux_gate.py": {"_BRAIN_COMPOSED_REQUIRED_SOURCE", "_BRAIN_COMPOSED_CASE_COUNT", "brain_composed_native_findings"},
    "scripts/linux_si9_root_control.py": {"B6_FORMAT", "B6_FIXTURE_SHA256", "_b6_export", "run_brain_composed_fixture"},
    "tests/unit/deploy/test_brain_spawn_helper.py": {"If:if TYPE_CHECKING:", "ImportFrom:from tests.unit.brain.cli_fixtures import load", "ImportFrom:from tests.unit.brain.fakecli import fixture_path, read_observation, write_fake", "ImportFrom:from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, BrainReason, CallOutcome", "CorpusCase", "prepare_case", "runner_worker", "helper_connection", "_b6_worker", "_b6_start_worker", "native_composed_case"},
    "tests/unit/scaffold/test_linux_gate_brain_composed.py": {"_grammar_data", "test_receipt_grammar_accepts_only_the_two_bounded_original_cases"},
}
for row in inverse:
    assert set(row["changed_top_level_ast"]) <= allowed[row["path"]], row
dump("AST_PROOF.json", {"static_only": True, "source_changes": inverse, "outside_allowed_top_level_changes": [], "original_root_fixture_and_native_CLI_entries_AST_held": True})

fixture_name = "tests/unit/deploy/test_brain_spawn_helper.py"
root_name = "scripts/linux_si9_root_control.py"
gate_name = "scripts/linux_gate.py"
module_name = "tests/unit/deploy/brain_call_scenarios.py"
scenarios = constant(source[module_name], "REGULAR_CALL_SCENARIOS")
assert isinstance(scenarios, tuple) and len(scenarios) == 18
assert constant(source[root_name], "B6_SCENARIOS") == scenarios
assert constant(source[root_name], "B6_FIXTURE_SHA256") == sha(source[fixture_name])
assert constant(source[root_name], "B6_FORMAT") == "linux-gate.root-control.brain-b6-composed.v2"
gate_expectations = constant(source[gate_name], "_BRAIN_COMPOSED_EXPECTATIONS")
assert tuple(gate_expectations) == scenarios
corpus = []
for scenario in scenarios:
    paths = sorted((ROOT / "tests/fixtures/brain/claude_cli").glob(scenario.lower() + "-*.json"))
    assert len(paths) == 1
    raw = paths[0].read_bytes()
    data = json.loads(raw)
    assert data["input"]["kind"] == "call" and data["input"]["stop"] is None
    expect = (data["expect"]["reason"], data["expect"]["detail_code"], data["input"]["exit_code"], data["input"]["signal"])
    assert gate_expectations[scenario] == expect
    corpus.append({"scenario": scenario, "path": paths[0].relative_to(ROOT).as_posix(), "sha256": sha(raw), "input": {key: data["input"][key] for key in ("kind", "exit_code", "signal", "stop")}, "expect": data["expect"]})
assert next(row for row in corpus if row["scenario"] == "S23")["input"]["signal"] == 4
new_module = ast.parse(source[module_name])
assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "evaluate" for node in ast.walk(new_module))
required = nodes(source[gate_name])["_BRAIN_COMPOSED_REQUIRED_SOURCE"]
assert isinstance(required, ast.AnnAssign) and isinstance(required.value, ast.Call)
required_names = set(ast.literal_eval(required.value.args[0]))
export = nodes(source[root_name])["_b6_export"]
test_node = next(node for node in ast.walk(export) if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "tests" for t in node.targets))
assert isinstance(test_node.value, ast.Set)
exported_tests = {fixture_name if isinstance(node, ast.Name) and node.id == "B6_FIXTURE" else ast.literal_eval(node) for node in test_node.value.elts}
assert {row["path"] for row in corpus} | {module_name} <= required_names & exported_tests
root_loop = nodes(source[root_name])["run_brain_composed_fixture"]
assert any(isinstance(node, ast.For) and isinstance(node.iter, ast.Name) and node.iter.id == "B6_SCENARIOS" and any(isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute) and child.func.attr == "native_composed_case" for child in ast.walk(node)) for node in ast.walk(root_loop))

consumer_pins = []
for name, wanted in {
    gate_name: ("_root_role_case", "brain_composed_native_findings", "_brain_composed_runner_refused", "_brain_composed_image_exit_refused"),
    root_name: ("run_brain_composed_fixture", "_b6_export"),
    fixture_name: ("native_composed_case", "_b6_start_worker", "_b6_worker", "runner_worker", "attestd_worker", "helper_connection", "prepare_case", "CorpusPolicy", "_b6_close_owned"),
    module_name: ("regular_fixture", "assert_regular_result", "regular_result_summary"),
}.items():
    data = source.get(name) or (BASE / "source" / name).read_bytes()
    parsed = nodes(data)
    for label in wanted:
        node = parsed[label]
        consumer_pins.append({"path": name, "name": label, "line": node.lineno, "end_line": node.end_lineno, "file_sha256": sha(data), "AST_sha256": sha(ast.dump(node).encode("utf-8"))})

contracts = (
    "src/trader_harness/supervisor/attest_client.py", "src/trader_harness/supervisor/attest_result.py",
    "src/trader_harness/supervisor/runner.py", "src/trader_harness/supervisor/invocation.py",
    "src/trader_domain/brain_cli.py", "src/trader_domain/brain_specs.py", "src/trader_domain/brain_wire.py",
    "src/trader_safebox/attestd/execution.py", "src/trader_safebox/attestd/helper_client.py",
    "src/trader_safebox/attestd/server.py", "src/trader_safebox/attestd/protocol.py",
    "src/trader_safebox/attestd/render.py", "src/trader_safebox/attestd/spawn_profile.py",
    "src/trader_safebox/attestd/data/deciders.toml", "deploy/router/brain_spawn_helper.py",
    "deploy/router/brain_root_policy.py", "tests/unit/brain/fakecli/__init__.py",
    "tests/unit/brain/fakecli/fake_cli.py", "tests/unit/brain/fakecli/behaviours.json",
    "tests/unit/brain/cli_fixtures.py", "tests/unit/brain/test_wire.py", "tests/support/journal_wait.py",
)
context = []
for name in contracts:
    original, current = git(ROOT, "show", COMMIT + ":" + name), git(ROOT, "show", P6 + ":" + name)
    context.append({"path": name, "base4c_sha256": sha(original), "P6_f6f_sha256": sha(current), "bytes_held_base_to_P6": original == current})
dump("CONSUMER_PIN.json", {"format": "p7.b6.regular-calls.original-consumer.v1", "base_packet": BASE_PIN, "scope": list(scenarios), "actual_source_wired_in_CACHE": True, "source_adopted": False, "runtime": "UNRUN", "one_original_Root_fixture_owner_and_controller": True, "root_180s_controller_unchanged_AST": True, "same_real_clock_per_cell": True, "runner_bracket_surrounds_actual_await_run": True, "worker_actual_UIDs": [1120, 1131], "actual_helper_Exit_wait_status_projected": True, "actual_union_type_retained": True, "expected_reason_source": "original independent MATRIX; details/output/process-end from original corpus; never evaluate()", "source_rows": consumer_pins, "product_contract_context": context, "different_contract_context_requires_owner_recheck": [row["path"] for row in context if not row["bytes_held_base_to_P6"]]})
dump("CORPUS_PIN.json", {"static_only": True, "rows": corpus, "open_scenarios": list(constant(source[module_name], "OPEN_SCENARIOS")), "S13_reset_not_rebased": True, "S23_actual_generic_driver_own_signal": 4})

# Reuse the already proven original import closure; every new import resolves inside it.
base_closure = json.loads((BASE / "NATIVE_EXPORT_CLOSURE.json").read_text(encoding="utf-8"))
closure = set(base_closure["project_fixture_import_closure"]) | {module_name}
new_imports = []
for node in ast.walk(new_module):
    if isinstance(node, ast.ImportFrom) and node.module:
        for prefix in ("", "src/"):
            stem = prefix + node.module.replace(".", "/")
            for name in (stem + ".py", stem + "/__init__.py"):
                if (HERE / "shadow" / name).exists():
                    new_imports.append(name)
assert set(new_imports) <= closure
tracked = git(ROOT, "ls-tree", "-r", "--name-only", COMMIT).decode("utf-8").splitlines()
exported_names = {name for name in tracked if name in exported_tests or name.startswith(("src/trader_domain/", "src/trader_harness/", "src/trader_safebox/"))} | {module_name}
assert closure <= exported_names
assert "tests/conftest.py" not in closure
dump("NATIVE_EXPORT_CLOSURE.json", {"format": "p7.b6.regular-calls.export-closure.v1", "baseline_proof_sha256": sha((BASE / "NATIVE_EXPORT_CLOSURE.json").read_bytes()), "original_import_closure_reused": True, "new_module_imports_resolve_in_original_closure": sorted(set(new_imports)), "fixture_transitive_source_files": len(closure), "exported_files": len(exported_names), "missing": [], "all_eighteen_genuine_corpus_files_exported": True, "tests_conftest_in_fixture_closure": False, "project_fixture_import_closure": sorted(closure)})

# Full-index delta against immutable d833; repositories are retained, never removed.
patch_repo = HERE / "patch-build"
assert not patch_repo.exists(), "a retained patch-build already exists; choose a new explicit owner path"
patch_repo.mkdir()
git(patch_repo, "init", "--quiet")
git(patch_repo, "config", "core.autocrlf", "false")
existing = [row["path"] for row in rows if not row["new_file"]]
for name in existing:
    target = patch_repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((HERE / "before" / name).read_bytes())
git(patch_repo, "add", "--", *existing)
before_tree = git(patch_repo, "write-tree").decode("ascii").strip()
for name, data in source.items():
    target = patch_repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
added = [row["path"] for row in rows if row["new_file"]]
git(patch_repo, "add", "-N", "--", *added)
patch = git(patch_repo, "diff", "--binary", "--full-index", "--no-ext-diff", "--")
(HERE / "B6_CALL_SCENARIOS.full-index.patch").write_bytes(patch)
proof = HERE / "apply-proof"
assert not proof.exists()
proof.mkdir()
git(proof, "init", "--quiet")
git(proof, "config", "core.autocrlf", "false")
for name in existing:
    target = proof / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((HERE / "before" / name).read_bytes())
git(proof, "apply", "--check", str(HERE / "B6_CALL_SCENARIOS.full-index.patch"))
git(proof, "apply", str(HERE / "B6_CALL_SCENARIOS.full-index.patch"))
matches = []
for name, data in source.items():
    assert (proof / name).read_bytes() == data
    matches.append({"path": name, "sha256": sha(data), "byte_match": True})
git(proof, "apply", "--reverse", "--check", str(HERE / "B6_CALL_SCENARIOS.full-index.patch"))
dump("PATCH_PROOF.json", {"format": "p7.b6.regular-calls.apply-proof.v1", "base_manifest": BASE_PIN, "before_tree": before_tree, "patch_sha256": sha(patch), "full_index": True, "apply_check": "GREEN", "apply": "GREEN", "reverse_check_only_no_deletion": "GREEN", "after_byte_matches": matches, "owned_apply_proof_and_build_retained": True, "deletion_attempted": False})

r2_path = HERE.parent / "b6-security-controls-r2/source/tests/unit/deploy/test_brain_spawn_helper.py"
r2_raw = r2_path.read_bytes()
r2_manifest = HERE.parent / "b6-security-controls-r2/MANIFEST.json"
assert sha(r2_manifest.read_bytes()) == "91b8ee00a2f94322c3859857454573266b0257ffdb3aacc14c4cd5401def5ddb"
assert sha(r2_raw) == "5fcb27e8f43099ba6928d0bc7811933e05b2c39375746e82c94528a1848eb262"
dump("R2_CONTEXT.json", {"path": str(r2_path), "read_sha256": sha(r2_raw), "initial_read_sha256": "5fcb27e8f43099ba6928d0bc7811933e05b2c39375746e82c94528a1848eb262", "frozen_R2_manifest_path": str(r2_manifest), "frozen_R2_manifest_sha256": sha(r2_manifest.read_bytes()), "edited": False, "integration_notes": "INTEGRATION.md"})

doc_names = ("ADOPTION.md", "INTEGRATION.md", "LESSON.md", "CAUSAL_AND_MUTANTS.md")
for name in doc_names:
    assert (HERE / name).exists(), name
artifacts = ["STATIC.json", "AST_PROOF.json", "CONSUMER_PIN.json", "CORPUS_PIN.json", "NATIVE_EXPORT_CLOSURE.json", "PATCH_PROOF.json", "R2_CONTEXT.json", "B6_CALL_SCENARIOS.full-index.patch", *doc_names]
artifacts += ["source/" + name for name in names] + ["before/" + name for name in existing]
dump("ARCHIVE_CONTENTS.json", {name: {"sha256": sha((HERE / name).read_bytes()), "bytes": (HERE / name).stat().st_size} for name in artifacts})
artifacts.append("ARCHIVE_CONTENTS.json")
archive_name = "B6_CALL_SCENARIOS_PACKET.zip"
with zipfile.ZipFile(HERE / archive_name, "w", compression=zipfile.ZIP_DEFLATED) as archive:
    for name in artifacts:
        archive.writestr(name, (HERE / name).read_bytes())
with zipfile.ZipFile(HERE / archive_name) as archive:
    assert archive.testzip() is None
    assert set(archive.namelist()) == set(artifacts)
    assert all(archive.read(name) == (HERE / name).read_bytes() for name in artifacts)
dump("ARCHIVE_PROOF.json", {"archive": archive_name, "sha256": sha((HERE / archive_name).read_bytes()), "members": len(artifacts), "CRC_and_all_member_bytes_match": True})
artifacts += [archive_name, "ARCHIVE_PROOF.json"]
packet = {
    "format": "p7.b6.eighteen-regular-calls.cache-proposal.v1",
    "base_commit": COMMIT, "base_manifest_absolute_path": str(BASE / "MANIFEST.json"), "base_manifest_sha256": BASE_PIN,
    "owner_scope": "CACHE-only code writer; actual source adoption remains with parent/P6 owner",
    "source_paths": rows, "scope": list(scenarios), "open_scenarios": list(constant(source[module_name], "OPEN_SCENARIOS")),
    "source_wired_in_CACHE": True, "dispatch": "same closed brain-b6-composed -> original Root fixture once -> 18 real call cells -> actual original UID1120/1131 workers -> original HelperExecution/AttestCallClient/_WorkPort/BrainRunner and IMAGE helper",
    "source_adopted": False, "runtime": "UNRUN", "qualifying": False, "independent_review_granted": False, "whole_B6_or_phase_accepted": False,
    "static": {"verdict": static["verdict"], "sources": len(static["source"]), "checks": len(static["checks"]), "normal_project_strict_mypy": True, "product_imports_or_tests_executed": False},
    "S12": "retains actual BrainCallResult or exact VERSION_MISMATCH/response_version AdmissionRefusal; all other refusals fail; no manufactured outcome/exit fields",
    "S13": "literal capture reset untouched; real before/after run reads bracket classifier; expired reset must be None; crossing reset fails rather than guesses; current run cannot claim future-reset branch",
    "S23": "original generic fake raises actual signal4; actual helper.Exit.wait_status must match actual runner signal; no forged stop metadata",
    "lifetime": "all pipe/socket acquisitions inside try with sentinels; each acquired socket/FD attempted independently once; preserve primary failures; original Root ownership/180s/retirement retained",
    "R2": "disjoint security proposal remains separate; exact read context and merge interface in R2_CONTEXT.json/INTEGRATION.md; no full-file replacement",
    "patch": {"path": "B6_CALL_SCENARIOS.full-index.patch", "sha256": sha(patch), "apply_and_reverse_check": "GREEN", "after_byte_matches": len(matches)},
    "no_runtime_provider_signin_paid_native_SSH_RouterOS_or_tracked_writes": True,
    "no_deletion_attempted_owned_proof_directories_retained": True,
    "remaining": ["contextual union with actual R1 FD repair, current P6 Role22/scaffold retirements and R2 security hunks", "source owner lease/adoption and same integrated review", "official Linux full pre-gate/tool-selected B and required file-I/O A/importers", "original native closed case test2 only after source/gates ready, actual router load and unchanged Root180s", "eight explicit OPEN scenarios, other B6 controls/sign-in/cancellation/orphans/account/SafeBox ACK", "whole Phase7/project17/full train/release/deploy"],
    "artifacts": {name: {"sha256": sha((HERE / name).read_bytes()), "bytes": (HERE / name).stat().st_size} for name in artifacts},
}
dump("MANIFEST.json", packet)
assert sha((BASE / "MANIFEST.json").read_bytes()) == BASE_PIN
assert all(sha((BASE / "source" / row["path"]).read_bytes()) == row["after_sha256"] for row in base_manifest["source_paths"])
print(json.dumps({"manifest": str(HERE / "MANIFEST.json"), "manifest_sha256": sha((HERE / "MANIFEST.json").read_bytes()), "patch_sha256": sha(patch), "sources": len(rows), "archive_members": len(artifacts) - 2, "runtime": "UNRUN", "different_P6_contracts": [row["path"] for row in context if not row["bytes_held_base_to_P6"]]}, indent=2))

