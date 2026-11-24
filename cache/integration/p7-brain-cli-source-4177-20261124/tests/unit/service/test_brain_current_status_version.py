"""Actual Core VERSION admission; historical and role/parser leaves remain DATA.

Real Unix framing/FD/session ownership and original Core/Runner methods are
subjects. No test is a real provider sign-in, Root helper cleanup, paid call,
UID1131/1001 approval, installed reader8 or deployment/cohort acceptance.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import suppress
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing bounded Unix-path fixture.
from tests.unit.brain.test_runtime import Channel
from tests.unit.service import test_brain_current_status as current_data
from tests.unit.service import test_brain_installation_factory as factory_data
from tests.unit.service import test_brain_installation_refresh as native_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Original complete protected-files DATA fixture.
from tests.unit.service.test_brain_installation_history import (
    HistoryData,
    P,
    native_history_service,
)
from trader.agent.brain import journal as journal_io
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.runtime import BrainRuntime
from trader.sys.service import server as native
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_current_status import CurrentStatusOwner
from trader.sys.service.brain_installation_history import (
    InstallationHistoryError,
    NativeHistory,
    _replay,
)
from trader.sys.service.brain_status_current import (
    CoreStatusCurrentProducer,
    StatusCurrentUnavailableError,
    VersionStatusSeed,
)
from trader.sys.service.brain_status_query import StatusCurrentQuery
from trader_domain.brain_adminwire import AdminStateV2, AdminWriteV2
from trader_domain.brain_records import (
    AdminVerb,
    InstallationObservationRecordV1,
    JournalEntry,
    RecordKind,
    VersionStatusConsumptionRecordV1,
    verify_chain,
)
from trader_domain.brain_wire import (
    FRAME_HEADER_BYTES,
    AccountStatusCheckV2,
    AccountStatusReportV2,
    LinkFrame,
    LinkVerb,
    decode_frame,
    encode_frame,
    frame_length,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_harness.supervisor.account_control import AccountStatusClient

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from types import FrameType

    from trader.agent.brain.runtime import Session
    from trader.sys.service.brain import BrainService


def consumption_rows(journal: BrainJournal) -> tuple[JournalEntry, ...]:
    return tuple(
        entry
        for entry in journal.replay()
        if type(entry.record) is VersionStatusConsumptionRecordV1
    )


async def read_link(stream: asyncio.StreamReader) -> bytes:
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        header = await stream.readexactly(FRAME_HEADER_BYTES)
        return header + await stream.readexactly(frame_length(header))


async def connect_version(
    value: HistoryData,
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter, AccountStatusCheckV2]:
    reader, writer = await asyncio.open_unix_connection(value.service.server._path)
    hello = encode_frame(LinkFrame(LinkVerb.HELLO, factory_data._hello()))
    writer.write(hello)
    await writer.drain()
    assert await read_link(reader) == hello
    frame = decode_frame(await read_link(reader), accept=frozenset({LinkVerb.ACCOUNT_CHECK}))
    assert frame.verb is LinkVerb.ACCOUNT_CHECK
    assert type(frame.body) is AccountStatusCheckV2
    return reader, writer, frame.body


async def close_runner(value: HistoryData, writer: asyncio.StreamWriter) -> None:
    writer.close()
    with suppress(ConnectionResetError, BrokenPipeError):
        await writer.wait_closed()
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        await asyncio.gather(*tuple(value.service.server._tasks), return_exceptions=True)


def report_from_original_parser_data(
    value: HistoryData,
    session: Session,
    check: AccountStatusCheckV2,
) -> AccountStatusReportV2:
    # Conditional output/terminal DATA, not a fabricated physical helper receipt.
    # Original V2 parser only; physical helper custody remains a separate cohort.
    stdout = b'{"loggedIn":true,"authMethod":"claude.ai","apiProvider":"firstParty"}'
    parser_data: dict[str, object] = {
        "type": "account.status.output",
        "terminal": {"reason": "EXITED", "wait_status": 0},
        "output_stop": None,
    }
    client = AccountStatusClient(
        session.hello,
        value.service.runtime._specs[P],
        value.clock,
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    return AccountStatusClient._current_report(client, parser_data, stdout, b"", check)


async def deliver_parser_report(
    value: HistoryData,
    writer: asyncio.StreamWriter,
    session: Session,
    check: AccountStatusCheckV2,
    account: str,
) -> AccountStatusReportV2:
    completed = asyncio.Event()
    report = report_from_original_parser_data(value, session, check)
    runtime = value.service.runtime
    original = BrainRuntime.account_current_status

    def observe(frame: FrameType, event: str, _arg: object) -> None:
        if (
            event == "return"
            and frame.f_code is original.__code__
            and frame.f_locals.get("self") is runtime
            and (P, account) in runtime._status_completed
        ):
            completed.set()

    assert sys.getprofile() is None
    try:
        sys.setprofile(observe)
        writer.write(encode_frame(LinkFrame(LinkVerb.STATUS_REPORT, report)))
        await writer.drain()
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await completed.wait()
    finally:
        sys.setprofile(None)
    return report


def _query_identity(
    value: HistoryData, session: Session, check: AccountStatusCheckV2
) -> dict[str, object]:
    owner = value.service._current_status_owner
    assert owner is not None
    raw = canonical_bytes(
        {
            "format": "brain.status-current.request.v2",
            "provider_id": P.value,
            "start_nonce": session.hello.start_nonce,
            "nonce": "b" * 32,
            "check": check.model_dump(mode="json", warnings="error"),
        }
    )
    reply = StatusCurrentQuery(value.service.runtime, owner.producer).query(raw)
    assert int.from_bytes(reply[:FRAME_HEADER_BYTES], "big") == len(reply) - FRAME_HEADER_BYTES
    body = cast("dict[str, object]", loads_strict(reply[FRAME_HEADER_BYTES:]))
    assert body["format"] == "brain.status-current.reply.v2"
    assert body["nonce"] == "b" * 32
    return cast("dict[str, object]", body["identity"])


def _observe_original_send(
    value: HistoryData,
    observations: list[tuple[str, int]],
) -> Callable[[FrameType, str, object], None]:
    original = native._BrainChannel.write

    def profile(frame: FrameType, event: str, _arg: object) -> None:
        if event != "call" or frame.f_code is not original.__code__:
            return
        channel, data = frame.f_locals.get("self"), frame.f_locals.get("data")
        if type(channel) is not native._BrainChannel or channel.server is not value.service.server:
            return
        if type(data) is not bytes:
            return
        decoded = decode_frame(data, accept=frozenset({LinkVerb.HELLO, LinkVerb.ACCOUNT_CHECK}))
        if type(decoded.body) is AccountStatusCheckV2:
            rows = consumption_rows(value.service.runtime.journal)
            observations.append((decoded.body.operation_id, len(rows)))

    return profile


def test_actual_core_hello_dispatches_one_version_check_only_after_durable_consumption(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        with monkeypatch.context() as role_data:
            async with native_history_service(
                tmp_path,
                owned_status_files,
                role_data,
                scenario="closed-DATA",
            ) as value:
                account, _spare = current_data._factory_human_accounts(value.service)
                native_data._peer_data(
                    role_data
                )  # Real PID/GID/inode; only expected runner UID is DATA.
                await value.service.start()
                sent: list[tuple[str, int]] = []
                observer = _observe_original_send(value, sent)
                assert sys.getprofile() is None
                writer: asyncio.StreamWriter | None = None
                try:
                    sys.setprofile(observer)
                    _reader, writer, check = await connect_version(value)
                    sys.setprofile(None)
                    session = value.service.runtime.runner_session(P)
                    rows = consumption_rows(value.service.runtime.journal)
                    assert len(rows) == 1
                    record = rows[0].record
                    assert type(record) is VersionStatusConsumptionRecordV1
                    document = cast(
                        "dict[str, object]",
                        loads_strict(
                            (owned_status_files / "status" / f"{P.value}.json").read_bytes()
                        ),
                    )
                    identity = _query_identity(value, session, check)
                    report = await deliver_parser_report(value, writer, session, check, account)
                    completed = value.service.runtime._completed_status(session, account)
                    effects = (
                        tuple(sent),
                        tuple(value.service.runtime._current_status_pending),
                        tuple(value.service.runtime._current_status_exchanges),
                        tuple(value.service.runtime._pending),
                        tuple(value.service.runtime._canaries),
                    )
                    # Complete ordinary original FD/task cleanup before final business oracles.
                    await close_runner(value, writer)
                    writer = None
                    assert effects[0]
                    assert all(op == check.operation_id and count == 1 for op, count in effects[0])
                    assert effects[1:] == ((), (), (), ())
                    assert document["purpose"] == identity["purpose"] == "VERIFIED_VERSION"
                    assert len(document) == 16
                    assert len(identity) == 20
                    assert "session_id" not in check.model_dump()
                    assert "session_id" not in identity
                    assert record.operation_id == check.operation_id
                    assert record.context_sha256 == check.context_sha256
                    assert type(completed) is AccountStatusReportV2
                    assert completed == report
                    assert not any(
                        entry.record.kind is RecordKind.AI_DISPATCH
                        for entry in value.service.runtime.journal.replay()
                    )
                finally:
                    sys.setprofile(None)
                    if writer is not None:
                        await close_runner(value, writer)

    asyncio.run(run())


async def consume_before_admit_data(value: HistoryData) -> tuple[JournalEntry, ...]:
    """Actual pre-admission crash window with a direct Channel DATA leaf, no send/ACK."""
    current_data._factory_human_accounts(value.service)
    runtime = value.service.runtime
    owner = value.service._current_status_owner
    assert owner is not None
    channel = Channel(runtime.journal)
    session = runtime.attach(1131, factory_data._hello(), channel)
    await runtime.start()
    owner.start()
    transition = NativeHistory.transition(value.history, P)
    assert transition is not None
    seed = CoreStatusCurrentProducer.prepare_version(
        owner.producer, session, value.history, transition
    )
    assert type(seed) is VersionStatusSeed
    intent = AccountContextPublisher.publish_current_status(
        owner.contexts, session, seed.operation, seed.installation_sha256
    )
    try:
        CoreStatusCurrentProducer.bind_startup(owner.producer, seed, intent)
        CurrentStatusOwner._consume_version(owner, seed, intent)
        rows = runtime.journal.replay()
        assert not runtime._current_status_pending
        assert not runtime._current_status_exchanges
        assert not runtime._outbox
        assert channel.sent.empty()
        return rows
    finally:
        AccountContextPublisher.retire_current_status(owner.contexts, intent)
        runtime.detach(session)


def test_retired_latest_valid_chain_refuses_consumption_after_original_positive_prefix_control(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with native_history_service(
            tmp_path,
            owned_status_files,
            monkeypatch,
            scenario="closed-DATA",
        ) as value:
            rows = await consume_before_admit_data(value)
            index = next(
                i
                for i, entry in enumerate(rows)
                if type(entry.record) is VersionStatusConsumptionRecordV1
            )
            original = rows[index]
            prefix = rows[:index]
            healthy = _replay(verify_chain([entry.line() for entry in (*prefix, original)]))
            assert type(original.record) is VersionStatusConsumptionRecordV1
            assert healthy.consumed[original.record.source_event_id].record == original.record
            latest = healthy.latest[P]
            retired = InstallationObservationRecordV1(
                at_utc_ns=value.clock.now_utc_ns(),
                provider_id=P,
                stage="RETIRED",
                source_json=None,
                source_sha256=None,
                previous_accepted_record_hash=None,
                accepted_record_hash=latest.record_hash,
            )
            retired_entry = JournalEntry.seal(prefix[-1].record_hash, retired)
            bad_entry = JournalEntry.seal(retired_entry.record_hash, original.record)
            bad_chain = verify_chain(
                [entry.line() for entry in (*prefix, retired_entry, bad_entry)]
            )
            with pytest.raises(InstallationHistoryError):
                _replay(bad_chain)
            restored = _replay(verify_chain([entry.line() for entry in (*prefix, original)]))
            assert restored.consumed == healthy.consumed
            assert not value.service.runtime._current_status_pending
            assert not value.service.runtime._current_status_exchanges

    asyncio.run(run())


def test_consumed_pre_admission_crash_window_is_permanent_and_refresh_cannot_remint_it(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with native_history_service(
            tmp_path,
            owned_status_files,
            monkeypatch,
            scenario="closed-DATA",
        ) as value:
            rows = await consume_before_admit_data(value)
            record = next(
                entry.record
                for entry in rows
                if type(entry.record) is VersionStatusConsumptionRecordV1
            )
            assert type(record) is VersionStatusConsumptionRecordV1
            count = len(consumption_rows(value.service.runtime.journal))
            event = NativeHistory.transition(value.history, P)
            value.clock.advance_ns(1000000)
            value.installation.refresh()
            assert value.service._installation is not None
            value.service._installation.check(P)
            refreshed = NativeHistory.transition(value.history, P)
            replayed = _replay(value.service.runtime.journal.replay())
            assert event is refreshed is None
            assert record.source_event_id in replayed.consumed
            assert len(consumption_rows(value.service.runtime.journal)) == count == 1
            assert not value.service.runtime._pending
            assert not value.service.runtime._canaries
            assert not value.service.runtime._current_status_exchanges

    asyncio.run(run())


def _human_provider_switch(value: HistoryData, *, enabled: bool) -> AdminStateV2:
    admin, owner = value.service.admin, value.service._current_status_owner
    assert admin is not None
    assert owner is not None
    reply = admin.handle(
        AdminWriteV2(
            v=2,
            request_id="version-human-enable" if enabled else "version-human-disable",
            verb=AdminVerb.PROVIDER_ENABLE if enabled else AdminVerb.PROVIDER_DISABLE,
            device_id="synthetic-human-device",
            provider_id=P,
            if_settings_sha256=owner.files.current_digest,
            changes=(),
        )
    )
    assert type(reply) is AdminStateV2
    assert reply.state == "APPLIED"
    return reply


def test_real_human_revocation_after_fsync_refuses_admission_without_refunding_event(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with native_history_service(
            tmp_path,
            owned_status_files,
            monkeypatch,
            scenario="closed-DATA",
        ) as value:
            native_append = BrainJournal.append
            actions: list[AdminStateV2] = []
            caught: Exception | None = None

            def after_fsync(frame: FrameType, event: str, _arg: object) -> None:
                if (
                    event == "return"
                    and frame.f_code is native_append.__code__
                    and frame.f_locals.get("self") is value.service.runtime.journal
                    and type(frame.f_locals.get("record")) is VersionStatusConsumptionRecordV1
                    and not actions
                ):
                    actions.append(_human_provider_switch(value, enabled=False))

            assert sys.getprofile() is None
            try:
                sys.setprofile(after_fsync)
                try:
                    await consume_before_admit_data(value)
                except Exception as error:  # noqa: BLE001 -- Capture actual post-fsync outcome, then assert the exact refusal after original cleanup.
                    caught = error
            finally:
                sys.setprofile(None)
            runtime = value.service.runtime
            effects = (
                tuple(runtime._current_status_pending),
                tuple(runtime._current_status_exchanges),
                tuple(runtime._outbox),
                tuple(runtime._pending),
                len(consumption_rows(runtime.journal)),
                (owned_status_files / "status" / f"{P.value}.json").exists(),
            )
            # Genuine HUMAN restore is not an event refund or another VERSION source.
            _human_provider_switch(value, enabled=True)
            restored = NativeHistory.transition(value.history, P)
            assert len(actions) == 1
            assert type(caught) is StatusCurrentUnavailableError
            assert effects == ((), (), (), (), 1, False)
            assert restored is None
            assert len(consumption_rows(runtime.journal)) == 1

    asyncio.run(run())


class _ConsumptionFaultData:
    """Actual journal IO fault, armed only at the original consumption append."""

    def __init__(self, journal: BrainJournal, fault: str) -> None:
        self.journal, self.fault = journal, fault
        self.armed = False
        self.calls: list[int] = []
        self.acknowledged_before_consumption: int | None = None
        self.original_write, self.original_sync = journal_io._write, journal_io._sync
        self.original_append = BrainJournal.append

    def write(self, descriptor: int, data: bytes) -> int:
        if self.armed and self.fault == "before_write":
            self.calls.append(descriptor)
            raise OSError("synthetic consumption write fault")
        return self.original_write(descriptor, data)

    def sync(self, descriptor: int) -> None:
        if self.armed and self.fault == "after_write_sync":
            self.calls.append(descriptor)
            raise OSError("synthetic consumption fsync fault")
        self.original_sync(descriptor)

    def before_append(self, frame: FrameType, event: str, _arg: object) -> None:
        if (
            event == "call"
            and frame.f_code is self.original_append.__code__
            and frame.f_locals.get("self") is self.journal
            and type(frame.f_locals.get("record")) is VersionStatusConsumptionRecordV1
        ):
            self.armed = True
            self.acknowledged_before_consumption = len(self.journal._entries)


def _assert_uncertain_cleanup(
    service: BrainService, journal: BrainJournal, history: NativeHistory
) -> None:
    assert journal._closed
    assert service._closed
    assert service.server.closing
    assert service._installation is not None
    assert service._installation._close_task is not None
    assert service._installation._close_task.done()
    assert history._failed


@pytest.mark.parametrize("fault", ["before_write", "after_write_sync"])
def test_actual_consumption_io_failure_never_admits_and_keeps_uncertain_outcome_held(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    async def run() -> None:
        primary: Exception | None = None
        close_failure: Exception | None = None
        captured: tuple[object, ...] | None = None
        service: BrainService | None = None
        history: NativeHistory | None = None
        data: _ConsumptionFaultData | None = None
        try:
            async with native_history_service(
                tmp_path,
                owned_status_files,
                monkeypatch,
                scenario="closed-DATA",
            ) as value:
                service, journal, history = (
                    value.service,
                    value.service.runtime.journal,
                    value.history,
                )
                journal.replay()  # Original healthy prefix before fault setup.
                data = _ConsumptionFaultData(journal, fault)
                with monkeypatch.context() as fault_data:
                    fault_data.setattr(journal_io, "_write", data.write)
                    fault_data.setattr(journal_io, "_sync", data.sync)
                    assert sys.getprofile() is None
                    try:
                        sys.setprofile(data.before_append)
                        try:
                            await consume_before_admit_data(value)
                        except Exception as error:  # noqa: BLE001 -- Original uncertain IO normalization is the subject, never a fake successful append.
                            primary = error
                    finally:
                        sys.setprofile(None)
                runtime = service.runtime
                captured = (
                    tuple(runtime._current_status_pending),
                    tuple(runtime._current_status_exchanges),
                    tuple(runtime._outbox),
                    tuple(runtime._pending),
                    history._failed,
                    journal.broken,
                    len(journal._entries) == data.acknowledged_before_consumption,
                    (owned_status_files / "status" / f"{P.value}.json").exists(),
                )
                with pytest.raises(InstallationHistoryError):
                    NativeHistory.transition(history, P)
        except Exception as error:  # noqa: BLE001 -- Keep actual close refusal separate; do not manufacture a retirement marker from failed cleanup.
            close_failure = error
        assert service is not None
        assert data is not None
        assert history is not None
        assert type(primary) is JournalBrokenError
        assert len(data.calls) == 1
        assert captured == ((), (), (), (), True, True, True, False)
        assert type(close_failure) in (InstallationHistoryError, JournalBrokenError)
        _assert_uncertain_cleanup(service, data.journal, history)

    asyncio.run(run())


def test_brain_current_status_version_pins_its_subject_constants() -> None:
    assert FRAME_HEADER_BYTES == 4
    assert LinkVerb.ACCOUNT_CHECK.value == "account.check"
    assert LinkVerb.HELLO.value == "hello"
