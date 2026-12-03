# Standalone IMAGE leaves use the existing deploy namespace convention.
# ruff: noqa: INP001
"""Closed study launch DATA with real Linux FDs; no worker execution/readiness proof.

Payloads are deliberately opaque fixture bytes, not a P12 Job or executable recipe.
The caller owns every descriptor. No worker CLI, supervisor or Lab job builder is loaded.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal

import pytest
from deploy.router.lab_job import (
    JobBounds,
    JobResources,
    LabJobPolicy,
    admit_backtest_job,
    build_job_launch,
)
from pydantic import ValidationError

from trader_domain.lab_worker import BacktestMode, ResourceAdmission, WorkerRequest

if TYPE_CHECKING:
    from collections.abc import Iterator

_TASK: Final = "STUDY_MEASUREMENTS"
_JOB = b"opaque fixture payload, not an executed P12 Job\n"
_RECIPE = b"opaque sealed fixture recipe, not worker dispatch\n"
_JOB_SHA = hashlib.sha256(_JOB).hexdigest()
_RECIPE_SHA = hashlib.sha256(_RECIPE).hexdigest()
_RESOURCES = {
    "uid": 1006,
    "gid": 1006,
    "address_space_bytes": 1048576,
    "cpu_seconds": 1,
    "open_files": 16,
    "file_size_bytes": 1024,
    "processes": 1,
}


@dataclass(frozen=True)
class FixtureClock:
    wall: int = 100
    mono: int = 10

    def wall_ns(self) -> int:
        return self.wall

    def mono_ns(self) -> int:
        return self.mono


@dataclass(frozen=True)
class BorrowedFiles:
    inputs: tuple[int, int]
    outputs: tuple[int, int]


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _checkpoint() -> None:
    """No owner cancellation is requested in these synchronous leaf controls."""


def _policy() -> LabJobPolicy:
    # Explicit fixture allocations, not new runtime defaults or installed-policy evidence.
    return LabJobPolicy(
        python=Path("/opt/lab/bin/python"),
        release=Path("/opt/trader"),
        resources=JobResources(**_RESOURCES),
        bounds=JobBounds(1024, 1024, 1024, 2, 2, 4, 2),
        max_control_bytes=4096,
        max_stderr_bytes=1024,
    )


def _typed_request(
    *, task: Literal["STUDY_MEASUREMENTS"] | None, financial: int | None
) -> WorkerRequest:
    return WorkerRequest(
        job_fd=8,
        recipe_fd=9,
        output_fd=10,
        job_sha256=_JOB_SHA,
        recipe_sha256=_RECIPE_SHA,
        deadline_utc_ns=200,
        deadline_mono_ns=20,
        delivery_deadline_mono_ns=30,
        max_job_bytes=1024,
        max_recipe_bytes=1024,
        max_output_bytes=1024,
        max_events=2,
        max_cases=2,
        bar_capacity=4,
        mode=BacktestMode.REFERENCE,
        reference_risk_fraction=None,
        resources=ResourceAdmission(**_RESOURCES),
        max_financial_boundaries=financial,
        task_kind=task,
    )


def _wire(*, task: Literal["STUDY_MEASUREMENTS"] | None, financial: int | None) -> bytes:
    return _canonical(_typed_request(task=task, financial=financial).model_dump(mode="json"))


@pytest.fixture
def files(tmp_path: Path) -> Iterator[BorrowedFiles]:
    descriptors: list[int] = []
    try:
        path = tmp_path / "opaque-job"
        path.write_bytes(_JOB)
        job = os.open(path, os.O_RDONLY)
        descriptors.append(job)
        recipe_writer = os.memfd_create("opaque-recipe", os.MFD_ALLOW_SEALING)
        descriptors.append(recipe_writer)
        assert os.write(recipe_writer, _RECIPE) == len(_RECIPE)
        fcntl.fcntl(
            recipe_writer,
            fcntl.F_ADD_SEALS,
            fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL,
        )
        recipe = os.open(f"/proc/self/fd/{recipe_writer}", os.O_RDONLY)
        descriptors.append(recipe)
        output_read, output_write = os.pipe()
        descriptors.extend((output_read, output_write))
        error_read, error_write = os.pipe()
        descriptors.extend((error_read, error_write))
        yield BorrowedFiles((job, recipe), (output_write, error_write))
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


@pytest.mark.parametrize("task", [None, _TASK])
@pytest.mark.parametrize("financial", [None, 2])
def test_actual_typed_request_preserves_legacy_wire_and_closed_study_launch(
    files: BorrowedFiles, task: Literal["STUDY_MEASUREMENTS"] | None, financial: int | None
) -> None:
    expected_request: dict[str, object] = {
        "job_fd": 8,
        "recipe_fd": 9,
        "output_fd": 10,
        "job_sha256": _JOB_SHA,
        "recipe_sha256": _RECIPE_SHA,
        "deadline_utc_ns": 200,
        "deadline_mono_ns": 20,
        "delivery_deadline_mono_ns": 30,
        "max_job_bytes": 1024,
        "max_recipe_bytes": 1024,
        "max_output_bytes": 1024,
        "max_events": 2,
        "max_cases": 2,
        "bar_capacity": 4,
        "mode": "R",
        "reference_risk_fraction": None,
        "resources": _RESOURCES,
    }
    if financial is not None:
        expected_request["max_financial_boundaries"] = 2
    if task is not None:
        expected_request["task_kind"] = "STUDY_MEASUREMENTS"
    wire = _wire(task=task, financial=financial)
    assert wire == _canonical(expected_request)
    policy = _policy()
    job = admit_backtest_job(
        wire,
        files.inputs,
        cleanup_deadline_ns=40,
        policy=policy,
        clock=FixtureClock(),
        checkpoint=_checkpoint,
    )
    launch = build_job_launch(job, policy=policy, output_fds=files.outputs)
    assert job.task_kind == task
    assert job.worker_json == wire
    assert job.input_sizes == (len(_JOB), len(_RECIPE))
    expected_argv: tuple[str, ...] = (
        "/opt/lab/bin/python",
        "-I",
        "-m",
        "trader_lab",
        "--job-fd",
        "8",
        "--recipe-fd",
        "9",
        "--output-fd",
        "10",
        "--job-sha256",
        _JOB_SHA,
        "--recipe-sha256",
        _RECIPE_SHA,
        "--deadline-utc-ns",
        "200",
        "--deadline-mono-ns",
        "20",
        "--delivery-deadline-mono-ns",
        "30",
        "--max-job-bytes",
        "1024",
        "--max-recipe-bytes",
        "1024",
        "--max-output-bytes",
        "1024",
        "--max-events",
        "2",
        "--max-cases",
        "2",
        "--bar-capacity",
        "4",
        "--mode",
        "R",
        "--resources-json",
        _canonical(_RESOURCES).decode("ascii"),
    )
    if financial is not None:
        expected_argv += ("--max-financial-boundaries", "2")
    if task is not None:
        expected_argv += ("--task-kind", "STUDY_MEASUREMENTS")
    assert launch.argv == expected_argv
    assert launch.cwd == Path("/opt/trader")
    assert launch.nproc == 1
    assert launch.fd_map == (
        (files.inputs[0], 8),
        (files.inputs[1], 9),
        (files.outputs[0], 10),
        (files.outputs[1], 11),
    )
    assert launch.stderr_alias == (11, 2)
    assert launch.resource_limits == (
        ("AS", 1048576, 1048576),
        ("CPU", 1, 1),
        ("NOFILE", 16, 16),
        ("FSIZE", 1024, 1024),
        ("NPROC", 1, 1),
        ("CORE", 0, 0),
    )
    # Original leaf metadata stays exactly these twelve fields; the supervisor is not invoked.
    assert launch.public_metadata == _canonical(
        {
            "workload": "BACKTEST_JOB",
            "input_verification": "WORKER_PENDING",
            "job_sha256": _JOB_SHA,
            "recipe_sha256": _RECIPE_SHA,
            "input_sizes": [len(_JOB), len(_RECIPE)],
            "reply_fd_roles": ["WorkerOutputRead", "WorkerStderrRead"],
            "max_output_bytes": 1024,
            "max_stderr_bytes": 1024,
            "deadline_utc_ns": 200,
            "deadline_ns": 20,
            "delivery_deadline_ns": 30,
            "cleanup_deadline_ns": 40,
        }
    )
    # Metadata validation neither consumes payloads nor closes caller-owned inputs/outputs.
    for descriptor in (*files.inputs, *files.outputs):
        assert os.fstat(descriptor).st_ino > 0
    assert tuple(os.lseek(fd, 0, os.SEEK_CUR) for fd in files.inputs) == (0, 0)
    assert os.read(files.inputs[0], len(_JOB) + 1) == _JOB
    assert os.read(files.inputs[1], len(_RECIPE) + 1) == _RECIPE


@pytest.mark.parametrize("value", [None, "UNKNOWN", "STUDY", 1, True, [], {}])
def test_present_task_kind_requires_the_single_closed_literal(
    files: BorrowedFiles, value: object
) -> None:
    row = json.loads(_wire(task=None, financial=None))
    row["task_kind"] = value
    with pytest.raises(ValueError, match="closed study task kind"):
        admit_backtest_job(
            _canonical(row),
            files.inputs,
            cleanup_deadline_ns=40,
            policy=_policy(),
            clock=FixtureClock(),
            checkpoint=_checkpoint,
        )
    assert tuple(os.lseek(fd, 0, os.SEEK_CUR) for fd in files.inputs) == (0, 0)


@pytest.mark.parametrize("name", ["purpose", "workload", "profile", "rpc"])
def test_task_field_does_not_open_a_second_request_grammar(files: BorrowedFiles, name: str) -> None:
    row = json.loads(_wire(task=_TASK, financial=2))
    row[name] = "STUDY_MEASUREMENTS"
    with pytest.raises(ValueError, match="closed BACKTEST worker fields"):
        admit_backtest_job(
            _canonical(row),
            files.inputs,
            cleanup_deadline_ns=40,
            policy=_policy(),
            clock=FixtureClock(),
            checkpoint=_checkpoint,
        )


def test_shared_p12_request_rejects_unknown_task_and_omits_none() -> None:
    request = _typed_request(task=None, financial=None)
    assert "task_kind" not in request.model_dump(mode="json")
    row = request.model_dump(mode="json")
    row["task_kind"] = "UNKNOWN"
    with pytest.raises(ValidationError, match="STUDY_MEASUREMENTS"):
        WorkerRequest.model_validate(row)


@pytest.mark.parametrize("clock", [FixtureClock(wall=200), FixtureClock(mono=20)])
def test_study_retains_original_absolute_processing_deadlines(
    files: BorrowedFiles, clock: FixtureClock
) -> None:
    with pytest.raises(TimeoutError, match="original job processing deadline"):
        admit_backtest_job(
            _wire(task=_TASK, financial=2),
            files.inputs,
            cleanup_deadline_ns=40,
            policy=_policy(),
            clock=clock,
            checkpoint=_checkpoint,
        )
    assert tuple(os.lseek(fd, 0, os.SEEK_CUR) for fd in files.inputs) == (0, 0)


def test_study_refuses_an_input_whose_caller_cursor_already_moved(files: BorrowedFiles) -> None:
    os.lseek(files.inputs[0], 1, os.SEEK_SET)
    with pytest.raises(ValueError, match="at their beginning"):
        admit_backtest_job(
            _wire(task=_TASK, financial=None),
            files.inputs,
            cleanup_deadline_ns=40,
            policy=_policy(),
            clock=FixtureClock(),
            checkpoint=_checkpoint,
        )
    assert os.lseek(files.inputs[0], 0, os.SEEK_CUR) == 1
    assert os.lseek(files.inputs[1], 0, os.SEEK_CUR) == 0


def test_study_refuses_a_readonly_recipe_without_actual_kernel_seals(files: BorrowedFiles) -> None:
    writer = os.memfd_create("unsealed-recipe", os.MFD_ALLOW_SEALING)
    descriptor: int | None = None
    try:
        assert os.write(writer, _RECIPE) == len(_RECIPE)
        descriptor = os.open(f"/proc/self/fd/{writer}", os.O_RDONLY)
        with pytest.raises(ValueError, match="actual immutable kernel seals"):
            admit_backtest_job(
                _wire(task=_TASK, financial=None),
                (files.inputs[0], descriptor),
                cleanup_deadline_ns=40,
                policy=_policy(),
                clock=FixtureClock(),
                checkpoint=_checkpoint,
            )
        assert os.lseek(descriptor, 0, os.SEEK_CUR) == 0
    finally:
        if descriptor is not None:
            os.close(descriptor)
        os.close(writer)
