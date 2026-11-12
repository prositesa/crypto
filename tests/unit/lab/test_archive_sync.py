"""BT6 nightly daily-archive sync planner over synthetic manifests and listings.

Every epoch, listing row, size, LastModified and volume here is synthetic DATA, never a
captured archive listing; no fetch, file or clock is used. The real BT2 grammar is injected
through a small key builder (labdata cannot import it), exactly as a composition root would.
"""

import ast
import inspect
from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest

from trader.adapters.binance.archive_paths import (
    ArchiveFrequency,
    ArchiveKind,
    ArchivePath,
    parse_archive_path,
)
from trader.labdata import sync as sync_module
from trader.labdata.plan import DownloadPlan, ListingRow, PlanError, PlanFile, require_in_plan
from trader.labdata.sync import (
    DAY_NS,
    DailyDataset,
    ExpectedFile,
    SyncError,
    SyncPlan,
    plan_daily_sync,
)
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile
from trader_domain.venues import InstrumentKey

BASE = "archive-base-token"
NON_ASCII_SYMBOL = "\u5e01\u5b89\u4eba\u751fUSDT"
U = NON_ASCII_SYMBOL
SYNC_DAY = date(2024, 3, 10)
D_NS = (SYNC_DAY - date(1970, 1, 1)).days * DAY_NS
HOUR_NS = DAY_NS // 24
T0 = 1_710_115_200_000
CHECKSUM_BYTES = 90
BIG = 10**12


def build_key(key: InstrumentKey, dataset: DailyDataset, day: date) -> str:
    """The composition root's adapter over the real BT2 grammar."""
    return ArchivePath(
        key, ArchiveKind(dataset.value), ArchiveFrequency.DAILY, day, Timeframe.M1
    ).relative_path


def _epoch(
    name: str,
    symbol: str,
    start: int,
    end: int | None,
    segment: ContractVenue = ContractVenue.USD_M,
    family: ContractFamily = ContractFamily.CRYPTO_PERPETUAL,
) -> InstrumentEpoch:
    return InstrumentEpoch(
        key=InstrumentKey(segment, symbol),
        family=family,
        epoch_id=name,
        listed_from_ns=start,
        listed_to_ns=end,
        contract_multiplier=Decimal(1),
        source_ref="synthetic-history-only",
        source_sha256="a" * 64,
    )


EPOCHS = (
    _epoch("btc", "BTCUSDT", 0, None),
    _epoch(
        "eth-inverse", "ETHUSD_PERP", 0, None, ContractVenue.COIN_M, ContractFamily.COIN_M_PERPETUAL
    ),
    # Delisted at 06:00 of the sync day: listed during the day, so its files are expected.
    _epoch("srm-delisted", "SRMUSDT", 0, D_NS + 6 * HOUR_NS),
    # SETTLING: its deliveryDate (listed_to) lies 30 days after the sync day.
    _epoch("omg-settling", "OMGUSDT", 0, D_NS + 30 * DAY_NS),
    _epoch("quiet-unicode", U, 0, None),
    _epoch("new-late", "NEWUSDT", D_NS + 12 * HOUR_NS, None),
    # Not listed during the day: ended exactly at its start, or starts the next day.
    _epoch("luna-gone", "LUNAUSDT", 0, D_NS),
    _epoch("future", "FUTUSDT", D_NS + DAY_NS, None),
)
EXPECTED_EPOCH_IDS = (
    "btc",
    "eth-inverse",
    "new-late",
    "omg-settling",
    "quiet-unicode",
    "srm-delisted",
)
# Synthetic "today's volume": the planner has no such input and must never act like it has.
TODAY_VOLUME = {
    "BTCUSDT": 9,
    "ETHUSD_PERP": 7,
    "SRMUSDT": 2,
    "OMGUSDT": 1,
    "NEWUSDT": 4,
    U: 0,
}

