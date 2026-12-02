"""Synthetic actual-format contracts, composed with P3 parsers; no capture/coverage claim."""

import gzip
import hashlib
import json
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.bybit.stream_codec import BybitTradeEvent, decode_frame
from trader.adapters.okx.parse_market import parse_trade_row
from trader.labdata.recorded_batches import (
    KRAKEN_HEADER,
    KRAKEN_HEADER_V1,
    RecordedBatch,
    RecordedBatchError,
    RecordedInstrument,
    RecordedPolicy,
    RecordedTrade,
    decode_recorded_batch,
    reconcile_recorded_bars,
    reconcile_recorded_history,
)
from trader_domain.bar_chunk import BarChunk, ChunkSpec
from trader_domain.candles import CandleKind, CandleSource, Timeframe
from trader_domain.canonical_json import canonical_bytes
from trader_domain.chunk_stream import ChunkStream
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile
from trader_domain.lab_vocab import LabLabel
from trader_domain.market_models import Listing
from trader_domain.market_quality import DataState
from trader_domain.replay_events import (
    AggTradePrint,
    AvailabilityPolicy,
    BarClosed,
    CandleData,
    FuturesStat,
)
from trader_domain.trade_display import AggregateTradeEvent
from trader_domain.venues import InstrumentKey

D = Decimal
DAY = "2024-01-01"
START = 1_704_067_200_000
END = START + 86_400_000
HASH = "a" * 64
SYMBOLS = {
    ContractVenue.USD_M: "BTCUSDT",
    ContractVenue.BYBIT_LINEAR: "BTCUSDT",
    ContractVenue.OKX_SWAP: "BTC-USDT-SWAP",
    ContractVenue.KRAKEN_PF: "PF_XBTUSD",
}


def _instrument(
    venue: ContractVenue = ContractVenue.USD_M,
    *,
    quote: str = "USDT",
    fetched_ns: int = 1,
) -> RecordedInstrument:
    symbol = SYMBOLS[venue]
    record = ContractRecord(
        symbol=symbol,
        pair=symbol,
        venue=venue,
        contract_type_raw="PERPETUAL",
        status_raw="TRADING",
        underlying_raw="COIN",
        base_asset="BTC",
        quote_asset=quote,
        margin_asset=quote,
        tick_size=D("0.1"),
        step_size=D("0.001"),
        min_price=D(0),
        max_price=D(0),
        contract_value=D("0.01") if venue is ContractVenue.OKX_SWAP else None,
    )
    epoch = InstrumentEpoch(
        key=InstrumentKey(venue, symbol),
        family=record.family,
        epoch_id=venue.value,
        listed_from_ns=0,
        listed_to_ns=None,
        contract_multiplier=D(1),
        source_ref="synthetic listing input",
        source_sha256=HASH,
    )
    return RecordedInstrument(
        epoch, Listing(venue=venue, records=(record,), fetched_utc_ns=fetched_ns)
    )


def _policy(**changes: Any) -> RecordedPolicy:
    return replace(
        RecordedPolicy(1_000_000, 2_000_000, 100_000, 1000, 100, AvailabilityPolicy(see_ns=10)),
        **changes,
    )


