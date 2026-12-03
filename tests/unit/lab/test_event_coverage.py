"""Real original parsers/publication with synthetic inputs; no financial ACK claim."""

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.lab.test_event_archive import (
    _encoded,
    _manifest,
    _normalized,
    _reader,
    _trades,
)
from tests.unit.lab.test_recorded_batches import (
    _archive_witness,
    _instrument,
    _matched_recording,
    _reconcile,
)
from trader.labdata.chunk_store import ChunkStore
from trader.labdata.recorded_batches import RecordedBatch, encode_recorded_batch
from trader_domain import event_archive as codec
from trader_domain.canonical_json import canonical_bytes
from trader_domain.data_manifest import DataManifest
from trader_domain.event_archive import EncodedEventArchive
from trader_domain.market_quality import DataState
from trader_domain.recorded_source import RecordedGap
from trader_domain.replay_events import ReplayEvent, event_order_key, parse_event


def _noop() -> None:
    pass


def _encode(batch: RecordedBatch) -> EncodedEventArchive:
    return encode_recorded_batch(
        batch,
        max_bytes=8192,
        max_association_bytes=8192,
        max_line_bytes=2048,
        max_events=8,
        checkpoint=_noop,
    )


def _registered(archive: EncodedEventArchive) -> DataManifest:
    files = (archive.source, archive.normalized, archive.record_manifest())
    return DataManifest(
        epochs=(_instrument().epoch,),
        files=tuple(sorted(files, key=lambda item: item.name)),
        universes=(),
        labels=(),
    )


def test_verified_window_facts_survive_original_publication_and_reopen(tmp_path: Path) -> None:
    evidence, bar = _archive_witness()
    batch = _reconcile(_matched_recording(), evidence, (bar,))
    archive = _encode(batch)
    association = archive.association
    assert association is not None
    files = tuple(
        sorted(
            (batch.source, *batch.coverage_sources, archive.normalized, archive.record_manifest()),
            key=lambda item: item.name,
        )
    )
    manifest = DataManifest(epochs=evidence.epochs, files=files, universes=(), labels=())
    digest = ChunkStore(tmp_path).put_events(archive)
    assert archive.record_manifest().name == "imports/" + digest + ".json"
    assert (tmp_path / archive.record_manifest().name).read_bytes() == archive.record_bytes()
    with _reader(tmp_path, manifest, max_file_bytes=8192) as reader:
        stream = reader.events(archive.normalized, association=archive.record_manifest())
        assert tuple(stream) == batch.replay_events()
        receipt = stream.snapshot()
    assert receipt.kind == "SOURCE_READ_ONLY"
    assert receipt.end == "EOF"
    assert receipt.association == association
    assert association.quality is DataState.FRESH
    assert association.covered_intervals == batch.covered_intervals
    assert association.coverage_sources == batch.coverage_sources
    assert association.coverage_manifest_hash == evidence.data_manifest_hash
    assert receipt.manifest_sha256 == manifest.data_manifest_hash
    assert receipt.manifest_sha256 != association.coverage_manifest_hash
    assert receipt.parsed == receipt.returned
    assert receipt.parsed.sha256 == archive.normalized.sha256
    assert receipt.verified_bytes == len(archive.data)
    assert not receipt.local_cleanup_pending


def test_bare_encoder_keeps_original_association_bytes_exactly() -> None:
    archive = _encoded()
    expected = canonical_bytes(
        {
            "format": "P12_EVENT_ARCHIVE_V1",
            "source": archive.source.model_dump(mode="json"),
            "normalized": archive.normalized.model_dump(mode="json"),
            "row_count": 2,
        }
    )
    assert archive.association is None
    assert archive.record_bytes() == expected
    assert archive.record_manifest().sha256 == hashlib.sha256(expected).hexdigest()


def test_unknown_and_open_host_clock_gap_are_retained_without_exchange_conversion() -> None:
    batch = _matched_recording()
    gap = RecordedGap(101, None, 113, "actual-test-connection", ("BTCUSDT",), 109)
    batch = replace(batch, gaps=(gap,), issues=("COVERAGE_NOT_PROVEN",))
    archive = _encode(batch)
    association = archive.association
    assert association is not None
    assert association.gaps == (gap,)
    assert association.gaps[0].to_ns is None
    assert association.quality is DataState.UNKNOWN
    assert association.issues == ("COVERAGE_NOT_PROVEN",)
    assert association.covered_intervals == ()
    changed = _encode(replace(batch, gaps=(replace(gap, received_ns=114),)))
    assert changed.normalized == archive.normalized
    assert changed.record_manifest().sha256 != archive.record_manifest().sha256


