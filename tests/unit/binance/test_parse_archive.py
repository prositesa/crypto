"""BT2 synthetic documented-column CSVs, never fabricated raw archive captures.

P12 retained public REST JSON/S3 lists contain no actual CSV headers. COIN-M example
numbers follow the primary Binance public-data README. Funding/metrics/depth stay held.
"""

import hashlib
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from trader.adapters.binance.archive_paths import (
    ArchiveFrequency,
    ArchiveKind,
    ArchivePath,
    parse_archive_path,
    verify_checksum,
)
from trader.adapters.binance.parse_archive import (
    AGG_TRADE_HEADER,
    CM_KLINE_HEADER,
    UM_KLINE_HEADER,
    ArchiveCSVSchema,
    UnsupportedArchiveLayoutError,
    iter_archive_lines,
    parse_archive_csv,
)
from trader.adapters.binance.parsing import ParseFailure
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.replay_events import AggTradePrint, AvailabilityPolicy, BarClosed
from trader_domain.venues import InstrumentKey

NON_ASCII_SYMBOL = "\u5e01\u5b89\u4eba\u751fUSDT"
BASE = "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-1970-01.zip"
ROW = "0,100,102,99,101,2,59999,201,3,1,100,0\n"


def _schema() -> ArchiveCSVSchema:
    return ArchiveCSVSchema(
        ArchiveKind.KLINES,
        UM_KLINE_HEADER,
        "synthetic documented-column export, not raw CSV capture",
    )


def _payload(row: str = ROW) -> bytes:
    return (",".join(UM_KLINE_HEADER) + "\n" + row).encode("utf-8")


def _parse(data: bytes) -> tuple[Any, ...]:
    return parse_archive_csv(
        data,
        archive=parse_archive_path(BASE),
        schema=_schema(),
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id="epoch-1",
        policy=AvailabilityPolicy(see_ns=150 * NS_PER_MS),
    )


def test_exact_public_paths_round_trip_for_every_planned_dataset() -> None:
    paths = (
        BASE,
        BASE + ".CHECKSUM",
        "data/futures/cm/monthly/markPriceKlines/BTCUSD_PERP/1m/BTCUSD_PERP-1m-2020-06.zip",
        "data/futures/um/daily/indexPriceKlines/BTCUSDT/1m/BTCUSDT-1m-2026-10-01.zip",
        "data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-09.zip",
        "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2026-09.zip",
        "data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2026-10-01.zip",
        "data/futures/um/daily/bookDepth/BTCUSDT/BTCUSDT-bookDepth-2026-10-01.zip",
    )
    for path in paths:
        assert parse_archive_path(path).relative_path == path


@pytest.mark.parametrize(
    "path",
    [
        "/" + BASE,
        "../" + BASE,
        BASE.replace("data/futures/um", "data/spot"),
        BASE.replace("BTCUSDT-1m-1970-01.zip", "part-00001.zip"),
        BASE.replace("BTCUSDT", "__HIVE_DEFAULT_PARTITION__"),
        BASE.replace("1970-01.zip", "1970-13.zip"),
        BASE.replace("BTCUSDT-1m", "ETHUSDT-1m"),
        BASE.replace("1970-01.zip", "1970-01-01.zip"),
        BASE + ".exe",
        BASE + ".CHECKSUM.CHECKSUM",
        BASE.replace("klines", "unknownData"),
        BASE.replace("/1m/", "/1s/"),
    ],
)
def test_alias_partition_calendar_and_foreign_routes_fail_closed(path: str) -> None:
    with pytest.raises(ValueError, match=r"archive|allowed|canonical"):
        parse_archive_path(path)


