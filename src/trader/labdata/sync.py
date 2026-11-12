"""BT6 nightly daily-archive sync PLANNER: pure, every input injected, approves nothing.

Owner document: .cache/p12-design/PLAN.md BT6 (sync.py: "a nightly sync of yesterday's daily
1m trade, mark and index files"; Must NOT rank a universe by today's volume), the BT5
republished-file rule, section 4.7 Integrity; laws S2 (no unplanned download), S6
(determinism), S10 (mutations), S12 (encoding).

The day is a caller-supplied integer UTC day start in nanoseconds, never a clock read. The
epochs of that day come only from ``UniverseIndex.universe_at`` over the supplied manifest,
queried at the day start and at every epoch start inside the day, so an epoch whose half-open
interval meets any instant of the day is expected: a delisted epoch ending inside the day and
a SETTLING epoch with a later deliveryDate included. No volume, status or "currently trading"
input exists here.

AR-P-12 forbids ``trader.adapters`` here: the daily key grammar is INJECTED as a key builder
(the composition root and the tests pass the BT2 ``archive_paths`` builder) and every built
key is checked, not trusted: it must parse under the injected archive-name parser as a data
file with a ``.CHECKSUM`` sibling, be the instrument's 1m file of the sync day under its
dataset and symbol directories (the BT2 spelling ``<symbol>-1m-<YYYY-MM-DD>.zip``), and no two
instruments or datasets may share one key.

The listing is DATA the caller listed for that day. Expected rows present as a complete data
and checksum pair are planned, only through ``plan.build_plan``; expected names absent from
the listing are MISSING; listed rows outside the expected set are UNEXPECTED and never
planned. A planned file whose key has supplied prior versions, none of them the same version,
is REPUBLISHED: it stays in the plan (the importer then appends a new manifest row) and its
prior rows are returned unchanged. The evidence is chosen per key. When the key has any
prior PlanFile, the file is REPUBLISHED exactly when no prior PlanFile has its size and
LastModified. The key's prior ManifestFile rows are then not compared: the importer writes
one same-size ManifestFile for every imported PlanFile, and that size-only row would hide the
PlanFile's new LastModified. A ManifestFile records no LastModified, so only a key with no
prior PlanFile is compared with its ManifestFile rows, and by size alone. A same-size
republish therefore needs a prior PlanFile to be seen here (the importer's sha256 check
against ``.CHECKSUM`` is unaffected).

The plan's totals (data files, each with its ``.CHECKSUM``, as ``DownloadPlan.file_count``
counts them, and ``DownloadPlan.total_bytes``) are refused above the supplied budget. The plan
hash still goes through the existing ``ApprovedPlan``/``require_in_plan``: this module fetches,
opens, approves and writes nothing.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from typing import Final

from trader.labdata.plan import (
    CHECKSUM_SUFFIX,
    DATA_SUFFIX,
    MAX_PLAN_FILES,
    DownloadPlan,
    ListingRow,
    PathParser,
    PlanFile,
    build_plan,
)
from trader.labdata.universe import UniverseIndex
from trader_domain.candles import Timeframe
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS
from trader_domain.venues import InstrumentKey

DAY_NS: Final = 86_400_000_000_000
MAX_SYNC_LISTING: Final = 2 * MAX_PLAN_FILES
MAX_PRIOR_ROWS: Final = MAX_PLAN_FILES
SYNC_TIMEFRAME: Final = Timeframe.M1
_EPOCH_DATE: Final = date(1970, 1, 1)
_LOWEST_PRINTABLE_CODEPOINT: Final = 32


class SyncError(ValueError):
    """A sync input or the day's plan refused; nothing is planned outside these rules."""


class DailyDataset(StrEnum):
    """The three daily 1m files of BT6; values are the public archive dataset directories."""

    KLINES = "klines"
    MARK_KLINES = "markPriceKlines"
    INDEX_KLINES = "indexPriceKlines"


KeyBuilder = Callable[[InstrumentKey, DailyDataset, date], str]
"""The relative key of the 1m daily ``.zip`` of one instrument, dataset and UTC day.

Raises ValueError or TypeError when the grammar has no such file."""


