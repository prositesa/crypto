"""BT11 streaming chunk reader controls on synthetic BT2 chunks; each control has a RED mutant."""

import hashlib
import json
import struct
import zlib
from collections.abc import Callable, Iterator
from dataclasses import replace
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import trader_domain.chunk_stream as stream_module
from tests.unit.lab import HASH_A, KEY, make_candle
from trader_domain.bar_chunk import BarChunk, ChunkSpec, _Header
from trader_domain.candles import CandleKind, CandleSource, Timeframe
from trader_domain.chunk_stream import ChunkStream, inflate, verify_digest
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily
from trader_domain.replay_events import AvailabilityPolicy, CandleData

MINUTE_MS = 60_000
DAY_MINUTES = 1440
SEE_NS = 250_000_000
PREFIX = struct.Struct("<8sIIQ")


def _spec() -> ChunkSpec:
    return ChunkSpec(
        key=KEY,
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id="epoch-1",
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        price_scale=Decimal("0.01"),
        quantity_scale=Decimal("0.001"),
        quote_scale=Decimal("0.001"),
    )


def _bar(minute: int, shift: int = 0) -> CandleData:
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


# Two days, one gap: rows 0..1 on day 0, rows 2..3 on day 1.
FIXED = (DAY_MINUTES - 3, DAY_MINUTES - 1, DAY_MINUTES, DAY_MINUTES + 1)


def _raw() -> bytes:
    return _chunk(FIXED).canonical_bytes()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _streamed_matches(chunk: BarChunk, reader: ChunkStream) -> bool:
    rows = tuple(chunk.row_values(bar) for bar in chunk.bars)
    for block in reader.iter_blocks():
        expected = rows[block.block.first_row : block.block.first_row + block.block.row_count]
        if block.columns != tuple(zip(*expected, strict=True)):
            return False
    return all(reader.row(index) == row for index, row in enumerate(rows))


minute_lists = st.tuples(
    st.integers(min_value=0, max_value=3 * DAY_MINUTES),
    st.lists(st.integers(min_value=1, max_value=DAY_MINUTES + 7), min_size=0, max_size=12),
).map(lambda pair: tuple(pair[0] + sum(pair[1][:index]) for index in range(len(pair[1]) + 1)))


@given(minute_lists)
@settings(max_examples=40, deadline=None)
def test_streamed_blocks_and_on_demand_bars_equal_bar_chunk_from_bytes(
    minutes: tuple[int, ...],
) -> None:
    raw = _chunk(minutes).canonical_bytes()
    chunk = BarChunk.from_bytes(raw)
    reader = ChunkStream.from_bytes(raw, expected_sha256=chunk.digest())
    assert reader.spec == chunk.spec
    assert reader.day_blocks == chunk.day_blocks
    assert reader.gaps == chunk.gaps
    assert reader.row_count == len(chunk.bars)
    assert _streamed_matches(chunk, reader)
    assert tuple(reader.candle(index) for index in range(reader.row_count)) == chunk.bars


def test_block_slice_off_by_one_mutant_breaks_equivalence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _raw()
    chunk = BarChunk.from_bytes(raw)
    assert _streamed_matches(chunk, ChunkStream.from_bytes(raw, expected_sha256=_sha(raw)))
    original = stream_module.column_slice

    def shifted(body: int, rows: int, column: int, first: int, count: int) -> tuple[int, int]:
        start, stop = original(body, rows, column, first, count)
        return start + 8, stop + 8

    reader = ChunkStream.from_bytes(raw, expected_sha256=_sha(raw))
    monkeypatch.setattr(stream_module, "column_slice", shifted)
    assert not _streamed_matches(chunk, reader)


def _refusal(data: bytes, expected: str) -> str | None:
    try:
        ChunkStream.from_bytes(data, expected_sha256=expected)
    except ValueError as error:
        return str(error)
    return None


def _flipped(raw: bytes, offset: int) -> bytes:
    changed = bytearray(raw)
    changed[offset] ^= 0x01
    return bytes(changed)


def _digest_cases(raw: bytes) -> tuple[tuple[bytes, str], ...]:
    _, header_size, _, rows = PREFIX.unpack_from(raw)
    open_price_column = PREFIX.size + header_size + 2 * rows * 8
    return (
        (raw, HASH_A),
        (_flipped(raw, PREFIX.size + 2), _sha(raw)),
        (_flipped(raw, open_price_column + 1), _sha(raw)),
        (_flipped(raw, 0), _sha(raw)),
    )


