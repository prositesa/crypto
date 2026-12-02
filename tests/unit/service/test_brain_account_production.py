"""Actual Core factory/Admin/journal/publisher with declared unit DATA seams.

The reused file fixture uses actual test uid1000 metadata, a synthetic directory
profile and real native files/fsync; no production CoreUID1001/root mount/P0
qualification follows. Runner channels, installed-tree observations and HUMAN
actions are synthetic test inputs. Only the native identity reader's leaf
observations are substituted; production still constructs its actual fixed reader
and one concrete publisher. No provider/auth/credential/HOME call occurs.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import stat
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Explicit scoped pytest fixture re-export.
from tests.unit.brain.test_admin import action
from tests.unit.brain.test_admin_accounts import add, applied
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Explicit public pytest fixture re-export requested by ownership contract.
from tests.unit.service.test_brain_account_status import (
    status_files as status_files,  # noqa: PLC0414 -- Explicit opt-in pytest fixture re-export.
)
from tests.unit.service.test_brain_installation_factory import (
    Log,
    _hello,
    _settings,
    projection_leaves,
)
from trader.agent.brain import journal as journal_module
from trader.agent.brain.accounts import AccountBook, signin_session_id_of
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.sys.service import brain
from trader.sys.service import brain_account_context as context
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile
from trader.sys.service.brain_installation import InstallationUnavailableError
from trader.sys.service.brain_packs import PackStore
from trader_domain import brain_adminwire as aw
from trader_domain.brain_records import (
    AdminVerb,
    BrainAdminRecord,
    CheckpointRecordV2,
    DayAnchorRecord,
    JournalEntry,
    ProviderBookState,
    ProviderStateRecord,
)
from trader_domain.brain_specs import SPECS
from trader_domain.brain_wire import LinkFrame, LinkVerb, SignInStart
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from trader.agent.brain.runtime import Session
    from trader.config.settings import Settings
    from trader_domain.brain_catalog import ProviderId
    from trader_domain.brain_specs import ProviderSpec
    from trader_domain.clock import Clock

_UTC = 1_700_000_000_000_000_000
_BOOT = "01234567-0123-4567-89ab-0123456789ab"
_TREE = "d" * 64


def _factory_inputs(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
) -> tuple[Settings, ManualClock, list[str]]:
    settings = _settings(tmp_path, patch)
    clock = ManualClock(_UTC, 1_000_000_000)
    measured: list[str] = []

    def observed(owner_clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId, ProviderSpec]:
        assert owner_clock is clock
        assert max_age_ms == 300000
        return {P: replace(SPECS[P], tree_sha256=_TREE)}

    def boot_data() -> str:
        measured.append("synthetic-boot-leaf")
        return _BOOT

    def domain_data() -> str:
        measured.append("synthetic-domain-leaf")
        return "kernel-global"

    patch.setattr(brain, "installed_specs", observed)
    # PR196: the live owner samples the original reader (its census holds); the projection
    # leaf is the same compiled-catalog observation, on the same boot and clock domain.
    projection_leaves(
        clock,
        patch,
        tmp_path / "installation-leaves",
        tree=_TREE,
        boot_id=_BOOT,
        time_namespace="kernel-global",
    )
    patch.setattr(brain, "installation_boot_id", boot_data)
    patch.setattr(brain, "installation_clock_domain", domain_data)
    return settings, clock, measured


def _released(settings: Settings, clock: Clock) -> None:
    directory = settings.bootstrap.data_path() / "brain"
    with PackStore(directory / "packs") as packs:
        assert packs.get("a" * 64) is None
    with BrainJournal.open(
        directory / "journal", clock, state_digest=provider_state_digest
    ) as journal:
        settings_file = SettingsFile(directory, journal, settings)
        try:
            settings_file.check()
        finally:
            settings_file.close()


def _signin_entries(journal: BrainJournal) -> list[JournalEntry]:
    return [
        entry
        for entry in journal.replay()
        if type(entry.record) is BrainAdminRecord and entry.record.verb is AdminVerb.SIGNIN_START
    ]


class PublishedBeforeChannel(Channel):
    """Real synthetic channel only sees a start after the actual file transaction."""

    def __init__(self, journal: BrainJournal, root: Path, phases: list[str]) -> None:
        super().__init__(journal)
        self.root, self.phases = root, phases

    async def send(self, frame: LinkFrame) -> None:
        if frame.verb is LinkVerb.SIGNIN_START:
            assert type(frame.body) is SignInStart
            value = json.loads((self.root / "login" / f"{P.value}.json").read_bytes())
            assert value["core_signin_session_id"] == frame.body.session_id
            assert value["account_id"] == frame.body.account_id
            assert (
                value["signin_admin_record_hash"] == _signin_entries(self.journal)[-1].record_hash
            )
            self.phases.append("actual-channel-start-after-context")
        await super().send(frame)


@pytest.mark.usefixtures("files")
@pytest.mark.usefixtures("status_files")
def test_factory_owns_one_real_context_publisher_and_releases_all_locks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings, clock, measured = _factory_inputs(tmp_path, monkeypatch)
    service = brain.production_brain(settings, clock, Log())
    directory = settings.bootstrap.data_path() / "brain"
    try:
        runtime = service.runtime
        publisher = runtime._login_contexts
        assert type(publisher) is context.AccountContextPublisher
        assert publisher.journal is runtime.journal
        assert publisher.clock is runtime.clock is clock
        assert runtime.journal._clock is clock
        assert type(publisher._identity) is brain._CoreContextIdentityReader
        assert runtime._invocations is not None
        assert runtime._invocations._publisher is publisher
        assert type(service.admin) is BrainAdmin
        assert service.admin._contexts is publisher
        # No observed native value or account/readiness is fabricated during construction.
        assert measured == []
        assert runtime.forecast_routes() == ()
        assert AccountBook.of(runtime.journal).accounts(P) == ()
        with pytest.raises(BlockingIOError):
            PackStore(directory / "packs")
        with pytest.raises(JournalBrokenError):
            BrainJournal.open(directory / "journal", clock, state_digest=provider_state_digest)
        with pytest.raises(BlockingIOError):
            SettingsFile(directory, runtime.journal, settings)
    finally:
        asyncio.run(service.close())
    _released(settings, clock)


@pytest.mark.parametrize(
    "cut", ["reader", "publisher", "settings", "admin", "server", "bind-login", "bind-call"]
)
@pytest.mark.usefixtures("files")
@pytest.mark.usefixtures("status_files")
def test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cut: str,
) -> None:
    settings, clock, _measured = _factory_inputs(tmp_path, monkeypatch)

    def refused(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("synthetic-factory-construction-cut")

    if cut in {"bind-login", "bind-call"}:
        name = "bind_login_contexts" if cut == "bind-login" else "bind_invocations"
        monkeypatch.setattr(BrainRuntime, name, refused)
    else:
        name = {
            "reader": "_CoreContextIdentityReader",
            "publisher": "AccountContextPublisher",
            "settings": "SettingsFile",
            "admin": "BrainAdmin",
            "server": "BrainServer",
        }[cut]
        monkeypatch.setattr(brain, name, refused)
    with pytest.raises(RuntimeError, match="synthetic-factory-construction-cut"):
        brain.production_brain(settings, clock, Log())
    # These are independent REAL FD/flock owners, not a list of mocked close calls.
    _released(settings, clock)


class FsyncWitness:
    """Observe actual completed syncs and writes; never replace them with receipts."""

    def __init__(self, service: brain.BrainService, root: Path) -> None:
        self.service, self.root = service, root
        self.phases: list[str] = []
        self.synced: list[int] = []
        self.context_fds: set[int] = set()
        self.real_sync, self.real_write = os.fsync, context._write_all

    def sync(self, fd: int) -> None:
        self.real_sync(fd)
        self.synced.append(fd)
        held, login_dir = os.fstat(fd), (self.root / "login").stat()
        if fd == self.service.runtime.journal._file_fd:
            self.phases.append("journal-fsync")
        elif fd in self.context_fds:
            self.phases.append("context-file-fsync")
        elif stat.S_ISDIR(held.st_mode) and (held.st_dev, held.st_ino) == (
            login_dir.st_dev,
            login_dir.st_ino,
        ):
            self.phases.append("context-directory-fsync")

    def write(self, fd: int, data: bytes) -> None:
        latest = _signin_entries(self.service.runtime.journal)[-1]
        native = json.loads(data)
        assert self.phases[-1] == "journal-fsync"
        assert native["signin_admin_record_hash"] == latest.record_hash
        assert self.service.runtime.signin_view(native["core_signin_session_id"]) is None
        self.context_fds.add(fd)
        self.phases.append("context-write-after-durable-admin")
        self.real_write(fd, data)


def _checked_context(
    root: Path,
    service: brain.BrainService,
    reply: aw.AdminActionStateV2,
    account: str,
    added_hash: str,
    witness: FsyncWitness,
) -> JournalEntry:
    data = (root / "login" / f"{P.value}.json").read_bytes()
    value = json.loads(data)
    entry = _signin_entries(service.runtime.journal)[-1]
    assert value["signin_admin_record_hash"] == entry.record_hash == reply.journal_hash
    assert value["account_add_record_hash"] == added_hash
    assert value["start_nonce"] == service.runtime.runner_session(P).hello.start_nonce
    assert value["account_id"] == account
    assert value["boot_id"] == _BOOT
    assert value["time_namespace"] == "kernel-global"
    assert witness.synced
    assert data.endswith(b"\n")
    write_at = witness.phases.index("context-write-after-durable-admin")
    assert witness.phases[write_at - 1] == "journal-fsync"
    assert witness.phases[write_at + 1 : write_at + 3] == [
        "context-file-fsync",
        "context-directory-fsync",
    ]
    assert witness.phases[-1] == "journal-fsync"
    return entry


def _owned_rollover(journal: BrainJournal, mint_tip: str, entry: JournalEntry) -> None:
    prefix = list(journal.replay())
    start = next(n for n, item in enumerate(prefix) if item.record_hash == mint_tip)
    stop = prefix.index(entry)
    assert [type(item.record) for item in prefix[start + 1 : stop]] == [
        CheckpointRecordV2,
        DayAnchorRecord,
    ]


def _restored(settings: Settings, clock: Clock, entry: JournalEntry, account: str) -> None:
    with BrainJournal.open(
        settings.bootstrap.data_path() / "brain/journal", clock, state_digest=provider_state_digest
    ) as reopened:
        restored = _signin_entries(reopened)
        assert restored[-1].record_hash == entry.record_hash
        record = restored[-1].record
        assert type(record) is BrainAdminRecord
        assert record.account_id == account


@pytest.mark.parametrize("rollover", [False, True])
@pytest.mark.usefixtures("status_files")
def test_actual_admin_fsync_context_then_relay_and_durable_reopen(
    files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rollover: bool,
) -> None:
    async def scenario() -> None:
        settings, clock, measured = _factory_inputs(tmp_path, monkeypatch)
        service = brain.production_brain(settings, clock, Log())
        journal = service.runtime.journal
        session: Session | None = None
        witness = FsyncWitness(service, files)
        monkeypatch.setattr(os, "fsync", witness.sync)
        monkeypatch.setattr(journal_module, "_sync", witness.sync)
        monkeypatch.setattr(context, "_write_all", witness.write)
        try:
            assert type(service.admin) is BrainAdmin
            account = add(service.admin)
            row = AccountBook.of(journal).account(P, account)
            assert row is not None
            channel = PublishedBeforeChannel(journal, files, witness.phases)
            session = service.runtime.attach(1131, _hello(), channel)
            mint_tip = journal.tip
            if rollover:
                clock.advance_ns(86400 * NS_PER_S)
            witness.phases.clear()
            reply = applied(service.admin.handle(action(AdminVerb.SIGNIN_START, account=account)))
            assert reply.session_id == signin_session_id_of(P, account, mint_tip)
            assert channel.sent.empty()
            path = files / "login" / f"{P.value}.json"
            entry = _checked_context(files, service, reply, account, row.added_hash, witness)
            assert measured
            if rollover:
                _owned_rollover(journal, mint_tip, entry)
            await service.runtime._flush()
            delivered = channel.sent.get_nowait()
            assert delivered.verb is LinkVerb.SIGNIN_START
            assert witness.phases[-1] == "actual-channel-start-after-context"
            assert reply.session_id is not None
            service.runtime.signin_cancel(P, reply.session_id)
            assert not path.exists()
        finally:
            if session is not None:
                service.runtime.detach(session)  # This fixture owns the direct synthetic borrower.
                assert service.runtime._sessions.get(P) is not session
            await service.close()
        _restored(settings, clock, entry, account)
        _released(settings, clock)

    asyncio.run(scenario())


@pytest.mark.parametrize("failure", ["native-identity", "context-write"])
@pytest.mark.usefixtures("status_files")
def test_fsynced_admin_publication_refusal_has_zero_start_and_retains_exact_lineage(
    files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    async def scenario() -> None:
        settings, clock, _measured = _factory_inputs(tmp_path, monkeypatch)
        service = brain.production_brain(settings, clock, Log())
        journal = service.runtime.journal
        session: Session | None = None
        try:
            assert type(service.admin) is BrainAdmin
            account = add(service.admin)
            channel = Channel(journal)
            session = service.runtime.attach(1131, _hello(), channel)
            mint_tip = journal.tip

            def unavailable_domain() -> str:
                assert _signin_entries(journal)
                raise InstallationUnavailableError("synthetic-native-permission-denied")

            original_write = context._write_all

            def failed_context_write(fd: int, data: bytes) -> None:
                assert _signin_entries(journal)
                original_write(fd, data)
                raise OSError("synthetic-context-write-failure")

            if failure == "native-identity":
                monkeypatch.setattr(brain, "installation_clock_domain", unavailable_domain)
            else:
                monkeypatch.setattr(context, "_write_all", failed_context_write)
            reply = service.admin.handle(action(AdminVerb.SIGNIN_START, account=account))
            assert type(reply) is aw.AdminRefusedV2
            assert reply.code == "PENDING_OR_BROKEN"
            entries = _signin_entries(journal)
            assert len(entries) == 1
            record = entries[0].record
            assert type(record) is BrainAdminRecord
            assert record.account_id == account
            expected_session = signin_session_id_of(P, account, mint_tip)
            assert service.runtime.signin_view(expected_session) is None
            assert not service.runtime._outbox
            await service.runtime._flush()
            assert channel.sent.empty()
            assert list((files / "login").iterdir()) == []
            assert not any(
                isinstance(item.record, ProviderStateRecord)
                and item.record.state is ProviderBookState.SIGNING_IN
                for item in journal.replay()
            )
            assert not service.runtime.available
        finally:
            if session is not None:
                service.runtime.detach(session)  # This fixture owns the direct synthetic borrower.
                assert service.runtime._sessions.get(P) is not session
            await service.close()
        with BrainJournal.open(
            settings.bootstrap.data_path() / "brain/journal",
            clock,
            state_digest=provider_state_digest,
        ) as reopened:
            assert _signin_entries(reopened) == entries
        _released(settings, clock)

    asyncio.run(scenario())


@pytest.mark.usefixtures("status_files")
def test_actual_unlink_retirement_debt_relays_cancel_but_never_applied_and_releases_owners(
    files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        settings, clock, _measured = _factory_inputs(tmp_path, monkeypatch)
        service = brain.production_brain(settings, clock, Log())
        assert type(service.admin) is BrainAdmin
        account = add(service.admin)
        channel = Channel(service.runtime.journal)
        session = service.runtime.attach(1131, _hello(), channel)
        started = applied(service.admin.handle(action(AdminVerb.SIGNIN_START, account=account)))
        assert started.session_id is not None
        await service.runtime._flush()  # Actual START delivery precedes cleanup fault.
        path = files / "login" / f"{P.value}.json"
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        real_unlink = os.unlink

        def failed_unlink(name: str, *, dir_fd: int | None = None) -> None:
            if name == f"{P.value}.json":
                raise OSError("synthetic-actual-retirement-unlink-failure")
            real_unlink(name, dir_fd=dir_fd)

        try:
            with monkeypatch.context() as fault:
                fault.setattr(os, "unlink", failed_unlink)
                reply = service.admin.handle(
                    action(AdminVerb.SIGNIN_CANCEL, session=started.session_id)
                )
                assert type(reply) is aw.AdminRefusedV2
                assert reply.code == "PENDING_OR_BROKEN"
                assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
                assert not service.runtime.available
                await service.runtime._flush()
                assert [channel.sent.get_nowait().verb, channel.sent.get_nowait().verb] == [
                    LinkVerb.SIGNIN_START,
                    LinkVerb.SIGNIN_CANCEL,
                ]
                with pytest.raises(
                    RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"
                ):
                    service.runtime.check_context_retirement()
        finally:
            service.runtime.detach(session)
            assert service.runtime._sessions.get(P) is not session
            assert service.runtime._login_context_failed is True
            with pytest.raises(RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"):
                await service.close()
        # Real cleanup was retried by close after the injected I/O fault was removed;
        # the earlier failure remains latched and never becomes a success reply.
        assert not path.exists()
        _released(settings, clock)

    asyncio.run(scenario())
