"""Actual FULL Store mechanics with public controlled data, not caller authentication.

Publication fixtures enter the existing writer component directly. They do not bypass
or claim the public Core UID boundary; that acceptance requires the native Core profile.
"""

import asyncio
import os
import pwd
import sqlite3
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_adapt as data
from trader.config.keys import ADAPT_ACTIVE_SET_KEY
from trader.config.rows import ActorRef, ConfigRow
from trader.config.vocab import ActorKind, KeyClass
from trader.learn.adapt.activate import AdaptActivator
from trader.learn.adapt.book import AdaptBook
from trader.learn.adapt.models import AdaptControl, HumanAdaptCommand
from trader.store import WriterConnection, core_database_settings
from trader.store import migrate as migration_module
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.learn_adapt import (
    AdaptConflictError,
    AdaptSnapshot,
    AdaptStoreError,
    require_native_core,
)
from trader.store.repos.learn_adapt import LearnAdaptRepository as Repository
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.learn_adapt import AdaptationSet, RuleState
from trader_domain.learn_vocab import FreezeMode
from trader_domain.risk_records import JsonObject, canonical_json, plain_object


@pytest.fixture
def owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[WriterThread]:
    registered = migration_module._MIGRATIONS["core.db"]
    if (7, "0007_learn.sql") not in registered:
        monkeypatch.setitem(
            migration_module._MIGRATIONS, "core.db", (*registered, (7, "0007_learn.sql"))
        )
    current = WriterThread(core_database_settings(tmp_path), ManualClock(100))
    try:
        yield current
    finally:
        current.close()


def genesis() -> AdaptationSet:
    original = data.manifest()
    cell = data.changed(original.cells[0], state=RuleState.PROBATION, m_state=Decimal("0.5"))
    return data.changed(original, cells=(cell,))


def deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def original_row(manifest: AdaptationSet, *, version: int = 1) -> bytes:
    row = ConfigRow(
        key=ADAPT_ACTIVE_SET_KEY.name,
        key_class=KeyClass.S,
        type_name=ADAPT_ACTIVE_SET_KEY.type_name,
        value_json=canonical_json(manifest.adapt_set_id),
        version=version,
        ts_utc_ns=100,
        actor=ActorRef(kind=ActorKind.SYSTEM),
        rationale="controlled public component fixture",
        evidence_refs=("fixture:adapt",),
    )
    return canonical_bytes(plain_object(row.model_dump(mode="json")))


def genesis_event(manifest: AdaptationSet) -> JsonObject:
    return plain_object(
        {
            "event_id": "chg_" + "0" * 26,
            "sequence": 1,
            "kind": "GENESIS",
            "control": AdaptControl(
                freeze=FreezeMode.HOLD, baseline_set_id=manifest.adapt_set_id
            ).model_dump(mode="json"),
            "manifest_hash": manifest.digest(),
            "after_config_version": 1,
        }
    )


def seed_component(owner: WriterThread, *, rollback: bool = False) -> AdaptationSet:
    manifest = genesis()
    repository = Repository(owner)

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            repository._publication_pending(
                writer,
                manifest=manifest,
                original_row=original_row(manifest),
                event=genesis_event(manifest),
                rule_version_json=None,
            )
            if rollback:
                raise RuntimeError("PUBLIC_COMPONENT_ROLLBACK")

    owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    return manifest


def counts(owner: WriterThread) -> tuple[int, ...]:
    def read(writer: WriterConnection) -> tuple[int, ...]:
        values = []
        for sql in (
            "SELECT COUNT(*) FROM learn_adapt_set",
            "SELECT COUNT(*) FROM learn_adapt_event",
            "SELECT COUNT(*) FROM config",
            "SELECT COUNT(*) FROM event_outbox",
        ):
            value = writer.query(sql)[0][0]
            assert type(value) is int
            values.append(value)
        return tuple(values)

    return owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_missing_original_pointer_stays_unknown_and_does_not_seed(owner: WriterThread) -> None:
    book = AdaptBook(Repository(owner))
    recovered = asyncio.run(book.recover(deadline_ns=deadline(owner)))
    assert recovered.stored.manifest is None
    assert book.freeze is None
    assert book.multiplier(data.cell(), "BTCUSDT", data.cell().family, 1, now_ns=100) is None
    assert counts(owner) == (0, 0, 0, 0)


