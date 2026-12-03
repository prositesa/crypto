"""SAME Core FULL audit custody for prospective PAPER cost MODEL operands.

The caller awaits register_before_dispatch BEFORE original PRIMARY TX1/send.
This DATA publisher grants no dispatch, fill, quality, L2 reference or LE1 bound.
No table/financial writer is created and no existing native actor is modified.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader.store.audit_db import AuditContext, AuditLog
from trader.store.settings import SynchronousMode
from trader_domain.calibration_reference import (
    ProspectiveCostReference,
    decode_cost_reference,
    encode_cost_reference,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Generator

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread

PAPER_COST_REFERENCE_V1: Final = "PAPER_PROSPECTIVE_COST_REFERENCE_V1"
_COMPONENT: Final = "paper_calibration_reference"


@dataclass(frozen=True, slots=True)
class StoredCostReference:
    reference: ProspectiveCostReference
    audit_sequence: int
    payload_sha256: str


def _propagate_interruption(interrupted: asyncio.CancelledError | None) -> None:
    if interrupted is not None:
        raise interrupted


class CostReferenceRead:
    """One read value/error, owned by its caller; no history map or FULL receipt slot."""

    def __init__(
        self,
        work: Callable[
            [], Awaitable[tuple[StoredCostReference | None, asyncio.CancelledError | None]]
        ],
        check: Callable[[], None],
    ) -> None:
        self._work, self._check = work, check
        self._started = False
        self._pending = False
        self._completed = False
        self._result: StoredCostReference | None = None
        self._error: BaseException | None = None

    @property
    def pending(self) -> bool:
        return self._pending

    @property
    def completed(self) -> bool:
        return self._completed

    @property
    def result(self) -> StoredCostReference | None:
        return self._result

    @property
    def error(self) -> BaseException | None:
        return self._error

    def __await__(self) -> Generator[object, None, StoredCostReference | None]:
        return self.run().__await__()

    async def run(self) -> StoredCostReference | None:
        if self._started:
            raise RuntimeError("one original cost-reference read may run only once")
        self._started, self._pending = True, True
        try:
            result, interrupted = await self._work()
            # The SAME actual read completed. Retain its value before any
            # caller-H refusal or propagation of the original interruption.
            self._result, self._completed = result, True
            try:
                self._check()
            except BaseException as error:
                if interrupted is not None:
                    raise BaseExceptionGroup(
                        "cost-reference read interruption and final caller deadline",
                        [interrupted, error],
                    ) from None
                raise
            _propagate_interruption(interrupted)
        except BaseException as error:
            self._error = error
            raise
        else:
            return result
        finally:
            self._pending = False


class PaperCalibrationReferences:
    """Borrow one actual Core FULL owner; retain actual ACK on interruption."""

    def __init__(self, owner: WriterThread, *, actor: str, max_payload_bytes: int) -> None:
        if (
            owner.settings.path.name != "core.db"
            or owner.settings.synchronous is not SynchronousMode.FULL
        ):
            raise ValueError("prospective cost DATA requires the original Core FULL writer")
        if type(actor) is not str or not actor:
            raise ValueError("original actor is required")
        if type(max_payload_bytes) is not int or max_payload_bytes <= 0:
            raise ValueError("explicit positive original payload budget required")
        self._owner, self._maximum = owner, max_payload_bytes
        self._context = AuditContext(actor, _COMPONENT, RiskBook.PAPER)
        self._busy = False
        self._receipt: StoredCostReference | None = None
        self._error: BaseException | None = None

    @property
    def pending(self) -> bool:
        return self._busy

    @property
    def receipt(self) -> StoredCostReference | None:
        return self._receipt

    @property
    def error(self) -> BaseException | None:
        return self._error

    def _check(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or self._owner.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original prospective-cost deadline expired")

    def _payload(self, reference: ProspectiveCostReference) -> tuple[dict[str, object], str]:
        raw = encode_cost_reference(reference, max_bytes=self._maximum)
        payload: dict[str, object] = {
            "kind": PAPER_COST_REFERENCE_V1,
            "reference_id": reference.reference_id,
            "reference_json": raw.decode("ascii"),
        }
        encoded = canonical_bytes(payload)
        if len(encoded) > self._maximum:
            raise ValueError("original audit payload exceeds its explicit byte budget")
        return payload, encoded.decode("ascii")

    def _decode(self, row: tuple[object, ...]) -> StoredCostReference:
        sequence, payload, digest = row[:3]
        if type(sequence) is not int or type(payload) is not str or type(digest) is not str:
            raise ValueError("original cost-reference audit columns are incomplete")
        data = loads_strict(payload.encode("ascii"))
        if not isinstance(data, dict) or data.get("kind") != PAPER_COST_REFERENCE_V1:
            raise ValueError("original prospective cost DATA kind required")
        raw = data.get("reference_json")
        if type(raw) is not str:
            raise ValueError("original cost-reference body is missing")
        reference = decode_cost_reference(raw.encode("ascii"), max_bytes=self._maximum)
        if data.get("reference_id") != reference.reference_id:
            raise ValueError("stored original reference identity differs")
        return StoredCostReference(reference, sequence, digest)

    def _lookup(self, writer: WriterConnection, reference_id: str) -> tuple[object, ...] | None:
        rows = writer.query(
            "SELECT seq,payload_json,payload_hash,actor FROM audit_log "
            "WHERE action=? AND component=? AND book=? AND input_ref=? ORDER BY seq LIMIT 2",
            (PAPER_COST_REFERENCE_V1, _COMPONENT, RiskBook.PAPER.value, reference_id),
        )
        if len(rows) > 1:
            raise ValueError("multiple original cost-reference receipts share an identity")
        return None if not rows else rows[0]

    async def _owned[T](
        self, operation: Callable[[WriterConnection], T]
    ) -> tuple[T, asyncio.CancelledError | None]:
        if self._busy:
            raise RuntimeError("one original cost-reference operation is in flight")
        self._busy = True
        task = asyncio.create_task(self._owner.run(operation))
        interrupted: asyncio.CancelledError | None = None
        try:
            while True:
                try:
                    result = await asyncio.shield(task)
                except asyncio.CancelledError as error:
                    if task.cancelled():
                        raise
                    interrupted = error if interrupted is None else interrupted
                except BaseException as error:
                    if interrupted is not None:
                        raise BaseExceptionGroup(
                            "cost-reference cancellation and original writer failure",
                            [interrupted, error],
                        ) from None
                    raise
                else:
                    return result, interrupted
        except BaseException as error:
            self._error = error
            raise
        finally:
            self._busy = False

    async def register_before_dispatch(
        self, reference: ProspectiveCostReference, *, deadline_ns: int
    ) -> StoredCostReference:
        """Return after SAME AuditLog FULL; the native caller owns ordering to TX1."""
        payload, text = self._payload(reference)
        previous = self._receipt
        if previous is not None and previous.reference.reference_id == reference.reference_id:
            if self._payload(previous.reference)[1] != text:
                raise ValueError("changed duplicate original cost-reference identity")
            return previous
        self._check(deadline_ns)

        def operation(writer: WriterConnection) -> StoredCostReference:
            def check() -> None:
                self._check(deadline_ns)

            check()
            audit = AuditLog(writer, self._owner.clock, abort_check=check)
            with writer.transaction(check=check):
                audit.verify_new()
                old = self._lookup(writer, reference.reference_id)
                if old is not None:
                    if old[1] != text or old[3] != self._context.actor:
                        raise ValueError("changed duplicate original cost-reference identity")
                    return self._decode(old)
                head = audit.append_pending(
                    PAPER_COST_REFERENCE_V1,
                    payload,
                    self._context,
                    input_ref=reference.reference_id,
                )
                row = self._lookup(writer, reference.reference_id)
                if row is None or row[0] != head.sequence:
                    raise ValueError("original cost-reference audit receipt is missing")
                return self._decode(row)

        result, interrupted = await self._owned(operation)
        # No late clock check between actual FULL ACK and receipt installation.
        self._receipt = result
        if interrupted is not None:
            raise interrupted
        return result

    def read(self, reference_id: str, *, deadline_ns: int) -> CostReferenceRead:
        """One caller-owned bounded read, retaining its actual result on interruption."""
        if type(reference_id) is not str or not reference_id:
            raise ValueError("original reference identity required")
        self._check(deadline_ns)

        def operation(writer: WriterConnection) -> StoredCostReference | None:
            def check() -> None:
                self._check(deadline_ns)

            with writer.read_budget(check):
                AuditLog(writer, self._owner.clock, abort_check=check).verify_new()
                row = self._lookup(writer, reference_id)
                result = None if row is None else self._decode(row)
                check()
                return result

        async def work() -> tuple[StoredCostReference | None, asyncio.CancelledError | None]:
            self._check(deadline_ns)
            return await self._owned(operation)

        return CostReferenceRead(work, lambda: self._check(deadline_ns))
