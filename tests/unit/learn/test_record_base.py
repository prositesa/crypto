"""The strict record base LE1/LE2 build on: exact canonical bytes and fail-closed shapes."""

import hashlib
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from trader_domain.canonical_json import CanonicalJsonError
from trader_domain.lab_vocab import (
    INT64_MAX,
    MAX_DECIMAL_TEXT_CHARS,
    MAX_REF_CHARS,
    LabModel,
    Nanoseconds,
    RawDecimal,
    RecordDecimal,
    Ref,
)

D = Decimal


class _Probe(LabModel):
    ref: Ref
    at_ns: Nanoseconds
    raw: RawDecimal
    derived: RecordDecimal


def probe(**changes: object) -> _Probe:
    values: dict[str, object] = {"ref": "r", "at_ns": 0, "raw": D("1.5"), "derived": D("-0.25")}
    values.update(changes)
    return _Probe.model_validate(values)


def test_canonical_bytes_are_sorted_ascii_exact_text_and_the_digest_hashes_them() -> None:
    item = probe()
    # Hand-written canonical form: sorted keys, no spaces, Decimal as its exact text.
    expected = b'{"at_ns":0,"derived":"-0.25","raw":"1.5","ref":"r"}'
    assert item.canonical_bytes() == expected
    assert item.digest() == hashlib.sha256(expected).hexdigest()
    assert _Probe.from_bytes(expected) == item


@pytest.mark.parametrize(
    "data",
    [
        b'{"at_ns":0,"at_ns":1,"derived":"0","raw":"1","ref":"r"}',
        b'{"at_ns":0.5,"derived":"0","raw":"1","ref":"r"}',
        b'{"at_ns":NaN,"derived":"0","raw":"1","ref":"r"}',
    ],
)
def test_wire_reader_rejects_duplicate_keys_and_fractional_numbers_first(data: bytes) -> None:
    with pytest.raises(CanonicalJsonError):
        _Probe.from_bytes(data)


@pytest.mark.parametrize(
    "changes",
    [
        {"ref": ""},
        {"ref": "x" * (MAX_REF_CHARS + 1)},
        {"at_ns": -1},
        {"at_ns": INT64_MAX + 1},
        {"at_ns": True},
        {"at_ns": D(1)},
        {"raw": 1.5},
        {"raw": True},
        {"raw": 1},
        {"raw": D("NaN")},
        {"raw": D("1e31")},
        {"derived": 0.25},
        {"derived": D("Infinity")},
        {"extra": "field"},
    ],
)
def test_strict_fields_refuse_coercion_unbounded_and_unknown_values(
    changes: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        probe(**changes)


def test_bounds_are_inclusive_at_their_edges() -> None:
    assert probe(ref="x" * MAX_REF_CHARS, at_ns=INT64_MAX).at_ns == INT64_MAX
    assert probe(raw=D("1e30")).raw == D("1e30")


def test_derived_decimal_text_is_bounded_by_its_allocation_not_by_exchange_ranges() -> None:
    # 4096 characters: "-0." plus 4093 digits is exactly at the bound; one digit more is not.
    at_bound = D("-0." + "0" * 4092 + "1")
    assert probe(derived=at_bound).derived == at_bound
    with pytest.raises(ValidationError, match="allocation"):
        probe(derived=D("-0." + "0" * 4093 + "1"))
    # A long exact fraction (recurring ratio display) is bounded the same way: "0." + digits.
    long_digits = D("0." + "1" * (MAX_DECIMAL_TEXT_CHARS - 2))
    assert probe(derived=long_digits).derived == long_digits
    with pytest.raises(ValidationError, match="allocation"):
        probe(derived=D("0." + "1" * (MAX_DECIMAL_TEXT_CHARS - 1)))
    assert probe(derived=D("0E-9999")).derived == 0


def test_models_are_frozen_and_a_native_tamper_is_revalidated_not_serialised() -> None:
    item = probe()
    field_name = "at_ns"
    with pytest.raises(ValidationError):
        setattr(item, field_name, 4)
    broken = item.model_copy(update={"raw": 1.5})
    with pytest.raises(ValidationError):
        broken.canonical_bytes()
    with pytest.raises(ValidationError):
        _Probe.model_validate(broken)


def test_record_wire_allocation_bounds_are_explicit() -> None:
    assert MAX_REF_CHARS == 160
    assert INT64_MAX == 9_223_372_036_854_775_807
