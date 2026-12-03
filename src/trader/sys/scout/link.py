"""Closed one-way Scout DATA frames and the Core-side validation boundary.

No socket, credential or trading operation lives here. The serving transport owns
reads/writes and supplies original deadlines. Frame bytes are canonical JSON
behind one unsigned four-byte big-endian length, with explicit allocation caps.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.contract_family import ContractVenue
from trader_domain.lab_vocab import LabModel, RecordDecimal
from trader_domain.scan_rank import AttentionComponent
from trader_domain.scan_vocab import FeatureState, ScanFamily, SurgeKind, Tier, ValueLabel
from trader_domain.venues import InstrumentKey, VenueId

Millis = Annotated[StrictInt, Field(ge=0, le=(1 << 63) - 1)]
Count = Annotated[StrictInt, Field(ge=0)]
PREFIX_BYTES = 4


class FrameKind(StrEnum):
    """The complete OP8 one-way control vocabulary."""

    SCAN_SNAPSHOT = "SCAN_SNAPSHOT"
    SURGE_ALARM = "SURGE_ALARM"
    HEALTH = "HEALTH"


class ScoutHealth(StrEnum):
    """Publication/clock availability, never financial or signing permission."""

    AVAILABLE = "AVAILABLE"
    UNKNOWN = "UNKNOWN"


class Ratio(LabModel):
    """An exact DATA fraction; no display rounding enters rank or breadth."""

    numerator: Count
    denominator: Annotated[StrictInt, Field(gt=0)]

    @model_validator(mode="after")
    def _unit(self) -> Self:
        if self.numerator > self.denominator:
            raise ValueError("ratio must be in [0, 1]")
        return self


class ScanNumbers(LabModel):
    """Original scan floats converted once by scan_decimal at publication."""

    r_1s: RecordDecimal | None
    r_5s: RecordDecimal | None
    r_60s: RecordDecimal | None
    r_5m: RecordDecimal | None
    r_15m: RecordDecimal | None
    vr_5s: RecordDecimal | None
    vr_60: RecordDecimal | None
    ti_60: RecordDecimal | None
    sigma_1m: RecordDecimal | None
    z_5s: RecordDecimal | None
    z_60: RecordDecimal | None


class Component(LabModel):
    name: AttentionComponent
    value: RecordDecimal | FeatureState


class Coverage(LabModel):
    key: InstrumentKey
    family: ScanFamily
    feature_state: FeatureState
    clock_known: StrictBool
    surge_context_known: StrictBool


class VenueClock(LabModel):
    segment: ContractVenue
    as_of_exch_ms: Millis | None
    health: ScoutHealth

    @model_validator(mode="after")
    def _coordinate(self) -> Self:
        if (self.as_of_exch_ms is None) != (self.health is ScoutHealth.UNKNOWN):
            raise ValueError("unknown venue clock has no exchange coordinate")
        return self


class RankedRow(LabModel):
    key: InstrumentKey
    venue: VenueId
    family: ScanFamily
    event_ms: Millis
    bar_close_ms: Millis
    age_ms: Count
    close: RecordDecimal
    numbers: ScanNumbers
    components: tuple[Component, ...]
    score: Ratio
    score_label: Literal[ValueLabel.UNCALIBRATED]
    label: Literal[ValueLabel.SCAN_GRADE]

    @model_validator(mode="after")
    def _row(self) -> Self:
        if self.venue is not self.key.venue:
            raise ValueError("row venue does not match its instrument")
        if self.close <= 0:
            raise ValueError("row close must be positive")
        if tuple(item.name for item in self.components) != tuple(AttentionComponent):
            raise ValueError("row must carry all original components in their original order")
        for component in self.components:
            if isinstance(component.value, Decimal) and not 0 <= component.value <= 1:
                raise ValueError("component must be in [0, 1]")
            if component.value is FeatureState.OK:
                raise ValueError("present component requires its actual value")
        return self


class BreadthData(LabModel):
    rising: Count
    falling: Count
    known: Count
    share_rising: Ratio | None

    @model_validator(mode="after")
    def _counts(self) -> Self:
        if self.rising + self.falling > self.known:
            raise ValueError("breadth directions exceed known observations")
        if self.known == 0:
            if self.share_rising is not None:
                raise ValueError("empty breadth has no share")
        elif self.share_rising is None or (
            self.share_rising.numerator * self.known != self.rising * self.share_rising.denominator
        ):
            raise ValueError("breadth share must retain the actual counts")
        return self


class FamilyData(LabModel):
    family: ScanFamily
    members: Count
    fresh: Count
    breadth: BreadthData

    @model_validator(mode="after")
    def _counts(self) -> Self:
        if self.fresh > self.members or self.breadth.known > self.fresh:
            raise ValueError("family counts exceed actual coverage")
        return self


class SnapshotBody(LabModel):
    top_n: Count
    rows: tuple[RankedRow, ...]
    coverage: tuple[Coverage, ...]
    venues: tuple[VenueClock, ...]
    breadth: BreadthData
    families: tuple[FamilyData, ...]

    @model_validator(mode="after")
    def _joins(self) -> Self:
        keys = tuple(item.key for item in self.coverage)
        row_keys = tuple(row.key for row in self.rows)
        if len(set(keys)) != len(keys) or len(set(row_keys)) != len(row_keys):
            raise ValueError("duplicate instrument in snapshot")
        if len(self.rows) > self.top_n or not set(row_keys) <= set(keys):
            raise ValueError("global shortlist exceeds its cap or coverage")
        if len({item.segment for item in self.venues}) != len(self.venues):
            raise ValueError("duplicate venue clock")
        if tuple(item.family for item in self.families) != tuple(ScanFamily):
            raise ValueError("snapshot must retain both original families")
        return self


class AlarmBody(LabModel):
    key: InstrumentKey
    kind: SurgeKind
    tier: Tier
    event_ms: Millis
    bar_close_ms: Millis
    z_60: RecordDecimal
    vr_60: RecordDecimal
    r_60s: RecordDecimal
    label: Literal[ValueLabel.SCAN_GRADE]


class HealthBody(LabModel):
    health: Literal[ScoutHealth.UNKNOWN]
    reason: Literal["PUBLICATION_CLOCK_UNKNOWN"]
    coverage: tuple[Coverage, ...]
    venues: tuple[VenueClock, ...]


class ScoutFrame(LabModel):
    """Exactly the original OP8 envelope; body variants are closed and strict."""

    kind: FrameKind
    seq: Count
    as_of_exch_ms: Millis | None
    body: SnapshotBody | AlarmBody | HealthBody

    @model_validator(mode="after")
    def _variant(self) -> Self:
        variants_match = (
            (self.kind is FrameKind.SCAN_SNAPSHOT and isinstance(self.body, SnapshotBody))
            or (self.kind is FrameKind.SURGE_ALARM and isinstance(self.body, AlarmBody))
            or (self.kind is FrameKind.HEALTH and isinstance(self.body, HealthBody))
        )
        if not variants_match:
            raise ValueError("frame kind/body mismatch")
        if self.kind is not FrameKind.HEALTH and self.as_of_exch_ms is None:
            raise ValueError("scan/alarm requires an actual exchange coordinate")
        return self


@dataclass(frozen=True, slots=True, kw_only=True)
class FrameLimits:
    """Explicit serving-profile allocation bounds, independent of payload claims."""

    max_frame_bytes: int
    max_symbols: int

    def __post_init__(self) -> None:
        if type(self.max_frame_bytes) is not int or not 1 <= self.max_frame_bytes < 1 << 32:
            raise ValueError("max_frame_bytes must fit the unsigned length prefix")
        if type(self.max_symbols) is not int or self.max_symbols <= 0:
            raise ValueError("max_symbols must be positive")


def _bounded(frame: ScoutFrame, limits: FrameLimits) -> None:
    body = frame.body
    if isinstance(body, SnapshotBody | HealthBody) and (
        len(body.coverage) > limits.max_symbols or len(body.venues) > limits.max_symbols
    ):
        raise ValueError("snapshot coverage exceeds the admitted universe bound")
    if isinstance(body, SnapshotBody) and (
        body.top_n > limits.max_symbols or len(body.rows) > limits.max_symbols
    ):
        raise ValueError("shortlist exceeds the admitted universe bound")


def encode_frame(frame: ScoutFrame, *, limits: FrameLimits) -> bytes:
    """Frame validated owned DATA; no native object origin/self-copy checks."""

    _bounded(frame, limits)
    payload = frame.canonical_bytes()
    if len(payload) > limits.max_frame_bytes:
        raise ValueError("Scout frame exceeds max_frame_bytes")
    return len(payload).to_bytes(PREFIX_BYTES, "big") + payload


def decode_frame(data: bytes, *, limits: FrameLimits) -> ScoutFrame:
    """Core boundary: refuse partial/trailing/oversize/noncanonical/unknown input."""

    if len(data) < PREFIX_BYTES:
        raise ValueError("incomplete Scout length prefix")
    size = int.from_bytes(data[:PREFIX_BYTES], "big")
    if size == 0 or size > limits.max_frame_bytes or len(data) != size + PREFIX_BYTES:
        raise ValueError("invalid Scout frame size")
    frame = ScoutFrame.from_bytes(data[PREFIX_BYTES:])
    _bounded(frame, limits)
    if frame.canonical_bytes() != data[PREFIX_BYTES:]:
        raise ValueError("Scout payload is not canonical JSON")
    return frame


@dataclass(frozen=True, slots=True, kw_only=True)
class CoreRead:
    frame: ScoutFrame
    degraded_scan: bool
    sequence_gap: bool
    stale: bool


class CoreFeed:
    """One serving link's sequence/freshness; it grants no market authority."""

    def __init__(self, *, limits: FrameLimits, max_age_ms: int) -> None:
        if type(max_age_ms) is not int or max_age_ms < 0:
            raise ValueError("max_age_ms must be nonnegative")
        self._limits = limits
        self._max_age_ms = max_age_ms
        self._last_seq: int | None = None

    def receive(self, data: bytes, *, now_exch_ms: int | None) -> CoreRead:
        frame = decode_frame(data, limits=self._limits)
        if now_exch_ms is not None and (type(now_exch_ms) is not int or now_exch_ms < 0):
            raise ValueError("now_exch_ms must be an actual nonnegative coordinate or None")
        gap = self._last_seq is not None and frame.seq != self._last_seq + 1
        self._last_seq = frame.seq
        stale = (
            now_exch_ms is None
            or frame.as_of_exch_ms is None
            or max(0, now_exch_ms - frame.as_of_exch_ms) > self._max_age_ms
        )
        unknown = isinstance(frame.body, HealthBody) or (
            isinstance(frame.body, SnapshotBody)
            and any(item.health is ScoutHealth.UNKNOWN for item in frame.body.venues)
        )
        return CoreRead(
            frame=frame, degraded_scan=gap or stale or unknown, sequence_gap=gap, stale=stale
        )
