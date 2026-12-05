"""Real Unix control/FD and Core-flow tests with a scripted resource owner.

The fixture is not a Root/native reaping proof or model inference. Root identity
refusal is exercised separately; other cases admit only the fixture endpoint.
"""

import array
import asyncio
import errno
import os
import socket
from collections.abc import Awaitable
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_news_sentiment import model, observation
from trader.intel.model_client import ModelClient, ModelClientError
from trader.intel.news_sentiment import NewsFilterCancelledError, NewsFilterError
from trader.sys.service import model_channel
from trader.sys.service.model_channel import (
    ModelChannelError,
    ModelChannelOwner,
    RetainedModelBatch,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.news_sentiment import (
    ClassificationRequest,
    LogitObservation,
    ModelWorkerReady,
    NewsAnalystDelivery,
    NewsBudget,
    NewsItem,
)

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
DEADLINE = 2 * FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
CLEANUP = 3 * FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
AS_OF = 1_800_000_000_000_000_000
CONTROL = 16_384
FRAME = 32_768
UID = 1006
PID = 4321
GENERATION = 7
BUDGET = NewsBudget(
    max_items=2,
    max_history_items=4,
    max_item_chars=400,
    max_wire_bytes=FRAME,
    max_selected_items=2,
)


def run(scenario: Awaitable[None]) -> None:
    async def bounded() -> None:
        await asyncio.wait_for(scenario, WAIT)

    asyncio.run(bounded())


def item(index: int) -> NewsItem:
    return NewsItem(
        item_id=f"news:{index}",
        source_id="source:one",
        text=f"Revenue unchanged {index}.",
        language="en",
        received_utc_ns=AS_OF,
        published_utc_ns=AS_OF - 1,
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
    raise AssertionError("fixture control exceeded its bound")


class RootScript:
    def __init__(  # noqa: PLR0913 -- Independent scripted control and worker failure inputs.
        self,
        path: Path,
        clock: ManualClock,
        *,
        late: bool = False,
        block_second: bool = False,
        eof: bool = False,
        hold_open: bool = False,
        unsolicited: bool = False,
        keep_handles: bool = False,
        broken_request_pipe: bool = False,
        proof_change: dict[str, object] | None = None,
    ) -> None:
        self.path, self.clock = path, clock
        self.late, self.block_second, self.eof = late, block_second, eof
        self.hold_open, self.unsolicited = hold_open, unsolicited
        self.keep_handles, self.broken_request_pipe = keep_handles, broken_request_pipe
        self.proof_change = proof_change or {}
        self.calls: list[str] = []
        self.waiting = asyncio.Event()
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(path))
        self.server.listen(1)
        self.server.setblocking(False)  # noqa: FBT003 -- Scripted nonblocking Unix endpoint.

    async def worker(self, incoming: int, outgoing: int) -> None:
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader(limit=FRAME)
        pipe = os.fdopen(incoming, "rb", buffering=0)
        transport, _protocol = await loop.connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader),
            pipe,
        )
        os.set_blocking(outgoing, False)
        ready = ModelWorkerReady(
            model=model(),
            runtime_sha256="4" * 64,
            worker_uid=UID,
            worker_pid=PID,
            max_request_bytes=FRAME,
            max_response_bytes=FRAME,
        )
        try:
            if self.broken_request_pipe:
                transport.close()
                await asyncio.sleep(
                    0
                )  # Finish its scheduled close before the ready frame permits a write.
                os.write(outgoing, canonical_bytes(ready.to_record()) + b"\n")
                await asyncio.Event().wait()
            else:
                os.write(outgoing, canonical_bytes(ready.to_record()) + b"\n")
            count = 0
            while payload := await reader.readline():
                request = ClassificationRequest.from_record(loads_strict(payload.rstrip(b"\n")))
                count += 1
                if self.block_second and count == 2:
                    self.waiting.set()
                    await asyncio.Event().wait()
                if self.late:
                    self.clock.advance_ns(DEADLINE - self.clock.monotonic_ns())
                result = observation(request)
                os.write(outgoing, canonical_bytes(result.to_record()) + b"\n")
        finally:
            transport.close()
            os.close(outgoing)

    async def serve(self) -> None:  # noqa: PLR0915 -- One scripted control/pipe lifetime with independent failure inputs.
        connection: socket.socket | None = None
        worker: asyncio.Task[None] | None = None
        owned: list[int] = []
        try:
            connection, _address = await asyncio.get_running_loop().sock_accept(self.server)
            request = await line(connection)
            assert request == {
                "op": "open",
                "deadline_ns": DEADLINE,
                "cleanup_deadline_ns": CLEANUP,
            }
            self.calls.append("open")
            if self.hold_open:
                self.waiting.set()
                assert await line(connection) is None
                await asyncio.get_running_loop().sock_sendall(
                    connection,
                    canonical_bytes(
                        {
                            "op": "retired",
                            "generation": GENERATION,
                            "worker_pid": None,
                            "complete": True,
                        }
                    )
                    + b"\n",
                )
                self.calls.append("terminal")
                return
            lab_read, core_write = os.pipe()
            core_read, lab_write = os.pipe()
            owned.extend((core_read, core_write))
            worker = asyncio.create_task(self.worker(lab_read, lab_write))
            opened = {
                "op": "opened",
                "generation": GENERATION,
                "worker_uid": UID,
                "worker_pid": PID,
                "model": model().to_record(),
                "runtime_sha256": "4" * 64,
                "max_request_bytes": FRAME,
                "max_response_bytes": FRAME,
                "retained_results": BUDGET.max_items,
                "control_max_bytes": CONTROL,
            }
            payload = canonical_bytes(opened) + b"\n"
            # Rights accompany the first positive fragment, not necessarily a complete header.
            sent = connection.sendmsg(
                [payload[:7]],
                [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", owned))],
            )
            assert sent > 0
            while owned:
                os.close(owned.pop())
            await asyncio.get_running_loop().sock_sendall(connection, payload[sent:])
            if self.eof:
                return
            if self.unsolicited:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)
                worker = None
                await asyncio.get_running_loop().sock_sendall(
                    connection,
                    canonical_bytes(
                        {
                            "op": "retired",
                            "generation": GENERATION,
                            "worker_pid": PID,
                            "complete": True,
                        }
                    )
                    + b"\n",
                )
                self.calls.append("terminal")
                return
            request = await line(connection)
            assert request == {
                "op": "retire",
                "generation": GENERATION,
                "worker_pid": PID,
                "deadline_ns": CLEANUP,
            }
            self.calls.append("retire")
            if not self.keep_handles:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)
                worker = None
            terminal = {
                "op": "retired",
                "generation": GENERATION,
                "worker_pid": PID,
                "complete": True,
                **self.proof_change,
            }
            await asyncio.get_running_loop().sock_sendall(
                connection, canonical_bytes(terminal) + b"\n"
            )
            self.calls.append("terminal")
            if self.keep_handles:
                # Keep both the worker pipes and control live until Core really closes them.
                assert await line(connection) is None
                self.calls.append("core-control-eof")
                assert worker is not None
                await worker
                worker = None
                self.calls.append("core-write-eof")
        finally:
            if worker is not None:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)
            while owned:
                os.close(owned.pop())
            if connection is not None:
                connection.close()
            self.server.close()


