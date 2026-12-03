# Existing deploy tests use the original namespace layout without an initializer.
# ruff: noqa: INP001
"""Closed launch DATA and real FD metadata, without spawn or native isolation claims."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from deploy.router.lab_job import (
    JobBounds,
    JobResources,
    LabJobPolicy,
    admit_backtest_job,
    build_job_launch,
)
from tests.unit.lab import make_job

from trader_domain.lab_worker import BacktestMode, ResourceAdmission, WorkerRequest
from trader_lab.__main__ import _request as original_worker_request

if TYPE_CHECKING:
    from collections.abc import Iterator

ALLOCATION = 1024 * 1024
JOB = make_job().canonical_bytes()
RECIPE = b'{"synthetic":"metadata-only-not-executed"}'
SEALS = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL


@dataclass
class ManualRootClock:
    utc: int = 1
    mono: int = 1

    def wall_ns(self) -> int:
        return self.utc

    def mono_ns(self) -> int:
        return self.mono


def request(*, financial: int | None = 7) -> WorkerRequest:
    return WorkerRequest(
        job_fd=8,
        recipe_fd=9,
        output_fd=10,
        job_sha256=hashlib.sha256(JOB).hexdigest(),
        recipe_sha256=hashlib.sha256(RECIPE).hexdigest(),
        deadline_utc_ns=1000,
        deadline_mono_ns=100,
        delivery_deadline_mono_ns=150,
        max_job_bytes=ALLOCATION,
        max_recipe_bytes=ALLOCATION,
        max_output_bytes=ALLOCATION,
        max_events=0,
        max_cases=1,
        bar_capacity=60,
        mode=BacktestMode.REFERENCE,
        reference_risk_fraction=Decimal("0.01"),
        max_financial_boundaries=financial,
        resources=ResourceAdmission(
            uid=1006,
            gid=1006,
            address_space_bytes=ALLOCATION,
            cpu_seconds=10,
            open_files=64,
            file_size_bytes=0,
            processes=1,
        ),
    )


def policy(directory: Path) -> LabJobPolicy:
    value = request()
    return LabJobPolicy(
        directory / "venv/bin/python",
        directory,
        JobResources(**value.resources.model_dump()),
        JobBounds(
            max_job_bytes=ALLOCATION,
            max_recipe_bytes=ALLOCATION,
            max_output_bytes=ALLOCATION,
            max_events=32,
            max_cases=4,
            bar_capacity=60,
            max_financial_boundaries=20,
        ),
        max_control_bytes=4096,
        max_stderr_bytes=1024,
    )


@contextmanager
def inputs(directory: Path, *, sealed: bool = True) -> Iterator[tuple[int, int]]:
    path = directory / "synthetic-registered-job.json"
    path.write_bytes(JOB)
    job = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    original = os.memfd_create("synthetic-recipe", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    reader: int | None = None
    try:
        assert os.write(original, RECIPE) == len(RECIPE)
        if sealed:
            fcntl.fcntl(original, fcntl.F_ADD_SEALS, SEALS)
        reader = os.open(f"/proc/self/fd/{original}", os.O_RDONLY | os.O_CLOEXEC)
        yield job, reader
    finally:
        if reader is not None:
            os.close(reader)
        os.close(original)
        os.close(job)


@contextmanager
def outputs() -> Iterator[tuple[int, int]]:
    out_read, out_write = os.pipe2(os.O_CLOEXEC)
    err_read, err_write = os.pipe2(os.O_CLOEXEC)
    try:
        yield out_write, err_write
    finally:
        for descriptor in (out_read, out_write, err_read, err_write):
            os.close(descriptor)


def wire(row: dict[str, object]) -> bytes:
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


@pytest.mark.parametrize("financial", [None, 7])
def test_actual_worker_wire_builds_the_fixed_entrypoint_and_original_independent_bounds(
    tmp_path: Path,
    financial: int | None,
) -> None:
    value, installed = request(financial=financial), policy(tmp_path)
    with inputs(tmp_path) as descriptors, outputs() as writers:
        admitted = admit_backtest_job(
            value.canonical_bytes(),
            descriptors,
            cleanup_deadline_ns=200,
            policy=installed,
            clock=ManualRootClock(),
            checkpoint=lambda: None,
        )
        launch = build_job_launch(admitted, policy=installed, output_fds=writers)
        assert launch.argv[:4] == (str(installed.python), "-I", "-m", "trader_lab")
        # The actual released parser/WorkerRequest consumes every fixed generated CLI argument.
        restored = original_worker_request(launch.argv[4:])
        assert restored.canonical_bytes() == value.canonical_bytes()
        assert launch.cwd == installed.release
        assert launch.fd_map == tuple(zip((*descriptors, *writers), (8, 9, 10, 11), strict=True))
        assert launch.stderr_alias == (11, 2)
        assert launch.nproc == value.resources.processes
        assert launch.resource_limits == (
            ("AS", ALLOCATION, ALLOCATION),
            ("CPU", 10, 10),
            ("NOFILE", 64, 64),
            ("FSIZE", 0, 0),
            ("NPROC", 1, 1),
            ("CORE", 0, 0),
        )
        assert launch.deadlines.deadline_ns == value.deadline_mono_ns
        assert launch.deadlines.delivery_deadline_ns == value.delivery_deadline_mono_ns
        assert launch.deadlines.cleanup_deadline_ns == 200
        assert admitted.bounds.max_events == 0
        assert admitted.bounds.max_financial_boundaries == financial
        assert ("--max-financial-boundaries" in launch.argv) == (financial is not None)
        metadata = json.loads(launch.public_metadata)
        assert metadata["workload"] == "BACKTEST_JOB"
        assert metadata["reply_fd_roles"] == ["WorkerOutputRead", "WorkerStderrRead"]
        assert metadata["input_verification"] == "WORKER_PENDING"
        assert metadata["cleanup_deadline_ns"] == 200
        assert os.lseek(descriptors[0], 0, os.SEEK_CUR) == 0
        assert os.lseek(descriptors[1], 0, os.SEEK_CUR) == 0
        assert all(os.fstat(descriptor) for descriptor in (*descriptors, *writers))


def test_leaf_never_claims_to_have_verified_payload_hashes(tmp_path: Path) -> None:
    value = request().model_copy(update={"job_sha256": "0" * 64, "recipe_sha256": "1" * 64})
    installed = policy(tmp_path)
    with inputs(tmp_path) as descriptors, outputs() as writers:
        admitted = admit_backtest_job(
            value.canonical_bytes(),
            descriptors,
            cleanup_deadline_ns=200,
            policy=installed,
            clock=ManualRootClock(),
            checkpoint=lambda: None,
        )
        launch = build_job_launch(admitted, policy=installed, output_fds=writers)
        assert original_worker_request(launch.argv[4:]).job_sha256 == "0" * 64
        metadata = json.loads(launch.public_metadata)
        assert metadata["job_sha256"] == "0" * 64
        assert metadata["recipe_sha256"] == "1" * 64
        assert metadata["input_verification"] == "WORKER_PENDING"
        assert "ready" not in metadata
        assert "hash_verified" not in metadata
        # The worker's real first-read verification is a separate integration obligation.


@pytest.mark.parametrize(
    "changed", ["module", "fd", "boolean", "identity", "resource", "finance", "hash"]
)
def test_untrusted_request_cannot_change_closed_command_fd_or_installed_policy(
    tmp_path: Path,
    changed: str,
) -> None:
    row = json.loads(request().canonical_bytes())
    if changed == "module":
        row["module"] = "untrusted.module"
    elif changed == "fd":
        row["job_fd"] = 3
    elif changed == "boolean":
        row["max_events"] = True
    elif changed == "identity":
        row["resources"]["uid"] = 1007
    elif changed == "resource":
        row["resources"]["cpu_seconds"] = 11
    elif changed == "finance":
        row["max_financial_boundaries"] = 21
    else:
        row["job_sha256"] = "G" * 64
    reason = {
        "module": "closed BACKTEST worker fields",
        "fd": "fixed child descriptor slots",
        "boolean": "strict integer range",
        "identity": "installed policy",
        "resource": "installed policy",
        "finance": "financial-boundary allocation",
        "hash": "lower-case SHA256",
    }[changed]
    with inputs(tmp_path) as descriptors, pytest.raises(ValueError, match=reason):
        admit_backtest_job(
            wire(row),
            descriptors,
            cleanup_deadline_ns=200,
            policy=policy(tmp_path),
            clock=ManualRootClock(),
            checkpoint=lambda: None,
        )


@pytest.mark.parametrize("changed", ["duplicate", "fractional", "noncanonical", "deep", "oversize"])
def test_control_bytes_are_bounded_strict_canonical_json(tmp_path: Path, changed: str) -> None:
    original = request().canonical_bytes()
    if changed == "duplicate":
        value = original.replace(b'"uid":1006', b'"uid":1006,"uid":1006')
    elif changed == "fractional":
        value = original.replace(b'"max_events":0', b'"max_events":0.0')
    elif changed == "noncanonical":
        value = b" " + original
    elif changed == "deep":
        value = b"[" * 1000 + b"]" * 1000
    else:
        value = original + b" " * 4096
    reason = {
        "duplicate": "duplicate job field",
        "fractional": "fractional/nonfinite JSON",
        "noncanonical": "exact canonical object",
        "deep": "closed object nesting",
        "oversize": "control allocation",
    }[changed]
    with inputs(tmp_path) as descriptors, pytest.raises(ValueError, match=reason):
        admit_backtest_job(
            value,
            descriptors,
            cleanup_deadline_ns=200,
            policy=policy(tmp_path),
            clock=ManualRootClock(),
            checkpoint=lambda: None,
        )


@pytest.mark.parametrize("changed", ["writable", "cursor", "size", "unsealed", "alias", "pipe"])
def test_actual_input_descriptor_metadata_is_required(tmp_path: Path, changed: str) -> None:
    value = request()
    with inputs(tmp_path, sealed=changed != "unsealed") as actual:
        descriptors = actual
        writable: int | None = None
        pipes: tuple[int, int] | None = None
        try:
            if changed == "writable":
                writable = os.open(tmp_path / "synthetic-registered-job.json", os.O_RDWR)
                descriptors = writable, actual[1]
            elif changed == "cursor":
                os.lseek(actual[0], 1, os.SEEK_SET)
            elif changed == "size":
                value = value.model_copy(update={"max_job_bytes": 1})
            elif changed == "alias":
                descriptors = actual[0], actual[0]
            elif changed == "pipe":
                pipes = os.pipe2(os.O_CLOEXEC)
                descriptors = pipes[0], actual[1]
            reason = {
                "unsealed": "immutable kernel seals",
                "alias": "descriptor roles are distinct",
            }.get(changed, "bounded regular read-only")
            with pytest.raises(ValueError, match=reason):
                admit_backtest_job(
                    value.canonical_bytes(),
                    descriptors,
                    cleanup_deadline_ns=200,
                    policy=policy(tmp_path),
                    clock=ManualRootClock(),
                    checkpoint=lambda: None,
                )
            assert all(os.fstat(descriptor) for descriptor in actual)
        finally:
            if writable is not None:
                os.close(writable)
            if pipes is not None:
                for descriptor in pipes:
                    os.close(descriptor)


def test_output_is_write_fifo_metadata_and_policy_has_no_arbitrary_path_defaults(
    tmp_path: Path,
) -> None:
    installed = policy(tmp_path)
    with pytest.raises(ValueError, match="absolute IMAGE"):
        replace(installed, python=Path("relative-python"))
    with inputs(tmp_path) as descriptors, outputs() as writers:
        admitted = admit_backtest_job(
            request().canonical_bytes(),
            descriptors,
            cleanup_deadline_ns=200,
            policy=installed,
            clock=ManualRootClock(),
            checkpoint=lambda: None,
        )
        with pytest.raises(ValueError, match="separate from its inputs"):
            build_job_launch(admitted, policy=installed, output_fds=(descriptors[0], writers[1]))
        duplicate = os.dup(descriptors[0])
        try:
            with pytest.raises(ValueError, match="write-only FIFOs"):
                build_job_launch(admitted, policy=installed, output_fds=(duplicate, writers[1]))
        finally:
            os.close(duplicate)


@pytest.mark.parametrize("changed", ["utc", "processing", "delivery", "cleanup", "during"])
def test_original_deadlines_are_never_extended_during_admission(
    tmp_path: Path, changed: str
) -> None:
    value, clock, cleanup = request(), ManualRootClock(), 200
    data = value.canonical_bytes()
    if changed == "utc":
        clock.utc = value.deadline_utc_ns
    elif changed == "processing":
        clock.mono = value.deadline_mono_ns
    elif changed == "delivery":
        row = json.loads(data)
        row["delivery_deadline_mono_ns"] = 99
        data = wire(row)
    elif changed == "cleanup":
        cleanup = 149
    checks = 0

    def checkpoint() -> None:
        nonlocal checks
        checks += 1
        if changed == "during" and checks > 2:
            clock.mono = value.deadline_mono_ns

    reason = "ordered" if changed in {"delivery", "cleanup"} else "processing deadline expired"
    with inputs(tmp_path) as descriptors, pytest.raises((ValueError, TimeoutError), match=reason):
        admit_backtest_job(
            data,
            descriptors,
            cleanup_deadline_ns=cleanup,
            policy=policy(tmp_path),
            clock=clock,
            checkpoint=checkpoint,
        )


def test_cancellation_checkpoint_does_not_take_or_close_input_ownership(tmp_path: Path) -> None:
    def cancelled() -> None:
        raise RuntimeError("actual owner cancelled admission")

    with inputs(tmp_path) as descriptors:
        with pytest.raises(RuntimeError, match="owner cancelled"):
            admit_backtest_job(
                request().canonical_bytes(),
                descriptors,
                cleanup_deadline_ns=200,
                policy=policy(tmp_path),
                clock=ManualRootClock(),
                checkpoint=cancelled,
            )
        assert all(os.fstat(descriptor) for descriptor in descriptors)
