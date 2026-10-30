"""Source-only helper qualification; no test import, CLI launch, Docker or provider access."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_4fe4177d-746-2")
EVIDENCE = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/helper-runtime")
BASE = "f936f4f4b256adc385b63a28576765b615f4a184"
FILES = ["deploy/router/brain_spawn_helper.py", "deploy/router/brain_root_policy.py", "tests/unit/deploy/test_brain_spawn_helper.py", "tests/unit/deploy/test_brain_root_policy.py"]


def identity() -> dict[str, str]:
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}


def main() -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    before = identity()
    journal = EVIDENCE / ("source-" + hashlib.sha256(json.dumps(before, sort_keys=True).encode("ascii")).hexdigest()[:16])
    journal.mkdir(exist_ok=True)
    for name in (FILES[0], FILES[2]):
        original = subprocess.run(["git", "show", BASE + ":" + name], cwd=ROOT, check=True, capture_output=True).stdout
        path = EVIDENCE / (Path(name).stem + ".before-f936.py")
        if path.exists():
            if path.read_bytes() != original:
                raise RuntimeError("original recovery source differs")
        else:
            path.write_bytes(original)
    selectors = []
    for name in FILES:
        data = (ROOT / name).read_bytes()
        if b"\r\n" in data:
            raise RuntimeError("source must use LF")
        tree = ast.parse(data.decode("utf-8"), filename=name)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                selectors.append(name + "::" + node.name)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args:
                literal = ast.literal_eval(node.args[0])
                names = literal.split(",") if isinstance(literal, str) else literal
                if "request" in [part.strip() for part in names]:
                    raise RuntimeError("reserved request parametrization name")
    baseline = ast.parse((EVIDENCE / "test_brain_spawn_helper.before-f936.py").read_text(encoding="utf-8"))
    current = ast.parse((ROOT / FILES[2]).read_text(encoding="utf-8"))
    current_functions = {node.name: node for node in current.body if isinstance(node, ast.FunctionDef)}
    changed = []
    for old in baseline.body:
        if not isinstance(old, ast.FunctionDef):
            continue
        new = current_functions[old.name]
        if ast.dump(old) != ast.dump(new):
            changed.append(old.name)
        old_asserts = [ast.dump(item) for item in ast.walk(old) if isinstance(item, ast.Assert)]
        new_asserts = iter(ast.dump(item) for item in ast.walk(new) if isinstance(item, ast.Assert))
        for expected in old_asserts:
            if not any(actual == expected for actual in new_asserts):
                raise RuntimeError("an original assertion changed in " + old.name)
    commands = [
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--check", "--cache-dir", "C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/ruff-helper", *FILES],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "check", "--cache-dir", "C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/ruff-helper", *FILES],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-m", "mypy", "--cache-dir", "C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/mypy-helper", *FILES],
    ]
    results = []
    for index, command in enumerate(commands):
        result = subprocess.run(command, cwd=ROOT, capture_output=True, check=False)
        output = result.stdout + result.stderr
        path = journal / ("static-" + str(index) + ".txt")
        path.write_bytes(output)
        results.append({"argv": command, "returncode": result.returncode, "output": str(path), "sha256": hashlib.sha256(output).hexdigest()})
        if result.returncode:
            (journal / "static-failed.json").write_text(json.dumps({"source": before, "results": results}, indent=2), encoding="utf-8")
            raise SystemExit(result.returncode)
    after = identity()
    if after != before:
        raise RuntimeError("source changed during static checks")
    result = {"status": "STATIC_GREEN_NATIVE_NOTRUN", "base": BASE, "source": before, "results": results, "literal_selectors": selectors, "changed_old_test_functions": changed, "all_original_assertions_preserved": True, "native_commands": ["python -m tests.unit.deploy.test_brain_spawn_helper --root-native-pty", "python -m tests.unit.deploy.test_brain_spawn_helper --root-native-protocol", "python -m tests.unit.deploy.test_brain_root_policy --root-native-policy", "python -m tests.unit.deploy.test_brain_spawn_helper --root-native-cleanup", "python -m tests.unit.deploy.test_brain_spawn_helper --root-native-lifecycle"], "phase6_accepted": False}
    (journal / "static-qualified.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (EVIDENCE / "latest-qualified.json").write_text(json.dumps({"path": str(journal / "static-qualified.json"), "source": before}, indent=2), encoding="utf-8")
    print(json.dumps({"status": result["status"], "source": before, "changed_old_test_functions": changed, "literal_selectors": len(selectors)}))


if __name__ == "__main__":
    main()
