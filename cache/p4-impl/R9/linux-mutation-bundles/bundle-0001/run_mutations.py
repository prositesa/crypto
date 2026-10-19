"""Pinned R9 mutation review in disposable cache harnesses; never writes canonical sources.

Prepare: python run_mutations.py prepare
Run:     python run_mutations.py run --run-dir <printed run directory> --ids R9-M03-entry

No result in this runner establishes the authoritative Docker gate. Only assertion failures
with exit 1, zero JUnit errors, and an unchanged test inventory count as mutation kills.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
REVIEW = ROOT / ".cache/p4-impl/R9"
RUNS = REVIEW / "mutations"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def inside(path: Path, parent: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(parent.resolve()):
        raise ValueError(f"Path escapes disposable cache harness: {path}")
    return resolved


def inputs() -> list[Path]:
    result = []
    for folder in ("src", "tests"):
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Refusing linked input: {path}")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                result.append(path)
    for name in ("pyproject.toml", "config/settings/defaults.export.toml"):
        result.append(ROOT / name)
    if any(not path.is_file() for path in result):
        raise ValueError("Missing/unreadable snapshot input")
    return result


def catalogue_module():
    spec = importlib.util.spec_from_file_location("r9_mutation_catalogue", REVIEW / "mutation_catalogue.py")
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load concrete catalogue builder")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LAUNCHER = '''from pathlib import Path
import importlib
import json
import os
import sys
tree = Path(sys.argv[1]).resolve()
proof = Path(sys.argv[2]).resolve()
targets = json.loads(sys.argv[3])
sys.dont_write_bytecode = True
sys.path[:0] = [str(tree / "src"), str(tree)]
os.chdir(tree)
modules = {}
for relative in targets:
    module = importlib.import_module(relative.removeprefix("src/").removesuffix(".py").replace("/", "."))
    actual = Path(module.__file__).resolve()
    if actual != (tree / relative).resolve():
        raise RuntimeError("Canonical/installed import escaped harness: " + str(actual))
    modules[relative] = str(actual)
proof.write_text(json.dumps({"python": sys.version, "executable": sys.executable, "modules": modules}, indent=2) + "\\n", encoding="utf-8")
import pytest
raise SystemExit(pytest.main(sys.argv[4:]))
'''


def prepare() -> Path:
    RUNS.mkdir(parents=True, exist_ok=True)
    index = 1
    while (RUNS / f"run-{index:04}").exists():
        index += 1
    run = RUNS / f"run-{index:04}"
    run.mkdir()
    tree = run / "snapshot"
    tree.mkdir()
    files = inputs()
    hashes = {path.relative_to(ROOT).as_posix(): sha(path.read_bytes()) for path in files}
    for source in files:
        relative = source.relative_to(ROOT)
        target = inside(tree / relative, tree)
        target.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        if sha(data) != hashes[relative.as_posix()]:
            raise ValueError(f"Canonical source changed during snapshot: {relative}")
        target.write_bytes(data)
    after_files = inputs()
    after = {path.relative_to(ROOT).as_posix(): sha(path.read_bytes()) for path in after_files}
    if hashes != after:
        raise ValueError("Canonical source/test inventory changed during capture; do not run this snapshot")
    catalogue = catalogue_module().build(tree)
    write_json(run / "catalogue.json", catalogue)
    write_json(REVIEW / "mutation-catalogue.json", catalogue)
    manifest = {"schema": 1, "kind": "disposable_test_harness", "canonical_root": str(ROOT),
        "copied_inputs_sha256": hashes, "source_sha256": catalogue["source_sha256"],
        "catalogue_sha256": sha((run / "catalogue.json").read_bytes()),
        "builder_sha256": sha((REVIEW / "mutation_catalogue.py").read_bytes()),
        "canonical_write_operations": 0,
        "capture_proof": "identical canonical inventory/hash before and after copy"}
    write_json(run / "manifest.json", manifest)
    (run / "launch_pytest.py").write_text(LAUNCHER, encoding="utf-8")
    write_json(run / "results.json", {"schema": 1, "status": "prepared_not_run",
        "run_dir": str(run), "mutant_count": len(catalogue["mutants"]), "results": [],
        "planning_gaps": catalogue["planning_gaps"], "mutation_acceptance_complete": False,
        "canonical_write_operations": 0})
    print(json.dumps({"run_dir": str(run), "mutants": len(catalogue["mutants"]),
        "planning_gaps": catalogue["planning_gaps"], "source_aliases": catalogue["source_aliases"]}, indent=2))
    return run


def parse_junit(path: Path) -> dict:
    if not path.is_file():
        return {"junit_missing": True}
    root = ET.parse(path).getroot()
    cases, skipped, failures = [], [], []
    errors = 0
    for case in root.iter("testcase"):
        name = (case.get("classname", ""), case.get("name", ""))
        cases.append(name)
        if case.find("skipped") is not None:
            skipped.append(name)
        errors += len(case.findall("error"))
        for failure in case.findall("failure"):
            message = failure.get("message", "")
            failures.append({"case": name, "type": failure.get("type", ""),
                "message": message[:2000], "assertion_failure":
                message.startswith(("assert ", "AssertionError", "Failed: DID NOT RAISE"))
                or "AssertionError" in failure.get("type", "")})
    # Collection/setup errors may live outside testcase, depending on pytest version.
    errors = max(errors, sum(int(suite.get("errors", "0")) for suite in root.iter("testsuite")))
    return {"tests": len(cases), "failures": len(failures), "errors": errors,
        "skipped": len(skipped), "case_inventory_sha256": sha(json.dumps(sorted(cases)).encode()),
        "skipped_inventory_sha256": sha(json.dumps(sorted(skipped)).encode()),
        "failure_details": failures}


def classify(result: dict, baseline: dict | None) -> str:
    if result.get("exit") == "timeout" or result.get("junit_missing") or result.get("errors", 0):
        return "infrastructure_error"
    if baseline is not None and any(result.get(key) != baseline.get(key) for key in
            ("tests", "case_inventory_sha256", "skipped_inventory_sha256")):
        return "test_inventory_changed"
    if result.get("exit") == 0 and result.get("tests", 0) > 0 and not result.get("failures"):
        return "passed" if baseline is None else "survived"
    if result.get("exit") == 1 and result.get("failures", 0) > 0 and not result.get("errors"):
        if all(item["assertion_failure"] for item in result["failure_details"]):
            return "killed" if baseline is not None else "baseline_failed"
        return "runtime_failure"
    return "infrastructure_error"


def run_tests(run: Path, python: str, label: str, tests: list[str], timeout: int, files: list[str]) -> dict:
    tree = run / "snapshot"
    logs = run / "evidence"
    logs.mkdir(exist_ok=True)
    junit, log, proof = (logs / f"{label}.{suffix}" for suffix in ("xml", "log", "imports.json"))
    if any(path.exists() for path in (junit, log, proof)):
        raise ValueError(f"Refusing to overwrite prior evidence for {label}")
    command = [python, "-I", str(run / "launch_pytest.py"), str(tree), str(proof), json.dumps(files),
        "-q", "--tb=short", "-p", "no:cacheprovider", f"--junitxml={junit}", *tests]
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTEST_ADDOPTS"):
        env.pop(key, None)
    env.update(PYTHONDONTWRITEBYTECODE="1", HYPOTHESIS_PROFILE="gate",
        HYPOTHESIS_STORAGE_DIRECTORY=str(run / "hypothesis"))
    start = time.monotonic()
    try:
        process = subprocess.run(command, cwd=tree, env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired as error:
        output = error.stdout or b""
        log.write_text(output.decode("utf-8", errors="replace") if isinstance(output, bytes) else output,
            encoding="utf-8")
        return {"exit": "timeout", "seconds": round(time.monotonic() - start, 3), "log": str(log)}
    log.write_text(process.stdout, encoding="utf-8")
    parsed = parse_junit(junit)
    return {"exit": process.returncode, "test_targets": tests, "log": str(log), "junit": str(junit),
        "import_proof": str(proof), "seconds": round(time.monotonic() - start, 3), **parsed}


def run_selected(run_path: Path, python: str, selected: list[str], timeout: int) -> None:
    run = inside(run_path, RUNS)
    if run == RUNS.resolve() or not (run / "manifest.json").is_file():
        raise ValueError("Expected one prepared run directory inside the R9 mutation cache")
    tree = inside(run / "snapshot", run)
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if sha((run / "catalogue.json").read_bytes()) != manifest["catalogue_sha256"]:
        raise ValueError("Catalogue no longer matches the fixed manifest")
    catalogue = json.loads((run / "catalogue.json").read_text(encoding="utf-8"))
    for name, digest in manifest["copied_inputs_sha256"].items():
        if sha(inside(tree / name, tree).read_bytes()) != digest:
            raise ValueError(f"Snapshot input changed before the run: {name}")
    mutants = catalogue["mutants"]
    known = {item["id"] for item in mutants}
    if set(selected) - known:
        raise ValueError(f"Unknown mutant IDs: {sorted(set(selected) - known)}")
    if selected:
        mutants = [item for item in mutants if item["id"] in selected]
    originals = {name: (tree / name).read_bytes() for name in catalogue["source_sha256"]}
    canonical_before = {name: sha((ROOT / name).read_bytes()) for name in originals}
    report = json.loads((run / "results.json").read_text(encoding="utf-8"))
    completed = {item["id"] for item in report["results"]}
    mutants = [item for item in mutants if item["id"] not in completed]
    report.update(status="running", python=python,
        python_version=subprocess.check_output([python, "--version"], text=True).strip(),
        selected_ids=[item["id"] for item in mutants], mutation_acceptance_complete=False)
    baselines = report.setdefault("baselines", {})

    def save() -> None:
        write_json(run / "results.json", report)

    save()
    try:
        for mutation in mutants:
            tests = mutation["tests"]
            missing = [name for name in tests if not (tree / name.split("::", 1)[0]).is_file()]
            if missing:
                report["results"].append({"id": mutation["id"], "status": "missing_tests", "missing": missing})
                save()
                continue
            baseline_id = sha(json.dumps(tests).encode())[:16]
            if baseline_id not in baselines:
                baseline = run_tests(run, python, f"baseline-{baseline_id}", tests, timeout, list(originals))
                baseline["status"] = classify(baseline, None)
                baselines[baseline_id] = baseline
                save()
            baseline = baselines[baseline_id]
            if baseline["status"] != "passed":
                report["status"] = "baseline_failed"
                print(f"Baseline {baseline_id} failed; stopping before mutation", flush=True)
                break
            target = inside(tree / mutation["path"], tree)
            original = originals[mutation["path"]]
            source = original.decode("utf-8")
            # Normalise only the disposable target in the same way as catalogue read_text.
            source = source.replace("\r\n", "\n")
            old, new = mutation["old"], mutation["new"]
            entry = {"id": mutation["id"], "path": mutation["path"], "old_matches": source.count(old),
                "mutant_source_sha256": mutation["mutant_source_sha256"],
                "mutant_bundle_sha256": mutation["mutant_bundle_sha256"], "baseline": baseline_id}
            if source.count(old) != 1:
                entry["status"] = "target_mismatch"
            else:
                changed = source.replace(old, new, 1).encode("utf-8")
                if sha(changed) != mutation["mutant_source_sha256"]:
                    raise ValueError(f"Mutant hash mismatch before write: {mutation['id']}")
                try:
                    target.write_bytes(changed)
                    entry.update(run_tests(run, python, mutation["id"], tests, timeout, list(originals)))
                    entry["status"] = classify(entry, baseline)
                finally:
                    target.write_bytes(original)
                entry["byte_exact_restored"] = target.read_bytes() == original
                if not entry["byte_exact_restored"]:
                    raise ValueError(f"Restoration failed: {target}")
            report["results"].append(entry)
            save()
            print(f"{entry['id']}: {entry['status']}; failures={entry.get('failures')}, errors={entry.get('errors')}", flush=True)
    finally:
        # Even interrupted pytest runs restore only this disposable harness's original bytes.
        for name, data in originals.items():
            inside(tree / name, tree).write_bytes(data)
        report["snapshot_sources_restored"] = all((tree / name).read_bytes() == data for name, data in originals.items())
        canonical_after = {name: sha((ROOT / name).read_bytes()) for name in originals}
        report["canonical_source_sha256_before"] = canonical_before
        report["canonical_source_sha256_after"] = canonical_after
        report["canonical_sources_unchanged_during_run"] = canonical_before == canonical_after
        report["canonical_matches_snapshot"] = canonical_after == catalogue["source_sha256"]
        report["canonical_write_operations"] = 0
        report["summary"] = dict(Counter(item["status"] for item in report["results"]))
        if report["status"] != "baseline_failed":
            report["status"] = "needs_review"
        # Completing the catalogue never silently accepts planning gaps, survivors, or stale source.
        report["mutation_acceptance_complete"] = False
        save()
        print(json.dumps({"status": report["status"], "summary": report["summary"],
            "restored": report["snapshot_sources_restored"], "canonical_unchanged": report["canonical_sources_unchanged_during_run"]}), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "run"))
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--ids", nargs="*", default=[])
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare()
    elif args.run_dir is None:
        parser.error("run requires --run-dir from an existing prepare result")
    else:
        run = inside(args.run_dir, RUNS)
        lock = run / "execution.lock"
        # Prevent two reviewers from mutating the same disposable snapshot concurrently.
        with lock.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getpid(), "run_dir": str(run)}) + "\n")
        try:
            python = str(Path(args.python).resolve()) if Path(args.python).is_file() else args.python
            run_selected(run, python, args.ids, args.timeout)
        finally:
            lock.unlink()


if __name__ == "__main__":
    main()
