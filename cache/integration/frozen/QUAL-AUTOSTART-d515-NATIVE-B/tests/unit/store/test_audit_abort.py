"""Additional real audit-chain verification/abort controls, independent of admin APIs."""

import asyncio
import sqlite3
from contextlib import closing

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from trader.store import ReaderConnection, Store, WriterConnection, audit_db
from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog
from trader.store.writer_thread import WriterThread


def append(owner: WriterThread, action: str) -> AuditHead:
    return owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            action, {"observed": action}, AuditContext("SYSTEM", "test.audit_abort")
        )
    )


def test_default_and_noop_full_incremental_verification_preserve_real_head_without_writes(
    owner: WriterThread,
) -> None:
    first = append(owner, "ONE")
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == first
    latest = append(owner, "TWO")
    before = owner.call(lambda writer: writer.query("SELECT total_changes()"))
    calls = 0

    def check() -> None:
        nonlocal calls
        calls += 1

    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify_new()) == latest
    assert (
        owner.call(lambda writer: AuditLog(writer, owner.clock, abort_check=check).verify())
        == latest
    )
    assert calls >= 5  # both actual rows were fully checked, not only the cached head
    assert owner.call(lambda writer: writer.query("SELECT total_changes()")) == before
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == latest


@pytest.mark.parametrize("stop_at", [1, 3, 4])
def test_incremental_abort_does_not_advance_partially_verified_writer_cache(
    owner: WriterThread, stop_at: int
) -> None:
    original = append(owner, "ONE")
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == original
    append(owner, "TWO")
    latest = append(owner, "THREE")
    failure = TimeoutError("native audit verification interrupted")
    calls = 0

    def check() -> None:
        nonlocal calls
        calls += 1
        if calls == stop_at:
            raise failure

    with pytest.raises(TimeoutError) as refused:
        owner.call(lambda writer: AuditLog(writer, owner.clock, abort_check=check).verify_new())
    assert refused.value is failure
    assert calls == stop_at
    assert owner.call(lambda writer: audit_db._VERIFIED_HEADS[writer]) == original
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify_new()) == latest
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == latest


@pytest.mark.parametrize("handle_kind", ["writer", "reader"])
def test_full_abort_preserves_exception_and_recovers_on_actual_chain(
    owner: WriterThread, handle_kind: str
) -> None:
    append(owner, "ONE")
    latest = append(owner, "TWO")
    failure = ValueError("caller stopped native full verification")
    calls = 0

    def check() -> None:
        nonlocal calls
        calls += 1
        if calls == 3:  # after a genuine first-row hash, before trusting a completed chain
            raise failure

    if handle_kind == "writer":
        with pytest.raises(ValueError, match="caller stopped native full verification") as refused:
            owner.call(lambda writer: AuditLog(writer, owner.clock, abort_check=check).verify())
        assert refused.value is failure
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == latest
    else:
        with ReaderConnection.open(owner.settings) as reader:
            with pytest.raises(
                ValueError, match="caller stopped native full verification"
            ) as refused:
                AuditLog(reader, owner.clock, abort_check=check).verify()
            assert refused.value is failure
            assert AuditLog(reader, owner.clock).verify() == latest
    assert calls == 3


@pytest.mark.parametrize("column", ["action", "payload_hash", "row_hash", "prev_hash"])
@pytest.mark.parametrize("use_check", [False, True])
def test_optional_check_never_bypasses_real_tampered_chain(
    owner: WriterThread, column: str, use_check: bool
) -> None:
    append(owner, "ONE")
    latest = append(owner, "TWO")
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == latest
    # A separate raw SQLite handle damages actual stored bytes, not a mocked verdict.
    with closing(sqlite3.connect(owner.settings.path, autocommit=True)) as raw:
        raw.execute("DROP TRIGGER audit_log_no_update")
        raw.execute(
            f"UPDATE audit_log SET {column}=? WHERE seq=2",  # noqa: S608 - literal test columns
            ("changed" if column == "action" else "f" * 64,),
        )

    calls = 0

    def check() -> None:
        nonlocal calls
        calls += 1

    with ReaderConnection.open(owner.settings) as reader, pytest.raises(AuditIntegrityError):
        AuditLog(reader, owner.clock, abort_check=check if use_check else None).verify_new()
    assert (calls > 0) is use_check
    # Cache identity remains the original completed head, never the corrupt candidate.
    assert owner.call(lambda writer: audit_db._VERIFIED_HEADS[writer]) == latest


def append_native(owner: WriterThread, action: str) -> AuditHead:
    return owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            action, {"observed": action}, AuditContext("SYSTEM", "test.audit_native_prefix")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


async def native_snapshot_head(owner: WriterThread) -> AuditHead:
    return await owner.read_snapshot(
        lambda reader, check: AuditLog(reader, owner.clock, abort_check=check).verify_new(),
        timeout_ms=500,
    )


