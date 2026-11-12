"""BT6 nightly daily-archive sync planner over synthetic manifests and listings.

Every epoch, listing row, size and LastModified here is synthetic DATA, never a captured
archive listing; no fetch, file or clock is used. The real BT2 grammar is injected through a
small adapter (labdata cannot import it), exactly as a composition root would.
"""

import random
from collections.abc import Callable
from datetime import date
from decimal import Decimal

import pytest

from trader.adapters.binance.archive_paths import (
    ArchiveFrequency,
    ArchiveKind,
    ArchivePath,
    parse_archive_path,
)
from trader.labdata import sync as sync_module
from trader.labdata.plan import DownloadPlan, ListingRow, PlanFile, require_in_plan
from trader.labdata.sync import (
    DAY_NS,
    DailyDataset,
    SyncError,
    SyncPlan,
    plan_daily_sync,
)
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile
from trader_domain.venues import InstrumentKey

BASE = "archive-base-token"
NON_ASCII_SYMBOL = "币安人生USDT"
SYNC_DAY = date(2024, 3, 10)
D_NS = (SYNC_DAY - date(1970, 1, 1)).days * DAY_NS
HOUR_NS = DAY_NS // 24
T0 = 1_710_115_200_000
CHECKSUM_BYTES = 90
BIG = 10**12
# Synthetic "today's volume": the planner must never consult anything like it.
TODAY_VOLUME = {
    "BTCUSDT": 9,
    "ETHUSD_PERP": 7,
    NON_ASCII_SYMBOL: 3,
    "NEWUSDT": 1,
    "SRMUSDT": 0,
    "OMGUSDT": 0,
}


def _build_key(key: InstrumentKey, dataset: DailyDataset, day: date) -> str:
    return ArchivePath(
        key, ArchiveKind(dataset.value), ArchiveFrequency.DAILY, day, Timeframe.M1
    ).relative_path


def _epoch(
    name: str,
    symbol: str,
    start: int,
    end: int | None,
    segment: ContractVenue = ContractVenue.USD_M,
) -> InstrumentEpoch:
    return InstrumentEpoch(
        key=InstrumentKey(segment, symbol),
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id=name,
        listed_from_ns=start,
        listed_to_ns=end,
        contract_multiplier=Decimal(1),
        source_ref="synthetic-history-only",
        source_sha256="a" * 64,
    )


EPOCHS = (
    _epoch("btc", "BTCUSDT", 0, None),
    _epoch("eth-inverse", "ETHUSD_PERP", 0, None, ContractVenue.COIN_M),
    _epoch("srm-delisted", "SRMUSDT", 0, D_NS + 6 * HOUR_NS),
    _epoch("omg-settling", "OMGUSDT", 0, D_NS + 30 * DAY_NS),
    _epoch("luna-gone", "LUNAUSDT", 0, D_NS),
    _epoch("new-late", "NEWUSDT", D_NS + 12 * HOUR_NS, None),
    _epoch("future", "FUTUSDT", D_NS + DAY_NS, None),
    _epoch("non-ascii", NON_ASCII_SYMBOL, 0, None),
)
EXPECTED_EPOCHS = ("btc", "eth-inverse", "new-late", "non-ascii", "omg-settling", "srm-delisted")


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


def _path(symbol: str, dataset: DailyDataset, segment: ContractVenue = ContractVenue.USD_M) -> str:
    return _build_key(InstrumentKey(segment, symbol), dataset, SYNC_DAY)


EXPECTED_PATHS = tuple(
    sorted(
        _path(epoch.key.symbol, dataset, epoch.key.segment)
        for epoch in EPOCHS
        if epoch.epoch_id in EXPECTED_EPOCHS
        for dataset in DailyDataset
    )
)
MISSING_PAIR = _path("OMGUSDT", DailyDataset.INDEX_KLINES)
HALF_LISTED = _path("NEWUSDT", DailyDataset.MARK_KLINES)
UNEXPECTED_PATHS = (
    _path("XYZUSDT", DailyDataset.KLINES),
    _path("LUNAUSDT", DailyDataset.KLINES),
)


