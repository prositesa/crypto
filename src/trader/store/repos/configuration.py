"""Existing-only original configuration documents paired to the native audit chain.

This is a reader, not an authenticated HUMAN/governance writer. A generic actor
string is insufficient: the original complete ConfigRow must be in its verified
publication audit payload and match the materialized row. No schema is changed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader.config.errors import ConfigError, IssueKind, single_issue
from trader.config.keys import default_registry
from trader.config.registry import DefaultKind
from trader.config.rows import parse_row
from trader.config.settings import DEFAULT_VERSION, _check_row
from trader.store.audit_db import AuditHead, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import require_full
from trader.store.repos.base import load_row
from trader.store.repos.models import ConfigRow
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_records import content_hash

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.config.registry import AnyKey, Registry
    from trader.config.vocab import KeyClass
    from trader_domain.clock import Clock


_KEY_COLUMNS: Final = ("key", "version", "audit_seq")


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


@dataclass(frozen=True, slots=True)
class SelectedConfigurationAudit:
    """Specific original row metadata, never a HUMAN issuer or policy grant."""

    database_name: str
    sequence: int
    row_hash: str
    utc_ns: int
    payload_sha256: str


@dataclass(frozen=True, slots=True)
class SelectedConfigurationValue:
    """Immutable validated bytes; a registry default has version0 and no audit."""

    key: str
    key_class: KeyClass
    type_name: str
    version: int
    value_json: bytes
    original_row_json: bytes | None
    audit: SelectedConfigurationAudit | None
    source_bytes: int


@dataclass(frozen=True, slots=True)
class _SelectionLimits:
    names: int
    value: int
    document: int
    total: int
    audit_rows: int
    audit_bytes: int


def _selected_deadline(clock: Clock, deadline_ns: int) -> None:
    if type(deadline_ns) is not int or deadline_ns < 0:
        raise ConfigurationUnavailableError("CONFIGURATION_SELECTED_ORIGINAL_DEADLINE_REQUIRED")
    if clock.monotonic_ns() >= deadline_ns:
        raise TimeoutError("CONFIGURATION_SELECTED_DEADLINE_ENDED")


def _selected_audit_budget(writer: WriterConnection, limits: _SelectionLimits) -> None:
    # verify_new can fall back to genesis; preflight that whole physical prefix
    # without fetching its JSON bodies. This bounds raw payloads, not peak memory.
    rows = writer.query(
        "SELECT COUNT(*),COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM audit_log"
    )
    count, size = rows[0]
    if type(count) is not int or type(size) is not int or count < 0 or size < 0:
        raise AuditIntegrityError("CONFIGURATION_SELECTED_AUDIT_SIZE_INVALID")
    if count > limits.audit_rows or size > limits.audit_bytes:
        raise ConfigurationUnavailableError("CONFIGURATION_SELECTED_AUDIT_ALLOCATION_LIMIT")


def _selected_default(
    registry: Registry,
    key: AnyKey,
    limits: _SelectionLimits,
    remaining: int,
    check: Callable[[], None],
) -> SelectedConfigurationValue:
    if key.default.kind is not DefaultKind.VALUE:
        raise single_issue(IssueKind.MISSING_REQUIRED, key.name, "the selected key is unset")
    check()
    raw = registry.adapter(key).dump_json(key.default.value, round_trip=True, warnings="error")
    check()
    if len(raw) > limits.value or len(raw) > remaining:
        raise ConfigurationUnavailableError("CONFIGURATION_SELECTED_SOURCE_ALLOCATION_LIMIT")
    registry.parse_value(key, raw.decode("utf-8"))
    check()
    return SelectedConfigurationValue(
        key.name, key.cls, key.type_name, DEFAULT_VERSION, raw, None, None, len(raw)
    )


def _selected_row(  # noqa: PLR0913 -- Same Writer, registry/key, original audit cut, explicit limits and budget checkpoint.
    writer: WriterConnection,
    registry: Registry,
    key: AnyKey,
    *,
    clock: Clock,
    verified_sequence: int,
    limits: _SelectionLimits,
    remaining: int,
    check: Callable[[], None],
) -> SelectedConfigurationValue:
    rows = writer.query(
        "SELECT version,audit_seq,typeof(value_json),length(CAST(value_json AS BLOB)),"
        "length(CAST(class_tag AS BLOB)),length(CAST(actor AS BLOB)),"
        "length(CAST(value_hash AS BLOB)) FROM config WHERE key=? ORDER BY version DESC LIMIT 1",
        (key.name,),
    )
    if not rows:
        return _selected_default(registry, key, limits, remaining, check)
    version, sequence, kind, value_size, class_size, actor_size, hash_size = rows[0]
    if (
        type(version) is not int
        or version < 1
        or type(sequence) is not int
        or not 0 < sequence <= verified_sequence
        or kind != "text"
        or type(value_size) is not int
        or not 0 <= value_size <= limits.value
        or type(class_size) is not int
        or not 1 <= class_size <= limits.document
        or type(actor_size) is not int
        or not 1 <= actor_size <= limits.document
        or type(hash_size) is not int
        or not 1 <= hash_size <= limits.document
    ):
        raise ConfigurationUnavailableError("CONFIGURATION_SELECTED_ROW_ALLOCATION_REFUSED")
    headers = writer.query(
        "SELECT database_name,row_hash,ts_utc_ns,payload_hash,typeof(payload_json),"
        "length(CAST(payload_json AS BLOB)) FROM audit_log WHERE seq=?",
        (sequence,),
    )
    if len(headers) != 1:
        raise AuditIntegrityError("CONFIGURATION_SELECTED_AUDIT_UNAVAILABLE")
    database, digest, timestamp, payload_hash, payload_kind, payload_size = headers[0]
    if (
        database != "core.db"
        or type(digest) is not str
        or type(timestamp) is not int
        or timestamp < 0
        or type(payload_hash) is not str
        or payload_kind != "text"
        or type(payload_size) is not int
        or payload_size < 1
    ):
        raise AuditIntegrityError("CONFIGURATION_SELECTED_AUDIT_METADATA_REFUSED")
    if payload_size > limits.document:
        raise ConfigurationUnavailableError("CONFIGURATION_SELECTED_DOCUMENT_ALLOCATION_LIMIT")
    charge = value_size + class_size + actor_size + hash_size + payload_size
    if charge > remaining:
        raise ConfigurationUnavailableError("CONFIGURATION_SELECTED_SOURCE_ALLOCATION_LIMIT")
    check()
    raw = _original_row(writer, key.name, version, sequence, clock)
    check()
    decoded = loads_strict(raw)
    check()
    if type(decoded) is not dict:
        raise AuditIntegrityError("CONFIGURATION_SELECTED_ORIGINAL_ROW_REQUIRED")
    row = parse_row(decoded)
    check()
    issues = _check_row(key, registry.rule_for(key.name), row)
    check()
    if issues:
        raise ConfigError(issues)
    registry.parse_value(key, row.value_json)
    check()
    return SelectedConfigurationValue(
        key.name,
        key.cls,
        key.type_name,
        version,
        row.value_json.encode("utf-8"),
        raw,
        SelectedConfigurationAudit(database, sequence, digest, timestamp, payload_hash),
        charge,
    )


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
        return self.owner.call(self._capture)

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

    def selected_pending(  # noqa: PLR0913 -- Explicit caller resources and original absolute horizon; no policy defaults.
        self,
        writer: WriterConnection,
        *,
        names: tuple[str, ...],
        deadline_ns: int,
        max_names: int,
        max_value_bytes: int,
        max_document_bytes: int,
        max_total_bytes: int,
        max_audit_rows: int,
        max_audit_bytes: int,
    ) -> tuple[SelectedConfigurationValue, ...]:
        """Read selected latest original rows inside the caller's same Core FULL.

        No job, transaction, bootstrap read or issuer is created. Input order is
        retained. source_bytes charges selected materialized text plus its audit
        payload (defaults charge their value bytes); it is not a peak-memory or
        global-audit budget. The separate audit bounds cover genesis fallback.
        """
        if not self.owner.audit_connection_is_owned(writer) or self.owner.clock is not self.clock:
            raise ConfigurationUnavailableError("CONFIGURATION_SELECTED_OWNED_WRITER_REQUIRED")
        if not writer.transaction_active:
            raise ConfigurationUnavailableError("CONFIGURATION_SELECTED_CALLER_FULL_REQUIRED")
        limits = _SelectionLimits(
            max_names,
            max_value_bytes,
            max_document_bytes,
            max_total_bytes,
            max_audit_rows,
            max_audit_bytes,
        )
        if any(
            type(value) is not int or value < 1
            for value in (
                limits.names,
                limits.value,
                limits.document,
                limits.total,
                limits.audit_rows,
                limits.audit_bytes,
            )
        ):
            raise ConfigurationUnavailableError("CONFIGURATION_SELECTED_ALLOCATIONS_REQUIRED")
        if (
            type(names) is not tuple
            or not names
            or len(names) > limits.names
            or any(type(name) is not str for name in names)
            or len(set(names)) != len(names)
        ):
            raise ConfigurationUnavailableError("CONFIGURATION_SELECTED_NAMES_REFUSED")

        def horizon() -> None:
            _selected_deadline(self.clock, deadline_ns)

        budget = (
            writer.narrow_read_budget(horizon)
            if writer._active_read_budget() is not None  # noqa: SLF001 -- Observe the current lease without replacing it.
            else writer.read_budget(horizon)
        )
        with budget:
            check = writer.check_read_budget
            check()
            require_full(writer)
            registry = default_registry()
            check()
            keys = []
            for name in names:
                check()
                keys.append(registry.resolve(name))
            _selected_audit_budget(writer, limits)
            audit = AuditLog(writer, self.clock, abort_check=check).verify_new()
            result = []
            used = 0
            for key in keys:
                check()
                selected = _selected_row(
                    writer,
                    registry,
                    key,
                    clock=self.clock,
                    verified_sequence=audit.sequence,
                    limits=limits,
                    remaining=limits.total - used,
                    check=check,
                )
                result.append(selected)
                used += selected.source_bytes
            check()
            return tuple(result)


# Original operations frozen at defining-module completion for native PAPER profile DATA.
# No constructor, read, dispatch or authority is created by these references.
_PAPER_PROFILE_REPOSITORY_INIT = NativeConfigurationRepository.__init__
_PAPER_PROFILE_CAPTURE = NativeConfigurationRepository.capture
_PAPER_PROFILE_CAPTURE_ROWS = NativeConfigurationRepository._capture  # noqa: SLF001 -- Defining-module original.
