"""Actual Unix/FIFO Core ownership with a scripted model resource owner.

This is not Root authentication, OS reaping or inference qualification. The
positive fixture admits only its real peer; production Root refusal is separate.
"""

import array
import asyncio
import os
import socket
from collections.abc import Awaitable, Callable
from contextlib import suppress
from decimal import Decimal
from pathlib import Path
from typing import Literal, NoReturn

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.intel.chronos_cycle import (
    ChronosCycle,
    ChronosCycleBudget,
    ChronosSeries,
    RetainedChronosCycle,
)
from trader.sys.service import model_channel as subject
from trader.sys.service.model_channel import ChronosChannelOwner, ModelChannelError
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.chronos_forecast import (
    ChronosForecast,
    ChronosObservation,
    ChronosRequest,
    ChronosWorkerReady,
    ForecastOutcome,
    ForecastStatus,
)
from trader_domain.clock import Clock, ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.venues import InstrumentKey

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
DEADLINE = 2 * FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
CLEANUP = 3 * FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
CONTROL = 16_384
FRAME = 32_768
MINUTE_MS = 60_000
AS_OF = 3 * MINUTE_MS - 1
CUTOFF = (3 * MINUTE_MS + 1) * 1_000_000
KEY = InstrumentKey(ContractVenue.USD_M, "ALTUSDT")


def run(scenario: Awaitable[None]) -> None:
    async def bounded() -> None:
        await asyncio.wait_for(scenario, WAIT_S)

    asyncio.run(bounded())


def observation(index: int) -> ChronosObservation:
    price = Decimal(100 + index)
    return ChronosObservation(
        bar=Candle(
            symbol=KEY.symbol,
            timeframe=Timeframe.M1,
            kind=CandleKind.TRADE,
            source=CandleSource.STREAM,
            open_time_ms=index * MINUTE_MS,
            close_time_ms=(index + 1) * MINUTE_MS - 1,
            open=price,
            high=price,
            low=price,
            close=price,
            volume=Decimal(1),
            quote_volume=price,
            trades=1,
            taker_buy_volume=Decimal(0),
            taker_buy_quote_volume=Decimal(0),
            closed=True,
        ),
        received_at_utc_ns=((index + 1) * MINUTE_MS + 1) * 1_000_000,
    )


async def line(connection: socket.socket) -> object | None:
    data = bytearray()
    while len(data) <= CONTROL:
        part = await asyncio.get_running_loop().sock_recv(connection, 1)
        if not part:
            return None
        if part == b"\n":
            return loads_strict(bytes(data))
        data.extend(part)
    raise AssertionError("fixture exceeded its explicit control frame")


def header() -> dict[str, object]:
    return {
        "op": "opened",
        "workload": "CHRONOS_BOLT",
        "generation": 7,
        "worker_uid": os.getuid(),
        "worker_pid": os.getpid(),
        "model_id": "amazon/chronos-bolt-small",
        "model_revision": "772f3d25d38aec6d914c8949dab4462e2d46f5d8",
        "runtime_sha256": "a" * 64,
        "max_request_bytes": FRAME,
        "max_response_bytes": FRAME,
        "retained_results": 2,
        "control_max_bytes": CONTROL,
    }


