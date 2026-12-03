"""Durable manual UUID/content association on the existing FULL Core Writer.

This repository owns no account, permission, risk or send authority. Its STARTED commit precedes
the first execution attempt. An interrupted STARTED row is UNKNOWN to a later caller: a retry
never executes it again. Original reconciliation must settle such a request from its own journal;
the HTTP retry, an elapsed timeout and a process restart cannot prove a write was not sent.

The first context/deadline/intent is retained. Repeated identical public form bytes return those
original bytes, even if a later context producer would observe a different clock or price. A
different form/device under the same UUID is refused. Terminal results are immutable.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog, now
from trader.store.migrate import require_full
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_S
from trader_domain.manual_order import ManualIntentContext, ManualOrderForm, MappedManualOrder
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import Sha256Hex

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import Row, WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock

_MINUTE_S: Final = 60  # The registered exec.manual.max_per_min business window, not a wait.
_COLUMNS: Final = (
    "request_id,device_digest,form_sha256,request_sha256,document_json,intent_id,"
    "deadline_mono_ns,claimed_utc_ns,state,result_json,audit_seq"
)
_SELECT: Final = (
    "SELECT request_id,device_digest,form_sha256,request_sha256,document_json,intent_id,"
    "deadline_mono_ns,claimed_utc_ns,state,result_json,audit_seq "
    "FROM manual_request WHERE request_id=?"
)
_INSERT: Final = (
    "INSERT INTO manual_request(request_id,device_digest,form_sha256,request_sha256,"
    "document_json,intent_id,deadline_mono_ns,claimed_utc_ns,state,result_json,audit_seq) "
    "VALUES(?,?,?,?,?,?,?,?,?,?,?)"
)


class ManualRequestState(StrEnum):
    STARTED = "STARTED"
    COMPLETE = "COMPLETE"
    UNKNOWN = "UNKNOWN"


class ManualRateRefusedError(RepositoryError):
    """A new UUID would exceed the actual configured manual request budget."""


class ManualRequestActor(BaseModel):
    """Observed original server/native-request metadata, never permission by itself.

    Only the actual fresh paired/native request owner produces this DATA. No field is accepted
    from the public order form and no HUMAN identity or allowed-peer default is invented here.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    peer_uid: Annotated[StrictInt, Field(ge=0)]
    device_digest: Sha256Hex
    verb: Literal[
        "orders.manual.preview",
        "orders.manual.submit",
        "orders.manual.close",
        "orders.manual.cancel",
    ]
    body_sha256: Sha256Hex


@dataclass(frozen=True, slots=True)
class ManualRequestRecord:
    request_id: str
    device_digest: str
    form_sha256: str
    request_sha256: str
    form: ManualOrderForm
    context: ManualIntentContext
    intent: TradeIntent
    deadline_mono_ns: int
    claimed_utc_ns: int
    state: ManualRequestState
    result: bytes | None
    actor: ManualRequestActor


@dataclass(frozen=True, slots=True)
class ManualRequestClaim:
    record: ManualRequestRecord
    acquired: bool


def _document(
    form: ManualOrderForm,
    context: ManualIntentContext,
    mapped: MappedManualOrder,
    actor: ManualRequestActor,
) -> dict[str, object]:
    return {
        "form": form.model_dump(mode="json"),
        "context": context.model_dump(mode="json"),
        "intent": mapped.intent.model_dump(mode="json"),
        "actor": actor.model_dump(mode="json"),
    }


def _payload(row: tuple[object, ...]) -> dict[str, object]:
    return dict(zip(_COLUMNS.split(",")[:-1], row[:-1], strict=True))


