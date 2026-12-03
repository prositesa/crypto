"""Normal-entry management records at the existing Core owner's async boundary.

This module opens no storage and owns no executor, queue, cache or acknowledgement.
The composition root supplies the retained Core Writer owner. That owner must do
the audit replay, revision CAS and FULL append in one physical Writer operation;
the typed port below is not evidence that this composition has happened.

The codec persists the supplied validated entry/profile and management state. It
never reconstructs entry history, risk R or a recovered-position exit profile.
"""

from typing import Literal, Protocol

from pydantic import (
    BaseModel,
    ConfigDict,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from trader.positions.manager import ManagementRecord
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.risk_intent import TradeRef

MANAGEMENT_STATE_ACTION = "execution.position-management.state.v1"
"""One versioned action in the existing Core audit chain, not another ledger."""


class ManagementJournalConflictError(ValueError):
    """The actual durable revision differs; the transaction authored no state."""


class ManagementJournalWireError(ValueError):
    """External journal bytes do not satisfy the versioned normal-entry codec."""


class _ManagementStateV1(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)

    v: Literal[1] = 1
    record: ManagementRecord

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native management state version1 required")
        return value

    @model_validator(mode="after")
    def _journal_shape(self) -> "_ManagementStateV1":
        record = self.record
        if record.revision < 0 or record.event_sequence < -1 or record.last_clock_ns < 0:
            raise ValueError("nonnegative management revision/clock and event cursor required")
        pending = tuple(item.command.intent.intent_id for item in record.pending)
        completed = record.completed_ids
        if (
            len(set(pending)) != len(pending)
            or len(set(completed)) != len(completed)
            or set(pending).intersection(completed)
        ):
            raise ValueError("pending and completed management identities must be distinct")
        if any(
            item.command.intent.trade_ref != record.trade.trade_ref
            or item.command.intent.book is not record.trade.entry.book
            for item in record.pending
        ):
            raise ValueError("pending management belongs to another trade or book")
        return self


def management_record_bytes(record: ManagementRecord) -> bytes:
    """Canonical versioned bytes of the supplied complete normal-entry record."""
    data = _ManagementStateV1(record=record).model_dump(mode="json")
    if record.original_tp_kind is None:
        del data["record"]["original_tp_kind"]
    if record.external_fills is None:
        del data["record"]["external_fills"]
    elif record.external_fills.owned_entry_quantity is None:
        del data["record"]["external_fills"]["owned_entry_quantity"]
    if record.external_fills is not None and record.external_fills.allocation_fill_id is None:
        del data["record"]["external_fills"]["allocation_fill_id"]
    return canonical_bytes(data)


def management_record_from_bytes(document: bytes) -> ManagementRecord:
    """Decode external journal bytes through strict JSON and the actual constructors."""
    try:
        parsed = loads_strict(document)
        wire = canonical_bytes(parsed)
        native = _ManagementStateV1.model_validate_json(wire)
    except (CanonicalJsonError, ValidationError) as error:
        raise ManagementJournalWireError("invalid management journal wire") from error
    if management_record_bytes(native.record) != wire:
        raise ManagementJournalWireError("management journal fields require canonical wire types")
    return native.record


class RetainedManagementJournalOwner(Protocol):
    """The original Core owner, supplied by the service composition root.

    It retains the physical job before awaiting it. Cancellation/timeout of an
    observer does not cancel FULL, release its Writer or imply rollback. The same
    operation must collect its original result, including an already completed
    commit; a different operation must never collect that result. Cleanup and
    errors remain owned and observable on every path.

    deadline_ns is this DB call's ORIGINAL absolute monotonic observation bound
    in the current native clock domain. Retrying collection of the same physical
    job must not renew it. A completed result is not erased by a later timeout.

    This DB wait bound is NOT the original management execution horizon. The
    actual Core/OMS owner must retain that horizon and boot identity separately;
    no new send authority follows from a fresh read-call budget or UTC created_ns.
    This client has no facts from which to reconstruct that execution horizon.
    """

    async def read_state(self, trade_ref: str, *, deadline_ns: int) -> bytes | None:
        """Verify/replay this trade's complete committed state on the same Core owner."""
        ...

    async def write_state(
        self, expected_revision: int | None, document: bytes, *, deadline_ns: int
    ) -> None:
        """CAS and append MANAGEMENT_STATE_ACTION atomically in existing Core FULL.

        None creates only an absent trade. Otherwise revision must advance by
        exactly one and the frozen trade must remain identical. A conflict raises
        ManagementJournalConflictError without authoring a row. Return only after
        observing the actual commit, never merely after scheduling it.
        """
        ...


def _deadline(deadline_ns: int) -> None:
    if type(deadline_ns) is not int or deadline_ns <= 0:
        raise ValueError("original native journal call deadline required")


class NativeManagementJournal:
    """Async normal-entry journal client; actual persistence belongs to its owner.

    There is deliberately no synchronous load/commit or snapshot mirror. Existing
    in-memory ManagementJournal implementations keep their synchronous API; the
    manager needs the explicit async-journal ABI before using this client.
    """

    def __init__(self, owner: RetainedManagementJournalOwner) -> None:
        self._owner = owner

    async def load_async(self, trade_ref: str, *, deadline_ns: int) -> ManagementRecord | None:
        _deadline(deadline_ns)
        TypeAdapter(TradeRef).validate_python(trade_ref, strict=True)
        document = await self._owner.read_state(trade_ref, deadline_ns=deadline_ns)
        if document is None:
            return None
        record = management_record_from_bytes(document)
        if record.trade.trade_ref != trade_ref:
            raise ValueError("journal answered another management trade")
        return record

    async def commit_async(
        self, expected_revision: int | None, record: ManagementRecord, *, deadline_ns: int
    ) -> None:
        _deadline(deadline_ns)
        if expected_revision is None:
            if record.revision != 0:
                raise ValueError("a new management trade starts at revision0")
        elif (
            type(expected_revision) is not int
            or expected_revision < 0
            or record.revision != expected_revision + 1
        ):
            raise ValueError("a management commit advances exactly one revision")
        await self._owner.write_state(
            expected_revision, management_record_bytes(record), deadline_ns=deadline_ns
        )