def admit_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    # Only transport/flow ABI here: this does not claim the fixture has Root authority.
    monkeypatch.setattr(model_channel, "_root_peer", lambda _connection, _path: None)


def test_model_channel_rejects_a_real_non_root_peer(tmp_path: Path) -> None:
    if os.getuid() == 0:
        pytest.skip("this denial uses the actual non-Root runner UID")

    async def scenario() -> None:
        path = tmp_path / "model.sock"
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(str(path))
        server.listen(1)
        try:
            with pytest.raises(ModelChannelError, match="Root-owned"):
                await model_channel._Control.connect(path, ManualClock(AS_OF), CONTROL, DEADLINE)
        finally:
            server.close()

    run(scenario())


def test_model_channel_transfers_real_pipes_and_retains_before_ack_and_delivery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock)
        serving = asyncio.create_task(root.serve())
        records: list[RetainedModelBatch] = []
        order: list[str] = []
        original_ack = ModelClient.acknowledge

        def acknowledge(client: ModelClient, reference: str) -> None:
            assert records
            order.append("ack")
            original_ack(client, reference)

        monkeypatch.setattr(ModelClient, "acknowledge", acknowledge)

        async def retain(record: RetainedModelBatch) -> None:
            assert root.calls[:2] == ["open", "retire"]
            records.append(record)
            order.append("retain")

        async def deliver(delivery: NewsAnalystDelivery) -> None:
            assert len(delivery.items) == 1
            order.append("deliver")

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
            deliver=deliver,
        )
        batch = await owner.process(
            [item(1)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
        )
        await serving
        assert batch.state == "COMPLETE"
        assert len(records[0].batch.completed) == len(records[0].observations) == 1
        assert order == ["retain", "ack", "deliver"]
        assert owner.disposal_ready
        await owner.close(deadline_ns=CLEANUP)

    run(scenario())


def test_model_channel_retains_actual_late_completion_without_delivery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock, late=True)
        serving = asyncio.create_task(root.serve())
        records: list[RetainedModelBatch] = []

        async def retain(record: RetainedModelBatch) -> None:
            records.append(record)

        async def deliver(_delivery: NewsAnalystDelivery) -> None:
            raise AssertionError("late DATA delivered")

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
            deliver=deliver,
        )
        batch = await owner.process(
            [item(1)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
        )
        await serving
        assert batch.state == "DEADLINE"
        assert batch.delivery.items == ()
        assert batch.completed == ()
        assert len(records[0].observations) == 1
        assert records[0].observations[0].returned_mono_ns == DEADLINE
        assert owner.disposal_ready

    run(scenario())


def test_model_channel_retention_failure_keeps_data_and_never_acknowledges(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock)
        serving = asyncio.create_task(root.serve())
        failure = OSError("actual persistence refusal")

        async def retain(_record: RetainedModelBatch) -> None:
            raise failure

        def unexpected_ack(_client: ModelClient, _reference: str) -> None:
            raise AssertionError("unretained DATA acknowledged")

        monkeypatch.setattr(ModelClient, "acknowledge", unexpected_ack)
        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
        )
        with pytest.raises(BaseExceptionGroup, match="actual retention") as caught:
            await owner.process(
                [item(1)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
            )
        await serving
        assert caught.value.exceptions == (failure,)
        assert owner.retained is not None
        assert len(owner.retained.batch.completed) == 1
        assert not owner.disposal_ready
        with pytest.raises(ModelChannelError, match="cleanup debt"):
            await owner.process(
                [item(2)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
            )

    run(scenario())


def test_model_channel_cancellation_retains_first_item_and_retires_the_worker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock, block_second=True)
        serving = asyncio.create_task(root.serve())
        records: list[RetainedModelBatch] = []

        async def retain(record: RetainedModelBatch) -> None:
            records.append(record)

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
        )
        task = asyncio.create_task(
            owner.process(
                [item(1), item(2)],
                as_of_utc_ns=AS_OF,
                deadline_ns=DEADLINE,
                cleanup_deadline_ns=CLEANUP,
            )
        )
        await asyncio.wait_for(root.waiting.wait(), WAIT)
        task.cancel()
        with pytest.raises(NewsFilterCancelledError):
            await task
        await serving
        assert len(records) == 1
        assert records[0].batch.state == "CANCELLED"
        assert len(records[0].batch.completed) == len(records[0].observations) == 1
        assert root.calls == ["open", "retire", "terminal"]
        assert owner.disposal_ready

    run(scenario())


