"""Mutation runner for the fix run (scratch). Works ONLY on the copy under .cache/fixB/work.

Each mutant: read the file as bytes, replace exactly one occurrence of ``old`` by ``new``, run the
pytest targets, restore the original bytes in a ``finally``, append one line to results.jsonl.
Usage: python runmut.py [ids...]   (no ids: every mutant of mutants.json)
"""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO/.cache/fixB")
WORK = ROOT / "work"
PY = r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
RESULTS = ROOT / "results.jsonl"
D = "tests/unit/marketdata/"
TARGETS = {
    "T9-78": ["tests/unit/domain/test_market_quality.py"],
    "T11-04": [D + "test_link.py"],
    "T11-26": [D + "test_link.py"],
    "T11-27": [D + "test_link.py"],
    "T11-44": [D + "test_rotation.py"],
    "T11-59": [D + "test_supervisor_lifecycle.py"],
    "T11-60": [D + "test_supervisor_lifecycle.py"],
    "T11-72": [D + "test_supervisor_lifecycle.py"],
    "T11-58": [D + "test_ingest.py"],
    "T12-12": [D + "test_resync.py"],
    "T12-14": [D + "test_resync.py"],
    "T12-17": [D + "test_topcheck.py"],
    "T12-32": [D + "test_snapshots.py"],
    "T12-43": [D + "test_book_sync_core.py"],
    "T12-47": [D + "test_book_sync_core.py"],
    "T12-50": [D + "test_book_sync_core.py"],
    "T12-69": [D + "test_book_sync_generations.py", D + "test_snapshots.py"],
    "T13-06": [D + "test_publisher.py"],
    "T13-10": [D + "test_publisher.py"],
    "T13-19": [D + "test_reconcile.py"],
    "T13-20": [D + "test_reconcile.py"],
    "T13-21": [D + "test_reconcile.py"],
    "T13-23": [D + "test_reconcile.py"],
    "T13-24": [D + "test_reconcile.py"],
    "T13-29": [D + "test_reconcile.py"],
    "T13-30": [D + "test_reconcile.py"],
    "T13-73": [D + "test_session.py"],
    "T13-75": [D + "test_session.py", D + "test_hub_api.py"],
    "T13-90": [D + "test_hub_api.py"],
    "T14-31": [D + "test_candle_store_repair.py"],
    "T14-09": [D + "test_candle_store_repair.py"],
    "T14-57": [D + "test_history_bootstrap.py"],
    "T14-52": [D + "test_history_bootstrap.py"],
    "T14-69": [D + "test_history_bootstrap.py"],
    "T14-53": [D + "test_history_bootstrap.py"],
    "T14-55": [D + "test_history_bootstrap.py"],
    "T14-56": [D + "test_history_bootstrap.py"],
    "T14-78": [D + "test_candle_keeper.py"],
    "T14-86": [D + "test_candle_keeper.py"],
    "T10-42": [D + "test_universe.py"],
    "T8-41": ["tests/unit/binance_market/test_market_client_failures.py"],
    "T8-42": ["tests/unit/binance_market/test_market_client_failures.py"],
}


def run_pytest(targets: list[str], timeout: int = 300) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(WORK / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
    cmd = [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", "-x", *targets]
    proc = subprocess.Popen(  # noqa: S603
        cmd, cwd=WORK, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)  # noqa: S603,S607
        try:
            out, _ = proc.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            out = ""
        return 124, "TIMEOUT\n" + (out or "")[-2000:]
    return proc.returncode, out


def apply(m: dict) -> bytes:
    path = WORK / m["file"]
    raw = path.read_bytes()
    original = raw.decode("utf-8")
    count = original.count(m["old"])
    if count != 1:
        raise ValueError(f"old text occurs {count} times")
    mutated = original.replace(m["old"], m["new"], 1)
    if mutated == original:
        raise ValueError("mutation changes nothing")
    path.write_bytes(mutated.encode("utf-8"))
    return raw


def main() -> None:
    mutants = json.loads((ROOT / "mutants.json").read_text(encoding="utf-8"))
    for key, spec in json.loads((ROOT / "fixmutants.json").read_text(encoding="utf-8")).items():
        TARGETS[key] = spec["targets"]
        mutants[key] = spec
    only = set(sys.argv[1:])
    for mid, m in mutants.items():
        if only and mid not in only:
            continue
        path = WORK / m["file"]
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        try:
            raw = apply(m)
        except ValueError as exc:
            print(f"{mid:8} BADMUTANT {exc}", flush=True)
            continue
        started = time.monotonic()
        try:
            code, out = run_pytest(TARGETS[mid])
        finally:
            path.write_bytes(raw)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == before
        failed = [ln for ln in out.splitlines() if ln.startswith(("FAILED", "ERROR"))]
        first = failed[0][:200] if failed else ""
        verdict = "SURVIVED" if code == 0 else ("TIMEOUT" if code == 124 else "KILLED")
        rec = {"id": mid, "file": m["file"].split("/")[-1], "old": m["old"].strip()[:80],
               "new": m["new"].strip()[:80], "verdict": verdict, "first_failure": first,
               "seconds": round(time.monotonic() - started, 1)}
        with RESULTS.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        print(f"{mid:8} {verdict:8} {first[:150]}", flush=True)


if __name__ == "__main__":
    main()
