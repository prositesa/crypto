"""Scratch (H7): deliver a REAL console Ctrl+C (CTRL_C_EVENT) to a command, from inside its console.

This script must itself run in a console of its own (ctrlc_run.py starts it with CREATE_NEW_CONSOLE,
so the Ctrl+C never reaches the agent's shell). It starts the command in the SAME console (stdout
and stderr to files), waits DELAY seconds, makes itself immune to Ctrl+C, generates CTRL_C_EVENT
for every process of the console, and waits for the command to end.

Usage: python -I ctrlc_launcher.py <outdir> <delay_s> <timeout_s> <program> [args...]
"""

import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

CTRL_C_EVENT = 0
outdir = Path(sys.argv[1])
delay_s = float(sys.argv[2])
timeout_s = float(sys.argv[3])
command = sys.argv[4:]
outdir.mkdir(parents=True, exist_ok=True)
env = {key: value for key, value in os.environ.items() if key not in {"PYTHONUTF8", "PYTHONIOENCODING"}}
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
result: dict[str, object] = {"command": command, "delay_s": delay_s}
with (
    (outdir / "stdout.txt").open("wb") as out,
    (outdir / "stderr.txt").open("wb") as err,
):
    # The agent's shell runs with Ctrl+C disabled (a new process group), and that flag is
    # inherited: switch normal Ctrl+C processing back on so the command inherits it, as on a
    # console the user opened.
    result["reenabled"] = bool(kernel32.SetConsoleCtrlHandler(None, False))
    started = time.monotonic()
    child = subprocess.Popen(command, stdout=out, stderr=err, env=env, cwd=os.environ.get("CTRLC_CWD"))
    try:
        child.wait(timeout=delay_s)
        result["ended_before_ctrl_c"] = True
    except subprocess.TimeoutExpired:
        result["ended_before_ctrl_c"] = False
        ignored = kernel32.SetConsoleCtrlHandler(None, True)
        sent = kernel32.GenerateConsoleCtrlEvent(CTRL_C_EVENT, 0)
        result["ignore_set"] = bool(ignored)
        result["ctrl_c_sent"] = bool(sent)
        result["ctrl_c_at_s"] = round(time.monotonic() - started, 2)
        ctrl_c_at = time.monotonic()
        try:
            child.wait(timeout=timeout_s)
            result["exit_after_ctrl_c_s"] = round(time.monotonic() - ctrl_c_at, 2)
        except subprocess.TimeoutExpired:
            result["hung"] = True
            child.kill()
            child.wait()
    result["returncode"] = child.returncode
    result["total_s"] = round(time.monotonic() - started, 2)
(outdir / "result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