GOLDEN = (
    "data/futures/cm/daily/indexPriceKlines/ETHUSD_PERP/1m/ETHUSD_PERP-1m-2024-03-10.zip",
    "data/futures/cm/daily/klines/ETHUSD_PERP/1m/ETHUSD_PERP-1m-2024-03-10.zip",
    "data/futures/cm/daily/markPriceKlines/ETHUSD_PERP/1m/ETHUSD_PERP-1m-2024-03-10.zip",
    "data/futures/um/daily/indexPriceKlines/BTCUSDT/1m/BTCUSDT-1m-2024-03-10.zip",
    "data/futures/um/daily/indexPriceKlines/NEWUSDT/1m/NEWUSDT-1m-2024-03-10.zip",
    "data/futures/um/daily/indexPriceKlines/OMGUSDT/1m/OMGUSDT-1m-2024-03-10.zip",
    "data/futures/um/daily/indexPriceKlines/SRMUSDT/1m/SRMUSDT-1m-2024-03-10.zip",
    f"data/futures/um/daily/indexPriceKlines/{U}/1m/{U}-1m-2024-03-10.zip",
    "data/futures/um/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2024-03-10.zip",
    "data/futures/um/daily/klines/NEWUSDT/1m/NEWUSDT-1m-2024-03-10.zip",
    "data/futures/um/daily/klines/OMGUSDT/1m/OMGUSDT-1m-2024-03-10.zip",
    "data/futures/um/daily/klines/SRMUSDT/1m/SRMUSDT-1m-2024-03-10.zip",
    f"data/futures/um/daily/klines/{U}/1m/{U}-1m-2024-03-10.zip",
    "data/futures/um/daily/markPriceKlines/BTCUSDT/1m/BTCUSDT-1m-2024-03-10.zip",
    "data/futures/um/daily/markPriceKlines/NEWUSDT/1m/NEWUSDT-1m-2024-03-10.zip",
    "data/futures/um/daily/markPriceKlines/OMGUSDT/1m/OMGUSDT-1m-2024-03-10.zip",
    "data/futures/um/daily/markPriceKlines/SRMUSDT/1m/SRMUSDT-1m-2024-03-10.zip",
    f"data/futures/um/daily/markPriceKlines/{U}/1m/{U}-1m-2024-03-10.zip",
)
SORTED_GOLDEN = tuple(sorted(GOLDEN))
BTC_KLINES = "data/futures/um/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2024-03-10.zip"
BTC_MARK = "data/futures/um/daily/markPriceKlines/BTCUSDT/1m/BTCUSDT-1m-2024-03-10.zip"
BTC_INDEX = "data/futures/um/daily/indexPriceKlines/BTCUSDT/1m/BTCUSDT-1m-2024-03-10.zip"
ETH_KLINES = "data/futures/cm/daily/klines/ETHUSD_PERP/1m/ETHUSD_PERP-1m-2024-03-10.zip"
SRM_KLINES = "data/futures/um/daily/klines/SRMUSDT/1m/SRMUSDT-1m-2024-03-10.zip"
U_KLINES = f"data/futures/um/daily/klines/{U}/1m/{U}-1m-2024-03-10.zip"
# Neither half listed / data without checksum / checksum without data.
MISSING_PAIR = "data/futures/um/daily/indexPriceKlines/OMGUSDT/1m/OMGUSDT-1m-2024-03-10.zip"
HALF_LISTED = "data/futures/um/daily/markPriceKlines/NEWUSDT/1m/NEWUSDT-1m-2024-03-10.zip"
ORPHAN_CHECKSUM = (
    "data/futures/cm/daily/indexPriceKlines/ETHUSD_PERP/1m/ETHUSD_PERP-1m-2024-03-10.zip"
)
UNEXPECTED_PAIRS = (
    "data/futures/um/daily/klines/XYZUSDT/1m/XYZUSDT-1m-2024-03-10.zip",
    "data/futures/um/daily/klines/LUNAUSDT/1m/LUNAUSDT-1m-2024-03-10.zip",
)
STRAY = "data/futures/um/daily/klines/BTCUSDT/1m/part-00000.zip"


