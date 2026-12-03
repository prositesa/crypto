"""Original H6 source/application operands for VenueCore funding.

These are immutable DATA copied by the actual source/financial producer. A source
range, archive EOF, timestamp or this type alone is not proof of application.
The owner must join original coverage to its drained financial prefix before
calling Core; absent facts stay unavailable. No funding amount is computed here.
"""

from collections.abc import Callable
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, RecordDecimal, Ref
from trader_domain.risk_records import Sha256Hex
from trader_domain.venue_funding_policy import FundingPolicy
from trader_domain.venues import InstrumentKey


class FundingSourceUnavailableError(ValueError):
    """Needed original source/application facts are absent; no money was booked."""


class CoreFundingCoverage(LabModel):
    """One original half-open coverage interval, with its original availability."""

    key: InstrumentKey
    first_ns: Nanoseconds
    end_ns: Nanoseconds
    available_ns: Nanoseconds
    source_ref: Ref
    source_sha256: Sha256Hex

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.first_ns >= self.end_ns:
            raise ValueError("original funding source interval must be nonempty")
        return self


class CoreFundingRatePoint(LabModel):
    funding_ns: Nanoseconds
    available_ns: Nanoseconds
    rate: RawDecimal
    source_ref: Ref


class CoreFundingGapHistory(LabModel):
    """Actual trailing-history rows and coverage, not a caller maximum scalar."""

    coverage: tuple[CoreFundingCoverage, ...]
    rows: tuple[CoreFundingRatePoint, ...]


class CoreFundingSource(LabModel):
    """Original funding time/rate/mark operands; nullable facts remain unknown."""

    transaction_id: Ref
    key: InstrumentKey
    policy: FundingPolicy
    funding_ns: Nanoseconds
    rate_available_ns: Nanoseconds
    rate_source_ref: Ref
    history_rate: RawDecimal | None
    gap_history: CoreFundingGapHistory | None
    mark_price: RawDecimal | None
    mark_event_ns: Nanoseconds | None
    mark_available_ns: Nanoseconds | None
    mark_source: Literal["HISTORY_ROW", "MARK_MINUTE_OPEN_APPROX"] | None
    mark_source_ref: Ref | None


class CoreFundingAppliedCut(LabModel):
    """Actual original producer coverage joined to the drained Core prefix.

    The producer supplies the exact last consumed source reference and these
    actual native counters/coordinates after every relevant event and due native
    operation has completed. This record does not manufacture that producer or
    treat source-read progress as financial acknowledgment.
    """

    key: InstrumentKey
    processed_ns: Nanoseconds
    source_ref: Ref
    source_available_ns: Nanoseconds
    fill_count: Annotated[StrictInt, Field(ge=0)]
    income_count: Annotated[StrictInt, Field(ge=0)]
    book_sequence: Annotated[StrictInt, Field(ge=0)] | None
    trade_sequence: Annotated[StrictInt, Field(ge=0)] | None
    coverage: tuple[CoreFundingCoverage, ...]


class CoreFundingExposure(LabModel):
    first_ns: Nanoseconds
    last_ns: Nanoseconds
    long_max: RecordDecimal
    short_max: RecordDecimal
    # Native global fill-prefix lengths at every directional maximum, not order-local indices.
    # Ties are attribution facts only: the event is still charged once per direction.
    long_max_fill_prefixes: tuple[Annotated[StrictInt, Field(ge=0)], ...]
    short_max_fill_prefixes: tuple[Annotated[StrictInt, Field(ge=0)], ...]
    fill_count: Annotated[StrictInt, Field(ge=0)]


class CoreFundingBookedSource(LabModel):
    """Compact original input projection; the producer keeps full input custody.

    Input/history hashes bind the original canonical facts. They authenticate
    nothing and do not prove coverage or financial application. Overlapping
    thirty-day row bodies are not copied into every native income/snapshot.
    """

    input_sha256: Sha256Hex
    transaction_id: Ref
    key: InstrumentKey
    policy: FundingPolicy
    funding_ns: Nanoseconds
    rate_available_ns: Nanoseconds
    rate_source_ref: Ref
    history_rate: RawDecimal | None
    gap_history_sha256: Sha256Hex | None
    gap_history_coverage: tuple[CoreFundingCoverage, ...]
    gap_history_row_count: Annotated[StrictInt, Field(ge=0)]
    gap_max_abs_rate: RawDecimal | None
    mark_price: RawDecimal | None
    mark_event_ns: Nanoseconds | None
    mark_available_ns: Nanoseconds | None
    mark_source: Literal["HISTORY_ROW", "MARK_MINUTE_OPEN_APPROX"] | None
    mark_source_ref: Ref | None


def booked_funding_source(
    source: CoreFundingSource, *, gap_max_abs_rate: Decimal | None
) -> CoreFundingBookedSource:
    """Copy original fields and their existing canonical hashes without money math."""
    history = source.gap_history
    return CoreFundingBookedSource(
        input_sha256=source.digest(),
        transaction_id=source.transaction_id,
        key=source.key,
        policy=source.policy,
        funding_ns=source.funding_ns,
        rate_available_ns=source.rate_available_ns,
        rate_source_ref=source.rate_source_ref,
        history_rate=source.history_rate,
        gap_history_sha256=None if history is None else history.digest(),
        gap_history_coverage=() if history is None else history.coverage,
        gap_history_row_count=0 if history is None else len(history.rows),
        gap_max_abs_rate=gap_max_abs_rate,
        mark_price=source.mark_price,
        mark_event_ns=source.mark_event_ns,
        mark_available_ns=source.mark_available_ns,
        mark_source=source.mark_source,
        mark_source_ref=source.mark_source_ref,
    )


class CoreFundingSettlement(LabModel):
    """Original event/source, actual apply cut and native directional components."""

    source: CoreFundingBookedSource
    applied: CoreFundingAppliedCut
    exposure: CoreFundingExposure
    long_rate: RawDecimal
    short_rate: RawDecimal
    long_amount: RecordDecimal
    short_amount: RecordDecimal


def funding_coverage_contains(
    coverage: tuple[CoreFundingCoverage, ...],
    key: InstrumentKey,
    first_ns: int,
    end_ns: int,
    available_ns: int,
    *,
    checkpoint: Callable[[], None],
) -> bool:
    """Join actual contiguous intervals; missing or future coverage is not zero."""
    cursor = first_ns
    for row in sorted(coverage, key=lambda value: value.first_ns):
        checkpoint()
        if row.key != key or row.available_ns > available_ns or row.end_ns <= cursor:
            continue
        if row.first_ns > cursor:
            return False
        cursor = row.end_ns
        if cursor >= end_ns:
            return True
    return cursor >= end_ns
