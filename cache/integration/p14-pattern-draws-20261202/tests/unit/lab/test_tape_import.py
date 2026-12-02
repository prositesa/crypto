"""BT3 synthetic recorder-layout contracts; no router capture or complete-market claim."""

import gzip
import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from trader.labdata import tape_import as ti
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.lab_vocab import LabLabel
from trader_domain.replay_events import (
    AvailabilityPolicy,
    FuturesStat,
    LiquidationPrint,
    ordered_events,
)
from trader_domain.venues import InstrumentKey

D = Decimal
DAY = "2026-10-20"
BASE_MS = 1792454400000
BASE_NS = BASE_MS * 1000000
END_NS = BASE_NS + 86400000000000
HASH = "a" * 64


def changed[T: BaseModel](model: T, **values: object) -> T:
    return type(model).model_validate(model.model_copy(update=values))


def epoch(
    *,
    segment: ContractVenue = ContractVenue.USD_M,
    symbol: str = "BTCUSDT",
    family: ContractFamily = ContractFamily.CRYPTO_PERPETUAL,
    identity: str = "epoch",
) -> InstrumentEpoch:
    return InstrumentEpoch(
        key=InstrumentKey(segment, symbol),
        family=family,
        epoch_id=identity,
        listed_from_ns=0,
        listed_to_ns=None,
        contract_multiplier=D(1),
        source_ref="synthetic-exchangeInfo",
        source_sha256=HASH,
    )


def importer(root: Path, *, epochs: tuple[InstrumentEpoch, ...] | None = None) -> ti.TapeImporter:
    return ti.TapeImporter(
        root,
        epochs=(epoch(),) if epochs is None else epochs,
        availability=AvailabilityPolicy(see_ns=10000000),
        clock_offset_ns=0,
    )


def frame(
    *,
    event_ms: int = BASE_MS + 2,
    received_ms: int | None = None,
    symbol: str = "BTCUSDT",
    st: int | None = 1,
) -> dict[str, Any]:
    message: dict[str, Any] = {
        "e": "forceOrder",
        "E": event_ms,
        "o": {
            "s": symbol,
            "S": "SELL",
            "o": "LIMIT",
            "f": "IOC",
            "q": "2",
            "p": "100",
            "ap": "101",
            "X": "FILLED",
            "l": "2",
            "z": "2",
            "T": event_ms - 1,
        },
    }
    if st is not None:
        message["st"] = st
    return {"rt": event_ms + 2 if received_ms is None else received_ms, "m": message}