def _listing() -> tuple[ListingRow, ...]:
    rows: list[ListingRow] = []
    for index, path in enumerate(SORTED_GOLDEN):
        if path not in {MISSING_PAIR, ORPHAN_CHECKSUM}:
            rows.append(ListingRow(path, 1000 + index, T0 + index))
        if path not in {MISSING_PAIR, HALF_LISTED}:
            rows.append(ListingRow(path + ".CHECKSUM", CHECKSUM_BYTES, T0 + index + 1))
    for index, path in enumerate(UNEXPECTED_PAIRS):
        rows.append(ListingRow(path, 500 + index, T0))
        rows.append(ListingRow(path + ".CHECKSUM", CHECKSUM_BYTES, T0))
    rows.append(ListingRow(STRAY, 77, T0))
    return tuple(rows)


LISTING = _listing()
PLANNED = tuple(p for p in SORTED_GOLDEN if p not in {MISSING_PAIR, HALF_LISTED, ORPHAN_CHECKSUM})
MISSING = tuple(
    sorted(
        (
            HALF_LISTED + ".CHECKSUM",
            MISSING_PAIR,
            MISSING_PAIR + ".CHECKSUM",
            ORPHAN_CHECKSUM,
        )
    )
)
UNEXPECTED = tuple(sorted((*UNEXPECTED_PAIRS, *(p + ".CHECKSUM" for p in UNEXPECTED_PAIRS), STRAY)))


def _manifest(epochs: tuple[InstrumentEpoch, ...] = EPOCHS) -> DataManifest:
    ordered = tuple(sorted(epochs, key=lambda x: x.epoch_id))
    return DataManifest(
        epochs=ordered,
        files=(
            ManifestFile(
                name="synthetic-chunk.bin",
                sha256="b" * 64,
                size_bytes=1,
                epoch_ids=tuple(x.epoch_id for x in ordered),
                start_ns=0,
                end_ns=1000,
            ),
        ),
        universes=(),
        labels=(),
    )


def _kwargs(**changes: object) -> dict[str, object]:
    options: dict[str, object] = {
        "day_start_ns": D_NS,
        "manifest": _manifest(),
        "listing": LISTING,
        "base_location": BASE,
        "build_key": build_key,
        "parse": parse_archive_path,
        "max_file_count": BIG,
        "max_bytes": BIG,
    }
    options.update(changes)
    return options


def _sync(
    listing: tuple[ListingRow, ...] = LISTING,
    *,
    epochs: tuple[InstrumentEpoch, ...] = EPOCHS,
    prior_files: tuple[PlanFile, ...] = (),
    prior_manifest: tuple[ManifestFile, ...] = (),
    max_file_count: int = BIG,
    max_bytes: int = BIG,
) -> SyncPlan:
    return plan_daily_sync(
        day_start_ns=D_NS,
        manifest=_manifest(epochs),
        listing=listing,
        base_location=BASE,
        build_key=build_key,
        parse=parse_archive_path,
        max_file_count=max_file_count,
        max_bytes=max_bytes,
        prior_files=prior_files,
        prior_manifest=prior_manifest,
    )


def _refused(action: Callable[..., object], *arguments: object, **options: object) -> bool:
    """True only for the planner's own typed refusal; any other outcome is not a refusal."""
    try:
        action(*arguments, **options)
    except SyncError:
        return True
    return False


def _download(result: SyncPlan) -> DownloadPlan:
    assert result.plan is not None
    return result.plan


def _planned(result: SyncPlan) -> tuple[str, ...]:
    return tuple(item.relative_path for item in _download(result).files)


def _yesterday(key: InstrumentKey, dataset: DailyDataset, day: date) -> str:
    return build_key(key, dataset, day - timedelta(days=1))


def _swapped_datasets(key: InstrumentKey, dataset: DailyDataset, day: date) -> str:
    swap = {
        DailyDataset.KLINES: DailyDataset.MARK_KLINES,
        DailyDataset.MARK_KLINES: DailyDataset.KLINES,
        DailyDataset.INDEX_KLINES: DailyDataset.INDEX_KLINES,
    }
    return build_key(key, swap[dataset], day)


