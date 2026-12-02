"""Real local child/FD consumer tests; no native LAB isolation or owner-reap claim.

The Popen harness is test support only. Production launch/UID/limits/retirement belong
exclusively to the existing supervisor's frozen BACKTEST RootIPC variant.
"""

import errno
import fcntl
import hashlib
import os
import select
import signal
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_spool import make_spool, registered
from trader.learn.lab.process import (
    CancellationSignal,
    RegisteredJobInputs,
    WorkerPipeConsumer,
    immutable_recipe,
    open_registered_inputs,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.lab_worker import BacktestMode, ResourceAdmission, WorkerOutput, WorkerRequest

ALLOCATION = 1024 * 1024
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
RECIPE = canonical_bytes({"scope": "transport-only", "strategy_execution": False})
SAFE_CHILD = r"""
import errno, fcntl, hashlib, json, os, signal, sys
wire, job_fd, recipe_fd, mode, ready_fd, go_fd = sys.argv[1:]
job_fd, recipe_fd, ready_fd, go_fd = map(int, (job_fd, recipe_fd, ready_fd, go_fd))
expected = json.loads(wire)
for descriptor, name in ((job_fd, "job_sha256"), (recipe_fd, "recipe_sha256")):
    if fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY:
        os._exit(70)
    digest = hashlib.sha256()
    while True:
        block = os.read(descriptor, 65536)
        if not block:
            break
        digest.update(block)
    if digest.hexdigest() != expected[name]:
        os._exit(71)
if mode == "startup":
    failure = {"format": "P12_STARTUP_V1", "phase": "IDENTITY", "error_type": "PermissionError"}
    os.write(2, (json.dumps(failure, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii"))
    os._exit(78)
if mode == "cancel":
    def stopped(signum, frame):
        expected["status"], expected["error_type"] = "CANCELLED", "RunnerCancelledError"
        message = json.dumps(expected, sort_keys=True, separators=(",", ":")) + "\n"
        os.write(1, message.encode("ascii"))
        os._exit(130)
    signal.signal(signal.SIGTERM, stopped)
    os.write(ready_fd, b"r")
    signal.pause()
elif mode == "deadline":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    os.write(ready_fd, b"r")
    os.read(go_fd, 1)
    os.write(1, wire.encode("ascii") + b"\n")
    signal.pause()
else:
    os.write(1, wire.encode("ascii") + b"\n")
    if mode == "flood":
        capacity = fcntl.fcntl(2, fcntl.F_GETPIPE_SZ)
        os.write(2, b"e" * (capacity + 1024))
    os._exit(2)
"""


def request_for(inputs: RegisteredJobInputs, clock: ManualClock | SystemClock) -> WorkerRequest:
    now = clock.monotonic_ns()
    return WorkerRequest(
        job_fd=inputs.job_fd,
        recipe_fd=inputs.recipe.descriptor,
        output_fd=1,
        job_sha256=inputs.job.digest(),
        recipe_sha256=inputs.recipe.sha256,
        deadline_utc_ns=inputs.deadline_utc_ns,
        deadline_mono_ns=now + WAIT_NS,
        delivery_deadline_mono_ns=now + 2 * WAIT_NS,
        max_job_bytes=ALLOCATION,
        max_recipe_bytes=ALLOCATION,
        max_output_bytes=ALLOCATION,
        max_events=32,
        max_cases=4,
        bar_capacity=60,
        mode=BacktestMode.REFERENCE,
        reference_risk_fraction=None,
        resources=ResourceAdmission(
            uid=12345,
            gid=12345,
            address_space_bytes=ALLOCATION,
            cpu_seconds=1,
            open_files=64,
            file_size_bytes=0,
            processes=1,
        ),
    )


def diagnostic(request: WorkerRequest) -> WorkerOutput:
    return WorkerOutput(
        job_sha256=request.job_sha256,
        recipe_sha256=request.recipe_sha256,
        deadline_utc_ns=request.deadline_utc_ns,
        deadline_mono_ns=request.deadline_mono_ns,
        delivery_deadline_mono_ns=request.delivery_deadline_mono_ns,
        status="INCOMPLETE",
        phase="READ_RECIPE",
        job_verified=False,
        recipe_verified=False,
        resources=None,
        execution_wire=None,
        completed_cases_wire="[]",
        recorded_plans_wire=None,
        remaining_bindings=None,
        error_type=None,
    )


@contextmanager
def safe_child(
    request: WorkerRequest,
    mode: str,
    *,
    ready_fd: int = -1,
    go_fd: int = -1,
) -> Iterator[tuple[subprocess.Popen[bytes], int]]:
    compile(SAFE_CHILD, "<safe-transport-child>", "exec")
    extra = tuple(descriptor for descriptor in (ready_fd, go_fd) if descriptor >= 0)
    child = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-c",
            SAFE_CHILD,
            diagnostic(request).canonical_bytes().decode("ascii"),
            str(request.job_fd),
            str(request.recipe_fd),
            mode,
            str(ready_fd),
            str(go_fd),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        pass_fds=(request.job_fd, request.recipe_fd, *extra),
        close_fds=True,
        start_new_session=True,
        bufsize=0,
        env={},
    )
    pidfd: int | None = None
    try:
        pidfd = os.pidfd_open(child.pid, 0)
        yield child, pidfd
    finally:
        if pidfd is not None:
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(pidfd, signal.SIGKILL)
        else:
            child.kill()
        child.wait(timeout=WAIT_SECONDS)
        if pidfd is not None:
            os.close(pidfd)
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                stream.close()


