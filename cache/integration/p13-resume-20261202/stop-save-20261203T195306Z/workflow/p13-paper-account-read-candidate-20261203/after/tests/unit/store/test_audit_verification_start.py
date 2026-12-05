"""Actual Writer cached prefix extraction delegates unchanged audit verification."""

from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Actual Writer fixture.
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.writer_thread import WriterThread


def test_actual_prefix_moves_only_after_original_verification(owner: WriterThread) -> None:
    def scenario(writer: WriterConnection) -> None:
        audit = AuditLog(writer, owner.clock)
        first = audit.append("ONE", {"original": "first"}, AuditContext("SYSTEM", "read.prefix"))
        assert audit.verify() == first
        latest = audit.append("TWO", {"original": "second"}, AuditContext("SYSTEM", "read.prefix"))
        before = writer.query("SELECT total_changes()")
        assert audit.verification_start() == first
        assert audit.verify_new() == latest
        assert audit.verification_start() == latest
        assert writer.query("SELECT total_changes()") == before
    owner.call(scenario)


def test_public_start_keeps_original_abort_and_does_not_advance_prefix(owner: WriterThread) -> None:
    failure = TimeoutError("original prefix caller H expired")
    def scenario(writer: WriterConnection) -> None:
        original = AuditLog(writer, owner.clock).verify()
        def abort() -> None:
            raise failure
        try:
            AuditLog(writer, owner.clock, abort_check=abort).verification_start()
        except TimeoutError as error:
            assert error is failure
        else:
            raise AssertionError("original abort was not observed")
        assert AuditLog(writer, owner.clock).verification_start() == original
    owner.call(scenario)
