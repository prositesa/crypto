"""Final independent source/static artifact review only; no product import/tests."""

import ast
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(node):
    return ast.dump(node, include_attributes=False)


packet_path = HERE / "candidate6-static-preparation-packet-01a16039.json"
assert sha(packet_path) == "36d9f35c194112bb7d8ecf3ebe11551bd6deefb62092252d1a9685579147ce7a"
packet = read(packet_path)
manifest_path = HERE / packet["evidence_manifest"]["path"]
assert sha(manifest_path) == "743621d55828e2a7d40127d86ea6b7d2ce330661cec89595bab94a791945a167"
evidence = read(manifest_path)
assert len(evidence) == len({row["path"] for row in evidence}) == 218
for row in evidence:
    path = HERE / row["path"]
    assert path.resolve().is_relative_to(HERE)
    assert sha(path) == row["sha256"] and path.stat().st_size == row["bytes"], row["path"]
source6 = packet["paths6_pins"]
assert len(source6) == 6 and source6["src/trader/marketdata/publisher.py"] == "c71dae3eaee5c3ab659758811c28467aa222652f0851576279f919590fab8369"
assert source6["tests/unit/ctl/test_native_quality_operation_binding.py"] == "d2423ba87fa5d7b041f3ca213941b76b522a0fffb026ca3bd7eba68d35cc764f"
for name, expected in source6.items():
    assert sha(HERE / "candidate6" / name) == sha(HERE / packet["frozen_source6_snapshot"] / name) == expected
for name, expected in packet["preimage5_pins"].items():
    assert sha(ROOT / name) == expected
assert not (ROOT / "tests/unit/ctl/test_native_quality_operation_binding.py").exists()
own_proof_path = HERE / "source5-independent-inverse-AST-final-typed-r11-v2.json"
assert sha(own_proof_path) == "6f10d4824a05e754c119ccb41aabef688b693ef6843311f61114a1e67c7aa335"
own_proof = read(own_proof_path)
assert own_proof["candidate5_pins"] == {name: source6[name] for name in own_proof["candidate5_pins"]}

new_test_path = "tests/unit/ctl/test_native_quality_operation_binding.py"
initial = HERE / "test-epoch0003-before-strengthening/test_native_quality_operation_binding.py"
assert sha(initial) == "85f76f706108e62270923cb76d3f64a3182ca9b00c280f84f6991b6631b160c4"
old_tree = ast.parse(initial.read_bytes())
new_tree = ast.parse((HERE / "candidate6" / new_test_path).read_bytes())
reverse = deepcopy(new_tree)
descriptor_test = next(node for node in reverse.body if isinstance(node, ast.FunctionDef) and node.name == "test_lower_native_dispatch_refuses_descriptor_without_get")
reverse.body.remove(descriptor_test)
badkind = next(node for node in reverse.body if isinstance(node, ast.FunctionDef) and node.name == "test_nonfunction_metadata_refuses_without_call_protocol")
parameters = badkind.decorator_list[0].args[1]
assert [node.value for node in parameters.elts] == [0, 1, 2, 3]
parameters.elts.pop(0)
positive_old = next(node for node in old_tree.body if isinstance(node, ast.FunctionDef) and node.name == "test_original_registered_positive_reads_metadata_only_outside_cas")
positive_new = next(node for node in reverse.body if isinstance(node, ast.FunctionDef) and node.name == positive_old.name)
for variable, module in (("original_publisher", "publisher_module"), ("original_controller", "controller")):
    old_assignment = next(node for node in positive_old.body if isinstance(node, ast.Assign) and node.targets[0].id == variable)
    index = next(i for i, node in enumerate(positive_new.body) if isinstance(node, ast.Assign) and node.targets[0].id == variable)
    value = positive_new.body[index].value
    assert isinstance(value, ast.Call) and value.func.id == "cast"
    assert value.args[0].value == "Callable[[], _NativeQualityOperations]"
    assert ast.unparse(value.args[1]) == f"vars({module})['_READ_NATIVE_QUALITY_OPERATIONS']"
    positive_new.body[index] = deepcopy(old_assignment)
