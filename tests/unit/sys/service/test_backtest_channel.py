# Existing service tests retain the original namespace layout.
# ruff: noqa: INP001
"""Real Unix rights/pipes and retained Core flow with an explicitly scripted peer.

The scripted PID/UID DATA is not a native Root worker, inference or isolation proof.
Root peer refusal and actual privileged launch remain the original owner's controls.
"""

from __future__ import annotations

import asyncio
import errno
import fcntl
import hashlib
import os
import socket
import sys
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned
from tests.unit.lab.test_lab_process import (
    ALLOCATION,
    RECIPE,
    WAIT_NS,
    diagnostic,
    request_for,
    transport_storage,
)
from tests.unit.lab.test_lab_spool import registered

from trader.learn.lab.model_channel import ChannelBudget
from trader.learn.lab.process import (
    BacktestDeadlines,
    BacktestOwnerCloseError,
    CancellationSignal,
    FileLabDiagnostics,
    LabAdmissionHeldError,
    LabBacktestRunError,
    LabBacktestTransport,
    ModelStarted,
    WorkerPipeConsumer,
    immutable_recipe,
    open_registered_inputs,
)
from trader.sys.service import backtest_channel as core_channel
from trader.sys.service import model_channel as channel
from trader.sys.service.backtest_channel import ModelChannelBacktestOwner
from trader_domain.clock import ManualClock
from trader_domain.lab_worker import ResourceAdmission, WorkerRequest
from trader_domain.news_sentiment import SentimentLabel, SentimentModel

if TYPE_CHECKING:
    import array
    from collections.abc import Awaitable, Sequence
    from typing import NoReturn

    from trader.learn.lab.process import FailedBacktestRun, RegisteredJobInputs

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
CONTROL = 16_384
STDERR = 1024
GENERATION = 7
PID = 4321
FIN_ONLY_IMPORT = """import importlib.abc,sys
sys.path.insert(0,sys.argv[1]+'/src')
class NoLabProtocol(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.startswith('trader_domain.lab_'):
            raise ModuleNotFoundError('P12 protocol is not installed: '+fullname)
        return None
sys.meta_path.insert(0,NoLabProtocol())
from trader.sys.service.model_channel import ModelChannelOwner,_Opened,_Session
assert 'trader_domain.lab_worker' not in sys.modules
print('FIN_ONLY_IMPORTED')
"""


def run(scenario: Awaitable[None]) -> None:
    async def bounded() -> None:
        await asyncio.wait_for(scenario, WAIT)

    asyncio.run(bounded())


