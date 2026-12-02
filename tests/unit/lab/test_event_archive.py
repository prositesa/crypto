"""Documented-column synthetic CSV -> original events -> real immutable files.

These fixtures are converted test data, not a claim of captured exchange files,
complete historical coverage, strategy performance or runtime qualification.
"""

import errno
import hashlib
import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.lab import FAMILY, HASH_A, KEY
from trader.adapters.binance.archive_paths import ArchiveKind, parse_archive_path
from trader.adapters.binance.parse_archive import (
    AGG_TRADE_HEADER,
    ArchiveCSVSchema,
    iter_archive_lines,
    parse_archive_csv,
)
from trader.adapters.binance.parsing import ParseFailure
from trader.labdata.chunk_store import ChunkStore
from trader_domain.contract_family import ContractVenue
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile
from trader_domain.event_archive import (
    EncodedEventArchive,
    encode_event_archive,
    iter_event_archive,
)
from trader_domain.replay_events import AggTradePrint, AvailabilityPolicy
from trader_domain.venues import InstrumentKey
from trader_lab.event_archive import EventArchiveReader

CSV = (
    b"Aggregate tradeId,Price,Quantity,First tradeId,Last tradeId,Timestamp,"
    b"Was the buyer the maker\n"
    b"26129,100.25,0.5,27781,27781,1000,true\n"
    b"26130,101.50,0.75,27782,27782,1001,false\n"
)
ARCHIVE = parse_archive_path(
    "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-1970-01.zip"
)
SCHEMA = ArchiveCSVSchema(
    ArchiveKind.AGG_TRADES,
    AGG_TRADE_HEADER,
    "synthetic documented aggregate-trade columns; not a capture",
)


def _noop() -> None:
    pass


def _trades() -> tuple[AggTradePrint, AggTradePrint]:
    first, second = parse_archive_csv(
        CSV,
        archive=ARCHIVE,
        schema=SCHEMA,
        family=FAMILY,
        epoch_id="archive-epoch",
        policy=AvailabilityPolicy(see_ns=17),
    )
    assert isinstance(first, AggTradePrint)
    assert isinstance(second, AggTradePrint)
    return first, second


def _source() -> ManifestFile:
    return ManifestFile(
        name="converted/documented-aggTrades.csv",
        sha256=hashlib.sha256(CSV).hexdigest(),
        size_bytes=len(CSV),
        epoch_ids=("archive-epoch",),
        start_ns=0,
        end_ns=2_000_000_000,
    )


def _encoded() -> EncodedEventArchive:
    return encode_event_archive(
        _source(),
        _trades(),
        max_bytes=4096,
        max_line_bytes=2048,
        max_events=4,
        checkpoint=_noop,
    )


def _normalized(data: bytes, *, end_ns: int = 2_000_000_000) -> ManifestFile:
    digest = hashlib.sha256(data).hexdigest()
    return ManifestFile(
        name="events/" + digest + ".jsonl",
        sha256=digest,
        size_bytes=len(data),
        epoch_ids=("archive-epoch",),
        start_ns=0,
        end_ns=end_ns,
    )


def _manifest(
    normalized: ManifestFile,
    *,
    source: ManifestFile | None = None,
    key: InstrumentKey = KEY,
    listed_to_ns: int | None = None,
) -> DataManifest:
    files = (normalized,) if source is None else (source, normalized)
    return DataManifest(
        epochs=(
            InstrumentEpoch(
                key=key,
                family=FAMILY,
                epoch_id="archive-epoch",
                listed_from_ns=0,
                listed_to_ns=listed_to_ns,
                contract_multiplier=Decimal(1),
                source_ref="synthetic listing record",
                source_sha256=HASH_A,
            ),
        ),
        files=tuple(sorted(files, key=lambda item: item.name)),
        universes=(),
        labels=(),
    )


def _reader(
    root: Path,
    manifest: DataManifest,
    *,
    max_file_bytes: int = 4096,
    max_line_bytes: int = 2048,
    max_events: int = 4,
    checkpoint: Callable[[], None] = _noop,
) -> EventArchiveReader:
    return EventArchiveReader(
        root,
        manifest,
        cache_bytes=8192,
        max_file_bytes=max_file_bytes,
        max_line_bytes=max_line_bytes,
        max_events=max_events,
        checkpoint=checkpoint,
    )


