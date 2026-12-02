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

Decoded data is not complete-coverage evidence. Recorded host clock alignment,
persisted gap/progress reconciliation, historical instrument snapshots and a replay
representation for account ratios remain separate actual producers. Availability
below is the explicit model policy, labelled ESTIMATE; receive/first-seen facts are
retained separately and never mixed into exchange time. UNKNOWN/GAP output cannot
be admitted as clean Lab/learning input through eligible_events().
"""

import csv
import hashlib
import re
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractRecord, ContractVenue
from trader_domain.data_manifest import InstrumentEpoch, ManifestFile
from trader_domain.exchange_models import to_decimal
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS, LabLabel
from trader_domain.market_models import Listing
from trader_domain.market_quality import DataState
from trader_domain.replay_events import (
    AggTradePrint,
    AvailabilityPolicy,
    FuturesStat,
    FuturesStatKind,
    ReplayEvent,
    event_order_key,
)
from trader_domain.venues import InstrumentKey

_DAY_MS: Final = 86_400_000
_DAY_CHARS: Final = 10
_MONTH_CHARS: Final = 7
_MONTHS: Final = 12
_STREAM_PARTS: Final = 4
_RATIO_PARTS: Final = 7
_SEQUENCE_DIGITS: Final = len(str(INT64_MAX))
_EPOCH: Final = date(1970, 1, 1)
_SHA: Final = re.compile(r"[0-9a-f]{64}\Z")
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


@dataclass(frozen=True, slots=True)
class RecordedGap:
    """Recorder-host UTC interval, without an invented exchange-clock conversion."""

    from_ns: int
    to_ns: int | None
    received_ns: int
    connection: str | None
    symbols: tuple[str, ...]
    stopped_ns: int | None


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
        return tuple(sorted(found.values(), key=event_order_key))

    def eligible_events(self) -> tuple[ReplayEvent, ...]:
        """Unknown or incomplete recordings never silently become clean learning input."""
        if self.quality is not DataState.FRESH or self.issues:
            raise RecordedBatchError(
                "recorded coverage/availability is not clean eligible evidence"
            )
        return self.replay_events()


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
        issues.append("POINT_IN_TIME_LISTING_MISSING")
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
    start = _time(data.get("from_ms"))
    end = None if data.get("to_ms") is None else _time(data["to_ms"])
    if end is not None and end < start:
        raise RecordedBatchError("gap endpoint precedes its native beginning")
    raw_symbols = data.get("symbols", [])
    if type(raw_symbols) is not list or any(type(x) is not str or not x for x in raw_symbols):
        raise RecordedBatchError("gap symbols are the recorded native symbol list")
    digest = data.get("symbols_sha256")
    if digest is not None and digest != hashlib.sha256(canonical_bytes(raw_symbols)).hexdigest():
        raise RecordedBatchError("gap symbols differ from their recorded source digest")
    connection = None if "conn" not in data else _text(data["conn"])
    stopped = None if "stopped_ms" not in data else _time(data["stopped_ms"]) * NS_PER_MS
    return RecordedGap(
        start * NS_PER_MS,
        None if end is None else end * NS_PER_MS,
        received * NS_PER_MS,
        connection,
        tuple(raw_symbols),
        stopped,
    )


def _kraken_rows(body: bytes, route: _Route) -> tuple[tuple[int, bytes, RecordedTrade], ...]:
    try:
        lines = body.decode("utf-8").splitlines(keepends=True)
        parsed = list(csv.reader(lines, strict=True))
    except (UnicodeDecodeError, csv.Error) as error:
        raise RecordedBatchError(
            "Kraken CSV must be valid UTF-8 and its exact one-line schema"
        ) from error
    header = tuple(parsed[0])
    if header not in (KRAKEN_HEADER_V1, KRAKEN_HEADER):
        raise RecordedBatchError("Kraken CSV header is not either actually written version")
    offset = len(lines[0].encode("utf-8"))
    output: list[tuple[int, bytes, RecordedTrade]] = []
    previous = route.start_ms
    for line, values in zip(lines[1:], parsed[1:], strict=True):
        if len(values) != len(header) or any("\n" in x or "\r" in x for x in values):
            raise RecordedBatchError("Kraken CSV row differs from its written schema")
        row = dict(zip(header, values, strict=True))
        try:
            stamp = _time(int(row["timestamp_ms"]))
            executed = _time(int(row.get("execution_timestamp_ms", row["timestamp_ms"])))
        except ValueError as error:
            raise RecordedBatchError(
                "Kraken native timestamps must be integer milliseconds"
            ) from error
        if not previous <= stamp < route.end_ms:
            raise RecordedBatchError("Kraken element timestamps are ordered within their unit")
        maker, taker = row["maker_direction"], row["taker_direction"]
        if {maker, taker} != {"Buy", "Sell"}:
            raise RecordedBatchError("Kraken maker and taker retain opposing native directions")
        for field in ("price", "quantity", "mark_price", "usd_value"):
            to_decimal(row[field])
        trade = RecordedTrade(
            _text(route.symbol),
            _text(row["execution_uid"]),
            executed,
            stamp,
            to_decimal(row["price"]),
            to_decimal(row["quantity"]),
            maker == "Buy",
        )
        output.append((offset, line.encode("utf-8"), trade))
        offset += len(line.encode("utf-8"))
        previous = stamp
    if not output:
        raise RecordedBatchError("Kraken recording contains no executions")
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
    if type(closed_before_ns) is not int or closed_before_ns < route.end_ms * NS_PER_MS:
        raise RecordedBatchError("only an explicitly closed recorded period is imported")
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
    issues = {"COVERAGE_NOT_PROVEN", "AVAILABILITY_IS_MODELLED"}
    if route.kind is BatchKind.KRAKEN_EXECUTIONS:
        issues.add("RECEIVE_FIRST_SEEN_NOT_RECORDED")
        for offset, raw, trade in _kraken_rows(body, route):
            result, missing = _trade_row(
                trade, context, offset=offset, index=0, raw=raw, received_ms=None
            )
            rows.append(result)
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


def _observed_taker(
    row: dict[str, object],
    route: _Route,
    source: ManifestFile,
    instruments: tuple[RecordedInstrument, ...],
    policy: RecordedPolicy,
) -> tuple[ReplayEvent | None, tuple[tuple[LabLabel, ...], tuple[str, ...]]]:
    stamp = _time(row.get("ts"))
    if not route.start_ms <= stamp < route.end_ms or row.get("symbol") != route.symbol:
        raise RecordedBatchError("observed taker bucket binds its native symbol and partition")
    if row.get("coverage") != "observed_live_stream":
        raise RecordedBatchError("observed taker coverage is not the writer's actual sample label")
    item, _record, labels, issues = _binding(
        instruments, source, route.venue, _text(route.symbol), stamp
    )

    def number(name: str) -> Decimal:
        value = row.get(name)
        if type(value) is not str:
            raise RecordedBatchError("observed taker volumes retain exact decimal text")
        return to_decimal(value)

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
            taker_buy_qty=number("buy_base"),
            taker_sell_qty=number("sell_base"),
        )
    )
    return event, (labels, issues)


def _ratio(value: object, stamp: int, route: _Route) -> None:
    if route.venue is ContractVenue.BYBIT_LINEAR:
        row = _object(value)
        if row.get("symbol") != route.symbol or str(row.get("timestamp")) != str(stamp):
            raise RecordedBatchError("Bybit account ratio identity differs from its actual file")
        fields = (row.get("buyRatio"), row.get("sellRatio"))
    else:
        if type(value) is not list or len(value) != (3 if route.metric == "taker" else 2):
            raise RecordedBatchError("OKX ratio row differs from its actual native field count")
        if str(value[0]) != str(stamp):
            raise RecordedBatchError("OKX ratio timestamp differs from its wrapper")
        fields = tuple(value[1:])
    for field in fields:
        if type(field) is not str or to_decimal(field) < 0:
            raise RecordedBatchError("native ratio values retain nonnegative exact decimal text")


def _ratio_route(parts: list[str]) -> _Route:
    venue, metric, symbol, period, day, filename = parts[1:]
    if (
        metric not in {"long_short", "taker", "taker_observed"}
        or (venue == "bybit" and metric == "taker")
        or (venue == "okx" and metric == "taker_observed")
    ):
        raise RecordedBatchError("ratio path is not a written public recorder kind")
    if period not in {"5m", "5min", "15min", "30min", "1h", "1H", "4h", "1d", "1D"}:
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
        return [row], [], {*extra[1], "RECEIVE_FIRST_SEEN_NOT_RECORDED"}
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
        ratio_issues = {"RECEIVE_FIRST_SEEN_NOT_RECORDED", "ACCOUNT_RATIO_REPLAY_TYPE_MISSING"}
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
    issues = {"RECORDED_CLOCK_ALIGNMENT_MISSING"}
    for index, trade in enumerate(trades):
        result, missing = _trade_row(
            trade, context, offset=offset, index=index, raw=raw, received_ms=stamp
        )
        rows.append(result)
        issues.update(missing)
    return rows, [], issues
