"""Event-driven composition of the original PAPER and Core learning outboxes.

PAPER's existing outbox owns TRADE_COMPLETED; Core's existing outbox owns
TRAINING_RECORDED. Nothing copies PAPER events into another queue. The recorder
runs outside either Writer job because its source/quality reads and its Core
commit belong to different owners. Each off-loop step consumes at most one
event, settles before returning and admits no new I/O after cancellation.

The caller supplies the original monotonic deadline and policy. Missing native
training context, policy, P9 ownership or adaptation custody remains visible as
HOLD. In particular, a raw transition/opening_plan is not a TrainingExample.
This module starts no scheduler and owns neither Store nor provider lifetimes.
"""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.agent.brain.autopsy import (
    AutopsyClient,
    AutopsyHeldError,
    OriginalAutopsyOwner,
)
from trader.learn.memory.autopsy_ai import AutopsyAnswer, AutopsyRunner, _settle_write
from trader.learn.memory.native_source import (
    NativeAutopsySource,
    NativePaperResults,
    OriginalAutopsySourceUnavailableError,
)
from trader.learn.memory.native_store import (
    NativeAutopsyStore,
    original_deadline,
    original_owner_job,
)
from trader.learn.memory.refs import OriginalAutopsyStore
from trader.learn.record.recorder import RecordProgress, TrainingRecorder
from trader.store.repos.events import MAX_EVENT_BATCH, Outbox
from trader_domain.brain_autopsy import AutopsyPass1Completion, AutopsyPass2Completion
from trader_domain.lab_vocab import LabModel
from trader_domain.learn_autopsy import AutopsyReview, AutopsySkipped
from trader_domain.learn_records import AutopsyPolicy, Share  # noqa: TC001 -- Pydantic field resolution.

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.learn.adapt.book import AdaptBook
    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.learn_training import LearnTrainingRepository
    from trader_domain.learn_autopsy import BudgetDecision, Pass1Input, Pass1Record, Pass2Request
    from trader_domain.paper_results import PaperResultBatch
    from trader_domain.venue_models import VenueScope


class LearningPolicies(LabModel):
    """Required original policy values, supplied by the owning configuration path."""

    autopsy: AutopsyPolicy
    win_sample_rate: Share


class LearningRuntimeUnavailableError(RuntimeError):
    """A closed runtime or overlapping batch cannot start new work."""


@dataclass(frozen=True, slots=True)
class LearningHold:
    reason: str
    event_id: str | None = None
    example_id: str | None = None


@dataclass(frozen=True, slots=True)
class LearningBatch:
    training: RecordProgress
    autopsy_through: int
    reviewed: tuple[str, ...]
    skipped_budget: tuple[str, ...]
    not_selected: tuple[str, ...]
    excluded_autopsy: tuple[str, ...]
    holds: tuple[LearningHold, ...]
    new_holds: tuple[LearningHold, ...]


class _DeadlineOutbox(Outbox):
    """Apply the unchanged horizon inside the existing source Writer admission."""

    def __init__(
        self,
        source: Outbox,
        check: Callable[[], None],
    ) -> None:
        super().__init__(source.owner)
        self._source, self._check = source, check

    def _call[T](self, operation: Callable[[], T]) -> T:
        self._check()

        def admitted(_writer: WriterConnection) -> T:
            self._check()
            result = operation()
            # A late completed ACK stays durable and its late/error result stays
            # visible; the caller never assumes an uncommitted cursor.
            self._check()
            return result

        return self.owner.call(admitted)

    def cursor(self, consumer: str) -> tuple[int, int] | None:
        return self._call(lambda: self._source.cursor(consumer))

    def read(self, *, after: int, limit: int) -> tuple[OutboxEvent, ...]:
        return self._call(lambda: self._source.read(after=after, limit=limit))

    def acknowledge(
        self,
        consumer: str,
        *,
        through: int,
        expected_revision: int | None,
        before_commit: Callable[[], None] | None = None,
    ) -> tuple[int, int]:
        if before_commit is not None:
            return self._call(
                lambda: self._source.acknowledge(
                    consumer,
                    through=through,
                    expected_revision=expected_revision,
                    before_commit=before_commit,
                )
            )
        return self._call(
            lambda: self._source.acknowledge(
                consumer, through=through, expected_revision=expected_revision
            )
        )


