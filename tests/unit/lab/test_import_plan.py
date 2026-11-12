"""BT5 pure part: DownloadPlan over a synthetic listing and the real BT2 name grammar.

The listing rows, sizes and LastModified values are synthetic DATA, never a captured
archive listing; no fetch, file or clock is used. The base location is an opaque token.
"""

import random
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from trader.adapters.binance.archive_paths import (
    ArchiveFrequency,
    ArchiveKind,
    ArchivePath,
    parse_archive_path,
)
from trader.labdata import plan as plan_module
from trader.labdata.plan import (
    ApprovedPlan,
    ArchiveName,
    DownloadPlan,
    ListingRow,
    PlanError,
    PlanFile,
    build_plan,
    require_in_plan,
)
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import InstrumentKey

BASE = "archive-base-token"
NON_ASCII_SYMBOL = "\u5e01\u5b89\u4eba\u751fUSDT"
T0 = 1_700_000_000_000


def _path(
    symbol: str,
    month: int,
    *,
    kind: ArchiveKind = ArchiveKind.KLINES,
    segment: ContractVenue = ContractVenue.USD_M,
) -> str:
    timeframe = Timeframe.M1 if kind is not ArchiveKind.FUNDING_RATE else None
    return ArchivePath(
        InstrumentKey(segment, symbol),
        kind,
        ArchiveFrequency.MONTHLY,
        date(2024, month, 1),
        timeframe,
    ).relative_path


def _pair(path: str, size: int, modified: int = T0) -> tuple[ListingRow, ListingRow]:
    return (
        ListingRow(path, size, modified),
        ListingRow(path + ".CHECKSUM", 90, modified + 1),
    )


PATHS = (
    _path("BTCUSDT", 1),
    _path("BTCUSDT", 2),
    _path("ETHUSD_PERP", 1, segment=ContractVenue.COIN_M),
    _path("BTCUSDT", 1, kind=ArchiveKind.FUNDING_RATE),
    _path(NON_ASCII_SYMBOL, 3, kind=ArchiveKind.MARK_KLINES),
)
LISTING = tuple(row for index, path in enumerate(PATHS) for row in _pair(path, 1000 + index))
STRAYS = (
    "data/futures/um/monthly/klines/BTCUSDT/1m/part-00000.zip",
    (
        "data/futures/um/monthly/klines/__HIVE_DEFAULT_PARTITION__/1m/"
        "__HIVE_DEFAULT_PARTITION__-1m-2024-01.zip"
    ),
    "data/futures/um/monthly/trades/BTCUSDT/BTCUSDT-trades-2024-01.zip",
    "data/spot/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2024-01.zip",
    "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2024-01.csv",
    "data/futures/um/monthly/klines/BTCUSDT/1m/../1m/BTCUSDT-1m-2024-01.zip",
)


def _plan(listing: tuple[ListingRow, ...] = LISTING) -> DownloadPlan:
    return build_plan(BASE, listing, parse_archive_path)


def _refused(action: Callable[..., object], *arguments: object) -> bool:
    """True only for the plan's own refusal; any other outcome is reported as not refused."""
    try:
        action(*arguments)
    except PlanError:
        return True
    return False


# --- controls: each runs its subject on concrete input; each has a mutant below -----------------


def control_hash_is_independent_of_listing_order() -> None:
    reference = _plan()
    rng = random.Random(12)  # noqa: S311 - a fixed test permutation, not a secret
    for _ in range(8):
        rows = list(LISTING)
        rng.shuffle(rows)
        assert tuple(rows) != LISTING
        shuffled = _plan(tuple(rows))
        assert shuffled == reference
        assert shuffled.plan_hash == reference.plan_hash
    assert _plan(tuple(reversed(LISTING))).plan_hash == reference.plan_hash


def control_stray_file_is_refused(strays: tuple[str, ...] = STRAYS) -> None:
    assert strays
    for stray in strays:
        assert _refused(_plan, (*LISTING, *_pair(stray, 5))), stray


def control_file_outside_the_approved_plan_is_refused() -> None:
    approved = _plan()
    outside = _plan((*LISTING, *_pair(_path("SOLUSDT", 4), 77))).files
    extra = next(item for item in outside if item.relative_path not in set(PATHS))
    assert _refused(require_in_plan, approved.plan_hash, approved, extra)
    republished = approved.files[0].model_copy(
        update={"last_modified_ms": approved.files[0].last_modified_ms + 1}
    )
    assert _refused(require_in_plan, approved.plan_hash, approved, republished)


