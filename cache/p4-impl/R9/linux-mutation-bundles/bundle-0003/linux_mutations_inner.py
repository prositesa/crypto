"""Linux side of the cache-only R9 mutation adapter; one isolated container."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

SOURCE = Path("/src")
WORK = Path("/work")
EVIDENCE = Path("/evidence")
HARNESS = Path("/harness")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"Cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


LAUNCHER = r"""from pathlib import Path
import importlib
import json
import os
import platform
import sys
tree = Path(sys.argv[1]).resolve()
proof = Path(sys.argv[2]).resolve()
targets = json.loads(sys.argv[3])
sys.dont_write_bytecode = True
sys.path[:0] = [str(tree / "src"), str(tree), "/work"]
os.chdir(tree)
modules = {}
for relative in targets:
    module = importlib.import_module(relative.removeprefix("src/").removesuffix(".py").replace("/", "."))
    actual = Path(module.__file__).resolve()
    if actual != (tree / relative).resolve():
        raise RuntimeError("Import escaped private mutation snapshot: " + str(actual))
    modules[relative] = str(actual)
data = {"python": sys.version, "executable": sys.executable, "platform": sys.platform,
    "machine": platform.machine(), "ignore_environment": sys.flags.ignore_environment,
    "utf8_mode": sys.flags.utf8_mode, "filesystem_encoding": sys.getfilesystemencoding(),
    "environment": {k: os.environ.get(k) for k in (
        "PYTHONUTF8", "LANG", "LC_ALL", "TZ", "PYTHONHASHSEED", "HYPOTHESIS_PROFILE")},
    "modules": modules}
if sys.platform != "linux" or platform.python_version() != "3.14.8":
    raise RuntimeError("Wrong Linux/Python runtime")
if sys.flags.ignore_environment or os.environ.get("PYTHONHASHSEED") != "1":
    raise RuntimeError("Hash seed ignored or missing")
if sys.flags.utf8_mode != 1 or os.environ.get("LC_ALL") != "C":
    raise RuntimeError("Requested leg-B UTF8/locale configuration is missing")
proof.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
class RuntimeProof:
    def pytest_configure(self, config):
        from hypothesis import settings
        current = settings()
        profile = {"name": settings.get_current_profile_name(),
            "max_examples": current.max_examples, "derandomize": current.derandomize,
            "database_is_none": current.database is None, "deadline_is_none": current.deadline is None}
        data["hypothesis"] = profile
        proof.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        if profile != {"name": "gate", "max_examples": 500, "derandomize": True,
                       "database_is_none": True, "deadline_is_none": True}:
            raise RuntimeError("Hypothesis profile differs from registered gate profile")