def _decode(venue: ContractVenue, payload: Mapping[str, object]) -> tuple[RecordedTrade, ...]:
    """Composition seam: existing parser outputs only, without guessed missing fields."""
    text = json.dumps(dict(payload), separators=(",", ":"))
    if venue is ContractVenue.USD_M:
        event = BinanceStreamDecoder().decode(text)
        if not isinstance(event, AggregateTradeEvent):
            raise RecordedBatchError("Binance P3 parser refused recorded frame")
        aggregate = event.trade
        return (
            RecordedTrade(
                aggregate.symbol,
                str(aggregate.aggregate_id),
                aggregate.trade_ms,
                aggregate.event_ms,
                aggregate.price,
                aggregate.quantity,
                aggregate.buyer_maker,
                aggregate.aggregate_id,
                aggregate.first_trade_id,
                aggregate.last_trade_id,
            ),
        )
    if venue is ContractVenue.BYBIT_LINEAR:
        parsed = decode_frame(text)
        if not isinstance(parsed, BybitTradeEvent):
            raise RecordedBatchError("Bybit P3 parser refused recorded frame")
        return tuple(
            RecordedTrade(
                trade.symbol,
                trade.exec_id,
                trade.time_ms,
                parsed.ts_ms,
                trade.price,
                trade.size,
                trade.side.value == "Sell",
                trade.seq,
            )
            for trade in parsed.trades
        )
    if venue is not ContractVenue.OKX_SWAP:
        raise AssertionError("Kraken uses its actual executions CSV, not a made-up live branch")
    arg, values = payload.get("arg"), payload.get("data")
    if (
        not isinstance(arg, dict)
        or arg.get("channel") != "trades-all"
        or not isinstance(values, list)
    ):
        raise RecordedBatchError("OKX recorder route is exactly trades-all")
    output: list[RecordedTrade] = []
    for row in values:
        if not isinstance(row, dict):
            raise RecordedBatchError("OKX native row is an object")
        trade = parse_trade_row(row, symbol=arg["instId"])
        sequence = row.get("seqId")
        if sequence is not None and type(sequence) is not int:
            raise RecordedBatchError("OKX native seqId must not be coerced")
        output.append(
            RecordedTrade(
                trade.symbol,
                trade.trade_id,
                trade.ts_ms,
                None,
                trade.price,
                trade.size,
                trade.side == "sell",
                sequence,
            )
        )
    return tuple(output)


def _frame(venue: ContractVenue = ContractVenue.USD_M, identity: int = 7) -> dict[str, Any]:
    if venue is ContractVenue.USD_M:
        return {
            "stream": "btcusdt@aggTrade",
            "data": {
                "e": "aggTrade",
                "s": "BTCUSDT",
                "E": START + 2,
                "T": START + 1,
                "a": identity,
                "p": "100.1",
                "q": "2.5",
                "f": 11,
                "l": 12,
                "m": True,
            },
        }
    if venue is ContractVenue.BYBIT_LINEAR:
        return {
            "topic": "publicTrade.BTCUSDT",
            "type": "snapshot",
            "ts": START + 2,
            "data": [
                {
                    "s": "BTCUSDT",
                    "T": START + 1,
                    "i": "native-uuid",
                    "p": "100.1",
                    "v": "2.5",
                    "S": "Sell",
                    "BT": False,
                    "seq": 77,
                }
            ],
        }
    return {
        "arg": {"channel": "trades-all", "instId": "BTC-USDT-SWAP"},
        "data": [
            {
                "instId": "BTC-USDT-SWAP",
                "tradeId": "7",
                "px": "100.1",
                "sz": "2.5",
                "side": "sell",
                "ts": str(START + 1),
                "source": "0",
                "seqId": 77,
                "count": "1",
            }
        ],
    }


def _artifact(
    rows: list[object],
    *,
    area: str = "trades/binance",
    sealed: bool = False,
) -> tuple[ManifestFile, bytes]:
    plain = b"".join(canonical_bytes(row) + b"\n" for row in rows)
    packed = gzip.compress(plain, mtime=0)
    filename = "sealed" if sealed else hashlib.sha256(plain).hexdigest()
    name = f"{area}/{DAY}/{filename}.jsonl.gz"
    return _manifest(name, packed), packed


def _manifest(name: str, packed: bytes) -> ManifestFile:
    return ManifestFile(
        name=name,
        sha256=hashlib.sha256(packed).hexdigest(),
        size_bytes=len(packed),
        epoch_ids=tuple(sorted(venue.value for venue in SYMBOLS)),
        start_ns=START * NS_PER_MS,
        end_ns=END * NS_PER_MS,
    )


def _read(
    artifact: tuple[ManifestFile, bytes],
    *,
    instruments: tuple[RecordedInstrument, ...] | None = None,
    policy: RecordedPolicy | None = None,
) -> RecordedBatch:
    return decode_recorded_batch(
        artifact[0],
        artifact[1],
        closed_before_ns=END * NS_PER_MS,
        instruments=(_instrument(),) if instruments is None else instruments,
        policy=_policy() if policy is None else policy,
        decode_trades=_decode,
    )