def source(
    root: Path,
    name: str,
    kind: ti.TapeKind,
    rows: list[dict[str, Any]],
    *,
    raw: bytes | None = None,
) -> ti.TapeFile:
    data = (
        raw
        if raw is not None
        else b"".join(
            json.dumps(row, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n"
            for row in rows
        )
    )
    if name.endswith(".gz"):
        data = gzip.compress(data, mtime=0)
    path = root.joinpath(*name.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return ti.TapeFile(
        name=name, kind=kind, sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data)
    )


def test_cross_folder_financial_dedupe_keeps_raw_times_and_sample(tmp_path: Path) -> None:
    um = source(tmp_path, f"liquidations/um/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [frame()])
    cm = source(
        tmp_path,
        f"liquidations/cm/{DAY}.jsonl",
        ti.TapeKind.LIQUIDATION,
        [frame(received_ms=BASE_MS + 100)],
    )
    batch = importer(tmp_path).read_day(DAY, (cm, um), closed_before_ns=END_NS)
    assert len(batch.rows) == 1
    row = batch.rows[0]
    assert isinstance(row.event, LiquidationPrint)
    assert row.event.key.segment is ContractVenue.USD_M
    assert row.event.family is ContractFamily.CRYPTO_PERPETUAL
    assert row.event_time_ns == (BASE_MS + 2) * 1000000
    assert row.event.exchange_ns == (BASE_MS + 1) * 1000000
    assert row.received_ns == (BASE_MS + 4) * 1000000
    assert row.event.available_ns == (BASE_MS + 12) * 1000000
    assert row.labels == (LabLabel.SAMPLE,)
    assert row.source_file == um.name
    assert row.event.quantity == D(2)
    assert row.event.price == D(101)
    assert len(batch.checkpoints) == 2
    assert ti.TapeBatch.from_bytes(batch.canonical_bytes()) == batch


@pytest.mark.parametrize("style", ["root", "nested", "absent", "combined", "array"])
def test_native_symbol_type_locations_and_exchangeinfo_fallback(style: str, tmp_path: Path) -> None:
    row = frame()
    if style == "nested":
        row["m"]["o"]["st"] = row["m"].pop("st")
    elif style == "absent":
        row["m"].pop("st")
    elif style == "combined":
        row["m"] = {"stream": "!forceOrder@arr", "data": row["m"]}
    elif style == "array":
        row["m"] = [row["m"]]
    item = source(tmp_path, f"liquidations/cm/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [row])
    result = importer(tmp_path).read_day(DAY, (item,), closed_before_ns=END_NS)
    assert result.rows[0].event.key.segment is ContractVenue.USD_M


@pytest.mark.parametrize(
    ("family", "symbol"),
    [
        (ContractFamily.QUARTERLY_DELIVERY, "BTCUSDT_261225"),
        (ContractFamily.TRADIFI_PERPETUAL, "BTCUSDT"),
        (ContractFamily.COIN_M_PERPETUAL, "BTCUSDT"),
        (ContractFamily.COIN_M_DELIVERY, "BTCUSDT"),
    ],
)
def test_retired_family_metadata_cannot_become_liquidation_replay(
    family: ContractFamily, symbol: str, tmp_path: Path
) -> None:
    retired = epoch(symbol=symbol, family=family, identity="retired")
    item = source(
        tmp_path,
        f"liquidations/um/{DAY}.jsonl",
        ti.TapeKind.LIQUIDATION,
        [frame(symbol=symbol, event_ms=BASE_MS + 5)],
    )
    with pytest.raises(ti.TapeFormatError, match="crypto perpetual"):
        importer(tmp_path, epochs=(retired,)).read_day(DAY, (item,), closed_before_ns=END_NS)


def test_coin_margined_rows_are_skipped_and_a_mixed_cm_file_keeps_its_usd_m_rows(
    tmp_path: Path,
) -> None:
    # COIN-M-REMOVED-20261127: an st=2 row is excluded, never a format error.
    nested = frame(symbol="ETHUSD_PERP", st=None, event_ms=BASE_MS + 7)
    nested["m"]["o"]["st"] = 2
    item = source(
        tmp_path,
        f"liquidations/cm/{DAY}.jsonl",
        ti.TapeKind.LIQUIDATION,
        [frame(symbol="BTCUSD_PERP", st=2), frame(event_ms=BASE_MS + 5), nested],
    )
    rows = importer(tmp_path).read_day(DAY, (item,), closed_before_ns=END_NS).rows
    assert [x.event.key for x in rows] == [InstrumentKey(ContractVenue.USD_M, "BTCUSDT")]


def test_a_coin_margined_epoch_is_refused_before_reading(tmp_path: Path) -> None:
    coin = epoch(segment=ContractVenue.COIN_M, symbol="BTCUSD_PERP", identity="coin")
    with pytest.raises(ValueError, match="USD-M"):
        importer(tmp_path, epochs=(coin,))


@pytest.mark.parametrize("type_value", [None, True, "1", 0, 3])
def test_present_unknown_or_coerced_symbol_type_never_uses_the_folder(
    type_value: Any, tmp_path: Path
) -> None:
    row = frame()
    row["m"]["st"] = type_value
    item = source(tmp_path, f"liquidations/um/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [row])
    with pytest.raises(ti.TapeFormatError, match="symbol type"):
        importer(tmp_path).read_day(DAY, (item,), closed_before_ns=END_NS)


def test_conflicting_symbol_type_and_missing_or_ambiguous_epochs_fail_closed(
    tmp_path: Path,
) -> None:
    row = frame()
    row["m"]["o"]["st"] = 2
    item = source(tmp_path, f"liquidations/cm/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [row])
    with pytest.raises(ti.TapeFormatError, match="disagree"):
        importer(tmp_path).read_day(DAY, (item,), closed_before_ns=END_NS)
    item = source(tmp_path, item.name, item.kind, [frame(st=None)])
    for epochs in (
        (),
        (epoch(family=ContractFamily.UNKNOWN),),
        (epoch(), epoch(identity="second")),
    ):
        with pytest.raises(ti.TapeFormatError, match="one known"):
            importer(tmp_path, epochs=epochs).read_day(DAY, (item,), closed_before_ns=END_NS)


def test_conflicting_financial_identity_is_not_silently_deduped(tmp_path: Path) -> None:
    first = frame()
    second = frame()
    second["m"]["o"]["S"] = "BUY"
    item = source(
        tmp_path, f"liquidations/um/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [first, second]
    )
    with pytest.raises(ti.TapeFormatError, match="conflicting source"):
        importer(tmp_path).read_day(DAY, (item,), closed_before_ns=END_NS)


def stats(root: Path) -> tuple[ti.TapeFile, ...]:
    return (
        source(
            root,
            "futures_data/open_interest/BTCUSDT.jsonl",
            ti.TapeKind.OI,
            [
                {
                    "symbol": "BTCUSDT",
                    "timestamp": BASE_MS,
                    "sumOpenInterest": "1.25",
                    "sumOpenInterestValue": "999",
                }
            ],
        ),
        source(
            root,
            "futures_data/taker_ratio/BTCUSDT.jsonl",
            ti.TapeKind.TAKER,
            [{"timestamp": BASE_MS, "buyVol": "2.5", "sellVol": "1.5", "buySellRatio": "1.666"}],
        ),
        source(
            root,
            "futures_data/basis/BTCUSDT.jsonl",
            ti.TapeKind.BASIS,
            [
                {
                    "timestamp": BASE_MS,
                    "pair": "BTCUSDT",
                    "contractType": "PERPETUAL",
                    "basisRate": "0.005",
                    "basis": "100",
                    "futuresPrice": "20100",
                    "indexPrice": "20000",
                }
            ],
        ),
    )


def test_temporary_statistics_keep_fixed_availability_native_units_and_unknown_receive_time(
    tmp_path: Path,
) -> None:
    batch = importer(tmp_path).read_day(DAY, stats(tmp_path), closed_before_ns=END_NS)
    assert len(batch.rows) == 3
    assert all(isinstance(x.event, FuturesStat) for x in batch.rows)
    assert all(
        x.received_ns is None and x.event.available_ns == BASE_NS + 900000000000 for x in batch.rows
    )
    values = {
        x.event.statistic.value: x.event for x in batch.rows if isinstance(x.event, FuturesStat)
    }
    assert values["OI"].open_interest_qty == D("1.25")
    assert values["TAKER"].taker_buy_qty == D("2.5")
    assert values["TAKER"].taker_sell_qty == D("1.5")
    assert values["BASIS"].basis_rate == D("0.005")
    assert all(not x.labels for x in batch.rows)


@pytest.mark.parametrize(
    "family", [ContractFamily.QUARTERLY_DELIVERY, ContractFamily.TRADIFI_PERPETUAL]
)
def test_statistics_cannot_replay_retired_listing_families(
    family: ContractFamily, tmp_path: Path
) -> None:
    supplied = epoch(family=family)
    with pytest.raises(ti.TapeFormatError, match="crypto perpetual"):
        importer(tmp_path, epochs=(supplied,)).read_day(
            DAY, stats(tmp_path), closed_before_ns=END_NS
        )


def test_availability_canary_catches_one_period_earlier_even_after_native_model_copy(
    tmp_path: Path,
) -> None:
    batch = importer(tmp_path).read_day(DAY, (stats(tmp_path)[0],), closed_before_ns=END_NS)
    row = batch.rows[0]
    earlier = changed(row.event, available_ns=row.event.available_ns - 300000000000)
    with pytest.raises(ValueError, match="one period earlier"):
        changed(batch, rows=(changed(row, event=earlier),))
    with pytest.raises(ValueError, match="900 seconds"):
        ti.TapeImporter(
            tmp_path,
            epochs=(epoch(),),
            availability=AvailabilityPolicy(see_ns=0, statistics_lag_ns=0),
            clock_offset_ns=0,
        )


def test_gap_files_and_silence_are_distinct_clipped_intervals(tmp_path: Path) -> None:
    liq = source(
        tmp_path,
        f"liquidations/um/{DAY}.jsonl",
        ti.TapeKind.LIQUIDATION,
        [frame(event_ms=BASE_MS + 600000), frame(event_ms=BASE_MS + 1200001)],
    )
    gap = source(
        tmp_path,
        f"liquidations/cm-gaps/{DAY}.jsonl",
        ti.TapeKind.GAP,
        [{"from": BASE_MS - 1000, "to": BASE_MS + 1000}],
    )
    batch = importer(tmp_path).read_day(DAY, (liq, gap), closed_before_ns=END_NS)
    observed = [x for x in batch.gaps if x.kind == "NO_DATA"]
    suspected = [x for x in batch.gaps if x.kind == "SUSPECTED_SILENCE"]
    assert [(x.start_ns, x.end_ns, x.channel) for x in observed] == [
        (BASE_NS, BASE_NS + 1000000000, "cm")
    ]
    assert not any(x.start_ns == BASE_NS for x in suspected)  # exactly600s is not >600s
    assert (BASE_NS + 600000000000, BASE_NS + 1200001000000) in {
        (x.start_ns, x.end_ns) for x in suspected
    }


def test_verified_prefix_resume_reconstructs_dedupe_and_silence_without_reemission(
    tmp_path: Path,
) -> None:
    item = source(tmp_path, f"liquidations/um/{DAY}.jsonl.gz", ti.TapeKind.LIQUIDATION, [frame()])
    reader = importer(tmp_path)
    first = reader.read_day(DAY, (item,), closed_before_ns=END_NS)
    resumed = reader.read_day(DAY, (item,), closed_before_ns=END_NS, checkpoints=first.checkpoints)
    assert first.rows
    assert resumed.rows == ()
    assert resumed.gaps == first.gaps
    assert resumed.checkpoints == first.checkpoints
    assert first.checkpoints[0].decompressed_offset == len(
        gzip.decompress(tmp_path.joinpath(*item.name.split("/")).read_bytes())
    )


def test_append_only_metric_snapshot_resumes_at_the_exact_byte_offset(tmp_path: Path) -> None:
    name = "futures_data/open_interest/BTCUSDT.jsonl"
    first_row = {"symbol": "BTCUSDT", "timestamp": BASE_MS, "sumOpenInterest": "1"}
    item = source(tmp_path, name, ti.TapeKind.OI, [first_row])
    reader = importer(tmp_path)
    first = reader.read_day(DAY, (item,), closed_before_ns=END_NS)
    appended = source(
        tmp_path,
        name,
        ti.TapeKind.OI,
        [first_row, {**first_row, "timestamp": BASE_MS + 300000, "sumOpenInterest": "2"}],
    )
    second = reader.read_day(
        DAY, (appended,), closed_before_ns=END_NS, checkpoints=first.checkpoints
    )
    assert len(second.rows) == 1
    assert second.rows[0].event_time_ns == (BASE_MS + 300000) * 1000000
    assert isinstance(second.rows[0].event, FuturesStat)
    assert second.rows[0].event.open_interest_qty == 2


def test_prefix_change_or_midline_offset_is_rejected_even_with_a_new_valid_snapshot_hash(
    tmp_path: Path,
) -> None:
    item = source(tmp_path, f"liquidations/um/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [frame()])
    reader = importer(tmp_path)
    first = reader.read_day(DAY, (item,), closed_before_ns=END_NS)
    altered = source(tmp_path, item.name, item.kind, [frame(event_ms=BASE_MS + 3)])
    with pytest.raises(ti.TapeFormatError, match="same complete-line"):
        reader.read_day(DAY, (altered,), closed_before_ns=END_NS, checkpoints=first.checkpoints)
    item = source(tmp_path, item.name, item.kind, [frame()])
    bad = changed(
        first.checkpoints[0], decompressed_offset=1, prefix_sha256=hashlib.sha256(b"{").hexdigest()
    )
    with pytest.raises(ti.TapeFormatError, match="same complete-line"):
        reader.read_day(DAY, (item,), closed_before_ns=END_NS, checkpoints=(bad,))


@pytest.mark.parametrize(
    "name",
    [
        "../um/2026-10-20.jsonl",
        "/liquidations/um/2026-10-20.jsonl",
        "liquidations/um/../2026-10-20.jsonl",
        "liquidations/um/current.jsonl",
        "futures_data/unknown/BTCUSDT.jsonl",
    ],
)
def test_closed_layout_has_no_arbitrary_file_or_folder_family_escape(name: str) -> None:
    with pytest.raises(ValidationError):
        ti.TapeFile(name=name, kind=ti.TapeKind.LIQUIDATION, sha256=HASH, size_bytes=1)


def test_open_day_and_missing_checkpoint_source_refuse_before_reading(tmp_path: Path) -> None:
    reader = importer(tmp_path)
    with pytest.raises(ValueError, match="closed UTC day"):
        reader.read_day(DAY, (), closed_before_ns=END_NS - 1)
    with pytest.raises(ValueError, match="missing source"):
        reader.read_day(
            DAY,
            (),
            closed_before_ns=END_NS,
            checkpoints=(
                ti.FileCheckpoint(
                    name="unread", decompressed_offset=0, prefix_sha256=HASH, snapshot_sha256=HASH
                ),
            ),
        )


@pytest.mark.parametrize("case", ["symlink", "parent-symlink", "hardlink", "fifo"])
def test_actual_linux_file_descriptor_boundary_refuses_nonregular_or_linked_sources(
    case: str, tmp_path: Path
) -> None:
    data = json.dumps(frame(), separators=(",", ":")).encode("utf-8") + b"\n"
    name = f"liquidations/um/{DAY}.jsonl"
    path = tmp_path.joinpath(*name.split("/"))
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / f"{DAY}.jsonl"
    target.write_bytes(data)
    path.parent.mkdir(parents=True)
    if case == "parent-symlink":
        path.parent.rmdir()
        path.parent.symlink_to(outside, target_is_directory=True)
    elif case == "symlink":
        path.symlink_to(target)
    elif case == "hardlink":
        os.link(target, path)
    else:
        os.mkfifo(path)
    if case == "fifo":
        data = b""
    item = ti.TapeFile(
        name=name,
        kind=ti.TapeKind.LIQUIDATION,
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
    )
    with pytest.raises((OSError, ti.TapeFormatError)):
        importer(tmp_path).read_day(DAY, (item,), closed_before_ns=END_NS)


@pytest.mark.parametrize("raw", [b'{"rt":1', b'{"rt":1,"rt":2}\n', b"{}\ntrailing", b"\xff\n"])
def test_malformed_closed_jsonl_never_publishes_a_partial_batch(raw: bytes, tmp_path: Path) -> None:
    item = source(tmp_path, f"liquidations/um/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [], raw=raw)
    with pytest.raises((ValueError, UnicodeError)):
        importer(tmp_path).read_day(DAY, (item,), closed_before_ns=END_NS)


def test_actual_gzip_inflation_and_trailing_member_are_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = source(
        tmp_path,
        f"liquidations/um/{DAY}.jsonl.gz",
        ti.TapeKind.LIQUIDATION,
        [],
        raw=b" " * 4096 + b"\n",
    )
    monkeypatch.setattr(ti, "MAX_DECODED_BYTES", 1024)
    with pytest.raises(ti.TapeFormatError, match="actual gzip inflation"):
        importer(tmp_path).read_day(DAY, (item,), closed_before_ns=END_NS)
    monkeypatch.undo()
    item = source(tmp_path, item.name, item.kind, [frame()])
    path = tmp_path.joinpath(*item.name.split("/"))
    raw = path.read_bytes() + gzip.compress(b"{}\n", mtime=0)
    path.write_bytes(raw)
    item = changed(item, sha256=hashlib.sha256(raw).hexdigest(), size_bytes=len(raw))
    with pytest.raises(ti.TapeFormatError, match="hidden trailing"):
        importer(tmp_path).read_day(DAY, (item,), closed_before_ns=END_NS)


@pytest.mark.parametrize("amount", [True, 1.5, "NaN", "1e1000000"])
def test_external_money_never_uses_float_coercion_or_unbounded_decimal(
    amount: Any, tmp_path: Path
) -> None:
    row = frame()
    row["m"]["o"]["ap"] = amount
    item = source(tmp_path, f"liquidations/um/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [row])
    with pytest.raises(ValueError, match=r"number|decimal|numeric|Decimal|finite|float|range"):
        importer(tmp_path).read_day(DAY, (item,), closed_before_ns=END_NS)


@pytest.mark.parametrize("case", ["hash", "size"])
def test_snapshot_checksum_and_declared_size_bind_actual_bytes(case: str, tmp_path: Path) -> None:
    item = source(tmp_path, f"liquidations/um/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [frame()])
    corrupt = (
        changed(item, sha256="b" * 64)
        if case == "hash"
        else changed(item, size_bytes=item.size_bytes - 1)
    )
    with pytest.raises(ti.TapeFormatError, match=r"snapshot|declared size"):
        importer(tmp_path).read_day(DAY, (corrupt,), closed_before_ns=END_NS)


def test_appended_duplicate_with_earlier_availability_requires_a_rebuild(tmp_path: Path) -> None:
    old = source(
        tmp_path,
        f"liquidations/um/{DAY}.jsonl",
        ti.TapeKind.LIQUIDATION,
        [frame(received_ms=BASE_MS + 100)],
    )
    reader = importer(tmp_path)
    first = reader.read_day(DAY, (old,), closed_before_ns=END_NS)
    earlier = source(tmp_path, f"liquidations/cm/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [frame()])
    with pytest.raises(ti.TapeFormatError, match="rebuild"):
        reader.read_day(DAY, (old, earlier), closed_before_ns=END_NS, checkpoints=first.checkpoints)


def test_three_statistics_at_one_timestamp_have_unique_replay_ordering(tmp_path: Path) -> None:
    batch = importer(tmp_path).read_day(DAY, stats(tmp_path), closed_before_ns=END_NS)
    ordered = ordered_events(row.event for row in batch.rows)
    assert len(ordered) == 3
    assert len({event.seq for event in ordered}) == 3


def test_distinct_financial_snapshots_at_one_time_merge_without_sequence_collision(
    tmp_path: Path,
) -> None:
    first = frame()
    second = frame()
    second["m"]["o"].update(q="3", z="3", l="3")
    um = source(tmp_path, f"liquidations/um/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [first])
    cm = source(tmp_path, f"liquidations/cm/{DAY}.jsonl", ti.TapeKind.LIQUIDATION, [second])
    batch = importer(tmp_path).read_day(DAY, (um, cm), closed_before_ns=END_NS)
    ordered = ordered_events(row.event for row in batch.rows)
    assert len(ordered) == 2
    assert {event.quantity for event in ordered if isinstance(event, LiquidationPrint)} == {
        D(2),
        D(3),
    }


def test_canonical_merge_ties_are_input_order_independent_and_resume_without_reemission(
    tmp_path: Path,
) -> None:
    files = stats(tmp_path)
    reader = importer(tmp_path)
    forward = reader.read_day(DAY, files, closed_before_ns=END_NS)
    reverse = reader.read_day(DAY, tuple(reversed(files)), closed_before_ns=END_NS)
    assert forward.canonical_bytes() == reverse.canonical_bytes()
    assert tuple(row.event for row in forward.rows) == ordered_events(
        row.event for row in forward.rows
    )
    resumed = reader.read_day(DAY, files, closed_before_ns=END_NS, checkpoints=forward.checkpoints)
    assert resumed.rows == ()
    assert resumed.checkpoints == forward.checkpoints


def test_new_tied_data_after_a_processed_prefix_requires_an_explicit_rebuild(
    tmp_path: Path,
) -> None:
    files = stats(tmp_path)
    reader = importer(tmp_path)
    first = reader.read_day(DAY, (files[0],), closed_before_ns=END_NS)
    with pytest.raises(ti.TapeFormatError, match="rebuild"):
        reader.read_day(DAY, files[:2], closed_before_ns=END_NS, checkpoints=first.checkpoints)
    rebuilt = reader.read_day(DAY, files[:2], closed_before_ns=END_NS)
    assert len(ordered_events(row.event for row in rebuilt.rows)) == 2
