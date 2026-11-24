"""Bounded, additive Binance USD-M aggTrade reconciliation; Linux, stdlib only.

The API consumes an explicit snapshot of live files, never a guessed receive-day
window. Its receipt qualifies that snapshot only. Original ZIPs and live bytes are
never edited. Missing business records have archive provenance, no invented live
event/receive time. Workers must rediscover files and reconcile again after late
arrivals. Futures CSV fields/milliseconds: binance/binance-public-data README.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import datetime as dt
import errno
import fcntl
import gzip
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import sqlite3
import stat
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
import zlib
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import FrameType, ModuleType

OWNER = "public-market-reconcile-v1"
HISTORY_OWNER = "public-market-history-v1"
CACHE_POLICY = "sealed-ctime-v2"
DAY_MS = 86_400_000
BLOCK = 1024 * 1024
MAX_LINE = 64 * 1024
MAX_METADATA = 64 * 1024
MAX_FILES = 100_000
MAX_ROWS = 1_000_000_000
CAPACITY_ROWS = 1000
CHECKSUM_FIELDS = 2
SYMBOL_COUNT = 50
NIGHT_BEGIN = 21
NIGHT_END = 3
DEFAULT_POLL_SECONDS = 60
EXTRA_RESERVE = 20 * 10**9
CSV_FIELDS = 7
SHA = re.compile(r"[0-9a-f]{64}\Z")
SYMBOL = re.compile(r"[A-Z0-9_㐀-䶿一-鿿]+\Z")
SPARK_PART = re.compile(r"part-\d{5}-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}-c\d{3}\.zip\Z")
HEADER = [
    "agg_trade_id",
    "price",
    "quantity",
    "first_trade_id",
    "last_trade_id",
    "transact_time",
    "is_buyer_maker",
]


class RefusedError(Exception):
    """Invalid/changed source or unavailable durable publication; bytes retained."""


class RetryableError(RefusedError):
    """Concrete ownership/resource availability changed; retry the same inputs."""


class PublicationConflictError(RefusedError):
    """An immutable destination already contains different bytes."""


class SealedReadError(RefusedError):
    def __init__(self, message: str, barrier: int) -> None:
        super().__init__(message)
        self.barrier = barrier


class PausedError(Exception):
    """A worker checkpoint paused heavy work; no input/result is discarded."""


def continue_job() -> None:
    """Default checkpoint; workers can inject shutdown/night/deadline admission."""


@cache
def history_helpers() -> ModuleType:
    """Load the adjacent standalone helper once; API and CLI share its STOP event."""
    path = Path(__file__).with_name("public_market_history.py")
    spec = importlib.util.spec_from_file_location("public_reconcile_history", path)
    if spec is None or spec.loader is None:
        raise RefusedError("installed public history helper unavailable")
    history = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = history
    spec.loader.exec_module(history)
    return history


def verification_barrier(path: Path, before: list[int], check: Callable[[], None]) -> int:
    history = history_helpers()
    try:
        result: int = history.verification_barrier(path, before, check=check)
    except history.PausedError as exc:
        raise PausedError(str(exc)) from exc
    except history.RefusedError as exc:
        raise RetryableError(f"verification proof unavailable: {exc}") from exc
    return result


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def obj(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise RefusedError("JSON object required")
    return value


def uint(value: object) -> int:
    if type(value) is not int or value < 0:
        raise RefusedError("nonnegative integer required")
    return value


def integer(value: str) -> int:
    if not value.isascii() or not value.isdecimal():
        raise RefusedError("unsigned decimal integer required")
    return int(value)


def decimal(value: object) -> str:
    if not isinstance(value, str) or not value or len(value) > MAX_LINE:
        raise RefusedError("decimal text required")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise RefusedError("invalid decimal") from exc
    if not number.is_finite() or number <= 0:
        raise RefusedError("finite positive decimal required")
    # No Decimal.normalize(): its context can round long valid provider values.
    return str(number)


def business(fields: list[object]) -> list[object]:
    if len(fields) != CSV_FIELDS:
        raise RefusedError("seven futures aggTrade business fields required")
    aggregate, price, quantity, first, last, timestamp, maker = fields
    a, f, last_id, stamp = (uint(value) for value in (aggregate, first, last, timestamp))
    if f > last_id or type(maker) is not bool:
        raise RefusedError("invalid trade-ID interval or maker flag")
    return [a, decimal(price), decimal(quantity), f, last_id, stamp, maker]


def same_business(left: list[Any], right: list[Any]) -> bool:
    return (
        left[0] == right[0]
        and Decimal(left[1]) == Decimal(right[1])
        and Decimal(left[2]) == Decimal(right[2])
        and left[3:] == right[3:]
    )


def utc_day(stamp: int) -> str:
    return (dt.date(1970, 1, 1) + dt.timedelta(days=stamp // DAY_MS)).isoformat()


@dataclass(frozen=True)
class Archive:
    """Same identity fields as public_market_history.Archive, without importing it."""

    key: str
    size: int
    modified: str
    etag: str

    def identity(self) -> dict[str, Any]:
        return asdict(self)

    def period(self, symbol: str, day: str) -> str:
        if any(not isinstance(value, str) for value in (self.key, self.modified, self.etag)):
            raise RefusedError("text archive identity required")
        parts = self.key.split("/")
        if (
            len(parts) != CSV_FIELDS
            or parts[:3] != ["data", "futures", "um"]
            or parts[3] not in {"daily", "monthly"}
            or parts[4:6] != ["aggTrades", symbol]
            or not self.modified
            or not self.etag
            or uint(self.size) == 0
        ):
            raise RefusedError("dated USD-M aggTrades source identity required")
        period = day if parts[3] == "daily" else day[:7]
        if parts[6] != f"{symbol}-aggTrades-{period}.zip":
            raise RefusedError("official archive must cover the requested business day")
        return period


def fingerprint(path: Path) -> list[int]:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or any(parent.is_symlink() for parent in path.parents):
        raise RefusedError(f"regular source/publication file required: {path}")
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def read_json(path: Path) -> dict[str, Any]:
    fingerprint(path)
    with path.open("rb") as source:
        body = source.read(MAX_METADATA + 1)
    if len(body) > MAX_METADATA:
        raise RefusedError("metadata exceeds bound")
    return obj(json.loads(body))


def fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def mkdir(path: Path) -> None:
    missing: list[Path] = []
    current = path
    while not current.exists():
        missing.append(current)
        current = current.parent
    if (
        current.is_symlink()
        or any(parent.is_symlink() for parent in current.parents)
        or not current.is_dir()
    ):
        raise RefusedError("real publication directory required")
    fsync_dir(current.parent)
    for folder in reversed(missing):
        folder.mkdir(exist_ok=True)
        fsync_dir(folder.parent)


def capacity(root: Path, needed: int = 0) -> None:
    usage = shutil.disk_usage(root)
    if usage.free - needed < usage.total // 10 + EXTRA_RESERVE:
        raise RetryableError("disk free-space floor reached; all originals retained")


def file_sha(path: Path, check: Callable[[], None] = continue_job) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(BLOCK), b""):
            check()
            digest.update(block)
    return digest.hexdigest()


def publish(
    path: Path,
    body: bytes,
    *,
    replace: bool = False,
    check: Callable[[], None] = continue_job,
) -> None:
    mkdir(path.parent)
    capacity(path.parent, len(body))
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".reconcile-", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            check()
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temporary.unlink()
            raise
    try:
        with temporary.open("rb") as source:
            offset = 0
            for block in iter(lambda: source.read(BLOCK), b""):
                check()
                if block != body[offset : offset + len(block)]:
                    raise RefusedError("publication read-back differs")
                offset += len(block)
            if offset != len(body):
                raise RefusedError("publication read-back size differs")
        check()
        if replace:
            if path.is_symlink():
                raise RefusedError("symlink mutable publication refused")
            temporary.replace(path)
            fsync_dir(path.parent)
        else:
            link(temporary, path, check)
    finally:
        temporary.unlink(missing_ok=True)


def link(temporary: Path, path: Path, check: Callable[[], None] = continue_job) -> None:
    check()
    try:
        os.link(temporary, path)
    except FileExistsError:
        fingerprint(path)
        if path.stat().st_size != temporary.stat().st_size or file_sha(path, check) != file_sha(
            temporary, check
        ):
            raise PublicationConflictError(
                f"immutable reconciliation differs, retained: {path}"
            ) from None
    fsync_dir(path.parent)


def official_checksum(row: Archive) -> str:
    url = "https://data.binance.vision/" + urllib.parse.quote(row.key, safe="/") + ".CHECKSUM"
    request = urllib.request.Request(url, headers={"User-Agent": "public-reconcile/1"})
    with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 -- Fixed official HTTPS host, redirect checked before read.
        final = urllib.parse.urlsplit(response.geturl())
        if final.scheme != "https" or final.netloc != "data.binance.vision":
            raise RefusedError("official checksum redirected outside provider")
        body: bytes = response.read(MAX_METADATA + 1)
    fields = body.decode("ascii").split()
    if (
        len(body) > MAX_METADATA
        or len(fields) != CHECKSUM_FIELDS
        or SHA.fullmatch(fields[0]) is None
        or fields[1].lstrip("*") != Path(row.key).name
    ):
        raise RefusedError("official checksum digest/filename invalid")
    return fields[0]


def source_sha(
    path: Path,
    row: Archive,
    before: list[int],
    marks: list[Path],
    check: Callable[[], None],
) -> tuple[str, int]:
    for mark in marks:
        try:
            value = read_json(mark)
        except (OSError, ValueError, RefusedError):
            continue
        digest = value.get("sha256")
        if (
            value.get("owner") in {OWNER, HISTORY_OWNER}
            and value.get("archive") == row.identity()
            and value.get("stat") == before
            and sealed(value, before)
            and before[2] == row.size
            and isinstance(digest, str)
            and SHA.fullmatch(digest)
        ):
            return digest, uint(value["verified_after_ctime_ns"])
    expected = official_checksum(row)
    barrier = verification_barrier(path, before, check)
    if before[2] != row.size or file_sha(path, check) != expected or fingerprint(path) != before:
        raise RefusedError("official archive SHA/size differs; original retained")
    return expected, barrier


def sealed(value: dict[str, Any], before: list[int]) -> bool:
    stamp = value.get("verified_after_ctime_ns")
    return type(stamp) is int and stamp > before[-1] and value.get("stat") == before


def source_mark_path(root: Path, row: Archive, before: list[int]) -> Path:
    key = hashlib.sha256(canonical({"archive": row.identity(), "stat": before})).hexdigest()
    return root / "reconciliation" / "sources" / CACHE_POLICY / f"{key}.json"


def source_mark(
    path: Path,
    row: Archive,
    before: list[int],
    digest: str,
    barrier: int,
    check: Callable[[], None],
) -> int:
    def existing() -> int | None:
        try:
            value = read_json(path)
        except FileNotFoundError:
            return None
        if (
            value.get("owner") == OWNER
            and value.get("archive") == row.identity()
            and value.get("sha256") == digest
            and sealed(value, before)
            and value.get("cache_policy") == CACHE_POLICY
        ):
            return uint(value["verified_after_ctime_ns"])
        raise RefusedError("existing sealed source mark differs, preserved")

    previous = existing()
    if previous is not None:
        return previous
    body = canonical(
        {
            "owner": OWNER,
            "archive": row.identity(),
            "stat": before,
            "sha256": digest,
            "crc_replayed": True,
            "cache_policy": CACHE_POLICY,
            "verified_after_ctime_ns": barrier,
        }
    )
    try:
        publish(path, body, check=check)
    except PublicationConflictError:
        # Concurrent independent days may complete different valid barriers for
        # this same immutable archive. Retain and consume the first real proof.
        previous = existing()
        if previous is None:
            raise
        return previous
    return barrier


class LineReader(Protocol):
    def readline(self, size: int = -1) -> bytes: ...


def lines(source: LineReader) -> Iterator[bytes]:
    for _ in range(MAX_ROWS):
        body = source.readline(MAX_LINE + 1)
        if not body:
            return
        if len(body) > MAX_LINE:
            raise RefusedError("oversize source line")
        yield body
    raise RefusedError("source row bound exceeded")


def archive_rows(path: Path, period: str) -> Iterator[tuple[list[object], list[str]]]:
    try:
        with zipfile.ZipFile(path) as packed:
            entries = packed.infolist()
            if len(entries) != 1 or entries[0].filename != path.name.removesuffix(".zip") + ".csv":
                raise RefusedError("one matching official CSV member required")
            with packed.open(entries[0]) as source:
                for index, body in enumerate(lines(source)):
                    fields = next(csv.reader([body.decode("utf-8").rstrip("\r\n")], strict=True))
                    if index == 0 and fields == HEADER:
                        continue
                    if len(fields) != CSV_FIELDS or fields[6].lower() not in {"true", "false"}:
                        raise RefusedError("official seven-column futures CSV schema required")
                    record = business(
                        [
                            integer(fields[0]),
                            fields[1],
                            fields[2],
                            integer(fields[3]),
                            integer(fields[4]),
                            integer(fields[5]),
                            fields[6].lower() == "true",
                        ]
                    )
                    if not utc_day(uint(record[5])).startswith(period):
                        raise RefusedError("archive contains out-of-period business trade")
                    yield record, fields
    except (zipfile.BadZipFile, RuntimeError, EOFError, csv.Error) as exc:
        raise RefusedError("archive CRC/CSV failure; original retained") from exc


class PackedRows:
    """A bounded streaming gzip artifact, linked immutably before its receipt."""

    def __init__(self, folder: Path, kind: str, check: Callable[[], None]) -> None:
        self.folder, self.kind = folder, kind
        self.check = check
        self.handle = tempfile.NamedTemporaryFile(dir=folder, prefix=".rows-", delete=False)  # noqa: SIM115 -- Retained stream, closed by the enclosing transaction ExitStack.
        self.temporary = Path(self.handle.name)
        self.gzip = gzip.GzipFile(
            filename="", fileobj=self.handle, mode="wb", compresslevel=1, mtime=0
        )
        self.digest = hashlib.sha256()
        self.count = 0
        self.pending_bytes = 0

    def append(self, row: object) -> None:
        body = canonical(row) + b"\n"
        self.pending_bytes += len(body)
        if self.pending_bytes >= BLOCK:
            self.check()
            capacity(self.folder, self.pending_bytes)
            self.pending_bytes = 0
        self.gzip.write(body)
        self.digest.update(body)
        self.count += 1

    def finish(self) -> dict[str, Any]:
        self.gzip.close()
        self.handle.flush()
        os.fsync(self.handle.fileno())
        self.handle.close()
        digest = hashlib.sha256()
        with gzip.open(self.temporary, "rb") as source:
            for body in iter(lambda: source.read(BLOCK), b""):
                self.check()
                digest.update(body)
        if digest.hexdigest() != self.digest.hexdigest():
            raise RefusedError("gzip artifact read-back differs")
        path = self.folder / f"{self.kind}-{digest.hexdigest()}.jsonl.gz"
        link(self.temporary, path, self.check)
        return {
            "path": path.name,
            "rows": self.count,
            "sha256": file_sha(path, self.check),
            "plain_sha256": digest.hexdigest(),
        }

    def close(self) -> None:
        self.gzip.close()
        self.handle.close()
        self.temporary.unlink(missing_ok=True)


def live_record(body: bytes) -> tuple[str, list[object], int]:
    wrapper = obj(json.loads(body))
    receive = uint(wrapper.get("ts"))
    payload = obj(wrapper.get("data"))
    payload = obj(payload.get("data", payload))
    symbol = payload.get("s")
    if (
        payload.get("e") != "aggTrade"
        or not isinstance(symbol, str)
        or not SYMBOL.fullmatch(symbol)
    ):
        raise RefusedError("recorded Binance aggTrade payload required")
    record = business([payload.get(key) for key in ("a", "p", "q", "f", "l", "T", "m")])
    return symbol, record, receive


def load_archive(
    db: sqlite3.Connection,
    path: Path,
    period: str,
    budget_root: Path,
    check: Callable[[], None],
) -> tuple[int, int]:
    count = duplicates = 0
    for record, fields in archive_rows(path, period):
        identity = str(record[0])
        old = db.execute("SELECT business FROM official WHERE id=?", (identity,)).fetchone()
        if old:
            if not same_business(json.loads(old[0]), record):
                raise RefusedError("conflicting duplicate official aggregate trade ID")
            duplicates += 1
        else:
            db.execute(
                "INSERT INTO official VALUES(?,?,?,?,0)",
                (
                    identity,
                    utc_day(uint(record[5])),
                    canonical(record).decode(),
                    canonical(fields).decode(),
                ),
            )
        count += 1
        if count % CAPACITY_ROWS == 0:
            check()
            capacity(budget_root)
    if not count:
        raise RefusedError("official archive has no business records; no coverage inferred")
    return count, duplicates


def live_counts() -> dict[str, int]:
    return dict.fromkeys(
        (
            "matched",
            "conflicting",
            "extra",
            "outside_day",
            "other_symbol",
            "duplicates",
            "receive_day_crossover",
        ),
        0,
    )


@dataclass(frozen=True)
class LiveRecord:
    source: Path
    symbol: str
    trade: list[object]
    receive: int
    raw: bytes


@dataclass(frozen=True)
class IndexedLive:
    snapshots: list[dict[str, Any]]
    rows: Callable[[], Iterator[LiveRecord]]


def observe_live(
    db: sqlite3.Connection,
    row: LiveRecord,
    symbol: str,
    day: str,
    issues: PackedRows,
    counts: dict[str, int],
) -> None:
    if row.symbol != symbol:
        counts["other_symbol"] += 1
        return
    trade_day = utc_day(uint(row.trade[5]))
    if trade_day != utc_day(row.receive):
        counts["receive_day_crossover"] += 1
    old = db.execute(
        "SELECT business,seen FROM official WHERE id=?", (str(row.trade[0]),)
    ).fetchone()
    if old and same_business(json.loads(old[0]), row.trade):
        counts["matched"] += 1
        counts["duplicates"] += int(old[1] > 0)
        db.execute("UPDATE official SET seen=seen+1 WHERE id=?", (str(row.trade[0]),))
    else:
        kind = "conflicting" if old else "extra" if trade_day == day else "outside_day"
        counts[kind] += 1
        issues.append(
            {
                "kind": kind,
                "source": str(row.source),
                "recorded": json.loads(row.raw),
                "official": json.loads(old[0]) if old else None,
            }
        )


def load_indexed_live(
    db: sqlite3.Connection,
    indexed: IndexedLive,
    symbol: str,
    day: str,
    issues: PackedRows,
    check: Callable[[], None],
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    counts = live_counts()
    for index, row in enumerate(indexed.rows()):
        if index % CAPACITY_ROWS == 0:
            check()
        observe_live(db, row, symbol, day, issues, counts)
    return counts, indexed.snapshots


def load_live(
    db: sqlite3.Connection,
    paths: list[Path],
    symbol: str,
    day: str,
    issues: PackedRows,
    check: Callable[[], None],
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    counts = live_counts()
    snapshots: list[dict[str, Any]] = []
    for path in paths:
        before = fingerprint(path)
        barrier = verification_barrier(path, before, check)
        digest = file_sha(path, check)
        plain_digest = hashlib.sha256()
        with gzip.open(path, "rb") as source:
            for index, body in enumerate(lines(source)):
                if index % CAPACITY_ROWS == 0:
                    check()
                plain_digest.update(body)
                current_symbol, record, receive = live_record(body)
                observe_live(
                    db,
                    LiveRecord(path, current_symbol, record, receive, body),
                    symbol,
                    day,
                    issues,
                    counts,
                )
        chunk_name = path.name.removesuffix(".jsonl.gz")
        if SHA.fullmatch(chunk_name) and plain_digest.hexdigest() != chunk_name:
            raise RefusedError("original live journal chunk digest differs")
        if fingerprint(path) != before:
            raise RefusedError("live file changed while reading; reconcile a fresh snapshot")
        snapshots.append(
            {
                "path": str(path),
                "stat": before,
                "sha256": digest,
                "verified_after_ctime_ns": barrier,
            }
        )
    return counts, snapshots


@dataclass(frozen=True)
class Request:
    archive_path: Path
    archive: Archive
    live_paths: tuple[Path, ...]
    symbol: str
    day: str
    output_root: Path
    observed_ms: int
    check: Callable[[], None] = continue_job
    indexed_live: IndexedLive | None = None


def reconcile_day(request: Request) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- Transactional publication lifetime, with cleanup on every exit.
    """Compare actual fields/IDs and publish an additive, immutable snapshot receipt.

    Pass every relevant retained live file, including any late receive partition.
    No receive-time lateness cap is imposed. The API never certifies all live
    history: receipt scope is exactly the listed and rechecked input files.
    """
    r = request
    r.check()
    if not SYMBOL.fullmatch(r.symbol) or dt.date.fromisoformat(r.day).isoformat() != r.day:
        raise RefusedError("canonical symbol and business day required")
    uint(r.observed_ms)
    if r.observed_ms // DAY_MS <= (dt.date.fromisoformat(r.day) - dt.date(1970, 1, 1)).days:
        raise RefusedError("only a closed business day can be reconciled")
    paths = sorted(set(r.live_paths))
    if len(paths) != len(r.live_paths) or len(paths) > MAX_FILES:
        raise RefusedError("distinct bounded explicit live file snapshot required")
    period = r.archive.period(r.symbol, r.day)
    before = fingerprint(r.archive_path)
    folder = r.output_root / "reconciliation" / "binance" / r.symbol / r.day
    mkdir(folder)
    capacity(folder)
    with (folder / ".lock").open("a+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RetryableError("reconciliation day already owned") from exc
        mark = source_mark_path(r.output_root, r.archive, before)
        marks = [
            mark,
            r.archive_path.with_name(r.archive_path.name + ".public-history.ok.json"),
        ]
        digest, barrier = source_sha(r.archive_path, r.archive, before, marks, r.check)
        with tempfile.TemporaryDirectory(dir=folder, prefix=".join-") as scratch:
            db = sqlite3.connect(Path(scratch) / "join.sqlite")
            try:
                db.execute("PRAGMA cache_size=-2048")
                db.execute("PRAGMA temp_store=FILE")
                db.execute(
                    "CREATE TABLE official("
                    "id TEXT PRIMARY KEY,day TEXT,business TEXT,wire TEXT,seen INTEGER)"
                )
                archive_count, duplicate_count = load_archive(
                    db, r.archive_path, period, folder, r.check
                )
                with contextlib.ExitStack() as stack:
                    additions = PackedRows(folder, "missing", r.check)
                    stack.callback(additions.close)
                    issues = PackedRows(folder, "issues", r.check)
                    stack.callback(issues.close)
                    if r.indexed_live is None:
                        counts, snapshots = load_live(db, paths, r.symbol, r.day, issues, r.check)
                    else:
                        snapshots = r.indexed_live.snapshots
                        if sorted(Path(item["path"]) for item in snapshots) != paths or any(
                            fingerprint(Path(item["path"])) != item["stat"]
                            or not sealed(item, item["stat"])
                            for item in snapshots
                        ):
                            raise RefusedError("indexed source snapshot changed")
                        counts, snapshots = load_indexed_live(
                            db,
                            r.indexed_live,
                            r.symbol,
                            r.day,
                            issues,
                            r.check,
                        )
                    for (wire,) in db.execute(
                        "SELECT wire FROM official WHERE day=? AND seen=0 ORDER BY length(id),id",
                        (r.day,),
                    ):
                        additions.append(
                            {
                                "source": "binance_official_aggTrades",
                                "symbol": r.symbol,
                                "archive_key": r.archive.key,
                                "archive_sha256": digest,
                                "csv_fields": json.loads(wire),
                            }
                        )
                    expected = db.execute(
                        "SELECT count(*) FROM official WHERE day=?", (r.day,)
                    ).fetchone()[0]
                    if not expected:
                        raise RefusedError(
                            "no official rows for requested day; no coverage inferred"
                        )
                    if fingerprint(r.archive_path) != before:
                        raise RefusedError("archive changed during CRC/business replay")
                    for snapshot in snapshots:
                        if fingerprint(Path(snapshot["path"])) != snapshot["stat"]:
                            raise RefusedError("live snapshot changed before publication")
                    barrier = source_mark(mark, r.archive, before, digest, barrier, r.check)
                    artifacts = {"missing": additions.finish(), "issues": issues.finish()}
                    r.check()
                    if fingerprint(r.archive_path) != before or any(
                        fingerprint(Path(snapshot["path"])) != snapshot["stat"]
                        for snapshot in snapshots
                    ):
                        raise RefusedError("input snapshot changed before receipt publication")
                    report = {
                        "schema": 1,
                        "owner": OWNER,
                        "scope": "explicit_input_snapshot",
                        "live_scope": "symbol_business_day_projection"
                        if r.indexed_live is not None
                        else "whole_input_files",
                        "observed_ms": r.observed_ms,
                        "symbol": r.symbol,
                        "business_day": r.day,
                        "archive": r.archive.identity(),
                        "archive_stat": before,
                        "archive_sha256": digest,
                        "cache_policy": CACHE_POLICY,
                        "archive_verified_after_ctime_ns": barrier,
                        "archive_rows": archive_count,
                        "archive_duplicate_rows": duplicate_count,
                        "official_day_rows": expected,
                        "matched_day_rows": expected - additions.count,
                        "archive_other_day_rows": db.execute(
                            "SELECT count(*) FROM official WHERE day!=?", (r.day,)
                        ).fetchone()[0],
                        # Receipt identity is the stable byte/stat snapshot. The
                        # actual per-read barrier remains in private cache proof.
                        "live_files": [
                            {
                                key: value
                                for key, value in item.items()
                                if key != "verified_after_ctime_ns"
                            }
                            for item in snapshots
                        ],
                        "live_verification_policy": CACHE_POLICY,
                        "counts": counts,
                        "artifacts": artifacts,
                        "status": "MISMATCH"
                        if counts["conflicting"] or counts["extra"]
                        else "REVIEW_REQUIRED"
                        if counts["outside_day"]
                        else "FILLED"
                        if additions.count
                        else "MATCHED",
                    }
                    receipt = (
                        folder / f"receipt-{hashlib.sha256(canonical(report)).hexdigest()}.json"
                    )
                    publish(receipt, canonical(report), check=r.check)
                    return {**report, "receipt": str(receipt)}
            finally:
                db.close()


@dataclass(frozen=True)
class LoopConfig:
    live_root: Path
    archive_root: Path
    output_root: Path
    symbols: tuple[str, ...]
    max_jobs: int = SYMBOL_COUNT


def night(stamp: int) -> bool:
    hour = (uint(stamp) // 3_600_000) % 24
    return hour >= NIGHT_BEGIN or hour < NIGHT_END


def live_files(root: Path) -> list[Path]:
    folder = root / "trades" / "binance"
    try:
        folder.lstat()
    except FileNotFoundError:
        return []
    if folder.is_symlink() or any(parent.is_symlink() for parent in folder.parents):
        raise RefusedError("live root symlink refused")
    paths: list[Path] = []
    for receive_folder in sorted(folder.iterdir()):
        if receive_folder.name.startswith("."):
            continue
        if receive_folder.is_symlink() or not receive_folder.is_dir():
            raise RefusedError("unexpected live receive partition")
        if dt.date.fromisoformat(receive_folder.name).isoformat() != receive_folder.name:
            raise RefusedError("invalid receive partition name")
        for path in sorted(receive_folder.iterdir()):
            if path.name.startswith("."):
                continue
            if path.name != "sealed.jsonl.gz" and not (
                path.name.endswith(".jsonl.gz")
                and SHA.fullmatch(path.name.removesuffix(".jsonl.gz"))
            ):
                raise RefusedError(f"unknown published live file, preserved: {path}")
            fingerprint(path)
            paths.append(path)
            if len(paths) > MAX_FILES:
                raise RefusedError("live file inventory exceeds bounded job size")
    return paths


def dated_archive(row: Archive, symbols: tuple[str, ...]) -> tuple[str, str, str] | None:
    parts = row.key.split("/")
    if (
        len(parts) != CSV_FIELDS
        or parts[:3] != ["data", "futures", "um"]
        or parts[4] != "aggTrades"
    ):
        raise RefusedError("archive catalogue outside USD-M aggTrades")
    period, symbol, filename = parts[3], parts[5], parts[6]
    if symbol not in symbols or period not in {"daily", "monthly"}:
        raise RefusedError("archive catalogue outside pinned inventory")
    if SPARK_PART.fullmatch(filename):
        return None
    if period == "daily" and re.fullmatch(
        re.escape(symbol) + r"-aggTrades-\d{4}-\d{2}-unsort\.zip", filename
    ):
        dt.date.fromisoformat(
            filename.removeprefix(f"{symbol}-aggTrades-").removesuffix("-unsort.zip") + "-01"
        )
        return None
    date = filename.removeprefix(f"{symbol}-aggTrades-").removesuffix(".zip")
    try:
        day = date if period == "daily" else date + "-01"
        if dt.date.fromisoformat(day).isoformat() != day:
            raise ValueError("noncanonical archive date")  # noqa: TRY301 -- Add one contextual external-catalogue refusal below.
        row.period(symbol, day)
    except (ValueError, RefusedError) as exc:
        raise RefusedError("unknown or undated catalogue ZIP cannot supply coverage") from exc
    return symbol, period, date


class Scheduler:
    """Current file summaries + job signatures are durable; decoded rows are temporary.

    A changed source is decoded once per poll, shared by every affected symbol/day.
    Unchanged polls read metadata only. Removed recorder chunks retire derived
    cache rows after rediscovery; no original file is ever unlinked by this worker.
    """

    def __init__(
        self,
        config: LoopConfig,
        *,
        archives: Callable[[], list[Archive]],
        clock: Callable[[], int],
        check: Callable[[], None] = continue_job,
    ) -> None:
        if (
            len(config.symbols) != SYMBOL_COUNT
            or len(set(config.symbols)) != SYMBOL_COUNT
            or any(SYMBOL.fullmatch(symbol) is None for symbol in config.symbols)
            or config.max_jobs <= 0
            or config.max_jobs > MAX_FILES
        ):
            raise RefusedError("bounded scheduler and the SAME pinned fifty symbols required")
        self.config, self.archives, self.clock, self.external_check = config, archives, clock, check
        self.root = config.output_root / "reconciliation"
        mkdir(self.root)
        capacity(self.root)
        lock_path = self.root / "scheduler.lock"
        if lock_path.is_symlink():
            raise RefusedError("scheduler lock symlink refused")
        self.lock = lock_path.open("a+b")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            index_path = self.root / f"index-{CACHE_POLICY}.sqlite"
            if index_path.is_symlink():
                raise RefusedError("reconciliation index symlink refused")  # noqa: TRY301 -- Physical ownership cleanup remains in this constructor.
            self.db = sqlite3.connect(index_path)
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA cache_size=-2048")
            self.db.execute("CREATE TABLE IF NOT EXISTS meta(owner TEXT NOT NULL)")
            owner = self.db.execute("SELECT owner FROM meta").fetchall()
            if owner and owner != [(OWNER,)]:
                raise RefusedError("existing reconciliation index owner/schema differs")  # noqa: TRY301 -- Constructor closes its physical DB/lock on every failure.
            if not owner:
                self.db.execute("INSERT INTO meta VALUES(?)", (OWNER,))
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS files("
                "path TEXT PRIMARY KEY,stat TEXT,sha TEXT,error TEXT,"
                "verified_after_ctime_ns INTEGER)"
            )
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS members("
                "file TEXT,symbol TEXT,day TEXT,rows INTEGER,PRIMARY KEY(file,symbol,day))"
            )
            self.db.execute("CREATE INDEX IF NOT EXISTS members_group ON members(symbol,day,file)")
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS jobs(symbol TEXT,day TEXT,input TEXT,"
                "status TEXT,receipt TEXT,error TEXT,PRIMARY KEY(symbol,day))"
            )
            self.db.execute("CREATE TEMP TABLE current_files(path TEXT PRIMARY KEY)")
            self.db.commit()
            fsync_dir(self.root)
        except BaseException:
            if hasattr(self, "db"):
                self.db.close()
            self.lock.close()
            raise

    def close(self) -> None:
        self.db.close()
        self.lock.close()

    def _check(self) -> None:
        self.external_check()
        if not night(self.clock()):
            raise PausedError("heavy reconciliation paused outside 21:00-03:00 UTC")
        try:
            capacity(self.root)
        except RefusedError as exc:
            raise PausedError(str(exc)) from exc

    def _decode(
        self,
        path: Path,
        before: list[int],
        scratch: sqlite3.Connection,
    ) -> tuple[str, dict[tuple[str, str], int], int]:
        self._check()
        barrier = verification_barrier(path, before, self._check)
        try:
            digest, groups = self._decode_rows(path, before, scratch)
        except RetryableError:
            raise
        except (RefusedError, gzip.BadGzipFile, EOFError, ValueError, zlib.error) as exc:
            raise SealedReadError(f"{type(exc).__name__}: {exc}", barrier) from exc
        return digest, groups, barrier

    def _decode_rows(
        self,
        path: Path,
        before: list[int],
        scratch: sqlite3.Connection,
    ) -> tuple[str, dict[tuple[str, str], int]]:
        digest = file_sha(path, self._check)
        plain = hashlib.sha256()
        groups: dict[tuple[str, str], int] = {}
        with gzip.open(path, "rb") as source:
            for index, body in enumerate(lines(source)):
                if index % CAPACITY_ROWS == 0:
                    self._check()
                plain.update(body)
                symbol, trade, receive = live_record(body)
                if symbol not in self.config.symbols:
                    raise RefusedError("live payload outside the SAME pinned inventory")
                day = utc_day(uint(trade[5]))
                groups[symbol, day] = groups.get((symbol, day), 0) + 1
                scratch.execute(
                    "INSERT INTO records VALUES(?,?,?,?,?,?)",
                    (
                        str(path),
                        symbol,
                        day,
                        canonical(trade).decode(),
                        receive,
                        body,
                    ),
                )
        chunk_name = path.name.removesuffix(".jsonl.gz")
        if SHA.fullmatch(chunk_name) and plain.hexdigest() != chunk_name:
            raise RefusedError("original live journal chunk digest differs")
        if fingerprint(path) != before:
            raise PausedError("live file changed during indexing; rediscover next poll")
        return digest, groups

    def _refresh(self, scratch: sqlite3.Connection) -> tuple[set[str], int]:
        paths = live_files(self.config.live_root)
        self.db.execute("DELETE FROM current_files")
        self.db.executemany("INSERT INTO current_files VALUES(?)", ((str(path),) for path in paths))
        self.db.commit()
        decoded: set[str] = set()
        changed = 0
        for path in paths:
            self._check()
            before = fingerprint(path)
            old = self.db.execute(
                "SELECT stat,verified_after_ctime_ns FROM files WHERE path=?", (str(path),)
            ).fetchone()
            if (
                old
                and old[0] == canonical(before).decode()
                and type(old[1]) is int
                and old[1] > before[-1]
            ):
                continue
            changed += 1
            error, digest, barrier = "", "", 0
            groups: dict[tuple[str, str], int] = {}
            try:
                digest, groups, barrier = self._decode(path, before, scratch)
                decoded.add(str(path))
            except RetryableError as exc:
                raise PausedError(str(exc)) from exc
            except SealedReadError as exc:
                error, barrier = str(exc), exc.barrier
                scratch.execute("DELETE FROM records WHERE source=?", (str(path),))
            self.db.execute("DELETE FROM members WHERE file=?", (str(path),))
            self.db.executemany(
                "INSERT INTO members VALUES(?,?,?,?)",
                ((str(path), symbol, day, count) for (symbol, day), count in groups.items()),
            )
            self.db.execute(
                "INSERT OR REPLACE INTO files VALUES(?,?,?,?,?)",
                (
                    str(path),
                    canonical(before).decode(),
                    digest,
                    error,
                    barrier,
                ),
            )
            self.db.commit()
        # These are disposable derived summaries, never retained original bytes.
        self.db.execute("DELETE FROM members WHERE file NOT IN (SELECT path FROM current_files)")
        self.db.execute("DELETE FROM files WHERE path NOT IN (SELECT path FROM current_files)")
        self.db.execute(
            "DELETE FROM jobs WHERE NOT EXISTS(SELECT 1 FROM members m "
            "WHERE m.symbol=jobs.symbol AND m.day=jobs.day)"
        )
        self.db.commit()
        return decoded, changed

    def _catalogue(self) -> tuple[dict[tuple[str, str, str], Archive], int]:
        rows: dict[tuple[str, str, str], Archive] = {}
        undated = 0
        for row in self.archives():
            key = dated_archive(row, self.config.symbols)
            if key is None:
                undated += 1
            elif key in rows:
                raise RefusedError("duplicate dated archive catalogue entry")
            else:
                rows[key] = row
        return rows, undated

    def _source(
        self,
        symbol: str,
        day: str,
        catalogue: dict[tuple[str, str, str], Archive],
    ) -> tuple[Archive, Path, dict[str, Any]] | None:
        for period, date in (("daily", day), ("monthly", day[:7])):
            row = catalogue.get((symbol, period, date))
            if row is None:
                continue
            path = self.config.archive_root / row.key
            try:
                before = fingerprint(path)
            except FileNotFoundError:
                continue
            mark_path = path.with_name(path.name + ".public-history.ok.json")
            try:
                mark = read_json(mark_path)
            except FileNotFoundError:
                continue
            digest = mark.get("sha256")
            if (
                mark.get("owner") != HISTORY_OWNER
                or mark.get("archive") != row.identity()
                or not (isinstance(digest, str) and SHA.fullmatch(digest))
            ):
                raise RefusedError("archive verification receipt identity differs")
            proof = 0
            for candidate in (source_mark_path(self.config.output_root, row, before), mark_path):
                try:
                    value = read_json(candidate)
                except FileNotFoundError:
                    continue
                if (
                    value.get("archive") == row.identity()
                    and value.get("sha256") == digest
                    and value.get("owner") in {OWNER, HISTORY_OWNER}
                    and sealed(value, before)
                ):
                    proof = uint(value["verified_after_ctime_ns"])
                    break
            return (
                row,
                path,
                {
                    "stat": before,
                    "mark_stat": fingerprint(mark_path),
                    "sha256": digest,
                    "verified_after_ctime_ns": proof,
                    "cache_policy": CACHE_POLICY,
                },
            )
        return None

    def _snapshots(self, symbol: str, day: str) -> list[dict[str, Any]]:
        return [
            {
                "path": path,
                "stat": json.loads(info),
                "sha256": digest,
                "verified_after_ctime_ns": barrier,
            }
            for path, info, digest, barrier in self.db.execute(
                "SELECT f.path,f.stat,f.sha,f.verified_after_ctime_ns "
                "FROM files f JOIN members m ON m.file=f.path "
                "WHERE m.symbol=? AND m.day=? ORDER BY f.path",
                (symbol, day),
            )
        ]

    @staticmethod
    def _indexed(
        scratch: sqlite3.Connection,
        symbol: str,
        day: str,
        snapshots: list[dict[str, Any]],
    ) -> IndexedLive:
        def rows() -> Iterator[LiveRecord]:
            for source, trade, receive, raw in scratch.execute(
                "SELECT source,business,receive,raw FROM records "
                "WHERE symbol=? AND day=? ORDER BY rowid",
                (symbol, day),
            ):
                yield LiveRecord(Path(source), symbol, json.loads(trade), receive, raw)

        return IndexedLive(snapshots, rows)

    def _run_jobs(  # noqa: C901, PLR0912 -- One job's actual durable retry/terminal checkpoint lifetime.
        self,
        scratch: sqlite3.Connection,
        decoded: set[str],
        catalogue: dict[tuple[str, str, str], Archive],
    ) -> list[dict[str, Any]]:
        processed: list[dict[str, Any]] = []
        groups = self.db.execute(
            "SELECT DISTINCT symbol,day FROM members ORDER BY day,symbol"
        ).fetchall()
        for symbol, day in groups:
            if day >= utc_day(self.clock()):
                continue
            self._check()
            snapshots = self._snapshots(symbol, day)
            selected = self._source(symbol, day, catalogue)
            key = self._job_key(snapshots, selected)
            old = self.db.execute(
                "SELECT input,status FROM jobs WHERE symbol=? AND day=?", (symbol, day)
            ).fetchone()
            if old and old[0] == key and old[1] != "RETRY_PENDING":
                continue
            status, receipt, error = "WAITING_ARCHIVE", "", ""
            if selected is not None:
                if len(processed) >= self.config.max_jobs:
                    continue
                for snapshot in snapshots:
                    path = Path(snapshot["path"])
                    if str(path) not in decoded:
                        digest, groups_now, _barrier = self._decode(path, snapshot["stat"], scratch)
                        previous = {
                            (s, d): n
                            for s, d, n in self.db.execute(
                                "SELECT symbol,day,rows FROM members WHERE file=?", (str(path),)
                            )
                        }
                        if digest != snapshot["sha256"] or groups_now != previous:
                            raise PausedError("indexed source changed; rediscover next poll")
                        decoded.add(str(path))
                try:
                    result = reconcile_day(
                        Request(
                            selected[1],
                            selected[0],
                            tuple(Path(item["path"]) for item in snapshots),
                            symbol,
                            day,
                            self.config.output_root,
                            self.clock(),
                            self._check,
                            self._indexed(scratch, symbol, day, snapshots),
                        )
                    )
                    status, receipt = result["status"], result["receipt"]
                    current = self._source(symbol, day, catalogue)
                    if (
                        current is None
                        or current[0] != selected[0]
                        or current[2]["stat"] != selected[2]["stat"]
                    ):
                        raise PausedError("archive changed before job checkpoint")
                    key = self._job_key(snapshots, current)
                except RetryableError as exc:
                    status, error = "RETRY_PENDING", str(exc)
                except RefusedError as exc:
                    status, error = "REFUSED", str(exc)
                except OSError as exc:
                    if exc.errno not in {errno.ENOSPC, errno.EDQUOT}:
                        raise
                    status, error = "RETRY_PENDING", str(exc)
                processed.append(
                    {
                        "symbol": symbol,
                        "day": day,
                        "status": status,
                        "receipt": receipt,
                        "error": error,
                    }
                )
            self.db.execute(
                "INSERT OR REPLACE INTO jobs VALUES(?,?,?,?,?,?)",
                (
                    symbol,
                    day,
                    key,
                    status,
                    receipt,
                    error,
                ),
            )
            self.db.commit()
        return processed

    @staticmethod
    def _job_key(
        snapshots: list[dict[str, Any]],
        selected: tuple[Archive, Path, dict[str, Any]] | None,
    ) -> str:
        return hashlib.sha256(
            canonical(
                {
                    "cache_policy": CACHE_POLICY,
                    "live": snapshots,
                    "archive": selected[0].identity() if selected else None,
                    "verification": selected[2] if selected else None,
                }
            )
        ).hexdigest()

    def poll(self) -> dict[str, Any]:
        changed = 0
        processed: list[dict[str, Any]] = []
        undated = 0
        try:
            self._check()
            catalogue, undated = self._catalogue()
            with (
                tempfile.TemporaryDirectory(dir=self.root, prefix=".poll-") as temporary,
                contextlib.closing(sqlite3.connect(Path(temporary) / "records.sqlite")) as scratch,
            ):
                scratch.execute("PRAGMA cache_size=-2048")
                scratch.execute(
                    "CREATE TABLE records(source TEXT,symbol TEXT,day TEXT,"
                    "business TEXT,receive INTEGER,raw BLOB)"
                )
                scratch.execute("CREATE INDEX record_group ON records(symbol,day)")
                decoded, changed = self._refresh(scratch)
                errors = self.db.execute(
                    "SELECT path,error FROM files WHERE error!='' ORDER BY path LIMIT ?",
                    (self.config.max_jobs,),
                ).fetchall()
                if errors:
                    raise RefusedError(f"live input index refused: {errors}")  # noqa: TRY301 -- Persist a visible poll refusal; unchanged invalid sources remain cached.
                processed = self._run_jobs(scratch, decoded, catalogue)
            status, error = "OK", ""
        except PausedError as exc:
            status, error = "PAUSED", str(exc)
        except (RefusedError, ValueError) as exc:
            status, error = "REFUSED", str(exc)
        except FileNotFoundError as exc:
            status, error = "PAUSED", f"input unavailable or changed; rediscover next poll: {exc}"
        except PermissionError as exc:
            status, error = "REFUSED", str(exc)
        counts = dict(self.db.execute("SELECT status,count(*) FROM jobs GROUP BY status"))
        attention = [
            {"symbol": symbol, "day": day, "status": state, "receipt": receipt, "error": detail}
            for symbol, day, state, receipt, detail in self.db.execute(
                "SELECT symbol,day,status,receipt,error FROM jobs "
                "WHERE status IN ('MISMATCH','REVIEW_REQUIRED','REFUSED','RETRY_PENDING') "
                "ORDER BY day,symbol LIMIT ?",
                (self.config.max_jobs,),
            )
        ]
        if status == "OK" and attention:
            status = "ATTENTION"
        elif status == "OK" and counts.get("WAITING_ARCHIVE"):
            status = "WAITING_ARCHIVE"
        report = {
            "owner": OWNER,
            "at_ms": self.clock(),
            "scope": "observed_live_business_days",
            "status": status,
            "error": error,
            "changed_files": changed,
            "indexed_files": self.db.execute("SELECT count(*) FROM files").fetchone()[0],
            "unpartitioned_archives": undated,
            "processed": processed,
            "job_counts": counts,
            "attention": attention,
        }
        try:
            publish(
                self.config.output_root / "progress" / "reconciliation.json",
                canonical(report),
                replace=True,
            )
        except RefusedError as exc:
            report["status_publication_error"] = str(exc)
        return report


def loop_cli(args: argparse.Namespace) -> int:
    """Only this CLI loads the existing installed stdlib history worker helpers."""
    history = history_helpers()
    symbols, inventory_sha = history.inventory(args.inventory)
    plan_path = (
        args.history_plan
        or args.archive_root / "manifests" / "public-history" / "aggTrades-plan.json"
    )
    cache_key: tuple[list[int], list[int]] | None = None
    cached: list[Archive] = []

    def catalogue() -> list[Archive]:
        nonlocal cache_key, cached
        current = fingerprint(args.inventory), fingerprint(plan_path)
        if current != cache_key:
            current_symbols, current_sha = history.inventory(args.inventory)
            if current_symbols != symbols or current_sha != inventory_sha:
                raise RefusedError("pinned inventory changed; restart with its actual catalogue")
            plan = history.read_json(plan_path)
            rows = history.plan_rows(plan, symbols, inventory_sha)
            cached = [Archive(**row.identity()) for row in rows]
            cache_key = current
        return cached

    def stop(_signum: int, _frame: FrameType | None) -> None:
        history.STOP.set()

    def checkpoint() -> None:
        if history.STOP.is_set():
            raise PausedError("reconciliation shutdown requested")

    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, stop)
    with contextlib.closing(
        Scheduler(
            LoopConfig(
                args.live_root, args.archive_root, args.output_root, tuple(symbols), args.max_jobs
            ),
            archives=catalogue,
            clock=history.utc_ms,
            check=checkpoint,
        )
    ) as scheduler:
        while not history.STOP.is_set():
            result = scheduler.poll()
            print(canonical(result).decode(), flush=True)
            if args.poll_once:
                return int(result["status"] in {"REFUSED", "ATTENTION"})
            try:
                history.wait(args.poll_seconds)
            except history.PausedError:
                break
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("once", "loop"), nargs="?", default="once")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--identity", type=Path, help="JSON with key,size,modified,etag")
    parser.add_argument("--live", type=Path, action="append", default=[])
    parser.add_argument("--symbol")
    parser.add_argument("--day")
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--observed-ms", type=int)
    parser.add_argument("--live-root", type=Path)
    parser.add_argument("--archive-root", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--history-plan", type=Path)
    parser.add_argument("--poll-seconds", type=int, default=DEFAULT_POLL_SECONDS)
    parser.add_argument("--max-jobs", type=int, default=SYMBOL_COUNT)
    parser.add_argument("--poll-once", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "loop":
        if (
            any(item is None for item in (args.live_root, args.archive_root, args.inventory))
            or args.poll_seconds <= 0
        ):
            parser.error(
                "loop requires --live-root --archive-root --inventory and positive --poll-seconds"
            )
        return loop_cli(args)
    if any(
        item is None
        for item in (args.archive, args.identity, args.symbol, args.day, args.observed_ms)
    ):
        parser.error("once requires --archive --identity --symbol --day --observed-ms")
    value = read_json(args.identity)
    row = Archive(value["key"], uint(value["size"]), value["modified"], value["etag"])
    report = reconcile_day(
        Request(
            args.archive,
            row,
            tuple(args.live),
            args.symbol,
            args.day,
            args.output_root,
            args.observed_ms,
        )
    )
    print(canonical(report).decode())
    return int(report["status"] not in {"MATCHED", "FILLED"})


if __name__ == "__main__":
    raise SystemExit(main())