class _DeadlinePaper:
    def __init__(self, source: NativePaperResults, check: Callable[[], None]) -> None:
        self.owner, self._source, self._check = source.owner, source, check

    def result_batches(
        self, scope: VenueScope, *, after: int, limit: int, deadline_ns: int | None = None
    ) -> tuple[PaperResultBatch, ...]:
        self._check()

        def admitted(_writer: WriterConnection) -> tuple[PaperResultBatch, ...]:
            self._check()
            result = self._source.result_batches(
                scope, after=after, limit=limit, deadline_ns=deadline_ns
            )
            self._check()
            return result

        return self.owner.call(admitted)


class _AutopsyPorts:
    """Translate the existing P9 client API, retaining its original custody checks."""

    def __init__(self, client: AutopsyClient, example_id: str) -> None:
        self.client, self.example_id = client, example_id

    async def reserve(self, example_id: str, trade_id: str, *, deadline_ns: int) -> BudgetDecision:
        if example_id != self.example_id:
            raise ValueError("LEARNING_AUTOPSY_EXAMPLE_CHANGED")
        budget = await self.client.reserve(example_id, deadline_ns=deadline_ns)
        if budget.trade_id != trade_id:
            raise ValueError("LEARNING_AUTOPSY_TRADE_CHANGED")
        return budget

    async def pass1(
        self,
        blind: Pass1Input,
        budget: BudgetDecision,
        *,
        request_id: str,
        deadline_ns: int,
    ) -> Pass1Record:
        request = await self.client.prepare_pass1(
            self.example_id, blind, budget, request_key=request_id, deadline_ns=deadline_ns
        )
        completed = await self.client.submit(request, deadline_ns=deadline_ns)
        if not isinstance(completed, AutopsyPass1Completion):
            raise TypeError("LEARNING_AUTOPSY_ORIGINAL_PASS_CHANGED")
        return completed.record

    async def pass2(
        self,
        pass1: Pass1Record,
        request: Pass2Request,
        budget: BudgetDecision,
        *,
        request_id: str,
        deadline_ns: int,
    ) -> AutopsyAnswer:
        original = await self.client.prepare_pass2(
            self.example_id,
            pass1,
            request,
            budget,
            request_key=request_id,
            deadline_ns=deadline_ns,
        )
        completed = await self.client.submit(original, deadline_ns=deadline_ns)
        if not isinstance(completed, AutopsyPass2Completion):
            raise TypeError("LEARNING_AUTOPSY_ORIGINAL_PASS_CHANGED")
        return AutopsyAnswer(verdict=completed.answer(), reviewer=completed.reviewer)


