"""Private library metadata preservation and real selection/budget boundaries."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.portal_library import (
    LIBRARY_INPUT_BASENAMES,
    LibraryCard,
    LibraryCatalogue,
    LibraryCursor,
    LibraryFilters,
    LibraryPage,
    LibraryPublicationError,
    LibraryQuery,
    LibraryQueryError,
    LibraryRefusalCode,
    decode_library,
    encode_library_page,
    publish_library,
)

if TYPE_CHECKING:
    from collections.abc import Mapping


def _card(
    card_id: str, title: str, *, summary: str = "Original Ω prose, 0.15 R."
) -> dict[str, object]:
    return {
        "id": card_id,
        "source": {"document": "Original document", "pages": "pp.2, 4-6 (appendix)"},
        "kind": "principle",
        "title": title,
        "summary_en": summary,
        "use": "knowledge",
        "verdict": "KNOWLEDGE ONLY",
        "evidence_quality": "weak",
        "warnings": ["Original warning.", "No independent trading claim."],
    }


def _link(title: str, home: str | None) -> dict[str, object]:
    result: dict[str, object] = {
        "batch": 1,
        "title": title,
        "batch_verdict": "KNOWLEDGE ONLY",
        "home": home,
        "also_cited_in": [],
        "moved_by": [],
    }
    if home is None:
        result["not_rule_reason"] = "Bibliographic observation, not a method."
    return result


def _method(method_id: str, card_id: str) -> dict[str, object]:
    return {
        "canonical_id": method_id,
        "name": "Original method " + method_id,
        "family": "original-family",
        "subfamily": "original-subfamily",
        "kind": "knowledge",
        "side": "both",
        "brain_card": "Complete original own-words method summary.",
        "sources": [
            {
                "batch": 1,
                "id": card_id,
                "batch_verdict": "KNOWLEDGE ONLY",
                "pages": "BATCH-1.md §2; pp.2, 4-6",
                "evidence": None,
                "role": "original",
                "card": True,
                "primary_home": True,
                "item": False,
            },
            {
                "batch": 1,
                "id": "protocol-reference",
                "batch_verdict": "ADOPT (protocol)",
                "pages": "p.9",
                "evidence": None,
                "role": "protocol",
                "card": False,
                "primary_home": False,
            },
        ],
        "verdict": "KNOWLEDGE ONLY",
        "verdict_reason": "Source lesson only.",
        "evidence_quality": {"grade": "weak", "note": "Original qualification."},
        "definition": {"live_path": "Original behavior prose; no permission.", "units": "0.15 R"},
        "lab": None,
        "arm_count": 2**80 + 17,
        "origin": "merge/original.json",
        "absorbed": [{"canonical_id": "OLD-1", "origin": "merge/old.json", "note": None}],
    }


def _inputs(
    *,
    summaries: tuple[str, str] | None = None,
) -> dict[str, bytes]:
    cards = [_card("card-a", "Alpha"), _card("card-b", "Beta"), _card("card-c", "Gamma")]
    cards[1]["test_rule"] = "Original optional test rule."
    if summaries is not None:
        cards[0]["summary_en"], cards[1]["summary_en"] = summaries
    canon = {
        "meta": {"scratch": "C:/not-product/editor"},
        "rules": [_method("M-A", "card-a"), _method("M-B", "card-b")],
        "aliases": {"OLD-M-A": "M-A"},
        "card_map": {
            "card-a": _link("Alpha", "M-A"),
            "card-b": _link("Beta", "M-B"),
            "card-c": _link("Gamma", None),
        },
    }
    inputs = {name: canonical_bytes([]) for name in LIBRARY_INPUT_BASENAMES}
    inputs["canon.json"] = canonical_bytes(canon)
    inputs["cards-batch-1.json"] = canonical_bytes(cards)
    return inputs


def _catalogue(inputs: Mapping[str, bytes] | None = None) -> LibraryCatalogue:
    return decode_library(publish_library(_inputs() if inputs is None else inputs))


def _code(error: pytest.ExceptionInfo[LibraryQueryError], expected: LibraryRefusalCode) -> None:
    assert error.value.code is expected


def _cards(page: LibraryPage) -> tuple[LibraryCard, ...]:
    assert page.resource == "cards"
    rows: list[LibraryCard] = []
    for row in page.rows:
        assert isinstance(row, LibraryCard)
        rows.append(row)
    return tuple(rows)


def _ids(page: LibraryPage) -> list[str]:
    return [row.id if isinstance(row, LibraryCard) else row.canonical_id for row in page.rows]


def test_publication_keeps_original_full_details_and_omits_only_editor_paths() -> None:
    inputs = _inputs()
    raw = publish_library(inputs)
    catalogue = decode_library(raw)
    assert catalogue.version == hashlib.sha256(raw).hexdigest()
    assert [(pin.basename, pin.sha256, pin.size) for pin in catalogue.publication.inputs] == [
        (name, hashlib.sha256(inputs[name]).hexdigest(), len(inputs[name]))
        for name in LIBRARY_INPUT_BASENAMES
    ]
    original_cards = loads_strict(inputs["cards-batch-1.json"])
    assert [
        loads_strict(card.details_json.encode()) for card in catalogue.publication.cards
    ] == original_cards
    first, second, third = catalogue.publication.cards
    assert first.summary_en == "Original Ω prose, 0.15 R."
    assert first.source.pages == "pp.2, 4-6 (appendix)"
    assert first.warnings == ("Original warning.", "No independent trading claim.")
    assert first.test_rule is None
    assert second.test_rule == "Original optional test rule."
    assert third.canon.home is None
    assert third.canon.not_rule_reason == "Bibliographic observation, not a method."
    assert first.runtime_citations.discussion_ids is None
    assert first.runtime_citations.trial_ids is None
    assert first.runtime_citations.status == "MISSING"
    assert loads_strict(first.canon_details_json.encode()) == _link("Alpha", "M-A")
    method = catalogue.publication.methods[0]
    expected = _method("M-A", "card-a")
    del expected["origin"]
    expected["absorbed"] = [{"canonical_id": "OLD-1", "note": None}]
    assert loads_strict(method.details_json.encode()) == expected
    assert method.sources[0].evidence is None
    assert method.sources[0].card is True
    assert method.sources[0].item is False
    assert method.sources[1].batch_verdict == "ADOPT (protocol)"
    assert catalogue.publication.aliases[0].alias_id == "OLD-M-A"
    assert catalogue.publication.aliases[0].canonical_id == "M-A"
    assert b"not-product" not in raw
    assert b"merge/" not in raw


def test_original_integer_only_json_contract_is_not_widened() -> None:
    with pytest.raises(CanonicalJsonError):
        canonical_bytes({"value": 0.15})
    inputs = _inputs()
    inputs["cards-batch-8.json"] = b'[{"fraction":0.15}]'
    with pytest.raises(LibraryPublicationError):
        publish_library(inputs)


def test_known_empty_and_original_unicode_search() -> None:
    catalogue = _catalogue()
    empty = catalogue.page(
        LibraryQuery(resource="cards", filters=LibraryFilters(q="no such phrase"))
    )
    assert empty.rows == ()
    assert empty.total == 0
    assert empty.next_cursor is None
    found = catalogue.page(LibraryQuery(resource="cards", filters=LibraryFilters(q="ω PROSE")))
    assert found.total == 3
    assert _ids(found) == ["card-a", "card-b", "card-c"]


def test_static_canonical_home_and_also_cited_links_are_preserved() -> None:
    inputs = _inputs()
    canon = loads_strict(inputs["canon.json"])
    assert isinstance(canon, dict)
    mappings = canon["card_map"]
    assert isinstance(mappings, dict)
    first = mappings["card-a"]
    assert isinstance(first, dict)
    first["also_cited_in"] = ["M-B"]
    first["moved_by"] = [{"from": "OLD-A", "to": "M-A", "reason": "Original move note."}]
    methods = canon["rules"]
    assert isinstance(methods, list)
    second_method = methods[1]
    assert isinstance(second_method, dict)
    sources = second_method["sources"]
    assert isinstance(sources, list)
    added_source = dict(sources[0])
    added_source.update({"id": "card-a", "primary_home": False})
    sources.append(added_source)
    inputs["canon.json"] = canonical_bytes(canon)
    catalogue = _catalogue(inputs)
    links = catalogue.publication.cards[0].canon
    assert links.home == "M-A"
    assert links.also_cited_in == ("M-B",)
    assert links.moved_by[0].from_id == "OLD-A"
    assert links.moved_by[0].to == "M-A"
    assert links.moved_by[0].reason == "Original move note."
    first["home"] = "MISSING-METHOD"
    inputs["canon.json"] = canonical_bytes(canon)
    with pytest.raises(LibraryPublicationError):
        publish_library(inputs)


def test_page_cursor_binds_version_resource_filters_and_actual_last_id() -> None:
    catalogue = _catalogue()
    first = catalogue.page(LibraryQuery(resource="cards", limit=1))
    assert _ids(first) == ["card-a"]
    assert first.next_cursor is not None
    second = catalogue.page(LibraryQuery(resource="cards", cursor=first.next_cursor, limit=2))
    assert _ids(second) == ["card-b", "card-c"]
    assert second.next_cursor is None
    bad_queries = (
        LibraryQuery(resource="cards", version="f" * 64),
        LibraryQuery(resource="methods", cursor=first.next_cursor),
        LibraryQuery(resource="cards", cursor=first.next_cursor, filters=LibraryFilters(q="Alpha")),
        LibraryQuery(
            resource="cards",
            cursor=LibraryCursor(
                version=catalogue.version,
                resource="cards",
                filters=LibraryFilters(),
                after_id="absent",
            ),
        ),
    )
    for query in bad_queries:
        with pytest.raises(LibraryQueryError) as error:
            catalogue.page(query)
        _code(error, LibraryRefusalCode.CURSOR_CHANGED)


@pytest.mark.parametrize(
    "filters",
    [
        LibraryFilters(kind="unknown"),
        LibraryFilters(document="unpublished document"),
        LibraryFilters(family="method-only"),
        LibraryFilters(batch=2),
    ],
)
def test_unknown_or_wrong_resource_facets_refuse(filters: LibraryFilters) -> None:
    with pytest.raises(LibraryQueryError) as error:
        _catalogue().page(LibraryQuery(resource="cards", filters=filters))
    _code(error, LibraryRefusalCode.BAD_REQUEST)


def test_native_original_filters_and_exact_unknown_id() -> None:
    catalogue = _catalogue()
    cards = catalogue.page(
        LibraryQuery(
            resource="cards",
            filters=LibraryFilters(
                id="card-b",
                batch=1,
                kind="principle",
                verdict="KNOWLEDGE ONLY",
                evidence_quality="weak",
                document="Original document",
            ),
        )
    )
    assert _ids(cards) == ["card-b"]
    methods = catalogue.page(
        LibraryQuery(
            resource="methods",
            filters=LibraryFilters(
                family="original-family",
                subfamily="original-subfamily",
                id="M-B",
            ),
        )
    )
    assert _ids(methods) == ["M-B"]
    assert (
        catalogue.page(LibraryQuery(resource="cards", filters=LibraryFilters(id="unknown"))).rows
        == ()
    )


def test_page_limit_can_reduce_after_full_wrapper_limit_without_losing_facts() -> None:
    summary = "s" * 70_000
    catalogue = _catalogue(_inputs(summaries=(summary, summary)))
    with pytest.raises(LibraryQueryError) as error:
        catalogue.page(LibraryQuery(resource="cards", limit=2))
    _code(error, LibraryRefusalCode.LIMIT)
    first = catalogue.page(LibraryQuery(resource="cards", limit=1))
    assert _cards(first)[0].summary_en == summary
    body = encode_library_page(first)
    assert len(body) <= MAX_FRAME_BYTES
    assert b'"projection":"private-library/v1"' in body
    assert first.next_cursor is not None
    second = catalogue.page(LibraryQuery(resource="cards", cursor=first.next_cursor, limit=1))
    assert _cards(second)[0].id == "card-b"
    assert _cards(second)[0].summary_en == summary


def test_single_oversized_record_is_explicit_limit_without_truncation() -> None:
    catalogue = _catalogue(_inputs(summaries=("z" * MAX_FRAME_BYTES, "normal")))
    with pytest.raises(LibraryQueryError) as error:
        catalogue.page(LibraryQuery(resource="cards", limit=1))
    _code(error, LibraryRefusalCode.LIMIT)


@pytest.mark.parametrize(
    "fields",
    [
        {"resource": "cards", "limit": True},
        {"resource": "cards", "limit": 0},
        {"resource": "cards", "limit": 129},
        {"resource": "unpublished"},
        {"resource": "cards", "extra": "unknown"},
    ],
)
def test_closed_queries_refuse_malformed_types_and_bounds(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        LibraryQuery.model_validate(fields)


def test_publication_decoder_rejects_untrusted_extra_fields_and_duplicate_keys() -> None:
    raw = publish_library(_inputs())
    document = loads_strict(raw)
    assert isinstance(document, dict)
    document["unknown"] = "unpublished"
    with pytest.raises(LibraryPublicationError):
        decode_library(canonical_bytes(document))
    with pytest.raises(LibraryPublicationError):
        decode_library(b'{"schema_version":1,"schema_version":1}')
