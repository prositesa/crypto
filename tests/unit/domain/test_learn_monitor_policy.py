"""Pure policy-packet DATA and bounded external wire; no native source/publisher claim."""

import hashlib
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from trader_domain import learn_monitor_policy as monitor
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_vocab import LabModel
from trader_domain.learn_monitor_policy import (
    MonitorPolicyGateRef,
    MonitorPolicyPacket,
    MonitorPolicySourceRef,
    decode_monitor_policy,
    encode_monitor_policy,
    freeze_monitor_policy,
)
from trader_domain.learn_rollback import MajorPolicy, RollbackPolicy

WIRE_BOUND = 32_768


class PolicyParent(LabModel):
    packet: MonitorPolicyPacket


def rollback(policy_hash: str = "aa" * 32) -> RollbackPolicy:
    return RollbackPolicy(
        policy_hash=policy_hash,
        cost_ratio_max=Decimal("1.500"),
        cost_min_fills=30,
        slip_cap_share_max=Decimal("0.2000"),
        brier_min_n_eff=Decimal("50.00"),
        ece_max=Decimal("0.100"),
        freq_throttle=Decimal("2.00"),
        freq_rollback=Decimal("3.000"),
        flagged_share_max=Decimal("0.3000"),
    )


def major(policy_hash: str = "bb" * 32) -> MajorPolicy:
    return MajorPolicy(
        policy_hash=policy_hash,
        execution_window_days=Decimal("30.0"),
        quorum_max_hours=Decimal("72.00"),
        dq_max_hours=Decimal("12.000"),
    )


def sources() -> tuple[MonitorPolicySourceRef, ...]:
    return (
        MonitorPolicySourceRef(
            source_ref="component-policy/major@v2",
            source_sha256="12" * 32,
            database_name="core.db",
            audit_sequence=71,
            audit_record_hash="34" * 32,
            source_revision=None,
        ),
        MonitorPolicySourceRef(
            source_ref="component-policy/rollback@v7",
            source_sha256="56" * 32,
            database_name="core.db",
            audit_sequence=83,
            audit_record_hash="78" * 32,
            source_revision=7,
        ),
    )


def gate() -> MonitorPolicyGateRef:
    return MonitorPolicyGateRef(run_id="90" * 32, revision=11, state_hash="ab" * 32)


def expected_preimage() -> dict[str, Any]:
    """Spell the complete external preimage independently of packet serialization."""
    return {
        "rollback": {
            "cost_ratio_max": "1.500",
            "cost_min_fills": 30,
            "slip_cap_share_max": "0.2000",
            "brier_min_n_eff": "50.00",
            "ece_max": "0.100",
            "freq_throttle": "2.00",
            "freq_rollback": "3.000",
            "flagged_share_max": "0.3000",
        },
        "major": {
            "execution_window_days": "30.0",
            "quorum_max_hours": "72.00",
            "dq_max_hours": "12.000",
        },
        "sources": [
            {
                "source_ref": "component-policy/major@v2",
                "source_sha256": "12" * 32,
                "database_name": "core.db",
                "audit_sequence": 71,
                "audit_record_hash": "34" * 32,
                "source_revision": None,
            },
            {
                "source_ref": "component-policy/rollback@v7",
                "source_sha256": "56" * 32,
                "database_name": "core.db",
                "audit_sequence": 83,
                "audit_record_hash": "78" * 32,
                "source_revision": 7,
            },
        ],
        "legacy_gate_ref": {
            "run_id": "90" * 32,
            "revision": 11,
            "state_hash": "ab" * 32,
        },
    }


def external_fields(preimage: dict[str, Any]) -> dict[str, Any]:
    digest = hashlib.sha256(canonical_bytes(preimage)).hexdigest()
    return {
        "rollback": preimage["rollback"] | {"policy_hash": digest},
        "major": preimage["major"] | {"policy_hash": digest},
        "sources": preimage["sources"],
        "legacy_gate_ref": preimage["legacy_gate_ref"],
        "content_sha256": digest,
    }


def packet() -> MonitorPolicyPacket:
    return freeze_monitor_policy(rollback(), major(), sources=sources(), legacy_gate_ref=gate())


