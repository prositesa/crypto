"""Permanent VERSION consumption DATA and original correlation, never live authority."""

from __future__ import annotations

import hashlib
from dataclasses import fields

import pytest
from pydantic import ValidationError

from tests.unit.brain import record_builders as old
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import (
    GENESIS_HASH,
    ChainError,
    ChainFault,
    JournalEntry,
    VersionStatusConsumptionRecordV1,
    VersionTransitionData,
    read_entry,
)
from trader_domain.canonical_json import canonical_bytes

_EVENT_GOLDEN = "1e156f93aaf6d91c69d8c603df891480b581b7318a824ea2836faac11fc07860"
_OPERATION_GOLDEN = "4e8cec1af7a0f22f5c25afce5f53bed0ce05b6a84f9a5260969b23a683cbda5b"
_CONTEXT_GOLDEN = "d20a2592c63b17f162b5ff9e83017274b10b5bf4cc91cbd76e86a6b17e8740dd"
_ENTRY_GOLDEN = "df4da27c959873dfb34f8bfade4eb8d91eadb77f6c07ed091a5a0706e2457a23"


def test_consumption_original_codec_has_independent_event_context_and_chain_goldens() -> None:
    record = old.version_consumption(at=100)
    context = old.version_context_data()
    entry = JournalEntry.seal(GENESIS_HASH, record)
    assert len(record.body()) == 24
    assert len(context) == 16
    assert record.source_event_id == _EVENT_GOLDEN
    assert record.operation_id == _OPERATION_GOLDEN
    assert record.context_sha256 == _CONTEXT_GOLDEN
    assert entry.record_hash == _ENTRY_GOLDEN
    assert hashlib.sha256(canonical_bytes(context) + b"\n").hexdigest() == _CONTEXT_GOLDEN
    assert read_entry(entry.line()) == entry
    assert record.purpose == "VERIFIED_VERSION"
    assert record.context_ref == "status/codex_cli.json"
    assert not {"stage", "result", "ready", "session_id", "refund"} & record.body().keys()


@pytest.mark.parametrize(
    "changes",
    [
        {"v": True},
        {"v": "1"},
        {"v": 2},
        {"at_utc_ns": True},
        {"purpose": "STARTUP"},
        {"purpose": True},
        {"context_generation": True},
        {"context_generation": 0},
        {"issued_mono_ns": True},
        {"expires_mono_ns": True},
        {"expires_mono_ns": 1000},
        {"expires_mono_ns": 300_000_001_001},
        {"source_event_id": "f" * 64},
        {"old_accepted_record_hash": "A" * 64},
        {"old_retired_record_hash": None},
        {"context_ref": "login/codex_cli.json"},
        {"context_sha256": "0" * 64},
        {"stage": "TERMINAL"},
        {"ready": True},
    ],
)
def test_consumption_refuses_native_coercion_new_states_and_uncorrelated_metadata(
    changes: dict[str, object],
) -> None:
    body = {**old.version_consumption(at=100).body(), **changes}
    with pytest.raises(ValidationError):
        VersionStatusConsumptionRecordV1.model_validate(body, strict=True)


@pytest.mark.parametrize(
    "field",
    [
        "previous_installation_sha256",
        "stable_installation_sha256",
        "old_accepted_record_hash",
        "old_retired_record_hash",
        "new_accepted_record_hash",
    ],
)
def test_consumption_cannot_borrow_one_other_transition_witness(field: str) -> None:
    body = old.version_consumption(at=100).body()
    body[field] = "f" * 64
    with pytest.raises(ValidationError):
        VersionStatusConsumptionRecordV1.model_validate(body, strict=True)


@pytest.mark.parametrize(
    "field",
    ["account_add_record_hash", "activation_record_hash", "context_generation", "start_nonce"],
)
def test_consumption_cannot_borrow_another_human_or_session_lineage(field: str) -> None:
    body = old.version_consumption(at=100).body()
    body[field] = (
        2 if field == "context_generation" else ("f" * (32 if field == "start_nonce" else 64))
    )
    with pytest.raises(ValidationError):
        VersionStatusConsumptionRecordV1.model_validate(body, strict=True)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("issued_mono_ns", 1001),
        ("expires_mono_ns", 4000),
        ("observed_installation_sha256", "f" * 64),
    ],
)
def test_raw_observation_or_window_refresh_does_not_remint_event_or_operation(
    field: str, value: object
) -> None:
    original = old.version_consumption(at=100)
    context = old.version_context_data()
    context[field] = value
    body = {
        **original.body(),
        field: value,
        "context_sha256": hashlib.sha256(canonical_bytes(context) + b"\n").hexdigest(),
    }
    refreshed = VersionStatusConsumptionRecordV1.model_validate(body, strict=True)
    assert refreshed.source_event_id == original.source_event_id == _EVENT_GOLDEN
    assert refreshed.operation_id == original.operation_id == _OPERATION_GOLDEN
    assert refreshed.context_sha256 != original.context_sha256
    assert refreshed.context_ref == original.context_ref
    # Both records are DATA only, not two permitted admissions of one event.
    assert not hasattr(refreshed, "retry")


def test_event_identity_has_original_three_witnesses_and_allows_later_real_pair_data() -> None:
    # Synthetic prefix witnesses model A0->B1, B1->A2, A2->B3. Only actual native
    # history may qualify them; this test proves key identity, not provenance.
    first = VersionTransitionData(
        ProviderId.CODEX_CLI, "4" * 64, "d" * 64, "1" * 64, "2" * 64, "3" * 64
    )
    rollback = VersionTransitionData(
        ProviderId.CODEX_CLI, "d" * 64, "4" * 64, "3" * 64, "4" * 64, "5" * 64
    )
    repeated_pair = VersionTransitionData(
        ProviderId.CODEX_CLI, "4" * 64, "d" * 64, "5" * 64, "6" * 64, "7" * 64
    )
    identical_original = VersionTransitionData(
        ProviderId.CODEX_CLI, "4" * 64, "d" * 64, "1" * 64, "2" * 64, "3" * 64
    )
    assert first.event_id() == identical_original.event_id() == _EVENT_GOLDEN
    assert len({first.event_id(), rollback.event_id(), repeated_pair.event_id()}) == 3
    assert {field.name for field in fields(VersionTransitionData)} == {
        "provider_id",
        "previous_installation_sha256",
        "stable_installation_sha256",
        "old_accepted_record_hash",
        "old_retired_record_hash",
        "new_accepted_record_hash",
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider_id", "codex_cli"),
        ("old_accepted_record_hash", True),
        ("stable_installation_sha256", "D" * 64),
    ],
)
def test_event_data_revalidates_strict_values_at_each_hash_consumption(
    field: str, value: object
) -> None:
    event = VersionTransitionData(
        ProviderId.CODEX_CLI, "4" * 64, "d" * 64, "1" * 64, "2" * 64, "3" * 64
    )
    original = getattr(event, field)
    object.__setattr__(event, field, value)
    refusal = None
    try:
        event.event_id()
    except ValueError as error:
        refusal = error
    finally:
        object.__setattr__(event, field, original)
    restored = event.event_id()
    assert restored == _EVENT_GOLDEN
    assert type(refusal) is ValueError


def test_consumption_reader_revalidates_after_original_chain_rehash() -> None:
    copied_data = old.version_consumption(at=100).model_copy(update={"context_generation": 2})
    entry = JournalEntry.seal(GENESIS_HASH, copied_data)
    with pytest.raises(ChainError) as caught:
        read_entry(entry.line())
    assert caught.value.fault is ChainFault.BAD_RECORD
