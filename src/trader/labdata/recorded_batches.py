"""BT3 bounded readers of the public recorders' actual compressed artifacts.

public_market_recorder.Journal writes {ts,data} JSONL gzip chunks. Trade ts is raw
host receive time; REST ratio ts is exchange series time, with no receive time.
The stream compactor concatenates complete gzip members into sealed.jsonl.gz; it
writes no universal JSON manifest. Caller-supplied ManifestFile rows must therefore
come from the actual artifact inventory. Kraken venues.py writes the separate
executions CSV.gz headers below and keeps both native exchange timestamps.

This module opens no file or network connection and writes nothing. A caller passes
bounded artifact bytes, native epochs/listings, and a trade decoder composed from the
existing P3 adapters. OKX trades-all needs the individual parse_trade_row seam, not
the P3 stream catalogue's unsupported route. Native quantities stay in their listing
units, including OKX contracts. No quote/margin currency is guessed from a symbol.

Decoded data is not complete-coverage evidence. Native history-ledger receipts and
verified archive bars can supply that evidence through the reconciliation functions.
Sealing/latest_ms alone cannot. Availability is the approved explicit model policy,
labelled ESTIMATE; receive/first-seen facts stay separate from exchange time. Unknown
coverage, missing native scope and incomplete PAPER inputs do not become eligible.
"""

import hashlib
import re
import zlib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from typing import Final

from trader_domain.candles import CandleKind, CandleSource, Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractRecord, ContractVenue
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile
from trader_domain.event_archive import (
    EncodedEventArchive,
    EventArchiveAssociation,
    encode_event_archive,
    require_bound,
)
from trader_domain.exchange_models import to_decimal
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS, LabLabel
from trader_domain.market_models import Listing
from trader_domain.market_quality import DataState
from trader_domain.recorded_source import RecordedGap as _RecordedGap
from trader_domain.replay_events import (
    AggTradePrint,
    AvailabilityPolicy,
    BarClosed,
    FuturesStat,
    FuturesStatKind,
    ReplayEvent,
    event_order_key,
)
from trader_domain.venues import InstrumentKey

