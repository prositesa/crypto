"""Run the existing two-pass autopsy policy in durable, restartable order.

The composition root supplies the original verified training source, the one
Store writer, the provider budget owner and the journaled brain dispatcher.
These protocols do not authenticate DATA or provide replacement implementations.
In particular, the source must apply the shared PAPER completeness barrier before
``prepare`` returns. A checkpoint is acknowledged only after its original FULL
transaction commits; brain responses are retained by their existing journal.

No lock or new scheduler is introduced. Concurrent calls rely on the existing
owners' compare-and-exchange and idempotent request keys, not an in-process flag.
An original caller-supplied monotonic deadline reaches every operation unchanged.
The only child task settles an admitted durable write before cancellation leaves;
the supplied ports retain and close their own bounded sessions on every path.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Protocol, Self

from pydantic import model_validator

from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS, LabModel, Ref
from trader_domain.learn_adapt import Proposer  # noqa: TC001 -- Pydantic resolves model fields at runtime.
from trader_domain.learn_autopsy import (
    AiVerdict,
    AutopsyJob,
    AutopsyReview,
    AutopsySelection,
    AutopsySkipped,
    AutopsyStage,
    BudgetDecision,
    Pass1Input,
    Pass1Record,
    Pass2Request,
    admit_pass2,
    merge_review,
    record_pass1,
    revalidate_review,
    select_for_autopsy,
    start_autopsy,
)
from trader_domain.learn_records import TrainingExample  # noqa: TC001 -- Pydantic resolves model fields at runtime.

if TYPE_CHECKING:
    from collections.abc import Coroutine

    from trader_domain.clock import Clock


class AutopsyRuntimeError(ValueError):
    """An original source, checkpoint or durable acknowledgment is inconsistent."""


class AutopsyDeadlineError(TimeoutError):
    """The caller's original operation horizon has ended."""


class AutopsySubject(LabModel):
    """The source's selected identity and decision-only input; never the full outcome.

    ``selection`` is used locally for policy and never passed to the first brain
    call. The source owns quality eligibility and original row verification.
    """

    example_id: Ref
    selection: AutopsySelection
    blind: Pass1Input

    @model_validator(mode="after")
    def bound(self) -> Self:
        if self.selection.identity != self.blind.identity:
            raise AutopsyRuntimeError("AUTOPSY_DECISION_IDENTITY_CHANGED")
        return self


class AutopsyReveal(LabModel):
    """Original source outcome, requested only after pass 1 is durably stored."""

    example: TrainingExample
    request: Pass2Request

    @model_validator(mode="after")
    def eligible(self) -> Self:
        outcome = self.example.outcome
        if outcome.excluded_from_learning:
            raise AutopsyRuntimeError("AUTOPSY_EXCLUDED_EXAMPLE")
        if (
            self.request.trade_id != self.example.identity.trade_id
            or self.request.realised_r != outcome.net_r
            or self.request.code.loss_class != outcome.loss_class
        ):
            raise AutopsyRuntimeError("AUTOPSY_OUTCOME_BINDING_CHANGED")
        return self


class AutopsyAnswer(LabModel):
    """Parsed second-pass response with its original journaled episode provenance."""

    verdict: AiVerdict
    reviewer: Proposer


type AutopsyRecord = AutopsyJob | AutopsySkipped | AutopsyReview
type AutopsyResult = AutopsySelection | AutopsySkipped | AutopsyReview


class AutopsyProgress(LabModel):
    """One stored checkpoint; the actual Store owns CAS and original source linkage."""

    subject: AutopsySubject
    record: AutopsyRecord

    @model_validator(mode="after")
    def bound(self) -> Self:
        current = self.record
        if isinstance(current, AutopsySkipped):
            if (
                current.trade_id != self.subject.selection.identity.trade_id
                or current.selection_reason != self.subject.selection.reason
            ):
                raise AutopsyRuntimeError("AUTOPSY_SKIP_SUBJECT_CHANGED")
            return self
        job = current.job if isinstance(current, AutopsyReview) else current
        if job.selection != self.subject.selection:
            raise AutopsyRuntimeError("AUTOPSY_CHECKPOINT_SUBJECT_CHANGED")
        if job.pass1 is not None:
            initial = start_autopsy(job.selection, job.budget)
            if not isinstance(initial, AutopsyJob):
                raise AutopsyRuntimeError("AUTOPSY_CHECKPOINT_BUDGET_CHANGED")
            # Reuse the original input-binding check at reads as well as writes.
            record_pass1(initial, self.subject.blind, job.pass1)
        return self


