"""Actual factory/socket owners; native installation/peer and Runner output are DATA.

These controls run real Core framing, journal, permit files and cleanup. They
establish no native UID/Root custody, installed CLI execution, paid call or
signed-in authority merely by sending a typed Runner-input report.
"""

from __future__ import annotations

import asyncio
import hashlib
import sys
from contextlib import suppress
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import record_builders as records
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Original short owned Unix-path fixture.
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import test_brain_installation as installation_data
from tests.unit.service import test_brain_installation_factory as factory_data
from tests.unit.service import test_brain_installation_refresh as socket_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Actual tester-owned context files, no protected production reads.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.sys.service import brain
from trader.sys.service import brain_installation as installation
from trader.sys.service import server as native
from trader.sys.service.brain_canary import HumanCanaryOwner
from trader.sys.service.brain_current_status import CurrentStatusOwner
from trader_domain import brain_adminwire as aw
from trader_domain import brain_wire as bw
from trader_domain.brain_records import (
    AdminVerb,
    InstallationObservationRecordV1,
    JournalEntry,
    VersionStatusConsumptionRecordV1,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from types import FrameType


P = factory_data._P


def _installation_bytes(path: Path, clock: ManualClock, patch: pytest.MonkeyPatch) -> bytes:
    """Same guarded reader/codec; only explicitly labelled native leaves are DATA."""
    kernel = status_data._IdentityData().measure()
    value = installation_data._projection()
    value.update(
        boot_id=kernel.boot_id,
        time_namespace=kernel.time_namespace,
        published_mono_ns=clock.monotonic_ns(),
    )
    rows = cast("list[dict[str, object]]", value["observations"])
    row = next(row for row in rows if row["provider_id"] == P.value)
    hello = factory_data._hello()
    row.update(
        cli_version=hello.cli_version,
        tree_sha256=hello.tree_sha256,
        tree_pin_sha256=hello.tree_sha256,
        measured_mono_ns=clock.monotonic_ns(),
    )
    value["observations"] = [row]
    raw = canonical_bytes(value) + b"\n"
    source = path / "installation-DATA.json"
    source.write_bytes(raw)
    mount = path / "mountinfo-DATA"
    mount.write_text("1 2 0:3 / /run/trader-brain-installed ro - tmpfs none ro\n", encoding="utf-8")
    patch.setattr(installation, "MOUNTINFO", mount)
    patch.setattr(installation, "_protected_projection", source.read_bytes)
    patch.setattr(installation, "_boot_id", lambda: kernel.boot_id)
    patch.setattr(installation, "_time_namespace", lambda: kernel.time_namespace)
    patch.setattr(brain, "installation_boot_id", lambda: kernel.boot_id)
    patch.setattr(brain, "installation_clock_domain", lambda: kernel.time_namespace)
    return raw


def _seed_closed_version(path: Path, clock: ManualClock, raw: bytes) -> None:
    """Historical DATA is closed; the actual factory must accept the current version."""
    from trader_domain.canonical_json import loads_strict  # noqa: PLC0415 -- Same original closed JSON codec for historical DATA only.

    value = cast("dict[str, object]", loads_strict(raw))
    rows = cast("list[dict[str, object]]", value["observations"])
    rows[0]["cli_version"] = "retained.native.previous"
    previous = canonical_bytes(value) + b"\n"
    path.mkdir(mode=0o700, parents=True)
    path.parent.chmod(0o700)
    with BrainJournal.open(path, clock, state_digest=provider_state_digest) as journal:
        accepted = journal.append(
            InstallationObservationRecordV1(
                at_utc_ns=clock.now_utc_ns(),
                provider_id=P,
                stage="ACCEPTED",
                source_json=previous.decode("utf-8"),
                source_sha256=hashlib.sha256(previous).hexdigest(),
                previous_accepted_record_hash=None,
                accepted_record_hash=None,
            )
        )
        journal.append(
            InstallationObservationRecordV1(
                at_utc_ns=clock.now_utc_ns(),
                provider_id=P,
                stage="RETIRED",
                source_json=None,
                source_sha256=None,
                previous_accepted_record_hash=None,
                accepted_record_hash=accepted.record_hash,
            )
        )


def _human_account(service: brain.BrainService) -> str:
    admin, owner = service.admin, service._current_status_owner
    assert admin is not None
    assert owner is not None
    account = status_data._applied(
        admin.handle(status_data._action(AdminVerb.ACCOUNT_ADD))
    ).account_id
    assert account is not None
    status_data._applied(
        admin.handle(status_data._action(AdminVerb.ACCOUNT_ACTIVATE, account=account))
    )
    enabled = admin.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="admission-factory-enable-DATA",
            verb=AdminVerb.PROVIDER_ENABLE,
            device_id="synthetic-human-device",
            provider_id=P,
            if_settings_sha256=owner.files.current_digest,
            changes=(),
        )
    )
    assert type(enabled) is aw.AdminStateV2
    assert enabled.state == "APPLIED"
    return account


