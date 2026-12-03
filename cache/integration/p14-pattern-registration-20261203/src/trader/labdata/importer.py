"""BT5 local archive import: verify, normalise, publish chunk, append manifest row.

Owner document: .cache/p12-design/PLAN.md section 4.2 (labdata/importer.py), section 4.7
Integrity, BT5, its closing simplification and ARCHIVE-ROOT-HISTORY-20261201.

Every effect is INJECTED (AR-P-12-LABDATA forbids ``trader.adapters``, network, process,
SQLite and configuration imports here): a bounded local reader, the row parser, the
chunk/record sink, disk-use reader, per-file target and pause signals. The composition root
supplies a reader confined to ``/history/archive``. This module opens no file, socket or
clock, and has no download or raw-file deletion port.

Order per file, each step refusing the file by a typed reason:
1. pause signals (hub data-quality alarm, core loop-lag p99) give a typed PAUSE outcome;
2. membership in the deployed worker's manifest, including the listed file version;
3. the local ``.CHECKSUM`` sibling and data file, each read with its listed size as the
   byte bound, refused when truncated or oversized;
4. sha256 of the local bytes against the one-line ``.CHECKSUM`` that names this file;
5. exactly one zip member, the expected CSV, decoded as UTF-8 without BOM;
6. the injected parser's rows, one homogeneous BarChunk of the injected target series;
7. the disk budget (total cap and the target kind's sub-cap) BEFORE any sink write;
8. the sink atomically publishes the chunk before appending its manifest record (source
   sha256, chunk digest). A failed chunk publication never appends a record.

A refused file publishes no chunk or record. The raw ZIP and checksum stay on the archive.
A republished file (new LastModified and bytes) is a different plan record and gives a new
record; the sink is append-only and old chunks stay for old runs.
"""

import hashlib
import io
import re
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Final, Literal, Protocol, Self

from pydantic import Field, StrictInt, model_validator

from trader.labdata.plan import (
    DATA_SUFFIX,
    MAX_CHECKSUM_BYTES,
    ArchiveManifest,
    ManifestIndex,
    PlanFile,
    PositiveBytes,
    UtcMilliseconds,
)
from trader_domain.bar_chunk import DEFAULT_COMPRESSION_LEVEL, BarChunk, ChunkSpec
from trader_domain.clock import NS_PER_MS
from trader_domain.data_manifest import ManifestFile
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.replay_events import BarClosed, ReplayEvent
from trader_domain.risk_records import Sha256Hex

CSV_SUFFIX: Final = ".csv"
_UTF8_BOM: Final = b"\xef\xbb\xbf"
_CHECKSUM_LINE: Final = re.compile(rb"([0-9a-f]{64})  ([^\r\n]+)\n?")
_ENCRYPTED_FLAG: Final = 0x1
_SUPPORTED_COMPRESSION: Final = frozenset({zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED})

NonNegativeBytes = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
PositiveNanoseconds = Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]


class RefusalReason(StrEnum):
    NOT_IN_MANIFEST = "NOT_IN_MANIFEST"
    FILE_OVER_CAP = "FILE_OVER_CAP"
    READ_RESULT_TYPE = "READ_RESULT_TYPE"
    TRUNCATED = "TRUNCATED"
    OVERSIZE = "OVERSIZE"
    CHECKSUM_FORMAT = "CHECKSUM_FORMAT"
    CHECKSUM_NAME = "CHECKSUM_NAME"
    CHECKSUM_MISMATCH = "CHECKSUM_MISMATCH"
    ZIP_INVALID = "ZIP_INVALID"
    ZIP_MEMBERS = "ZIP_MEMBERS"
    ZIP_MEMBER_UNSUPPORTED = "ZIP_MEMBER_UNSUPPORTED"
    CSV_OVER_CAP = "CSV_OVER_CAP"
    CSV_ENCODING = "CSV_ENCODING"
    TARGET_INVALID = "TARGET_INVALID"
    ROWS_INVALID = "ROWS_INVALID"
    DISK_USAGE_INVALID = "DISK_USAGE_INVALID"
    DISK_TOTAL_CAP = "DISK_TOTAL_CAP"
    DISK_KIND_CAP = "DISK_KIND_CAP"
    PAUSE_SIGNAL_INVALID = "PAUSE_SIGNAL_INVALID"


class ImportRefusedError(ValueError):
    """One file refused before publication; raw archive inputs are never changed."""

    def __init__(self, reason: RefusalReason, relative_path: str) -> None:
        super().__init__(f"{reason.value}: {relative_path!r}")
        self.reason = reason
        self.relative_path = relative_path


