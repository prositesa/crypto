"""BT2 offline header-driven CSV to existing L0 replay rows; no file/network opener.

Primary column semantics: Binance binance-public-data README FUTURES, observed 2026-10-27:
https://raw.githubusercontent.com/binance/binance-public-data/master/README.md
A caller supplies its exact observed header and descriptive source reference. This is data,
not an authentication/verification flag. No retained actual CSV headers exist in the P12
hist-data/live inventory. Defaults for undocumented raw header spellings are not invented.
FundingRate, metrics and bookDepth layouts stay unsupported until their actual headers and
units are evidenced. Synthetic/converted CSV tests do not qualify those archive captures.
"""

import csv
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from typing import Final

from trader.adapters.binance.archive_paths import ArchiveKind, ArchivePath
from trader.adapters.binance.parse_market_rest import parse_klines
from trader.adapters.binance.parsing import ParseFailure
from trader_domain.candles import Candle, CandleKind, CandleSource
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import to_decimal
from trader_domain.lab_vocab import MAX_REF_CHARS
from trader_domain.replay_events import (
    AggTradePrint,
    AvailabilityPolicy,
    BarClosed,
    CandleData,
    ReplayEvent,
)

MAX_CSV_BYTES: Final = 64 * 1024 * 1024
MAX_CSV_LINE_CHARS: Final = 4096
MAX_INTEGER_DIGITS: Final = 19
MAX_INT64: Final = (1 << 63) - 1
_KLINE_KINDS = {
    ArchiveKind.KLINES: CandleKind.TRADE,
    ArchiveKind.MARK_KLINES: CandleKind.MARK,
    ArchiveKind.INDEX_KLINES: CandleKind.INDEX,
}
_KLINE_COLUMNS: Final = 12
_AGG_COLUMNS: Final = 7
# Exact primary README table labels, not a claim about missing raw CSV header captures.
UM_KLINE_HEADER = (
    "Open time",
    "Open",
    "High",
    "Low",
    "Close",
    "Volume",
    "Close time",
    "Quote asset volume",
    "Number of trades",
    "Taker buy base asset volume",
    "Taker buy quote asset volume",
    "Ignore",
)
CM_KLINE_HEADER = (
    "Open time",
    "Open",
    "High",
    "Low",
    "Close",
    "Volume",
    "Close time",
    "Base asset volume",
    "Number of trades",
    "Taker buy volume",
    "Taker buy base asset volume",
    "Ignore",
)
AGG_TRADE_HEADER = (
    "Aggregate tradeId",
    "Price",
    "Quantity",
    "First tradeId",
    "Last tradeId",
    "Timestamp",
    "Was the buyer the maker",
)


class UnsupportedArchiveLayoutError(ValueError):
    """Actual raw archive header/units are not yet a supported explicit contract."""


@dataclass(frozen=True, slots=True)
class ArchiveCSVSchema:
    """Explicit caller-observed header; source_ref is descriptive and confers no trust."""

    kind: ArchiveKind
    columns: tuple[str, ...]
    source_ref: str

    def __post_init__(self) -> None:
        if (
            type(self.kind) is not ArchiveKind
            or type(self.columns) is not tuple
            or type(self.source_ref) is not str
        ):
            raise TypeError("CSV schema uses exact native dataset/header/source types")
        if (
            not 0 < len(self.source_ref) <= MAX_REF_CHARS
            or not self.columns
            or any(type(item) is not str or not item for item in self.columns)
        ):
            raise ValueError("CSV schema names its actual nonempty header and source")
        if len(set(self.columns)) != len(self.columns):
            raise ValueError("CSV header cannot have duplicate columns")
        expected = (
            _KLINE_COLUMNS
            if self.kind in _KLINE_KINDS
            else _AGG_COLUMNS
            if self.kind is ArchiveKind.AGG_TRADES
            else None
        )
        if expected is None:
            raise UnsupportedArchiveLayoutError(
                "actual fundingRate/metrics/bookDepth layouts remain unevidenced"
            )
        if len(self.columns) != expected:
            raise ValueError("CSV header has the exact primary-documented column count")
        allowed = (
            (UM_KLINE_HEADER, CM_KLINE_HEADER) if self.kind in _KLINE_KINDS else (AGG_TRADE_HEADER,)
        )
        if self.columns not in allowed:
            raise UnsupportedArchiveLayoutError(
                "unknown raw CSV header spelling/order; actual capture qualification required"
            )


def _uint(text: str) -> int:
    if not text or len(text) > MAX_INTEGER_DIGITS or not text.isascii() or not text.isdecimal():
        raise ParseFailure("archive.integer", "not_bounded_integer_text")
    value = int(text)
    if value > MAX_INT64:
        raise ParseFailure("archive.integer", "out_of_range")
    return value


def _csv_row(line: str) -> list[str]:
    if type(line) is not str or len(line) > MAX_CSV_LINE_CHARS:
        raise ParseFailure("archive.csv", "line_bound")
    try:
        row = next(csv.reader([line], strict=True))
    except (csv.Error, StopIteration):
        raise ParseFailure("archive.csv", "malformed_record") from None
    if not row or any("\n" in item or "\r" in item for item in row):
        raise ParseFailure("archive.csv", "multiline_or_empty_record")
    return row