def test_digest_mismatch_and_any_flipped_byte_refuse_before_the_first_block() -> None:
    raw = _raw()
    for data, expected in _digest_cases(raw):
        assert _refusal(data, expected) == (
            "chunk digest does not match its expected manifest digest"
        )


def test_skipped_digest_mutant_lets_a_flipped_column_byte_through(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _raw()
    column_flip, expected = _digest_cases(raw)[2]
    assert _refusal(column_flip, expected) is not None
    monkeypatch.setattr(stream_module, "verify_digest", lambda _data, _expected: None)
    assert _refusal(column_flip, expected) is None


def test_compressed_entry_checks_the_uncompressed_digest() -> None:
    raw = _raw()
    compressed = zlib.compress(raw, 9)
    reader = ChunkStream.from_compressed(compressed, expected_sha256=_sha(raw))
    assert reader.day_blocks == BarChunk.from_bytes(raw).day_blocks
    with pytest.raises(ValueError, match="digest"):
        ChunkStream.from_compressed(compressed, expected_sha256=_sha(compressed))


def test_digest_over_compressed_bytes_mutant_refuses_the_manifest_digest() -> None:
    raw = _raw()
    compressed = zlib.compress(raw, 9)

    def mutant(data: bytes, *, expected_sha256: str) -> ChunkStream:
        verify_digest(data, expected_sha256)
        restored = inflate(data)
        return ChunkStream.from_bytes(restored, expected_sha256=_sha(restored))

    with pytest.raises(ValueError, match="digest"):
        mutant(compressed, expected_sha256=_sha(raw))
    assert ChunkStream.from_compressed(compressed, expected_sha256=_sha(raw)).row_count == len(
        FIXED
    )


def _noncanonical(raw: bytes) -> bytes:
    _, header_size, columns, rows = PREFIX.unpack_from(raw)
    header = raw[PREFIX.size : PREFIX.size + header_size]
    spaced = json.dumps(json.loads(header), indent=1).encode("utf-8")
    assert spaced != header
    return (
        PREFIX.pack(b"TRDBAR01", len(spaced), columns, rows)
        + spaced
        + raw[PREFIX.size + header_size :]
    )


def test_truncation_trailing_data_and_noncanonical_header_are_refused() -> None:
    raw = _raw()
    for data in (raw[:-1], raw + b"trailing"):
        assert _refusal(data, _sha(data)) == (
            "declared chunk size must equal actual bytes, without trailing data"
        )
    spaced = _noncanonical(raw)
    assert _refusal(spaced, _sha(spaced)) == "chunk header must be its canonical JSON"
    tampered = raw.replace(b'"first_row":2', b'"first_row":1')
    assert tampered != raw
    assert _refusal(tampered, _sha(tampered)) == (
        "chunk day index and gap list must match actual bar columns"
    )


def test_skipped_header_canonicality_mutant_accepts_a_noncanonical_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spaced = _noncanonical(_raw())
    assert _refusal(spaced, _sha(spaced)) is not None
    monkeypatch.setattr(stream_module, "canonical_header", _Header.from_bytes)
    assert _refusal(spaced, _sha(spaced)) is None


def _decodes_while_reading_first_block(
    monkeypatch: pytest.MonkeyPatch, build: Callable[[bytes, str], ChunkStream]
) -> int:
    calls: list[int] = []
    original = stream_module.decode_bar

    def spy(spec: ChunkSpec, row: tuple[int, ...]) -> CandleData:
        calls.append(row[0])
        return original(spec, row)

    monkeypatch.setattr(stream_module, "decode_bar", spy)
    raw = _raw()
    reader = build(raw, _sha(raw))
    blocks: Iterator[object] = reader.iter_blocks()
    next(blocks)
    return len(calls)


def _honest(raw: bytes, expected: str) -> ChunkStream:
    return ChunkStream.from_bytes(raw, expected_sha256=expected)


def _bulk(raw: bytes, expected: str) -> ChunkStream:
    reader = ChunkStream.from_bytes(raw, expected_sha256=expected)
    _ = tuple(reader.candle(index) for index in range(reader.row_count))
    return reader


def test_reader_and_first_block_decode_no_candle_and_one_row_decodes_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _decodes_while_reading_first_block(monkeypatch, _honest) == 0
    calls: list[int] = []
    original = stream_module.decode_bar

    def spy(spec: ChunkSpec, row: tuple[int, ...]) -> CandleData:
        calls.append(row[0])
        return original(spec, row)

    monkeypatch.setattr(stream_module, "decode_bar", spy)
    raw = _raw()
    ChunkStream.from_bytes(raw, expected_sha256=_sha(raw)).candle(2)
    assert calls == [FIXED[2] * MINUTE_MS]


def test_bulk_decode_mutant_is_seen_by_the_decode_spy(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _decodes_while_reading_first_block(monkeypatch, _bulk) == len(FIXED)


def _availability(policy: AvailabilityPolicy) -> tuple[int, int]:
    raw = _raw()
    reader = ChunkStream.from_bytes(raw, expected_sha256=_sha(raw))
    event = reader.bar_closed(0, policy=policy, source_ref="chunk:fixture", seq=5)
    assert event.candle == BarChunk.from_bytes(raw).bars[0]
    assert (event.family, event.epoch_id, event.seq) == (
        ContractFamily.CRYPTO_PERPETUAL,
        "epoch-1",
        5,
    )
    return event.exchange_ns, event.available_ns


def test_bar_closed_availability_golden_is_close_plus_one_ms_plus_see() -> None:
    close_ms = (FIXED[0] + 1) * MINUTE_MS - 1
    golden = (close_ms * NS_PER_MS, (close_ms + 1) * NS_PER_MS + SEE_NS)
    assert golden == (86_279_999_000_000, 86_280_250_000_000)
    assert _availability(AvailabilityPolicy(see_ns=SEE_NS)) == golden


def test_availability_without_the_closing_millisecond_mutant_misses_the_golden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        AvailabilityPolicy,
        "candle",
        lambda self, close_ms: close_ms * NS_PER_MS + self.see_ns,
    )
    assert _availability(AvailabilityPolicy(see_ns=SEE_NS))[1] != 86_280_250_000_000


def test_zlib_actual_output_bound_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = _raw()
    compressed = zlib.compress(raw)
    monkeypatch.setattr(stream_module, "MAX_CHUNK_BYTES", len(raw) - 1)
    assert len(compressed) < len(raw) - 1
    with pytest.raises(ValueError, match="actual output bound"):
        ChunkStream.from_compressed(compressed, expected_sha256=_sha(raw))


def test_unbounded_inflate_mutant_does_not_raise_the_output_bound_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _raw()
    compressed = zlib.compress(raw)
    monkeypatch.setattr(stream_module, "MAX_CHUNK_BYTES", len(raw) - 1)
    monkeypatch.setattr(stream_module, "inflate", zlib.decompress)
    with pytest.raises(ValueError, match="invalid canonical chunk byte length") as caught:
        ChunkStream.from_compressed(compressed, expected_sha256=_sha(raw))
    assert "actual output bound" not in str(caught.value)


@pytest.mark.parametrize("suffix", [b"x", zlib.compress(b"second stream")])
def test_zlib_tail_second_stream_or_truncation_never_passes(suffix: bytes) -> None:
    raw = _raw()
    compressed = zlib.compress(raw)
    for data in (compressed + suffix, compressed[:-1]):
        with pytest.raises(ValueError, match="exactly once"):
            ChunkStream.from_compressed(data, expected_sha256=_sha(raw))


def test_foreign_block_row_and_source_ref_are_refused() -> None:
    raw = _raw()
    reader = ChunkStream.from_bytes(raw, expected_sha256=_sha(raw))
    block = reader.day_blocks[0]
    with pytest.raises(ValueError, match="actual index"):
        reader.block_columns(block.model_copy(update={"row_count": 3}))
    with pytest.raises(ValueError, match="inside the chunk"):
        reader.row(len(FIXED))
    with pytest.raises(ValueError, match="inside its actual day block"):
        reader.block_columns(block).row(block.row_count)
    foreign_ref: object = b"chunk:fixture"
    with pytest.raises(ValueError, match="string"):
        reader.bar_closed(0, policy=AvailabilityPolicy(see_ns=0), source_ref=foreign_ref, seq=0)  # type: ignore[arg-type]
