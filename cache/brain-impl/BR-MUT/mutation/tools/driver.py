"""Mutation driver, run INSIDE the Linux runner container (review of brain Stage A; not in the tree).

Usage: /opt/venv/bin/python -I /src/_wf/mutation/driver.py /src/_wf/mutation/<batch>.json [IDS...]

/work is the gate's snapshot of the COPIED tree, installed editable. Each distinct pytest selection
is first run unmutated (``BASELINE {json}``). For every mutant the driver applies the textual edit
to /work, runs the mutant's selection, prints one ``MUTRESULT {json}`` line and restores the
original bytes (checked by SHA-256). A mutant is KILLED when its run has a failing node id that the
baseline does not have, or an exit code outside {0, 1} while the baseline had 0 or 1, or a non-zero
exit while the baseline exited 0.
"""

import hashlib
import json
import os
import py_compile
import signal
import subprocess
import sys
import time
from pathlib import Path

WORK = Path("/work")
SCRATCH = Path("/scratch")
VENV_PYTHON = "/opt/venv/bin/python"
LEG_B = {"PYTHONUTF8": "1", "LANG": "C.UTF-8", "TZ": "UTC"}


def environment() -> dict[str, str]:
    return {
        "PATH": "/opt/venv/bin:/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin",
        "HOME": "/home/tester",
        "PYTHONDONTWRITEBYTECODE": "1",
        **LEG_B,
    }


def run(command: list[str], timeout_s: int) -> tuple[int | None, str, float]:
    start = time.monotonic()
    process = subprocess.Popen(
        command,
        cwd=WORK,
        env=environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        out, _ = process.communicate(timeout=timeout_s)
        code: int | None = process.returncode
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        out, _ = process.communicate()
        code = None
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    return code, out.decode("utf-8", errors="replace"), round(time.monotonic() - start, 1)


FRESH_DB = {"on": False}
HYPOTHESIS_DB = WORK / ".cache" / "hypothesis" / "examples"


def run_pytest(tag: str, tests: list[str], timeout_s: int, maxfail: int) -> dict:
    if FRESH_DB["on"] and HYPOTHESIS_DB.exists():
        # No example found under one mutant may be replayed under the next one.
        import shutil  # noqa: PLC0415

        shutil.rmtree(HYPOTHESIS_DB)
    report = SCRATCH / f"report-{tag}.json"
    report.unlink(missing_ok=True)
    command = [
        VENV_PYTHON, "-m", "pytest", "-p", "scripts.linux_gate", "--linux-gate-report", str(report),
        f"--basetemp={SCRATCH}/bt-{tag}", "-q", "-p", "no:cacheprovider",
        f"--maxfail={maxfail}", *tests,
    ]  # fmt: skip
    code, text, seconds = run(command, timeout_s)
    loaded = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else None
    failures = sorted({f["id"] for f in (loaded or {}).get("failures", [])})
    tail = "\n".join(text.splitlines()[-12:])
    return {
        "exit": code,
        "seconds": seconds,
        "failures": failures,
        "outcomes": (loaded or {}).get("outcomes"),
        "tail": tail,
    }


def selection_key(mutant: dict) -> str:
    return json.dumps(mutant["tests"])


def killed(result: dict, base: dict) -> tuple[bool, str]:
    if result["exit"] is None:
        return True, "timeout"
    new = sorted(set(result["failures"]) - set(base["failures"]))
    if new:
        return True, "; ".join(new[:4])
    if result["exit"] not in (0, 1) and base["exit"] in (0, 1):
        return True, f"pytest exit {result['exit']}"
    if base["exit"] == 0 and result["exit"] != 0:
        failed = [line for line in result["tail"].splitlines() if line.startswith("FAILED ")]
        return True, f"pytest exit {result['exit']} (no report): " + "; ".join(failed[:3])
    return False, f"pytest exit {result['exit']}, outcomes {result['outcomes']}"


def main() -> int:
    batch = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    timeout_s = int(batch.get("timeout_s", 1500))
    FRESH_DB["on"] = bool(batch.get("fresh_hypothesis_db", False))
    mutants = batch["mutants"]
    only = set(sys.argv[2:])
    if only:
        mutants = [m for m in mutants if m["id"] in only]
    baselines: dict[str, dict] = {}
    for mutant in mutants:
        key = selection_key(mutant)
        if key not in baselines:
            result = run_pytest(f"base{len(baselines)}", mutant["tests"], timeout_s, 1000)
            baselines[key] = result
            print("BASELINE " + json.dumps({"key": key, **result}), flush=True)
    for mutant in mutants:
        path = WORK / mutant["file"]
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        edits = mutant.get("edits") or [{"old": mutant["old"], "new": mutant["new"]}]
        counts = [text.count(edit["old"]) for edit in edits]
        if counts != [1] * len(edits):
            print("MUTRESULT " + json.dumps({"id": mutant["id"], "status": "APPLY-ERROR",
                                             "detail": f"old text found {counts} times"}),
                  flush=True)  # fmt: skip
            continue
        mutated = text
        for edit in edits:
            mutated = mutated.replace(edit["old"], edit["new"], 1)
        try:
            path.write_bytes(mutated.encode("utf-8"))
            try:
                py_compile.compile(str(path), doraise=True, cfile=str(SCRATCH / "check.pyc"))
            except py_compile.PyCompileError as exc:
                print("MUTRESULT " + json.dumps({"id": mutant["id"], "status": "COMPILE-ERROR",
                                                 "detail": str(exc)[:300]}), flush=True)  # fmt: skip
                continue
            result = run_pytest(mutant["id"], mutant["tests"], timeout_s, mutant.get("maxfail", 3))
            base = baselines[selection_key(mutant)]
            is_killed, detail = killed(result, base)
            if is_killed and FRESH_DB["on"]:
                detail = "; ".join(result["failures"]) or detail
            status = "KILLED" if is_killed else "SURVIVED"
            print("MUTRESULT " + json.dumps({"id": mutant["id"], "status": status,
                                             "detail": detail, "exit": result["exit"],
                                             "seconds": result["seconds"],
                                             "tail": "" if is_killed else result["tail"]}),
                  flush=True)  # fmt: skip
        finally:
            path.write_bytes(original)
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                print(f"RESTORE-FAILED {path}", flush=True)
                return 2
    print("DRIVER-DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