def test_original_csv_trade_identity_survives_publication_restart_and_cache(
    tmp_path: Path,
) -> None:
    encoded = _encoded()
    store = ChunkStore(tmp_path)
    origin_digest = store.put_events(encoded)
    path = tmp_path / encoded.normalized.name
    assert path.read_bytes() == encoded.data
    assert not path.with_suffix(".jsonl.pending").exists()
    assert encoded.source == _source()
    assert encoded.row_count == 2
    origin_bytes = (tmp_path / "imports" / (origin_digest + ".json")).read_bytes()
    assert hashlib.sha256(origin_bytes).hexdigest() == origin_digest
    origin = json.loads(origin_bytes)
    assert origin["format"] == "P12_EVENT_ARCHIVE_V1"
    assert origin["source"] == _source().model_dump(mode="json")
    assert origin["normalized"] == encoded.normalized.model_dump(mode="json")
    assert origin["row_count"] == 2
    assert encoded.normalized.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = _manifest(encoded.normalized, source=encoded.source)
    # A new reader obtains the actual durable file, rather than a producer's buffer.
    reader = _reader(tmp_path, manifest)
    events = tuple(reader.events(encoded.normalized))
    assert tuple(
        (
            event.trade_id,
            event.seq,
            event.exchange_ns,
            event.available_ns,
            event.price,
            event.quantity,
            event.buyer_maker,
        )
        for event in events
        if isinstance(event, AggTradePrint)
    ) == (
        ("26129", 26129, 1_000_000_000, 1_000_000_017, Decimal("100.25"), Decimal("0.5"), True),
        ("26130", 26130, 1_001_000_000, 1_001_000_017, Decimal("101.50"), Decimal("0.75"), False),
    )
    assert all(event.key == KEY and event.family is FAMILY for event in events)
    assert events == _trades()
    path.unlink()
    assert tuple(reader.events(encoded.normalized)) == events
    with pytest.raises(FileNotFoundError):
        tuple(_reader(tmp_path, manifest).events(encoded.normalized))


def test_publication_is_idempotent_and_never_overwrites_different_existing_bytes(
    tmp_path: Path,
) -> None:
    encoded = _encoded()
    store = ChunkStore(tmp_path)
    store.put_events(encoded)
    store.put_events(encoded)
    path = tmp_path / encoded.normalized.name
    assert tuple((tmp_path / "events").iterdir()) == (path,)
    path.write_bytes(b"different existing bytes")
    with pytest.raises(ValueError, match="different bytes"):
        store.put_events(encoded)
    assert path.read_bytes() == b"different existing bytes"
    assert not path.with_suffix(".jsonl.pending").exists()


def test_publication_preserves_another_writers_pending_file(tmp_path: Path) -> None:
    encoded = _encoded()
    store = ChunkStore(tmp_path)
    final = tmp_path / encoded.normalized.name
    pending = final.with_suffix(".jsonl.pending")
    pending.write_bytes(b"another unfinished publication")
    with pytest.raises(FileExistsError):
        store.put_events(encoded)
    assert pending.read_bytes() == b"another unfinished publication"
    assert not final.exists()


def test_digest_is_checked_before_parsing_invalid_rows(tmp_path: Path) -> None:
    encoded = _encoded()
    manifest = _manifest(encoded.normalized)
    path = tmp_path / encoded.normalized.name
    path.parent.mkdir()
    path.write_bytes(b"!" * len(encoded.data))
    with pytest.raises(ValueError, match="digest"):
        _reader(tmp_path, manifest).events(encoded.normalized)
    with pytest.raises(ValueError, match="manifest bytes"):
        next(
            iter_event_archive(
                path.read_bytes(),
                encoded.normalized,
                manifest,
                max_line_bytes=2048,
                max_events=4,
                checkpoint=_noop,
            )
        )


def test_unlisted_files_are_rejected_before_any_filesystem_access(tmp_path: Path) -> None:
    encoded = _encoded()
    unlisted = _normalized(b"unlisted\n")
    reader = _reader(tmp_path / "absent-root", _manifest(encoded.normalized))
    with pytest.raises(ValueError, match="registered"):
        reader.events(unlisted)
    assert not (tmp_path / "absent-root").exists()


@pytest.mark.parametrize("redirect", ["directory", "file"])
def test_reader_never_follows_a_symlink_component(tmp_path: Path, redirect: str) -> None:
    encoded = _encoded()
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    external = outside / Path(encoded.normalized.name).name
    external.write_bytes(encoded.data)
    if redirect == "directory":
        (root / "events").symlink_to(outside, target_is_directory=True)
    else:
        (root / "events").mkdir()
        (root / encoded.normalized.name).symlink_to(external)
    with pytest.raises(OSError, match=r"Too many levels|Not a directory") as caught:
        _reader(root, _manifest(encoded.normalized)).events(encoded.normalized)
    assert caught.value.errno in (errno.ELOOP, errno.ENOTDIR)
    assert external.read_bytes() == encoded.data


@pytest.mark.parametrize("bound", ["file", "line", "events"])
def test_actual_file_line_and_event_allocations_are_enforced(tmp_path: Path, bound: str) -> None:
    encoded = _encoded()
    ChunkStore(tmp_path).put_events(encoded)
    manifest = _manifest(encoded.normalized)
    if bound == "file":
        with pytest.raises(ValueError, match="admission"):
            _reader(tmp_path, manifest, max_file_bytes=1).events(encoded.normalized)
    elif bound == "line":
        iterator = _reader(tmp_path, manifest, max_line_bytes=1).events(encoded.normalized)
        with pytest.raises(ValueError, match="row"):
            next(iterator)
    else:
        iterator = _reader(tmp_path, manifest, max_events=1).events(encoded.normalized)
        assert next(iterator) == _trades()[0]
        with pytest.raises(ValueError, match="row"):
            next(iterator)


