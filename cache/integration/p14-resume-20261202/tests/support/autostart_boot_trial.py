"""Explicit native cold-boot observations, invoked only for the staged TEST3 trial.

This support file is not collected by ordinary whole-suite discovery. Invoke its
named cases through linux_gate router-pytest after the user's RouterOS action.
The actual image hook sees missing services; no production-shaped data directory
is created, so the runner's product-data refusal remains fully active.
"""

import hashlib
import os
import socket
import stat
from pathlib import Path


def _actual_boot(minimum_starts: int) -> None:
    assert os.environ.get("LINUX_GATE_TARGET") == "trader-test"
    assert socket.gethostname() == "trader-test3"
    assert os.getuid() == os.getgid() == 1000
    for name in ("tape", "archive", "recorder", "ollama", "selftest"):
        assert not (Path("/data") / name).exists()
    entrypoint = Path("/usr/local/sbin/trader-vps-entrypoint").read_bytes()
    assert hashlib.sha256(entrypoint).hexdigest() == (
        "6a3bc564e2879b21aa21da71f37187d8627be6568a3522a60af400b8a1d3cd44"
    )
    boot = Path("/data/boot.log")
    info = boot.stat()
    assert stat.S_ISREG(info.st_mode)
    assert info.st_uid == info.st_gid == 1000
    assert stat.S_IMODE(info.st_mode) == 0o600
    text = boot.read_text(encoding="utf-8")
    assert text.count("starting recorder and history services as trader\n") >= minimum_starts
    for service in ("/data/recorder/start-recorder.sh", "/data/archive/start-venues.sh"):
        assert text.count(f"service unavailable: {service}\n") >= minimum_starts


def test_first_native_boot_opens_log_after_actual_privilege_drop() -> None:
    _actual_boot(1)


def test_native_restart_returns_with_both_missing_services() -> None:
    _actual_boot(2)
