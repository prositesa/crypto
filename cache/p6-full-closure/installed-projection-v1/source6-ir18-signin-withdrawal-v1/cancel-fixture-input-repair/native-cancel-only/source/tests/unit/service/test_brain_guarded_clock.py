"""Real nonroot process protections must compose with both native clock readers.

The guard runs only in a forked child. No UID, proc view, native backend or
protection is replaced. A refused clock measurement is a failed positive oracle,
never an accepted HELD result. This is a development kernel composition control,
not an installed release, account, credential or target-acceptance assertion.
"""

from __future__ import annotations

import ctypes
import errno
import json
import multiprocessing
import os
import resource
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, cast

if TYPE_CHECKING:
    from collections.abc import Callable

from deploy.router import brain_startup_coordinator as image

from trader.admin.vault.process_guard import guard_process
from trader.sys.service import brain_installation as core

_CHILD_TIMEOUT_S = 20.0
_REPORT_CAP = 4096


def _protections() -> dict[str, object]:
    """Observe real process state; restore the same umask after observing it."""
    native = ctypes.CDLL(None, use_errno=True).prctl
    native.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    native.restype = ctypes.c_int
    mask = os.umask(0o077)
    os.umask(mask)
    return {
        "dumpable": native(3, 0, 0, 0, 0),
        "umask": mask,
        "core": list(resource.getrlimit(resource.RLIMIT_CORE)),
    }


def _measurement(reader: Callable[[], str]) -> dict[str, str]:
    try:
        return {"domain": reader()}
    except (core.InstallationUnavailableError, image.InstallationHeldError) as error:
        # Fixed class identity only: no foreign exception text or traceback data.
        return {"refused": type(error).__name__}


def _namespace_directory() -> dict[str, int | None]:
    path = Path("/proc") / str(os.getpid()) / "ns"
    metadata = path.stat(follow_symlinks=False)
    assert stat.S_ISDIR(metadata.st_mode)
    readonly_errno: int | None = None
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as error:
        readonly_errno = error.errno
    else:
        os.close(descriptor)
    return {
        "owner": metadata.st_uid,
        "mode": stat.S_IMODE(metadata.st_mode),
        "readonly_errno": readonly_errno,
    }


def _child_report() -> dict[str, object]:
    before = {
        "core": _measurement(core._time_namespace),
        "image": _measurement(image._time_namespace),
    }
    guard_process()
    protected = _protections()
    directory = _namespace_directory()
    after = {
        "core": _measurement(core._time_namespace),
        "image": _measurement(image._time_namespace),
    }
    return {
        "uid": os.getuid(),
        "euid": os.geteuid(),
        "before": before,
        "protected": protected,
        "namespace_directory": directory,
        "after": after,
        "protected_after": _protections(),
    }


def _report_child(reader: int, writer: int) -> NoReturn:
    """One bounded public-metadata report; never run inherited pytest finalizers."""
    os.close(reader)
    try:
        try:
            report = _child_report()
        except Exception as error:  # noqa: BLE001 -- fixed type, no foreign details.
            report = {"child_failure": type(error).__name__}
        raw = (
            json.dumps(report, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
                "ascii"
            )
            + b"\n"
        )
        assert len(raw) <= _REPORT_CAP <= os.fpathconf(writer, "PC_PIPE_BUF")
        assert os.write(writer, raw) == len(raw)
    finally:
        os.close(writer)
    os._exit(0)


def _isolated_report() -> dict[str, object]:
    """Join, kill and reap are bounded; report fits the pipe before parent reads."""
    reader, writer = os.pipe()
    child = multiprocessing.get_context("fork").Process(target=_report_child, args=(reader, writer))
    started = False
    try:
        child.start()
        started = True
        os.close(writer)
        writer = -1
        child.join(_CHILD_TIMEOUT_S)
        assert not child.is_alive(), "guarded clock child exceeded its bounded lifetime"
        assert child.exitcode == 0, "guarded clock child did not produce a complete report"
        os.set_blocking(reader, False)
        raw = os.read(reader, _REPORT_CAP + 1)
        assert raw.endswith(b"\n")
        assert len(raw) <= _REPORT_CAP
        assert os.read(reader, 1) == b"", "guarded clock report has trailing data"
        value = json.loads(raw)
        assert type(value) is dict
        return cast("dict[str, object]", value)
    finally:
        os.close(reader)
        if writer != -1:
            os.close(writer)
        if started:
            if child.is_alive():
                child.kill()
                child.join(_CHILD_TIMEOUT_S)
            assert not child.is_alive(), "guarded clock child was not reaped after SIGKILL"
            child.close()


def test_actual_nonroot_guard_preserves_protections_and_core_image_clock_domain() -> None:
    assert sys.platform == "linux"
    assert os.getuid() != 0, "run this control as an actual nonroot UID"
    assert os.geteuid() != 0, "run this control as an actual nonroot UID"
    parent_before = _protections()
    try:
        report = _isolated_report()
    finally:
        assert _protections() == parent_before, "child guard changed the pytest parent"
    # Keep the real, bounded kernel observations visible in baseline failure output.
    sys.stdout.write(json.dumps(report, ensure_ascii=True, sort_keys=True) + "\n")
    assert "child_failure" not in report, report
    assert report["uid"] == os.getuid(), report
    assert report["euid"] == os.geteuid(), report
    before = report["before"]
    assert isinstance(before, dict), report
    measured = before["core"]
    assert isinstance(measured, dict), report
    assert isinstance(measured.get("domain"), str), report
    assert before["image"] == measured, report
    expected_protection = {"dumpable": 0, "umask": 0o077, "core": [0, 0]}
    assert report["protected"] == report["protected_after"] == expected_protection, report
    assert report["namespace_directory"] == {
        "owner": 0,
        "mode": 0o511,
        "readonly_errno": errno.EACCES,
    }, report
    # Positive requirement: the unchanged native guard must not make either
    # production clock reader HELD. The pre-repair source fails at this assertion.
    assert report["after"] == {"core": measured, "image": measured}, report
