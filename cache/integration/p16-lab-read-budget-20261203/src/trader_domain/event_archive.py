"""Bounded normalized market-event files using the original ReplayEvent codec.

Core's existing archive/recorder parsers supply the events. This format adds only
canonical JSONL framing; it does not infer trades, clocks, coverage or source trust.
"""

import hashlib
from collections.abc import Callable, Generator, Iterable
from dataclasses import dataclass

from trader_domain.canonical_json import canonical_bytes
from trader_domain.data_manifest import DataManifest, ManifestFile
from trader_domain.replay_events import ReplayEvent, event_order_key, parse_event


def require_bound(value: int) -> None:
    if type(value) is not int or value <= 0:
        raise ValueError("event archive allocations are explicit positive native integers")


@dataclass(frozen=True, slots=True)
class EncodedEventArchive:
    source: ManifestFile
    normalized: ManifestFile
    data: bytes
    row_count: int

    def record_bytes(self) -> bytes:
        """Retain the actual source/derived-file association beside publication."""
        return canonical_bytes(
            {
                "format": "P12_EVENT_ARCHIVE_V1",
                "source": self.source.model_dump(mode="json"),
                "normalized": self.normalized.model_dump(mode="json"),
                "row_count": self.row_count,
            }
        )


def encode_event_archive(
    source: ManifestFile,
    events: Iterable[ReplayEvent],
    *,
    max_bytes: int,
    max_line_bytes: int,
    max_events: int,
    checkpoint: Callable[[], None],
) -> EncodedEventArchive:
    """Frame actual parser outputs; publish only after this finite input completes."""
    for bound in (max_bytes, max_line_bytes, max_events):
        require_bound(bound)
    data = bytearray()
    count, previous = 0, None
    for event in events:
        checkpoint()
        key = event_order_key(event)
        if previous is not None and key <= previous:
            raise ValueError("event archive inputs retain strict original replay order")
        if event.epoch_id not in source.epoch_ids or not (
            source.start_ns <= event.exchange_ns < source.end_ns
        ):
            raise ValueError("actual events belong to their original source epochs and interval")
        line = event.canonical_bytes() + b"\n"
        if count >= max_events or len(line) > max_line_bytes or len(data) + len(line) > max_bytes:
            raise ValueError("event archive exceeded its admitted allocation")
        data.extend(line)
        count += 1
        previous = key
    checkpoint()
    if not count:
        raise ValueError("an event archive contains actual market events")
    raw = bytes(data)
    digest = hashlib.sha256(raw).hexdigest()
    normalized = ManifestFile(
        name="events/" + digest + ".jsonl",
        sha256=digest,
        size_bytes=len(raw),
        epoch_ids=source.epoch_ids,
        start_ns=source.start_ns,
        end_ns=source.end_ns,
    )
    checkpoint()
    return EncodedEventArchive(source, normalized, raw, count)


def iter_event_archive(
    data: bytes,
    source: ManifestFile,
    manifest: DataManifest,
    *,
    max_line_bytes: int,
    max_events: int,
    checkpoint: Callable[[], None],
) -> Generator[ReplayEvent]:
    """Digest before parsing, then one original typed event at a time.

    A malformed late row raises; it never makes a completed/eligible file out of
    the already delivered prefix. The caller retains that prefix on job failure.
    """
    require_bound(max_line_bytes)
    require_bound(max_events)
    checkpoint()
    if source not in manifest.files or not manifest.verify_file(source.name, data):
        raise ValueError("event file differs from the registered manifest bytes")
    checkpoint()
    epochs = {epoch.epoch_id: epoch for epoch in manifest.epochs}
    offset, count, previous = 0, 0, None
    while offset < len(data):
        checkpoint()
        end = data.find(b"\n", offset, offset + max_line_bytes)
        if end < 0 or count >= max_events:
            raise ValueError("event archive has an incomplete or allocation-exceeding row")
        raw = data[offset:end]
        event = parse_event(raw)
        if event.canonical_bytes() != raw:
            raise ValueError("event archive rows retain exact canonical ReplayEvent bytes")
        key = event_order_key(event)
        epoch = epochs.get(event.epoch_id)
        if (
            epoch is None
            or event.epoch_id not in source.epoch_ids
            or event.key != epoch.key
            or event.family is not epoch.family
            or not epoch.listed_at(event.exchange_ns)
            or not source.start_ns <= event.exchange_ns < source.end_ns
            or (previous is not None and key <= previous)
        ):
            raise ValueError("event archive violates its actual epoch, interval or replay order")
        previous, offset, count = key, end + 1, count + 1
        checkpoint()
        yield event
    checkpoint()
    if not count:
        raise ValueError("an event archive contains actual market events")
