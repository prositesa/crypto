"""Independent KR1 named-mutant verifier; source archive requires an explicit stable final HEAD.

Never edits an active checkout. Baseline source is frozen from a Git object; one disposable
execution copy is restored and hash-checked after every AST-scoped mutation. JUnit failures
must be caused by the named target, with passing baseline and exact imported source identity.
"""

import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

CANONICAL = Path("C:/Users/NSDAA/CRYPTO")
BRANCH = CANONICAL / ".claude/worktrees/codex-kr1-risk"
AUTHOR = CANONICAL / ".cache/continuation-20261024/kr1"
OUT = Path(__file__).resolve().parent
PYTHON = CANONICAL / ".venv/Scripts/python.exe"
EXPECTED = {*(f"K1-{index}" for index in range(1, 17)), *(f"CTX-{index}" for index in range(1, 5))}
REFERENCES = {"SET": "src/trader_domain/settlement.py", "MONEY": "src/trader_domain/risk_money.py",
              "INPUTS": "src/trader_domain/risk_inputs.py", "ARCH": "tests/architecture/test_risk_static.py",
              "ST": "tests/unit/risk/test_settlement.py::", "KT": "tests/unit/risk/test_kraken_rows.py::",
              "CT": "tests/unit/config/test_kraken_keys.py::"}


def read_literal(node):
    if isinstance(node, ast.Constant) and (node.value is None or isinstance(node.value, str)):
        return node.value
    if isinstance(node, ast.Name) and node.id in REFERENCES:
        return REFERENCES[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return read_literal(node.left) + read_literal(node.right)
    if isinstance(node, (ast.Tuple, ast.List)):
        return tuple(read_literal(item) for item in node.elts)
    raise ValueError("unsupported author payload node; never execute the author runner")


def cases_from_author():
    tree = ast.parse((AUTHOR / "mutate.py").read_text(encoding="utf-8"))
    assignments = [node for node in tree.body if isinstance(node, ast.Assign)
                   and any(isinstance(target, ast.Name) and target.id == "CASES" for target in node.targets)]
    assert len(assignments) == 1
    cases = read_literal(assignments[0].value)
    assert len(cases) == 20 and {row[0] for row in cases} == EXPECTED
    return cases


def final_cases(cases, baseline):
    """Keep the named K1-9 defect when the repaired scanner adds an explicit None guard."""
    rows, adaptations = [], []
    for row in cases:
        name, path, function, before, after, test = row
        if name == "K1-9":
            source = (baseline / path).read_text(encoding="utf-8")
            if before not in source:
                replacement = "if name is not None and name in self.functions and name not in stack:"
                assert source.count(replacement) == 1, "K1-9 helper resolution needs explicit review"
                adaptations.append({"id": name, "original_anchor": before,
                                    "final_anchor": replacement,
                                    "reason": "same helper-propagation branch, repaired optional resolver type guard"})
                before = replacement
        rows.append((name, path, function, before, after, test))
    return rows, adaptations


def git(*args):
    return subprocess.run(["git", *args], cwd=BRANCH, capture_output=True, check=True).stdout.decode("utf-8").strip()


def file_pins(root):
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(root.rglob("*")) if path.is_file()
            and ".cache" not in path.relative_to(root).parts
            and "__pycache__" not in path.relative_to(root).parts}


def scoped_mutation(source, function, before, after):
    tree = ast.parse(source)
    start, end = 0, len(source)
    if function is not None:
        functions = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                     and node.name == function]
        assert len(functions) == 1, (function, len(functions))
        node = functions[0]
        lines = source.splitlines(keepends=True)
        start = sum(map(len, lines[:node.lineno - 1]))
        end = sum(map(len, lines[:node.end_lineno]))
    piece = source[start:end]
    assert piece.count(before) == 1, (function, before, piece.count(before))
    mutated = source[:start] + piece.replace(before, after, 1) + source[end:]
    ast.parse(mutated)
    assert ast.dump(ast.parse(mutated)) != ast.dump(tree)
    return mutated


def junit(path):
    root = ET.parse(path).getroot()
    result = []
    for case in root.iter("testcase"):
        failure, error = case.find("failure"), case.find("error")
        result.append({"classname": case.attrib["classname"], "name": case.attrib["name"],
                       "failure": None if failure is None else (failure.text or ""),
                       "message": None if failure is None else failure.attrib.get("message", ""),
                       "error": None if error is None else (error.text or ""),
                       "skipped": case.find("skipped") is not None})
    return result


