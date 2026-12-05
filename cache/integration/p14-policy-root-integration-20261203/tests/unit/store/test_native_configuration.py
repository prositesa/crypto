"""Audited original-row DATA fixtures; no authenticated HUMAN ingress is claimed."""

from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from trader.config.keys import EXEC_GATE_READ_TIMEOUT_MS
from trader.config.rows import ConfigRow as OriginalConfigRow
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import effect_hash, insert_pending
from trader.store.repos.configuration import (
    ConfigurationUnavailableError,
    NativeConfigurationRepository,
)
from trader.store.repos.models import ConfigRow
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import Clock, SystemClock
from trader_domain.risk_records import content_hash, plain_object


def _seed_data(
    writer: WriterConnection, document: OriginalConfigRow, clock: Clock, mutation: str = ""
) -> None:
    """Deliberate native fixture writer, not a production publication capability."""
    native = ConfigRow(
        key=document.key,
        version=document.version,
        class_tag=document.key_class.value,
        value_json=document.value_json,
        value_hash=content_hash(loads_strict(document.value_json.encode("utf-8"))),
        actor=document.actor.kind.value,
        ts_utc_ns=document.ts_utc_ns,
    )
    if mutation == "actor":
        native = native.model_copy(update={"actor": "SYSTEM"})
    elif mutation == "hash":
        native = native.model_copy(update={"value_hash": "0" * 64})
    payload: dict[str, object] = {
        "table": "config",
        "effect_hash": effect_hash(native),
        "configuration_row": document.model_dump(mode="json"),
    }
    if mutation == "missing_original":
        del payload["configuration_row"]
    with writer.transaction():
        audit = AuditLog(writer, clock)
        head = audit.append_pending(
            "CONFIGURATION_FIXTURE_DATA", plain_object(payload), AuditContext("HUMAN", "test")
        )
        insert_pending(writer, native, head.sequence)
        if mutation == "rollback":
            raise RuntimeError("PUBLIC_FIXTURE_ROLLBACK")


def test_native_configuration_absence_does_not_create_or_infer_user_rows(tmp_path: Path) -> None:
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        owner = store.core_writer
        assert NativeConfigurationRepository(owner).capture() is None
        assert owner.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM config"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(0,)]
    finally:
        store.close()


def test_actual_full_audit_preserves_complete_original_row_without_actor_inference(
    tmp_path: Path,
) -> None:
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    document = row(
        EXEC_GATE_READ_TIMEOUT_MS,
        "5000",
        rationale="public fixture only",
        evidence_refs=("fixture:configuration",),
    )
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        owner = store.core_writer
        owner.call(
            lambda writer: _seed_data(writer, document, store.clock),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        captured = NativeConfigurationRepository(owner).capture()
        assert captured is not None
        assert captured.owner is owner
        assert captured.clock is store.clock
        assert captured.rows == (canonical_bytes(document.model_dump(mode="json")),)
        decoded = OriginalConfigRow.model_validate_json(captured.rows[0], strict=True)
        assert decoded is not document
        assert decoded.rationale == "public fixture only"
        assert decoded.evidence_refs == ("fixture:configuration",)
        assert captured.head.sequence >= 1
        assert captured.data_version >= 0
        assert captured.schema_version >= 0
    finally:
        store.close()


@pytest.mark.parametrize("mutation", ["missing_original", "actor", "hash"])
def test_audit_actor_string_or_mismatched_materialization_never_becomes_original_config(
    tmp_path: Path, mutation: str
) -> None:
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    document = row(EXEC_GATE_READ_TIMEOUT_MS, "5000")
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        owner = store.core_writer
        owner.call(
            lambda writer: _seed_data(writer, document, store.clock, mutation),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        with pytest.raises((ConfigurationUnavailableError, AuditIntegrityError)):
            NativeConfigurationRepository(owner).capture()
        assert owner.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM config"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(1,)]
    finally:
        store.close()


def test_rolled_back_original_document_is_never_captured(tmp_path: Path) -> None:
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    document = row(EXEC_GATE_READ_TIMEOUT_MS, "5000")
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        owner = store.core_writer
        with pytest.raises(RuntimeError, match="PUBLIC_FIXTURE_ROLLBACK"):
            owner.call(
                lambda writer: _seed_data(writer, document, store.clock, "rollback"),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        assert NativeConfigurationRepository(owner).capture() is None
        assert owner.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM config"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(0,)]
    finally:
        store.close()
