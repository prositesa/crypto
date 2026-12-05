"""LE4 consumes the original audited PAPER outbox; it never fabricates a close."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.learn_records import TrainingExample, TrainingOrigin
from trader_domain.paper_results import PaperResultBatch, eligible_paper_results
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope

if TYPE_CHECKING:
    from trader.store.repos.events import Outbox, OutboxEvent
    from trader.store.repos.learn_training import LearnTrainingRepository


class PaperResultSource(Protocol):
    """Legacy tuples may omit a horizon; native consumers forward their original deadline."""

    def result_batches(
        self,
        scope: VenueScope,
        *,
        after: int,
        limit: int,
        deadline_ns: int | None = None,
    ) -> tuple[PaperResultBatch, ...]: ...


@dataclass(frozen=True, slots=True)
class RecordProgress:
    through: int
    recorded: tuple[str, ...]
    excluded: tuple[str, ...]
    held_event_id: str | None
    hold_reason: str | None


class TrainingRecorder:
    def __init__(
        self,
        source: Outbox,
        repository: LearnTrainingRepository,
        paper_results: PaperResultSource,
    ) -> None:
        self.source, self.repository, self.paper_results = source, repository, paper_results
        self.consumer = "learn.training.v1"

    def _quality(
        self,
        event: OutboxEvent,
        example: TrainingExample,
        *,
        deadline_ns: int,
    ) -> tuple[bytes, tuple[str, ...]]:
        reasons = set()
        if example.identity.origin is TrainingOrigin.MANUAL:
            reasons.add("MANUAL")
        if example.outcome.excluded_from_learning:
            reasons.add("ORIGINAL_EXCLUSION")
        sequence = event.payload.get("paper_result_sequence")
        event_id = event.payload.get("paper_result_event_id")
        if type(sequence) is not int or sequence < 1 or type(event_id) is not str:
            return canonical_bytes({"quality": "UNKNOWN", "reason": "ORIGINAL_CUT_MISSING"}), (
                *sorted(reasons | {"PAPER_QUALITY_UNKNOWN"}),
            )
        scope = VenueScope(
            book=RiskBook.PAPER,
            venue_id=example.identity.venue,
            segment=example.identity.key.segment,
        )
        batches = self.paper_results.result_batches(
            scope, after=sequence - 1, limit=1, deadline_ns=deadline_ns
        )
        matching = tuple(
            batch
            for batch in batches
            if batch.saved.sequence == sequence
            and batch.saved.event_id == event_id
            and batch.saved.transition.scope == scope
            and any(
                engine.profile.key == example.identity.key
                for engine in batch.saved.transition.state.engines
            )
        )
        eligible = eligible_paper_results(matching)
        if len(matching) != 1:
            return canonical_bytes({"quality": "UNKNOWN", "reason": "ORIGINAL_CUT_UNAVAILABLE"}), (
                *sorted(reasons | {"PAPER_QUALITY_UNKNOWN"}),
            )
        batch = matching[0]
        if not eligible:
            reasons.add("PAPER_" + batch.quality.value)
        return canonical_bytes(
            {
                "event_id": batch.saved.event_id,
                "sequence": batch.saved.sequence,
                "revision": batch.saved.revision,
                "closed_utc_ns": batch.saved.transition.utc_ns,
                "from_utc_ns": batch.from_utc_ns,
                "through_utc_ns": batch.through_utc_ns,
                "coverage_complete": batch.coverage_complete,
                "quality": batch.quality.value,
                "unreplayed_gaps": [gap.model_dump(mode="json") for gap in batch.unreplayed_gaps],
            }
        ), tuple(sorted(reasons))

    def consume_once(self, *, deadline_ns: int, limit: int = 100) -> RecordProgress:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("TRAINING_DEADLINE_REQUIRED")
        clock = self.repository.clock

        def check() -> None:
            if clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError("TRAINING_DEADLINE_EXPIRED")

        check()
        cursor = self.source.cursor(self.consumer)
        through = 0 if cursor is None else cursor[0]
        expected = None if cursor is None else cursor[1]
        recorded: list[str] = []
        excluded: list[str] = []
        held = reason = None
        for event in self.source.read(after=through, limit=limit):
            check()
            if event.kind != "TRADE_COMPLETED":
                through = event.sequence
                continue
            original = event.payload.get("training_example")
            if type(original) is not dict:
                held, reason = event.event_id, "ORIGINAL_TRAINING_CONTEXT_UNAVAILABLE"
                break
            example = TrainingExample.from_bytes(canonical_bytes(original))
            if example.identity.book is not RiskBook.PAPER:
                raise ValueError("TRAINING_PAPER_SOURCE_REQUIRED")
            quality, reasons = self._quality(event, example, deadline_ns=deadline_ns)
            # A real saved PAPER cut supplies the comparable UTC close instant.
            proof = loads_strict(quality)
            if not isinstance(proof, dict) or type(proof.get("closed_utc_ns")) is not int:
                held, reason = event.event_id, "ORIGINAL_CLOSED_PAPER_CUT_UNAVAILABLE"
                break
            check()
            saved = self.repository.record_training(
                example,
                source_event_id=event.event_id,
                source_json=canonical_bytes(event.payload),
                quality_json=quality,
                exclusions=reasons,
                deadline_ns=deadline_ns,
            )
            recorded.append(saved.example.example_id)
            if reasons:
                excluded.append(saved.example.example_id)
            through = event.sequence
        check()
        previous = 0 if cursor is None else cursor[0]
        if through > previous:
            self.source.acknowledge(self.consumer, through=through, expected_revision=expected)
        return RecordProgress(through, tuple(recorded), tuple(excluded), held, reason)