def _swapped_instruments(key: InstrumentKey, dataset: DailyDataset, day: date) -> str:
    swap = {"BTCUSDT": "SRMUSDT", "SRMUSDT": "BTCUSDT"}
    return build_key(InstrumentKey(key.segment, swap.get(key.symbol, key.symbol)), dataset, day)


def _five_minute(key: InstrumentKey, dataset: DailyDataset, day: date) -> str:
    return ArchivePath(
        key, ArchiveKind(dataset.value), ArchiveFrequency.DAILY, day, Timeframe.M5
    ).relative_path


FOREIGN_BUILDERS: tuple[Callable[[InstrumentKey, DailyDataset, date], str], ...] = (
    _yesterday,
    _swapped_datasets,
    _swapped_instruments,
    _five_minute,
)


def _prior_versions() -> tuple[PlanFile, PlanFile, ManifestFile, ManifestFile]:
    current = {item.relative_path: item for item in _download(_sync()).files}
    old_btc = current[BTC_KLINES].model_copy(
        update={
            "last_modified_ms": T0 - 86_400_000,
            "size_bytes": current[BTC_KLINES].size_bytes + 7,
        }
    )
    old_mark = ManifestFile(
        name=BTC_MARK,
        sha256="d" * 64,
        size_bytes=current[BTC_MARK].size_bytes + 3,
        epoch_ids=("btc",),
        start_ns=D_NS,
        end_ns=D_NS + DAY_NS,
    )
    same_size_index = ManifestFile(
        name=BTC_INDEX,
        sha256="e" * 64,
        size_bytes=current[BTC_INDEX].size_bytes,
        epoch_ids=("btc",),
        start_ns=D_NS,
        end_ns=D_NS + DAY_NS,
    )
    return old_btc, current[ETH_KLINES], old_mark, same_size_index


def _importer_shaped(plan_file: PlanFile) -> ManifestFile:
    """The row the importer appends for an imported PlanFile: its name and its size."""
    return ManifestFile(
        name=plan_file.relative_path,
        sha256="f" * 64,
        size_bytes=plan_file.size_bytes,
        epoch_ids=("btc",),
        start_ns=D_NS,
        end_ns=D_NS + DAY_NS,
    )


def _same_size_republish() -> tuple[PlanFile, PlanFile, ManifestFile]:
    """BTC klines today, its same-size prior version one day older, and that prior's row."""
    current = next(item for item in _download(_sync()).files if item.relative_path == BTC_KLINES)
    old_plan = current.model_copy(
        update={"last_modified_ms": current.last_modified_ms - 86_400_000}
    )
    return current, old_plan, _importer_shaped(old_plan)


# --- controls: each runs the planner on concrete input; each has a mutant below -----------------


def control_expected_set_keeps_delisted_and_settling_epochs() -> None:
    result = _sync()
    assert tuple(item.relative_path for item in result.expected) == SORTED_GOLDEN
    ids = tuple(sorted({epoch_id for item in result.expected for epoch_id in item.epoch_ids}))
    assert ids == EXPECTED_EPOCH_IDS


def control_unexpected_file_is_reported_and_not_planned() -> None:
    result = _sync()
    assert result.unexpected == UNEXPECTED
    assert _planned(result) == PLANNED


def control_republished_file_keeps_the_old_row() -> None:
    old_btc, same_eth, old_mark, same_size_index = _prior_versions()
    result = _sync(prior_files=(old_btc, same_eth), prior_manifest=(old_mark, same_size_index))
    assert tuple(item.relative_path for item in result.republished) == (BTC_KLINES, BTC_MARK)
    klines, mark = result.republished
    assert (klines.previous_plan_files, klines.previous_manifest_files) == ((old_btc,), ())
    assert (mark.previous_plan_files, mark.previous_manifest_files) == ((), (old_mark,))
    planned = _download(result).files
    assert klines.current in planned
    assert mark.current in planned
    assert klines.current.last_modified_ms != old_btc.last_modified_ms
    assert mark.current.size_bytes != old_mark.size_bytes


