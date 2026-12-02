"""BT1 actual byte hashes, dead epochs and declared completeness, no data downloads."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.lab import HASH_B, SOURCE_BYTES, make_epoch, make_manifest
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile, UniverseRecord
from trader_domain.lab_vocab import LabLabel


def test_manifest_canonical_round_trip_and_actual_file_bytes() -> None:
    manifest = make_manifest()
    assert DataManifest.from_bytes(manifest.canonical_bytes()) == manifest
    assert manifest.verify_file("bars/fixture.csv", SOURCE_BYTES)
    assert not manifest.verify_file("bars/fixture.csv", SOURCE_BYTES + b"tamper")
    assert not manifest.verify_file("foreign.csv", SOURCE_BYTES)
    assert len(manifest.data_manifest_hash) == 64


def test_epoch_listed_interval_is_half_open_and_includes_delisting() -> None:
    epoch = make_epoch()
    assert not epoch.listed_at(9)
    assert epoch.listed_at(10)
    assert epoch.listed_at(99)
    assert not epoch.listed_at(100)


@pytest.mark.parametrize(
    "name",
    [
        "/root.csv",
        "../file.csv",
        "bars/../file.csv",
        "x//file",
        "C:/file.csv",
        "x\\file",
        "file\n.csv",
    ],
)
def test_manifest_names_cannot_escape_or_alias_an_archive_member(name: str) -> None:
    with pytest.raises(ValidationError, match="relative"):
        ManifestFile.model_validate({**make_manifest().files[0].model_dump(), "name": name})


def test_changed_source_or_multiplier_or_labels_changes_the_merkle_root() -> None:
    original = make_manifest()
    changed_file = ManifestFile.model_validate({**original.files[0].model_dump(), "sha256": HASH_B})
    changed_epoch = InstrumentEpoch.model_validate(
        make_epoch().model_copy(update={"contract_multiplier": Decimal(2)})
    )
    variants = (
        DataManifest.model_validate(original.model_copy(update={"files": (changed_file,)})),
        DataManifest.model_validate(original.model_copy(update={"epochs": (changed_epoch,)})),
        DataManifest.model_validate(original.model_copy(update={"labels": (LabLabel.ESTIMATE,)})),
    )
    assert all(item.data_manifest_hash != original.data_manifest_hash for item in variants)


def test_duplicate_names_unknown_epoch_and_overlapping_epochs_reject() -> None:
    original = make_manifest()
    with pytest.raises(ValidationError, match="distinct supplied"):
        DataManifest.model_validate(original.model_copy(update={"files": original.files * 2}))
    file = ManifestFile.model_validate({**original.files[0].model_dump(), "epoch_ids": ("absent",)})
    with pytest.raises(ValidationError, match="absent"):
        DataManifest.model_validate(original.model_copy(update={"files": (file,)}))
    overlap = InstrumentEpoch.model_validate(
        make_epoch().model_copy(
            update={"epoch_id": "epoch-2", "listed_from_ns": 99, "listed_to_ns": 200}
        )
    )
    with pytest.raises(ValidationError, match="overlap"):
        DataManifest.model_validate(
            original.model_copy(update={"epochs": (*original.epochs, overlap)})
        )


def test_complete_snapshot_cannot_claim_an_inactive_or_missing_known_epoch() -> None:
    original = make_manifest()
    for changes in ({"timestamp_ns": 100}, {"epoch_ids": ()}):
        snapshot = UniverseRecord.model_validate({**original.universes[0].model_dump(), **changes})
        with pytest.raises(ValidationError, match=r"listed|every known"):
            DataManifest.model_validate(original.model_copy(update={"universes": (snapshot,)}))


def test_incomplete_universe_retains_survivorship_risk_label() -> None:
    original = make_manifest()
    snapshot = UniverseRecord.model_validate(
        {**original.universes[0].model_dump(), "complete": False, "epoch_ids": ()}
    )
    with pytest.raises(ValidationError, match="SURVIVORSHIP_RISK"):
        DataManifest.model_validate(original.model_copy(update={"universes": (snapshot,)}))
    labelled = DataManifest.model_validate(
        original.model_copy(
            update={"universes": (snapshot,), "labels": (LabLabel.SURVIVORSHIP_RISK,)}
        )
    )
    assert labelled.universes[0].complete is False


def test_format_version_is_exact_integer_one_not_boolean() -> None:
    with pytest.raises(ValidationError):
        DataManifest.model_validate({**make_manifest().model_dump(), "format_version": True})
