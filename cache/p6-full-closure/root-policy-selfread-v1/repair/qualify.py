"""IR06 source/static qualification only; no test imports, native execution or Git."""

import ast
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/root-policy-selfread-v1")
OUT = BASE / "repair"
POLICY = "deploy/router/brain_root_policy.py"
TEST = "tests/unit/deploy/test_brain_root_policy.py"
BEFORE = {
    POLICY: "b8bd1dd138c01d128b130404d6df911ce0b1a8b8a3444e4b4210bf90b9e78b49",
    TEST: "d49fc9ab82bd14a3a9a6cf2e5adb6c5aba9cd41624f26fead9f7ae37ed0d7786",
}
CHANGED = {"_protected_bytes", "_tree_file", "_settings_read"}
ADDED = {"_file_identity", "_settings_path_matches"}
NATIVE_CHANGED = {"_native_installed_policy", "_native_settings", "_native_policy_main"}
TEST_ADDED = {
    "_during_actual_read",
    "test_settings_file_mutation_during_actual_read_still_refuses",
    "test_settings_reader_correlates_path_after_actual_open",
    "_native_protected_read_fences",
}
FIELDS = ["st_dev", "st_ino", "st_uid", "st_gid", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns"]
SELECTORS = [
    "test_tree_file_own_read_allows_access_time_update",
    "test_tree_file_mutation_during_actual_read_still_refuses",
    "test_settings_file_mutation_during_actual_read_still_refuses",
    "test_settings_reader_correlates_path_after_actual_open",
    "test_settings_reader_refuses_malformed_or_oversized_object",
    "test_settings_read_preserves_unicode_user_keys_and_finite_numbers",
    "test_settings_reader_never_follows_a_symlink_or_accepts_a_hardlink",
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def functions(module: ast.Module) -> dict[str, ast.FunctionDef]:
    return {node.name: node for node in module.body if isinstance(node, ast.FunctionDef)}


def assertions(node: ast.AST) -> Counter[str]:
    return Counter(ast.dump(item) for item in ast.walk(node) if isinstance(item, ast.Assert))


def main() -> None:
    frozen = {name: (ROOT / name).read_bytes() for name in BEFORE}
    modules = {name: ast.parse(data.decode("utf-8")) for name, data in frozen.items()}
    old_modules = {}
    for name, pin in BEFORE.items():
        old = (OUT / "preimage" / name).read_bytes()
        if sha(old) != pin or old != (BASE / "native-before/source" / name).read_bytes():
            raise RuntimeError("original source identity changed: " + name)
        if b"\r" in frozen[name] or not frozen[name].endswith(b"\n"):
            raise RuntimeError("source must remain UTF-8+LF: " + name)
        old_modules[name] = ast.parse(old.decode("utf-8"))
    current_policy = functions(modules[POLICY])
    old_policy = functions(old_modules[POLICY])
    if current_policy.keys() - old_policy.keys() != ADDED:
        raise RuntimeError("unexpected production helper addition")
    for name, node in old_policy.items():
        changed = ast.dump(node) != ast.dump(current_policy[name])
        if changed != (name in CHANGED):
            raise RuntimeError("unexpected production function change: " + name)
    # Everything outside these three functions and two explicit helpers is exact.
    old_other = [ast.dump(node) for node in old_modules[POLICY].body if not isinstance(node, ast.FunctionDef) or node.name not in CHANGED]
    new_other = [ast.dump(node) for node in modules[POLICY].body if not isinstance(node, ast.FunctionDef) or node.name not in CHANGED | ADDED]
    if old_other != new_other:
        raise RuntimeError("unleased production class/constant/import mutation")
    identity = current_policy["_file_identity"]
    returned = next(node for node in identity.body if isinstance(node, ast.Return))
    if not isinstance(returned.value, ast.Tuple):
        raise RuntimeError("stable identity must be explicit")
    names = [node.attr for node in returned.value.elts if isinstance(node, ast.Attribute)]
    if names != FIELDS or len(names) != len(returned.value.elts):
        raise RuntimeError("custody field lost or unexpected atime workaround")
    if "O_NOATIME" in frozen[POLICY].decode("utf-8"):
        raise RuntimeError("capability/noatime workaround forbidden")
    old_test = functions(old_modules[TEST])
    new_test = functions(modules[TEST])
    if new_test.keys() - old_test.keys() != TEST_ADDED:
        raise RuntimeError("unexpected test/helper addition")
    for name, node in old_test.items():
        if name not in NATIVE_CHANGED and ast.dump(node) != ast.dump(new_test[name]):
            raise RuntimeError("existing ordinary/fixture function changed: " + name)
        if name in NATIVE_CHANGED and assertions(node) - assertions(new_test[name]):
            raise RuntimeError("existing native assertion removed: " + name)
    for node in ast.walk(modules[TEST]):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
            names = ast.literal_eval(node.args[0])
            if isinstance(names, str):
                names = names.split(",")
            if any(name.strip() == "request" for name in names):
                raise RuntimeError("reserved pytest parameter name")
    for selector in SELECTORS:
        if selector not in new_test:
            raise RuntimeError("literal selector absent: " + selector)
    main_node = new_test["_native_policy_main"]
    controls = None
    for node in ast.walk(main_node):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == "controls":
                    controls = ast.literal_eval(value)
    if not controls or len(controls) != 10 or len(set(controls)) != 10:
        raise RuntimeError("native report control contract changed")
    result_path = BASE / "native-before/P6-SELFREAD-BEFORE-94c-result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    raw_path = BASE / "native-before/P6-SELFREAD-BEFORE-94c.log"
    raw_sha = sha(raw_path.read_bytes())
    if result["state"] != "RED_OR_UNQUALIFIED" or result["qualified"] or result["log_sha256"] != raw_sha:
        raise RuntimeError("original actual native RED not intact")
    if raw_sha != "c38cd9d8785ec950e259c31f399a8fbc1c502cca7e28c54eb10ff7fcf6ecd37c":
        raise RuntimeError("wrong original native proof")
    pins = {name: sha(data) for name, data in frozen.items()}
    version = OUT / ("source-" + pins[POLICY][:16] + "-" + pins[TEST][:16])
    version.mkdir(exist_ok=True)
    for name, data in frozen.items():
        target = version / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() != data:
            raise RuntimeError("source evidence collision")
        target.write_bytes(data)
    inputs = [
        "deploy/router/brain_spawn_helper.py",
        "src/trader_safebox/attestd/data/deciders.toml",
        "src/trader_safebox/data/MANIFEST.toml",
        "pyproject.toml",
    ]
    input_bytes = {name: (ROOT / name).read_bytes() for name in inputs}
    commands = [
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--check", "--cache-dir", str(OUT / "ruff-cache"), POLICY, TEST],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "check", "--cache-dir", str(OUT / "ruff-cache"), POLICY, TEST],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-m", "mypy", "--cache-dir", str(OUT / "mypy-cache"), POLICY, TEST],
    ]
    statics = []
    for index, command in enumerate(commands):
        process = subprocess.run(command, cwd=ROOT, capture_output=True, check=False)
        output = process.stdout + process.stderr
        log = version / (str(index) + ".txt")
        log.write_bytes(output)
        statics.append({"argv": command, "exit": process.returncode, "raw": str(log), "sha256": sha(output)})
        if process.returncode:
            (version / "failed-static.json").write_text(json.dumps({"pins": pins, "static": statics}, indent=2), encoding="utf-8")
            raise SystemExit(process.returncode)
    for name, data in frozen.items():
        if (ROOT / name).read_bytes() != data:
            raise RuntimeError("owned source changed during qualification: " + name)
    for name, data in input_bytes.items():
        if (ROOT / name).read_bytes() != data:
            raise RuntimeError("qualification input changed: " + name)
    receipt = {
        "status": "IR06_REPAIR_STATIC_GREEN_NATIVE_NOTRUN",
        "claim": "a1932d58f",
        "worktree": str(ROOT),
        "pins": pins,
        "before_pins": BEFORE,
        "original_native_RED": {"result": str(result_path), "raw": str(raw_path), "raw_sha256": raw_sha, "retained": True},
        "production_changed_functions": sorted(CHANGED),
        "production_new_helpers": sorted(ADDED),
        "stable_identity": FIELDS,
        "atime_only_excluded": True,
        "nanosecond_mtime_ctime_retained": True,
        "full_mode_includes_type_and_permissions": True,
        "settings_new_path_fd_correlation": "actual no-follow dirfd stat before and after real read; new path-stat OSError refuses SETTINGS_REFUSED; initial open missing and ELOOP behavior unchanged",
        "all_existing_ordinary_test_and_fixture_functions_AST_exact": True,
        "changed_native_helpers_keep_all_original_assertions": sorted(NATIVE_CHANGED),
        "all_other_production_classes_constants_imports_functions_AST_exact": True,
        "diagnostic_before_cases_exact": ["tree old-atime positive", "tree actual content mutation", "tree actual mode mutation"],
        "new_test_functions": sorted(name for name in TEST_ADDED if name.startswith("test_")),
        "read_instrumentation": "Only real open/fdopen callback seams; no fake stat/fstat/identity/hash/clock or credentials. Real same-owner mode0600 path substitution must refuse before any fdopen read; actual content/mode/replacement changes refuse after read.",
        "selectors": [TEST + "::" + name for name in SELECTORS],
        "expected_pytest_case_count": 13,
        "literal_AST_preflight": True,
        "reserved_request_absent": True,
        "root_native_argv": ["python", "-m", "tests.unit.deploy.test_brain_root_policy", "--root-native-policy"],
        "root_native_expected": {"status": "ROOT_POLICY_FIXTURE_PASS", "controls": controls, "control_count": len(controls), "production_release_accepted": False, "fixture_prefix": "/run/brain-policy-fixture-"},
        "root_positive_metadata": "real Linux root-owned 0444 table/receipt and real UID/GID1102 settings0600 have atime reset to0 with unchanged mtime_ns; actual readers must return validated policy/settings",
        "root_negative_metadata": "real root-owned protected0444 file appended valid JSON whitespace with mode restored, or chmod0400 during real read; fixed approved file changed refusal required",
        "input_pins": {name: sha(data) for name, data in input_bytes.items()},
        "static": statics,
        "native": "NOTRUN_BY_WORKER",
        "phase6_accepted": False,
        "remaining": "ROOT freeze/failed+changed native scope/root supplemental10/reviewer then full phase prerequisites; no Git/HANDOFF/gate/deploy by worker",
    }
    ready = version / "ready-static.json"
    ready.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps({"path": str(ready)}, indent=2), encoding="utf-8")
    print(json.dumps({"receipt": str(ready), "pins": pins, "selectors": receipt["selectors"], "root_control_count": len(controls)}))


if __name__ == "__main__":
    main()