def test_exact_complete_preimage_binds_original_policies_refs_and_legacy_gate() -> None:
    original_rollback = rollback()
    original_major = major()
    actual = freeze_monitor_policy(
        original_rollback, original_major, sources=sources(), legacy_gate_ref=gate()
    )
    expected = external_fields(expected_preimage())
    assert actual.content_sha256 == expected["content_sha256"]
    assert actual.rollback.policy_hash == actual.major.policy_hash == actual.content_sha256
    assert actual.rollback is not original_rollback
    assert actual.major is not original_major
    assert original_rollback.policy_hash == "aa" * 32
    assert original_major.policy_hash == "bb" * 32
    assert encode_monitor_policy(actual, max_bytes=WIRE_BOUND) == canonical_bytes(expected)


def test_input_policy_hashes_are_excluded_and_missing_legacy_ref_stays_explicit_none() -> None:
    same = freeze_monitor_policy(
        rollback("cc" * 32), major("dd" * 32), sources=sources(), legacy_gate_ref=gate()
    )
    assert same.content_sha256 == packet().content_sha256
    no_legacy = freeze_monitor_policy(rollback(), major(), sources=sources())
    preimage = expected_preimage()
    preimage["legacy_gate_ref"] = None
    expected = external_fields(preimage)
    assert no_legacy.legacy_gate_ref is None
    assert no_legacy.content_sha256 == expected["content_sha256"]
    assert no_legacy.content_sha256 != same.content_sha256
    restored = decode_monitor_policy(canonical_bytes(expected), max_bytes=WIRE_BOUND)
    assert restored.legacy_gate_ref is None
    assert restored.sources[0].source_revision is None


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("rollback", "cost_ratio_max", "1.600"),
        ("major", "dq_max_hours", "13.000"),
        ("source", "source_ref", "component-policy/major@v3"),
        ("source", "source_sha256", "cd" * 32),
        ("source", "audit_sequence", 72),
        ("source", "audit_record_hash", "ef" * 32),
        ("source", "source_revision", 0),
        ("legacy_gate_ref", "run_id", "01" * 32),
        ("legacy_gate_ref", "revision", 12),
        ("legacy_gate_ref", "state_hash", "23" * 32),
    ],
)
def test_independent_external_policy_and_provenance_changes_change_content_identity(
    section: str, field: str, value: object
) -> None:
    preimage = expected_preimage()
    target = preimage["sources"][0] if section == "source" else preimage[section]
    target[field] = value
    external = external_fields(preimage)
    changed = decode_monitor_policy(canonical_bytes(external), max_bytes=WIRE_BOUND)
    assert changed.content_sha256 == external["content_sha256"]
    assert changed.content_sha256 != packet().content_sha256


def test_wire_round_trip_preserves_decimal_quantum_original_order_and_exact_bound() -> None:
    actual = packet()
    expected_raw = canonical_bytes(external_fields(expected_preimage()))
    raw = encode_monitor_policy(actual, max_bytes=len(expected_raw))
    assert raw == expected_raw
    restored = decode_monitor_policy(raw, max_bytes=len(raw))
    assert type(restored.rollback) is RollbackPolicy
    assert type(restored.major) is MajorPolicy
    assert restored == actual
    assert restored.rollback.cost_ratio_max.as_tuple() == Decimal("1.500").as_tuple()
    assert restored.rollback.brier_min_n_eff.as_tuple() == Decimal("50.00").as_tuple()
    assert restored.major.dq_max_hours.as_tuple() == Decimal("12.000").as_tuple()
    assert tuple(row.source_ref for row in restored.sources) == (
        "component-policy/major@v2",
        "component-policy/rollback@v7",
    )
    assert encode_monitor_policy(restored, max_bytes=len(raw)) == raw