def test_checksum_binds_supplied_bytes_and_exact_unicode_basename() -> None:
    archive = parse_archive_path(BASE.replace("BTCUSDT", NON_ASCII_SYMBOL))
    data = b"synthetic zip bytes"
    line = (
        hashlib.sha256(data).hexdigest().encode() + b"  " + archive.filename.encode("utf-8") + b"\n"
    )
    assert verify_checksum(archive, line, data)
    assert not verify_checksum(archive, line, data + b"tamper")
    assert not verify_checksum(parse_archive_path(BASE), line, data)
    assert not verify_checksum(archive, line + b"tail", data)


def test_periods_use_utc_integer_milliseconds_and_leap_day() -> None:
    monthly = parse_archive_path(BASE.replace("1970-01", "2024-02"))
    day = ArchivePath(
        monthly.key,
        ArchiveKind.KLINES,
        ArchiveFrequency.DAILY,
        date(2024, 2, 29),
        monthly.timeframe,
    )
    begin, end = monthly.period_bounds_ms()
    assert end - begin == 29 * 86_400_000
    assert day.period_bounds_ms()[1] == end


def test_closed_bar_reuses_existing_rest_candle_rules_and_availability() -> None:
    events = _parse(_payload())
    assert len(events) == 1
    assert isinstance(events[0], BarClosed)
    assert events[0].candle.close == Decimal(101)
    assert events[0].available_ns == 60 * NS_PER_S + 150 * NS_PER_MS
    assert events[0].family is ContractFamily.CRYPTO_PERPETUAL


def test_non_ascii_instrument_stays_exact_through_path_and_bar() -> None:
    archive = parse_archive_path(BASE.replace("BTCUSDT", NON_ASCII_SYMBOL))
    events = parse_archive_csv(
        _payload(),
        archive=archive,
        schema=_schema(),
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id="epoch-1",
        policy=AvailabilityPolicy(see_ns=0),
    )
    assert events[0].key.symbol == NON_ASCII_SYMBOL
    assert isinstance(events[0], BarClosed)
    assert events[0].candle.symbol == NON_ASCII_SYMBOL


def test_coin_m_primary_example_keeps_contract_and_coin_volume_units() -> None:
    archive = parse_archive_path(
        "data/futures/cm/monthly/klines/BTCUSD_PERP/1m/BTCUSD_PERP-1m-2020-06.zip"
    )
    schema = ArchiveCSVSchema(
        ArchiveKind.KLINES, CM_KLINE_HEADER, "primary COIN-M example, synthetic header"
    )
    row = (
        "1591258320000,9640.7,9642.4,9640.6,9642.0,206,"
        "1591258379999,2.13660389,48,119,1.23424865,0\n"
    )
    events = parse_archive_csv(
        (",".join(CM_KLINE_HEADER) + "\n" + row).encode(),
        archive=archive,
        schema=schema,
        family=ContractFamily.COIN_M_PERPETUAL,
        epoch_id="coin-epoch",
        policy=AvailabilityPolicy(see_ns=0),
    )
    assert isinstance(events[0], BarClosed)
    assert events[0].candle.volume == Decimal(206)
    assert events[0].candle.quote_volume == Decimal("2.13660389")


@pytest.mark.parametrize(
    "data",
    [
        ROW.encode(),
        _payload().replace(b"Open time", b"unknown"),
        _payload().replace(b"Open time,Open", b"Open,Open time"),
        _payload().replace(b",Ignore\n", b",Ignore,unknown\n"),
        b"\xef\xbb\xbf" + _payload(),
        b"\xff" + _payload(),
    ],
)
def test_unknown_missing_header_or_encoding_has_no_autodetection(data: bytes) -> None:
    with pytest.raises(ParseFailure, match=r"header|utf8|bom"):
        _parse(data)


@pytest.mark.parametrize(
    "row",
    [
        ROW.replace("59999", "59999000"),
        ROW.replace("0,100", "0.0,100"),
        ROW.replace("100,102", "NaN,102"),
        ROW.replace("100,102", "1e3,102"),
        ROW + ROW,
        ROW.replace("0,100", "2678400000,100"),
        "\n",
        '"unterminated\n',
    ],
)
def test_bad_units_numbers_duplicates_or_record_shape_reject(row: str) -> None:
    with pytest.raises((ParseFailure, ValueError)):
        _parse(_payload(row))


