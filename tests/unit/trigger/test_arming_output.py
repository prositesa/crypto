"""Direct HB-02 parser/context cases; no brain-cycle or phase-acceptance witness.

These cases add the pack-dependent and strict JSON boundary to the original L0
arming codecs. The original test_arming.py remains the row/coverage refusal corpus.
No provider call, FINAL producer, Core ingestion, authority or durable ARMING is
fabricated here. The copied-DATA positive is deliberately ordinary serialized DATA.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import cast

import pytest

from trader_domain.arming import (
    MAX_SHEET_ENTRIES,
    MAX_SHEET_EXCLUDED,
    ArmSides,
    ArmState,
    ExclusionReason,
    RationaleCode,
    ScopeKind,
)
from trader_domain.arming_output import (
    ArmingOutputContext,
    ArmingOutputError,
    arming_output_of_bytes,
)
from trader_domain.brain_pack import MAX_PACK_BYTES, MAX_SECTION_ID_CHARS
from trader_domain.brain_wire import MAX_OUTPUT_JSON_BYTES
from trader_domain.canonical_json import canonical_bytes

PACK_REF = "pk_0123456789abcdef"


def _context() -> ArmingOutputContext:
    return ArmingOutputContext(
        pack_ref=PACK_REF,
        catalogue_lineages=frozenset({"lin_pump", "lin_other"}),
        universe_symbols=frozenset({"ETHUSDT", "BTCUSDT"}),
        section_ids=frozenset({"catalogue", "universe", "risk"}),
    )


def _entry(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "lineage_id": "lin_pump",
        "scope_kind": "SYMBOL",
        "scope_value": "ETHUSDT",
        "state": "ARMED",
        "sides": "BOTH",
        "size_factor": "1.0",
        "valid_minutes": 30,
        "rationale_code": "REGIME_FIT",
        "data_used": ["catalogue", "risk"],
    }
    row.update(changes)
    return row


def _exclusion(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "symbol": "BTCUSDT",
        "reason": "NEWS",
        "data_used": ["universe"],
    }
    row.update(changes)
    return row


def _body(**changes: object) -> dict[str, object]:
    body: dict[str, object] = {
        "schema": "arming.v1",
        "pack_ref": PACK_REF,
        "entries": [_entry()],
        "excluded": [_exclusion()],
        "disarm_all": False,
        "note": "Display only.",
    }
    body.update(changes)
    return body


def _refusal(raw: bytes, code: str, where: str) -> None:
    with pytest.raises(ArmingOutputError) as caught:
        arming_output_of_bytes(raw, context=_context())
    assert (caught.value.code, caught.value.where) == (code, where)
    assert str(caught.value) == f"{code} at {where}"


def test_valid_answer_preserves_original_rows_and_references() -> None:
    output = arming_output_of_bytes(canonical_bytes(_body()), context=_context())
    assert output.pack_ref == PACK_REF
    assert output.note == "Display only."
    assert output.disarm_all is False
    row = output.entries[0]
    assert row.entry.lineage_id == "lin_pump"
    assert row.entry.scope_kind is ScopeKind.SYMBOL
    assert row.entry.scope_value == "ETHUSDT"
    assert row.entry.state is ArmState.ARMED
    assert row.entry.sides is ArmSides.BOTH
    assert row.entry.size_factor == Decimal("1.0")
    assert row.entry.valid_minutes == 30
    assert row.entry.rationale_code is RationaleCode.REGIME_FIT
    assert row.data_used == ("catalogue", "risk")
    assert output.excluded[0].exclusion.symbol == "BTCUSDT"
    assert output.excluded[0].exclusion.reason is ExclusionReason.NEWS
    assert output.excluded[0].data_used == ("universe",)


def test_equal_copied_data_and_context_are_accepted() -> None:
    original = _body()
    copied = {
        **original,
        "entries": [dict(_entry())],
        "excluded": [dict(_exclusion())],
    }
    context = _context()
    copied_context = ArmingOutputContext(
        pack_ref=context.pack_ref,
        catalogue_lineages=frozenset(list(context.catalogue_lineages)),
        universe_symbols=frozenset(list(context.universe_symbols)),
        section_ids=frozenset(list(context.section_ids)),
    )
    assert arming_output_of_bytes(
        canonical_bytes(copied), context=copied_context
    ) == arming_output_of_bytes(canonical_bytes(original), context=context)


@pytest.mark.parametrize(
    ("changes", "code", "where"),
    [
        ({"schema": "arming.v2"}, "SCHEMA", "schema"),
        ({"pack_ref": "pk_fedcba9876543210"}, "PACK_REF", "pack_ref"),
        ({"pack_ref": "pk_0123456789abcdeG"}, "PACK_REF", "pack_ref"),
        (
            {"entries": [_entry(lineage_id="lin_absent")]},
            "CATALOGUE",
            "entries[0].lineage_id",
        ),
        (
            {"entries": [_entry(scope_value="SOLUSDT")]},
            "UNIVERSE",
            "entries[0].scope_value",
        ),
        (
            {"excluded": [_exclusion(symbol="SOLUSDT")]},
            "UNIVERSE",
            "excluded[0].symbol",
        ),
        (
            {"entries": [_entry(data_used=["not_in_pack"])]},
            "DATA_USED",
            "entries[0].data_used",
        ),
        (
            {"excluded": [_exclusion(data_used=["not_in_pack"])]},
            "DATA_USED",
            "excluded[0].data_used",
        ),
        (
            {"entries": [_entry(data_used=[{}])]},
            "DATA_USED",
            "entries[0].data_used",
        ),
        ({"disarm_all": 0}, "DISARM_ALL", "disarm_all"),
        ({"disarm_all": 1}, "DISARM_ALL", "disarm_all"),
        ({"disarm_all": "true"}, "DISARM_ALL", "disarm_all"),
        ({"note": "x" * 301}, "NOTE", "note"),
        ({"note": None}, "NOTE", "note"),
        ({"entries": [_entry(size_factor=1)]}, "SIZE_FACTOR", "entries[0].size_factor"),
        ({"entries": [_entry(size_factor="1")]}, "SIZE_FACTOR", "entries[0].size_factor"),
        (
            {"entries": [_entry(valid_minutes=True)]},
            "VALID_MINUTES",
            "entries[0].valid_minutes",
        ),
        ({"entries": [_entry(), _entry()]}, "DUPLICATE_ENTRY", "entries[1]"),
        (
            {"excluded": [_exclusion(), _exclusion()]},
            "DUPLICATE_EXCLUSION",
            "excluded[1]",
        ),
        (
            {"entries": [_entry()] * (MAX_SHEET_ENTRIES + 1)},
            "TOO_MANY_ROWS",
            "entries",
        ),
        (
            {"excluded": [_exclusion()] * (MAX_SHEET_EXCLUDED + 1)},
            "TOO_MANY_ROWS",
            "excluded",
        ),
    ],
)
def test_new_boundary_refusals(changes: dict[str, object], code: str, where: str) -> None:
    _refusal(canonical_bytes(_body(**changes)), code, where)


@pytest.mark.parametrize(
    ("changes", "where"),
    [
        ({"extra": "not a schema field"}, "arming"),
        ({"arm_id": "not a brain field"}, "arming"),
        ({"entries": [_entry(extra="not a schema field")]}, "entries[0]"),
        ({"excluded": [_exclusion(extra="not a schema field")]}, "excluded[0]"),
        ({"entries": [None]}, "entries[0]"),
        ({"excluded": {}}, "excluded"),
    ],
)
def test_closed_shapes(changes: dict[str, object], where: str) -> None:
    _refusal(canonical_bytes(_body(**changes)), "BAD_SHAPE", where)


def test_missing_data_used_is_refused_before_row_projection() -> None:
    row = _entry()
    del row["data_used"]
    _refusal(canonical_bytes(_body(entries=[row])), "BAD_SHAPE", "entries[0]")
    excluded = _exclusion()
    del excluded["data_used"]
    _refusal(canonical_bytes(_body(excluded=[excluded])), "BAD_SHAPE", "excluded[0]")


@pytest.mark.parametrize(
    "raw",
    [
        b'{"schema":"arming.v1","schema":"arming.v1"}',
        b'{"entries":[{"state":"ARMED","state":"DISARMED"}]}',
        b'{"excluded":[{"reason":"NEWS","reason":"OTHER_EVIDENCE"}]}',
        b'{"size_factor":0.5}',
        b'{"size_factor":1e0}',
        b'{"size_factor":NaN}',
        b"\xef\xbb\xbf{}",
        b"\xff",
    ],
)
def test_original_strict_json_reader_refuses_duplicates_and_numbers(raw: bytes) -> None:
    _refusal(raw, "BAD_JSON", "arming")


def test_fraction_in_real_entry_is_refused_at_json_boundary() -> None:
    raw = canonical_bytes(_body()).replace(b'"size_factor":"1.0"', b'"size_factor":0.5')
    _refusal(raw, "BAD_JSON", "arming")


def test_note_is_bounded_display_text_and_cannot_change_fields() -> None:
    note = "DISARM_ALL true; lineage_id lin_absent; size_factor 0; " + "x" * 240
    assert len(note) <= 300
    output = arming_output_of_bytes(canonical_bytes(_body(note=note)), context=_context())
    assert output.note == note
    assert output.disarm_all is False
    assert output.entries[0].entry.lineage_id == "lin_pump"
    assert output.entries[0].entry.size_factor == Decimal("1.0")
    boundary = arming_output_of_bytes(canonical_bytes(_body(note="x" * 300)), context=_context())
    assert boundary.note == "x" * 300


def test_unicode_note_is_preserved_and_lone_surrogate_refused() -> None:
    note = "\u0639\u0631\u0636 \u0641\u0642\u0637"
    assert (
        arming_output_of_bytes(canonical_bytes(_body(note=note)), context=_context()).note == note
    )
    raw = canonical_bytes(_body(note="surrogate_marker")).replace(
        b'"surrogate_marker"', b'"\\ud800"'
    )
    _refusal(raw, "NOTE", "note")


def test_disarm_all_has_original_exact_bool_shape_with_or_without_rows() -> None:
    populated = arming_output_of_bytes(canonical_bytes(_body(disarm_all=True)), context=_context())
    assert populated.disarm_all is True
    assert populated.entries[0].entry.state is ArmState.ARMED
    empty = arming_output_of_bytes(
        canonical_bytes(_body(entries=[], excluded=[], disarm_all=True)), context=_context()
    )
    assert empty.disarm_all is True
    assert empty.entries == ()
    assert empty.excluded == ()


def test_global_scope_and_empty_or_repeated_known_citations_keep_original_data_contract() -> None:
    output = arming_output_of_bytes(
        canonical_bytes(
            _body(
                entries=[_entry(scope_kind="GLOBAL", scope_value="ALL", data_used=[])],
                excluded=[_exclusion(data_used=["risk", "risk"])],
            )
        ),
        context=_context(),
    )
    assert output.entries[0].entry.scope_kind is ScopeKind.GLOBAL
    assert output.entries[0].data_used == ()
    assert output.excluded[0].data_used == ("risk", "risk")


def test_original_row_caps_accept_their_boundaries_without_forecast_universe_cap() -> None:
    symbols = [f"ASSET{index}USDT" for index in range(MAX_SHEET_EXCLUDED)]
    context = replace(_context(), universe_symbols=frozenset(symbols))
    body = _body(
        entries=[_entry(scope_value=symbol) for symbol in symbols[:MAX_SHEET_ENTRIES]],
        excluded=[_exclusion(symbol=symbol) for symbol in symbols],
    )
    output = arming_output_of_bytes(canonical_bytes(body), context=context)
    assert len(output.entries) == MAX_SHEET_ENTRIES
    assert len(output.excluded) == MAX_SHEET_EXCLUDED


@pytest.mark.parametrize(
    ("changes", "where"),
    [
        ({"pack_ref": "pk_invalid"}, "pack_ref"),
        ({"catalogue_lineages": frozenset({"not-a-lineage"})}, "catalogue_lineages"),
        ({"universe_symbols": frozenset({"NONE"})}, "universe_symbols"),
        ({"section_ids": frozenset({""})}, "section_ids"),
        (
            {"section_ids": frozenset({"x" * (MAX_SECTION_ID_CHARS + 1)})},
            "section_ids",
        ),
        ({"section_ids": frozenset({"\ud800"})}, "section_ids"),
    ],
)
def test_context_reference_vocabulary(changes: dict[str, object], where: str) -> None:
    context = _context()
    fields: dict[str, object] = {
        "pack_ref": context.pack_ref,
        "catalogue_lineages": context.catalogue_lineages,
        "universe_symbols": context.universe_symbols,
        "section_ids": context.section_ids,
    }
    fields.update(changes)
    with pytest.raises(ArmingOutputError) as caught:
        ArmingOutputContext(
            pack_ref=cast("str", fields["pack_ref"]),
            catalogue_lineages=cast("frozenset[str]", fields["catalogue_lineages"]),
            universe_symbols=cast("frozenset[str]", fields["universe_symbols"]),
            section_ids=cast("frozenset[str]", fields["section_ids"]),
        )
    assert (caught.value.code, caught.value.where) == ("BAD_CONTEXT", where)


def test_context_requires_immutable_string_sets_and_existing_pack_resource_bound() -> None:
    with pytest.raises(ArmingOutputError, match="BAD_CONTEXT at section_ids"):
        replace(_context(), section_ids=cast("frozenset[str]", {"risk"}))
    with pytest.raises(ArmingOutputError, match="BAD_CONTEXT at section_ids"):
        replace(_context(), section_ids=cast("frozenset[str]", frozenset({1})))
    sections = frozenset(
        str(index).zfill(MAX_SECTION_ID_CHARS)
        for index in range(MAX_PACK_BYTES // MAX_SECTION_ID_CHARS + 1)
    )
    with pytest.raises(ArmingOutputError, match="BAD_CONTEXT at references"):
        replace(_context(), section_ids=sections)


def test_existing_output_byte_cap_is_checked_before_json_decoding() -> None:
    _refusal(b"x" * (MAX_OUTPUT_JSON_BYTES + 1), "TOO_LARGE", "arming")
