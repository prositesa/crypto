"""LE11 production from retained PAPER rows and their original autopsy checkpoints.

The training cut is a table cut, not complete market history. Autopsy references describe
the original checkpoints read now. Raw moments are the existing kernel's descriptive
outputs; they are never effective sample counts or a permission to promote a lesson.
"""

# ruff: noqa: TC001 -- Pydantic resolves the frozen DTO field types at runtime.

from __future__ import annotations

import asyncio
import threading
from enum import StrEnum
from functools import partial
from hashlib import sha256
from typing import TYPE_CHECKING, Literal, Protocol, cast

from pydantic import Field, StrictBool, StrictInt, StrictStr

from trader.learn.memory.autopsy_ai import _settle_write
from trader.learn.memory.native_source import NativePaperResults
from trader.learn.memory.native_store import (
    NativeAutopsyStore,
    original_deadline,
    original_owner_job,
)
from trader.learn.memory.refs import OriginalAutopsyStore
from trader.learn.record.observations import PaperObservationReader, stored_paper_observation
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
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_memory import (
        LearnMemoryRepository,
        StoredLessonBytes,
        StoredMemoryBytes,
    )
    from trader.store.repos.learn_training import LearnTrainingRepository, StoredTraining
    from trader_domain.clock import Clock
    from trader_domain.learn_stats import MomentEstimate
    from trader_domain.paper_results import PaperResultBatch
    from trader_domain.venue_models import VenueScope


class MemoryHoldCode(StrEnum):
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    SOURCE_CHANGED = "SOURCE_CHANGED"
    AUTOPSY_NOT_COMPLETE = "AUTOPSY_NOT_COMPLETE"
    PASS1_REFERENCE_UNAVAILABLE = "PASS1_REFERENCE_UNAVAILABLE"
    REVIEW_CAUSAL_CUT_UNAVAILABLE = "REVIEW_CAUSAL_CUT_UNAVAILABLE"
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
    autopsy_availability: Literal["CURRENT_CHECKPOINT"]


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


class StoredMemoryLesson(LabModel):
    """First persisted lesson and its particular original publication receipt."""

    lesson: Lesson
    snapshot_id: Ref
    snapshot_revision: StrictInt = Field(ge=1)
    audit_sequence: StrictInt = Field(ge=1)
    audit_record_hash: Sha256Hex
    recorded_ns: Nanoseconds


class MemoryStorePort(Protocol):
    """Actual Core publication, not an assertion attached to caller DATA."""

    async def capture(
        self, snapshot_id: str, *, deadline_ns: int
    ) -> StoredMemorySnapshot | None: ...

    async def get_lesson(
        self, lesson_ref: str, *, deadline_ns: int
    ) -> StoredMemoryLesson | None: ...

    async def compare_exchange(
        self,
        before: StoredMemorySnapshot | None,
        after: MemorySnapshot,
        *,
        deadline_ns: int,
    ) -> StoredMemorySnapshot: ...


def _stored(value: StoredMemoryBytes) -> StoredMemorySnapshot:
    return StoredMemorySnapshot(
        snapshot=MemorySnapshot.from_bytes(value.snapshot_json),
        revision=value.revision,
        audit_sequence=value.audit_sequence,
        audit_record_hash=value.audit_record_hash,
        recorded_ns=value.recorded_ns,
    )


def _stored_lesson(value: StoredLessonBytes) -> StoredMemoryLesson:
    return StoredMemoryLesson(
        lesson=Lesson.from_bytes(value.lesson_json),
        snapshot_id=value.snapshot_id,
        snapshot_revision=value.snapshot_revision,
        audit_sequence=value.audit_sequence,
        audit_record_hash=value.audit_record_hash,
        recorded_ns=value.recorded_ns,
    )


