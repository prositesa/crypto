"""Closed installation history DATA, never a native installation or reader release."""

from __future__ import annotations

import hashlib
from enum import StrEnum
from typing import cast

import pytest
from pydantic import ValidationError

from tests.unit.brain import record_builders as old
from trader_domain import brain_records as codec
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_records import (
    GENESIS_HASH,
    MAX_LINE_BYTES,
    ChainError,
    ChainFault,
    InstallationObservationRecordV1,
    JournalEntry,
    RecordKind,
    installation_source_data,
    read_entry,
)
from trader_domain.canonical_json import canonical_bytes

_SOURCE_GOLDEN = "1c188708644bc9e7f8797ea2453f6de0d3f850c21c93f4bf68453e04ebb08ea9"
_STABLE_GOLDEN = "03fd211a0fa77d078ff9499917b1f4dea9e51be781719f8573e4072ab06a0fb6"
_ENTRY_GOLDEN = "d261db6eb9d3d0f68f6ce8ffdd7789707308decf01697b5f45a3598c88a6de2f"


def _source_fields(source: str) -> dict[str, object]:
    return {
        **old.installation_observation(at=100).body(),
        "source_json": source,
        "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
    }


def _encoded(value: dict[str, object]) -> str:
    return (canonical_bytes(value) + b"\n").decode("ascii")


def test_installation_original_codec_has_independent_bytes_and_chain_goldens() -> None:
    record = old.installation_observation(at=100)
    entry = JournalEntry.seal(GENESIS_HASH, record)
    assert record.source_json is not None
    source = installation_source_data(record.source_json, ProviderId.CODEX_CLI)
    assert record.source_sha256 == _SOURCE_GOLDEN
    assert source.stable_sha256 == _STABLE_GOLDEN
    assert entry.record_hash == _ENTRY_GOLDEN
    assert read_entry(entry.line()) == entry
    assert codec.RECORD_PAIRS[RecordKind.INSTALLATION_OBSERVATION, 1] is type(record)
    assert (
        codec.RECORD_PAIRS[RecordKind.INSTALLATION_OBSERVATION, 1]
        is InstallationObservationRecordV1
    )
    assert codec.RECORD_READER_REVISION == 8
    assert len(codec.RECORD_PAIRS) == 27
    assert record.source_json not in repr(record)


@pytest.mark.parametrize(
    "changes",
    [
        {"v": True},
        {"v": "1"},
        {"v": 2},
        {"at_utc_ns": True},
        {"provider_id": True},
        {"stage": "accepted"},
        {"stage": "UNKNOWN"},
        {"stage": True},
        {"source_json": None},
        {"source_sha256": "f" * 64},
        {"accepted_record_hash": "1" * 64},
        {"previous_accepted_record_hash": True},
        {"ready": True},
    ],
)
def test_installation_observation_refuses_coercion_and_incoherent_stage(
    changes: dict[str, object],
) -> None:
    fields = {**old.installation_observation(at=100).body(), **changes}
    with pytest.raises(ValidationError):
        InstallationObservationRecordV1.model_validate(fields, strict=True)


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"source_json": "{}\n"},
        {"source_sha256": "a" * 64},
        {"previous_accepted_record_hash": "b" * 64},
        {"accepted_record_hash": None},
    ],
)
def test_retired_history_has_only_the_exact_accepted_reference(
    changes: dict[str, object],
) -> None:
    fields = {
        **old.installation_observation(at=100).body(),
        "stage": "RETIRED",
        "source_json": None,
        "source_sha256": None,
        "accepted_record_hash": "1" * 64,
        **changes,
    }
    if changes:
        with pytest.raises(ValidationError):
            InstallationObservationRecordV1.model_validate(fields, strict=True)
    else:
        record = InstallationObservationRecordV1.model_validate(fields, strict=True)
        entry = JournalEntry.seal(GENESIS_HASH, record)
        assert read_entry(entry.line()) == entry
        assert record.accepted_record_hash == "1" * 64
        assert record.source_json is None
        assert record.source_sha256 is None
        assert record.previous_accepted_record_hash is None


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("source", "published_mono_ns", True),
        ("source", "published_mono_ns", -1),
        ("source", "observation_max_age_ms", True),
        ("source", "observation_max_age_ms", 0),
        ("source", "boot_id", "unmeasured"),
        ("source", "time_namespace", "caller-clock"),
        ("release", "sv", "../unsafe"),
        ("release", "seq", True),
        ("release", "seq", 0),
        ("release", "bundle_sha256", "A" * 64),
        ("row", "runner_uid", True),
        ("row", "cli_uid", 0),
        ("row", "cli_version", "v" * 65),
        ("row", "tree_pin_sha256", "0" * 64),
        ("row", "measured_mono_ns", 1001),
        ("row", "stdout_sha256", "G" * 64),
    ],
)
def test_retained_source_rechecks_strict_native_structure_and_relations(
    section: str, field: str, value: object
) -> None:
    source = old.installation_source()
    row = cast("list[dict[str, object]]", source["observations"])[0]
    release = cast("dict[str, object]", source["release"])
    target = {"source": source, "release": release, "row": row}[section]
    target[field] = value
    if section == "release":
        row[field] = value
    with pytest.raises(
        ValueError,
        match=(
            "historical observation publication relation differs"
            if (section, field, value) == ("row", "measured_mono_ns", 1001)
            else "installation"
        ),
    ):
        installation_source_data(_encoded(source), ProviderId.CODEX_CLI)