def test_literal_source_cap_and_original_sorted_unique_order_are_required() -> None:
    rows = tuple(
        MonitorPolicySourceRef(
            source_ref=f"component/{index:02d}",
            source_sha256="12" * 32,
            database_name="core.db",
            audit_sequence=index + 1,
            audit_record_hash="34" * 32,
            source_revision=None,
        )
        for index in range(33)
    )
    full = freeze_monitor_policy(rollback(), major(), sources=rows[:32])
    assert len(full.sources) == 32
    assert (
        decode_monitor_policy(
            encode_monitor_policy(full, max_bytes=WIRE_BOUND), max_bytes=WIRE_BOUND
        ).sources
        == rows[:32]
    )
    for refused in ((), rows, tuple(reversed(rows[:32])), (rows[0], rows[0])):
        with pytest.raises(ValueError, match="MONITOR_POLICY_SOURCE"):
            freeze_monitor_policy(rollback(), major(), sources=refused)
        preimage = expected_preimage()
        preimage["sources"] = [row.model_dump(mode="json") for row in refused]
        with pytest.raises(ValueError, match=r"sources|MONITOR_POLICY_SOURCE"):
            decode_monitor_policy(canonical_bytes(external_fields(preimage)), max_bytes=WIRE_BOUND)


@pytest.mark.parametrize(
    "fault", ["duplicate", "whitespace", "nan", "fraction", "integer_decimal", "empty"]
)
def test_external_decoder_refuses_duplicate_noncanonical_and_nonfinite_wire(fault: str) -> None:
    preimage = expected_preimage()
    if fault == "integer_decimal":
        preimage["rollback"]["cost_ratio_max"] = "1"
    raw = canonical_bytes(external_fields(preimage))
    malformed = {
        "duplicate": raw.replace(
            b'"content_sha256":', b'"content_sha256":"' + b"00" * 32 + b'","content_sha256":', 1
        ),
        "whitespace": b" " + raw,
        "nan": raw.replace(b'"cost_ratio_max":"1.500"', b'"cost_ratio_max":NaN', 1),
        "fraction": raw.replace(b'"cost_ratio_max":"1.500"', b'"cost_ratio_max":1.5', 1),
        "integer_decimal": raw.replace(b'"cost_ratio_max":"1"', b'"cost_ratio_max":1', 1),
        "empty": b"",
    }[fault]
    expected_error = {
        "duplicate": "key occurs twice",
        "whitespace": "MONITOR_POLICY_CANONICAL_WIRE_REQUIRED",
        "nan": "NaN is refused",
        "fraction": "fraction or exponent is refused",
        "integer_decimal": "MONITOR_POLICY_ORIGINAL_WIRE_FIELDS_REQUIRED",
        "empty": "MONITOR_POLICY_BOUNDED_BYTES_REQUIRED",
    }[fault]
    with pytest.raises(ValueError, match=expected_error):
        decode_monitor_policy(malformed, max_bytes=WIRE_BOUND)


