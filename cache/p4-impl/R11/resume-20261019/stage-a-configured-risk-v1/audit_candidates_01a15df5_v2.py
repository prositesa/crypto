"""Static-only cache review; no product imports, tests or tracked writes."""

import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
BASE = Path(__file__).resolve().parent
CANDIDATES = BASE / "candidates-v2"
PATHS = ("src/trader/admin/ctl/market_source.py", "tests/unit/ctl/test_stage_a_wiring.py")
PYTHON = ROOT / ".venv/Scripts/python.exe"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(name, args, data=None):
    result = subprocess.run(args, input=data, cwd=ROOT, check=False, capture_output=True)
    stdout, stderr = BASE / (name + "-v2.stdout.txt"), BASE / (name + "-v2.stderr.txt")
    stdout.write_bytes(result.stdout)
    stderr.write_bytes(result.stderr)
    return {"returncode": result.returncode, "args": [str(item) for item in args], "stdout_sha256": digest(stdout), "stderr_sha256": digest(stderr)}


def definitions(path):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}


def main():
    before = {name: digest(ROOT / name) for name in PATHS}
    candidate_pins = {name: digest(CANDIDATES / name) for name in PATHS}
    old_tests, new_tests = definitions(ROOT / PATHS[1]), definitions(CANDIDATES / PATHS[1])
    assert all(new_tests[name] == value for name, value in old_tests.items())
    old_source, new_source = definitions(ROOT / PATHS[0]), definitions(CANDIDATES / PATHS[0])
    unchanged = {name: value for name, value in old_source.items() if name not in {"_configuration", "_collect_native_stage_a"}}
    assert all(new_source[name] == value for name, value in unchanged.items())
    cases = {}
    module = ast.parse((CANDIDATES / PATHS[1]).read_text(encoding="utf-8"))
    for node in module.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_") or node.name in old_tests:
            continue
        count = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                count *= len(decorator.args[1].elts)
        cases[node.name] = count
    assert sum(cases.values()) == 21
    first_tests = definitions(BASE / "candidates-v1" / PATHS[1])
    assert all(new_tests[name] == value for name, value in first_tests.items())
    for name in PATHS:
        compile(ast.parse((CANDIDATES / name).read_text(encoding="utf-8")), name, "exec")
    checks = {}
    for index, name in enumerate(PATHS):
        checks["ruff_" + str(index)] = run("ruff-check-" + str(index), [PYTHON, "-I", "-m", "ruff", "check", "--config", "pyproject.toml", "--stdin-filename", name, "-"], (CANDIDATES / name).read_bytes())
    checks["format"] = run("ruff-format", [PYTHON, "-I", "-m", "ruff", "format", "--check", *(CANDIDATES / name for name in PATHS)])
    checks["mypy"] = run("mypy", [PYTHON, "-I", "-m", "mypy", "--cache-dir", BASE / "mypy-cache", *(CANDIDATES / name for name in PATHS)])
    after = {name: digest(ROOT / name) for name in PATHS}
    assert after == before
    assert candidate_pins == {name: digest(CANDIDATES / name) for name in PATHS}
    receipt = {
        "schema": "same-r11-stage-a-configured-risk-static-review-v2",
        "status": "PASS" if all(item["returncode"] == 0 for item in checks.values()) else "STATIC_ERRORS_RETAINED",
        "python": sys.version,
        "ast_compile_only": True,
        "original_test_top_level_definitions_ast_exact": len(old_tests),
        "first_candidate_test_top_level_definitions_ast_exact": len(first_tests),
        "other_original_source_definitions_ast_exact": len(unchanged),
        "added_tests": cases,
        "added_case_count": sum(cases.values()),
        "candidate_sha256": candidate_pins,
        "actual_sources_before_after_exact": before,
        "checks": checks,
        "limitations": ["No project imports or test execution.", "Mypy checks candidate files against actual product imports, with no stubs, shadow-file overrides or API suppression.", "Only these actual two source paths were byte-pinned here; root owns complete fullgate freezes/audits.", "No runtime/source-origin/fullgate/native ENTRY acceptance claim.", "Original financial oracle assertions and helpers remain AST-exact.", "The primitive source method returns configured historical operands; no full policy, token, current ENTRY, 18P/69 or complete engine methods.", "Registry callback controls cover the actual native dict-backed MappingProxyType and poisoned keys; no universal callback-free claim for foreign-backed proxy implementations or coordinated private-memory ABA."],
    }
    destination = BASE / "candidate-static-review-01a15df5-v2.json"
    destination.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(destination), "sha256": digest(destination), "status": receipt["status"], "candidate_sha256": candidate_pins, "added_cases": sum(cases.values())}, indent=2))
    if receipt["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
