"""PAPER result completeness and the shared Lab/learning exclusion contract.

These are data, never order, risk, LIVE or training authority. Actual exports
come from PaperRepository's verified journal and durable gap history. Lab and
Learn do not exist yet; their first ingestion must use eligible_paper_results
on that export and retain the quality provenance. Phase13 alone may introduce
proved complete historical catch-up; there is no clearing API here.
"""

from collections.abc import Iterable
from enum import StrEnum
from typing import Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    field_validator,
    model_validator,
)

from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.paper_ports import PaperSaved
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import Text, VenueScope
from trader_domain.venues import InstrumentKey

PAPER_UNREPLAYED_GAP_KIND = "PAPER_UNREPLAYED_GAP_V1"


class PaperResultQuality(StrEnum):
    COMPLETE = "COMPLETE"
    INCOMPLETE = "INCOMPLETE"
    UNKNOWN = "UNKNOWN"


class _ResultData(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, allow_inf_nan=False, revalidate_instances="always"
    )


class PaperUnreplayedGap(_ResultData):
    """One exposed instrument's actual processed cut to captured restart instant."""

    version: Literal[1] = 1
    scope: VenueScope
    key: InstrumentKey
    saved_event_id: Text
    saved_sequence: StrictInt = Field(ge=1)
    saved_revision: StrictInt = Field(ge=1)
    processed_utc_ns: StrictInt = Field(ge=0)
    restart_utc_ns: StrictInt = Field(ge=0)

    @field_validator("version", mode="before")
    @classmethod
    def literal_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("literal PAPER result gap version1 required")
        return value

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if (
            self.scope.book is not RiskBook.PAPER
            or self.key.segment is not self.scope.segment
            or self.restart_utc_ns <= self.processed_utc_ns
        ):
            raise ValueError("PAPER unreplayed gap scope/chronology required")
        return self


def restart_gaps(saved: PaperSaved, restart_utc_ns: int) -> tuple[PaperUnreplayedGap, ...]:
    """Derive affected windows; no threshold, clock read, replay or money change."""
    if type(restart_utc_ns) is not int or restart_utc_ns < saved.transition.utc_ns:
        raise ValueError("PAPER restart capture precedes its actual saved cut")
    result: list[PaperUnreplayedGap] = []
    for engine in saved.transition.state.engines:
        exposed = (
            engine.quantity != 0
            or any(
                order.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
                for order in engine.orders
            )
            or any(algo.status is AlgoStatus.NEW for algo in engine.algos)
        )
        if exposed and engine.last_time_ns < restart_utc_ns:
            result.append(
                PaperUnreplayedGap(
                    scope=saved.transition.scope,
                    key=engine.profile.key,
                    saved_event_id=saved.event_id,
                    saved_sequence=saved.sequence,
                    saved_revision=saved.revision,
                    processed_utc_ns=engine.last_time_ns,
                    restart_utc_ns=restart_utc_ns,
                )
            )
    return tuple(result)


class PaperResultBatch(_ResultData):
    """A cumulative native result and its explicit evidence interval/quality.

    Legacy/missing coverage is UNKNOWN and cannot enter Lab or learning. A gap
    anchored at this last processed cut extends its interval to the restart:
    old state returned as current cannot conceal the unprocessed time window.
    """

    saved: PaperSaved
    from_utc_ns: StrictInt = Field(ge=0)
    through_utc_ns: StrictInt = Field(ge=0)
    coverage_complete: StrictBool = False
    unreplayed_gaps: tuple[PaperUnreplayedGap, ...] = ()
    quality: PaperResultQuality = PaperResultQuality.UNKNOWN

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if not self.from_utc_ns <= self.saved.transition.utc_ns <= self.through_utc_ns:
            raise ValueError("PAPER result interval must contain its actual saved cut")
        keys = {engine.profile.key for engine in self.saved.transition.state.engines}
        if any(
            gap.scope != self.saved.transition.scope
            or gap.key not in keys
            or gap.processed_utc_ns >= self.through_utc_ns
            or gap.restart_utc_ns <= self.from_utc_ns
            for gap in self.unreplayed_gaps
        ):
            raise ValueError("PAPER result gap must affect its own evidence interval")
        expected = (
            PaperResultQuality.INCOMPLETE
            if self.unreplayed_gaps
            else PaperResultQuality.COMPLETE
            if self.coverage_complete
            else PaperResultQuality.UNKNOWN
        )
        if self.quality is not expected:
            raise ValueError("PAPER result quality does not match its retained evidence")
        return self


def result_batch(
    saved: PaperSaved,
    *,
    from_utc_ns: int,
    gaps: tuple[PaperUnreplayedGap, ...],
    coverage_complete: bool,
) -> PaperResultBatch:
    """Build an export from the Store's verified cumulative result and gap census."""
    keys = {engine.profile.key for engine in saved.transition.state.engines}
    same = tuple(gap for gap in gaps if gap.scope == saved.transition.scope and gap.key in keys)
    through = max(
        (
            saved.transition.utc_ns,
            *(gap.restart_utc_ns for gap in same if gap.saved_event_id == saved.event_id),
        )
    )
    affected = tuple(
        gap for gap in same if gap.processed_utc_ns < through and gap.restart_utc_ns > from_utc_ns
    )
    quality = (
        PaperResultQuality.INCOMPLETE
        if affected
        else PaperResultQuality.COMPLETE
        if coverage_complete
        else PaperResultQuality.UNKNOWN
    )
    return PaperResultBatch(
        saved=saved,
        from_utc_ns=from_utc_ns,
        through_utc_ns=through,
        coverage_complete=coverage_complete,
        unreplayed_gaps=affected,
        quality=quality,
    )


def eligible_paper_results(results: Iterable[PaperResultBatch]) -> tuple[PaperResultBatch, ...]:
    """The shared ingestion/export barrier; unknown and incomplete never train."""
    return tuple(
        result
        for result in results
        if result.coverage_complete
        and result.quality is PaperResultQuality.COMPLETE
        and not result.unreplayed_gaps
    )
