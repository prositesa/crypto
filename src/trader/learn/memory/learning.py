"""LE11 production from retained PAPER rows and their original autopsy checkpoints.

The training cut is a table cut, not complete market history. Autopsy references describe
the original checkpoints read now. Raw moments are the existing kernel's descriptive
outputs; they are never effective sample counts or a permission to promote a lesson.
"""

# ruff: noqa: TC001 -- Pydantic resolves the frozen DTO field types at runtime.

from __future__ import annotations

from enum import StrEnum
from hashlib import sha256
from typing import TYPE_CHECKING, Literal, Protocol

from pydantic import Field, StrictBool, StrictInt, StrictStr

from trader.learn.memory.native_store import (
    NativeAutopsyStore,
    original_deadline,
    original_owner_job,
)
from trader.learn.memory.refs import OriginalAutopsyStore
from trader.learn.record.observations import PaperObservationReader
from trader_domain.brain_autopsy import AutopsyExampleRef, AutopsyStorePass1Ref
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import ModelId
from trader_domain.brain_pack import MAX_LESSON_CHARS, LessonText, RegimeBucket
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_autopsy import AutopsyReview, revalidate_review
from trader_domain.learn_hypothesis import Hypothesis
from trader_domain.learn_memory import (
    Lesson,
    LessonState,
    MemoryRecord,
    MemoryStatus,
    MemoryWindow,
    PatternResult,
    PatternVerdict,
    WindowEstimate,
)
from trader_domain.learn_observations import PaperObservation
from trader_domain.learn_pack import (
    LessonTie,
    PackLesson,
    select_lessons,
    self_review_lessons,
    strip_free_text,
)
from trader_domain.learn_records import LearningRecordDecimal
from trader_domain.learn_stats import DecayedMoments, Observation
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import Sha256Hex

if TYPE_CHECKING:
    from trader.learn.record.recorder import PaperResultSource
    from trader.store.repos.learn_training import LearnTrainingRepository, StoredTraining
    from trader_domain.learn_stats import MomentEstimate


class MemoryHoldCode(StrEnum):
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    SOURCE_CHANGED = "SOURCE_CHANGED"
    AUTOPSY_NOT_COMPLETE = "AUTOPSY_NOT_COMPLETE"
    PASS1_REFERENCE_UNAVAILABLE = "PASS1_REFERENCE_UNAVAILABLE"
    LESSON_TEXT_UNAVAILABLE = "LESSON_TEXT_UNAVAILABLE"
    STRATEGY_VERSION_UNAVAILABLE = "STRATEGY_VERSION_UNAVAILABLE"
    STATISTICAL_INTERVAL_SOURCE_UNAVAILABLE = "STATISTICAL_INTERVAL_SOURCE_UNAVAILABLE"
    PATTERN_SOURCE_UNAVAILABLE = "PATTERN_SOURCE_UNAVAILABLE"
    HYPOTHESIS_TRIAL_SOURCE_UNAVAILABLE = "HYPOTHESIS_TRIAL_SOURCE_UNAVAILABLE"
    PERSISTENCE_UNAVAILABLE = "PERSISTENCE_UNAVAILABLE"
    SNAPSHOT_UNAVAILABLE = "SNAPSHOT_UNAVAILABLE"
    TRAINING_PAGE_LIMIT = "TRAINING_PAGE_LIMIT"


class MemoryHold(LabModel):
    code: MemoryHoldCode
    example_id: Ref | None


class MemoryCut(LabModel):
    as_of_ns: Nanoseconds
    exchange_at_ns: Nanoseconds
    training_audit_highwater: StrictInt = Field(ge=0)


class MemoryPolicy(LabModel):
    """Every selector is explicit and exact; a nullable identity is not a wildcard."""

    policy_ref: Ref
    lineage_id: Ref | None
    strategy_version: Ref | None
    rule_version: Ref | None
    plan_family_id: Ref | None
    regime: RegimeBucket | Literal["UNKNOWN"]
    half_life_ns: StrictInt = Field(ge=1)
    max_examples: StrictInt = Field(ge=1, le=100_000)
    page_size: StrictInt = Field(ge=1, le=256)


class MemorySource(LabModel):
    observation: PaperObservation
    example_ref: AutopsyExampleRef
    pass1_ref: AutopsyStorePass1Ref | None
    checkpoint_sha256: Sha256Hex | None
    review_sha256: Sha256Hex | None


class MemoryMoment(LabModel):
    """Descriptive DecayedMoments output, with Kish explicitly distinct from n_eff."""

    window: MemoryWindow
    count: StrictInt = Field(ge=0)
    mean: LearningRecordDecimal | None
    variance: LearningRecordDecimal | None
    kish: LearningRecordDecimal | None
    weight_sum: LearningRecordDecimal
    weight_square_sum: LearningRecordDecimal