def control_same_size_row_does_not_hide_a_new_last_modified() -> None:
    _current, old_plan, imported = _same_size_republish()
    result = _sync(prior_files=(old_plan,), prior_manifest=(imported,))
    assert tuple(item.relative_path for item in result.republished) == (BTC_KLINES,)
    klines = result.republished[0]
    assert (klines.previous_plan_files, klines.previous_manifest_files) == (
        (old_plan,),
        (imported,),
    )
    assert klines.current in _download(result).files
    assert klines.current.size_bytes == old_plan.size_bytes == imported.size_bytes
    assert klines.current.last_modified_ms != old_plan.last_modified_ms


def control_budget_over_limit_is_refused() -> None:
    result = _sync()
    assert _sync(max_file_count=result.file_count, max_bytes=result.total_bytes) == result
    assert _refused(_sync, max_file_count=result.file_count - 1)
    assert _refused(_sync, max_bytes=result.total_bytes - 1)


def control_key_builder_must_name_the_days_own_file() -> None:
    for builder in FOREIGN_BUILDERS:
        assert _refused(plan_daily_sync, **_kwargs(build_key=builder)), builder


# --- tests --------------------------------------------------------------------------------------


def test_expected_set_golden_for_a_small_universe() -> None:
    control_expected_set_keeps_delisted_and_settling_epochs()
    result = _sync()
    by_path = {item.relative_path: item for item in result.expected}
    assert by_path[SRM_KLINES] == ExpectedFile(
        SRM_KLINES,
        SRM_KLINES + ".CHECKSUM",
        DailyDataset.KLINES,
        InstrumentKey(ContractVenue.USD_M, "SRMUSDT"),
        ("srm-delisted",),
    )
    omg = [item for item in result.expected if item.key.symbol == "OMGUSDT"]
    assert [item.dataset for item in omg] == [
        DailyDataset.INDEX_KLINES,
        DailyDataset.KLINES,
        DailyDataset.MARK_KLINES,
    ]
    assert all(item.epoch_ids == ("omg-settling",) for item in omg)
    assert result.manifest_hash == _manifest().data_manifest_hash
    assert result.day_start_ns == D_NS


def test_epoch_not_listed_on_the_day_is_not_expected() -> None:
    expected = {item.key.symbol for item in _sync().expected}
    assert "LUNAUSDT" not in expected
    assert "FUTUSDT" not in expected
    # The day is half open: ending at its start or starting at the next day is outside it.
    edge = (
        _epoch("ends-at-start", "BTCUSDT", 0, D_NS),
        _epoch("next-day", "ETHUSDT", D_NS + DAY_NS, None),
        _epoch("last-instant", "SOLUSDT", D_NS + DAY_NS - 1, None),
    )
    result = _sync((), epochs=edge)
    assert {item.key.symbol for item in result.expected} == {"SOLUSDT"}
    assert result.plan is None
    assert result.plan_hash is None
    assert (result.file_count, result.total_bytes) == (0, 0)
    assert len(result.missing) == 2 * len(DailyDataset)


def test_two_epochs_of_one_instrument_in_the_day_share_one_expected_file() -> None:
    epochs = (
        _epoch("srm-a", "SRMUSDT", 0, D_NS + HOUR_NS),
        _epoch("srm-b", "SRMUSDT", D_NS + 2 * HOUR_NS, None),
    )
    result = _sync((), epochs=epochs)
    assert len(result.expected) == len(DailyDataset)
    assert all(item.epoch_ids == ("srm-a", "srm-b") for item in result.expected)


def test_missing_and_unexpected_files() -> None:
    control_unexpected_file_is_reported_and_not_planned()
    result = _sync()
    assert result.missing == MISSING
    assert HALF_LISTED not in _planned(result)
    assert ORPHAN_CHECKSUM + ".CHECKSUM" not in result.unexpected
    assert STRAY in result.unexpected
    assert not set(result.missing) & set(result.unexpected)