def test_fin_channel_imports_when_the_optional_p12_protocol_is_absent() -> None:
    compile(FIN_ONLY_IMPORT, "<fin-only-model-channel>", "exec")
    result = run_owned(
        [sys.executable, "-I", "-c", FIN_ONLY_IMPORT, str(Path(__file__).resolve().parents[4])],
        timeout_s=WAIT,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "FIN_ONLY_IMPORTED\n"
    assert result.stderr == ""


def fail_output_close(monkeypatch: pytest.MonkeyPatch, target: list[int]) -> list[int]:
    real_close = os.close
    failed: list[int] = []

    def reported_error(descriptor: int) -> None:
        real_close(descriptor)
        if target and descriptor == target[0] and not failed:
            failed.append(descriptor)
            raise OSError(errno.EIO, "injected output close result is unknown")

    # Actually close the one owned fixture FD first. Its reported failure must
    # remain UNKNOWN, even though this test knows the kernel closed it.
    monkeypatch.setattr(os, "close", reported_error)
    return failed


def started_record(request: WorkerRequest, sizes: tuple[int, int]) -> dict[str, object]:
    return {
        "op": "job_started",
        "generation": GENERATION,
        "worker_pid": PID,
        "worker_uid": None,
        "requested_uid": 1006,
        "control_max_bytes": CONTROL,
        "workload": "BACKTEST_JOB",
        "input_verification": "WORKER_PENDING",
        "job_sha256": request.job_sha256,
        "recipe_sha256": request.recipe_sha256,
        "input_sizes": list(sizes),
        "reply_fd_roles": ["WorkerOutputRead", "WorkerStderrRead"],
        "max_output_bytes": request.max_output_bytes,
        "max_stderr_bytes": STDERR,
        "deadline_utc_ns": request.deadline_utc_ns,
        "deadline_ns": request.deadline_mono_ns,
        "delivery_deadline_ns": request.delivery_deadline_mono_ns,
        "cleanup_deadline_ns": 3 * WAIT_NS,
    }


class ScriptedRoot:
    def __init__(
        self,
        path: Path,
        clock: ManualClock,
        request: WorkerRequest,
        *,
        started_change: dict[str, object] | None = None,
        proof_change: dict[str, object] | None = None,
    ) -> None:
        self.path, self.clock, self.request = path, clock, request
        self.started_change, self.proof_change = started_change or {}, proof_change or {}
        self.calls: list[str] = []
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(path))
        self.server.listen(1)
        self.server.setblocking(False)  # noqa: FBT003 -- Fixed nonblocking scripted endpoint.

    async def serve(self) -> None:
        control: channel._Control | None = None
        received: list[int] = []
        owned: list[int] = []
        try:
            connection, _ = await asyncio.get_running_loop().sock_accept(self.server)
            control = channel._Control(connection, self.clock, CONTROL)
            record, received = await control.receive(WAIT_NS)
            assert record == {
                "op": "open_job",
                "workload": "BACKTEST_JOB",
                "worker_request_json": self.request.canonical_bytes().decode("ascii"),
                "cleanup_deadline_ns": 3 * WAIT_NS,
            }
            assert len(received) == 2
            assert all(
                fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY for fd in received
            )
            sizes = os.fstat(received[0]).st_size, os.fstat(received[1]).st_size
            self.calls.append("open_job")
            out_read, out_write = os.pipe2(os.O_CLOEXEC)
            err_read, err_write = os.pipe2(os.O_CLOEXEC)
            owned.extend((out_write, err_write))
            readers = [out_read, err_read]
            try:
                await control.send_rights(
                    started_record(self.request, sizes) | self.started_change, readers, WAIT_NS
                )
            finally:
                channel._close_fds(readers)
            self.calls.append("job_started")
            message = diagnostic(self.request).canonical_bytes() + b"\n"
            assert os.write(out_write, message) == len(message)
            assert os.write(err_write, b"scripted worker diagnostic\n") > 0
            channel._close_fds(owned)
            record, extra = await control.receive(3 * WAIT_NS)
            try:
                assert extra == []
                assert record == {
                    "op": "retire",
                    "generation": GENERATION,
                    "worker_pid": PID,
                    "deadline_ns": 3 * WAIT_NS,
                }
            finally:
                channel._close_fds(extra)
            self.calls.append("retire")
            await control.send(
                {
                    "op": "retired",
                    "generation": GENERATION,
                    "worker_pid": PID,
                    "complete": True,
                    **self.proof_change,
                },
                3 * WAIT_NS,
            )
            self.calls.append("retired")
        finally:
            try:
                channel._close_fds(received)
            finally:
                try:
                    channel._close_fds(owned)
                finally:
                    if control is not None:
                        control.close()
                    self.server.close()


