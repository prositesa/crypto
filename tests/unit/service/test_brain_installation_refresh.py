"""Live same-Core owners with explicit projection/native-peer DATA seams.

Real journals, budgets, tasks, AF_UNIX streams and channel cleanup are exercised.
Replaced projection custody/boot/mount and brn UID are synthetic unit DATA, never
UID1001, RO-mount, approved CLI, account/HOME, P0 or native authentication proof.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
from contextlib import AsyncExitStack, suppress
from dataclasses import FrozenInstanceError, replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_runtime as rt_data
from tests.unit.brain.pack_builders import ACCOUNT
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Explicit scoped pytest fixture re-export.
from tests.unit.brain.test_admin import action
from tests.unit.brain.test_admin_accounts import add, applied
from tests.unit.brain.test_budget import enabled, policy
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import test_brain_installation as projection_data
from tests.unit.service import test_brain_installation_factory as factory_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Explicit opt-in fixture for current account lineage.
from tests.unit.service.test_brain_account_context import IdentityData
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Explicit public fixture re-export for IR18.
from tests.unit.service.test_brain_account_status import (
    status_files as account_context_files,  # noqa: F401 -- Complete STATUS category in the same DATA ownership profile.
)
from trader.agent.brain import journal as journal_module
from trader.agent.brain.accounts import signin_session_id_of
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, InstallationHeldError, RuntimeRefusedError
from trader.config.secret_scan import brain_output_has_secret
from trader.sys.service import brain
from trader.sys.service import brain_account_context as account_context
from trader.sys.service import brain_installation as reader
from trader.sys.service import server as native
from trader.sys.service.brain_account_operation import AccountOperationOwner
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import (
    AdminVerb,
    AiDispatchRecord,
    BrainAdminRecord,
    NativeAiDispatch,
    SwitchReason,
)
from trader_domain.brain_specs import SPECS
from trader_domain.brain_wire import (
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
    RunnerHello,
    SignInEvent,
    SignInStart,
    SignInState,
    decode_frame,
    encode_frame,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from trader.agent.brain.runtime import Session
    from trader_domain.brain_records import JournalEntry
    from trader_domain.brain_specs import ProviderSpec
    from trader_domain.clock import Clock

_P = ProviderId.CLAUDE_CLI
_A = "d" * 64
_B = "e" * 64
_C = "f" * 64
_UTC = 1_700_000_000_000_000_000
_SIGNIN = "sgn_" + "0" * 26


class ProjectionData:
    def __init__(self, path: Path, clock: ManualClock, patch: pytest.MonkeyPatch) -> None:
        self.path, self.clock = path, clock
        self.reads: list[bytes] = []
        mount = path.with_name("mountinfo-DATA")
        mount.write_text(
            "1 2 0:3 / /run/trader-brain-installed ro - tmpfs none ro\n", encoding="utf-8"
        )
        patch.setattr(reader, "MOUNTINFO", mount)
        patch.setattr(reader, "_boot_id", lambda: projection_data._BOOT)
        patch.setattr(reader, "_time_namespace", lambda: projection_data._TIME)
        patch.setattr(reader, "_protected_projection", self.read)

    def read(self) -> bytes:
        value = self.path.read_bytes()
        self.reads.append(value)
        return value

    def publish(self, tree: str = _A, *, providers: tuple[ProviderId, ...] = (_P,)) -> bytes:
        value = projection_data._projection()
        value["published_mono_ns"] = self.clock.monotonic_ns()
        rows = copy.deepcopy(value["observations"])
        assert type(rows) is list
        retained = []
        for row in rows:
            assert type(row) is dict
            if row["provider_id"] in {p.value for p in providers}:
                row["tree_pin_sha256"] = row["tree_sha256"] = tree
                row["measured_mono_ns"] = self.clock.monotonic_ns() - 1
                retained.append(row)
        value["observations"] = retained
        raw = canonical_bytes(value) + b"\n"
        self.path.write_bytes(raw)
        return raw


def _clock() -> ManualClock:
    return ManualClock(_UTC, 1_000_000_000)


def _hello(tree: str = _A, nonce: str = "0123456789abcdef0123456789abcdef") -> RunnerHello:
    return RunnerHello(
        provider_id=_P, cli_version=SPECS[_P].version_pin, tree_sha256=tree, start_nonce=nonce
    )


def _owner(service: brain.BrainService) -> brain._InstallationOwner:
    assert service._installation is not None
    return service._installation


async def _refresh(service: brain.BrainService) -> bool:
    # Coordinate with the real owned operation; do not mistake Busy for a failure.
    owner = _owner(service)
    # Test-only finite coordination; the watcher may own another operation after a join.
    async with asyncio.timeout(5):
        while (operation := owner._operation) is not None and not operation.done():
            await asyncio.shield(operation)
    return await owner.refresh()


def _state_owners(runtime: BrainRuntime) -> tuple[object, ...]:
    return (
        runtime.journal,
        runtime.book,
        runtime.budget,
        runtime.settings,
        runtime._models,
        runtime._invocations,
        runtime._login_contexts,
        runtime._pending,
        runtime._queued,
        runtime._queue,
    )


def _peer_data(patch: pytest.MonkeyPatch) -> None:
    # Retain actual socket PID/GID/device/inode; substitute only the brn UID policy.
    original = native._brain_peer

    def peer(writer: asyncio.StreamWriter) -> tuple[int, int, int, int, int]:
        pid, _uid, gid, device, inode = original(writer)
        return pid, 1131, gid, device, inode

    patch.setattr(native, "_brain_peer", peer)


async def _connect(
    service: brain.BrainService, hello: RunnerHello
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter, asyncio.Task[None]]:
    stream, writer = await asyncio.open_unix_connection(service.server._path)
    frame = encode_frame(LinkFrame(LinkVerb.HELLO, hello))
    writer.write(frame)
    await writer.drain()
    assert await rt_frame(stream) == frame
    session = service.runtime.runner_session(hello.provider_id)
    record = service.server._connections[session.peer_uid]
    assert record[0] is session
    assert not record[2].done()
    return stream, writer, record[2]


async def rt_frame(stream: asyncio.StreamReader) -> bytes:
    from trader_domain.brain_wire import FRAME_HEADER_BYTES, frame_length  # noqa: PLC0415 -- Same fixed wire codec, no alternative protocol.

    async with asyncio.timeout(2):
        header = await stream.readexactly(FRAME_HEADER_BYTES)
        return header + await stream.readexactly(frame_length(header))


async def _client_close(
    writer: asyncio.StreamWriter, connection: asyncio.Task[None] | None = None
) -> None:
    writer.close()
    try:
        with suppress(ConnectionResetError, BrokenPipeError):
            await writer.wait_closed()
    finally:
        if connection is not None:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await asyncio.shield(connection)
            assert connection.done()


async def _close_clients(
    *clients: tuple[asyncio.StreamWriter | None, asyncio.Task[None] | None],
) -> None:
    """Close each owned client and join its exact original server borrower."""
    for writer, connection in clients:
        if writer is not None:
            await _client_close(writer, connection)


def test_snapshot_retains_and_decodes_one_exact_copy_under_aba(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = _clock()
    source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
    a, b = source.publish(_A), source.publish(_B)
    values = iter((a, b, a))
    reads: list[bytes] = []

    def observed_read() -> bytes:
        raw = next(values)
        reads.append(raw)
        return raw

    monkeypatch.setattr(reader, "_protected_projection", observed_read)
    snapshots = [reader.installed_snapshot(clock, max_age_ms=300_000) for _ in range(3)]
    assert reads == [a, b, a]
    assert [snapshot.data for snapshot in snapshots] == [a, b, a]
    assert [snapshot.specs[_P].tree_sha256 for snapshot in snapshots] == [_A, _B, _A]
    with pytest.raises(FrozenInstanceError):
        snapshots[0].data = b"forged"  # type: ignore[misc]
    with pytest.raises(TypeError):
        snapshots[0].specs[_P] = SPECS[_P]  # type: ignore[index]


def test_legacy_specs_api_delegates_once_to_the_same_snapshot_producer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = _clock()
    source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
    raw = source.publish()
    specs = reader.installed_specs(clock, max_age_ms=300_000)
    assert source.reads == [raw]
    assert specs[_P].tree_sha256 == _A
    assert replace(specs[_P], tree_sha256=None) == replace(SPECS[_P], tree_sha256=None)


@pytest.mark.usefixtures("account_context_files")
def test_cold_same_factory_owner_keeps_human_admin_then_accepts_later_projection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        settings = factory_data._settings(tmp_path, monkeypatch)
        _peer_data(monkeypatch)
        service = brain.production_brain(settings, clock, factory_data.Log())
        writer: asyncio.StreamWriter | None = None
        connection: asyncio.Task[None] | None = None
        try:
            await service.start()
            assert service.runtime.available is True
            assert service.runtime._specs[_P].tree_sha256 is None
            current = factory_data._status(service)
            assert service.admin is not None
            reply = service.admin.handle(
                aw.AdminWriteV2(
                    v=2,
                    request_id="refresh-human-model-DATA",
                    verb=AdminVerb.ROLES_SET,
                    device_id="fixture-device",
                    provider_id=_P,
                    if_settings_sha256=current.settings_sha256,
                    changes=(
                        aw.SettingChangeV2(
                            key="provider.claude_cli.models.forecaster", value="opus"
                        ),
                    ),
                )
            )
            assert type(reply) is aw.AdminStateV2
            assert reply.state == "APPLIED"
            assert service.runtime._models[_P, "forecaster"] == "opus"
            held = _state_owners(service.runtime)
            source.publish()
            assert await _refresh(service) is True
            stream, writer, connection = await _connect(service, _hello())
            assert stream.at_eof() is False
            assert service.runtime.runner_session(_P).hello.tree_sha256 == _A
            assert all(
                left is right
                for left, right in zip(held, _state_owners(service.runtime), strict=True)
            )
            assert service.runtime._canaries == set()
            await _client_close(writer, connection)
        finally:
            try:
                await _close_clients((writer, connection))
            finally:
                await service.close()
        assert _owner(service)._closed is True
        assert _owner(service)._task is None
        assert _owner(service)._operation is None

    asyncio.run(run())


@pytest.mark.usefixtures("account_context_files")
def test_changed_pin_retires_exact_real_writer_and_task_before_fresh_hello(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        settings = factory_data._settings(tmp_path, monkeypatch)
        _peer_data(monkeypatch)
        service = brain.production_brain(settings, clock, factory_data.Log())
        writer: asyncio.StreamWriter | None = None
        connection: asyncio.Task[None] | None = None
        writer2: asyncio.StreamWriter | None = None
        connection2: asyncio.Task[None] | None = None
        try:
            await service.start()
            stream, writer, connection = await _connect(service, _hello())
            session = service.runtime.runner_session(_P)
            record = service.server._connections[1131]
            owners = _state_owners(service.runtime)
            source.publish(_B)
            await _refresh(service)
            async with asyncio.timeout(2):
                assert await stream.read() == b""
            assert record[2].done() is True
            assert record[1].writer.is_closing() is True
            assert record[1].writer not in service.server._writers
            assert 1131 not in service.server._peers
            assert _P not in service.runtime._sessions
            assert service.runtime._specs[_P].tree_sha256 == _B
            assert all(
                left is right
                for left, right in zip(owners, _state_owners(service.runtime), strict=True)
            )
            await _client_close(writer, connection)
            stream2, writer2, connection2 = await _connect(
                service, _hello(_B, "fedcba9876543210fedcba9876543210")
            )
            assert service.runtime.runner_session(_P) is not session
            assert stream2.at_eof() is False
            assert service.runtime._reports == {}
            assert service.runtime._canaries == set()
            await _client_close(writer2, connection2)
        finally:
            try:
                await _close_clients((writer, connection), (writer2, connection2))
            finally:
                await service.close()

    asyncio.run(run())


@pytest.mark.usefixtures("account_context_files")
@pytest.mark.parametrize("mutation", ["different", "missing"])
def test_source_change_during_actual_session_retirement_never_commits_old_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        settings = factory_data._settings(tmp_path, monkeypatch)
        _peer_data(monkeypatch)
        service = brain.production_brain(settings, clock, factory_data.Log())
        entered, release = asyncio.Event(), asyncio.Event()
        original = service.server.retire_installation_sessions
        committed: list[str | None] = []
        commit = service.runtime._installation_commit

        async def interleaved(
            sessions: tuple[Session, ...], *, owner: native.BrainServer.InstallationOwner
        ) -> None:
            entered.set()
            await release.wait()
            await original(
                sessions, owner=owner
            )  # Actual native stream/task cleanup, never a fake result.

        def capture(
            owner: brain._InstallationOwner,
            specs: Mapping[ProviderId, ProviderSpec],
            providers: frozenset[ProviderId],
        ) -> None:
            committed.append(specs[_P].tree_sha256)
            commit(owner, specs, providers)

        writer: asyncio.StreamWriter | None = None
        connection: asyncio.Task[None] | None = None
        try:
            await service.start()
            stream, writer, connection = await _connect(service, _hello())
            monkeypatch.setattr(service.server, "retire_installation_sessions", interleaved)
            monkeypatch.setattr(service.runtime, "_installation_commit", capture)
            source.publish(_B)
            refresh = asyncio.create_task(_refresh(service))
            async with asyncio.timeout(2):
                await entered.wait()
            if mutation == "different":
                source.publish(_C)
            else:
                source.path.unlink()
            assert await _owner(service).refresh() is False  # Busy cannot race another commit.
            release.set()
            assert await refresh is False
            assert _B not in committed
            assert service.runtime._specs[_P].tree_sha256 != _B
            async with asyncio.timeout(2):
                assert await stream.read() == b""
            await _client_close(writer, connection)
        finally:
            release.set()
            try:
                await _close_clients((writer, connection))
            finally:
                await service.close()

    asyncio.run(run())


def _runtime_service(
    tmp_path: Path, clock: ManualClock, *, legacy_activation: bool = True
) -> brain.BrainService:
    # Actual queue/journal/budget owners, legacy synthetic channel transport only.
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    journal = BrainJournal.open(directory, clock, state_digest=provider_state_digest)
    if legacy_activation:
        enabled(journal, clock)
        rt_data.activation(journal, clock)
    specs = {p: replace(spec, tree_sha256=None) for p, spec in SPECS.items()}
    specs[_P] = replace(SPECS[_P], tree_sha256=_A)
    runtime = BrainRuntime(
        journal,
        clock,
        policy(),
        specs,
        {(_P, "forecaster"): old.MODEL},
        prompt_guard=lambda _text: False,
        output_guard=brain_output_has_secret,
        charter_hash=None,
    )
    endpoint = tmp_path / "brain-link"
    endpoint.mkdir(mode=0o710)
    service = brain.BrainService(
        runtime,
        native.BrainServer(runtime, path=endpoint / "brain.sock", socket_gid=os.getegid()),
        journal,
        factory_data.Log(),
    )
    service._bind_installation()
    # PR196: installation admission needs the actual recovered account-operation owner
    # (_InstallationOwner._provider_idle) and the original factory's empty-registry baseline;
    # bind both on the same journal and clock, as production_brain does.
    operations = AccountOperationOwner(
        runtime, account_context.AccountContextPublisher(journal, clock, IdentityData())
    )
    operations.recover()
    runtime.bind_account_operation_retirement(operations)
    installation = service._installation
    assert installation is not None
    installation.initialize()
    return service


async def _current_session(
    owner: status_data.StatusOwnerData, channel: rt_data.Channel
) -> status_data.CompletedData:
    """Same genuine fixture flow, bound to this test's actual A-tree HELLO DATA."""
    runtime, controller = owner.runtime, owner.controller
    session = runtime.attach(1131, _hello(), channel)
    account = add(controller)
    applied(
        controller.handle(
            action(AdminVerb.ACCOUNT_ACTIVATE, account=account, reason=SwitchReason.OTHER)
        )
    )
    enabled_reply = controller.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="refresh-current-DATA",
            verb=AdminVerb.PROVIDER_ENABLE,
            device_id="synthetic-portal-device",
            provider_id=_P,
            if_settings_sha256=controller._files.current_digest,
            changes=(),
        )
    )
    assert type(enabled_reply) is aw.AdminStateV2
    assert enabled_reply.state == "APPLIED"
    reply = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
    sid = reply.session_id
    assert sid is not None
    await runtime._flush()
    async with asyncio.timeout(2):
        start = await channel.sent.get()
    assert start.verb is LinkVerb.SIGNIN_START
    assert type(start.body) is SignInStart
    assert (start.body.session_id, start.body.account_id) == (sid, account)
    await owner.report_current(session, sid, account, channel)
    runtime.signin_event(
        session,
        SignInEvent(
            session_id=sid,
            provider_id=_P,
            account_id=account,
            state=SignInState.DONE_OK,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        ),
    )
    runtime.check_context_retirement()
    assert not (owner.root / "status" / f"{_P.value}.json").exists()
    assert not (owner.root / "login" / f"{_P.value}.json").exists()
    return status_data.CompletedData(session, account)


