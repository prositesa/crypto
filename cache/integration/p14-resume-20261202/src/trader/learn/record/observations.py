"""Read the existing training rows and recheck the exact original PAPER quality cut.

No SQL, writer, new table, episode generator or cost transformation lives here. The repository
wrapper may expose the stored projection for inspection; this adapter additionally asks the
real PAPER result source for its current retained quality before a consumer accepts a row.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, cast

from trader_domain.learn_observations import (
    AuditedPaperObservation,
    PaperObservation,
    PaperObservationPage,
    project_paper_observation,
    project_paper_observation_at_audit_cut,
)
from trader_domain.paper_results import eligible_paper_results
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope

if TYPE_CHECKING:
    from trader.learn.record.recorder import PaperResultSource
    from trader.store.audit_db import AuditHead
    from trader.store.repos.learn_training import LearnTrainingRepository, StoredTraining
    from trader_domain.paper_results import PaperResultBatch


class DeadlinePaperResultSource(Protocol):
    """Actual result/gap reader must enforce this unchanged horizon while reading."""

    def result_batches(
        self, scope: VenueScope, *, after: int, limit: int, deadline_ns: int
    ) -> tuple[PaperResultBatch, ...]: ...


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


def stored_paper_observation_at_audit_cut(row: StoredTraining) -> AuditedPaperObservation | None:
    """Missing legacy audit provenance stays unavailable rather than receiving a sequence."""
    if row.audit_sequence is None:
        return None
    return project_paper_observation_at_audit_cut(
        row.example,
        core_training_audit_sequence=row.audit_sequence,
        source_event_id=row.source_event_id,
        source_sha256=row.source_sha256,
        recorded_ns=row.recorded_ns,
        closed_utc_ns=row.closed_utc_ns,
        quality_json=row.quality_json,
        exclusions=row.exclusions,
    )


@dataclass(frozen=True, slots=True)
class AuditedPaperObservationPage:
    """One verified Core prefix; neither LAB cohort nor complete PAPER history."""

    observations: tuple[AuditedPaperObservation, ...]
    cut: AuditHead
    next_cursor: str
    has_more: bool
    scanned_count: int
    training_audit_highwater: int


class PaperObservationReader:
    def __init__(
        self,
        repository: LearnTrainingRepository,
        paper_results: PaperResultSource,
    ) -> None:
        self.repository, self.paper_results = repository, paper_results
        self.clock = repository.clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("PAPER_OBSERVATION_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PAPER_OBSERVATION_ORIGINAL_DEADLINE_ENDED")

    def paper_observations_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        after_id: str = "",
        limit: int = 100,
    ) -> tuple[PaperObservation, ...]:
        """Legacy tuple interface; bounded consumers use the paged original-deadline API."""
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
        deadline_ns: int,
        after_id: str = "",
        limit: int = 100,
        training_audit_highwater: int | None = None,
    ) -> PaperObservationPage:
        """Recheck raw progress and actual PAPER quality under the same original deadline.

        The PAPER source must implement the bounded result reader; a legacy source
        that lacks the keyword refuses rather than silently doing an unbounded read.
        """
        self._deadline(deadline_ns)
        page = self.repository.training_page_as_of(
            book=book,
            as_of_ns=as_of_ns,
            deadline_ns=deadline_ns,
            after_id=after_id,
            limit=limit,
            training_audit_highwater=training_audit_highwater,
        )
        result = []
        for row in page.rows:
            self._deadline(deadline_ns)
            observation = stored_paper_observation(row, as_of_ns=as_of_ns)
            if observation is not None and self._current_quality(
                observation, deadline_ns=deadline_ns
            ):
                result.append(observation)
        self._deadline(deadline_ns)
        return PaperObservationPage(
            observations=tuple(result),
            next_cursor=page.next_cursor,
            has_more=page.has_more,
            scanned_count=page.scanned_count,
            as_of_ns=page.as_of_ns,
            training_audit_highwater=page.training_audit_highwater,
        )

    def _current_quality(
        self, observation: PaperObservation, *, deadline_ns: int | None = None
    ) -> bool:
        scope = VenueScope(
            book=RiskBook.PAPER,
            venue_id=observation.venue,
            segment=observation.key.segment,
        )
        cut = observation.paper_cut
        if deadline_ns is None:
            batches = self.paper_results.result_batches(scope, after=cut.sequence - 1, limit=1)
        else:
            self._deadline(deadline_ns)
            source = cast("DeadlinePaperResultSource", self.paper_results)
            batches = source.result_batches(
                scope, after=cut.sequence - 1, limit=1, deadline_ns=deadline_ns
            )
            self._deadline(deadline_ns)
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
        result = len(matched) == 1 and bool(eligible_paper_results(matched))
        if deadline_ns is not None:
            self._deadline(deadline_ns)
        return result

    def paper_observations_page_at_audit_cut(
        self,
        *,
        book: RiskBook,
        through_audit: AuditHead,
        deadline_ns: int,
        after_id: str = "",
        limit: int = 100,
    ) -> AuditedPaperObservationPage:
        """Recheck original PAPER quality after the bounded Core read has returned.

        The synchronous caller keeps its existing owned-worker lifetime. No Core
        Writer job waits for I/O on the separate original PAPER result owner.
        """
        self._deadline(deadline_ns)
        page = self.repository.training_page_at_audit_cut(
            book=book,
            through_audit=through_audit,
            deadline_ns=deadline_ns,
            after_id=after_id,
            limit=limit,
        )
        observations = []
        for row in page.rows:
            self._deadline(deadline_ns)
            value = stored_paper_observation_at_audit_cut(row)
            if value is not None and self._current_quality(
                value.observation, deadline_ns=deadline_ns
            ):
                observations.append(value)
        self._deadline(deadline_ns)
        return AuditedPaperObservationPage(
            observations=tuple(observations),
            cut=page.cut,
            next_cursor=page.next_cursor,
            has_more=page.has_more,
            scanned_count=page.scanned_count,
            training_audit_highwater=page.training_audit_highwater,
        )