def _read(writer: WriterConnection, request_id: str, clock: Clock) -> ManualRequestRecord | None:
    rows = writer.query(_SELECT, (request_id,))
    if not rows:
        return None
    row = rows[0]
    if len(row) != len(_COLUMNS.split(",")):
        raise AuditIntegrityError("MANUAL_REQUEST_ROW_REFUSED")
    sequence = row[-1]
    if type(sequence) is not int:
        raise AuditIntegrityError("MANUAL_REQUEST_AUDIT_REFERENCE_REFUSED")
    audit = AuditLog(writer, clock)
    audit.verify_new()
    if audit.payload(sequence) != {"manual_request": _payload(row)}:
        raise AuditIntegrityError("MANUAL_REQUEST_AUDIT_EFFECT_MISMATCH")
    document_json, result_json = row[4], row[9]
    if type(document_json) is not str or (result_json is not None and type(result_json) is not str):
        raise AuditIntegrityError("MANUAL_REQUEST_DOCUMENT_REFUSED")
    document = loads_strict(document_json.encode("ascii"))
    if not isinstance(document, dict) or set(document) != {"form", "context", "intent", "actor"}:
        raise AuditIntegrityError("MANUAL_REQUEST_DOCUMENT_REFUSED")
    form = ManualOrderForm.model_validate(document["form"])
    context = ManualIntentContext.model_validate(document["context"])
    intent = TradeIntent.model_validate(document["intent"])
    actor = ManualRequestActor.model_validate(document["actor"])
    if (
        form.request_id != row[0]
        or canonical_sha256(document["form"]) != row[2]
        or canonical_sha256({"form": document["form"], "context": document["context"]}) != row[3]
        or intent.intent_id != row[5]
        or actor.device_digest != row[1]
    ):
        raise AuditIntegrityError("MANUAL_REQUEST_IDENTITY_MISMATCH")
    deadline, claimed, state = row[6], row[7], row[8]
    if type(deadline) is not int or type(claimed) is not int or type(state) is not str:
        raise AuditIntegrityError("MANUAL_REQUEST_STATE_REFUSED")
    return ManualRequestRecord(
        str(row[0]),
        str(row[1]),
        str(row[2]),
        str(row[3]),
        form,
        context,
        intent,
        deadline,
        claimed,
        ManualRequestState(state),
        None if result_json is None else result_json.encode("ascii"),
        actor,
    )