def _pair(path: str, size: int, modified: int = T0) -> tuple[ListingRow, ListingRow]:
    return (
        ListingRow(path, size, modified),
        ListingRow(path + ".CHECKSUM", CHECKSUM_BYTES, modified + 1),
    )


def _listing() -> tuple[ListingRow, ...]:
    rows: list[ListingRow] = []
    for index, path in enumerate(EXPECTED_PATHS):
        if path == MISSING_PAIR:
            continue
        data, checksum = _pair(path, 1000 + index)
        rows.append(data)
        if path != HALF_LISTED:
            rows.append(checksum)
    for index, path in enumerate(UNEXPECTED_PATHS):
        rows.extend(_pair(path, 500 + index))
    return tuple(rows)


LISTING = _listing()
PLANNED_PATHS = tuple(p for p in EXPECTED_PATHS if p not in {MISSING_PAIR, HALF_LISTED})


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
        build_key=_build_key,
        parse=parse_archive_path,
        prior_files=prior_files,
        prior_manifest=prior_manifest,
        max_file_count=max_file_count,
        max_bytes=max_bytes,
    )


def _refused(action: Callable[..., object], *arguments: object, **options: object) -> bool:
    """True only for the planner's own refusal; any other outcome is not a refusal."""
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


# --- controls: each runs the planner on concrete input; each has a mutant below -----------------


def control_expected_set_keeps_delisted_and_settling_epochs() -> None:
    result = _sync()
    assert tuple(item.relative_path for item in result.expected) == EXPECTED_PATHS
    assert len(result.expected) == len(EXPECTED_EPOCHS) * len(DailyDataset)
    ids = {epoch_id for item in result.expected for epoch_id in item.epoch_ids}
    assert ids == set(EXPECTED_EPOCHS)
    golden = {
        "data/futures/um/daily/klines/SRMUSDT/1m/SRMUSDT-1m-2024-03-10.zip",
        "data/futures/um/daily/markPriceKlines/SRMUSDT/1m/SRMUSDT-1m-2024-03-10.zip",
        "data/futures/um/daily/indexPriceKlines/OMGUSDT/1m/OMGUSDT-1m-2024-03-10.zip",
        "data/futures/cm/daily/klines/ETHUSD_PERP/1m/ETHUSD_PERP-1m-2024-03-10.zip",
        "data/futures/um/daily/klines/NEWUSDT/1m/NEWUSDT-1m-2024-03-10.zip",
    }
    assert golden <= {item.relative_path for item in result.expected}
    assert MISSING_PAIR in result.missing


def control_unexpected_file_is_reported_and_not_planned() -> None:
    result = _sync()
    expected_names = {
        name for item in result.expected for name in (item.relative_path, item.checksum_path)
    }
    assert result.unexpected == tuple(
        sorted((*UNEXPECTED_PATHS, *(p + ".CHECKSUM" for p in UNEXPECTED_PATHS)))
    )
    assert not set(result.unexpected) & expected_names
    assert _planned(result) == PLANNED_PATHS
    assert not set(_planned(result)) & set(UNEXPECTED_PATHS)


def _prior_versions() -> tuple[PlanFile, PlanFile]:
    current = _download(_sync())
    btc = next(item for item in current.files if "/klines/BTCUSDT/" in item.relative_path)
    eth = next(item for item in current.files if "/klines/ETHUSD_PERP/" in item.relative_path)
    old_btc = btc.model_copy(update={"last_modified_ms": T0 - 86_400_000, "size_bytes": 7})
    return old_btc, eth