@dataclass(frozen=True, slots=True)
class ExpectedFile:
    """One expected daily data file, its checksum sibling and the epochs it serves that day."""

    relative_path: str
    checksum_path: str
    dataset: DailyDataset
    key: InstrumentKey
    epoch_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Republished:
    """A planned file whose key's chosen prior evidence lacks its version; priors are kept."""

    relative_path: str
    current: PlanFile
    previous_plan_files: tuple[PlanFile, ...]
    previous_manifest_files: tuple[ManifestFile, ...]


@dataclass(frozen=True, slots=True)
class SyncPlan:
    """The planner's result for one day; ``plan`` is None when no complete pair is listed."""

    day_start_ns: int
    manifest_hash: str
    expected: tuple[ExpectedFile, ...]
    plan: DownloadPlan | None
    missing: tuple[str, ...]
    unexpected: tuple[str, ...]
    republished: tuple[Republished, ...]
    file_count: int
    total_bytes: int

    @property
    def plan_hash(self) -> str | None:
        """The hash the user approves through the existing ``ApprovedPlan``; None if no plan."""
        return None if self.plan is None else self.plan.plan_hash


def _day(day_start_ns: int) -> int:
    if (
        type(day_start_ns) is not int
        or not 0 <= day_start_ns <= INT64_MAX - DAY_NS
        or day_start_ns % DAY_NS
    ):
        raise SyncError("the sync day is a native bounded integer UTC day start in ns")
    return day_start_ns


def _positive(value: int, name: str) -> int:
    if type(value) is not int or not 0 < value <= INT64_MAX:
        raise SyncError(f"{name} is a positive native integer")
    return value


def _base_location(value: str) -> str:
    """The same token rule the DownloadPlan enforces, checked even when nothing is planned."""
    if (
        type(value) is not str
        or not 0 < len(value) <= MAX_REF_CHARS
        or any(char.isspace() or ord(char) < _LOWEST_PRINTABLE_CODEPOINT for char in value)
    ):
        raise SyncError("the base location is one bounded token without white space")
    return value


def _listed_during(
    manifest: DataManifest, day_start_ns: int
) -> tuple[str, tuple[InstrumentEpoch, ...]]:
    """Every epoch listed at some instant of the day, selected through ``universe_at`` only."""
    if type(manifest) is not DataManifest:
        raise SyncError("sync consumes the existing typed DataManifest")
    try:
        index = UniverseIndex(manifest)
    except (TypeError, ValueError) as error:
        raise SyncError("the supplied manifest is refused by the universe index") from error
    end = day_start_ns + DAY_NS
    # The validated frozen manifest only names the instants to query; universe_at selects.
    starts = {x.listed_from_ns for x in manifest.epochs if day_start_ns < x.listed_from_ns < end}
    selected: dict[str, InstrumentEpoch] = {}
    manifest_hash = ""
    for instant in sorted({day_start_ns, *starts}):
        selection = index.universe_at(instant)
        manifest_hash = selection.manifest_hash
        for epoch in selection.epochs:
            selected.setdefault(epoch.epoch_id, epoch)
    ordered = sorted(selected.values(), key=lambda x: (x.key.text, x.listed_from_ns, x.epoch_id))
    return manifest_hash, tuple(ordered)


def _binds_day(built: str, key: InstrumentKey, dataset: DailyDataset, day: date) -> bool:
    """The built key is the instrument's 1m file of the sync day under its dataset directory."""
    directories, _, filename = built.rpartition("/")
    parts = directories.split("/")
    return (
        filename == f"{key.symbol}-{SYNC_TIMEFRAME.value}-{day.isoformat()}{DATA_SUFFIX}"
        and dataset.value in parts
        and key.symbol in parts
    )