class NativeMemoryStore:
    """Use the original Core repository's FULL/CAS and exact audited bytes."""

    def __init__(self, repository: LearnMemoryRepository) -> None:
        self.repository = repository

    async def capture(self, snapshot_id: str, *, deadline_ns: int) -> StoredMemorySnapshot | None:
        def read() -> StoredMemorySnapshot | None:
            value = self.repository.capture(snapshot_id, deadline_ns=deadline_ns)
            return None if value is None else _stored(value)

        return await original_owner_job(
            self.repository.owner,
            self.repository.clock,
            read,
            deadline_ns=deadline_ns,
        )

    async def get_lesson(self, lesson_ref: str, *, deadline_ns: int) -> StoredMemoryLesson | None:
        def read() -> StoredMemoryLesson | None:
            value = self.repository.get_lesson(lesson_ref, deadline_ns=deadline_ns)
            return None if value is None else _stored_lesson(value)

        return await original_owner_job(
            self.repository.owner,
            self.repository.clock,
            read,
            deadline_ns=deadline_ns,
        )

    async def compare_exchange(
        self,
        before: StoredMemorySnapshot | None,
        after: MemorySnapshot,
        *,
        deadline_ns: int,
    ) -> StoredMemorySnapshot:
        if before is not None and before.snapshot.snapshot_id != after.snapshot_id:
            raise ValueError("MEMORY_SNAPSHOT_CAS_ID_CHANGED")

        def publish() -> StoredMemorySnapshot:
            return _stored(
                self.repository.compare_exchange(
                    after.snapshot_id,
                    0 if before is None else before.revision,
                    None if before is None else before.snapshot.canonical_bytes(),
                    after.canonical_bytes(),
                    deadline_ns=deadline_ns,
                )
            )

        # The repository resolves an exact completed receipt before admitting new
        # work under the unchanged deadline. A settled FULL result survives caller
        # cancellation or an expired horizon on an identical completed replay.
        return await _settle_write(self.repository.owner.run(lambda _writer: publish()))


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


def _selection(
    row: StoredTraining | None, policy: MemoryPolicy, example_id: str
) -> tuple[bool, tuple[MemoryHold, ...]]:
    if row is None:
        return False, (_hold(MemoryHoldCode.SOURCE_UNAVAILABLE, example_id),)
    identity = row.example.identity
    matches = (
        identity.lineage_id == policy.lineage_id
        and identity.strategy_version_id == policy.strategy_version
        and identity.rule_version == policy.rule_version
        and identity.plan_family_id == policy.plan_family_id
        and row.example.context.regime_entry == policy.regime
    )
    return matches, ()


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


def _moments(
    sources: list[MemorySource],
    policy: MemoryPolicy,
    clock: Clock,
    *,
    exchange_at_ns: int,
    deadline_ns: int,
) -> tuple[MemoryMoment, MemoryMoment, MemoryMoment]:
    state = DecayedMoments(
        half_life_ns=policy.half_life_ns,
        max_window_observations=policy.max_examples,
    )
    ordered = sorted(
        sources,
        key=lambda source: (source.observation.trigger_event_t, source.observation.example_id),
    )
    for source in ordered:
        original_deadline(clock, deadline_ns)
        observation = source.observation
        if observation.net_r is not None:
            state.update(
                Observation(observation.trigger_event_t, observation.example_id, observation.net_r)
            )
    state.advance(exchange_at_ns)
    values = state.snapshot()
    return (
        _moment(MemoryWindow.LONG, values[0]),
        _moment(MemoryWindow.MEDIUM, values[1]),
        _moment(MemoryWindow.RECENT, values[2]),
    )


