"""Close cache source/static epoch; no candidate/project import or functional execution."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
LOGICAL = ("tests/architecture/rules/scope.py", "tests/unit/boundary/test_scope_rule.py")
HISTORY = HERE / "history-source-pre-statics-v3"
HISTORY.mkdir(exist_ok=False)
for logical in LOGICAL:
    target = HISTORY / logical
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((HERE / "candidate" / logical).read_bytes())
rule = HERE / "candidate" / LOGICAL[0]
test = HERE / "candidate" / LOGICAL[1]
rule.write_bytes(rule.read_bytes().replace(b"native_list_type = findings.__class__", b"native_list_type: type[object] = findings.__class__"))
test_raw = test.read_bytes()
test_raw = test_raw.replace(b'__slots__ = ("index",)', b'__slots__ = ("marker",)').replace(b"            index: int", b"            marker: int").replace(b"self.index", b"self.marker").replace(b"value.index = index", b"value.marker = index")
test.write_bytes(test_raw)

def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


RUN = HERE / "statics-run0003"
RUN.mkdir(exist_ok=False)
records = []
def execute(name: str, command: list[str], data: bytes | None = None) -> None:
    result = subprocess.run(command, input=data, capture_output=True, check=False)
    for suffix, raw in (("stdout", result.stdout), ("stderr", result.stderr)):
        (RUN / f"{name}.{suffix}.txt").write_bytes(raw)
    records.append({"name": name, "command": command, "input_sha256": hashlib.sha256(data).hexdigest() if data is not None else None, "exit_code": result.returncode, "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(), "stderr_sha256": hashlib.sha256(result.stderr).hexdigest()})

ruff = str(ROOT / ".venv/Scripts/ruff.exe")
for number, logical in enumerate(LOGICAL):
    raw = (HERE / "candidate" / logical).read_bytes()
    execute(f"{number}-check", [ruff, "check", "--no-cache", "--stdin-filename", logical, "-"], raw)
    execute(f"{number}-format-check", [ruff, "format", "--no-cache", "--check", "--stdin-filename", logical, "-"], raw)
command = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--no-incremental", "--cache-dir", str(RUN / "mypy-cache"), "--follow-imports=silent"]
for logical in LOGICAL:
    command.extend(["--shadow-file", logical, str(HERE / "candidate" / logical)])
command.extend(LOGICAL)
execute("strict-mypy-shadow2", command)
receipt = {"records": records, "candidate": [pin(rule), pin(test)], "project_imports_or_runtime": False, "strict_selected_modules": 2, "imported_module_error_reporting": "follow-imports=silent; no all-project mypy claim"}
receipt_path = RUN / "receipt.json"
receipt_path.write_bytes((json.dumps(receipt, indent=2) + "\n").encode())
if any(record["exit_code"] != 0 for record in records):
    print(json.dumps({"status": "STATIC_RED_PRESERVED", "receipt": pin(receipt_path)}))
    raise SystemExit(1)

old_rule = (HERE / "preimages/current" / LOGICAL[0]).read_bytes()
old_test = (HERE / "preimages/current" / LOGICAL[1]).read_bytes()
before = ast.parse(old_rule)
after = ast.parse(rule.read_bytes())
old_function = next(node for node in before.body if isinstance(node, ast.FunctionDef) and node.name == "_stream_findings")
new_function = next(node for node in after.body if isinstance(node, ast.FunctionDef) and node.name == "_stream_findings")
if [ast.dump(node) for node in before.body if node is not old_function] != [ast.dump(node) for node in after.body if node is not new_function]:
    raise RuntimeError("other architecture rule AST changed")
old_lines = old_rule.decode().splitlines(keepends=True)
new_lines = rule.read_bytes().decode().splitlines(keepends=True)
old_source = "".join(old_lines[old_function.lineno - 1:old_function.end_lineno])
new_source = "".join(new_lines[new_function.lineno - 1:new_function.end_lineno])
if rule.read_bytes().decode().replace(new_source, old_source).encode() != old_rule:
    raise RuntimeError("whole rule one-function raw inverse failed")
old_test_ast = ast.parse(old_test)
new_test_ast = ast.parse(test.read_bytes())
old_defs = {node.name: ast.dump(node) for node in old_test_ast.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
new_defs = {node.name: ast.dump(node) for node in new_test_ast.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
if any(new_defs.get(name) != value for name, value in old_defs.items()):
    raise RuntimeError("an original test changed")
old_other_nodes = [ast.dump(node) for node in old_test_ast.body if not isinstance(node, ast.Import | ast.ImportFrom)]
old_named = set(old_defs)
new_other_nodes = [ast.dump(node) for node in new_test_ast.body if not isinstance(node, ast.Import | ast.ImportFrom) and not (isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING") and not (isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) and node.name not in old_named)]
if old_other_nodes != new_other_nodes:
    raise RuntimeError("original test non-import module AST changed")
reference = next(node for node in new_test_ast.body if isinstance(node, ast.FunctionDef) and node.name == "_stream_findings_before_native_empty_bypass")
reference.name = "_stream_findings"
if ast.dump(reference) != ast.dump(old_function):
    raise RuntimeError("reference body differs from original")
source_proof = {
    "status": "CACHE_SOURCE_AND_SELECTED_STATICS_CLEAR_FUNCTIONAL_UNEXECUTED",
    "candidate": [pin(rule), pin(test)],
    "initial_preparation_packet_immutable": pin(HERE / "source-PREP-packet-worker-v1.json"),
    "initial_candidate_history": [pin(HERE / "history-source-pre-statics-v2" / logical) for logical in LOGICAL],
    "intermediate_candidate_history": [pin(HISTORY / logical) for logical in LOGICAL],
    "static_RED_receipts_preserved": [pin(HERE / "statics-run0001/receipt.json"), pin(HERE / "statics-run0002/receipt.json")],
    "final_static_receipt": pin(receipt_path),
    "source_raw_inverse_replace_only_one_function_with_preserved_original": True,
    "all_other_rule_top_level_AST_exact": True,
    "all_original_test_definitions_assertions_decorators_AST_exact": True,
    "original_test_all_non_import_module_nodes_AST_exact_after_removing_new_defs_and_TYPE_CHECKING": True,
    "literal_reference_whole_original_function_AST_exact_name_normalized_only": True,
    "original_assert_count": sum(isinstance(n, ast.Assert) for n in ast.walk(old_test_ast)),
    "new_case_forecast_not_collected": 13,
    "selected_static_results": "Ruff ALL + format each2, strict shadow mypy2 all0. Imported-module diagnostics silent; no whole-tree static claim.",
    "source_repair_delta": "Production annotation erases incompatible static generic parameters of the exact same runtime list class; new-test fixes only imports, concrete fixture factoring, formatting, slot marker naming and annotations. No policy/noqa/threshold exemption.",
    "mechanism_and_limits": json.loads((HERE / "source-proposal-and-inverse-proof-worker-v1.json").read_text(encoding="utf-8"))["mechanism"],
    "runtime_imports_scanner_benchmarks_Clock_probes": 0,
    "adoption_or_runtime_release": False,
}
proof_path = HERE / "final-source-static-proof-worker-v3.json"
proof_path.write_bytes((json.dumps(source_proof, indent=2) + "\n").encode())
evidence_files = [path for directory in (HERE / "preimages", HERE / "history-source-pre-statics-v2", HISTORY, HERE / "statics-run0001", HERE / "statics-run0002", RUN) for path in directory.rglob("*") if path.is_file() and "mypy-cache" not in path.parts]
evidence_files += [rule, test, proof_path, HERE / "source-PREP-packet-worker-v1.json", HERE / "source-proposal-and-inverse-proof-worker-v1.json", HERE / "prepare_source_worker_v1.py", HERE / "run_source_statics_worker_v1.py", HERE / "finish_statics_worker_v2.py", Path(__file__).resolve()]
manifest = HERE / "final-source-static-evidence-pins-worker-v3.json"
manifest.write_bytes((json.dumps({"pins": [pin(path) for path in sorted(set(evidence_files))]}, indent=2) + "\n").encode())
packet = {"status": source_proof["status"], "candidate": source_proof["candidate"], "proof": pin(proof_path), "evidence_manifest": pin(manifest), "evidence_count": len(set(evidence_files)), "functional_cases_passed_or_collected": 0, "actual_source_docs_memory_git_sync_router_modified": False, "root_and_different_peer_review_then_explicit_functional_release_required": True}
packet_path = HERE / "final-source-static-packet-worker-v3.json"
packet_path.write_bytes((json.dumps(packet, indent=2) + "\n").encode())
print(json.dumps({"packet": pin(packet_path), "candidate": packet["candidate"], "checks_all0": True}))