def _in_period(timestamp_ms: int, archive: ArchivePath) -> None:
    start, end = archive.period_bounds_ms()
    if not start <= timestamp_ms < end:
        raise ParseFailure("archive.timestamp", "outside_file_millisecond_period")


def _bar(
    row: list[str],
    archive: ArchivePath,
    schema: ArchiveCSVSchema,
    family: ContractFamily,
    epoch_id: str,
    policy: AvailabilityPolicy,
) -> BarClosed:
    raw: list[object] = list(row)
    for index in (0, 6, 8):
        raw[index] = _uint(row[index])
    bars = parse_klines([raw])
    bar = bars[0]
    _in_period(bar.open_time_ms, archive)
    _in_period(bar.close_time_ms, archive)
    if archive.timeframe is None:
        raise ValueError("candle archive lacks its timeframe")
    candle = Candle.from_bar(
        symbol=archive.key.symbol,
        timeframe=archive.timeframe,
        kind=_KLINE_KINDS[archive.kind],
        source=CandleSource.REST,
        bar=bar,
        closed=True,
    )
    return BarClosed(
        key=archive.key,
        family=family,
        epoch_id=epoch_id,
        source_ref=schema.source_ref,
        exchange_ns=bar.close_time_ms * NS_PER_MS,
        available_ns=policy.candle(bar.close_time_ms),
        seq=bar.open_time_ms,
        candle=CandleData.from_candle(candle),
    )


def _aggregate(
    row: list[str],
    archive: ArchivePath,
    schema: ArchiveCSVSchema,
    family: ContractFamily,
    epoch_id: str,
    policy: AvailabilityPolicy,
) -> AggTradePrint:
    identifier, first, last, timestamp = (_uint(row[index]) for index in (0, 3, 4, 5))
    _in_period(timestamp, archive)
    if first > last or row[6] not in ("true", "false"):
        raise ParseFailure("archive.aggregate", "invalid_trade_range_or_maker_flag")
    return AggTradePrint(
        key=archive.key,
        family=family,
        epoch_id=epoch_id,
        source_ref=schema.source_ref,
        exchange_ns=timestamp * NS_PER_MS,
        available_ns=timestamp * NS_PER_MS + policy.see_ns,
        seq=identifier,
        trade_id=row[0],
        price=to_decimal(row[1]),
        quantity=to_decimal(row[2]),
        buyer_maker=row[6] == "true",
    )


def iter_archive_lines(
    lines: Iterable[str],
    *,
    archive: ArchivePath,
    schema: ArchiveCSVSchema,
    family: ContractFamily,
    epoch_id: str,
    policy: AvailabilityPolicy,
) -> Iterator[ReplayEvent]:
    """Stream decoded UTF-8 physical lines. A caller must not publish an incomplete file.

    No layout autodetection, skipped row, guessed family or fallback schema. All rows are
    checked; a late failure leaves the file unqualified, even when a prefix was yielded.
    """
    if type(archive) is not ArchivePath or type(schema) is not ArchiveCSVSchema:
        raise TypeError("native archive identity and schema required")
    archive, schema = replace(archive), replace(schema)
    policy = AvailabilityPolicy.model_validate(policy)
    if archive.checksum or archive.kind is not schema.kind or type(family) is not ContractFamily:
        raise ValueError("CSV source identity and explicit listing family must match")
    if archive.kind in _KLINE_KINDS:
        expected = (
            UM_KLINE_HEADER if archive.key.segment is ContractVenue.USD_M else CM_KLINE_HEADER
        )
        if schema.columns != expected:
            raise ValueError("CSV volume units/header must match its actual Binance segment")
    iterator = iter(lines)
    try:
        first = next(iterator)
    except StopIteration:
        raise ParseFailure("archive.header", "missing_header") from None
    if tuple(_csv_row(first)) != schema.columns:
        raise ParseFailure("archive.header", "unknown_missing_or_reordered_columns")
    previous_seq = -1
    previous_time = -1
    count = 0
    for line in iterator:
        row = _csv_row(line)
        if len(row) != len(schema.columns):
            raise ParseFailure("archive.csv", "column_count")
        event = (
            _bar(row, archive, schema, family, epoch_id, policy)
            if archive.kind in _KLINE_KINDS
            else _aggregate(row, archive, schema, family, epoch_id, policy)
        )
        if event.seq <= previous_seq or event.exchange_ns < previous_time:
            raise ParseFailure("archive.csv", "non_increasing_sequence_or_time")
        previous_seq, previous_time = event.seq, event.exchange_ns
        count += 1
        yield event
    if not count:
        raise ParseFailure("archive.csv", "no_data_rows")


def parse_archive_csv(
    data: bytes,
    *,
    archive: ArchivePath,
    schema: ArchiveCSVSchema,
    family: ContractFamily,
    epoch_id: str,
    policy: AvailabilityPolicy,
) -> tuple[ReplayEvent, ...]:
    """Bounded all-or-nothing page reader; large files use the checked streaming iterator."""
    if type(data) is not bytes or len(data) > MAX_CSV_BYTES or data.startswith(b"\xef\xbb\xbf"):
        raise ParseFailure("archive.csv", "byte_bound_or_bom")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ParseFailure("archive.csv", "not_utf8") from None
    return tuple(
        iter_archive_lines(
            text.splitlines(keepends=True),
            archive=archive,
            schema=schema,
            family=family,
            epoch_id=epoch_id,
            policy=policy,
        )
    )