def test_sealed_members_keep_actual_receipt_native_times_and_overlap_identity() -> None:
    first, a = _artifact([{"ts": START + 100, "data": _frame()}], sealed=True)
    _, b = _artifact(
        [{"ts": START + 101, "data": _frame()}, {"ts": START + 102, "data": _frame(identity=8)}]
    )
    packed = a + b
    batch = _read((_manifest(first.name, packed), packed))
    assert len(batch.members) == 2
    assert len(batch.rows) == 3
    assert len(batch.replay_events()) == 2
    row = batch.rows[0]
    assert row.received_ns == row.first_seen_ns == (START + 100) * NS_PER_MS
    assert row.native_event_ns == (START + 2) * NS_PER_MS
    assert row.native_sequence == 7
    assert isinstance(row.event, AggTradePrint)
    assert row.event.exchange_ns == (START + 1) * NS_PER_MS
    assert row.event.available_ns == (START + 2) * NS_PER_MS + 10
    assert row.event.available_ns != row.received_ns
    assert row.labels == (LabLabel.SAMPLE, LabLabel.ESTIMATE)
    assert batch.quality is DataState.UNKNOWN
    with pytest.raises(RecordedBatchError, match="clean eligible"):
        batch.eligible_events()


@pytest.mark.parametrize("venue", [ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP])
def test_existing_p3_parsers_keep_native_trade_ids_sides_and_quantities(
    venue: ContractVenue,
) -> None:
    area = "trades/bybit" if venue is ContractVenue.BYBIT_LINEAR else "trades/okx"
    batch = _read(
        _artifact([{"ts": START + 100, "data": _frame(venue)}], area=area),
        instruments=(_instrument(venue),),
    )
    event = batch.rows[0].event
    assert isinstance(event, AggTradePrint)
    assert event.quantity == D("2.5")  # OKX contracts, never silently multiplied by ctVal=.01.
    assert event.price == D("100.1")
    assert event.buyer_maker is True
    assert batch.rows[0].native_sequence == 77
    assert event.key.segment is venue


def test_usdt_spelling_does_not_override_actual_nonstable_margin_metadata() -> None:
    batch = _read(
        _artifact([{"ts": START + 100, "data": _frame()}]), instruments=(_instrument(quote="USD1"),)
    )
    assert batch.rows[0].event is None
    assert "NATIVE_CURRENCY_OUTSIDE_USDT_USDC_SCOPE" in batch.issues
    assert batch.rows[0].trade is not None
    assert batch.rows[0].trade.quantity == D("2.5")


def test_missing_native_metadata_or_epoch_does_not_become_a_default_instrument() -> None:
    with pytest.raises(RecordedBatchError, match="one native instrument epoch"):
        _read(_artifact([{"ts": START + 100, "data": _frame()}]), instruments=())


def test_current_listing_remains_visible_and_not_point_in_time_evidence() -> None:
    batch = _read(
        _artifact([{"ts": START + 100, "data": _frame()}]),
        instruments=(_instrument(fetched_ns=(START + 10) * NS_PER_MS),),
    )
    assert LabLabel.FILTERS_CURRENT in batch.rows[0].labels
    assert "POINT_IN_TIME_LISTING_MISSING" not in batch.issues


def test_gap_keeps_open_host_clock_endpoints_connection_and_source_symbols() -> None:
    symbols = ["BTCUSDT"]
    gap = {
        "from_ms": START - 50,
        "to_ms": None,
        "conn": "c00",
        "symbols": symbols,
        "symbols_sha256": hashlib.sha256(canonical_bytes(symbols)).hexdigest(),
        "stopped_ms": START + 20,
    }
    batch = _read(_artifact([{"ts": START + 100, "data": gap}], area="gaps/bybit"))
    assert batch.quality is DataState.GAP
    assert batch.gaps[0].from_ns == (START - 50) * NS_PER_MS
    assert batch.gaps[0].to_ns is None
    assert batch.gaps[0].stopped_ns == (START + 20) * NS_PER_MS
    assert batch.gaps[0].symbols == ("BTCUSDT",)
    with pytest.raises(RecordedBatchError):
        batch.eligible_events()


