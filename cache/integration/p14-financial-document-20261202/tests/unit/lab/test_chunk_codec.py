"""BT2 binary/scale/gap/actual-inflate witnesses on synthetic closed bars only."""

import hashlib
import struct
import zlib
from dataclasses import replace
from decimal import Decimal, localcontext
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from tests.unit.lab import FAMILY, KEY, make_candle
from trader_domain.bar_chunk import (
    COLUMN_NAMES,
    DAY_MS,
    MAGIC,
    MAX_CHUNK_ROWS,
    MAX_HEADER_BYTES,
    BarChunk,
    ChunkSpec,
)
from trader_domain.candles import CandleKind, CandleSource, Timeframe
from trader_domain.replay_events import CandleData

MINUTE_MS = 60_000
GOLDEN_UNCOMPRESSED_SHA256 = "e09284ff1f0f30951b6b833c50bdcd57bdebcf8d4d641420ad03a1c67077f1f3"


def _spec() -> ChunkSpec:
    return ChunkSpec(
        key=KEY,
        family=FAMILY,
        epoch_id="epoch-1",
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        price_scale=Decimal("0.01"),
        quantity_scale=Decimal("0.001"),
        quote_scale=Decimal("0.001"),
    )


def _bar(index: int) -> CandleData:
    return CandleData.from_candle(
        replace(
            make_candle(), open_time_ms=index * MINUTE_MS, close_time_ms=(index + 1) * MINUTE_MS - 1
        )
    )


def _chunk() -> BarChunk:
    return BarChunk(spec=_spec(), bars=(_bar(0), _bar(2)))


def test_canonical_little_endian_column_bytes_have_independent_literal_digest() -> None:
    chunk = _chunk()
    raw = chunk.canonical_bytes()
    assert chunk.digest() == GOLDEN_UNCOMPRESSED_SHA256
    magic, header_len, columns, count = struct.unpack_from("<8sIIQ", raw)
    assert (magic, columns, count) == (MAGIC, len(COLUMN_NAMES), 2)
    body = struct.calcsize("<8sIIQ") + header_len
    assert struct.unpack_from("<qq", raw, body) == (0, 120_000)
    assert BarChunk.from_bytes(raw) == chunk
    assert chunk.gaps[0].start_ms == MINUTE_MS
    assert chunk.gaps[0].end_ms == 2 * MINUTE_MS


@given(st.integers(min_value=1, max_value=12), st.integers(min_value=0, max_value=5))
@settings(max_examples=25)
def test_codec_round_trip_and_digest_are_independent_of_storage_compression(
    count: int, gap: int
) -> None:
    chunk = BarChunk(spec=_spec(), bars=tuple(_bar(index * (gap + 1)) for index in range(count)))
    assert BarChunk.from_bytes(chunk.canonical_bytes()) == chunk
    for level in (1, 9):
        compressed = chunk.compressed(level=level)
        assert BarChunk.from_compressed(compressed) == chunk
        assert hashlib.sha256(zlib.decompress(compressed)).hexdigest() == chunk.digest()


def test_uncompressed_digest_does_not_change_at_zlib_levels_one_or_nine() -> None:
    chunk = _chunk()
    assert (
        hashlib.sha256(zlib.decompress(chunk.compressed(level=1))).hexdigest()
        == GOLDEN_UNCOMPRESSED_SHA256
    )
    assert (
        hashlib.sha256(zlib.decompress(chunk.compressed(level=9))).hexdigest()
        == GOLDEN_UNCOMPRESSED_SHA256
    )


def test_day_block_index_and_gap_list_are_derived_from_actual_bar_times() -> None:
    last_day_index = DAY_MS // MINUTE_MS - 1
    chunk = BarChunk(spec=_spec(), bars=(_bar(last_day_index), _bar(last_day_index + 1)))
    assert tuple(block.day_start_ms for block in chunk.day_blocks) == (0, DAY_MS)
    assert tuple(block.first_row for block in chunk.day_blocks) == (0, 1)
    assert chunk.gaps == ()