@pytest.mark.parametrize(
    "proof_change",
    [{"generation": GENERATION + 1}, {"worker_pid": PID + 1}, {"complete": False}, {"complete": 1}],
)
def test_model_channel_requires_exact_root_terminal_proof(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    proof_change: dict[str, object],
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock, proof_change=proof_change)
        serving = asyncio.create_task(root.serve())
        records: list[RetainedModelBatch] = []

        async def retain(record: RetainedModelBatch) -> None:
            records.append(record)

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
        )
        with pytest.raises(ModelChannelError, match="retirement proof"):
            await owner.process(
                [item(1)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
            )
        await serving
        assert records[0].cleanup_error is not None
        assert len(records[0].batch.completed) == 1
        assert not owner.disposal_ready

    run(scenario())


def test_model_channel_eof_is_not_physical_retirement_success(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock, eof=True)
        serving = asyncio.create_task(root.serve())
        records: list[RetainedModelBatch] = []

        async def retain(record: RetainedModelBatch) -> None:
            records.append(record)

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
        )
        with pytest.raises((ModelChannelError, BaseExceptionGroup)):
            await owner.process(
                [item(1)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
            )
        await serving
        assert records[0].cleanup_error is not None
        assert not owner.disposal_ready
        with pytest.raises(ModelChannelError, match="disposal remains unconfirmed"):
            await owner.close(deadline_ns=CLEANUP)

    run(scenario())


def test_model_channel_cancel_during_open_requires_root_no_child_terminal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock, hold_open=True)
        serving = asyncio.create_task(root.serve())
        records: list[RetainedModelBatch] = []

        async def retain(record: RetainedModelBatch) -> None:
            records.append(record)

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
        )
        task = asyncio.create_task(
            owner.process(
                [item(1)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
            )
        )
        await asyncio.wait_for(root.waiting.wait(), WAIT)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await serving
        assert root.calls == ["open", "terminal"]
        assert records[0].batch.state == "CANCELLED"
        assert records[0].cleanup_error is None
        assert records[0].observations == ()
        assert owner.disposal_ready

    run(scenario())


def test_model_channel_unsolicited_root_proof_preserves_unexpected_worker_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock, unsolicited=True)
        serving = asyncio.create_task(root.serve())
        records: list[RetainedModelBatch] = []

        async def retain(record: RetainedModelBatch) -> None:
            records.append(record)

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
        )
        with pytest.raises((ModelClientError, NewsFilterError)):
            await owner.process(
                [item(1)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
            )
        await serving
        assert records[0].error is not None
        assert records[0].cleanup_error is None
        assert owner.disposal_ready

    run(scenario())


def test_model_channel_service_close_joins_the_active_batch_before_disposal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock, block_second=True)
        serving = asyncio.create_task(root.serve())
        records: list[RetainedModelBatch] = []

        async def retain(record: RetainedModelBatch) -> None:
            records.append(record)

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
        )
        task = asyncio.create_task(
            owner.process(
                [item(1), item(2)],
                as_of_utc_ns=AS_OF,
                deadline_ns=DEADLINE,
                cleanup_deadline_ns=CLEANUP,
            )
        )
        await asyncio.wait_for(root.waiting.wait(), WAIT)
        with pytest.raises(NewsFilterCancelledError):
            await owner.close(deadline_ns=CLEANUP)
        with pytest.raises(asyncio.CancelledError):
            await task
        await serving
        assert len(records) == 1
        assert len(records[0].batch.completed) == 1
        assert owner.disposal_ready

    run(scenario())