def _taker_row() -> dict[str, Any]:
    return {
        "ts": START,
        "symbol": "BTCUSDT",
        "buy_base": "2.5",
        "sell_base": "1.5",
        "buy_quote": "250",
        "sell_quote": "150",
        "observed_trades": 2,
        "first_trade_ms": START + 1,
        "last_trade_ms": START + 2,
        "coverage": "observed_live_stream",
        "buy_sell_base_ratio": "1.666666666666666666666666667",
    }


def test_bybit_observed_taker_keeps_base_quantities_and_missing_first_seen() -> None:
    batch = _read(
        _artifact([_taker_row()], area="ratios/bybit/taker_observed/BTCUSDT/5min"),
        instruments=(_instrument(ContractVenue.BYBIT_LINEAR),),
    )
    actual = batch.rows[0]
    assert actual.received_ns is None
    assert actual.first_seen_ns is None
    assert isinstance(actual.event, FuturesStat)
    assert actual.event.taker_buy_qty == D("2.5")
    assert actual.event.taker_sell_qty == D("1.5")
    assert actual.event.available_ns == START * NS_PER_MS + 900_000_000_000


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("observed_trades", True),
        ("observed_trades", 0),
        ("first_trade_ms", START - 1),
        ("last_trade_ms", START + 300_000),
        ("buy_quote", "0"),
        ("sell_base", "-1"),
        ("buy_sell_base_ratio", "100"),
        ("coverage", "complete"),
        ("ts", START + 1),
    ],
)
def test_observed_taker_validates_actual_writer_counts_endpoints_and_quote_totals(
    field: str,
    value: object,
) -> None:
    row = _taker_row() | {field: value}
    with pytest.raises(RecordedBatchError):
        _read(
            _artifact([row], area="ratios/bybit/taker_observed/BTCUSDT/5min"),
            instruments=(_instrument(ContractVenue.BYBIT_LINEAR),),
        )


def test_observed_taker_partial_row_or_unwritten_period_is_refused() -> None:
    row = _taker_row()
    del row["observed_trades"]
    with pytest.raises(RecordedBatchError, match="complete flat schema"):
        _read(_artifact([row], area="ratios/bybit/taker_observed/BTCUSDT/5min"))
    with pytest.raises(RecordedBatchError, match="period"):
        _read(_artifact([_taker_row()], area="ratios/bybit/taker_observed/BTCUSDT/1h"))


@pytest.mark.parametrize("venue", ["bybit", "okx"])
def test_account_ratios_are_auxiliary_data_never_fabricated_taker_volume(venue: str) -> None:
    payload: object = {
        "symbol": "BTCUSDT",
        "timestamp": str(START),
        "buyRatio": "0.4",
        "sellRatio": "0.6",
    }
    if venue == "okx":
        payload = [str(START), "1.5"]
    symbol = "BTCUSDT" if venue == "bybit" else "BTC"
    batch = _read(
        _artifact(
            [{"ts": START, "data": payload}],
            area=f"ratios/{venue}/long_short/{symbol}/{'5min' if venue == 'bybit' else '5m'}",
        ),
        instruments=(_instrument(ContractVenue.BYBIT_LINEAR),),
    )
    assert batch.replay_events() == ()
    assert batch.rows[0].first_seen_ns is None
    assert "ACCOUNT_RATIO_REPLAY_TYPE_MISSING" in batch.issues
    assert batch.rows[0].native_payload == canonical_bytes(payload)


def _kraken_row(*, legacy: bool = False) -> dict[str, str]:
    header = KRAKEN_HEADER_V1 if legacy else KRAKEN_HEADER
    row = dict.fromkeys(header, "")
    row.update(
        timestamp_ms=str(START + 2),
        execution_uid="execution-1",
        price="100.1",
        quantity="2.5",
        mark_price="100",
        usd_value="250.25",
        limit_filled="true",
        maker_direction="Buy",
        taker_direction="Sell",
        event_uid="event-1",
    )
    if not legacy:
        row["execution_timestamp_ms"] = str(START + 1)
    for side, direction in (("maker", "Buy"), ("taker", "Sell")):
        row.update(
            {
                f"{side}_uid": side + "-order-1",
                f"{side}_direction": direction,
                f"{side}_order_type": "lmt",
                f"{side}_quantity": "2.5",
                f"{side}_limit_price": "100.1",
                f"{side}_reduce_only": "false",
                f"{side}_timestamp_ms": str(START),
                f"{side}_last_update_ms": str(START + 1),
            }
        )
    return row


