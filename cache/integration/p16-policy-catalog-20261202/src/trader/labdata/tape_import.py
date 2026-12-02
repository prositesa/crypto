"""BT3 closed-day import of the temporary recorder's public JSONL format.

Source: canonical .cache/recorder/tape_recorder.py (rt/m day files, from/to gaps,
futures_data metric/symbol files), p12 PLAN BT3/C11. Current primary Binance
market-stream docs describe top-level st=1 UM, st=2 CM after migration; retained
nested o.st is accepted only when consistent. The folder never determines family.
Coin-margined contracts are out (COIN-M-REMOVED-20261127): only USD-M epochs are
accepted and an st=2 row is skipped, never a format error, so an older liquidations/cm
file (which also carries merged USD-M st=1 events) still yields its USD-M rows.
InstrumentEpoch supplies contract family and lifetime; missing/ambiguous facts fail and
only CRYPTO_PERPETUAL rows are replayed. That record has no quote/margin currency fact:
this family check does not qualify USDT/USDC margin or the other venues' recorder formats.
Their actual metadata producers and normalization remain required; no symbol suffix is proof.

Only explicit source snapshots are opened, read-only through Linux nofollow directory
FDs. Checkpoint offsets count decompressed bytes and bind complete-line prefixes.
Prior prefixes are reread to reconstruct dedupe and the full silence timeline; they
are not emitted twice. Nothing writes a checkpoint or modifies the tape here.
Liquidations are SAMPLE lower bounds, not complete market observations. Metrics have
no recorded receive/first-seen timestamp; C11's fixed 900s lag is a replay assumption.
No network, SQL, credentials, host clock, process, order or runtime authority.
"""

import hashlib
import io
import os
import stat
import sys
import zlib
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from itertools import pairwise
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self, cast

from pydantic import Field, StrictInt, model_validator

from trader_domain.canonical_json import canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractFamily, ContractVenue, decimal_text
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.exchange_models import Side, to_decimal
from trader_domain.lab_vocab import INT64_MAX, LabLabel, LabModel, Nanoseconds, Ref
from trader_domain.replay_events import (
    STATISTICS_LAG_NS,
    AvailabilityPolicy,
    FuturesStat,
    FuturesStatKind,
    LiquidationPrint,
    event_order_key,
)
from trader_domain.risk_records import Sha256Hex
from trader_domain.venues import InstrumentKey, MarginModel, margin_model_of

MAX_FILES = 256
MAX_SOURCE_BYTES = 128 * 1024 * 1024
MAX_DECODED_BYTES = 128 * 1024 * 1024
MAX_LINE_BYTES = 64 * 1024
MAX_ROWS = 200_000
READ_CHUNK = 64 * 1024
DAY_NS = 86_400 * NS_PER_S
EPOCH_DAY = date(1970, 1, 1)
SILENCE_NS = 600 * NS_PER_S
PATH_COMPONENTS = 3
NEWLINE_BYTE = 10
COIN_M_SYMBOL_TYPE = 2
"""Documented forceOrder ``st`` of a coin-margined row; such rows are skipped."""


class TapeFormatError(ValueError):
    """Unknown, corrupt or conflicting source facts; no partial import is published."""


class TapeKind(StrEnum):
    LIQUIDATION = "LIQUIDATION"
    GAP = "GAP"
    OI = "OI"
    TAKER = "TAKER"
    BASIS = "BASIS"