class PauseReason(StrEnum):
    DATA_QUALITY_ALARM = "DATA_QUALITY_ALARM"
    LOOP_LAG = "LOOP_LAG"


class KindCap(LabModel):
    """One sub-cap of the lab disk (for example aggTrades, bundles, cache)."""

    kind: Ref
    cap_bytes: PositiveBytes


class DiskPolicy(LabModel):
    """The lab disk cap and its per-kind sub-caps, supplied explicitly by the caller."""

    total_cap_bytes: PositiveBytes
    kind_caps: tuple[KindCap, ...]

    @model_validator(mode="after")
    def _caps(self) -> Self:
        kinds = tuple(item.kind for item in self.kind_caps)
        if tuple(sorted(set(kinds))) != kinds:
            raise ValueError("sub-caps name each kind once in lexical order")
        if any(item.cap_bytes > self.total_cap_bytes for item in self.kind_caps):
            raise ValueError("a sub-cap never exceeds the total cap")
        return self


class KindUsage(LabModel):
    kind: Ref
    used_bytes: NonNegativeBytes


class DiskUsage(LabModel):
    """Measured current use; a capped kind missing here is unknown, never zero."""

    total_bytes: NonNegativeBytes
    kinds: tuple[KindUsage, ...]

    @model_validator(mode="after")
    def _kinds(self) -> Self:
        kinds = tuple(item.kind for item in self.kinds)
        if tuple(sorted(set(kinds))) != kinds:
            raise ValueError("usage names each kind once in lexical order")
        if any(item.used_bytes > self.total_bytes for item in self.kinds):
            raise ValueError("a kind never uses more than the total")
        return self


class ImportPolicy(LabModel):
    max_file_bytes: PositiveBytes
    max_csv_bytes: PositiveBytes
    loop_lag_limit_ns: PositiveNanoseconds
    disk: DiskPolicy


class ImportTarget(LabModel):
    """What one planned file normalises into: its chunk series and its disk kind."""

    spec: ChunkSpec
    disk_kind: Ref


class ImportRecord(LabModel):
    """An imported file version, bound to the source manifest and derived chunk."""

    archive_manifest_hash: Sha256Hex
    relative_path: Ref
    last_modified_ms: UtcMilliseconds
    disk_kind: Ref
    manifest_file: ManifestFile
    chunk_file: ManifestFile
    chunk_digest: Sha256Hex
    chunk_stored_bytes: PositiveBytes
    row_count: Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]

    @model_validator(mode="after")
    def _binding(self) -> Self:
        if self.manifest_file.name != self.relative_path:
            raise ValueError("the manifest row names the imported file")
        if (
            self.chunk_file.name != f"chunks/{self.chunk_digest}.bar"
            or self.chunk_file.sha256 != self.chunk_digest
            or self.chunk_file.epoch_ids != self.manifest_file.epoch_ids
            or self.chunk_file.start_ns != self.manifest_file.start_ns
            or self.chunk_file.end_ns != self.manifest_file.end_ns
        ):
            raise ValueError("the canonical chunk row binds its digest, epoch and source interval")
        return self


class ImportDone(LabModel):
    outcome: Literal["DONE"] = "DONE"
    record: ImportRecord


class ImportPaused(LabModel):
    outcome: Literal["PAUSED"] = "PAUSED"
    reason: PauseReason
    relative_path: Ref
    loop_lag_p99_ns: Nanoseconds


ImportOutcome = ImportDone | ImportPaused


class LocalArchiveReader(Protocol):
    def __call__(self, relative_path: str, max_bytes: int) -> bytes:
        """Read an existing file under /history/archive, without network or deletion.

        Bound the allocation to ``max_bytes + 1`` so an oversized input is refused. The
        importer also checks the returned length against the worker's manifest.
        """
        ...


class ImportSink(Protocol):
    def put_chunk(self, digest: str, data: bytes) -> None:
        """Atomically publish compressed bytes under the uncompressed content digest.

        Publish via a temporary file and rename before returning; never replace different
        existing content. A publication failure raises and no manifest row is appended.
        """
        ...

    def append_record(self, record: ImportRecord) -> None:
        """Append one record; existing records are never replaced."""
        ...


RowParser = Callable[[PlanFile, tuple[str, ...]], tuple[ReplayEvent, ...]]
"""Parses decoded physical lines; raises ValueError for a refused file (BT2 wrapped)."""


@dataclass(frozen=True, slots=True)
class ImportPorts:
    read_local: LocalArchiveReader
    parse_rows: RowParser
    target_for: Callable[[PlanFile], ImportTarget]
    sink: ImportSink
    disk_usage: Callable[[], DiskUsage]
    data_quality_alarm: Callable[[], object]
    """True while the hub data-quality alarm is raised; any non-bool is refused."""
    loop_lag_p99_ns: Callable[[], object]
    """The core loop-lag p99 in ns; any non-int or negative value is refused."""