def consumer_for(child: subprocess.Popen[bytes], request: WorkerRequest) -> WorkerPipeConsumer:
    assert child.stdout is not None
    assert child.stderr is not None
    stdout, stderr = os.dup(child.stdout.fileno()), os.dup(child.stderr.fileno())
    child.stdout.close()
    child.stderr.close()
    return WorkerPipeConsumer(
        request,
        stdout,
        stderr,
        max_stderr_bytes=128,
        cleanup_deadline_mono_ns=request.delivery_deadline_mono_ns + WAIT_NS,
    )


def test_sealed_recipe_is_readonly_immutable_and_independently_admitted() -> None:
    with immutable_recipe(
        RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=len(RECIPE)
    ) as recipe:
        assert os.read(recipe.descriptor, len(RECIPE)) == RECIPE
        assert fcntl.fcntl(recipe.descriptor, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
        assert fcntl.fcntl(recipe.descriptor, fcntl.F_GET_SEALS) & fcntl.F_SEAL_WRITE
        writable = os.open(f"/proc/self/fd/{recipe.descriptor}", os.O_RDWR | os.O_CLOEXEC)
        try:
            with pytest.raises(PermissionError, match=os.strerror(errno.EPERM)):
                os.write(writable, b"x")
        finally:
            os.close(writable)
    with (
        pytest.raises(ValueError, match="INDEPENDENT"),
        immutable_recipe(RECIPE, expected_sha256="0" * 64, max_bytes=len(RECIPE)),
    ):
        pytest.fail("mismatched bytes must not produce an admitted descriptor")


@pytest.mark.parametrize("mode", ["normal", "flood", "startup"])
def test_registered_inputs_and_real_concurrent_bounded_pipe_consumption(
    mode: str, tmp_path: Path
) -> None:
    directory = tmp_path / "spool"
    directory.mkdir(mode=0o700)
    spool, batch = make_spool(directory, lambda _: None), registered()
    spool.stage(batch)
    clock = SystemClock()
    with immutable_recipe(
        RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=len(RECIPE)
    ) as recipe:
        with open_registered_inputs(
            spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
        ) as inputs:
            request = request_for(inputs, clock)
            with (
                safe_child(request, mode) as (child, pidfd),
                consumer_for(child, request) as consumer,
                CancellationSignal() as cancellation,
            ):
                capture = consumer.collect(clock, cancellation)
                if capture.retirement_reason is not None:
                    # The test harness owns this child. Production retires through RootIPC.
                    with suppress(ProcessLookupError):
                        signal.pidfd_send_signal(pidfd, signal.SIGTERM)
                    capture = consumer.collect(clock, cancellation, retiring=True)
                assert all(eof for _name, eof in capture.stream_eof)
                assert len(capture.stdout_prefix) <= request.max_output_bytes
                assert len(capture.stderr_prefix) <= 128
                if mode == "startup":
                    assert capture.output is None
                    assert b"PermissionError" in capture.stderr_prefix
                    assert "LAB_WORKER_OUTPUT_MISSING" in capture.errors
                else:
                    assert capture.output is not None
                    assert capture.output_bound
                    assert capture.output.status == "INCOMPLETE"
                    if mode == "flood":
                        assert capture.retirement_reason == "STDERR_LIMIT"
                        assert capture.stderr_bytes > 128
        assert os.lseek(recipe.descriptor, 0, os.SEEK_CUR) == 0
    assert spool.batch(batch.batch_id) == batch


@pytest.mark.parametrize("mode", ["cancel", "deadline"])
def test_owner_retirement_request_and_partial_output_are_kept_without_a_reap_claim(
    mode: str,
    tmp_path: Path,
) -> None:
    directory = tmp_path / "spool"
    directory.mkdir(mode=0o700)
    spool, batch = make_spool(directory, lambda _: None), registered()
    spool.stage(batch)
    clock = ManualClock(0)
    ready_reader, ready_writer = os.pipe2(os.O_CLOEXEC)
    go_reader, go_writer = os.pipe2(os.O_CLOEXEC)
    try:
        with (
            immutable_recipe(
                RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=len(RECIPE)
            ) as recipe,
            open_registered_inputs(
                spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
            ) as inputs,
        ):
            request = request_for(inputs, clock)
            with (
                safe_child(request, mode, ready_fd=ready_writer, go_fd=go_reader) as (child, pidfd),
                consumer_for(child, request) as consumer,
                CancellationSignal() as cancellation,
                ThreadPoolExecutor(max_workers=1) as pool,
            ):
                future = pool.submit(consumer.collect, clock, cancellation)
                try:
                    ready, _, _ = select.select([ready_reader], [], [], WAIT_SECONDS)
                    assert ready
                    assert os.read(ready_reader, 1) == b"r"
                    if mode == "cancel":
                        cancellation.cancel()
                    else:
                        clock.advance_ns(request.deadline_mono_ns)
                        os.write(go_writer, b"g")
                    first = future.result(timeout=WAIT_SECONDS)
                finally:
                    if not future.done():
                        clock.advance_ns(request.delivery_deadline_mono_ns + WAIT_NS)
                        with suppress(ProcessLookupError):
                            signal.pidfd_send_signal(pidfd, signal.SIGKILL)
                assert first.retirement_reason == ("CANCELLED" if mode == "cancel" else "TIMED_OUT")
                # Only this test harness owns signalling; production uses the existing supervisor.
                with suppress(ProcessLookupError):
                    signal.pidfd_send_signal(
                        pidfd, signal.SIGTERM if mode == "cancel" else signal.SIGKILL
                    )
                capture = consumer.collect(clock, cancellation, retiring=True)
                assert all(eof for _name, eof in capture.stream_eof)
                assert capture.output is not None
                assert capture.output_bound
                assert capture.output.deadline_mono_ns == request.deadline_mono_ns
                assert capture.output.deadline_utc_ns == batch.deadline_utc_ns
    finally:
        for descriptor in (ready_reader, ready_writer, go_reader, go_writer):
            os.close(descriptor)