class LateScriptedRoot(ScriptedRoot):
    """Send the birth only after the real interrupted open requests EOF cleanup."""

    def __init__(
        self,
        path: Path,
        clock: ManualClock,
        request: WorkerRequest,
        *,
        include_birth: bool,
        proof_change: dict[str, object],
    ) -> None:
        super().__init__(path, clock, request, proof_change=proof_change)
        self.include_birth = include_birth
        self.admitted = asyncio.Event()
        self.writers: list[int] = []

    async def serve(self) -> None:
        control: channel._Control | None = None
        received: list[int] = []
        try:
            connection, _ = await asyncio.get_running_loop().sock_accept(self.server)
            control = channel._Control(connection, self.clock, CONTROL)
            value, received = await control.receive(WAIT_NS)
            assert value == {
                "op": "open_job",
                "workload": "BACKTEST_JOB",
                "worker_request_json": self.request.canonical_bytes().decode("ascii"),
                "cleanup_deadline_ns": 3 * WAIT_NS,
            }
            assert len(received) == 2
            self.calls.append("open_job")
            self.admitted.set()
            # This byte read observes the original owner's EOF request; frames/rights
            # still use the original _Control on both ends.
            assert await asyncio.get_running_loop().sock_recv(connection, 1) == b""
            self.calls.append("cleanup_eof")
            if self.include_birth:
                sizes = os.fstat(received[0]).st_size, os.fstat(received[1]).st_size
                out_read, out_write = os.pipe2(os.O_CLOEXEC)
                err_read, err_write = os.pipe2(os.O_CLOEXEC)
                self.writers.extend((out_write, err_write))
                readers = [out_read, err_read]
                try:
                    await control.send_rights(
                        started_record(self.request, sizes), readers, 3 * WAIT_NS
                    )
                finally:
                    channel._close_fds(readers)
                self.calls.append("job_started")
            await control.send(
                {
                    "op": "retired",
                    "generation": GENERATION,
                    "worker_pid": PID,
                    "complete": True,
                    **self.proof_change,
                },
                3 * WAIT_NS,
            )
            self.calls.append("retired")
        finally:
            try:
                channel._close_fds(received)
            finally:
                if control is not None:
                    control.close()
                self.server.close()


def fixture_request(inputs: RegisteredJobInputs, clock: ManualClock) -> WorkerRequest:
    # Reuse the existing registered input fixture; no job-selected request schema.
    original = request_for(inputs, clock)
    resources = ResourceAdmission.model_validate(
        original.resources.model_dump() | {"uid": 1006, "gid": 1006}
    )
    return WorkerRequest.model_validate(
        original.model_dump()
        | {
            "job_fd": 8,
            "recipe_fd": 9,
            "output_fd": 10,
            "resources": resources,
        }
    )


def assert_interrupted_disposal(owner: ModelChannelBacktestOwner, root: LateScriptedRoot) -> None:
    assert owner.channel.started is None  # Late birth never claims readiness/UID.
    if root.include_birth:
        assert owner.birth == ModelStarted(
            generation=GENERATION, worker_pid=PID, requested_uid=1006
        )
        assert owner.birth.worker_uid is None
    else:
        assert owner.birth is None
    assert owner._leases == []
    assert owner.channel._descriptors == []
    assert owner.channel._control is not None
    assert owner.channel._control.connection.fileno() == -1
    assert owner.channel._control.descriptors == []
    for descriptor in (owner.fileno(), owner._wake._writer):
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as closed:
            os.fstat(descriptor)
        assert closed.value.errno == errno.EBADF
    for writer in root.writers:
        with pytest.raises(BrokenPipeError):
            os.write(writer, b"x")  # No surviving copy of either received read FD.


def assert_interrupted_recovery(
    reopened: LabBacktestTransport, result: FailedBacktestRun, *, accepted: bool
) -> None:
    assert result.failure_durable
    assert result.before_durable
    assert result.before.admission_attempted
    assert result.after is not None
    assert result.after.cleanup_complete is accepted
    assert (result.retired is not None) is accepted
    if accepted:
        saved = reopened.recover(result.before.batch_id, result.failure.job.digest())
        assert saved is not None
        assert saved.recovered
        assert saved.failure == result.failure
        assert saved.retired == result.retired
    else:
        with pytest.raises(LabAdmissionHeldError) as held:
            reopened.recover(result.before.batch_id, result.failure.job.digest())
        assert held.value.status == "HELD"
        assert held.value.retired is None
        assert held.value.before == result.before