class ManualRequestRepository:
    """One existing native Core owner and the owner's finite functional journal wait."""

    def __init__(self, owner: WriterThread, *, timeout_ms: int) -> None:
        if (
            owner.schema.database_name != "core.db"
            or type(timeout_ms) is not int
            or timeout_ms <= 0
        ):
            raise RepositoryError("MANUAL_NATIVE_CORE_AND_WAIT_REQUIRED")
        self.owner, self.timeout_ms = owner, timeout_ms

    async def _run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        # call() preserves late commits on its original owner after a bounded caller timeout.
        task = asyncio.create_task(
            asyncio.to_thread(self.owner.call, operation, wait_timeout_ms=self.timeout_ms)
        )
        try:
            return await asyncio.shield(task)
        except BaseException as primary:
            try:
                await asyncio.shield(task)
            except BaseException as secondary:
                if secondary is not primary:
                    raise primary from secondary
            raise

    async def lookup(
        self, form: ManualOrderForm, *, actor: ManualRequestActor
    ) -> ManualRequestRecord | None:
        def read(writer: WriterConnection) -> ManualRequestRecord | None:
            record = _read(writer, form.request_id, self.owner.clock)
            self._same_request(record, form, actor)
            return record

        return await self._run(read)

    @staticmethod
    def _same_request(
        record: ManualRequestRecord | None, form: ManualOrderForm, actor: ManualRequestActor
    ) -> None:
        if record is not None and (
            record.actor != actor
            or record.form_sha256 != canonical_sha256(form.model_dump(mode="json"))
        ):
            raise RepositoryConflictError("MANUAL_UUID_ALREADY_BOUND")

    async def claim(
        self,
        form: ManualOrderForm,
        context: ManualIntentContext,
        mapped: MappedManualOrder,
        *,
        actor: ManualRequestActor,
        deadline_ns: int,
        max_per_min: int,
    ) -> ManualRequestClaim:
        digest = actor.device_digest
        if (
            type(deadline_ns) is not int
            or deadline_ns < 0
            or type(max_per_min) is not int
            or max_per_min <= 0
        ):
            raise RepositoryError("MANUAL_BUDGET_AND_DEADLINE_REQUIRED")
        document = _document(form, context, mapped, actor)
        expected = canonical_sha256({"form": document["form"], "context": document["context"]})
        if mapped.request_id != form.request_id or mapped.request_sha256 != expected:
            raise RepositoryError("MANUAL_MAPPING_BINDING_REQUIRED")

        def claim(writer: WriterConnection) -> ManualRequestClaim:
            require_full(writer)
            with writer.transaction():
                existing = _read(writer, form.request_id, self.owner.clock)
                self._same_request(existing, form, actor)
                if existing is not None:
                    return ManualRequestClaim(existing, acquired=False)
                at = now(self.owner.clock)
                count = writer.query(
                    "SELECT COUNT(*) FROM manual_request WHERE claimed_utc_ns>?",
                    (at - _MINUTE_S * NS_PER_S,),
                )[0][0]
                if type(count) is not int or count >= max_per_min:
                    raise ManualRateRefusedError("MANUAL_RATE_CAPPED")
                form_hash = canonical_sha256(document["form"])
                row: Row = (
                    form.request_id,
                    digest,
                    form_hash,
                    expected,
                    canonical_bytes(document).decode("ascii"),
                    mapped.intent.intent_id,
                    deadline_ns,
                    at,
                    ManualRequestState.STARTED.value,
                    None,
                    0,
                )
                audit = AuditLog(writer, self.owner.clock).append_pending(
                    "MANUAL_REQUEST_STARTED",
                    {"manual_request": _payload(row)},
                    AuditContext(
                        f"uid-{actor.peer_uid}", "manual.requests", RiskBook.LIVE, user=digest
                    ),
                )
                writer.execute(
                    _INSERT,
                    (*row[:-1], audit.sequence),
                )
            record = ManualRequestRecord(
                form.request_id,
                digest,
                form_hash,
                expected,
                form,
                context,
                mapped.intent,
                deadline_ns,
                at,
                ManualRequestState.STARTED,
                None,
                actor,
            )
            return ManualRequestClaim(record, acquired=True)

        return await self._run(claim)

    async def finish(
        self, record: ManualRequestRecord, result: bytes, *, state: ManualRequestState
    ) -> ManualRequestRecord:
        if state is ManualRequestState.STARTED:
            raise RepositoryError("MANUAL_TERMINAL_RESULT_REQUIRED")
        decoded = loads_strict(result)
        if not isinstance(decoded, dict) or (
            decoded.get("request_id") != record.request_id
            or decoded.get("intent_id") != record.intent.intent_id
        ):
            raise RepositoryError("MANUAL_RESULT_BINDING_REQUIRED")
        encoded = canonical_bytes(decoded).decode("ascii")

        def finish(writer: WriterConnection) -> ManualRequestRecord:
            require_full(writer)
            with writer.transaction():
                current = _read(writer, record.request_id, self.owner.clock)
                if current is None or current.request_sha256 != record.request_sha256:
                    raise RepositoryConflictError("MANUAL_FINISH_IDENTITY_REFUSED")
                if current.state is not ManualRequestState.STARTED:
                    if current.state is state and current.result == encoded.encode("ascii"):
                        return current
                    raise RepositoryConflictError("MANUAL_RESULT_ALREADY_RETAINED")
                rows = writer.query(_SELECT, (record.request_id,))
                proposed = (*rows[0][:8], state.value, encoded, 0)
                audit = AuditLog(writer, self.owner.clock).append_pending(
                    "MANUAL_REQUEST_FINISHED",
                    {"manual_request": _payload(proposed)},
                    AuditContext(
                        f"uid-{current.actor.peer_uid}",
                        "manual.requests",
                        RiskBook.LIVE,
                        user=current.device_digest,
                    ),
                )
                writer.execute(
                    "UPDATE manual_request SET state=?,result_json=?,audit_seq=? "
                    "WHERE request_id=? AND state='STARTED'",
                    (state.value, encoded, audit.sequence, record.request_id),
                )
            return replace(current, state=state, result=encoded.encode("ascii"))

        return await self._run(finish)
