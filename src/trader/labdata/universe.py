"""BT6 readonly historical-universe lookup over the existing supplied BT1 manifest.

P12 PLAN4.7/BT6: union archive and exchangeInfo epochs, including delisted/SETTLING
history; only listed_from<=t<listed_to. Never filter by today's volume/status or a
future losing path. Actual epoch construction/dead-tail proof/REST/Store/sync is OPEN.
The manifest and snapshot flags are supplied data, not authenticated membership proofs.
Unknown coverage is labelled. No network, SQL, clock read, file I/O or trading authority.
"""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from trader_domain.data_manifest import DataManifest, InstrumentEpoch, UniverseRecord
from trader_domain.exchange_models import to_decimal
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS, LabLabel
from trader_domain.learn_records import ExactRatio
from trader_domain.learn_stats import native_decimal
from trader_domain.risk_money import FundingModel
from trader_domain.venues import InstrumentKey

MAX_EPOCHS = 100_000
MAX_FILES = 1_000_000
MAX_SNAPSHOTS = 100_000
MAX_FUNDING_TIMES = 100_000
MIN_FUNDING_OBSERVATIONS = 2
MIN_CHANGE_OBSERVATIONS = 3


def _timestamp(value: int) -> int:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise ValueError("historical queries use native bounded integer timestamps")
    return value


def _manifest(value: DataManifest) -> DataManifest:
    if type(value) is not DataManifest or type(value.epochs) is not tuple:
        raise TypeError("universe consumes the existing typed immutable manifest")
    if (
        len(value.epochs) > MAX_EPOCHS
        or len(value.files) > MAX_FILES
        or len(value.universes) > MAX_SNAPSHOTS
    ):
        raise ValueError("historical manifest exceeds its allocation bound")
    for epoch in value.epochs:
        if type(epoch) is not InstrumentEpoch:
            raise TypeError("manifest epoch is the existing typed InstrumentEpoch")
        native_decimal(epoch.contract_multiplier)
    # Existing reference, epoch-overlap, snapshot and numeric validators stay authoritative.
    return DataManifest.model_validate(value).model_copy(deep=True)


@dataclass(frozen=True, slots=True)
class UniverseSelection:
    at_ns: int
    manifest_hash: str
    epochs: tuple[InstrumentEpoch, ...]
    coverage_snapshot: UniverseRecord | None
    labels: tuple[LabLabel, ...]


@dataclass(frozen=True, slots=True)
class InstrumentSelection:
    at_ns: int
    manifest_hash: str
    epoch: InstrumentEpoch | None
    coverage_snapshot: UniverseRecord | None
    labels: tuple[LabLabel, ...]


class UniverseIndex:
    """Owned snapshot; an absent epoch means absent from supplied history, not venue proof."""

    __slots__ = ("_data", "_hash")

    def __init__(self, manifest: DataManifest) -> None:
        self._data = _manifest(manifest)
        self._hash = self._data.data_manifest_hash

    def universe_at(self, at_ns: int) -> UniverseSelection:
        time = _timestamp(at_ns)
        rows = tuple(
            sorted(
                (x for x in self._data.epochs if x.listed_at(time)),
                key=lambda x: (x.key.text, x.listed_from_ns, x.epoch_id),
            )
        )
        snapshots = tuple(x for x in self._data.universes if x.timestamp_ns <= time)
        snapshot = snapshots[-1] if snapshots else None
        labels = set(self._data.labels)
        if snapshot is None or not snapshot.complete:
            labels.add(LabLabel.SURVIVORSHIP_RISK)
        # Last snapshot retains its own timestamp; completeness is not inferred between samples.
        return UniverseSelection(
            time,
            self._hash,
            tuple(x.model_copy(deep=True) for x in rows),
            None if snapshot is None else snapshot.model_copy(deep=True),
            tuple(x for x in LabLabel if x in labels),
        )

    def instrument_at(self, key: InstrumentKey, at_ns: int) -> InstrumentSelection:
        if type(key) is not InstrumentKey:
            raise TypeError("instrument query uses the existing native key")
        checked = InstrumentKey(key.segment, key.symbol)
        selection = self.universe_at(at_ns)
        epoch = next((x for x in selection.epochs if x.key == checked), None)
        return InstrumentSelection(
            selection.at_ns,
            selection.manifest_hash,
            epoch,
            selection.coverage_snapshot,
            selection.labels,
        )


@dataclass(frozen=True, slots=True)
class ObservedFundingSpacing:
    previous_ns: int
    last_ns: int
    spacing_ns: int
    changed_from_previous: bool | None


def observed_funding_spacing(
    times_ns: tuple[int, ...], *, as_of_ns: int, funding_model: FundingModel
) -> ObservedFundingSpacing | None:
    """Actual observed gap, never a promised next period or a jitter-rounding heuristic."""
    time = _timestamp(as_of_ns)
    if type(times_ns) is not tuple or len(times_ns) > MAX_FUNDING_TIMES:
        raise ValueError("settled funding times form a bounded immutable series")
    if type(funding_model) is not FundingModel:
        raise TypeError("funding model is the actual native closed enum")
    rows = tuple(_timestamp(x) for x in times_ns)
    if tuple(sorted(set(rows))) != rows:
        raise ValueError("funding observations have unique chronological times")
    if funding_model is FundingModel.CONTINUOUS_HOURLY:
        return None
    known = tuple(x for x in rows if x <= time)
    if len(known) < MIN_FUNDING_OBSERVATIONS:
        return None
    spacing = known[-1] - known[-2]
    changed = None if len(known) < MIN_CHANGE_OBSERVATIONS else spacing != known[-2] - known[-3]
    return ObservedFundingSpacing(known[-2], known[-1], spacing, changed)


def _ids(values: tuple[str, ...]) -> tuple[str, ...]:
    if type(values) is not tuple or len(values) > MAX_EPOCHS:
        raise ValueError("coverage identities are an explicit bounded immutable tuple")
    if any(type(x) is not str or not 0 < len(x) <= MAX_REF_CHARS for x in values) or len(
        set(values)
    ) != len(values):
        raise ValueError("coverage identities are unique bounded native references")
    return tuple(sorted(values))


@dataclass(frozen=True, slots=True)
class CoverageEstimate:
    expected_count: int | None
    available_count: int
    missing: tuple[str, ...]
    gap_fraction: ExactRatio | None
    labels: tuple[LabLabel, ...]


def coverage_estimate(
    expected: tuple[str, ...] | None, available: tuple[str, ...], *, warning_fraction: Decimal
) -> CoverageEstimate:
    """Known reference-set coverage only; absent provider history is an explicit residual."""
    threshold = to_decimal(native_decimal(warning_fraction))
    if not 0 <= threshold <= 1:
        raise ValueError("coverage warning fraction lies in[0,1]")
    actual = _ids(available)
    if expected is None:
        return CoverageEstimate(None, len(actual), (), None, (LabLabel.SURVIVORSHIP_RISK,))
    reference = _ids(expected)
    if not reference:
        return CoverageEstimate(0, len(actual), (), None, (LabLabel.SURVIVORSHIP_RISK,))
    actual_ids = set(actual)
    missing = tuple(x for x in reference if x not in actual_ids)
    fraction = Fraction(len(missing), len(reference))
    labels = (LabLabel.SURVIVORSHIP_RISK,) if fraction > Fraction(threshold) else ()
    return CoverageEstimate(len(reference), len(actual), missing, ExactRatio.of(fraction), labels)
