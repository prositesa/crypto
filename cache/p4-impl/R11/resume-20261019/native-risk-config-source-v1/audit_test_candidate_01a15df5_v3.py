"""AST and static-only audit; never imports project code or executes tests."""

import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
BASE = Path(__file__).resolve().parent
SOURCE = BASE / "test-candidates-v3/tests/unit/ctl/test_native_risk_config_source.py"
FREEZE = BASE.parent / "fee-model-v1/fullgate-before.json"
PYTHON = ROOT / ".venv/Scripts/python.exe"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_pins(expected):
    return {name: digest(ROOT / name) for name in expected}


def run_static(name, args, *, data=None):
    completed = subprocess.run(args, input=data, cwd=ROOT, capture_output=True, check=False)
    stdout = BASE / (name + "-v3.stdout.txt")
    stderr = BASE / (name + "-v3.stderr.txt")
    stdout.write_bytes(completed.stdout)
    stderr.write_bytes(completed.stderr)
    return {
        "args": [str(arg) for arg in args],
        "returncode": completed.returncode,
        "stdout": {"path": stdout.relative_to(ROOT).as_posix(), "sha256": digest(stdout)},
        "stderr": {"path": stderr.relative_to(ROOT).as_posix(), "sha256": digest(stderr)},
        "text": completed.stdout.decode("utf-8", errors="replace"),
    }


def main():
    frozen = json.loads(FREEZE.read_bytes())
    expected = frozen["pins"]
    before = source_pins(expected)
    assert before == expected
    original_hash = digest(SOURCE)
    module = ast.parse(SOURCE.read_text(encoding="utf-8"))
    compile(module, str(SOURCE), "exec")
    cases = {}
    for node in module.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        count = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute):
                if decorator.func.attr == "parametrize":
                    assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
                    count *= len(decorator.args[1].elts)
        cases[node.name] = count
    assert sum(cases.values()) == 35
    first = ast.parse((BASE / "test-candidates/tests/unit/ctl/test_native_risk_config_source.py").read_text(encoding="utf-8"))
    old_definitions = {node.name: ast.dump(node, include_attributes=False) for node in first.body if isinstance(node, ast.FunctionDef)}
    new_definitions = {node.name: ast.dump(node, include_attributes=False) for node in module.body if isinstance(node, ast.FunctionDef)}
    assert all(new_definitions[name] == value for name, value in old_definitions.items())
    forbidden_imports = {"importlib", "runpy"}
    imports = [node for node in ast.walk(module) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert not any(
        (isinstance(node, ast.Import) and any(item.name in forbidden_imports for item in node.names))
        or (isinstance(node, ast.ImportFrom) and node.module in forbidden_imports)
        for node in imports
    )
    source_bytes = SOURCE.read_bytes()
    check = run_static(
        "ruff-check",
        [PYTHON, "-I", "-m", "ruff", "check", "--config", "pyproject.toml", "--stdin-filename", "tests/unit/ctl/test_native_risk_config_source.py", "-"],
        data=source_bytes,
    )
    formatting = run_static("ruff-format", [PYTHON, "-I", "-m", "ruff", "format", "--check", SOURCE])
    types = run_static("mypy", [PYTHON, "-I", "-m", "mypy", "--cache-dir", BASE / "mypy-cache", SOURCE])
    error_lines = [line for line in types["text"].splitlines() if ": error:" in line]
    pending_only = bool(error_lines) and all(
        (
            '"PaperConfigurationOwner" has no attribute "risk_selection"' in line
            or '"type[PaperConfigurationOwner]" has no attribute "risk_selection"' in line
        )
        and line.endswith("[attr-defined]")
        for line in error_lines
    )
    for item in (check, formatting, types):
        item.pop("text")
    assert check["returncode"] == formatting["returncode"] == 0
    assert types["returncode"] == 1 and pending_only
    assert digest(SOURCE) == original_hash
    after = source_pins(expected)
    assert after == before == expected
    receipt = {
        "schema": "same-r11-native-risk-getter-tests-static-cache-candidate-v3",
        "candidate": SOURCE.relative_to(ROOT).as_posix(),
        "candidate_sha256": original_hash,
        "script_sha256": digest(Path(__file__)),
        "python": sys.version,
        "ast_compile": "PASS; code object compiled, never executed",
        "test_definitions": len(cases),
        "static_case_count": sum(cases.values()),
        "first_candidate_definitions_ast_exact": len(old_definitions),
        "cases": cases,
        "ruff_check": check,
        "ruff_format": formatting,
        "mypy": types,
        "mypy_pending_errors": len(error_lines),
        "mypy_only_actual_unadopted_getter_api": pending_only,
        "source_freeze": {"path": FREEZE.relative_to(ROOT).as_posix(), "sha256": digest(FREEZE), "pins": len(expected), "before_after_exact": True},
        "constraints": [
            "No product imports, tests, fixture execution or tracked edits were performed by this audit.",
            "No pending gate output read, polling or rerun.",
            "Mypy reads actual source; no API overlay, suppressions or forged success.",
            "Method constants remain genuine class-C defaults; no fabricated method user row.",
            "Equivalent model dictionary replacement before read is outside the refusal oracle; during-copy replacement is covered.",
            "Source getter returns configured historical facts, not an effective policy, 18P or execution authority.",
        ],
    }
    destination = BASE / "test-candidate-static-review-01a15df5-v3.json"
    destination.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(destination), "sha256": digest(destination), "candidate_sha256": original_hash, "cases": sum(cases.values()), "pending_api_errors": len(error_lines), "source_pins": len(expected)}, indent=2))


if __name__ == "__main__":
    main()