type_block = next(node for node in reverse.body if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING")
assert len(type_block.body) == 1 and isinstance(type_block.body[0], ast.ImportFrom)
assert type_block.body[0].module == "collections.abc" and [name.name for name in type_block.body[0].names] == ["Callable"]
reverse.body.remove(type_block)
typing_import = next(node for node in reverse.body if isinstance(node, ast.ImportFrom) and node.module == "typing")
typing_import.names = [name for name in typing_import.names if name.name != "TYPE_CHECKING"]
assert dump(reverse) == dump(old_tree)
initial_asserts = Counter(dump(node) for node in ast.walk(old_tree) if isinstance(node, ast.Assert))
final_asserts = Counter(dump(node) for node in ast.walk(new_tree) if isinstance(node, ast.Assert))
assert not initial_asserts - final_asserts
utility = ROOT / ".cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1/audit_combined_full_01a16039.py"
assert sha(utility) == "58fb83307bca1b3b88114d7e4a06b097da2b22f26cf7ed24c658e6edd8ed3814"
count_cases = runpy.run_path(str(utility), run_name="AST_only_count_utility")["count_cases"]
assert count_cases(HERE / "candidate6" / new_test_path) == (16, [])
assert len([node for node in new_tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]) == 8

raw_pins = {}
history = {}
for folder, exits in (("run0001", [0, 0, 1]), ("run0002", [1, 0, 0]), ("run0003", [0, 0, 0])):
    run = HERE / "statics" / folder
    receipt = read(run / "receipt.json")
    stdout, stderr = (run / "stdout.txt").read_bytes(), (run / "stderr.txt").read_bytes()
    assert hashlib.sha256(stdout).hexdigest() == receipt["stdout_sha256"]
    assert hashlib.sha256(stderr).hexdigest() == receipt["stderr_sha256"] and stderr == b""
    records = [json.loads(line.removeprefix("STATIC6_RESULT ")) for line in stdout.decode("utf-8").splitlines() if line.startswith("STATIC6_RESULT ")]
    assert records == [receipt["proof"]]
    proof = receipt["proof"]
    assert [tool["exit"] for tool in proof["tools"]] == exits
    assert receipt["exit"] == int(any(exits))
    assert proof["original_HYG_scope_findings"] == proof["scanner_exemptions_or_grants"] == []
    assert proof["functional_tests_executed"] == receipt["functional_tests_executed"] == 0 and proof["product_runtime_imports"] is False
    for tool in proof["tools"]:
        for channel in ("stdout", "stderr"):
            assert hashlib.sha256(tool[channel].encode("utf-8")).hexdigest() == tool[channel + "_sha256"]
    raw_pins[folder] = {"receipt": sha(run / "receipt.json"), "stdout": receipt["stdout_sha256"], "stderr": receipt["stderr_sha256"]}
    history[folder] = {"exit": receipt["exit"], "tool_exits": exits, "source6_pins": receipt["source6_pins"]}
    if folder == "run0001":
        assert len([line for line in proof["tools"][2]["stdout"].splitlines() if ": error:" in line]) == 3
    elif folder == "run0002":
        assert "typing-only-standard-library-import: Move standard library import `collections.abc.Callable` into a type-checking block" in proof["tools"][0]["stdout"]
    else:
        final = receipt
        assert sha(run / "receipt.json") == "c25fa2cef89838c141ae192349629c0bd34acdeccd15cdfac9a55d6bdef28ffd"
        assert receipt["source6_pins"] == source6 and receipt["assembly_after_exact"]
        manifest = read(run / "manifest.json")
        assembly = {path.relative_to(run / "assembly").as_posix(): sha(path) for path in (run / "assembly").rglob("*") if path.is_file()}
        assert len(manifest) == 758 and manifest == receipt["assembly_pins"] == assembly
        base = receipt["base_readonly_static_assembly_pins"]
        assert len(base) == 757 and all(sha(ROOT / name) == expected for name, expected in base.items())
        assert manifest == base | source6
        assert read(run / "targets.json") == sorted(source6)
        for tool in proof["tools"]:
            assert tool["command"][-6:] == sorted(source6)
        assert "--strict" in proof["tools"][2]["command"] and "--follow-imports=silent" in proof["tools"][2]["command"]
        assert receipt["image"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
        command = receipt["command"]
        assert command[:2] == ["docker", "run"] and "--pull=never" in command and "--read-only" in command
        assert command[command.index("--network") + 1] == "none" and command[command.index("--user") + 1] == "1000:1000"
        mounts = [command[i + 1] for i, item in enumerate(command) if item == "--mount"]
        assert len(mounts) == 2 and all(str(run) in mount and mount.endswith(",readonly") for mount in mounts)
        assert proof["python"].startswith("3.14.8 ") and proof["machine"] == "x86_64" and proof["uid"] == 1000
        assert proof["HOME"] == "/home/tester" and receipt["root_project_or_account_mount"] is False
        inner = (run / "run_inner.py").read_text(encoding="utf-8")
        assert "pytest" not in inner and 'metadata.PROJECT_ROOT=root' in inner
        assert 'assert not any(n=="trader"' in inner
        for name in ("tests/architecture/rules/hygiene.py", "tests/architecture/rules/scope.py", "tests/architecture/rules/sources.py", "tests/architecture/rules/imports.py"):
            assert manifest[name] == sha(ROOT / name)

for name, expected in source6.items():
    assert sha(HERE / "candidate6" / name) == sha(HERE / "frozen-source6" / name) == expected
out = {
    "status": "CLEAR_CACHE_FINAL_SOURCE6_STATIC_PREPARATION_FOR_ROOT_ACTUAL_SCOPE_REVIEW_ONLY",
    "reviewer": "/root/r11_feasibility", "packet_sha256": sha(packet_path), "evidence218_manifest_sha256": sha(manifest_path), "evidence_entries_checked": 218,
    "candidate6_pins": source6, "actual_selected_preimages5_exact_now": True, "frozen_candidate6_exact": True,
    "own_full_inverse_AST_source5_sha256": sha(own_proof_path),
    "source_review": [
        "Read full production4 diff and old cleanup fixture diff against actual originals. Existing full modules restore exactly under own closed declared dependency wiring/doc11/typealias/fixture normalization; SourceOperations, controller3 fields, original root-current/claimed/cleanup/store CAS and mathematical/source time/history behavior remain exact.",
        "Runtime first bind precedes all self/registry/link/source callbacks inside original bind. Metadata cell stores only native class/function identities under its private Lock; exact repeated identities are idempotent, conflict refuses without donor invocation. Metadata alone carries no source world/readiness/financial facts.",
        "Publisher reads metadata off-lock, retains the same typed RUN alias before raw-vars identity checks, then invokes that original function. Risk reads metadata once before copies/CAS, verifies native kind/raw class function identities before held lease/validator calls; retains the initial lease[1] predicate. No new callback or metadata Lock read is added under publication CAS.",
        "Risk cleanup invokes initial held lease[4] off-lock. Existing cleanup failure test rewires only discard action factory while retaining all assertions, atomic winner/history, free publication Lock, seen1 and candidateNone. End fault remains original _NQ_END.",
        "All six reverse admin imports, including TYPE_CHECKING imports, are removed by actual downward L0 wiring; no dynamic import, architecture allowance, grant, source limit or financial oracle change hides them."
    ],
    "NEW_test_review": {"final_sha256": source6[new_test_path], "initial85f_inverse_AST_exact_except": ["initial bad-kind position0", "new two-case descriptor-control function", "two typed vars-reader aliases and TYPE_CHECKING-only Callable import"], "all_initial_assertions_preserved": True, "families_static": 8, "cases_forecast_only": 16, "collected_or_executed": 0, "meaningful_controls": "Empty/idempotent/conflicting metadata, foreign class/callable refusal, real original bind conflict before registry/link callbacks, positive real publication, raw-class function and descriptor donor refusal, off-CAS reader instrumentation and original store AST boundary. Controller helper probes use sentinel invocation/completion to exercise metadata guard; they are not represented as complete valid publication negative cases."},
    "statics": {"receipt_sha256": raw_pins["run0003"]["receipt"], "ruff_check6": 0, "ruff_format6": 0, "mypy_strict6_follow_imports_silent": 0, "HYG_scope_findings": [], "exemptions": [], "source_base757_final_assembly758_all_bytes_checked": True, "image": final["image"], "functional_tests": 0, "product_runtime_imports": False},
    "preserved_static_RED_epochs": history, "raw_pins": raw_pins,
    "review_operations": "Artifact/source inspection and stdlib AST/hash comparisons only; no product import, runtime/collection, tools/Docker/model/network rerun or actual/shared docs/memory/Git edits.",
    "findings": [], "actual_adoption": False, "functional_or_collection_acceptance": False, "whole_or_full_R11_acceptance": False,
    "limits": "Root owns published actual claim/adoption and one actual focused verification, then the normal whole gate. Original native-quality whole RED remains preserved. No arbitrary Python closure/global mutation isolation, source authority from metadata, native UTC consumer/pair compiler/69/effective18P/ENTRY or economic acceptance is claimed.",
    "auditor_sha256": sha(Path(__file__))
}
target = HERE / "candidate6-final-source-statics-independent-peer-r11-v2.json"
assert not target.exists()
target.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": target.relative_to(ROOT).as_posix(), "sha256": sha(target), "status": out["status"]}))