def test_plan_is_deterministic_under_listing_permutation() -> None:
    control_hash_is_independent_of_listing_order()
    plan = _plan()
    assert tuple(item.relative_path for item in plan.files) == tuple(sorted(PATHS))
    assert len(plan.plan_hash) == 64
    assert plan.plan_hash == _plan().plan_hash


def test_stray_and_unknown_names_are_refused() -> None:
    control_stray_file_is_refused()
    for stray in STRAYS:
        assert _refused(_plan, _pair(stray, 5)), stray


def test_unapproved_file_and_foreign_plan_hash_are_refused() -> None:
    control_file_outside_the_approved_plan_is_refused()
    approved = _plan()
    member = approved.files[2]
    returned = require_in_plan(approved.plan_hash, approved, member.model_copy())
    assert returned == member
    assert ApprovedPlan(approved.plan_hash, approved).plan == approved
    other = _plan((*LISTING, *_pair(_path("SOLUSDT", 4), 77)))
    assert other.plan_hash != approved.plan_hash
    assert _refused(require_in_plan, approved.plan_hash, other, member)
    assert _refused(require_in_plan, other.plan_hash, approved, member)
    for bad in ("", approved.plan_hash.upper(), approved.plan_hash[:-1], "g" * 64, None, 7):
        assert _refused(require_in_plan, bad, approved, member), bad
    assert _refused(require_in_plan, approved.plan_hash, approved, PATHS[0])
    assert _refused(require_in_plan, approved.plan_hash, object(), member)


def test_missing_checksum_and_orphan_checksum_are_refused() -> None:
    for index in range(0, len(LISTING), 2):
        data_row, checksum_row = LISTING[index], LISTING[index + 1]
        without_checksum = tuple(row for row in LISTING if row is not checksum_row)
        without_data = tuple(row for row in LISTING if row is not data_row)
        assert _refused(_plan, without_checksum), data_row.key
        assert _refused(_plan, without_data), checksum_row.key
    assert _refused(_plan, ())


def test_duplicate_keys_and_bad_sizes_or_times_are_refused() -> None:
    assert _refused(_plan, (*LISTING, LISTING[0]))
    assert _refused(_plan, (*LISTING, replace(LISTING[1], size_bytes=91)))
    for position in (0, 1):
        for field, value in (
            ("size_bytes", 0),
            ("size_bytes", -1),
            ("size_bytes", True),
            ("size_bytes", "1000"),
            ("last_modified_ms", -1),
            ("last_modified_ms", 1.5),
            ("key", 5),
            ("key", ""),
        ):
            rows: list[object] = list(LISTING)
            fields: dict[str, Any] = {
                name: getattr(LISTING[position], name)
                for name in ("key", "size_bytes", "last_modified_ms")
            }
            fields[field] = value
            rows[position] = ListingRow(**fields)
            assert _refused(_plan, tuple(rows)), (position, field, value)
    assert _refused(_plan, list(LISTING))
    assert _refused(_plan, (*LISTING, ("k", 1, 1)))
    oversized = (ListingRow(PATHS[0], 10, T0), ListingRow(PATHS[0] + ".CHECKSUM", 1025, T0))
    with pytest.raises(ValidationError):
        _plan(oversized)


def test_republished_file_changes_the_plan_hash() -> None:
    reference = _plan().plan_hash
    seen = {reference}
    for position in range(len(LISTING)):
        for field in ("size_bytes", "last_modified_ms"):
            rows = list(LISTING)
            rows[position] = replace(rows[position], **{field: getattr(rows[position], field) + 1})
            changed = _plan(tuple(rows)).plan_hash
            assert changed not in seen, (position, field)
            seen.add(changed)
    assert build_plan(BASE + "-2", LISTING, parse_archive_path).plan_hash not in seen


def test_non_ascii_symbol_round_trips_through_canonical_ascii_bytes() -> None:
    plan = _plan()
    item = next(item for item in plan.files if NON_ASCII_SYMBOL in item.relative_path)
    assert item.name.startswith(NON_ASCII_SYMBOL)
    assert parse_archive_path(item.relative_path).key.symbol == NON_ASCII_SYMBOL
    data = plan.canonical_bytes()
    assert data.isascii()
    assert "\\u5e01\\u5b89\\u4eba\\u751fUSDT".encode("ascii") in data
    restored = DownloadPlan.from_bytes(data)
    assert restored == plan
    assert restored.plan_hash == plan.plan_hash
    assert require_in_plan(plan.plan_hash, restored, item) == item