class RootScript:
    def __init__(
        self, path: Path, clock: ManualClock, *, mode: Literal["ready", "late", "expire"] = "ready"
    ) -> None:
        self.path, self.clock, self.mode = path, clock, mode
        self.open_record: object | None = None
        self.request: ChronosRequest | None = None
        self.retire_record: object | None = None
        self.handles: list[int] = []
        self.retired = self.closed_without_retire = False
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(path))
        self.server.listen(1)
        self.server.setblocking(False)  # noqa: FBT003 -- Fixed fixture POSIX nonblocking mode.
        self.worker_task: asyncio.Task[None] | None = None
        self.on_response: Callable[[], None] | None = None

    def close_handle(self, descriptor: int) -> None:
        if descriptor in self.handles:
            self.handles.remove(descriptor)
            os.close(descriptor)

    async def worker(self, incoming: int, outgoing: int) -> None:
        self.handles.remove(incoming)
        self.handles.remove(outgoing)
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader(limit=FRAME)
        pipe = os.fdopen(incoming, "rb", buffering=0)
        transport, _protocol = await loop.connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), pipe
        )
        ready = ChronosWorkerReady(
            model_id="amazon/chronos-bolt-small",
            model_revision="772f3d25d38aec6d914c8949dab4462e2d46f5d8",
            runtime_sha256="a" * 64,
            worker_uid=os.getuid(),
            worker_pid=os.getpid(),
            max_request_bytes=FRAME,
            max_response_bytes=FRAME,
        )
        try:
            os.write(outgoing, canonical_bytes(ready.to_record()) + b"\n")
            while raw := await reader.readline():
                request = ChronosRequest.from_record(loads_strict(raw.removesuffix(b"\n")))
                self.request = request
                if self.mode != "ready":
                    moment = DEADLINE if self.mode == "late" else CLEANUP
                    self.clock.advance_ns(moment - self.clock.monotonic_ns())
                forecast = ChronosForecast(
                    request=request,
                    runtime_sha256="a" * 64,
                    move_quantiles=tuple((Decimal(0),) * request.horizon for _ in range(9)),
                )
                outcome = ForecastOutcome(
                    status=ForecastStatus.READY if self.mode == "ready" else ForecastStatus.LATE,
                    request=request,
                    forecast=forecast,
                    observed_monotonic_ns=self.clock.monotonic_ns(),
                )
                payload = canonical_bytes(outcome.to_record()) + b"\n"
                if self.on_response is not None:
                    self.on_response()
                assert os.write(outgoing, payload) == len(payload)
        finally:
            transport.close()
            os.close(outgoing)

    async def serve(self) -> None:
        connection, _address = await asyncio.get_running_loop().sock_accept(self.server)
        connection.setblocking(False)  # noqa: FBT003 -- Fixed fixture POSIX nonblocking mode.
        try:
            self.open_record = await line(connection)
            assert self.open_record == {
                "op": "open",
                "workload": "CHRONOS_BOLT",
                "deadline_ns": DEADLINE,
                "cleanup_deadline_ns": CLEANUP,
            }
            incoming, core_write = os.pipe2(os.O_CLOEXEC)
            core_read, outgoing = os.pipe2(os.O_CLOEXEC)
            self.handles.extend((incoming, core_write, core_read, outgoing))
            self.worker_task = asyncio.create_task(self.worker(incoming, outgoing))
            payload = canonical_bytes(header()) + b"\n"
            sent = connection.sendmsg(
                [payload],
                [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", (core_read, core_write)))],
            )
            if sent < len(payload):
                await asyncio.get_running_loop().sock_sendall(connection, payload[sent:])
            self.close_handle(core_read)
            self.close_handle(core_write)
            self.retire_record = await line(connection)
            if self.retire_record is None:
                self.closed_without_retire = True
                return
            assert self.retire_record == {
                "op": "retire",
                "generation": 7,
                "worker_pid": os.getpid(),
                "deadline_ns": CLEANUP,
            }
            self.worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await self.worker_task
            await asyncio.get_running_loop().sock_sendall(
                connection,
                canonical_bytes(
                    {
                        "op": "retired",
                        "generation": 7,
                        "worker_pid": os.getpid(),
                        "complete": True,
                    }
                )
                + b"\n",
            )
            self.retired = True
        finally:
            if self.worker_task is not None and not self.worker_task.done():
                self.worker_task.cancel()
                with suppress(asyncio.CancelledError):
                    await self.worker_task
            for descriptor in tuple(self.handles):
                self.close_handle(descriptor)
            connection.close()
            self.server.close()


class Source:
    def __init__(self) -> None:
        self.rows = tuple(observation(index) for index in range(3))
        self.calls: list[tuple[ChronosSeries, int, int, int, int]] = []
        self.on_read: Callable[[], None] | None = None
        self.block: asyncio.Event | None = None
        self.entered = asyncio.Event()

    async def observations(
        self,
        series: ChronosSeries,
        *,
        as_of_exch_ms: int,
        cutoff_utc_ns: int,
        deadline_ns: int,
        max_observations: int,
    ) -> tuple[ChronosObservation, ...]:
        self.calls.append((series, as_of_exch_ms, cutoff_utc_ns, deadline_ns, max_observations))
        if self.on_read is not None:
            self.on_read()
        if self.block is not None:
            self.entered.set()
            await self.block.wait()
        return self.rows


def series() -> ChronosSeries:
    return ChronosSeries(
        key=KEY,
        family=ContractFamily.CRYPTO_PERPETUAL,
        timeframe=Timeframe.M1,
        context_length=3,
        horizon=2,
    )


def admit_fixture_peer(connection: socket.socket, path: Path) -> None:
    assert path.is_socket()
    pid, uid, _gid = subject._CONTROL_PEER.unpack(
        connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, subject._CONTROL_PEER.size)
    )
    assert (pid, uid) == (os.getpid(), os.getuid())


