"""Real local child/FD consumer tests; no native LAB isolation or owner-reap claim.

The Popen harness is test support only. Production launch/UID/limits/retirement belong
exclusively to the existing supervisor's frozen BACKTEST RootIPC variant.
"""

import errno
import fcntl
import hashlib
import os
import select
import selectors
import signal
import stat
import subprocess
import sys
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned
from tests.unit.lab.test_lab_spool import make_spool, registered
from trader.learn.lab import process as process_module
from trader.learn.lab.process import (
    AdmissionRequest,
    BacktestDeadlines,
    CancellationSignal,
    CapturedPayload,
    FileLabDiagnostics,
    LabAdmissionHeldError,
    LabBacktestRunError,
    LabBacktestTransport,
    ModelOpened,
    ModelRetired,
    OpenedBacktest,
    PipeCapture,
    RegisteredJobInputs,
    WorkerPipeConsumer,
    immutable_recipe,
    open_registered_inputs,
)
from trader.learn.lab.spool import FileLabSpool, LabSpoolError
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.lab_ledger import FailedTrial
from trader_domain.lab_worker import (
    BacktestMode,
    ObservedLimit,
    ObservedResources,
    ResourceAdmission,
    WorkerOutput,
    WorkerRequest,
)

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
CRASH_AFTER_OPEN = r"""
import hashlib, os, sys
from pathlib import Path
root, spool_path, evidence_path, batch_id, job_sha256 = sys.argv[1:]
sys.path[0:0] = [root, str(Path(root) / "src")]
from tests.unit.lab.test_lab_process import ALLOCATION, RECIPE, WAIT_NS, OwnerPortFixture
from tests.unit.lab.test_lab_spool import make_spool
from trader.learn.lab.process import (
    BacktestDeadlines, CancellationSignal, FileLabDiagnostics,
    LabBacktestTransport, immutable_recipe,
)
from trader_domain.clock import ManualClock
class CrashAfterOpen(OwnerPortFixture):
    def open(self, *args, **kwargs):
        super().open(*args, **kwargs)
        os._exit(91)
clock = ManualClock(0)
spool = make_spool(Path(spool_path), lambda _: None)
evidence = FileLabDiagnostics(Path(evidence_path), max_bytes=ALLOCATION)
owner = CrashAfterOpen(clock, lambda: None)
with immutable_recipe(RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(),
                      max_bytes=ALLOCATION) as recipe, CancellationSignal() as cancellation:
    LabBacktestTransport(spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION).run(
        batch_id, job_sha256, recipe,
        BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS), cancellation)
os._exit(92)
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


class OwnerPortFixture:
    """Selectable lifecycle fixture with real pipes; its ACK is not native isolation evidence."""

    def __init__(
        self,
        clock: ManualClock,
        before_retire: Callable[[], None],
        before_open: Callable[[], None] | None = None,
    ) -> None:
        self.clock, self.before_retire = clock, before_retire
        self.before_open = before_open
        self.control, self.control_writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        self.writers: list[int] = []
        self.opened: OpenedBacktest | None = None
        self.admissions: list[BacktestDeadlines] = []
        self.retirements: list[tuple[int, int, int]] = []
        self.fail_admission = self.expire_cleanup = self.wrong_ack = False
        self.cleanup_deadline = 0
        self.closed = False

    def open(
        self,
        inputs: RegisteredJobInputs,
        *,
        deadline_ns: int,
        delivery_deadline_ns: int,
        cleanup_deadline_ns: int,
    ) -> OpenedBacktest:
        if self.before_open is not None:
            self.before_open()
        self.admissions.append(
            BacktestDeadlines(deadline_ns, delivery_deadline_ns, cleanup_deadline_ns)
        )
        if self.fail_admission:
            raise PermissionError("original-owner startup refusal")
        request = request_for(inputs, self.clock).model_copy(
            update={
                "deadline_mono_ns": deadline_ns,
                "delivery_deadline_mono_ns": delivery_deadline_ns,
            }
        )
        stdout, stdout_writer = os.pipe2(os.O_CLOEXEC)
        stderr, stderr_writer = os.pipe2(os.O_CLOEXEC)
        self.writers.extend((stdout_writer, stderr_writer))
        consumer = WorkerPipeConsumer(
            request,
            stdout,
            stderr,
            max_stderr_bytes=128,
            cleanup_deadline_mono_ns=cleanup_deadline_ns,
        )
        self.opened = OpenedBacktest(
            ModelOpened(
                generation=1,
                worker_pid=12345,
                worker_uid=request.resources.uid,
                model="BACKTEST_PROTOCOL_FIXTURE",
                runtime_sha256="4" * 64,
            ),
            consumer,
        )
        # An actual canonical partial followed by invalid trailing bytes requests retirement.
        # Keep both writers open so the coordinator must drain concurrently with its ACK.
        os.write(stdout_writer, diagnostic(request).canonical_bytes() + b"\nx")
        return self.opened

    def retire(self, *, generation: int, worker_pid: int, deadline_ns: int) -> None:
        self.before_retire()
        self.retirements.append((generation, worker_pid, deadline_ns))
        os.write(self.writers[1], b"late stderr captured during retirement")
        if self.expire_cleanup:
            self.cleanup_deadline = deadline_ns
            os.write(self.control_writer, b"r")
            return
        for descriptor in self.writers:
            os.close(descriptor)
        self.writers.clear()
        os.write(self.control_writer, b"r")

    def fileno(self) -> int:
        return self.control

    def events(self) -> int:
        return selectors.EVENT_READ

    def event(self, mask: int) -> ModelRetired | None:
        assert mask & selectors.EVENT_READ
        assert os.read(self.control, 1) == b"r"
        assert self.opened is not None
        if self.expire_cleanup:
            self.clock.advance_ns(self.cleanup_deadline)
            return None
        return ModelRetired(
            generation=2 if self.wrong_ack else self.opened.identity.generation,
            worker_pid=self.opened.identity.worker_pid,
            complete=True,
        )

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            for descriptor in (*self.writers, self.control, self.control_writer):
                os.close(descriptor)
            self.writers.clear()


def transport_storage(tmp_path: Path) -> tuple[FileLabSpool, FileLabDiagnostics]:
    spool_path, diagnostics_path = tmp_path / "spool", tmp_path / "diagnostics"
    spool_path.mkdir(mode=0o700)
    diagnostics_path.mkdir(mode=0o700)
    spool = make_spool(spool_path, lambda _: None)
    spool.stage(registered())
    return spool, FileLabDiagnostics(diagnostics_path, max_bytes=ALLOCATION)


@pytest.mark.parametrize("historical_without_request", [False, True])
def test_actual_partial_failure_is_durable_before_retire_and_restart_never_relaunches(
    tmp_path: Path,
    historical_without_request: bool,
) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    job = batch.jobs[0]
    deadlines = BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS)

    def require_prior_failure() -> None:
        before = evidence.read(batch.batch_id, job.digest(), "BEFORE_RETIRE")
        assert before is not None
        assert before.partial
        assert before.payload.output_bound
        assert before.retired is None
        assert spool.failures(batch.batch_id) == (before.failure,)

    owner = OwnerPortFixture(clock, require_prior_failure)
    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        CancellationSignal() as cancellation,
    ):
        result = LabBacktestTransport(
            spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION
        ).run(
            batch.batch_id,
            job.digest(),
            recipe,
            deadlines,
            cancellation,
        )
        assert result.before_durable
        assert result.failure_durable
        assert result.failure.outcome == "FAILED"
        assert result.failure.reason == "LAB_WORKER_OUTPUT_INVALID"
        assert owner.opened is not None
        assert result.capture.output == diagnostic(owner.opened.consumer.request)
        assert result.capture.output_bound
        assert result.capture.stderr_prefix == b"late stderr captured during retirement"
        assert all(eof for _, eof in result.capture.stream_eof)
        assert result.retired is not None
        assert result.after is not None
        assert result.after.cleanup_complete
        assert result.after.before_sha256 == result.before.digest()
        assert result.after.payload_sha256 == result.after.payload.digest()
        assert owner.retirements == [(1, 12345, deadlines.cleanup_deadline_ns)]
        assert owner.closed
        restarted_spool = make_spool(spool.directory, lambda _: None)
        restarted_evidence = FileLabDiagnostics(evidence.directory, max_bytes=ALLOCATION)
        if historical_without_request:
            historical_path = tmp_path / "historical-completed-diagnostics"
            historical_path.mkdir(mode=0o700)
            restarted_evidence = FileLabDiagnostics(historical_path, max_bytes=ALLOCATION)
            # The earlier released wire had these actual completed rows and no request slot.
            restarted_evidence.publish(result.before)
            restarted_evidence.publish(result.after)
        restarted_owner = OwnerPortFixture(
            clock, lambda: pytest.fail("restart must not retire anew")
        )
        try:
            recovered = LabBacktestTransport(
                restarted_spool,
                restarted_evidence,
                restarted_owner,
                clock,
                max_recipe_bytes=ALLOCATION,
            ).run(
                batch.batch_id,
                job.digest(),
                recipe,
                BacktestDeadlines(4 * WAIT_NS, 5 * WAIT_NS, 6 * WAIT_NS),
                cancellation,
            )
            assert recovered.recovered
            assert recovered.before == result.before
            assert recovered.after == result.after
            assert recovered.capture == result.capture
            assert restarted_owner.admissions == []
            assert restarted_owner.retirements == []
        finally:
            restarted_owner.close()


@pytest.mark.parametrize("failure", ["startup", "cleanup", "wrong_ack"])
def test_startup_or_missing_exact_retirement_remains_visible_on_restart(
    tmp_path: Path,
    failure: str,
) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    job = batch.jobs[0]
    owner = OwnerPortFixture(clock, lambda: None)
    owner.fail_admission = failure == "startup"
    owner.expire_cleanup = failure == "cleanup"
    owner.wrong_ack = failure == "wrong_ack"
    transport = LabBacktestTransport(spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION)
    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        CancellationSignal() as cancellation,
        pytest.raises(LabBacktestRunError) as refused,
    ):
        transport.run(
            batch.batch_id,
            job.digest(),
            recipe,
            BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
            cancellation,
        )
    result = refused.value.run
    assert result is not None
    assert result.before_durable
    assert result.failure_durable
    assert owner.closed
    assert result.retired is None
    assert result.after is not None
    assert not result.after.cleanup_complete
    assert isinstance(
        refused.value.causes[0],
        {
            "startup": PermissionError,
            "cleanup": TimeoutError,
            "wrong_ack": ValueError,
        }[failure],
    )
    assert result.before.error_types == (("PermissionError",) if failure == "startup" else ())
    assert (
        result.after.error_types
        == (
            {
                "startup": ("PermissionError",),
                "cleanup": ("TimeoutError",),
                "wrong_ack": ("ValueError",),
            }[failure]
        )
    )
    with pytest.raises(LabAdmissionHeldError) as held:
        transport.recover(batch.batch_id, job.digest())
    assert held.value.retired is None
    assert held.value.cleanup == result.after
    if failure == "cleanup":
        assert held.value.cleanup is not None
        assert (
            held.value.cleanup.payload.stderr_hex == b"late stderr captured during retirement".hex()
        )
    assert len(owner.admissions) == 1
    assert spool.failures(batch.batch_id) == (result.failure,)


def test_receipt_failure_keeps_partial_artifact_and_cleanup_then_restart_repairs_receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    job = batch.jobs[0]
    owner = OwnerPortFixture(clock, lambda: None)
    transport = LabBacktestTransport(spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION)
    original = spool.record_failure

    def storage_full(_batch_id: str, _failure: FailedTrial) -> None:
        raise OSError("injected failure publishing existing spool receipt")

    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        CancellationSignal() as cancellation,
    ):
        monkeypatch.setattr(spool, "record_failure", storage_full)
        with pytest.raises(LabBacktestRunError) as refused:
            transport.run(
                batch.batch_id,
                job.digest(),
                recipe,
                BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
                cancellation,
            )
        result = refused.value.run
        assert result is not None
        assert result.before_durable
        assert not result.failure_durable
        assert result.capture.output_bound
        assert result.after is not None
        assert result.retired is not None
        assert owner.closed
        assert spool.failures(batch.batch_id) == ()
        monkeypatch.setattr(spool, "record_failure", original)
        recovered = transport.run(
            batch.batch_id,
            job.digest(),
            recipe,
            BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
            cancellation,
        )
        assert recovered.recovered
        assert recovered.failure_durable
        assert spool.failures(batch.batch_id) == (result.failure,)
        assert len(owner.admissions) == len(owner.retirements) == 1
        assert len(tuple(evidence.directory.iterdir())) == 3


def test_diagnostic_publication_is_bounded_immutable_and_refuses_symlinks(tmp_path: Path) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    job = batch.jobs[0]
    owner = OwnerPortFixture(clock, lambda: None)
    transport = LabBacktestTransport(spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION)
    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        CancellationSignal() as cancellation,
    ):
        result = transport.run(
            batch.batch_id,
            job.digest(),
            recipe,
            BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
            cancellation,
        )
    before = result.before
    paths = tuple(evidence.directory.iterdir())
    original = {path: path.read_bytes() for path in paths}
    evidence.publish(before)
    other = before.model_copy(update={"error_types": ("A_DIFFERENT_RESULT",)})
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_INPUT_CONFLICT"):
        evidence.publish(other)
    with pytest.raises(ValueError, match="original allocation"):
        FileLabDiagnostics(evidence.directory, max_bytes=len(before.canonical_bytes()) - 1).publish(
            before
        )
    redirected = tmp_path / "redirected"
    redirected.symlink_to(evidence.directory, target_is_directory=True)
    with pytest.raises(NotADirectoryError):
        FileLabDiagnostics(redirected, max_bytes=ALLOCATION).read(
            batch.batch_id, job.digest(), "BEFORE_RETIRE"
        )
    assert {path: path.read_bytes() for path in paths} == original


def require_closed_owner_descriptors(owner: OwnerPortFixture) -> None:
    assert owner.opened is not None
    assert owner.closed
    for descriptor in (*owner.opened.consumer._fds.values(), owner.control, owner.control_writer):
        with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as closed:
            os.fstat(descriptor)
        assert closed.value.errno == errno.EBADF


def test_evidence_construction_failure_after_admission_still_retires_and_closes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    job = batch.jobs[0]
    owner = OwnerPortFixture(clock, lambda: None)
    allocation_error = MemoryError("injected payload materialization failure")

    def fail_payload(_cls: type[CapturedPayload], _capture: PipeCapture) -> CapturedPayload:
        assert owner.opened is not None
        assert os.fstat(owner.opened.consumer._fds["stdout"])
        raise allocation_error

    monkeypatch.setattr(CapturedPayload, "from_capture", classmethod(fail_payload))
    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        CancellationSignal() as cancellation,
        pytest.raises(LabBacktestRunError) as refused,
    ):
        LabBacktestTransport(spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION).run(
            batch.batch_id,
            job.digest(),
            recipe,
            BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
            cancellation,
        )
    error = refused.value
    assert error.causes == (allocation_error,)
    assert error.run is None
    assert error.partial.before is None
    assert error.partial.after is None
    assert not error.partial.before_durable
    assert error.partial.failure_durable
    assert error.partial.failure is not None
    assert spool.failures(batch.batch_id) == (error.partial.failure,)
    assert error.partial.capture.output_bound
    assert error.partial.retired is not None
    assert owner.retirements == [(1, 12345, 3 * WAIT_NS)]
    require_closed_owner_descriptors(owner)
    assert len(tuple(evidence.directory.iterdir())) == 1
    assert evidence.read_admission(batch.batch_id, job.digest()) is not None


def test_snapshot_failure_attempts_both_closes_and_retains_independent_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    owner = OwnerPortFixture(clock, lambda: None)
    snapshot_error = MemoryError("injected final snapshot allocation failure")
    pipe_close_error = OSError("injected consumer close failure after actual close")
    owner_close_error = RuntimeError("injected owner close failure after actual close")
    real_snapshot, real_pipe_close, real_owner_close = (
        WorkerPipeConsumer.snapshot,
        WorkerPipeConsumer.close,
        owner.close,
    )
    snapshots = 0
    attempts: list[str] = []

    def snapshot(consumer: WorkerPipeConsumer) -> PipeCapture:
        nonlocal snapshots
        snapshots += 1
        if snapshots > 1:
            attempts.append("snapshot")
            raise snapshot_error
        return real_snapshot(consumer)

    def pipe_close(consumer: WorkerPipeConsumer) -> None:
        attempts.append("consumer_close")
        real_pipe_close(consumer)
        raise pipe_close_error

    def owner_close() -> None:
        attempts.append("owner_close")
        real_owner_close()
        raise owner_close_error

    monkeypatch.setattr(WorkerPipeConsumer, "snapshot", snapshot)
    monkeypatch.setattr(WorkerPipeConsumer, "close", pipe_close)
    monkeypatch.setattr(owner, "close", owner_close)
    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        CancellationSignal() as cancellation,
        pytest.raises(LabBacktestRunError) as refused,
    ):
        LabBacktestTransport(spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION).run(
            batch.batch_id,
            batch.jobs[0].digest(),
            recipe,
            BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
            cancellation,
        )
    error = refused.value
    assert error.causes == (snapshot_error, pipe_close_error, owner_close_error)
    assert attempts == ["snapshot", "consumer_close", "owner_close"]
    assert error.run is not None
    assert error.run.before_durable
    assert error.run.failure_durable
    assert error.run.capture.output_bound
    assert error.run.retired is not None
    assert error.run.after is not None
    assert not error.run.after.cleanup_complete
    assert error.run.after.error_types == ("MemoryError", "OSError", "RuntimeError")
    require_closed_owner_descriptors(owner)
    with pytest.raises(LabAdmissionHeldError) as held:
        LabBacktestTransport(spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION).recover(
            batch.batch_id, batch.jobs[0].digest()
        )
    assert held.value.retired == error.run.retired
    assert held.value.cleanup == error.run.after


def test_admission_bytes_and_directory_are_fsynced_before_original_owner_open(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    job, deadlines = batch.jobs[0], BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS)
    barriers: list[tuple[str, str | int]] = []
    real_fsync = os.fsync

    def fsync(descriptor: int) -> None:
        real_fsync(descriptor)
        info = os.fstat(descriptor)
        if stat.S_ISDIR(info.st_mode):
            barriers.append(("directory", info.st_ino))
        else:
            barriers.append(
                ("file", hashlib.sha256(os.pread(descriptor, ALLOCATION, 0)).hexdigest())
            )

    def before_open() -> None:
        request = FileLabDiagnostics(evidence.directory, max_bytes=ALLOCATION).read_admission(
            batch.batch_id, job.digest()
        )
        assert request is not None
        assert request.status == "ADMISSION_REQUESTED"
        assert request.job == job
        assert request.recipe_sha256 == hashlib.sha256(RECIPE).hexdigest()
        assert request.deadline_utc_ns == batch.deadline_utc_ns
        assert (request.deadline_ns, request.delivery_deadline_ns, request.cleanup_deadline_ns) == (
            deadlines.deadline_ns,
            deadlines.delivery_deadline_ns,
            deadlines.cleanup_deadline_ns,
        )
        assert barriers == [
            ("file", request.digest()),
            ("directory", evidence.directory.stat().st_ino),
        ]

    monkeypatch.setattr(os, "fsync", fsync)
    owner = OwnerPortFixture(clock, lambda: None, before_open)
    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        CancellationSignal() as cancellation,
    ):
        LabBacktestTransport(spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION).run(
            batch.batch_id, job.digest(), recipe, deadlines, cancellation
        )
    assert owner.admissions == [deadlines]


def test_hard_core_exit_after_actual_pipe_open_is_held_on_reopen_without_second_admission(
    tmp_path: Path,
) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    job = batch.jobs[0]
    compile(CRASH_AFTER_OPEN, "<crash-after-real-pipe-open>", "exec")
    # Fixed test-only program at the test identity. No LAB isolation or worker reap proof.
    stopped = run_owned(
        [
            sys.executable,
            "-I",
            "-c",
            CRASH_AFTER_OPEN,
            str(Path(__file__).resolve().parents[3]),
            str(spool.directory),
            str(evidence.directory),
            batch.batch_id,
            job.digest(),
        ],
        timeout_s=WAIT_SECONDS,
        env={},
    )
    assert stopped.returncode == 91
    restarted_evidence = FileLabDiagnostics(evidence.directory, max_bytes=ALLOCATION)
    request = restarted_evidence.read_admission(batch.batch_id, job.digest())
    assert request is not None
    assert request.job == job
    assert request.deadline_ns == WAIT_NS
    assert restarted_evidence.read(batch.batch_id, job.digest(), "BEFORE_RETIRE") is None
    assert restarted_evidence.read(batch.batch_id, job.digest(), "CLEANUP_RESULT") is None
    assert spool.failures(batch.batch_id) == ()
    paths = tuple(evidence.directory.iterdir())
    assert len(paths) == 1
    assert stat.S_IMODE(paths[0].stat().st_mode) == 0o600
    saved = paths[0].read_bytes()
    owner = OwnerPortFixture(clock, lambda: pytest.fail("held request must not retire anew"))
    try:
        with (
            immutable_recipe(
                RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
            ) as recipe,
            CancellationSignal() as cancellation,
            pytest.raises(LabAdmissionHeldError) as held,
        ):
            LabBacktestTransport(
                make_spool(spool.directory, lambda _: None),
                restarted_evidence,
                owner,
                clock,
                max_recipe_bytes=ALLOCATION,
            ).run(
                batch.batch_id,
                job.digest(),
                recipe,
                BacktestDeadlines(4 * WAIT_NS, 5 * WAIT_NS, 6 * WAIT_NS),
                cancellation,
            )
        assert held.value.status == "HELD"
        assert held.value.admission == request
        assert held.value.before is None
        assert held.value.cleanup is None
        assert held.value.retired is None
        assert owner.admissions == []
        assert owner.retirements == []
        assert paths[0].read_bytes() == saved
    finally:
        owner.close()


def test_admission_directory_fsync_failure_never_opens_and_existing_request_stays_held(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    job = batch.jobs[0]
    owner = OwnerPortFixture(clock, lambda: None)
    transport = LabBacktestTransport(spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION)
    real_fsync = os.fsync

    def failed_directory(descriptor: int) -> None:
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError("injected original admission directory fsync failure")
        real_fsync(descriptor)

    try:
        with (
            immutable_recipe(
                RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
            ) as recipe,
            CancellationSignal() as cancellation,
        ):
            monkeypatch.setattr(os, "fsync", failed_directory)
            with pytest.raises(OSError, match="admission directory fsync failure"):
                transport.run(
                    batch.batch_id,
                    job.digest(),
                    recipe,
                    BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
                    cancellation,
                )
            monkeypatch.setattr(os, "fsync", real_fsync)
            with pytest.raises(LabAdmissionHeldError) as held:
                transport.run(
                    batch.batch_id,
                    job.digest(),
                    recipe,
                    BacktestDeadlines(4 * WAIT_NS, 5 * WAIT_NS, 6 * WAIT_NS),
                    cancellation,
                )
            assert held.value.admission is not None
            assert held.value.admission.deadline_ns == WAIT_NS
            assert held.value.before is None
            assert held.value.cleanup is None
        assert owner.admissions == []
        assert owner.retirements == []
    finally:
        owner.close()


def test_concurrent_identical_admission_claims_have_one_atomic_winner(tmp_path: Path) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch = registered()
    request = AdmissionRequest(
        batch_id=batch.batch_id,
        job=batch.jobs[0],
        recipe_sha256=hashlib.sha256(RECIPE).hexdigest(),
        deadline_utc_ns=batch.deadline_utc_ns,
        deadline_ns=WAIT_NS,
        delivery_deadline_ns=2 * WAIT_NS,
        cleanup_deadline_ns=3 * WAIT_NS,
    )
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = tuple(executor.submit(evidence.claim_admission, request) for _ in range(2))
        assert sorted(future.result(timeout=WAIT_SECONDS) for future in futures) == [False, True]
    assert evidence.read_admission(batch.batch_id, request.job.digest()) == request
    assert spool.failures(batch.batch_id) == ()


@pytest.mark.parametrize("initial_state", ["pre_cancelled", "pre_expired"])
def test_known_no_admission_recovers_original_terminal_outcome_without_ack_or_reopen(
    tmp_path: Path,
    initial_state: str,
) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    job, deadlines = batch.jobs[0], BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS)
    owner = OwnerPortFixture(clock, lambda: pytest.fail("no admission must not request retirement"))
    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        CancellationSignal() as cancellation,
    ):
        if initial_state == "pre_cancelled":
            cancellation.cancel()
        else:
            clock.advance_ns(deadlines.deadline_ns)
        result = LabBacktestTransport(
            spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION
        ).run(batch.batch_id, job.digest(), recipe, deadlines, cancellation)
        assert result.failure.outcome == (
            "ABORTED" if initial_state == "pre_cancelled" else "FAILED"
        )
        assert result.before_durable
        assert result.failure_durable
        assert not result.before.admission_attempted
        assert result.before.opened is None
        assert result.after is not None
        assert not result.after.cleanup_complete
        assert result.retired is None
        assert owner.admissions == []
        assert owner.retirements == []
        assert spool.failures(batch.batch_id) == (result.failure,)
        reopened_owner = OwnerPortFixture(clock, lambda: pytest.fail("no new retirement"))
        try:
            recovered = LabBacktestTransport(
                make_spool(spool.directory, lambda _: None),
                FileLabDiagnostics(evidence.directory, max_bytes=ALLOCATION),
                reopened_owner,
                clock,
                max_recipe_bytes=ALLOCATION,
            ).run(
                batch.batch_id,
                job.digest(),
                recipe,
                BacktestDeadlines(4 * WAIT_NS, 5 * WAIT_NS, 6 * WAIT_NS),
                cancellation,
            )
            assert recovered.recovered
            assert recovered.failure == result.failure
            assert recovered.before == result.before
            assert recovered.after == result.after
            assert recovered.before.deadline_ns == deadlines.deadline_ns
            assert recovered.before.delivery_deadline_ns == deadlines.delivery_deadline_ns
            assert recovered.before.cleanup_deadline_ns == deadlines.cleanup_deadline_ns
            assert reopened_owner.admissions == []
            assert reopened_owner.retirements == []
            assert recovered.retired is None
        finally:
            reopened_owner.close()


@pytest.mark.parametrize("legacy_cleanup", ["missing", "wrong_ack"])
def test_legacy_attempt_without_complete_terminal_proof_is_held_without_invented_request(
    tmp_path: Path,
    legacy_cleanup: str,
) -> None:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    job = batch.jobs[0]
    owner = OwnerPortFixture(clock, lambda: None)
    owner.wrong_ack = True
    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        CancellationSignal() as cancellation,
    ):
        with pytest.raises(LabBacktestRunError) as failed:
            LabBacktestTransport(spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION).run(
                batch.batch_id,
                job.digest(),
                recipe,
                BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
                cancellation,
            )
        partial = failed.value.run
        assert partial is not None
        assert partial.before.admission_attempted
        assert partial.after is not None
        assert not partial.after.cleanup_complete
        legacy_path = tmp_path / "legacy-interrupted"
        legacy_path.mkdir(mode=0o700)
        legacy = FileLabDiagnostics(legacy_path, max_bytes=ALLOCATION)
        legacy.publish(partial.before)
        if legacy_cleanup == "wrong_ack":
            legacy.publish(partial.after)
        assert legacy.read_admission(batch.batch_id, job.digest()) is None
        reopened_owner = OwnerPortFixture(clock, lambda: pytest.fail("legacy attempt stays held"))
        try:
            with pytest.raises(LabAdmissionHeldError) as held:
                LabBacktestTransport(
                    make_spool(spool.directory, lambda _: None),
                    legacy,
                    reopened_owner,
                    clock,
                    max_recipe_bytes=ALLOCATION,
                ).run(
                    batch.batch_id,
                    job.digest(),
                    recipe,
                    BacktestDeadlines(4 * WAIT_NS, 5 * WAIT_NS, 6 * WAIT_NS),
                    cancellation,
                )
            assert held.value.status == "HELD"
            assert held.value.admission is None
            assert held.value.before == partial.before
            assert held.value.cleanup == (partial.after if legacy_cleanup == "wrong_ack" else None)
            assert held.value.retired is None
            assert reopened_owner.admissions == []
            assert reopened_owner.retirements == []
        finally:
            reopened_owner.close()


@pytest.mark.parametrize("observation", ["valid", "missing", "wrong_uid", "unlimited"])
@pytest.mark.parametrize("source", ["recorded", "generated", "financial_bundle"])
def test_execution_observations_require_original_resource_admission_before_binding(
    tmp_path: Path,
    observation: str,
    source: str,
) -> None:
    """Synthetic observation DATA tests validation; it is not native UID/isolation evidence."""
    spool, _ = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        open_registered_inputs(
            spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
        ) as inputs,
    ):
        request = request_for(inputs, clock)
        admission = request.resources
        limits = tuple(
            ObservedLimit.model_validate({"name": name, "soft": value, "hard": value})
            for name, value in (
                ("AS", admission.address_space_bytes),
                ("CPU", admission.cpu_seconds),
                ("NOFILE", admission.open_files),
                ("FSIZE", admission.file_size_bytes),
                ("NPROC", admission.processes),
                ("CORE", 0),
            )
        )
        resources = ObservedResources(
            uid=admission.uid,
            euid=admission.uid,
            gid=admission.gid,
            egid=admission.gid,
            limits=limits,
        )
        if observation == "wrong_uid":
            resources = resources.model_copy(update={"euid": admission.uid + 1})
        elif observation == "unlimited":
            resources = resources.model_copy(
                update={
                    "limits": (
                        ObservedLimit(name="AS", soft=-1, hard=-1),
                        *resources.limits[1:],
                    )
                }
            )
        fields: dict[str, object] = {"resources": None if observation == "missing" else resources}
        if source == "recorded":
            fields.update(phase="EXECUTE", job_verified=True, recipe_verified=True)
        elif source == "generated":
            # Opaque synthetic prefix only: no phase/hash flag can supply this guard.
            fields["generated_wire"] = "{}"
        else:
            fields["financial_bundle_wire"] = "{}"
        output = WorkerOutput.model_validate(diagnostic(request).model_dump() | fields)
        reader, writer = os.pipe2(os.O_CLOEXEC)
        try:
            message = output.canonical_bytes() + b"\n"
            assert os.write(writer, message) == len(message)
        finally:
            os.close(writer)
        with (
            WorkerPipeConsumer(
                request, reader, None, max_stderr_bytes=128, cleanup_deadline_mono_ns=3 * WAIT_NS
            ) as consumer,
            CancellationSignal() as cancellation,
        ):
            captured = consumer.collect(clock, cancellation)
        assert captured.output == output
        assert captured.output_bound == (observation == "valid")
        if observation == "missing":
            assert "LAB_WORKER_RESOURCES_REQUIRED" in captured.errors
        elif observation != "valid":
            assert "LAB_WORKER_RESOURCES_DIFFER" in captured.errors


def test_pipe_consumer_materialization_failure_closes_both_transferred_descriptors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spool, _ = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    failure = MemoryError("injected pipe buffer materialization failure")

    def no_buffer() -> bytearray:
        raise failure

    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        open_registered_inputs(
            spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
        ) as inputs,
    ):
        stdout, out_write = os.pipe2(os.O_CLOEXEC)
        stderr, err_write = os.pipe2(os.O_CLOEXEC)
        try:
            monkeypatch.setattr(process_module, "bytearray", no_buffer, raising=False)
            with pytest.raises(MemoryError, match="pipe buffer materialization"):
                WorkerPipeConsumer(
                    request_for(inputs, clock),
                    stdout,
                    stderr,
                    max_stderr_bytes=128,
                    cleanup_deadline_mono_ns=3 * WAIT_NS,
                )
            for descriptor in (stdout, stderr):
                with pytest.raises(OSError, match=os.strerror(errno.EBADF)):
                    os.fstat(descriptor)
        finally:
            os.close(out_write)
            os.close(err_write)