def test_plan_files_bind_names_checksums_and_stage_totals() -> None:
    plan = _plan()
    assert plan.base_location == BASE
    assert plan.file_count == len(PATHS)
    assert plan.data_bytes == sum(1000 + index for index in range(len(PATHS)))
    assert plan.checksum_bytes == 90 * len(PATHS)
    assert plan.total_bytes == plan.data_bytes + plan.checksum_bytes
    by_path = {item.relative_path: item for item in plan.files}
    for index, path in enumerate(PATHS):
        item = by_path[path]
        assert item.name == parse_archive_path(path).filename
        assert item.checksum_path == path + ".CHECKSUM"
        assert parse_archive_path(item.checksum_path).checksum is True
        assert (item.size_bytes, item.last_modified_ms) == (1000 + index, T0)
        assert (item.checksum_size_bytes, item.checksum_last_modified_ms) == (90, T0 + 1)


def test_plan_models_refuse_hand_built_stray_or_unordered_records() -> None:
    plan = _plan()
    first = plan.files[0]
    for update in (
        {"checksum_path": first.relative_path + ".SHA"},
        {"name": "other.zip"},
        {"relative_path": "data/part-0.zip", "name": "part-0.zip"},
        {"size_bytes": 0},
        {"last_modified_ms": -1},
    ):
        with pytest.raises(ValidationError):
            PlanFile.model_validate({**first.model_dump(), **update})
    with pytest.raises(ValidationError):
        DownloadPlan(base_location=BASE, files=tuple(reversed(plan.files)))
    with pytest.raises(ValidationError):
        DownloadPlan(base_location=BASE, files=(first, first))
    with pytest.raises(ValidationError):
        DownloadPlan(base_location=BASE, files=())
    with pytest.raises(ValidationError):
        DownloadPlan(base_location="two tokens", files=plan.files)


def test_parser_result_must_bind_the_listed_key() -> None:
    """The injected grammar is checked, not trusted: a foreign result is refused."""
    other = parse_archive_path(PATHS[1])

    def foreign(_key: str) -> ArchiveName:
        return other

    assert _refused(build_plan, BASE, LISTING, foreign)


# --- mutants: each replaces one guard of the subject and must turn its control RED --------------


def test_mutant_accepting_a_stray_file_turns_the_stray_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Anything:
        def __init__(self, key: str) -> None:
            self.relative_path = key
            self.filename = key.rsplit("/", maxsplit=1)[-1]
            self.checksum = key.endswith(".CHECKSUM")

    def accept_everything(key: str, parse: Callable[[str], ArchiveName]) -> ArchiveName:
        try:
            return parse(key)
        except ValueError:
            return _Anything(key)

    control_stray_file_is_refused()
    monkeypatch.setattr(plan_module, "_parsed", accept_everything)
    part, partition, unknown_dataset, spot, not_zip, dotted = STRAYS
    # Names only the injected grammar refuses are admitted by the mutant: the control is RED.
    for stray in (unknown_dataset, spot):
        with pytest.raises(AssertionError):
            control_stray_file_is_refused((stray,))
    # part-*, the partition marker, a non-zip suffix and a dotted path meet the plan record's
    # own second guard (lesson 46): the mutant cannot publish them; RED by that refusal.
    for stray in (part, partition, not_zip, dotted):
        with pytest.raises(ValidationError):
            control_stray_file_is_refused((stray,))
    with pytest.raises((AssertionError, ValidationError)):
        control_stray_file_is_refused()


def test_mutant_keeping_input_order_turns_the_determinism_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_hash_is_independent_of_listing_order()
    monkeypatch.setattr(plan_module, "_canonical_order", lambda files: files)
    # The plan's own lexical-order validator is the second guard: the mutant cannot publish.
    with pytest.raises(ValidationError):
        control_hash_is_independent_of_listing_order()


def test_mutant_skipping_membership_turns_the_approval_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_file_outside_the_approved_plan_is_refused()
    monkeypatch.setattr(plan_module, "_is_member", lambda _index, _file: True)
    with pytest.raises(AssertionError):
        control_file_outside_the_approved_plan_is_refused()
