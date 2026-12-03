"""Real local ZIP -> import -> durable chunk/manifest -> replay -> sealed delivery."""

from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.lab import HASH_A, make_job
from tests.unit.lab.test_importer import EPOCH, KIND, _parser, _policy, _rig, _spec
from trader.labdata.chunk_store import ChunkStore
from trader.labdata.importer import (
    ArchiveImporter,
    DiskUsage,
    ImportDone,
    ImportPorts,
    ImportTarget,
    KindUsage,
)
from trader_domain.data_manifest import DataManifest, InstrumentEpoch
from trader_domain.lab_records import TrialRecord
from trader_domain.lab_spec import JobSpec
from trader_domain.replay_events import AvailabilityPolicy
from trader_domain.replay_merge import ReplayClock, ReplayLoop
from trader_lab.archive import ArchiveReader, ChunkCatalog, StoredChunk, read_local_file
from trader_lab.bundle import JobBundle, decode_bundle, write_bundle


def test_actual_local_files_survive_import_and_replay_into_a_durable_sealed_result(
    tmp_path: Path,
) -> None:
    rig = _rig()
    raw, derived, deliveries = (tmp_path / name for name in ("raw", "derived", "deliveries"))
    for directory in (raw, derived, deliveries):
        directory.mkdir()
    for name, data in rig.raw_before.items():
        path = raw / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    store = ChunkStore(derived)
    importer = ArchiveImporter(
        rig.plan,
        _policy(),
        ImportPorts(
            read_local=lambda name, bound: read_local_file(raw, name, bound),
            parse_rows=_parser,
            target_for=lambda _file: ImportTarget(spec=_spec(), disk_kind=KIND),
            sink=store,
            disk_usage=lambda: DiskUsage(
                total_bytes=0, kinds=(KindUsage(kind=KIND, used_bytes=0),)
            ),
            data_quality_alarm=lambda: False,
            loop_lag_p99_ns=lambda: 0,
        ),
    )
    outcomes = importer.run()
    records = tuple(row.record for row in outcomes if isinstance(row, ImportDone))
    assert len(records) == 2
    for name, data in rig.raw_before.items():
        assert read_local_file(raw, name, len(data)) == data
    spec = _spec()
    manifest = DataManifest(
        epochs=(
            InstrumentEpoch(
                key=spec.key,
                family=spec.family,
                epoch_id=EPOCH,
                listed_from_ns=0,
                listed_to_ns=None,
                contract_multiplier=Decimal(1),
                source_ref="synthetic fixture instruments",
                source_sha256=HASH_A,
            ),
        ),
        files=tuple(
            sorted(
                (file for row in records for file in (row.manifest_file, row.chunk_file)),
                key=lambda file: file.name,
            )
        ),
        universes=(),
        labels=(),
    )
    catalog = ChunkCatalog(
        data_manifest_hash=manifest.data_manifest_hash,
        chunks=tuple(
            StoredChunk(
                source_name=row.relative_path,
                chunk_sha256=row.chunk_digest,
                stored_bytes=row.chunk_stored_bytes,
                epoch_id=EPOCH,
            )
            for row in records
        ),
    )
    reader = ArchiveReader(derived / "chunks", manifest, catalog, cache_bytes=134_217_728)
    replay = ReplayLoop(
        tuple(reader.bars(row, AvailabilityPolicy(see_ns=150_000_000)) for row in catalog.chunks),
        ReplayClock(0),
    )
    events = tuple(replay)
    assert len(events) == 4
    assert tuple(event.available_ns for event in events) == (
        60_150_000_000,
        120_150_000_000,
        2_678_460_150_000_000,
        2_678_520_150_000_000,
    )
    # This path produces data, not qualifying strategy statistics. Missing
    # statistics stays INSUFFICIENT_DATA across the real delivery boundary.
    original = make_job()
    job = JobSpec.model_validate(
        {
            **original.model_dump(),
            "context": {
                **original.context.model_dump(),
                "data_manifest_hash": manifest.data_manifest_hash,
            },
        }
    )
    result = TrialRecord(
        experiment_ref=job.experiment.experiment_ref,
        trial_ref=job.trial_ref,
        sequence=0,
        context=job.context,
        job_sha256=job.digest(),
        outcome="INSUFFICIENT_DATA",
    )
    bundle = JobBundle.build(job, (result,))
    path = write_bundle(deliveries, bundle, max_bytes=100_000)
    assert decode_bundle(path.read_bytes(), max_bytes=100_000, max_records=1) == bundle
    assert len(tuple((derived / "imports").glob("*.json"))) == 2
    # Restart/idempotence uses the durable files; no second record/version.
    ChunkStore(derived)
    assert importer.run() == outcomes
    assert len(tuple((derived / "imports").glob("*.json"))) == 2


def test_a_pending_file_is_preserved_and_never_published_by_another_writer(tmp_path: Path) -> None:
    store = ChunkStore(tmp_path)
    pending = tmp_path / "chunks" / (HASH_A + ".zlib.pending")
    pending.write_bytes(b"another unfinished writer")
    with pytest.raises(FileExistsError):
        store.put_chunk(HASH_A, b"new bytes")
    assert pending.read_bytes() == b"another unfinished writer"
    assert tuple((tmp_path / "imports").iterdir()) == ()


def test_publication_never_overwrites_an_existing_different_file(tmp_path: Path) -> None:
    store = ChunkStore(tmp_path)
    store.put_chunk(HASH_A, b"first encoding")
    with pytest.raises(ValueError, match="different bytes"):
        store.put_chunk(HASH_A, b"second encoding")
    assert (tmp_path / "chunks" / (HASH_A + ".zlib")).read_bytes() == b"first encoding"
    assert not (tmp_path / "chunks" / (HASH_A + ".zlib.pending")).exists()