class TapeFile(LabModel):
    name: Ref
    kind: TapeKind
    sha256: Sha256Hex
    size_bytes: Annotated[StrictInt, Field(ge=0, le=MAX_SOURCE_BYTES)]

    @model_validator(mode="after")
    def _layout(self) -> Self:
        parts = self.name.split("/")
        if (
            len(parts) != PATH_COMPONENTS
            or any(x in ("", ".", "..") for x in parts)
            or any(x in self.name for x in ("\\", ":", "\x00"))
            or PurePosixPath(self.name).is_absolute()
        ):
            raise ValueError("tape source is a regular relative three-component recorder name")
        base, category, filename = parts
        if base == "liquidations" and category in ("um", "cm", "um-gaps", "cm-gaps"):
            suffix = ".jsonl.gz" if filename.endswith(".jsonl.gz") else ".jsonl"
            if not filename.endswith(suffix):
                raise ValueError("day source has the exact recorder JSONL suffix")
            _day_bounds(filename.removesuffix(suffix))
            expected = TapeKind.GAP if category.endswith("-gaps") else TapeKind.LIQUIDATION
        elif base == "futures_data" and category in ("open_interest", "taker_ratio", "basis"):
            if not filename.endswith(".jsonl"):
                raise ValueError("temporary metric files use the recorder JSONL suffix")
            _symbol(filename.removesuffix(".jsonl"))
            expected = {
                "open_interest": TapeKind.OI,
                "taker_ratio": TapeKind.TAKER,
                "basis": TapeKind.BASIS,
            }[category]
        else:
            raise ValueError("unknown recorder source layout")
        if self.kind is not expected:
            raise ValueError("source kind matches its recorder format, never a family hint")
        return self


class FileCheckpoint(LabModel):
    name: Ref
    decompressed_offset: Annotated[StrictInt, Field(ge=0, le=MAX_DECODED_BYTES)]
    prefix_sha256: Sha256Hex
    snapshot_sha256: Sha256Hex


class TapeRow(LabModel):
    source_file: Ref
    byte_offset: Nanoseconds
    received_ns: Nanoseconds | None
    event_time_ns: Nanoseconds
    raw_sha256: Sha256Hex
    dedupe_id: Sha256Hex
    labels: tuple[LabLabel, ...]
    event: Annotated[LiquidationPrint | FuturesStat, Field(discriminator="kind")]


class TapeGap(LabModel):
    kind: Literal["NO_DATA", "SUSPECTED_SILENCE"]
    channel: Literal["um", "cm"]
    start_ns: Nanoseconds
    end_ns: Nanoseconds
    source_ref: Ref

    @model_validator(mode="after")
    def _interval(self) -> Self:
        if self.start_ns >= self.end_ns:
            raise ValueError("gap interval is positive and half open")
        return self


class TapeBatch(LabModel):
    day: Ref
    availability: AvailabilityPolicy
    clock_offset_ns: Annotated[StrictInt, Field(ge=-INT64_MAX, le=INT64_MAX)]
    rows: tuple[TapeRow, ...]
    gaps: tuple[TapeGap, ...]
    checkpoints: tuple[FileCheckpoint, ...]

    @model_validator(mode="after")
    def _availability_and_sample(self) -> Self:
        start, end = _day_bounds(self.day)
        if self.availability.statistics_lag_ns != STATISTICS_LAG_NS:
            raise ValueError("C11 statistics lag is exactly 900 seconds")
        for row in self.rows:
            if not start <= row.event_time_ns < end:
                raise ValueError("batch rows belong to the selected closed event day")
            if isinstance(row.event, LiquidationPrint):
                if row.received_ns is None or row.labels != (LabLabel.SAMPLE,):
                    raise ValueError("liquidations keep receive time and their SAMPLE label")
                expected = self.availability.liquidation(
                    exchange_ns=row.event_time_ns,
                    received_ns=row.received_ns,
                    clock_offset_ns=self.clock_offset_ns,
                )
            else:
                if row.received_ns is not None or row.labels:
                    raise ValueError("temporary metrics have no recorded receive/first-seen time")
                expected = self.availability.statistics(row.event_time_ns)
            if row.event.available_ns != expected:
                raise ValueError("tape availability cannot be moved one period earlier")
        return self


def _day_bounds(text: str) -> tuple[int, int]:
    if type(text) is not str:
        raise TypeError("day is an explicit ISO date")
    parsed = date.fromisoformat(text)
    if parsed.isoformat() != text or parsed < EPOCH_DAY:
        raise ValueError("day is a canonical ISO date on or after the epoch")
    start = (parsed - EPOCH_DAY).days * DAY_NS
    if start + DAY_NS > INT64_MAX:
        raise ValueError("day exceeds the existing nanosecond range")
    return start, start + DAY_NS


