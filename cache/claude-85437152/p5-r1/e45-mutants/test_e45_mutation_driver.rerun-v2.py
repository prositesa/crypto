"""Scratch E4/E5 mutation driver: runs inside the leg-B container snapshot /work only.

Each mutant is applied to the container's snapshot copy, the E4/E5 group is run in a child
pytest with the inherited leg-B environment, and the original bytes are restored and checked
by SHA-256 before the next mutant. The host worktree is never written.
"""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

WORK = Path("/work")
SCRATCH = Path("/scratch/e45mut")
GROUP = [
    "tests/unit/store/test_e4_audit.py",
    "tests/unit/store/test_e4_journal.py",
    "tests/unit/store/test_e4_migrate.py",
    "tests/unit/store/test_e4_paper.py",
    "tests/unit/store/test_e4_repositories.py",
    "tests/unit/store/test_e4_risk.py",
    "tests/unit/store/test_e4_tx1.py",
    "tests/unit/store/test_amendments.py",
    "tests/unit/store/test_execution_runtime.py",
    "tests/unit/store/test_risk_publication.py",
    "tests/unit/execution/test_ejournal.py",
    "tests/unit/execution/test_emergency_config.py",
    "tests/unit/execution/test_ej_replay.py",
    "tests/unit/execution/test_journal_sink_contract.py",
    "tests/unit/service/test_execution_store.py",
]
# Pre-existing RED on f3e0b7be3 (baseline run e45-mut-baseline/run-0001: assert 3 == 1, stale
# schema version after 0003). Deselected only so the control is a clean kill oracle.
PREEXISTING_RED = [
    "tests/unit/service/test_execution_store.py::test_service_native_startup_logs_observed_schema_and_closes_writer_on_early_stop",
    "tests/unit/service/test_execution_store.py::test_service_normal_heartbeat_lifecycle_uses_real_store_without_claiming_preflight_ready",
    "tests/unit/service/test_execution_store.py::test_service_hub_failure_closes_real_writer_and_other_owned_resources",
    "tests/unit/service/test_execution_store.py::test_service_startup_audit_failure_never_starts_market_and_releases_actual_store",
]
for _node in PREEXISTING_RED:
    GROUP.extend(["--deselect", _node])
RUN_TIMEOUT_S = 1500
SUMMARY = re.compile(r"(\d+) (passed|failed|error|errors|skipped|deselected|xfailed|xpassed)")


def emit(document: dict) -> None:
    os.write(1, ("E45MUT " + json.dumps(document, sort_keys=True) + "\n").encode("utf-8"))


def clear_bytecode() -> None:
    for cache in (WORK / "src").rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)


def child(tag: str, paths: list[str], maxfail: int | None) -> dict:
    clear_bytecode()
    basetemp = SCRATCH / tag
    command = [
        sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
        f"--basetemp={basetemp}", "-o", "verbosity_assertions=2",
    ]
    if maxfail is not None:
        command.append(f"--maxfail={maxfail}")
    command.extend(paths)
    started = time.monotonic()
    try:
        done = subprocess.run(
            command, cwd=WORK, env=dict(os.environ), capture_output=True, text=True,
            timeout=RUN_TIMEOUT_S, check=False,
        )
        output, code, timed_out = done.stdout + done.stderr, done.returncode, False
    except subprocess.TimeoutExpired as expired:
        raw = (expired.stdout or b"") + (expired.stderr or b"")
        output = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        code, timed_out = None, True
    shutil.rmtree(basetemp, ignore_errors=True)
    lines = output.splitlines()
    failed = [line for line in lines if line.startswith(("FAILED ", "ERROR "))]
    counts: dict[str, int] = {}
    for line in reversed(lines):
        found = SUMMARY.findall(line)
        if found and (" in " in line):
            counts = {kind: int(number) for number, kind in found}
            break
    detail = [line for line in lines if line.startswith("E ")][:12]
    return {
        "exit": code,
        "timed_out": timed_out,
        "seconds": round(time.monotonic() - started, 1),
        "counts": counts,
        "failed": failed[:12],
        "first_errors": detail,
        "tail": lines[-3:],
    }


def load_catalogue() -> list[dict]:
    path = Path(__file__).with_name("e45_mutants.py")
    spec = importlib.util.spec_from_file_location("e45_mutants", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(module.MUTANTS)


def test_e45_mutation_campaign() -> None:
    assert WORK.is_dir() and (WORK / "src/trader/store/journal_db.py").is_file()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    catalogue = load_catalogue()
    pristine = {
        item["file"]: hashlib.sha256((WORK / item["file"]).read_bytes()).hexdigest()
        for item in catalogue
    }
    # Rerun v2: only the mutants whose v1 group run was voided by the driver's own long
    # basetemp (sun_path 108-byte limit in tests/unit/service/test_execution_store.py). The
    # pristine control passed twice on identical inputs in v1 and is not repeated.
    selected = {"M20", "M21", "M22"}
    catalogue = [item for item in catalogue if item["id"][:3] in selected]
    assert len(catalogue) == len(selected)
    restore_problems: list[str] = []
    for item in catalogue:
        target = WORK / item["file"]
        original = target.read_bytes()
        text = original.decode("utf-8")
        assert text.count(item["old"]) == 1, item["id"]
        result: dict = {"id": item["id"], "file": item["file"]}
        try:
            target.write_bytes(text.replace(item["old"], item["new"]).encode("utf-8"))
            tag = item["id"][:3].lower()
            if "witness" in item:
                result["witness"] = item["witness"]
                result["witness_run"] = child(tag + "w", [item["witness"]], None)
            result["group_run"] = child(tag, GROUP, None)
            group = result["group_run"]
            killed = group["timed_out"] or group["exit"] not in (0, None)
            if not killed and item.get("extra"):
                result["extra_run"] = child(tag + "x", item["extra"], 3)
                extra = result["extra_run"]
                result["killed_outside_group"] = extra["timed_out"] or extra["exit"] not in (0, None)
            result["verdict"] = "KILLED" if killed else "SURVIVED"
        finally:
            target.write_bytes(original)
            after = hashlib.sha256(target.read_bytes()).hexdigest()
            result["restored_byte_exact"] = after == pristine[item["file"]]
            if not result["restored_byte_exact"]:
                restore_problems.append(item["id"])
        emit(result)
    assert not restore_problems, restore_problems