_DAY_MS: Final = 86_400_000
_MINUTE_MS: Final = 60_000
_BUCKET_MS: Final = 300_000
_DAY_CHARS: Final = 10
_MONTH_CHARS: Final = 7
_MONTHS: Final = 12
_STREAM_PARTS: Final = 4
_RATIO_PARTS: Final = 7
_SEQUENCE_DIGITS: Final = len(str(INT64_MAX))
_EPOCH: Final = date(1970, 1, 1)
_SHA: Final = re.compile(r"[0-9a-f]{64}\Z")
_TOKEN: Final = re.compile(r"[A-Za-z0-9_.:-]{1,64}\Z")
_INTEGER: Final = re.compile(r"[0-9]+\Z")
_KRAKEN_NUMBER: Final = re.compile(r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?\Z")
_TAKER_FIELDS: Final = frozenset(
    {
        "ts",
        "symbol",
        "buy_base",
        "sell_base",
        "buy_quote",
        "sell_quote",
        "observed_trades",
        "first_trade_ms",
        "last_trade_ms",
        "coverage",
        "buy_sell_base_ratio",
    }
)
# public_market_recorder.py uses the unmodified Python Decimal context for this field.
_RATIO_CONTEXT: Final = Context(prec=28, rounding=ROUND_HALF_EVEN)
_SEGMENTS: Final = {
    "binance": ContractVenue.USD_M,
    "bybit": ContractVenue.BYBIT_LINEAR,
    "okx": ContractVenue.OKX_SWAP,
    "kraken": ContractVenue.KRAKEN_PF,
}
_KRAKEN_ORDER_COLUMNS: Final = (
    "uid",
    "direction",
    "order_type",
    "quantity",
    "limit_price",
    "reduce_only",
    "timestamp_ms",
    "last_update_ms",
)
KRAKEN_HEADER_V1: Final = (
    "timestamp_ms",
    "execution_uid",
    "price",
    "quantity",
    "mark_price",
    "usd_value",
    "limit_filled",
    "taker_reduced_quantity",
    *(
        f"{side}_{column}"
        for side in ("maker", "taker", "old_taker")
        for column in _KRAKEN_ORDER_COLUMNS
    ),
    "event_uid",
)
KRAKEN_HEADER: Final = (*KRAKEN_HEADER_V1, "execution_timestamp_ms")


class RecordedBatchError(ValueError):
    """Corrupt, unsupported, unbound or contradictory external recording data."""


class BatchKind(StrEnum):
    TRADES = "TRADES"
    GAPS = "GAPS"
    RATIO = "RATIO"
    OBSERVED_TAKER = "OBSERVED_TAKER"
    KRAKEN_EXECUTIONS = "KRAKEN_EXECUTIONS"


@dataclass(frozen=True, slots=True)
class RecordedPolicy:
    max_compressed_bytes: int
    max_decoded_bytes: int
    max_line_bytes: int
    max_rows: int
    max_members: int
    availability: AvailabilityPolicy

    def __post_init__(self) -> None:
        for value in (
            self.max_compressed_bytes,
            self.max_decoded_bytes,
            self.max_line_bytes,
            self.max_rows,
            self.max_members,
        ):
            if type(value) is not int or not 0 < value <= INT64_MAX:
                raise RecordedBatchError(
                    "recording allocation bounds are explicit positive integers"
                )


@dataclass(frozen=True, slots=True)
class RecordedInstrument:
    """Existing native epoch and listing facts; no new scope/verification flag."""

    epoch: InstrumentEpoch
    listing: Listing

    def contract(self, key: InstrumentKey, at_ms: int) -> ContractRecord:
        epoch = self.epoch
        record = self.listing.get(key.symbol)
        if (
            epoch.key != key
            or self.listing.venue is not key.segment
            or record is None
            or record.venue is not key.segment
            or epoch.family is not ContractFamily.CRYPTO_PERPETUAL
            or record.family is not ContractFamily.CRYPTO_PERPETUAL
            or not epoch.listed_at(at_ms * NS_PER_MS)
        ):
            raise RecordedBatchError(
                "recorded symbol needs its actual listed crypto perpetual metadata"
            )
        return record


@dataclass(frozen=True, slots=True)
class RecordedTrade:
    """Projection from an existing P3 trade parser; quantities retain its native units."""

    symbol: str
    trade_id: str
    trade_ms: int
    event_ms: int | None
    price: Decimal
    quantity: Decimal
    buyer_maker: bool
    native_seq: int | None = None
    first_trade_id: int | None = None
    last_trade_id: int | None = None


TradeDecoder = Callable[[ContractVenue, Mapping[str, object]], tuple[RecordedTrade, ...]]


@dataclass(frozen=True, slots=True)
class MemberEvidence:
    plain_sha256: str
    packed_sha256: str
    plain_bytes: int
    packed_bytes: int


@dataclass(frozen=True, slots=True)
class RecordedRow:
    byte_offset: int
    frame_index: int
    raw_sha256: str
    received_ns: int | None
    first_seen_ns: int | None
    native_event_ns: int | None
    native_sequence: int | None
    trade_id: str | None
    native_payload: bytes
    event: ReplayEvent | None
    labels: tuple[LabLabel, ...]
    trade: RecordedTrade | None = None


RecordedGap = _RecordedGap


@dataclass(frozen=True, slots=True)
class RecordedBatch:
    source: ManifestFile
    kind: BatchKind
    venue: ContractVenue
    rows: tuple[RecordedRow, ...]
    gaps: tuple[RecordedGap, ...]
    members: tuple[MemberEvidence, ...]
    issues: tuple[str, ...]
    quality: DataState
    coverage_sources: tuple[ManifestFile, ...] = ()
    covered_intervals: tuple[tuple[InstrumentKey, int, int], ...] = ()
    coverage_manifest_hash: str | None = None

    def replay_events(self) -> tuple[ReplayEvent, ...]:
        """Deduplicate overlaps while retaining every original observation in rows."""
        found: dict[tuple[str, str, str, str], ReplayEvent] = {}
        for row in self.rows:
            event = row.event
            if event is None:
                continue
            identifier = (
                event.trade_id
                if isinstance(event, AggTradePrint)
                else f"{event.exchange_ns}:{event.statistic}"
                if isinstance(event, FuturesStat)
                else str(event.seq)
            )
            identity = (event.key.text, event.epoch_id, event.kind, identifier)
            previous = found.get(identity)
            if previous is not None:
                excluded = {"seq", "source_ref", "available_ns"}
                if previous.model_dump(exclude=excluded) != event.model_dump(exclude=excluded):
                    raise RecordedBatchError("overlapping identity has conflicting source values")
                if previous.available_ns <= event.available_ns:
                    continue
            found[identity] = event
        ordered = tuple(sorted(found.values(), key=event_order_key))
        for before, after in pairwise(ordered):
            if event_order_key(before) == event_order_key(after):
                raise RecordedBatchError(
                    "different native trades collide in the replay ordering key"
                )
        return ordered

    def eligible_events(self) -> tuple[ReplayEvent, ...]:
        """Unknown or incomplete recordings never silently become clean learning input."""
        if self.quality is not DataState.FRESH or self.issues:
            raise RecordedBatchError("recorded coverage/scope is not clean eligible evidence")
        return self.replay_events()


def _covered(
    batch: RecordedBatch,
    rows: tuple[RecordedRow, ...],
    sources: tuple[ManifestFile, ...],
    key: InstrumentKey,
    start_ns: int,
    end_ns: int,
) -> RecordedBatch:
    issues = tuple(issue for issue in batch.issues if issue != "COVERAGE_NOT_PROVEN")
    return replace(
        batch,
        rows=rows,
        coverage_sources=sources,
        covered_intervals=((key, start_ns, end_ns),),
        issues=issues,
        quality=DataState.UNKNOWN if issues else DataState.FRESH,
    )


def reconcile_recorded_history(
    batch: RecordedBatch,
    ledger_source: ManifestFile,
    ledger_bytes: bytes,
    *,
    policy: RecordedPolicy,
) -> RecordedBatch:
    """Check the actual venues.py Kraken history receipt, with last-record-wins semantics.

    The caller supplies the bounded manifest-listed ledger bytes, not a new completion flag.
    A matched receipt proves this history unit, never native USDT/USDC metadata or PAPER quality.
    """
    if batch.kind is not BatchKind.KRAKEN_EXECUTIONS:
        raise RecordedBatchError("this history receipt belongs to the Kraken executions writer")
    if ledger_source.name != "manifests/kraken-trades.done.jsonl":
        raise RecordedBatchError("history evidence is the actual Kraken trades done ledger")
    _verify_plain(ledger_source, ledger_bytes, policy)
    latest: dict[str, object] | None = None
    for line in ledger_bytes.splitlines(keepends=True):
        value = _object(loads_strict(line))
        _text(value.get("key"))
        if value["key"] == batch.source.name:
            latest = value
    if latest is None:
        raise RecordedBatchError("history ledger has no completed receipt for this source")
    required = {"key", "start", "end", "rows", "bytes", "first", "last", "sha256", "at"}
    if not required <= set(latest) or set(latest) - required - {"note"}:
        raise RecordedBatchError("history receipt differs from record_trade_unit's actual schema")
    if "note" in latest:
        _text(latest["note"])
    _text(latest["at"])
    source = batch.source
    times = tuple(row.native_event_ns for row in batch.rows)
    first = times[0] if times else None
    last = times[-1] if times else None
    expected = (
        source.name,
        source.start_ns // NS_PER_MS,
        source.end_ns // NS_PER_MS,
        len(batch.rows),
        source.size_bytes,
        first // NS_PER_MS if first is not None else None,
        last // NS_PER_MS if last is not None else None,
        source.sha256,
    )
    actual = (
        latest["key"],
        _time(latest["start"]),
        _time(latest["end"]),
        _count(latest["rows"]),
        _count(latest["bytes"]),
        None if latest["first"] is None else _time(latest["first"]),
        None if latest["last"] is None else _time(latest["last"]),
        latest["sha256"],
    )
    if (
        actual != expected
        or not ledger_source.start_ns <= source.start_ns < source.end_ns <= ledger_source.end_ns
    ):
        raise RecordedBatchError(
            "history receipt disagrees with the verified source bytes/rows/unit"
        )
    key = InstrumentKey(batch.venue, _text(_route(source.name).symbol))
    return _covered(batch, batch.rows, (ledger_source,), key, source.start_ns, source.end_ns)


def _verify_plain(source: ManifestFile, data: bytes, policy: RecordedPolicy) -> None:
    if (
        type(data) is not bytes
        or len(data) != source.size_bytes
        or len(data) > policy.max_decoded_bytes
        or hashlib.sha256(data).hexdigest() != source.sha256
    ):
        raise RecordedBatchError("history evidence bytes differ from their bounded manifest")
    lines = data.splitlines(keepends=True)
    if (
        not lines
        or len(lines) > policy.max_rows
        or any(not line.endswith(b"\n") or len(line) > policy.max_line_bytes for line in lines)
    ):
        raise RecordedBatchError("history evidence has bounded complete JSON lines")


def reconcile_recorded_bars(
    batch: RecordedBatch,
    *,
    manifest: DataManifest,
    bars: Iterable[BarClosed],
    instrument: RecordedInstrument,
    start_ns: int,
    end_ns: int,
    policy: RecordedPolicy,
) -> RecordedBatch:
    """Admit one explicit Binance minute-aligned sample window against verified archive bars.

    Root composition supplies ArchiveReader.bars() AFTER its actual first-read digest check.
    Every minute, including zero-volume minutes, must be supplied. We match original f/l
    execution ranges, OHLC, base/quote/taker totals and trade count using exact arithmetic.
    The returned projection covers only this window; the original recording stays unchanged.
    A matching sample is not a claim of full-day/full-market coverage. Native receive facts
    and approved SAMPLE/ESTIMATE labels remain present. No adapter/Core import is needed.
    """
    minute = _MINUTE_MS * NS_PER_MS
    key = instrument.epoch.key
    if (
        batch.kind is not BatchKind.TRADES
        or batch.venue is not ContractVenue.USD_M
        or key.segment is not batch.venue
    ):
        raise RecordedBatchError(
            "archive bar reconciliation currently consumes Binance USD-M aggTrades"
        )
    if (
        type(start_ns) is not int
        or type(end_ns) is not int
        or not 0 <= start_ns < end_ns <= INT64_MAX
        or start_ns % minute
        or end_ns % minute
        or (end_ns - start_ns) // minute > policy.max_rows
    ):
        raise RecordedBatchError(
            "archive reconciliation needs a bounded whole-minute sample window"
        )
    record = instrument.contract(key, start_ns // NS_PER_MS)
    instrument.contract(key, (end_ns - 1) // NS_PER_MS)
    if (
        record.quote_asset not in {"USDT", "USDC"}
        or record.margin_asset not in {"USDT", "USDC"}
        or instrument.epoch.epoch_id not in batch.source.epoch_ids
    ):
        raise RecordedBatchError(
            "archive reconciliation requires actual permitted native currency/epoch facts"
        )
    selected = tuple(
        row
        for row in batch.rows
        if row.event is not None
        and row.event.key == key
        and start_ns <= row.event.exchange_ns < end_ns
    )
    groups = _group_trades(selected, instrument.epoch.epoch_id)
    sources = {source.name: source for source in manifest.files}
    epochs = {epoch.epoch_id: epoch for epoch in manifest.epochs}
    found: dict[int, BarClosed] = {}
    used: dict[str, ManifestFile] = {}
    for index, bar in enumerate(bars):
        if index >= policy.max_rows:
            raise RecordedBatchError("archive witness row allocation bound exceeded")
        candle = bar.candle
        opened, closed = candle.open_time_ms * NS_PER_MS, (candle.close_time_ms + 1) * NS_PER_MS
        source, epoch = sources.get(bar.source_ref), epochs.get(bar.epoch_id)
        if (
            bar.key != key
            or bar.family is not ContractFamily.CRYPTO_PERPETUAL
            or candle.kind is not CandleKind.TRADE
            or candle.source is not CandleSource.REST
            or candle.timeframe is not Timeframe.M1
            or not start_ns <= opened < closed <= end_ns
            or closed - opened != minute
            or opened % minute
            or source is None
            or epoch is None
            or epoch != instrument.epoch
            or epoch.family is not bar.family
            or not epoch.listed_at(opened)
            or not epoch.listed_at(closed - 1)
            or bar.epoch_id not in source.epoch_ids
            or not source.start_ns <= opened < closed <= source.end_ns
        ):
            raise RecordedBatchError(
                "archive witness is not its declared native epoch/source minute"
            )
        if opened in found:
            raise RecordedBatchError("archive witness repeats a sample minute")
        trades = tuple(groups.get(opened, {}).values())
        _match_bar(bar, trades)
        found[opened], used[source.name] = bar, source
    if len(found) != (end_ns - start_ns) // minute:
        raise RecordedBatchError(
            "archive witness is missing a sample minute; silence is not coverage"
        )
    result = replace(
        _covered(
            batch, selected, tuple(used[name] for name in sorted(used)), key, start_ns, end_ns
        ),
        coverage_manifest_hash=manifest.data_manifest_hash,
    )
    if instrument.listing.fetched_utc_ns > start_ns:
        return replace(
            result,
            rows=tuple(
                replace(row, labels=(*row.labels, LabLabel.FILTERS_CURRENT))
                if LabLabel.FILTERS_CURRENT not in row.labels
                else row
                for row in result.rows
            ),
        )
    return result


def _group_trades(
    rows: tuple[RecordedRow, ...], epoch_id: str
) -> dict[int, dict[str, RecordedTrade]]:
    groups: dict[int, dict[str, RecordedTrade]] = {}
    for row in rows:
        trade = row.trade
        if row.event is None or row.event.epoch_id != epoch_id:
            raise RecordedBatchError("archive and recording refer to different instrument epochs")
        if trade is None or trade.first_trade_id is None or trade.last_trade_id is None:
            raise RecordedBatchError(
                "archive reconciliation needs original native f/l execution identities"
            )
        group = groups.setdefault(trade.trade_ms // _MINUTE_MS * _MINUTE_MS * NS_PER_MS, {})
        previous = group.get(trade.trade_id)
        if previous is not None and previous != trade:
            raise RecordedBatchError("overlapping native execution ranges have contradictory facts")
        group[trade.trade_id] = trade
    return groups


def _match_bar(bar: BarClosed, trades: tuple[RecordedTrade, ...]) -> None:
    candle = bar.candle
    ordered = sorted(trades, key=lambda trade: _count(trade.native_seq))
    volume, quote, buy, buy_quote = Fraction(0), Fraction(0), Fraction(0), Fraction(0)
    count = 0
    previous_last: int | None = None
    for trade in ordered:
        first, last = _count(trade.first_trade_id), _count(trade.last_trade_id)
        if first > last or (previous_last is not None and first != previous_last + 1):
            raise RecordedBatchError(
                "recorded native execution ranges have a gap/overlap in the witness minute"
            )
        previous_last = last
        quantity, price = Fraction(trade.quantity), Fraction(trade.price)
        volume, quote = volume + quantity, quote + quantity * price
        if not trade.buyer_maker:
            buy, buy_quote = buy + quantity, buy_quote + quantity * price
        count += last - first + 1
    if (
        volume != Fraction(candle.volume)
        or quote != Fraction(candle.quote_volume)
        or buy != Fraction(candle.taker_buy_volume)
        or buy_quote != Fraction(candle.taker_buy_quote_volume)
        or count != candle.trades
    ):
        raise RecordedBatchError(
            "recorded trade totals/count differ from the verified archive minute"
        )
    if ordered and (
        ordered[0].price != candle.open
        or ordered[-1].price != candle.close
        or max(trade.price for trade in ordered) != candle.high
        or min(trade.price for trade in ordered) != candle.low
    ):
        raise RecordedBatchError("recorded OHLC differs from the verified archive minute")


@dataclass(frozen=True, slots=True)
class _Route:
    kind: BatchKind
    venue: ContractVenue
    start_ms: int
    end_ms: int
    chunk_hash: str | None
    symbol: str | None = None
    metric: str | None = None
    period: str | None = None


def _time(value: object) -> int:
    if type(value) is not int or not 0 <= value <= INT64_MAX // NS_PER_MS:
        raise RecordedBatchError("recorded timestamp is a bounded native millisecond integer")
    return value


def _text(value: object) -> str:
    if type(value) is not str or not value or len(value) > MAX_REF_CHARS:
        raise RecordedBatchError("recorded identity is bounded native text")
    return value


def _integer_text(value: str) -> int:
    if _INTEGER.fullmatch(value) is None or len(value) > _SEQUENCE_DIGITS:
        raise RecordedBatchError("native integer text has only bounded ASCII digits")
    return _time(int(value))


def _count(value: object) -> int:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise RecordedBatchError("native count is a bounded nonnegative integer")
    return value


def _decimal_text(value: object) -> Decimal:
    if type(value) is not str or value != value.strip():
        raise RecordedBatchError("native number retains exact decimal text")
    return to_decimal(value)


def _object(value: object) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise RecordedBatchError("recorded row is an object with native text keys")
    return value


def _bounds(period: str) -> tuple[int, int]:
    try:
        start = date.fromisoformat(period if len(period) == _DAY_CHARS else period + "-01")
    except ValueError as error:
        raise RecordedBatchError("recorded period is a canonical UTC day/month") from error
    if (
        start < _EPOCH
        or start.isoformat()[: len(period)] != period
        or len(period) not in (_MONTH_CHARS, _DAY_CHARS)
    ):
        raise RecordedBatchError("recorded period is a canonical UTC day/month")
    begin = (start - _EPOCH).days * _DAY_MS
    if len(period) == _DAY_CHARS:
        return begin, begin + _DAY_MS
    year = start.year + int(start.month == _MONTHS)
    end = date(year, start.month % _MONTHS + 1, 1)
    return begin, (end - _EPOCH).days * _DAY_MS


def _route(name: str) -> _Route:
    parts = name.split("/")
    if any(part in ("", ".", "..") for part in parts) or any(
        x in name for x in ("\\", ":", "\x00")
    ):
        raise RecordedBatchError("recorded source is a regular relative published artifact")
    if len(parts) == _STREAM_PARTS and parts[0] in {"trades", "gaps"} and parts[1] in _SEGMENTS:
        if parts[1] == "kraken":
            raise RecordedBatchError("Kraken producer writes executions CSV, not live JSONL")
        if not parts[3].endswith(".jsonl.gz"):
            raise RecordedBatchError("recorded stream has its exact JSONL gzip suffix")
        stem = parts[3].removesuffix(".jsonl.gz")
        if stem != "sealed" and _SHA.fullmatch(stem) is None:
            raise RecordedBatchError("recorded stream is sealed or addressed by plain SHA-256")
        start, end = _bounds(parts[2])
        if len(parts[2]) != _DAY_CHARS:
            raise RecordedBatchError("stream partition is one receive day")
        return _Route(
            BatchKind.TRADES if parts[0] == "trades" else BatchKind.GAPS,
            _SEGMENTS[parts[1]],
            start,
            end,
            None if stem == "sealed" else stem,
        )
    if len(parts) == _RATIO_PARTS and parts[0] == "ratios" and parts[1] in {"bybit", "okx"}:
        return _ratio_route(parts)
    if len(parts) == _STREAM_PARTS and parts[:2] == ["kraken", "trades"]:
        symbol, filename = parts[2:]
        prefix = symbol + "-trades-"
        if not filename.startswith(prefix) or not filename.endswith(".csv.gz"):
            raise RecordedBatchError("Kraken file binds its exact native symbol")
        start, end = _bounds(filename.removeprefix(prefix).removesuffix(".csv.gz"))
        return _Route(
            BatchKind.KRAKEN_EXECUTIONS, ContractVenue.KRAKEN_PF, start, end, None, symbol
        )
    raise RecordedBatchError("unknown recorded artifact format is not normalized")


def _members(data: bytes, policy: RecordedPolicy) -> tuple[bytes, tuple[MemberEvidence, ...]]:
    pending, plain = data, bytearray()
    evidence: list[MemberEvidence] = []
    try:
        while pending:
            if len(evidence) >= policy.max_members:
                raise RecordedBatchError("gzip member allocation bound exceeded")
            decoder = zlib.decompressobj(31)
            body = decoder.decompress(pending, policy.max_decoded_bytes - len(plain) + 1)
            if len(plain) + len(body) > policy.max_decoded_bytes:
                raise RecordedBatchError("decoded recording allocation bound exceeded")
            if not decoder.eof or decoder.unconsumed_tail:
                raise RecordedBatchError("truncated or allocation-exceeding gzip member")
            rest = decoder.unused_data
            packed = pending[: len(pending) - len(rest)]
            if not body or not body.endswith(b"\n"):
                raise RecordedBatchError("published gzip member contains complete nonempty lines")
            evidence.append(
                MemberEvidence(
                    hashlib.sha256(body).hexdigest(),
                    hashlib.sha256(packed).hexdigest(),
                    len(body),
                    len(packed),
                )
            )
            plain.extend(body)
            pending = rest
    except zlib.error as error:
        raise RecordedBatchError("gzip framing/CRC is invalid") from error
    if not evidence:
        raise RecordedBatchError("recording has no complete gzip member")
    return bytes(plain), tuple(evidence)


def _binding(
    bindings: tuple[RecordedInstrument, ...],
    source: ManifestFile,
    venue: ContractVenue,
    symbol: str,
    stamp: int,
) -> tuple[RecordedInstrument, ContractRecord, tuple[LabLabel, ...], tuple[str, ...]]:
    key = InstrumentKey(venue, symbol)
    matches = [
        item
        for item in bindings
        if item.epoch.key == key and item.epoch.listed_at(stamp * NS_PER_MS)
    ]
    if len(matches) != 1:
        raise RecordedBatchError(
            "recording requires one native instrument epoch at its source time"
        )
    item = matches[0]
    record = item.contract(key, stamp)
    if item.epoch.epoch_id not in source.epoch_ids:
        raise RecordedBatchError("recorded instrument epoch is absent from the supplied manifest")
    labels = [LabLabel.SAMPLE, LabLabel.ESTIMATE]
    issues: list[str] = []
    if item.listing.fetched_utc_ns > stamp * NS_PER_MS:
        labels.append(LabLabel.FILTERS_CURRENT)
    if record.quote_asset not in {"USDT", "USDC"} or record.margin_asset not in {"USDT", "USDC"}:
        issues.append("NATIVE_CURRENCY_OUTSIDE_USDT_USDC_SCOPE")
    return item, record, tuple(labels), tuple(issues)


@dataclass(frozen=True, slots=True)
class _ReadContext:
    source: ManifestFile
    route: _Route
    instruments: tuple[RecordedInstrument, ...]
    policy: RecordedPolicy
    decoder: TradeDecoder


def _trade_row(
    trade: RecordedTrade,
    context: _ReadContext,
    *,
    offset: int,
    index: int,
    raw: bytes,
    received_ms: int | None,
) -> tuple[RecordedRow, tuple[str, ...]]:
    source, route, bindings, policy = (
        context.source,
        context.route,
        context.instruments,
        context.policy,
    )
    stamp = _time(trade.trade_ms)
    native_event = None if trade.event_ms is None else _time(trade.event_ms)
    if type(trade.buyer_maker) is not bool:
        raise RecordedBatchError("trade maker side must be its native boolean projection")
    if trade.native_seq is not None and (
        type(trade.native_seq) is not int or not 0 <= trade.native_seq <= INT64_MAX
    ):
        raise RecordedBatchError("native sequence is a bounded nonnegative source counter")
    if (trade.first_trade_id is None) != (trade.last_trade_id is None):
        raise RecordedBatchError("native first/last trade identities occur together")
    if (
        trade.first_trade_id is not None
        and trade.last_trade_id is not None
        and _count(trade.first_trade_id) > _count(trade.last_trade_id)
    ):
        raise RecordedBatchError("native last trade identity precedes its first identity")
    if to_decimal(trade.price) <= 0 or to_decimal(trade.quantity) <= 0:
        raise RecordedBatchError("native trade price and quantity are positive finite exact values")
    item, _record, labels, issues = _binding(bindings, source, route.venue, trade.symbol, stamp)
    available = max(stamp, native_event or 0) * NS_PER_MS + policy.availability.see_ns
    identity = _text(trade.trade_id)
    sequence = (
        int(identity)
        if identity.isascii()
        and identity.isdecimal()
        and len(identity) <= _SEQUENCE_DIGITS
        and int(identity) <= INT64_MAX
        else offset + index
    )
    event = (
        None
        if "NATIVE_CURRENCY_OUTSIDE_USDT_USDC_SCOPE" in issues
        else AggTradePrint(
            key=item.epoch.key,
            family=item.epoch.family,
            epoch_id=item.epoch.epoch_id,
            source_ref=source.name,
            exchange_ns=stamp * NS_PER_MS,
            available_ns=available,
            seq=sequence,
            trade_id=identity,
            price=trade.price,
            quantity=trade.quantity,
            buyer_maker=trade.buyer_maker,
        )
    )
    received = None if received_ms is None else received_ms * NS_PER_MS
    return RecordedRow(
        offset,
        index,
        hashlib.sha256(raw).hexdigest(),
        received,
        received,
        None if native_event is None else native_event * NS_PER_MS,
        trade.native_seq,
        identity,
        raw,
        event,
        labels,
        trade,
    ), issues


def _gap(data: dict[str, object], received: int) -> RecordedGap:
    if not {"from_ms", "to_ms"} <= set(data) or set(data) - {
        "from_ms",
        "to_ms",
        "conn",
        "symbols",
        "symbols_sha256",
        "stopped_ms",
    }:
        raise RecordedBatchError("gap row differs from the written native schema")
    start = _time(data.get("from_ms"))
    end = None if data.get("to_ms") is None else _time(data["to_ms"])
    if end is not None and end < start:
        raise RecordedBatchError("gap endpoint precedes its native beginning")
    raw_symbols = data.get("symbols", [])
    if type(raw_symbols) is not list or any(
        type(x) is not str or not x or len(x) > MAX_REF_CHARS for x in raw_symbols
    ):
        raise RecordedBatchError("gap symbols are the recorded native symbol list")
    digest = data.get("symbols_sha256")
    if digest is not None and digest != hashlib.sha256(canonical_bytes(raw_symbols)).hexdigest():
        raise RecordedBatchError("gap symbols differ from their recorded source digest")
    connection = None if "conn" not in data else _text(data["conn"])
    stopped = None if "stopped_ms" not in data else _time(data["stopped_ms"]) * NS_PER_MS
    if stopped is not None and (end is not None or stopped < start * NS_PER_MS):
        raise RecordedBatchError("stopped_ms describes the native open gap only")
    return RecordedGap(
        start * NS_PER_MS,
        None if end is None else end * NS_PER_MS,
        received * NS_PER_MS,
        connection,
        tuple(raw_symbols),
        stopped,
    )


def _kraken_number(value: str, *, empty: bool = False) -> None:
    if empty and not value:
        return
    if _KRAKEN_NUMBER.fullmatch(value) is None:
        raise RecordedBatchError("Kraken numeric cells retain the writer's exact text grammar")
    to_decimal(value)


def _kraken_token(value: str) -> str:
    if _TOKEN.fullmatch(value) is None:
        raise RecordedBatchError("Kraken identity/order type is a bounded native plain token")
    return value


def _kraken_order(row: dict[str, str], side: str) -> None:
    values = tuple(row[f"{side}_{column}"] for column in _KRAKEN_ORDER_COLUMNS)
    if side == "old_taker" and not any(values):
        return
    _kraken_token(row[side + "_uid"])
    _kraken_token(row[side + "_order_type"])
    if row[side + "_direction"] not in {"Buy", "Sell"}:
        raise RecordedBatchError("Kraken order direction is its native Buy/Sell vocabulary")
    if row[side + "_reduce_only"] not in {"true", "false"}:
        raise RecordedBatchError("Kraken order reduce_only is the written native boolean")
    for field in ("quantity", "limit_price"):
        _kraken_number(row[f"{side}_{field}"])
    for field in ("timestamp_ms", "last_update_ms"):
        _integer_text(row[f"{side}_{field}"])


def _kraken_trade(row: dict[str, str], route: _Route) -> RecordedTrade:
    _kraken_token(row["event_uid"])
    if row["limit_filled"] not in {"true", "false"}:
        raise RecordedBatchError("Kraken limit_filled is the written native boolean")
    _kraken_number(row["taker_reduced_quantity"], empty=True)
    for side in ("maker", "taker", "old_taker"):
        _kraken_order(row, side)
    maker, taker = row["maker_direction"], row["taker_direction"]
    if {maker, taker} != {"Buy", "Sell"}:
        raise RecordedBatchError("Kraken maker and taker retain opposing native directions")
    for field in ("price", "quantity", "mark_price", "usd_value"):
        _kraken_number(row[field])
    return RecordedTrade(
        _text(route.symbol),
        _kraken_token(row["execution_uid"]),
        _integer_text(row.get("execution_timestamp_ms", row["timestamp_ms"])),
        _integer_text(row["timestamp_ms"]),
        to_decimal(row["price"]),
        to_decimal(row["quantity"]),
        maker == "Buy",
    )


def _kraken_rows(body: bytes, route: _Route) -> tuple[tuple[int, bytes, RecordedTrade], ...]:
    try:
        lines = body.decode("ascii").splitlines(keepends=True)
    except UnicodeDecodeError as error:
        raise RecordedBatchError("Kraken CSV uses the writer's ASCII one-line schema") from error
    if any(not line.endswith("\n") or "\r" in line for line in lines):
        raise RecordedBatchError("Kraken CSV contains complete LF-terminated native lines")
    header = tuple(lines[0][:-1].split(","))
    if header not in (KRAKEN_HEADER_V1, KRAKEN_HEADER):
        raise RecordedBatchError("Kraken CSV header is not either actually written version")
    offset = len(lines[0].encode("utf-8"))
    output: list[tuple[int, bytes, RecordedTrade]] = []
    previous = route.start_ms
    identities: set[str] = set()
    for line in lines[1:]:
        values = line[:-1].split(",")
        if len(values) != len(header):
            raise RecordedBatchError("Kraken CSV row differs from its written schema")
        row = dict(zip(header, values, strict=True))
        stamp = _integer_text(row["timestamp_ms"])
        if not previous <= stamp < route.end_ms:
            raise RecordedBatchError("Kraken element timestamps are ordered within their unit")
        if stamp != previous:
            identities.clear()
        identity = _kraken_token(row["execution_uid"])
        if identity in identities:
            raise RecordedBatchError("Kraken execution identity occurs once per native timestamp")
        identities.add(identity)
        trade = _kraken_trade(row, route)
        output.append((offset, line.encode("utf-8"), trade))
        offset += len(line.encode("utf-8"))
        previous = stamp
    return tuple(output)


def decode_recorded_batch(
    source: ManifestFile,
    packed: bytes,
    *,
    closed_before_ns: int,
    instruments: tuple[RecordedInstrument, ...],
    policy: RecordedPolicy,
    decode_trades: TradeDecoder,
) -> RecordedBatch:
    """Validate one actual artifact; availability remains an explicit labelled model.

    P3 decoder composition must retain native sides/units/times and refuse unknown frames.
    Account ratios stay auxiliary DATA until their real replay representation is delivered.
    """
    source = ManifestFile.model_validate(source)
    route = _route(source.name)
    if (
        type(closed_before_ns) is not int
        or not route.end_ms * NS_PER_MS <= closed_before_ns <= INT64_MAX
    ):
        raise RecordedBatchError("only an explicitly closed recorded period is imported")
    if (source.start_ns, source.end_ns) != (route.start_ms * NS_PER_MS, route.end_ms * NS_PER_MS):
        raise RecordedBatchError("recorded manifest interval is its actual published partition")
    if (
        type(packed) is not bytes
        or len(packed) != source.size_bytes
        or len(packed) > policy.max_compressed_bytes
    ):
        raise RecordedBatchError(
            "recorded compressed bytes differ from their manifest/allocation size"
        )
    if hashlib.sha256(packed).hexdigest() != source.sha256:
        raise RecordedBatchError("recorded compressed checksum differs from its manifest")
    body, members = _members(packed, policy)
    if route.chunk_hash is not None and (
        len(members) != 1 or members[0].plain_sha256 != route.chunk_hash
    ):
        raise RecordedBatchError(
            "content-addressed recording differs from its plain member checksum"
        )
    if body.startswith(b"\xef\xbb\xbf"):
        raise RecordedBatchError("recorded UTF-8 has no BOM")
    lines = body.splitlines(keepends=True)
    if len(lines) > policy.max_rows + int(route.kind is BatchKind.KRAKEN_EXECUTIONS) or any(
        len(line) > policy.max_line_bytes for line in lines
    ):
        raise RecordedBatchError("recorded line/count allocation bound exceeded")
    context = _ReadContext(source, route, instruments, policy, decode_trades)
    rows: list[RecordedRow] = []
    gaps: list[RecordedGap] = []
    issues = {"COVERAGE_NOT_PROVEN"}
    if route.kind is BatchKind.KRAKEN_EXECUTIONS:
        rows, missing = _kraken_recording(body, context)
        issues.update(missing)
    else:
        offset = 0
        for raw in lines:
            added, absent, json_issues = _json_rows(raw, offset, context)
            rows.extend(added)
            gaps.extend(absent)
            issues.update(json_issues)
            if len(rows) + len(gaps) > policy.max_rows:
                raise RecordedBatchError("normalized recording row allocation bound exceeded")
            offset += len(raw)
    batch = RecordedBatch(
        source,
        route.kind,
        route.venue,
        tuple(rows),
        tuple(gaps),
        members,
        tuple(sorted(issues)),
        DataState.GAP if gaps else DataState.UNKNOWN,
    )
    batch.replay_events()
    return batch


def _kraken_recording(body: bytes, context: _ReadContext) -> tuple[list[RecordedRow], set[str]]:
    rows: list[RecordedRow] = []
    issues: set[str] = set()
    for offset, raw, trade in _kraken_rows(body, context.route):
        result, missing = _trade_row(
            trade, context, offset=offset, index=0, raw=raw, received_ms=None
        )
        rows.append(result)
        issues.update(missing)
    if not rows:
        issues.update(_empty_kraken_binding(context))
    return rows, issues


def _empty_kraken_binding(context: _ReadContext) -> tuple[str, ...]:
    route = context.route
    matches = tuple(
        item
        for item in context.instruments
        if item.epoch.key == InstrumentKey(route.venue, _text(route.symbol))
        and item.epoch.listed_from_ns < route.end_ms * NS_PER_MS
        and (
            item.epoch.listed_to_ns is None or item.epoch.listed_to_ns > route.start_ms * NS_PER_MS
        )
    )
    if len(matches) != 1:
        raise RecordedBatchError("empty native unit needs its actual intersecting instrument epoch")
    stamp = (
        max(matches[0].epoch.listed_from_ns, route.start_ms * NS_PER_MS) + NS_PER_MS - 1
    ) // NS_PER_MS
    _, _, _, issues = _binding(
        context.instruments, context.source, route.venue, _text(route.symbol), stamp
    )
    return issues


def _observed_taker(
    row: dict[str, object],
    route: _Route,
    source: ManifestFile,
    instruments: tuple[RecordedInstrument, ...],
    policy: RecordedPolicy,
) -> tuple[ReplayEvent | None, tuple[tuple[LabLabel, ...], tuple[str, ...]]]:
    if set(row) != _TAKER_FIELDS:
        raise RecordedBatchError("observed taker row has the writer's complete flat schema")
    stamp = _time(row["ts"])
    if (
        not route.start_ms <= stamp < route.end_ms
        or stamp % _BUCKET_MS
        or row["symbol"] != route.symbol
    ):
        raise RecordedBatchError("observed taker bucket binds its native symbol and partition")
    if row.get("coverage") != "observed_live_stream":
        raise RecordedBatchError("observed taker coverage is not the writer's actual sample label")
    item, _record, labels, issues = _binding(
        instruments, source, route.venue, _text(route.symbol), stamp
    )

    numbers = {
        field: _decimal_text(row[field])
        for field in ("buy_base", "sell_base", "buy_quote", "sell_quote")
    }
    if any(value < 0 for value in numbers.values()) or not any(numbers.values()):
        raise RecordedBatchError("observed taker quantities are nonnegative with actual trades")
    for side in ("buy", "sell"):
        if (numbers[side + "_base"] == 0) != (numbers[side + "_quote"] == 0):
            raise RecordedBatchError("observed taker base/quote totals have the same empty sides")
    count = _count(row["observed_trades"])
    first, last = _time(row["first_trade_ms"]), _time(row["last_trade_ms"])
    if (
        not count
        or not stamp <= first <= last < stamp + _BUCKET_MS
        or (count == 1 and first != last)
    ):
        raise RecordedBatchError("observed taker count and native trade endpoints bind its bucket")
    ratio = row["buy_sell_base_ratio"]
    sell = numbers["sell_base"]
    if (sell == 0 and ratio is not None) or (
        sell != 0 and _decimal_text(ratio) != _RATIO_CONTEXT.divide(numbers["buy_base"], sell)
    ):
        raise RecordedBatchError("observed taker ratio differs from its recorded base totals")

    event = (
        None
        if issues and "NATIVE_CURRENCY_OUTSIDE_USDT_USDC_SCOPE" in issues
        else FuturesStat(
            key=item.epoch.key,
            family=item.epoch.family,
            epoch_id=item.epoch.epoch_id,
            source_ref=source.name,
            exchange_ns=stamp * NS_PER_MS,
            available_ns=policy.availability.statistics(stamp * NS_PER_MS),
            seq=stamp,
            statistic=FuturesStatKind.TAKER,
            taker_buy_qty=numbers["buy_base"],
            taker_sell_qty=numbers["sell_base"],
        )
    )
    return event, (labels, issues)


def _ratio(value: object, stamp: int, route: _Route) -> None:
    if route.venue is ContractVenue.BYBIT_LINEAR:
        row = _object(value)
        if (
            row.get("symbol") != route.symbol
            or type(row.get("timestamp")) is not str
            or row["timestamp"] != str(stamp)
        ):
            raise RecordedBatchError("Bybit account ratio identity differs from its actual file")
        fields = (row.get("buyRatio"), row.get("sellRatio"))
    else:
        if type(value) is not list or len(value) != (3 if route.metric == "taker" else 2):
            raise RecordedBatchError("OKX ratio row differs from its actual native field count")
        if type(value[0]) is not str or value[0] != str(stamp):
            raise RecordedBatchError("OKX ratio timestamp differs from its wrapper")
        fields = tuple(value[1:])
    for field in fields:
        if _decimal_text(field) < 0:
            raise RecordedBatchError("native ratio values retain nonnegative exact decimal text")


def _ratio_route(parts: list[str]) -> _Route:
    venue, metric, symbol, period, day, filename = parts[1:]
    if (
        metric not in {"long_short", "taker", "taker_observed"}
        or (venue == "bybit" and metric == "taker")
        or (venue == "okx" and metric == "taker_observed")
    ):
        raise RecordedBatchError("ratio path is not a written public recorder kind")
    periods = (
        {"5min", "15min", "30min", "1h", "4h", "1d"} if venue == "bybit" else {"5m", "1H", "1D"}
    )
    if period not in periods or (metric == "taker_observed" and period != "5min"):
        raise RecordedBatchError("ratio path has an unsupported recorded period")
    stem = filename.removesuffix(".jsonl.gz")
    if filename != stem + ".jsonl.gz" or _SHA.fullmatch(stem) is None or len(day) != _DAY_CHARS:
        raise RecordedBatchError("ratio artifact has its exact day and content-addressed name")
    start, end = _bounds(day)
    return _Route(
        BatchKind.OBSERVED_TAKER if metric == "taker_observed" else BatchKind.RATIO,
        _SEGMENTS[venue],
        start,
        end,
        stem,
        _text(symbol),
        metric,
        period,
    )


def _json_rows(
    raw: bytes,
    offset: int,
    context: _ReadContext,
) -> tuple[list[RecordedRow], list[RecordedGap], set[str]]:
    value = _object(loads_strict(raw))
    route, source = context.route, context.source
    if route.kind is BatchKind.OBSERVED_TAKER:
        event, extra = _observed_taker(value, route, source, context.instruments, context.policy)
        row = RecordedRow(
            offset,
            0,
            hashlib.sha256(raw).hexdigest(),
            None,
            None,
            _time(value.get("ts")) * NS_PER_MS,
            None,
            None,
            raw,
            event,
            extra[0],
        )
        return [row], [], set(extra[1])
    if set(value) != {"ts", "data"}:
        raise RecordedBatchError("recorded JSONL wrapper is exactly {ts,data}")
    stamp = _time(value["ts"])
    if not route.start_ms <= stamp < route.end_ms:
        raise RecordedBatchError("recorded source timestamp is outside its actual partition")
    if route.kind is BatchKind.GAPS:
        return [], [_gap(_object(value["data"]), stamp)], set()
    if route.kind is BatchKind.RATIO:
        _ratio(value["data"], stamp, route)
        labels: tuple[LabLabel, ...] = (LabLabel.ESTIMATE,)
        ratio_issues = {"ACCOUNT_RATIO_REPLAY_TYPE_MISSING"}
        if route.venue is ContractVenue.BYBIT_LINEAR:
            _, _, labels, missing = _binding(
                context.instruments, source, route.venue, _text(route.symbol), stamp
            )
            ratio_issues.update(missing)
        else:
            ratio_issues.add("AGGREGATE_RATIO_PRODUCT_SCOPE_UNPROVEN")
        row = RecordedRow(
            offset,
            0,
            hashlib.sha256(raw).hexdigest(),
            None,
            None,
            stamp * NS_PER_MS,
            None,
            None,
            canonical_bytes(value["data"]),
            None,
            labels,
        )
        return [row], [], ratio_issues
    trades = context.decoder(route.venue, _object(value["data"]))
    if not trades:
        raise RecordedBatchError("recorded trade frame must not disappear as unknown/empty")
    rows: list[RecordedRow] = []
    issues: set[str] = set()
    for index, trade in enumerate(trades):
        result, missing = _trade_row(
            trade, context, offset=offset, index=index, raw=raw, received_ms=stamp
        )
        rows.append(result)
        issues.update(missing)
    return rows, [], issues


def encode_recorded_batch(
    batch: RecordedBatch,
    *,
    max_bytes: int,
    max_association_bytes: int,
    max_line_bytes: int,
    max_events: int,
    checkpoint: Callable[[], None],
) -> EncodedEventArchive:
    """Publish the original decoded coverage facts beside their normalized events."""
    require_bound(max_association_bytes)
    checkpoint()
    archive = encode_event_archive(
        batch.source,
        batch.replay_events(),
        max_bytes=max_bytes,
        max_line_bytes=max_line_bytes,
        max_events=max_events,
        checkpoint=checkpoint,
    )
    association = EventArchiveAssociation(
        source=batch.source,
        normalized=archive.normalized,
        row_count=archive.row_count,
        gaps=batch.gaps,
        issues=batch.issues,
        quality=batch.quality,
        coverage_sources=batch.coverage_sources,
        covered_intervals=batch.covered_intervals,
        coverage_manifest_hash=batch.coverage_manifest_hash,
    )
    checkpoint()
    if len(association.canonical_bytes()) > max_association_bytes:
        raise ValueError("event association exceeded its admitted metadata allocation")
    checkpoint()
    return replace(archive, association=association)
