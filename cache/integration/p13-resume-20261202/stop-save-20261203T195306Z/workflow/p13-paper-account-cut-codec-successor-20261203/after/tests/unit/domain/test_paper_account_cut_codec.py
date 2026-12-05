"""One semantic cut fingerprint for producer, Gateway and repository DATA binding."""

from copy import deepcopy
from dataclasses import asdict, replace
from types import MappingProxyType
from typing import cast

import pytest

from trader_domain.canonical_json import canonical_bytes
from trader_domain.paper_account_read import (
    PaperAccountReadCut,
    PaperAccountSourceRef,
    decode_paper_account_cut,
    paper_account_cut_sha256,
)


def example(initialized: bool = True) -> PaperAccountReadCut:
    head = PaperAccountSourceRef(
        7, "a" * 64, "PAPER_TRANSITION_V1", 11, "b" * 64, "c" * 64, 2, "d" * 64,
    )
    financial = PaperAccountSourceRef(
        8, "1" * 64, "PAPER_FINANCIAL_V1", 12, "2" * 64, "3" * 64, None, None,
    )
    return PaperAccountReadCut(
        "BINANCE", "USD_M", 8 if initialized else 0, 2 if initialized else None,
        "e" * 64 if initialized else None, 1_700_000_000 if initialized else None,
        head if initialized else None, financial if initialized else None, False,
        "paper.db", 12 if initialized else 0, "f" * 64 if initialized else "0" * 64,
    )


@pytest.mark.parametrize(
    ("initialized", "expected"),
    [(True, "561a3277ffcd40a6fc9a411b83a2af5e28e682097cc41a0406f7037077761cb7"), (False, "d729818f7b61a5f60560ac0ae2ff3f8a97073bed5ab30bd355e8ab123c881c29")],
)
def test_initialized_and_uninitialized_literal_identity_fingerprints(
    initialized: bool, expected: str,
) -> None:
    original = example(initialized)
    assert paper_account_cut_sha256(original) == expected
    decoded = decode_paper_account_cut(canonical_bytes(asdict(original)), expected_sha256=expected)
    assert decoded == original
    assert paper_account_cut_sha256(decoded) == expected


def test_valid_mapping_and_independently_copied_refs_are_accepted() -> None:
    original = example()
    copied = deepcopy(original)
    payload: dict[str, object] = deepcopy(asdict(copied))
    decoded = decode_paper_account_cut(MappingProxyType(payload))
    assert decoded == original
    assert paper_account_cut_sha256(copied) == paper_account_cut_sha256(original)
    assert paper_account_cut_sha256(decoded) == paper_account_cut_sha256(original)


def test_informational_delivery_ack_head_does_not_change_digest() -> None:
    original = example()
    acknowledged = replace(original, audit_sequence=13, audit_sha256="9" * 64)
    digest = paper_account_cut_sha256(original)
    assert paper_account_cut_sha256(acknowledged) == digest
    assert decode_paper_account_cut(asdict(acknowledged), expected_sha256=digest) == acknowledged


def test_old_envelope_with_new_valid_body_is_rejected_by_same_public_codec() -> None:
    old = example()
    source = old.financial_source
    assert source is not None
    new = replace(
        old, source_sequence=9, financial_revision=3, financial_sha256="4" * 64,
        financial_source=replace(
            source, sequence=9, event_id="5" * 64, audit_sequence=13,
            audit_sha256="6" * 64, payload_sha256="7" * 64,
        ),
    )
    old_digest, new_digest = paper_account_cut_sha256(old), paper_account_cut_sha256(new)
    assert old_digest != new_digest
    assert decode_paper_account_cut(asdict(new)) == new
    with pytest.raises(ValueError, match=r"^PAPER_ACCOUNT_CUT_ENVELOPE_BODY_HASH_MISMATCH$"):
        decode_paper_account_cut(asdict(new), expected_sha256=old_digest)
    assert decode_paper_account_cut(asdict(new), expected_sha256=new_digest) == new


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("source_sequence", True), ("source_sequence", -1),
        ("financial_revision", False), ("financial_revision", 0),
        ("financial_sha256", "A" * 64), ("financial_as_of_utc_ns", True),
        ("financial_as_of_utc_ns", -1), ("coverage_complete", 0),
        ("coverage_complete", "false"), ("audit_sequence", False),
        ("audit_sequence", -1), ("audit_sha256", "f" * 63),
        ("audit_database", "core.db"), ("venue_id", "UNKNOWN"),
        ("segment", "UNKNOWN"), ("venue_id", "KRAKEN"),
    ],
)
def test_cut_field_native_types_hashes_and_original_scope_pair_are_strict(
    name: str, value: object,
) -> None:
    payload: dict[str, object] = asdict(example())
    payload[name] = value
    with pytest.raises(ValueError):
        decode_paper_account_cut(payload)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("sequence", True), ("sequence", 0), ("audit_sequence", False),
        ("audit_sequence", 0), ("event_id", "not-a-hash"),
        ("audit_sha256", "Z" * 64), ("payload_sha256", None),
        ("revision", True), ("revision", 0), ("transition_sha256", False),
        ("kind", ""), ("kind", "bad\x00kind"),
    ],
)
def test_nested_source_fields_use_original_native_validators(name: str, value: object) -> None:
    payload: dict[str, object] = asdict(example())
    head = cast("dict[str, object]", payload["scope_head"])
    head[name] = value
    with pytest.raises(ValueError):
        decode_paper_account_cut(payload)


@pytest.mark.parametrize("nested", [False, True])
def test_closed_existing_shape_rejects_missing_or_extra_fields(nested: bool) -> None:
    original: dict[str, object] = asdict(example())
    extra = deepcopy(original)
    missing = deepcopy(original)
    extra_target = cast("dict[str, object]", extra["scope_head"]) if nested else extra
    missing_target = cast("dict[str, object]", missing["scope_head"]) if nested else missing
    extra_target["unused"] = None
    del missing_target["kind" if nested else "coverage_complete"]
    for payload in (extra, missing):
        with pytest.raises(ValueError, match=r"^PAPER_ACCOUNT_CUT_CLOSED_FIELDS_REQUIRED$"):
            decode_paper_account_cut(payload)


def test_original_json_reader_rejects_duplicate_fields_and_floating_native_integer() -> None:
    wire = canonical_bytes(asdict(example()))
    duplicate = b'{"source_sequence":8,' + wire[1:]
    floating = wire.replace(b'"source_sequence":8', b'"source_sequence":8.0', 1)
    for payload in (duplicate, floating):
        with pytest.raises(ValueError):
            decode_paper_account_cut(payload)


def test_nullable_unknown_fields_remain_unknown_without_invented_facts() -> None:
    original = example(False)
    decoded = decode_paper_account_cut(asdict(original))
    assert decoded == original
    assert decoded.scope_head is None and decoded.financial_source is None
    assert decoded.financial_revision is None and decoded.financial_sha256 is None
    assert decoded.financial_as_of_utc_ns is None
    assert not decoded.coverage_complete