class AutopsySourcePort(Protocol):
    """The original training owner; absent/unknown/incomplete quality is refused.

    ``reveal`` verifies the example and code verdict against that same immutable
    source. When ``recorded_request`` exists it returns that original request,
    including its original timestamp, rather than minting a replacement reveal.
    """

    async def prepare(self, example_id: str, *, deadline_ns: int) -> AutopsySubject: ...

    async def reveal(
        self,
        example_id: str,
        pass1: Pass1Record,
        *,
        recorded_request: Pass2Request | None,
        deadline_ns: int,
    ) -> AutopsyReveal: ...


class AutopsyStorePort(Protocol):
    """The same durable Store owner, never a second database or journal writer.

    Reads verify the original audit/source/brain-response links. CAS compares the
    whole previous checkpoint and commits audit first with synchronous FULL.
    It returns exactly ``after`` only after durability; conflicts/errors remain
    visible. Cancellation cannot erase a completed commit. Every operation is
    bounded by the supplied original deadline and owns its resource cleanup.
    """

    async def load(self, example_id: str, *, deadline_ns: int) -> AutopsyProgress | None: ...

    async def compare_exchange(
        self,
        before: AutopsyProgress | None,
        after: AutopsyProgress,
        *,
        deadline_ns: int,
    ) -> AutopsyProgress: ...


class AutopsyBudgetPort(Protocol):
    """Original quota owner: lowest-priority reservation is idempotent per example.

    A retry returns the original provider decision and never debits a second
    autopsy. Its original journal determines the provider's actual daily use.
    """

    async def reserve(
        self, example_id: str, trade_id: str, *, deadline_ns: int
    ) -> BudgetDecision: ...


class AutopsyBrainPort(Protocol):
    """Existing journaled dispatcher; each request key has one retained answer.

    It validates actual reviewer/episode provenance and retains completed answers
    across cancellation/restart. It closes its children/pipes before returning
    an error. Pass 1 receives only ``blind``, never selection or outcome DATA.
    """

    async def pass1(
        self,
        blind: Pass1Input,
        budget: BudgetDecision,
        *,
        request_id: str,
        deadline_ns: int,
    ) -> Pass1Record: ...

    async def pass2(
        self,
        pass1: Pass1Record,
        request: Pass2Request,
        budget: BudgetDecision,
        *,
        request_id: str,
        deadline_ns: int,
    ) -> AutopsyAnswer: ...


async def _settle_write[T](write: Coroutine[object, object, T]) -> T:
    """Retain one admitted commit and surface its error even during cancellation."""
    task = asyncio.create_task(write, name="autopsy-journal-write")
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError as cancelled:
        # Each wait blocks on the same finite port operation. No polling, new
        # operation horizon or background writer survives the caller's return.
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except BaseException:  # noqa: BLE001 -- The child's exact error is retrieved and raised below.
                break
        try:
            task.result()
        except asyncio.CancelledError:
            raise cancelled from None
        except BaseException as error:  # noqa: BLE001 -- Preserve every original child failure beside cancellation.
            raise BaseExceptionGroup(
                "autopsy cancellation and durable write failure", [cancelled, error]
            ) from None
        raise


