# Existing deploy tests use a standalone namespace.
# ruff: noqa: INP001
"""Real Lab job descriptor mechanics; privilege/IMAGE resource admission remain unqualified."""

from __future__ import annotations

import json
import os
import select
import sys
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

import pytest
from deploy.router import lab_sandbox
from deploy.router import supervisor as sup
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.deploy.test_model_worker_supervisor import model_owner as model_owner  # noqa: PLC0414 -- Explicit pytest fixture re-export.

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
# Explicit synthetic resource facts for constructor/argv tests, not an admitted runtime profile.
ADDRESS_SPACE = 512 * 1024 * 1024
CPU_SECONDS = 60
OPEN_FILES = 32
PROCESSES = 1
_CHILD = r"""
import json, os
expected = {0, 1, 2, 8, 9, 10, 11}
for text in os.listdir('/proc/self/fd'):
    fd = int(text)
    if fd in expected:
        continue
    try:
        os.fstat(fd)
    except OSError:
        continue
    raise AssertionError('unexpected inherited descriptor')
job = os.read(8, 128).decode('ascii')
recipe = os.read(9, 128).decode('ascii')
a, b = os.fstat(2), os.fstat(11)
assert (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)
os.write(10, json.dumps({'job': job, 'recipe': recipe, 'slots': [8,9,10,11]}).encode() + b'\n')
os.write(2, b'JOB_STDERR\n')
os.write(1, b'ORIGINAL_LOG\n')
"""


@dataclass(frozen=True)
class JobIo:
    descriptors: tuple[int, int, int, int]
    output: int
    stderr: int


@pytest.fixture
def job_io(tmp_path: Path) -> Iterator[JobIo]:
    job, recipe = tmp_path / "job.json", tmp_path / "recipe.json"
    job.write_bytes(b"original-job")
    recipe.write_bytes(b"original-recipe")
    job.chmod(0o400)
    recipe.chmod(0o400)
    opened: list[int] = []
    try:
        first = os.open(job, os.O_RDONLY | os.O_CLOEXEC)
        opened.append(first)
        second = os.open(recipe, os.O_RDONLY | os.O_CLOEXEC)
        opened.append(second)
        out_r, out_w = os.pipe2(os.O_CLOEXEC)
        opened.extend((out_r, out_w))
        err_r, err_w = os.pipe2(os.O_CLOEXEC)
        opened.extend((err_r, err_w))
        yield JobIo((first, second, out_w, err_w), out_r, err_r)
    finally:
        for fd in opened:
            with suppress(OSError):
                os.close(fd)


def restrict_job() -> None:
    """Actual reviewed leaf; only the original fork child invokes this callable."""
    lab_sandbox.apply_lab_sandbox(lab_sandbox.LabSandboxPolicy(workload="BACKTEST_JOB"))


def limits(**changes: Any) -> sup.LabLimits:
    return sup.LabLimits(
        **{
            "address_space_bytes": ADDRESS_SPACE,
            "cpu_seconds": CPU_SECONDS,
            "open_files": OPEN_FILES,
            "file_size_bytes": 0,
            "processes": PROCESSES,
            **changes,
        }
    )


def line(fd: int) -> bytes:
    clock = sup.NativeClock()
    deadline = clock.mono_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    result = bytearray()
    while not result.endswith(b"\n"):
        remaining = (deadline - clock.mono_ns()) / sup.NS
        assert remaining > 0
        assert select.select([fd], [], [], remaining)[0]
        part = os.read(fd, 4096)
        assert part
        result.extend(part)
    return bytes(result)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("address_space_bytes", 0),
        ("cpu_seconds", 0),
        ("open_files", 11),
        ("file_size_bytes", -1),
        ("processes", 0),
        ("cpu_seconds", True),
        ("file_size_bytes", False),
        ("processes", "1"),
    ],
)
def test_lab_limits_keep_explicit_integer_resource_bounds(field: str, bad: Any) -> None:
    with pytest.raises(sup.SupervisorError, match="Lab"):
        limits(**{field: bad})


def test_lab_limits_accept_exact_fd_floor_and_zero_file_size() -> None:
    declared = limits(open_files=12)
    assert declared.open_files == 12
    assert declared.file_size_bytes == 0


def test_lab_job_command_adds_only_explicit_prlimit_bounds(tmp_path: Path, job_io: JobIo) -> None:
    spec = sup.ServiceSpec(
        "lab",
        (sys.executable, "-I", "-B", "-m", "trader_lab"),
        tmp_path,
        nproc=PROCESSES,
        lab_job_fds=job_io.descriptors,
        lab_limits=limits(),
        lab_sandbox=restrict_job,
    )
    command = spec.command()
    assert command[0] == "/usr/bin/setpriv"
    assert "--no-new-privs" in command
    assert "--core=0" in command
    assert f"--nproc={PROCESSES}" in command
    assert f"--as={ADDRESS_SPACE}" in command
    assert f"--cpu={CPU_SECONDS}" in command
    assert f"--nofile={OPEN_FILES}" in command
    assert "--fsize=0" in command
    assert command[-len(spec.argv) :] == spec.argv
    legacy = sup.ServiceSpec("lab", spec.argv, tmp_path, nproc=PROCESSES)
    assert legacy.command() == tuple(
        word
        for word in command
        if not word.startswith(("--as=", "--cpu=", "--nofile=", "--fsize="))
    )


