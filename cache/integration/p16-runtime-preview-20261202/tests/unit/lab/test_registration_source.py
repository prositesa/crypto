"""Generic original-document integrity, without a strategy or retune grammar."""

import hashlib

import pytest
from pydantic import ValidationError

from trader_domain.lab_spec import MAX_REGISTRATION_SOURCE_BYTES, RegistrationSource


def original_source(document: str) -> RegistrationSource:
    return RegistrationSource(
        kind="UNRELATED_RESEARCH_NOTE",
        ref="original-note",
        document_json=document,
        sha256=hashlib.sha256(document.encode("utf-8")).hexdigest(),
    )


@pytest.mark.parametrize(
    "document",
    [
        '{"arbitrary":{"not_a_strategy":[true,null,"opaque original text"]}}',
        '[1,{"other":false}]',
        '"a scalar original document"',
        "42",
    ],
)
def test_generic_canonical_documents_round_trip_without_a_product_grammar(document: str) -> None:
    source = original_source(document)
    restored = RegistrationSource.from_bytes(source.canonical_bytes())
    assert restored.document_json == document
    assert restored.kind == "UNRELATED_RESEARCH_NOTE"
    assert restored.ref == "original-note"
    assert restored.sha256 == hashlib.sha256(document.encode("utf-8")).hexdigest()
    assert restored == source


@pytest.mark.parametrize(
    "document",
    [
        '{"x": 1}',
        '{"z":0,"a":1}',
        '{"x":0,"x":1}',
        '{"x":1.0}',
        '{"x":01}',
        '{"x":true}\n',
        "\ufeff{}",
        "not JSON",
    ],
)
def test_rehashing_invalid_or_noncanonical_document_bytes_does_not_make_them_valid(
    document: str,
) -> None:
    with pytest.raises(ValidationError):
        original_source(document)


def test_changed_document_with_the_original_reference_is_rejected() -> None:
    source = original_source('{"original":true}')
    with pytest.raises(ValueError, match="content reference does not match"):
        RegistrationSource.model_validate(
            source.model_dump() | {"document_json": '{"original":false}'}
        )


def test_the_allocation_bound_accepts_its_exact_canonical_edge_and_refuses_the_next_byte() -> None:
    exact = '"' + "x" * (MAX_REGISTRATION_SOURCE_BYTES - 2) + '"'
    source = original_source(exact)
    assert len(source.document_json.encode("utf-8")) == MAX_REGISTRATION_SOURCE_BYTES
    with pytest.raises(ValidationError):
        original_source(exact[:-1] + 'x"')


def test_the_bound_counts_utf8_bytes_before_non_ascii_canonicalization() -> None:
    # Character count fits, but UTF-8 byte count exceeds the independent allocation.
    document = '"' + "\u0639" * (MAX_REGISTRATION_SOURCE_BYTES // 2) + '"'
    assert len(document) <= MAX_REGISTRATION_SOURCE_BYTES
    assert len(document.encode("utf-8")) > MAX_REGISTRATION_SOURCE_BYTES
    with pytest.raises(ValueError, match="byte allocation"):
        original_source(document)
