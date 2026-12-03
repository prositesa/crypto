"""Bounded, additive Binance USD-M aggTrade reconciliation; Linux, stdlib only.

The API consumes an explicit snapshot of live files, never a guessed receive-day
window. Its receipt qualifies that snapshot only. Original ZIPs and live bytes are
never edited. Missing business records have archive provenance, no invented live
event/receive time. Workers must rediscover files and reconcile again after late
arrivals. Futures CSV fields/milliseconds: binance/binance-public-data README.

History disk (HISTORY-DESIGN.md 5; decisions HISTORY-ON-USB-20261127, HISTORY-FULL-ON-USB-20261127):

    python -I public_market_reconcile.py loop --config C --run-dir R --live-root L
        [--output-root O (default L)] [--poll-seconds N] [--max-jobs N (default 1000)]
        [--poll-once]
    python -I public_market_reconcile.py check --config C [--run-dir R]

Standalone: it imports no other router script. The archive root comes from the config (schema 1, the
closed schema of deploy/router/history_move.py). Before every poll, and again before it treats a
missing archive file as absent, the read-only history guard (history_guard, copied verbatim from
history_move.py, with the move receipt) must pass; while it fails the loop prints
WAITING_HISTORY_DISK once per verdict change and publishes nothing, so no day is recorded as lacking
an archive; an OSError of a poll after which the guard fails (a disk pulled or failing mid-poll) is
the same WAITING_HISTORY_DISK. Reconcile never writes, creates or hashes anything under the history
root: an archive is used only when it carries a sealed public-history mark (owner
public-market-history-v1) of the plan row's exact version or reconcile's own sealed source mark in
the output root; otherwise (also a mark of another version, a re-published archive) that one job is
RETRY_PENDING, "awaiting owner verification". The catalogue is the format-2 aggTrades plan of
public_market_history.py (owner public-market-history-plan-v2: rows digest and totals checked):
the rows of the plan symbols it does not block; a symbol the plan blocks (an unresolved ZIP, an
unknown contract type, a refused listing) supplies no coverage. The live symbols are those of the
live files, any number of them (LIVE-DESIGN 9.1; no symbol list file is read): a settled live
(symbol, business day) becomes a job only when the plan has its daily or monthly row; the others
are counted in progress/reconciliation.json as unplanned or blocked (a total and the newest 50
days), never refused, never WAITING_ARCHIVE or attention, and become jobs once the plan lists
them. --max-jobs bounds the reconcile jobs of one poll whatever the number of symbols; the
report lists at most 50 of them. The worker lock is
<run_dir>/reconcile.worker.lock; the scheduler lock and index stay with the outputs. --run-dir,
when given, must be the config's run_dir exactly (history_move reads only that one): another
value exits 2 before anything is created. check is read-only and creates nothing.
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
import json
import os
import re
import shutil
import signal
import sqlite3
import stat
import sys
import tempfile
import threading
import time
import zipfile
import zlib
from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, TypeGuard, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator
    from types import FrameType

OWNER = "public-market-reconcile-v1"
HISTORY_OWNER = "public-market-history-v1"
PLAN_OWNER = "public-market-history-plan-v2"
PLAN_FORMAT = 2
CACHE_POLICY = "sealed-ctime-v2"
DAY_MS = 86_400_000
BLOCK = 1024 * 1024
MAX_LINE = 64 * 1024
MAX_METADATA = 64 * 1024
MAX_FILES = 100_000
MAX_ROWS = 1_000_000_000
CAPACITY_ROWS = 1000
NIGHT_BEGIN = 21
NIGHT_END = 3
DEFAULT_POLL_SECONDS = 60
EXTRA_RESERVE = 20 * 10**9
PRUNE_AGE_LIMIT = 3_650
CSV_FIELDS = 7
SHA = re.compile(r"[0-9a-f]{64}\Z")
SYMBOL = re.compile(r"[A-Z0-9_㐀-䶿一-鿿]+\Z")
SPARK_PART = re.compile(r"part-\d{5}-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}-c\d{3}\.zip\Z")
PLAN_PATH = ("manifests", "public-history", "aggTrades-plan.json")
PLAN_ROW_KEYS = frozenset({"key", "size", "modified", "etag"})
CONFIG = "/data/recorder/history.json"
# Reconcile jobs per poll by default (LIVE-DESIGN 9.1), whatever the number of live symbols.
DEFAULT_MAX_JOBS = 1000
# Rows of each report list (attention, processed jobs, a refused poll's live-file errors) and
# days of its uncovered counts: the size the report had with the pinned fifty symbols, kept
# apart from the job budget. Every poll prints and republishes the report.
REPORT_ROWS = 50
UNCOVERED = ("unplanned", "blocked")
WORKER_LOCK = "reconcile.worker.lock"
RUN_DIR_MODE = 0o700
# The live-file read barrier waits for the filesystem's next ctime tick without reading a clock:
# a bounded number of event waits (measured router ticks are about 10 ms).
BARRIER_TICKS = 500
BARRIER_TICK_S = 0.002
STOP = threading.Event()
SCHEMA = 1
CONFIG_KEYS = frozenset(
    {"schema", "root", "run_dir", "disk", "floor", "trades", "venues", "mbit", "rolling"}
)
DISK_KEYS = frozenset({"mount", "marker", "uuid", "min_bytes", "separate_from"})
FLOOR_KEYS = frozenset({"share", "extra_bytes"})
TRADE_VENUES = ("binance", "bybit", "okx", "kraken")
ARCHIVE_VENUES = ("bybit", "okx", "kraken")
MBIT_TOOLS = ("archive", "venues", "mirror")
ROLLING_KEYS = frozenset({"forecast_days", "growth_window_days", "full_margin_bytes"})
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
MONTH_RE = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])")
MIN_SAMPLE_DAYS = 7
MAX_DAYS = 3650
# rolling.growth_window_days at most: the growth counters keep 62 UTC days, today (left out of
# roll's forecast) and 61 complete ones; a longer window would silently shorten the average and
# class a year of backfill as steady.
MAX_WINDOW_DAYS = 61
# rolling.full_margin_bytes at least: public_market_history stops within one 1 MiB chunk of the
# floor and mirror within one of its small files (venues writes until below it); a margin of 0,
# or one below such a gap, is never reached and roll's full-disk trigger never fires (the
# deadlock at the floor).
MIN_FULL_MARGIN_BYTES = 10**9
HEADER = [
    "agg_trade_id",
    "price",
    "quantity",
    "first_trade_id",
    "last_trade_id",
    "transact_time",
    "is_buyer_maker",
]
AWAITING_OWNER = (
    "awaiting owner verification: no sealed public-history mark for this archive and stat"
)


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


class ConfigError(Exception):
    """The config file is missing or does not follow schema 1."""


class HistoryDiskWaitError(Exception):
    """The read-only history guard failed: nothing is read from, or published about, the root."""


def continue_job() -> None:
    """Default checkpoint; workers can inject shutdown/night/deadline admission."""


def utc_ms() -> int:
    return time.time_ns() // 1_000_000  # noqa: TID251 -- Standalone reconciliation observation time only.


def verification_barrier(path: Path, before: list[int], check: Callable[[], None]) -> int:
    """Start a live-file byte read after its filesystem has left the file's ctime tick.

    Used for live journal files only, never under the history root. A temporary probe in the
    file's folder is touched until its ctime passes the file's; bounded by BARRIER_TICKS event
    waits, so no clock is read.
    """
    with tempfile.TemporaryFile(dir=path.parent) as probe:
        for _ in range(BARRIER_TICKS):
            check()
            stamp = os.fstat(probe.fileno())
            if stamp.st_dev != before[0]:
                raise RetryableError("verification proof unavailable: probe on another filesystem")
            if stamp.st_ctime_ns > before[-1]:
                return stamp.st_ctime_ns
            if STOP.wait(BARRIER_TICK_S):
                raise PausedError("shutdown requested")
            os.utime(probe.fileno(), None)
    raise RetryableError("verification proof unavailable: filesystem ctime did not advance")


# ---------------------------------------------------------------- config (schema 1)


def _closed(value: object, keys: Iterable[str]) -> TypeGuard[dict[str, Any]]:
    return isinstance(value, dict) and set(value) == set(keys)


def _abs(value: object) -> bool:
    return (
        isinstance(value, str)
        and value.startswith("/")
        and "\0" not in value
        and os.path.normpath(value) == value
    )


def _int(value: object, low: int, high: int | None = None) -> bool:
    return type(value) is int and value >= low and (high is None or value <= high)


def _inside(path: str, parent: str) -> bool:
    return path != parent and path.startswith(parent.rstrip("/") + "/")


def _first(rules: Iterable[tuple[bool, str]]) -> str:
    return next((message for ok, message in rules if not ok), "")


def _from_ok(value: object) -> bool:
    return value == "earliest" or (isinstance(value, str) and MONTH_RE.fullmatch(value) is not None)


def _disk_problem(disk: object) -> str:
    if not _closed(disk, DISK_KEYS):
        return f"disk keys must be exactly {sorted(DISK_KEYS)}"
    marker, separate = disk["marker"], disk["separate_from"]
    return _first(
        (
            (_abs(disk["mount"]) and disk["mount"] != "/", "disk.mount must be absolute, not /"),
            (
                isinstance(marker, str) and marker not in {"", ".", ".."} and "/" not in marker,
                "disk.marker must be a plain file name",
            ),
            (
                isinstance(disk["uuid"], str) and UUID_RE.fullmatch(disk["uuid"]) is not None,
                "disk.uuid must be a lower-case UUID",
            ),
            (_int(disk["min_bytes"], 1), "disk.min_bytes must be a positive integer"),
            (
                isinstance(separate, list) and bool(separate) and all(map(_abs, separate)),
                "disk.separate_from must be a non-empty list of absolute paths",
            ),
        )
    )


def _paths_problem(cfg: dict[str, Any]) -> str:
    root, run_dir, mount = cfg["root"], cfg["run_dir"], cfg["disk"]["mount"]
    return _first(
        (
            (_abs(root) and _inside(root, mount), "root must be absolute and inside disk.mount"),
            (
                _abs(run_dir) and not _inside(run_dir, mount) and run_dir != mount,
                "run_dir must be absolute and outside disk.mount (it is NVMe program state)",
            ),
        )
    )


def _floor_problem(floor: object) -> str:
    if not _closed(floor, FLOOR_KEYS):
        return f"floor keys must be exactly {sorted(FLOOR_KEYS)}"
    share = floor["share"]
    return _first(
        (
            (
                isinstance(share, int | float) and not isinstance(share, bool) and 0 <= share < 1,
                "floor.share must be a number in [0, 1)",
            ),
            (_int(floor["extra_bytes"], 0), "floor.extra_bytes must be a non-negative integer"),
        )
    )


def _sections_problem(cfg: dict[str, Any]) -> str:
    trades, venues, mbit = cfg["trades"], cfg["venues"], cfg["mbit"]
    return _first(
        (
            (
                _closed(trades, TRADE_VENUES)
                and all(_closed(v, ("from",)) and _from_ok(v["from"]) for v in trades.values()),
                "trades must map binance, bybit, okx, kraken to {from: earliest|YYYY-MM}",
            ),
            (
                _closed(venues, ARCHIVE_VENUES)
                and all(
                    _closed(v, ("enabled",)) and type(v["enabled"]) is bool for v in venues.values()
                ),
                "venues must map bybit, okx, kraken to {enabled: true|false}",
            ),
            (
                _closed(mbit, MBIT_TOOLS) and all(_int(v, 0) for v in mbit.values()),
                "mbit must map archive, venues, mirror to a non-negative integer",
            ),
        )
    )


def _rolling_problem(rolling: object) -> str:
    if not _closed(rolling, ROLLING_KEYS):
        return f"rolling keys must be exactly {sorted(ROLLING_KEYS)}"
    return _first(
        (
            (_int(rolling["forecast_days"], 1, MAX_DAYS), "rolling.forecast_days out of range"),
            (
                _int(rolling["growth_window_days"], MIN_SAMPLE_DAYS, MAX_WINDOW_DAYS),
                f"rolling.growth_window_days must be {MIN_SAMPLE_DAYS}..{MAX_WINDOW_DAYS}",
            ),
            (
                _int(rolling["full_margin_bytes"], MIN_FULL_MARGIN_BYTES),
                f"rolling.full_margin_bytes must be an integer >= {MIN_FULL_MARGIN_BYTES}",
            ),
        )
    )


def config_problem(cfg: object) -> str:
    """ "" when cfg follows schema 1, else the first problem."""
    if not _closed(cfg, CONFIG_KEYS):
        return f"keys must be exactly {sorted(CONFIG_KEYS)}"
    if type(cfg["schema"]) is not int or cfg["schema"] != SCHEMA:
        return f"schema must be {SCHEMA}"
    return (
        _disk_problem(cfg["disk"])
        or _paths_problem(cfg)
        or _floor_problem(cfg["floor"])
        or _sections_problem(cfg)
        or _rolling_problem(cfg["rolling"])
    )


def load_config(path: Path) -> dict[str, Any]:
    try:
        cfg = json.loads(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    problem = config_problem(cfg)
    if problem:
        raise ConfigError(f"{path}: {problem}")
    return cast("dict[str, Any]", cfg)


def run_dir_problem(given: str | None, cfg: dict[str, Any]) -> str:
    """A --run-dir other than the config's run_dir, compared as given (like venues.py), is
    refused: history_move reads only the config's run_dir, so a worker locked elsewhere would
    be invisible to it. The config's run_dir is absolute and outside disk.mount (config_problem)."""
    if given is None or given == cfg["run_dir"]:
        return ""
    return f"--run-dir {given} is not the config's run_dir {cfg['run_dir']}"