async def _read_frame(reader: asyncio.StreamReader) -> bytes:
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        header = await reader.readexactly(bw.FRAME_HEADER_BYTES)
        return header + await reader.readexactly(bw.frame_length(header))


def _consumptions(service: brain.BrainService) -> tuple[JournalEntry, ...]:
    return tuple(
        entry
        for entry in service.runtime.journal.replay()
        if type(entry.record) is VersionStatusConsumptionRecordV1
    )


def _observe_report(
    runtime: BrainRuntime, completed: asyncio.Event
) -> Callable[[FrameType, str, object], None]:
    original = BrainRuntime.account_current_status

    def observe(frame: FrameType, event: str, _arg: object) -> None:
        if (
            event == "return"
            and frame.f_code is original.__code__
            and frame.f_locals.get("self") is runtime
            and runtime._status_completed
        ):
            completed.set()

    return observe


def _assert_factory_owners(
    service: brain.BrainService,
) -> tuple[CurrentStatusOwner, HumanCanaryOwner]:
    current, canary = service._current_status_owner, service._canary
    listener, installation_owner = service._status_listener, service._installation
    assert type(current) is CurrentStatusOwner
    assert type(canary) is HumanCanaryOwner
    assert listener is not None
    assert installation_owner is not None
    assert service.server._current_status_owner is current
    assert current.producer is listener.producer
    assert current.history is installation_owner._history_owner()
    assert current.contexts is listener.publisher is canary.contexts
    assert canary._producer is service.runtime._invocations
    assert service.admin is not None
    assert service.admin._canary is canary
    return current, canary


async def _deliver_report(
    service: brain.BrainService,
    writer: asyncio.StreamWriter,
    check: bw.AccountStatusCheckV2,
) -> None:
    session = service.runtime.runner_session(P)
    completed = asyncio.Event()
    report = bw.AccountStatusReportV2(
        operation_version=2,
        operation_id=check.operation_id,
        context_sha256=check.context_sha256,
        provider_id=P,
        account_id=check.account_id,
        installed=True,
        cli_version=session.hello.cli_version,
        tree_sha256=session.hello.tree_sha256,
        version_ok=True,
        signed_in=True,
        auth_method="oauth",
        reason=None,
        observed_utc_ns=service.runtime.clock.now_utc_ns(),
    )
    assert sys.getprofile() is None
    try:
        sys.setprofile(_observe_report(service.runtime, completed))
        writer.write(bw.encode_frame(bw.LinkFrame(bw.LinkVerb.STATUS_REPORT, report)))
        await writer.drain()
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await completed.wait()
    finally:
        sys.setprofile(None)
    assert service.runtime._completed_status(session, check.account_id) == report


async def _connect_status(
    service: brain.BrainService, expected_consumptions: int
) -> tuple[asyncio.StreamWriter, bw.AccountStatusCheckV2]:
    sent: list[tuple[str, int]] = []
    original = native._BrainChannel.write

    def observe(frame: FrameType, event: str, _arg: object) -> None:
        if event != "call" or frame.f_code is not original.__code__:
            return
        channel, raw = frame.f_locals.get("self"), frame.f_locals.get("data")
        if type(channel) is not native._BrainChannel or channel.server is not service.server:
            return
        assert type(raw) is bytes
        value = bw.decode_frame(raw, accept=bw.LINK_VERBS_TO_RUNNER)
        if type(value.body) is bw.AccountStatusCheckV2:
            sent.append((value.body.operation_id, len(_consumptions(service))))

    reader, writer = await asyncio.open_unix_connection(service.server._path)
    hello = bw.encode_frame(bw.LinkFrame(bw.LinkVerb.HELLO, factory_data._hello()))
    assert sys.getprofile() is None
    try:
        sys.setprofile(observe)
        writer.write(hello)
        await writer.drain()
        assert await _read_frame(reader) == hello
        value = bw.decode_frame(
            await _read_frame(reader), accept=frozenset({bw.LinkVerb.ACCOUNT_CHECK})
        )
        assert type(value.body) is bw.AccountStatusCheckV2
        assert sent == [(value.body.operation_id, expected_consumptions)]
    except BaseException:
        await socket_data._client_close(writer)
        raise
    finally:
        sys.setprofile(None)
    return writer, value.body


def _assert_unpaid_completion(service: brain.BrainService, permit: Path) -> None:
    assert not permit.exists()
    assert not service.runtime._current_status_pending
    assert not service.runtime._current_status_exchanges
    assert not service.runtime._pending
    assert not service.runtime._signins
    assert not service.runtime._canaries
    assert service.runtime.forecast_routes() == ()


