"""BT5 per-file import: fetch, verify, normalise, chunk, manifest row, discard the zip.

Owner document: .cache/p12-design/PLAN.md section 4.2 (labdata/importer.py), section 4.7
Integrity, BT5; laws S2 (no unplanned download), S12 (explicit UTF-8).

Every effect is INJECTED (AR-P-12-LABDATA forbids ``trader.adapters``, network, process,
SQLite and configuration imports here): the fetcher, the row parser, the chunk/record sink,
the zip discard, the disk-usage reader, the per-file target and the pause signals. This
module opens no file, socket or clock; the zip is read in memory with the stdlib.

Order per file, each step refusing the file by a typed reason:
1. pause signals (hub data-quality alarm, core loop-lag p99) give a typed PAUSE outcome;
2. membership in the approved plan (``ApprovedPlan.require``, the same check as
   ``require_in_plan``, with the plan hash recomputed once per importer, not per file);
3. the ``.CHECKSUM`` sibling and the data file, each fetched with its planned size as the
   byte bound, refused when truncated or oversized;
4. sha256 of the fetched bytes against the one-line ``.CHECKSUM`` that names this file;
5. exactly one zip member, the expected CSV, decoded as UTF-8 without BOM;
6. the injected parser's rows, one homogeneous BarChunk of the injected target series;
7. the disk budget (total cap and the target kind's sub-cap) BEFORE any sink write;
8. the chunk, then the record (source sha256, chunk digest) are written to the sink;
9. only then the injected discard removes the verified zip.

A refused file is neither written nor discarded: its spooled bytes stay for the operator.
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
    ApprovedPlan,
    DownloadPlan,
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
    NOT_IN_PLAN = "NOT_IN_PLAN"
    FILE_OVER_CAP = "FILE_OVER_CAP"
    FETCH_RESULT_TYPE = "FETCH_RESULT_TYPE"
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
    """One file refused for a typed reason; nothing was written and nothing discarded."""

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
    """The manifest row of one imported file version, bound to its chunk and approval."""

    plan_hash: Sha256Hex
    relative_path: Ref
    last_modified_ms: UtcMilliseconds
    disk_kind: Ref
    manifest_file: ManifestFile
    chunk_digest: Sha256Hex
    chunk_stored_bytes: PositiveBytes
    row_count: Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]

    @model_validator(mode="after")
    def _binding(self) -> Self:
        if self.manifest_file.name != self.relative_path:
            raise ValueError("the manifest row names the imported file")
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


class ArchiveFetcher(Protocol):
    def __call__(self, base_location: str, relative_path: str, max_bytes: int) -> bytes:
        """Every byte of one object, at most ``max_bytes``; the importer checks the length."""
        ...


class ImportSink(Protocol):
    def put_chunk(self, digest: str, data: bytes) -> None:
        """Store compressed chunk bytes under the digest of their uncompressed form."""
        ...

    def append_record(self, record: ImportRecord) -> None:
        """Append one record; existing records are never replaced."""
        ...


RowParser = Callable[[PlanFile, tuple[str, ...]], tuple[ReplayEvent, ...]]
"""Parses decoded physical lines; raises ValueError for a refused file (BT2 wrapped)."""


@dataclass(frozen=True, slots=True)
class ImportPorts:
    fetch: ArchiveFetcher
    parse_rows: RowParser
    target_for: Callable[[PlanFile], ImportTarget]
    sink: ImportSink
    discard: Callable[[PlanFile], None]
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
    """Imports the files of one approved plan through injected ports."""

    __slots__ = ("_approved", "_policy", "_ports")

    def __init__(
        self, approved_hash: str, plan: DownloadPlan, policy: ImportPolicy, ports: ImportPorts
    ) -> None:
        if type(ports) is not ImportPorts:
            raise TypeError("the importer consumes the typed ImportPorts")
        self._approved = ApprovedPlan(approved_hash, plan)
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

    def _fetch(self, relative_path: str, size: int, owner: str) -> bytes:
        data = self._ports.fetch(self._approved.plan.base_location, relative_path, size)
        if type(data) is not bytes:
            raise ImportRefusedError(RefusalReason.FETCH_RESULT_TYPE, owner)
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
        """Import one planned file, or report a pause; a refusal raises ImportRefusedError."""
        path = file.relative_path if type(file) is PlanFile else "<untyped>"
        paused = self._paused(path)
        if paused is not None:
            return paused
        try:
            checked = self._approved.require(file)
        except ValueError:
            raise ImportRefusedError(RefusalReason.NOT_IN_PLAN, path) from None
        if checked.size_bytes > self._policy.max_file_bytes:
            raise ImportRefusedError(RefusalReason.FILE_OVER_CAP, path)
        target = self._ports.target_for(checked)
        if type(target) is not ImportTarget:
            raise ImportRefusedError(RefusalReason.TARGET_INVALID, path)
        target = ImportTarget.model_validate(target)
        expected = parse_checksum(
            self._fetch(checked.checksum_path, checked.checksum_size_bytes, path), checked
        )
        data = self._fetch(checked.relative_path, checked.size_bytes, path)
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
            record = ImportRecord(
                plan_hash=self._approved.plan_hash,
                relative_path=checked.relative_path,
                last_modified_ms=checked.last_modified_ms,
                disk_kind=target.disk_kind,
                manifest_file=ManifestFile(
                    name=checked.relative_path,
                    sha256=source_sha256,
                    size_bytes=checked.size_bytes,
                    epoch_ids=(target.spec.epoch_id,),
                    start_ns=chunk.bars[0].open_time_ms * NS_PER_MS,
                    end_ns=(chunk.bars[-1].close_time_ms + 1) * NS_PER_MS,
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
        self._ports.discard(checked)
        return ImportDone(record=record)

    def run(self) -> tuple[ImportOutcome, ...]:
        """Import the plan's files in plan order; stop at the first pause, which is returned."""
        outcomes: list[ImportOutcome] = []
        for file in self._approved.plan.files:
            outcome = self.import_file(file)
            outcomes.append(outcome)
            if type(outcome) is ImportPaused:
                break
        return tuple(outcomes)