class MemorySnapshot(LabModel):
    snapshot_id: Ref
    cut: MemoryCut
    policy: MemoryPolicy
    sources: tuple[MemorySource, ...]
    moments: tuple[MemoryMoment, MemoryMoment, MemoryMoment]
    memory: MemoryRecord | None
    lessons: tuple[Lesson, ...]
    ties: tuple[LessonTie, ...]
    patterns: tuple[PatternResult, ...]
    hypotheses: tuple[Hypothesis, ...]
    holds: tuple[MemoryHold, ...]
    next_cursor: StrictStr
    has_more: StrictBool
    scanned_count: StrictInt = Field(ge=0)


class StoredMemorySnapshot(LabModel):
    snapshot: MemorySnapshot
    revision: StrictInt = Field(ge=1)
    audit_sequence: StrictInt = Field(ge=1)
    audit_record_hash: Sha256Hex
    recorded_ns: Nanoseconds


class MemoryStorePort(Protocol):
    """Actual Core publication, not an assertion attached to caller DATA."""

    async def capture(
        self, snapshot_id: str, *, deadline_ns: int
    ) -> StoredMemorySnapshot | None: ...

    async def compare_exchange(
        self,
        before: StoredMemorySnapshot | None,
        after: MemorySnapshot,
        *,
        deadline_ns: int,
    ) -> StoredMemorySnapshot: ...


class MemoryProduction(LabModel):
    snapshot: MemorySnapshot
    stored: StoredMemorySnapshot | None


class MemoryPrompt(LabModel):
    source: StoredMemorySnapshot | None
    lessons: tuple[PackLesson, ...]
    self_review: tuple[LessonText, ...] | Literal["INSUFFICIENT_DATA"]
    holds: tuple[MemoryHold, ...]


def _hold(code: MemoryHoldCode, example_id: str | None = None) -> MemoryHold:
    return MemoryHold(code=code, example_id=example_id)


def _matches(row: StoredTraining, policy: MemoryPolicy) -> bool:
    identity = row.example.identity
    return (
        identity.lineage_id == policy.lineage_id
        and identity.strategy_version_id == policy.strategy_version
        and identity.rule_version == policy.rule_version
        and identity.plan_family_id == policy.plan_family_id
        and row.example.context.regime_entry == policy.regime
    )


def _moment(window: MemoryWindow, value: MomentEstimate) -> MemoryMoment:
    return MemoryMoment(
        window=window,
        count=value.count,
        mean=value.mean,
        variance=value.variance,
        kish=value.kish,
        weight_sum=value.weight_sum,
        weight_square_sum=value.weight_square_sum,
    )


def _insufficient_memory(
    sources: tuple[MemorySource, ...], policy: MemoryPolicy
) -> MemoryRecord | None:
    if not sources or policy.strategy_version is None:
        return None
    windows = tuple(
        WindowEstimate(
            window=window,
            n_eff=None,
            mean_r=None,
            lower_r=None,
            upper_r=None,
            status=MemoryStatus.INSUFFICIENT_DATA,
        )
        for window in MemoryWindow
    )
    conditions = tuple(
        sorted(
            {
                policy.policy_ref,
                *(
                    value
                    for value in (
                        policy.lineage_id,
                        policy.strategy_version,
                        policy.rule_version,
                        policy.plan_family_id,
                    )
                    if value is not None
                ),
            }
        )
    )
    return MemoryRecord(
        pattern_ref=policy.policy_ref,
        conditions=conditions,
        sample_size=len(sources),
        wins=sum(
            source.observation.net_r is not None and source.observation.net_r > 0
            for source in sources
        ),
        win_rate=None,
        confidence_lower=None,
        confidence_upper=None,
        average_return_r=None,
        average_loss_r=None,
        max_drawdown_r=None,
        regime=None if policy.regime == "UNKNOWN" else policy.regime,
        last_observed_ns=max(source.observation.trigger_event_t for source in sources),
        validation_status=PatternVerdict.INSUFFICIENT_DATA,
        strategy_version=policy.strategy_version,
        windows=(windows[0], windows[1], windows[2]),
        status=MemoryStatus.INSUFFICIENT_DATA,
    )


