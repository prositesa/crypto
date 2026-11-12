"""BT11 streaming chunk reader: controls on synthetic BT2 chunks with in-memory source mutants.

Every control runs the reader on concrete chunk bytes and compares the actual outcome (refusal
text, int columns, decoded bars, event times, acceptance) with BarChunk.from_bytes or with
literals. Each control runs on the real module and on an unmutated in-memory copy (GREEN), then
on mutants of chunk_stream's own source text (compiled in memory, never written to disk), and
must turn RED for every mutant registered against it. The fixture uses three distinct scales so
that a price/quantity/quote scale swap in the reimplemented decode changes the decoded bars.
"""

import ast
import hashlib
import json
import struct
import sys
import zlib
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from functools import cache
from itertools import accumulate
from pathlib import Path
from types import CodeType, ModuleType

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.unit.lab import FAMILY, HASH_A, KEY, make_candle
from trader_domain import chunk_stream
from trader_domain.bar_chunk import (
    COLUMN_NAMES,
    DAY_MS,
    MAGIC,
    MAX_CHUNK_ROWS,
    MAX_HEADER_BYTES,
    MAX_INT64,
    MIN_INT64,
    BarChunk,
    ChunkGap,
    ChunkSpec,
    DayBlock,
    _Header,
)
from trader_domain.candles import CandleKind, CandleSource, Timeframe
from trader_domain.replay_events import AvailabilityPolicy, BarClosed, CandleData

SOURCE = Path(chunk_stream.__file__).read_text(encoding="utf-8")
PREFIX = struct.Struct("<8sIIQ")
INT64_BYTES = 8
MINUTE_MS = 60_000
DAY_MINUTES = 1440
SEE_NS = 250_000_000
# Two day blocks and one gap: rows 0-1 on day 0 (minute 1438 missing), rows 2-3 on day 1.
FIXED = (DAY_MINUTES - 3, DAY_MINUTES - 1, DAY_MINUTES, DAY_MINUTES + 1)
# Row 0 closes at 1438 * 60000 - 1 ms; available = (close + 1 ms) + L_see.
GOLDEN_EXCHANGE_NS = 86_279_999_000_000
GOLDEN_AVAILABLE_NS = 86_280_250_000_000
ACCEPTED = "ACCEPTED"

LENGTH = "invalid canonical chunk byte length"
DIGEST = "chunk digest does not match its expected digest"
FORMAT = "unknown chunk format/columns or invalid row count"
HEADER_BOUND = "chunk header exceeds its allocation bound"
SIZE = "declared chunk size must equal actual bytes, without trailing data"
CANONICAL = "chunk header must be its canonical JSON"
INDEX = "chunk day index and gap list must match actual bar columns"
ORDER = "chunk bars have distinct increasing nonnegative open times"
INVALID_ZLIB = "invalid zlib chunk"
EXACTLY_ONCE = "zlib chunk must end exactly once within its actual output bound"
FOREIGN_BLOCK = "day block belongs to this chunk's actual index"
ROW = "row index lies inside the chunk"
OFFSET = "row offset lies inside its actual day block"
COLUMN = "column name is one of the BT2 chunk columns"
ALIGNED = "chunk bar open times lie on a bucket boundary of their timeframe"
CLOSE_TIME = "chunk bar close time is its open time plus the timeframe minus 1"
SIGN = "chunk bar prices, volumes and trades are nonnegative"
ORDERED = "chunk bar prices keep low <= open, close <= high"
DECIMAL_BOUND = "chunk bar amounts stay inside the decimal digit and exponent bounds"

# Three distinct scales: decoding a column on another column's scale changes its value.
PRICE_SCALE = Decimal("0.01")
QUANTITY_SCALE = Decimal("0.001")
QUOTE_SCALE = Decimal("0.0001")
# 1E+25 (canonical text 1 and 25 zeros): 10**6 ticks decode to 1E+31, one past the exponent
# bound of 30; 999999 ticks decode to 9.99999E+30, inside it.
HUGE_SCALE = Decimal("1E+25")
# A 40-digit coefficient: 9 ticks decode to 41 significant digits (refused), 10 ticks to 40
# digits and a trailing zero (accepted).
WIDE_SCALE = Decimal("1234567890123456789012345678901234567891E-49")
# Disjoint per-column scale sets for the property strategy.
PRICE_SCALES = (Decimal("0.01"), Decimal("0.5"), Decimal(10))
QUANTITY_SCALES = (Decimal("0.001"), Decimal(1), Decimal("0.00001"))
QUOTE_SCALES = (Decimal("0.0001"), Decimal("0.1"), Decimal("0.000001"))
SPOT_KINDS = (CandleKind.TRADE, CandleKind.MARK, CandleKind.INDEX)


