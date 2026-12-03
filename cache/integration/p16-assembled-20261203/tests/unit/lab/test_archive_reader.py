"""Actual file reads and manifest-bound, first-job-read chunk verification."""

import zlib
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.lab import FAMILY, HASH_A, KEY, make_candle
from trader_domain.bar_chunk import BarChunk, ChunkSpec
from trader_domain.candles import CandleKind, CandleSource, Timeframe
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile
from trader_domain.replay_events import AvailabilityPolicy, CandleData
from trader_lab.archive import ArchiveReader, ChunkCatalog, StoredChunk, read_local_file


def _inputs() -> tuple[bytes, DataManifest, ChunkCatalog]:
    chunk = BarChunk(
        spec=ChunkSpec(
            key=KEY,
            family=FAMILY,
            epoch_id="epoch-1",
            timeframe=Timeframe.M1,
            kind=CandleKind.TRADE,
            source=CandleSource.REST,
            price_scale=Decimal("0.01"),
            quantity_scale=Decimal("0.001"),
            quote_scale=Decimal("0.01"),
        ),
        bars=(CandleData.from_candle(make_candle()),),
    )
    raw = chunk.canonical_bytes()
    stored = zlib.compress(raw)
    # Chunk digest is an existing producer result, not an expected money value.
    digest = chunk.digest()
    epoch = InstrumentEpoch(
        key=KEY,
        family=FAMILY,
        epoch_id="epoch-1",
        listed_from_ns=0,
        listed_to_ns=None,
        contract_multiplier=Decimal(1),
        source_ref="synthetic",
        source_sha256=HASH_A,
    )
    source = ManifestFile(
        name="raw/source.zip",
        sha256=HASH_A,
        size_bytes=1,
        epoch_ids=("epoch-1",),
        start_ns=0,
        end_ns=60_000_000_000,
    )
    normalized = ManifestFile(
        name="chunks/" + digest + ".bar",
        sha256=digest,
        size_bytes=len(raw),
        epoch_ids=("epoch-1",),
        start_ns=0,
        end_ns=60_000_000_000,
    )
    manifest = DataManifest(
        epochs=(epoch,),
        files=(normalized, source),
        universes=(),
        labels=(),
    )
    catalog = ChunkCatalog(
        data_manifest_hash=manifest.data_manifest_hash,
        chunks=(
            StoredChunk(
                source_name=source.name,
                chunk_sha256=digest,
                stored_bytes=len(stored),
                epoch_id="epoch-1",
            ),
        ),
    )
    return stored, manifest, catalog


def test_manifest_chunk_is_read_once_per_job_and_replayed_at_availability(tmp_path: Path) -> None:
    data, manifest, catalog = _inputs()
    row = catalog.chunks[0]
    path = tmp_path / (row.chunk_sha256 + ".zlib")
    path.write_bytes(data)
    reader = ArchiveReader(tmp_path, manifest, catalog, cache_bytes=67_108_864)
    stream = reader.chunk(row)
    path.unlink()
    assert reader.chunk(row) is stream
    (event,) = reader.bars(row, AvailabilityPolicy(see_ns=250_000_000))
    assert event.candle.close == Decimal(101)
    assert event.exchange_ns == 59_999_000_000
    assert event.available_ns == 60_250_000_000


def test_catalog_cannot_replay_normalized_bytes_missing_from_manifest(tmp_path: Path) -> None:
    _, manifest, catalog = _inputs()
    source_only = DataManifest(
        epochs=manifest.epochs,
        files=(manifest.files[1],),
        universes=(),
        labels=(),
    )
    changed = ChunkCatalog(data_manifest_hash=source_only.data_manifest_hash, chunks=catalog.chunks)
    with pytest.raises(ValueError, match="manifest-listed"):
        ArchiveReader(tmp_path, source_only, changed, cache_bytes=67_108_864)


@pytest.mark.parametrize("data", [b"truncated", zlib.compress(b"another canonical input")])
def test_truncated_or_corrupt_chunks_are_refused(tmp_path: Path, data: bytes) -> None:
    _, manifest, catalog = _inputs()
    row = catalog.chunks[0]
    (tmp_path / (row.chunk_sha256 + ".zlib")).write_bytes(data)
    with pytest.raises(ValueError, match=r"truncated|digest|zlib"):
        ArchiveReader(tmp_path, manifest, catalog, cache_bytes=67_108_864).chunk(row)


@pytest.mark.parametrize("name", ["../outside.zip", "/outside.zip", "a/../b", "a//b", "a\\b"])
def test_path_escape_is_refused_before_open(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError, match="relative"):
        read_local_file(tmp_path, name, 100)


def test_symlink_components_and_special_files_are_refused(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "data.zip").write_bytes(b"outside")
    root = tmp_path / "root"
    root.mkdir()
    (root / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(OSError, match=r"directory|symbolic"):
        read_local_file(root, "link/data.zip", 100)
    (root / "file.zip").symlink_to(outside / "data.zip")
    with pytest.raises(OSError, match="symbolic"):
        read_local_file(root, "file.zip", 100)
    with pytest.raises(ValueError, match="regular"):
        read_local_file(tmp_path, "outside", 100)


def test_read_bound_refuses_oversized_regular_file(tmp_path: Path) -> None:
    (tmp_path / "data.zip").write_bytes(b"12345")
    with pytest.raises(ValueError, match="bounded"):
        read_local_file(tmp_path, "data.zip", 4)