class LearningRuntime:
    """One bounded batch per outbox wake; the service retains its original event loop."""

    AUTOPSY_CONSUMER = "learn.autopsy.v1"

    def __init__(
        self,
        repository: LearnTrainingRepository,
        paper: NativePaperResults,
        *,
        policies: LearningPolicies | None,
        autopsy_owner: OriginalAutopsyOwner | None,
        adapt_book: AdaptBook | None,
    ) -> None:
        self.repository, self.paper = repository, paper
        self.policies, self.adapt_book = policies, adapt_book
        # These are two existing native outboxes, never a copied event channel.
        self.training_source = Outbox(paper.owner)
        self.autopsy_source = Outbox(repository.owner)
        self.autopsy_store = NativeAutopsyStore(repository)
        self.client = AutopsyClient(
            repository.clock, owner=autopsy_owner, store=OriginalAutopsyStore(repository)
        )
        self._active: asyncio.Task[LearningBatch] | None = None
        self._closed = False
        self._reported: set[LearningHold] = set()

    async def close(self) -> None:
        """Stop only this batch and join its children; shared Store/P9 owners remain open."""
        self._closed = True
        active = self._active
        if active is None:
            return
        active.cancel()

        async def joined() -> None:
            try:
                await active
            except asyncio.CancelledError:
                return

        await _settle_write(joined())

    def _check(self, deadline_ns: int) -> None:
        original_deadline(self.repository.clock, deadline_ns)

    async def _record_step(self, deadline_ns: int) -> tuple[int, RecordProgress]:
        cancelled = threading.Event()

        def check() -> None:
            if cancelled.is_set():
                raise asyncio.CancelledError
            self._check(deadline_ns)

        def work() -> tuple[int, RecordProgress]:
            check()
            source = _DeadlineOutbox(self.training_source, check)
            recorder = TrainingRecorder(source, self.repository, _DeadlinePaper(self.paper, check))
            cursor = source.cursor(recorder.consumer)
            before = 0 if cursor is None else cursor[0]
            return before, recorder.consume_once(deadline_ns=deadline_ns, limit=1)

        self._check(deadline_ns)
        # A single off-loop step avoids a Core Writer waiting on PAPER I/O. The
        # default executor is bounded; this runtime admits only one such step.
        task = asyncio.create_task(asyncio.to_thread(work), name="learning-record-step")
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError as cancellation:
            cancelled.set()
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except BaseException:  # noqa: BLE001 -- Re-raise the exact worker result below.
                    break
            try:
                task.result()
            except asyncio.CancelledError:
                raise cancellation from None
            except BaseException as error:  # noqa: BLE001 -- A writer failure cannot disappear during cancellation.
                raise BaseExceptionGroup(
                    "learning cancellation and record failure", [cancellation, error]
                ) from None
            raise

    async def _record(self, deadline_ns: int, limit: int) -> RecordProgress:
        recorded: list[str] = []
        excluded: list[str] = []
        latest = RecordProgress(0, (), (), None, None)
        for _ in range(limit):
            before, latest = await self._record_step(deadline_ns)
            recorded.extend(latest.recorded)
            excluded.extend(latest.excluded)
            if latest.held_event_id is not None or latest.through <= before:
                break
        return RecordProgress(
            latest.through,
            tuple(recorded),
            tuple(excluded),
            latest.held_event_id,
            latest.hold_reason,
        )

    @staticmethod
    def _example_id(event: OutboxEvent) -> str:
        original = event.payload.get("example")
        example_id = original.get("example_id") if isinstance(original, dict) else None
        if type(example_id) is not str:
            raise ValueError("LEARNING_ORIGINAL_TRAINING_EVENT_INVALID")
        return example_id

    async def _autopsy_event(self, event: OutboxEvent, deadline_ns: int) -> str | LearningHold:
        example_id = self._example_id(event)
        stored = await original_owner_job(
            self.repository.owner,
            self.repository.clock,
            lambda: self.repository.get_training(example_id),
            deadline_ns=deadline_ns,
        )
        if stored is None:
            return LearningHold("AUTOPSY_ORIGINAL_EXAMPLE_UNAVAILABLE", event.event_id, example_id)
        if stored.exclusions or stored.example.outcome.excluded_from_learning:
            return "EXCLUDED"
        if self.policies is None:
            return LearningHold("LEARNING_AUTOPSY_POLICY_UNAVAILABLE", event.event_id, example_id)
        source = NativeAutopsySource(
            self.repository,
            self.paper,
            win_sample_rate=self.policies.win_sample_rate,
            policy=self.policies.autopsy,
        )
        bridge = _AutopsyPorts(self.client, example_id)
        runner = AutopsyRunner(source, self.autopsy_store, bridge, bridge, self.repository.clock)
        try:
            result = await runner.run(example_id, deadline_ns=deadline_ns)
        except AutopsyHeldError as held:
            return LearningHold(held.reason.value, event.event_id, example_id)
        except OriginalAutopsySourceUnavailableError as missing:
            # The native source emits closed, fixed missing-contract codes. All
            # other source/Store/provider errors propagate with their identity.
            if len(missing.args) != 1 or type(missing.args[0]) is not str:
                raise
            return LearningHold(missing.args[0], event.event_id, example_id)
        if isinstance(result, AutopsyReview):
            disposition = "REVIEWED"
        elif isinstance(result, AutopsySkipped):
            disposition = "SKIPPED_BUDGET"
        else:
            disposition = "NOT_SELECTED"
        return disposition

    async def _adapt_holds(self, deadline_ns: int) -> tuple[LearningHold, ...]:
        if self.adapt_book is None:
            return (LearningHold("LEARNING_ADAPT_BOOK_UNAVAILABLE"),)
        view = self.adapt_book.view
        if view is None:
            view = await self.adapt_book.recover(deadline_ns=deadline_ns)
        holds = [LearningHold(reason) for reason in view.control.safe_holds]
        if view.stored.manifest is None:
            holds.append(LearningHold("ADAPT_ORIGINAL_POINTER_UNAVAILABLE"))
        return tuple(holds)

    async def _batch(self, deadline_ns: int, limit: int) -> LearningBatch:
        self._check(deadline_ns)
        training = await self._record(deadline_ns, limit)
        holds: list[LearningHold] = []
        if training.held_event_id is not None and training.hold_reason is not None:
            holds.append(LearningHold(training.hold_reason, training.held_event_id))
        holds.extend(await self._adapt_holds(deadline_ns))

        def page() -> tuple[tuple[int, int] | None, tuple[OutboxEvent, ...]]:
            cursor = self.autopsy_source.cursor(self.AUTOPSY_CONSUMER)
            through = 0 if cursor is None else cursor[0]
            return cursor, self.autopsy_source.read(after=through, limit=limit)

        cursor, events = await original_owner_job(
            self.repository.owner, self.repository.clock, page, deadline_ns=deadline_ns
        )
        through = 0 if cursor is None else cursor[0]
        revision = None if cursor is None else cursor[1]
        reviewed: list[str] = []
        skipped: list[str] = []
        unselected: list[str] = []
        excluded: list[str] = []
        for event in events:
            self._check(deadline_ns)
            if event.kind == "TRAINING_RECORDED":
                outcome = await self._autopsy_event(event, deadline_ns)
                if isinstance(outcome, LearningHold):
                    holds.append(outcome)
                    break
                example_id = self._example_id(event)
                if outcome == "REVIEWED":
                    reviewed.append(example_id)
                elif outcome == "SKIPPED_BUDGET":
                    skipped.append(example_id)
                elif outcome == "EXCLUDED":
                    excluded.append(example_id)
                else:
                    unselected.append(example_id)

            def acknowledge(
                sequence: int = event.sequence, expected: int | None = revision
            ) -> tuple[int, int]:
                return self.autopsy_source.acknowledge(
                    self.AUTOPSY_CONSUMER, through=sequence, expected_revision=expected
                )

            committed = await original_owner_job(
                self.repository.owner,
                self.repository.clock,
                acknowledge,
                deadline_ns=deadline_ns,
            )
            through, revision = committed
        self._check(deadline_ns)
        distinct = tuple(dict.fromkeys(holds))
        new = tuple(hold for hold in distinct if hold not in self._reported)
        self._reported = set(distinct)
        return LearningBatch(
            training,
            through,
            tuple(reviewed),
            tuple(skipped),
            tuple(unselected),
            tuple(excluded),
            distinct,
            new,
        )

    async def has_pending(self, *, deadline_ns: int) -> bool:
        """Read the actual original outboxes, bounded by the same drain horizon.

        This is a physical-prefix continuation hint only. No upstream-complete,
        healthy, admission or effect acknowledgment follows from an empty read.
        """
        self._check(deadline_ns)
        if self._closed:
            raise LearningRuntimeUnavailableError("LEARNING_RUNTIME_CLOSED")
        for source, consumer in (
            (self.training_source, "learn.training.v1"),
            (self.autopsy_source, self.AUTOPSY_CONSUMER),
        ):

            def read(
                writer: WriterConnection, source: Outbox = source, consumer: str = consumer
            ) -> bool:
                active = writer._active_read_budget() is not None  # noqa: SLF001 -- Preserve this original owner's parent lease.

                def check() -> None:
                    if active:
                        writer.check_read_budget()
                    self._check(deadline_ns)

                with (
                    writer.narrow_read_budget(lambda: self._check(deadline_ns))
                    if active
                    else writer.read_budget(check)
                ):
                    check()
                    cursor = source.cursor(consumer)
                    after = 0 if cursor is None else cursor[0]
                    pending = bool(source.read(after=after, limit=1))
                    check()
                    return pending

            if await _settle_write(source.owner.run(read)):
                self._check(deadline_ns)
                return True
        self._check(deadline_ns)
        return False

    async def run_once(self, *, deadline_ns: int, limit: int) -> LearningBatch:
        """Consume one bounded wake; callers never infer readiness from a returned DTO."""
        self._check(deadline_ns)
        if type(limit) is not int or not 1 <= limit <= MAX_EVENT_BATCH:
            raise ValueError("LEARNING_BATCH_BOUNDS_REFUSED")
        if self._closed:
            raise LearningRuntimeUnavailableError("LEARNING_RUNTIME_CLOSED")
        if self._active is not None:
            raise LearningRuntimeUnavailableError("LEARNING_BATCH_ALREADY_ACTIVE")
        active = asyncio.create_task(self._batch(deadline_ns, limit), name="learning-batch")
        self._active = active
        try:
            return await active
        finally:
            self._active = None