@pytest.mark.parametrize(
    "fault", ["duplicate-provider", "foreign-provider", "unknown-field", "empty"]
)
def test_installation_source_cannot_hide_ambiguous_or_foreign_rows(fault: str) -> None:
    source = old.installation_source()
    rows = cast("list[dict[str, object]]", source["observations"])
    if fault == "duplicate-provider":
        rows.append(dict(rows[0]))
    elif fault == "foreign-provider":
        rows.append({**rows[0], "provider_id": "foreign_cli"})
    elif fault == "unknown-field":
        rows[0]["verified"] = True
    else:
        rows.clear()
    with pytest.raises(ValueError, match=r"installation|ProviderId"):
        installation_source_data(_encoded(source), ProviderId.CODEX_CLI)


@pytest.mark.parametrize("fault", ["hash-only", "duplicate", "extra-lf", "no-lf", "oversize"])
def test_installation_record_binds_original_canonical_source_bytes(fault: str) -> None:
    source = _encoded(old.installation_source())
    if fault == "hash-only":
        fields = {**_source_fields(source), "source_sha256": "0" * 64}
    else:
        if fault == "duplicate":
            source = source.replace("{", '{"format":"brain.installation.v1",', 1)
        elif fault == "extra-lf":
            source += "\n"
        elif fault == "no-lf":
            source = source[:-1]
        else:
            source = " " * (64 * 1024 + 1)
        fields = _source_fields(source)
    with pytest.raises(ValidationError):
        InstallationObservationRecordV1.model_validate(fields, strict=True)


def test_source_raw_refresh_and_release_metadata_are_historical_data_only() -> None:
    source = old.installation_source()
    baseline = installation_source_data(_encoded(source), ProviderId.CODEX_CLI)
    source["published_mono_ns"] = 1001
    row = cast("list[dict[str, object]]", source["observations"])[0]
    row["measured_mono_ns"] = 1000
    refreshed = installation_source_data(_encoded(source), ProviderId.CODEX_CLI)
    assert baseline == refreshed
    release = cast("dict[str, object]", source["release"])
    release["seq"] = row["seq"] = 8
    metadata_changed = installation_source_data(_encoded(source), ProviderId.CODEX_CLI)
    assert metadata_changed.stable_sha256 != baseline.stable_sha256
    assert metadata_changed.cli_version == baseline.cli_version
    assert not hasattr(metadata_changed, "ready")
    assert not hasattr(metadata_changed, "source_event_id")


def test_source_cap_has_a_safe_worst_case_journal_escape_budget() -> None:
    # Serialization bound only: this adversarial string is NOT a valid source.
    body = {**old.installation_observation(at=100).body(), "source_json": "\x00" * (64 * 1024)}
    maximum_escaped_line = canonical_bytes(
        {"prev_hash": GENESIS_HASH, "record": body, "record_hash": "f" * 64}
    )
    assert len(maximum_escaped_line) < MAX_LINE_BYTES
    assert MAX_LINE_BYTES == 512 * 1024


def test_source_input_cap_precedes_decoding_of_a_large_native_text_field() -> None:
    source = old.installation_source()
    row = cast("list[dict[str, object]]", source["observations"])[0]
    row["cli_version"] = "v" * (64 * 1024)
    encoded = _encoded(source)
    assert len(encoded.encode("ascii")) > 64 * 1024
    # Shape is canonical; the cap refuses before validating this oversized text.
    # This is not a claim that a valid installation can naturally fill the cap.
    with pytest.raises(ValueError, match="bounded installation source required"):
        installation_source_data(encoded, ProviderId.CODEX_CLI)


