"""Mutation driver, run INSIDE the Linux runner container (review of L1-L5; not part of the tree).

Usage: /opt/venv/bin/python -I /src/_wf/mutation/driver.py /src/_wf/mutation/<batch>.json

/work is the gate's snapshot of the (copied) tree, installed editable. For every mutant the driver
applies the textual edits to /work, runs the mutant's pytest selection (or command) in the asked
legs, records the outcome as one ``MUTRESULT {json}`` line and restores the original bytes. Each
distinct selection is first run unmutated (``BASELINE {json}``): a mutant is KILLED when its run
has a failing node id that the baseline does not have, or an exit code outside {0, 1} while the
baseline had 0 or 1, or (for a command) a non-zero exit while the baseline exited 0.
"""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

WORK = Path("/work")
SCRATCH = Path("/scratch")
VENV_PYTHON = "/opt/venv/bin/python"
LEGS = {
    "A": {"PYTHONUTF8": "0", "LC_ALL": "C"},
    "B": {"PYTHONUTF8": "1", "LANG": "C.UTF-8", "TZ": "UTC"},
}


def environment(leg: str) -> dict[str, str]:
    return {
        "PATH": "/opt/venv/bin:/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin",
        "HOME": "/home/tester",
        "PYTHONDONTWRITEBYTECODE": "1",
        **LEGS[leg],
    }


def run(command: list[str], leg: str, timeout_s: int) -> tuple[int | None, str, float]:
    start = time.monotonic()
    process = subprocess.Popen(
        command,
        cwd=WORK,
        env=environment(leg),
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
    # Leave nothing behind: the session's other processes (helpers a test started) go too.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    text = out.decode("utf-8", errors="replace")
    return code, text, round(time.monotonic() - start, 1)


def run_pytest(tag: str, tests: list[str], leg: str, timeout_s: int, maxfail: int) -> dict:
    report = SCRATCH / f"report-{tag}-{leg}.json"
    report.unlink(missing_ok=True)
    command = [
        VENV_PYTHON, "-m", "pytest", "-p", "scripts.linux_gate", "--linux-gate-report", str(report),
        f"--basetemp={SCRATCH}/bt-{tag}-{leg}", "-q", "-p", "no:cacheprovider",
        f"--maxfail={maxfail}", *tests,
    ]
    code, text, seconds = run(command, leg, timeout_s)
    loaded = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else None
    failures = sorted({f["id"] + " [" + f["kind"] + "]" for f in (loaded or {}).get("failures", [])})
    tail = "\n".join(line for line in text.splitlines()[-25:])
    return {
        "exit": code,
        "seconds": seconds,
        "failures": failures,
        "outcomes": (loaded or {}).get("outcomes"),
        "tail": tail,
    }


def run_command(tag: str, command: list[str], leg: str, timeout_s: int) -> dict:
    code, text, seconds = run(command, leg, timeout_s)
    return {"exit": code, "seconds": seconds, "failures": [], "outcomes": None,
            "tail": "\n".join(text.splitlines()[-25:])}


def selection_key(mutant: dict, leg: str) -> str:
    return json.dumps({"tests": mutant.get("tests"), "cmd": mutant.get("cmd"), "leg": leg})


def execute(mutant: dict, leg: str, tag: str, timeout_s: int) -> dict:
    if mutant.get("cmd"):
        return run_command(tag, mutant["cmd"], leg, timeout_s)
    return run_pytest(tag, mutant["tests"], leg, timeout_s, mutant.get("maxfail", 3))


def apply(edits: list[dict]) -> tuple[dict[Path, bytes], str | None]:
    originals: dict[Path, bytes] = {}
    for edit in edits:
        path = WORK / edit["file"]
        if path not in originals:
            originals[path] = path.read_bytes()
        text = path.read_bytes().decode("utf-8")
        found = text.count(edit["old"])
        if found != edit.get("count", 1):
            return originals, f"{edit['file']}: old text found {found} times"
        path.write_bytes(text.replace(edit["old"], edit["new"]).encode("utf-8"))
    return originals, None


def restore(originals: dict[Path, bytes]) -> None:
    for path, data in originals.items():
        path.write_bytes(data)


def killed(result: dict, base: dict, is_command: bool) -> tuple[bool, str]:
    if result["exit"] is None:
        return True, "timeout"
    if is_command:
        if base["exit"] == 0 and result["exit"] != 0:
            return True, f"command exit {result['exit']}"
        return False, f"command exit {result['exit']}"
    new = sorted(set(result["failures"]) - set(base["failures"]))
    if new:
        return True, "; ".join(new[:3])
    if result["exit"] not in (0, 1) and base["exit"] in (0, 1):
        return True, f"pytest exit {result['exit']}"
    if base["exit"] == 0 and result["exit"] != 0:
        failed = [line for line in result["tail"].splitlines() if line.startswith("FAILED ")]
        return True, f"pytest exit {result['exit']} (no report): " + "; ".join(failed[:3])
    return False, f"pytest exit {result['exit']}, outcomes {result['outcomes']}"


def main() -> int:
    batch = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    timeout_s = int(batch.get("timeout_s", 1200))
    mutants = batch["mutants"]
    only = set(sys.argv[2:])
    if only:
        mutants = [m for m in mutants if m["id"] in only]
    baselines: dict[str, dict] = {}
    for mutant in mutants:
        for leg in mutant.get("legs", ["B"]):
            key = selection_key(mutant, leg)
            if key not in baselines:
                result = execute(mutant, leg, f"base{len(baselines)}", timeout_s)
                baselines[key] = result
                print("BASELINE " + json.dumps({"key": key, **result}), flush=True)
    for mutant in mutants:
        edits = mutant.get("edits") or [
            {k: mutant[k] for k in ("file", "old", "new", "count") if k in mutant}
        ]
        originals, problem = apply(edits)
        try:
            if problem is not None:
                print("MUTRESULT " + json.dumps({"id": mutant["id"], "status": "APPLY-ERROR",
                                                 "detail": problem}), flush=True)
                continue
            for leg in mutant.get("legs", ["B"]):
                result = execute(mutant, leg, mutant["id"], timeout_s)
                base = baselines[selection_key(mutant, leg)]
                is_killed, detail = killed(result, base, bool(mutant.get("cmd")))
                status = "KILLED" if is_killed else "SURVIVED"
                print("MUTRESULT " + json.dumps({"id": mutant["id"], "leg": leg, "status": status,
                                                 "detail": detail, "exit": result["exit"],
                                                 "seconds": result["seconds"],
                                                 "tail": result["tail"]
                                                 if (not is_killed or mutant.get("cmd")) else ""}),
                      flush=True)
                if is_killed:
                    break
        finally:
            restore(originals)
    print("DRIVER-DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