def owner(
    path: Path,
    clock: ManualClock,
    source: Source | None,
    retain: Callable[[RetainedChronosCycle], Awaitable[None]],
) -> ChronosChannelOwner:
    return ChronosChannelOwner(
        path,
        clock,
        source=source,
        budget=ChronosCycleBudget(max_series=2, max_source_observations=3, retained_cycles=2),
        control_max_bytes=CONTROL,
        worker_uid=os.getuid(),
        retain=retain,
    )


async def process(consumer: ChronosChannelOwner) -> RetainedChronosCycle:
    return await consumer.process(
        (series(),),
        cycle_ref="numeric-core-cycle",
        as_of_exch_ms=AS_OF,
        cutoff_utc_ns=CUTOFF,
        deadline_ns=DEADLINE,
        cleanup_deadline_ns=CLEANUP,
    )


@pytest.mark.parametrize("mode", ["ready", "late"])
def test_actual_root_fd_borrow_settles_same_session_before_retention_and_ack(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: Literal["ready", "late"]
) -> None:
    async def scenario() -> None:
        clock, source = ManualClock(CUTOFF), Source()
        root = RootScript(tmp_path / "model.sock", clock, mode=mode)
        retained: list[RetainedChronosCycle] = []
        consumer: ChronosChannelOwner

        async def retain(record: RetainedChronosCycle) -> None:
            session = consumer._session
            assert session is not None
            assert session.client is not None
            assert session.retired
            assert session.disposal_ready
            assert session.control.connection.fileno() == -1
            assert session._read_closed is not None
            assert session._read_closed.done()
            assert session.client.local_closed
            assert record.requests[0].input_sha256 in session.client.retained_request_refs
            retained.append(record)

        consumer = owner(root.path, clock, source, retain)
        task = asyncio.create_task(root.serve())
        try:
            record = await process(consumer)
            await task
            assert len(record.completed) == 1
            assert record.requests[0].context == source.rows
            assert root.request == record.requests[0]
            assert retained == [record]
            assert len(record.current) == (1 if mode == "ready" else 0)
            assert not consumer.retention_pending
            assert consumer.disposal_ready
            assert consumer._session is not None
            assert consumer._session.client is not None
            assert not consumer._session.client.retained_request_refs
            assert source.calls == [(series(), AS_OF, CUTOFF, DEADLINE, 3)]
            consumer.acknowledge(record.cycle_ref)
            assert consumer.retained(record.cycle_ref) is None
            await consumer.close(deadline_ns=CLEANUP)
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    monkeypatch.setattr(subject, "_root_peer", admit_fixture_peer)
    run(scenario())


