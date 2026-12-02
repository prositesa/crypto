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
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractRecord, ContractVenue
from trader_domain.data_manifest import InstrumentEpoch, ManifestFile
from trader_domain.lab_vocab import LabLabel
from trader_domain.market_models import Listing
from trader_domain.market_quality import DataState
from trader_domain.replay_events import AggTradePrint, AvailabilityPolicy, FuturesStat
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
        trade = event.trade
        return (
            RecordedTrade(
                trade.symbol,
                str(trade.aggregate_id),
                trade.trade_ms,
                trade.event_ms,
                trade.price,
                trade.quantity,
                trade.buyer_maker,
                trade.aggregate_id,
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
        output.append(
            RecordedTrade(
                trade.symbol,
                trade.trade_id,
                trade.ts_ms,
                None,
                trade.price,
                trade.size,
                trade.side == "sell",
                None if sequence is None else int(sequence),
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
    assert "POINT_IN_TIME_LISTING_MISSING" in batch.issues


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


def test_bybit_observed_taker_keeps_base_quantities_and_missing_first_seen() -> None:
    row = {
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
        "buy_sell_base_ratio": "1.6666666666666667",
    }
    batch = _read(
        _artifact([row], area="ratios/bybit/taker_observed/BTCUSDT/5min"),
        instruments=(_instrument(ContractVenue.BYBIT_LINEAR),),
    )
    actual = batch.rows[0]
    assert actual.received_ns is None and actual.first_seen_ns is None
    assert isinstance(actual.event, FuturesStat)
    assert actual.event.taker_buy_qty == D("2.5")
    assert actual.event.taker_sell_qty == D("1.5")
    assert actual.event.available_ns == START * NS_PER_MS + 900_000_000_000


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
        _artifact([{"ts": START, "data": payload}], area=f"ratios/{venue}/long_short/{symbol}/5m"),
        instruments=(_instrument(ContractVenue.BYBIT_LINEAR),),
    )
    assert batch.replay_events() == ()
    assert batch.rows[0].first_seen_ns is None
    assert "ACCOUNT_RATIO_REPLAY_TYPE_MISSING" in batch.issues
    assert batch.rows[0].native_payload == canonical_bytes(payload)


@pytest.mark.parametrize("legacy", [False, True])
def test_kraken_actual_csv_retains_both_exchange_times_and_native_metadata_gap(
    legacy: bool,
) -> None:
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
    plain = (",".join(header) + "\n" + ",".join(row[key] for key in header) + "\n").encode()
    packed = gzip.compress(plain, mtime=0)
    source = _manifest(f"kraken/trades/PF_XBTUSD/PF_XBTUSD-trades-{DAY}.csv.gz", packed)
    batch = _read(
        (source, packed), instruments=(_instrument(ContractVenue.KRAKEN_PF, quote="USD"),)
    )
    actual = batch.rows[0]
    assert actual.trade is not None
    assert actual.trade.event_ms == START + 2
    assert actual.trade.trade_ms == START + (2 if legacy else 1)
    assert actual.trade.quantity == D("2.5")
    assert actual.received_ns is None and actual.first_seen_ns is None
    assert actual.event is None
    assert "NATIVE_CURRENCY_OUTSIDE_USDT_USDC_SCOPE" in batch.issues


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
    with pytest.raises(ValueError):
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
    with pytest.raises(RecordedBatchError, match="bound|size"):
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
