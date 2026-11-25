"""Real Linux public PID/ancestry controls; no native capture or Root authority."""

from __future__ import annotations

# ruff: noqa: INP001, T201, S101 -- Standalone stdlib workflow controls print public outcomes.
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType


def run_checks(probe: ModuleType, child: subprocess.Popen[bytes], timer: int) -> list[str]:
    passed: list[str] = []
    # Literal unit DATA only: no OS/Root authority or native capture credit.
    assert probe.root_uid_sample({"state": "OBSERVED", "credentials": {"Uid": [0, 0, 0, 0]}})
    assert not probe.root_uid_sample(
        {"state": "UNOBSERVED_CHANGED", "credentials": {"Uid": [0, 0, 0, 0]}}
    )
    init = probe.proc_record(1)
    assert init["state"] == "OBSERVED"
    assert init["pid"] == 1
    assert init["start_ticks"] > 0
    assert probe.root_uid_sample(init) == (0 in init["credentials"]["Uid"])
    assert init["pgid"] != child.pid
    passed.append("actual_PID1_numeric_metadata_outside_owned_child_session_is_reported")
    chain = probe.observed_ancestor_chain(child.pid, timer)
    assert chain["state"] == "OBSERVED_CHAIN_TO_PID1_RECHECKED"
    assert chain["nodes"][0]["pid"] == child.pid
    assert chain["nodes"][0]["ppid"] == os.getpid()
    assert chain["nodes"][0]["pgid"] == child.pid
    assert chain["nodes"][0]["session"] == child.pid
    assert chain["nodes"][-1]["pid"] == 1
    assert any(row["pid"] == os.getpid() for row in chain["nodes"])
    passed.append("actual_new_session_child_has_rechecked_numeric_ancestor_chain")
    return passed


def main() -> int:
    if sys.platform != "linux":
        raise RuntimeError("Linux workflow controls only")
    path = Path(__file__).with_name("native_readonly_probe.py")
    spec = importlib.util.spec_from_file_location("p7_public_proc_control", path)
    assert spec is not None
    assert spec.loader is not None
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    ready_spec = importlib.util.spec_from_file_location(
        "p7_held_original_ready_control", Path(__file__).with_name("selfcheck.py")
    )
    assert ready_spec is not None
    assert ready_spec.loader is not None
    original_ready = importlib.util.module_from_spec(ready_spec)
    ready_spec.loader.exec_module(original_ready)
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    os.timerfd_settime_ns(timer, initial=original_ready.WAIT_S * 1_000_000_000, interval=0)
    child = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            "import sys;sys.stdout.write('READY\\n');sys.stdout.flush();sys.stdin.buffer.read(1)",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    passed: list[str] = []
    try:
        assert child.stdout is not None
        original_ready.read_ready(child.stdout)
        passed.extend(run_checks(probe, child, timer))
        child.communicate(b"x", timeout=original_ready.WAIT_S)
        assert child.returncode == 0
        absent = probe.proc_record(child.pid)
        assert absent["state"] == "ABSENT_AT_READ"
        missing = probe.observed_ancestor_chain(child.pid, timer)
        assert missing["state"] == "UNKNOWN_ANCESTOR_UNOBSERVED"
        assert not probe.root_uid_sample(absent)
        init = probe.proc_record(1)
        assert init["state"] == "OBSERVED"
        assert probe.root_uid_sample(init) == (0 in init["credentials"]["Uid"])
        passed.append(
            "actual_dead_own_PID_keeps_ancestry_UNKNOWN_and_live_PID1_independently_visible"
        )
    finally:
        os.close(timer)
        if child.poll() is None:
            child.kill()
            child.wait(timeout=original_ready.WAIT_S)
        for channel in (child.stdin, child.stdout, child.stderr):
            if channel is not None:
                channel.close()
    print(
        json.dumps(
            {
                "scope": "REAL_WORKFLOW_PID_METADATA_NOT_NATIVE_CENSUS",
                "actual_uid": os.geteuid(),
                "passed": passed,
                "capture_Root_profile_target_SSH_called": False,
                "PID1_actual_Uid": init["credentials"]["Uid"],
                "Root_UID0_positive_seen_in_this_ordinary_container": probe.root_uid_sample(init),
                "native_Root_UID0_class_runtime_credit": False,
                "literal_Root0_unit_predicate_checks": 2,
                "literal_Root0_rows_are_not_OS_capture": True,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