@pytest.mark.parametrize(
    "changes",
    [
        {"price_scale": Decimal(0)},
        {"quantity_scale": 0.001},
        {"quote_scale": Decimal("NaN")},
        {"kind": CandleKind.PREMIUM},
    ],
)
def test_invalid_unknown_or_float_scales_never_normalize(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ChunkSpec.model_validate(_spec().model_copy(update=changes))


def test_off_grid_and_int64_overflow_reject_without_rounding_or_clipping() -> None:
    off = ChunkSpec.model_validate(_spec().model_copy(update={"price_scale": Decimal("0.03")}))
    tiny = ChunkSpec.model_validate(_spec().model_copy(update={"price_scale": Decimal("1e-30")}))
    for spec in (off, tiny):
        with pytest.raises(ValueError, match=r"scale|int64"):
            BarChunk(spec=spec, bars=(_bar(0),)).canonical_bytes()


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"not-a-chunk",
        struct.pack("<8sIIQ", MAGIC, 0, len(COLUMN_NAMES), 1),
        struct.pack("<8sIIQ", MAGIC, MAX_HEADER_BYTES + 1, len(COLUMN_NAMES), 1),
        struct.pack("<8sIIQ", MAGIC, 1, len(COLUMN_NAMES), MAX_CHUNK_ROWS + 1),
    ],
)
def test_malformed_declared_sizes_reject_before_allocating_rows(raw: bytes) -> None:
    with pytest.raises(ValueError, match=r"chunk|format"):
        BarChunk.from_bytes(raw)


def test_truncated_trailing_and_wrong_column_count_cannot_be_decoded() -> None:
    raw = _chunk().canonical_bytes()
    wrong_columns = bytearray(raw)
    struct.pack_into("<I", wrong_columns, 12, len(COLUMN_NAMES) - 1)
    for data in (raw[:-1], raw + b"trailing", bytes(wrong_columns)):
        with pytest.raises(ValueError, match=r"size|columns"):
            BarChunk.from_bytes(data)


def test_header_day_index_tamper_is_rejected_even_with_valid_json_and_byte_count() -> None:
    raw = _chunk().canonical_bytes()
    changed = raw.replace(b'"first_row":0', b'"first_row":1')
    assert len(changed) == len(raw)
    with pytest.raises(ValueError, match="day index"):
        BarChunk.from_bytes(changed)


@pytest.mark.parametrize("suffix", [b"x", zlib.compress(b"second stream")])
def test_zlib_hidden_tail_or_second_stream_never_passes(suffix: bytes) -> None:
    with pytest.raises(ValueError, match="exactly once"):
        BarChunk.from_compressed(_chunk().compressed() + suffix)


def test_truncated_zlib_and_wrong_magic_are_refused() -> None:
    with pytest.raises(ValueError, match="exactly once"):
        BarChunk.from_compressed(_chunk().compressed()[:-1])
    raw = _chunk().canonical_bytes()
    with pytest.raises(ValueError, match="format"):
        BarChunk.from_bytes(b"TRDBAR99" + raw[len(MAGIC) :])


def test_actual_inflate_is_bounded_not_just_the_declared_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _chunk().canonical_bytes()
    monkeypatch.setattr("trader_domain.bar_chunk.MAX_CHUNK_BYTES", len(raw) - 1)
    compressed = zlib.compress(raw)
    assert len(compressed) < len(raw) - 1
    with pytest.raises(ValueError, match="actual output bound"):
        BarChunk.from_compressed(compressed)


def test_decimal_context_cannot_round_grid_decoding() -> None:
    chunk = _chunk()
    with localcontext() as context:
        context.prec = 2
        decoded = BarChunk.from_bytes(chunk.canonical_bytes())
    assert decoded == chunk
    assert decoded.bars[0].close == Decimal(101)


def test_duplicate_or_foreign_series_bars_are_refused_without_reordering() -> None:
    with pytest.raises(ValidationError, match="increasing"):
        BarChunk(spec=_spec(), bars=(_bar(0), _bar(0)))
    foreign = CandleData.from_candle(replace(make_candle(), symbol="ETHUSDT"))
    with pytest.raises(ValidationError, match="actual instrument"):
        BarChunk(spec=_spec(), bars=(foreign,))