def test_aggregate_documented_columns_produce_one_typed_print() -> None:
    archive = parse_archive_path(
        "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-1970-01.zip"
    )
    schema = ArchiveCSVSchema(
        ArchiveKind.AGG_TRADES, AGG_TRADE_HEADER, "synthetic primary FUTURES aggTrades columns"
    )
    payload = (
        ",".join(AGG_TRADE_HEADER) + "\n26129,0.01633102,4.70443515,27781,27781,1000,true\n"
    ).encode()
    rows = parse_archive_csv(
        payload,
        archive=archive,
        schema=schema,
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id="epoch-1",
        policy=AvailabilityPolicy(see_ns=10),
    )
    assert isinstance(rows[0], AggTradePrint)
    assert rows[0].price == Decimal("0.01633102")
    assert rows[0].quantity == Decimal("4.70443515")
    assert rows[0].buyer_maker is True
    assert rows[0].available_ns == 1000 * NS_PER_MS + 10


@pytest.mark.parametrize(
    "kind", [ArchiveKind.FUNDING_RATE, ArchiveKind.METRICS, ArchiveKind.BOOK_DEPTH]
)
def test_unevidenced_raw_layouts_remain_unsupported(kind: ArchiveKind) -> None:
    with pytest.raises(UnsupportedArchiveLayoutError, match="unevidenced"):
        ArchiveCSVSchema(kind, ("guessed",), "not evidence")


def test_right_column_count_does_not_qualify_unknown_semantics() -> None:
    with pytest.raises(UnsupportedArchiveLayoutError, match="unknown raw"):
        ArchiveCSVSchema(
            ArchiveKind.KLINES, tuple(f"column-{index}" for index in range(12)), "synthetic"
        )


def test_streaming_prefix_is_not_whole_file_qualification() -> None:
    rows = iter_archive_lines(
        [",".join(UM_KLINE_HEADER) + "\n", ROW, "malformed\n"],
        archive=parse_archive_path(BASE),
        schema=_schema(),
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id="epoch-1",
        policy=AvailabilityPolicy(see_ns=0),
    )
    assert isinstance(next(rows), BarClosed)
    with pytest.raises(ParseFailure, match="column_count"):
        next(rows)


def test_native_schema_corruption_is_revalidated_before_parsing() -> None:
    schema = _schema()
    object.__setattr__(schema, "columns", tuple(f"unknown-{index}" for index in range(12)))
    with pytest.raises(UnsupportedArchiveLayoutError, match="unknown raw"):
        parse_archive_csv(
            _payload(),
            archive=parse_archive_path(BASE),
            schema=schema,
            family=ContractFamily.CRYPTO_PERPETUAL,
            epoch_id="epoch-1",
            policy=AvailabilityPolicy(see_ns=0),
        )


def test_wrong_segment_header_cannot_relabel_coin_volume_as_usd() -> None:
    archive = parse_archive_path(
        "data/futures/cm/monthly/klines/BTCUSD_PERP/1m/BTCUSD_PERP-1m-1970-01.zip"
    )
    with pytest.raises(ValueError, match="volume units"):
        parse_archive_csv(
            _payload(),
            archive=archive,
            schema=_schema(),
            family=ContractFamily.COIN_M_PERPETUAL,
            epoch_id="epoch-1",
            policy=AvailabilityPolicy(see_ns=0),
        )


def test_direct_native_identity_rejects_reserved_hive_partition_marker() -> None:
    key = InstrumentKey(ContractVenue.USD_M, "__HIVE_DEFAULT_PARTITION__")
    with pytest.raises(ValueError, match="partition marker"):
        replace(parse_archive_path(BASE), key=key)
