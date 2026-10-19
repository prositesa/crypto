"""Offline disposable Linux side of the ignored R10 execution harness."""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time
import traceback

sys.path.insert(0, "/harness")
from r10_mutation_exec_common import (
    EQUIVALENT, PRUNED, bytecode_files, inside, inventory, json_bytes, mutated_bytes, save, sha, validate_catalogue, walk_error,
)

SOURCE, WORK, HARNESS, EVIDENCE = map(Path, ("/src", "/work", "/harness", "/evidence"))
PYTHON = "/opt/venv/bin/python"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load pinned harness dependency")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalogue-sha256", required=True)
    parser.add_argument("--bundle-sha256", required=True)
    parser.add_argument("--per-test-timeout", type=int, required=True)
    args = parser.parse_args()
    bundle_raw = (HARNESS / "bundle.json").read_bytes()
    if sha(bundle_raw) != args.bundle_sha256:
        raise ValueError("Bundle manifest differs from host's explicit hash")
    bundle = json.loads(bundle_raw)
    for name, expected in bundle["harness_sha256"].items():
        if sha(inside(HARNESS, name).read_bytes()) != expected:
            raise ValueError("Pinned harness file changed: " + name)
    if not 1 <= args.per_test_timeout <= 3600:
        raise ValueError("Invalid per-selector timeout")
    before = inventory(SOURCE)
    if before != bundle["canonical_sha256"]:
        raise ValueError("Canonical inventory differs before private capture")
    catalogue = validate_catalogue((HARNESS / "catalogue.json").read_bytes(), args.catalogue_sha256, SOURCE)
    if args.catalogue_sha256 != bundle["catalogue_sha256"]:
        raise ValueError("Catalogue/bundle explicit hashes differ")
    selected = bundle["selected_ids"]
    rows = [row for row in catalogue["mutants"] if row["id"] in selected]
    if len(rows) != len(selected):
        raise ValueError("Selected immutable catalogue IDs changed")
    originals = {}
    for relative, expected in before.items():
        source, target = inside(SOURCE, relative), inside(WORK, relative)
        raw = source.read_bytes()
        if sha(raw) != expected:
            raise ValueError("Canonical input changed during copy: " + relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        target.chmod(0o644)
        if relative in {row["path"] for row in rows}:
            originals[relative] = raw
    if inventory(SOURCE) != before or any(sha(inside(WORK, path).read_bytes()) != digest for path, digest in before.items()):
        raise ValueError("Private snapshot does not match complete immutable inventory")
    gate = load("r10_pinned_linux_gate", WORK / "scripts/linux_gate.py")
    if gate.PRUNED_DIRECTORIES != PRUNED:
        raise ValueError("Source inventory pruning differs from pinned gate policy")
    classifier = load("r10_pinned_r9_classifier", HARNESS / "r9_classifier.py")

    def private_inventory() -> dict[str, str]:
        result = {}
        for current, folders, files in WORK.walk(top_down=True, on_error=walk_error):
            folders[:] = sorted(set(folders) - gate.PRUNED_DIRECTORIES)
            for name in sorted(files):
                path = current / name
                if path.is_symlink() or not path.is_file():
                    raise ValueError("Unexpected linked/nonregular private input")
                result[path.relative_to(WORK).as_posix()] = sha(path.read_bytes())
        return result

    private_base = None
    env = gate.child_environment({
        **gate.LEG_ENVIRONMENTS["B"], "LC_ALL": "C", "PYTHONHASHSEED": "1",
        "PYTHONDONTWRITEBYTECODE": "1", "HYPOTHESIS_PROFILE": "gate",
        "PYTHONPATH": "/work/src:/work", "HYPOTHESIS_STORAGE_DIRECTORY": "/scratch/hypothesis",
    })
    report = {
        "schema": "r10-mutation-execution-v1", "status": "preparing", "results": [], "baselines": {},
        "catalogue_sha256": args.catalogue_sha256, "bundle_sha256": args.bundle_sha256,
        "selected_ids": selected, "image_id": bundle["image_id"], "python": sys.version,
        "runtime_platform": sys.platform, "runtime_machine": platform.machine(),
        "environment": env, "canonical_sha256_before": before, "canonical_write_operations": 0,
        "mutation_acceptance_complete": False, "manual_primary_oracle_review_required": True,
    }

    def checkpoint() -> None:
        save(EVIDENCE / "results.json", report)

    def command(label: str, argv: list[str], timeout: int) -> dict:
        started = time.monotonic()
        process = subprocess.Popen(argv, cwd=WORK, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding="utf-8", errors="replace", start_new_session=True)
        try:
            stdout, stderr = process.communicate(timeout=timeout)
            result = {"exit": process.returncode, "stdout": stdout, "stderr": stderr}
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            # Drain/wait before any next edit. If liveness stays uncertain,
            # abort this entire run/container rather than advance another case.
            try:
                stdout, stderr = process.communicate(timeout=10)
            except subprocess.TimeoutExpired as failure:
                raise RuntimeError("Killed pytest process group did not drain; aborting run") from failure
            result = {"exit": "timeout", "stdout": stdout, "stderr": stderr,
                      "process_group_killed_and_drained": True}
        result.update(command=argv, seconds=round(time.monotonic() - started, 6))
        log = EVIDENCE / (label + ".log")
        with log.open("x", encoding="utf-8") as stream:
            stream.write(result.pop("stdout") + result.pop("stderr"))
        result["log"] = log.name
        return result

    module_paths = sorted({row["path"] for row in catalogue["mutants"]})
    base_modules = {path: before[path] for path in module_paths}

    def pytest(label: str, targets: list[str], module_hashes: dict[str, str]) -> dict:
        removed = bytecode_files(WORK)
        for path in removed:
            path.unlink()
        if bytecode_files(WORK):
            raise ValueError("Private bytecode cleanup incomplete")
        proof, junit, request = (EVIDENCE / f"{label}.{suffix}" for suffix in ("imports.json", "xml", "request.json"))
        save(request, {"module_sha256": module_hashes, "targets": targets,
                       "private_bytecode_removed": [path.relative_to(WORK).as_posix() for path in removed],
                       "zero_private_bytecode_before_child": True}, exclusive=True)
        argv = [PYTHON, "/harness/r10_mutation_pytest.py", str(WORK), str(proof), str(request),
                "-q", "--tb=short", "-p", "no:cacheprovider", "--continue-on-collection-errors",
                "-o", "verbosity_assertions=2", "--basetemp=/scratch/basetemp",
                f"--junitxml={junit}", *targets]
        result = command(label, argv, args.per_test_timeout)
        result.update(test_targets=targets, junit=junit.name, import_proof=proof.name,
                      **classifier.parse_junit(junit))
        try:
            identity = json.loads(proof.read_bytes())
            expected = {path: {"path": str(inside(WORK, path)), "sha256": digest}
                        for path, digest in module_hashes.items()}
            result["runtime_proof_valid"] = (
                identity["configured"] and identity["finished"]
                and identity["pytest_exit"] == result["exit"] and identity["modules"] == expected
                and identity["zero_private_bytecode_before_imports"] and identity["zero_private_bytecode_after_tests"]
                and identity["collected_nodeids"] and len(identity["collected_nodeids"]) == result["tests"]
            )
            result["collection_inventory_sha256"] = sha(json_bytes(sorted(identity["collected_nodeids"])))
        except (OSError, ValueError, KeyError):
            result["runtime_proof_valid"] = False
        return result

    def classify(result: dict, baseline: dict | None) -> str:
        if not result.get("runtime_proof_valid"):
            return "infrastructure_error"
        if baseline is not None and result.get("collection_inventory_sha256") != baseline.get("collection_inventory_sha256"):
            return "test_inventory_changed"
        status = classifier.classify(result, baseline)
        if baseline is None and status == "passed" and result.get("skipped", 0):
            return "unexpected_baseline_skip"
        # An assertion about a failed child startup must not disguise infra as a kill.
        if status == "killed":
            import xml.etree.ElementTree as ET
            failures = "\n".join(node.text or "" for node in ET.parse(EVIDENCE / result["junit"]).iter("failure"))
            if any(token in failures for token in ("ModuleNotFoundError:", "ImportError:", "SyntaxError:", "IndentationError:")):
                return "runtime_failure"
        return status

    checkpoint()
    try:
        if sys.platform != "linux" or platform.python_version() != "3.14.8" or platform.machine() != "x86_64":
            raise ValueError("Wrong pinned Linux/Python runtime")
        preparation = []
        for lock in gate.IMAGE_LOCKS:
            expected = bundle["canonical_sha256"][lock]
            if sha((Path("/opt/locks") / lock).read_bytes()) != expected:
                raise ValueError("Actual image lock differs from canonical frozen lock: " + lock)
        for label, argv in (
            ("offline-install", list(gate.INSTALL_COMMAND)),
            ("pip-check", [PYTHON, "-m", "pip", "check"]),
            ("lock-verify", [PYTHON, "-I", "scripts/lock.py", "verify"]),
            ("packages", [PYTHON, "-m", "pip", "list", "--format=json"]),
        ):
            step = command(label, argv, 180)
            preparation.append({"label": label, **step})
            report["preparation"] = preparation
            checkpoint()
            if step["exit"] != 0:
                raise ValueError("Offline image preparation failed: " + label)
        if any(sha(inside(WORK, path).read_bytes()) != digest for path, digest in before.items()):
            raise ValueError("Offline install altered frozen canonical inputs")
        private_base = private_inventory()
        report["private_postinstall_original_sha256"] = private_base
        report["status"] = "running_focused_baselines"
        # Every unique runnable selector set passes before ANY source mutation.
        groups = {tuple(sorted(row["tests"])) for row in rows if row["status"] != EQUIVALENT}
        for targets in sorted(groups):
            ident = sha(json_bytes(targets))[:20]
            baseline = pytest("baseline-" + ident, list(targets), base_modules)
            baseline["status"] = classify(baseline, None)
            report["baselines"][ident] = baseline
            checkpoint()
            if private_inventory() != private_base:
                raise ValueError("A baseline changed private source/test/fixture inventory")
            if baseline["status"] != "passed":
                report["status"] = "baseline_failed_no_mutants_run"
                return 1
        report["status"] = "running_mutants"
        for row in rows:
            if row["status"] == EQUIVALENT:
                report["results"].append({"id": row["id"], "status": "proven_equivalent_not_executed",
                                          "proof": row["equivalence_proof"], "kill_credit": 0})
                checkpoint()
                continue
            target = inside(WORK, row["path"])
            original = originals[row["path"]]
            if target.read_bytes() != original:
                raise ValueError("Private source was not restored before next mutation")
            changed = mutated_bytes(original, row)
            compile(changed, str(target), "exec", dont_inherit=True)
            ident = sha(json_bytes(tuple(sorted(row["tests"]))))[:20]
            baseline = report["baselines"][ident]
            modules = {**base_modules, row["path"]: sha(changed)}
            entry = {"id": row["id"], "path": row["path"], "scope": row["scope"],
                     "base_source_sha256": sha(original), "mutant_source_sha256": sha(changed),
                     "baseline": ident, "primary_oracle": row["primary_oracle"]}
            try:
                target.write_bytes(changed)
                entry.update(pytest(row["id"], sorted(row["tests"]), modules))
                entry["status"] = classify(entry, baseline)
            finally:
                target.write_bytes(original)
                entry["byte_exact_restored"] = target.read_bytes() == original
            if not entry["byte_exact_restored"]:
                raise ValueError("Private mutation restoration failed")
            # All non-target source/tests/fixtures must still match the frozen tree.
            if private_inventory() != private_base:
                raise ValueError("Private original inventory changed beyond the single edit")
            entry["automatic_candidate_only"] = entry["status"] == "killed"
            report["results"].append(entry)
            checkpoint()
            print(json.dumps({"id": row["id"], "status": entry["status"]}), flush=True)
        report["status"] = "executed_needs_primary_oracle_review"
        return 0
    except BaseException as error:
        report["status"] = "infrastructure_or_harness_error"
        report["error"] = str(error)
        report["traceback"] = traceback.format_exc()
        return 3
    finally:
        for path, raw in originals.items():
            inside(WORK, path).write_bytes(raw)
        report["private_original_sha256_restored"] = all(
            sha(inside(WORK, path).read_bytes()) == digest for path, digest in before.items())
        if private_base is not None:
            report["private_original_sha256_restored"] &= private_inventory() == private_base
        try:
            after = inventory(SOURCE)
            report["canonical_sha256_after"] = after
            report["canonical_unchanged"] = before == after
        except Exception as error:
            report["canonical_unchanged"] = False
            report["canonical_inventory_error"] = str(error)
        report["summary"] = dict(Counter(row["status"] for row in report["results"]))
        report["mutation_acceptance_complete"] = False
        checkpoint()


if __name__ == "__main__":
    raise SystemExit(main())
