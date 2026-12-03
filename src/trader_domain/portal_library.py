"""Private own-words library publication and immutable metadata queries (L0).

The publisher consumes the nine approved JSON documents supplied by its caller.
It reads no files. Source prose, page strings and editorial decisions remain
metadata, never trading permissions. Complete detail JSON retains the original
integer-only JSON values; only method filesystem-origin fields are omitted.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from trader_domain.brain_ids import Sha256Hex
from trader_domain.brain_portal_view import DEFAULT_PRIVATE_PAGE_ROWS, MAX_PRIVATE_PAGE_ROWS
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.health_wire import MAX_FRAME_BYTES

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

LIBRARY_INPUT_BASENAMES: Final = (
    "canon.json",
    *(f"cards-batch-{index}.json" for index in range(1, 9)),
)
LibraryResource = Literal["cards", "methods"]
LibraryVerdict = Literal[
    "ADOPT", "ALREADY PLANNED", "STRATEGY-LAB CANDIDATE", "REJECT", "KNOWLEDGE ONLY"
]
_Text = Annotated[str, Field(min_length=1)]
_Positive = Annotated[int, Field(ge=1)]
_Limit = Annotated[int, Field(ge=1, le=MAX_PRIVATE_PAGE_ROWS)]


class LibraryRefusalCode(StrEnum):
    BAD_REQUEST = "BAD_REQUEST"
    CURSOR_CHANGED = "CURSOR_CHANGED"
    LIMIT = "LIMIT"


class LibraryPublicationError(ValueError):
    def __init__(self) -> None:
        super().__init__("LIBRARY_PUBLICATION_REFUSED")


class LibraryQueryError(ValueError):
    def __init__(self, code: LibraryRefusalCode) -> None:
        self.code = code
        super().__init__("LIBRARY_QUERY_REFUSED:" + code.value)


class _Closed(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)


class LibraryInputPin(_Closed):
    basename: _Text
    sha256: Sha256Hex
    size: Annotated[int, Field(ge=0)]

    @field_validator("basename")
    @classmethod
    def only_basename(cls, value: str) -> str:
        if value in (".", "..") or "/" in value or "\\" in value or ":" in value:
            raise ValueError("a library input reference is only a basename")
        return value


class LibrarySource(_Closed):
    document: _Text
    pages: _Text


class LibraryRuntimeCitations(_Closed):
    """No actual discussion/trial citation producer is currently published."""

    status: Literal["MISSING"] = "MISSING"
    discussion_ids: None = None
    trial_ids: None = None


class LibraryMove(_Closed):
    from_id: _Text = Field(alias="from")
    to: _Text
    reason: _Text


class LibraryCanonLinks(_Closed):
    batch: _Positive
    title: _Text
    batch_verdict: LibraryVerdict
    home: _Text | None
    also_cited_in: tuple[_Text, ...]
    moved_by: tuple[LibraryMove, ...]
    not_rule_reason: _Text | None = None

    @model_validator(mode="after")
    def missing_home_reason(self) -> Self:
        if self.home is None and self.not_rule_reason is None:
            raise ValueError("a card without a canonical home retains its original reason")
        return self


class LibraryCard(_Closed):
    id: _Text
    batch: _Positive
    source: LibrarySource
    kind: _Text
    title: _Text
    summary_en: _Text
    use: _Text
    verdict: LibraryVerdict
    evidence_quality: _Text
    warnings: tuple[str, ...]
    test_rule: str | None = None
    canon: LibraryCanonLinks
    canon_details_json: str
    runtime_citations: LibraryRuntimeCitations = LibraryRuntimeCitations()
    details_json: str

    @field_validator("details_json", "canon_details_json")
    @classmethod
    def detail_object(cls, value: str) -> str:
        _object(loads_strict(value.encode("utf-8")))
        return value


class LibraryMethodSource(_Closed):
    batch: _Positive
    id: _Text
    batch_verdict: _Text
    pages: _Text
    evidence: str | None
    role: str
    card: bool
    primary_home: bool
    item: bool | None = None
    note: str | None = None


class LibraryEvidence(_Closed):
    grade: _Text
    note: str


class LibraryMethod(_Closed):
    canonical_id: _Text
    name: _Text
    family: _Text
    subfamily: _Text
    kind: _Text
    side: _Text
    brain_card: _Text
    sources: tuple[LibraryMethodSource, ...]
    verdict: LibraryVerdict
    verdict_reason: str
    evidence_quality: LibraryEvidence
    runtime_citations: LibraryRuntimeCitations = LibraryRuntimeCitations()
    details_json: str

    @field_validator("details_json")
    @classmethod
    def detail_object(cls, value: str) -> str:
        _object(loads_strict(value.encode("utf-8")))
        return value


class LibraryAlias(_Closed):
    alias_id: _Text
    canonical_id: _Text


class LibraryPublication(_Closed):
    schema_version: Literal[1] = 1
    content_language: Literal["en"] = "en"
    inputs: tuple[LibraryInputPin, ...]
    cards: tuple[LibraryCard, ...]
    methods: tuple[LibraryMethod, ...]
    aliases: tuple[LibraryAlias, ...]

    @field_validator("schema_version", mode="before")
    @classmethod
    def integer_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("the publication schema version is an integer")
        return value

    @model_validator(mode="after")
    def original_links(self) -> Self:
        card_ids = {row.id for row in self.cards}
        method_ids = {row.canonical_id for row in self.methods}
        names = {row.basename for row in self.inputs}
        alias_ids = {row.alias_id for row in self.aliases}
        if (
            len(card_ids) != len(self.cards)
            or len(method_ids) != len(self.methods)
            or len(names) != len(self.inputs)
            or len(alias_ids) != len(self.aliases)
        ):
            raise ValueError("publication identifiers are unique within their family")
        if alias_ids & method_ids or any(
            row.canonical_id not in method_ids for row in self.aliases
        ):
            raise ValueError("original aliases refer to published canonical methods")
        for card in self.cards:
            if (
                card.batch != card.canon.batch
                or card.title != card.canon.title
                or card.verdict != card.canon.batch_verdict
                or (card.canon.home is not None and card.canon.home not in method_ids)
                or any(target not in method_ids for target in card.canon.also_cited_in)
            ):
                raise ValueError("canonical links retain actual published method references")
        _verify_card_sources(self.cards, self.methods)
        return self


class LibraryFilters(_Closed):
    id: str | None = None
    q: str = ""
    batch: _Positive | None = None
    kind: str | None = None
    verdict: LibraryVerdict | None = None
    evidence_quality: str | None = None
    document: str | None = None
    family: str | None = None
    subfamily: str | None = None


class LibraryCursor(_Closed):
    version: Sha256Hex
    resource: LibraryResource
    filters: LibraryFilters
    after_id: _Text


class LibraryQuery(_Closed):
    resource: LibraryResource
    version: Sha256Hex | None = None
    filters: LibraryFilters = LibraryFilters()
    cursor: LibraryCursor | None = None
    limit: _Limit = DEFAULT_PRIVATE_PAGE_ROWS


class LibraryPage(_Closed):
    projection: Literal["private-library/v1"] = "private-library/v1"
    version: Sha256Hex
    resource: LibraryResource
    filters: LibraryFilters
    content_language: Literal["en"] = "en"
    total: Annotated[int, Field(ge=0)]
    rows: tuple[LibraryCard, ...] | tuple[LibraryMethod, ...]
    next_cursor: LibraryCursor | None

    @model_validator(mode="after")
    def family_and_cursor(self) -> Self:
        expected = LibraryCard if self.resource == "cards" else LibraryMethod
        if any(not isinstance(row, expected) for row in self.rows):
            raise ValueError("a library page contains only its requested record family")
        if self.next_cursor is not None and (
            self.next_cursor.version != self.version
            or self.next_cursor.resource != self.resource
            or self.next_cursor.filters != self.filters
            or not self.rows
            or self.next_cursor.after_id != _row_id(self.rows[-1])
        ):
            raise ValueError("a continuation binds the actual page and last record")
        return self


@dataclass(frozen=True, slots=True)
class LibraryCatalogue:
    """Caller retains these immutable facts after the original anchored file read."""

    version: str
    publication: LibraryPublication

    def page(self, query: LibraryQuery) -> LibraryPage:
        if query.version is not None and query.version != self.version:
            raise LibraryQueryError(LibraryRefusalCode.CURSOR_CHANGED)
        cursor = query.cursor
        if cursor is not None and (
            cursor.version != self.version
            or cursor.resource != query.resource
            or cursor.filters != query.filters
        ):
            raise LibraryQueryError(LibraryRefusalCode.CURSOR_CHANGED)
        rows: tuple[LibraryCard, ...] | tuple[LibraryMethod, ...] = (
            self.publication.cards if query.resource == "cards" else self.publication.methods
        )
        _validate_filters(rows, query)
        selected = sorted((row for row in rows if _matches(row, query.filters)), key=_row_id)
        start = 0
        if cursor is not None:
            ids = [_row_id(row) for row in selected]
            if cursor.after_id not in ids:
                raise LibraryQueryError(LibraryRefusalCode.CURSOR_CHANGED)
            start = ids.index(cursor.after_id) + 1
        page_rows = selected[start : start + query.limit]
        next_cursor = (
            LibraryCursor(
                version=self.version,
                resource=query.resource,
                filters=query.filters,
                after_id=_row_id(page_rows[-1]),
            )
            if start + len(page_rows) < len(selected)
            else None
        )
        page = LibraryPage.model_validate(
            {
                "version": self.version,
                "resource": query.resource,
                "filters": query.filters,
                "total": len(selected),
                "rows": tuple(page_rows),
                "next_cursor": next_cursor,
            }
        )
        encode_library_page(page)
        return page


def encode_library_page(page: LibraryPage) -> bytes:
    """The complete HTTP-ready wrapper fits, or no record is returned."""
    data = canonical_bytes(page.model_dump(mode="json", by_alias=True))
    if len(data) > MAX_FRAME_BYTES:
        raise LibraryQueryError(LibraryRefusalCode.LIMIT)
    return data


def decode_library(data: bytes) -> LibraryCatalogue:
    try:
        loads_strict(data)
        publication = LibraryPublication.model_validate_json(data, strict=True)
    except (CanonicalJsonError, ValidationError, ValueError):
        raise LibraryPublicationError from None
    return LibraryCatalogue(hashlib.sha256(data).hexdigest(), publication)


def publish_library(inputs: Mapping[str, bytes]) -> bytes:
    """Derive one product asset; no original books or editor/root metadata enter it."""
    try:
        if set(inputs) != set(LIBRARY_INPUT_BASENAMES):
            raise LibraryPublicationError
        canon = _object(loads_strict(inputs["canon.json"]))
        links = _object(canon["card_map"])
        cards: list[dict[str, object]] = []
        for batch in range(1, len(LIBRARY_INPUT_BASENAMES)):
            for value in _array(loads_strict(inputs[f"cards-batch-{batch}.json"])):
                original = _object(value)
                card_id = original["id"]
                if not isinstance(card_id, str):
                    raise LibraryPublicationError
                cards.append(
                    {
                        **original,
                        "batch": batch,
                        "canon": links[card_id],
                        "canon_details_json": canonical_bytes(links[card_id]).decode("ascii"),
                        "details_json": canonical_bytes(original).decode("ascii"),
                    }
                )
        if {row["id"] for row in cards} != links.keys():
            raise LibraryPublicationError
        methods: list[dict[str, object]] = []
        fields = (
            "canonical_id",
            "name",
            "family",
            "subfamily",
            "kind",
            "side",
            "brain_card",
            "sources",
            "verdict",
            "verdict_reason",
            "evidence_quality",
        )
        for value in _array(canon["rules"]):
            original = _method_detail(_object(value))
            methods.append(
                {
                    **{name: original[name] for name in fields},
                    "details_json": canonical_bytes(original).decode("ascii"),
                }
            )
        document = {
            "schema_version": 1,
            "content_language": "en",
            "inputs": [
                {
                    "basename": name,
                    "sha256": hashlib.sha256(inputs[name]).hexdigest(),
                    "size": len(inputs[name]),
                }
                for name in LIBRARY_INPUT_BASENAMES
            ],
            "cards": sorted(cards, key=lambda row: str(row["id"])),
            "methods": sorted(methods, key=lambda row: str(row["canonical_id"])),
            "aliases": [
                {"alias_id": alias, "canonical_id": target}
                for alias, target in sorted(_object(canon["aliases"]).items())
            ],
        }
        publication = LibraryPublication.model_validate_json(canonical_bytes(document), strict=True)
        return canonical_bytes(publication.model_dump(mode="json", by_alias=True))
    except (CanonicalJsonError, ValidationError, KeyError, TypeError, ValueError):
        raise LibraryPublicationError from None


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise LibraryPublicationError
    return dict(value)


def _array(value: object) -> list[object]:
    if not isinstance(value, list):
        raise LibraryPublicationError
    return list(value)


def _verify_card_sources(
    cards: tuple[LibraryCard, ...], methods: tuple[LibraryMethod, ...]
) -> None:
    by_card = {(row.batch, row.id): row for row in cards}
    references: dict[tuple[int, str], dict[str, bool]] = {}
    for method in methods:
        for source in method.sources:
            if source.card:
                key = (source.batch, source.id)
                if key not in by_card:
                    raise ValueError("a card citation resolves in its original batch")
                targets = references.setdefault(key, {})
                if method.canonical_id in targets:
                    raise ValueError("a method cites a source card once")
                targets[method.canonical_id] = source.primary_home
    for key, card in by_card.items():
        expected = dict.fromkeys(card.canon.also_cited_in, False)
        if card.canon.home is not None:
            expected[card.canon.home] = True
        if references.get(key, {}) != expected:
            raise ValueError("card homes and citations retain the actual method-source mapping")


def _method_detail(original: dict[str, object]) -> dict[str, object]:
    detail = {name: value for name, value in original.items() if name != "origin"}
    if "absorbed" in detail:
        detail["absorbed"] = [_method_detail(_object(row)) for row in _array(detail["absorbed"])]
    return detail


def _row_id(row: LibraryCard | LibraryMethod) -> str:
    return row.id if isinstance(row, LibraryCard) else row.canonical_id


def _values(row: LibraryCard | LibraryMethod) -> dict[str, str | int | None]:
    if isinstance(row, LibraryCard):
        return {
            "id": row.id,
            "batch": row.batch,
            "kind": row.kind,
            "verdict": row.verdict,
            "evidence_quality": row.evidence_quality,
            "document": row.source.document,
            "family": None,
            "subfamily": None,
        }
    return {
        "id": row.canonical_id,
        "batch": None,
        "kind": row.kind,
        "verdict": row.verdict,
        "evidence_quality": row.evidence_quality.grade,
        "document": None,
        "family": row.family,
        "subfamily": row.subfamily,
    }


def _validate_filters(
    rows: tuple[LibraryCard, ...] | tuple[LibraryMethod, ...], query: LibraryQuery
) -> None:
    unavailable = ("family", "subfamily") if query.resource == "cards" else ("batch", "document")
    fields = query.filters.model_dump()
    if any(fields[name] is not None for name in unavailable):
        raise LibraryQueryError(LibraryRefusalCode.BAD_REQUEST)
    for name, value in fields.items():
        if name not in ("id", "q") and value is not None:
            choices = {_values(row)[name] for row in rows}
            if value not in choices:
                raise LibraryQueryError(LibraryRefusalCode.BAD_REQUEST)


def _matches(row: LibraryCard | LibraryMethod, filters: LibraryFilters) -> bool:
    values = _values(row)
    if any(
        value is not None and values[name] != value
        for name, value in filters.model_dump(exclude={"q"}).items()
    ):
        return False
    # Search the complete retained metadata, without altering displayed English prose.
    return not filters.q or any(
        filters.q.casefold() in text.casefold()
        for text in _detail_text(loads_strict(row.details_json.encode("utf-8")))
    )


def _detail_text(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from _detail_text(child)
    elif isinstance(value, list):
        for child in value:
            yield from _detail_text(child)