@pytest.mark.parametrize("tail", ["duplicate", "reversed", "invalid", "truncated"])
def test_late_bad_or_unordered_rows_raise_after_the_actual_prefix(tail: str) -> None:
    first, second = _trades()
    first_line, second_line = first.canonical_bytes() + b"\n", second.canonical_bytes() + b"\n"
    if tail == "duplicate":
        data = first_line + first_line
    elif tail == "reversed":
        data = second_line + first_line
    elif tail == "invalid":
        data = first_line + b"{not-json}\n"
    else:
        data = first_line + second_line[:-1]
    source = _normalized(data)
    iterator = iter_event_archive(
        data, source, _manifest(source), max_line_bytes=2048, max_events=4, checkpoint=_noop
    )
    prefix = [next(iterator)]
    assert prefix == [second if tail == "reversed" else first]
    with pytest.raises(ValueError, match=r"replay order|not JSON|incomplete"):
        next(iterator)
    assert len(prefix) == 1


@pytest.mark.parametrize("scope", ["epoch", "instrument", "delisted", "file-interval"])
def test_registered_instrument_and_half_open_time_boundaries_are_retained(scope: str) -> None:
    encoded = _encoded()
    data = encoded.data
    if scope == "epoch":
        event = AggTradePrint.model_validate(
            {**_trades()[0].model_dump(), "epoch_id": "unlisted-epoch"}
        )
        data = event.canonical_bytes() + b"\n"
    source = (
        _normalized(data, end_ns=1_001_000_000) if scope == "file-interval" else _normalized(data)
    )
    manifest = _manifest(
        source,
        key=InstrumentKey(ContractVenue.USD_M, "ETHUSDT") if scope == "instrument" else KEY,
        listed_to_ns=1_001_000_000 if scope == "delisted" else None,
    )
    iterator = iter_event_archive(
        data, source, manifest, max_line_bytes=2048, max_events=4, checkpoint=_noop
    )
    if scope not in ("epoch", "instrument"):
        assert next(iterator) == _trades()[0]
    with pytest.raises(ValueError, match="epoch, interval"):
        next(iterator)


def test_rows_must_use_the_original_canonical_event_codec() -> None:
    data = json.dumps(json.loads(_trades()[0].canonical_bytes())).encode() + b"\n"
    source = _normalized(data)
    with pytest.raises(ValueError, match="canonical ReplayEvent"):
        next(
            iter_event_archive(
                data, source, _manifest(source), max_line_bytes=2048, max_events=4, checkpoint=_noop
            )
        )


def test_cancellation_propagates_without_losing_the_delivered_prefix(tmp_path: Path) -> None:
    encoded = _encoded()
    ChunkStore(tmp_path).put_events(encoded)
    cancelled = False

    def checkpoint() -> None:
        if cancelled:
            raise InterruptedError("caller cancelled this read")

    iterator = _reader(tmp_path, _manifest(encoded.normalized), checkpoint=checkpoint).events(
        encoded.normalized
    )
    prefix = [next(iterator)]
    cancelled = True
    with pytest.raises(InterruptedError, match="caller cancelled"):
        next(iterator)
    assert prefix == [_trades()[0]]
    assert (tmp_path / encoded.normalized.name).read_bytes() == encoded.data


def test_a_late_original_csv_failure_never_publishes_a_partial_event_file(tmp_path: Path) -> None:
    store = ChunkStore(tmp_path)
    rows = iter_archive_lines(
        [*CSV.decode().splitlines(keepends=True)[:2], "malformed\n"],
        archive=ARCHIVE,
        schema=SCHEMA,
        family=FAMILY,
        epoch_id="archive-epoch",
        policy=AvailabilityPolicy(see_ns=17),
    )
    with pytest.raises(ParseFailure, match="column_count"):
        store.put_events(
            encode_event_archive(
                _source(), rows, max_bytes=4096, max_line_bytes=2048, max_events=4, checkpoint=_noop
            )
        )
    assert tuple((tmp_path / "events").iterdir()) == ()


@pytest.mark.parametrize(
    ("byte_limit", "line_limit", "event_limit"), [(1, 2048, 4), (4096, 1, 4), (4096, 2048, 1)]
)
def test_encoding_exceeding_admission_does_not_publish_a_prefix(
    tmp_path: Path, byte_limit: int, line_limit: int, event_limit: int
) -> None:
    store = ChunkStore(tmp_path)
    with pytest.raises(ValueError, match="allocation"):
        store.put_events(
            encode_event_archive(
                _source(),
                _trades(),
                max_bytes=byte_limit,
                max_line_bytes=line_limit,
                max_events=event_limit,
                checkpoint=_noop,
            )
        )
    assert tuple((tmp_path / "events").iterdir()) == ()


def test_empty_input_cannot_become_a_completed_archive() -> None:
    with pytest.raises(ValueError, match="actual market events"):
        encode_event_archive(
            _source(), (), max_bytes=4096, max_line_bytes=2048, max_events=4, checkpoint=_noop
        )
    source = _normalized(b"")
    with pytest.raises(ValueError, match="actual market events"):
        next(
            iter_event_archive(
                b"", source, _manifest(source), max_line_bytes=2048, max_events=4, checkpoint=_noop
            )
        )
