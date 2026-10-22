"""Independent preparation-only NEW5 artifact review; no product/tool execution."""

import ast
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PARENT = HERE.parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(value):
    return ast.dump(value, include_attributes=False)


packet_path = HERE / "packet.json"
assert sha(packet_path) == "ceb56b9db2a48224cd46bbb17f88032ffda5c9f9586ea143c4cd2749ab7a0ffe"
packet = read(packet_path)
assert len(packet["evidence_pins"]) == 151 and len(packet["external_pins"]) == 37
for relative, expected in packet["evidence_pins"].items():
    path = HERE / relative
    assert path.resolve().is_relative_to(HERE) and sha(path) == expected, relative
for relative, expected in packet["external_pins"].items():
    path = ROOT / relative
    assert path.resolve().is_relative_to(ROOT / ".cache") and sha(path) == expected, relative
pins = read(HERE / "pins.json")
assert pins == packet["source31_pins"] and len(pins) == 31
assert len(packet["base26_raw_exact"]) == 26
new5 = {row["path"]: row["sha256"] for row in packet["candidate5_for_future_root_claim"]}
assert len(new5) == 5 and set(new5).isdisjoint(packet["base26_raw_exact"])
assert set(new5) | set(packet["base26_raw_exact"]) == set(pins)
for relative, expected in pins.items():
    assert sha(HERE / "source" / relative) == expected
assert not (HERE / "source/src/trader_harness").exists()
origins = read(HERE / "origins.json")
for relative, origin in packet["base26_raw_exact"].items():
    assert sha(ROOT / origin["path"]) == origin["sha256"] == pins[relative]
    assert (HERE / "source" / relative).read_bytes() == (ROOT / origin["path"]).read_bytes()
    assert sha(ROOT / relative) == pins[relative]
assert all(not (ROOT / name).exists() for name in new5)
assert not (ROOT / "src/trader_harness/providers/dispatch.py").exists()

ast_rows = {}
for relative in list(new5)[:2]:
    old = PARENT / "source" / relative
    new = HERE / "source" / relative
    assert new.read_bytes() == old.read_bytes().replace(b'"""Cache-only ', b'"""', 1)
    old_tree, new_tree = ast.parse(old.read_bytes()), ast.parse(new.read_bytes())
    assert ast.get_docstring(old_tree).removeprefix("Cache-only ") == ast.get_docstring(new_tree)
    new_tree.body[0] = old_tree.body[0]
    assert dump(new_tree) == dump(old_tree)
    ast_rows[relative] = {"whole_AST_inverse_docstring_exact": True, "raw_exact_except_first_prefix": True}