# ---------------------------------------------------------------- guard (read-only here)


def history_guard(config: dict[str, Any], *, need_receipt: bool) -> str:  # noqa: C901, PLR0911, PLR0912 -- One verbatim guard for every history tool (design 3.1); a test keeps the copies AST-identical.
    """The history-disk guard of HISTORY-DESIGN 3.1: "" when the root may be written, else the first
    failing check as "<check>: <detail>". It reads no clock and writes nothing. 1 root canonical
    (no symlink) inside the mount; 2 the marker is a regular file holding the configured UUID; 3
    statvfs f_fsid equals the ext4 fsid of that UUID (low 8 bytes XOR high 8 bytes, little-endian);
    4 the filesystem is larger than min_bytes; 5 the mount is on its own device and the root on the
    mount's; 6 both are owned by this uid and not group- or world-writable; 7 (need_receipt: the
    data tools) <root>/manifests/move/receipt.json is complete for this root and disk."""
    try:
        disk = config["disk"]
        root, mount, uuid = config["root"], disk["mount"], disk["uuid"]
        marker = Path(mount, disk["marker"])
        separate = [Path(path) for path in disk["separate_from"]]
        min_bytes = disk["min_bytes"]
    except (KeyError, TypeError) as exc:
        return f"config: {type(exc).__name__}: {exc}"
    if not (
        isinstance(root, str)
        and isinstance(mount, str)
        and isinstance(uuid, str)
        and type(min_bytes) is int
        and re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", uuid)
    ):
        return "config: root, mount, uuid or min_bytes malformed"
    home, top = Path(mount), Path(root)
    if not (
        home.is_absolute()
        and str(home.resolve()) == mount
        and str(top.resolve()) == root
        and top.is_relative_to(home)
        and top != home
    ):
        return f"path: {root} is not a canonical path inside {mount} (no symlink allowed)"
    try:
        marked = marker.lstat()
    except OSError as exc:
        return f"marker: {marker}: {exc}"
    if not stat.S_ISREG(marked.st_mode):
        return f"marker: {marker} is not a regular file"
    try:
        fd = os.open(marker, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            opened = os.fstat(fd)
            text = os.read(fd, 2 * len(uuid)).decode("utf-8").strip()
        finally:
            os.close(fd)
    except (OSError, ValueError) as exc:
        return f"marker: {marker}: {exc}"
    if (opened.st_dev, opened.st_ino) != (marked.st_dev, marked.st_ino) or text != uuid:
        return f"marker: {marker} is not a regular file holding {uuid}"
    try:
        fs = os.statvfs(mount)
    except OSError as exc:
        return f"fsid: statvfs {mount}: {exc}"
    raw = bytes.fromhex(uuid.replace("-", ""))
    if fs.f_fsid != int.from_bytes(raw[:8], "little") ^ int.from_bytes(raw[8:], "little"):
        return f"fsid: {mount} is not the filesystem of disk {uuid}"
    if fs.f_blocks * fs.f_frsize <= min_bytes:
        return f"size: {mount} holds {fs.f_blocks * fs.f_frsize} bytes, not more than {min_bytes}"
    try:
        held = home.lstat()
        others = {path.stat().st_dev for path in separate}
    except OSError as exc:
        return f"device: {exc}"
    if not stat.S_ISDIR(held.st_mode) or held.st_dev in others:
        return f"device: {mount} is not a directory on its own filesystem"
    if held.st_uid != os.getuid():
        return f"mount-owner: {mount} is owned by uid {held.st_uid}, not {os.getuid()}"
    if held.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return f"mount-mode: {mount} is group- or world-writable ({oct(held.st_mode & 0o777)})"
    try:
        rooted = top.lstat()
    except FileNotFoundError:
        return f"root-missing: {root}"
    except OSError as exc:
        return f"root: {root}: {exc}"
    if not stat.S_ISDIR(rooted.st_mode) or rooted.st_dev != held.st_dev:
        return f"root: {root} is not a directory on the filesystem of {mount}"
    if rooted.st_uid != os.getuid() or rooted.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return f"root-mode: {root} must be owned by uid {os.getuid()}, not group/world-writable"
    if not need_receipt:
        return ""
    try:
        receipt = json.loads(Path(root, "manifests", "move", "receipt.json").read_bytes())
    except (OSError, ValueError) as exc:
        return f"receipt: {exc}"
    if (
        not isinstance(receipt, dict)
        or receipt.get("status") != "complete"
        or receipt.get("root") != root
        or receipt.get("disk_uuid") != uuid
    ):
        return "receipt: the move receipt is not complete for this root and disk"
    return ""


# ---------------------------------------------------------------- reconciliation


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


def source_sha(row: Archive, before: list[int], marks: list[Path]) -> tuple[str, int]:
    """The digest and read barrier of a sealed mark of this exact archive and stat: the history
    owner's mark or reconcile's own source mark. Never a hash of the history file itself."""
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
    raise RetryableError(AWAITING_OWNER)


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


@dataclass(frozen=True)
class Request:
    archive_path: Path
    archive: Archive
    live_paths: tuple[Path, ...]
    symbol: str
    day: str
    output_root: Path
    observed_ms: int
    indexed_live: IndexedLive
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
            raise RetryableError("reconciliation day already owned") from exc
        mark = source_mark_path(r.output_root, r.archive, before)
        marks = [
            mark,
            r.archive_path.with_name(r.archive_path.name + ".public-history.ok.json"),
        ]
        digest, barrier = source_sha(r.archive, before, marks)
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
                        "live_scope": "symbol_business_day_projection",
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
class PrunePolicy:
    """Binance live receive-day removal. Off unless the live settings file turns it on."""

    enabled: bool = False
    min_age_days: int = 7


@dataclass(frozen=True)
class LoopConfig:
    live_root: Path
    archive_root: Path
    output_root: Path
    max_jobs: int = DEFAULT_MAX_JOBS  # reconcile jobs per poll, 1..MAX_FILES
    prune: PrunePolicy = field(default_factory=PrunePolicy)


def night(stamp: int) -> bool:
    hour = (uint(stamp) // 3_600_000) % 24
    return hour >= NIGHT_BEGIN or hour < NIGHT_END


def raw_chunk(path: Path) -> bool:
    """A recorder chunk; the recorder later merges a closed day into sealed.jsonl.gz."""
    name = path.name
    return name.endswith(".jsonl.gz") and SHA.fullmatch(name.removesuffix(".jsonl.gz")) is not None


def live_files(root: Path, today: str) -> tuple[list[Path], str]:
    """Every published file of each settled receive day, and the first unsettled day.

    A receive day settles once it is closed and the recorder has sealed its raw
    chunks into one sealed.jsonl.gz, which it does after midnight. Indexing the
    chunks first would decode every record twice (chunk, then sealed file) and
    count each chunk against MAX_FILES. Chunks still present a day later (a seal
    that failed) are indexed as they are, so no closed day is withheld for long.
    """
    yesterday = (dt.date.fromisoformat(today) - dt.timedelta(days=1)).isoformat()
    folder = root / "trades" / "binance"
    try:
        folder.lstat()
    except FileNotFoundError:
        return [], today
    if folder.is_symlink() or any(parent.is_symlink() for parent in folder.parents):
        raise RefusedError("live root symlink refused")
    paths: list[Path] = []
    settled = today
    for receive_folder in sorted(folder.iterdir()):
        if receive_folder.name.startswith("."):
            continue
        if receive_folder.is_symlink() or not receive_folder.is_dir():
            raise RefusedError("unexpected live receive partition")
        if dt.date.fromisoformat(receive_folder.name).isoformat() != receive_folder.name:
            raise RefusedError("invalid receive partition name")
        if receive_folder.name >= today:
            continue  # Open receive day: raw chunks only.
        files = sorted(receive_folder.iterdir())
        if receive_folder.name == yesterday and any(raw_chunk(path) for path in files):
            settled = yesterday  # Closed, but the recorder has not sealed it yet.
            continue
        receive_day_files(files, paths)
    return paths, settled


def receive_day_files(files: list[Path], paths: list[Path]) -> None:
    for path in files:
        if path.name.startswith("."):
            continue
        if path.name != "sealed.jsonl.gz" and not raw_chunk(path):
            raise RefusedError(f"unknown published live file, preserved: {path}")
        fingerprint(path)
        paths.append(path)
        if len(paths) > MAX_FILES:
            raise RefusedError("live file inventory exceeds bounded job size")


def dated_archive(row: Archive) -> tuple[str, str, str] | None:
    """The (symbol, period, date) a catalogue row covers, or None for an undated artifact; the
    catalogue holds only plan rows, so any symbol of them is accepted (LIVE-DESIGN 9.1)."""
    parts = row.key.split("/")
    if (
        len(parts) != CSV_FIELDS
        or parts[:3] != ["data", "futures", "um"]
        or parts[4] != "aggTrades"
    ):
        raise RefusedError("archive catalogue outside USD-M aggTrades")
    period, symbol, filename = parts[3], parts[5], parts[6]
    if period not in {"daily", "monthly"}:
        raise RefusedError("archive catalogue outside the daily and monthly periods")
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
    cache rows after rediscovery. The only unlink is a sealed Binance receive-day
    after section 10: verified archive, ledger, then PRUNED. Bybit, OKX and Kraken stay.
    Jobs exist only for groups the plan covers; the table uncovered holds the other
    settled groups (unplanned or blocked) for the report, with no job row.
    archives returns the plan's usable rows; blocked, called right after it, the
    symbols the same plan blocks (empty by default).
    """

    def __init__(
        self,
        config: LoopConfig,
        *,
        archives: Callable[[], list[Archive]],
        clock: Callable[[], int],
        check: Callable[[], None] = continue_job,
        disk: Callable[[], str] = lambda: "",
        blocked: Callable[[], frozenset[str]] = frozenset,
    ) -> None:
        if type(config.max_jobs) is not int or not 0 < config.max_jobs <= MAX_FILES:
            raise RefusedError("bounded scheduler required: 1 <= max_jobs <= MAX_FILES")
        self.config, self.archives, self.clock, self.external_check = config, archives, clock, check
        self.blocked = blocked
        # The read-only history guard ("" when the archive root may be read).
        self.disk = disk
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
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS uncovered(symbol TEXT,day TEXT,"
                "reason TEXT NOT NULL,PRIMARY KEY(symbol,day))"
            )
            self.db.execute("CREATE INDEX IF NOT EXISTS uncovered_days ON uncovered(reason,day)")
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

    def _disk_present(self) -> None:
        """A missing archive file counts as absent only while the history guard passes."""
        verdict = self.disk()
        if verdict:
            raise HistoryDiskWaitError(verdict)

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
                # Any symbol of the SYMBOL grammar (live_record checks it): coverage is the plan's.
                symbol, trade, receive = live_record(body)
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

    def _refresh(self, scratch: sqlite3.Connection) -> tuple[set[str], int, str]:
        paths, settled = live_files(self.config.live_root, utc_day(self.clock()))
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
            "DELETE FROM jobs WHERE status!='PRUNED' AND NOT EXISTS("
            "SELECT 1 FROM members m WHERE m.symbol=jobs.symbol AND m.day=jobs.day)"
        )
        self.db.execute(
            "DELETE FROM uncovered WHERE NOT EXISTS(SELECT 1 FROM members m "
            "WHERE m.symbol=uncovered.symbol AND m.day=uncovered.day)"
        )
        self.db.commit()
        return decoded, changed, settled

    def _catalogue(self) -> tuple[dict[tuple[str, str, str], Archive], int, frozenset[str]]:
        rows: dict[tuple[str, str, str], Archive] = {}
        undated = 0
        entries = self.archives()
        blocked = frozenset(self.blocked())  # the symbols the plan of these rows blocks
        for row in entries:
            key = dated_archive(row)
            if key is None:
                undated += 1
            elif key in rows:
                raise RefusedError("duplicate dated archive catalogue entry")
            else:
                rows[key] = row
        return rows, undated, blocked

    def _covered(
        self,
        catalogue: dict[tuple[str, str, str], Archive],
        blocked: frozenset[str],
        settled: str,
    ) -> list[tuple[str, str]]:
        """The settled live groups the plan covers, in job order; each other settled group is
        recorded as unplanned (no daily or monthly plan row for its day) or blocked (the plan
        blocks its symbol) and has no job row (LIVE-DESIGN 9.1)."""
        covered: list[tuple[str, str]] = []
        groups = self.db.execute(
            "SELECT DISTINCT symbol,day FROM members ORDER BY day,symbol"
        ).fetchall()
        for symbol, day in groups:
            # Trades of day D received after midnight sit in receive day D+1, so D is
            # reconciled once, after receive day D+1 has settled (closed and sealed).
            if (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat() >= settled:
                continue
            self._check()
            reason = self._coverage(symbol, day, catalogue, blocked)
            self._record_coverage(symbol, day, reason)
            if not reason:
                covered.append((symbol, day))
        return covered

    @staticmethod
    def _coverage(
        symbol: str,
        day: str,
        catalogue: dict[tuple[str, str, str], Archive],
        blocked: frozenset[str],
    ) -> str:
        """The empty reason when the plan covers the group, else why not (one of UNCOVERED)."""
        if symbol in blocked:
            return "blocked"
        keys = ((symbol, "daily", day), (symbol, "monthly", day[:7]))
        return "" if any(key in catalogue for key in keys) else "unplanned"

    def _record_coverage(self, symbol: str, day: str, reason: str) -> None:
        """Keep the uncovered row of one group ("" when the plan covers it). An uncovered group
        has no job row: its DELETE runs even when the stored reason is unchanged (normally a
        no-op), so a row an older release left in the same index never stays, a job never
        outlives its plan row and a group the plan lists later starts as a new job."""
        old = self.db.execute(
            "SELECT reason FROM uncovered WHERE symbol=? AND day=?", (symbol, day)
        ).fetchone()
        stored = old[0] if old else ""
        if reason:
            self.db.execute(
                "DELETE FROM jobs WHERE symbol=? AND day=? AND status!='PRUNED'",
                (symbol, day),
            )
            if stored != reason:
                self.db.execute(
                    "INSERT OR REPLACE INTO uncovered VALUES(?,?,?)", (symbol, day, reason)
                )
        elif stored:
            self.db.execute("DELETE FROM uncovered WHERE symbol=? AND day=?", (symbol, day))
        self.db.commit()  # no open transaction is left behind (a no-op when nothing changed)

    def _uncovered_report(self) -> dict[str, dict[str, Any]]:
        """Per reason: the number of uncovered live groups, their per-day counts for the newest
        REPORT_ROWS business days and how many older days the total also holds; the index
        keeps every group."""
        report: dict[str, dict[str, Any]] = {}
        for reason in UNCOVERED:
            total, days = self.db.execute(
                "SELECT count(*),count(DISTINCT day) FROM uncovered WHERE reason=?", (reason,)
            ).fetchone()
            newest = dict(
                self.db.execute(
                    "SELECT day,count(*) FROM uncovered WHERE reason=? "
                    "GROUP BY day ORDER BY day DESC LIMIT ?",
                    (reason, REPORT_ROWS),
                ).fetchall()
            )
            report[reason] = {"total": total, "days": newest, "older_days": days - len(newest)}
        return report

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
                self._disk_present()
                continue
            mark_path = path.with_name(path.name + ".public-history.ok.json")
            try:
                mark = read_json(mark_path)
            except FileNotFoundError:
                self._disk_present()
                continue
            digest = mark.get("sha256")
            if not (
                mark.get("owner") == HISTORY_OWNER
                and mark.get("archive") == row.identity()
                and isinstance(digest, str)
                and SHA.fullmatch(digest)
            ):
                # The owner has not verified this exact archive version yet (a re-published
                # archive, or a re-upload before its re-seal): this one job stays RETRY
                # "awaiting owner verification" (_run_jobs, without decoding its live day),
                # never a refusal of the whole poll (design 5).
                digest = None
            proof = 0
            candidates = (source_mark_path(self.config.output_root, row, before), mark_path)
            for candidate in candidates if digest is not None else ():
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
        groups: list[tuple[str, str]],
    ) -> list[dict[str, Any]]:
        """The jobs of the covered settled groups (_covered), at most max_jobs reconciled."""
        processed: list[dict[str, Any]] = []
        for symbol, day in groups:
            self._check()
            snapshots = self._snapshots(symbol, day)
            selected = self._source(symbol, day, catalogue)
            key = self._job_key(snapshots, selected)
            old = self.db.execute(
                "SELECT input,status,error FROM jobs WHERE symbol=? AND day=?", (symbol, day)
            ).fetchone()
            if old and old[1] == "PRUNED":
                continue
            # A mark of another archive version (sha256 None) could only reach source_sha's
            # RETRY in reconcile_day: the job is RETRY_PENDING at once, with no live decode and no
            # max_jobs slot, and an unchanged one is not rewritten (design 5).
            awaiting = selected is not None and selected[2]["sha256"] is None
            if (
                old
                and old[0] == key
                and (old[1] != "RETRY_PENDING" or (awaiting and old[2] == AWAITING_OWNER))
            ):
                continue
            status, receipt, error = "WAITING_ARCHIVE", "", ""
            if awaiting:
                status, error = "RETRY_PENDING", AWAITING_OWNER
            elif selected is not None:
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
                            self._indexed(scratch, symbol, day, snapshots),
                            self._check,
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

    def _prune(self, catalogue: dict[tuple[str, str, str], Archive]) -> int:
        """Delete at most one sealed Binance receive-day after LIVE-DESIGN section 10.

        The new day keeps recording. Bybit, OKX, Kraken and reconcile outputs are untouched.
        A ledger that survived a crash is finished before any newer day is considered.
        """
        policy = self.config.prune
        if not policy.enabled or self.disk():
            return 0
        try:
            if self._finish_pruned_ledger(catalogue):
                return 1
            found = self._oldest_prunable(catalogue, policy.min_age_days)
            if found is None:
                return 0
            path, day, digest, groups = found
            self._write_prune_ledger(path, day, digest, groups)
            self._mark_pruned(groups)
            self._unlink_live(path)
        except RetryableError:
            return 0
        return 1

    def _finish_pruned_ledger(self, catalogue: dict[tuple[str, str, str], Archive]) -> bool:
        folder = self.config.output_root / "reconciliation" / "pruned" / "binance"
        if not folder.is_dir() or folder.is_symlink():
            return False
        for ledger in sorted(folder.glob("*.json")):
            if ledger.is_symlink():
                continue
            day = ledger.name.removesuffix(".json")
            live = self.config.live_root / "trades" / "binance" / day / "sealed.jsonl.gz"
            if not live.is_file() or live.is_symlink():
                continue
            found = self._prunable(live, day, catalogue, self.config.prune.min_age_days)
            if found is None:
                continue
            self._mark_pruned(found[3])
            self._unlink_live(live)
            return True
        return False

    def _oldest_prunable(
        self, catalogue: dict[tuple[str, str, str], Archive], min_age_days: int
    ) -> tuple[Path, str, str, list[tuple[str, str, str]]] | None:
        root = self.config.live_root / "trades" / "binance"
        if not root.is_dir() or root.is_symlink():
            return None
        days: list[str] = []
        for entry in root.iterdir():
            if entry.is_symlink() or not entry.is_dir():
                continue
            try:
                if dt.date.fromisoformat(entry.name).isoformat() != entry.name:
                    continue
            except ValueError:
                continue
            days.append(entry.name)
        for day in sorted(days):
            ledger = self.root / "pruned" / "binance" / f"{day}.json"
            if ledger.exists():
                continue
            path = root / day / "sealed.jsonl.gz"
            found = self._prunable(path, day, catalogue, min_age_days)
            if found is not None:
                return found
        return None

    def _sealed_stat(self, path: Path, day: str, min_age_days: int) -> list[int] | None:
        expected = self.config.live_root / "trades" / "binance" / day / "sealed.jsonl.gz"
        if path != expected or path.is_symlink() or not path.is_file():
            return None
        try:
            received = dt.date.fromisoformat(day)
            today = dt.date.fromisoformat(utc_day(self.clock()))
            current = fingerprint(path)
        except (ValueError, RefusedError, OSError):
            return None
        if received >= today - dt.timedelta(days=min_age_days):
            return None
        return current

    def _prunable(
        self,
        path: Path,
        day: str,
        catalogue: dict[tuple[str, str, str], Archive],
        min_age_days: int,
    ) -> tuple[Path, str, str, list[tuple[str, str, str]]] | None:
        current = self._sealed_stat(path, day, min_age_days)
        if current is None:
            return None
        row = self.db.execute(
            "SELECT stat,sha,error FROM files WHERE path=?", (str(path),)
        ).fetchone()
        if (
            row is None
            or row[2]
            or not isinstance(row[0], str)
            or not isinstance(row[1], str)
            or json.loads(row[0]) != current
            or not SHA.fullmatch(row[1])
        ):
            return None
        members = self.db.execute(
            "SELECT symbol,day FROM members WHERE file=? ORDER BY symbol,day", (str(path),)
        ).fetchall()
        if not members:
            return None
        groups: list[tuple[str, str, str]] = []
        for symbol, business_day in members:
            receipt = self._covered_receipt(path, current, symbol, business_day, catalogue)
            if receipt is None:
                return None
            groups.append((symbol, business_day, receipt))
        return path, day, row[1], groups

    def _covered_receipt(
        self,
        path: Path,
        current: list[int],
        symbol: str,
        business_day: str,
        catalogue: dict[tuple[str, str, str], Archive],
    ) -> str | None:
        """The receipt name when this symbol-day is a sealed MATCHED, FILLED or PRUNED archive."""
        uncovered = self.db.execute(
            "SELECT 1 FROM uncovered WHERE symbol=? AND day=?", (symbol, business_day)
        ).fetchone()
        job = self.db.execute(
            "SELECT status,receipt FROM jobs WHERE symbol=? AND day=?", (symbol, business_day)
        ).fetchone()
        if (
            uncovered
            or job is None
            or job[0] not in {"MATCHED", "FILLED", "PRUNED"}
            or not isinstance(job[1], str)
        ):
            return None
        try:
            receipt = read_json(Path(job[1]))
            listed = [
                item
                for item in receipt.get("live_files", ())
                if isinstance(item, dict) and item.get("path") == str(path)
            ]
            selected = self._source(symbol, business_day, catalogue)
        except (RefusedError, OSError, ValueError):
            return None
        archive = selected[1] if selected is not None else None
        proof = selected[2] if selected is not None else {}
        if (
            len(listed) != 1
            or listed[0].get("stat") != current
            or selected is None
            or proof.get("sha256") is None
            or not proof.get("verified_after_ctime_ns")
            or archive is None
            or not archive.is_relative_to(self.config.archive_root)
        ):
            return None
        return Path(job[1]).name

    def _write_prune_ledger(
        self, path: Path, day: str, digest: str, groups: list[tuple[str, str, str]]
    ) -> None:
        body = {
            "owner": OWNER,
            "day": day,
            "path": str(path),
            "size": path.stat().st_size,
            "sha256": digest,
            "groups": [
                {"symbol": symbol, "day": business_day, "receipt": receipt}
                for symbol, business_day, receipt in groups
            ],
        }
        publish(
            self.root / "pruned" / "binance" / f"{day}.json",
            canonical(body),
            check=self._check,
        )

    def _mark_pruned(self, groups: list[tuple[str, str, str]]) -> None:
        for symbol, business_day, _receipt in groups:
            self.db.execute(
                "UPDATE jobs SET status='PRUNED', error='' "
                "WHERE symbol=? AND day=? AND status IN ('MATCHED','FILLED')",
                (symbol, business_day),
            )
        self.db.commit()

    def _unlink_live(self, path: Path) -> None:
        self._check()
        path.unlink(missing_ok=True)
        fsync_dir(path.parent)

    def waiting(self, verdict: str) -> dict[str, Any]:
        """The report of a poll the history guard refused: printed, never published."""
        return {
            "owner": OWNER,
            "at_ms": self.clock(),
            "scope": "observed_live_business_days",
            "status": "WAITING_HISTORY_DISK",
            "error": verdict,
            "processed": [],
        }

    def poll(self) -> dict[str, Any]:
        verdict = self.disk()
        if verdict:
            return self.waiting(verdict)
        try:
            return self._poll()
        except HistoryDiskWaitError as exc:
            return self.waiting(str(exc))

    def _poll(self) -> dict[str, Any]:
        changed = 0
        processed: list[dict[str, Any]] = []
        undated = 0
        try:
            self._check()
            catalogue, undated, blocked = self._catalogue()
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
                decoded, changed, settled = self._refresh(scratch)
                errors = self.db.execute(
                    "SELECT path,error FROM files WHERE error!='' ORDER BY path LIMIT ?",
                    (REPORT_ROWS,),
                ).fetchall()
                if errors:
                    raise RefusedError(f"live input index refused: {errors}")  # noqa: TRY301 -- Persist a visible poll refusal; unchanged invalid sources remain cached.
                groups = self._covered(catalogue, blocked, settled)
                processed = self._run_jobs(scratch, decoded, catalogue, groups)
                self._prune(catalogue)
            status, error = "OK", ""
        except PausedError as exc:
            status, error = "PAUSED", str(exc)
        except (RefusedError, ValueError) as exc:
            status, error = "REFUSED", str(exc)
        except OSError as exc:
            # A history disk that went away or fails (EIO) mid-poll: WAITING_HISTORY_DISK, no
            # verdict published; with the guard still passing the poll is reported, never a crash.
            if verdict := self.disk():
                raise HistoryDiskWaitError(verdict) from exc
            if isinstance(exc, FileNotFoundError):
                status = "PAUSED"
                error = f"input unavailable or changed; rediscover next poll: {exc}"
            else:
                status, error = "REFUSED", f"{type(exc).__name__}: {exc}"
        counts = dict(self.db.execute("SELECT status,count(*) FROM jobs GROUP BY status"))
        attention = [
            {"symbol": symbol, "day": day, "status": state, "receipt": receipt, "error": detail}
            for symbol, day, state, receipt, detail in self.db.execute(
                "SELECT symbol,day,status,receipt,error FROM jobs "
                "WHERE status IN ('MISMATCH','REVIEW_REQUIRED','REFUSED','RETRY_PENDING') "
                "ORDER BY day,symbol LIMIT ?",
                (REPORT_ROWS,),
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
            "processed": processed[:REPORT_ROWS],
            "processed_more": len(processed[REPORT_ROWS:]),
            "job_counts": counts,
            "attention": attention,
            # Settled live groups without a job (LIVE-DESIGN 9.1), bounded per reason.
            **self._uncovered_report(),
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


def digest_of(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def plan_archive(value: object) -> Archive:
    row = obj(value)
    if set(row) != PLAN_ROW_KEYS:
        raise RefusedError("plan row keys must be key, size, modified, etag")
    key, size, modified, etag = row["key"], row["size"], row["modified"], row["etag"]
    if not (isinstance(key, str) and isinstance(modified, str) and isinstance(etag, str)):
        raise RefusedError("plan row text fields required")
    return Archive(key, uint(size), modified, etag)


def plan_symbol(key: object) -> str:
    parts = key.split("/") if isinstance(key, str) else []
    if len(parts) != CSV_FIELDS or parts[:3] != ["data", "futures", "um"]:
        raise RefusedError("archive catalogue outside USD-M aggTrades")
    return parts[5]


def plan_symbols(plan: dict[str, Any]) -> frozenset[str]:
    """The plan's symbols: unique names of the SYMBOL grammar (public_market_history's rule)."""
    symbols = plan.get("symbols")
    if (
        not isinstance(symbols, list)
        or any(not isinstance(name, str) or SYMBOL.fullmatch(name) is None for name in symbols)
        or len(set(symbols)) != len(symbols)
    ):
        raise RefusedError("plan symbols must be unique valid names")
    return frozenset(symbols)


def plan_catalogue(plan: dict[str, Any]) -> tuple[list[Archive], frozenset[str]]:
    """The rows of the format-2 plan (digest and totals checked) of the plan symbols it does
    not block, and the symbols it blocks (unresolved ZIP coverage, an unknown contract type, a
    refused listing): they supply no row. Unresolved keys are never parsed: a noncanonical key
    of another depth must not refuse the whole catalogue."""
    if plan.get("owner") != PLAN_OWNER or plan.get("format") != PLAN_FORMAT:
        raise PausedError("awaiting the format-2 aggTrades plan of public_market_history")
    rows, unresolved, blocked = plan.get("rows"), plan.get("unresolved"), plan.get("blocked")
    if not isinstance(rows, list) or plan.get("rows_sha256") != digest_of(rows):
        raise RefusedError("archive plan rows differ from durable digest")
    if not isinstance(unresolved, list) or plan.get("unresolved_sha256") != digest_of(unresolved):
        raise RefusedError("noncanonical archive classification digest differs")
    if not isinstance(blocked, dict):
        raise RefusedError("plan blocked symbols required")
    parsed = [plan_archive(row) for row in rows]
    if plan.get("selected_files") != len(parsed) or plan.get("selected_bytes") != sum(
        row.size for row in parsed
    ):
        raise RefusedError("archive plan totals differ")
    barred = frozenset(blocked)
    wanted = plan_symbols(plan) - barred
    return [row for row in parsed if plan_symbol(row.key) in wanted], barred


def read_plan(path: Path) -> dict[str, Any]:
    """The whole plan file (it is larger than the metadata bound of read_json)."""
    fingerprint(path)
    try:
        return obj(json.loads(path.read_bytes()))
    except ValueError as exc:
        raise RefusedError(f"unreadable aggTrades plan: {exc}") from exc


def catalogue_reader(
    plan_path: Path,
) -> tuple[Callable[[], list[Archive]], Callable[[], frozenset[str]]]:
    """The plan catalogue, read again whenever the plan file's fingerprint changes, and the
    symbols that plan blocks: blocked() reads nothing and answers for the last catalogue()."""
    cache_key: list[int] | None = None
    cached: tuple[list[Archive], frozenset[str]] = ([], frozenset())

    def catalogue() -> list[Archive]:
        nonlocal cache_key, cached
        current = fingerprint(plan_path)
        if current != cache_key:
            cached = plan_catalogue(read_plan(plan_path))
            cache_key = current
        return cached[0]

    def blocked() -> frozenset[str]:
        return cached[1]

    return catalogue, blocked


def outside_history(path: Path, cfg: dict[str, Any]) -> bool:
    text, mount = os.path.normpath(path), cfg["disk"]["mount"]
    return text != mount and not _inside(text, mount)


def emit(report: dict[str, Any]) -> None:
    print(canonical(report).decode(), flush=True)


def load_prune(path: Path | None) -> PrunePolicy:
    """The live settings file's Binance prune switch. Absent means prune stays off."""
    if path is None:
        return PrunePolicy()
    try:
        body = json.loads(path.read_bytes())
        item = body["prune"]["binance"]
        enabled, age = item["enabled"], item["min_age_days"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ConfigError("live prune settings refused") from exc
    if enabled not in (True, False) or type(age) is not int or not 1 <= age <= PRUNE_AGE_LIMIT:
        raise ConfigError("live prune settings refused")
    return PrunePolicy(enabled=enabled, min_age_days=age)


def loop_cli(args: argparse.Namespace, cfg: dict[str, Any], run_dir: Path) -> int:
    """The worker lock (run dir) first, then poll; a refused guard publishes nothing."""
    archive_root = Path(cfg["root"])
    catalogue, blocked = catalogue_reader(archive_root.joinpath(*PLAN_PATH))

    def disk() -> str:
        return history_guard(cfg, need_receipt=True)

    def stop(_signum: int, _frame: FrameType | None) -> None:
        STOP.set()

    def checkpoint() -> None:
        if STOP.is_set():
            raise PausedError("reconciliation shutdown requested")

    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, stop)
    run_dir.mkdir(mode=RUN_DIR_MODE, parents=True, exist_ok=True)
    with (run_dir / WORKER_LOCK).open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"another reconcile worker holds {run_dir / WORKER_LOCK}", file=sys.stderr)
            return 1
        try:
            prune = load_prune(args.live_config)
        except ConfigError as exc:
            print(f"config refused: {exc}", file=sys.stderr)
            return 2
        config = LoopConfig(
            args.live_root, archive_root, args.output_root, args.max_jobs, prune
        )
        with contextlib.closing(
            Scheduler(
                config,
                archives=catalogue,
                blocked=blocked,
                clock=utc_ms,
                check=checkpoint,
                disk=disk,
            )
        ) as scheduler:
            last = ""
            while not STOP.is_set():
                result = scheduler.poll()
                waiting = result["status"] == "WAITING_HISTORY_DISK"
                if not waiting or result["error"] != last:
                    emit(result)  # one WAITING_HISTORY_DISK line per verdict change
                last = result["error"] if waiting else ""
                if args.poll_once:
                    return int(result["status"] in {"REFUSED", "ATTENTION"})
                if STOP.wait(args.poll_seconds):
                    break
    return 0