def parse_checksum(data: bytes, file: PlanFile) -> str:
    """The sha256 of one ``.CHECKSUM`` line that names exactly ``file``'s basename."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_CHECKSUM_BYTES:
        raise ImportRefusedError(RefusalReason.CHECKSUM_FORMAT, file.relative_path)
    match = _CHECKSUM_LINE.fullmatch(data)
    if match is None:
        raise ImportRefusedError(RefusalReason.CHECKSUM_FORMAT, file.relative_path)
    if match[2] != file.name.encode("utf-8"):
        raise ImportRefusedError(RefusalReason.CHECKSUM_NAME, file.relative_path)
    return match[1].decode("ascii")


def csv_member_name(file: PlanFile) -> str:
    return file.name.removesuffix(DATA_SUFFIX) + CSV_SUFFIX


def read_single_csv(data: bytes, file: PlanFile, max_csv_bytes: int) -> tuple[str, ...]:
    """The one expected CSV member, bounded, decoded as strict UTF-8 without BOM."""
    path = file.relative_path
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) != 1 or members[0].filename != csv_member_name(file):
                raise ImportRefusedError(RefusalReason.ZIP_MEMBERS, path)
            member = members[0]
            if (
                member.is_dir()
                or member.flag_bits & _ENCRYPTED_FLAG
                or member.compress_type not in _SUPPORTED_COMPRESSION
            ):
                raise ImportRefusedError(RefusalReason.ZIP_MEMBER_UNSUPPORTED, path)
            if member.file_size > max_csv_bytes:
                raise ImportRefusedError(RefusalReason.CSV_OVER_CAP, path)
            with archive.open(member) as stream:
                body = stream.read(max_csv_bytes + 1)
                tail = stream.read(1)
    except (zipfile.BadZipFile, zlib.error, EOFError):
        raise ImportRefusedError(RefusalReason.ZIP_INVALID, path) from None
    if len(body) > max_csv_bytes or tail:
        raise ImportRefusedError(RefusalReason.CSV_OVER_CAP, path)
    if len(body) != member.file_size:
        raise ImportRefusedError(RefusalReason.ZIP_INVALID, path)
    if body.startswith(_UTF8_BOM):
        raise ImportRefusedError(RefusalReason.CSV_ENCODING, path)
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise ImportRefusedError(RefusalReason.CSV_ENCODING, path) from None
    return tuple(text.splitlines(keepends=True))


def _chunk(events: object, target: ImportTarget, path: str) -> BarChunk:
    if type(events) is not tuple or not events:
        raise ImportRefusedError(RefusalReason.ROWS_INVALID, path)
    spec = target.spec
    candles = []
    for event in events:
        if (
            type(event) is not BarClosed
            or event.key != spec.key
            or event.family is not spec.family
            or event.epoch_id != spec.epoch_id
        ):
            raise ImportRefusedError(RefusalReason.ROWS_INVALID, path)
        candles.append(event.candle)
    try:
        return BarChunk(spec=spec, bars=tuple(candles))
    except ValueError:
        raise ImportRefusedError(RefusalReason.ROWS_INVALID, path) from None


class ArchiveImporter:
    """Import existing manifest-listed local archives through injected ports."""

    __slots__ = ("_manifest", "_policy", "_ports")

    def __init__(self, manifest: ArchiveManifest, policy: ImportPolicy, ports: ImportPorts) -> None:
        if type(ports) is not ImportPorts:
            raise TypeError("the importer consumes the typed ImportPorts")
        self._manifest = ManifestIndex(manifest)
        self._policy = ImportPolicy.model_validate(policy)
        self._ports = ports

    def _paused(self, path: str) -> ImportPaused | None:
        alarm = self._ports.data_quality_alarm()
        lag = self._ports.loop_lag_p99_ns()
        if type(alarm) is not bool or type(lag) is not int or not 0 <= lag <= INT64_MAX:
            raise ImportRefusedError(RefusalReason.PAUSE_SIGNAL_INVALID, path)
        if alarm:
            return ImportPaused(
                reason=PauseReason.DATA_QUALITY_ALARM, relative_path=path, loop_lag_p99_ns=lag
            )
        if lag > self._policy.loop_lag_limit_ns:
            return ImportPaused(
                reason=PauseReason.LOOP_LAG, relative_path=path, loop_lag_p99_ns=lag
            )
        return None

    def _read_local(self, relative_path: str, size: int, owner: str) -> bytes:
        data = self._ports.read_local(relative_path, size)
        if type(data) is not bytes:
            raise ImportRefusedError(RefusalReason.READ_RESULT_TYPE, owner)
        if len(data) < size:
            raise ImportRefusedError(RefusalReason.TRUNCATED, owner)
        if len(data) > size:
            raise ImportRefusedError(RefusalReason.OVERSIZE, owner)
        return data

    def _check_disk(self, target: ImportTarget, added: int, path: str) -> None:
        usage = self._ports.disk_usage()
        if type(usage) is not DiskUsage:
            raise ImportRefusedError(RefusalReason.DISK_USAGE_INVALID, path)
        usage = DiskUsage.model_validate(usage)
        disk = self._policy.disk
        if usage.total_bytes + added > disk.total_cap_bytes:
            raise ImportRefusedError(RefusalReason.DISK_TOTAL_CAP, path)
        cap = next((item for item in disk.kind_caps if item.kind == target.disk_kind), None)
        if cap is None:
            return
        used = next((item for item in usage.kinds if item.kind == target.disk_kind), None)
        if used is None:
            raise ImportRefusedError(RefusalReason.DISK_USAGE_INVALID, path)
        if used.used_bytes + added > cap.cap_bytes:
            raise ImportRefusedError(RefusalReason.DISK_KIND_CAP, path)

    def import_file(self, file: PlanFile) -> ImportOutcome:
        """Import one listed file, or report a pause; a refusal raises ImportRefusedError."""
        path = file.relative_path if type(file) is PlanFile else "<untyped>"
        paused = self._paused(path)
        if paused is not None:
            return paused
        try:
            checked = self._manifest.require(file)
        except ValueError:
            raise ImportRefusedError(RefusalReason.NOT_IN_MANIFEST, path) from None
        if checked.size_bytes > self._policy.max_file_bytes:
            raise ImportRefusedError(RefusalReason.FILE_OVER_CAP, path)
        target = self._ports.target_for(checked)
        if type(target) is not ImportTarget:
            raise ImportRefusedError(RefusalReason.TARGET_INVALID, path)
        target = ImportTarget.model_validate(target)
        expected = parse_checksum(
            self._read_local(checked.checksum_path, checked.checksum_size_bytes, path), checked
        )
        data = self._read_local(checked.relative_path, checked.size_bytes, path)
        source_sha256 = hashlib.sha256(data).hexdigest()
        if source_sha256 != expected:
            raise ImportRefusedError(RefusalReason.CHECKSUM_MISMATCH, path)
        lines = read_single_csv(data, checked, self._policy.max_csv_bytes)
        try:
            events = self._ports.parse_rows(checked, lines)
        except ValueError:
            raise ImportRefusedError(RefusalReason.ROWS_INVALID, path) from None
        chunk = _chunk(events, target, path)
        # A value off the target scale or past int64 fails at encoding; it is a rows refusal too.
        try:
            raw = chunk.canonical_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            stored = zlib.compress(raw, DEFAULT_COMPRESSION_LEVEL)
            source_file = ManifestFile(
                name=checked.relative_path,
                sha256=source_sha256,
                size_bytes=checked.size_bytes,
                epoch_ids=(target.spec.epoch_id,),
                start_ns=chunk.bars[0].open_time_ms * NS_PER_MS,
                end_ns=(chunk.bars[-1].close_time_ms + 1) * NS_PER_MS,
            )
            record = ImportRecord(
                archive_manifest_hash=self._manifest.manifest_hash,
                relative_path=checked.relative_path,
                last_modified_ms=checked.last_modified_ms,
                disk_kind=target.disk_kind,
                manifest_file=source_file,
                chunk_file=ManifestFile(
                    name=f"chunks/{digest}.bar",
                    sha256=digest,
                    size_bytes=len(raw),
                    epoch_ids=source_file.epoch_ids,
                    start_ns=source_file.start_ns,
                    end_ns=source_file.end_ns,
                ),
                chunk_digest=digest,
                chunk_stored_bytes=len(stored),
                row_count=len(chunk.bars),
            )
        except ValueError:
            raise ImportRefusedError(RefusalReason.ROWS_INVALID, path) from None
        self._check_disk(target, len(stored), path)
        self._ports.sink.put_chunk(digest, stored)
        self._ports.sink.append_record(record)
        return ImportDone(record=record)

    def run(self) -> tuple[ImportOutcome, ...]:
        """Import in manifest order; stop at the first pause, retaining completed outcomes."""
        outcomes: list[ImportOutcome] = []
        for file in self._manifest.manifest.files:
            outcome = self.import_file(file)
            outcomes.append(outcome)
            if type(outcome) is ImportPaused:
                break
        return tuple(outcomes)
