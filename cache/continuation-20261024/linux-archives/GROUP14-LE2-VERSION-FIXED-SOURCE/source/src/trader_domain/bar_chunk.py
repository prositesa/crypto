"""P12 BT2 canonical little-endian int64 candle columns and bounded zlib storage.

Format v1: <8sIIQ magic/header-bytes/column-count/row-count>, canonical JSON header,
then eleven little-endian signed-int64 columns in COLUMN_NAMES order. Scales, source,
actual instrument/epoch and series are explicit. Day index and missing-bar intervals are
derived, never supplied as substitutes for bars. Digest always covers uncompressed bytes.
No I/O, downloads, guessed scales or replacement candle/money validation (pure L0).
"""

import hashlib
import struct
import zlib
from decimal import Decimal
from fractions import Fraction
from typing import Annotated, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.candles import CandleKind, CandleSource, Timeframe
from trader_domain.contract_family import ContractFamily
from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.replay_events import CandleData
from trader_domain.venues import InstrumentKey

MAGIC = b"TRDBAR01"
COLUMN_NAMES = (
    "open_time_ms",
    "close_time_ms",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "trades",
    "taker_buy_volume",
    "taker_buy_quote_volume",
)
MAX_CHUNK_ROWS = 65_536
MAX_HEADER_BYTES = 65_536
MAX_CHUNK_BYTES = 64 * 1024 * 1024
DAY_MS = 86_400_000
MIN_INT64 = -(1 << 63)
MAX_INT64 = (1 << 63) - 1
DEFAULT_COMPRESSION_LEVEL = 6
MAX_COMPRESSION_LEVEL = 9
_PREFIX = struct.Struct("<8sIIQ")
_INT64 = struct.Struct("<q")


class ChunkSpec(LabModel):
    key: InstrumentKey
    family: ContractFamily
    epoch_id: Ref
    timeframe: Timeframe
    kind: CandleKind
    source: CandleSource
    price_scale: Annotated[RawDecimal, Field(gt=0)]
    quantity_scale: Annotated[RawDecimal, Field(gt=0)]
    quote_scale: Annotated[RawDecimal, Field(gt=0)]

    @model_validator(mode="after")
    def _series(self) -> Self:
        InstrumentKey(self.key.segment, self.key.symbol)
        if self.kind is CandleKind.PREMIUM:
            raise ValueError("BT2 chunks hold TRADE/MARK/INDEX, not premium bars")
        return self


class DayBlock(LabModel):
    day_start_ms: Nanoseconds
    first_row: Nanoseconds
    row_count: Annotated[Nanoseconds, Field(gt=0)]


class ChunkGap(LabModel):
    start_ms: Nanoseconds
    end_ms: Nanoseconds


class _Header(LabModel):
    format_version: Annotated[StrictInt, Field(ge=1, le=1)] = 1
    spec: ChunkSpec
    day_blocks: tuple[DayBlock, ...]
    gaps: tuple[ChunkGap, ...]


def _scaled(value: RawDecimal, scale: RawDecimal) -> int:
    ratio = Fraction(value) / Fraction(scale)
    if ratio.denominator != 1 or not MIN_INT64 <= ratio.numerator <= MAX_INT64:
        raise ValueError("candle value is off its explicit scale or exceeds signed int64")
    return ratio.numerator


def _amount(value: int, scale: RawDecimal) -> RawDecimal:
    """Exact grid decoding with integer coefficients, independent of Decimal context."""
    if value == 0:
        return Decimal(0)
    sign, digits, exponent = scale.as_tuple()
    if not isinstance(exponent, int):
        raise TypeError("chunk scale must be finite")
    coefficient = int("".join(str(digit) for digit in digits)) * value
    text = str(abs(coefficient))
    trimmed = text.rstrip("0")
    exponent += len(text) - len(trimmed)
    return Decimal((int(coefficient < 0) ^ sign, tuple(int(char) for char in trimmed), exponent))