def test_republished_file_keeps_the_old_row() -> None:
    control_republished_file_keeps_the_old_row()
    old_btc, same_eth, _old_mark, same_size_index = _prior_versions()
    assert _sync(prior_files=(same_eth,)).republished == ()
    # Against a ManifestFile only the size is comparable: a same-size row is no new version.
    assert _sync(prior_manifest=(same_size_index,)).republished == ()
    current = next(item for item in _download(_sync()).files if item.relative_path == BTC_KLINES)
    # A key whose current version equals any one of its prior versions is not new.
    assert _sync(prior_files=(old_btc, current)).republished == ()
    older = old_btc.model_copy(update={"last_modified_ms": T0 - 2 * 86_400_000})
    first = _sync(prior_files=(old_btc, older))
    again = _sync(prior_files=(older, old_btc))
    assert first == again
    assert first.republished[0].previous_plan_files in ((old_btc, older), (older, old_btc))
    assert first.republished[0].current == current
    assert first.plan == _sync().plan


def test_prior_plan_file_is_the_evidence_when_its_key_has_one() -> None:
    control_same_size_row_does_not_hide_a_new_last_modified()
    current, old_plan, imported = _same_size_republish()
    # The current PlanFile is known: not new, whatever its rows say, size-equal or not.
    older_row = imported.model_copy(update={"size_bytes": current.size_bytes + 5})
    row_sets: tuple[tuple[ManifestFile, ...], ...] = (
        (imported,),
        (older_row,),
        (imported, older_row),
    )
    for rows in row_sets:
        assert _sync(prior_files=(current,), prior_manifest=rows).republished == (), rows
    # Without a prior PlanFile the key falls back to its rows, by size alone.
    assert _sync(prior_manifest=(imported,)).republished == ()
    fallback = _sync(prior_manifest=(older_row,)).republished
    assert tuple(item.relative_path for item in fallback) == (BTC_KLINES,)
    # A same-size row of another key is that key's evidence only, never this key's.
    mark = next(item for item in _download(_sync()).files if item.relative_path == BTC_MARK)
    only_plan = _sync(prior_files=(old_plan,), prior_manifest=(_importer_shaped(mark),))
    assert tuple(item.relative_path for item in only_plan.republished) == (BTC_KLINES,)
    assert only_plan.republished[0].previous_manifest_files == ()


def test_budget_refusal() -> None:
    control_budget_over_limit_is_refused()
    result = _sync()
    assert result.file_count == len(PLANNED)
    planned_names = {*PLANNED, *(p + ".CHECKSUM" for p in PLANNED)}
    assert result.total_bytes == sum(r.size_bytes for r in LISTING if r.key in planned_names)
    assert result.total_bytes == _download(result).total_bytes
    for bad in (0, -1, True):
        assert _refused(_sync, max_file_count=bad), bad
        assert _refused(_sync, max_bytes=bad), bad
    assert _refused(plan_daily_sync, **_kwargs(max_bytes=1.5))


def test_plan_hash_is_invariant_under_listing_order() -> None:
    reference = _sync()
    orders = (
        *(LISTING[k:] + LISTING[:k] for k in (1, 3, 7)),
        tuple(reversed(LISTING)),
        LISTING[1::2] + LISTING[::2],
    )
    for rows in orders:
        assert rows != LISTING
        shuffled = _sync(rows)
        assert shuffled == reference
        assert shuffled.plan_hash == reference.plan_hash
    position = next(i for i, row in enumerate(LISTING) if row.key == BTC_KLINES)
    changed = list(LISTING)
    changed[position] = replace(LISTING[position], last_modified_ms=T0 + 999)
    assert _sync(tuple(changed)).plan_hash != reference.plan_hash