def _kraken_artifact(
    rows: list[dict[str, str]], *, legacy: bool = False
) -> tuple[ManifestFile, bytes]:
    header = KRAKEN_HEADER_V1 if legacy else KRAKEN_HEADER
    plain = (
        ",".join(header)
        + "\n"
        + "".join(",".join(row[key] for key in header) + "\n" for row in rows)
    ).encode("ascii")
    packed = gzip.compress(plain, mtime=0)
    source = _manifest(f"kraken/trades/PF_XBTUSD/PF_XBTUSD-trades-{DAY}.csv.gz", packed)
    return source, packed


@pytest.mark.parametrize("legacy", [False, True])
def test_kraken_actual_csv_retains_both_exchange_times_and_native_metadata_gap(
    legacy: bool,
) -> None:
    batch = _read(
        _kraken_artifact([_kraken_row(legacy=legacy)], legacy=legacy),
        instruments=(_instrument(ContractVenue.KRAKEN_PF, quote="USD"),),
    )
    actual = batch.rows[0]
    assert actual.trade is not None
    assert actual.trade.event_ms == START + 2
    assert actual.trade.trade_ms == START + (2 if legacy else 1)
    assert actual.trade.quantity == D("2.5")
    assert actual.received_ns is None
    assert actual.first_seen_ns is None
    assert actual.event is None
    assert "NATIVE_CURRENCY_OUTSIDE_USDT_USDC_SCOPE" in batch.issues


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("timestamp_ms", "+1704067200002"),
        ("execution_timestamp_ms", "1704067200001 "),
        ("execution_uid", '"execution-1"'),
        ("limit_filled", "True"),
        ("taker_reduce_only", "0"),
        ("maker_timestamp_ms", ""),
        ("maker_quantity", "NaN"),
        ("old_taker_uid", "partial-order"),
    ],
)
def test_kraken_full_written_schema_refuses_coercions_and_partial_orders(
    field: str,
    value: str,
) -> None:
    row = _kraken_row() | {field: value}
    with pytest.raises(RecordedBatchError):
        _read(
            _kraken_artifact([row]),
            instruments=(_instrument(ContractVenue.KRAKEN_PF, quote="USD"),),
        )


def test_kraken_writer_order_rejects_duplicate_uid_at_one_timestamp() -> None:
    with pytest.raises(RecordedBatchError, match="once per native timestamp"):
        _read(
            _kraken_artifact([_kraken_row(), _kraken_row()]),
            instruments=(_instrument(ContractVenue.KRAKEN_PF, quote="USD"),),
        )


@pytest.mark.parametrize("change", ["checksum", "size", "gzip", "truncated", "utf8", "torn"])
def test_external_artifact_damage_never_yields_partial_output(change: str) -> None:
    source, packed = _artifact([{"ts": START + 100, "data": _frame()}], sealed=True)
    if change == "checksum":
        source = ManifestFile.model_validate(source.model_dump() | {"sha256": "0" * 64})
    elif change == "size":
        source = ManifestFile.model_validate(source.model_dump() | {"size_bytes": len(packed) + 1})
    else:
        if change == "gzip":
            packed = packed[:-8] + bytes([packed[-8] ^ 1]) + packed[-7:]
        elif change == "truncated":
            packed = packed[:-1]
        else:
            packed = gzip.compress(b"\xff\n" if change == "utf8" else b"{}", mtime=0)
        source = _manifest(source.name, packed)
    with pytest.raises(ValueError, match=r"utf-8|checksum|manifest|gzip|member"):
        _read((source, packed))


