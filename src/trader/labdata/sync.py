"""BT6 nightly daily-archive sync PLANNER: pure, injected inputs, approves nothing.

Owner document: .cache/p12-design/PLAN.md BT6 (sync.py: a nightly sync of yesterday's daily
1m trade, mark and index files for every listed pair), BT5 republished-file rule, section 4.7
Integrity; laws S2 (no unplanned download), S6 (determinism), S10, S12 (encoding).

The day is a caller-supplied integer UTC day start in nanoseconds, never a clock read. The
epochs of that day come from ``UniverseIndex.universe_at`` over the supplied manifest, probed
at the day start and at every epoch start inside the day, so a delisted or SETTLING epoch whose
interval still covers part of the day is expected; no volume, status or "currently trading"
filter exists here (Must NOT rank a universe by today's volume).

AR-P-12 forbids ``trader.adapters`` here: the closed daily key grammar is INJECTED as a key
builder and checked with the injected archive-name parser of ``plan``. The listing is DATA the
caller listed for that day. The resulting DownloadPlan is built only by ``plan.build_plan``
over complete expected pairs; its hash still goes through ``ApprovedPlan``/``require_in_plan``
and nothing in this module approves, fetches, opens a file or writes a manifest row.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from typing import Final

from trader.labdata.plan import (
    CHECKSUM_SUFFIX,
    DATA_SUFFIX,
    DownloadPlan,
    ListingRow,
    PathParser,
    PlanError,
    PlanFile,
    build_plan,
)
from trader.labdata.universe import UniverseIndex
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS
from trader_domain.venues import InstrumentKey

DAY_NS: Final = 86_400_000_000_000
MAX_SYNC_LISTING: Final = 2_000_000
MAX_PRIOR_ROWS: Final = 1_000_000
_EPOCH_DATE: Final = date(1970, 1, 1)


class SyncError(ValueError):
    """A sync input or the resulting plan refused; nothing is planned outside its rules."""


class DailyDataset(StrEnum):
    """The three daily files of BT6; values are the public archive dataset names."""

    KLINES = "klines"
    MARK_KLINES = "markPriceKlines"
    INDEX_KLINES = "indexPriceKlines"


KeyBuilder = Callable[[InstrumentKey, DailyDataset, date], str]
"""Returns the relative key of the 1m daily ``.zip`` of one instrument, dataset and UTC day."""


@dataclass(frozen=True, slots=True)
class ExpectedFile:
    """One expected daily data file, its checksum sibling and the epochs it serves."""

    relative_path: str
    checksum_path: str
    dataset: DailyDataset
    key: InstrumentKey
    epoch_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Republished:
    """A planned file whose key has prior rows none of which it matches; priors are kept."""

    relative_path: str
    previous: tuple[PlanFile | ManifestFile, ...]
    current: PlanFile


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


def _listed_during(
    manifest: DataManifest, day_start_ns: int
) -> tuple[str, tuple[InstrumentEpoch, ...]]:
    """Every epoch listed at some instant of the day, through ``universe_at`` only."""
    if type(manifest) is not DataManifest:
        raise SyncError("sync consumes the existing typed DataManifest")
    owned = DataManifest.model_validate(manifest).model_copy(deep=True)
    index = UniverseIndex(owned)
    end = day_start_ns + DAY_NS
    probes = {day_start_ns}
    probes.update(x.listed_from_ns for x in owned.epochs if day_start_ns < x.listed_from_ns < end)
    selected: dict[str, InstrumentEpoch] = {}
    manifest_hash = ""
    for probe in sorted(probes):
        selection = index.universe_at(probe)
        manifest_hash = selection.manifest_hash
        for epoch in selection.epochs:
            selected.setdefault(epoch.epoch_id, epoch)
    ordered = sorted(selected.values(), key=lambda x: (x.key.text, x.listed_from_ns, x.epoch_id))
    return manifest_hash, tuple(ordered)


def _built_key(
    build_key: KeyBuilder, parse: PathParser, key: InstrumentKey, dataset: DailyDataset, day: date
) -> str:
    try:
        built = build_key(key, dataset, day)
    except ValueError as error:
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
    return built


def _expected_files(
    epochs: tuple[InstrumentEpoch, ...], day: date, build_key: KeyBuilder, parse: PathParser
) -> tuple[ExpectedFile, ...]:
    """One file per (instrument, dataset); epochs sharing that key in the day are joined."""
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
    if type(listing) is not tuple or len(listing) > MAX_SYNC_LISTING:
        raise SyncError("a sync listing is a bounded immutable tuple of rows")
    rows: dict[str, ListingRow] = {}
    for row in listing:
        if type(row) is not ListingRow or type(row.key) is not str:
            raise SyncError("a sync listing row is the typed ListingRow with a text key")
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
) -> dict[str, tuple[PlanFile | ManifestFile, ...]]:
    for values, kind in ((prior_files, PlanFile), (prior_manifest, ManifestFile)):
        if type(values) is not tuple or len(values) > MAX_PRIOR_ROWS:
            raise SyncError("prior rows are a bounded immutable tuple")
        if any(type(x) is not kind for x in values):
            raise SyncError(f"prior rows are the typed {kind.__name__}")
    found: dict[str, list[PlanFile | ManifestFile]] = {}
    for item in prior_files:
        checked = PlanFile.model_validate(item).model_copy(deep=True)
        found.setdefault(checked.relative_path, []).append(checked)
    for row in prior_manifest:
        owned = ManifestFile.model_validate(row).model_copy(deep=True)
        found.setdefault(owned.name, []).append(owned)
    return {key: tuple(values) for key, values in found.items()}


def _matches(prior: PlanFile | ManifestFile, current: PlanFile) -> bool:
    if type(prior) is PlanFile:
        return prior == current
    return prior.size_bytes == current.size_bytes


def _republished(
    plan: DownloadPlan | None, priors: dict[str, tuple[PlanFile | ManifestFile, ...]]
) -> tuple[Republished, ...]:
    """Same key with a new size or LastModified: a new row is made, every prior row kept."""
    if plan is None:
        return ()
    found: list[Republished] = []
    for current in plan.files:
        previous = priors.get(current.relative_path, ())
        if previous and not any(_matches(item, current) for item in previous):
            found.append(Republished(current.relative_path, previous, current))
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
    prior_files: tuple[PlanFile, ...] = (),
    prior_manifest: tuple[ManifestFile, ...] = (),
    max_file_count: int,
    max_bytes: int,
) -> SyncPlan:
    """Plan one day's daily-archive sync from a supplied listing of that day.

    ``file_count`` counts every transferred file (data and ``.CHECKSUM``); ``total_bytes`` is
    the plan's data and checksum bytes. Both are refused above their supplied budget.

    Raises:
        SyncError: a malformed input, a key outside the injected grammar, a refused listing
            or a plan over its file-count or byte budget.
    """
    start = _day(day_start_ns)
    budget_files = _positive(max_file_count, "the file-count budget")
    budget_bytes = _positive(max_bytes, "the byte budget")
    day = _EPOCH_DATE + timedelta(days=start // DAY_NS)
    manifest_hash, epochs = _listed_during(manifest, start)
    expected = _expected_files(epochs, day, build_key, parse)
    rows = _listing(listing)
    priors = _priors(prior_files, prior_manifest)
    wanted = {name for item in expected for name in (item.relative_path, item.checksum_path)}
    missing = tuple(sorted(name for name in wanted if name not in rows))
    unexpected = tuple(sorted(name for name in rows if name not in wanted))
    planned = _planned_rows(rows, expected)
    try:
        plan = build_plan(base_location, planned, parse) if planned else None
    except PlanError as error:
        raise SyncError(f"the day's expected listing is refused: {error}") from error
    file_count = 0 if plan is None else 2 * plan.file_count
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
        _republished(plan, priors),
        file_count,
        total_bytes,
    )