def test_failed_mandatory_retention_keeps_completed_data_without_transport_ack(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock, source = ManualClock(CUTOFF), Source()
        root = RootScript(tmp_path / "model.sock", clock)
        kept: list[RetainedChronosCycle] = []

        async def retain(record: RetainedChronosCycle) -> None:
            kept.append(record)
            raise OSError("scripted persistence unavailable")

        consumer = owner(root.path, clock, source, retain)
        task = asyncio.create_task(root.serve())
        try:
            with pytest.raises(OSError, match="persistence unavailable"):
                await process(consumer)
            await task
            record = consumer.retained("numeric-core-cycle")
            assert record is not None
            assert len(record.completed) == 1
            assert kept == [record]
            assert consumer.retention_pending
            assert not consumer.disposal_ready
            assert consumer._session is not None
            assert consumer._session.disposal_ready
            assert consumer._session.client is not None
            assert record.requests[0].input_sha256 in consumer._session.client.retained_request_refs
            with pytest.raises(RuntimeError, match="retention"):
                consumer.acknowledge(record.cycle_ref)
            with pytest.raises(ModelChannelError, match="disposal"):
                await consumer.close(deadline_ns=CLEANUP)
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    monkeypatch.setattr(subject, "_root_peer", admit_fixture_peer)
    run(scenario())


def test_expired_cleanup_still_retains_actual_data_and_finishes_local_handles_without_ack(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock, source = ManualClock(CUTOFF), Source()
        root = RootScript(tmp_path / "model.sock", clock, mode="expire")
        kept: list[RetainedChronosCycle] = []

        async def retain(record: RetainedChronosCycle) -> None:
            kept.append(record)

        consumer = owner(root.path, clock, source, retain)
        task = asyncio.create_task(root.serve())
        try:
            with pytest.raises((TimeoutError, BaseExceptionGroup)):
                await process(consumer)
            cleanup = consumer._cleanup
            assert cleanup is not None
            with suppress(BaseExceptionGroup, TimeoutError):
                await asyncio.wait_for(asyncio.shield(cleanup), WAIT_S)
            await task
            record = consumer.retained("numeric-core-cycle")
            assert record is not None
            assert len(record.completed) == 1
            assert record.error is not None or record.cleanup_error is not None
            assert kept == []
            assert consumer.retention_pending
            assert not consumer.disposal_ready
            assert root.closed_without_retire
            assert not root.retired
            assert consumer._session is not None
            assert consumer._session.control.connection.fileno() == -1
            assert consumer._session.client is not None
            assert record.requests[0].input_sha256 in consumer._session.client.retained_request_refs
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    monkeypatch.setattr(subject, "_root_peer", admit_fixture_peer)
    run(scenario())


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("workload", "FINBERT"),
        ("model_revision", "other-revision"),
        ("worker_uid", 1),
        ("control_max_bytes", CONTROL - 1),
        ("extra", True),
    ],
)
def test_numeric_header_is_closed_and_bound_to_original_root_profile(
    field: str, value: object
) -> None:
    record = header()
    record[field] = value
    with pytest.raises(ModelChannelError):
        subject._chronos_opened(record, CONTROL, os.getuid())


def test_original_root_identity_refuses_the_unprivileged_fixture_endpoint(tmp_path: Path) -> None:
    assert os.getuid() != 0
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    path = tmp_path / "unprivileged.sock"
    try:
        server.bind(str(path))
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            with pytest.raises(ModelChannelError, match="Root-owned"):
                subject._root_peer(client, path)
        finally:
            client.close()
    finally:
        server.close()


def test_root_proof_cannot_clear_actual_read_transport_close_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock, source = ManualClock(CUTOFF), Source()
        root = RootScript(tmp_path / "model.sock", clock)
        kept: list[RetainedChronosCycle] = []
        consumer: ChronosChannelOwner

        async def retain(record: RetainedChronosCycle) -> None:
            kept.append(record)

        def fail_actual_close() -> None:
            session = consumer._session
            assert session is not None
            transport = session.read_transport
            assert transport is not None
            original_close = transport.close

            def close_then_fail() -> None:
                original_close()
                raise OSError("scripted independent read close failure")

            monkeypatch.setattr(transport, "close", close_then_fail)

        consumer = owner(root.path, clock, source, retain)
        source.on_read = fail_actual_close
        task = asyncio.create_task(root.serve())
        try:
            with pytest.raises((OSError, BaseExceptionGroup)):
                await process(consumer)
            await task
            assert root.retired
            session = consumer._session
            assert session is not None
            assert session.retired
            assert not session.disposal_ready
            assert not consumer.disposal_ready
            record = consumer.retained("numeric-core-cycle")
            assert record is not None
            assert len(record.completed) == 1
            assert record.cleanup_error is not None
            assert kept == [record]
            assert session.client is not None
            assert record.requests[0].input_sha256 in session.client.retained_request_refs
            with pytest.raises(ModelChannelError, match="disposal"):
                await consumer.close(deadline_ns=CLEANUP)
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    monkeypatch.setattr(subject, "_root_peer", admit_fixture_peer)
    run(scenario())