def test_plan_hash_still_goes_through_the_existing_approval() -> None:
    result = _sync()
    plan = _download(result)
    assert result.plan_hash == plan.plan_hash
    member = plan.files[0]
    assert require_in_plan(plan.plan_hash, plan, member) == member
    with pytest.raises(PlanError):
        require_in_plan("0" * 64, plan, member)
    tree = ast.parse(inspect.getsource(sync_module))
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    names |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    names |= {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    assert not names & {"ApprovedPlan", "require_in_plan"}


def test_non_ascii_symbol_uses_explicit_utf8_and_ascii_canonical_bytes() -> None:
    result = _sync()
    raw = U_KLINES.encode("utf-8")
    assert not raw.isascii()
    assert raw.decode("utf-8") == U_KLINES
    assert parse_archive_path(U_KLINES).key.symbol == NON_ASCII_SYMBOL
    assert U_KLINES in _planned(result)
    expected = next(item for item in result.expected if item.relative_path == U_KLINES)
    assert expected.key == InstrumentKey(ContractVenue.USD_M, NON_ASCII_SYMBOL)
    data = _download(result).canonical_bytes()
    assert data.isascii()
    assert "\\u5e01\\u5b89\\u4eba\\u751fUSDT".encode("ascii") in data
    assert DownloadPlan.from_bytes(data) == result.plan


def test_malformed_inputs_are_refused() -> None:
    for day in (D_NS + 1, -DAY_NS, True, float(D_NS), None):
        assert _refused(plan_daily_sync, **_kwargs(day_start_ns=day)), day
    for base in ("two tokens", "", 7):
        assert _refused(plan_daily_sync, **_kwargs(base_location=base)), base
        assert _refused(plan_daily_sync, **_kwargs(base_location=base, listing=())), base
    assert _refused(plan_daily_sync, **_kwargs(manifest=object()))
    assert _refused(_sync, list(LISTING))
    assert _refused(_sync, (*LISTING, LISTING[0]))
    assert _refused(_sync, (*LISTING, ("k", 1, 1)))
    stray_position = len(LISTING) - 1
    assert LISTING[stray_position].key == STRAY
    for field, value in (
        ("size_bytes", 0),
        ("size_bytes", -1),
        ("size_bytes", True),
        ("last_modified_ms", -1),
        ("key", ""),
    ):
        rows = list(LISTING)
        changes: dict[str, Any] = {field: value}
        rows[stray_position] = replace(LISTING[stray_position], **changes)
        # Even a row outside the expected set is typed DATA: malformed refuses the day.
        assert _refused(_sync, tuple(rows)), (field, value)
    oversized = [
        replace(row, size_bytes=1025) if row.key == BTC_KLINES + ".CHECKSUM" else row
        for row in LISTING
    ]
    assert _refused(_sync, tuple(oversized))
    assert _refused(plan_daily_sync, **_kwargs(prior_files=[]))
    assert _refused(plan_daily_sync, **_kwargs(prior_manifest=(object(),)))
    assert _refused(plan_daily_sync, **_kwargs(prior_files=(LISTING[0],)))


def test_key_builder_is_checked_not_trusted() -> None:
    control_key_builder_must_name_the_days_own_file()

    def checksum_name(key: InstrumentKey, dataset: DailyDataset, day: date) -> str:
        return build_key(key, dataset, day) + ".CHECKSUM"

    def outside(_key: InstrumentKey, _dataset: DailyDataset, _day: date) -> str:
        return "data/spot/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2024-03-10.zip"

    def no_route(_key: InstrumentKey, _dataset: DailyDataset, _day: date) -> str:
        raise ValueError("no daily route")

    def not_text(_key: InstrumentKey, _dataset: DailyDataset, _day: date) -> object:
        return 7

    for builder in (checksum_name, outside, no_route, not_text):
        assert _refused(plan_daily_sync, **_kwargs(build_key=builder)), builder

    def ignores_segment(key: InstrumentKey, dataset: DailyDataset, day: date) -> str:
        return build_key(InstrumentKey(ContractVenue.USD_M, key.symbol), dataset, day)

    twins = (
        _epoch("btc-um", "BTCUSDT", 0, None),
        _epoch("btc-cm", "BTCUSDT", 0, None, ContractVenue.COIN_M),
    )
    assert _sync((), epochs=twins).expected
    collide = _kwargs(manifest=_manifest(twins), listing=(), build_key=ignores_segment)
    assert _refused(plan_daily_sync, **collide)


# --- mutants: each replaces one rule of the planner and must turn its control RED --------------


def test_mutant_dropping_delisted_epochs_turns_the_expected_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_expected_set_keeps_delisted_and_settling_epochs()
    original = sync_module._listed_during

    def drop_delisted(
        manifest: DataManifest, day_start_ns: int
    ) -> tuple[str, tuple[InstrumentEpoch, ...]]:
        found, epochs = original(manifest, day_start_ns)
        return found, tuple(x for x in epochs if x.listed_to_ns is None)

    monkeypatch.setattr(sync_module, "_listed_during", drop_delisted)
    with pytest.raises(AssertionError):
        control_expected_set_keeps_delisted_and_settling_epochs()


def test_mutant_filtering_by_todays_volume_turns_the_expected_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_expected_set_keeps_delisted_and_settling_epochs()
    original = sync_module._listed_during

    def by_volume(
        manifest: DataManifest, day_start_ns: int
    ) -> tuple[str, tuple[InstrumentEpoch, ...]]:
        found, epochs = original(manifest, day_start_ns)
        return found, tuple(x for x in epochs if TODAY_VOLUME[x.key.symbol] > 0)

    monkeypatch.setattr(sync_module, "_listed_during", by_volume)
    with pytest.raises(AssertionError):
        control_expected_set_keeps_delisted_and_settling_epochs()


def test_mutant_planning_unexpected_files_turns_the_unexpected_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_unexpected_file_is_reported_and_not_planned()

    def plan_every_listed_pair(
        rows: dict[str, ListingRow], _expected: tuple[ExpectedFile, ...]
    ) -> tuple[ListingRow, ...]:
        return tuple(
            row
            for key in sorted(rows)
            if key + ".CHECKSUM" in rows
            for row in (rows[key], rows[key + ".CHECKSUM"])
        )

    monkeypatch.setattr(sync_module, "_planned_rows", plan_every_listed_pair)
    with pytest.raises(AssertionError):
        control_unexpected_file_is_reported_and_not_planned()


def test_mutant_deduplicating_republished_files_by_key_turns_the_republish_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_republished_file_keeps_the_old_row()
    monkeypatch.setattr(sync_module, "_same_version", lambda _prior, _current: True)
    with pytest.raises(AssertionError):
        control_republished_file_keeps_the_old_row()


def test_mutant_any_prior_matching_turns_the_same_size_republish_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_same_size_row_does_not_hide_a_new_last_modified()

    def any_prior_matches(
        current: PlanFile, old_plans: tuple[PlanFile, ...], old_rows: tuple[ManifestFile, ...]
    ) -> bool:
        previous: tuple[PlanFile | ManifestFile, ...] = (*old_plans, *old_rows)
        return bool(previous) and not any(
            sync_module._same_version(item, current) for item in previous
        )

    monkeypatch.setattr(sync_module, "_is_new_version", any_prior_matches)
    # The one-kind-per-key control cannot tell the two rules apart; the new control can.
    control_republished_file_keeps_the_old_row()
    with pytest.raises(AssertionError):
        control_same_size_row_does_not_hide_a_new_last_modified()


def test_mutant_skipping_the_budget_check_turns_the_budget_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_budget_over_limit_is_refused()
    monkeypatch.setattr(sync_module, "_within_budget", lambda *_args: True)
    with pytest.raises(AssertionError):
        control_budget_over_limit_is_refused()


def test_mutant_trusting_the_key_builder_turns_the_builder_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_key_builder_must_name_the_days_own_file()
    monkeypatch.setattr(sync_module, "_binds_day", lambda *_args: True)
    with pytest.raises(AssertionError):
        control_key_builder_must_name_the_days_own_file()