# --------------------------------------------------------------------------- fixtures


def _spec(
    *,
    timeframe: Timeframe = Timeframe.M1,
    kind: CandleKind = CandleKind.TRADE,
    source: CandleSource = CandleSource.REST,
    price_scale: Decimal = PRICE_SCALE,
    quantity_scale: Decimal = QUANTITY_SCALE,
    quote_scale: Decimal = QUOTE_SCALE,
) -> ChunkSpec:
    return ChunkSpec(
        key=KEY,
        family=FAMILY,
        epoch_id="epoch-1",
        timeframe=timeframe,
        kind=kind,
        source=source,
        price_scale=price_scale,
        quantity_scale=quantity_scale,
        quote_scale=quote_scale,
    )


def _bar(minute: int, shift: int) -> CandleData:
    base = Decimal(100 + shift) + Decimal("0.25")
    return CandleData.from_candle(
        replace(
            make_candle(),
            open_time_ms=minute * MINUTE_MS,
            close_time_ms=(minute + 1) * MINUTE_MS - 1,
            open=base,
            high=base + 2,
            low=base - 1,
            close=base + 1,
            trades=3 + shift,
        )
    )


def _chunk(minutes: tuple[int, ...]) -> BarChunk:
    return BarChunk(
        spec=_spec(), bars=tuple(_bar(minute, index) for index, minute in enumerate(minutes))
    )


@cache
def _raw() -> bytes:
    return _chunk(FIXED).canonical_bytes()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _body(raw: bytes) -> tuple[int, int]:
    _, header_size, _, rows = PREFIX.unpack_from(raw)
    return PREFIX.size + header_size, rows


def _flipped(raw: bytes, offset: int) -> bytes:
    changed = bytearray(raw)
    changed[offset] ^= 0x01
    return bytes(changed)


def _with_open_time(raw: bytes, row: int, value: int) -> bytes:
    body, _ = _body(raw)
    changed = bytearray(raw)
    struct.pack_into("<q", changed, body + row * INT64_BYTES, value)
    return bytes(changed)


def _noncanonical(raw: bytes) -> bytes:
    """The same typed header re-spaced: only canonicality differs, so only that guard fires."""
    _, header_size, columns, rows = PREFIX.unpack_from(raw)
    header = raw[PREFIX.size : PREFIX.size + header_size]
    spaced = json.dumps(json.loads(header), indent=1).encode("utf-8")
    assert spaced != header
    assert _Header.from_bytes(spaced) == _Header.from_bytes(header)
    return (
        PREFIX.pack(MAGIC, len(spaced), columns, rows) + spaced + raw[PREFIX.size + header_size :]
    )


def _tampered_index(raw: bytes) -> bytes:
    """A still-canonical header whose second day block starts one row early."""
    old, new = b'"first_row":2', b'"first_row":1'
    assert raw.count(old) == 1
    tampered = raw.replace(old, new)
    body, _ = _body(tampered)
    header = tampered[PREFIX.size : body]
    assert _Header.from_bytes(header).canonical_bytes() == header
    return tampered


def _rows_of(raw: bytes) -> list[list[int]]:
    chunk = BarChunk.from_bytes(raw)
    return [list(chunk.row_values(bar)) for bar in chunk.bars]


def _assemble(spec: ChunkSpec, rows: list[list[int]]) -> bytes:
    """BT2 bytes for literal int rows; the day index and gaps are derived here, on the test side.

    No Candle check runs, so rows that from_bytes refuses still get a canonical header that
    matches their columns and a correct digest can be taken over them.
    """
    blocks: list[DayBlock] = []
    gaps: list[ChunkGap] = []
    for index, row in enumerate(rows):
        day = row[0] // DAY_MS * DAY_MS
        if blocks and blocks[-1].day_start_ms == day:
            last = blocks[-1]
            blocks[-1] = DayBlock(
                day_start_ms=day, first_row=last.first_row, row_count=last.row_count + 1
            )
        else:
            blocks.append(DayBlock(day_start_ms=day, first_row=index, row_count=1))
        if index:
            expected = rows[index - 1][0] + spec.timeframe.milliseconds
            if expected != row[0]:
                gaps.append(ChunkGap(start_ms=expected, end_ms=row[0]))
    header = _Header(spec=spec, day_blocks=tuple(blocks), gaps=tuple(gaps)).canonical_bytes()
    columns = b"".join(struct.pack(f"<{len(rows)}q", *column) for column in zip(*rows, strict=True))
    return PREFIX.pack(MAGIC, len(header), len(COLUMN_NAMES), len(rows)) + header + columns