def test_failed_client_construction_closes_actual_writer_before_session_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock = ManualClock(CUTOFF)
        root = RootScript(tmp_path / "model.sock", clock)
        task = asyncio.create_task(root.serve())
        control = await subject._Control.connect(root.path, clock, CONTROL, DEADLINE)
        session: subject._ChronosSession | None = None
        descriptors: list[int] = []

        def exhausted(_reader: asyncio.StreamReader, _writer: asyncio.StreamWriter) -> NoReturn:
            raise MemoryError("scripted client allocation failure")

        try:
            await control.send(
                {
                    "op": "open",
                    "workload": "CHRONOS_BOLT",
                    "deadline_ns": DEADLINE,
                    "cleanup_deadline_ns": CLEANUP,
                },
                DEADLINE,
            )
            value, descriptors = await control.receive(DEADLINE)
            opened = subject._chronos_opened(value, CONTROL, os.getuid())
            session = subject._ChronosSession(control, opened, CLEANUP)
            with pytest.raises(MemoryError, match="allocation failure"):
                await session.attach_client(
                    descriptors, max_response_bytes=FRAME, make_client=exhausted
                )
            assert descriptors == []
            assert session.client is None
            assert session._unattached_writer is None
            await session.close(CLEANUP)
            await task
            assert session.disposal_ready
            assert root.request is None
            assert root.retired
        finally:
            for descriptor in descriptors:
                os.close(descriptor)
            if session is None:
                control.close()
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    monkeypatch.setattr(subject, "_root_peer", admit_fixture_peer)
    run(scenario())


def test_cancellation_keeps_the_completed_pipe_response_and_same_session_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock, source = ManualClock(CUTOFF), Source()
        root = RootScript(tmp_path / "model.sock", clock)
        kept: list[RetainedChronosCycle] = []
        consumer: ChronosChannelOwner

        async def retain(record: RetainedChronosCycle) -> None:
            assert consumer._session is not None
            assert consumer._session.disposal_ready
            assert consumer._session.client is not None
            assert record.requests[0].input_sha256 in consumer._session.client.retained_request_refs
            kept.append(record)

        consumer = owner(root.path, clock, source, retain)
        root_task = asyncio.create_task(root.serve())
        operation = asyncio.create_task(process(consumer))

        # The owned fixture writes the complete response in this same quantum;
        # the actual response task must survive cancellation of its caller.
        def cancel_waiter() -> None:
            operation.cancel()
            asyncio.get_running_loop().call_soon(operation.cancel)

        root.on_response = cancel_waiter
        try:
            with pytest.raises(asyncio.CancelledError):
                await operation
            await root_task
            record = consumer.retained("numeric-core-cycle")
            assert record is not None
            assert len(record.completed) == 1
            assert record.requests[0] == root.request
            assert isinstance(record.error, asyncio.CancelledError)
            assert kept == [record]
            assert consumer.disposal_ready
            assert not consumer.retention_pending
            assert consumer._session is not None
            assert consumer._session.client is not None
            assert not consumer._session.client.retained_request_refs
            assert root.retired
            assert len(source.calls) == 1
            await consumer.close(deadline_ns=CLEANUP)
        finally:
            if not root_task.done():
                root_task.cancel()
                await asyncio.gather(root_task, return_exceptions=True)

    monkeypatch.setattr(subject, "_root_peer", admit_fixture_peer)
    run(scenario())


def test_none_finish_during_actual_source_collection_does_not_release_the_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock, source = ManualClock(CUTOFF), Source()
        source.block = asyncio.Event()
        root = RootScript(tmp_path / "model.sock", clock)
        kept: list[RetainedChronosCycle] = []

        async def retain(record: RetainedChronosCycle) -> None:
            kept.append(record)

        consumer = owner(root.path, clock, source, retain)
        root_task = asyncio.create_task(root.serve())
        operation = asyncio.create_task(process(consumer))
        try:
            await source.entered.wait()
            assert await consumer._cycle.quiesce() is None
            assert consumer._process_task is not None
            assert not consumer._process_task.done()
            active_disposal = consumer.disposal_ready
            assert not active_disposal
            assert root.request is None
            source.block.set()
            record = await operation
            await root_task
            assert kept == [record]
            assert len(record.completed) == 1
            assert consumer.disposal_ready
            await consumer.close(deadline_ns=CLEANUP)
        finally:
            source.block.set()
            if not operation.done():
                operation.cancel()
                await asyncio.gather(operation, return_exceptions=True)
            if not root_task.done():
                root_task.cancel()
                await asyncio.gather(root_task, return_exceptions=True)

    monkeypatch.setattr(subject, "_root_peer", admit_fixture_peer)
    run(scenario())