def test_metadata_is_in_the_original_manifest_merkle_root() -> None:
    batch = _matched_recording()
    archive = _encode(batch)
    changed = _encode(replace(batch, issues=("ADDITIONAL_ORIGINAL_MISSING_FACT",)))
    assert changed.normalized == archive.normalized
    assert _registered(archive).data_manifest_hash != _registered(changed).data_manifest_hash


def test_full_prefix_is_not_eof_until_original_iterator_reaches_its_end(tmp_path: Path) -> None:
    archive = _encoded()
    ChunkStore(tmp_path).put_events(archive)
    with _reader(tmp_path, _manifest(archive.normalized)) as reader:
        stream = reader.events(archive.normalized)
        first = next(stream)
        prefix = stream.snapshot()
        assert prefix.end == "OPEN"
        assert prefix.parsed == prefix.returned
        assert prefix.returned.event_count == 1
        assert prefix.returned.first_order_key == event_order_key(first)
        assert prefix.returned.sha256 == hashlib.sha256(first.canonical_bytes() + b"\n").hexdigest()
        assert next(stream) == _trades()[1]
        assert stream.snapshot().end == "OPEN"
        assert stream.snapshot().returned.byte_offset == len(archive.data)
        stream.close()
        closed = stream.snapshot()
    assert closed.end == "CLOSED"
    assert closed.returned.event_count == 2
    assert not closed.local_cleanup_pending


def test_close_before_first_next_retains_verified_file_and_empty_prefix(tmp_path: Path) -> None:
    archive = _encoded()
    ChunkStore(tmp_path).put_events(archive)
    with _reader(tmp_path, _manifest(archive.normalized)) as reader:
        stream = reader.events(archive.normalized)
        stream.close()
        receipt = stream.snapshot()
    assert receipt.end == "CLOSED"
    assert receipt.verified_sha256 == archive.normalized.sha256
    assert receipt.parsed.event_count == receipt.returned.event_count == 0
    assert receipt.parsed.first_order_key is None
    assert receipt.parsed.sha256 == hashlib.sha256(b"").hexdigest()


def test_parser_deadline_retains_parsed_but_not_returned_second_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = _encoded()
    ChunkStore(tmp_path).put_events(archive)
    parsed = 0

    def parse_with_deadline(raw: bytes) -> ReplayEvent:
        nonlocal parsed
        event = parse_event(raw)
        parsed += 1
        return event

    def checkpoint() -> None:
        if parsed == 2:
            raise TimeoutError("original deadline expired after parsing")

    monkeypatch.setattr(codec, "parse_event", parse_with_deadline)
    with _reader(tmp_path, _manifest(archive.normalized), checkpoint=checkpoint) as reader:
        stream = reader.events(archive.normalized)
        first = next(stream)
        with pytest.raises(TimeoutError, match="after parsing"):
            next(stream)
        receipt = stream.snapshot()
    assert receipt.end == "FAILED"
    assert receipt.error_type == "TimeoutError"
    assert receipt.parsed.event_count == 2
    assert receipt.parsed.sha256 == archive.normalized.sha256
    assert receipt.returned.event_count == 1
    assert receipt.returned.byte_offset == len(first.canonical_bytes()) + 1
    assert receipt.returned.max_exchange_ns == first.exchange_ns
    assert receipt.returned.max_available_ns == first.available_ns
    assert not receipt.local_cleanup_pending


def test_malformed_late_row_retains_only_original_valid_prefix(tmp_path: Path) -> None:
    first = _trades()[0]
    raw = first.canonical_bytes() + b"\n{}\n"
    normalized = _normalized(raw)
    path = tmp_path / normalized.name
    path.parent.mkdir()
    path.write_bytes(raw)
    with _reader(tmp_path, _manifest(normalized)) as reader:
        stream = reader.events(normalized)
        assert next(stream) == first
        with pytest.raises(ValueError, match="kind"):
            next(stream)
        receipt = stream.snapshot()
    assert receipt.end == "FAILED"
    assert receipt.parsed == receipt.returned
    assert receipt.returned.event_count == 1
    assert receipt.returned.byte_offset < receipt.verified_bytes
    assert receipt.parsed.sha256 != receipt.verified_sha256


