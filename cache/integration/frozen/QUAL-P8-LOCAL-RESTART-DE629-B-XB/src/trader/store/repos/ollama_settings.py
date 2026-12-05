"""UNAPPLIED private persistence primitive; authenticated SETTINGS ingress is absent.

Only a future original authenticated session may invoke this lower layer. It
checks DATA, the actual owning Core Writer, FULL and optimistic row versions;
it authenticates nobody. ConfigRow/AuditContext HUMAN text is row metadata, not
authority. No route, issuer, caller-actor argument or execution grant exists.

The future session must call _pending inside its own original authenticated
FULL and perform its actual admission recheck before COMMIT. _operation/_prepare
exercise the same private persistence lifetime; they are not a HUMAN ingress.
Only the original retained job supplies a completed result. A new job cannot
infer its own success from matching rows, values, an intent digest or an audit.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.config.rows import ActorRef, ConfigRow
from trader.config.vocab import ActorKind, KeyClass
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.base import effect_hash, insert_pending
from trader.store.repos.configuration import _original_row
from trader.store.repos.models import ConfigRow as MaterializedConfigRow
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.ollama_settings_write import OllamaSettingsIntent
from trader_domain.risk_records import content_hash

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread


class _OllamaSettingsConflictError(ValueError):
    def __init__(self) -> None:
        super().__init__("OLLAMA_SETTINGS_VERSION_CONFLICT")


@dataclass(frozen=True, slots=True)
class _PendingOllamaSettings:
    """Original row/audit DATA inside a FULL; not a completed receipt."""

    intent_sha256: str
    original_rows: tuple[bytes, ...]
    audit_sequences: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class _PersistedOllamaSettings:
    """Returned only after the owned FULL exits; still no authentication grant."""

    intent_sha256: str
    original_rows: tuple[bytes, ...]
    audit_sequences: tuple[int, ...]


def _entries(intent: OllamaSettingsIntent) -> tuple[tuple[str, int, int], ...]:
    values, versions = intent.values, intent.expected_versions
    return (
        ("provider.ollama.num_thread", values.num_thread, versions.num_thread),
        ("provider.ollama.num_ctx", values.num_ctx, versions.num_ctx),
        ("provider.ollama.num_predict", values.num_predict, versions.num_predict),
        ("provider.ollama.timeout_s", values.timeout_s, versions.timeout_s),
        (
            "provider.ollama.max_response_bytes",
            values.max_response_bytes,
            versions.max_response_bytes,
        ),
    )


def _materialized(document: ConfigRow) -> MaterializedConfigRow:
    return MaterializedConfigRow(
        key=document.key,
        version=document.version,
        class_tag=document.key_class.value,
        value_json=document.value_json,
        value_hash=content_hash(loads_strict(document.value_json.encode("ascii"))),
        actor=document.actor.kind.value,
        ts_utc_ns=document.ts_utc_ns,
    )


class _OllamaSettingsPersistence:
    """Borrow one original Writer, never open a Store, connection or worker."""

    def __init__(self, owner: WriterThread) -> None:
        if owner.schema.database_name != "core.db":
            raise ValueError("OLLAMA_SETTINGS_CORE_OWNER_REQUIRED")
        self.owner, self.clock = owner, owner.clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("OLLAMA_SETTINGS_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("OLLAMA_SETTINGS_DEADLINE_ENDED")

    def _owned(self, writer: WriterConnection) -> None:
        if self.owner.clock is not self.clock or not self.owner.audit_connection_is_owned(writer):
            raise ValueError("OLLAMA_SETTINGS_WRITER_NOT_OWNED")
        require_full(writer)

    def _prepare(self, intent: OllamaSettingsIntent, *, deadline_ns: int) -> _SettingsWrite:
        self._deadline(deadline_ns)
        validated = OllamaSettingsIntent.from_bytes(intent.canonical_bytes())
        return _SettingsWrite(self, validated, deadline_ns)

    def _versions(self, writer: WriterConnection, intent: OllamaSettingsIntent) -> None:
        for key, _value, expected in _entries(intent):
            rows = writer.query(
                "SELECT version,audit_seq FROM config WHERE key=? ORDER BY version DESC LIMIT 1",
                (key,),
            )
            if not rows:
                actual = 0
            else:
                version, sequence = rows[0]
                if (
                    type(version) is not int
                    or version < 1
                    or type(sequence) is not int
                    or sequence < 1
                ):
                    raise ValueError("OLLAMA_SETTINGS_ORIGINAL_ROW_KEY_REFUSED")
                _original_row(writer, key, version, sequence, self.clock)
                actual = version
            # Matching values/audits never substitute for this job's expected revision.
            if actual != expected:
                raise _OllamaSettingsConflictError
            if expected == (1 << 63) - 1:
                raise ValueError("OLLAMA_SETTINGS_VERSION_EXHAUSTED")

    def _pending(
        self, writer: WriterConnection, intent: OllamaSettingsIntent, *, deadline_ns: int
    ) -> _PendingOllamaSettings:
        """Pending DATA inside caller FULL; this function does not claim a commit.

        The future original SETTINGS session owns authentication and its final
        current-device check. This private function accepts no purported proof.
        """
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise ValueError("OLLAMA_SETTINGS_FULL_TRANSACTION_REQUIRED")
        intent = OllamaSettingsIntent.from_bytes(intent.canonical_bytes())
        audit = AuditLog(writer, self.clock, abort_check=lambda: self._deadline(deadline_ns))
        with writer.read_budget(lambda: self._deadline(deadline_ns)):
            audit.verify_new()
            self._versions(writer, intent)
        timestamp = self.clock.now_utc_ns()
        documents: list[bytes] = []
        sequences: list[int] = []
        for key, value, expected in _entries(intent):
            self._deadline(deadline_ns)
            document = ConfigRow(
                key=key,
                key_class=KeyClass.H,
                type_name="int",
                value_json=canonical_bytes(value).decode("ascii"),
                version=expected + 1,
                ts_utc_ns=timestamp,
                actor=ActorRef(kind=ActorKind.HUMAN),
            )
            native = _materialized(document)
            head = audit.append_pending(
                "OLLAMA_SETTINGS_ROW_DATA_V1",
                {
                    "table": "config",
                    "effect_hash": effect_hash(native),
                    "configuration_row": document.model_dump(mode="json"),
                    "settings_intent": intent.model_dump(mode="json"),
                },
                AuditContext("HUMAN", "config.ollama.private"),
                input_ref=intent.body_sha256,
                decision="ROW_DATA",
            )
            self._deadline(deadline_ns)
            insert_pending(writer, native, head.sequence)
            sequences.append(head.sequence)
            with writer.read_budget(lambda: self._deadline(deadline_ns)):
                raw = _original_row(writer, key, document.version, head.sequence, self.clock)
            if raw != canonical_bytes(document.model_dump(mode="json")):
                raise ValueError("OLLAMA_SETTINGS_ORIGINAL_READBACK_CHANGED")
            documents.append(raw)
        self._deadline(deadline_ns)
        return _PendingOllamaSettings(intent.body_sha256, tuple(documents), tuple(sequences))

    def _operation(
        self, writer: WriterConnection, intent: OllamaSettingsIntent, deadline_ns: int
    ) -> _PersistedOllamaSettings:
        self._deadline(deadline_ns)
        self._owned(writer)
        with writer.transaction():
            pending = self._pending(writer, intent, deadline_ns=deadline_ns)
            self._deadline(deadline_ns)
        # No post-commit clock movement fabricates a failed durable result.
        return _PersistedOllamaSettings(
            pending.intent_sha256, pending.original_rows, pending.audit_sequences
        )


class _SettingsWrite:
    """One retained original Writer.run job; no independent queue or retry owner."""

    def __init__(
        self, repository: _OllamaSettingsPersistence, intent: OllamaSettingsIntent, deadline_ns: int
    ) -> None:
        self._repository, self._intent, self._deadline_ns = repository, intent, deadline_ns
        self._task: asyncio.Task[_PersistedOllamaSettings] | None = None
        self._completed_result: _PersistedOllamaSettings | None = None
        self._completed_error: BaseException | None = None
        self._join_cancel: asyncio.CancelledError | None = None
        self._observed = False

    def _terminal(self, task: asyncio.Task[_PersistedOllamaSettings]) -> _PersistedOllamaSettings:
        if not self._observed:
            try:
                self._completed_result = task.result()
            except BaseException as error:  # noqa: BLE001 -- Retain the actual completed failure.
                self._completed_error = error
            self._observed = True
        if self._completed_error is not None:
            raise self._completed_error
        result = self._completed_result
        if result is None:
            raise RuntimeError("OLLAMA_SETTINGS_RESULT_UNCONFIRMED")
        return result

    async def _run_owned(self) -> _PersistedOllamaSettings:
        repository = self._repository
        repository._deadline(self._deadline_ns)  # noqa: SLF001 -- Same immutable private job deadline.
        # WriterThread.run executes _submit_work before its first await. There is
        # no suspension between this fresh check and that original submission.
        return await repository.owner.run(
            lambda writer: repository._operation(writer, self._intent, self._deadline_ns)  # noqa: SLF001 -- Same private persistence owner.
        )

    async def _join(self) -> _PersistedOllamaSettings:
        task = self._task
        if task is None:
            task = asyncio.create_task(self._run_owned())
            self._task = task
        cancelled: asyncio.CancelledError | None = None
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError as error:
                cancelled = cancelled or error
                self._join_cancel = self._join_cancel or error
            except BaseException:  # The original terminal exception is consumed below.
                if not task.done():
                    raise
        try:
            result = self._terminal(task)
        except BaseException as primary:  # Preserve error identity after the FULL ends.
            if cancelled is not None:
                primary.add_note("OLLAMA_SETTINGS_JOIN_CANCELLED_AFTER_OWNED_RESULT")
            raise
        if cancelled is not None:
            raise cancelled
        return result