def _varied(*changes: tuple[int, str, int]) -> bytes:
    """The fixture rows with each (row, column, value) replaced, re-assembled with its index."""
    rows = _rows_of(_raw())
    for row, name, value in changes:
        rows[row][COLUMN_NAMES.index(name)] = value
    return _assemble(_spec(), rows)


def _one_row(spec: ChunkSpec, *, price: int = 10_000, quote: int = 0) -> bytes:
    """One flat bar at open time 0 with equal prices and the given quote volume ticks."""
    close_ms = spec.timeframe.milliseconds - 1
    return _assemble(spec, [[0, close_ms, price, price, price, price, 0, quote, 0, 0, 0]])


@cache
def _row_cases() -> tuple[tuple[str, bytes, str], ...]:
    """Per-row Candle cases with a matching index; each breaks (or keeps) exactly one rule."""
    rows = _rows_of(_raw())
    low = rows[0][COLUMN_NAMES.index("low")]
    shifted = [
        change
        for index, row in enumerate(rows)
        for change in ((index, "open_time_ms", row[0] + 1), (index, "close_time_ms", row[1] + 1))
    ]
    huge, wide = _spec(price_scale=HUGE_SCALE), _spec(quote_scale=WIDE_SCALE)
    return (
        ("close time at its own open time", _varied((0, "close_time_ms", rows[0][0])), CLOSE_TIME),
        ("open and close one ms off the bucket", _varied(*shifted), ALIGNED),
        ("high below low", _varied((0, "high", low - 1)), ORDERED),
        ("negative volume", _varied((0, "volume", -1)), SIGN),
        ("negative low price", _varied((0, "low", -1)), SIGN),
        ("negative trades", _varied((1, "trades", -1)), SIGN),
        ("price decodes to 1E+31", _one_row(huge, price=10**6), DECIMAL_BOUND),
        ("price decodes to 9.99999E+30", _one_row(huge, price=999_999), ACCEPTED),
        ("quote volume of 41 digits", _one_row(wide, quote=9), DECIMAL_BOUND),
        ("quote volume of 40 digits and a zero", _one_row(wide, quote=10), ACCEPTED),
    )


def _bar_chunk_accepts(data: bytes) -> bool:
    try:
        BarChunk.from_bytes(data)
    except ValueError:
        return False
    return True


def _overwritten(raw: bytes, column: int, row: int, value: int) -> bytes:
    body, rows = _body(raw)
    changed = bytearray(raw)
    struct.pack_into("<q", changed, body + (column * rows + row) * INT64_BYTES, value)
    return bytes(changed)


@st.composite
def chunks(draw: st.DrawFn) -> BarChunk:
    """Valid chunks over every timeframe, spot kind, source and disjoint per-column scales."""
    timeframe = draw(st.sampled_from(Timeframe))
    spec = _spec(
        timeframe=timeframe,
        kind=draw(st.sampled_from(SPOT_KINDS)),
        source=draw(st.sampled_from(CandleSource)),
        price_scale=draw(st.sampled_from(PRICE_SCALES)),
        quantity_scale=draw(st.sampled_from(QUANTITY_SCALES)),
        quote_scale=draw(st.sampled_from(QUOTE_SCALES)),
    )
    length = timeframe.milliseconds
    per_day = DAY_MS // length
    start = draw(st.integers(min_value=0, max_value=3 * per_day))
    steps = draw(st.lists(st.integers(min_value=1, max_value=per_day + 7), max_size=12))
    ticks = st.integers(min_value=0, max_value=10**6)
    bars: list[CandleData] = []
    for slot in accumulate(steps, initial=start):
        low, up, down, top, volume, quote, buy, buy_quote, trades = draw(
            st.lists(ticks, min_size=9, max_size=9)
        )
        bars.append(
            CandleData(
                symbol=KEY.symbol,
                timeframe=timeframe,
                kind=spec.kind,
                source=spec.source,
                open_time_ms=slot * length,
                close_time_ms=slot * length + length - 1,
                open=(low + up) * spec.price_scale,
                high=(low + max(up, down) + top) * spec.price_scale,
                low=low * spec.price_scale,
                close=(low + down) * spec.price_scale,
                volume=volume * spec.quantity_scale,
                quote_volume=quote * spec.quote_scale,
                trades=trades,
                taker_buy_volume=buy * spec.quantity_scale,
                taker_buy_quote_volume=buy_quote * spec.quote_scale,
                closed=True,
            )
        )
    return BarChunk(spec=spec, bars=tuple(bars))


