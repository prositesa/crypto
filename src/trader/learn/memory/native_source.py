"""Original PAPER/Store source for the two-pass autopsy.

The composition root supplies the real PaperRepository and HUMAN-owned policy.
No provider is called here. Missing measured C1 facts remain an explicit hold.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from trader.learn.memory.autopsy_ai import (
    AutopsyProgress,
    AutopsyReveal,
    AutopsyRuntimeError,
    AutopsySubject,
)
from trader.learn.memory.native_store import (
    original_blind,
    original_deadline,
    original_owner_job,
    original_subject_binding,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.learn_autopsy import (
    AutopsyJob,
    AutopsyReview,
    AutopsyStage,
    CodeVerdict,
    Pass1Record,
    Pass2Request,
    select_for_autopsy,
)
from trader_domain.learn_records import C1Facts, LossInputs, c1_causes, loss_class
from trader_domain.paper_results import PaperResultBatch, eligible_paper_results
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope

if TYPE_CHECKING:
    from decimal import Decimal

    from trader.store.repos.learn_training import LearnTrainingRepository, StoredTraining
    from trader.store.writer_thread import WriterThread
    from trader_domain.learn_records import AutopsyPolicy


class OriginalAutopsySourceUnavailableError(AutopsyRuntimeError):
    """A required original source fact is absent; no invented substitute."""


class NativePaperResults(Protocol):
    owner: WriterThread

    def result_batches(
        self, scope: VenueScope, *, after: int, limit: int, deadline_ns: int | None = None
    ) -> tuple[PaperResultBatch, ...]: ...


class NativeAutopsySource:
    def __init__(
        self,
        repository: LearnTrainingRepository,
        paper: NativePaperResults,
        *,
        win_sample_rate: Decimal,
        policy: AutopsyPolicy,
    ) -> None:
        self.repository, self.paper = repository, paper
        self.win_sample_rate, self.policy = win_sample_rate, policy

    async def _original(self, example_id: str, deadline_ns: int) -> StoredTraining:
        stored = await original_owner_job(
            self.repository.owner,
            self.repository.clock,
            lambda: self.repository.get_training(example_id),
            deadline_ns=deadline_ns,
        )
        if stored is None:
            raise OriginalAutopsySourceUnavailableError("AUTOPSY_ORIGINAL_EXAMPLE_UNAVAILABLE")
        example = stored.example
        if (
            example.identity.book is not RiskBook.PAPER
            or stored.exclusions
            or example.outcome.excluded_from_learning
        ):
            raise OriginalAutopsySourceUnavailableError("AUTOPSY_ORIGINAL_EXAMPLE_EXCLUDED")
        source = loads_strict(stored.source_json)
        sequence = source.get("paper_result_sequence") if isinstance(source, dict) else None
        event_id = source.get("paper_result_event_id") if isinstance(source, dict) else None
        if type(sequence) is not int or sequence < 1 or type(event_id) is not str:
            raise OriginalAutopsySourceUnavailableError("AUTOPSY_ORIGINAL_PAPER_CUT_UNAVAILABLE")
        scope = VenueScope(
            book=RiskBook.PAPER,
            venue_id=example.identity.venue,
            segment=example.identity.key.segment,
        )
        batches = await original_owner_job(
            self.paper.owner,
            self.repository.clock,
            lambda: self.paper.result_batches(
                scope, after=sequence - 1, limit=1, deadline_ns=deadline_ns
            ),
            deadline_ns=deadline_ns,
        )
        matches = tuple(
            batch
            for batch in batches
            if batch.saved.sequence == sequence
            and batch.saved.event_id == event_id
            and batch.saved.transition.scope == scope
            and batch.saved.transition.utc_ns == stored.closed_utc_ns
            and any(
                engine.profile.key == example.identity.key
                for engine in batch.saved.transition.state.engines
            )
        )
        if len(matches) != 1 or not eligible_paper_results(matches):
            raise OriginalAutopsySourceUnavailableError("AUTOPSY_PAPER_QUALITY_NOT_COMPLETE")
        return stored

    async def prepare(self, example_id: str, *, deadline_ns: int) -> AutopsySubject:
        stored = await self._original(example_id, deadline_ns)
        example = stored.example
        code = self._code(stored)
        selection = select_for_autopsy(
            example.identity,
            realised_r=example.outcome.net_r,
            loss_class=code.loss_class,
            win_sample_rate=self.win_sample_rate,
        )
        return AutopsySubject(
            example_id=example.example_id, selection=selection, blind=original_blind(example)
        )

    def _code(self, stored: StoredTraining) -> CodeVerdict:
        original = loads_strict(stored.source_json)
        if not isinstance(original, dict):
            raise OriginalAutopsySourceUnavailableError("AUTOPSY_ORIGINAL_CONTEXT_UNAVAILABLE")
        facts = original.get("c1_facts")
        if not isinstance(facts, dict):
            raise OriginalAutopsySourceUnavailableError("AUTOPSY_ORIGINAL_C1_FACTS_UNAVAILABLE")
        if original.get("c1_policy_hash") != self.policy.policy_hash:
            raise OriginalAutopsySourceUnavailableError("AUTOPSY_ORIGINAL_C1_POLICY_UNAVAILABLE")
        checks = c1_causes(C1Facts.from_bytes(canonical_bytes(facts)), self.policy)
        expected = None
        realised = stored.example.outcome.net_r
        if realised is None:
            raise OriginalAutopsySourceUnavailableError("AUTOPSY_ORIGINAL_RETURN_UNAVAILABLE")
        if realised < 0:
            raw_loss = original.get("loss_inputs")
            if not isinstance(raw_loss, dict):
                raise OriginalAutopsySourceUnavailableError(
                    "AUTOPSY_ORIGINAL_LOSS_FACTS_UNAVAILABLE"
                )
            inputs = LossInputs.from_bytes(canonical_bytes(raw_loss))
            if inputs.realised_r != realised:
                raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_LOSS_RETURN_CHANGED")
            expected = loss_class(
                process_score=inputs.process_score,
                realised_r=inputs.realised_r,
                planned_loss_r=inputs.planned_loss_r,
                primary_cause=inputs.primary_cause,
                checks=checks,
                policy=self.policy,
            )
        if expected != stored.example.outcome.loss_class:
            raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_CODE_LOSS_CHANGED")
        return CodeVerdict(c1=checks, loss_class=expected)

    async def reveal(
        self,
        example_id: str,
        pass1: Pass1Record,
        *,
        recorded_request: Pass2Request | None,
        deadline_ns: int,
    ) -> AutopsyReveal:
        stored = await self._original(example_id, deadline_ns)

        def original_checkpoint() -> AutopsyJob:
            current = self.repository.autopsy_capture(example_id)
            if current is None:
                raise AutopsyRuntimeError("AUTOPSY_DURABLE_PASS1_REQUIRED")
            progress = AutopsyProgress.from_bytes(current[1])
            original_subject_binding(progress, stored, rate=self.win_sample_rate)
            record = progress.record
            job = record.job if isinstance(record, AutopsyReview) else record
            if (
                not isinstance(job, AutopsyJob)
                or job.stage is AutopsyStage.BUDGETED
                or job.pass1 != pass1
            ):
                raise AutopsyRuntimeError("AUTOPSY_DURABLE_PASS1_REQUIRED")
            return job

        job = await original_owner_job(
            self.repository.owner,
            self.repository.clock,
            original_checkpoint,
            deadline_ns=deadline_ns,
        )
        if job.pass2 != recorded_request:
            raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_REVEAL_REQUEST_CHANGED")
        original_deadline(self.repository.clock, deadline_ns)
        code = self._code(stored)
        original = job.pass2
        request = Pass2Request(
            trade_id=stored.example.identity.trade_id,
            pass1_hash=pass1.digest(),
            requested_ns=(
                self.repository.clock.now_utc_ns() if original is None else original.requested_ns
            ),
            realised_r=stored.example.outcome.net_r,
            code=code,
        )
        if original is not None and request != original:
            raise AutopsyRuntimeError("AUTOPSY_ORIGINAL_REVEAL_CHANGED")
        original_deadline(self.repository.clock, deadline_ns)
        return AutopsyReveal(example=stored.example, request=request)