class MemoryLearning:
    """Run the available source slice. Missing statistical/BT8 sources remain explicit."""

    def __init__(
        self,
        repository: LearnTrainingRepository,
        paper_results: PaperResultSource,
        *,
        store: MemoryStorePort | None,
    ) -> None:
        self.repository, self.store = repository, store
        self.observations = PaperObservationReader(repository, paper_results)
        self.autopsies = NativeAutopsyStore(repository)
        self.refs = OriginalAutopsyStore(repository)

    async def _row(self, example_id: str, deadline_ns: int) -> StoredTraining | None:
        return await original_owner_job(
            self.repository.owner,
            self.repository.clock,
            lambda: self.repository.get_training(example_id),
            deadline_ns=deadline_ns,
        )

    async def _source(
        self, observation: PaperObservation, *, deadline_ns: int
    ) -> tuple[MemorySource | None, AutopsyReview | None, tuple[MemoryHold, ...]]:
        example_id = observation.example_id
        example_ref = await self.refs.autopsy_example_ref(example_id, deadline_ns=deadline_ns)
        row = await self._row(example_id, deadline_ns)
        if example_ref is None or row is None:
            return None, None, (_hold(MemoryHoldCode.SOURCE_UNAVAILABLE, example_id),)
        if example_ref != AutopsyExampleRef.of(row.example):
            raise ValueError("MEMORY_ORIGINAL_EXAMPLE_CHANGED")
        progress = await self.autopsies.load(example_id, deadline_ns=deadline_ns)
        review = (
            None
            if progress is None or not isinstance(progress.record, AutopsyReview)
            else progress.record
        )
        pass1_ref = None
        holds: list[MemoryHold] = []
        if review is not None:
            revalidate_review(review, row.example)
            pass1_ref = await self.refs.autopsy_pass1_ref(
                example_id, review.pass1_hash, deadline_ns=deadline_ns
            )
            if pass1_ref is None:
                holds.append(_hold(MemoryHoldCode.PASS1_REFERENCE_UNAVAILABLE, example_id))
                review = None
        else:
            holds.append(_hold(MemoryHoldCode.AUTOPSY_NOT_COMPLETE, example_id))
        return (
            MemorySource(
                observation=observation,
                example_ref=example_ref,
                pass1_ref=pass1_ref,
                checkpoint_sha256=None
                if progress is None
                else sha256(progress.canonical_bytes()).hexdigest(),
                review_sha256=None
                if review is None
                else sha256(review.canonical_bytes()).hexdigest(),
            ),
            review,
            tuple(holds),
        )

    async def produce(
        self,
        snapshot_id: str,
        *,
        as_of_ns: int,
        exchange_at_ns: int,
        policy: MemoryPolicy,
        deadline_ns: int,
        training_audit_highwater: int | None = None,
    ) -> MemoryProduction:
        original_deadline(self.repository.clock, deadline_ns)
        sources: list[MemorySource] = []
        lessons: list[Lesson] = []
        ties: list[LessonTie] = []
        holds = [
            _hold(MemoryHoldCode.STATISTICAL_INTERVAL_SOURCE_UNAVAILABLE),
            _hold(MemoryHoldCode.PATTERN_SOURCE_UNAVAILABLE),
            _hold(MemoryHoldCode.HYPOTHESIS_TRIAL_SOURCE_UNAVAILABLE),
        ]
        cursor, scanned, more = "", 0, True
        highwater = training_audit_highwater
        while more and scanned < policy.max_examples:
            page = await original_owner_job(
                self.repository.owner,
                self.repository.clock,
                lambda cursor=cursor, scanned=scanned, highwater=highwater: (
                    self.observations.paper_observations_page_as_of(
                        book=RiskBook.PAPER,
                        as_of_ns=as_of_ns,
                        deadline_ns=deadline_ns,
                        after_id=cursor,
                        limit=min(policy.page_size, policy.max_examples - scanned),
                        training_audit_highwater=highwater,
                    )
                ),
                deadline_ns=deadline_ns,
            )
            cursor, more = page.next_cursor, page.has_more
            scanned += page.scanned_count
            highwater = page.training_audit_highwater
            for observation in page.observations:
                row = await self._row(observation.example_id, deadline_ns)
                if row is None or not _matches(row, policy):
                    continue
                if observation.trigger_event_t > exchange_at_ns or observation.net_r is None:
                    holds.append(_hold(MemoryHoldCode.SOURCE_UNAVAILABLE, observation.example_id))
                    continue
                source, review, source_holds = await self._source(
                    observation, deadline_ns=deadline_ns
                )
                holds.extend(source_holds)
                if source is None:
                    continue
                sources.append(source)
                if review is not None:
                    text = strip_free_text(review.ai.text)
                    if not 0 < len(text) <= MAX_LESSON_CHARS:
                        holds.append(
                            _hold(MemoryHoldCode.LESSON_TEXT_UNAVAILABLE, observation.example_id)
                        )
                        continue
                    lesson_ref = "lesson_" + sha256(review.canonical_bytes()).hexdigest()
                    lessons.append(
                        Lesson(
                            lesson_ref=lesson_ref,
                            text=text,
                            state=LessonState.CANDIDATE,
                            created_ns=exchange_at_ns,
                            last_observed_ns=exchange_at_ns,
                        )
                    )
                    roles = {voicer.role for voicer in review.voiced_by}
                    ties.append(
                        LessonTie(
                            lesson_ref=lesson_ref,
                            roles=tuple(role for role in Role if role in roles),
                            brains=tuple(
                                sorted(
                                    {(voicer.provider, voicer.model) for voicer in review.voiced_by}
                                )
                            ),
                            evidence_refs=tuple(
                                sorted(
                                    {
                                        observation.example_id,
                                        observation.source_event_id,
                                        "review_" + sha256(review.canonical_bytes()).hexdigest(),
                                    }
                                )
                            ),
                        )
                    )
        if more:
            holds.append(_hold(MemoryHoldCode.TRAINING_PAGE_LIMIT))
        if policy.strategy_version is None:
            holds.append(_hold(MemoryHoldCode.STRATEGY_VERSION_UNAVAILABLE))
        state = DecayedMoments.build(
            (
                Observation(
                    source.observation.trigger_event_t,
                    source.observation.example_id,
                    source.observation.net_r,
                )
                for source in sources
                if source.observation.net_r is not None
            ),
            now_ns=exchange_at_ns,
            half_life_ns=policy.half_life_ns,
            max_window_observations=policy.max_examples,
        )
        moments = state.snapshot()
        if self.store is None:
            holds.append(_hold(MemoryHoldCode.PERSISTENCE_UNAVAILABLE))
        snapshot = MemorySnapshot(
            snapshot_id=snapshot_id,
            cut=MemoryCut(
                as_of_ns=as_of_ns,
                exchange_at_ns=exchange_at_ns,
                training_audit_highwater=0 if highwater is None else highwater,
            ),
            policy=policy,
            sources=tuple(sources),
            moments=(
                _moment(MemoryWindow.LONG, moments[0]),
                _moment(MemoryWindow.MEDIUM, moments[1]),
                _moment(MemoryWindow.RECENT, moments[2]),
            ),
            memory=_insufficient_memory(tuple(sources), policy),
            lessons=tuple(lessons),
            ties=tuple(ties),
            patterns=(),
            hypotheses=(),
            holds=tuple(dict.fromkeys(holds)),
            next_cursor=cursor,
            has_more=more,
            scanned_count=scanned,
        )
        stored = None
        if self.store is not None:
            before = await self.store.capture(snapshot_id, deadline_ns=deadline_ns)
            stored = await self.store.compare_exchange(before, snapshot, deadline_ns=deadline_ns)
        original_deadline(self.repository.clock, deadline_ns)
        return MemoryProduction(snapshot=snapshot, stored=stored)

    async def _recheck(self, snapshot: MemorySnapshot, deadline_ns: int) -> tuple[MemoryHold, ...]:
        holds: list[MemoryHold] = []
        for source in snapshot.sources:
            current, _, source_holds = await self._source(
                source.observation, deadline_ns=deadline_ns
            )
            quality = await original_owner_job(
                self.repository.owner,
                self.repository.clock,
                lambda source=source: self.observations._current_quality(  # noqa: SLF001 -- Reuse the original PAPER cut/gap recheck.
                    source.observation, deadline_ns=deadline_ns
                ),
                deadline_ns=deadline_ns,
            )
            if not quality or current != source:
                holds.append(_hold(MemoryHoldCode.SOURCE_CHANGED, source.observation.example_id))
            holds.extend(source_holds)
        return tuple(dict.fromkeys(holds))

    async def prompt(
        self,
        snapshot_id: str,
        *,
        role: Role,
        provider: ProviderId,
        model: ModelId,
        at_exchange_ns: int,
        deadline_ns: int,
    ) -> MemoryPrompt:
        original_deadline(self.repository.clock, deadline_ns)
        if self.store is None:
            return MemoryPrompt(
                source=None,
                lessons=(),
                self_review="INSUFFICIENT_DATA",
                holds=(_hold(MemoryHoldCode.PERSISTENCE_UNAVAILABLE),),
            )
        stored = await self.store.capture(snapshot_id, deadline_ns=deadline_ns)
        if stored is None:
            return MemoryPrompt(
                source=None,
                lessons=(),
                self_review="INSUFFICIENT_DATA",
                holds=(_hold(MemoryHoldCode.SNAPSHOT_UNAVAILABLE),),
            )
        holds = await self._recheck(stored.snapshot, deadline_ns)
        if holds:
            return MemoryPrompt(
                source=stored, lessons=(), self_review="INSUFFICIENT_DATA", holds=holds
            )
        snapshot = stored.snapshot
        lessons, _ = select_lessons(snapshot.lessons, at_ns=at_exchange_ns)
        review = self_review_lessons(
            snapshot.lessons,
            snapshot.ties,
            role=role,
            provider=provider,
            model=model,
            at_ns=at_exchange_ns,
        )
        original_deadline(self.repository.clock, deadline_ns)
        return MemoryPrompt(source=stored, lessons=lessons, self_review=review, holds=())
