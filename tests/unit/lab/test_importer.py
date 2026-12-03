"""BT5 importer over a FakeArchive: in-memory zips built here, no network or raw-file mutation.

The CSV rows are synthetic documented-column DATA (as in tests/unit/binance/test_parse_archive.py),
never a captured archive file. The BT2 parser and path grammar are supplied as injected
ports, exactly as the composition root will supply them; labdata itself never imports them.
"""

import hashlib
import io
import zipfile
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

import pytest

from trader.adapters.binance.archive_paths import ArchiveKind, parse_archive_path
from trader.adapters.binance.parse_archive import (
    UM_KLINE_HEADER,
    ArchiveCSVSchema,
    iter_archive_lines,
)
from trader.adapters.binance.parsing import ParseFailure
from trader.labdata.importer import (
    ArchiveImporter,
    DiskPolicy,
    DiskUsage,
    ImportDone,
    ImportPaused,
    ImportPolicy,
    ImportPorts,
    ImportRefusedError,
    ImportTarget,
    KindCap,
    KindUsage,
    PauseReason,
    RefusalReason,
    csv_member_name,
    parse_checksum,
)
from trader.labdata.plan import ArchiveManifest, ListingRow, PlanFile, build_manifest
from trader_domain.bar_chunk import BarChunk, ChunkSpec
from trader_domain.candles import CandleKind, CandleSource, Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.replay_events import AvailabilityPolicy, ReplayEvent
from trader_domain.venues import InstrumentKey

BASE = "archive-base-token"
T0 = 1_700_000_000_000
DAY_MS = 86_400_000
JAN = "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-1970-01.zip"
FEB = "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-1970-02.zip"
KIND = "klines"
EPOCH = "epoch-1"
LAG_LIMIT_NS = 50 * NS_PER_MS
SCHEMA = ArchiveCSVSchema(
    ArchiveKind.KLINES,
    UM_KLINE_HEADER,
    "synthetic documented-column export, not raw CSV capture",
)


def _rows(start_ms: int, count: int = 2, price: int = 100) -> bytes:
    lines = [",".join(UM_KLINE_HEADER)]
    for index in range(count):
        open_ms = start_ms + index * 60_000
        lines.append(
            f"{open_ms},{price},{price + 2},{price - 1},{price + 1},2,"
            f"{open_ms + 59_999},201,3,1,100,0"
        )
    return ("\n".join(lines) + "\n").encode("utf-8")


