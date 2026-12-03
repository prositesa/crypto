"""P5 H5 catalogue: one typed, frozen row per mutation of the H5 table, read from JSON fragments.

Owner document: .cache/p5-design/PLAN.md H5 (one line per mutation with its killing test) and
the kill rules of E2's clarification (PLAN.md ~1179). Written by a non-author of the guards.

Every fragment ``rows/*.json`` is a non-empty JSON array of row objects with these keys:

* always ``id`` (``M5-07``, ``F-03``, ``GATE-SI5-08``, ``NEW-E11-CF-08``, ``E12R-P06``),
  ``group``, ``fault`` (one line) and ``kind``; ``note`` is optional except for UNKNOWN and
  EQUIVALENT;
* kind ``RUN`` (this harness runs it): ``module`` (the dotted import name of the target),
  ``anchor`` (exact text that must occur exactly once in that module's source),
  ``replacement`` and ``killing`` (the designated pytest node ids);
* kind ``IN_SUITE`` (an existing tests/hardening mutation test already applies and kills it):
  ``killing`` names that test (under tests/hardening/), no ``anchor`` or ``replacement``;
  ``module`` is optional and only informative;
* kind ``UNKNOWN`` (no payload retained): ``note`` gives the reason; no ``anchor``,
  ``replacement`` or ``killing``; never run.
* kind ``EQUIVALENT`` (a retained payload that no test can kill under the target's type
  contract): ``module``, ``anchor`` and ``replacement`` kept for review, ``note`` gives the
  equivalence reason, no ``killing``; never run and never credited (its anchor is still checked
  to occur exactly once).

Loading refuses a duplicate id, a duplicate RUN payload, a duplicate key inside one object, a
null, an unknown or missing key and every malformed value. ``make_mutant`` refuses an anchor
that does not occur exactly once in the target (overlapping occurrences count). This module
imports the standard library only: the child plugin loads it before any product module.
"""

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from importlib.util import decode_source
from pathlib import Path
from typing import Any, Final

H5_ROOT: Final = Path(__file__).resolve().parent
PROJECT_ROOT: Final = H5_ROOT.parents[2]
ROWS: Final = H5_ROOT / "rows"

# The child plugin's inputs: the row to apply, where to write its applied marker, and the
# catalogue directory the row is read from (the H5 table, or the self-test fixtures).
ROW_ENV: Final = "H5_ROW"
MARK_ENV: Final = "H5_MARK"
CATALOGUE_ENV: Final = "H5_CATALOGUE"
H5_ENVIRONMENT: Final = (ROW_ENV, MARK_ENV, CATALOGUE_ENV)

IN_SUITE_ROOT: Final = "tests/hardening/"
_ID_RE: Final = re.compile(r"[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+")
_GROUP_RE: Final = re.compile(r"[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*")
_MODULE_RE: Final = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", re.ASCII)
_NODE_RE: Final = re.compile(
    r"tests/(?:\w+/)*test_\w+\.py(?:::[A-Za-z_]\w*)+(?:\[[^\s\[\]]+\])?", re.ASCII
)
_REQUIRED: Final = frozenset({"id", "group", "fault", "kind"})
_OPTIONAL: Final = frozenset({"module", "anchor", "replacement", "killing", "note"})


class CatalogueError(ValueError):
    """A fragment or a row of the H5 catalogue is malformed or duplicated."""


class AnchorError(ValueError):
    """The anchor of a RUN row does not occur exactly once in its target's source."""


class Kind(StrEnum):
    """What H5 does with a row."""

    RUN = "RUN"  # this harness applies the mutant and runs the designated killing tests
    IN_SUITE = "IN_SUITE"  # an existing tests/hardening mutation test applies and kills it
    UNKNOWN = "UNKNOWN"  # no payload retained: reported with its reason, never run
    EQUIVALENT = "EQUIVALENT"  # payload kept, equivalent under its type contract: never credited


@dataclass(frozen=True, slots=True)
class Row:
    """One line of the H5 table; construction refuses every malformed combination."""

    row_id: str
    group: str
    fault: str
    kind: Kind
    module: str | None = None
    anchor: str | None = None
    replacement: str | None = None
    killing: tuple[str, ...] = ()
    note: str | None = None

    def __post_init__(self) -> None:
        problems = _shape_problems(self) + _kind_problems(self)
        if problems:
            raise CatalogueError(f"row {self.row_id!r}: " + "; ".join(problems))


def _one_line(value: str) -> bool:
    return bool(value) and value == value.strip() and "\n" not in value and "\r" not in value