CELL_CHANGES = st.one_of(
    st.tuples(st.just("delta"), st.integers(min_value=-3, max_value=3)),
    st.tuples(st.just("value"), st.integers(min_value=MIN_INT64, max_value=MAX_INT64)),
)


# --------------------------------------------------------------------------- mutants


def _swap(old: str, new: str) -> Callable[[str], str]:
    def apply(source: str) -> str:
        if source.count(old) != 1:
            raise LookupError(f"mutation anchor {old!r} occurs {source.count(old)}x")
        return source.replace(old, new)

    return apply


def _both(first: Callable[[str], str], second: Callable[[str], str]) -> Callable[[str], str]:
    return lambda source: second(first(source))


NEVER = "if False:"
MUTANTS: dict[str, Callable[[str], str]] = {
    "identity": lambda source: source,
    "digest-skipped": _swap("        verify_digest(data, expected_sha256)\n", "        pass\n"),
    "digest-over-compressed": _swap(
        "        return cls(inflate(data), expected_sha256=expected_sha256)\n",
        "        verify_digest(data, expected_sha256)\n"
        "        raw = inflate(data)\n"
        "        return cls(raw, expected_sha256=hashlib.sha256(raw).hexdigest())\n",
    ),
    "block-slice-off-by-one": _swap("block.first_row,", "block.first_row + 1,"),
    "volume-on-price-scale": _swap(
        "volume=_amount(volume, spec.quantity_scale)", "volume=_amount(volume, spec.price_scale)"
    ),
    "quote-volume-on-quantity-scale": _swap(
        "quote_volume=_amount(quote, spec.quote_scale)",
        "quote_volume=_amount(quote, spec.quantity_scale)",
    ),
    "taker-buy-volume-on-quote-scale": _swap(
        "taker_buy_volume=_amount(buy, spec.quantity_scale)",
        "taker_buy_volume=_amount(buy, spec.quote_scale)",
    ),
    "taker-buy-quote-on-quantity-scale": _swap(
        "taker_buy_quote_volume=_amount(buy_quote, spec.quote_scale)",
        "taker_buy_quote_volume=_amount(buy_quote, spec.quantity_scale)",
    ),
    "alignment-unchecked": _swap("if open_ms % length:", NEVER),
    "close-time-unchecked": _swap("if close_ms != open_ms + length - 1:", NEVER),
    "sign-unchecked": _swap("if any(min(column(name)) < 0 for name in COLUMN_NAMES[2:]):", NEVER),
    "price-order-unchecked": _swap("if not all(ordered):", NEVER),
    "decimal-exponent-unchecked": _swap("if magnitude >= ceiling:", NEVER),
    "decimal-exponent-off-by-one": _swap("if magnitude >= ceiling:", "if magnitude > ceiling:"),
    "decimal-digits-unchecked": _swap(
        'if magnitude >= wide and len(str(magnitude).rstrip("0")) > DECIMAL_MAX_DIGITS:', NEVER
    ),
    "decimal-digits-untrimmed": _swap('len(str(magnitude).rstrip("0"))', "len(str(magnitude))"),
    "quote-bound-on-quantity-scale": _swap(
        "(spec.quote_scale, _QUOTE_COLUMNS)", "(spec.quantity_scale, _QUOTE_COLUMNS)"
    ),
    "bulk-decode": _swap(
        "        for block in self._header.day_blocks:\n",
        "        decoded = tuple(self.candle(index) for index in range(self._rows))\n"
        "        for block in self._header.day_blocks:\n",
    ),
    "canonical-skipped": _swap("if header.canonical_bytes() != header_bytes:", NEVER),
    "size-unchecked": _swap(
        "if len(data) != body + row_count * column_count * _INT64.size:", NEVER
    ),
    "index-unchecked": _swap("if derived_header(header.spec, open_times) != header:", NEVER),
    "order-unchecked": _swap(
        "if open_ms < 0 or (previous is not None and open_ms <= previous):", NEVER
    ),
    "magic-unchecked": _swap("            magic != MAGIC\n", "            False\n"),
    "header-bound-unchecked": _swap("if not 0 < header_size <= MAX_HEADER_BYTES:", NEVER),
    "length-unchecked": _swap(
        "if type(data) is not bytes or not _PREFIX.size <= len(data) <= MAX_CHUNK_BYTES:", NEVER
    ),
    "inflate-unbounded": _both(
        _swap("decoder.decompress(data, MAX_CHUNK_BYTES + 1)", "decoder.decompress(data)"),
        _swap(
            "        len(raw) > MAX_CHUNK_BYTES\n        or not decoder.eof\n",
            "        not decoder.eof\n",
        ),
    ),
    "tail-unchecked": _swap("        or decoder.unused_data\n", ""),
    "available-without-closing-ms": _swap(
        "available_ns=policy.candle(candle.close_time_ms),",
        "available_ns=candle.close_time_ms * NS_PER_MS + policy.see_ns,",
    ),
    "exchange-at-open": _swap(
        "exchange_ns=candle.close_time_ms * NS_PER_MS,",
        "exchange_ns=candle.open_time_ms * NS_PER_MS,",
    ),
    "foreign-block-admitted": _swap("if block not in self._header.day_blocks:", NEVER),
    "row-unbounded": _swap("if type(index) is not int or not 0 <= index < self._rows:", NEVER),
    "offset-unbounded": _swap(
        "if type(offset) is not int or not 0 <= offset < self.block.row_count:", NEVER
    ),
    "column-unchecked": _swap("if name not in COLUMN_NAMES:", NEVER),
    "source-ref-ignored": _swap("source_ref=source_ref,", "source_ref=spec.epoch_id,"),
}
ROW_CHECK_MUTANTS = (
    "alignment-unchecked",
    "close-time-unchecked",
    "sign-unchecked",
    "price-order-unchecked",
    "decimal-exponent-unchecked",
    "decimal-exponent-off-by-one",
    "decimal-digits-unchecked",
    "decimal-digits-untrimmed",
    "quote-bound-on-quantity-scale",
)
KILLS: dict[str, tuple[str, ...]] = {
    "equivalence": (
        "block-slice-off-by-one",
        "volume-on-price-scale",
        "quote-volume-on-quantity-scale",
        "taker-buy-volume-on-quote-scale",
        "taker-buy-quote-on-quantity-scale",
    ),
    "digest": ("digest-skipped",),
    "compressed-digest": ("digest-over-compressed", "digest-skipped"),
    "structure": (
        "length-unchecked",
        "magic-unchecked",
        "header-bound-unchecked",
        "size-unchecked",
        "canonical-skipped",
        "index-unchecked",
        "order-unchecked",
        *ROW_CHECK_MUTANTS,
    ),
    "same-acceptance": ROW_CHECK_MUTANTS,
    "laziness": ("bulk-decode",),
    "availability": ("available-without-closing-ms", "exchange-at-open"),
    "inflate": ("inflate-unbounded", "tail-unchecked"),
    "bounds": (
        "foreign-block-admitted",
        "row-unbounded",
        "offset-unbounded",
        "column-unchecked",
        "source-ref-ignored",
    ),
}


