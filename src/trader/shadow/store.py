"""Original Core FULL persistence for HYPOTHETICAL shadow DATA.

The injected Core writer owns SQL, commit and lifetime. No financial writer,
table or execution engine is created. Original batch identity survives restart.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Final

from pydantic import TypeAdapter

from trader.shadow.ledger import ShadowBatch
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.settings import SynchronousMode
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.paper_twin import TwinPair
from trader_domain.risk_intent import IntentKey, RiskBook
from trader_domain.venue_core import CoreSnapshot

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread

SHADOW_BATCH_RECORDED_V1: Final = "HYPOTHETICAL_SHADOW_BATCH_RECORDED_V1"
_COMPONENT: Final = "shadow"


def _codec() -> TypeAdapter[ShadowBatch]:
    codec = TypeAdapter(ShadowBatch)
    # Native dataclasses keep these original classes under TYPE_CHECKING.
    codec.rebuild(
        force=True,
        _types_namespace={
            "CoreSnapshot": CoreSnapshot,
            "IntentKey": IntentKey,
            "TwinPair": TwinPair,
            "Decimal": Decimal,
        },
    )
    return codec


@dataclass(frozen=True, slots=True)
class StoredShadowBatch:
    batch: ShadowBatch
    audit_sequence: int
    payload_sha256: str


class AuditShadowSink:
    """The existing ShadowStoreSink port over one original Core WriterThread."""

    def __init__(self, owner: WriterThread, *, actor: str, max_payload_bytes: int) -> None:
        if (
            owner.settings.path.name != "core.db"
            or owner.settings.synchronous is not SynchronousMode.FULL
        ):
            raise ValueError("shadow DATA requires the original Core FULL writer")
        if type(actor) is not str or not actor:
            raise ValueError("original shadow actor is required")
        if type(max_payload_bytes) is not int or max_payload_bytes <= 0:
            raise ValueError("explicit shadow payload byte budget required")
        self._owner, self._maximum = owner, max_payload_bytes
        self._context = AuditContext(actor, _COMPONENT, RiskBook.SIMULATION)
        self._codec = _codec()
        self._busy = False
        self._stored: StoredShadowBatch | None = None
        self._read: tuple[StoredShadowBatch, ...] = ()
        self._error: BaseException | None = None

    @property
    def pending(self) -> bool:
        return self._busy

    @property
    def stored(self) -> StoredShadowBatch | None:
        return self._stored

    @property
    def last_read(self) -> tuple[StoredShadowBatch, ...]:
        return self._read

    @property
    def error(self) -> BaseException | None:
        return self._error

    def _check(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or self._owner.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original shadow Store deadline expired")

    def _payload(self, batch: ShadowBatch) -> tuple[dict[str, object], str]:
        if type(batch) is not ShadowBatch or not batch.batch_id:
            raise TypeError("original typed shadow batch required")
        if any(
            row.snapshot.profile.capabilities.scope.book is not RiskBook.SIMULATION
            for row in batch.results
        ):
            raise ValueError("hypothetical results retain their simulated account")
        encoded = self._codec.dump_json(batch, warnings="error").decode("utf-8")
        payload: dict[str, object] = {
            "kind": SHADOW_BATCH_RECORDED_V1,
            "batch_id": batch.batch_id,
            "outcome": "HYPOTHETICAL",
            "batch_json": encoded,
        }
        raw = canonical_bytes(payload)
        if len(raw) > self._maximum:
            raise ValueError("shadow batch exceeds its explicit payload byte budget")
        return payload, raw.decode("ascii")

    def _decode(self, sequence: object, text: object, digest: object) -> StoredShadowBatch:
        if type(sequence) is not int or type(text) is not str or type(digest) is not str:
            raise ValueError("original shadow audit row is incomplete")
        payload = loads_strict(text.encode("utf-8"))
        if not isinstance(payload, dict) or (
            payload.get("kind") != SHADOW_BATCH_RECORDED_V1
            or payload.get("outcome") != "HYPOTHETICAL"
        ):
            raise ValueError("stored shadow row requires its HYPOTHETICAL DATA kind")
        encoded = payload.get("batch_json")
        if type(encoded) is not str:
            raise ValueError("original shadow batch JSON is missing")
        batch = self._codec.validate_json(encoded, strict=True)
        if batch.batch_id != payload.get("batch_id"):
            raise ValueError("shadow batch and original journal identity differ")
        return StoredShadowBatch(batch, sequence, digest)

    async def _owned[T](self, operation: Callable[[WriterConnection], T]) -> tuple[T, bool]:
        if self._busy:
            raise RuntimeError("one owned shadow Store operation is already in flight")
        self._busy = True
        task = asyncio.create_task(self._owner.run(operation))
        cancelled = False
        try:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    if task.cancelled():
                        task.result()
                    cancelled = True
            return task.result(), cancelled
        except BaseException as error:
            self._error = error
            raise
        finally:
            self._busy = False

    async def append(self, batch: ShadowBatch, *, deadline_ns: int) -> None:
        self._check(deadline_ns)
        payload, text = self._payload(batch)
        self._check(deadline_ns)

        def operation(writer: WriterConnection) -> StoredShadowBatch:
            self._check(deadline_ns)

            def check() -> None:
                self._check(deadline_ns)

            audit = AuditLog(writer, self._owner.clock, abort_check=check)
            with writer.transaction():
                with writer.read_budget(check):
                    audit.verify_new()
                    old = writer.query(
                        "SELECT seq,payload_json,payload_hash,actor,component,book "
                        "FROM audit_log WHERE action=? AND input_ref=? ORDER BY seq LIMIT 2",
                        (SHADOW_BATCH_RECORDED_V1, batch.batch_id),
                    )
                    if old:
                        if (
                            len(old) != 1
                            or old[0][1] != text
                            or old[0][3:]
                            != (
                                self._context.actor,
                                _COMPONENT,
                                RiskBook.SIMULATION.value,
                            )
                        ):
                            raise ValueError(
                                "shadow batch identity changed its original input/owner"
                            )
                        saved = self._decode(*old[0][:3])
                        self._check(deadline_ns)
                        return saved
                head = audit.append_pending(
                    SHADOW_BATCH_RECORDED_V1,
                    payload,
                    self._context,
                    input_ref=batch.batch_id,
                )
                rows = writer.query(
                    "SELECT payload_hash FROM audit_log WHERE seq=?", (head.sequence,)
                )
                digest = rows[0][0]
                if type(digest) is not str:
                    raise ValueError("original shadow AuditLog payload hash is missing")
                self._check(deadline_ns)
                return StoredShadowBatch(batch, head.sequence, digest)

        saved, cancelled = await self._owned(operation)
        self._stored = saved
        if cancelled:
            raise asyncio.CancelledError

    async def read(
        self,
        *,
        after_sequence: int,
        limit: int,
        deadline_ns: int,
    ) -> tuple[StoredShadowBatch, ...]:
        self._check(deadline_ns)
        if (
            type(after_sequence) is not int
            or after_sequence < 0
            or type(limit) is not int
            or limit <= 0
        ):
            raise ValueError("explicit original audit cursor and positive read limit required")

        def operation(writer: WriterConnection) -> tuple[StoredShadowBatch, ...]:
            def check() -> None:
                self._check(deadline_ns)

            with writer.read_budget(check):
                AuditLog(writer, self._owner.clock, abort_check=check).verify_new()
                rows = writer.query(
                    "SELECT seq,payload_json,payload_hash FROM audit_log "
                    "WHERE action=? AND component=? AND book=? AND seq>? ORDER BY seq LIMIT ?",
                    (
                        SHADOW_BATCH_RECORDED_V1,
                        _COMPONENT,
                        RiskBook.SIMULATION.value,
                        after_sequence,
                        limit,
                    ),
                )
                result = []
                for row in rows:
                    self._check(deadline_ns)
                    result.append(self._decode(*row))
                self._check(deadline_ns)
                return tuple(result)

        results, cancelled = await self._owned(operation)
        self._read = results
        if cancelled:
            raise asyncio.CancelledError
        return results