class AutopsyRunner:
    """Advance one verified example without taking any trading/configuration authority."""

    def __init__(
        self,
        source: AutopsySourcePort,
        store: AutopsyStorePort,
        budget: AutopsyBudgetPort,
        brain: AutopsyBrainPort,
        clock: Clock,
    ) -> None:
        self._source, self._store = source, store
        self._budget, self._brain, self._clock = budget, brain, clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
            raise ValueError("AUTOPSY_ORIGINAL_DEADLINE_REQUIRED")
        now = self._clock.monotonic_ns()
        if type(now) is not int or now < 0 or now >= deadline_ns:
            raise AutopsyDeadlineError("AUTOPSY_ORIGINAL_DEADLINE_ENDED")

    async def _save(
        self,
        before: AutopsyProgress | None,
        after: AutopsyProgress,
        deadline_ns: int,
    ) -> AutopsyProgress:
        self._deadline(deadline_ns)
        stored = await _settle_write(
            self._store.compare_exchange(before, after, deadline_ns=deadline_ns)
        )
        checked = AutopsyProgress.model_validate(stored)
        if checked != after:
            raise AutopsyRuntimeError("AUTOPSY_DURABLE_ACKNOWLEDGMENT_CHANGED")
        self._deadline(deadline_ns)
        return checked

    async def _reveal(
        self, subject: AutopsySubject, job: AutopsyJob, deadline_ns: int
    ) -> AutopsyReveal:
        if job.pass1 is None:
            raise AutopsyRuntimeError("AUTOPSY_STORED_PASS1_REQUIRED")
        self._deadline(deadline_ns)
        revealed = AutopsyReveal.model_validate(
            await self._source.reveal(
                subject.example_id,
                job.pass1,
                recorded_request=job.pass2,
                deadline_ns=deadline_ns,
            )
        )
        self._deadline(deadline_ns)
        example = revealed.example
        selected = select_for_autopsy(
            example.identity,
            realised_r=example.outcome.net_r,
            loss_class=example.outcome.loss_class,
            win_sample_rate=subject.selection.win_sample_rate,
        )
        if (
            example.example_id != subject.example_id
            or selected != subject.selection
            or example.plan != subject.blind.plan
            or example.context.pack_hash != subject.blind.pack_hash
            or example.timing.decision_ns != subject.blind.decision_ns
            or (job.pass2 is not None and revealed.request != job.pass2)
        ):
            raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_SOURCE_CHANGED")
        return revealed

    async def run(self, example_id: str, *, deadline_ns: int) -> AutopsyResult:
        """Resume original checkpoints; missing custody or an expired horizon stays an error."""
        if type(example_id) is not str or not 0 < len(example_id) <= MAX_REF_CHARS:
            raise ValueError("AUTOPSY_EXAMPLE_ID_REQUIRED")
        self._deadline(deadline_ns)
        subject = AutopsySubject.model_validate(
            await self._source.prepare(example_id, deadline_ns=deadline_ns)
        )
        if subject.example_id != example_id:
            raise AutopsyRuntimeError("AUTOPSY_EXAMPLE_ID_CHANGED")
        self._deadline(deadline_ns)
        progress = await self._store.load(example_id, deadline_ns=deadline_ns)
        if progress is not None:
            progress = AutopsyProgress.model_validate(progress)
            if progress.subject != subject:
                raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_SUBJECT_CHANGED")
        self._deadline(deadline_ns)
        if not subject.selection.selected:
            if progress is not None:
                raise AutopsyRuntimeError("AUTOPSY_UNSELECTED_CHECKPOINT")
            return subject.selection
        if progress is None:
            self._deadline(deadline_ns)
            budget = await self._budget.reserve(
                example_id, subject.selection.identity.trade_id, deadline_ns=deadline_ns
            )
            initial = start_autopsy(subject.selection, budget)
            progress = await self._save(
                None, AutopsyProgress(subject=subject, record=initial), deadline_ns
            )
        return await self._advance(progress, deadline_ns)

    async def _advance(self, progress: AutopsyProgress, deadline_ns: int) -> AutopsyResult:
        subject, current = progress.subject, progress.record
        if isinstance(current, AutopsySkipped):
            return current
        if isinstance(current, AutopsyReview):
            revealed = await self._reveal(subject, current.job, deadline_ns)
            return revalidate_review(current, revealed.example)
        if current.stage is AutopsyStage.BUDGETED:
            self._deadline(deadline_ns)
            answer = await self._brain.pass1(
                subject.blind,
                current.budget,
                request_id=f"{subject.example_id}:pass1",
                deadline_ns=deadline_ns,
            )
            current = record_pass1(current, subject.blind, answer)
            progress = await self._save(
                progress, AutopsyProgress(subject=subject, record=current), deadline_ns
            )
        revealed = await self._reveal(subject, current, deadline_ns)
        if current.stage is AutopsyStage.PASS1_STORED:
            current = admit_pass2(current, revealed.request)
            progress = await self._save(
                progress, AutopsyProgress(subject=subject, record=current), deadline_ns
            )
        if current.pass1 is None or current.pass2 is None:
            raise AutopsyRuntimeError("AUTOPSY_ADMITTED_PASSES_REQUIRED")
        self._deadline(deadline_ns)
        answer2 = await self._brain.pass2(
            current.pass1,
            current.pass2,
            current.budget,
            request_id=f"{subject.example_id}:pass2",
            deadline_ns=deadline_ns,
        )
        review = merge_review(current, answer2.verdict, answer2.reviewer, revealed.example)
        await self._save(progress, AutopsyProgress(subject=subject, record=review), deadline_ns)
        return review
