"""Freeze private NEW5/source-static evidence only; original AST scanners, no product import."""

import ast
import dataclasses
import hashlib
import json
import shutil
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = HERE / "source"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
receipt_path = HERE / "statics-v5/receipt.json"
receipt = json.loads(receipt_path.read_bytes())
assert receipt["status"] == "GREEN_SOURCE_STATIC_ONLY"
pins = receipt["source_pins"]
TARGETS = receipt["new_files"]
assert len(TARGETS) == 5
originals = {}
source_pins = {}
for relative, row in pins.items():
    assert sha((SOURCE / relative).read_bytes()) == row["sha256"]
    if relative not in TARGETS:
        assert sha((ROOT / relative).read_bytes()) == row["actual_preimage_sha256"]
        originals[relative] = row["actual_preimage_sha256"]
    else:
        assert not (ROOT / relative).exists()
    source_pins[relative] = row["sha256"]
config = (ROOT / "pyproject.toml").read_bytes()
assert config == (SOURCE / "pyproject.toml").read_bytes()
source_pins["pyproject.toml"] = sha(config)
originals["pyproject.toml"] = sha(config)
frozen = HERE / "frozen-source-v1"
assert not frozen.exists()
for relative, expected in source_pins.items():
    target = frozen / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((SOURCE / relative).read_bytes())
    assert sha(target.read_bytes()) == expected