def _integer(value: object) -> int:
    if type(value) is not int or not 0 <= value <= INT64_MAX // NS_PER_MS:
        raise TapeFormatError("source millisecond timestamps are bounded native integers")
    return value


def _object(value: object) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise TapeFormatError("source row is a JSON object with string keys")
    return cast("dict[str, object]", value)


def _symbol(value: object) -> str:
    # InstrumentKey is the existing symbol/segment validator; no new symbol grammar.
    if type(value) is not str:
        raise TapeFormatError("source symbol is native text")
    return InstrumentKey(ContractVenue.USD_M, value).symbol


def _amount(value: object) -> Decimal:
    if type(value) is not str:
        raise TapeFormatError("native exchange numeric fields are exact decimal text")
    return to_decimal(value)


def _snapshot(root: Path, source: TapeFile) -> bytes:
    if sys.platform != "linux":
        raise OSError("production tape import requires Linux nofollow directory descriptors")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    with ExitStack() as stack:
        parent = os.open(root, flags)
        stack.callback(os.close, parent)
        parts = source.name.split("/")
        for part in parts[:-1]:
            parent = os.open(part, flags, dir_fd=parent)
            stack.callback(os.close, parent)
        fd = os.open(
            parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent
        )
        stack.callback(os.close, fd)
        before = os.fstat(fd)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_size != source.size_bytes
        ):
            raise TapeFormatError(
                "source descriptor is a single-linked regular file of the declared size"
            )
        parts_read = []
        total = 0
        digest = hashlib.sha256()
        while chunk := os.read(fd, min(READ_CHUNK, source.size_bytes - total + 1)):
            total += len(chunk)
            if total > source.size_bytes:
                raise TapeFormatError("source grew beyond its declared snapshot")
            digest.update(chunk)
            parts_read.append(chunk)
        after = os.fstat(fd)
        if (
            (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            or total != source.size_bytes
            or digest.hexdigest() != source.sha256
        ):
            raise TapeFormatError("source snapshot changed or its actual bytes do not match")
        return b"".join(parts_read)


def _decoded(raw: bytes, source: TapeFile) -> bytes:
    if not source.name.endswith(".gz"):
        return raw
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    pieces = []
    total = 0
    tail = raw
    while tail or not decoder.eof:
        value = decoder.decompress(tail, MAX_DECODED_BYTES - total + 1)
        total += len(value)
        if total > MAX_DECODED_BYTES:
            raise TapeFormatError("actual gzip inflation exceeds the decoded allocation bound")
        pieces.append(value)
        tail = decoder.unconsumed_tail
        if decoder.eof:
            if decoder.unused_data or tail:
                raise TapeFormatError("gzip contains hidden trailing data or another member")
            break
        if not tail and not value:
            raise TapeFormatError("gzip source is truncated before decoder EOF")
    if not decoder.eof:
        raise TapeFormatError("gzip decoder did not reach its checksum trailer")
    return b"".join(pieces)


@dataclass(frozen=True, slots=True)
class _Candidate:
    row: TapeRow
    financial_hash: str
    processed: bool


def _epoch(epochs: tuple[InstrumentEpoch, ...], symbol: str, at_ns: int) -> InstrumentEpoch:
    # The importer accepts USD-M epochs only, so the symbol and lifetime select the epoch.
    matches = [x for x in epochs if x.key.symbol == symbol and x.listed_at(at_ns)]
    if len(matches) != 1 or matches[0].family is not ContractFamily.CRYPTO_PERPETUAL:
        raise TapeFormatError(
            "native symbol/type/lifetime needs one known crypto perpetual exchangeInfo epoch"
        )
    return matches[0]


def _coin_margined(message: dict[str, object], order: dict[str, object]) -> bool:
    """True for a documented st=2 (COIN-M) row, which is skipped; st=1 or absent is USD-M."""
    for container in (message, order):
        if "st" in container and (
            type(container["st"]) is not int or container["st"] not in (1, 2)
        ):
            raise TapeFormatError("present symbol type is native integer 1 UM or 2 CM, never null")
    outer, inner = message.get("st"), order.get("st")
    if (
        outer is not None
        and inner is not None
        and (type(outer) is not type(inner) or outer != inner)
    ):
        raise TapeFormatError("top-level and retained nested symbol types disagree")
    value = outer if outer is not None else inner
    if value is None:
        return False
    if type(value) is not int or value not in (1, 2):
        raise TapeFormatError("documented symbol type is native integer 1 UM or 2 CM")
    return value == COIN_M_SYMBOL_TYPE


def _messages(value: object) -> tuple[dict[str, object], ...]:
    frame = _object(value) if isinstance(value, dict) else value
    if isinstance(frame, dict) and "stream" in frame and "data" in frame:
        frame = frame["data"]
    if isinstance(frame, list):
        return tuple(_object(x) for x in frame)
    return (_object(frame),)


@dataclass(frozen=True, slots=True)
class _Context:
    epochs: tuple[InstrumentEpoch, ...]
    policy: AvailabilityPolicy
    clock_offset_ns: int
    start_ns: int
    end_ns: int


def _liquidation(
    data: dict[str, object],
    source: TapeFile,
    offset: int,
    line_hash: str,
    *,
    processed: bool,
    context: _Context,
) -> list[_Candidate]:
    epochs, policy = context.epochs, context.policy
    clock_offset_ns, start_ns, end_ns = context.clock_offset_ns, context.start_ns, context.end_ns
    received = _integer(data.get("rt")) * NS_PER_MS
    values = []
    for message in _messages(data.get("m")):
        if message.get("e") != "forceOrder":
            raise TapeFormatError("liquidation source contains an unknown message kind")
        event_ns = _integer(message.get("E")) * NS_PER_MS
        if not start_ns <= event_ns < end_ns:
            continue
        order = _object(message.get("o"))
        if _coin_margined(message, order):
            continue
        symbol = _symbol(order.get("s"))
        trade_ns = _integer(order.get("T")) * NS_PER_MS
        if trade_ns > event_ns:
            raise TapeFormatError("order trade time cannot follow its exchange event time")
        epoch = _epoch(epochs, symbol, trade_ns)
        side = (
            Side.BUY
            if order.get("S") == "BUY"
            else Side.SELL
            if order.get("S") == "SELL"
            else Side.UNKNOWN
        )
        if side is Side.UNKNOWN:
            raise TapeFormatError("liquidation order side is unknown")
        quantity, price = _amount(order.get("z")), _amount(order.get("ap"))
        identity = canonical_sha256(
            [
                epoch.key.segment.value,
                symbol,
                event_ns,
                trade_ns,
                decimal_text(quantity),
                decimal_text(price),
            ]
        )
        event = LiquidationPrint(
            exchange_ns=trade_ns,
            available_ns=policy.liquidation(
                exchange_ns=event_ns, received_ns=received, clock_offset_ns=clock_offset_ns
            ),
            key=epoch.key,
            family=epoch.family,
            epoch_id=epoch.epoch_id,
            source_ref=source.name,
            seq=offset,
            side=side,
            price=price,
            quantity=quantity,
        )
        fingerprint = canonical_sha256(
            [
                epoch.epoch_id,
                epoch.family.value,
                side.value,
                decimal_text(quantity),
                decimal_text(price),
            ]
        )
        row = TapeRow(
            source_file=source.name,
            byte_offset=offset,
            received_ns=received,
            event_time_ns=event_ns,
            raw_sha256=line_hash,
            dedupe_id=identity,
            labels=(LabLabel.SAMPLE,),
            event=event,
        )
        values.append(_Candidate(row, fingerprint, processed))
    return values


def _metric(
    data: dict[str, object],
    source: TapeFile,
    offset: int,
    line_hash: str,
    *,
    processed: bool,
    context: _Context,
) -> list[_Candidate]:
    epochs, policy, start_ns, end_ns = (
        context.epochs,
        context.policy,
        context.start_ns,
        context.end_ns,
    )
    timestamp = _integer(data.get("timestamp")) * NS_PER_MS
    if not start_ns <= timestamp < end_ns:
        return []
    symbol = source.name.split("/")[-1].removesuffix(".jsonl")
    if ("symbol" in data and _symbol(data["symbol"]) != symbol) or (
        "pair" in data and _symbol(data["pair"]) != symbol
    ):
        raise TapeFormatError("metric's explicit symbol/pair disagrees with its recorder file")
    # The same epoch boundary admits only crypto perpetuals, using the supplied listing facts.
    epoch = _epoch(epochs, symbol, timestamp)
    kinds = {
        TapeKind.OI: FuturesStatKind.OI,
        TapeKind.TAKER: FuturesStatKind.TAKER,
        TapeKind.BASIS: FuturesStatKind.BASIS,
    }
    fields: dict[str, object] = {}
    if source.kind is TapeKind.OI:
        fields["open_interest_qty"] = _amount(data.get("sumOpenInterest"))
    elif source.kind is TapeKind.TAKER:
        fields["taker_buy_qty"], fields["taker_sell_qty"] = (
            _amount(data.get("buyVol")),
            _amount(data.get("sellVol")),
        )
    else:
        if data.get("contractType") != "PERPETUAL":
            raise TapeFormatError("temporary basis source must have its observed PERPETUAL type")
        fields["basis_rate"] = _amount(data.get("basisRate"))
    event = FuturesStat.model_validate(
        dict(
            exchange_ns=timestamp,
            available_ns=policy.statistics(timestamp),
            key=epoch.key,
            family=epoch.family,
            epoch_id=epoch.epoch_id,
            source_ref=source.name,
            seq=offset,
            statistic=kinds[source.kind],
            **fields,
        )
    )
    identity = canonical_sha256([source.kind.value, epoch.key.segment.value, symbol, timestamp])
    fingerprint = canonical_sha256(
        [
            epoch.epoch_id,
            epoch.family.value,
            *[decimal_text(value) for value in fields.values() if isinstance(value, Decimal)],
        ]
    )
    return [
        _Candidate(
            TapeRow(
                source_file=source.name,
                byte_offset=offset,
                received_ns=None,
                event_time_ns=timestamp,
                raw_sha256=line_hash,
                dedupe_id=identity,
                labels=(),
                event=event,
            ),
            fingerprint,
            processed,
        )
    ]


def _gap(data: dict[str, object], source: TapeFile, start: int, end: int) -> TapeGap | None:
    first, last = _integer(data.get("from")) * NS_PER_MS, _integer(data.get("to")) * NS_PER_MS
    if first > last:
        raise TapeFormatError("gap end precedes its start")
    first, last = max(start, first), min(end, last)
    if first >= last:
        return None
    return TapeGap(
        kind="NO_DATA",
        channel="um" if source.name.split("/")[1] == "um-gaps" else "cm",
        start_ns=first,
        end_ns=last,
        source_ref=source.name,
    )


def _merge(candidates: dict[str, _Candidate], incoming: _Candidate) -> None:
    previous = candidates.get(incoming.row.dedupe_id)
    if previous is None:
        if len(candidates) >= MAX_ROWS:
            raise TapeFormatError("actual normalized event count exceeds its allocation bound")
        candidates[incoming.row.dedupe_id] = incoming
        return
    if previous.financial_hash != incoming.financial_hash:
        raise TapeFormatError("one financial identity has conflicting source values")
    choose = min(
        (previous, incoming),
        key=lambda x: (x.row.event.available_ns, x.row.source_file, x.row.byte_offset),
    )
    if previous.processed != incoming.processed:
        old, new = (previous, incoming) if previous.processed else (incoming, previous)
        if new.row.event.available_ns < old.row.event.available_ns:
            raise TapeFormatError(
                "an earlier duplicate changes processed availability; rebuild the snapshot"
            )
    candidates[incoming.row.dedupe_id] = _Candidate(
        choose.row, choose.financial_hash, previous.processed or incoming.processed
    )


def _silence(times: list[int], start: int, end: int, threshold_ns: int) -> list[TapeGap]:
    timeline = (start, *sorted(set(times)), end)
    return [
        TapeGap(
            kind="SUSPECTED_SILENCE",
            channel="um",
            start_ns=left,
            end_ns=right,
            source_ref="BT3-UM-silence",
        )
        for left, right in pairwise(timeline)
        if right - left > threshold_ns
    ]


def _source_data(
    root: Path, source: TapeFile, cursor: FileCheckpoint | None, closed_before_ns: int
) -> tuple[bytes, int]:
    if source.kind in (TapeKind.LIQUIDATION, TapeKind.GAP):
        _, file_end = _day_bounds(
            source.name.split("/")[-1].removesuffix(".gz").removesuffix(".jsonl")
        )
        if file_end > closed_before_ns:
            raise ValueError("a recorder day file must itself be closed")
    data = _decoded(_snapshot(root, source), source)
    offset = 0 if cursor is None else cursor.decompressed_offset
    if (
        offset > len(data)
        or (offset and data[offset - 1] != NEWLINE_BYTE)
        or (
            cursor is not None and hashlib.sha256(data[:offset]).hexdigest() != cursor.prefix_sha256
        )
    ):
        raise TapeFormatError("checkpoint is not the same complete-line source prefix")
    return data, offset


def _collect_rows(
    data: bytes,
    source: TapeFile,
    offset: int,
    context: _Context,
    *,
    candidates: dict[str, _Candidate],
    gaps: list[TapeGap],
    remaining_rows: int,
) -> int:
    position = count = 0
    lines = io.BytesIO(data)
    while line := lines.readline(MAX_LINE_BYTES + 1):
        if len(line) > MAX_LINE_BYTES or not line.endswith(b"\n"):
            raise TapeFormatError("a closed source has bounded complete JSON lines")
        count += 1
        if count > remaining_rows:
            raise TapeFormatError("actual decoded row count exceeds the import allocation bound")
        parsed = _object(loads_strict(line))
        line_hash = hashlib.sha256(line).hexdigest()
        if source.kind is TapeKind.GAP:
            gap = _gap(parsed, source, context.start_ns, context.end_ns)
            if gap is not None:
                gaps.append(gap)
        else:
            parser = _liquidation if source.kind is TapeKind.LIQUIDATION else _metric
            for item in parser(
                parsed, source, position, line_hash, processed=position < offset, context=context
            ):
                _merge(candidates, item)
        position += len(line)
    return count


def _replay_rows(candidates: dict[str, _Candidate]) -> tuple[TapeRow, ...]:
    # The sequence is a declared canonical merge tie-break, never a venue sequence.
    # Raw byte offset, E, T and receive time remain in their original fields.
    groups: dict[tuple[int, int, str, str, str], list[_Candidate]] = {}
    for item in candidates.values():
        key = event_order_key(item.row.event)
        group = (*key[:4], key[5])
        groups.setdefault(group, []).append(item)
    output = []
    for items in groups.values():
        if any(x.processed for x in items) and not all(x.processed for x in items):
            raise TapeFormatError(
                "new tied data changes a processed merge identity; rebuild the snapshot"
            )
        for sequence, item in enumerate(
            sorted(items, key=lambda x: (x.row.event.exchange_ns, x.row.dedupe_id))
        ):
            if item.processed:
                continue
            event = type(item.row.event).model_validate(
                item.row.event.model_copy(update={"seq": sequence})
            )
            output.append(TapeRow.model_validate(item.row.model_copy(update={"event": event})))
    return tuple(sorted(output, key=lambda row: event_order_key(row.event)))


class TapeImporter:
    """Read-only importer. Caller owns snapshot creation, persistence and delivery admission."""

    def __init__(
        self,
        root: Path,
        *,
        epochs: tuple[InstrumentEpoch, ...],
        availability: AvailabilityPolicy,
        clock_offset_ns: int,
        silence_alarm_ns: int = SILENCE_NS,
    ) -> None:
        self.root = root
        self.epochs = tuple(InstrumentEpoch.model_validate(x) for x in epochs)
        if len({x.epoch_id for x in self.epochs}) != len(self.epochs) or any(
            margin_model_of(x.key.segment) is not MarginModel.BINANCE_USDM for x in self.epochs
        ):
            raise ValueError("BT3 suppliers are unique Binance USD-M instrument epochs")
        self.policy = AvailabilityPolicy.model_validate(availability)
        if self.policy.statistics_lag_ns != STATISTICS_LAG_NS:
            raise ValueError("C11 statistics lag is exactly 900 seconds")
        if type(clock_offset_ns) is not int or abs(clock_offset_ns) > INT64_MAX:
            raise ValueError("clock offset is an explicit bounded native integer")
        if type(silence_alarm_ns) is not int or not 0 < silence_alarm_ns <= INT64_MAX:
            raise ValueError("silence interval is an explicit positive native duration")
        self.clock_offset_ns = clock_offset_ns
        self.silence_alarm_ns = silence_alarm_ns

    def read_day(
        self,
        day: str,
        files: tuple[TapeFile, ...],
        *,
        closed_before_ns: int,
        checkpoints: tuple[FileCheckpoint, ...] = (),
    ) -> TapeBatch:
        start, end = _day_bounds(day)
        if type(closed_before_ns) is not int or not end <= closed_before_ns <= INT64_MAX:
            raise ValueError("only an explicitly closed UTC day may be imported")
        sources = tuple(TapeFile.model_validate(x) for x in files)
        cursors = tuple(FileCheckpoint.model_validate(x) for x in checkpoints)
        if (
            len(sources) > MAX_FILES
            or len({x.name for x in sources}) != len(sources)
            or len({x.name for x in cursors}) != len(cursors)
            or not {x.name for x in cursors} <= {x.name for x in sources}
        ):
            raise ValueError(
                "source snapshots/checkpoints have unique bounded names and no missing source"
            )
        by_name = {x.name: x for x in cursors}
        context = _Context(self.epochs, self.policy, self.clock_offset_ns, start, end)
        candidates: dict[str, _Candidate] = {}
        gaps: list[TapeGap] = []
        progress = []
        total = count = 0
        for source in sorted(sources, key=lambda x: x.name):
            data, offset = _source_data(
                self.root, source, by_name.get(source.name), closed_before_ns
            )
            total += len(data)
            if total > MAX_DECODED_BYTES:
                raise TapeFormatError(
                    "actual aggregate decoded bytes exceed the import allocation bound"
                )
            count += _collect_rows(
                data,
                source,
                offset,
                context,
                candidates=candidates,
                gaps=gaps,
                remaining_rows=MAX_ROWS - count,
            )
            position = len(data)
            progress.append(
                FileCheckpoint(
                    name=source.name,
                    decompressed_offset=position,
                    prefix_sha256=hashlib.sha256(data).hexdigest(),
                    snapshot_sha256=source.sha256,
                )
            )
        um_times = [
            x.row.event_time_ns
            for x in candidates.values()
            if isinstance(x.row.event, LiquidationPrint)
        ]
        gaps.extend(_silence(um_times, start, end, self.silence_alarm_ns))
        rows = _replay_rows(candidates)
        return TapeBatch(
            day=day,
            availability=self.policy,
            clock_offset_ns=self.clock_offset_ns,
            rows=rows,
            gaps=tuple(
                sorted(gaps, key=lambda x: (x.start_ns, x.end_ns, x.kind, x.channel, x.source_ref))
            ),
            checkpoints=tuple(progress),
        )
