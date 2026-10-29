"""Scratch E11 mutation driver: runs inside the leg-B container snapshot /work only.

Each mutant is applied to the container's snapshot copy, the E11 group is run in a child pytest
with the inherited leg-B environment (stop at the first failure), and the original bytes are
restored and checked by SHA-256 before the next mutant. The host worktree is never written.
config.json beside this file may hold {"only": ["M01"], "controls": false}.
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
SCRATCH = Path("/scratch/e11mut")
GROUP = [
    "tests/unit/execution/test_intake.py",
    "tests/unit/execution/test_rate_governor.py",
    "tests/unit/service/test_trade_rates.py",
    "tests/unit/bus/test_outbox.py",
    "tests/unit/execution/test_dispatch.py",
    "tests/unit/execution/test_dispatch_runtime.py",
    "tests/unit/execution/test_oms.py",
    "tests/unit/execution/test_oms_fills.py",
    "tests/unit/execution/test_native_oms_outcome.py",
    "tests/unit/execution/test_ownership_supplier.py",
    "tests/unit/store/test_e4_journal.py",
    "tests/unit/execution/test_oms_properties.py",
]
RUN_TIMEOUT_S = 2400
SUMMARY = re.compile(r"(\d+) (passed|failed|error|errors|skipped|deselected|xfailed|xpassed)")


def emit(document: dict) -> None:
    os.write(1, ("E11MUT " + json.dumps(document, sort_keys=True) + "\n").encode("utf-8"))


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
    return {
        "exit": code,
        "timed_out": timed_out,
        "seconds": round(time.monotonic() - started, 1),
        "counts": counts,
        "failed": failed[:6],
        "tail": lines[-3:],
    }


def config() -> dict:
    path = Path(__file__).with_name("config.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def load_catalogue() -> list[dict]:
    path = Path(__file__).with_name("e11_mutants.py")
    spec = importlib.util.spec_from_file_location("e11_mutants", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    only = set(config().get("only", []))
    return [item for item in module.MUTANTS if not only or item["id"] in only]


def test_e11_mutation_campaign() -> None:
    assert WORK.is_dir() and (WORK / "src/trader/execution/dispatch.py").is_file()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    catalogue = load_catalogue()
    controls = bool(config().get("controls", True))
    pristine = {
        item["file"]: hashlib.sha256((WORK / item["file"]).read_bytes()).hexdigest()
        for item in catalogue
    }
    if controls:
        control = child("control-before", GROUP, None)
        emit({"id": "CONTROL-BEFORE", **control})
        assert control["exit"] == 0, "pristine control failed; campaign not run"
    restore_problems: list[str] = []
    for item in catalogue:
        target = WORK / item["file"]
        original = target.read_bytes()
        text = original.decode("utf-8")
        assert text.count(item["old"]) == 1, item["id"]
        result: dict = {"id": item["id"], "label": item["label"], "file": item["file"]}
        try:
            target.write_bytes(text.replace(item["old"], item["new"]).encode("utf-8"))
            result["group_run"] = child(item["id"], GROUP, 1)
            group = result["group_run"]
            killed = group["timed_out"] or group["exit"] not in (0, None)
            result["verdict"] = "KILLED" if killed else "SURVIVED"
        finally:
            target.write_bytes(original)
            after = hashlib.sha256(target.read_bytes()).hexdigest()
            result["restored_byte_exact"] = after == pristine[item["file"]]
            if not result["restored_byte_exact"]:
                restore_problems.append(item["id"])
        emit(result)
    if controls:
        control_after = child("control-after", GROUP, None)
        emit({"id": "CONTROL-AFTER", **control_after})
        assert control_after["exit"] == 0, "restored control failed"
    assert not restore_problems, restore_problems