def test_actual_full_commit_preserves_original_class_s_pointer_and_audit(
    owner: WriterThread,
) -> None:
    manifest = seed_component(owner)
    snapshot = asyncio.run(Repository(owner).capture(deadline_ns=deadline(owner)))
    assert snapshot.manifest == manifest
    assert (snapshot.config_version, snapshot.event_sequence) == (1, 1)
    assert counts(owner) == (1, 1, 1, 1)

    def verify(writer: WriterConnection) -> None:
        assert writer.query("PRAGMA synchronous") == [(2,)]
        assert writer.query("SELECT key,class_tag,actor,value_json FROM config") == [
            ("adapt.active_set", "S", "SYSTEM", canonical_json(manifest.adapt_set_id))
        ]
        payload = AuditLog(writer, owner.clock).payload(1)
        assert canonical_bytes(payload["configuration_row"]) == original_row(manifest)
        assert canonical_bytes(payload["adaptation_set"]) == manifest.canonical_bytes()
        assert payload["adaptation_event"] == genesis_event(manifest)
        AuditLog(writer, owner.clock).verify()

    owner.call(verify, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_real_transaction_rollback_leaves_no_pointer_set_event_or_outbox(
    owner: WriterThread,
) -> None:
    with pytest.raises(RuntimeError, match="PUBLIC_COMPONENT_ROLLBACK"):
        seed_component(owner, rollback=True)
    assert counts(owner) == (0, 0, 0, 0)
    assert asyncio.run(Repository(owner).capture(deadline_ns=deadline(owner))).manifest is None


def test_restart_recovers_original_manifest_and_control(
    owner: WriterThread, tmp_path: Path
) -> None:
    manifest = seed_component(owner)
    owner.close()
    restarted = WriterThread(core_database_settings(tmp_path), ManualClock(200))
    try:
        book = AdaptBook(Repository(restarted))
        result = asyncio.run(book.recover(deadline_ns=deadline(restarted)))
        assert result.stored.manifest == manifest
        assert result.control.freeze is FreezeMode.HOLD
        assert result.control.baseline_set_id == manifest.adapt_set_id
        multiplier = book.multiplier(data.cell(), "BTCUSDT", data.cell().family, 1, now_ns=200)
        assert multiplier is None
        assert "ADAPT_REGISTERED_RULES_UNAVAILABLE" in result.control.safe_holds
    finally:
        restarted.close()


def test_actual_stale_snapshot_loses_cas_and_old_completion_cannot_replace_cache(
    owner: WriterThread,
) -> None:
    repository = Repository(owner)
    stale = asyncio.run(repository.capture(deadline_ns=deadline(owner)))
    seed_component(owner)
    current = asyncio.run(repository.capture(deadline_ns=deadline(owner)))
    with pytest.raises(AdaptConflictError, match="POINTER_OR_CONTROL_CHANGED"):
        repository._same(current, stale)
    book = AdaptBook(repository)
    book.install(current)
    assert book.install(stale).stored == current


def test_original_deadline_is_not_renewed(owner: WriterThread) -> None:
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        asyncio.run(Repository(owner).capture(deadline_ns=owner.clock.monotonic_ns()))
    assert counts(owner) == (0, 0, 0, 0)


def test_last_committed_set_continues_under_hold_when_learning_reader_fails(
    owner: WriterThread,
) -> None:
    manifest = seed_component(owner)
    book = AdaptBook(Repository(owner))
    asyncio.run(book.recover(deadline_ns=deadline(owner)))
    owner.close()
    with pytest.raises(WriterClosedError):
        asyncio.run(book.recover(deadline_ns=deadline(owner)))
    assert book.view is not None
    assert book.view.stored.manifest == manifest
    assert "ADAPT_RECOVERY_FAILED" in book.view.control.safe_holds
    assert book.multiplier(data.cell(), "BTCUSDT", data.cell().family, 1, now_ns=100) is None


def test_cancelled_recovery_retains_last_committed_set_and_finishes_queued_read(
    owner: WriterThread,
) -> None:
    manifest = seed_component(owner)
    book = AdaptBook(Repository(owner))
    asyncio.run(book.recover(deadline_ns=deadline(owner)))

    async def exercise() -> None:
        started, release = Event(), Event()

        def paused_writer(_writer: WriterConnection) -> None:
            started.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        blocker = asyncio.create_task(owner.run(paused_writer))
        try:
            assert await asyncio.to_thread(started.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            reading = asyncio.create_task(book.recover(deadline_ns=deadline(owner)))
            await asyncio.sleep(0)
            reading.cancel()
            with pytest.raises(asyncio.CancelledError):
                await reading
            assert book.view is not None
            assert book.view.stored.manifest == manifest
            assert "ADAPT_RECOVERY_FAILED" in book.view.control.safe_holds
        finally:
            release.set()
            await blocker
        # The actual owner queue drains before its fixture closes the writer.
        await owner.run(lambda _writer: None)

    asyncio.run(exercise())


@pytest.mark.parametrize("operation", ["freeze", "restore", "undo"])
def test_unavailable_native_human_ingress_holds_without_config_effect(
    owner: WriterThread, operation: str
) -> None:
    seed_component(owner)
    repository = Repository(owner)
    book = AdaptBook(repository)
    asyncio.run(book.recover(deadline_ns=deadline(owner)))
    activator = AdaptActivator(repository, book)
    command = HumanAdaptCommand(command_id="human-command", rationale="public fixture")
    before = counts(owner)
    if operation == "freeze":
        pending = activator.freeze(FreezeMode.OFF, command, deadline_ns=deadline(owner))
    elif operation == "restore":
        pending = activator.restore(command, deadline_ns=deadline(owner))
    else:
        pending = activator.undo(command, deadline_ns=deadline(owner))
    with pytest.raises(AdaptStoreError, match="NATIVE_HUMAN_INGRESS_UNAVAILABLE"):
        asyncio.run(pending)
    assert book.freeze is FreezeMode.HOLD
    assert counts(owner) == before


def test_public_system_entry_enforces_actual_installed_core_process(owner: WriterThread) -> None:
    repository = Repository(owner)
    book = AdaptBook(repository)
    activator = AdaptActivator(repository, book)
    try:
        core_uid = pwd.getpwnam("core").pw_uid
    except KeyError:
        expected = "NATIVE_CORE_ACCOUNT_UNAVAILABLE"
    else:
        if os.getuid() == os.geteuid() == core_uid:
            require_native_core()
            result = asyncio.run(
                activator.initialize(
                    genesis(), operation_id="original", deadline_ns=deadline(owner)
                )
            )
            assert result.stored.manifest == genesis()
            assert book.view == result
            assert counts(owner) == (1, 1, 1, 1)
            return
        expected = "NATIVE_CORE_PROCESS_REQUIRED"
    with pytest.raises(AdaptStoreError, match=expected):
        asyncio.run(
            activator.initialize(genesis(), operation_id="original", deadline_ns=deadline(owner))
        )
    assert counts(owner) == (0, 0, 0, 0)


def test_cancellation_retains_actual_completed_commit_and_closes_child(owner: WriterThread) -> None:
    repository = Repository(owner)
    book = AdaptBook(repository)
    activator = AdaptActivator(repository, book)

    async def exercise() -> None:
        committed, release = asyncio.Event(), asyncio.Event()

        async def component_write() -> AdaptSnapshot:
            seed_component(owner)
            committed.set()
            await release.wait()
            return await repository.capture(deadline_ns=deadline(owner))

        completing = asyncio.create_task(activator._complete(component_write()))
        await committed.wait()
        assert book.freeze is None
        completing.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await completing
        assert book.view is not None
        assert book.view.stored.manifest == genesis()
        assert counts(owner) == (1, 1, 1, 1)
        assert not [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]

    asyncio.run(exercise())


@pytest.mark.parametrize("cancel_before_failure", [False, True])
def test_actual_store_failure_after_cancellation_holds_last_set_and_closes_child(
    owner: WriterThread, cancel_before_failure: bool
) -> None:
    manifest = seed_component(owner)
    repository = Repository(owner)
    book = AdaptBook(repository)
    asyncio.run(book.recover(deadline_ns=deadline(owner)))
    activator = AdaptActivator(repository, book)
    before = counts(owner)

    async def exercise() -> None:
        started, release = Event(), Event()

        def failed_write(writer: WriterConnection) -> AdaptSnapshot:
            with writer.transaction():
                AuditLog(writer, owner.clock).append_pending(
                    "CONTROLLED_ADAPT_WRITE", {}, AuditContext("SYSTEM", "test.learn.adapt")
                )
                started.set()
                assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                # A real native SQLite UNIQUE failure rolls back the actual writer's work.
                writer.execute(
                    "INSERT INTO learn_adapt_event SELECT * FROM learn_adapt_event"
                )
            raise AssertionError("UNIQUE constraint should have failed")

        completing = asyncio.create_task(activator._complete(owner.run(failed_write)))
        try:
            assert await asyncio.to_thread(started.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            if cancel_before_failure:
                completing.cancel()
                # Let _complete enter its cancellation-settlement path before Store fails.
                await asyncio.sleep(0)
            release.set()
            with pytest.raises(sqlite3.IntegrityError, match="UNIQUE constraint failed"):
                await completing
            assert book.view is not None
            assert book.view.stored.manifest == manifest
            assert "ADAPT_PUBLICATION_FAILED" in book.view.control.safe_holds
            assert book.freeze is FreezeMode.HOLD
            assert counts(owner) == before
            assert not [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
        finally:
            release.set()
            if not completing.done():
                await completing

    asyncio.run(exercise())
