"""The existing review queue on the original Core AuditLog and retained Writer.

Only DB-only callbacks see a synchronous ReviewQueueStore. The Core loop never
blocks on a Writer and no asyncio lock spans I/O. Snapshots/quotas are FULL before
an external call; they are not a second financial ledger or intake ACK store.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- One concrete Core owner and the existing ReviewDue state machine.
import asyncio
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.config.keys import MANAGE_REVIEW_INTERVAL_S, MANAGE_REVIEW_MAX_PER_DAY
from trader.plans.review import DAY_NS, ReviewDue, ReviewQueueState, ReviewUnavailableError
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.config.settings import Settings
    from trader.positions.manager import ExchangeClock
    from trader.store.connection import WriterConnection
    from trader.sys.service.brain_account_context import ContextIdentity
    from trader.sys.service.management_runtime import NativeManagementJournalOwner
    from trader_domain.management_horizon import ManagementOperationHorizonV1

QUEUE_ACTION = "execution.management-review-queue.state.v1"
QUEUE_PREFIX = "execution.management-review-queue."
_STATE = TypeAdapter(ReviewQueueState)
_FORMATS = {"trader.review-queue.v1", "trader.review-queue.v2"}


def review_queue_bytes(state: ReviewQueueState) -> bytes:
    if type(state) is not ReviewQueueState:
        raise TypeError("native review queue state required")
    version = (
        "trader.review-queue.v2"
        if any(row.batch.operation_horizon is not None for row in state.pending)
        else "trader.review-queue.v1"
    )
    return canonical_bytes({"format": version, "state": loads_strict(_STATE.dump_json(state))})


def review_queue_from_bytes(raw: bytes) -> ReviewQueueState:
    if type(raw) is not bytes:
        raise TypeError("immutable review queue bytes required")
    value = loads_strict(raw)
    if (
        type(value) is not dict
        or set(value) != {"format", "state"}
        or type(value["format"]) is not str
        or value["format"] not in _FORMATS
        or canonical_bytes(value) != raw
    ):
        raise AuditIntegrityError("MANAGEMENT_REVIEW_QUEUE_WIRE_REFUSED")
    state = _STATE.validate_json(canonical_bytes(value["state"]), strict=True)
    counters = (state.revision, state.last_clock_ns, state.day_index, state.reserved_today)
    if any(type(counter) is not int or counter < 0 for counter in counters):
        raise AuditIntegrityError("MANAGEMENT_REVIEW_QUEUE_COUNTER_REFUSED")
    if type(state.source_sequence) is not int or state.source_sequence < -1:
        raise AuditIntegrityError("MANAGEMENT_REVIEW_QUEUE_CURSOR_REFUSED")
    for pending in state.pending:
        if pending.prepared is not None:
            ReviewDue._bound(pending.batch, pending.prepared)
    # Roundtrip closes every nested dataclass shape, even when a TypeAdapter
    # would otherwise ignore an unknown key. No coercion/duplicate survives.
    if review_queue_bytes(state) != raw:
        raise AuditIntegrityError("MANAGEMENT_REVIEW_QUEUE_NONCANONICAL")
    return state


class _CallbackStore:
    def __init__(self, writer: WriterConnection, core: NativeManagementJournalOwner) -> None:
        self.writer, self.core = writer, core

    def load(self) -> ReviewQueueState | None:
        audit = AuditLog(self.writer, self.core._clock)
        audit.verify_new()
        result: ReviewQueueState | None = None
        for action, payload in audit.rows_with_prefix(QUEUE_PREFIX):
            if action != QUEUE_ACTION:
                raise AuditIntegrityError("MANAGEMENT_REVIEW_QUEUE_ACTION_REFUSED")
            current = review_queue_from_bytes(canonical_bytes(payload))
            if current.revision != (0 if result is None else result.revision + 1):
                raise AuditIntegrityError("MANAGEMENT_REVIEW_QUEUE_REVISION_REFUSED")
            result = current
        return result

    def commit(self, expected_revision: int | None, state: ReviewQueueState) -> None:
        if not self.writer.transaction_active:
            raise AuditIntegrityError("MANAGEMENT_REVIEW_QUEUE_ORIGINAL_FULL_REQUIRED")
        actual = self.load()
        revision = None if actual is None else actual.revision
        if revision != expected_revision or state.revision != (
            0 if revision is None else revision + 1
        ):
            raise AuditIntegrityError("MANAGEMENT_REVIEW_QUEUE_CAS_REFUSED")
        AuditLog(self.writer, self.core._clock).append_pending(
            QUEUE_ACTION,
            loads_strict(review_queue_bytes(state)),
            AuditContext("SYSTEM", "execution.management-review-queue", RiskBook.PAPER),
        )


@dataclass(frozen=True, slots=True)
class _SchedulingCursor:
    value: int

    def corrected_utc_ns(self) -> int:
        return self.value


type QueueChange = Callable[
    [ReviewDue, ReviewQueueState, int, int, ContextIdentity | None, WriterConnection],
    ReviewQueueState,
]


class NativeReviewQueueOwner:
    """Borrow the SAME Core Writer. There is no queue task, DB, cache truth or lock."""

    def __init__(
        self, *, core: NativeManagementJournalOwner, clock: ExchangeClock, settings: Settings
    ) -> None:
        self.core, self.clock = core, clock
        interval = settings.get(MANAGE_REVIEW_INTERVAL_S)
        maximum = settings.get(MANAGE_REVIEW_MAX_PER_DAY)
        if type(interval) is not int or type(maximum) is not int:
            raise TypeError("actual registered review settings required")
        self.interval_ns, self.maximum = interval * NS_PER_S, maximum

    async def transact(
        self,
        key: tuple[object, ...],
        change: QueueChange,
        *,
        deadline_ns: int,
        operation_horizon: ManagementOperationHorizonV1 | None = None,
    ) -> ReviewQueueState:
        observed = self.clock.corrected_utc_ns()
        if type(observed) is not int or observed < 0:
            raise ReviewUnavailableError("owned exchange scheduling time unavailable")

        def update(writer: WriterConnection) -> bytes:
            # Native filesystem identity reads happen on the Core worker BEFORE TX.
            try:
                identity: ContextIdentity | None = self.core._measured_identity()
            except (OSError, RuntimeError, ValueError):
                identity = None
            mono = self.core._clock.monotonic_ns()
            if operation_horizon is not None and (
                identity is None
                or operation_horizon.remaining_ns(
                    monotonic_ns=mono,
                    boot_id=identity.boot_id,
                    time_namespace=identity.time_namespace,
                )
                is None
            ):
                raise ReviewUnavailableError("original native review horizon unavailable")
            require_full(writer)
            with writer.transaction():
                store = _CallbackStore(writer, self.core)
                previous = store.load()
                expected = None if previous is None else previous.revision
                state = previous or ReviewQueueState(
                    revision=0,
                    last_clock_ns=observed,
                    source_sequence=-1,
                    day_index=observed // DAY_NS,
                )
                # This is a cadence cursor, NOT a clock sample or request expiry.
                # A backwards exchange step cannot refill yesterday's quota.
                cursor = max(observed, state.last_clock_ns)
                if state.day_index < cursor // DAY_NS:
                    state = replace(state, day_index=cursor // DAY_NS, reserved_today=0)
                due = ReviewDue(
                    clock=_SchedulingCursor(cursor),
                    store=store,
                    interval_ns=self.interval_ns,
                    max_per_day=self.maximum,
                    timeout_ns=None,
                )
                updated = change(due, state, cursor, mono, identity, writer)
                if updated == previous or (previous is None and updated == state):
                    # A missing queue is not created by a read/HOLD projection.
                    return review_queue_bytes(state)
                committed = due._save(updated, expected, cursor)
                return review_queue_bytes(committed)

        try:
            document = await self.core._run(
                ("review-queue", *key, deadline_ns), update, deadline_ns
            )
        except BaseException as original:
            if self.core._caller is asyncio.current_task():
                try:
                    await self.core.drain_original()
                except BaseException as physical:
                    if physical is original:
                        raise
                    raise BaseExceptionGroup(
                        "review queue and original Core callback failed", [original, physical]
                    ) from None
            raise
        if document is None:
            raise AuditIntegrityError("MANAGEMENT_REVIEW_QUEUE_OUTCOME_UNAVAILABLE")
        return review_queue_from_bytes(document)