async def _close_status_borrower(
    service: brain.BrainService,
    session: Session | None,
    contexts: AsyncExitStack,
) -> None:
    """Retire the fixture's Channel before installation, then release borrowed context files."""
    try:
        if session is not None:
            before_pending = tuple(service.runtime._pending)
            service.runtime.detach(session)
            assert tuple(service.runtime._pending) == before_pending
            assert service.runtime._sessions.get(_P) is not session
    finally:
        try:
            await service.close()
        finally:
            await contexts.aclose()


def test_transient_hold_preserves_queue_debit_pending_result_and_cancel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owned_status_files: Path
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        service = _runtime_service(tmp_path, clock, legacy_activation=False)
        setup = AsyncExitStack()
        session: Session | None = None
        try:
            runtime = service.runtime
            channel = rt_data.Channel(runtime.journal)
            owner_data = await setup.enter_async_context(
                status_data.owned_runtime(runtime, owned_status_files, tmp_path)
            )
            completed = await _current_session(owner_data, channel)
            session = completed.session
            ACCOUNT = completed.account  # noqa: N806 -- Exact original report payload, local generated input only.
            runtime.status(
                session,
                ProviderStatusReport(
                    provider_id=_P,
                    account_id=ACCOUNT,
                    installed=True,
                    cli_version=SPECS[_P].version_pin,
                    tree_sha256=_A,
                    version_ok=True,
                    signed_in=True,
                    auth_method="oauth",
                    reason=None,
                    observed_utc_ns=clock.now_utc_ns(),
                ),
            )
            await runtime.start()
            first = completed.probe(clock)
            future1 = runtime.submit(first)
            async with asyncio.timeout(2):
                await channel.sent.get()
            debit_count = sum(type(e.record) is AiDispatchRecord for e in runtime.journal.replay())
            source.path.unlink()
            second = completed.probe(clock, 1)
            future2 = runtime.submit(second)
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            assert second.request.request_id in runtime._queued
            assert future2.done() is False
            assert (
                sum(type(e.record) is AiDispatchRecord for e in runtime.journal.replay())
                == debit_count
            )
            assert runtime.available is True
            assert first.request.request_id in runtime._pending
            await runtime.cancel(first.request.request_id)
            async with asyncio.timeout(2):
                cancellation = await channel.sent.get()
            assert cancellation.verb is LinkVerb.CALL_CANCEL
            runtime.receive(session, rt_data.answer(clock, first))
            assert first.request.request_id not in runtime._pending
            error1 = future1.exception()
            assert type(error1) is RuntimeRefusedError
            assert error1.code == "CANCEL_REQUESTED"
            assert future2.done() is False
            await runtime.cancel(second.request.request_id)
            error2 = future2.exception()
            assert type(error2) is RuntimeRefusedError
            assert error2.code == "CANCEL_REQUESTED"
            assert (
                sum(type(e.record) is AiDispatchRecord for e in runtime.journal.replay())
                == debit_count
            )
        finally:
            await _close_status_borrower(service, session, setup)

    asyncio.run(run())