class BarChunk(LabModel):
    """Canonical normalization of one homogeneous instrument/epoch/price series."""

    spec: ChunkSpec
    bars: Annotated[tuple[CandleData, ...], Field(min_length=1, max_length=MAX_CHUNK_ROWS)]

    @model_validator(mode="after")
    def _homogeneous_ordered_bars(self) -> Self:
        previous = -1
        for bar in self.bars:
            if (
                bar.symbol != self.spec.key.symbol
                or bar.timeframe is not self.spec.timeframe
                or bar.kind is not self.spec.kind
                or bar.source is not self.spec.source
            ):
                raise ValueError("chunk bars match its actual instrument/series/source")
            if bar.open_time_ms <= previous:
                raise ValueError("chunk bars have distinct increasing open times")
            previous = bar.open_time_ms
        return self

    def index_header(self) -> _Header:
        blocks: list[DayBlock] = []
        gaps: list[ChunkGap] = []
        previous_open: int | None = None
        for index, bar in enumerate(self.bars):
            day = bar.open_time_ms // DAY_MS * DAY_MS
            if not blocks or day != blocks[-1].day_start_ms:
                blocks.append(DayBlock(day_start_ms=day, first_row=index, row_count=1))
            else:
                blocks[-1] = DayBlock(
                    day_start_ms=day,
                    first_row=blocks[-1].first_row,
                    row_count=blocks[-1].row_count + 1,
                )
            if previous_open is not None:
                expected = previous_open + self.spec.timeframe.milliseconds
                if expected != bar.open_time_ms:
                    gaps.append(ChunkGap(start_ms=expected, end_ms=bar.open_time_ms))
            previous_open = bar.open_time_ms
        return _Header(spec=self.spec, day_blocks=tuple(blocks), gaps=tuple(gaps))

    @property
    def day_blocks(self) -> tuple[DayBlock, ...]:
        return self.index_header().day_blocks

    @property
    def gaps(self) -> tuple[ChunkGap, ...]:
        return self.index_header().gaps

    def row_values(self, bar: CandleData) -> tuple[int, ...]:
        return (
            bar.open_time_ms,
            bar.close_time_ms,
            _scaled(bar.open, self.spec.price_scale),
            _scaled(bar.high, self.spec.price_scale),
            _scaled(bar.low, self.spec.price_scale),
            _scaled(bar.close, self.spec.price_scale),
            _scaled(bar.volume, self.spec.quantity_scale),
            _scaled(bar.quote_volume, self.spec.quote_scale),
            bar.trades,
            _scaled(bar.taker_buy_volume, self.spec.quantity_scale),
            _scaled(bar.taker_buy_quote_volume, self.spec.quote_scale),
        )

    def canonical_bytes(self) -> bytes:
        checked = type(self).model_validate(self)
        header = checked.index_header().canonical_bytes()
        if len(header) > MAX_HEADER_BYTES:
            raise ValueError("chunk header exceeds its allocation bound")
        rows = tuple(checked.row_values(bar) for bar in checked.bars)
        if any(not MIN_INT64 <= item <= MAX_INT64 for row in rows for item in row):
            raise ValueError("chunk integer exceeds signed int64")
        parts = [_PREFIX.pack(MAGIC, len(header), len(COLUMN_NAMES), len(rows)), header]
        parts.extend(
            b"".join(_INT64.pack(row[index]) for row in rows) for index in range(len(COLUMN_NAMES))
        )
        return b"".join(parts)

    def digest(self) -> str:
        return hashlib.sha256(self.canonical_bytes()).hexdigest()

    def compressed(self, *, level: int = DEFAULT_COMPRESSION_LEVEL) -> bytes:
        if type(level) is not int or not 0 <= level <= MAX_COMPRESSION_LEVEL:
            raise ValueError("zlib storage level is an integer in [0,9]")
        return zlib.compress(self.canonical_bytes(), level)

    @classmethod
    def from_compressed(cls, data: bytes) -> Self:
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
        return cls.from_bytes(raw)

    @classmethod
    def from_bytes(cls, data: bytes) -> Self:
        if type(data) is not bytes or not _PREFIX.size <= len(data) <= MAX_CHUNK_BYTES:
            raise ValueError("invalid canonical chunk byte length")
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
        header_bytes = data[_PREFIX.size : body]
        header = _Header.from_bytes(header_bytes)
        if header.canonical_bytes() != header_bytes:
            raise ValueError("chunk header must be its canonical JSON")
        columns = tuple(
            tuple(
                value[0]
                for value in _INT64.iter_unpack(
                    memoryview(data)[
                        body + index * row_count * _INT64.size : body
                        + (index + 1) * row_count * _INT64.size
                    ]
                )
            )
            for index in range(column_count)
        )
        bars = tuple(cls._decode_bar(header.spec, row) for row in zip(*columns, strict=True))
        result = cls(spec=header.spec, bars=bars)
        if result.index_header() != header:
            raise ValueError("chunk day index and gap list must match actual bar columns")
        return result

    @staticmethod
    def _decode_bar(spec: ChunkSpec, row: tuple[int, ...]) -> CandleData:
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