def assert_pipe_debt(owner: ModelChannelBacktestOwner) -> None:
    assert owner._pipe_disposal_unknown
    assert owner.channel.disposal_ready  # Physical owner cleanup is independently complete.
    assert owner.terminal is not None
    assert owner._closing is not None
    assert owner._closing.done()
    assert not owner.disposal_ready


def test_two_input_rights_are_sent_once_even_after_blocking_and_partial_frame(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "synthetic-input"
    path.write_bytes(b"synthetic public input")
    source = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    other = os.dup(source)
    real_sendmsg = socket.socket.sendmsg
    attempts: list[bool] = []
    active: socket.socket | None = None

    def partial(
        connection: socket.socket,
        buffers: Sequence[bytes],
        ancillary: Sequence[tuple[int, int, array.array[int]]],
    ) -> int:
        if connection is active:
            attempts.append(bool(ancillary))
            if len(attempts) == 1:
                raise BlockingIOError
            return real_sendmsg(connection, [buffers[0][:5]], ancillary)
        return real_sendmsg(connection, buffers, ancillary)

    monkeypatch.setattr(socket.socket, "sendmsg", partial)

    async def scenario() -> None:
        nonlocal active
        left, right = socket.socketpair()
        left.setblocking(False)  # noqa: FBT003 -- Fixed nonblocking scripted endpoint.
        right.setblocking(False)  # noqa: FBT003 -- Fixed nonblocking scripted endpoint.
        active = left
        clock = ManualClock(0)
        sender, receiver = (
            channel._Control(left, clock, CONTROL),
            channel._Control(right, clock, CONTROL),
        )
        received: list[int] = []
        try:
            sent = asyncio.create_task(
                sender.send_rights({"op": "synthetic-fd-check"}, (source, other), WAIT_NS)
            )
            record, received = await receiver.receive(WAIT_NS)
            await sent
            assert record == {"op": "synthetic-fd-check"}
            assert len(received) == 2
            assert attempts == [True, True]
            assert all(not os.get_inheritable(fd) for fd in received)
            assert all(os.fstat(fd).st_ino == os.fstat(source).st_ino for fd in received)
        finally:
            channel._close_fds(received)
            sender.close()
            receiver.close()

    try:
        run(scenario())
    finally:
        os.close(other)
        os.close(source)


def test_original_channel_adapter_reaches_existing_durable_failure_and_actual_pipe_eof(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(channel, "_root_peer", lambda _connection, _path: None)

    async def scenario() -> None:
        spool, evidence = transport_storage(tmp_path)
        batch, clock = registered(), ManualClock(0)
        with immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe:
            with open_registered_inputs(
                spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
            ) as inputs:
                request = fixture_request(inputs, clock)
            root = ScriptedRoot(tmp_path / "model.sock", clock, request)
            serving = asyncio.create_task(root.serve())
            owner = ModelChannelBacktestOwner(
                root.path,
                clock,
                asyncio.get_running_loop(),
                request=request,
                budget=ChannelBudget(CONTROL, STDERR, 3 * WAIT_NS),
            )
            with CancellationSignal() as cancellation:
                transport = LabBacktestTransport(
                    spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION
                )
                work = asyncio.create_task(
                    asyncio.to_thread(
                        transport.run,
                        batch.batch_id,
                        batch.jobs[0].digest(),
                        recipe,
                        BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
                        cancellation,
                    )
                )
                try:
                    result = await work
                    await serving
                finally:
                    cancellation.cancel()
                    serving.cancel()
                    await asyncio.gather(serving, return_exceptions=True)
                    if not work.done():
                        await asyncio.wait_for(asyncio.shield(work), WAIT)
            assert (
                result.failure.outcome == "FAILED"
            )  # Diagnostic INCOMPLETE never becomes TrialDelivery.
            assert result.before_durable
            assert result.failure_durable
            assert isinstance(result.before.opened, ModelStarted)
            assert result.before.opened.worker_uid is None
            assert result.before.opened.requested_uid == 1006
            assert result.capture.output_bound
            assert all(eof for _, eof in result.capture.stream_eof)
            assert result.retired is not None
            assert result.after is not None
            assert result.after.cleanup_complete
            assert owner.disposal_ready
            assert root.calls == ["open_job", "job_started", "retire", "retired"]
            assert spool.failures(batch.batch_id) == (result.failure,)

    run(scenario())


def test_local_close_failure_cannot_be_cleared_by_root_proof_or_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(channel, "_root_peer", lambda _connection, _path: None)
    target: list[int] = []
    failed = fail_output_close(monkeypatch, target)

    def no_delivery(_identity: ModelStarted, consumer: WorkerPipeConsumer) -> NoReturn:
        target.append(consumer._fds["stdout"])
        raise MemoryError("injected delivery materialization failure after actual pipe allocation")

    monkeypatch.setattr(core_channel, "OpenedBacktest", no_delivery)

    async def scenario() -> None:
        spool, evidence = transport_storage(tmp_path)
        batch, clock = registered(), ManualClock(0)
        with immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe:
            with open_registered_inputs(
                spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
            ) as inputs:
                request = fixture_request(inputs, clock)
            root = ScriptedRoot(tmp_path / "model.sock", clock, request)
            serving = asyncio.create_task(root.serve())
            owner = ModelChannelBacktestOwner(
                root.path,
                clock,
                asyncio.get_running_loop(),
                request=request,
                budget=ChannelBudget(CONTROL, STDERR, 3 * WAIT_NS),
            )
            assert owner.channel.request is request
            with CancellationSignal() as cancellation:
                transport = LabBacktestTransport(
                    spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION
                )
                work = asyncio.create_task(
                    asyncio.to_thread(
                        transport.run,
                        batch.batch_id,
                        batch.jobs[0].digest(),
                        recipe,
                        BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
                        cancellation,
                    )
                )
                try:
                    with pytest.raises(LabBacktestRunError) as interrupted:
                        await work
                    await serving
                    result = interrupted.value.run
                    assert result is not None
                    assert failed == target
                    assert_pipe_debt(owner)
                    # The genuine same-channel ACK survives the independent local debt.
                    assert result.retired == owner.terminal
                    assert result.after is not None
                    assert not result.after.cleanup_complete
                    with pytest.raises(BacktestOwnerCloseError) as repeated:
                        await asyncio.to_thread(owner.close)
                    assert not repeated.value.local_disposed
                    assert repeated.value.retired == result.retired
                    assert_pipe_debt(owner)
                    reopened = LabBacktestTransport(
                        spool,
                        FileLabDiagnostics(evidence.directory, max_bytes=ALLOCATION),
                        owner,
                        clock,
                        max_recipe_bytes=ALLOCATION,
                    )
                    with pytest.raises(LabAdmissionHeldError) as held:
                        reopened.recover(batch.batch_id, batch.jobs[0].digest())
                    assert held.value.retired == result.retired
                    assert held.value.cleanup == result.after
                    assert root.calls == ["open_job", "job_started", "retire", "retired"]
                finally:
                    cancellation.cancel()
                    serving.cancel()
                    await asyncio.gather(serving, return_exceptions=True)
                    if not work.done():
                        await asyncio.wait_for(asyncio.shield(work), WAIT)

    run(scenario())


def test_undelivered_consumer_close_failure_remains_unknown_on_later_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(channel, "_root_peer", lambda _connection, _path: None)
    target: list[int] = []
    failed = fail_output_close(monkeypatch, target)

    async def scenario() -> None:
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
            request = fixture_request(inputs, clock)
            root = ScriptedRoot(tmp_path / "model.sock", clock, request)
            serving = asyncio.create_task(root.serve())
            owner = ModelChannelBacktestOwner(
                root.path,
                clock,
                asyncio.get_running_loop(),
                request=request,
                budget=ChannelBudget(CONTROL, STDERR, 3 * WAIT_NS),
            )
            try:
                try:
                    for descriptor in (inputs.job_fd, inputs.recipe.descriptor):
                        owner._leases.append(os.dup(descriptor))
                except BaseException:
                    channel._close_fds(owner._leases)
                    raise
                # The actual async admission has completed, but no blocking Core
                # caller has received/marked delivery of this allocated consumer.
                opening = asyncio.create_task(owner._open_owned())
                opened = await opening
                assert not owner._delivered
                target.append(opened.consumer._fds["stdout"])
                with pytest.raises(BaseExceptionGroup, match="undelivered pipes cleanup failed"):
                    await owner._close_owned()
                await serving
                assert failed == target
                assert owner.terminal is not None
                with pytest.raises(BacktestOwnerCloseError) as repeated:
                    await asyncio.to_thread(owner.close)
                assert not repeated.value.local_disposed
                assert repeated.value.retired == owner.terminal
                assert_pipe_debt(owner)
            finally:
                serving.cancel()
                await asyncio.gather(serving, return_exceptions=True)
                # The earlier actual local failure remains retained above.
                with suppress(BacktestOwnerCloseError):
                    await asyncio.to_thread(owner.close)

    run(scenario())


@pytest.mark.parametrize(
    "change", [{"worker_uid": 1006}, {"input_verification": "READY"}, {"max_output_bytes": 1}]
)
def test_birth_cannot_be_upgraded_to_uid_or_readiness_or_changed_bounds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: dict[str, object],
) -> None:
    monkeypatch.setattr(channel, "_root_peer", lambda _connection, _path: None)

    async def scenario() -> None:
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
            request = fixture_request(inputs, clock)
            root = ScriptedRoot(tmp_path / "model.sock", clock, request, started_change=change)
            serving = asyncio.create_task(root.serve())
            owner = channel.BacktestChannelOwner(
                root.path,
                clock,
                request=request,
                cleanup_deadline_ns=3 * WAIT_NS,
                control_max_bytes=CONTROL,
                max_stderr_bytes=STDERR,
            )
            try:
                with pytest.raises(channel.ModelChannelError, match="Root"):
                    await owner.open((inputs.job_fd, inputs.recipe.descriptor))
                await serving
                assert owner.started is None
                assert owner.birth is not None
                assert owner.birth.worker_pid == PID
                assert owner.terminal == channel.ProcessRetired(GENERATION, PID)
                assert owner.disposal_ready
            finally:
                serving.cancel()
                await asyncio.gather(serving, return_exceptions=True)

    run(scenario())


@pytest.mark.parametrize(
    ("include_birth", "proof_change", "accepted"),
    [
        (True, {}, True),
        (True, {"generation": GENERATION + 1}, False),
        (True, {"worker_pid": PID + 1}, False),
        (True, {"worker_pid": None}, False),
        (False, {"worker_pid": None}, True),
        (False, {}, False),
    ],
    ids=("matching", "other-generation", "other-pid", "lost-pid", "no-child", "no-birth"),
)
def test_interrupted_open_retains_late_birth_and_only_its_actual_terminal_proof(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    include_birth: bool,
    proof_change: dict[str, object],
    accepted: bool,
) -> None:
    monkeypatch.setattr(channel, "_root_peer", lambda _connection, _path: None)

    async def scenario() -> None:
        spool, evidence = transport_storage(tmp_path)
        batch, clock = registered(), ManualClock(0)
        with immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe:
            with open_registered_inputs(
                spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
            ) as inputs:
                request = fixture_request(inputs, clock)
            root = LateScriptedRoot(
                tmp_path / "model.sock",
                clock,
                request,
                include_birth=include_birth,
                proof_change=proof_change,
            )
            serving = asyncio.create_task(root.serve())
            owner = ModelChannelBacktestOwner(
                root.path,
                clock,
                asyncio.get_running_loop(),
                request=request,
                budget=ChannelBudget(CONTROL, STDERR, 3 * WAIT_NS),
            )
            with CancellationSignal() as cancellation:
                transport = LabBacktestTransport(
                    spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION
                )
                work = asyncio.create_task(
                    asyncio.to_thread(
                        transport.run,
                        batch.batch_id,
                        batch.jobs[0].digest(),
                        recipe,
                        BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
                        cancellation,
                    )
                )
                try:
                    await root.admitted.wait()
                    assert owner._open_task is not None
                    owner._open_task.cancel()  # Actual admission interrupted before any start read.
                    with pytest.raises(LabBacktestRunError) as failed:
                        await work
                    await serving
                    result = failed.value.run
                    assert result is not None
                    assert_interrupted_disposal(owner, root)
                    assert (owner.terminal is not None) is accepted
                    reopened = LabBacktestTransport(
                        spool,
                        FileLabDiagnostics(evidence.directory, max_bytes=ALLOCATION),
                        owner,
                        clock,
                        max_recipe_bytes=ALLOCATION,
                    )
                    assert_interrupted_recovery(reopened, result, accepted=accepted)
                    if not accepted:
                        with pytest.raises(LabAdmissionHeldError):
                            reopened.run(
                                batch.batch_id,
                                batch.jobs[0].digest(),
                                recipe,
                                BacktestDeadlines(4 * WAIT_NS, 5 * WAIT_NS, 6 * WAIT_NS),
                                cancellation,
                            )
                    assert root.calls == [
                        "open_job",
                        "cleanup_eof",
                        *(["job_started"] if include_birth else []),
                        "retired",
                    ]
                finally:
                    cancellation.cancel()
                    if owner._open_task is not None and not owner._open_task.done():
                        owner._open_task.cancel()
                    serving.cancel()
                    await asyncio.gather(serving, return_exceptions=True)
                    if not work.done():
                        await asyncio.wait_for(asyncio.shield(work), WAIT)
                    channel._close_fds(root.writers)

    run(scenario())


def test_fin_opened_constructor_and_original_retirement_wire_remain_unchanged() -> None:
    async def scenario() -> None:
        left, right = socket.socketpair()
        left.setblocking(False)  # noqa: FBT003 -- Fixed nonblocking scripted endpoint.
        right.setblocking(False)  # noqa: FBT003 -- Fixed nonblocking scripted endpoint.
        clock = ManualClock(0)
        control, peer = (
            channel._Control(left, clock, CONTROL),
            channel._Control(right, clock, CONTROL),
        )
        model = SentimentModel(
            model_id="synthetic/finbert",
            revision="1" * 40,
            artifact_sha256="2" * 64,
            tokenizer_sha256="3" * 64,
            labels=(SentimentLabel.POSITIVE, SentimentLabel.NEGATIVE, SentimentLabel.NEUTRAL),
            language="en",
            max_positions=512,
        )
        opened = channel._Opened(GENERATION, 1006, PID, model, "4" * 64, 1024, 1024, 2)
        session = channel._Session(control, opened, 3 * WAIT_NS)

        async def script() -> None:
            value, descriptors = await peer.receive(3 * WAIT_NS)
            assert descriptors == []
            assert value == {
                "op": "retire",
                "generation": GENERATION,
                "worker_pid": PID,
                "deadline_ns": 3 * WAIT_NS,
            }
            await peer.send(
                {"op": "retired", "generation": GENERATION, "worker_pid": PID, "complete": True},
                3 * WAIT_NS,
            )

        serving = asyncio.create_task(script())
        try:
            await session.close(3 * WAIT_NS)
            await serving
            assert session.opened is opened
            assert session.retired
            assert session.disposal_ready
        finally:
            peer.close()

    run(scenario())