@pytest.mark.parametrize("version_transition", [False, True])
def test_actual_factory_hello_v2_report_and_durable_version_consumption(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    version_transition: bool,
) -> None:
    async def run() -> None:
        settings = factory_data._settings(tmp_path, monkeypatch)
        clock = ManualClock(records.AT_NS, NS_PER_S)
        raw = _installation_bytes(tmp_path, clock, monkeypatch)
        journal_path = settings.bootstrap.data_path() / "brain" / "journal"
        if version_transition:
            _seed_closed_version(journal_path, clock, raw)
        service = brain.production_brain(settings, clock, factory_data.Log())
        writer: asyncio.StreamWriter | None = None
        try:
            account = _human_account(service)
            current, canary = _assert_factory_owners(service)
            await service.start()
            before = service.runtime.journal.replay()
            assert current._started
            assert canary._started
            socket_data._peer_data(monkeypatch)
            writer, check = await _connect_status(service, int(version_transition))
            assert check.account_id == account
            consumed = _consumptions(service)
            assert len(consumed) == int(version_transition)
            session = service.runtime.runner_session(P)
            intent = service.runtime.pending_current_status(session, check.operation_id)
            assert intent is not None
            permit = owned_status_files / "status" / f"{P.value}.json"
            assert hashlib.sha256(permit.read_bytes()).hexdigest() == check.context_sha256
            await _deliver_report(service, writer, check)
            _assert_unpaid_completion(service, permit)
            assert tuple(service.runtime.journal.replay()) == (*before, *consumed)
        finally:
            if writer is not None:
                await socket_data._client_close(writer)
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await asyncio.gather(*tuple(service.server._tasks), return_exceptions=True)
            await service.close()
        assert current._closed
        assert canary._closed
        assert not service.server._connections
        assert not service.server._peers
        assert not service.server._cleanups
        with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as reopened:
            recovered = tuple(
                entry
                for entry in reopened.replay()
                if type(entry.record) is VersionStatusConsumptionRecordV1
            )
            assert recovered == consumed

    asyncio.run(run())


def test_failed_actual_hello_echo_never_notifies_or_publishes_current_status(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        settings = factory_data._settings(tmp_path, monkeypatch)
        clock = ManualClock(records.AT_NS, NS_PER_S)
        _installation_bytes(tmp_path, clock, monkeypatch)
        service = brain.production_brain(settings, clock, factory_data.Log())
        original = native._BrainChannel.write
        failure = OSError("synthetic failed HELLO echo")

        async def fail_echo(channel: native._BrainChannel, raw: bytes) -> None:
            if bw.decode_frame(raw, accept=bw.LINK_VERBS_TO_RUNNER).verb is bw.LinkVerb.HELLO:
                raise failure
            await original(channel, raw)

        try:
            _human_account(service)
            await service.start()
            socket_data._peer_data(monkeypatch)
            monkeypatch.setattr(native._BrainChannel, "write", fail_echo)
            reader, writer = await asyncio.open_unix_connection(service.server._path)
            try:
                writer.write(
                    bw.encode_frame(bw.LinkFrame(bw.LinkVerb.HELLO, factory_data._hello()))
                )
                await writer.drain()
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    assert await reader.read() == b""
                    await asyncio.gather(*tuple(service.server._tasks), return_exceptions=True)
                current = service._current_status_owner
                assert current is not None
                assert not current._notified
                assert not current._attempts
                assert not service.runtime._current_status_exchanges
                assert not service.runtime._pending
                assert not service.runtime._signins
                assert not (owned_status_files / "status" / f"{P.value}.json").exists()
            finally:
                await socket_data._client_close(writer)
        finally:
            await service.close()

    asyncio.run(run())


def test_cancelled_service_close_retains_owner_cleanup_and_closes_admission_before_await(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        settings = factory_data._settings(tmp_path, monkeypatch)
        clock = ManualClock(records.AT_NS, NS_PER_S)
        _installation_bytes(tmp_path, clock, monkeypatch)
        service = brain.production_brain(settings, clock, factory_data.Log())
        entered, release = asyncio.Event(), asyncio.Event()
        original = CurrentStatusOwner.close

        async def held_close(owner: CurrentStatusOwner) -> None:
            entered.set()
            await release.wait()
            await original(owner)

        monkeypatch.setattr(CurrentStatusOwner, "close", held_close)
        closing: asyncio.Task[None] | None = None
        try:
            await service.start()
            closing = asyncio.create_task(service.close())
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await entered.wait()
            current, canary = service._current_status_owner, service._canary
            assert current is not None
            assert canary is not None
            assert current._closed
            assert canary._closed
            assert service._closed
            retained = service._closing_task
            assert retained is not None
            assert not retained.done()
            closing.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await closing
            await service.close()
            assert service._closing_task is retained
            assert retained.done()
            assert retained.result() is None
            assert service.runtime.journal._closed
            assert not service.server._writers
            assert not service.server._tasks
            assert not tuple((owned_status_files / "status").glob("*.json"))
        finally:
            release.set()
            if closing is not None:
                with suppress(asyncio.CancelledError):
                    await closing
            await service.close()

    asyncio.run(run())