total_functions = total_asserts = 0
for relative in list(new5)[2:4]:
    old_tree = ast.parse((PARENT / "source" / relative).read_bytes())
    new_tree = ast.parse((HERE / "source" / relative).read_bytes())
    reverse = deepcopy(new_tree)
    changes = 0
    for node in ast.walk(reverse):
        if isinstance(node, ast.ImportFrom) and node.module == "tests.unit.brain.provider_dispatch_fixture":
            assert node.level == 0 and [(n.name, n.asname) for n in node.names] == [("dispatch_role_once", None)]
            node.module = "trader_harness.providers.dispatch"
            changes += 1
    assert changes == 1
    def normal(tree):
        imports = sorted([node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))], key=dump)
        rest = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
        return dump(ast.Module(body=imports + rest, type_ignores=tree.type_ignores))
    assert normal(reverse) == normal(old_tree)
    old_functions = [node for node in old_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")]
    new_functions = [node for node in new_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")]
    assert [dump(node) for node in old_functions] == [dump(node) for node in new_functions]
    old_asserts = Counter(dump(node) for node in ast.walk(old_tree) if isinstance(node, ast.Assert))
    new_asserts = Counter(dump(node) for node in ast.walk(new_tree) if isinstance(node, ast.Assert))
    assert old_asserts == new_asserts
    total_functions += len(new_functions)
    total_asserts += sum(new_asserts.values())
    ast_rows[relative] = {"whole_AST_reverse_import_and_sort_exact": True, "test_functions": len(new_functions), "asserts": sum(new_asserts.values()), "all_decorators_helpers_parameters_bodies_exact": True}
assert (total_functions, total_asserts) == (46, 146)
fixture = HERE / "source/tests/unit/brain/provider_dispatch_fixture.py"
assert sha(fixture) == "8fa028aa3d14f52f8e0d6819f1ea70a79216a60c5891b1e49b7edc5426d3d168"
assert fixture.read_bytes() == (PARENT / "source/src/trader_harness/providers/dispatch.py").read_bytes()
assert not any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_") for node in ast.walk(ast.parse(fixture.read_bytes())))
ast_rows["tests/unit/brain/provider_dispatch_fixture.py"] = {"raw_exact_dispatch87": True, "standalone_test_functions": 0}

modules = {}
for relative in pins:
    if not relative.endswith(".py"):
        continue
    parts = Path(relative).with_suffix("").parts
    if parts[0] == "src":
        parts = parts[1:]
    if parts[-1] == "__init__":
        parts = parts[:-1]
    modules[".".join(parts)] = relative
project_roots = {"trader", "trader_domain", "trader_harness", "trader_ctl", "trader_shim", "trader_lab", "trader_safebox", "trader_dash", "tests"}
project_imports = []
for name, relative in modules.items():
    tree = ast.parse((HERE / "source" / relative).read_bytes())
    for node in ast.walk(tree):
        choices = ([alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
        for imported in choices:
            if imported.split(".", 1)[0] not in project_roots:
                continue
            assert imported in modules, (relative, imported)
            if relative.startswith("src/"):
                assert imported == "trader_domain" or imported.startswith("trader_domain.")
            assert not imported.startswith("trader_harness")
            project_imports.append([relative, node.lineno, imported])

raws = {}
receipts = {}
for folder, label in [("run0001", "statics"), ("run0002", "production-import-B")]:
    run = HERE / "runs" / folder
    receipt = receipts[folder] = read(run / "receipt.json")
    actual = {p.relative_to(run / "source").as_posix(): sha(p) for p in (run / "source").rglob("*") if p.is_file()}
    assert actual == receipt["source_before"] == receipt["source_after"] == pins
    assert receipt["exit"] == 0 and receipt["platform"] == "linux/amd64" and receipt["network"] == "none"
    assert receipt["image"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
    assert receipt["root_project_mount"] is False and receipt["account_mounts"] is False
    command = receipt["command"]
    assert command[:2] == ["docker", "run"] and "--read-only" in command and "--pull=never" in command
    assert command[command.index("--user") + 1] == "1000:1000" and command[command.index("--memory") + 1] == "512m"
    mounts = [command[i + 1] for i, word in enumerate(command) if word == "--mount"]
    assert len(mounts) == 2 and all(str(run) in mount and mount.endswith(",readonly") for mount in mounts)
    assert (run / "run_inner.py").read_bytes() == (HERE / "run_inner.py").read_bytes()
    stdout, stderr = [(run / (label + "." + channel + ".txt")).read_bytes() for channel in ("stdout", "stderr")]
    assert hashlib.sha256(stdout).hexdigest() == receipt["stdout_sha256"]
    assert hashlib.sha256(stderr).hexdigest() == receipt["stderr_sha256"] and stderr == b""
    records = [json.loads(line.removeprefix("CANONICAL_RESULT ")) for line in stdout.decode("utf-8").splitlines() if line.startswith("CANONICAL_RESULT ")]
    assert records == [receipt["proof"]]
    assert receipt["proof"]["source_pins"] == pins
    assert receipt["proof"]["machine"] == "x86_64" and receipt["proof"]["uid"] == 1000
    assert receipt["proof"]["python"].startswith("3.14.8 ") and receipt["proof"]["home"] == "/home/tester"
    raws[folder] = {"stdout": receipt["stdout_sha256"], "stderr": receipt["stderr_sha256"]}
static = receipts["run0001"]["proof"]
assert len(static["tools"]) == 3 and [tool["exit"] for tool in static["tools"]] == [0, 0, 0]
assert static["architecture_findings"] == static["scanner_exemptions_or_grants"] == []
for tool in static["tools"]:
    assert tool["command"][-5:] == list(new5)
    for channel in ("stdout", "stderr"):
        assert hashlib.sha256(tool[channel].encode("utf-8")).hexdigest() == tool[channel + "_sha256"]
assert "--strict" in static["tools"][2]["command"]
for relative, expected in static["architecture_helper_pins"].items():
    assert sha(ROOT / relative) == expected
    assert sha(HERE / "runs/run0001/architecture-helpers" / relative) == expected
runtime = receipts["run0002"]
proof = runtime["proof"]
assert proof["kind"] == "production-import-only-B" and proof["leg"] == "B" and proof["utf8_mode"] == 1
assert proof["tests_executed"] == proof["cases"] == 0 and proof["test_modules_or_fixture_loaded"] is False
prod = runtime["production_import_proof"]
assert prod == proof["production_import"] == packet["production_import_only"]["proof"]
for key in ("no_harness_or_core_or_tests_loaded", "single_error_class_and_function_binding", "shared_original_B1_B2_classes_and_policy_defaults", "canonical_class_module_names"):
    assert prod[key] is True
raw = (HERE / "runs/run0002/production-import-B.stdout.txt").read_text(encoding="utf-8")
import_records = [json.loads(line.removeprefix("CANONICAL_IMPORT_RESULT ")) for line in raw.splitlines() if line.startswith("CANONICAL_IMPORT_RESULT ")]
assert import_records == [prod] and " passed in " not in raw
inner = (HERE / "run_inner.py").read_text(encoding="utf-8")
assert "pytest" not in inner and "xml.etree" not in inner
assert 'assert not (root / "src/trader_harness").exists()' in inner
assert 'tests_executed": 0' in inner and 'test_modules_or_fixture_loaded": False' in inner
provenance = read(HERE / "harness-provenance.json")
assert provenance["inner_sha256"] == sha(HERE / "run_inner.py")
assert provenance["host_sha256"] == sha(HERE / "run_linux.py")
assert provenance["parent_inner_sha256"] == sha(PARENT / "run_inner.py")
assert provenance["parent_host_sha256"] == sha(PARENT / "run_linux.py")
assert sha(PARENT / "packet.json") == "a41a2d74dcf31b5ae907b7fbb96ffeae0edd74bb0274f0f3e0a7fcf1f809537f"

report = {
    "status": "CLEAR_CACHE_NEW5_PREPARATION_ONLY_STATICS5_AND_FRESH_PRODUCTION_IMPORT_ZERO_TESTS",
    "reviewer": "/root/r11_feasibility",
    "packet_sha256": sha(packet_path), "evidence_pins_checked": 151, "external_pins_checked": 37,
    "candidate5": new5, "source31_and_both_run_snapshots_exact": True, "base26_original_and_actual_exact_now": True,
    "independent_inverse_AST": ast_rows, "all_original_test_functions": total_functions, "all_original_assertions": total_asserts,
    "literal_project_imports_resolved": project_imports, "harness_modules_in_candidate_closure": [],
    "statics": {"receipt_sha256": sha(HERE / "runs/run0001/receipt.json"), "ruff_check": 0, "ruff_format_check": 0, "strict_mypy5": 0, "original_HYG_scope_findings": [], "exemptions": []},
    "production_import_only": {"receipt_sha256": sha(HERE / "runs/run0002/receipt.json"), "platform": "linux/amd64", "python": "3.14.8", "leg": "B", "cases": 0, "tests_executed": 0, "test_modules_or_fixture_loaded": False, "canonical_classes_functions_defaults_shared_originals": True},
    "raw_hashes": raws,
    "harness_review": "Complete host and frozen inner read; isolated immutable image, two cache read-only mounts, no root/account/network mounts. Parent test/JUnit branch removed entirely; no pytest import or execution remains. Original pinned HYG/scope helpers use only PROJECT_ROOT metadata projection. No actual conftest executed.",
    "findings": [], "review_operations": "Read-only candidate/source/raw review and stdlib hash/AST/metadata comparisons. No product import, tool/Docker/test/model/network rerun, actual source or shared document/memory edit.",
    "actual_adoption": False, "actual138_pass": False, "canonical_cache33_transferred_to_new5": False,
    "old87_runtime_reexecution": False, "whole_or_full_R11_acceptance": False,
    "boundary": "Root must separately claim/adopt and observe the actual complete test modules and normal whole gate. This cache zero-test import proof establishes namespace closure, not behavior, B6/B7/B8 application/READY/STRONG/clock/journal/risk/ENTRY authority. Current native-quality whole RED remains RED."
}
target = HERE / "completed-preparation-independent-peer-r11-v1.json"
assert not target.exists()
target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": target.relative_to(ROOT).as_posix(), "sha256": sha(target), "status": report["status"]}))