@pytest.mark.parametrize("moment", ["before-read", "after-snapshot"])
def test_native_prefix_does_not_hide_external_drop_restore_and_cookie_reset(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, moment: str
) -> None:
    append_native(owner, "ONE")
    append_native(owner, "TWO")
    latest = append_native(owner, "THREE")
    assert asyncio.run(native_snapshot_head(owner)) == latest
    changed = False

    def damage() -> None:
        nonlocal changed
        if changed:
            return
        with closing(sqlite3.connect(owner.settings.path, autocommit=True)) as raw:
            definition = raw.execute(
                "SELECT sql FROM sqlite_master WHERE name='audit_log_no_update'"
            ).fetchone()[0]
            version = raw.execute("PRAGMA schema_version").fetchone()[0]
            assert type(version) is int
            raw.execute("BEGIN IMMEDIATE")
            raw.execute("DROP TRIGGER audit_log_no_update")
            raw.execute("UPDATE audit_log SET action='FORGED' WHERE seq=1")
            raw.execute(definition)
            raw.execute(f"PRAGMA schema_version={version}")
            raw.execute("COMMIT")
        changed = True

    if moment == "before-read":
        damage()
        with pytest.raises(AuditIntegrityError):
            asyncio.run(native_snapshot_head(owner))
    else:
        original = owner.observe_audit_prefix

        def after_snapshot(deadline_ns: int, *, not_before_ns: int) -> object | None:
            damage()  # Native reader schema query has already pinned the old WAL view.
            return original(deadline_ns, not_before_ns=not_before_ns)

        monkeypatch.setattr(owner, "observe_audit_prefix", after_snapshot)
        assert asyncio.run(native_snapshot_head(owner)) == latest
        with pytest.raises(AuditIntegrityError):
            asyncio.run(native_snapshot_head(owner))
    assert changed


def test_native_prefix_never_publishes_rolled_back_authored_rows(owner: WriterThread) -> None:
    first = append_native(owner, "COMMITTED")

    def rollback(writer: WriterConnection) -> None:
        with writer.transaction():
            AuditLog(writer, owner.clock).append_pending(
                "ROLLBACK", {"never": "committed"}, AuditContext("SYSTEM", "test.rollback-prefix")
            )
            raise RuntimeError("ROLLBACK_NATIVE_UNIT")

    with pytest.raises(RuntimeError, match="ROLLBACK_NATIVE_UNIT"):
        owner.call(rollback, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert asyncio.run(native_snapshot_head(owner)) == first
    actual = append_native(owner, "AFTER_ROLLBACK")
    assert actual.sequence == first.sequence + 1
    assert asyncio.run(native_snapshot_head(owner)) == actual
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == actual


def test_native_prefix_newer_than_real_reader_snapshot_falls_back_to_whole_verification(
    owner: WriterThread,
) -> None:
    first = append_native(owner, "OLD_VIEW")
    with (
        Store(owner.clock) as store,
        store.open_reader(owner.settings) as reader,
        reader.snapshot(lambda: None),
    ):
        assert AuditLog(reader, owner.clock).head() == first
        latest = append_native(owner, "NEW_VIEW")
        prefix = owner._audit_prefix
        prefix.offer(reader, store)  # Deliberately later than this already-pinned old snapshot.
        try:
            prefix.confirm(
                reader, owner.clock.monotonic_ns() + 500_000_000, owner.clock.monotonic_ns()
            )
            assert AuditLog(reader, owner.clock).verify_new() == first
            assert latest.sequence == first.sequence + 1
        finally:
            prefix.release(reader)
    assert asyncio.run(native_snapshot_head(owner)) == latest


def test_native_prefix_refuses_a_real_foreign_reader_even_with_copied_settings(
    owner: WriterThread,
) -> None:
    from trader.store import core_database_settings  # noqa: PLC0415 - actual second SQLite file

    append_native(owner, "NATIVE")
    directory = owner.settings.path.parent / "foreign-prefix"
    directory.mkdir()
    foreign = WriterThread(core_database_settings(directory), owner.clock)
    try:
        expected = append_native(foreign, "FOREIGN")
        with Store(owner.clock) as store, store.open_reader(foreign.settings) as reader:
            reader._settings = (
                owner.settings
            )  # DATA attack; actual SQLite database_list stays foreign.
            with reader.snapshot(lambda: None):
                owner._audit_prefix.offer(reader, store)
                assert reader.audit_prefix_owner is None
                assert owner._audit_prefix.for_reader(reader) is None
                assert AuditLog(reader, owner.clock).verify_new() == expected
    finally:
        foreign.close()


def test_native_schema_epoch_observes_real_actions_without_weakening_audit_authorizer(
    owner: WriterThread,
) -> None:
    from trader.store import StatementRefusedError  # noqa: PLC0415 - original public refusal

    append_native(owner, "IMMUTABLE")
    before = owner.call(lambda writer: writer.audit_schema_epoch)
    owner.call(
        lambda writer: writer.execute("CREATE TABLE native_prefix_probe(value INTEGER)"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    owner.call(
        lambda writer: writer.execute("DROP TABLE native_prefix_probe"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert owner.call(lambda writer: writer.audit_schema_epoch) > before
    for sql in ("UPDATE audit_log SET action='FORGED'", "DELETE FROM audit_log"):

        def refused(writer: WriterConnection, statement: str = sql) -> None:
            writer.execute(statement)

        with pytest.raises(StatementRefusedError):
            owner.call(refused, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert asyncio.run(native_snapshot_head(owner)).sequence == 1