@cache
def _mutant_code(name: str) -> CodeType:
    return compile(MUTANTS[name](SOURCE), chunk_stream.__file__, "exec")


def mutant(name: str) -> ModuleType:
    """A fresh module from the reader's source with one mutation, compiled in memory."""
    module_name = "chunk_stream_mutant_" + "".join(c if c.isalnum() else "_" for c in name)
    module = ModuleType(module_name)
    sys.modules[module_name] = module
    try:
        exec(_mutant_code(name), module.__dict__)  # noqa: S102
    finally:
        del sys.modules[module_name]
    return module


def killed(control: Callable[..., None], names: tuple[str, ...], *args: object) -> None:
    """The real module and its unmutated copy keep the control GREEN; each mutant turns it RED."""
    control(chunk_stream, *args)
    control(mutant("identity"), *args)
    for name in names:
        with pytest.raises(AssertionError):
            control(mutant(name), *args)


def _outcome(action: Callable[[], object]) -> object:
    """The action's value, or the text of the refusal it actually raised."""
    try:
        return action()
    except (ValueError, struct.error) as error:
        return str(error)


def _open(module: ModuleType, data: bytes, expected: str) -> str:
    outcome = _outcome(lambda: module.ChunkStream(data, expected_sha256=expected))
    return outcome if isinstance(outcome, str) else ACCEPTED


def _open_compressed(module: ModuleType, data: bytes, expected: str) -> str:
    outcome = _outcome(lambda: module.ChunkStream.from_compressed(data, expected_sha256=expected))
    return outcome if isinstance(outcome, str) else ACCEPTED


# --------------------------------------------------------------------------- controls


