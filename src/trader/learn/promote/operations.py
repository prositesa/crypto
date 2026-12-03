"""Consume one verified original outbox event through the original Core desk.

The existing per-file reader owns event ID/payload/audit verification and cursor
ACK. This adapter opens no queue, timer or writer. Its source join must prepare
one actual native version, never fan out a global/cohort tick. Native join and
interval publishers remain separate production dependencies.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol

from trader.learn.promote.desk_sources import MissingOwner
from trader.learn.promote.models import INT64_MAX, ObserveStartInput, PromotionInput
from trader_domain.canonical_json import content_id

if TYPE_CHECKING:
    from trader.learn.promote.desk import CorePromotionDesk
    from trader.learn.promote.models import PromotionCommand, StoredPromotionResult
    from trader.store.repos.events import OutboxEvent


def promotion_event_operation_id(
    source_database: Literal["core.db", "paper.db"], event: OutboxEvent
) -> str:
    """The existing per-file original event operation identity."""
    return content_id("pmo_", {"source_database": source_database, "event_id": event.event_id})


@dataclass(frozen=True, slots=True)
class PromotionOperationUnavailable:
    """Explicit unresolved owner facts; this is not an outbox ACK or verdict."""

    missing_owners: tuple[str, ...]

    def __post_init__(self) -> None:
        if (
            type(self.missing_owners) is not tuple
            or not self.missing_owners
            or any(type(name) is not str or not name for name in self.missing_owners)
        ):
            raise ValueError("PROMOTION_OPERATION_MISSING_OWNERS_REQUIRED")


@dataclass(frozen=True, slots=True)
class PreparedPromotionOperation:
    """Original source-joined request and actual revisions, without substitutions."""

    request: PromotionCommand
    expected_revision: int
    expected_niche_revision: int

    def __post_init__(self) -> None:
        if not isinstance(self.request, (ObserveStartInput, PromotionInput)):
            raise TypeError("PROMOTION_OPERATION_ORIGINAL_REQUEST_REQUIRED")
        if any(
            type(revision) is not int or not 0 <= revision <= INT64_MAX
            for revision in (self.expected_revision, self.expected_niche_revision)
        ):
            raise ValueError("PROMOTION_OPERATION_ORIGINAL_REVISIONS_REQUIRED")


class PromotionOperationPreparePort(Protocol):
    async def prepare(
        self, event: OutboxEvent, *, deadline_ns: int
    ) -> PreparedPromotionOperation | PromotionOperationUnavailable:
        """Join original source facts for exactly one version, outside Writer jobs."""
        ...


class PromotionOperations:
    def __init__(
        self,
        desk: CorePromotionDesk,
        *,
        source_database: Literal["core.db", "paper.db"],
        prepare: PromotionOperationPreparePort | None,
    ) -> None:
        if source_database not in ("core.db", "paper.db"):
            raise ValueError("PROMOTION_OPERATION_ORIGINAL_DATABASE_REQUIRED")
        self.desk, self.source_database, self.prepare = desk, source_database, prepare

    def operation_id(self, event: OutboxEvent) -> str:
        """Native operation identity for this actual per-file delivered event."""
        return promotion_event_operation_id(self.source_database, event)

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("PROMOTION_OPERATION_ORIGINAL_DEADLINE_REQUIRED")
        if self.desk.repository.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PROMOTION_OPERATION_ORIGINAL_DEADLINE_ENDED")

    @staticmethod
    def _cancelled() -> None:
        task = asyncio.current_task()
        if task is not None and task.cancelling():
            raise asyncio.CancelledError

    @staticmethod
    def _event_unavailable(kind: str) -> PromotionOperationUnavailable | None:
        if kind not in ("EVAL_INTERVAL", "TRADE_COMPLETED", "STRATEGY_EVALUATION"):
            return PromotionOperationUnavailable(("ORIGINAL_PROMOTION_EVENT_PRODUCER",))
        return None

    async def _prepare_interval(
        self, event: OutboxEvent, deadline_ns: int
    ) -> PreparedPromotionOperation | PromotionOperationUnavailable:
        interval_source = self.desk.interval_source
        if self.source_database != "core.db" or interval_source is None:
            return PromotionOperationUnavailable(("ORIGINAL_EVAL_INTERVAL_PRODUCER",))
        context = await interval_source.prepare(event, deadline_ns=deadline_ns)
        if isinstance(context, MissingOwner):
            return PromotionOperationUnavailable((context.name,))
        request = self.desk.interval_command(context)
        if isinstance(request, MissingOwner):
            return PromotionOperationUnavailable((request.name,))
        return PreparedPromotionOperation(
            request, context.command.snapshot.revision, context.command.snapshot.niche_revision
        )

    async def consume(
        self, event: OutboxEvent, *, deadline_ns: int
    ) -> StoredPromotionResult | PromotionOperationUnavailable:
        self._cancelled()
        self._deadline(deadline_ns)
        operation_id = self.operation_id(event)
        original = await self.desk.repository.operation(operation_id, deadline_ns=deadline_ns)
        if original is not None:
            return original
        self._cancelled()
        self._deadline(deadline_ns)
        unavailable = self._event_unavailable(event.kind)
        if unavailable is not None:
            return unavailable
        if event.kind == "EVAL_INTERVAL":
            prepared = await self._prepare_interval(event, deadline_ns)
        else:
            prepare = self.prepare
            if prepare is None:
                return PromotionOperationUnavailable(("ORIGINAL_PROMOTION_SOURCE_JOIN",))
            prepared = await prepare.prepare(event, deadline_ns=deadline_ns)
        self._cancelled()
        self._deadline(deadline_ns)
        if isinstance(prepared, PromotionOperationUnavailable):
            return prepared
        if not isinstance(prepared, PreparedPromotionOperation):
            raise TypeError("PROMOTION_OPERATION_PREPARED_SOURCE_REQUIRED")
        request = prepared.request
        if request.trigger.value != event.kind:
            raise ValueError("PROMOTION_OPERATION_ORIGINAL_TRIGGER_MISMATCH")
        if isinstance(request, ObserveStartInput):
            return await self.desk.start_observe(
                request,
                operation_id=operation_id,
                expected_revision=prepared.expected_revision,
                expected_niche_revision=prepared.expected_niche_revision,
                deadline_ns=deadline_ns,
            )
        return await self.desk.evaluate(
            request,
            operation_id=operation_id,
            expected_revision=prepared.expected_revision,
            expected_niche_revision=prepared.expected_niche_revision,
            deadline_ns=deadline_ns,
        )