def check(config: Path, run_dir: Path, cfg: dict[str, Any]) -> int:
    """Read-only: the config, the run dir and the guard verdict; creates and writes nothing."""
    emit(
        {
            "tool": "public_market_reconcile",
            "config": str(config),
            "root": cfg["root"],
            "run_dir": str(run_dir),
            "guard": history_guard(cfg, need_receipt=True) or "ok",
        }
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=("loop", "check"))
    parser.add_argument("--config", type=Path, default=Path(CONFIG))
    parser.add_argument(
        "--run-dir", help="NVMe program state: the config's run_dir (default; another is refused)"
    )
    parser.add_argument("--live-root", type=Path)
    parser.add_argument("--output-root", type=Path, help="default: --live-root")
    parser.add_argument("--live-config", type=Path, help="live.json; prune stays off when omitted")
    parser.add_argument("--poll-seconds", type=int, default=DEFAULT_POLL_SECONDS)
    parser.add_argument(
        "--max-jobs",
        type=int,
        default=DEFAULT_MAX_JOBS,
        help=f"reconcile jobs per poll, 1 to {MAX_FILES} (default {DEFAULT_MAX_JOBS})",
    )
    parser.add_argument("--poll-once", action="store_true")
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print(f"config refused: {exc}", file=sys.stderr)
        return 2
    if problem := run_dir_problem(args.run_dir, cfg):
        print(f"REFUSED: {problem}", file=sys.stderr)
        return 2
    run_dir = Path(cfg["run_dir"])
    if args.command == "check":
        return check(args.config, run_dir, cfg)
    if args.live_root is None or args.poll_seconds <= 0 or not 0 < args.max_jobs <= MAX_FILES:
        parser.error(
            f"loop requires --live-root, a positive --poll-seconds and --max-jobs 1 to {MAX_FILES}"
        )
    args.output_root = args.output_root or args.live_root
    if not (outside_history(args.live_root, cfg) and outside_history(args.output_root, cfg)):
        print("live and output roots must be outside the history disk", file=sys.stderr)
        return 2
    return loop_cli(args, cfg, run_dir)


if __name__ == "__main__":
    raise SystemExit(main())