@pytest.mark.parametrize(
    "fault",
    [
        "digest",
        "rollback_hash",
        "major_hash",
        "zero_audit",
        "missing_nullable_revision",
        "foreign_database",
        "empty_ref",
        "gate_revision_zero",
        "gate_not_sha256",
        "source_authority_field",
        "packet_authority_field",
    ],
)
def test_external_fields_require_specific_hash_pair_and_typed_data_without_authority(
    fault: str,
) -> None:
    fields = external_fields(expected_preimage())
    if fault == "digest":
        fields["content_sha256"] = "00" * 32
    elif fault in {"rollback_hash", "major_hash"}:
        fields[fault.removesuffix("_hash")]["policy_hash"] = "00" * 32
    elif fault == "zero_audit":
        fields["sources"][0]["audit_sequence"] = 0
    elif fault == "missing_nullable_revision":
        del fields["sources"][0]["source_revision"]
    elif fault == "foreign_database":
        fields["sources"][0]["database_name"] = "paper.db"
    elif fault == "empty_ref":
        fields["sources"][0]["source_ref"] = ""
    elif fault == "gate_revision_zero":
        fields["legacy_gate_ref"]["revision"] = 0
    elif fault == "gate_not_sha256":
        fields["legacy_gate_ref"]["state_hash"] = "gate-unhashed"
    elif fault == "source_authority_field":
        fields["sources"][0]["authenticated"] = True
    else:
        fields["promote"] = True
    expected_error = {
        "digest": "MONITOR_POLICY_CONTENT_BINDING_MISMATCH",
        "rollback_hash": "MONITOR_POLICY_CONTENT_BINDING_MISMATCH",
        "major_hash": "MONITOR_POLICY_CONTENT_BINDING_MISMATCH",
        "zero_audit": "audit_sequence",
        "missing_nullable_revision": "source_revision",
        "foreign_database": "database_name",
        "empty_ref": "source_ref",
        "gate_revision_zero": "revision",
        "gate_not_sha256": "state_hash",
        "source_authority_field": "authenticated",
        "packet_authority_field": "promote",
    }[fault]
    with pytest.raises(ValueError, match=expected_error):
        decode_monitor_policy(canonical_bytes(fields), max_bytes=WIRE_BOUND)


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("rollback", "cost_min_fills", True),
        ("rollback", "cost_ratio_max", "NaN"),
        ("rollback", "freq_rollback", "2.00"),
        ("major", "execution_window_days", "30.5"),
        ("major", "dq_max_hours", "-1"),
    ],
)
def test_consistently_hashed_external_policy_still_uses_original_policy_validation(
    section: str, field: str, value: object
) -> None:
    preimage = expected_preimage()
    preimage[section][field] = value
    expected_error = {
        "cost_min_fills": "cost_min_fills",
        "cost_ratio_max": r"cost_ratio_max|finite",
        "freq_rollback": "runaway multiples",
        "execution_window_days": "MAJOR duration",
        "dq_max_hours": "MAJOR duration",
    }[field]
    with pytest.raises(ValueError, match=expected_error):
        decode_monitor_policy(canonical_bytes(external_fields(preimage)), max_bytes=WIRE_BOUND)


def test_explicit_byte_bound_rejects_oversize_before_parsing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actual = packet()
    raw = canonical_bytes(external_fields(expected_preimage()))

    def must_not_parse(_raw: bytes) -> object:
        pytest.fail("oversized raw input reached the external JSON parser")

    monkeypatch.setattr(monitor, "loads_strict", must_not_parse)
    with pytest.raises(ValueError, match="MONITOR_POLICY_BOUNDED_BYTES_REQUIRED"):
        decode_monitor_policy(raw, max_bytes=len(raw) - 1)
    with pytest.raises(ValueError, match="MONITOR_POLICY_WIRE_EXCEEDS_BYTE_BOUND"):
        encode_monitor_policy(actual, max_bytes=len(raw) - 1)
    for invalid_bound in (0, -1, True):
        with pytest.raises(
            ValueError, match="MONITOR_POLICY_EXPLICIT_POSITIVE_BYTE_BOUND_REQUIRED"
        ):
            decode_monitor_policy(raw, max_bytes=invalid_bound)
        with pytest.raises(
            ValueError, match="MONITOR_POLICY_EXPLICIT_POSITIVE_BYTE_BOUND_REQUIRED"
        ):
            encode_monitor_policy(actual, max_bytes=invalid_bound)


def test_original_parent_codec_keeps_nested_packet_wire_and_decimal_quantum() -> None:
    original = replace(
        rollback(), cost_ratio_max=Decimal("1E+3"), slip_cap_share_max=Decimal("0.20")
    )
    frozen = freeze_monitor_policy(original, major(), sources=sources(), legacy_gate_ref=gate())
    direct = encode_monitor_policy(frozen, max_bytes=WIRE_BOUND)
    assert b'"cost_ratio_max":"1E+3"' in direct
    assert b'"slip_cap_share_max":"0.20"' in direct
    parent = PolicyParent(packet=frozen)
    nested = parent.canonical_bytes()
    assert nested == canonical_bytes({"packet": loads_strict(direct)})
    restored = PolicyParent.from_bytes(nested)
    assert encode_monitor_policy(restored.packet, max_bytes=WIRE_BOUND) == direct
    assert restored.packet.rollback.cost_ratio_max.as_tuple() == original.cost_ratio_max.as_tuple()
    assert (
        restored.packet.rollback.slip_cap_share_max.as_tuple()
        == original.slip_cap_share_max.as_tuple()
    )
    assert restored.packet.content_sha256 == frozen.content_sha256