@pytest.mark.parametrize(
    "bound",
    ["max_compressed_bytes", "max_decoded_bytes", "max_line_bytes", "max_rows", "max_members"],
)
def test_each_explicit_allocation_bound_is_enforced(bound: str) -> None:
    source, packed = _artifact([{"ts": START + 100, "data": _frame()}], sealed=True)
    if bound in {"max_rows", "max_members"}:
        packed += packed
        source = _manifest(source.name, packed)
    with pytest.raises(RecordedBatchError, match=r"bound|size"):
        _read((source, packed), policy=_policy(**{bound: 1}))


def test_published_plain_digest_and_closed_day_are_checked_independently() -> None:
    source, packed = _artifact([{"ts": START + 100, "data": _frame()}])
    name = f"trades/binance/{DAY}/{'0' * 64}.jsonl.gz"
    with pytest.raises(RecordedBatchError, match="plain member checksum"):
        _read((_manifest(name, packed), packed))
    with pytest.raises(RecordedBatchError, match="closed"):
        decode_recorded_batch(
            source,
            packed,
            closed_before_ns=END * NS_PER_MS - 1,
            instruments=(_instrument(),),
            policy=_policy(),
            decode_trades=_decode,
        )


def test_overlapping_native_identity_with_different_quantity_is_a_visible_conflict() -> None:
    first, other = _frame(), _frame()
    other["data"]["q"] = "3"
    with pytest.raises(RecordedBatchError, match="conflicting source"):
        _read(_artifact([{"ts": START + 100, "data": first}, {"ts": START + 101, "data": other}]))


def _matched_recording(*, omit_second: bool = False) -> RecordedBatch:
    first, second = _frame(), _frame(identity=8)
    second["data"].update(p="101.2", q="1.5", f=3, l=3, m=False)
    rows: list[object] = [{"ts": START + 100, "data": first}]
    if not omit_second:
        rows.extend([{"ts": START + 101, "data": first}, {"ts": START + 102, "data": second}])
    return _read(_artifact(rows))


def _archive_witness() -> tuple[DataManifest, BarClosed]:
    """Actual canonical chunk encoder/verified reader, with synthetic source economics."""
    instrument = _instrument()
    bar = CandleData(
        symbol="BTCUSDT",
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=START,
        close_time_ms=START + 59_999,
        open=D("100.1"),
        high=D("101.2"),
        low=D("100.1"),
        close=D("101.2"),
        volume=D("4"),
        quote_volume=D("402.05"),
        trades=3,
        taker_buy_volume=D("1.5"),
        taker_buy_quote_volume=D("151.8"),
        closed=True,
    )
    chunk = BarChunk(
        spec=ChunkSpec(
            key=instrument.epoch.key,
            family=instrument.epoch.family,
            epoch_id=instrument.epoch.epoch_id,
            timeframe=Timeframe.M1,
            kind=CandleKind.TRADE,
            source=CandleSource.REST,
            price_scale=D("0.1"),
            quantity_scale=D("0.1"),
            quote_scale=D("0.01"),
        ),
        bars=(bar,),
    )
    name = "futures/um/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2024-01-01.zip"
    source = _manifest(name, b"synthetic source identity")
    source = ManifestFile.model_validate(
        source.model_dump() | {"epoch_ids": (instrument.epoch.epoch_id,)}
    )
    normalized = ManifestFile(
        name=f"chunks/{chunk.digest()}.bar",
        sha256=chunk.digest(),
        size_bytes=len(chunk.canonical_bytes()),
        epoch_ids=(instrument.epoch.epoch_id,),
        start_ns=START * NS_PER_MS,
        end_ns=(START + 60_000) * NS_PER_MS,
    )
    # The real ArchiveReader first-open boundary calls this exact digest-checking reader.
    checked = ChunkStream.from_compressed(chunk.compressed(), expected_sha256=chunk.digest())
    event = checked.bar_closed(0, policy=_policy().availability, source_ref=name, seq=0)
    manifest = DataManifest(
        epochs=(instrument.epoch,), files=(normalized, source), universes=(), labels=()
    )
    return manifest, event


