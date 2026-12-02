"""Native LE11 checkpoints through the existing Core Store owner."""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.learn.memory.autopsy_ai import (
    AutopsyDeadlineError,
    AutopsyProgress,
    AutopsyRuntimeError,
    _settle_write,
)
from trader.store.repos.base import RepositoryConflictError
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_autopsy import (
    AutopsyJob,
    AutopsyReview,
    AutopsySkipped,
    AutopsyStage,
    Pass1Input,
    admit_pass2,
    record_pass1,
    revalidate_review,
    select_for_autopsy,
    start_autopsy,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from decimal import Decimal

    from trader.store.repos.learn_training import LearnTrainingRepository, StoredTraining
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock
    from trader_domain.learn_records import TrainingExample


def original_deadline(clock: Clock, deadline_ns: int) -> None:
    """Check the unchanged caller horizon in its original monotonic clock domain."""
    if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
        raise ValueError("AUTOPSY_ORIGINAL_DEADLINE_REQUIRED")
    moment = clock.monotonic_ns()
    if type(moment) is not int or moment < 0 or moment >= deadline_ns:
        raise AutopsyDeadlineError("AUTOPSY_ORIGINAL_DEADLINE_ENDED")


async def original_owner_job[T](
    owner: WriterThread,
    clock: Clock,
    operation: Callable[[], T],
    *,
    deadline_ns: int,
) -> T:
    """Settle one existing writer job, including its exact error, on cancellation."""
    original_deadline(clock, deadline_ns)

    def execute(_writer: object) -> T:
        original_deadline(clock, deadline_ns)
        result = operation()
        original_deadline(clock, deadline_ns)
        return result

    # Reuse the same lifetime rule as AutopsyRunner rather than abandoning a
    # Future after its original FULL transaction has already been admitted.
    return await _settle_write(owner.run(execute))


def original_blind(example: TrainingExample) -> Pass1Input:
    """Only references frozen at the decision; no close, return or C1 fields."""
    identity = example.identity
    refs = {
        identity.trade_intent_id,
        *(brain.original_output_ref for brain in example.brains),
    }
    refs.update(
        ref
        for ref in (identity.plan_id, identity.plan_family_id, identity.decision_id)
        if ref is not None
    )
    return Pass1Input(
        identity=identity,
        plan=example.plan,
        pack_hash=example.context.pack_hash,
        evidence_refs=tuple(sorted(refs)),
        decision_ns=example.timing.decision_ns,
    )


def original_subject_binding(
    progress: AutopsyProgress, stored: StoredTraining, *, rate: Decimal | None = None
) -> None:
    """Bind checkpoint DATA to the original immutable training observation."""
    example = stored.example
    if stored.exclusions or example.outcome.excluded_from_learning:
        raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_EXAMPLE_EXCLUDED")
    subject = progress.subject
    if subject.example_id != example.example_id or subject.blind != original_blind(example):
        raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_DECISION_CHANGED")
    selected = select_for_autopsy(
        example.identity,
        realised_r=example.outcome.net_r,
        loss_class=example.outcome.loss_class,
        win_sample_rate=subject.selection.win_sample_rate if rate is None else rate,
    )
    if selected != subject.selection:
        raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_SELECTION_CHANGED")


def original_transition(
    before: AutopsyProgress | None, after: AutopsyProgress, stored: StoredTraining
) -> None:
    """The original state machine advances one durable boundary at a time."""
    current = after.record
    if before is None:
        budget = current.budget if isinstance(current, (AutopsyJob, AutopsySkipped)) else None
        if budget is None or start_autopsy(after.subject.selection, budget) != current:
            raise AutopsyRuntimeError("AUTOPSY_INITIAL_BUDGET_CHECKPOINT_REQUIRED")
        return
    previous = before.record
    if before == after:
        return
    if not isinstance(previous, AutopsyJob):
        raise AutopsyRuntimeError("AUTOPSY_TERMINAL_CHECKPOINT_IMMUTABLE")
    if isinstance(current, AutopsyReview):
        if previous.stage is not AutopsyStage.PASS2_ADMITTED or current.job != previous:
            raise AutopsyRuntimeError("AUTOPSY_DURABLE_ADMISSION_REQUIRED")
        revalidate_review(current, stored.example)
        return
    if not isinstance(current, AutopsyJob):
        raise AutopsyRuntimeError("AUTOPSY_CHECKPOINT_CANNOT_REGRESS")
    if previous.stage is AutopsyStage.BUDGETED and current.pass1 is not None:
        expected = record_pass1(previous, before.subject.blind, current.pass1)
    elif previous.stage is AutopsyStage.PASS1_STORED and current.pass2 is not None:
        expected = admit_pass2(previous, current.pass2)
    else:
        raise AutopsyRuntimeError("AUTOPSY_DURABLE_STAGE_ORDER_REQUIRED")
    if current != expected:
        raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_STAGE_CHANGED")


class NativeAutopsyStore:
    """Original Core writer, audit-first FULL custody and complete-value CAS."""

    def __init__(self, repository: LearnTrainingRepository) -> None:
        self.repository = repository

    async def load(self, example_id: str, *, deadline_ns: int) -> AutopsyProgress | None:
        def read() -> AutopsyProgress | None:
            captured = self.repository.autopsy_capture(example_id)
            if captured is None:
                return None
            stored = self.repository.get_training(example_id)
            if stored is None:
                raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_EXAMPLE_UNAVAILABLE")
            progress = AutopsyProgress.from_bytes(captured[1])
            original_subject_binding(progress, stored)
            return progress

        return await original_owner_job(
            self.repository.owner, self.repository.clock, read, deadline_ns=deadline_ns
        )

    async def compare_exchange(
        self,
        before: AutopsyProgress | None,
        after: AutopsyProgress,
        *,
        deadline_ns: int,
    ) -> AutopsyProgress:
        example_id = after.subject.example_id
        if before is not None and before.subject != after.subject:
            raise AutopsyRuntimeError("AUTOPSY_CHECKPOINT_SUBJECT_CHANGED")
        prior_raw = None if before is None else before.canonical_bytes()
        after_raw = after.canonical_bytes()

        def write() -> AutopsyProgress:
            stored = self.repository.get_training(example_id)
            if stored is None:
                raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_EXAMPLE_UNAVAILABLE")
            original_subject_binding(after, stored)
            original_transition(before, after, stored)
            current = self.repository.autopsy_capture(example_id)
            current_raw = None if current is None else current[1]
            if before == after and current_raw == after_raw:
                return AutopsyProgress.from_bytes(after_raw)
            if current is not None and current_raw == after_raw:
                revision = current[0] - 1
                if (prior_raw is None) != (revision == 0):
                    raise RepositoryConflictError("AUTOPSY_CHECKPOINT_CAS_LOST")
            else:
                if current_raw != prior_raw:
                    raise RepositoryConflictError("AUTOPSY_CHECKPOINT_CAS_LOST")
                revision = 0 if current is None else current[0]
            committed = self.repository.autopsy_compare_exchange(
                example_id, revision, prior_raw, after_raw
            )
            if committed != after_raw:
                raise AutopsyRuntimeError("AUTOPSY_DURABLE_ACKNOWLEDGMENT_CHANGED")
            return AutopsyProgress.from_bytes(committed)

        return await original_owner_job(
            self.repository.owner, self.repository.clock, write, deadline_ns=deadline_ns
        )