def main():
    assert len(sys.argv) == 2, "Pass root/owner's final stable commit; no implicit mutable HEAD."
    head = sys.argv[1]
    assert git("rev-parse", "HEAD") == head
    assert git("status", "--porcelain") == "", "Active branch must remain owner-stable."
    folder = OUT / ("campaign-" + head[:12])
    assert not folder.exists(), "Preserve prior run; never overwrite independent evidence."
    folder.mkdir()
    archive = folder / "baseline.zip"
    git("archive", "--format=zip", "--output=" + str(archive), head, "src", "tests", "config", "pyproject.toml")
    baseline, work = folder / "baseline", folder / "execution-copy"
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(baseline)
    immutable_pins = file_pins(baseline)
    assert len(immutable_pins) > 1000, "The archived source manifest must never be empty."
    shutil.copytree(baseline, work)
    active_before = {path: hashlib.sha256((BRANCH / path).read_bytes()).hexdigest() for path in immutable_pins}
    assert active_before == immutable_pins
    env = os.environ.copy()
    env.update(PYTHONPATH=str(work / "src") + os.pathsep + str(work), PYTHONDONTWRITEBYTECODE="1",
               PYTHONIOENCODING="utf-8", HYPOTHESIS_PROFILE="ci",
               HYPOTHESIS_STORAGE_DIRECTORY=str(folder / "hypothesis"),
               TEMP=str(folder / "temp"), TMP=str(folder / "temp"))
    (folder / "temp").mkdir()
    cases, adaptations = final_cases(cases_from_author(), baseline)
    (folder / "payload-adaptations.json").write_text(json.dumps(adaptations, indent=2), encoding="utf-8")
    # Validate every anchor before testing; a changed contract cannot silently mutate another function.
    for _, path, function, before, after, _ in cases:
        scoped_mutation((baseline / path).read_text(encoding="utf-8"), function, before, after)

    modules = {"trader_domain.settlement": "src/trader_domain/settlement.py",
               "trader_domain.risk_money": "src/trader_domain/risk_money.py",
               "trader_domain.risk_inputs": "src/trader_domain/risk_inputs.py",
               "trader_domain.venue_liquidation": "src/trader_domain/venue_liquidation.py",
               "trader.config.consistency": "src/trader/config/consistency.py",
               "tests.architecture.test_risk_static": "tests/architecture/test_risk_static.py"}
    probe = folder / "import_probe.py"
    probe.write_text("import importlib,json,hashlib\nfrom pathlib import Path\n"
                     "modules=" + repr(modules) + "\nroot=Path(" + repr(str(work)) + ")\nresult={}\n"
                     "for name,relative in modules.items():\n module=importlib.import_module(name)\n"
                     " path=Path(module.__file__).resolve()\n assert path==(root/relative).resolve(),(name,str(path))\n"
                     " result[name]={'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}\n"
                     "print(json.dumps(result))\n", encoding="utf-8")
    def probe_imports(label):
        run = subprocess.run([str(PYTHON), "-B", str(probe)], cwd=work, env=env,
                             capture_output=True, text=True, check=True)
        values = json.loads(run.stdout)
        (folder / f"{label}-imports.json").write_text(json.dumps(values, indent=2), encoding="utf-8")
        return values

    def pytest_run(label, nodes):
        xml = folder / f"{label}.xml"
        command = [str(PYTHON), "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                   "--hypothesis-seed=2026102402", "--basetemp=" + str(folder / "temp" / label),
                   "--junitxml=" + str(xml), *nodes]
        with (folder / f"{label}.log").open("w", encoding="utf-8") as log:
            run = subprocess.run(command, cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT,
                                 timeout=120, check=False)
        return run.returncode, junit(xml), command

    probe_imports("baseline")
    baseline_nodes = list(dict.fromkeys(case[-1] for case in cases))
    code, baseline_cases, command = pytest_run("baseline", baseline_nodes)
    assert code == 0 and baseline_cases and all(not row["failure"] and not row["error"] and not row["skipped"]
                                               for row in baseline_cases)
    results = []
    for name, path, function, before, after, test in cases:
        original = (baseline / path).read_bytes()
        target = work / path
        assert target.read_bytes() == original
        changed = scoped_mutation(original.decode("utf-8"), function, before, after)
        (folder / f"{name}.patch").write_text("".join(difflib.unified_diff(original.decode("utf-8").splitlines(True),
            changed.splitlines(True), fromfile=path, tofile=path)), encoding="utf-8")
        try:
            target.write_text(changed, encoding="utf-8", newline="\n")
            imports = probe_imports(name)
            code, run_cases, mutant_command = pytest_run(name, [test])
            failures = [row for row in run_cases if row["failure"] is not None]
            target_function = test.split("::", 1)[1]
            assert failures and all(row["name"].split("[", 1)[0] == target_function for row in failures)
            assert all(row["error"] is None and not row["skipped"] for row in run_cases)
            diagnostic = "\n".join(row["failure"] + "\n" + row["message"] for row in failures)
            assert not any(token in diagnostic for token in ("ImportError", "ModuleNotFoundError", "ERROR collecting"))
            if name.startswith("CTX-"):
                causal = "decimal.Inexact" in diagnostic and path.split("/")[-1] in diagnostic
            else:
                causal = "AssertionError" in diagnostic or "assert " in diagnostic
            assert code == 1 and causal
            results.append({"id": name, "status": "KILLED_CAUSAL", "returncode": code, "node": test,
                            "command": mutant_command, "cases": len(run_cases), "failures": len(failures),
                            "causal_kind": "decimal.Inexact" if name.startswith("CTX-") else "target assertion",
                            "mutated_source_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                            "failure_details": failures, "import_pins": imports})
        finally:
            target.write_bytes(original)
            assert file_pins(work) == immutable_pins
            assert target.read_bytes() == original
        (folder / "results-progress.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(name, "KILLED_CAUSAL; exact restore", flush=True)
    assert git("rev-parse", "HEAD") == head
    active_after = {path: hashlib.sha256((BRANCH / path).read_bytes()).hexdigest() for path in immutable_pins}
    assert active_after == active_before
    assert file_pins(baseline) == immutable_pins
    report = {"status": "SECOND_INDEPENDENT_MUTATION_VERIFICATION_GREEN", "head": head,
              "payload_adaptations": adaptations,
              "baseline_named_functions": baseline_nodes, "baseline_cases_passed": len(baseline_cases),
              "baseline_command": command, "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
              "immutable_snapshot_pins": immutable_pins, "active_worktree_unchanged": active_after == active_before,
              "baseline_unchanged": file_pins(baseline) == immutable_pins,
              "independent_implementation": "safe AST-read payload; AST-scoped splicing; fresh Git-object snapshot; independent import/JUnit causal proof",
              "mutations": results}
    (folder / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps({"head": head, "report": str(folder / "result.json"),
                                                "status": report["status"]}, indent=2), encoding="utf-8")
    print("20/20 independently verified; immutable baseline and active worktree unchanged.")


if __name__ == "__main__":
    main()