def control_equivalence(module: ModuleType, raw: bytes) -> None:
    chunk = BarChunk.from_bytes(raw)
    assert _open(module, raw, chunk.digest()) == ACCEPTED
    reader = module.ChunkStream(raw, expected_sha256=chunk.digest())
    assert (reader.spec, reader.day_blocks, reader.gaps, reader.row_count) == (
        chunk.spec,
        chunk.day_blocks,
        chunk.gaps,
        len(chunk.bars),
    )
    rows = tuple(chunk.row_values(bar) for bar in chunk.bars)
    streamed = tuple(reader.iter_blocks())
    assert tuple(item.block for item in streamed) == chunk.day_blocks
    for item in streamed:
        first, count = item.block.first_row, item.block.row_count
        assert item.columns == tuple(zip(*rows[first : first + count], strict=True))
        assert all(type(value) is int for column in item.columns for value in column)
        assert tuple(item.row(offset) for offset in range(count)) == rows[first : first + count]
    assert tuple(reader.row(index) for index in range(len(rows))) == rows
    assert tuple(reader.candle(index) for index in range(len(rows))) == chunk.bars
    assert tuple(module.decode_bar(chunk.spec, row) for row in rows) == tuple(
        BarChunk._decode_bar(chunk.spec, row) for row in rows
    )


def control_digest(module: ModuleType, raw: bytes) -> None:
    body, rows = _body(raw)
    open_price = body + COLUMN_NAMES.index("open") * rows * INT64_BYTES
    assert _open(module, raw, _sha(raw)) == ACCEPTED
    cases = (
        ("manifest digest of other bytes", raw, HASH_A),
        ("magic byte", _flipped(raw, 0), _sha(raw)),
        ("header byte", _flipped(raw, PREFIX.size + 2), _sha(raw)),
        ("open price byte", _flipped(raw, open_price + 1), _sha(raw)),
        ("last column byte", _flipped(raw, len(raw) - 1), _sha(raw)),
    )
    for name, data, expected in cases:
        assert _open(module, data, expected) == DIGEST, name
    assert "64 lower-case hex characters" in _open(module, raw, _sha(raw).upper())


def control_compressed_digest(module: ModuleType, raw: bytes) -> None:
    compressed = zlib.compress(raw, 9)
    assert _sha(compressed) != _sha(raw)
    assert _open_compressed(module, compressed, _sha(raw)) == ACCEPTED
    reader = module.ChunkStream.from_compressed(compressed, expected_sha256=_sha(raw))
    assert reader.day_blocks == BarChunk.from_bytes(raw).day_blocks
    assert _open_compressed(module, compressed, _sha(compressed)) == DIGEST


def control_structure(module: ModuleType, raw: bytes) -> None:
    columns = len(COLUMN_NAMES)
    first_open = FIXED[0] * MINUTE_MS
    cases = (
        ("empty", b"", LENGTH),
        ("shorter than the prefix", b"not-a-chunk", LENGTH),
        ("empty header", PREFIX.pack(MAGIC, 0, columns, 1), HEADER_BOUND),
        ("header over bound", PREFIX.pack(MAGIC, MAX_HEADER_BYTES + 1, columns, 1), HEADER_BOUND),
        ("rows over bound", PREFIX.pack(MAGIC, 1, columns, MAX_CHUNK_ROWS + 1), FORMAT),
        ("column count", PREFIX.pack(MAGIC, 1, columns - 1, 1), FORMAT),
        ("magic", b"TRDBAR99" + raw[len(MAGIC) :], FORMAT),
        ("truncated", raw[:-1], SIZE),
        ("trailing data", raw + b"trailing", SIZE),
        ("noncanonical header", _noncanonical(raw), CANONICAL),
        ("day index tamper", _tampered_index(raw), INDEX),
        ("duplicate open time", _with_open_time(raw, 1, first_open), ORDER),
        ("negative open time", _with_open_time(raw, 0, -MINUTE_MS), ORDER),
        *_row_cases(),
    )
    for name, data, refusal in cases:
        assert _open(module, data, _sha(data)) == refusal, name


def control_same_acceptance(module: ModuleType, cases: tuple[bytes, ...]) -> None:
    """The reader accepts each byte string, under its own digest, exactly when from_bytes does."""
    for data in cases:
        assert (_open(module, data, _sha(data)) == ACCEPTED) == _bar_chunk_accepts(data)


