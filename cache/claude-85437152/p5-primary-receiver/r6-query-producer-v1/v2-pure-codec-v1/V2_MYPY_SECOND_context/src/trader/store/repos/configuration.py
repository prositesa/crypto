"""Existing-only original configuration documents paired to the native audit chain.

This is a reader, not an authenticated HUMAN/governance writer. A generic actor
string is insufficient: the original complete ConfigRow must be in its verified
publication audit payload and match the materialized row. No schema is changed.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MethodType
from typing import TYPE_CHECKING, Final

from trader.store.audit_db import AuditHead, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import load_row
from trader.store.repos.models import ConfigRow
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_records import content_hash

if TYPE_CHECKING:
    from trader_domain.clock import Clock


_KEY_COLUMNS: Final = ("key", "version", "audit_seq")
_ORIGINAL_CALL: Final = WriterThread.call


class ConfigurationUnavailableError(ValueError):
    """No complete native original-row publication can be consumed."""


@dataclass(frozen=True, slots=True)
class ConfigurationCapture:
    """Verified startup DATA, never an active configuration/actor approval token."""

    owner: WriterThread
    clock: Clock
    head: AuditHead
    data_version: int
    schema_version: int
    rows: tuple[bytes, ...]


def _native_version(writer: WriterConnection, sql: str) -> int:
    rows = writer.query(sql)
    if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not int or rows[0][0] < 0:
        raise ConfigurationUnavailableError("CONFIGURATION_NATIVE_VERSION_UNAVAILABLE")
    return rows[0][0]


def _original_row(
    writer: WriterConnection, key: str, version: int, sequence: int, clock: Clock
) -> bytes:
    native = load_row(writer, ConfigRow, (key, version), clock)
    if type(native) is not ConfigRow:
        raise ConfigurationUnavailableError("CONFIGURATION_ROW_UNAVAILABLE")
    payload = AuditLog(writer, clock).payload(sequence)
    original = payload.get("configuration_row")
    if type(original) is not dict:
        # Do not reconstruct type/ActorRef/governance evidence from short columns.
        raise ConfigurationUnavailableError("CONFIGURATION_ORIGINAL_DOCUMENT_UNAVAILABLE")
    raw = canonical_bytes(original)
    actor = original.get("actor")
    value_json = original.get("value_json")
    if type(actor) is not dict or type(actor.get("kind")) is not str or type(value_json) is not str:
        raise ConfigurationUnavailableError("CONFIGURATION_ORIGINAL_DOCUMENT_REFUSED")
    value = loads_strict(value_json.encode("utf-8"))
    if (
        native.key != original.get("key")
        or type(original.get("version")) is not int
        or native.version != original.get("version")
        or native.class_tag != original.get("key_class")
        or native.value_json != value_json
        or native.value_hash != content_hash(value)
        or native.actor != actor["kind"]
        or type(original.get("ts_utc_ns")) is not int
        or native.ts_utc_ns != original.get("ts_utc_ns")
    ):
        raise AuditIntegrityError("CONFIGURATION_ORIGINAL_MATERIALIZED_MISMATCH")
    return raw


class NativeConfigurationRepository:
    """One actual FULL Core owner; capture runs only in its native startup worker."""

    def __init__(self, owner: WriterThread) -> None:
        if type(owner) is not WriterThread or owner.schema.database_name != "core.db":
            raise ConfigurationUnavailableError("CONFIGURATION_NATIVE_CORE_OWNER_REQUIRED")
        self.owner, self.clock = owner, owner.clock

    def capture(self) -> ConfigurationCapture | None:
        operation = self.owner.call
        if (
            type(operation) is not MethodType
            or operation.__self__ is not self.owner
            or operation.__func__ is not _ORIGINAL_CALL
        ):
            raise ConfigurationUnavailableError("CONFIGURATION_NATIVE_CALL_CHANGED")
        return _ORIGINAL_CALL(self.owner, self._capture)

    def _capture(self, writer: WriterConnection) -> ConfigurationCapture | None:
        if (
            type(writer) is not WriterConnection
            or self.owner._writer is not writer  # noqa: SLF001 -- Actual owning callback, not donated handle.
            or writer.settings.path.name != "core.db"
            or self.owner.clock is not self.clock
        ):
            raise ConfigurationUnavailableError("CONFIGURATION_NATIVE_OWNER_CHANGED")
        with writer.transaction():
            keys = writer.query("SELECT key,version,audit_seq FROM config ORDER BY key,version")
            if not keys:
                return None
            before = _native_version(writer, "PRAGMA data_version")
            schema = _native_version(writer, "PRAGMA schema_version")
            head = AuditLog(writer, self.clock).verify()
            documents: list[bytes] = []
            for row in keys:
                if (
                    len(row) != len(_KEY_COLUMNS)
                    or type(row[0]) is not str
                    or type(row[1]) is not int
                    or row[1] < 1
                    or type(row[2]) is not int
                    or not 0 < row[2] <= head.sequence
                ):
                    raise ConfigurationUnavailableError("CONFIGURATION_NATIVE_ROW_KEY_REFUSED")
                documents.append(_original_row(writer, row[0], row[1], row[2], self.clock))
            if (
                _native_version(writer, "PRAGMA data_version") != before
                or _native_version(writer, "PRAGMA schema_version") != schema
                or AuditLog(writer, self.clock).head() != head
            ):
                raise ConfigurationUnavailableError("CONFIGURATION_CAPTURE_CHANGED")
            return ConfigurationCapture(
                self.owner, self.clock, head, before, schema, tuple(documents)
            )


# Original operations frozen at defining-module completion for native PAPER profile DATA.
# No constructor, read, dispatch or authority is created by these references.
_PAPER_PROFILE_REPOSITORY_INIT = NativeConfigurationRepository.__init__
_PAPER_PROFILE_CAPTURE = NativeConfigurationRepository.capture
_PAPER_PROFILE_CAPTURE_ROWS = NativeConfigurationRepository._capture  # noqa: SLF001 -- Defining-module original.
