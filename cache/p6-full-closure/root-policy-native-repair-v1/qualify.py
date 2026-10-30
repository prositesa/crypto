"""One-file source repair qualification; never imports tests or executes native fixtures."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
OUT = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/root-policy-native-repair-v1")
BASE = "c809f41068f68c5acfcf277feddab7fb5e9b7d0e"
TEST = "tests/unit/deploy/test_brain_root_policy.py"
PRODUCTION = "deploy/router/brain_root_policy.py"
ORIGINAL_RESULT = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/helper-runtime/native-repair/P6-ROOT-POLICY-c809/result.json")


def git_file(name: str) -> bytes:
    return subprocess.run(["git", "show", BASE + ":" + name], cwd=ROOT, check=True, capture_output=True).stdout


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    original = git_file(TEST)
    before_path = OUT / "test_brain_root_policy.before-c809.py"
    if before_path.exists():
        if before_path.read_bytes() != original:
            raise RuntimeError("original source preservation mismatch")
    else:
        before_path.write_bytes(original)
    current = (ROOT / TEST).read_bytes()
    production = (ROOT / PRODUCTION).read_bytes()
    if digest(original) != "a549e261e5617832d3c837d8cc11aa38e01d6287b6a4d007021c447a337832a9":
        raise RuntimeError("unexpected test preimage")
    if production != git_file(PRODUCTION):
        raise RuntimeError("read-only production source changed")
    old_tree = ast.parse(original.decode("utf-8"))
    new_tree = ast.parse(current.decode("utf-8"))
    old = {item.name: item for item in old_tree.body if isinstance(item, ast.FunctionDef)}
    new = {item.name: item for item in new_tree.body if isinstance(item, ast.FunctionDef)}
    changed = [name for name in old if ast.dump(old[name]) != ast.dump(new[name])]
    if changed != ["_native_policy_tree"] or old.keys() != new.keys():
        raise RuntimeError("unexpected function change or new test")
    for name, item in old.items():
        actual = iter(ast.dump(node) for node in ast.walk(new[name]) if isinstance(node, ast.Assert))
        for expected in (ast.dump(node) for node in ast.walk(item) if isinstance(node, ast.Assert)):
            if not any(node == expected for node in actual):
                raise RuntimeError("an original assertion changed: " + name)
    for name in old:
        if name.startswith("test_") and ast.dump(old[name]) != ast.dump(new[name]):
            raise RuntimeError("ordinary test changed")
    version = OUT / ("source-" + digest(current)[:16])
    version.mkdir(exist_ok=True)
    commands = [
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--check", "--cache-dir", str(OUT / "ruff-cache"), TEST],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "check", "--cache-dir", str(OUT / "ruff-cache"), TEST],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-m", "mypy", "--cache-dir", str(OUT / "mypy-cache"), TEST],
    ]
    results = []
    for index, command in enumerate(commands):
        result = subprocess.run(command, cwd=ROOT, check=False, capture_output=True)
        output = result.stdout + result.stderr
        target = version / (str(index) + ".txt")
        target.write_bytes(output)
        results.append({"argv": command, "exit": result.returncode, "raw": str(target), "sha256": digest(output)})
        if result.returncode:
            (version / "failed-static.json").write_text(json.dumps({"source": digest(current), "results": results}, indent=2), encoding="utf-8")
            raise SystemExit(result.returncode)
    if (ROOT / TEST).read_bytes() != current or (ROOT / PRODUCTION).read_bytes() != production:
        raise RuntimeError("source changed during static checks")
    data = {
        "status": "STATIC_GREEN_NATIVE_NOTRUN",
        "claim": "34dcc9e27",
        "original_source": BASE,
        "original_test_sha256": digest(original),
        "test_source_sha256": digest(current),
        "production_source_sha256_unchanged": digest(production),
        "original_result": str(ORIGINAL_RESULT),
        "original_result_sha256": digest(ORIGINAL_RESULT.read_bytes()),
        "original_raw_sha256": "ff67e731a90a9657e717e28105e000dbc38a2aad5db3d0527b654dea33a00aa7",
        "changed_functions": changed,
        "ordinary_test_functions_all_exact": True,
        "all_original_assertions_preserved": True,
        "new_functions_or_tests": False,
        "cause": "Actual root-owned Linux symlink lstat has mode0777; the preceding immutable-tree custody guard refuses before the later entry-kind guard. The old test expected an unreachable later classification.",
        "repair": "Assert actual symlink kind, owner0 and0777 mode, then exact anchored custody refusal. No regex broadening or production change.",
        "remainder_source_review": "Current four table versions/path replacements, hardlink nlink guard, foreignuid guard, installed table digest mutation and settings fixtures inspected; remaining native controls remain unrun, no claim of native success.",
        "static": results,
        "native_command": "python -m tests.unit.deploy.test_brain_root_policy --root-native-policy",
        "expected_status": "ROOT_POLICY_FIXTURE_PASS",
        "expected_control_count": 6,
        "fixture_prefix": "/run/brain-policy-fixture-",
        "phase6_accepted": False,
    }
    target = version / "ready-static.json"
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps({"path": str(target)}, indent=2), encoding="utf-8")
    print(json.dumps({"path": str(target), "test_source_sha256": digest(current), "production_source_sha256_unchanged": digest(production), "changed_functions": changed, "native": "NOTRUN"}))


if __name__ == "__main__":
    main()