class _ReaderSevenKindsData(StrEnum):
    CYCLE_STARTED = "CYCLE_STARTED"
    CYCLE_SKIPPED = "CYCLE_SKIPPED"
    CYCLE_ABORTED = "CYCLE_ABORTED"
    AI_CALL = "AI_CALL"
    POOL = "POOL"
    CANDIDATE = "CANDIDATE"
    DECISION = "DECISION"
    PREDICTION = "PREDICTION"
    OUTCOME_LABEL = "OUTCOME_LABEL"
    SCORE = "SCORE"
    WEIGHT_SNAPSHOT = "WEIGHT_SNAPSHOT"
    CALIBRATION_SNAPSHOT = "CALIBRATION_SNAPSHOT"
    PROVIDER_STATE = "PROVIDER_STATE"
    BRAIN_ADMIN = "BRAIN_ADMIN"
    SECURITY_EVENT = "SECURITY_EVENT"
    DAY_ANCHOR = "DAY_ANCHOR"
    CHECKPOINT = "CHECKPOINT"
    AI_DISPATCH = "AI_DISPATCH"
    CYCLE_FINISHED = "CYCLE_FINISHED"
    AI_INVOCATION = "AI_INVOCATION"
    ACCOUNT_OPERATION = "ACCOUNT_OPERATION"
    CANARY_VERDICT = "CANARY_VERDICT"


@pytest.mark.parametrize("family", ["observation", "consumption"])
def test_new_kinds_are_unknown_to_literal_old_reader_seven_vocabulary(
    monkeypatch: pytest.MonkeyPatch, family: str
) -> None:
    record = (
        old.installation_observation(at=100)
        if family == "observation"
        else old.version_consumption(at=100)
    )
    entry = JournalEntry.seal(GENESIS_HASH, record)
    # Original decoder with literal old vocabulary, not an installed-reader claim.
    with monkeypatch.context() as old_reader:
        old_reader.setattr(codec, "RecordKind", _ReaderSevenKindsData)
        with pytest.raises(ChainError) as caught:
            read_entry(entry.line())
    restored = read_entry(entry.line())
    assert caught.value.fault is ChainFault.UNKNOWN_KIND
    assert restored == entry


@pytest.mark.parametrize("field", ["cli_uid", "measured_mono_ns"])
def test_historical_native_row_integer_refusal_is_not_a_later_time_or_hash_failure(
    field: str,
) -> None:
    value = old.installation_source()
    row = cast("list[dict[str, object]]", value["observations"])[0]
    row[field] = True
    with pytest.raises(ValidationError, match="native integer"):
        InstallationObservationRecordV1.model_validate(_source_fields(_encoded(value)), strict=True)


def test_historical_rows_require_original_sorted_unique_provider_order() -> None:
    value = old.installation_source()
    rows = cast("list[dict[str, object]]", value["observations"])
    claude = dict(rows[0])
    claude.update(
        provider_id=ProviderId.CLAUDE_CLI.value,
        cli_uid=UID_OF[ProviderId.CLAUDE_CLI],
        runner_uid=UID_OF[ProviderId.CLAUDE_CLI] + 30,
    )
    value["observations"] = [claude, rows[0]]
    good = InstallationObservationRecordV1.model_validate(
        _source_fields(_encoded(value)), strict=True
    )
    value["observations"] = [rows[0], claude]
    with pytest.raises(ValidationError, match="sorted unique"):
        InstallationObservationRecordV1.model_validate(_source_fields(_encoded(value)), strict=True)
    value["observations"] = [claude, rows[0]]
    restored = InstallationObservationRecordV1.model_validate(
        _source_fields(_encoded(value)), strict=True
    )
    assert restored == good


def test_original4096_row_bound_is_reached_before_version_text_validation() -> None:
    value = old.installation_source()
    row = cast("list[dict[str, object]]", value["observations"])[0]
    original = row["cli_version"]
    row["cli_version"] = "v" * 4097
    source = _encoded(value)
    assert len(source.encode("utf-8")) < 65536
    with pytest.raises(ValidationError, match="bounded historical observation"):
        InstallationObservationRecordV1.model_validate(_source_fields(source), strict=True)
    row["cli_version"] = original
    restored = InstallationObservationRecordV1.model_validate(
        _source_fields(_encoded(value)), strict=True
    )
    assert restored == old.installation_observation(at=100)


def test_retained_old_cli_version_is_syntax_data_not_current_compiled_pin_approval() -> None:
    value = old.installation_source()
    row = cast("list[dict[str, object]]", value["observations"])[0]
    row["cli_version"] = "retained.prior.native"
    record = InstallationObservationRecordV1.model_validate(
        _source_fields(_encoded(value)), strict=True
    )
    assert record.source_json is not None
    facts = installation_source_data(record.source_json, ProviderId.CODEX_CLI)
    assert facts.cli_version == "retained.prior.native"
    assert "ready" not in record.body()


def test_brain_records_installation_pins_its_subject_constants() -> None:
    assert RecordKind.INSTALLATION_OBSERVATION.value == "INSTALLATION_OBSERVATION"