def _reconcile(
    batch: RecordedBatch,
    manifest: DataManifest,
    bars: tuple[BarClosed, ...],
    *,
    minutes: int = 1,
    instrument: RecordedInstrument | None = None,
) -> RecordedBatch:
    return reconcile_recorded_bars(
        batch,
        manifest=manifest,
        bars=bars,
        instrument=_instrument() if instrument is None else instrument,
        start_ns=START * NS_PER_MS,
        end_ns=(START + minutes * 60_000) * NS_PER_MS,
        policy=_policy(),
    )


def test_verified_archive_window_admits_an_estimated_sample_without_claiming_a_whole_day() -> None:
    original = _matched_recording()
    manifest, witness = _archive_witness()
    admitted = _reconcile(original, manifest, (witness,))
    assert original.quality is DataState.UNKNOWN
    assert admitted.quality is DataState.FRESH
    assert admitted.issues == ()
    assert len(admitted.eligible_events()) == 2  # Original duplicate observations remain in rows.
    assert len(admitted.rows) == 3
    assert admitted.covered_intervals == (
        (_instrument().epoch.key, START * NS_PER_MS, (START + 60_000) * NS_PER_MS),
    )
    assert admitted.coverage_sources == (manifest.files[1],)
    assert admitted.coverage_manifest_hash == manifest.data_manifest_hash
    assert admitted.source == original.source
    assert all(row.labels == (LabLabel.SAMPLE, LabLabel.ESTIMATE) for row in admitted.rows)
    assert admitted.rows[0].first_seen_ns == (START + 100) * NS_PER_MS


def test_permitted_current_filter_estimate_stays_labelled_after_archive_reconciliation() -> None:
    manifest, witness = _archive_witness()
    admitted = _reconcile(
        _matched_recording(),
        manifest,
        (witness,),
        instrument=_instrument(fetched_ns=END * NS_PER_MS),
    )
    assert admitted.quality is DataState.FRESH
    assert len(admitted.eligible_events()) == 2
    assert all(LabLabel.FILTERS_CURRENT in row.labels for row in admitted.rows)


@pytest.mark.parametrize(
    "fault", ["missing_minute", "duplicate", "source", "epoch", "volume", "count", "ohlc"]
)
def test_archive_witness_controls_prevent_incomplete_or_contradictory_admission(fault: str) -> None:
    manifest, bar = _archive_witness()
    minutes = 2 if fault == "missing_minute" else 1
    if fault == "source":
        bar = BarClosed.model_validate(bar.model_dump() | {"source_ref": "unlisted.zip"})
    elif fault == "epoch":
        bar = BarClosed.model_validate(bar.model_dump() | {"epoch_id": "another-epoch"})
    elif fault in {"volume", "count", "ohlc"}:
        field, value = {
            "volume": ("volume", D("3.9")),
            "count": ("trades", 4),
            "ohlc": ("high", D("102")),
        }[fault]
        candle = CandleData.model_validate(bar.candle.model_dump() | {field: value})
        bar = BarClosed.model_validate(bar.model_dump() | {"candle": candle})
    bars = (bar, bar) if fault == "duplicate" else (bar,)
    with pytest.raises(RecordedBatchError):
        _reconcile(_matched_recording(), manifest, bars, minutes=minutes)


def test_a_saved_partial_stream_cannot_be_admitted_by_a_valid_archive_bar() -> None:
    manifest, bar = _archive_witness()
    with pytest.raises(RecordedBatchError, match="totals/count"):
        _reconcile(_matched_recording(omit_second=True), manifest, (bar,))


def test_native_execution_gap_is_checked_even_when_price_volume_and_count_match() -> None:
    first, second = _frame(), _frame(identity=8)
    second["data"].update(p="101.2", q="1.5", f=4, l=4, m=False)
    batch = _read(
        _artifact([{"ts": START + 100, "data": first}, {"ts": START + 101, "data": second}])
    )
    manifest, bar = _archive_witness()
    with pytest.raises(RecordedBatchError, match="gap/overlap"):
        _reconcile(batch, manifest, (bar,))