def test_registered_association_row_count_mismatch_is_failed_not_eof(tmp_path: Path) -> None:
    archive = _encode(_matched_recording())
    assert archive.association is not None
    archive = replace(archive, association=archive.association.model_copy(update={"row_count": 3}))
    ChunkStore(tmp_path).put_events(archive)
    with _reader(tmp_path, _registered(archive), max_file_bytes=8192) as reader:
        stream = reader.events(archive.normalized, association=archive.record_manifest())
        assert next(stream) == _matched_recording().replay_events()[0]
        assert next(stream) == _matched_recording().replay_events()[1]
        with pytest.raises(ValueError, match="count differs"):
            next(stream)
        receipt = stream.snapshot()
    assert receipt.end == "FAILED"
    assert receipt.parsed.event_count == receipt.returned.event_count == 2


def test_association_requires_registered_bytes_and_exact_normalized_binding(tmp_path: Path) -> None:
    archive = _encode(_matched_recording())
    ChunkStore(tmp_path).put_events(archive)
    manifest = DataManifest(
        epochs=(_instrument().epoch,), files=(archive.normalized,), universes=(), labels=()
    )
    with (
        _reader(tmp_path, manifest, max_file_bytes=8192) as reader,
        pytest.raises(ValueError, match="registered event files"),
    ):
        reader.events(archive.normalized, association=archive.record_manifest())
    assert archive.association is not None
    wrong = replace(
        archive,
        association=archive.association.model_copy(update={"normalized": _encoded().normalized}),
    )
    ChunkStore(tmp_path).put_events(wrong)
    with (
        _reader(tmp_path, _registered(wrong), max_file_bytes=8192) as reader,
        pytest.raises(ValueError, match="association differs"),
    ):
        reader.events(wrong.normalized, association=wrong.record_manifest())


def test_cleanup_failure_keeps_original_parser_error_and_actual_local_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = _encoded()
    ChunkStore(tmp_path).put_events(archive)
    reader = _reader(tmp_path, _manifest(archive.normalized))
    stream = reader.events(archive.normalized)
    assert next(stream) == _trades()[0]

    def fail_parse(_raw: bytes) -> ReplayEvent:
        raise TimeoutError("actual parser deadline")

    def fail_release(_stream: object) -> None:
        raise OSError("injected local release failure")

    monkeypatch.setattr(codec, "parse_event", fail_parse)
    monkeypatch.setattr(stream, "_release", fail_release)
    with pytest.raises(TimeoutError, match="actual parser deadline") as failure:
        next(stream)
    receipt = stream.snapshot()
    assert receipt.end == "FAILED"
    assert receipt.error_type == "TimeoutError"
    assert receipt.cleanup_error_type == "OSError"
    assert receipt.local_cleanup_pending
    assert any("cleanup also failed" in note for note in failure.value.__notes__)
    with pytest.raises(RuntimeError, match="release remains unresolved"):
        reader.close()


@pytest.mark.parametrize("bound", [0, True, 1])
def test_metadata_has_an_independent_positive_caller_allocation(bound: int) -> None:
    with pytest.raises(ValueError, match=r"positive native integers|metadata allocation"):
        encode_recorded_batch(
            _matched_recording(),
            max_bytes=8192,
            max_association_bytes=bound,
            max_line_bytes=2048,
            max_events=8,
            checkpoint=_noop,
        )


def test_legacy_association_without_coverage_roundtrips_through_the_original_reader(
    tmp_path: Path,
) -> None:
    archive = _encoded()
    ChunkStore(tmp_path).put_events(archive)
    original = _manifest(archive.normalized, source=archive.source)
    manifest = DataManifest(
        epochs=original.epochs,
        files=tuple(
            sorted((*original.files, archive.record_manifest()), key=lambda item: item.name)
        ),
        universes=(),
        labels=(),
    )
    with _reader(tmp_path, manifest) as reader:
        stream = reader.events(archive.normalized, association=archive.record_manifest())
        assert tuple(stream) == _trades()
        receipt = stream.snapshot()
    assert receipt.end == "EOF"
    assert receipt.association is not None
    assert receipt.association.quality is None
    assert receipt.association.covered_intervals == ()
    assert receipt.association.coverage_manifest_hash is None
