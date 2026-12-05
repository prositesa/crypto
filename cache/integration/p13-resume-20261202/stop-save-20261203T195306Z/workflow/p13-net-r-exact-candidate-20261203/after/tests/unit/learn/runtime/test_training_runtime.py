"""Only named original P14 fixture declarations; no unrelated test campaign."""

from __future__ import annotations

from typing import TYPE_CHECKING
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.test_records import training_example
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.learn_records import TrainingExample

if TYPE_CHECKING:
    from trader.store.repos.learn_training import LearnTrainingRepository
    from trader.store.repos.learn_training import StoredTraining


CLOSED_NS = 50


def record(
    repo: LearnTrainingRepository,
    example: TrainingExample | None = None,
    *,
    event_id: str = "original-close",
    closed_ns: int = CLOSED_NS,
    exclusions: tuple[str, ...] = (),
    deadline_ns: int | None = None,
) -> StoredTraining:
    data = training_example() if example is None else example
    source = {
        "training_example": loads_strict(data.canonical_bytes()),
        "paper_result_event_id": "paper-cut",
        "paper_result_sequence": 1,
    }
    quality = {
        "event_id": "paper-cut",
        "sequence": 1,
        "revision": 1,
        "closed_utc_ns": closed_ns,
        "coverage_complete": not exclusions,
        "quality": "COMPLETE" if not exclusions else "INCOMPLETE",
        "unreplayed_gaps": [],
    }
    return repo.record_training(
        data,
        source_event_id=event_id,
        source_json=canonical_bytes(source),
        quality_json=canonical_bytes(quality),
        exclusions=exclusions,
        deadline_ns=(repo.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
        if deadline_ns is None
        else deadline_ns,
    )


def external_example(**fields: object) -> TrainingExample:
    value = loads_strict(training_example().canonical_bytes())
    assert isinstance(value, dict)
    value.update(fields)
    return TrainingExample.from_bytes(canonical_bytes(value))