def _history_receipt(source: ManifestFile) -> dict[str, object]:
    return {
        "key": source.name,
        "start": START,
        "end": END,
        "rows": 1,
        "bytes": source.size_bytes,
        "first": START + 2,
        "last": START + 2,
        "sha256": source.sha256,
        "at": "2024-01-02T01:00:00Z",
    }


def _history_ledger(rows: list[dict[str, object]]) -> tuple[ManifestFile, bytes]:
    data = b"".join(canonical_bytes(row) + b"\n" for row in rows)
    return _manifest("manifests/kraken-trades.done.jsonl", data), data


def test_native_history_receipt_proves_the_unit_without_fabricating_stable_margin() -> None:
    artifact = _kraken_artifact([_kraken_row()])
    batch = _read(artifact, instruments=(_instrument(ContractVenue.KRAKEN_PF, quote="USD"),))
    valid = _history_receipt(artifact[0])
    source, data = _history_ledger([valid | {"sha256": "0" * 64}, valid])
    reconciled = reconcile_recorded_history(batch, source, data, policy=_policy())
    assert reconciled.coverage_sources == (source,)
    assert "COVERAGE_NOT_PROVEN" not in reconciled.issues
    assert reconciled.quality is DataState.UNKNOWN
    assert reconciled.issues == ("NATIVE_CURRENCY_OUTSIDE_USDT_USDC_SCOPE",)
    with pytest.raises(RecordedBatchError, match="clean eligible"):
        reconciled.eligible_events()
    stale_source, stale_data = _history_ledger([valid, valid | {"rows": 2}])
    with pytest.raises(RecordedBatchError, match="disagrees"):
        reconcile_recorded_history(batch, stale_source, stale_data, policy=_policy())


def test_empty_native_history_unit_requires_the_real_zero_row_receipt_and_metadata() -> None:
    artifact = _kraken_artifact([])
    batch = _read(artifact, instruments=(_instrument(ContractVenue.KRAKEN_PF, quote="USD"),))
    receipt = _history_receipt(artifact[0]) | {"rows": 0, "first": None, "last": None}
    source, data = _history_ledger([receipt])
    reconciled = reconcile_recorded_history(batch, source, data, policy=_policy())
    assert reconciled.rows == ()
    assert "COVERAGE_NOT_PROVEN" not in reconciled.issues
    assert reconciled.issues == ("NATIVE_CURRENCY_OUTSIDE_USDT_USDC_SCOPE",)


@pytest.mark.parametrize("fault", ["missing", "count_bool", "checksum", "torn"])
def test_history_evidence_needs_actual_bounded_bytes_and_matching_native_fields(fault: str) -> None:
    artifact = _kraken_artifact([_kraken_row()])
    batch = _read(artifact, instruments=(_instrument(ContractVenue.KRAKEN_PF, quote="USD"),))
    receipt = _history_receipt(artifact[0])
    changes: dict[str, dict[str, object]] = {
        "missing": {"key": "another-unit"},
        "count_bool": {"rows": True},
        "checksum": {"sha256": "0" * 64},
        "torn": {},
    }
    source, data = _history_ledger([receipt | changes[fault]])
    if fault == "torn":
        data = data[:-1]
        source = _manifest(source.name, data)
    with pytest.raises(RecordedBatchError):
        reconcile_recorded_history(batch, source, data, policy=_policy())


@pytest.mark.parametrize(
    "venue", [ContractVenue.USD_M, ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP]
)
def test_unknown_or_incomplete_p3_trade_frame_never_becomes_a_clean_empty_batch(
    venue: ContractVenue,
) -> None:
    frame = _frame(venue)
    if venue is ContractVenue.USD_M:
        del frame["data"]["m"]
    elif venue is ContractVenue.BYBIT_LINEAR:
        del frame["data"][0]["BT"]
    else:
        del frame["data"][0]["source"]
    area = {
        ContractVenue.USD_M: "trades/binance",
        ContractVenue.BYBIT_LINEAR: "trades/bybit",
        ContractVenue.OKX_SWAP: "trades/okx",
    }[venue]
    with pytest.raises(ValueError, match=r"P3 parser|source"):
        _read(
            _artifact([{"ts": START + 100, "data": frame}], area=area),
            instruments=(_instrument(venue),),
        )