import pytest
raise SystemExit(pytest.main(sys.argv[4:], plugins=[RuntimeProof()]))
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-mutant-timeout", type=int, default=300)
    args = parser.parse_args()
    if sys.platform != "linux" or platform.python_version() != "3.14.8":
        raise ValueError("Expected the pinned Linux Python 3.14.8 gate image")
    gate = load_module("linux_gate_mutation_inner", SOURCE / "scripts/linux_gate.py")
    bundle = json.loads((HARNESS / "bundle.json").read_text(encoding="utf-8"))
    for name, digest in bundle["bundle_files_sha256"].items():
        if sha((HARNESS / name).read_bytes()) != digest:
            raise ValueError(f"Read-only harness hash mismatch: {name}")
    if sha((SOURCE / "scripts/linux_gate.py").read_bytes()) != bundle["gate_script_sha256"]:
        raise ValueError("Mounted gate script no longer matches prepared bundle")
    original_manifest = json.loads((HARNESS / "original-manifest.json").read_text(encoding="utf-8"))
    expected = original_manifest["copied_inputs_sha256"]
    before = {name: sha((SOURCE / name).read_bytes()) for name in expected}
    if before != expected:
        raise ValueError("Read-only canonical input no longer matches original native manifest")
    env = gate.child_environment(
        {
            **gate.LEG_ENVIRONMENTS["B"],
            "LC_ALL": "C",
            "PYTHONHASHSEED": "1",
            "HYPOTHESIS_PROFILE": "gate",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    counts = gate.snapshot(SOURCE, WORK)
    preparation = {
        "snapshot": counts,
        "python": sys.version,
        "platform": sys.platform,
        "machine": platform.machine(),
        "environment": env,
        "gate_implementation_sha256": bundle["gate_script_sha256"],
        "locks": {},
        "canonical_manifest_inputs_verified": len(before),
    }
    for name, digest in bundle["locks_sha256"].items():
        actual = sha((WORK / name).read_bytes())
        image_lock = sha((Path("/opt/locks") / name).read_bytes())
        if actual != digest or image_lock != digest:
            raise ValueError(f"Mounted and image lock do not agree: {name}")
        preparation["locks"][name] = {"canonical_sha256": actual, "image_sha256": image_lock}
    commands = {
        "offline-install": list(gate.INSTALL_COMMAND),
        "pip-check": [gate.VENV_PYTHON, "-m", "pip", "check"],
        "lock-verify": [gate.VENV_PYTHON, "-I", "scripts/lock.py", "verify"],
        "installed-packages": [gate.VENV_PYTHON, "-m", "pip", "list", "--format=json"],
    }
    for name, command in commands.items():
        done = subprocess.run(
            command,
            cwd=WORK,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        (EVIDENCE / f"{name}.log").write_text(done.stdout + done.stderr, encoding="utf-8")
        preparation[name] = {"command": command, "exit": done.returncode}
        write_json(EVIDENCE / "runtime-preparation.json", preparation)
        if done.returncode:
            raise ValueError(f"Offline gate preparation failed: {name}")
    # The unchanged runner derives ROOT from three parent levels during import.
    # Preserve its original project-relative depth before rebinding canonical proofs.
    private_runner = WORK / ".cache/p4-impl/R9/run_mutations.py"
    private_runner.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HARNESS / "run_mutations.py", private_runner)
    runner = load_module("r9_fixed_runner_linux", private_runner)
    runner.ROOT = SOURCE  # Read-only canonical proofs use the actual host source mount.
    runner.RUNS = WORK / ".cache/p4-impl/R9/mutations"
    run = runner.RUNS / "linux-private"
    tree = run / "snapshot"
    tree.mkdir(parents=True)
    for name, digest in expected.items():
        data = (WORK / name).read_bytes()
        if sha(data) != digest:
            raise ValueError(f"Fresh gate work snapshot differs: {name}")
        destination = runner.inside(tree / name, tree)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    for name in ("manifest.json", "catalogue.json"):
        shutil.copyfile(HARNESS / name, run / name)
        shutil.copyfile(HARNESS / name, EVIDENCE / name)
    write_json(
        run / "results.json",
        {
            "schema": 1,
            "status": "prepared_not_run",
            "mutant_count": 142,
            "results": [],
            "mutation_acceptance_complete": False,
            "canonical_write_operations": 0,
        },
    )
    launcher = run / "launch_pytest.py"
    launcher.write_text(LAUNCHER, encoding="utf-8")
    original_write = runner.write_json

    def mirrored_write(path: Path, value: object) -> None:
        original_write(path, value)
        if path == run / "results.json":
            original_write(EVIDENCE / "results.json", value)

    def run_tests(
        private_run: Path, python: str, label: str, tests: list[str], timeout: int, files: list[str]
    ) -> dict:
        logs = EVIDENCE / "evidence"
        logs.mkdir(exist_ok=True)
        junit, log, proof, gate_report = (
            logs / f"{label}.{suffix}" for suffix in ("xml", "log", "imports.json", "gate.json")
        )
        if any(path.exists() for path in (junit, log, proof, gate_report)):
            raise ValueError(f"Refusing to overwrite Linux evidence: {label}")
        # No -I on pytest children: honor PYTHONHASHSEED=1 and leg-B environment.
        base = gate.leg_command(
            str(gate_report),
            ["--tb=short", "-p", "no:cacheprovider", f"--junitxml={junit}", *tests],
        )
        command = [python, str(launcher), str(tree), str(proof), json.dumps(files), *base[3:]]
        start = time.monotonic()
        try:
            process = subprocess.run(
                command,
                cwd=tree,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            output = error.stdout or b""
            log.write_text(
                output.decode("utf-8", errors="replace") if isinstance(output, bytes) else output,
                encoding="utf-8",
            )
            return {
                "exit": "timeout",
                "seconds": round(time.monotonic() - start, 3),
                "log": str(log),
                "test_targets": tests,
            }
        log.write_text(process.stdout, encoding="utf-8")
        parsed = runner.parse_junit(junit)
        return {
            "exit": process.returncode,
            "test_targets": tests,
            "log": str(log),
            "junit": str(junit),
            "import_proof": str(proof),
            "gate_report": str(gate_report),
            "seconds": round(time.monotonic() - start, 3),
            **parsed,
        }

    runner.write_json = mirrored_write
    runner.run_tests = run_tests
    try:
        runner.run_selected(run, gate.VENV_PYTHON, [], args.per_mutant_timeout)
    finally:
        after = {name: sha((SOURCE / name).read_bytes()) for name in expected}
        restored = all(
            sha((tree / name).read_bytes()) == digest for name, digest in expected.items()
        )
        write_json(
            EVIDENCE / "snapshot-proof.json",
            {
                "canonical_source_sha256_before": before,
                "canonical_source_sha256_after": after,
                "canonical_inputs_unchanged": before == after,
                "all_private_manifest_inputs_restored": restored,
                "canonical_write_operations": 0,
                "original_snapshot_never_read": True,
            },
        )
    result = json.loads((EVIDENCE / "results.json").read_text(encoding="utf-8"))
    catalogue = json.loads((HARNESS / "catalogue.json").read_text(encoding="utf-8"))
    complete = {r["id"] for r in result["results"]} == {r["id"] for r in catalogue["mutants"]}
    infrastructure = any(r["status"] not in {"killed", "survived"} for r in result["results"])
    if not complete or infrastructure or not restored or before != after:
        exit_code = 3
    else:
        exit_code = 0
    # Execution completeness is not acceptance: survivors/equivalences require explicit review.
    summary = {
        "schema": 1,
        "kind": "Linux leg-B exact142 mutation execution",
        "python": platform.python_version(),
        "machine": platform.machine(),
        "status": result["status"],
        "summary": result["summary"],
        "all142_executed": complete,
        "canonical_unchanged": before == after,
        "private_snapshot_restored": restored,
        "mutation_acceptance_complete": False,
        "steps": {"mutations": {"exit": exit_code, "report": str(EVIDENCE / "results.json")}},
    }
    write_json(EVIDENCE / "linux-summary.json", summary)
    print(gate.RESULT_MARKER + json.dumps(summary), flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
