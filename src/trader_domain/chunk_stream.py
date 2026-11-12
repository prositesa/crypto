"""P12 BT11 L0 streaming reader of the BT2 chunk format: digest first, no bulk bar objects.

The reader checks the sha256 of the uncompressed canonical bytes against the chunk's expected
digest (the digest recorded for that chunk) before any structure is parsed. It then applies the
BarChunk.from_bytes prefix/header/size refusals, requires the canonical header, and rederives
the day index and gap list from the actual open-time column. Day blocks are read lazily as
plain int columns by byte offset; one CandleData or BarClosed is built only on request, for
one row, so per-bar Candle validation happens at that row's decode and never for untouched
rows. A matching digest identifies the supplied bytes only; it is not an authenticated source.
Pure L0: no I/O, clock read, numpy, random, hash() or id().
"""

import hashlib
import zlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Self

from pydantic import TypeAdapter

from trader_domain.bar_chunk import (
    _INT64,
    _PREFIX,
    COLUMN_NAMES,
    DAY_MS,
    MAGIC,
    MAX_CHUNK_BYTES,
    MAX_CHUNK_ROWS,
    MAX_HEADER_BYTES,
    ChunkGap,
    ChunkSpec,
    DayBlock,
    _amount,
    _Header,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.replay_events import AvailabilityPolicy, BarClosed, CandleData
from trader_domain.risk_records import Sha256Hex

_SHA256: TypeAdapter[str] = TypeAdapter(Sha256Hex)


@dataclass(frozen=True, slots=True)
class ColumnBlock:
    """Plain int columns (COLUMN_NAMES order) of one day block's rows; never bar objects."""

    block: DayBlock
    columns: tuple[tuple[int, ...], ...]

    def column(self, name: str) -> tuple[int, ...]:
        if name not in COLUMN_NAMES:
            raise ValueError("column name is one of the BT2 chunk columns")
        return self.columns[COLUMN_NAMES.index(name)]

    def row(self, offset: int) -> tuple[int, ...]:
        if type(offset) is not int or not 0 <= offset < self.block.row_count:
            raise ValueError("row offset lies inside its actual day block")
        return tuple(column[offset] for column in self.columns)


def verify_digest(data: bytes, expected_sha256: str) -> None:
    """The digest covers the uncompressed canonical bytes and is checked before any parsing."""
    expected = _SHA256.validate_python(expected_sha256, strict=True)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("chunk digest does not match its expected digest")


def column_slice(
    body: int, rows: int, column: int, first_row: int, row_count: int
) -> tuple[int, int]:
    """Byte offsets of rows [first_row, first_row+row_count) of one stored column."""
    start = body + (column * rows + first_row) * _INT64.size
    return start, start + row_count * _INT64.size


def iter_column(
    data: bytes, body: int, rows: int, column: int, first_row: int, row_count: int
) -> Iterator[int]:
    """One column's ints for a row range, unpacked from a memoryview slice of the bytes."""
    start, stop = column_slice(body, rows, column, first_row, row_count)
    for (value,) in _INT64.iter_unpack(memoryview(data)[start:stop]):
        yield value


def decode_bar(spec: ChunkSpec, row: tuple[int, ...]) -> CandleData:
    """The grid decoding of BarChunk._decode_bar, for exactly one row."""
    open_ms, close_ms, open_ticks, high, low, close, volume, quote, trades, buy, buy_quote = row
    return CandleData(
        symbol=spec.key.symbol,
        timeframe=spec.timeframe,
        kind=spec.kind,
        source=spec.source,
        open_time_ms=open_ms,
        close_time_ms=close_ms,
        open=_amount(open_ticks, spec.price_scale),
        high=_amount(high, spec.price_scale),
        low=_amount(low, spec.price_scale),
        close=_amount(close, spec.price_scale),
        volume=_amount(volume, spec.quantity_scale),
        quote_volume=_amount(quote, spec.quote_scale),
        trades=trades,
        taker_buy_volume=_amount(buy, spec.quantity_scale),
        taker_buy_quote_volume=_amount(buy_quote, spec.quote_scale),
        closed=True,
    )


def inflate(data: bytes) -> bytes:
    """The BarChunk.from_compressed rules: one zlib stream, ending exactly once, bounded."""
    if type(data) is not bytes or len(data) > MAX_CHUNK_BYTES:
        raise ValueError("compressed chunk bytes exceed their allocation bound")
    decoder = zlib.decompressobj()
    try:
        raw = decoder.decompress(data, MAX_CHUNK_BYTES + 1)
    except zlib.error:
        raise ValueError("invalid zlib chunk") from None
    if (
        len(raw) > MAX_CHUNK_BYTES
        or not decoder.eof
        or decoder.unused_data
        or decoder.unconsumed_tail
    ):
        raise ValueError("zlib chunk must end exactly once within its actual output bound")
    return raw


def canonical_header(header_bytes: bytes) -> _Header:
    header = _Header.from_bytes(header_bytes)
    if header.canonical_bytes() != header_bytes:
        raise ValueError("chunk header must be its canonical JSON")
    return header


def derived_header(spec: ChunkSpec, open_times: Iterable[int]) -> _Header:
    """Day blocks and gaps from the actual open-time column, as BarChunk.index_header."""
    blocks: list[list[int]] = []
    gaps: list[ChunkGap] = []
    previous: int | None = None
    for index, open_ms in enumerate(open_times):
        if open_ms < 0 or (previous is not None and open_ms <= previous):
            raise ValueError("chunk bars have distinct increasing nonnegative open times")
        day = open_ms // DAY_MS * DAY_MS
        if not blocks or day != blocks[-1][0]:
            blocks.append([day, index, 1])
        else:
            blocks[-1][2] += 1
        if previous is not None:
            expected = previous + spec.timeframe.milliseconds
            if expected != open_ms:
                gaps.append(ChunkGap(start_ms=expected, end_ms=open_ms))
        previous = open_ms
    return _Header(
        spec=spec,
        day_blocks=tuple(
            DayBlock(day_start_ms=day, first_row=first, row_count=count)
            for day, first, count in blocks
        ),
        gaps=tuple(gaps),
    )


class ChunkStream:
    """One verified chunk read by offset; it holds bytes, never a tuple of decoded bars.

    Construction is the only way in and it verifies everything first, so no unchecked
    instance exists.
    """

    __slots__ = ("_body", "_data", "_header", "_rows")

    def __init__(self, data: bytes, *, expected_sha256: str) -> None:
        if type(data) is not bytes or not _PREFIX.size <= len(data) <= MAX_CHUNK_BYTES:
            raise ValueError("invalid canonical chunk byte length")
        verify_digest(data, expected_sha256)
        magic, header_size, column_count, row_count = _PREFIX.unpack_from(data)
        if (
            magic != MAGIC
            or column_count != len(COLUMN_NAMES)
            or not 0 < row_count <= MAX_CHUNK_ROWS
        ):
            raise ValueError("unknown chunk format/columns or invalid row count")
        if not 0 < header_size <= MAX_HEADER_BYTES:
            raise ValueError("chunk header exceeds its allocation bound")
        body = _PREFIX.size + header_size
        if len(data) != body + row_count * column_count * _INT64.size:
            raise ValueError("declared chunk size must equal actual bytes, without trailing data")
        header = canonical_header(data[_PREFIX.size : body])
        open_times = iter_column(data, body, row_count, 0, 0, row_count)
        if derived_header(header.spec, open_times) != header:
            raise ValueError("chunk day index and gap list must match actual bar columns")
        self._data: bytes = data
        self._header: _Header = header
        self._body: int = body
        self._rows: int = row_count

    @classmethod
    def from_compressed(cls, data: bytes, *, expected_sha256: str) -> Self:
        """Bounded inflate first; the digest is then checked over the UNCOMPRESSED bytes."""
        return cls(inflate(data), expected_sha256=expected_sha256)

    @property
    def spec(self) -> ChunkSpec:
        return self._header.spec

    @property
    def day_blocks(self) -> tuple[DayBlock, ...]:
        return self._header.day_blocks

    @property
    def gaps(self) -> tuple[ChunkGap, ...]:
        return self._header.gaps

    @property
    def row_count(self) -> int:
        return self._rows

    def block_columns(self, block: DayBlock) -> ColumnBlock:
        if block not in self._header.day_blocks:
            raise ValueError("day block belongs to this chunk's actual index")
        return ColumnBlock(
            block=block,
            columns=tuple(
                tuple(
                    iter_column(
                        self._data,
                        self._body,
                        self._rows,
                        column,
                        block.first_row,
                        block.row_count,
                    )
                )
                for column in range(len(COLUMN_NAMES))
            ),
        )

    def iter_blocks(self) -> Iterator[ColumnBlock]:
        """Day blocks in index order; each is read only when the caller advances."""
        for block in self._header.day_blocks:
            yield self.block_columns(block)

    def row(self, index: int) -> tuple[int, ...]:
        if type(index) is not int or not 0 <= index < self._rows:
            raise ValueError("row index lies inside the chunk")
        offsets = (
            column_slice(self._body, self._rows, column, index, 1)[0]
            for column in range(len(COLUMN_NAMES))
        )
        return tuple(_INT64.unpack_from(self._data, offset)[0] for offset in offsets)

    def candle(self, index: int) -> CandleData:
        return decode_bar(self._header.spec, self.row(index))

    def bar_closed(
        self, index: int, *, policy: AvailabilityPolicy, source_ref: str, seq: int
    ) -> BarClosed:
        """One closed-bar event for one row; the caller supplies its source and sequence."""
        candle = self.candle(index)
        spec = self._header.spec
        return BarClosed(
            exchange_ns=candle.close_time_ms * NS_PER_MS,
            available_ns=policy.candle(candle.close_time_ms),
            key=spec.key,
            family=spec.family,
            epoch_id=spec.epoch_id,
            source_ref=source_ref,
            seq=seq,
            candle=candle,
        )
