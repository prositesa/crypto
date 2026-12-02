"""Read the existing training rows and recheck the exact original PAPER quality cut.

No SQL, writer, new table, episode generator or cost transformation lives here. The repository
wrapper may expose the stored projection for inspection; this adapter additionally asks the
real PAPER result source for its current retained quality before a consumer accepts a row.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader_domain.learn_observations import (
    PaperObservation,
    PaperObservationPage,
    project_paper_observation,
)
from trader_domain.paper_results import eligible_paper_results
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope

if TYPE_CHECKING:
    from trader.learn.record.recorder import PaperResultSource
    from trader.store.repos.learn_training import LearnTrainingRepository, StoredTraining


def stored_paper_observation(row: StoredTraining, *, as_of_ns: int) -> PaperObservation | None:
    """Snapshot projection only; a stored COMPLETE flag is not current PAPER acceptance."""
    return project_paper_observation(
        row.example,
        source_event_id=row.source_event_id,
        source_sha256=row.source_sha256,
        recorded_ns=row.recorded_ns,
        closed_utc_ns=row.closed_utc_ns,
        quality_json=row.quality_json,
        exclusions=row.exclusions,
        as_of_ns=as_of_ns,
    )


class PaperObservationReader:
    def __init__(
        self,
        repository: LearnTrainingRepository,
        paper_results: PaperResultSource,
    ) -> None:
        self.repository, self.paper_results = repository, paper_results

    def paper_observations_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        after_id: str = "",
        limit: int = 100,
    ) -> tuple[PaperObservation, ...]:
        rows = self.repository.training_as_of(
            book=book,
            as_of_ns=as_of_ns,
            after_id=after_id,
            limit=limit,
        )
        result: list[PaperObservation] = []
        for row in rows:
            observation = stored_paper_observation(row, as_of_ns=as_of_ns)
            if observation is not None and self._current_quality(observation):
                result.append(observation)
        return tuple(result)

    def paper_observations_page_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        after_id: str = "",
        limit: int = 100,
        training_audit_highwater: int | None = None,
    ) -> PaperObservationPage:
        """Recheck each original row's current PAPER quality without losing raw progress."""
        page = self.repository.training_page_as_of(
            book=book,
            as_of_ns=as_of_ns,
            after_id=after_id,
            limit=limit,
            training_audit_highwater=training_audit_highwater,
        )
        result = []
        for row in page.rows:
            observation = stored_paper_observation(row, as_of_ns=as_of_ns)
            if observation is not None and self._current_quality(observation):
                result.append(observation)
        return PaperObservationPage(
            observations=tuple(result),
            next_cursor=page.next_cursor,
            has_more=page.has_more,
            scanned_count=page.scanned_count,
            as_of_ns=page.as_of_ns,
            training_audit_highwater=page.training_audit_highwater,
        )

    def _current_quality(self, observation: PaperObservation) -> bool:
        scope = VenueScope(
            book=RiskBook.PAPER,
            venue_id=observation.venue,
            segment=observation.key.segment,
        )
        cut = observation.paper_cut
        batches = self.paper_results.result_batches(scope, after=cut.sequence - 1, limit=1)
        matched = tuple(
            batch
            for batch in batches
            if batch.saved.sequence == cut.sequence
            and batch.saved.revision == cut.revision
            and batch.saved.event_id == cut.event_id
            and batch.saved.transition.utc_ns == observation.closed_utc_ns
            and batch.saved.transition.scope == scope
            and any(
                engine.profile.key == observation.key
                for engine in batch.saved.transition.state.engines
            )
        )
        return len(matched) == 1 and bool(eligible_paper_results(matched))
