"""BT6 supplied-manifest lookup; no live archive, dead-tail reconstruction or sync claims."""

from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from pydantic import ValidationError

from trader.labdata.universe import UniverseIndex, coverage_estimate, observed_funding_spacing
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile, UniverseRecord
from trader_domain.lab_vocab import LabLabel
from trader_domain.risk_money import FundingModel
from trader_domain.venues import InstrumentKey

D = Decimal
HOUR = 3_600_000_000_000


def _epoch(
    name: str,
    symbol: str,
    start: int,
    end: int | None,
    segment: ContractVenue = ContractVenue.USD_M,
) -> InstrumentEpoch:
    return InstrumentEpoch(
        key=InstrumentKey(segment, symbol),
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id=name,
        listed_from_ns=start,
        listed_to_ns=end,
        contract_multiplier=D(1),
        source_ref="synthetic-history-only",
        source_sha256="a" * 64,
    )


def _manifest(*, extra: tuple[InstrumentEpoch, ...] = (), complete: bool = True) -> DataManifest:
    epochs = tuple(
        sorted(
            (
                _epoch("btc", "BTCUSDT", 0, None),
                _epoch("srm-old", "SRMUSDT", 0, 100),
                _epoch("srm-settled-new", "SRMUSDT", 100, None),
                *extra,
            ),
            key=lambda x: x.epoch_id,
        )
    )
    active = tuple(sorted(x.epoch_id for x in epochs if x.listed_at(0)))
    return DataManifest(
        epochs=epochs,
        files=(
            ManifestFile(
                name="synthetic-chunk.bin",
                sha256="b" * 64,
                size_bytes=1,
                epoch_ids=tuple(x.epoch_id for x in epochs),
                start_ns=0,
                end_ns=1000,
            ),
        ),
        universes=(
            UniverseRecord(
                timestamp_ns=0,
                epoch_ids=active,
                complete=complete,
                source_ref="synthetic-snapshot",
                source_sha256="c" * 64,
            ),
        ),
        labels=() if complete else (LabLabel.SURVIVORSHIP_RISK,),
    )


def test_delisted_archive_epoch_is_selected_before_end_without_current_status_filter() -> None:
    index = UniverseIndex(_manifest())
    past = index.universe_at(50)
    assert [x.epoch_id for x in past.epochs] == ["btc", "srm-old"]
    before = index.instrument_at(InstrumentKey(ContractVenue.USD_M, "SRMUSDT"), 99)
    assert before.epoch is not None
    assert before.epoch.epoch_id == "srm-old"
    after = index.instrument_at(InstrumentKey(ContractVenue.USD_M, "SRMUSDT"), 100)
    assert after.epoch is not None
    assert after.epoch.epoch_id == "srm-settled-new"
    assert "srm-old" not in {x.epoch_id for x in index.universe_at(100).epochs}
    # This is lookup of supplied bounds, not a claim to reconstruct actualSRM dead bars or -90%PnL.


def test_new_listing_boundary_and_other_contract_segment_are_exact() -> None:
    inverse = _epoch("btc-inverse", "BTCUSDT", 10, 20, ContractVenue.COIN_M)
    index = UniverseIndex(_manifest(extra=(inverse,)))
    key = InstrumentKey(ContractVenue.COIN_M, "BTCUSDT")
    assert index.instrument_at(key, 9).epoch is None
    assert index.instrument_at(key, 10).epoch is not None
    assert index.instrument_at(key, 19).epoch is not None
    assert index.instrument_at(key, 20).epoch is None
    assert index.instrument_at(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), 20).epoch is not None


def test_appending_future_epoch_does_not_change_the_past_membership_or_snapshot() -> None:
    old = UniverseIndex(_manifest()).universe_at(50)
    future = UniverseIndex(_manifest(extra=(_epoch("future", "ETHUSDT", 200, None),))).universe_at(
        50
    )
    assert old.epochs == future.epochs
    assert old.coverage_snapshot == future.coverage_snapshot
    assert old.manifest_hash != future.manifest_hash


def test_index_owns_deep_snapshot_and_returns_isolated_rows_and_source_flags() -> None:
    manifest = _manifest()
    index = UniverseIndex(manifest)
    expected = index.universe_at(50)
    object.__setattr__(manifest.epochs[0], "listed_from_ns", 9999)
    object.__setattr__(expected.epochs[0], "listed_from_ns", 9999)
    assert expected.coverage_snapshot is not None
    object.__setattr__(expected.coverage_snapshot, "complete", False)
    actual = index.universe_at(50)
    assert [x.epoch_id for x in actual.epochs] == ["btc", "srm-old"]
    assert actual.epochs[0].listed_from_ns == 0
    assert actual.coverage_snapshot is not None
    assert actual.coverage_snapshot.complete is True
    assert actual.manifest_hash == expected.manifest_hash