def _shape_problems(row: Row) -> list[str]:
    problems: list[str] = []
    if _ID_RE.fullmatch(row.row_id) is None:
        problems.append(f"id must match {_ID_RE.pattern}")
    if _GROUP_RE.fullmatch(row.group) is None:
        problems.append(f"group must match {_GROUP_RE.pattern}")
    if not _one_line(row.fault):
        problems.append("fault must be one non-empty line")
    if row.note is not None and not row.note.strip():
        problems.append("note must not be blank")
    if row.module is not None and _MODULE_RE.fullmatch(row.module) is None:
        problems.append("module must be a dotted import name")
    problems.extend(
        f"killing node {node!r} is not a pytest node id under tests/"
        for node in row.killing
        if _NODE_RE.fullmatch(node) is None
    )
    if len(set(row.killing)) != len(row.killing):
        problems.append("killing names a node twice")
    return problems


def _payload_problems(row: Row) -> list[str]:
    """A RUN or EQUIVALENT row keeps a whole payload."""
    if row.module is None or not row.anchor or row.replacement is None:
        return [f"a {row.kind} row needs module, a non-empty anchor and a replacement"]
    return []


def _run_problems(row: Row) -> list[str]:
    problems = _payload_problems(row)
    if not row.killing:
        problems.append("a RUN row needs its designated killing node ids")
    return problems


def _in_suite_problems(row: Row) -> list[str]:
    problems: list[str] = []
    if row.anchor is not None or row.replacement is not None:
        problems.append("an IN_SUITE row carries no anchor or replacement")
    if not row.killing:
        problems.append("an IN_SUITE row names its in-suite killing test")
    if any(not node.startswith(IN_SUITE_ROOT) for node in row.killing):
        problems.append(f"an IN_SUITE killing test lies under {IN_SUITE_ROOT}")
    return problems


def _unknown_problems(row: Row) -> list[str]:
    problems: list[str] = []
    if row.anchor is not None or row.replacement is not None or row.killing:
        problems.append("an UNKNOWN row carries no anchor, replacement or killing node")
    if row.note is None:
        problems.append("an UNKNOWN row gives its reason in note")
    return problems


def _equivalent_problems(row: Row) -> list[str]:
    problems = _payload_problems(row)
    if row.killing:
        problems.append("an EQUIVALENT row names no killing node (it is never credited)")
    if row.note is None:
        problems.append("an EQUIVALENT row gives its equivalence reason in note")
    return problems


_BY_KIND: Final[dict[Kind, Callable[[Row], list[str]]]] = {
    Kind.RUN: _run_problems,
    Kind.IN_SUITE: _in_suite_problems,
    Kind.UNKNOWN: _unknown_problems,
    Kind.EQUIVALENT: _equivalent_problems,
}


def _kind_problems(row: Row) -> list[str]:
    kind: object = row.kind  # a plain string "RUN" is not the member: refused here
    for member, problems in _BY_KIND.items():
        if kind is member:
            return problems(row)
    return ["kind must be a Kind member"]


@dataclass(frozen=True, slots=True)
class Catalogue:
    """Every row of one catalogue directory, in fragment order; ids and payloads unique."""

    rows: tuple[Row, ...]

    def __post_init__(self) -> None:
        if not self.rows:
            raise CatalogueError("the catalogue holds no row")
        ids = [row.row_id for row in self.rows]
        twice = sorted({row_id for row_id in ids if ids.count(row_id) > 1})
        if twice:
            raise CatalogueError(f"duplicate row id(s): {', '.join(twice)}")
        payloads = [
            (row.module, row.anchor, row.replacement)
            for row in self.rows
            if row.kind in {Kind.RUN, Kind.EQUIVALENT}
        ]
        if len(set(payloads)) != len(payloads):
            raise CatalogueError("two RUN or EQUIVALENT rows carry the same mutation payload")

    def row(self, row_id: str) -> Row:
        """The row named ``row_id``."""
        for row in self.rows:
            if row.row_id == row_id:
                return row
        raise CatalogueError(f"no row {row_id!r} in the catalogue")

    def of_kind(self, kind: Kind) -> tuple[Row, ...]:
        """The rows of ``kind``, in catalogue order."""
        return tuple(row for row in self.rows if row.kind is kind)


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [key for key, _ in pairs]
    twice = sorted({key for key in keys if keys.count(key) > 1})
    if twice:
        raise CatalogueError(f"duplicate key(s) in one object: {', '.join(twice)}")
    return dict(pairs)


def _text(raw: Mapping[str, object], key: str, where: str) -> str | None:
    if key not in raw:
        return None
    value = raw[key]
    if not isinstance(value, str):
        raise CatalogueError(f"{where}: {key} must be a string (absent rather than null)")
    return value


