"""ORIGINAL DEFECT WITNESS ONLY: accepted bad CHECK data is not Store health.

This test-only branch stays on original 0d6 product and must never be merged as
the corrected health contract. The separate new S1 producer must refuse the
same existing-table image. No new health API/helper is imported here.
"""

import json
from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import Store, core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import observe_schema, schema_digest
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader_domain.clock import SystemClock


def test_original_s1_reopens_existing_check_violation_without_detecting_it(data_dir: Path) -> None:
    clock = SystemClock()
    settings = core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    first = WriterThread(settings, clock)
    try:

        def damage(writer: WriterConnection) -> tuple[str, AuditHead]:
            before = schema_digest(writer)
            head = AuditLog(writer, clock).append(
                "S1_ORIGINAL_WITNESS", {}, AuditContext("SYSTEM", "test.s1.original")
            )
            writer.execute("PRAGMA ignore_check_constraints=ON")
            try:
                writer.execute(
                    "INSERT INTO event_cursor(consumer,last_seq,revision,ts_utc_ns,audit_seq) "
                    "VALUES(?, -1, 1, ?, ?)",
                    ("s1-existing-table-control", clock.now_utc_ns(), head.sequence),
                )
            finally:
                writer.execute("PRAGMA ignore_check_constraints=OFF")
            assert writer.query("PRAGMA quick_check") == [
                ("CHECK constraint failed in event_cursor",)
            ]
            assert writer.query("PRAGMA foreign_key_check") == []
            assert schema_digest(writer) == before
            assert observe_schema(writer, clock) is not None
            assert AuditLog(writer, clock).verify() == head
            return before, head

        schema, original_head = first.call(damage, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        first.close()
    assert first.closed

    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        fact = runtime.open_writer(settings, wait_for_dead_holder=True)
        assert fact.database_name == "core.db"
        reopened = runtime.startup_call(lambda actual, _writer: actual)

        def witness(actual: WriterThread, writer: WriterConnection) -> None:
            assert actual is reopened
            assert schema_digest(writer) == schema
            assert observe_schema(writer, clock) is not None
            assert writer.query("PRAGMA foreign_key_check") == []
            assert writer.query("PRAGMA quick_check") == [
                ("CHECK constraint failed in event_cursor",)
            ]
            assert AuditLog(writer, clock).verify().sequence == original_head.sequence + 1
            assert writer.query("SELECT action FROM audit_log ORDER BY seq") == [
                ("S1_ORIGINAL_WITNESS",),
                ("SQLITE_STARTUP_GRADE",),
            ]

        runtime.startup_call(witness)
    finally:
        runtime.close()
    assert reopened.closed

    # The real runtime released the native file/OS writer lock, even for this
    # defective original acceptance. This is not repaired/healthy data.
    with Store(clock) as store:
        handle = store.open_writer(settings, wait_for_dead_holder=True)
        assert handle.query("PRAGMA quick_check") == [("CHECK constraint failed in event_cursor",)]
    assert handle.closed
    print(  # noqa: T201 -- Bounded original-defect witness in the official native raw receipt.
        "ORIGINAL-S1-DEFECT-WITNESS "
        + json.dumps(
            {
                "original_runtime_reopened": True,
                "schema_and_foreign_keys_and_audit_original_validators_passed": True,
                "actual_quick_check": "CHECK constraint failed in event_cursor",
                "native_file_and_owners_closed": True,
                "acceptance": "ORIGINAL_DEFECT_ONLY_NOT_HEALTH_OR_PHASE_GREEN",
            },
            separators=(",", ":"),
        )
    )