def test_unknown_or_incomplete_snapshot_does_not_claim_current_authenticated_coverage() -> None:
    manifest = _manifest(complete=False)
    assert LabLabel.SURVIVORSHIP_RISK in UniverseIndex(manifest).universe_at(50).labels
    no_snapshot = manifest.model_copy(update={"universes": (), "labels": ()})
    view = UniverseIndex(no_snapshot).universe_at(50)
    assert view.coverage_snapshot is None
    assert LabLabel.SURVIVORSHIP_RISK in view.labels
    known = UniverseIndex(_manifest()).universe_at(50)
    assert known.coverage_snapshot is not None
    assert known.coverage_snapshot.timestamp_ns == 0
    assert known.at_ns == 50  # snapshottime0 was not relabelled as currentcoverage50


@pytest.mark.parametrize("bad", [True, 1.0, "1", -1, 1 << 63])
def test_query_timestamps_never_coerce_native_corruption(bad: Any) -> None:
    with pytest.raises(ValueError, match="timestamps"):
        UniverseIndex(_manifest()).universe_at(bad)


@pytest.mark.parametrize("bad", ["1", 1.0, True, D("NaN")])
def test_old_rawdecimal_epoch_cannot_be_coerced_through_new_lookup_boundary(bad: Any) -> None:
    manifest = _manifest()
    object.__setattr__(manifest.epochs[0], "contract_multiplier", bad)
    with pytest.raises((TypeError, ValueError)):
        UniverseIndex(manifest)


def test_existing_manifest_overlap_and_reference_validators_are_reused() -> None:
    manifest = _manifest()
    bad = manifest.model_copy(
        update={
            "epochs": tuple(
                sorted(
                    (*manifest.epochs, _epoch("overlap", "SRMUSDT", 1, 2)), key=lambda x: x.epoch_id
                )
            )
        }
    )
    with pytest.raises(ValidationError, match="overlap"):
        UniverseIndex(bad)
    refs = manifest.files[0].model_copy(update={"epoch_ids": ("missing",)})
    with pytest.raises(ValidationError, match="absent"):
        UniverseIndex(manifest.model_copy(update={"files": (refs,)}))


@pytest.mark.parametrize("hours", [1, 4, 8])
def test_funding_spacing_comes_from_actual_past_rows_without_eight_hour_assumption(
    hours: int,
) -> None:
    times = (0, hours * HOUR, 2 * hours * HOUR, 20 * HOUR)
    gap = observed_funding_spacing(
        times, as_of_ns=2 * hours * HOUR, funding_model=FundingModel.DISCRETE
    )
    assert gap is not None
    assert gap.spacing_ns == hours * HOUR
    assert gap.changed_from_previous is False
    assert gap.last_ns == 2 * hours * HOUR


def test_irregular_funding_jitter_and_continuous_hourly_are_not_rounded_into_fake_schedule() -> (
    None
):
    gap = observed_funding_spacing(
        (0, 4 * HOUR, 8 * HOUR + 1), as_of_ns=8 * HOUR + 1, funding_model=FundingModel.DISCRETE
    )
    assert gap is not None
    assert gap.spacing_ns == 4 * HOUR + 1
    assert gap.changed_from_previous is True
    assert (
        observed_funding_spacing((0, 4 * HOUR), as_of_ns=HOUR, funding_model=FundingModel.DISCRETE)
        is None
    )
    assert (
        observed_funding_spacing(
            (0, HOUR), as_of_ns=HOUR, funding_model=FundingModel.CONTINUOUS_HOURLY
        )
        is None
    )
    with pytest.raises(ValueError, match="unique"):
        observed_funding_spacing((0, 0), as_of_ns=HOUR, funding_model=FundingModel.DISCRETE)


def test_monthly_coverage_counts_actual_missing_identities_with_exact_two_percent_boundary() -> (
    None
):
    expected = tuple(f"epoch-{i:03d}" for i in range(50))
    equality = coverage_estimate(expected, expected[:-1], warning_fraction=D("0.02"))
    assert equality.gap_fraction is not None
    assert equality.gap_fraction.fraction() == Fraction(1, 50)
    assert equality.labels == ()
    above = coverage_estimate(expected, expected[:-2], warning_fraction=D("0.02"))
    assert above.labels == (LabLabel.SURVIVORSHIP_RISK,)
    assert len(above.missing) == 2
    unrelated = coverage_estimate(("a", "b"), ("x", "y"), warning_fraction=D("0.02"))
    assert unrelated.gap_fraction is not None
    assert unrelated.gap_fraction.fraction() == 1
    for value in (None, ()):
        unknown = coverage_estimate(value, (), warning_fraction=D("0.02"))
        assert unknown.gap_fraction is None
        assert unknown.labels == (LabLabel.SURVIVORSHIP_RISK,)


@pytest.mark.parametrize("bad", [0.02, True, "0.02", D("NaN"), D("1e-1000000")])
def test_coverage_threshold_rejects_corruption_and_bounds_before_fraction_allocation(
    bad: Any,
) -> None:
    with pytest.raises((TypeError, ValueError)):
        coverage_estimate(("a",), (), warning_fraction=bad)
