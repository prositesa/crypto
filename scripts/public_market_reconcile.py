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
import fcntl
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import urllib.parse
import urllib.request
import zipfile
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

OWNER = "public-market-reconcile-v1"
HISTORY_OWNER = "public-market-history-v1"
DAY_MS = 86_400_000
BLOCK = 1024 * 1024
MAX_LINE = 64 * 1024
MAX_METADATA = 64 * 1024
MAX_FILES = 100_000
MAX_ROWS = 1_000_000_000
CAPACITY_ROWS = 1000
CHECKSUM_FIELDS = 2
EXTRA_RESERVE = 20 * 10**9
CSV_FIELDS = 7
SHA = re.compile(r"[0-9a-f]{64}\Z")
SYMBOL = re.compile(r"[A-Z0-9_㐀-䶿一-鿿]+\Z")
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


def continue_job() -> None:
    """Default checkpoint; workers can inject shutdown/night/deadline admission."""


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
        raise RefusedError("disk free-space floor reached; all originals retained")


def file_sha(path: Path, check: Callable[[], None] = continue_job) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(BLOCK), b""):
            check()
            digest.update(block)
    return digest.hexdigest()


def publish(path: Path, body: bytes) -> None:
    mkdir(path.parent)
    capacity(path.parent, len(body))
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".reconcile-", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temporary.unlink()
            raise
    try:
        if temporary.read_bytes() != body:
            raise RefusedError("publication read-back differs")
        link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def link(temporary: Path, path: Path) -> None:
    try:
        os.link(temporary, path)
    except FileExistsError:
        fingerprint(path)
        if path.stat().st_size != temporary.stat().st_size or file_sha(path) != file_sha(temporary):
            raise RefusedError(f"immutable reconciliation differs, retained: {path}") from None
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
) -> str:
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
            and before[2] == row.size
            and isinstance(digest, str)
            and SHA.fullmatch(digest)
        ):
            return digest
    expected = official_checksum(row)
    if before[2] != row.size or file_sha(path, check) != expected or fingerprint(path) != before:
        raise RefusedError("official archive SHA/size differs; original retained")
    return expected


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
        link(self.temporary, path)
        return {
            "path": path.name,
            "rows": self.count,
            "sha256": file_sha(path),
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


def load_live(
    db: sqlite3.Connection,
    paths: list[Path],
    symbol: str,
    day: str,
    issues: PackedRows,
    check: Callable[[], None],
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    counts = dict.fromkeys(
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
    snapshots: list[dict[str, Any]] = []
    for path in paths:
        before = fingerprint(path)
        digest = file_sha(path, check)
        plain_digest = hashlib.sha256()
        with gzip.open(path, "rb") as source:
            for index, body in enumerate(lines(source)):
                if index % CAPACITY_ROWS == 0:
                    check()
                plain_digest.update(body)
                current_symbol, record, receive = live_record(body)
                if current_symbol != symbol:
                    counts["other_symbol"] += 1
                    continue
                trade_day = utc_day(uint(record[5]))
                if trade_day != utc_day(receive):
                    counts["receive_day_crossover"] += 1
                old = db.execute(
                    "SELECT business,seen FROM official WHERE id=?", (str(record[0]),)
                ).fetchone()
                if old and same_business(json.loads(old[0]), record):
                    counts["matched"] += 1
                    counts["duplicates"] += int(old[1] > 0)
                    db.execute("UPDATE official SET seen=seen+1 WHERE id=?", (str(record[0]),))
                else:
                    kind = "conflicting" if old else "extra" if trade_day == day else "outside_day"
                    counts[kind] += 1
                    issues.append(
                        {
                            "kind": kind,
                            "source": str(path),
                            "recorded": json.loads(body),
                            "official": json.loads(old[0]) if old else None,
                        }
                    )
        chunk_name = path.name.removesuffix(".jsonl.gz")
        if SHA.fullmatch(chunk_name) and plain_digest.hexdigest() != chunk_name:
            raise RefusedError("original live journal chunk digest differs")
        if fingerprint(path) != before:
            raise RefusedError("live file changed while reading; reconcile a fresh snapshot")
        snapshots.append({"path": str(path), "stat": before, "sha256": digest})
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


def reconcile_day(request: Request) -> dict[str, Any]:  # noqa: PLR0915 -- Transactional publication lifetime, with cleanup on every exit.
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
            raise RefusedError("reconciliation day already owned") from exc
        source_key = hashlib.sha256(
            canonical({"archive": r.archive.identity(), "stat": before})
        ).hexdigest()
        source_mark = r.output_root / "reconciliation" / "sources" / f"{source_key}.json"
        marks = [
            r.archive_path.with_name(r.archive_path.name + ".public-history.ok.json"),
            source_mark,
        ]
        digest = source_sha(r.archive_path, r.archive, before, marks, r.check)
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
                    counts, snapshots = load_live(db, paths, r.symbol, r.day, issues, r.check)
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
                    publish(
                        source_mark,
                        canonical(
                            {
                                "owner": OWNER,
                                "archive": r.archive.identity(),
                                "stat": before,
                                "sha256": digest,
                                "crc_replayed": True,
                            }
                        ),
                    )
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
                        "observed_ms": r.observed_ms,
                        "symbol": r.symbol,
                        "business_day": r.day,
                        "archive": r.archive.identity(),
                        "archive_stat": before,
                        "archive_sha256": digest,
                        "archive_rows": archive_count,
                        "archive_duplicate_rows": duplicate_count,
                        "official_day_rows": expected,
                        "matched_day_rows": expected - additions.count,
                        "archive_other_day_rows": db.execute(
                            "SELECT count(*) FROM official WHERE day!=?", (r.day,)
                        ).fetchone()[0],
                        "live_files": snapshots,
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
                    publish(receipt, canonical(report))
                    return {**report, "receipt": str(receipt)}
            finally:
                db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument(
        "--identity", type=Path, required=True, help="JSON with key,size,modified,etag"
    )
    parser.add_argument("--live", type=Path, action="append", default=[])
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--day", required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--observed-ms", type=int, required=True)
    args = parser.parse_args(argv)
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
