"""IR07 production-only source/static qualification; no native test imports or Git."""

import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/observation-refresh-v1")
OUT = BASE / "repair-c7bef1b87"
PRODUCTION = "deploy/router/brain_startup.py"
TEST = "tests/unit/deploy/test_brain_startup.py"
OLD_PRODUCTION = "7944714223bdcc7500ce5428fe1c020d53edc1eef7b08e66d2a6ac256ae177c9"
FROZEN_TEST = "207d1124a01b09f04f2abbe4e66c43faba60e2e6f063883a74e8ff590f7c016c"
CASES = ["read", "content", "mode", "inode", "symlink", "removed"]
FIELDS = ["st_dev", "st_ino", "st_uid", "st_gid", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns"]
BASELINE = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/dependency-integration-20261030/native-first/P6-OBSERVATION-BASELINE-7e9")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def functions(module: ast.Module) -> dict[str, ast.FunctionDef]:
    return {node.name: node for node in module.body if isinstance(node, ast.FunctionDef)}


def publication_guard(function: ast.FunctionDef, name: str) -> ast.BoolOp:
    found = []
    for node in ast.walk(function):
        if isinstance(node, ast.If) and isinstance(node.test, ast.BoolOp) and isinstance(node.test.op, ast.Or):
            if name in ast.dump(node.test):
                found.append(node.test)
    if len(found) != 1 or len(found[0].values) != 2:
        raise RuntimeError("unexpected publication fence structure")
    return found[0]


def main() -> None:
    source = (ROOT / PRODUCTION).read_bytes()
    test = (ROOT / TEST).read_bytes()
    old = (BASE / "preimage" / PRODUCTION).read_bytes()
    if sha(old) != OLD_PRODUCTION:
        raise RuntimeError("preimage identity changed")
    original_test = (BASE / "test-only-207d1124a01b09f0/source" / TEST).read_bytes()
    if sha(test) != FROZEN_TEST or test != original_test:
        raise RuntimeError("frozen diagnostic/old tests changed")
    if b"\r" in source or not source.endswith(b"\n"):
        raise RuntimeError("production must remain UTF8+LF")
    before = ast.parse(old.decode("utf-8"))
    after = ast.parse(source.decode("utf-8"))
    old_functions = functions(before)
    new_functions = functions(after)
    if new_functions.keys() - old_functions.keys() != {"_target_identity"}:
        raise RuntimeError("unexpected production helper")
    for name, node in old_functions.items():
        if name != "_publish" and ast.dump(node) != ast.dump(new_functions[name]):
            raise RuntimeError("another production function changed: " + name)
    old_other = [ast.dump(node) for node in before.body if not isinstance(node, ast.FunctionDef) or node.name != "_publish"]
    new_other = [ast.dump(node) for node in after.body if not isinstance(node, ast.FunctionDef) or node.name not in {"_publish", "_target_identity"}]
    if old_other != new_other:
        raise RuntimeError("other production code/imports/constants changed")
    old_guard = publication_guard(old_functions["_publish"], "current")
    normalized = copy.deepcopy(new_functions["_publish"])
    new_guard = publication_guard(normalized, "_target_identity")
    if ast.dump(new_guard.values[1]) != ast.dump(old_guard.values[1]):
        raise RuntimeError("directory fence changed")
    expected = ast.parse("_target_identity(current) != _target_identity(old)", mode="eval").body
    if ast.dump(new_guard.values[0]) != ast.dump(expected):
        raise RuntimeError("target identity comparison is not exact")
    new_guard.values[0] = copy.deepcopy(old_guard.values[0])
    if ast.dump(normalized) != ast.dump(old_functions["_publish"]):
        raise RuntimeError("publication changed outside the one comparison")
    identity = new_functions["_target_identity"]
    if len(identity.body) != 3 or not isinstance(identity.body[1], ast.If) or not isinstance(identity.body[2], ast.Return):
        raise RuntimeError("explicit absent-target semantics required")
    if ast.dump(identity.body[1]) != ast.dump(ast.parse("if info is None:\n    return None").body[0]):
        raise RuntimeError("None target semantics changed")
    returned = identity.body[2].value
    if not isinstance(returned, ast.Tuple) or [node.attr for node in returned.elts if isinstance(node, ast.Attribute)] != FIELDS or len(returned.elts) != len(FIELDS):
        raise RuntimeError("identity field lost or atime workaround introduced")
    test_ast = ast.parse(test.decode("utf-8"))
    test_functions = functions(test_ast)
    selector = TEST + "::test_observation_publisher_refuses_actual_nonroot_ancestry_before_writing"
    if selector.split("::")[1] not in test_functions:
        raise RuntimeError("literal ordinary selector absent")
    constants = {node.targets[0].id: ast.literal_eval(node.value) for node in test_ast.body if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    if list(constants["_REFRESH_CASES"]) != CASES:
        raise RuntimeError("native case ABI changed")
    for node in ast.walk(test_ast):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
            names = ast.literal_eval(node.args[0])
            if isinstance(names, str):
                names = names.split(",")
            if any(name.strip() == "request" for name in names):
                raise RuntimeError("reserved pytest parameter")
    baseline_raw = (BASELINE / "raw.log").read_bytes()
    baseline_bytes = (BASELINE / "result.json").read_bytes()
    baseline = json.loads(baseline_bytes)
    if sha(baseline_raw) != "0d8e16d6fec26f02c5cb3aaf7f848b07f2901f8ac4afd54dd6916395f91922ca" or baseline["log_sha256"] != sha(baseline_raw):
        raise RuntimeError("original native failure raw changed")
    if baseline["state"] != "CONFIRMED_NATIVE_DEFECT_BASELINE" or baseline["qualified"] or not baseline["baseline_confirmed"] or baseline["exit"] != 1:
        raise RuntimeError("original native failure truth changed")
    reports = {report["case"]: report for report in baseline["reports"]}
    if list(reports) != CASES or reports["read"]["status"] != "ROOT_OBSERVATION_REFRESH_FAILED" or any(reports[case]["status"] != "ROOT_OBSERVATION_REFRESH_PASS" for case in CASES[1:]):
        raise RuntimeError("wrong actual baseline control cohort")
    evidence = reports["read"]["evidence"]
    observed_before = dict(evidence["before"])
    observed_after = dict(evidence["interleaved"])
    if evidence["reader_uid"] != 1131 or evidence["reader_wait_status"] != 0:
        raise RuntimeError("genuine runner read not retained")
    if observed_before.pop("atime_ns") != 0 or observed_after.pop("atime_ns") <= 0 or observed_before != observed_after:
        raise RuntimeError("actual baseline is not atime-only")
    version = OUT / ("source-" + sha(source)[:16])
    version.mkdir(exist_ok=True)
    for prefix, name, data in [("before", PRODUCTION, old), ("source", PRODUCTION, source), ("source", TEST, test)]:
        target = version / prefix / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() != data:
            raise RuntimeError("evidence collision")
        target.write_bytes(data)
    input_names = ["deploy/router/brain_spawn_helper.py", "deploy/router/brain_root_policy.py", "pyproject.toml"]
    inputs = {name: (ROOT / name).read_bytes() for name in input_names}
    commands = [
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--check", "--cache-dir", str(OUT / "ruff-cache"), PRODUCTION],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "check", "--cache-dir", str(OUT / "ruff-cache"), PRODUCTION],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-m", "mypy", "--cache-dir", str(OUT / "mypy-cache"), PRODUCTION],
    ]
    checks = []
    for index, command in enumerate(commands):
        result = subprocess.run(command, cwd=ROOT, check=False, capture_output=True)
        raw = result.stdout + result.stderr
        log = version / (str(index) + ".txt")
        log.write_bytes(raw)
        checks.append({"argv": command, "exit": result.returncode, "raw": str(log), "sha256": sha(raw)})
        if result.returncode:
            (version / "failed-static.json").write_text(json.dumps({"source_sha256": sha(source), "checks": checks}, indent=2), encoding="utf-8")
            print(raw.decode("utf-8"))
            raise SystemExit(result.returncode)
    for name, data in {PRODUCTION: source, TEST: test, **inputs}.items():
        if (ROOT / name).read_bytes() != data:
            raise RuntimeError("source/input changed during qualification: " + name)
    if (BASELINE / "raw.log").read_bytes() != baseline_raw or (BASELINE / "result.json").read_bytes() != baseline_bytes:
        raise RuntimeError("original native evidence changed")
    receipt = {
        "status": "IR07_PRODUCTION_REPAIR_STATIC_GREEN_NATIVE_NOTRUN",
        "claim": "c7bef1b87",
        "production": {"path": PRODUCTION, "before_sha256": OLD_PRODUCTION, "after_sha256": sha(source)},
        "tests_frozen_byte_exact": {"path": TEST, "sha256": FROZEN_TEST},
        "one_publish_comparison_only": True,
        "all_other_production_functions_and_classes_imports_constants_AST_exact": True,
        "new_helper": "_target_identity",
        "stable_identity_fields": FIELDS,
        "only_atime_excluded": True,
        "None_semantics": "None == None; any absent/present transition differs, exactly as the previous comparison",
        "directory_ownership_modes_paths_limits_fsync_replace_cleanup_unchanged": True,
        "original_confirmed_native_RED": {"result": str(BASELINE / "result.json"), "raw": str(BASELINE / "raw.log"), "raw_sha256": sha(baseline_raw), "one_failed_read_five_passed_mutations": True, "actual_uid1131_atime_only_proof_held": True},
        "checks": checks,
        "input_pins": {name: sha(data) for name, data in inputs.items()},
        "ordinary_selectors": [selector],
        "ordinary_note": "Only existing publication-specific ordinary selector; its ancestor-refusal branch/test AST are unchanged and was already qualified within B19. ROOT may retain that source-qualified result; no old parser/process cases affected.",
        "literal_selector_AST_preflight": True,
        "reserved_request_absent": True,
        "native_commands": [["python", "-m", "tests.unit.deploy.test_brain_startup", "--root-native-observation-refresh", case] for case in CASES],
        "native_control_count": 6,
        "all_six_native_controls_genuinely_affected": "The changed comparison now judges read/content/mode/inode/symlink and absent-target transitions; all six must be current-source qualified.",
        "native_expected_status": "ROOT_OBSERVATION_REFRESH_PASS",
        "native_expected_controls": ["actual_root_observation_refresh_" + case for case in CASES],
        "native_expected_fixture_removed": True,
        "native_fixture_prefix": "/run/brain-observation-fixture-",
        "production_release_accepted": False,
        "native": "NOTRUN_BY_WORKER",
        "Git_HANDOFF_provider_CLI_network_credentials": "NOT_TOUCHED",
        "remaining": "ROOT freeze/current ROOT6/minimal unit input qualification/SAME batch reviewer; full Phase6 remains OPEN",
        "phase6_accepted": False,
    }
    ready = version / "ready-static.json"
    ready.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps({"path": str(ready)}, indent=2), encoding="utf-8")
    print(json.dumps({"receipt": str(ready), "production_sha256": sha(source), "frozen_test_sha256": sha(test), "native_cases": CASES}))


if __name__ == "__main__":
    main()