def _zip(members: tuple[tuple[str, bytes], ...], compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, body in members:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = compression
            archive.writestr(info, body)
    return buffer.getvalue()


def _member(path: str) -> str:
    return path.rsplit("/", maxsplit=1)[-1].removesuffix(".zip") + ".csv"


def _checksum(data: bytes, path: str) -> bytes:
    name = path.rsplit("/", maxsplit=1)[-1]
    return f"{hashlib.sha256(data).hexdigest()}  {name}\n".encode()


def _good(path: str, start_ms: int, price: int = 100) -> tuple[bytes, bytes]:
    data = _zip(((_member(path), _rows(start_ms, price=price)),))
    return data, _checksum(data, path)


GOOD = {JAN: _good(JAN, 0), FEB: _good(FEB, 31 * DAY_MS)}


def _plan(objects: dict[str, tuple[bytes, bytes]], modified: int = T0) -> ArchiveManifest:
    listing = tuple(
        row
        for path, (data, checksum) in objects.items()
        for row in (
            ListingRow(path, len(data), modified),
            ListingRow(path + ".CHECKSUM", len(checksum), modified + 1),
        )
    )
    return build_manifest(BASE, listing, parse_archive_path)


@dataclass
class FakeArchive:
    """In-memory objects by relative path; every call is logged; nothing leaves the test."""

    objects: dict[str, bytes]
    log: list[tuple[str, ...]]
    serve: dict[str, bytes] = field(default_factory=dict)

    def __call__(self, relative_path: str, max_bytes: int) -> bytes:
        self.log.append(("read_local", relative_path, str(max_bytes)))
        return self.serve.get(relative_path, self.objects[relative_path])


@dataclass
class FakeSink:
    log: list[tuple[str, ...]]
    chunks: dict[str, bytes] = field(default_factory=dict)
    records: list[Any] = field(default_factory=list)

    def put_chunk(self, digest: str, data: bytes) -> None:
        self.log.append(("put_chunk", digest))
        assert digest not in self.chunks or self.chunks[digest] == data
        self.chunks[digest] = data

    def append_record(self, record: Any) -> None:
        self.log.append(("append_record", record.relative_path))
        self.records.append(record)


def _parser(file: PlanFile, lines: tuple[str, ...]) -> tuple[ReplayEvent, ...]:
    """The composition-root adapter: BT2 parser, its ParseFailure surfaced as ValueError."""
    try:
        return tuple(
            iter_archive_lines(
                lines,
                archive=parse_archive_path(file.relative_path),
                schema=SCHEMA,
                family=ContractFamily.CRYPTO_PERPETUAL,
                epoch_id=EPOCH,
                policy=AvailabilityPolicy(see_ns=150 * NS_PER_MS),
            )
        )
    except ParseFailure as error:
        raise ValueError(str(error)) from None


def _spec(epoch_id: str = EPOCH) -> ChunkSpec:
    return ChunkSpec(
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id=epoch_id,
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        price_scale=Decimal("0.01"),
        quantity_scale=Decimal("0.001"),
        quote_scale=Decimal("0.001"),
    )


def _policy(**changes: Any) -> ImportPolicy:
    values: dict[str, Any] = {
        "max_file_bytes": 1 << 20,
        "max_csv_bytes": 1 << 20,
        "loop_lag_limit_ns": LAG_LIMIT_NS,
        "disk": DiskPolicy(
            total_cap_bytes=1 << 30,
            kind_caps=(
                KindCap(kind="aggTrades", cap_bytes=1 << 29),
                KindCap(kind=KIND, cap_bytes=1 << 29),
            ),
        ),
    }
    values.update(changes)
    return ImportPolicy(**values)


@dataclass
class Rig:
    plan: ArchiveManifest
    archive: FakeArchive
    sink: FakeSink
    log: list[tuple[str, ...]]
    raw_before: dict[str, bytes]
    signals: dict[str, Any]
    importer: ArchiveImporter


def _rig(
    objects: dict[str, tuple[bytes, bytes]] | None = None,
    *,
    policy: ImportPolicy | None = None,
    usage: DiskUsage | None = None,
    target: Any = None,
    parser: Any = _parser,
    modified: int = T0,
    sink: FakeSink | None = None,
) -> Rig:
    objects = GOOD if objects is None else objects
    plan = _plan(objects, modified)
    log: list[tuple[str, ...]] = [] if sink is None else sink.log
    flat = {path: data for path, (data, _) in objects.items()}
    flat.update({path + ".CHECKSUM": checksum for path, (_, checksum) in objects.items()})
    archive = FakeArchive(flat, log)
    sink = FakeSink(log) if sink is None else sink
    signals: dict[str, Any] = {"alarm": False, "lag": 0}
    measured = usage or DiskUsage(
        total_bytes=0,
        kinds=(KindUsage(kind="aggTrades", used_bytes=0), KindUsage(kind=KIND, used_bytes=0)),
    )

    ports = ImportPorts(
        read_local=archive,
        parse_rows=parser,
        target_for=lambda _file: (
            ImportTarget(spec=_spec(), disk_kind=KIND) if target is None else target
        ),
        sink=sink,
        disk_usage=lambda: measured,
        data_quality_alarm=lambda: signals["alarm"],
        loop_lag_p99_ns=lambda: signals["lag"],
    )
    importer = ArchiveImporter(plan, policy or _policy(), ports)
    return Rig(plan, archive, sink, log, dict(flat), signals, importer)


def _file(rig: Rig, path: str = JAN) -> PlanFile:
    return next(item for item in rig.plan.files if item.relative_path == path)


def _refused(rig: Rig, reason: RefusalReason, file: Any = None) -> None:
    with pytest.raises(ImportRefusedError) as caught:
        rig.importer.import_file(_file(rig) if file is None else file)
    assert caught.value.reason is reason
    assert rig.sink.chunks == {}
    assert rig.sink.records == []
    assert rig.archive.objects == rig.raw_before


# --- happy path --------------------------------------------------------------------------


def test_happy_path_imports_each_planned_file_in_order() -> None:
    rig = _rig()
    outcomes = rig.importer.run()
    assert [type(item) for item in outcomes] == [ImportDone, ImportDone]
    jan, feb = (rig.plan.files[0], rig.plan.files[1])
    assert rig.log == [
        ("read_local", jan.checksum_path, str(jan.checksum_size_bytes)),
        ("read_local", jan.relative_path, str(jan.size_bytes)),
        ("put_chunk", outcomes[0].record.chunk_digest),  # type: ignore[union-attr]
        ("append_record", JAN),
        ("read_local", feb.checksum_path, str(feb.checksum_size_bytes)),
        ("read_local", feb.relative_path, str(feb.size_bytes)),
        ("put_chunk", outcomes[1].record.chunk_digest),  # type: ignore[union-attr]
        ("append_record", FEB),
    ]
    record = outcomes[0].record  # type: ignore[union-attr]
    assert rig.sink.records == [record, outcomes[1].record]  # type: ignore[union-attr]
    stored = rig.sink.chunks[record.chunk_digest]
    chunk = BarChunk.from_compressed(stored)
    assert chunk.digest() == record.chunk_digest
    assert record.chunk_stored_bytes == len(stored)
    assert chunk.compressed() == stored
    lines = tuple(_rows(0).decode("utf-8").splitlines(keepends=True))
    candles = tuple(getattr(event, "candle") for event in _parser(jan, lines))  # noqa: B009
    assert chunk == BarChunk(spec=_spec(), bars=candles)
    assert record.archive_manifest_hash == rig.plan.manifest_hash
    assert record.last_modified_ms == T0
    assert record.row_count == 2
    manifest = record.manifest_file
    assert manifest.name == JAN
    assert manifest.sha256 == hashlib.sha256(GOOD[JAN][0]).hexdigest()
    assert manifest.size_bytes == len(GOOD[JAN][0])
    assert manifest.epoch_ids == (EPOCH,)
    assert (manifest.start_ns, manifest.end_ns) == (0, 120_000 * NS_PER_MS)
    canonical = chunk.canonical_bytes()
    derived = record.chunk_file
    assert derived.name == f"chunks/{record.chunk_digest}.bar"
    assert derived.sha256 == hashlib.sha256(canonical).hexdigest()
    assert derived.size_bytes == len(canonical)
    assert derived.epoch_ids == manifest.epoch_ids
    assert (derived.start_ns, derived.end_ns) == (manifest.start_ns, manifest.end_ns)
    assert rig.archive.objects == rig.raw_before


def test_source_provenance_is_never_used_as_a_read_location() -> None:
    rig = _rig({JAN: GOOD[JAN]})
    manifest = rig.plan.model_copy(update={"base_location": "https://source.invalid/archive"})
    importer = ArchiveImporter(manifest, _policy(), rig.importer._ports)
    assert type(importer.import_file(manifest.files[0])) is ImportDone
    assert [entry[1] for entry in rig.log if entry[0] == "read_local"] == [
        JAN + ".CHECKSUM",
        JAN,
    ]
    assert rig.archive.objects == rig.raw_before


def test_failed_chunk_publication_never_appends_a_manifest_record() -> None:
    class FailingSink(FakeSink):
        def put_chunk(self, digest: str, data: bytes) -> None:
            del digest, data
            raise OSError("atomic publication failed")

    rig = _rig({JAN: GOOD[JAN]}, sink=FailingSink([]))
    with pytest.raises(OSError, match="atomic publication failed"):
        rig.importer.import_file(_file(rig))
    assert rig.sink.chunks == {}
    assert rig.sink.records == []
    assert rig.archive.objects == rig.raw_before


def test_stored_compression_member_is_accepted() -> None:
    data = _zip(((_member(JAN), _rows(0)),), zipfile.ZIP_STORED)
    rig = _rig({JAN: (data, _checksum(data, JAN))})
    outcome = rig.importer.import_file(_file(rig))
    assert type(outcome) is ImportDone
    assert rig.archive.objects == rig.raw_before


# --- manifest membership ---------------------------------------------------------------------


def test_file_outside_the_manifest_is_refused_before_any_local_read() -> None:
    rig = _rig({JAN: GOOD[JAN]})
    other = _plan({FEB: GOOD[FEB]}).files[0]
    _refused(rig, RefusalReason.NOT_IN_MANIFEST, other)
    assert rig.log == []


def test_changed_record_of_a_planned_name_is_refused() -> None:
    rig = _rig()
    changed = _file(rig).model_copy(update={"last_modified_ms": T0 + 5})
    _refused(rig, RefusalReason.NOT_IN_MANIFEST, changed)
    assert rig.log == []


def test_untyped_file_is_refused() -> None:
    rig = _rig()
    _refused(rig, RefusalReason.NOT_IN_MANIFEST, _file(rig).model_dump())
    assert rig.log == []


# --- local read bounds ------------------------------------------------------------------------


def test_planned_size_over_the_file_cap_is_refused_before_local_read() -> None:
    rig = _rig(policy=_policy(max_file_bytes=len(GOOD[JAN][0]) - 1))
    _refused(rig, RefusalReason.FILE_OVER_CAP)
    assert rig.log == []


@pytest.mark.parametrize("suffix", ["", ".CHECKSUM"])
def test_truncated_object_is_refused(suffix: str) -> None:
    rig = _rig()
    path = JAN + suffix
    rig.archive.serve[path] = rig.archive.objects[path][:-1]
    _refused(rig, RefusalReason.TRUNCATED)


@pytest.mark.parametrize("suffix", ["", ".CHECKSUM"])
def test_oversized_object_is_refused(suffix: str) -> None:
    rig = _rig()
    path = JAN + suffix
    rig.archive.serve[path] = rig.archive.objects[path] + b"\n"
    _refused(rig, RefusalReason.OVERSIZE)


def test_non_bytes_local_read_result_is_refused() -> None:
    rig = _rig()
    rig.archive.serve[JAN] = bytearray(rig.archive.objects[JAN])  # type: ignore[assignment]
    _refused(rig, RefusalReason.READ_RESULT_TYPE)


# --- checksum ----------------------------------------------------------------------------


def test_checksum_mismatch_is_refused_and_the_zip_is_kept() -> None:
    data = GOOD[JAN][0]
    flipped = data[:-1] + bytes([data[-1] ^ 1])
    rig = _rig({JAN: (data, _checksum(flipped, JAN))})
    _refused(rig, RefusalReason.CHECKSUM_MISMATCH)


def test_tampered_bytes_of_planned_size_are_refused() -> None:
    rig = _rig()
    data = rig.archive.objects[JAN]
    rig.archive.serve[JAN] = data[:40] + bytes([data[40] ^ 1]) + data[41:]
    _refused(rig, RefusalReason.CHECKSUM_MISMATCH)


@pytest.mark.parametrize(
    "line",
    [
        b"not a checksum\n",
        b"A" * 64 + b"  BTCUSDT-1m-1970-01.zip\n",
        b"a" * 64 + b" BTCUSDT-1m-1970-01.zip\n",
        b"a" * 64 + b"  BTCUSDT-1m-1970-01.zip\n\n",
        b"a" * 64 + b"  BTCUSDT-1m-1970-01.zip\r\n",
    ],
)
def test_malformed_checksum_line_is_refused(line: bytes) -> None:
    rig = _rig({JAN: (GOOD[JAN][0], line)})
    _refused(rig, RefusalReason.CHECKSUM_FORMAT)


def test_checksum_naming_another_file_is_refused() -> None:
    data = GOOD[JAN][0]
    line = f"{hashlib.sha256(data).hexdigest()}  BTCUSDT-1m-1970-02.zip\n".encode()
    rig = _rig({JAN: (data, line)})
    _refused(rig, RefusalReason.CHECKSUM_NAME)


def test_parse_checksum_accepts_the_sha256sum_line_with_and_without_newline() -> None:
    file = _plan({JAN: GOOD[JAN]}).files[0]
    digest = hashlib.sha256(GOOD[JAN][0]).hexdigest()
    assert parse_checksum(GOOD[JAN][1], file) == digest
    assert parse_checksum(GOOD[JAN][1].rstrip(b"\n"), file) == digest
    with pytest.raises(ImportRefusedError) as caught:
        parse_checksum(b"", file)
    assert caught.value.reason is RefusalReason.CHECKSUM_FORMAT


# --- zip and CSV -------------------------------------------------------------------------


def _bad_zip(data: bytes) -> dict[str, tuple[bytes, bytes]]:
    return {JAN: (data, _checksum(data, JAN))}


def test_stray_extra_zip_member_is_refused() -> None:
    data = _zip(((_member(JAN), _rows(0)), ("extra.csv", _rows(0))))
    _refused(_rig(_bad_zip(data)), RefusalReason.ZIP_MEMBERS)


def test_wrong_member_name_is_refused() -> None:
    data = _zip((("BTCUSDT-1m-1970-02.csv", _rows(0)),))
    _refused(_rig(_bad_zip(data)), RefusalReason.ZIP_MEMBERS)


def test_member_name_is_the_csv_of_the_zip() -> None:
    assert csv_member_name(_plan({JAN: GOOD[JAN]}).files[0]) == "BTCUSDT-1m-1970-01.csv"


def test_non_zip_bytes_are_refused() -> None:
    _refused(_rig(_bad_zip(b"plain bytes, not a zip archive")), RefusalReason.ZIP_INVALID)


def test_unsupported_compression_is_refused() -> None:
    data = _zip(((_member(JAN), _rows(0)),), zipfile.ZIP_BZIP2)
    _refused(_rig(_bad_zip(data)), RefusalReason.ZIP_MEMBER_UNSUPPORTED)


def test_csv_over_its_cap_is_refused() -> None:
    rig = _rig(policy=_policy(max_csv_bytes=len(_rows(0)) - 1))
    _refused(rig, RefusalReason.CSV_OVER_CAP)


def test_csv_exactly_at_its_cap_is_accepted() -> None:
    rig = _rig(policy=_policy(max_csv_bytes=len(_rows(0))))
    assert type(rig.importer.import_file(_file(rig))) is ImportDone


@pytest.mark.parametrize("body", [b"\xef\xbb\xbf" + _rows(0), _rows(0) + b"\xff\n"])
def test_bom_or_invalid_utf8_is_refused(body: bytes) -> None:
    data = _zip(((_member(JAN), body),))
    _refused(_rig(_bad_zip(data)), RefusalReason.CSV_ENCODING)


# --- rows --------------------------------------------------------------------------------


def test_parser_refusal_is_a_typed_rows_refusal() -> None:
    body = _rows(0).replace(b"Open time", b"Opened at", 1)
    assert body != _rows(0)
    data = _zip(((_member(JAN), body),))
    _refused(_rig(_bad_zip(data)), RefusalReason.ROWS_INVALID)


def test_rows_of_another_epoch_than_the_target_are_refused() -> None:
    target = ImportTarget(spec=_spec("epoch-2"), disk_kind=KIND)
    _refused(_rig(target=target), RefusalReason.ROWS_INVALID)


def test_empty_parser_result_is_refused() -> None:
    _refused(_rig(parser=lambda _file, _lines: ()), RefusalReason.ROWS_INVALID)


@pytest.mark.parametrize("scale", [Decimal(7), Decimal(1000)])
def test_rows_off_the_target_price_scale_are_a_typed_rows_refusal(scale: Decimal) -> None:
    spec = _spec().model_copy(update={"price_scale": scale})
    _refused(_rig(target=ImportTarget(spec=spec, disk_kind=KIND)), RefusalReason.ROWS_INVALID)


def test_untyped_target_is_refused() -> None:
    _refused(_rig(target={"spec": _spec(), "disk_kind": KIND}), RefusalReason.TARGET_INVALID)


# --- disk budget -------------------------------------------------------------------------


def _stored_size() -> int:
    rig = _rig({JAN: GOOD[JAN]})
    outcome = rig.importer.import_file(_file(rig))
    assert type(outcome) is ImportDone
    return outcome.record.chunk_stored_bytes


def _usage(total: int, kind: int) -> DiskUsage:
    return DiskUsage(
        total_bytes=total,
        kinds=(KindUsage(kind="aggTrades", used_bytes=0), KindUsage(kind=KIND, used_bytes=kind)),
    )


def test_total_cap_is_checked_before_any_sink_write() -> None:
    size = _stored_size()
    policy = _policy(disk=DiskPolicy(total_cap_bytes=1000 + size - 1, kind_caps=()))
    rig = _rig(policy=policy, usage=_usage(1000, 0))
    _refused(rig, RefusalReason.DISK_TOTAL_CAP)
    assert [entry[0] for entry in rig.log] == ["read_local", "read_local"]


def test_kind_sub_cap_is_checked_before_any_sink_write() -> None:
    size = _stored_size()
    disk = DiskPolicy(
        total_cap_bytes=1 << 30, kind_caps=(KindCap(kind=KIND, cap_bytes=500 + size - 1),)
    )
    rig = _rig(policy=_policy(disk=disk), usage=_usage(500, 500))
    _refused(rig, RefusalReason.DISK_KIND_CAP)
    assert [entry[0] for entry in rig.log] == ["read_local", "read_local"]


def test_budget_exactly_at_the_caps_is_accepted() -> None:
    size = _stored_size()
    disk = DiskPolicy(
        total_cap_bytes=1000 + size, kind_caps=(KindCap(kind=KIND, cap_bytes=500 + size),)
    )
    rig = _rig(policy=_policy(disk=disk), usage=_usage(1000, 500))
    assert type(rig.importer.import_file(_file(rig))) is ImportDone


def test_capped_kind_missing_from_usage_is_unknown_not_zero() -> None:
    disk = DiskPolicy(total_cap_bytes=1 << 30, kind_caps=(KindCap(kind=KIND, cap_bytes=1 << 29),))
    usage = DiskUsage(total_bytes=0, kinds=())
    _refused(_rig(policy=_policy(disk=disk), usage=usage), RefusalReason.DISK_USAGE_INVALID)


def test_disk_policy_refuses_a_sub_cap_above_the_total() -> None:
    with pytest.raises(ValueError, match="sub-cap"):
        DiskPolicy(total_cap_bytes=10, kind_caps=(KindCap(kind=KIND, cap_bytes=11),))


# --- republished file --------------------------------------------------------------------


def test_republished_file_gives_a_new_record_and_keeps_the_old_one() -> None:
    log: list[tuple[str, ...]] = []
    sink = FakeSink(log)
    first = _rig({JAN: GOOD[JAN]}, sink=sink)
    old = first.importer.import_file(_file(first))
    republished = _good(JAN, 0, price=200)
    second = _rig({JAN: republished}, modified=T0 + DAY_MS, sink=sink)
    new = second.importer.import_file(_file(second))
    assert type(old) is ImportDone
    assert type(new) is ImportDone
    assert sink.records == [old.record, new.record]
    assert old.record.relative_path == new.record.relative_path == JAN
    assert old.record.last_modified_ms == T0
    assert new.record.last_modified_ms == T0 + DAY_MS
    assert old.record.manifest_file.sha256 != new.record.manifest_file.sha256
    assert old.record.chunk_digest != new.record.chunk_digest
    assert old.record.archive_manifest_hash != new.record.archive_manifest_hash
    assert set(sink.chunks) == {old.record.chunk_digest, new.record.chunk_digest}
    with pytest.raises(ImportRefusedError) as caught:
        second.importer.import_file(_file(first))
    assert caught.value.reason is RefusalReason.NOT_IN_MANIFEST


# --- pause -------------------------------------------------------------------------------


def test_data_quality_alarm_pauses_before_any_local_read() -> None:
    rig = _rig()
    rig.signals["alarm"] = True
    outcome = rig.importer.import_file(_file(rig))
    assert outcome == ImportPaused(
        reason=PauseReason.DATA_QUALITY_ALARM, relative_path=JAN, loop_lag_p99_ns=0
    )
    assert rig.log == []


def test_loop_lag_over_the_limit_pauses_and_at_the_limit_imports() -> None:
    rig = _rig()
    rig.signals["lag"] = LAG_LIMIT_NS + 1
    outcome = rig.importer.import_file(_file(rig))
    assert outcome == ImportPaused(
        reason=PauseReason.LOOP_LAG, relative_path=JAN, loop_lag_p99_ns=LAG_LIMIT_NS + 1
    )
    assert rig.log == []
    rig.signals["lag"] = LAG_LIMIT_NS
    assert type(rig.importer.import_file(_file(rig))) is ImportDone


def test_run_stops_at_the_first_pause() -> None:
    rig = _rig()
    original = rig.sink.append_record

    def append_then_alarm(record: Any) -> None:
        original(record)
        rig.signals["alarm"] = True

    rig.sink.append_record = append_then_alarm  # type: ignore[method-assign]
    outcomes = rig.importer.run()
    assert [type(item) for item in outcomes] == [ImportDone, ImportPaused]
    assert outcomes[1] == ImportPaused(
        reason=PauseReason.DATA_QUALITY_ALARM, relative_path=FEB, loop_lag_p99_ns=0
    )
    assert [entry[1] for entry in rig.log if entry[0] == "read_local"] == [JAN + ".CHECKSUM", JAN]


@pytest.mark.parametrize(("alarm", "lag"), [(1, 0), (None, 0), (False, -1), (False, 1.0)])
def test_malformed_pause_signal_is_refused_not_ignored(alarm: Any, lag: Any) -> None:
    rig = _rig()
    rig.signals.update(alarm=alarm, lag=lag)
    _refused(rig, RefusalReason.PAUSE_SIGNAL_INVALID)
    assert rig.log == []


def test_ports_record_is_typed() -> None:
    rig = _rig()
    with pytest.raises(TypeError):
        ArchiveImporter(rig.plan, _policy(), replace)  # type: ignore[arg-type]