def control_republished_file_keeps_the_old_row() -> None:
    old_btc, same_eth = _prior_versions()
    mark = _path("BTCUSDT", DailyDataset.MARK_KLINES)
    index = _path("BTCUSDT", DailyDataset.INDEX_KLINES)
    by_size = {item.relative_path: item.size_bytes for item in _download(_sync()).files}
    old_mark = ManifestFile(
        name=mark,
        sha256="d" * 64,
        size_bytes=by_size[mark] + 3,
        epoch_ids=("btc",),
        start_ns=D_NS,
        end_ns=D_NS + DAY_NS,
    )
    same_index = old_mark.model_copy(update={"name": index, "size_bytes": by_size[index]})
    result = _sync(prior_files=(old_btc, same_eth), prior_manifest=(old_mark, same_index))
    found = {item.relative_path: item for item in result.republished}
    assert set(found) == {old_btc.relative_path, mark}
    assert found[old_btc.relative_path].previous == (old_btc,)
    assert found[mark].previous == (old_mark,)
    assert found[old_btc.relative_path].current != old_btc
    assert found[old_btc.relative_path].current in _download(result).files
    assert old_btc.last_modified_ms == T0 - 86_400_000


def control_budget_over_limit_is_refused() -> None:
    result = _sync()
    assert result.file_count == 2 * len(PLANNED_PATHS)
    assert result.total_bytes == _download(result).total_bytes
    exact = _sync(max_file_count=result.file_count, max_bytes=result.total_bytes)
    assert exact.plan_hash == result.plan_hash
    assert _refused(_sync, max_file_count=result.file_count - 1)
    assert _refused(_sync, max_bytes=result.total_bytes - 1)


def test_expected_set_golden_for_a_small_universe() -> None:
    control_expected_set_keeps_delisted_and_settling_epochs()
    result = _sync()
    by_path = {item.relative_path: item for item in result.expected}
    srm = by_path[_path("SRMUSDT", DailyDataset.KLINES)]
    assert srm.epoch_ids == ("srm-delisted",)
    assert srm.checksum_path == srm.relative_path + ".CHECKSUM"
    assert srm.dataset is DailyDataset.KLINES
    assert result.manifest_hash == _manifest().data_manifest_hash
    assert result.day_start_ns == D_NS


def test_epoch_not_listed_on_the_day_is_not_expected() -> None:
    expected = {item.relative_path for item in _sync().expected}
    for symbol in ("LUNAUSDT", "FUTUSDT"):
        for dataset in DailyDataset:
            assert _path(symbol, dataset) not in expected
    # The day boundaries are half open: ending at D or starting at D+1 day is outside D.
    edge = (
        _epoch("btc", "BTCUSDT", 0, D_NS),
        _epoch("eth", "ETHUSDT", D_NS + DAY_NS, None),
        _epoch("sol", "SOLUSDT", D_NS + DAY_NS - 1, None),
    )
    result = _sync((), epochs=edge)
    assert {item.key.symbol for item in result.expected} == {"SOLUSDT"}
    assert result.plan is None
    assert result.file_count == 0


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
    assert result.missing == tuple(
        sorted((HALF_LISTED + ".CHECKSUM", MISSING_PAIR, MISSING_PAIR + ".CHECKSUM"))
    )
    assert HALF_LISTED not in _planned(result)


def test_republished_file_keeps_the_old_row() -> None:
    control_republished_file_keeps_the_old_row()
    old_btc, same_eth = _prior_versions()
    assert _sync(prior_files=(same_eth,)).republished == ()
    # A key whose current record equals any one of its prior versions is not new.
    first = _sync(prior_files=(old_btc, same_eth))
    current_btc = next(r for r in first.republished if r.relative_path == old_btc.relative_path)
    again = _sync(prior_files=(old_btc, current_btc.current))
    assert old_btc.relative_path not in {r.relative_path for r in again.republished}


def test_budget_refusal() -> None:
    control_budget_over_limit_is_refused()
    for bad in (0, -1, True, 1.5):
        assert _refused(_sync, max_file_count=bad)
        assert _refused(_sync, max_bytes=bad)


def test_plan_hash_is_invariant_under_listing_order() -> None:
    reference = _sync()
    rng = random.Random(6)  # noqa: S311 - a fixed test permutation, not a secret
    for _ in range(6):
        rows = list(LISTING)
        rng.shuffle(rows)
        shuffled = _sync(tuple(rows))
        assert shuffled == reference
        assert shuffled.plan_hash == reference.plan_hash
    assert _sync(tuple(reversed(LISTING))).plan_hash == reference.plan_hash