def _candidate_lesson(
    review: AutopsyReview, source: MemorySource, *, at_ns: int
) -> tuple[Lesson, LessonTie] | None:
    text = strip_free_text(review.ai.text)
    if not 0 < len(text) <= MAX_LESSON_CHARS:
        return None
    review_hash = sha256(review.canonical_bytes()).hexdigest()
    lesson_ref = "lesson_" + review_hash
    roles = {voicer.role for voicer in review.voiced_by}
    return (
        Lesson(
            lesson_ref=lesson_ref,
            text=text,
            state=LessonState.CANDIDATE,
            created_ns=at_ns,
            last_observed_ns=at_ns,
        ),
        LessonTie(
            lesson_ref=lesson_ref,
            roles=tuple(role for role in Role if role in roles),
            brains=tuple(sorted({(voicer.provider, voicer.model) for voicer in review.voiced_by})),
            evidence_refs=tuple(
                sorted(
                    {
                        source.observation.example_id,
                        source.observation.source_event_id,
                        "review_" + review_hash,
                    }
                )
            ),
        ),
    )


class _ReadPaper:
    """Retain the same PAPER owner and reject new I/O after read-step cancellation."""

    def __init__(self, source: NativePaperResults, check: Callable[[], None]) -> None:
        self.source, self.check = source, check

    def result_batches(
        self, scope: VenueScope, *, after: int, limit: int, deadline_ns: int | None = None
    ) -> tuple[PaperResultBatch, ...]:
        self.check()

        def admitted(_writer: WriterConnection) -> tuple[PaperResultBatch, ...]:
            self.check()
            result = self.source.result_batches(
                scope, after=after, limit=limit, deadline_ns=deadline_ns
            )
            self.check()
            return result

        return self.source.owner.call(admitted)