def test_popped_outbox_send_is_not_quiescent_and_cleanup_frame_still_drains(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        service = _runtime_service(tmp_path, clock)
        entered, release = asyncio.Event(), asyncio.Event()

        class Channel:
            async def send(self, _frame: LinkFrame) -> None:
                entered.set()
                await release.wait()

        session = service.runtime.attach(1131, _hello(), Channel())
        service.runtime.signout(_P, ACCOUNT)
        flushing = asyncio.create_task(service.runtime._flush())
        try:
            await entered.wait()
            assert not service.runtime._outbox
            source.publish(_B)
            with pytest.raises(InstallationHeldError):
                _owner(service).check(_P)
            assert (
                service.runtime._installation_quiescent(_owner(service), frozenset({_P})) is False
            )
            assert await _refresh(service) is False
            assert service.runtime._specs[_P].tree_sha256 == _A
            release.set()
            await flushing
            assert service.runtime._sending == {}
        finally:
            release.set()
            await asyncio.gather(flushing, return_exceptions=True)
            service.runtime.detach(session)
            assert service.runtime._sessions.get(_P) is not session
            await service.close()

    asyncio.run(run())


@pytest.mark.usefixtures("account_context_files")
def test_foreign_and_stale_session_cannot_close_the_current_owned_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        settings = factory_data._settings(tmp_path, monkeypatch)
        _peer_data(monkeypatch)
        service = brain.production_brain(settings, clock, factory_data.Log())
        writer: asyncio.StreamWriter | None = None
        connection: asyncio.Task[None] | None = None
        writer2: asyncio.StreamWriter | None = None
        connection2: asyncio.Task[None] | None = None
        try:
            await service.start()
            stream, writer, connection = await _connect(service, _hello())
            session = service.runtime.runner_session(_P)
            record = service.server._connections[1131]
            foreign = replace(session, hello=_hello(_B))
            with pytest.raises(RuntimeRefusedError, match="CORE_INSTALLATION_OWNER_REQUIRED"):
                await service.server.retire_installation_sessions((session,), owner=object())  # type: ignore[arg-type]
            with pytest.raises(RuntimeRefusedError, match="BRAIN_SESSION_RETIREMENT_REFUSED"):
                await service.server.retire_installation_sessions(
                    (session, foreign), owner=_owner(service)
                )
            assert record[2].done() is False
            assert record[1].writer.is_closing() is False
            assert stream.at_eof() is False
            source.publish(_B)
            await _refresh(service)
            await _client_close(writer, connection)
            stream2, writer2, connection2 = await _connect(service, _hello(_B))
            current = service.runtime.runner_session(_P)
            with pytest.raises(RuntimeRefusedError, match="BRAIN_SESSION_RETIREMENT_REFUSED"):
                await service.server.retire_installation_sessions((session,), owner=_owner(service))
            assert current is not session
            assert service.runtime.runner_session(_P) is current
            assert stream2.at_eof() is False
            assert service.server._connections[1131][2].done() is False
            await _client_close(writer2, connection2)
        finally:
            try:
                await _close_clients((writer, connection), (writer2, connection2))
            finally:
                await service.close()

    asyncio.run(run())


@pytest.mark.usefixtures("account_context_files")
def test_real_periodic_watcher_uses_same_clock_and_ceiling_without_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        settings = factory_data._settings(tmp_path, monkeypatch)
        calls: list[tuple[Clock, int]] = []
        snapshot = reader.installed_snapshot

        def capture(owner_clock: Clock, *, max_age_ms: int) -> reader.InstallationSnapshot:
            calls.append((owner_clock, max_age_ms))
            return snapshot(owner_clock, max_age_ms=max_age_ms)

        monkeypatch.setattr(brain, "installed_snapshot", capture)
        service = brain.production_brain(settings, clock, factory_data.Log())
        same_runtime = service.runtime
        committed = asyncio.Event()
        commit = service.runtime._installation_commit

        def observed_commit(
            owner: brain._InstallationOwner,
            specs: Mapping[ProviderId, ProviderSpec],
            providers: frozenset[ProviderId],
        ) -> None:
            commit(owner, specs, providers)
            if _P in providers:
                committed.set()  # Observe the actual commit; never supplies readiness.

        monkeypatch.setattr(service.runtime, "_installation_commit", observed_commit)
        try:
            await service.start()
            assert service.runtime._specs[_P].tree_sha256 is None
            source.publish()
            async with asyncio.timeout(3):
                await committed.wait()
            assert service.runtime is same_runtime
            assert service.runtime._specs[_P].tree_sha256 == _A
            assert calls
            assert all(owner_clock is clock and age == 300_000 for owner_clock, age in calls)
            assert _owner(service)._task is not None
        finally:
            await service.close()
        reads = len(source.reads)
        await asyncio.sleep(0)
        with pytest.raises(InstallationHeldError):
            _owner(service).check(_P)
        assert len(source.reads) == reads
        assert service.runtime.available is False
        assert _owner(service)._operation is None
        assert _owner(service)._task is None

    asyncio.run(run())


@pytest.mark.usefixtures("account_context_files")
@pytest.mark.parametrize("absence", ["expired", "missing", "corrupt", "unexpected"])
def test_real_admission_rechecks_source_before_periodic_wake_and_recovers_only_hold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, absence: str
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        service = brain.production_brain(
            factory_data._settings(tmp_path, monkeypatch), clock, factory_data.Log()
        )
        held = _state_owners(service.runtime)
        session: Session | None = None
        unexpected = RuntimeError("synthetic reader implementation failure")

        def fail() -> bytes:
            raise unexpected

        try:
            if absence == "expired":
                clock.advance_ns(300_001_000_000)
            elif absence == "missing":
                source.path.unlink()
            elif absence == "corrupt":
                source.path.write_bytes(b"{}\n")
            else:
                monkeypatch.setattr(reader, "_protected_projection", fail)
            with pytest.raises(InstallationHeldError):
                service.runtime.attach(1131, _hello(), factory_data.NoSendChannel())
            assert service.runtime.available is True
            assert service.runtime._broken is False
            assert service.runtime._sessions == {}
            assert not any(
                type(e.record) is AiDispatchRecord for e in service.runtime.journal.replay()
            )
            if absence == "unexpected":
                assert _owner(service).last_failure is unexpected
            monkeypatch.setattr(reader, "_protected_projection", source.read)
            source.publish()
            assert await _refresh(service) is True
            session = service.runtime.attach(1131, _hello(), factory_data.NoSendChannel())
            assert session.hello.tree_sha256 == _A
            assert all(
                left is right
                for left, right in zip(held, _state_owners(service.runtime), strict=True)
            )
            assert service.runtime.available is True
        finally:
            if session is not None:
                service.runtime.detach(session)
                assert service.runtime._sessions.get(_P) is not session
            await service.close()

    asyncio.run(run())


@pytest.mark.usefixtures("account_context_files")
@pytest.mark.parametrize("debt", ["broken", "context-retirement"])
def test_valid_projection_cannot_heal_existing_owner_or_context_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, debt: str
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        service = brain.production_brain(
            factory_data._settings(tmp_path, monkeypatch), clock, factory_data.Log()
        )
        try:
            service.runtime.refuse_configuration()
            if debt == "context-retirement":
                # Declared preexisting latched-debt DATA, not a real corruption proof.
                service.runtime._login_context_failed = True
            source.publish(_B)
            await _refresh(service)
            assert service.runtime._broken is True
            assert service.runtime.available is False
            if debt == "context-retirement":
                with pytest.raises(
                    RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"
                ):
                    service.runtime.check_context_retirement()
            assert service.runtime._canaries == set()
        finally:
            if debt == "context-retirement":
                with pytest.raises(
                    RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"
                ):
                    await service.close()
            else:
                await service.close()

    asyncio.run(run())


def test_source_lost_after_real_durable_reserve_never_sends_or_refunds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owned_status_files: Path
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        service = _runtime_service(tmp_path, clock, legacy_activation=False)
        setup = AsyncExitStack()
        session: Session | None = None
        try:
            runtime = service.runtime
            channel = rt_data.Channel(runtime.journal)
            owner_data = await setup.enter_async_context(
                status_data.owned_runtime(runtime, owned_status_files, tmp_path)
            )
            completed = await _current_session(owner_data, channel)
            session = completed.session
            ACCOUNT = completed.account  # noqa: N806 -- Exact original report payload, local generated input only.
            runtime.status(
                session,
                ProviderStatusReport(
                    provider_id=_P,
                    account_id=ACCOUNT,
                    installed=True,
                    cli_version=SPECS[_P].version_pin,
                    tree_sha256=_A,
                    version_ok=True,
                    signed_in=True,
                    auth_method="oauth",
                    reason=None,
                    observed_utc_ns=clock.now_utc_ns(),
                ),
            )
            reserve = runtime.budget.reserve

            def reserve_then_lose(record: NativeAiDispatch) -> NativeAiDispatch:
                committed = reserve(record)  # Real journal/fsync precedes the source loss.
                source.path.unlink()
                return committed

            monkeypatch.setattr(runtime.budget, "reserve", reserve_then_lose)
            await runtime.start()
            job = completed.probe(clock)
            future = runtime.submit(job)
            with pytest.raises(RuntimeRefusedError, match="DELIVERY_UNCERTAIN"):
                await future
            assert channel.sent.empty()
            assert job.request.request_id in runtime._pending
            assert sum(type(e.record) is AiDispatchRecord for e in runtime.journal.replay()) == 1
            assert runtime._sending == {}
        finally:
            await _close_status_borrower(service, session, setup)

    asyncio.run(run())


def test_held_queued_signin_start_cannot_block_its_real_cancel_relay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        service = _runtime_service(tmp_path, clock)
        channel = rt_data.Channel(service.runtime.journal)
        session = service.runtime.attach(1131, _hello(), channel)
        try:
            service.runtime.signin_start(_SIGNIN, _P, ACCOUNT)
            source.path.unlink()
            await service.runtime._flush()
            assert channel.sent.empty()
            assert len(service.runtime._outbox) == 1
            service.runtime.signin_cancel(_P, _SIGNIN)
            await service.runtime._flush()
            cancellation = channel.sent.get_nowait()
            assert cancellation.verb is LinkVerb.SIGNIN_CANCEL
            assert channel.sent.empty()
            assert not service.runtime._outbox
            view = service.runtime.signin_view(_SIGNIN)
            assert view is not None
            assert view.state is SignInState.CANCELLED
        finally:
            service.runtime.detach(session)
            assert service.runtime._sessions.get(_P) is not session
            await service.close()

    asyncio.run(run())


async def _close_while_retirement_blocked(
    service: brain.BrainService,
    refresh: asyncio.Task[bool],
    owned_task: asyncio.Task[None],
    release: asyncio.Event,
    checkpoints: list[str],
    patch: pytest.MonkeyPatch,
) -> None:
    close_entered = asyncio.Event()
    installation = _owner(service)
    original_begin_close = installation.begin_close

    def begin_close() -> None:
        original_begin_close()
        close_entered.set()

    patch.setattr(installation, "begin_close", begin_close)
    closing = asyncio.create_task(service.close())
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await close_entered.wait()
        assert not closing.done()
        assert not refresh.done()
        assert not owned_task.done()
        assert checkpoints == []
    except BaseException as primary:
        release.set()
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await asyncio.shield(closing)
        except BaseException as cleanup:
            raise primary from cleanup
        raise
    else:
        release.set()
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await asyncio.shield(closing)


@pytest.mark.usefixtures("account_context_files")
def test_close_joins_owned_refresh_and_native_channels_before_journal_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        settings = factory_data._settings(tmp_path, monkeypatch)
        _peer_data(monkeypatch)
        service = brain.production_brain(settings, clock, factory_data.Log())
        entered, release = asyncio.Event(), asyncio.Event()
        original_retire = service.server.retire_installation_sessions
        journal_close = service.runtime.journal.close
        checkpoints: list[str] = []

        async def interleaved(
            sessions: tuple[Session, ...], *, owner: native.BrainServer.InstallationOwner
        ) -> None:
            entered.set()
            await release.wait()
            await original_retire(sessions, owner=owner)

        def close_journal() -> None:
            assert _owner(service)._closed is True
            assert _owner(service)._operation is None
            assert _owner(service)._task is None
            assert not service.server._writers
            assert not service.server._connections
            checkpoints.append("owned-refresh-and-channels-closed")
            journal_close()

        await service.start()
        stream, writer, connection = await _connect(service, _hello())
        monkeypatch.setattr(service.server, "retire_installation_sessions", interleaved)
        monkeypatch.setattr(service.runtime.journal, "close", close_journal)
        source.publish(_B)
        refresh = asyncio.create_task(_refresh(service))
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await entered.wait()
            await _close_while_retirement_blocked(
                service, refresh, connection, release, checkpoints, monkeypatch
            )
            assert connection.done() is True
            assert checkpoints == ["owned-refresh-and-channels-closed"]
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                assert await stream.read() == b""
            reads = len(source.reads)
            await asyncio.sleep(0)
            assert len(source.reads) == reads
        finally:
            release.set()
            await asyncio.gather(refresh, return_exceptions=True)
            try:
                await _client_close(writer, connection)
            finally:
                await service.close()

    asyncio.run(run())


def test_unbound_none_is_never_an_installation_owner_capability(tmp_path: Path) -> None:
    async def run() -> None:
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        clock = _clock()
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            specs = {p: replace(spec, tree_sha256=None) for p, spec in SPECS.items()}
            runtime = BrainRuntime(
                journal,
                clock,
                policy(),
                specs,
                {},
                prompt_guard=lambda _text: False,
                output_guard=brain_output_has_secret,
                charter_hash=None,
            )
            server = native.BrainServer(
                runtime, path=tmp_path / "brain.sock", socket_gid=os.getegid()
            )
            try:
                with pytest.raises(RuntimeRefusedError, match="CORE_INSTALLATION_OWNER_REQUIRED"):
                    runtime._installation_commit(None, specs, frozenset())  # type: ignore[arg-type]
                with pytest.raises(RuntimeRefusedError, match="CORE_INSTALLATION_OWNER_REQUIRED"):
                    server.installation_quiescent((), owner=None)  # type: ignore[arg-type]
                with pytest.raises(RuntimeRefusedError, match="CORE_INSTALLATION_OWNER_REQUIRED"):
                    await server.retire_installation_sessions((), owner=None)  # type: ignore[arg-type]
                assert runtime._specs == specs
            finally:
                await runtime.close()
                await server.close()

    asyncio.run(run())


@pytest.mark.parametrize("absence", ["missing", "expired"])
def test_transient_absence_and_same_pin_restoration_keep_sent_signin_owned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, absence: str
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        service = _runtime_service(tmp_path, clock)
        runtime = service.runtime
        _peer_data(monkeypatch)
        await service.server.start()
        stream, writer, connection = await _connect(service, _hello())
        session = runtime.runner_session(_P)
        record = service.server._connections[1131]
        try:
            runtime.signin_start(_SIGNIN, _P, ACCOUNT)
            await runtime._flush()
            assert (
                decode_frame(await rt_frame(stream), accept=frozenset({LinkVerb.SIGNIN_START})).verb
                is LinkVerb.SIGNIN_START
            )
            if absence == "missing":
                source.path.unlink()
            else:
                clock.advance_ns(300_001_000_000)
            with pytest.raises(InstallationHeldError):
                runtime.check_signin_start(_P)
            assert await _refresh(service) is False
            assert record[1].writer.is_closing() is False
            assert record[2].done() is False
            assert runtime.runner_session(_P) is session
            source.publish()
            assert await _refresh(service) is True
            assert runtime.runner_session(_P) is session
            assert record[2].done() is False
            view = runtime.signin_view(_SIGNIN)
            assert view is not None
            assert view.state is SignInState.STARTING
            # Same-pin freshness restores admission, never a successful identity.
            assert runtime._installation_holds.isdisjoint({_P})
            runtime.signin_cancel(_P, _SIGNIN)
            await runtime._flush()
            assert (
                decode_frame(
                    await rt_frame(stream), accept=frozenset({LinkVerb.SIGNIN_CANCEL})
                ).verb
                is LinkVerb.SIGNIN_CANCEL
            )
            view = runtime.signin_view(_SIGNIN)
            assert view is not None
            assert view.state is SignInState.CANCELLED
            assert runtime.runner_session(_P) is session
        finally:
            await _client_close(writer, connection)
            await service.close()

    asyncio.run(run())


def test_changed_pin_revokes_only_unsent_held_start_after_exact_channel_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        service = _runtime_service(tmp_path, clock)
        runtime = service.runtime
        retired: list[tuple[ProviderId, str, bool]] = []

        class RetirerData:
            # Records the real detach callback, not production file custody proof.
            @property
            def clock(self) -> Clock:
                return runtime.clock

            def retire_login(self, provider: ProviderId, session_id: str) -> None:
                retired.append((provider, session_id, record[1].writer.is_closing()))

        runtime.bind_login_contexts(RetirerData())
        _peer_data(monkeypatch)
        await service.server.start()
        stream, writer, connection = await _connect(service, _hello())
        record = service.server._connections[1131]
        try:
            runtime.signin_start(_SIGNIN, _P, ACCOUNT)
            source.publish(_B)
            await runtime._flush()
            assert len(runtime._outbox) == 1
            assert runtime._signin_delivery == set()
            assert retired == []
            assert await _refresh(service) is True
            async with asyncio.timeout(2):
                assert await stream.read() == b""  # No START was delivered.
            assert record[2].done() is True
            assert retired == [(_P, _SIGNIN, True)]
            assert runtime.signin_view(_SIGNIN) is None
            assert not runtime._outbox
            assert runtime._specs[_P].tree_sha256 == _B
            assert runtime._canaries == set()
        finally:
            await _client_close(writer, connection)
            await service.close()

    asyncio.run(run())


def test_changed_pin_waits_for_sent_signin_but_verifying_is_not_physical_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        service = _runtime_service(tmp_path, clock)
        runtime = service.runtime
        _peer_data(monkeypatch)
        await service.server.start()
        stream, writer, connection = await _connect(service, _hello())
        session = runtime.runner_session(_P)
        record = service.server._connections[1131]
        received = asyncio.Event()
        actual_event = runtime.signin_event

        def observe_event(owner: Session, event: SignInEvent) -> None:
            actual_event(owner, event)
            received.set()

        monkeypatch.setattr(runtime, "signin_event", observe_event)
        try:
            runtime.signin_start(_SIGNIN, _P, ACCOUNT)
            await runtime._flush()
            assert (
                decode_frame(await rt_frame(stream), accept=frozenset({LinkVerb.SIGNIN_START})).verb
                is LinkVerb.SIGNIN_START
            )
            source.publish(_B)
            assert await _refresh(service) is False
            assert runtime._specs[_P].tree_sha256 == _A
            assert runtime.runner_session(_P) is session
            assert record[2].done() is False
            # Authored synthetic R7-terminal event, no actual CLI-cleanup assertion.
            event = SignInEvent(
                session_id=_SIGNIN,
                provider_id=_P,
                account_id=ACCOUNT,
                state=SignInState.VERIFYING,
                url=None,
                user_code=None,
                needs_paste=False,
                expires_utc_ns=None,
                reason=None,
            )
            writer.write(encode_frame(LinkFrame(LinkVerb.SIGNIN_EVENT, event)))
            await writer.drain()
            async with asyncio.timeout(2):
                await received.wait()
            view = runtime.signin_view(_SIGNIN)
            assert view is not None
            assert view.state is SignInState.VERIFYING
            assert await _refresh(service) is True
            async with asyncio.timeout(2):
                assert await stream.read() == b""
            assert record[2].done() is True
            assert runtime._specs[_P].tree_sha256 == _B
            assert view.state is SignInState.VERIFYING
            assert runtime._canaries == set()
        finally:
            await _client_close(writer, connection)
            await service.close()

    asyncio.run(run())


async def _ir18_recover_fresh_signin(
    service: brain.BrainService,
    source: ProjectionData,
    channel: rt_data.Channel,
    account: str,
    old_sid: str,
    root: Path,
) -> None:
    # A new actual journal tip mints a distinct SID; no old START is replayed.
    source.publish()
    assert service.admin is not None
    tip = service.runtime.journal.tip
    retried = applied(service.admin.handle(action(AdminVerb.SIGNIN_START, account=account)))
    assert retried.session_id == signin_session_id_of(_P, account, tip)
    assert retried.session_id != old_sid
    permit = root / "login" / f"{_P.value}.json"
    value = json.loads(permit.read_bytes())
    assert value["core_signin_session_id"] == retried.session_id
    await service.runtime._flush()
    frame = channel.sent.get_nowait()
    assert frame.verb is LinkVerb.SIGNIN_START
    assert type(frame.body) is SignInStart
    assert frame.body.session_id == retried.session_id
    assert channel.sent.empty()
    assert retried.session_id is not None
    service.runtime.signin_cancel(_P, retried.session_id)
    assert not permit.exists()
    await service.runtime._flush()
    assert channel.sent.get_nowait().verb is LinkVerb.SIGNIN_CANCEL
    assert channel.sent.empty()


class _Ir18Withdrawal:
    """Withdraw actual source around real fsync/publication; never replace its receipt."""

    def __init__(
        self,
        service: brain.BrainService,
        source: ProjectionData,
        account: str,
        root: Path,
        withdrawal: str,
    ) -> None:
        assert service.admin is not None
        publisher = service.admin._contexts
        assert type(publisher) is account_context.AccountContextPublisher
        assert service.runtime._login_contexts is publisher
        self.runtime, self.publisher, self.source = service.runtime, publisher, source
        self.account, self.withdrawal = account, withdrawal
        self.sid = signin_session_id_of(_P, account, self.runtime.journal.tip)
        self.permit = root / "login" / f"{_P.value}.json"
        self.phases: list[str] = []
        self.armed = True
        self.actual_sync, self.actual_publish = journal_module._sync, publisher.publish_login

    def sync(self, fd: int) -> None:
        self.actual_sync(fd)  # Actual fsync exactly once before withdrawing source.
        if (
            self.armed
            and self.withdrawal == "after-admin-fsync"
            and fd == self.runtime.journal._file_fd
        ):
            self.source.path.unlink()
            self.armed = False
            self.phases.append("source-withdrawn-after-actual-admin-fsync")

    def publish(
        self,
        start: SignInStart,
        runner: Session,
        account_add: JournalEntry,
        signin_admin: JournalEntry,
        *,
        mint_tip: str,
        deadline_utc_ns: int | None = None,
    ) -> account_context.PublishedContext:
        receipt = self.actual_publish(
            start,
            runner,
            account_add,
            signin_admin,
            mint_tip=mint_tip,
            deadline_utc_ns=deadline_utc_ns,
        )
        if self.armed and self.withdrawal == "after-context-publication":
            value = json.loads(self.permit.read_bytes())
            assert value["core_signin_session_id"] == self.sid == start.session_id
            assert value["signin_admin_record_hash"] == signin_admin.record_hash
            self.source.path.unlink()
            self.armed = False
            self.phases.append("source-withdrawn-after-real-context-publication")
        return receipt

    def check_refusal(
        self, reply: aw.AdminReply, session: Session, channel: rt_data.Channel
    ) -> None:
        assert type(reply) is aw.AdminRefusedV2
        assert self.phases == [
            "source-withdrawn-after-actual-admin-fsync"
            if self.withdrawal == "after-admin-fsync"
            else "source-withdrawn-after-real-context-publication"
        ]
        record = self.runtime.journal.replay()[-1].record
        assert type(record) is BrainAdminRecord
        assert record.verb is AdminVerb.SIGNIN_START
        assert record.account_id == self.account
        assert self.runtime.available is True  # Baseline pre-mint wrongly latches broken.
        assert self.runtime._broken is False
        assert self.runtime.runner_session(_P) is session
        self.runtime.check_context_retirement()
        assert self.publisher._failed is False
        assert self.runtime.signin_view(self.sid) is None
        assert not self.runtime._outbox
        assert channel.sent.empty()
        assert not self.permit.exists()  # Baseline post-mint leaves actual unowned permit.
        assert not any(type(e.record) is AiDispatchRecord for e in self.runtime.journal.replay())


@pytest.mark.parametrize("withdrawal", ["after-admin-fsync", "after-context-publication"])
@pytest.mark.usefixtures("account_context_files")
def test_real_signin_source_withdrawal_keeps_health_and_no_unowned_permit(
    files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    withdrawal: str,
) -> None:
    async def run() -> None:
        clock = _clock()
        source = ProjectionData(tmp_path / "projection-DATA.json", clock, monkeypatch)
        source.publish()
        monkeypatch.setattr(brain, "installation_boot_id", lambda: projection_data._BOOT)
        monkeypatch.setattr(brain, "installation_clock_domain", lambda: projection_data._TIME)
        service = brain.production_brain(
            factory_data._settings(tmp_path, monkeypatch), clock, factory_data.Log()
        )
        assert service.admin is not None
        admin, runtime = service.admin, service.runtime
        account = add(admin)  # Actual Admin/journal; HUMAN metadata is synthetic DATA.
        channel = rt_data.Channel(runtime.journal)
        session = runtime.attach(1131, _hello(), channel)
        witness = _Ir18Withdrawal(service, source, account, files, withdrawal)
        monkeypatch.setattr(journal_module, "_sync", witness.sync)
        monkeypatch.setattr(witness.publisher, "publish_login", witness.publish)
        try:
            reply = admin.handle(action(AdminVerb.SIGNIN_START, account=account))
            witness.check_refusal(reply, session, channel)
            await _ir18_recover_fresh_signin(service, source, channel, account, witness.sid, files)
        finally:
            runtime.detach(session)
            assert runtime._sessions.get(_P) is not session
            await service.close()

    asyncio.run(run())


async def _ir18_login_fixture(
    tmp_path: Path, patch: pytest.MonkeyPatch
) -> tuple[brain.BrainService, ProjectionData, str, rt_data.Channel, Session]:
    clock = _clock()
    source = ProjectionData(tmp_path / "projection-DATA.json", clock, patch)
    source.publish()
    patch.setattr(brain, "installation_boot_id", lambda: projection_data._BOOT)
    patch.setattr(brain, "installation_clock_domain", lambda: projection_data._TIME)
    service = brain.production_brain(
        factory_data._settings(tmp_path, patch), clock, factory_data.Log()
    )
    try:
        assert service.admin is not None
        account = add(service.admin)
        channel = rt_data.Channel(service.runtime.journal)
        session = service.runtime.attach(1131, _hello(), channel)
    except BaseException:
        await service.close()
        raise
    return service, source, account, channel, session


class _Ir18CustodyWithdrawal(_Ir18Withdrawal):
    before_data: bytes
    before_inode: tuple[int, int]

    def publish(
        self,
        start: SignInStart,
        runner: Session,
        account_add: JournalEntry,
        signin_admin: JournalEntry,
        *,
        mint_tip: str,
        deadline_utc_ns: int | None = None,
    ) -> account_context.PublishedContext:
        receipt = super().publish(
            start,
            runner,
            account_add,
            signin_admin,
            mint_tip=mint_tip,
            deadline_utc_ns=deadline_utc_ns,
        )
        self.before_data = self.permit.read_bytes()
        info = self.permit.lstat()
        self.before_inode = info.st_dev, info.st_ino
        # Actual unprivileged OS denial at the real retire owner's directory open.
        self.permit.parent.chmod(0o000)
        return receipt


@pytest.mark.usefixtures("account_context_files")
def test_real_unstarted_retirement_permission_failure_latches_debt_without_start(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        assert os.geteuid() != 0  # This unit fixture requires a genuine unprivileged denial.
        service, source, account, channel, session = await _ir18_login_fixture(
            tmp_path, monkeypatch
        )
        assert service.admin is not None
        witness = _Ir18CustodyWithdrawal(
            service, source, account, files, "after-context-publication"
        )
        monkeypatch.setattr(witness.publisher, "publish_login", witness.publish)
        try:
            reply = service.admin.handle(action(AdminVerb.SIGNIN_START, account=account))
            witness.permit.parent.chmod(0o755)
            assert type(reply) is aw.AdminRefusedV2
            assert reply.code == "PENDING_OR_BROKEN"
            assert witness.permit.read_bytes() == witness.before_data
            info = witness.permit.lstat()
            assert (info.st_dev, info.st_ino) == witness.before_inode
            assert service.runtime.available is False
            assert service.runtime._broken is True
            assert service.runtime._login_context_failed is True
            assert service.runtime.signin_view(witness.sid) is None
            assert not service.runtime._outbox
            assert channel.sent.empty()
            source.publish()  # Fresh metadata cannot heal actual retirement debt.
            with pytest.raises(RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"):
                service.runtime.check_context_retirement()
            assert service.runtime.available is False
        finally:
            witness.permit.parent.chmod(0o755)
            service.runtime.detach(session)
            assert service.runtime._sessions.get(_P) is not session
            with pytest.raises(RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"):
                await service.close()

    asyncio.run(run())


@pytest.mark.usefixtures("account_context_files")
def test_unstarted_retirement_refuses_owned_sid_and_preserves_foreign_sid_permit(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        service, source, account, channel, session = await _ir18_login_fixture(
            tmp_path, monkeypatch
        )
        runtime = service.runtime
        assert service.admin is not None
        publisher = service.admin._contexts
        assert type(publisher) is account_context.AccountContextPublisher
        started = applied(service.admin.handle(action(AdminVerb.SIGNIN_START, account=account)))
        sid = started.session_id
        assert sid is not None
        path = files / "login" / f"{_P.value}.json"
        before, info = path.read_bytes(), path.lstat()
        try:
            with pytest.raises(RuntimeRefusedError, match="SIGNIN_REFUSED"):
                runtime.retire_unstarted_signin(_P, sid)
            assert path.read_bytes() == before
            health_before = runtime.available
            assert health_before is True
            runtime.check_context_retirement()
            # Deliberately foreign internal compensation input is no SID authority.
            foreign = signin_session_id_of(_P, account, runtime.journal.tip)
            assert foreign != sid
            with pytest.raises(RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"):
                runtime.retire_unstarted_signin(_P, foreign)
            assert path.read_bytes() == before
            assert (path.lstat().st_dev, path.lstat().st_ino) == (info.st_dev, info.st_ino)
            assert publisher._failed is True
            assert runtime._login_context_failed is True
            assert runtime.available is False
            view = runtime.signin_view(sid)
            assert view is not None
            assert view.state is SignInState.STARTING
            assert len(runtime._outbox) == 1
            runtime.signin_cancel(_P, sid)  # Genuine owned cleanup survives the latched debt.
            assert not path.exists()
            await runtime._flush()
            assert channel.sent.get_nowait().verb is LinkVerb.SIGNIN_CANCEL
            assert channel.sent.empty()  # The cancelled queued START was never delivered.
            source.publish()
            assert runtime.available is False
        finally:
            runtime.detach(session)
            assert runtime._sessions.get(_P) is not session
            with pytest.raises(RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"):
                await service.close()

    asyncio.run(run())