def test_plan_hash_still_goes_through_the_existing_approval() -> None:
    result = _sync()
    assert result.plan is not None
    assert result.plan_hash is not None
    member = result.plan.files[0]
    assert require_in_plan(result.plan_hash, result.plan, member) == member
    assert not hasattr(sync_module, "ApprovedPlan")
    assert not hasattr(sync_module, "require_in_plan")


def test_non_ascii_symbol_uses_explicit_utf8_and_ascii_canonical_bytes() -> None:
    result = _sync()
    path = _path(NON_ASCII_SYMBOL, DailyDataset.KLINES)
    raw = path.encode("utf-8")
    assert not raw.isascii()
    assert raw.decode("utf-8") == path
    assert path in _planned(result)
    data = _download(result).canonical_bytes()
    assert data.isascii()
    assert "\\u5e01\\u5b89\\u4eba\\u751fUSDT".encode("ascii") in data


def test_malformed_inputs_are_refused() -> None:
    for day in (D_NS + 1, -DAY_NS, True, float(D_NS)):
        assert _refused(
            plan_daily_sync,
            day_start_ns=day,
            manifest=_manifest(),
            listing=LISTING,
            base_location=BASE,
            build_key=_build_key,
            parse=parse_archive_path,
            max_file_count=BIG,
            max_bytes=BIG,
        ), day
    assert _refused(_sync, list(LISTING))
    assert _refused(_sync, (*LISTING, LISTING[0]))
    assert _refused(_sync, (*LISTING, ("k", 1, 1)))
    assert _refused(_sync, prior_files=[])
    assert _refused(_sync, prior_manifest=(object(),))
    bad_size = list(LISTING)
    bad_size[0] = ListingRow(bad_size[0].key, 0, T0)
    assert _refused(_sync, tuple(bad_size))


def test_key_builder_is_checked_not_trusted() -> None:
    def foreign(_key: InstrumentKey, _dataset: DailyDataset, _day: date) -> str:
        return "data/futures/um/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2024-03-10.zip.CHECKSUM"

    def outside(_key: InstrumentKey, _dataset: DailyDataset, _day: date) -> str:
        return "data/spot/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2024-03-10.zip"

    def collide(_key: InstrumentKey, dataset: DailyDataset, day: date) -> str:
        return _build_key(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), dataset, day)

    for builder in (foreign, outside, collide):
        assert _refused(
            plan_daily_sync,
            day_start_ns=D_NS,
            manifest=_manifest(),
            listing=LISTING,
            base_location=BASE,
            build_key=builder,
            parse=parse_archive_path,
            max_file_count=BIG,
            max_bytes=BIG,
        ), builder.__name__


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
        return found, tuple(x for x in epochs if TODAY_VOLUME.get(x.key.symbol, 0) > 0)

    monkeypatch.setattr(sync_module, "_listed_during", by_volume)
    with pytest.raises(AssertionError):
        control_expected_set_keeps_delisted_and_settling_epochs()


def test_mutant_planning_unexpected_files_turns_the_unexpected_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_unexpected_file_is_reported_and_not_planned()

    def plan_everything_complete(
        rows: dict[str, ListingRow], _expected: object
    ) -> tuple[ListingRow, ...]:
        return tuple(
            row
            for key, row in rows.items()
            if (key.removesuffix(".CHECKSUM") in rows)
            and (key.removesuffix(".CHECKSUM") + ".CHECKSUM" in rows)
        )

    monkeypatch.setattr(sync_module, "_planned_rows", plan_everything_complete)
    with pytest.raises(AssertionError):
        control_unexpected_file_is_reported_and_not_planned()


def test_mutant_deduplicating_republished_files_turns_the_republish_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_republished_file_keeps_the_old_row()
    monkeypatch.setattr(sync_module, "_republished", lambda _plan, _priors: ())
    with pytest.raises(AssertionError):
        control_republished_file_keeps_the_old_row()


def test_mutant_skipping_the_budget_check_turns_the_budget_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_budget_over_limit_is_refused()
    monkeypatch.setattr(sync_module, "_within_budget", lambda *_args: True)
    with pytest.raises(AssertionError):
        control_budget_over_limit_is_refused()
