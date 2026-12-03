"""Current-status lineage hashes are pure DATA, never trigger classification or authority."""

import hashlib
import inspect
import json
from typing import cast

import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import CurrentStatusOperationData, current_status_operation_id_of


def _fields(**changes: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "purpose": "STARTUP",
        "provider": ProviderId.CODEX_CLI,
        "account_id": "acc_" + "0" * 26,
        "account_add_record_hash": "a" * 64,
        "activation_record_hash": "b" * 64,
        "context_generation": 1,
        "start_nonce": "c" * 32,
        "boot_id": "12345678-1234-1234-1234-123456789abc",
        "time_namespace": "kernel-global",
        "stable_installation_sha256": "d" * 64,
    }
    fields.update(changes)
    return fields


def _data(fields: dict[str, object]) -> CurrentStatusOperationData:
    return CurrentStatusOperationData(
        purpose=cast("str", fields["purpose"]),
        provider=cast("ProviderId", fields["provider"]),
        account_id=cast("str", fields["account_id"]),
        account_add_record_hash=cast("str", fields["account_add_record_hash"]),
        activation_record_hash=cast("str", fields["activation_record_hash"]),
        context_generation=cast("int", fields["context_generation"]),
        start_nonce=cast("str", fields["start_nonce"]),
        boot_id=cast("str", fields["boot_id"]),
        time_namespace=cast("str", fields["time_namespace"]),
        stable_installation_sha256=cast("str", fields["stable_installation_sha256"]),
    )


def _identity(fields: dict[str, object]) -> str:
    return current_status_operation_id_of(_data(fields))


def test_identity_has_independent_literal_golden_and_stable_canonical_formula() -> None:
    fields = _fields()
    independent = json.dumps(
        {"format": "brain.current-account-status/v1", **fields},
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    assert (
        hashlib.sha256(independent).hexdigest()
        == "2541263bc94587abe03b9b82d83321f693cd2028003039e5ecf880ae2f7ee1fb"
    )
    assert _identity(fields) == "2541263bc94587abe03b9b82d83321f693cd2028003039e5ecf880ae2f7ee1fb"
    assert _identity(dict(reversed(tuple(fields.items())))) == _identity(fields)
    assert len(_identity(fields)) == 64


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("purpose", "VERIFIED_VERSION"),
        ("provider", ProviderId.CLAUDE_CLI),
        ("account_id", "acc_" + "1" * 26),
        ("account_add_record_hash", "e" * 64),
        ("activation_record_hash", "e" * 64),
        ("context_generation", 2),
        ("start_nonce", "e" * 32),
        ("boot_id", "12345678-1234-1234-1234-123456789abd"),
        ("time_namespace", "time:[42]"),
        ("stable_installation_sha256", "e" * 64),
    ],
)
def test_every_actual_lineage_field_changes_the_identity(field: str, value: object) -> None:
    baseline = _identity(_fields())
    assert _identity(_fields(**{field: value})) != baseline


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("purpose", "POST_SIGNIN_STATUS"),
        ("purpose", True),
        ("provider", "codex_cli"),
        ("account_id", "sgn_" + "0" * 26),
        ("account_id", True),
        ("account_add_record_hash", "A" * 64),
        ("activation_record_hash", "bad"),
        ("context_generation", True),
        ("context_generation", 0),
        ("context_generation", -1),
        ("context_generation", 1.0),
        ("context_generation", "1"),
        ("context_generation", 2**63),
        ("start_nonce", "c" * 31),
        ("start_nonce", None),
        ("boot_id", "not-a-kernel-boot"),
        ("time_namespace", "time:[0]"),
        ("time_namespace", "time:[" + "1" * 21 + "]"),
        ("stable_installation_sha256", False),
    ],
)
def test_invalid_or_coerced_lineage_is_refused_after_healthy_control(
    field: str, value: object
) -> None:
    assert (
        _identity(_fields()) == "2541263bc94587abe03b9b82d83321f693cd2028003039e5ecf880ae2f7ee1fb"
    )
    with pytest.raises((ValueError, TypeError)):
        _identity(_fields(**{field: value}))


@pytest.mark.parametrize(
    "extra", ["issued_mono_ns", "expires_mono_ns", "observed_installation_sha256"]
)
def test_refresh_times_and_observed_bytes_are_not_identity_parameters(extra: str) -> None:
    fields = _fields()
    before = {
        **fields,
        "issued_mono_ns": 1,
        "expires_mono_ns": 2,
        "observed_installation_sha256": "e" * 64,
    }
    after = {
        **fields,
        "issued_mono_ns": 3,
        "expires_mono_ns": 4,
        "observed_installation_sha256": "f" * 64,
    }
    assert (
        _identity(before)
        == _identity(after)
        == "2541263bc94587abe03b9b82d83321f693cd2028003039e5ecf880ae2f7ee1fb"
    )
    signature = inspect.signature(CurrentStatusOperationData)
    assert set(signature.parameters) == set(fields)
    signature.bind(**fields)
    with pytest.raises(TypeError):
        signature.bind(**{**fields, extra: before[extra]})


def test_purpose_data_never_classifies_an_initial_seed_or_claims_an_attempt() -> None:
    startup = _identity(_fields())
    version = _identity(_fields(purpose="VERIFIED_VERSION"))
    assert startup != version
    assert _identity(_fields()) == startup
    # Classification/coalescing is intentionally absent from this pure function.
    assert set(inspect.signature(CurrentStatusOperationData).parameters) == set(_fields())
    assert tuple(inspect.signature(current_status_operation_id_of).parameters) == ("data",)


@pytest.mark.parametrize("donor", [None, {}, object()])
def test_hash_consumption_refuses_non_native_value_objects(donor: object) -> None:
    assert len(current_status_operation_id_of(_data(_fields()))) == 64
    with pytest.raises(TypeError, match="native current STATUS operation DATA required"):
        current_status_operation_id_of(cast("CurrentStatusOperationData", donor))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("context_generation", True),
        ("context_generation", 1.0),
        ("start_nonce", True),
        ("account_add_record_hash", "bad"),
        ("provider", "codex_cli"),
    ],
)
def test_hash_revalidates_unsafe_native_field_mutation_then_original_restoration(
    field: str, value: object
) -> None:
    original = _data(_fields())
    before = current_status_operation_id_of(original)
    previous = getattr(original, field)
    object.__setattr__(original, field, value)
    try:
        with pytest.raises((ValueError, TypeError)):
            current_status_operation_id_of(original)
    finally:
        object.__setattr__(original, field, previous)
    assert current_status_operation_id_of(original) == before


def test_hash_refuses_subclass_even_with_original_data_and_accepts_max_generation() -> None:
    class DonatedData(CurrentStatusOperationData):
        pass

    native = _data(_fields())
    donor = DonatedData(**{name: getattr(native, name) for name in _fields()})
    with pytest.raises(TypeError, match="native current STATUS operation DATA required"):
        current_status_operation_id_of(donor)
    assert _identity(_fields(context_generation=2**63 - 1)) != current_status_operation_id_of(
        native
    )


def test_current_status_ids_pins_its_subject_constants() -> None:
    assert ProviderId.CLAUDE_CLI.value == "claude_cli"
    assert ProviderId.CODEX_CLI.value == "codex_cli"
