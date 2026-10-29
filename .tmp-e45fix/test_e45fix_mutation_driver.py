"""Scratch E4/E5 fix re-trial driver: runs inside the linux_gate container snapshot /work only.

CONTROL: every witness on the pristine snapshot must pass. Then each mutant is applied to
the snapshot copy, only its witness test(s) run in a child pytest with the inherited leg
environment, and the original bytes are restored and SHA-256 checked before the next one.
The host worktree is never written.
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
SCRATCH = Path("/scratch/e45fix")
RUN_TIMEOUT_S = 900
SUMMARY = re.compile(r"(\d+) (passed|failed|error|errors|skipped|deselected|xfailed|xpassed)")


def emit(document: dict) -> None:
    os.write(1, ("E45FIX " + json.dumps(document, sort_keys=True) + "\n").encode("utf-8"))


def clear_bytecode() -> None:
    for cache in (WORK / "src").rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)


def child(tag: str, paths: list[str]) -> dict:
    clear_bytecode()
    basetemp = SCRATCH / tag
    command = [
        sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
        f"--basetemp={basetemp}", "-o", "verbosity_assertions=2", *paths,
    ]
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
    counts: dict[str, int] = {}
    for line in reversed(lines):
        found = SUMMARY.findall(line)
        if found and " in " in line:
            counts = {kind: int(number) for number, kind in found}
            break
    return {
        "exit": code,
        "timed_out": timed_out,
        "seconds": round(time.monotonic() - started, 1),
        "counts": counts,
        "failed": [line for line in lines if line.startswith(("FAILED ", "ERROR "))][:12],
        "first_errors": [line for line in lines if line.startswith("E ")][:8],
        "tail": lines[-3:],
    }


def load_catalogue() -> list[dict]:
    path = Path(__file__).with_name("e45fix_mutants.py")
    spec = importlib.util.spec_from_file_location("e45fix_mutants", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(module.MUTANTS)


def test_e45fix_mutation_retrial() -> None:
    assert WORK.is_dir() and (WORK / "src/trader/store/journal_db.py").is_file()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    catalogue = load_catalogue()
    pristine = {
        item["file"]: hashlib.sha256((WORK / item["file"]).read_bytes()).hexdigest()
        for item in catalogue
    }
    for item in catalogue:
        text = (WORK / item["file"]).read_text(encoding="utf-8")
        assert text.count(item["old"]) == 1, item["id"]
    witnesses = sorted({node for item in catalogue for node in item["witness"]})
    control = child("control", witnesses)
    emit({"id": "CONTROL-PRISTINE", **control})
    assert control["exit"] == 0 and not control["timed_out"], control
    restore_problems: list[str] = []
    verdicts: dict[str, str] = {}
    for item in catalogue:
        target = WORK / item["file"]
        original = target.read_bytes()
        text = original.decode("utf-8")
        result: dict = {"id": item["id"], "file": item["file"], "witness": item["witness"]}
        try:
            target.write_bytes(text.replace(item["old"], item["new"]).encode("utf-8"))
            run = child(item["id"][:3].lower(), item["witness"])
            result["witness_run"] = run
            killed = run["timed_out"] or run["exit"] not in (0, None)
            result["verdict"] = "KILLED" if killed else "SURVIVED"
            verdicts[item["id"]] = result["verdict"]
        finally:
            target.write_bytes(original)
            after = hashlib.sha256(target.read_bytes()).hexdigest()
            result["restored_byte_exact"] = after == pristine[item["file"]]
            if not result["restored_byte_exact"]:
                restore_problems.append(item["id"])
        emit(result)
    emit({"id": "SUMMARY", "verdicts": verdicts})
    assert not restore_problems, restore_problems
