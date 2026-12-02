"""Strict ArmingV1 answer DATA, checked against the pack it answers (L0).

This leaf reads the flat HB-02 answer from P10 section 6.10. It reuses the original
arming row codecs and duplicate rules; it does not construct an ArmingSheet or mint
Core ids. The actual FINAL cycle and durable ingestion remain with their owners.

The context is a bounded DATA index, not an authority registry. Equal copied valid
answers and contexts are accepted. Notes are display text only. A disarm_all bool
keeps the original sheet semantics: it can accompany rows and wins at coverage.
No I/O, provider calls, clock, randomness or float.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Never, cast

from trader_domain.arming import (
    ENTRY_KEYS,
    EXCLUDED_KEYS,
    MAX_SHEET_ENTRIES,
    MAX_SHEET_EXCLUDED,
    ScopeKind,
    _duplicate_faults,
    _entry_of,
    _excluded_of,
)
from trader_domain.brain_ids import PACK_REF_PATTERN
from trader_domain.brain_pack import MAX_PACK_BYTES, MAX_SECTION_ID_CHARS
from trader_domain.brain_wire import MAX_OUTPUT_JSON_BYTES
from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.plan_vocab import is_lineage_id, is_reference_symbol

if TYPE_CHECKING:
    from collections.abc import Sequence

    from trader_domain.arming import ArmingEntry as L0ArmingEntry
    from trader_domain.arming import ArmingFault
    from trader_domain.arming import ExcludedSymbol as L0ExcludedSymbol

SCHEMA: Final = "arming.v1"
NOTE_MAX_CHARS: Final = 300
_ENVELOPE_KEYS: Final = frozenset(
    {"schema", "pack_ref", "entries", "excluded", "disarm_all", "note"}
)
_ENTRY_KEYS: Final = frozenset((*ENTRY_KEYS, "data_used"))
_EXCLUSION_KEYS: Final = frozenset((*EXCLUDED_KEYS, "data_used"))
_PACK_REF: Final = re.compile(PACK_REF_PATTERN)


class ArmingOutputError(ValueError):
    """A safe refusal: fixed code and a known field path, never the supplied value."""

    def __init__(self, code: str, where: str) -> None:
        self.code = code
        self.where = where
        super().__init__(f"{code} at {where}")


def _utf8_size(text: str, code: str, where: str) -> int:
    try:
        return len(text.encode("utf-8"))
    except UnicodeEncodeError:
        raise ArmingOutputError(code, where) from None


def _check_reference_set(value: object, where: str, seen: set[str], size: int) -> int:
    if not isinstance(value, frozenset):
        raise ArmingOutputError("BAD_CONTEXT", where)
    for item in value:
        if not isinstance(item, str):
            raise ArmingOutputError("BAD_CONTEXT", where)
        if where == "catalogue_lineages":
            valid = is_lineage_id(item)
        elif where == "universe_symbols":
            valid = is_reference_symbol(item)
        else:
            valid = 0 < len(item) <= MAX_SECTION_ID_CHARS
        if not valid:
            raise ArmingOutputError("BAD_CONTEXT", where)
        item_size = _utf8_size(item, "BAD_CONTEXT", where)
        if item not in seen:
            size += item_size
            if size > MAX_PACK_BYTES:
                raise ArmingOutputError("BAD_CONTEXT", "references")
            seen.add(item)
    return size


def _check_pack_ref(value: object) -> None:
    if not isinstance(value, str) or _PACK_REF.fullmatch(value) is None:
        raise ArmingOutputError("BAD_CONTEXT", "pack_ref")


@dataclass(frozen=True, slots=True)
class ArmingOutputContext:
    """Pack reference and immutable reference sets supplied by the pack producer.

    Reference text shares the existing 64 KiB pack resource budget, counted once
    per distinct UTF-8 string. No early-forecast eight-symbol cap is imposed on an
    arming universe. Section ids use the original pack's cited-id character bound.
    """

    pack_ref: str
    catalogue_lineages: frozenset[str]
    universe_symbols: frozenset[str]
    section_ids: frozenset[str]

    def __post_init__(self) -> None:
        _check_pack_ref(self.pack_ref)
        seen: set[str] = set()
        size = 0
        for where, value in (
            ("catalogue_lineages", self.catalogue_lineages),
            ("universe_symbols", self.universe_symbols),
            ("section_ids", self.section_ids),
        ):
            size = _check_reference_set(value, where, seen, size)


@dataclass(frozen=True, slots=True)
class ArmingOutputEntry:
    """One original L0 entry and the pack sections it cites."""

    entry: L0ArmingEntry
    data_used: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ArmingOutputExclusion:
    """One original L0 exclusion and the pack sections it cites."""

    exclusion: L0ExcludedSymbol
    data_used: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ArmingOutput:
    """A checked answer, before Core supplies its actual ids and decision time."""

    pack_ref: str
    entries: tuple[ArmingOutputEntry, ...]
    excluded: tuple[ArmingOutputExclusion, ...]
    disarm_all: bool
    note: str


def _closed(value: object, keys: frozenset[str], where: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != keys:
        raise ArmingOutputError("BAD_SHAPE", where)
    return cast("dict[str, object]", value)


def _rows(value: object, limit: int, where: str) -> list[object]:
    if not isinstance(value, list):
        raise ArmingOutputError("BAD_SHAPE", where)
    if len(value) > limit:
        raise ArmingOutputError("TOO_MANY_ROWS", where)
    return cast("list[object]", value)


def _data_used(value: object, context: ArmingOutputContext, where: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ArmingOutputError("DATA_USED", where)
    refs: list[str] = []
    for ref in value:
        if not isinstance(ref, str) or ref not in context.section_ids:
            raise ArmingOutputError("DATA_USED", where)
        refs.append(ref)
    return tuple(refs)


def _refuse_faults(faults: Sequence[ArmingFault]) -> Never:
    if faults:
        fault = faults[0]
        raise ArmingOutputError(fault.code.value, fault.where)
    raise ArmingOutputError("BAD_SHAPE", "arming")


def _entry_output(value: object, context: ArmingOutputContext, where: str) -> ArmingOutputEntry:
    row = _closed(value, _ENTRY_KEYS, where)
    parsed = _entry_of({key: row[key] for key in ENTRY_KEYS}, where)
    if isinstance(parsed, list):
        _refuse_faults(parsed)
    if parsed.lineage_id not in context.catalogue_lineages:
        raise ArmingOutputError("CATALOGUE", f"{where}.lineage_id")
    if parsed.scope_kind is ScopeKind.SYMBOL and parsed.scope_value not in context.universe_symbols:
        raise ArmingOutputError("UNIVERSE", f"{where}.scope_value")
    refs = _data_used(row["data_used"], context, f"{where}.data_used")
    return ArmingOutputEntry(parsed, refs)


def _exclusion_output(
    value: object, context: ArmingOutputContext, where: str
) -> ArmingOutputExclusion:
    row = _closed(value, _EXCLUSION_KEYS, where)
    parsed = _excluded_of({key: row[key] for key in EXCLUDED_KEYS}, where)
    if isinstance(parsed, list):
        _refuse_faults(parsed)
    if parsed.symbol not in context.universe_symbols:
        raise ArmingOutputError("UNIVERSE", f"{where}.symbol")
    refs = _data_used(row["data_used"], context, f"{where}.data_used")
    return ArmingOutputExclusion(parsed, refs)


def _note(value: object) -> str:
    if not isinstance(value, str) or len(value) > NOTE_MAX_CHARS:
        raise ArmingOutputError("NOTE", "note")
    _utf8_size(value, "NOTE", "note")
    return value


def arming_output_of_bytes(raw: bytes, *, context: ArmingOutputContext) -> ArmingOutput:
    """Read the closed answer and ground its rows in the supplied pack DATA.

    Raises:
        ArmingOutputError: malformed JSON/schema, an original row refusal, an
            ungrounded reference or an input beyond the existing answer cap.
    """
    if not isinstance(context, ArmingOutputContext):
        raise ArmingOutputError("BAD_CONTEXT", "context")
    if not isinstance(raw, bytes):
        raise ArmingOutputError("BAD_JSON", "arming")
    if len(raw) > MAX_OUTPUT_JSON_BYTES:
        raise ArmingOutputError("TOO_LARGE", "arming")
    try:
        record = loads_strict(raw)
    except CanonicalJsonError:
        raise ArmingOutputError("BAD_JSON", "arming") from None
    body = _closed(record, _ENVELOPE_KEYS, "arming")
    if body["schema"] != SCHEMA:
        raise ArmingOutputError("SCHEMA", "schema")
    pack_ref = body["pack_ref"]
    if (
        not isinstance(pack_ref, str)
        or _PACK_REF.fullmatch(pack_ref) is None
        or pack_ref != context.pack_ref
    ):
        raise ArmingOutputError("PACK_REF", "pack_ref")
    disarm_all = body["disarm_all"]
    if type(disarm_all) is not bool:
        raise ArmingOutputError("DISARM_ALL", "disarm_all")
    note = _note(body["note"])
    entries = tuple(
        _entry_output(row, context, f"entries[{index}]")
        for index, row in enumerate(_rows(body["entries"], MAX_SHEET_ENTRIES, "entries"))
    )
    excluded = tuple(
        _exclusion_output(row, context, f"excluded[{index}]")
        for index, row in enumerate(_rows(body["excluded"], MAX_SHEET_EXCLUDED, "excluded"))
    )
    faults = _duplicate_faults(
        tuple(row.entry for row in entries), tuple(row.exclusion for row in excluded)
    )
    if faults:
        _refuse_faults(faults)
    return ArmingOutput(pack_ref, entries, excluded, disarm_all, note)