def _built_key(
    build_key: KeyBuilder, parse: PathParser, key: InstrumentKey, dataset: DailyDataset, day: date
) -> str:
    try:
        built = build_key(key, dataset, day)
    except (TypeError, ValueError) as error:
        raise SyncError(f"no daily archive key for {key.text} {dataset.value}") from error
    if type(built) is not str or not 0 < len(built) <= MAX_REF_CHARS - len(CHECKSUM_SUFFIX):
        raise SyncError("the injected key builder returns bounded native text")
    try:
        data = parse(built)
        checksum = parse(built + CHECKSUM_SUFFIX)
    except ValueError as error:
        raise SyncError(f"built key is outside the archive grammar: {built!r}") from error
    if (
        data.relative_path != built
        or data.checksum is not False
        or not built.endswith(DATA_SUFFIX)
        or checksum.relative_path != built + CHECKSUM_SUFFIX
        or checksum.checksum is not True
    ):
        raise SyncError(f"archive grammar result does not bind the built key: {built!r}")
    if not _binds_day(built, key, dataset, day):
        raise SyncError(f"built key is not the day's 1m {dataset.value} file: {built!r}")
    return built


def _expected_files(
    epochs: tuple[InstrumentEpoch, ...], day: date, build_key: KeyBuilder, parse: PathParser
) -> tuple[ExpectedFile, ...]:
    """One file per (instrument, dataset); epochs of one instrument in the day are joined."""
    found: dict[str, ExpectedFile] = {}
    for epoch in epochs:
        for dataset in DailyDataset:
            path = _built_key(build_key, parse, epoch.key, dataset, day)
            known = found.get(path)
            if known is not None and (known.key != epoch.key or known.dataset is not dataset):
                raise SyncError(f"two instruments or datasets build one key: {path!r}")
            ids = () if known is None else known.epoch_ids
            found[path] = ExpectedFile(
                path,
                path + CHECKSUM_SUFFIX,
                dataset,
                epoch.key,
                tuple(sorted({*ids, epoch.epoch_id})),
            )
    return tuple(found[path] for path in sorted(found))


def _listing(listing: tuple[ListingRow, ...]) -> dict[str, ListingRow]:
    """Every row is typed DATA, expected or not; a malformed or repeated row refuses the day."""
    if type(listing) is not tuple or len(listing) > MAX_SYNC_LISTING:
        raise SyncError("a sync listing is a bounded immutable tuple of rows")
    rows: dict[str, ListingRow] = {}
    for row in listing:
        if type(row) is not ListingRow:
            raise SyncError("a sync listing row is the typed ListingRow")
        if type(row.key) is not str or not 0 < len(row.key) <= MAX_REF_CHARS:
            raise SyncError("a listing key is bounded native text")
        if type(row.size_bytes) is not int or not 0 < row.size_bytes <= INT64_MAX:
            raise SyncError(f"listed size is a positive native integer: {row.key!r}")
        if type(row.last_modified_ms) is not int or not 0 <= row.last_modified_ms <= INT64_MAX:
            raise SyncError(f"listed LastModified is nonnegative integer UTC ms: {row.key!r}")
        if row.key in rows:
            raise SyncError(f"duplicate listing key: {row.key!r}")
        rows[row.key] = row
    return rows


def _planned_rows(
    rows: dict[str, ListingRow], expected: tuple[ExpectedFile, ...]
) -> tuple[ListingRow, ...]:
    """Only complete expected pairs; an unexpected or half-listed row is never planned."""
    planned: list[ListingRow] = []
    for item in expected:
        data = rows.get(item.relative_path)
        checksum = rows.get(item.checksum_path)
        if data is not None and checksum is not None:
            planned.extend((data, checksum))
    return tuple(planned)


def _priors(
    prior_files: tuple[PlanFile, ...], prior_manifest: tuple[ManifestFile, ...]
) -> tuple[dict[str, list[PlanFile]], dict[str, list[ManifestFile]]]:
    if type(prior_files) is not tuple or len(prior_files) > MAX_PRIOR_ROWS:
        raise SyncError("prior plan files are a bounded immutable tuple")
    if type(prior_manifest) is not tuple or len(prior_manifest) > MAX_PRIOR_ROWS:
        raise SyncError("prior manifest rows are a bounded immutable tuple")
    plans: dict[str, list[PlanFile]] = {}
    for item in prior_files:
        if type(item) is not PlanFile:
            raise SyncError("a prior plan file is the typed PlanFile")
        checked = PlanFile.model_validate(item)
        plans.setdefault(checked.relative_path, []).append(checked)
    rows: dict[str, list[ManifestFile]] = {}
    for row in prior_manifest:
        if type(row) is not ManifestFile:
            raise SyncError("a prior manifest row is the typed ManifestFile")
        owned = ManifestFile.model_validate(row)
        rows.setdefault(owned.name, []).append(owned)
    return plans, rows