def test_public_quiesce_observes_the_same_finish_after_waiter_cancellation() -> None:
    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()
        kept: list[RetainedChronosCycle] = []

        async def retain(record: RetainedChronosCycle) -> None:
            entered.set()
            await release.wait()
            kept.append(record)

        cycle = ChronosCycle(
            None,
            None,
            ManualClock(CUTOFF),
            budget=ChronosCycleBudget(max_series=2, max_source_observations=3, retained_cycles=2),
            retain=retain,
        )
        assert await cycle.quiesce() is None
        operation = asyncio.create_task(
            cycle.process(
                (series(),),
                cycle_ref="original-finish",
                as_of_exch_ms=AS_OF,
                cutoff_utc_ns=CUTOFF,
                deadline_ns=DEADLINE,
                cleanup_deadline_ns=CLEANUP,
            )
        )
        waiter: asyncio.Task[RetainedChronosCycle | None] | None = None
        try:
            await entered.wait()
            operation.cancel()
            with pytest.raises(asyncio.CancelledError):
                await operation
            observing = asyncio.Event()

            async def observe() -> RetainedChronosCycle | None:
                observing.set()
                return await cycle.quiesce()

            waiter = asyncio.create_task(observe())
            await observing.wait()
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiter
            assert kept == []
            release.set()
            actual = await cycle.quiesce()
            assert actual is not None
            assert actual is cycle.retained("original-finish")
            assert kept == [actual]
            assert actual.connected is False
            cycle.acknowledge("original-finish")
            assert cycle.retained("original-finish") is None
        finally:
            release.set()
            if not operation.done():
                operation.cancel()
                await asyncio.gather(operation, return_exceptions=True)
            if waiter is not None and not waiter.done():
                waiter.cancel()
                await asyncio.gather(waiter, return_exceptions=True)

    run(scenario())


def test_public_quiesce_preserves_the_original_finish_failure() -> None:
    async def scenario() -> None:
        original = OSError("scripted original finish failure")

        async def retain(_record: RetainedChronosCycle) -> None:
            raise original

        cycle = ChronosCycle(
            None,
            None,
            ManualClock(CUTOFF),
            budget=ChronosCycleBudget(max_series=2, max_source_observations=3, retained_cycles=2),
            retain=retain,
        )
        with pytest.raises(OSError, match="original finish failure") as first:
            await cycle.process(
                (series(),),
                cycle_ref="failed-finish",
                as_of_exch_ms=AS_OF,
                cutoff_utc_ns=CUTOFF,
                deadline_ns=DEADLINE,
                cleanup_deadline_ns=CLEANUP,
            )
        with pytest.raises(OSError, match="original finish failure") as second:
            await cycle.quiesce()
        assert first.value is original
        assert second.value is original
        assert cycle.retained("failed-finish") is not None
        with pytest.raises(RuntimeError, match="retention"):
            cycle.acknowledge("failed-finish")

    run(scenario())