def test_model_channel_cancellation_during_retention_never_starts_delivery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock)
        serving = asyncio.create_task(root.serve())
        entered, release = asyncio.Event(), asyncio.Event()
        records: list[RetainedModelBatch] = []

        async def retain(record: RetainedModelBatch) -> None:
            entered.set()
            await release.wait()
            records.append(record)

        async def deliver(_delivery: NewsAnalystDelivery) -> None:
            raise AssertionError("delivery started after caller cancellation")

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
            deliver=deliver,
        )
        task = asyncio.create_task(
            owner.process(
                [item(1)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
            )
        )
        await asyncio.wait_for(entered.wait(), WAIT)
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        await serving
        assert len(records) == 1
        assert len(records[0].batch.completed) == 1
        assert owner.disposal_ready

    run(scenario())


def test_model_channel_false_proof_closes_local_fds_while_physical_debt_stays_visible(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(
            tmp_path / "model.sock",
            clock,
            keep_handles=True,
            proof_change={"complete": False},
        )
        serving = asyncio.create_task(root.serve())
        records: list[RetainedModelBatch] = []
        sessions: list[model_channel._Session] = []
        local_fds: list[int] = []
        original_attach = model_channel._Session.attach

        async def attach(
            session: model_channel._Session,
            descriptors: list[int],
            actual_clock: ManualClock,
        ) -> ModelClient:
            local_fds.extend(descriptors)
            sessions.append(session)
            return await original_attach(session, descriptors, actual_clock)

        monkeypatch.setattr(model_channel._Session, "attach", attach)

        async def retain(record: RetainedModelBatch) -> None:
            records.append(record)

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
        )
        with pytest.raises(ModelChannelError, match="retirement proof") as caught:
            await owner.process(
                [item(1)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
            )
        await serving
        assert records[0].cleanup_error is caught.value
        assert len(records[0].batch.completed) == 1
        session = sessions[0]
        assert not session.retired
        assert session.client is not None
        assert session.client.local_closed
        assert not session.client.worker_retired
        assert session.control.connection.fileno() == -1
        assert session.read_transport is not None
        assert session.read_transport.is_closing()
        for descriptor in local_fds:
            with pytest.raises(OSError, match=rf"\b{errno.EBADF}\b") as closed:
                os.fstat(descriptor)
            assert closed.value.errno == errno.EBADF
        assert root.calls[-2:] == ["core-control-eof", "core-write-eof"]
        assert not owner.disposal_ready

    run(scenario())


def test_model_channel_real_broken_pipe_preserves_request_error_after_confirmed_retire(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admit_fixture(monkeypatch)

    async def scenario() -> None:
        clock = ManualClock(AS_OF)
        root = RootScript(tmp_path / "model.sock", clock, broken_request_pipe=True)
        serving = asyncio.create_task(root.serve())
        records: list[RetainedModelBatch] = []
        faults: list[OSError] = []
        original_classify = ModelClient.classify

        async def classify(client: ModelClient, request: ClassificationRequest) -> LogitObservation:
            try:
                return await original_classify(client, request)
            except OSError as error:
                faults.append(error)
                raise

        monkeypatch.setattr(ModelClient, "classify", classify)

        async def retain(record: RetainedModelBatch) -> None:
            records.append(record)

        owner = ModelChannelOwner(
            root.path,
            clock,
            budget=BUDGET,
            control_max_bytes=CONTROL,
            worker_uid=UID,
            retain=retain,
        )
        with pytest.raises(NewsFilterError) as caught:
            await owner.process(
                [item(1)], as_of_utc_ns=AS_OF, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
            )
        await serving
        assert len(faults) == 1
        assert caught.value.error is faults[0]
        assert isinstance(faults[0], (BrokenPipeError, ConnectionResetError))
        assert caught.value.retirement_error is None
        assert records[0].error is caught.value
        assert records[0].cleanup_error is None
        assert owner.disposal_ready
        await owner.close(deadline_ns=CLEANUP)

    run(scenario())