class MemoryLearning:
    """Run the available source slice. Missing statistical/BT8 sources remain explicit."""

    def __init__(
        self,
        repository: LearnTrainingRepository,
        paper_results: NativePaperResults,
        *,
        store: MemoryStorePort | None,
    ) -> None:
        self.repository, self.store = repository, store
        if isinstance(store, NativeMemoryStore) and store.repository.owner is not repository.owner:
            raise ValueError("MEMORY_SAME_CORE_WRITER_REQUIRED")
        self.paper_results = paper_results
        self.autopsies = NativeAutopsyStore(repository)
        self.refs = OriginalAutopsyStore(repository)

    async def _read_step[T](
        self, read: Callable[[PaperObservationReader], T], *, deadline_ns: int
    ) -> T:
        cancelled = threading.Event()

        def check() -> None:
            if cancelled.is_set():
                raise asyncio.CancelledError
            original_deadline(self.repository.clock, deadline_ns)

        def work() -> T:
            check()
            # Core page SQL and PAPER quality SQL use their existing owners.
            # This coordinator holds neither owner's job while waiting on the other.
            reader = PaperObservationReader(self.repository, _ReadPaper(self.paper_results, check))
            result = read(reader)
            check()
            return result

        check()
        # Only one bounded page/quality read is awaited here. The existing default
        # executor is bounded; no writer, pool, scheduler or new horizon is created.
        task = asyncio.create_task(asyncio.to_thread(work), name="memory-source-read")
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError as cancellation:
            cancelled.set()
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except BaseException:  # noqa: BLE001 -- Retrieve the original worker failure below.
                    break
            try:
                task.result()
            except asyncio.CancelledError:
                raise cancellation from None
            except BaseException as error:  # noqa: BLE001 -- A source failure cannot disappear during cancellation.
                raise BaseExceptionGroup(
                    "memory cancellation and source read failure", [cancellation, error]
                ) from None
            raise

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
        if stored_paper_observation(row, as_of_ns=observation.recorded_ns) != observation:
            return None, None, (_hold(MemoryHoldCode.SOURCE_CHANGED, example_id),)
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
            # The training-table cut does not attest historical availability of
            # this current autopsy checkpoint. Its actual references stay visible.
            holds.append(_hold(MemoryHoldCode.REVIEW_CAUSAL_CUT_UNAVAILABLE, example_id))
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
                autopsy_availability="CURRENT_CHECKPOINT",
            ),
            review,
            tuple(holds),
        )

    async def _candidate(
        self,
        review: AutopsyReview,
        source: MemorySource,
        *,
        exchange_at_ns: int,
        deadline_ns: int,
    ) -> tuple[Lesson, LessonTie] | None:
        candidate = _candidate_lesson(review, source, at_ns=exchange_at_ns)
        if candidate is None or self.store is None:
            return candidate
        first = await self.store.get_lesson(candidate[0].lesson_ref, deadline_ns=deadline_ns)
        if first is None:
            return candidate
        # Same original review: a read is not another observation or a lesson
        # transition. The repository repeats this first-origin check in its FULL.
        return first.lesson, candidate[1]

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
            read_page = partial(
                PaperObservationReader.paper_observations_page_as_of,
                book=RiskBook.PAPER,
                as_of_ns=as_of_ns,
                deadline_ns=deadline_ns,
                after_id=cursor,
                limit=min(policy.page_size, policy.max_examples - scanned),
                training_audit_highwater=highwater,
            )
            page = await self._read_step(
                read_page,
                deadline_ns=deadline_ns,
            )
            cursor, more = page.next_cursor, page.has_more
            scanned += page.scanned_count
            highwater = page.training_audit_highwater
            for observation in page.observations:
                row = await self._row(observation.example_id, deadline_ns)
                selected, selection_holds = _selection(row, policy, observation.example_id)
                holds.extend(selection_holds)
                if not selected:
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
                    candidate = await self._candidate(
                        review,
                        source,
                        exchange_at_ns=exchange_at_ns,
                        deadline_ns=deadline_ns,
                    )
                    if candidate is None:
                        holds.append(
                            _hold(MemoryHoldCode.LESSON_TEXT_UNAVAILABLE, observation.example_id)
                        )
                        continue
                    lessons.append(candidate[0])
                    ties.append(candidate[1])
        if more:
            holds.append(_hold(MemoryHoldCode.TRAINING_PAGE_LIMIT))
        if policy.strategy_version is None:
            holds.append(_hold(MemoryHoldCode.STRATEGY_VERSION_UNAVAILABLE))
        moments = _moments(
            sources,
            policy,
            self.repository.clock,
            exchange_at_ns=exchange_at_ns,
            deadline_ns=deadline_ns,
        )
        if self.store is None:
            holds.append(_hold(MemoryHoldCode.PERSISTENCE_UNAVAILABLE))
        snapshot = MemorySnapshot(
            snapshot_id=snapshot_id,
            cut=MemoryCut(
                as_of_ns=as_of_ns,
                exchange_at_ns=exchange_at_ns,
                # A strictly positive allocation always captures the first raw page.
                training_audit_highwater=cast("int", highwater),
            ),
            policy=policy,
            sources=tuple(sources),
            moments=moments,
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
        original_deadline(self.repository.clock, deadline_ns)
        stored = None
        if self.store is not None:
            before = await self.store.capture(snapshot_id, deadline_ns=deadline_ns)
            stored = await self.store.compare_exchange(before, snapshot, deadline_ns=deadline_ns)
        return MemoryProduction(snapshot=snapshot, stored=stored)

    async def _recheck(self, snapshot: MemorySnapshot, deadline_ns: int) -> tuple[MemoryHold, ...]:
        holds: list[MemoryHold] = []
        for source in snapshot.sources:
            current, _, source_holds = await self._source(
                source.observation, deadline_ns=deadline_ns
            )
            quality_read = partial(
                PaperObservationReader._current_quality,  # noqa: SLF001 -- Reuse the original PAPER cut/gap recheck.
                observation=source.observation,
                deadline_ns=deadline_ns,
            )
            quality = await self._read_step(
                quality_read,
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
                source=stored,
                lessons=(),
                self_review="INSUFFICIENT_DATA",
                holds=tuple(dict.fromkeys((*stored.snapshot.holds, *holds))),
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
        return MemoryPrompt(
            source=stored, lessons=lessons, self_review=review, holds=snapshot.holds
        )