class BridgeExpiry:
    """Causal delay/cancel fixture around the SAME actual session cleanup task."""

    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.cleanup_entered, self.cleanup_release = asyncio.Event(), asyncio.Event()
        self.expired, self.retention_entered, self.retention_release = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        self.retained: list[RetainedChronosCycle] = []
        self.observed_cleanup: asyncio.Task[None] | None = None
        self.consumer: ChronosChannelOwner | None = None
        self.original_close = subject._ChronosSession.close
        self.original_settle = subject._settle

    def install(self, consumer: ChronosChannelOwner, monkeypatch: pytest.MonkeyPatch) -> None:
        self.consumer = consumer

        async def hold_original_session_close(
            session: subject._ChronosSession, deadline_ns: int
        ) -> None:
            self.cleanup_entered.set()
            await self.cleanup_release.wait()
            await self.original_close(session, deadline_ns)

        monkeypatch.setattr(subject._ChronosSession, "close", hold_original_session_close)
        monkeypatch.setattr(subject, "_settle", self.settle)

    async def retain(self, record: RetainedChronosCycle) -> None:
        # Valid persistence may wait for capacity while time is available. It
        # must never be entered after the original absolute deadline.
        self.retention_entered.set()
        await self.retention_release.wait()
        self.retained.append(record)

    def expire_original_deadline(self, finish: asyncio.Task[RetainedChronosCycle]) -> None:
        assert self.cleanup_entered.is_set()
        self.clock.advance_ns(CLEANUP - self.clock.monotonic_ns())
        # Match the original timer's cancellation while _settle observes the
        # SAME pending session cleanup. No replacement task or deadline.
        finish.cancel()
        self.expired.set()

    async def settle[T](self, task: asyncio.Task[T], clock: Clock, deadline_ns: int) -> T:
        consumer = self.consumer
        assert consumer is not None
        finish = consumer._cycle._cleanup
        if (
            task is consumer._cleanup
            and asyncio.current_task() is finish
            and not self.expired.is_set()
        ):
            assert deadline_ns == CLEANUP
            assert clock is self.clock
            assert finish is not None
            record = consumer.retained("numeric-core-cycle")
            assert record is not None
            assert len(record.completed) == 1
            assert consumer._session is not None
            assert consumer._session.retired
            self.observed_cleanup = consumer._cleanup
            asyncio.get_running_loop().call_soon(self.expire_original_deadline, finish)
        return await self.original_settle(task, clock, deadline_ns)

    def assert_completed_and_unacknowledged(self) -> None:
        consumer = self.consumer
        assert consumer is not None
        assert consumer._task is not None
        assert consumer._task.done()
        assert consumer._cycle._cleanup is not None
        assert consumer._cycle._cleanup.done()
        assert self.observed_cleanup is consumer._cleanup
        assert self.observed_cleanup is not None
        assert self.observed_cleanup.done()
        record = consumer.retained("numeric-core-cycle")
        assert record is not None
        assert len(record.completed) == 1
        assert record.cleanup_error is not None
        assert record.cleanup_deadline_ns == CLEANUP
        assert self.retained == []
        assert not self.retention_entered.is_set()
        assert consumer.retention_pending
        assert not consumer.disposal_ready
        assert consumer._session is not None
        assert consumer._session.client is not None
        assert record.requests[0].input_sha256 in consumer._session.client.retained_request_refs
        assert consumer._session.control.connection.fileno() == -1
        with pytest.raises(RuntimeError, match="retention"):
            consumer.acknowledge(record.cycle_ref)


def test_expiry_inside_retention_bridge_never_starts_blocking_callback_or_acks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock, source = ManualClock(CUTOFF), Source()
        root = RootScript(tmp_path / "model.sock", clock)
        bridge = BridgeExpiry(clock)
        consumer = owner(root.path, clock, source, bridge.retain)
        bridge.install(consumer, monkeypatch)
        root_task = asyncio.create_task(root.serve())
        caller = asyncio.create_task(process(consumer))
        try:
            await asyncio.wait_for(bridge.expired.wait(), WAIT_S)
            assert clock.monotonic_ns() == CLEANUP
            assert not bridge.retention_entered.is_set()
            cleanup = bridge.observed_cleanup
            assert cleanup is not None
            assert cleanup is consumer._cleanup
            assert not cleanup.done()
            bridge.cleanup_release.set()
            with pytest.raises((TimeoutError, BaseExceptionGroup)):
                await asyncio.wait_for(asyncio.shield(caller), WAIT_S)
            await asyncio.wait_for(root_task, WAIT_S)
            bridge.assert_completed_and_unacknowledged()
        finally:
            bridge.cleanup_release.set()
            bridge.retention_release.set()
            if not caller.done():
                caller.cancel()
            await asyncio.gather(caller, return_exceptions=True)
            if consumer._task is not None and not consumer._task.done():
                with suppress(TimeoutError, BaseExceptionGroup, asyncio.CancelledError):
                    await asyncio.wait_for(asyncio.shield(consumer._task), WAIT_S)
            if not root_task.done():
                root_task.cancel()
                await asyncio.gather(root_task, return_exceptions=True)

    monkeypatch.setattr(subject, "_root_peer", admit_fixture_peer)
    run(scenario())