def _killing(raw: Mapping[str, object], where: str) -> tuple[str, ...]:
    if "killing" not in raw:
        return ()
    value = raw["killing"]
    if not isinstance(value, list) or not all(isinstance(node, str) for node in value):
        raise CatalogueError(f"{where}: killing must be a list of node id strings")
    return tuple(str(node) for node in value)


def parse_row(raw: object, where: str) -> Row:
    """One row object of a fragment, refused unless every key is known, present and well typed."""
    if not isinstance(raw, dict):
        raise CatalogueError(f"{where}: a row is a JSON object")
    keys = {str(key) for key in raw}
    missing = sorted(_REQUIRED - keys)
    unknown = sorted(keys - _REQUIRED - _OPTIONAL)
    if missing or unknown:
        raise CatalogueError(f"{where}: missing key(s) {missing}, unknown key(s) {unknown}")
    fields = {key: _text(raw, key, where) for key in ("id", "group", "fault", "kind")}
    row_id, group, fault, kind = (fields[key] for key in ("id", "group", "fault", "kind"))
    if row_id is None or group is None or fault is None or kind is None:
        raise CatalogueError(f"{where}: id, group, fault and kind are strings")
    if kind not in Kind.__members__:
        raise CatalogueError(f"{where}: kind {kind!r} is not one of {sorted(Kind.__members__)}")
    return Row(
        row_id=row_id,
        group=group,
        fault=fault,
        kind=Kind(kind),
        module=_text(raw, "module", where),
        anchor=_text(raw, "anchor", where),
        replacement=_text(raw, "replacement", where),
        killing=_killing(raw, where),
        note=_text(raw, "note", where),
    )


def load_catalogue(directory: Path = ROWS) -> Catalogue:
    """Every ``*.json`` fragment of ``directory``, in name order, as one validated catalogue."""
    fragments = sorted(directory.glob("*.json"))
    if not fragments:
        raise CatalogueError(f"{directory}: no *.json fragment")
    rows: list[Row] = []
    for fragment in fragments:
        try:
            data: object = json.loads(
                fragment.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys
            )
        except json.JSONDecodeError as error:
            raise CatalogueError(f"{fragment.name}: not JSON ({error})") from error
        if not isinstance(data, list) or not data:
            raise CatalogueError(f"{fragment.name}: a fragment is a non-empty JSON array")
        rows.extend(parse_row(raw, f"{fragment.name}[{index}]") for index, raw in enumerate(data))
    return Catalogue(tuple(rows))


def occurrences(source: str, anchor: str) -> int:
    """How often ``anchor`` occurs in ``source``, overlapping occurrences included."""
    if not anchor:
        raise AnchorError("an empty anchor occurs everywhere")
    count = 0
    start = source.find(anchor)
    while start != -1:
        count += 1
        start = source.find(anchor, start + 1)
    return count


def mutate_source(source: str, anchor: str, replacement: str) -> str:
    """``source`` with its one ``anchor`` replaced; refused unless the anchor occurs once."""
    count = occurrences(source, anchor)
    if count != 1:
        raise AnchorError(f"H5 anchor {anchor!r} occurs {count} times (exactly once required)")
    return source.replace(anchor, replacement, 1)


def text_sha256(text: str) -> str:
    """The SHA-256 of ``text`` as UTF-8."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Mutant:
    """The exact in-memory mutant of one RUN row: what the child must prove it applied."""

    row_id: str
    module: str
    origin: str
    file_sha256: str  # the target's bytes on disk (never written)
    source_sha256: str  # the decoded source the import system compiles
    mutated_sha256: str  # that source with the one anchor replaced
    mutated: str

    def identity(self) -> dict[str, str]:
        """The fields the applied marker repeats."""
        return {
            "row": self.row_id,
            "module": self.module,
            "origin": self.origin,
            "file_sha256": self.file_sha256,
            "source_sha256": self.source_sha256,
            "mutated_sha256": self.mutated_sha256,
        }


def make_mutant(row: Row, origin: str, raw: bytes) -> Mutant:
    """The mutant of ``row`` over the target bytes ``raw`` read from ``origin``."""
    if row.kind not in {Kind.RUN, Kind.EQUIVALENT} or row.module is None or row.anchor is None:
        raise CatalogueError(f"row {row.row_id!r} carries no payload (RUN or EQUIVALENT)")
    if row.replacement is None:
        raise CatalogueError(f"row {row.row_id!r} has no replacement")
    source = decode_source(raw)
    mutated = mutate_source(source, row.anchor, row.replacement)
    return Mutant(
        row_id=row.row_id,
        module=row.module,
        origin=origin,
        file_sha256=hashlib.sha256(raw).hexdigest(),
        source_sha256=text_sha256(source),
        mutated_sha256=text_sha256(mutated),
        mutated=mutated,
    )
