"""BT5 pure part: a deterministic DownloadPlan from a supplied archive listing.

Owner document: .cache/p12-design/PLAN.md section 4.2 (labdata/plan.py), BT5, section 4.7
Integrity; laws S2 (no unplanned download), S6 (determinism), S12 (encoding).

A listing is caller-supplied DATA: rows of (relative key, size in bytes, LastModified as
integer UTC milliseconds). This module never fetches, opens a file or reads a clock, and
holds no host name: the base location is an argument and its literal belongs to the
composition root. AR-P-12 forbids ``trader.adapters`` here, so the closed archive-name
grammar is INJECTED as a parser callable (the composition root and the tests supply the
BT2 ``parse_archive_path``); a name the parser refuses is not in the plan.

The plan hash identifies what the user approved (names, sizes, LastModified, checksum
siblings, base location). It is content identity only: it does not authenticate the
archive, prove completeness of a listing or verify any downloaded byte. Verification of
bytes against ``.CHECKSUM`` and every fetch stay with the importer.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Final, Protocol, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.canonical_json import canonical_sha256
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS, LabModel, Ref
from trader_domain.risk_records import Sha256Hex, plain_object

PLAN_FORMAT: Final = "download-plan-v1"
CHECKSUM_SUFFIX: Final = ".CHECKSUM"
DATA_SUFFIX: Final = ".zip"
MAX_PLAN_FILES: Final = 1_000_000
"""Engineering allocation bound for one stage plan (PLAN 4.7: stage 2 is about 252,000)."""
MAX_CHECKSUM_BYTES: Final = 1024
"""One sha256 line: 64 hex, two spaces, a basename of at most MAX_REF_CHARS characters."""
_PARTITION_MARKER: Final = "__HIVE_DEFAULT_PARTITION__"
_PART_PREFIX: Final = "part-"
_LOWEST_PRINTABLE_CODEPOINT: Final = 32
_SHA256_HEX_CHARS: Final = 64
_HEX: Final = frozenset("0123456789abcdef")

PositiveBytes = Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]
UtcMilliseconds = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]


class PlanError(ValueError):
    """A listing, plan or file refused; nothing outside an approved plan is admitted."""


class ArchiveName(Protocol):
    """The facts this module consumes from the injected closed archive-name grammar."""

    @property
    def checksum(self) -> bool: ...

    @property
    def filename(self) -> str: ...

    @property
    def relative_path(self) -> str: ...


PathParser = Callable[[str], ArchiveName]
"""Raises ValueError for every name outside the allow-listed public archive grammar."""


@dataclass(frozen=True, slots=True)
class ListingRow:
    """One supplied listing entry; unvalidated until ``build_plan`` admits it."""

    key: str
    size_bytes: int
    last_modified_ms: int


def _regular_name(name: str) -> bool:
    return not (
        name.startswith("/")
        or "\\" in name
        or ":" in name
        or any(part in ("", ".", "..") for part in name.split("/"))
        or any(ord(char) < _LOWEST_PRINTABLE_CODEPOINT for char in name)
    )


def _stray_name(name: str) -> bool:
    """Section 4.7 Integrity, independent of the injected grammar."""
    return _PARTITION_MARKER in name or name.rsplit("/", maxsplit=1)[-1].startswith(_PART_PREFIX)


class PlanFile(LabModel):
    """One planned data file with its ``.CHECKSUM`` sibling, as listed."""

    name: Ref
    relative_path: Ref
    size_bytes: PositiveBytes
    last_modified_ms: UtcMilliseconds
    checksum_path: Ref
    checksum_size_bytes: Annotated[StrictInt, Field(gt=0, le=MAX_CHECKSUM_BYTES)]
    checksum_last_modified_ms: UtcMilliseconds

    @model_validator(mode="after")
    def _identity(self) -> Self:
        if not _regular_name(self.relative_path) or _stray_name(self.relative_path):
            raise ValueError("planned file is a regular relative allow-listed archive name")
        if self.name != self.relative_path.rsplit("/", maxsplit=1)[-1] or not self.name.endswith(
            DATA_SUFFIX
        ):
            raise ValueError("planned file name is the .zip basename of its relative path")
        if self.checksum_path != self.relative_path + CHECKSUM_SUFFIX:
            raise ValueError("planned checksum is the exact .CHECKSUM sibling of its data file")
        return self


def _canonical_order(files: tuple[PlanFile, ...]) -> tuple[PlanFile, ...]:
    return tuple(sorted(files, key=lambda item: item.relative_path))


class DownloadPlan(LabModel):
    """What the user approves: a base location and its canonically ordered files."""

    format_version: Annotated[StrictInt, Field(ge=1, le=1)] = 1
    base_location: Ref
    files: tuple[PlanFile, ...]

    @model_validator(mode="after")
    def _files(self) -> Self:
        if any(
            char.isspace() or ord(char) < _LOWEST_PRINTABLE_CODEPOINT for char in self.base_location
        ):
            raise ValueError("base location is one supplied token without white space")
        if not 0 < len(self.files) <= MAX_PLAN_FILES:
            raise ValueError("a download plan names a bounded nonempty set of files")
        paths = tuple(item.relative_path for item in self.files)
        if tuple(sorted(set(paths))) != paths:
            raise ValueError("plan files occur once in lexical relative-path order")
        return self

    @property
    def plan_hash(self) -> str:
        """sha256 of the canonical JSON of the whole plan; independent of listing order."""
        checked = DownloadPlan.model_validate(self)
        body = plain_object(checked.model_dump(mode="python", warnings="error"))
        return canonical_sha256([PLAN_FORMAT, body])

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def data_bytes(self) -> int:
        return sum(item.size_bytes for item in self.files)

    @property
    def checksum_bytes(self) -> int:
        return sum(item.checksum_size_bytes for item in self.files)

    @property
    def total_bytes(self) -> int:
        """Every byte a fetch of this plan transfers: data files and their checksums."""
        return self.data_bytes + self.checksum_bytes


def _row(row: ListingRow) -> ListingRow:
    if type(row) is not ListingRow:
        raise PlanError("a listing row is the typed ListingRow")
    if type(row.key) is not str or not 0 < len(row.key) <= MAX_REF_CHARS:
        raise PlanError("a listing key is bounded native text")
    if type(row.size_bytes) is not int or not 0 < row.size_bytes <= INT64_MAX:
        raise PlanError(f"listed size is a positive native integer: {row.key!r}")
    if type(row.last_modified_ms) is not int or not 0 <= row.last_modified_ms <= INT64_MAX:
        raise PlanError(f"listed LastModified is nonnegative integer UTC ms: {row.key!r}")
    return row


def _parsed(key: str, parse: PathParser) -> ArchiveName:
    """Admit one listed key through both the local integrity rule and the injected grammar."""
    if not _regular_name(key) or _stray_name(key):
        raise PlanError(f"stray listing name refused: {key!r}")
    try:
        parsed = parse(key)
    except ValueError as error:
        raise PlanError(f"listing name is not an allow-listed archive file: {key!r}") from error
    suffix = DATA_SUFFIX + CHECKSUM_SUFFIX if parsed.checksum is True else DATA_SUFFIX
    if (
        parsed.relative_path != key
        or parsed.filename != key.rsplit("/", maxsplit=1)[-1]
        or not key.endswith(suffix)
        or type(parsed.checksum) is not bool
    ):
        raise PlanError(f"archive grammar result does not bind the listed key: {key!r}")
    return parsed


def build_plan(
    base_location: str, listing: tuple[ListingRow, ...], parse: PathParser
) -> DownloadPlan:
    """Build the plan of one supplied listing; any refused row refuses the whole plan.

    Raises:
        PlanError: a row is malformed, duplicated, stray or outside the injected grammar, a
            data file has no ``.CHECKSUM`` sibling, or a checksum has no data file.
        pydantic.ValidationError: the resulting records violate the plan's own bounds.
    """
    if type(listing) is not tuple or len(listing) > 2 * MAX_PLAN_FILES:
        raise PlanError("a listing is a bounded immutable tuple of rows")
    data: dict[str, ListingRow] = {}
    checksums: dict[str, ListingRow] = {}
    names: dict[str, str] = {}
    for item in listing:
        row = _row(item)
        if row.key in data or row.key in checksums:
            raise PlanError(f"duplicate listing key: {row.key!r}")
        parsed = _parsed(row.key, parse)
        if parsed.checksum:
            checksums[row.key] = row
        else:
            data[row.key] = row
            names[row.key] = parsed.filename
    files = []
    for key, row in data.items():
        sibling = checksums.pop(key + CHECKSUM_SUFFIX, None)
        if sibling is None:
            raise PlanError(f"data file without its checksum sibling: {key!r}")
        files.append(
            PlanFile(
                name=names[key],
                relative_path=key,
                size_bytes=row.size_bytes,
                last_modified_ms=row.last_modified_ms,
                checksum_path=sibling.key,
                checksum_size_bytes=sibling.size_bytes,
                checksum_last_modified_ms=sibling.last_modified_ms,
            )
        )
    if checksums:
        raise PlanError(f"checksum without its data file: {min(checksums)!r}")
    if not files:
        raise PlanError("an empty listing gives no plan to approve")
    return DownloadPlan(base_location=base_location, files=_canonical_order(tuple(files)))


def _is_member(index: dict[str, PlanFile], file: PlanFile) -> bool:
    return index.get(file.relative_path) == file


class ApprovedPlan:
    """One plan checked once against the hash the user approved; membership by full record."""

    __slots__ = ("_hash", "_index", "_plan")

    def __init__(self, approved_hash: str, plan: DownloadPlan) -> None:
        if (
            type(approved_hash) is not str
            or len(approved_hash) != _SHA256_HEX_CHARS
            or not _HEX.issuperset(approved_hash)
        ):
            raise PlanError("an approved plan hash is 64 lower-case hex characters")
        if type(plan) is not DownloadPlan:
            raise PlanError("approval consumes the typed DownloadPlan")
        checked = DownloadPlan.model_validate(plan)
        recomputed: Sha256Hex = checked.plan_hash
        if recomputed != approved_hash:
            raise PlanError("the plan's recomputed hash differs from the approved hash")
        self._hash = recomputed
        self._plan = checked
        self._index = {item.relative_path: item for item in checked.files}

    @property
    def plan_hash(self) -> str:
        return self._hash

    @property
    def plan(self) -> DownloadPlan:
        return self._plan

    def require(self, file: PlanFile) -> PlanFile:
        """``file`` revalidated and equal to the plan's record; republished or stray is refused."""
        if type(file) is not PlanFile:
            raise PlanError("membership consumes the typed PlanFile")
        checked = PlanFile.model_validate(file)
        if not _is_member(self._index, checked):
            raise PlanError(f"file is outside the approved plan: {checked.relative_path!r}")
        return checked


def require_in_plan(approved_hash: str, plan: DownloadPlan, file: PlanFile) -> PlanFile:
    """Refuse a plan whose recomputed hash is not the approved one, and any file outside it."""
    return ApprovedPlan(approved_hash, plan).require(file)