write(HERE / "source-pins-final-v1.json", source_pins)
write(HERE / "original-raw-dependency-pins-v1.json", originals)
functions = {}
test_forecast = {}
for relative in TARGETS:
    tree = ast.parse((SOURCE / relative).read_bytes(), filename=relative)
    functions[relative] = [{"name": node.name, "line": node.lineno, "end_line": node.end_lineno,
        "whole_AST_sha256": sha(ast.dump(node, include_attributes=False).encode()),
        "assert_atoms": sum(isinstance(child, ast.Assert) for child in ast.walk(node))}
        for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if relative.startswith("tests/"):
        forecasts = []
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
                continue
            amount = 1
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                    assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
                    amount *= len(decorator.args[1].elts)
            forecasts.append({"function": node.name, "AST_forecast_only": amount})
        test_forecast[relative] = forecasts
write(HERE / "source-AST-anchors-v1.json", functions)

# Original scanner sources are copied byte-for-byte. The tests.conftest object
# supplies only PROJECT_ROOT to these source analyzers; it is NOT a runtime
# conftest replacement or a test result. No product module is imported here.
helper_names = ["tests/__init__.py", "tests/architecture/__init__.py",
    "tests/architecture/rules/__init__.py", "tests/architecture/rules/sources.py",
    "tests/architecture/rules/imports.py", "tests/architecture/rules/hygiene.py",
    "tests/architecture/rules/scope.py"]
helper_root = HERE / "original-architecture-helpers"
assert not helper_root.exists()
helpers = {}
for relative in helper_names:
    raw = (ROOT / relative).read_bytes()
    target = helper_root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    helpers[relative] = sha(raw)
assert not any(name.startswith("trader") for name in sys.modules)
sys.path.insert(0, str(helper_root))
stub = types.ModuleType("tests.conftest")
stub.PROJECT_ROOT = SOURCE
sys.modules["tests.conftest"] = stub
from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
from tests.architecture.rules.scope import package_content_findings, scan_scope_law

findings = []
for relative in TARGETS:
    raw = (SOURCE / relative).read_bytes()
    tree = ast.parse(raw, filename=relative)
    for scan in (scan_import_time_state, scan_scope_law):
        findings.extend(dataclasses.asdict(item) for item in scan(tree, relative))
    findings.extend(dataclasses.asdict(item) for item in scan_suppressions(raw.decode("utf-8"), relative))
package_findings = [dataclasses.asdict(item) for item in package_content_findings(
    SOURCE / "src/trader/agent/brain", SOURCE)]
assert not any(name.startswith("trader") for name in sys.modules)
assert not any(SOURCE.rglob("*.pyc"))
for relative, expected in helpers.items():
    assert sha((ROOT / relative).read_bytes()) == expected
write(HERE / "original-architecture-scanner-pins-v1.json", helpers)
architecture = {"source_findings": findings, "new_package_content_findings": package_findings,
    "actual_CFE_S01": "NONCLEAR; private prototype only. No actual exact-child, AR-B-10, source table or phase opening was edited.",
    "metadata_only_conftest": True, "product_imports_collection_functional": 0,
    "original_scanner_raw_exact": True}
write(HERE / "original-HYG-scope-projection-v1.json", architecture)
for relative, expected in source_pins.items():
    assert sha((SOURCE / relative).read_bytes()) == expected
for relative, expected in originals.items():
    assert sha((ROOT / relative).read_bytes()) == expected
allowed = [row for row in findings if row["rule"].startswith("SCOPE-")]
other = [row for row in findings if row not in allowed]
write(HERE / "source-static-proof-v1.json", {
    "source_files_including_original_config": len(source_pins), "NEW_exact5": TARGETS,
    "original_raw_dependencies": len(originals), "original_all_after_exact": True,
    "source_and_frozen_raw_exact": True, "AST_anchors": functions,
    "test_forecast_only_not_collection": test_forecast,
    "forecast_total_not_runtime": sum(row["AST_forecast_only"] for group in test_forecast.values() for row in group),
    "source_scope_findings_expected_pending_formal_opening": allowed,
    "other_source_findings": other,
    "architecture_not_green": True, "no_actual_edits": True,
    "changes_since_early_draft": ["Root-requested exactbool local pending reservation prevents distinct-ID reentry; only owner reservation clears in finally.",
        "C9 supplied budget reapplied after BEGIN, no deadline renewal. Deadline ports cannot donate canonical refusal codes.",
        "Native shape helpers and helper split for strict/style; immutable JournalTerminal prevents donating mutable result DTO to sink."],
})
evidence = {}
for path in sorted(HERE.rglob("*")):
    if not path.is_file() or "mypy-cache" in path.parts or "__pycache__" in path.parts:
        continue
    if path.name in {"source-static-preparation-packet-linux-01a16039-v1.json", "evidence-pins-source-static-v1.json"}:
        continue
    evidence[path.relative_to(HERE).as_posix()] = sha(path.read_bytes())
write(HERE / "evidence-pins-source-static-v1.json", evidence)
basis_names = ["actual-b8-owner-cache5-root-grant-v1.json", "actual-b8-owner-cache5-root-grant-type-addendum-v1.json",
    "actual-b8-owner-integration-contract-linux-01a16039-v1.json"]
basis = {name: sha((HERE.parent / name).read_bytes()) for name in basis_names}
packet = {"status": "CACHE_NEW5_SOURCE_STATIC_ONLY_PENDING_INDEPENDENT_REVIEW_AND_RUNTIME_GRANT",
    "basis": basis, "source_pins": source_pins, "original_raw_dependencies": originals,
    "frozen_snapshot": "frozen-source-v1", "statics_receipt": "statics-v5/receipt.json",
    "statics_receipt_sha256": sha(receipt_path.read_bytes()), "strict_files": 5,
    "evidence_pins_file": "evidence-pins-source-static-v1.json",
    "evidence_pins_sha256": sha((HERE / "evidence-pins-source-static-v1.json").read_bytes()),
    "evidence_files": len(evidence), "forecast_cases_not_collected": sum(row["AST_forecast_only"] for group in test_forecast.values() for row in group),
    "test_forecast": test_forecast, "source_static_history": ["statics-v1 RED", "statics-v2 RED", "statics-v3 GREEN old test epoch", "statics-v4 RED test-style-only", "statics-v5 GREEN final NEW5"],
    "source_scanner_findings": findings, "expected_nonclear_package_findings": package_findings,
    "blocking_outside_cache_scope": ["CFE-S01 child opening/AR-B-10/formal phase tables remain unresolved actual integration work.",
        "B6 trusted bounded link, B7 peer/durable journal correlation, attestd BR-AUTH and L8 original deadline owners remain absent.",
        "A synchronous trusted port must honor supplied timeout; private heap/callback and cross-thread isolation are not claimed.",
        "No READY/STRONG/currentness/provenance/risk/financial authority; no fabricated AI_CALL/ABSTAIN/UTC on local refusal."],
    "semantic_boundaries": ["core-text-pair-v1 is prospective, not a rewrite of historical prompt hashes or final attestd effective CLI bytes.",
        "MarketSHA remains original market subset; fullpack hash includes selfreview and all supplied original sections.",
        "Port/journal/cleanup ordinary refusals are fixed after owned refs cleared; active BaseException identity wins cleanup failures.",
        "Same-owner reentry is reserved; same-ID retry is forbidden even after ambiguous handoff. New owner is not durable replay fencing."],
    "runtime": {"product_imports": 0, "pytest_collection": 0, "functional_runs": 0,
        "old_52_139_87_reruns": 0, "actual_source_modified": False},
    "next": "Root/independent source-static review; only then separate runtime grant for these two NEW modules."}
write(HERE / "source-static-preparation-packet-linux-01a16039-v1.json", packet)
print(json.dumps({"packet_sha256": sha((HERE / "source-static-preparation-packet-linux-01a16039-v1.json").read_bytes()),
    "source_files": len(source_pins), "originals": len(originals), "evidence_files": len(evidence),
    "forecast_only": packet["forecast_cases_not_collected"], "source_findings": findings, "package_findings": package_findings}))
