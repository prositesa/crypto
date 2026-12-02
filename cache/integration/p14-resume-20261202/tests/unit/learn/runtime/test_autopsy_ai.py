"""Causal orchestration controls with explicit test doubles, never native custody proof."""

import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.learn.test_records import training_example
from trader.learn.memory.autopsy_ai import (
    AutopsyAnswer,
    AutopsyDeadlineError,
    AutopsyProgress,
    AutopsyReveal,
    AutopsyRunner,
    AutopsyRuntimeError,
    AutopsySubject,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.clock import ManualClock
from trader_domain.learn_adapt import Proposer
from trader_domain.learn_autopsy import (
    AiVerdict,
    AutopsyJob,
    AutopsyReview,
    AutopsySelection,
    AutopsySkipped,
    AutopsyStage,
    BudgetDecision,
    CodeVerdict,
    Pass1Input,
    Pass1Record,
    Pass2Request,
    select_for_autopsy,
)
from trader_domain.learn_records import (
    C1_CODES,
    C1Report,
    CauseCheck,
    CauseCode,
    LossClass,
    TrainingExample,
)
from trader_domain.manage_vocab import Truth

D = Decimal
DEADLINE = 100


def _stage(progress: AutopsyProgress) -> str:
    record = progress.record
    if isinstance(record, AutopsyReview):
        return "REVIEW"
    if isinstance(record, AutopsySkipped):
        return "SKIPPED_BUDGET"
    return record.stage.value


class StoreDouble:
    """Serialized unit-test state; does not implement or assert native FULL custody."""

    def __init__(self, trace: list[str], deadlines: list[int]) -> None:
        self.trace, self.deadlines = trace, deadlines
        self.raw: bytes | None = None
        self.block_stage: str | None = None
        self.fail_stage: str | None = None
        self.failure = OSError("injected journal failure")
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    def current(self) -> AutopsyProgress | None:
        return None if self.raw is None else AutopsyProgress.from_bytes(self.raw)

    async def load(self, example_id: str, *, deadline_ns: int) -> AutopsyProgress | None:
        self.trace.append("load")
        self.deadlines.append(deadline_ns)
        current = self.current()
        assert current is None or current.subject.example_id == example_id
        return current

    async def compare_exchange(
        self,
        before: AutopsyProgress | None,
        after: AutopsyProgress,
        *,
        deadline_ns: int,
    ) -> AutopsyProgress:
        self.deadlines.append(deadline_ns)
        stage = _stage(after)
        self.trace.append(f"write:{stage}:entered")
        if self.block_stage == stage:
            self.entered.set()
            await self.release.wait()
        if self.fail_stage == stage:
            raise self.failure
        assert self.current() == before, "the test writer refuses a lost CAS"
        self.raw = after.canonical_bytes()
        self.trace.append(f"write:{stage}:committed")
        return AutopsyProgress.from_bytes(self.raw)


class SourceDouble:
    def __init__(self, store: StoreDouble, trace: list[str], deadlines: list[int]) -> None:
        self.store, self.trace, self.deadlines = store, trace, deadlines
        self.example = training_example()
        self.sample = D(1)
        self.foreign_example: TrainingExample | None = None

    async def prepare(self, example_id: str, *, deadline_ns: int) -> AutopsySubject:
        self.trace.append("prepare")
        self.deadlines.append(deadline_ns)
        example = self.example
        assert example_id == example.example_id
        if example.outcome.excluded_from_learning:
            raise ValueError("injected original source exclusion")
        selection = select_for_autopsy(
            example.identity,
            realised_r=example.outcome.net_r,
            loss_class=example.outcome.loss_class,
            win_sample_rate=self.sample,
        )
        return AutopsySubject(
            example_id=example_id,
            selection=selection,
            blind=Pass1Input(
                identity=example.identity,
                plan=example.plan,
                pack_hash=example.context.pack_hash,
                evidence_refs=("original-pack",),
                decision_ns=example.timing.decision_ns,
            ),
        )

    async def reveal(
        self,
        example_id: str,
        pass1: Pass1Record,
        *,
        recorded_request: Pass2Request | None,
        deadline_ns: int,
    ) -> AutopsyReveal:
        self.trace.append("reveal")
        self.deadlines.append(deadline_ns)
        current = self.store.current()
        assert current is not None
        record = current.record
        job = record.job if isinstance(record, AutopsyReview) else record
        assert isinstance(job, AutopsyJob)
        assert job.pass1 == pass1
        assert job.stage is not AutopsyStage.BUDGETED, "no outcome before durable pass1"
        example = self.example if self.foreign_example is None else self.foreign_example
        assert example_id == self.example.example_id
        request = recorded_request or Pass2Request(
            trade_id=example.identity.trade_id,
            pass1_hash=pass1.digest(),
            requested_ns=30,
            realised_r=example.outcome.net_r,
            code=CodeVerdict(
                c1=C1Report(
                    checks=tuple(
                        CauseCheck(cause=cause, incident=Truth.FALSE) for cause in C1_CODES
                    )
                ),
                loss_class=example.outcome.loss_class,
            ),
        )
        return AutopsyReveal(example=example, request=request)


class BudgetDouble:
    def __init__(self, trace: list[str], deadlines: list[int]) -> None:
        self.trace, self.deadlines = trace, deadlines
        self.used = 0
        self.retained: BudgetDecision | None = None

    async def reserve(self, example_id: str, trade_id: str, *, deadline_ns: int) -> BudgetDecision:
        self.trace.append("reserve")
        self.deadlines.append(deadline_ns)
        assert example_id == training_example().example_id
        if self.retained is None:
            self.retained = BudgetDecision(
                trade_id=trade_id,
                provider=training_example().brains[0].provider,
                priority="LOWEST",
                used_today=self.used,
                max_per_day=20,
                decided_ns=10,
            )
        return self.retained


class BrainDouble:
    def __init__(self, store: StoreDouble, trace: list[str], deadlines: list[int]) -> None:
        self.store, self.trace, self.deadlines = store, trace, deadlines
        self.retained1: dict[str, Pass1Record] = {}
        self.retained2: dict[str, AutopsyAnswer] = {}
        self.failure: OSError | None = None
        self.expire_clock: ManualClock | None = None
        self.wrong_provider = False

    @staticmethod
    def _reviewer(budget: BudgetDecision) -> Proposer:
        return Proposer(
            kind="AI",
            provider=budget.provider,
            model="original-review-model",
            cli_version="original-cli",
            episode_ref="original-review-episode",
            actor_ref="original-reviewer",
        )

    async def pass1(
        self,
        blind: Pass1Input,
        budget: BudgetDecision,
        *,
        request_id: str,
        deadline_ns: int,
    ) -> Pass1Record:
        self.trace.append("brain:pass1")
        self.deadlines.append(deadline_ns)
        assert isinstance(blind, Pass1Input)
        if request_id not in self.retained1:
            reviewer = self._reviewer(budget)
            if self.wrong_provider:
                reviewer = Proposer.model_validate(
                    reviewer.model_copy(update={"provider": ProviderId.CODEX_CLI})
                )
            self.retained1[request_id] = Pass1Record(
                trade_id=blind.identity.trade_id,
                input_digest=blind.digest(),
                reviewer=reviewer,
                answer_ref="original-pass1-answer",
                answer_hash="b" * 64,
                stored_ns=20,
            )
        if self.expire_clock is not None:
            self.expire_clock.advance_ns(DEADLINE)
        return self.retained1[request_id]

    async def pass2(
        self,
        pass1: Pass1Record,
        request: Pass2Request,
        budget: BudgetDecision,
        *,
        request_id: str,
        deadline_ns: int,
    ) -> AutopsyAnswer:
        self.trace.append("brain:pass2")
        self.deadlines.append(deadline_ns)
        current = self.store.current()
        assert current is not None
        assert isinstance(current.record, AutopsyJob)
        assert current.record.stage is AutopsyStage.PASS2_ADMITTED
        assert current.record.pass1 == pass1
        assert current.record.pass2 == request
        if self.failure is not None:
            raise self.failure
        if request_id not in self.retained2:
            self.retained2[request_id] = AutopsyAnswer(
                verdict=AiVerdict(
                    primary_cause=CauseCode.RISK_ERROR,
                    contributing_causes=(),
                    loss_class=LossClass.BAD_LOSS,
                    text="advisory claim conflicts with measured code",
                ),
                reviewer=self._reviewer(budget),
            )
        return self.retained2[request_id]


class Ports:
    def __init__(self) -> None:
        self.trace: list[str] = []
        self.deadlines: list[int] = []
        self.clock = ManualClock(start_utc_ns=0, start_monotonic_ns=1)
        self.store = StoreDouble(self.trace, self.deadlines)
        self.source = SourceDouble(self.store, self.trace, self.deadlines)
        self.budget = BudgetDouble(self.trace, self.deadlines)
        self.brain = BrainDouble(self.store, self.trace, self.deadlines)

    def runner(self) -> AutopsyRunner:
        return AutopsyRunner(self.source, self.store, self.budget, self.brain, self.clock)

    async def run(self) -> AutopsySelection | AutopsySkipped | AutopsyReview:
        return await self.runner().run(self.source.example.example_id, deadline_ns=DEADLINE)


def test_original_passes_are_durable_before_reveal_and_second_brain_call() -> None:
    async def case() -> None:
        ports = Ports()
        result = await ports.run()
        assert isinstance(result, AutopsyReview)
        assert ports.trace == [
            "prepare",
            "load",
            "reserve",
            "write:BUDGETED:entered",
            "write:BUDGETED:committed",
            "brain:pass1",
            "write:PASS1_STORED:entered",
            "write:PASS1_STORED:committed",
            "reveal",
            "write:PASS2_ADMITTED:entered",
            "write:PASS2_ADMITTED:committed",
            "brain:pass2",
            "write:REVIEW:entered",
            "write:REVIEW:committed",
        ]
        assert result.merged.overridden_ai_causes == (CauseCode.RISK_ERROR,)
        assert result.merged.ai_loss_class_overridden
        assert ports.deadlines
        assert set(ports.deadlines) == {DEADLINE}
        assert list(ports.brain.retained1) == [f"{ports.source.example.example_id}:pass1"]
        assert list(ports.brain.retained2) == [f"{ports.source.example.example_id}:pass2"]

    asyncio.run(case())


def test_completed_restart_reads_original_outcome_without_new_budget_or_brain_call() -> None:
    async def case() -> None:
        ports = Ports()
        original = await ports.run()
        ports.trace.clear()
        restored = await ports.run()
        assert restored == original
        assert ports.trace == ["prepare", "load", "reveal"]

    asyncio.run(case())


def test_denied_budget_is_durably_skipped_and_reused_without_a_fabricated_review() -> None:
    async def case() -> None:
        ports = Ports()
        ports.budget.used = 20
        result = await ports.run()
        assert isinstance(result, AutopsySkipped)
        assert ports.trace == [
            "prepare",
            "load",
            "reserve",
            "write:SKIPPED_BUDGET:entered",
            "write:SKIPPED_BUDGET:committed",
        ]
        assert not ports.brain.retained1
        assert not ports.brain.retained2
        ports.trace.clear()
        assert await ports.run() == result
        assert ports.trace == ["prepare", "load"]

    asyncio.run(case())


def test_unselected_trade_spends_no_budget_and_creates_no_autopsy_checkpoint() -> None:
    async def case() -> None:
        ports = Ports()
        ports.source.sample = D(0)
        result = await ports.run()
        assert isinstance(result, AutopsySelection)
        assert not result.selected
        assert ports.trace == ["prepare", "load"]
        assert ports.store.raw is None

    asyncio.run(case())


@pytest.mark.parametrize("stage", ["BUDGETED", "PASS1_STORED", "PASS2_ADMITTED", "REVIEW"])
def test_failed_write_stops_at_its_original_boundary_and_retained_answers_are_reused(
    stage: str,
) -> None:
    async def case() -> None:
        ports = Ports()
        ports.store.fail_stage = stage
        with pytest.raises(OSError, match="injected journal failure") as caught:
            await ports.run()
        assert caught.value is ports.store.failure
        if stage in {"BUDGETED", "PASS1_STORED"}:
            assert "reveal" not in ports.trace
            assert "brain:pass2" not in ports.trace
        if stage == "PASS2_ADMITTED":
            assert "brain:pass2" not in ports.trace
        before1, before2 = len(ports.brain.retained1), len(ports.brain.retained2)
        ports.store.fail_stage = None
        assert isinstance(await ports.run(), AutopsyReview)
        assert len(ports.brain.retained1) == max(1, before1)
        assert len(ports.brain.retained2) == max(1, before2)

    asyncio.run(case())


def test_cancellation_joins_completed_pass1_write_before_leaving_and_restart_skips_pass1() -> None:
    async def case() -> None:
        ports = Ports()
        ports.store.block_stage = "PASS1_STORED"
        task = asyncio.create_task(ports.run())
        await ports.store.entered.wait()
        task.cancel()
        ports.store.release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        current = ports.store.current()
        assert current is not None
        assert isinstance(current.record, AutopsyJob)
        assert current.record.stage is AutopsyStage.PASS1_STORED
        assert "reveal" not in ports.trace
        assert not any(t.get_name() == "autopsy-journal-write" for t in asyncio.all_tasks())
        ports.store.block_stage = None
        ports.trace.clear()
        assert isinstance(await ports.run(), AutopsyReview)
        assert "brain:pass1" not in ports.trace
        assert "reserve" not in ports.trace

    asyncio.run(case())


def test_cancellation_does_not_hide_original_durable_write_error_or_leave_a_child() -> None:
    async def case() -> None:
        ports = Ports()
        ports.store.block_stage = "PASS1_STORED"
        ports.store.fail_stage = "PASS1_STORED"
        task = asyncio.create_task(ports.run())
        await ports.store.entered.wait()
        task.cancel()
        ports.store.release.set()
        with pytest.raises(BaseExceptionGroup) as caught:
            await task
        assert isinstance(caught.value.exceptions[0], asyncio.CancelledError)
        assert caught.value.exceptions[1] is ports.store.failure
        assert "reveal" not in ports.trace
        assert not any(t.get_name() == "autopsy-journal-write" for t in asyncio.all_tasks())

    asyncio.run(case())


def test_second_pass_failure_keeps_original_admission_and_does_not_repeat_first_pass() -> None:
    async def case() -> None:
        ports = Ports()
        failure = OSError("injected actual brain failure")
        ports.brain.failure = failure
        with pytest.raises(OSError, match="injected actual brain failure") as caught:
            await ports.run()
        assert caught.value is failure
        current = ports.store.current()
        assert current is not None
        assert isinstance(current.record, AutopsyJob)
        assert current.record.stage is AutopsyStage.PASS2_ADMITTED
        original_request = current.record.pass2
        ports.brain.failure = None
        ports.trace.clear()
        review = await ports.run()
        assert isinstance(review, AutopsyReview)
        assert review.job.pass2 == original_request
        assert ports.trace == [
            "prepare",
            "load",
            "reveal",
            "brain:pass2",
            "write:REVIEW:entered",
            "write:REVIEW:committed",
        ]

    asyncio.run(case())


def test_expired_original_horizon_retains_brain_answer_and_never_reveals_outcome() -> None:
    async def case() -> None:
        ports = Ports()
        ports.brain.expire_clock = ports.clock
        with pytest.raises(AutopsyDeadlineError, match="ORIGINAL_DEADLINE_ENDED"):
            await ports.run()
        assert len(ports.brain.retained1) == 1
        assert "reveal" not in ports.trace
        assert "brain:pass2" not in ports.trace
        assert set(ports.deadlines) == {DEADLINE}

    asyncio.run(case())


def test_original_source_exclusion_precedes_budget_and_brain_work() -> None:
    async def case() -> None:
        ports = Ports()
        example = ports.source.example
        ports.source.example = TrainingExample.model_validate(
            example.model_copy(
                update={
                    "outcome": example.outcome.model_copy(update={"excluded_from_learning": True})
                }
            )
        )
        with pytest.raises(ValueError, match="original source exclusion"):
            await ports.run()
        assert ports.trace == ["prepare"]
        assert ports.store.raw is None

    asyncio.run(case())


def test_changed_original_decision_is_refused_before_second_pass() -> None:
    async def case() -> None:
        ports = Ports()
        example = ports.source.example
        ports.source.foreign_example = TrainingExample.model_validate(
            example.model_copy(
                update={"timing": example.timing.model_copy(update={"decision_ns": 1})}
            )
        )
        with pytest.raises(AutopsyRuntimeError, match="ORIGINAL_SOURCE_CHANGED"):
            await ports.run()
        assert "brain:pass2" not in ports.trace
        current = ports.store.current()
        assert current is not None
        assert isinstance(current.record, AutopsyJob)
        assert current.record.stage is AutopsyStage.PASS1_STORED

    asyncio.run(case())


def test_checkpoint_cannot_be_rebound_to_another_selection_policy_after_restart() -> None:
    async def case() -> None:
        ports = Ports()
        await ports.run()
        ports.trace.clear()
        ports.source.sample = D("0.5")
        with pytest.raises(AutopsyRuntimeError, match="ORIGINAL_SUBJECT_CHANGED"):
            await ports.run()
        assert ports.trace == ["prepare", "load"]

    asyncio.run(case())


def test_wrong_original_provider_answer_never_reaches_reveal_or_second_pass() -> None:
    async def case() -> None:
        ports = Ports()
        ports.brain.wrong_provider = True
        with pytest.raises(ValidationError, match="provider whose budget was granted"):
            await ports.run()
        assert "reveal" not in ports.trace
        assert "brain:pass2" not in ports.trace
        current = ports.store.current()
        assert current is not None
        assert isinstance(current.record, AutopsyJob)
        assert current.record.stage is AutopsyStage.BUDGETED

    asyncio.run(case())