@pytest.mark.parametrize("wrong", ["service", "missing-limits", "nproc", "model-channel"])
def test_lab_job_spec_refuses_mixed_or_incomplete_resource_declarations(
    tmp_path: Path, job_io: JobIo, wrong: str
) -> None:
    fields: dict[str, Any] = {
        "name": "lab",
        "argv": (sys.executable, "-I", "-B", "-m", "trader_lab"),
        "cwd": tmp_path,
        "nproc": PROCESSES,
        "lab_job_fds": job_io.descriptors,
        "lab_limits": limits(),
        "lab_sandbox": restrict_job,
    }
    if wrong == "service":
        fields["name"] = "core"
    elif wrong == "missing-limits":
        fields["lab_limits"] = None
    elif wrong == "nproc":
        fields["nproc"] = PROCESSES + 1
    else:
        fields["model_io_fds"] = (job_io.output, job_io.descriptors[2])
    with pytest.raises(sup.SupervisorError, match="Lab"):
        sup.ServiceSpec(**fields)


@pytest.mark.parametrize(
    "wrong", ["writable-input", "pipe-input", "regular-output", "read-output", "duplicate"]
)
def test_lab_job_fd_validation_uses_actual_types_and_access(
    tmp_path: Path, job_io: JobIo, wrong: str
) -> None:
    supplied = list(job_io.descriptors)
    opened: int | None = None
    try:
        if wrong == "writable-input":
            path = tmp_path / "writable-input"
            opened = os.open(path, os.O_CREAT | os.O_RDWR | os.O_CLOEXEC, 0o600)
            supplied[0] = opened
        elif wrong == "pipe-input":
            supplied[0] = job_io.output
        elif wrong == "regular-output":
            supplied[2] = supplied[0]
            supplied[0] = supplied[1]
            path = tmp_path / "other-input"
            path.write_bytes(b"other")
            opened = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
            supplied[1] = opened
        elif wrong == "read-output":
            supplied[2] = job_io.output
        else:
            supplied[1] = supplied[0]
        with pytest.raises(sup.SupervisorError, match="Lab"):
            sup._lab_job_io(tuple(supplied))
    finally:
        if opened is not None:
            os.close(opened)


@pytest.mark.parametrize("mixed", ["key", "ready", "metadata", "private", "model"])
def test_lab_job_spawn_refuses_other_channels_before_any_fork(
    tmp_path: Path, job_io: JobIo, monkeypatch: pytest.MonkeyPatch, mixed: str
) -> None:
    def no_fork() -> int:
        raise AssertionError("mixed descriptors reached fork")

    monkeypatch.setattr(os, "fork", no_fork)
    incoming = job_io.descriptors[0] if mixed == "key" else None
    options: dict[str, Any] = {
        "lab_job_fds": job_io.descriptors,
        "lab_sandbox": restrict_job,
    }
    if mixed == "ready":
        options["ready_fd"] = 4
    elif mixed == "metadata":
        options["metadata"] = (job_io.descriptors[0], job_io.descriptors[1], job_io.descriptors[0])
    elif mixed == "private":
        options["private_read"] = job_io.descriptors[0]
    elif mixed == "model":
        options["model_io_fds"] = (job_io.output, job_io.descriptors[2])
    with pytest.raises(sup.SupervisorError, match="Lab job"):
        sup._fork_exec(
            (sys.executable, "-I", "-B", "-c", "pass"), tmp_path, {}, incoming, **options
        )


def test_lab_job_real_start_maps_four_fds_stderr_and_retains_actual_pidfd(
    model_owner: sup.Supervisor, job_io: JobIo, tmp_path: Path
) -> None:
    compile(_CHILD, "<lab-job-fd-control>", "exec")
    foreign = os.open(tmp_path / "foreign.db", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        os.set_inheritable(foreign, True)  # noqa: FBT003 -- Native descriptor API.
        row = model_owner.services["lab"]
        row.spec = replace(
            row.spec,
            argv=(sys.executable, "-I", "-B", "-c", _CHILD),
            nproc=PROCESSES,
            model_io_fds=None,
            lab_job_fds=job_io.descriptors,
            lab_limits=limits(),
            lab_sandbox=restrict_job,
        )
        model_owner.start(row, model_owner.clock.mono_ns())
        child = row.child
        assert child is not None
        assert child.pid_fd is not None
        payload = json.loads(line(job_io.output))
        assert payload == {
            "job": "original-job",
            "recipe": "original-recipe",
            "slots": [8, 9, 10, 11],
        }
        assert line(job_io.stderr) == b"JOB_STDERR\n"
        assert line(child.log_fd) == b"ORIGINAL_LOG\n"
        assert select.select([child.pid_fd], [], [], WAIT_S)[0]
        terminal = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        assert terminal is not None
        assert terminal.si_code == os.CLD_EXITED
        assert terminal.si_status == 0
        model_owner._reap(model_owner.clock.mono_ns())
        assert row.child is None
        assert row.retiring_io is None
        assert not row.cleanup_unconfirmed
        # The spawn owner borrowed these originals; all remain in caller custody.
        for fd in job_io.descriptors:
            os.fstat(fd)
    finally:
        os.close(foreign)
