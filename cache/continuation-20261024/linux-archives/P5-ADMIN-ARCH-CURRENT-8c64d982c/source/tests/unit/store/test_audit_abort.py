"""Additional real audit-chain verification/abort controls, independent of admin APIs."""

import sqlite3
from contextlib import closing

import pytest

from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from trader.store import ReaderConnection, audit_db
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
