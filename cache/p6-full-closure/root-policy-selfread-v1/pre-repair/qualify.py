"""Pre-repair test-only source qualification. No test imports, native execution or Git action."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
OUT = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/root-policy-selfread-v1/pre-repair")
TEST = "tests/unit/deploy/test_brain_root_policy.py"
PRODUCTION = "deploy/router/brain_root_policy.py"
BASE_TEST_SHA = "69d9c883626b83a03126193387bc3ce51de8f3a5c8028d57cffb6412e1b90812"
PRODUCTION_SHA = "b8bd1dd138c01d128b130404d6df911ce0b1a8b8a3444e4b4210bf90b9e78b49"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    source = (ROOT / TEST).read_bytes()
    production = (ROOT / PRODUCTION).read_bytes()
    if sha(production) != PRODUCTION_SHA:
        raise RuntimeError("production source changed before actual diagnostic proof")
    text = source.decode("utf-8")
    start = text.index("def test_tree_file_own_read_allows_access_time_update(")
    end = text.index("def _native_policy_tree(", start)
    original = (text[:start] + text[end:]).replace("from typing import Self\n", "", 1).encode("utf-8")
    if sha(original) != BASE_TEST_SHA:
        raise RuntimeError("existing test source no longer exactly matches claim preimage")
    old = ast.parse(original.decode("utf-8"))
    new = ast.parse(text)
    old_functions = {node.name: node for node in old.body if isinstance(node, ast.FunctionDef)}
    new_functions = {node.name: node for node in new.body if isinstance(node, ast.FunctionDef)}
    for name, function in old_functions.items():
        if ast.dump(function) != ast.dump(new_functions[name]):
            raise RuntimeError("an existing function changed: " + name)
    added = sorted(new_functions.keys() - old_functions.keys())
    expected = sorted(["test_tree_file_own_read_allows_access_time_update", "test_tree_file_mutation_during_actual_read_still_refuses"])
    if added != expected:
        raise RuntimeError("unexpected test addition")
    hooks = [node for name in added for node in ast.walk(new_functions[name]) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "setattr"]
    if len(hooks) != 1 or ast.literal_eval(hooks[0].args[1]) != "fdopen":
        raise RuntimeError("unexpected stat/hash/clock/identity mocking")
    version = OUT / ("source-" + sha(source)[:16])
    version.mkdir(exist_ok=True)
    baseline = OUT / "testpolicy.before-7b167.py"
    if baseline.exists() and baseline.read_bytes() != original:
        raise RuntimeError("baseline recovery copy differs")
    baseline.write_bytes(original)
    commands = [
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--check", "--cache-dir", str(OUT / "ruff-cache"), TEST],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "check", "--cache-dir", str(OUT / "ruff-cache"), TEST],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-m", "mypy", "--cache-dir", str(OUT / "mypy-cache"), TEST],
    ]
    results = []
    for index, command in enumerate(commands):
        result = subprocess.run(command, cwd=ROOT, check=False, capture_output=True)
        raw = result.stdout + result.stderr
        target = version / (str(index) + ".txt")
        target.write_bytes(raw)
        results.append({"argv": command, "exit": result.returncode, "raw": str(target), "sha256": sha(raw)})
        if result.returncode:
            (version / "failed-static.json").write_text(json.dumps({"source": sha(source), "results": results}, indent=2), encoding="utf-8")
            raise SystemExit(result.returncode)
    if (ROOT / TEST).read_bytes() != source or (ROOT / PRODUCTION).read_bytes() != production:
        raise RuntimeError("source changed during qualification")
    data = {
        "status": "TEST_ONLY_STATIC_GREEN_NATIVE_NOTRUN",
        "claim": "7b16726fa",
        "test_path": TEST,
        "test_source_sha256": sha(source),
        "base_test_sha256": BASE_TEST_SHA,
        "all_existing_functions_AST_exact": True,
        "production_frozen_before_actual_native_proof": PRODUCTION_SHA,
        "new_functions": added,
        "selectors": [TEST + "::" + name for name in added],
        "parametrized_negative_ids": ["content", "metadata"],
        "first_native_required_on_old_policy": True,
        "positive_oracle": "Actual tester-owned 0444 temp file, old atime0/current mtime retained with os.utime, real _tree_file expected real size and SHA256. No desired-failure assertion or mocked stat/fstat/identity/hash/clock. Atime updates are caused by the actual read and filesystem policy.",
        "negative_oracle": "Only fdopen read callback is instrumented; real descriptor reads/hash/stat persist. Actual appended bytes increase size with mode restored, or actual chmod changes mode0400. Both must retain exact CLI file changed refusal.",
        "static_fullstat_concern_sites": ["_tree_file: before != fstat and before != lstat after read", "_protected_bytes: before != fstat and before != lstat after read", "_settings_read: before != fstat after read"],
        "unqualified_production_concern": "Whole stat_result comparison includes st_atime; no production changes or native result are claimed in this receipt.",
        "static": results,
        "native": "NOTRUN",
        "phase6_accepted": False,
    }
    ready = version / "ready-static.json"
    ready.write_text(json.dumps(data, indent=2), encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps({"path": str(ready)}, indent=2), encoding="utf-8")
    print(json.dumps({"path": str(ready), "test_source_sha256": sha(source), "production_frozen": PRODUCTION_SHA, "selectors": data["selectors"]}))


if __name__ == "__main__":
    main()