def control_lazy(module: ModuleType, raw: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    decoded: list[int] = []
    original: Callable[[ChunkSpec, tuple[int, ...]], CandleData] = module.decode_bar

    def spy(spec: ChunkSpec, row: tuple[int, ...]) -> CandleData:
        decoded.append(row[0])
        return original(spec, row)

    monkeypatch.setattr(module, "decode_bar", spy)
    reader = module.ChunkStream(raw, expected_sha256=_sha(raw))
    blocks = reader.iter_blocks()
    first = next(blocks)
    assert decoded == []
    reader.candle(first.block.first_row)
    assert decoded == [first.column("open_time_ms")[0]]
    second = next(blocks)
    assert second.block == reader.day_blocks[1]
    assert decoded == [first.column("open_time_ms")[0]]


def control_availability(module: ModuleType, raw: bytes) -> None:
    reader = module.ChunkStream(raw, expected_sha256=_sha(raw))
    policy = AvailabilityPolicy(see_ns=SEE_NS)
    event = _outcome(lambda: reader.bar_closed(0, policy=policy, source_ref="chunk:x", seq=5))
    assert isinstance(event, BarClosed), event
    assert (event.exchange_ns, event.available_ns) == (GOLDEN_EXCHANGE_NS, GOLDEN_AVAILABLE_NS)
    assert (event.key, event.family, event.epoch_id, event.source_ref, event.seq) == (
        KEY,
        FAMILY,
        "epoch-1",
        "chunk:x",
        5,
    )
    assert event.candle == BarChunk.from_bytes(raw).bars[0]


def control_inflate(module: ModuleType, raw: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    compressed = zlib.compress(raw)
    assert _open_compressed(module, compressed, _sha(raw)) == ACCEPTED
    for name, data in (
        ("hidden tail", compressed + b"x"),
        ("second stream", compressed + zlib.compress(b"second stream")),
        ("truncated stream", compressed[:-1]),
    ):
        assert _open_compressed(module, data, _sha(raw)) == EXACTLY_ONCE, name
    assert _open_compressed(module, b"not zlib", _sha(raw)) == INVALID_ZLIB
    assert len(compressed) < len(raw) - 1
    monkeypatch.setattr(module, "MAX_CHUNK_BYTES", len(raw) - 1)
    assert _open_compressed(module, compressed, _sha(raw)) == EXACTLY_ONCE


def control_bounds(module: ModuleType, raw: bytes) -> None:
    reader = module.ChunkStream(raw, expected_sha256=_sha(raw))
    block = reader.day_blocks[0]
    foreign = DayBlock(
        day_start_ms=block.day_start_ms, first_row=block.first_row, row_count=block.row_count + 1
    )
    flag: object = True
    assert _outcome(lambda: reader.block_columns(foreign)) == FOREIGN_BLOCK
    assert _outcome(lambda: reader.row(-1)) == ROW
    assert _outcome(lambda: reader.row(flag)) == ROW
    assert _outcome(lambda: reader.row(reader.row_count)) == ROW
    first = reader.block_columns(block)
    assert _outcome(lambda: first.row(-1)) == OFFSET
    assert _outcome(lambda: first.row(block.row_count)) == OFFSET
    assert _outcome(lambda: first.column("vwap")) == COLUMN
    policy = AvailabilityPolicy(see_ns=0)
    refused = _outcome(lambda: reader.bar_closed(0, policy=policy, source_ref=b"ref", seq=0))
    assert "Input should be a valid string" in str(refused)


FORBIDDEN_CALLS = frozenset(
    {"open", "hash", "id", "print", "input", "float", "round", "eval", "exec", "__import__"}
)
EXPECTED_IMPORTS = frozenset(
    {
        "hashlib",
        "zlib",
        "collections.abc",
        "dataclasses",
        "decimal",
        "typing",
        "pydantic",
        "trader_domain.bar_chunk",
        "trader_domain.clock",
        "trader_domain.exchange_models",
        "trader_domain.replay_events",
        "trader_domain.risk_records",
    }
)


def control_purity(source: str) -> None:
    tree = ast.parse(source)
    imported: set[str] = set()
    clock_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            assert node.level == 0
            imported.add(node.module)
            if node.module == "trader_domain.clock":
                clock_names.update(alias.name for alias in node.names)
    assert imported == EXPECTED_IMPORTS
    assert clock_names == {"NS_PER_MS"}
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls & FORBIDDEN_CALLS, sorted(calls & FORBIDDEN_CALLS)


PURITY_MUTANTS = (
    _swap("import zlib\n", "import random\nimport zlib\n"),
    _swap("if hashlib.sha256(data).hexdigest() != expected:", "if str(hash(data)) != expected:"),
    _swap(
        "if block not in self._header.day_blocks:",
        "if id(block) not in map(id, self._header.day_blocks):",
    ),
    _swap(
        "from trader_domain.clock import NS_PER_MS\n",
        "from trader_domain.clock import NS_PER_MS, SystemClock\n",
    ),
)


# --------------------------------------------------------------------------- tests


def test_fixture_chunk_spans_two_day_blocks_with_one_gap_and_golden_times() -> None:
    chunk = BarChunk.from_bytes(_raw())
    assert [(b.day_start_ms, b.first_row, b.row_count) for b in chunk.day_blocks] == [
        (0, 0, 2),
        (DAY_MS, 2, 2),
    ]
    assert [(gap.start_ms, gap.end_ms) for gap in chunk.gaps] == [
        ((DAY_MINUTES - 2) * MINUTE_MS, (DAY_MINUTES - 1) * MINUTE_MS)
    ]
    close_ms = chunk.bars[0].close_time_ms
    assert close_ms == (FIXED[0] + 1) * MINUTE_MS - 1
    assert close_ms * 1_000_000 == GOLDEN_EXCHANGE_NS
    assert (close_ms + 1) * 1_000_000 + SEE_NS == GOLDEN_AVAILABLE_NS


@given(chunks())
@settings(max_examples=40)
def test_streamed_blocks_and_on_demand_bars_equal_bar_chunk_from_bytes(chunk: BarChunk) -> None:
    control_equivalence(chunk_stream, chunk.canonical_bytes())


def test_equivalence_control_turns_red_on_a_block_slice_or_scale_swap() -> None:
    raw = _raw()
    spec = BarChunk.from_bytes(raw).spec
    assert len({spec.price_scale, spec.quantity_scale, spec.quote_scale}) == 3
    killed(control_equivalence, KILLS["equivalence"], raw)


def test_row_case_fixtures_qualify_against_bar_chunk_from_bytes() -> None:
    assert _assemble(_spec(), _rows_of(_raw())) == _raw()
    for name, data, outcome in _row_cases():
        assert _bar_chunk_accepts(data) == (outcome == ACCEPTED), name


def test_reader_and_from_bytes_accept_the_same_row_cases() -> None:
    cases = tuple(data for _, data, _ in _row_cases())
    killed(control_same_acceptance, KILLS["same-acceptance"], cases)


@given(
    chunks(),
    st.integers(min_value=0, max_value=len(COLUMN_NAMES) - 1),
    st.integers(min_value=0, max_value=MAX_CHUNK_ROWS),
    CELL_CHANGES,
)
@settings(max_examples=60)
def test_reader_accepts_a_changed_cell_exactly_when_from_bytes_does(
    chunk: BarChunk, column: int, row: int, change: tuple[str, int]
) -> None:
    raw = chunk.canonical_bytes()
    body, rows = _body(raw)
    index = row % rows
    (old,) = struct.unpack_from("<q", raw, body + (column * rows + index) * INT64_BYTES)
    kind, amount = change
    value = old + amount if kind == "delta" else amount
    control_same_acceptance(chunk_stream, (_overwritten(raw, column, index, value),))


def test_digest_mismatch_and_any_flipped_byte_refuse_before_the_first_block() -> None:
    killed(control_digest, KILLS["digest"], _raw())


def test_compressed_entry_checks_the_digest_of_the_uncompressed_bytes() -> None:
    killed(control_compressed_digest, KILLS["compressed-digest"], _raw())


def test_prefix_size_trailing_noncanonical_header_and_index_refusals() -> None:
    killed(control_structure, KILLS["structure"], _raw())


def test_reader_and_one_block_decode_no_candle_and_untouched_rows_stay_undecoded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    killed(control_lazy, KILLS["laziness"], _raw(), monkeypatch)


def test_bar_closed_availability_golden_is_close_plus_one_ms_plus_see() -> None:
    killed(control_availability, KILLS["availability"], _raw())


def test_zlib_actual_output_bound_tail_second_stream_and_truncation_are_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    killed(control_inflate, KILLS["inflate"], _raw(), monkeypatch)


def test_foreign_block_row_offset_column_and_source_ref_are_refused() -> None:
    killed(control_bounds, KILLS["bounds"], _raw())


def test_reader_module_stays_pure_l0() -> None:
    control_purity(SOURCE)
    for transform in PURITY_MUTANTS:
        with pytest.raises(AssertionError):
            control_purity(transform(SOURCE))


def test_every_registered_mutant_changes_and_compiles_the_source() -> None:
    for name, transform in MUTANTS.items():
        assert (transform(SOURCE) == SOURCE) == (name == "identity"), name
        assert _mutant_code(name).co_filename == chunk_stream.__file__, name


def test_every_mutant_is_registered_against_a_control() -> None:
    registered = [name for names in KILLS.values() for name in names]
    assert set(registered) == set(MUTANTS) - {"identity"}