def _same_version(prior: PlanFile | ManifestFile, current: PlanFile) -> bool:
    """Same data-file version: size and LastModified, or size alone for a ManifestFile."""
    if isinstance(prior, PlanFile):
        return (prior.size_bytes, prior.last_modified_ms) == (
            current.size_bytes,
            current.last_modified_ms,
        )
    return prior.size_bytes == current.size_bytes


def _is_new_version(
    current: PlanFile, old_plans: tuple[PlanFile, ...], old_rows: tuple[ManifestFile, ...]
) -> bool:
    """Evidence per key: prior PlanFiles when the key has any, else its size-only rows."""
    if old_plans:
        return not any(_same_version(item, current) for item in old_plans)
    return bool(old_rows) and not any(_same_version(item, current) for item in old_rows)


def _republished(
    plan: DownloadPlan | None,
    plans: dict[str, list[PlanFile]],
    rows: dict[str, list[ManifestFile]],
) -> tuple[Republished, ...]:
    """A new size or LastModified on a known key: planned again, every prior row kept as is."""
    if plan is None:
        return ()
    found: list[Republished] = []
    for current in plan.files:
        old_plans = tuple(
            sorted(plans.get(current.relative_path, ()), key=lambda x: x.canonical_bytes())
        )
        old_rows = tuple(
            sorted(rows.get(current.relative_path, ()), key=lambda x: x.canonical_bytes())
        )
        if _is_new_version(current, old_plans, old_rows):
            found.append(Republished(current.relative_path, current, old_plans, old_rows))
    return tuple(found)


def _within_budget(file_count: int, total_bytes: int, max_files: int, max_bytes: int) -> bool:
    return file_count <= max_files and total_bytes <= max_bytes


def plan_daily_sync(  # noqa: PLR0913 - every input is injected DATA, named at the call site
    *,
    day_start_ns: int,
    manifest: DataManifest,
    listing: tuple[ListingRow, ...],
    base_location: str,
    build_key: KeyBuilder,
    parse: PathParser,
    max_file_count: int,
    max_bytes: int,
    prior_files: tuple[PlanFile, ...] = (),
    prior_manifest: tuple[ManifestFile, ...] = (),
) -> SyncPlan:
    """Plan one day's daily-archive sync from the caller's listing of that day.

    Raises:
        SyncError: a malformed input, a built key outside the injected grammar or not the
            day's file, a refused listing, or a plan over its file-count or byte budget.
    """
    start = _day(day_start_ns)
    budget_files = _positive(max_file_count, "the file-count budget")
    budget_bytes = _positive(max_bytes, "the byte budget")
    base = _base_location(base_location)
    day = _EPOCH_DATE + timedelta(days=start // DAY_NS)
    manifest_hash, epochs = _listed_during(manifest, start)
    expected = _expected_files(epochs, day, build_key, parse)
    rows = _listing(listing)
    plans, manifest_rows = _priors(prior_files, prior_manifest)
    wanted: dict[str, None] = {}
    for item in expected:
        wanted[item.relative_path] = None
        wanted[item.checksum_path] = None
    missing = tuple(sorted(name for name in wanted if name not in rows))
    unexpected = tuple(sorted(name for name in rows if name not in wanted))
    planned = _planned_rows(rows, expected)
    try:
        plan = build_plan(base, planned, parse) if planned else None
    except ValueError as error:
        raise SyncError(f"the day's expected listing is refused: {error}") from error
    file_count = 0 if plan is None else plan.file_count
    total_bytes = 0 if plan is None else plan.total_bytes
    if not _within_budget(file_count, total_bytes, budget_files, budget_bytes):
        raise SyncError(
            f"sync plan over budget: {file_count} files, {total_bytes} bytes "
            f"(max {budget_files} files, {budget_bytes} bytes)"
        )
    return SyncPlan(
        start,
        manifest_hash,
        expected,
        plan,
        missing,
        unexpected,
        _republished(plan, plans, manifest_rows),
        file_count,
        total_bytes,
    )
