# ruff: noqa: INP001 -- Standalone router payload, deployed without a package.
"""Move the history archives from the NVMe to the USB history disk, and roll off old trade years.

Decisions HISTORY-ON-USB-20261127, HISTORY-FULL-ON-USB-20261127 and HISTORY-ROLLING-YEARS-20261127;
design .cache/claude-85437152/data-tools-design-20261127/HISTORY-DESIGN.md (3.1-3.3, 4.1-4.4 and the
rolling-years addendum). Standalone, stdlib only, run as the container user (uid 1000):

    python -I history_move.py [--config C] COMMAND, COMMAND one of
    check       read-only: config, guard verdict, move state
    init        mount 0755 and <root>/manifests/move; a complete empty receipt when the source holds
                no data (a fresh disk)
    copy        copy the source parts (resumes copy_archive.py; a file whose latest verify row is
                not ok is copied again; refused while copy_archive.py still runs)
    verify      verify every copied file (verify.jsonl, verify-receipt.json; refused while
                copy_archive.py still runs)
    stop-old    stop the old mirror and venues loops (after the switch deploy)
    final       last copy and verify with every old writer stopped; writes the activating receipt
    prune-nvme --receipt R   delete the verified NVMe copies and the designed leftovers
    roll        one rolling-years step (daily, under the PR2 supervisor)

Config (default /data/recorder/history.json, schema 1, closed keys, refused when malformed):
    root          the history root, /history/archive (strictly inside disk.mount)
    run_dir       NVMe program state: this tool's lock and log (history-move.lock, history-move.log)
    disk          mount /history, marker .trader-history-disk, uuid, min_bytes 1e12,
                  separate_from [/, /data]
    floor         {share, extra_bytes}: the free-space floor of the history filesystem is
                  int(share * total bytes) + extra_bytes, counted against f_bavail (what uid 1000
                  can use); the history disk uses share 0 and extra_bytes 50e9 = 50 GB (decision
                  HISTORY-ROLLING-YEARS-20261127 item 1), the same formula the tools already use
    trades        {binance, bybit, okx, kraken: {from}}: "earliest" or "YYYY-MM" (read by PR2 tools)
    venues        {bybit, okx, kraken: {enabled}} (replaces venues.enabled; read by PR2 venues.py)
    mbit          {archive, venues, mirror}: optional byte caps, 0 = none (HISTORY-DAILY-FULLSPEED)
    rolling       {forecast_days, growth_window_days, full_margin_bytes}: roll off when the free
                  space above the floor lasts fewer than forecast_days at the steady growth the
                  tools counted over growth_window_days (7..61: the counters keep 62 days), or is
                  below full_margin_bytes (20 GB; at least 1 GB, else a tool stopped just above the
                  floor never reaches it)

Guard (history_guard, design 3.1): before every command and again before every new file, mkdir,
ledger row and unlink under the root. Items 1-6 here; item 7 (the complete move receipt) only for
the data tools and for roll, which deletes history. The function reads no clock and is copied
verbatim into the other history tools (a test keeps the copies AST-identical).

Source /data/archive (fixed), parts data, bybit, okx, kraken, public-dvol, manifests;
data/futures/cm is never copied (COIN-M-REMOVED-20261127) and is deleted by prune-nvme. copy,
verify, final, prune-nvme and init refuse unless lstat(SRC) is a real directory on the filesystem
of /data and not on the history disk (a symlink or bind mount of the root at the source would make
prune delete history); prune-nvme also checks every folder and file it deletes below the source
for that filesystem (lstat st_dev, read right before each unlink and rmdir; the one exception is
the copy log of the old copy tool on the disk mount, which is on the history filesystem by
design), and roll removes only empty folders on the filesystem of the root.
A source part that is not a real directory (a symlink) refuses copy and init and is a mismatch in
verify. A destination copy stands in for its source only as a regular file (never a symlink or
folder): with its verified mtime_ns at its verified size; with another mtime_ns (a newer version
a new tool renamed into place after the verification) only when non-empty and either a file the
new tools rewrite in place (public-history marks, venues ledgers, plan and state JSON under
manifests/ or state/) or a Binance zip that public-history re-sealed after the receipt. Any other
newer version (archive data *.zip, *.gz above all: never compared with its source) keeps its NVMe
source, listed in prune-receipt.json: never deleted, never a refusal. The gone copy of a daily a
new tool dropped stands in through its covering monthly, when public-history re-sealed that
monthly after the receipt or it is verified and stands in itself; a monthly neither verified nor
re-sealed keeps the daily's NVMe source (listed), and a plan daily refuses until it is re-sealed.
The gone copy of a public-history partial (.public-history.part and its .part.json) stands in
through the zip the new worker completed it into, re-sealed after the receipt. A moved plan zip
public-history refused after the receipt (its aggTrades-refused.json) keeps its NVMe source,
listed with the refusal reason, whatever its destination copy: it needs no re-seal and its
destination copy is not judged (it may never be re-sealed, and prune would refuse for ever), but
its NVMe source is checked like any other: one that changed after the verification, is not on the
source filesystem, or is missing on a prune that is not resumed still refuses.

The tool writes only under the root (copies, <root>/manifests/move, <root>/manifests/rolling,
<root>/logs) and its run dir, and deletes only: destination temp artifacts and covered dailies
(final), the verified NVMe copies, the NVMe data/futures/cm tree, copied old logs, free old lock
files and empty folders (prune-nvme), and the trade files of the oldest complete year (roll). It
never deletes a program or launcher file (*.py, *.sh, venues.enabled); those stay for the deploy
and are listed in prune-receipt.json.

Files under <root>/manifests/move: verify.jsonl (one row per verified file: path, sizes and mtime_ns
of both sides, method, digest, status; fsync'd every 1,000 rows or 30 s), verify-receipt.json,
receipt.json (status complete activates the data tools), prune-started.json, prune-receipt.json.

Interfaces for the PR2 tools:
    <run_dir>/mirror.pass.json, <run_dir>/venues.pass.json: written by mirror and venues after a
        whole pass over the root: {"tool", "root", "finished_ms", "held_refused"}; prune-nvme needs
        each with finished_ms after the receipt and held_refused 0.
    <root>/manifests/public-history/aggTrades-plan.json rows and the sealed .public-history.ok.json
        marks (owner public-market-history-v1): prune-nvme needs every moved plan zip re-sealed
        after the receipt (a moved daily dropped after its covering monthly needs none when that
        monthly was re-sealed after the receipt, or verified and unchanged); every plan row must
        carry a string key. A moved plan zip named in
        <root>/manifests/public-history/aggTrades-refused.json {"owner":
        "public-market-history-v1", "rows": {key: {"reason", "first_seen_ms", "last_seen_ms",
        "count", "traversal"}}, "traversal", "open"} (a regular file) with last_seen_ms after the
        receipt needs no re-seal: its NVMe source stays, listed with the reason.
    <root>/manifests/rolling/floor-year.json {"schema", "earliest_trade_year", "rolled_year",
        "at_ms"}: the trade tools plan nothing older than earliest_trade_year.
    <root>/manifests/holds/<name>.json {"schema": 1, "holder", "kind": "lab", "years": [YYYY, ...]
        (at least one), "reason"}: present = active; the holder (a lab or learning job) deletes it
        when done. Any hold naming a year blocks the roll-off of that year; a hold of another kind
        (the old "backfill" kind included) or without a year does not follow schema 1 and is a real
        failure. No data tool writes a hold.
    <root>/manifests/growth/<tool>.json, tool archive (public_market_history), venues or mirror
        (design change ROLL-GROWTH-COUNTERS): {"schema": 1, "tool", "updated_ms", "days":
        {YYYY-MM-DD: {"steady_landed", "steady_deleted", "backfill_landed", "backfill_deleted"}}},
        the bytes of the data files the tool landed and deleted each UTC day (the last 62 days),
        written atomically under the guard at least once per pass and every 5 minutes while files
        land. A file is steady when the period it covers (the day or month its name ends with)
        ended within rolling.growth_window_days before the day it landed (for a deleted file
        too: its mtime), and after receipt.json's completed_ms (the counters start with it: the
        first whole-history download is backfill however recent its periods; for a deleted file:
        its month ended after it), else backfill. A
        missing file adds nothing; an unreadable or malformed one is left out, logged
        and listed in status.json (growth_unreadable), never a failure.

Rolling years (roll, fully automatic, no notice; design change ROLL-GROWTH-COUNTERS): steady growth
per day is the sum over the data tools' growth counters of steady_landed - steady_deleted over the
complete UTC days of the last growth_window_days (today, still running, is left out), divided by the
days the counters cover. Backfill counts never enter it, whatever failed while they landed, and
roll's own deletions are counted by nobody. A roll-off is due when (a) at least 7 days are covered
and the free space above the floor (f_bavail bytes - floor) is below forecast_days x growth, or (b)
the free space above the floor is below rolling.full_margin_bytes, whatever the coverage: a full
disk always frees a year (the backfill stops at the floor, so it can no longer wait for a
measurement that never comes). Every run writes one usage sample to
<root>/manifests/rolling/usage.jsonl (status only). No roll-off either before prune-nvme finished
(prune-receipt.json names the move receipt; an empty-source receipt needs no prune): a roll-off
before it would delete moved files prune still compares, and prune would refuse forever. A due
roll-off deletes every trade file of the oldest complete calendar year (strictly before the current
UTC year) on all four venues together: Binance aggTrades monthly and daily zips (and the -unsort
month exports, by the month label of their name) with their sidecars, Bybit trades day files, OKX
trades files by the UTC+8 month label of their name, Kraken trades units. Binance's Spark
part-*-cNNN.zip exports name no month, so no year can be given to them without guessing: they are
kept and counted (undated_kept in the ledger row). Non-trade archives are never touched. Every run
takes its usage sample first (also one that resumes an unfinished roll-off). Order: holds check, the
year's file list and a ledger row (year, files, bytes, sha256 of the sorted list) fsync'd, the holds
read again (also when an unfinished roll-off resumes): a hold now naming the year closes the
roll-off with an aborted-held ledger row, writes no floor-year.json and deletes nothing (nothing
stays open; a later run starts afresh); else floor-year.json fsync'd, the year's files listed again
(the trade tools read floor-year.json right before they publish a file, so a file of that year
that landed after the first listing is deleted too; that narrows the orphan window, it does not
close it: a file a tool publishes in the milliseconds between its floor-year.json read and this
listing passing its folder is left behind, and it heals at the next roll-off, which picks that
year again as the oldest left and deletes it), the deletions under the guard, a completion row
(with listed_files, the files of that second listing, which can exceed the start row's files by
such late files). One year per run; an unfinished roll-off (a start row closed by neither a
completion nor an aborted-held row) is completed first. A real failure writes an error row in
ledger.jsonl and exits 1; waiting, no-action, held and busy runs (another history_move command
holds the lock) exit 0.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import fcntl
import functools
import hashlib
import json
import mmap
import os
import re
import select
import signal
import stat
import sys
import time
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeGuard, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

CONFIG = "/data/recorder/history.json"
SRC = "/data/archive"
SRC_HOME = "/data"  # the source must be a real directory on this filesystem (not the history disk)
OLD_PY = "/data/recorder/venv/bin/python"
PROGRAM_DIR = "/data/recorder"
NEW_PROGRAMS = ("mirror.py", "venues.py")
PROC = "/proc"
MEMINFO = "/proc/meminfo"
PARTS = ("data", "bybit", "okx", "kraken", "public-dvol", "manifests")
CM = "data/futures/cm"
SKIP = frozenset({CM})
COPY_TMP = ".history-move-copy-"  # this tool's temporary copies
OLD_COPY_TMP = ".copy-tmp-"  # copy_archive.py's temporary copies
TMP_PREFIXES = (COPY_TMP, OLD_COPY_TMP)
COPY_ARCHIVE = "copy_archive.py"
ROOT_LOCKS = (".lock", ".loop.lock", ".venues.lock", ".venues-loop.lock")
MIRROR_SYNC_LOCK = ".lock"
STOP_LOCKS = ((".loop.lock", "mirror"), (".venues-loop.lock", "venues"), (".venues.lock", "venues"))
OLD_HISTORY_LOCK = "manifests/public-history/history.lock"
OLD_LOGS = ("mirror.log", "mirror.out", "venues.log", "venues.out")
COPY_LOG = "copy-archive.log"
KEEP_SUFFIXES = (".py", ".sh")
KEEP_NAMES = frozenset({"venues.enabled"})
MOVE = "manifests/move"
ROLLING = "manifests/rolling"
HOLDS = "manifests/holds"
OWN_DIRS = frozenset({MOVE, ROLLING, HOLDS})
PASS_TOOLS = ("mirror", "venues")
LOG_NAME = "history-move.log"
LOCK_NAME = "history-move.lock"
PH_OWNER = "public-market-history-v1"
PH_MARK = ".public-history.ok.json"
PH_PLAN = "manifests/public-history/aggTrades-plan.json"
PH_REFUSED = "manifests/public-history/aggTrades-refused.json"  # public-history's Refusals.save
REASON_CAP = 300
PH_PARTIALS = (".public-history.part", ".public-history.part.json")  # a resumable download
MIRROR_MARK = ".ok"
VENUE_PREFIXES = ("bybit/", "okx/", "kraken/")
REWRITE_DIRS = frozenset({"manifests", "state"})  # plan and state JSON the new tools rewrite
OK, KEEP, UNFIT = "ok", "keep", "unfit"  # how a destination copy stands in for its NVMe source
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
HOLD_KEYS = frozenset({"schema", "holder", "kind", "years", "reason"})
HOLD_KINDS = frozenset({"lab"})  # holds are for lab and learning jobs only (ROLL-GROWTH-COUNTERS)
CLOSING_EVENTS = frozenset({"complete", "aborted-held"})  # ledger rows that close a roll-off
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
MONTH_RE = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])")
SHA_RE = re.compile(r"[0-9a-f]{64}")
MD5_RE = re.compile(r"[0-9a-f]{32}")
# A daily file and its sidecars, with the monthly file that covers it (mirror.py drop_daily and
# venues.py drop_dailies: the monthly holds the same rows).
MIRROR_DAILY = re.compile(
    r"(data/futures/um/)daily(/[^/]+/[^/]+/(?:1m/)?)(.+-\d{4}-\d{2})-\d{2}\.zip(?:\.[^/]*)?"
)
VENUE_DAILY = re.compile(r"((?:bybit|okx|kraken)/[^/]+/[^/]+/)(.+-\d{4}-\d{2})-\d{2}\.csv\.gz")
# Trade files by venue (design 2.1); group 2 is the year (OKX: the UTC+8 month label).
# Binance's measured -unsort month exports (public_market_history.py UNSORTED_MONTH) count by the
# month label of their name; its Spark part-NNNNN-<uuid>-cNNN.zip exports carry no month or year
# (public_market_history.py SPARK_PART, dated_coverage false), so roll keeps and counts them.
BINANCE_TRADE = re.compile(
    r"data/futures/um/(?:monthly|daily)/aggTrades/([^/]+)/\1-aggTrades-(\d{4})-\d{2}"
    r"(?:-\d{2}|-unsort)?\.zip(?:\.[^/]*)?"
)
BINANCE_UNDATED = re.compile(
    r"data/futures/um/(?:monthly|daily)/aggTrades/[^/]+/"
    r"part-\d{5}-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}-c\d{3}\.zip(?:\.[^/]*)?"
)
TRADE_TREES = (
    ("binance", "data/futures/um/monthly/aggTrades", BINANCE_TRADE),
    ("binance", "data/futures/um/daily/aggTrades", BINANCE_TRADE),
    (
        "bybit",
        "bybit/trades",
        re.compile(r"bybit/trades/([^/]+)/\1(\d{4})-\d{2}-\d{2}\.csv\.gz(?:\.part)?"),
    ),
    (
        "okx",
        "okx/trades",
        re.compile(
            r"okx/trades/([A-Z0-9]+(?:-[A-Z0-9]+)*-SWAP)/[^/]*-(\d{4})-\d{2}(?:-\d{2})?\.zip"
            r"(?:\.part)?"
        ),
    ),
    (
        "kraken",
        "kraken/trades",
        re.compile(
            r"kraken/trades/(PF_[A-Z0-9]+)/\1-trades-(\d{4})-\d{2}(?:-\d{2})?\.csv\.gz(?:\.part)?"
        ),
    ),
)
CHUNK = 8 * 2**20
ALIGN = 4096
FILE_MODE = 0o644
DIR_MODE = 0o755
RUN_DIR_MODE = 0o700
SYNC_BYTES = 256 * 2**20
SYNC_FILES = 2000
DIRTY_KIB = 512 * 1024
DIRTY_WAIT_S = 5.0
ROW_SYNC = 1000
ROW_SYNC_S = 30.0
STOP_WAIT_S = 60.0
PROGRESS_S = 60.0
LIST_CAP = 1000
FINGERPRINT_FIELDS = 5
DAY_MS = 86_400_000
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
INIT_STEPS = 3
EMPTY_SHA = hashlib.sha256(b"").hexdigest()


class RefusedError(Exception):
    """A precondition failed: nothing more is written, signalled or deleted."""


class ConfigError(Exception):
    """The config file is missing or does not follow schema 1."""


class RollError(Exception):
    """A real roll-off failure (written as an error row, exit 1)."""


def say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def wall_ms() -> int:
    return time.time_ns() // 1_000_000  # noqa: TID251 -- Standalone router tool: receipt and sample times.


def mono_s() -> float:
    return time.monotonic()  # noqa: TID251 -- Standalone router tool: batching, progress and stop waits.


def pause(seconds: float) -> None:
    time.sleep(seconds)  # noqa: TID251 -- Standalone router tool: write-back back-off of the copy.


class Log:
    """One line per event on stdout and in <run_dir>/history-move.log (NVMe program state)."""

    def __init__(self, run_dir: Path) -> None:
        run_dir.mkdir(mode=RUN_DIR_MODE, parents=True, exist_ok=True)
        self.path = run_dir / LOG_NAME

    def __call__(self, text: str) -> None:
        line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {text}"
        say(line)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")


# ---------------------------------------------------------------- config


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


def floor_bytes(cfg: dict[str, Any], total: int) -> int:
    floor = cfg["floor"]
    return int(total * floor["share"]) + int(floor["extra_bytes"])


# ---------------------------------------------------------------- guard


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


def require_guard(cfg: dict[str, Any], *, need_receipt: bool = False) -> None:
    verdict = history_guard(cfg, need_receipt=need_receipt)
    if verdict:
        raise RefusedError(f"history guard: {verdict}")


# ---------------------------------------------------------------- source


def device_of(path: Path) -> int:
    """st_dev of path itself (lstat: a symlink is never followed)."""
    return path.lstat().st_dev


def source_device(cfg: dict[str, Any]) -> int:
    """The source checks of copy, verify, final, prune-nvme and init; returns st_dev of the source.
    lstat(SRC) must be a real directory (no symlink) on the filesystem of SRC_HOME (/data) and not
    on the filesystem of the history mount or root: a source that became a symlink to, or a bind
    mount of, the history root would make prune-nvme unlink the history copies themselves."""
    src = Path(SRC)
    try:
        info = src.lstat()
        own, home = device_of(src), device_of(Path(SRC_HOME))
        history = {device_of(Path(cfg["disk"]["mount"])), device_of(Path(cfg["root"]))}
    except OSError as exc:
        raise RefusedError(f"source {SRC}: {exc}") from exc
    if not stat.S_ISDIR(info.st_mode):
        raise RefusedError(f"source {SRC} is not a real directory (a symlink or another type)")
    if own != home or own in history:
        raise RefusedError(
            f"source {SRC} is not on the filesystem of {SRC_HOME} or is on the history disk"
        )
    return own


# ---------------------------------------------------------------- files


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode() + b"\n"


def fsync_dir(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def fsync_file(path: Path) -> None:
    """Make a written file durable (O_DIRECT writes leave the inode and size to fsync)."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_atomic(path: Path, data: bytes) -> None:
    """A crash leaves the old or the new file: temporary name, fsync, rename, folder fsync."""
    tmp = path.with_name(f".{path.name}.history-move-tmp")
    with tmp.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    tmp.replace(path)
    fsync_dir(path.parent)


def append_row(path: Path, row: dict[str, Any]) -> None:
    """One JSON line, fsync'd before the function returns (ledger rows and usage samples)."""
    with path.open("ab") as handle:
        handle.write(canonical(row))
        handle.flush()
        os.fsync(handle.fileno())


def lstat_or_none(path: Path) -> os.stat_result | None:
    try:
        return path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return None


def load_json(path: Path) -> object:
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Every complete JSON object line; a torn or unreadable line is skipped."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return []
    rows: list[dict[str, Any]] = []
    for line in data[: data.rfind(b"\n") + 1].splitlines():
        with contextlib.suppress(ValueError):
            row = json.loads(line)
            if isinstance(row, dict):
                rows.append(row)
    return rows


class Rows:
    """Append-only JSON lines, fsync'd every ROW_SYNC rows or ROW_SYNC_S seconds (design 4.2): a
    crash loses at most the unsynced tail, which the next run verifies again."""

    def __init__(self, path: Path) -> None:
        self.handle = path.open("ab")
        self.unsynced = 0
        self.synced_at = mono_s()

    def add(self, row: dict[str, Any]) -> None:
        self.handle.write(canonical(row))
        self.unsynced += 1
        if self.unsynced >= ROW_SYNC or mono_s() - self.synced_at >= ROW_SYNC_S:
            self.sync()

    def sync(self) -> None:
        self.handle.flush()
        os.fsync(self.handle.fileno())
        self.unsynced = 0
        self.synced_at = mono_s()

    def close(self) -> None:
        self.sync()
        self.handle.close()


@functools.cache
def chunk_buffer() -> mmap.mmap:
    """A page-aligned buffer, as O_DIRECT requires (allocated on first use, not at import)."""
    return mmap.mmap(-1, CHUNK)


def open_direct(path: Path, flags: int, mode: int = FILE_MODE) -> int:
    """O_DIRECT keeps the copy and the hashing out of the container's page cache (copy_archive.py,
    measured 2026-11-27: cached pages throttle the live recorders through memory.high). A
    filesystem without O_DIRECT (tmpfs) answers EINVAL and gets an ordinary descriptor."""
    try:
        return os.open(path, flags | os.O_DIRECT | os.O_CLOEXEC, mode)
    except OSError as exc:
        if exc.errno != errno.EINVAL:
            raise
    return os.open(path, flags | os.O_CLOEXEC, mode)


def write_all(fd: int, data: memoryview) -> None:
    if os.write(fd, data) != len(data):
        raise OSError(errno.EIO, "short write")


def copy_bytes(source: Path, target: Path) -> int:
    """copy_archive.py's copy_one: O_DIRECT on both sides, the last block written padded and the
    file truncated to the exact size. Returns the number of bytes read."""
    buf = chunk_buffer()
    copied = 0
    fin = open_direct(source, os.O_RDONLY)
    try:
        fout = open_direct(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
        try:
            with memoryview(buf) as view:
                while (got := os.readv(fin, [view])) > 0:
                    copied += got
                    if got % ALIGN:
                        padded = got + ALIGN - got % ALIGN
                        buf[got:padded] = bytes(padded - got)
                        write_all(fout, view[:padded])
                        break
                    write_all(fout, view[:got])
            os.ftruncate(fout, copied)
        finally:
            os.close(fout)
        os.posix_fadvise(fin, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fin)
    return copied


def digest_file(path: Path, algorithm: str) -> str:
    """sha256 or md5 of a file, read with O_DIRECT (no page cache)."""
    digest = hashlib.sha256() if algorithm == "sha256" else hashlib.md5(usedforsecurity=False)
    fd = open_direct(path, os.O_RDONLY)
    try:
        with memoryview(chunk_buffer()) as view:
            while (got := os.readv(fd, [view])) > 0:
                digest.update(view[:got])
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)
    return digest.hexdigest()


def ledger_sha(path: Path) -> str:
    return digest_file(path, "sha256") if path.exists() else EMPTY_SHA


def tree_files(
    base: Path, rel: str, skip: frozenset[str] = SKIP
) -> Iterator[tuple[str, os.stat_result]]:
    """Every non-directory entry below base/rel as (path relative to base, lstat), sorted; symlinks
    are reported, never followed; the trees named in skip are left out."""
    try:
        with os.scandir(base / rel) as entries:
            found = sorted(entries, key=lambda entry: entry.name)
    except (FileNotFoundError, NotADirectoryError):
        return
    for entry in found:
        child = f"{rel}/{entry.name}"
        try:
            info = entry.stat(follow_symlinks=False)
        except FileNotFoundError:
            continue
        if stat.S_ISDIR(info.st_mode):
            if child not in skip:
                yield from tree_files(base, child, skip)
        else:
            yield child, info


def is_real_dir(path: Path) -> bool:
    info = lstat_or_none(path)
    return info is not None and stat.S_ISDIR(info.st_mode)


def part_files(base: Path, skip: frozenset[str] = SKIP) -> Iterator[tuple[str, os.stat_result]]:
    for part in PARTS:
        if is_real_dir(base / part):
            yield from tree_files(base, part, skip)


def odd_parts(base: Path) -> list[str]:
    """The parts that exist below base but are not real directories (a symlink, a file): their
    files are never walked, so copy and init refuse and verify counts each as a mismatch."""
    return [
        part
        for part in PARTS
        if (info := lstat_or_none(base / part)) is not None and not stat.S_ISDIR(info.st_mode)
    ]


def is_temp(name: str) -> bool:
    """A writer's temporary file; a public-history partial download is kept (it is resumed)."""
    if name.endswith(".public-history.part"):
        return False
    return name.endswith((".part", ".tmp")) or name.startswith((*TMP_PREFIXES, ".history-"))


def covering_monthly(rel: str) -> str | None:
    found = MIRROR_DAILY.fullmatch(rel)
    if found:
        return f"{found[1]}monthly{found[2]}{found[3]}.zip"
    found = VENUE_DAILY.fullmatch(rel)
    return f"{found[1]}{found[2]}.csv.gz" if found else None


def protected(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return name.endswith(KEEP_SUFFIXES) or name in KEEP_NAMES


def on_device(path: Path, device: int | None) -> bool:
    """path itself (lstat, never followed) is on the filesystem device; False when it is gone."""
    try:
        return device_of(path) == device
    except OSError:
        return False


def remove_empty_dirs(folder: Path, device: int | None) -> int:
    """Remove the empty real directories below folder (bottom-up) that are on the filesystem
    device: st_dev is read before a directory is entered and again right before its rmdir, so a
    mount or any directory of another filesystem below folder is never entered or removed.
    Returns how many went."""
    gone = 0
    try:
        with os.scandir(folder) as entries:
            children = [folder / entry.name for entry in entries]
    except (FileNotFoundError, NotADirectoryError):
        return 0
    for child in children:
        if is_real_dir(child) and on_device(child, device):
            gone += remove_empty_dirs(child, device)
            if on_device(child, device):
                with contextlib.suppress(OSError):
                    child.rmdir()
                    gone += 1
    return gone


# ---------------------------------------------------------------- copy


def meminfo_kib(key: str) -> int:
    try:
        text = Path(MEMINFO).read_text(encoding="utf-8")
    except OSError:
        return 0
    for line in text.splitlines():
        name, _, value = line.partition(":")
        if name == key:
            words = value.split()
            return int(words[0]) if words and words[0].isdigit() else 0
    return 0


def wait_for_writeback() -> None:
    """Back off while dirty data waits for the slow USB disk (copy_archive.py wait_for_memory)."""
    while meminfo_kib("Dirty") + meminfo_kib("Writeback") > DIRTY_KIB:
        pause(DIRTY_WAIT_S)


def unverified_paths(path: Path) -> set[str]:
    """The paths whose latest verify.jsonl row is not ok (read line by line, a torn tail skipped):
    copy takes them again even with equal size and mtime_ns, so a same-size replaced or damaged
    copy does not stay a mismatch forever."""
    failed: set[str] = set()
    try:
        handle = path.open("rb")
    except FileNotFoundError:
        return failed
    with handle:
        for line in handle:
            if not line.endswith(b"\n"):
                break
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and isinstance(row.get("path"), str):
                if row.get("status") == "ok":
                    failed.discard(row["path"])
                else:
                    failed.add(row["path"])
    return failed


def copy_archive_pids() -> list[int]:
    """The processes whose command line names copy_archive.py (the bulk copy this tool resumes)."""
    own = os.getpid()
    return [
        pid for pid in pids() if pid != own and any(COPY_ARCHIVE in arg for arg in cmdline(pid))
    ]


def refuse_copy_archive() -> None:
    if running := copy_archive_pids():
        raise RefusedError(f"{COPY_ARCHIVE} still runs (pids {running}); stop it first")


class Copier:
    """copy_archive.py's copy, resumable and compatible with it: the same parts, data/futures/cm
    skipped, a held file of equal size and equal mtime_ns skipped (copy_archive.py sets the exact
    source mtime_ns too) unless its latest verify row is not ok, a temporary .history-move-copy-
    name renamed into place, the source mtime kept, os.sync every 256 MiB or 2,000 files."""

    def __init__(self, cfg: dict[str, Any], log: Callable[[str], None]) -> None:
        self.cfg, self.log = cfg, log
        self.root = Path(cfg["root"])
        self.counts: Counter[str] = Counter()
        self.made: set[Path] = set()
        self.failed: set[str] = set()
        self.pending_bytes = 0
        self.pending_files = 0

    def run(self) -> Counter[str]:
        require_guard(self.cfg)
        source_device(self.cfg)
        refuse_copy_archive()
        if odd := odd_parts(Path(SRC)):
            raise RefusedError(f"source parts {odd} are not real directories (symlinks?)")
        self.failed = unverified_paths(self.root / MOVE / "verify.jsonl")
        last = mono_s()
        for rel, info in part_files(Path(SRC)):
            self.one(rel, info)
            if mono_s() - last >= PROGRESS_S:
                self.log(f"copy: {dict(sorted(self.counts.items()))} at {rel}")
                last = mono_s()
        self.flush()
        return self.counts

    def flush(self) -> None:
        os.sync()
        self.pending_bytes = self.pending_files = 0
        wait_for_writeback()

    def one(self, rel: str, info: os.stat_result) -> None:
        name = rel.rsplit("/", 1)[-1]
        if not stat.S_ISREG(info.st_mode) or name.startswith(TMP_PREFIXES):
            self.counts["not_copied"] += 1
            return
        target = self.root / rel
        held = lstat_or_none(target)
        if (
            held is not None
            and stat.S_ISREG(held.st_mode)
            and (held.st_size, held.st_mtime_ns) == (info.st_size, info.st_mtime_ns)
            and rel not in self.failed
        ):
            self.counts["skipped"] += 1
            return
        require_guard(self.cfg)
        self.make_dirs(target.parent)
        tmp = target.with_name(COPY_TMP + name)
        source = Path(SRC, rel)
        try:
            copied = copy_bytes(source, tmp)
            after = source.lstat()
        except FileNotFoundError:
            tmp.unlink(missing_ok=True)
            self.counts["vanished"] += 1
            return
        if copied != info.st_size or (after.st_size, after.st_mtime_ns) != (
            info.st_size,
            info.st_mtime_ns,
        ):
            tmp.unlink(missing_ok=True)
            self.counts["changed"] += 1  # the source changed while copying; a later pass takes it
            return
        os.utime(tmp, ns=(after.st_atime_ns, after.st_mtime_ns))
        tmp.replace(target)
        self.counts["copied"] += 1
        self.counts["bytes"] += copied
        self.pending_bytes += copied
        self.pending_files += 1
        if self.pending_bytes >= SYNC_BYTES or self.pending_files >= SYNC_FILES:
            self.flush()

    def make_dirs(self, folder: Path) -> None:
        """Create the destination folders below the root; an existing non-directory refuses."""
        if folder in self.made:
            return
        current = self.root
        for part in folder.relative_to(self.root).parts:
            current /= part
            info = lstat_or_none(current)
            if info is None:
                current.mkdir(mode=DIR_MODE)
            elif not stat.S_ISDIR(info.st_mode):
                raise RefusedError(f"{current} exists and is not a directory")
        self.made.add(folder)


# ---------------------------------------------------------------- verify


def mark_sha(path: Path, info: os.stat_result) -> str:
    """The official sha256 a writer recorded for a Binance zip: a public-history mark bound to this
    size and mtime, else a mirror .ok mark ("<sha256> <LastModified>"); "" when there is none."""
    mark = load_json(path.with_name(path.name + PH_MARK))
    if isinstance(mark, dict) and mark.get("owner") == PH_OWNER:
        sha, bound = mark.get("sha256"), mark.get("stat")
        if (
            isinstance(sha, str)
            and SHA_RE.fullmatch(sha)
            and isinstance(bound, list)
            and len(bound) == FINGERPRINT_FIELDS
            and bound[2:4] == [info.st_size, info.st_mtime_ns]
        ):
            return sha
    try:
        words = path.with_name(path.name + MIRROR_MARK).read_bytes().decode("utf-8").split()
    except (OSError, ValueError):
        return ""
    if words and SHA_RE.fullmatch(words[0]) and "NO_CHECKSUM" not in words:
        return words[0]
    return ""


class Records:
    """The digests the writers recorded for source files (design 4.2 verify a and b)."""

    def __init__(self) -> None:
        self.ledger: dict[str, tuple[int, str, str]] | None = None

    def expected(self, rel: str, info: os.stat_result) -> tuple[str, str, str] | None:
        """(method, algorithm, digest) recorded for this source file, or None."""
        if rel.startswith("data/") and rel.endswith(".zip"):
            sha = mark_sha(Path(SRC, rel), info)
            return ("mark-sha256", "sha256", sha) if sha else None
        if not rel.startswith(VENUE_PREFIXES):
            return None
        row = self.rows().get(rel)
        if row is None or row[0] != info.st_size:
            return None
        if row[1]:
            return ("ledger-sha256", "sha256", row[1])
        return ("ledger-md5", "md5", row[2]) if row[2] else None

    def rows(self) -> dict[str, tuple[int, str, str]]:
        """key -> (bytes, sha256, md5) of every venues ledger row (the last row of a key wins)."""
        if self.ledger is None:
            self.ledger = {}
            for path in sorted(Path(SRC, "manifests").glob("*.done.jsonl")):
                for rec in read_jsonl(path):
                    key, size = rec.get("key"), rec.get("bytes")
                    if not isinstance(key, str) or type(size) is not int:
                        continue
                    sha, md5 = rec.get("sha256"), rec.get("md5")
                    self.ledger[key] = (
                        size,
                        sha if isinstance(sha, str) and SHA_RE.fullmatch(sha) else "",
                        md5 if isinstance(md5, str) and MD5_RE.fullmatch(md5) else "",
                    )
        return self.ledger


def verify_one(root: Path, rel: str, info: os.stat_result, records: Records) -> dict[str, Any]:
    """One source file against its destination copy: (a) a Binance zip against the official sha256
    of its mark, (b) a venue file against its ledger digest, (c) else sha256 of both sides. (a) and
    (b) apply only when both sides have the same size and mtime_ns (the same version); a record that
    disagrees falls back to (c)."""
    row: dict[str, Any] = {"path": rel, "src_size": info.st_size, "src_mtime_ns": info.st_mtime_ns}
    target, source = root / rel, Path(SRC, rel)
    held = lstat_or_none(target)
    if held is None or not stat.S_ISREG(held.st_mode):
        return {**row, "status": "missing"}
    row |= {"dst_size": held.st_size, "dst_mtime_ns": held.st_mtime_ns}
    if held.st_size != info.st_size:
        return {**row, "status": "mismatch", "reason": "size differs"}
    record = records.expected(rel, info) if held.st_mtime_ns == info.st_mtime_ns else None
    if record is not None:
        method, algorithm, digest = record
        if digest_file(target, algorithm) == digest:
            return {**row, "status": "ok", "method": method, "digest": digest}
        row["record_disagrees"] = method
    return compare_both(row, source, target, info)


def compare_both(
    row: dict[str, Any], source: Path, target: Path, info: os.stat_result
) -> dict[str, Any]:
    """Method (c): sha256 of the source equals sha256 of the destination, the source unchanged."""
    target_sha = digest_file(target, "sha256")
    try:
        source_sha = digest_file(source, "sha256")
        after = source.lstat()
    except FileNotFoundError:
        return {**row, "status": "mismatch", "reason": "source vanished during verify"}
    if (after.st_size, after.st_mtime_ns) != (info.st_size, info.st_mtime_ns):
        return {**row, "status": "mismatch", "reason": "source changed during verify"}
    if source_sha != target_sha:
        return {**row, "status": "mismatch", "reason": "sha256 differs", "digest": target_sha}
    return {**row, "status": "ok", "method": "sha256-both", "digest": target_sha}


StatKey = tuple[int, int, int, int]


def ok_key(row: dict[str, Any]) -> StatKey | None:
    values = (
        row.get("src_size"),
        row.get("src_mtime_ns"),
        row.get("dst_size"),
        row.get("dst_mtime_ns"),
    )
    if row.get("status") == "ok" and all(type(value) is int for value in values):
        return cast("StatKey", values)
    return None


def load_verified(cfg: dict[str, Any], path: Path) -> tuple[dict[str, StatKey], set[str]]:
    """(path -> (src size, src mtime_ns, dst size, dst mtime_ns) of every file whose last row is ok,
    the paths whose last row says their verified source is gone). A torn tail (a crash between two
    fsyncs) is cut off before new rows are appended."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return {}, set()
    end = data.rfind(b"\n") + 1
    if end != len(data):
        require_guard(cfg)
        with path.open("r+b") as handle:
            handle.truncate(end)
            os.fsync(handle.fileno())
    verified: dict[str, StatKey] = {}
    gone: set[str] = set()
    for line in data[:end].splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            continue
        key = ok_key(row)
        if key is not None:
            verified[row["path"]] = key
            gone.discard(row["path"])
        elif verified.pop(row["path"], None) is not None and row.get("status") == "gone":
            gone.add(row["path"])
        else:
            gone.discard(row["path"])
    return verified, gone


class Verifier:
    """verify (and the verify step of final): every regular source file of the parts."""

    def __init__(self, cfg: dict[str, Any], log: Callable[[str], None]) -> None:
        self.cfg, self.log = cfg, log
        self.root = Path(cfg["root"])
        self.ledger = self.root / MOVE / "verify.jsonl"
        self.counts: Counter[str] = Counter()
        self.examples: dict[str, list[str]] = {"mismatch": [], "missing": []}
        self.verified: dict[str, StatKey] = {}
        self.gone: set[str] = set()

    def run(self) -> None:
        require_guard(self.cfg)
        source_device(self.cfg)
        refuse_copy_archive()
        if not is_real_dir(self.root / MOVE):
            raise RefusedError(f"{self.root / MOVE} is missing: run init first")
        self.verified, self.gone = load_verified(self.cfg, self.ledger)
        pending = set(self.verified)
        records = Records()
        rows = Rows(self.ledger)
        last = mono_s()
        try:
            self.odd_parts(rows)
            for rel, info in part_files(Path(SRC)):
                if not stat.S_ISREG(info.st_mode) or rel.rsplit("/", 1)[-1].startswith(
                    TMP_PREFIXES
                ):
                    self.counts["not_regular"] += 1
                    continue
                pending.discard(rel)
                self.gone.discard(rel)
                self.one(rel, info, records, rows)
                if mono_s() - last >= PROGRESS_S:
                    self.log(f"verify: {dict(sorted(self.counts.items()))} at {rel}")
                    last = mono_s()
            for rel in sorted(pending):
                require_guard(self.cfg)
                rows.add({"path": rel, "status": "gone"})
                del self.verified[rel]
                self.gone.add(rel)
                self.counts["gone"] += 1
        finally:
            rows.close()

    def odd_parts(self, rows: Rows) -> None:
        """A source part that is not a real directory is never walked: one mismatch row each, so
        the receipt cannot be complete while its files are unaccounted for."""
        for part in odd_parts(Path(SRC)):
            require_guard(self.cfg)
            reason = "source part is not a real directory (a symlink?)"
            rows.add({"path": part, "status": "mismatch", "reason": reason})
            self.counts["mismatch"] += 1
            if len(self.examples["mismatch"]) < LIST_CAP:
                self.examples["mismatch"].append(f"{part}: {reason}")

    def one(self, rel: str, info: os.stat_result, records: Records, rows: Rows) -> None:
        self.counts["files"] += 1
        self.counts["bytes"] += info.st_size
        held = lstat_or_none(self.root / rel)
        before = self.verified.get(rel)
        if held is not None and before == (
            info.st_size,
            info.st_mtime_ns,
            held.st_size,
            held.st_mtime_ns,
        ):
            self.counts["ok"] += 1
            self.counts["unchanged"] += 1
            return
        require_guard(self.cfg)
        row = verify_one(self.root, rel, info, records)
        rows.add(row)
        status = row["status"]
        self.counts[status] += 1
        if status == "ok":
            self.counts[row["method"]] += 1
            self.counts["record_disagrees"] += "record_disagrees" in row
            self.verified[rel] = cast("StatKey", ok_key(row))
            return
        self.verified.pop(rel, None)
        if len(self.examples[status]) < LIST_CAP:
            self.examples[status].append(f"{rel}: {row.get('reason', status)}")

    def receipt(self, started_ms: int, **extra: object) -> dict[str, Any]:
        complete = self.counts["mismatch"] == 0 and self.counts["missing"] == 0
        return {
            "schema": SCHEMA,
            "status": "complete" if complete else "incomplete",
            "root": self.cfg["root"],
            "disk_uuid": self.cfg["disk"]["uuid"],
            "source": SRC,
            "started_ms": started_ms,
            "completed_ms": wall_ms(),
            "counts": {"mismatch": 0, "missing": 0} | dict(sorted(self.counts.items())),
            "mismatch_examples": self.examples["mismatch"],
            "missing_examples": self.examples["missing"],
            "verify_sha256": ledger_sha(self.ledger),
            **extra,
        }


def move_receipt(root: Path) -> dict[str, Any] | None:
    receipt = load_json(root / MOVE / "receipt.json")
    return receipt if isinstance(receipt, dict) else None


def refuse_after_final(root: Path) -> None:
    receipt = move_receipt(root)
    if receipt is not None and receipt.get("status") == "complete":
        raise RefusedError("the move receipt is complete: the new tools own the root now")


def verify(cfg: dict[str, Any], log: Callable[[str], None]) -> int:
    root = Path(cfg["root"])
    require_guard(cfg)
    refuse_after_final(root)
    started = wall_ms()
    verifier = Verifier(cfg, log)
    verifier.run()
    receipt = verifier.receipt(started)
    require_guard(cfg)
    write_atomic(root / MOVE / "verify-receipt.json", canonical(receipt))
    log(f"verify: {receipt['status']} {receipt['counts']}")
    return 0 if receipt["status"] == "complete" else 1


def copy(cfg: dict[str, Any], log: Callable[[str], None]) -> int:
    require_guard(cfg)
    refuse_after_final(Path(cfg["root"]))
    counts = Copier(cfg, log).run()
    log(f"copy: done {dict(sorted(counts.items()))}")
    return 0


# ---------------------------------------------------------------- processes and locks


def pids() -> list[int]:
    with os.scandir(PROC) as entries:
        return sorted(int(entry.name) for entry in entries if entry.name.isdigit())


def cmdline(pid: int) -> list[str]:
    try:
        raw = Path(PROC, str(pid), "cmdline").read_bytes()
    except OSError:
        return []
    return (
        [part.decode("utf-8", "replace") for part in raw.rstrip(b"\0").split(b"\0")] if raw else []
    )


def fd_holders(target: str) -> set[int]:
    """The pids with an open file descriptor on target (an absolute resolved path)."""
    holders: set[int] = set()
    for pid in pids():
        folder = Path(PROC, str(pid), "fd")
        try:
            with os.scandir(folder) as entries:
                names = [entry.name for entry in entries]
        except OSError:
            continue
        for name in names:
            with contextlib.suppress(OSError):
                if str((folder / name).readlink()) == target:
                    holders.add(pid)
                    break
    return holders


def lock_held(path: Path) -> bool:
    """True when some open file description holds the flock on path (a missing file is free). The
    probe takes the lock for an instant, as restart-venues.sh held() does."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise RefusedError(f"lock {path} cannot be opened: {exc}") from exc
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(fd)
    return False


def pid_line(path: Path) -> int | None:
    try:
        first = path.read_bytes().split(b"\n", 1)[0]
    except OSError:
        return None
    digits = re.sub(rb"[^0-9]", b"", first)
    return int(digits) if digits else None


def old_argv_ok(kind: str, argv: list[str]) -> bool:
    """The exact command lines the old start scripts used (start-recorder.sh, start-venues.sh)."""
    app = f"{SRC}/{kind}.py"
    if argv[:3] != [OLD_PY, "-I", app]:
        return False
    rest = argv[3:]
    if rest == ["loop"]:
        return True
    if kind == "mirror":
        return rest == ["fetch", "1"]
    venues = rest[1:]
    return (
        rest[:1] == ["fetch"]
        and bool(venues)
        and len(set(venues)) == len(venues)
        and all(venue in ARCHIVE_VENUES for venue in venues)
    )


def old_writers() -> dict[int, list[str]]:
    """pid -> command line of every process holding a lock of the old mirror or venues loops; any
    holder that is not exactly one of their command lines refuses (nothing is stopped)."""
    real = Path(SRC).resolve()
    found: dict[int, list[str]] = {}
    for name, kind in STOP_LOCKS:
        path = real / name
        if not lock_held(path):
            continue
        holders = fd_holders(str(path)) - {os.getpid()}
        if not holders:
            raise RefusedError(
                f"{path} is held but no holder is visible in {PROC}; nothing stopped"
            )
        named = pid_line(path) if kind == "venues" else None  # mirror never writes its pid
        if named is not None and named not in holders:
            raise RefusedError(f"{path} names pid {named}, which does not hold it; nothing stopped")
        for pid in sorted(holders):
            argv = cmdline(pid)
            if not old_argv_ok(kind, argv):
                raise RefusedError(f"pid {pid} holds {path} but runs {argv}; nothing stopped")
            found[pid] = argv
    return found


def hold_lock(path: Path) -> int | None:
    """Take the old mirror's sync lock for the whole stop, so no nightly sync starts meanwhile."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise RefusedError(
            f"{path} is held: the old mirror's nightly sync runs; retry after it"
        ) from None
    return fd


def wait_exit(fds: dict[int, int], seconds: float) -> list[int]:
    """Wait until every pidfd reports its process gone; returns the pids still alive."""
    poller = select.poll()
    alive = {fd: pid for pid, fd in fds.items()}
    for fd in alive:
        poller.register(fd, select.POLLIN)
    deadline = mono_s() + seconds
    while alive:
        left = deadline - mono_s()
        if left <= 0:
            break
        for fd, _event in poller.poll(left * 1000):
            alive.pop(fd, None)
            poller.unregister(fd)
    return sorted(alive.values())


def terminate(log: Callable[[str], None], targets: dict[int, list[str]]) -> int:
    fds: dict[int, int] = {}
    try:
        for pid, argv in targets.items():
            try:
                fds[pid] = os.pidfd_open(pid)
            except ProcessLookupError:
                continue
            if cmdline(pid) != argv:
                raise RefusedError(f"pid {pid} changed its command line; nothing stopped")
        for pid, fd in fds.items():
            log(f"stop-old: SIGTERM to pid {pid} ({' '.join(targets[pid])})")
            signal.pidfd_send_signal(fd, signal.SIGTERM)
        alive = wait_exit(fds, STOP_WAIT_S)
    finally:
        for fd in fds.values():
            os.close(fd)
    held = [name for name, _kind in STOP_LOCKS if lock_held(Path(SRC, name))]
    if alive or held:
        log(f"stop-old: still running after {STOP_WAIT_S:.0f} s: pids {alive}, locks {held}")
        return 1
    log(f"stop-old: stopped pids {sorted(fds)}")
    return 0


def stop_old(cfg: dict[str, Any], log: Callable[[str], None]) -> int:
    """Stop the old mirror and venues loops by their held locks (design 4.2); deletes nothing."""
    require_guard(cfg)
    missing = [name for name in NEW_PROGRAMS if not Path(PROGRAM_DIR, name).is_file()]
    if missing:
        raise RefusedError(
            f"the switch deploy is not installed ({missing} missing in {PROGRAM_DIR})"
        )
    sync_fd = hold_lock(Path(SRC).resolve() / MIRROR_SYNC_LOCK)
    try:
        targets = old_writers()
        if not targets:
            log("stop-old: no old mirror or venues writer runs")
            return 0
        return terminate(log, targets)
    finally:
        if sync_fd is not None:
            os.close(sync_fd)


def writers_running() -> list[str]:
    """Why the old writers may still run: a held root lock, the old public-history lock, or any
    other process with an argument naming the source (old archive and reconcile workers)."""
    src = Path(SRC)
    locks = (*ROOT_LOCKS, OLD_HISTORY_LOCK)
    problems = [f"{name} is held" for name in locks if lock_held(src / name)]
    for pid in pids():
        argv = cmdline(pid)
        if pid != os.getpid() and any(names_source(arg) for arg in argv):
            problems.append(f"pid {pid} runs {' '.join(argv)[:200]}")
    return problems


def names_source(arg: str) -> bool:
    """An argument naming the source: the path itself, a path below it, or --option=<path>."""
    value = arg.split("=", 1)[1] if arg.startswith("-") and "=" in arg else arg
    return value == SRC or value.startswith(SRC + "/")


# ---------------------------------------------------------------- final


class DestinationPass:
    """final: destination files without a source. Temp artifacts go (a public-history partial
    stays); a daily whose verified source was deleted goes when the verified monthly of the same
    series covers it; every other one is listed and kept."""

    def __init__(self, cfg: dict[str, Any], verifier: Verifier) -> None:
        self.cfg = cfg
        self.root = Path(cfg["root"])
        self.verifier = verifier
        self.counts: Counter[str] = Counter()
        self.kept: list[str] = []

    def run(self) -> None:
        for rel, info in part_files(self.root, OWN_DIRS):
            if lstat_or_none(Path(SRC, rel)) is not None:
                continue
            name = rel.rsplit("/", 1)[-1]
            monthly = covering_monthly(rel)
            if stat.S_ISREG(info.st_mode) and is_temp(name):
                self.remove(rel, "temp_removed")
            elif (
                stat.S_ISREG(info.st_mode)
                and rel in self.verifier.gone
                and monthly is not None
                and monthly in self.verifier.verified
            ):
                self.remove(rel, "covered_removed")
            else:
                self.counts["kept"] += 1
                if len(self.kept) < LIST_CAP:
                    self.kept.append(rel)

    def remove(self, rel: str, counter: str) -> None:
        require_guard(self.cfg)
        (self.root / rel).unlink()
        self.counts[counter] += 1


def final(cfg: dict[str, Any], log: Callable[[str], None]) -> int:
    root = Path(cfg["root"])
    require_guard(cfg)
    refuse_after_final(root)
    source_device(cfg)
    if problems := writers_running():
        raise RefusedError(f"old writers may still run: {problems[:10]}")
    started = wall_ms()
    copied = Copier(cfg, log).run()
    verifier = Verifier(cfg, log)
    verifier.run()
    extras = DestinationPass(cfg, verifier)
    extras.run()
    if problems := writers_running():
        raise RefusedError(f"an old writer started during final: {problems[:10]}")
    receipt = verifier.receipt(
        started,
        copy=dict(sorted(copied.items())),
        destination=dict(sorted(extras.counts.items())),
        destination_kept=extras.kept,
    )
    require_guard(cfg)
    write_atomic(root / MOVE / "verify-receipt.json", canonical(receipt))
    write_atomic(root / MOVE / "receipt.json", canonical(receipt))
    log(f"final: receipt {receipt['status']} {receipt['counts']} {receipt['destination']}")
    return 0 if receipt["status"] == "complete" else 1


# ---------------------------------------------------------------- prune-nvme


def sealed_after(path: Path, since_ms: int) -> bool:
    """A public-history mark written after since_ms that seals the current file (its owner read
    every byte against the official sha256)."""
    mark = load_json(path.with_name(path.name + PH_MARK))
    info = lstat_or_none(path)
    if not isinstance(mark, dict) or info is None:
        return False
    barrier, at_ms, sha = (
        mark.get("verified_after_ctime_ns"),
        mark.get("verified_at_ms"),
        mark.get("sha256"),
    )
    return (
        mark.get("owner") == PH_OWNER
        and isinstance(sha, str)
        and SHA_RE.fullmatch(sha) is not None
        and mark.get("stat")
        == [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]
        and type(barrier) is int
        and barrier > info.st_ctime_ns
        and type(at_ms) is int
        and at_ms >= since_ms
    )


def dropped_daily(root: Path, rel: str, verified: dict[str, StatKey], since_ms: int) -> bool:
    """A moved daily a new tool dropped after its covering monthly (mirror drop_daily, the
    public-history daily prune): the daily is gone and the monthly stands in (monthly_state OK:
    re-sealed after the receipt, or verified and its copy OK; never an unverified unsealed one)."""
    monthly = covering_monthly(rel)
    return (
        monthly is not None
        and lstat_or_none(root / rel) is None
        and monthly_state(root, monthly, verified, since_ms) == OK
    )


def unsealed_zips(root: Path, verified: dict[str, StatKey], since_ms: int) -> list[str]:
    """The moved zips of the public-history plan without a seal written after since_ms (a dropped
    daily whose monthly stands in needs none); a plan row without a string key refuses."""
    plan = load_json(root / PH_PLAN)
    if plan is None:
        return [PH_PLAN] if PH_PLAN in verified else []
    rows = plan.get("rows") if isinstance(plan, dict) else None
    if not isinstance(rows, list):
        return [f"{PH_PLAN} has no rows"]
    keys = [row.get("key") if isinstance(row, dict) else None for row in rows]
    if bad := sum(not isinstance(key, str) for key in keys):
        return [f"{PH_PLAN} has {bad} rows without a string key"]
    return [
        key
        for key in cast("list[str]", keys)
        if key in verified
        and not sealed_after(root / key, since_ms)
        and not dropped_daily(root, key, verified, since_ms)
    ]


def refused_moved(root: Path, verified: dict[str, StatKey], since_ms: int) -> dict[str, str]:
    """key -> reason of the moved files public-history refused after since_ms: the rows of its
    aggTrades-refused.json (Refusals.save: {"owner", "rows": {key: {"reason", "first_seen_ms",
    "last_seen_ms", "count", "traversal"}}, "traversal", "open"}; a row is cleared when its file
    succeeds) whose last_seen_ms is after since_ms and whose key was verified. Such a file may
    never be re-sealed, so prune keeps its NVMe source and lists it instead of refusing for ever.
    A file that is absent, not a regular file, unreadable or of another owner names none (prune
    then refuses for those zips as before)."""
    path = root / PH_REFUSED
    info = lstat_or_none(path)
    data = load_json(path) if info is not None and stat.S_ISREG(info.st_mode) else None
    rows = data.get("rows") if isinstance(data, dict) and data.get("owner") == PH_OWNER else None
    if not isinstance(rows, dict):
        return {}
    found: dict[str, str] = {}
    for key, row in rows.items():
        if not (isinstance(key, str) and key in verified and isinstance(row, dict)):
            continue
        reason, seen = row.get("reason"), row.get("last_seen_ms")
        if isinstance(reason, str) and type(seen) is int and seen >= since_ms:
            found[key] = reason[:REASON_CAP]
    return found


def missing_passes(cfg: dict[str, Any], since_ms: int) -> list[str]:
    missing = []
    for tool in PASS_TOOLS:
        proof = load_json(Path(cfg["run_dir"], f"{tool}.pass.json"))
        if not (
            isinstance(proof, dict)
            and proof.get("tool") == tool
            and proof.get("root") == cfg["root"]
            and type(proof.get("finished_ms")) is int
            and proof["finished_ms"] > since_ms
            and type(proof.get("held_refused")) is int
            and proof["held_refused"] == 0
        ):
            missing.append(tool)
    return missing


def safe_rel(rel: str) -> bool:
    parts = rel.split("/")
    return (
        parts[0] in PARTS
        and all(part not in {"", ".", ".."} for part in parts)
        and not (rel == CM or rel.startswith(CM + "/"))
    )


def rewritten_in_place(rel: str) -> bool:
    """A file the new tools legitimately rewrite on the root after the move: a re-sealed
    public-history mark, a grown venues ledger, a plan or state JSON under manifests/ or state/."""
    *folders, name = rel.split("/")
    return name.endswith(PH_MARK) or (
        not REWRITE_DIRS.isdisjoint(folders) and name.endswith((".json", ".jsonl"))
    )


def binance_zip(rel: str) -> bool:
    return rel.startswith("data/") and rel.endswith(".zip")


def stand_in(root: Path, rel: str, key: StatKey, since_ms: int) -> str:
    """How the destination copy of a verified file stands in for its NVMe source (lstat: never a
    symlink, folder or other type: UNFIT). With its verified mtime_ns: OK at its verified size,
    else UNFIT. With another mtime_ns (a writer on the new root renamed a newer file into place)
    an empty file is UNFIT; a non-empty one is OK for a file the new tools rewrite in place
    (rewritten_in_place) and for a Binance zip public-history re-sealed after the receipt, and KEEP
    for every other file, archive data (*.zip, *.gz) above all: its bytes were never compared with
    the source, so the NVMe source stays and is listed (never deleted, never a refusal)."""
    info = lstat_or_none(root / rel)
    if info is None or not stat.S_ISREG(info.st_mode):
        return UNFIT
    if info.st_mtime_ns == key[3]:
        return OK if info.st_size == key[2] else UNFIT
    if info.st_size == 0:
        return UNFIT
    if rewritten_in_place(rel) or (binance_zip(rel) and sealed_after(root / rel, since_ms)):
        return OK
    return KEEP


def monthly_state(root: Path, monthly: str, verified: dict[str, StatKey], since_ms: int) -> str:
    """How the covering monthly of a dropped daily stands in for the daily: OK when public-history
    re-sealed it after the receipt, else as the verified monthly's own copy stands in (stand_in).
    A monthly never verified and not re-sealed (fetched on the new root after the move: mirror and
    venues do not seal) proves nothing: a non-empty regular one is KEEP (the daily's NVMe source
    stays and is listed; a refusal would last for ever, as nothing will ever verify that monthly),
    anything else UNFIT."""
    if sealed_after(root / monthly, since_ms):
        return OK
    key = verified.get(monthly)
    if key is not None:
        return stand_in(root, monthly, key, since_ms)
    info = lstat_or_none(root / monthly)
    return KEEP if info is not None and stat.S_ISREG(info.st_mode) and info.st_size > 0 else UNFIT


def completed_partial(root: Path, rel: str, since_ms: int) -> bool:
    """rel is a public-history partial download (.public-history.part or its .part.json) the new
    worker completed: it renamed the partial into its zip and re-sealed that zip after the
    receipt (the worker read every byte against the official sha256)."""
    for suffix in PH_PARTIALS:
        if rel.endswith(suffix):
            whole = rel.removesuffix(suffix)
            return whole.endswith(".zip") and sealed_after(root / whole, since_ms)
    return False


def copy_state(root: Path, rel: str, verified: dict[str, StatKey], since_ms: int) -> str:
    """How the destination stands in for the NVMe source of verified rel (OK: the source may be
    deleted; KEEP: it stays and is listed; UNFIT: prune refuses): its own copy (stand_in), or, when
    that copy is gone, the re-sealed zip a public-history partial was completed into, or the
    monthly that covers a daily a new tool dropped (mirror drop_daily, venues drop_dailies, the
    public-history daily prune)."""
    if lstat_or_none(root / rel) is not None:
        return stand_in(root, rel, verified[rel], since_ms)
    if completed_partial(root, rel, since_ms):
        return OK
    monthly = covering_monthly(rel)
    return UNFIT if monthly is None else monthly_state(root, monthly, verified, since_ms)


def changed_sources(
    cfg: dict[str, Any],
    verified: dict[str, StatKey],
    src_dev: int | None,
    since_ms: int,
    *,
    resumed: bool,
    refused: dict[str, str] | None = None,
) -> list[str]:
    """Every verified source still has its verified size and mtime_ns on the source filesystem (a
    missing one only when an earlier prune of this receipt already deleted it) and its destination
    copy is not UNFIT (copy_state), except for a file public-history refused (refused_moved): its
    source is kept whatever its copy."""
    kept = refused or {}
    root, src = Path(cfg["root"]), Path(SRC)
    problems = []
    for rel, (size, mtime_ns, _dst_size, _dst_mtime_ns) in sorted(verified.items()):
        info = lstat_or_none(src / rel)
        if info is None:
            if not resumed:
                problems.append(f"{rel}: source missing")
        elif not stat.S_ISREG(info.st_mode) or (info.st_size, info.st_mtime_ns) != (size, mtime_ns):
            problems.append(f"{rel}: source changed after verification")
        elif device_of(src / rel) != src_dev:
            problems.append(f"{rel}: source is not on the filesystem of {SRC}")
        elif rel not in kept and copy_state(root, rel, verified, since_ms) == UNFIT:
            problems.append(f"{rel}: destination copy missing or unfit")
        if len(problems) >= LIST_CAP:
            break
    return problems


class Pruner:
    """prune-nvme: delete the verified source copies and the other designed NVMe leftovers."""

    def __init__(
        self,
        cfg: dict[str, Any],
        log: Callable[[str], None],
        src_dev: int | None,
        since_ms: int,
        refused: dict[str, str] | None = None,
    ) -> None:
        self.cfg, self.log = cfg, log
        self.root = Path(cfg["root"])
        self.src_dev, self.since = src_dev, since_ms
        self.refused = refused or {}  # moved files public-history refused: kept and listed
        self.counts: Counter[str] = Counter()
        self.kept: list[str] = []
        self.parents: set[Path] = set()

    def keep(self, rel: str, why: str) -> None:
        self.counts["kept"] += 1
        if len(self.kept) < LIST_CAP:
            self.kept.append(f"{rel}: {why}")

    def real_parent(self, path: Path) -> bool:
        """Every folder from the source down to path's parent is a real directory (no symlink) on
        the source filesystem (no mount below the source)."""
        src = Path(SRC)
        if path.parent in self.parents:
            return True
        current = src
        for part in path.parent.relative_to(src).parts:
            current /= part
            if not is_real_dir(current) or device_of(current) != self.src_dev:
                return False
        self.parents.add(path.parent)
        return True

    def on_source(self, path: Path) -> bool:
        """path itself is on the source filesystem, read again right before its unlink or rmdir
        (a source swapped for a symlink to the history root meanwhile reports that device)."""
        return on_device(path, self.src_dev)

    def rmdir(self, path: Path) -> bool:
        """Remove path when it is an empty real directory on the source filesystem (both read
        right before the rmdir); True when it went."""
        if not (is_real_dir(path) and self.on_source(path)):
            return False
        try:
            path.rmdir()
        except OSError:
            return False
        return True

    def require_intact(self) -> bool:
        """True while the source is still the real directory the entry checks found; False when
        a resumed prune finds it already removed; refuses (stops the prune) when it changed."""
        info = lstat_or_none(Path(SRC))
        if info is None and self.src_dev is None:
            return False
        if info is None or not stat.S_ISDIR(info.st_mode) or not self.on_source(Path(SRC)):
            raise RefusedError(f"source {SRC} changed during prune-nvme; stopped")
        return True

    def sources(self, verified: dict[str, StatKey]) -> None:
        src = Path(SRC)
        for rel, (size, mtime_ns, _dst_size, _dst_mtime_ns) in sorted(verified.items()):
            path = src / rel
            if not safe_rel(rel) or protected(rel):
                self.keep(rel, "not deleted by this tool")
                continue
            info = lstat_or_none(path)
            if info is None:
                self.counts["already_gone"] += 1
                continue
            if rel in self.refused:
                self.counts["refused_kept"] += 1
                self.keep(rel, f"public-history refused it: {self.refused[rel]}")
                continue
            if (
                not stat.S_ISREG(info.st_mode)
                or (info.st_size, info.st_mtime_ns) != (size, mtime_ns)
                or not self.real_parent(path)
            ):
                self.keep(rel, "changed, or a folder above it is not a real source folder")
                continue
            state = copy_state(self.root, rel, verified, self.since)
            if state == KEEP:
                self.counts["unproven_kept"] += 1
                self.keep(rel, "its destination stand-in is unproven (newer, never compared)")
                continue
            if state != OK:
                self.keep(rel, "without its destination copy")
                continue
            require_guard(self.cfg)
            self.require_intact()
            if not self.on_source(path):
                self.keep(rel, f"not on the filesystem of {SRC}")
                continue
            path.unlink()
            self.counts["deleted"] += 1
            self.counts["deleted_bytes"] += size

    def coin_m(self) -> None:
        """Delete the NVMe data/futures/cm tree (COIN-M-REMOVED-20261127); symlinks are unlinked,
        never followed."""
        top = Path(SRC, CM)
        if not self.require_intact() or not is_real_dir(top) or not self.real_parent(top / "x"):
            return
        for rel, _info in tree_files(Path(SRC), CM, frozenset()):
            path = Path(SRC, rel)
            require_guard(self.cfg)
            self.require_intact()
            if not self.on_source(path):
                self.keep(rel, f"not on the filesystem of {SRC}")
                continue
            path.unlink()
            self.counts["cm_deleted"] += 1
        remove_empty_dirs(top, self.src_dev)
        self.rmdir(top)

    def logs(self) -> None:
        """Copy the old logs to <root>/logs (sha256 compared), then delete the originals."""
        folder = self.root / "logs"
        sources = [Path(SRC, name) for name in OLD_LOGS] if self.require_intact() else []
        sources.append(Path(self.cfg["disk"]["mount"], COPY_LOG))
        for path in sources:
            info = lstat_or_none(path)
            if info is None or not stat.S_ISREG(info.st_mode):
                continue
            sha = digest_file(path, "sha256")
            target = folder / path.name
            if target.exists() and digest_file(target, "sha256") != sha:
                target = folder / f"{path.name}.{sha[:12]}"
            if not target.exists():
                require_guard(self.cfg)
                folder.mkdir(mode=DIR_MODE, exist_ok=True)
                tmp = target.with_name(COPY_TMP + target.name)
                copy_bytes(path, tmp)
                fsync_file(tmp)
                tmp.replace(target)
                fsync_dir(folder)
            if digest_file(target, "sha256") != sha:
                self.keep(str(path), "log copy differs")
                continue
            if path.is_relative_to(SRC) and not self.on_source(path):
                self.keep(str(path), "log not on the source filesystem")
                continue
            require_guard(self.cfg)
            fsync_file(target)  # durable before its original goes (also a copy an older run left)
            fsync_dir(folder)
            path.unlink()
            self.counts["logs_moved"] += 1

    def locks(self) -> None:
        """Delete the old root lock files no process holds (the flock is held while deleting)."""
        if not self.require_intact():
            return
        for name in ROOT_LOCKS:
            path = Path(SRC, name)
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            except FileNotFoundError:
                continue
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.keep(name, "lock held")
            else:
                if not self.on_source(path):
                    self.keep(name, "lock not on the source filesystem")
                    continue
                require_guard(self.cfg)
                path.unlink()
                self.counts["locks_deleted"] += 1
            finally:
                os.close(fd)

    def leftovers(self) -> list[str]:
        src = Path(SRC)
        if not self.require_intact():
            return []
        for part in PARTS:
            if is_real_dir(src / part) and self.on_source(src / part):
                self.counts["dirs_removed"] += remove_empty_dirs(src / part, self.src_dev)
                self.rmdir(src / part)
        if self.rmdir(src):
            return []
        with contextlib.suppress(OSError), os.scandir(src) as entries:
            return sorted(entry.name for entry in entries)[:LIST_CAP]
        return []


def prune(cfg: dict[str, Any], log: Callable[[str], None], receipt_arg: Path) -> int:
    root = Path(cfg["root"])
    require_guard(cfg)
    path = root / MOVE / "receipt.json"
    if receipt_arg.resolve() != path:
        raise RefusedError(f"--receipt must be {path}")
    receipt = move_receipt(root)
    if (
        receipt is None
        or receipt.get("status") != "complete"
        or receipt.get("root") != cfg["root"]
        or receipt.get("disk_uuid") != cfg["disk"]["uuid"]
        or type(receipt.get("completed_ms")) is not int
    ):
        raise RefusedError("the move receipt is not complete for this root and disk")
    since = receipt["completed_ms"]
    ledger = root / MOVE / "verify.jsonl"
    if ledger_sha(ledger) != receipt.get("verify_sha256"):
        raise RefusedError("verify.jsonl differs from the one the receipt names")
    verified, _gone = load_verified(cfg, ledger)
    receipt_sha = digest_file(path, "sha256")
    started_path = root / MOVE / "prune-started.json"
    started = load_json(started_path)
    resumed = isinstance(started, dict) and started.get("receipt_sha256") == receipt_sha
    # A resumed prune whose earlier run already removed the empty source only writes its report.
    gone_source = resumed and lstat_or_none(Path(SRC)) is None
    src_dev = None if gone_source else source_device(cfg)
    refused = refused_moved(root, verified, since)
    unsealed = [key for key in unsealed_zips(root, verified, since) if key not in refused]
    for problems, what in (
        (
            changed_sources(cfg, verified, src_dev, since, resumed=resumed, refused=refused),
            "sources changed",
        ),
        (unsealed, "public-history has neither re-sealed nor refused these moved zips"),
        (missing_passes(cfg, since), "no clean pass on the new root after the receipt"),
    ):
        if problems:
            raise RefusedError(f"{what} ({len(problems)}): {problems[:10]}")
    if not resumed:
        require_guard(cfg)
        write_atomic(started_path, canonical({"receipt_sha256": receipt_sha, "at_ms": wall_ms()}))
    pruner = Pruner(cfg, log, src_dev, since, refused)
    pruner.sources(verified)
    pruner.coin_m()
    pruner.logs()
    pruner.locks()
    leftovers = pruner.leftovers()
    report = {
        "schema": SCHEMA,
        "receipt_sha256": receipt_sha,
        "completed_ms": wall_ms(),
        "counts": dict(sorted(pruner.counts.items())),
        "kept": pruner.kept,
        "unmanaged_leftovers": leftovers,
        "source_removed": not Path(SRC).exists(),
    }
    require_guard(cfg)
    write_atomic(root / MOVE / "prune-receipt.json", canonical(report))
    log(f"prune-nvme: {report['counts']}; leftovers {leftovers[:20]}")
    return 0


# ---------------------------------------------------------------- growth counters (reader)
# Design change ROLL-GROWTH-COUNTERS: the data tools (mirror.py, venues.py,
# public_market_history.py) count the bytes of the data files they land and delete per UTC day
# in <root>/manifests/growth/<tool>.json. These GROWTH_* names and growth_* functions are the
# reader part of the block those tools copy verbatim; a test keeps the copies AST-identical.
GROWTH_DIR = "manifests/growth"
GROWTH_SCHEMA = 1
GROWTH_KEYS = ("steady_landed", "steady_deleted", "backfill_landed", "backfill_deleted")
GROWTH_TOP = frozenset({"schema", "tool", "updated_ms", "days"})
GROWTH_KEEP_DAYS = 62
GROWTH_MAX_BYTES = 1 << 20
GROWTH_DAY_MS = 86_400_000
GROWTH_DAY_RE = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])")


def growth_day(at_ms: int) -> str:
    """The UTC day (YYYY-MM-DD) of a wall time in ms."""
    return time.strftime("%Y-%m-%d", time.gmtime(at_ms // 1000))


def growth_row_problem(day: str, row: object) -> str:
    """ "" when day is YYYY-MM-DD and row maps exactly GROWTH_KEYS to non-negative integers."""
    if not GROWTH_DAY_RE.fullmatch(day):
        return f"day {day!r} is not YYYY-MM-DD"
    if not isinstance(row, dict) or set(row) != set(GROWTH_KEYS):
        return f"day {day}: keys must be exactly {list(GROWTH_KEYS)}"
    if not all(type(value) is int and value >= 0 for value in row.values()):
        return f"day {day}: counts must be non-negative integers"
    return ""


def growth_problem(body: object, tool: str) -> str:
    """ "" when body is the counters file of tool (schema 1, closed keys), else the problem."""
    if not isinstance(body, dict) or set(body) != GROWTH_TOP:
        return f"keys must be exactly {sorted(GROWTH_TOP)}"
    head = (
        (
            type(body["schema"]) is int and body["schema"] == GROWTH_SCHEMA,
            f"schema must be {GROWTH_SCHEMA}",
        ),
        (body["tool"] == tool, f"tool must be {tool}"),
        (
            type(body["updated_ms"]) is int and body["updated_ms"] >= 0,
            "updated_ms must be a non-negative integer",
        ),
        (isinstance(body["days"], dict), "days must be an object"),
    )
    problem = next((message for ok, message in head if not ok), "")
    if problem:
        return problem
    rows = (growth_row_problem(day, row) for day, row in body["days"].items())
    return next((message for message in rows if message), "")


def growth_read(path: Path) -> tuple[bytes | None, str]:
    """(bytes, "") of a counters file; (None, "") when it is missing; (None, why) when it is a
    symlink or another non-regular file, larger than GROWTH_MAX_BYTES or unreadable."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        return None, ""
    except OSError as exc:
        return None, f"unreadable: {type(exc).__name__}: {exc}"
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None, "not a regular file"
        data = os.read(fd, GROWTH_MAX_BYTES + 1)
    except OSError as exc:
        return None, f"unreadable: {type(exc).__name__}: {exc}"
    finally:
        os.close(fd)
    if len(data) > GROWTH_MAX_BYTES:
        return None, f"larger than {GROWTH_MAX_BYTES} bytes"
    return data, ""


def growth_load(path: Path, tool: str) -> tuple[dict[str, dict[str, int]], str]:
    """(days, problem) of tool's counters file: ({}, "") when it is missing, ({}, why) when it
    cannot be read or does not follow schema 1 (the writer then counts again from now and
    history_move.py roll leaves it out; neither fails)."""
    data, problem = growth_read(path)
    if problem or data is None:
        return {}, problem
    try:
        body = json.loads(data)
    except (ValueError, RecursionError) as exc:
        return {}, f"not JSON: {type(exc).__name__}: {exc}"
    problem = growth_problem(body, tool)
    if problem:
        return {}, problem
    return cast("dict[str, dict[str, int]]", body["days"]), ""


# ---------------------------------------------------------------- roll


def fs_usage(mount: str) -> tuple[int, int, int]:
    """(total, used, available to uid 1000) bytes of the history filesystem."""
    fs = os.statvfs(mount)
    return (
        fs.f_blocks * fs.f_frsize,
        (fs.f_blocks - fs.f_bfree) * fs.f_frsize,
        fs.f_bavail * fs.f_frsize,
    )


def hold_ok(hold: object) -> bool:
    if not _closed(hold, HOLD_KEYS):
        return False
    years = hold["years"]
    return (
        type(hold["schema"]) is int
        and hold["schema"] == SCHEMA
        and isinstance(hold["holder"], str)
        and bool(hold["holder"])
        and hold["kind"] in HOLD_KINDS
        and isinstance(years, list)
        and all(type(year) is int for year in years)
        and bool(years)
        and isinstance(hold["reason"], str)
    )


def read_holds(root: Path) -> list[dict[str, Any]]:
    """Every hold file; an unreadable or malformed one is a real failure (never ignored)."""
    folder = root / HOLDS
    try:
        with os.scandir(folder) as entries:
            names = sorted(entry.name for entry in entries if entry.name.endswith(".json"))
    except FileNotFoundError:
        return []
    holds = []
    for name in names:
        hold = load_json(folder / name)
        if not hold_ok(hold):
            raise RollError(f"hold {folder / name} is unreadable or does not follow schema 1")
        holds.append(cast("dict[str, Any]", hold))
    return holds


def holders_of(holds: list[dict[str, Any]], year: int) -> list[str]:
    """The holders whose hold names year (any of them blocks its roll-off)."""
    return sorted(hold["holder"] for hold in holds if year in hold["years"])


def read_growth(root: Path) -> tuple[dict[str, dict[str, dict[str, int]]], dict[str, str]]:
    """(tool -> days, tool -> why its file was left out) of the data tools' growth counters,
    <root>/manifests/growth/<tool>.json for archive, venues and mirror: a missing file adds
    nothing; an unreadable or malformed one adds nothing either and is reported, never a failure
    (unlike a hold file, see read_holds)."""
    found: dict[str, dict[str, dict[str, int]]] = {}
    unread: dict[str, str] = {}
    for tool in MBIT_TOOLS:
        days, problem = growth_load(root / GROWTH_DIR / f"{tool}.json", tool)
        if problem:
            unread[tool] = problem
        else:
            found[tool] = days
    return found, unread


def steady_growth(
    counters: dict[str, dict[str, dict[str, int]]], now_ms: int, window_days: int
) -> tuple[float, int]:
    """(steady bytes per day, days covered): over the complete UTC days of the last window_days
    (today, still running, is left out), the sum over the tools of steady_landed - steady_deleted,
    divided by the days any tool's counters cover. Backfill counts never enter it."""
    window = {growth_day(now_ms - back * DAY_MS) for back in range(1, window_days + 1)}
    covered: set[str] = set()
    net = 0
    for days in counters.values():
        for day, row in days.items():
            if day in window:
                covered.add(day)
                net += row["steady_landed"] - row["steady_deleted"]
    if not covered:
        return 0.0, 0
    return net / len(covered), len(covered)


def roll_trigger(free: int, growth: float, days: int, rolling: dict[str, Any]) -> str:
    """Why a year is rolled off now: "full" when the free space above the floor is below
    rolling.full_margin_bytes, whatever the coverage (a full disk always frees a year);
    "forecast" when at least MIN_SAMPLE_DAYS days are covered, steady growth is positive and the
    free space above the floor lasts fewer than rolling.forecast_days at it; else ""."""
    if free < rolling["full_margin_bytes"]:
        return "full"
    if days >= MIN_SAMPLE_DAYS and growth > 0 and free < rolling["forecast_days"] * growth:
        return "forecast"
    return ""


def quiet_decision(growth: float, days: int) -> str:
    """The decision of a run that rolls nothing off: measuring (fewer than MIN_SAMPLE_DAYS days
    covered), not-growing or room."""
    if days < MIN_SAMPLE_DAYS:
        return "measuring"
    return "not-growing" if growth <= 0 else "room"


def trade_files(root: Path) -> Iterator[tuple[str, int, str, int]]:
    """(path, bytes, venue, year) of every trade file under the root (design 2.1 layouts)."""
    for venue, tree, pattern in TRADE_TREES:
        for rel, info in tree_files(root, tree, frozenset()):
            found = pattern.fullmatch(rel)
            if found and stat.S_ISREG(info.st_mode):
                yield rel, info.st_size, venue, int(found[2])


def undated_trades(root: Path) -> int:
    """How many Binance Spark part exports (no month in the name) a roll-off keeps."""
    return sum(
        1
        for _venue, tree, pattern in TRADE_TREES
        if pattern is BINANCE_TRADE
        for rel, _info in tree_files(root, tree, frozenset())
        if BINANCE_UNDATED.fullmatch(rel)
    )


def unfinished_year(events: list[dict[str, Any]]) -> int | None:
    """The year of a start row no complete or aborted-held row closed (a roll-off to finish)."""
    open_year: int | None = None
    for event in events:
        if event.get("event") == "start" and type(event.get("year")) is int:
            open_year = event["year"]
        elif event.get("event") in CLOSING_EVENTS and event.get("year") == open_year:
            open_year = None
    return open_year


def prune_done(root: Path) -> bool:
    """roll waits for prune-nvme: a roll-off before it deletes moved files whose NVMe sources prune
    still compares with their copies (and moved plan zips it wants re-sealed), so prune would refuse
    forever. Done: prune-receipt.json names the current move receipt, or the move had no source
    (init's empty receipt: nothing to prune)."""
    receipt = move_receipt(root)
    if receipt is None:
        return False
    if receipt.get("empty_source") is True:
        return True
    report = load_json(root / MOVE / "prune-receipt.json")
    return isinstance(report, dict) and report.get("receipt_sha256") == digest_file(
        root / MOVE / "receipt.json", "sha256"
    )


class Roller:
    """roll: one rolling-years step (decision HISTORY-ROLLING-YEARS-20261127)."""

    def __init__(self, cfg: dict[str, Any], log: Callable[[str], None], now_ms: int) -> None:
        self.cfg, self.log, self.now = cfg, log, now_ms
        self.root = Path(cfg["root"])
        self.folder = self.root / ROLLING
        self.ledger = self.folder / "ledger.jsonl"
        self.unread: dict[str, str] = {}  # growth counters left out (read_growth)

    def write(self, path: Path, data: bytes) -> None:
        require_guard(self.cfg, need_receipt=True)
        write_atomic(path, data)

    def row(self, path: Path, row: dict[str, Any]) -> None:
        require_guard(self.cfg, need_receipt=True)
        append_row(path, row)

    def status(self, decision: str, **details: object) -> int:
        """status.json: the decision, its details and the growth counters this run left out."""
        self.write(
            self.folder / "status.json",
            canonical(
                {
                    "at_ms": self.now,
                    "decision": decision,
                    "growth_unreadable": self.unread,
                    **details,
                }
            ),
        )
        self.log(f"roll: {decision} {details}")
        return 0

    def sample(self) -> tuple[int, int]:
        """The usage sample of this run, fsync'd (status only: growth comes from the counters):
        (available bytes, floor bytes)."""
        total, used, avail = fs_usage(self.cfg["disk"]["mount"])
        floor = floor_bytes(self.cfg, total)
        self.row(
            self.folder / "usage.jsonl",
            {
                "at_ms": self.now,
                "used_bytes": used,
                "total_bytes": total,
                "avail_bytes": avail,
                "floor_bytes": floor,
            },
        )
        return avail, floor

    def steady(self) -> tuple[float, int]:
        """Steady growth per day and the days covered (steady_growth); a tool's counters that
        cannot be read are logged and left out."""
        counters, self.unread = read_growth(self.root)
        for tool, why in self.unread.items():
            self.log(f"roll: growth counters of {tool} left out ({why})")
        return steady_growth(counters, self.now, self.cfg["rolling"]["growth_window_days"])

    def run(self) -> int:
        require_guard(self.cfg, need_receipt=True)
        self.folder.mkdir(mode=DIR_MODE, exist_ok=True)
        events = read_jsonl(self.ledger)
        holds = read_holds(self.root)
        avail, floor = self.sample()  # every run, also one that resumes
        open_year = unfinished_year(events)
        if open_year is not None:
            return self.resume(open_year)
        growth, days = self.steady()
        rolling = self.cfg["rolling"]
        free = avail - floor
        details: dict[str, object] = {
            "growth_bytes_per_day": round(growth),
            "covered_days": days,
            "free_above_floor": free,
            "forecast_days": rolling["forecast_days"],
            "full_margin_bytes": rolling["full_margin_bytes"],
        }
        if growth > 0:
            details["days_left"] = round(free / growth, 3)
        trigger = roll_trigger(free, growth, days, rolling)
        if not trigger:
            return self.status(quiet_decision(growth, days), **details)
        details["trigger"] = trigger
        if not prune_done(self.root):
            return self.status("waiting-prune", **details)
        return self.roll_off(holds, details)

    def resume(self, year: int) -> int:
        """Complete an unfinished roll-off first; a hold now naming its year closes it instead
        (aborted-held: nothing stays open, the next run starts afresh)."""
        if blocking := self.delete_year(year):
            return self.status("held", year=year, holders=blocking, aborted=True, resumed=True)
        return self.status("finished-unfinished-roll-off", year=year)

    def roll_off(self, holds: list[dict[str, Any]], details: dict[str, object]) -> int:
        this_year = time.gmtime(self.now // 1000).tm_year
        years = {year for _rel, _size, _venue, year in trade_files(self.root) if year < this_year}
        if not years:
            raise RollError(f"a roll-off is due but no trade year before {this_year} is left")
        year = min(years)
        if blocking := holders_of(holds, year):
            return self.status("held", year=year, holders=blocking, **details)
        files = sorted(
            (rel, size, venue)
            for rel, size, venue, found in trade_files(self.root)
            if found == year
        )
        listing = "".join(f"{rel}\n" for rel, _size, _venue in files).encode()
        per_venue: dict[str, list[int]] = {}
        for _rel, size, venue in files:
            counts = per_venue.setdefault(venue, [0, 0])
            counts[0] += 1
            counts[1] += size
        self.write(self.folder / f"roll-{year}.list", listing)
        self.row(
            self.ledger,
            {
                "event": "start",
                "year": year,
                "files": len(files),
                "bytes": sum(f[1] for f in files),
                "list_sha256": hashlib.sha256(listing).hexdigest(),
                "per_venue": per_venue,
                "undated_kept": undated_trades(self.root),
                "at_ms": self.now,
                **details,
            },
        )
        if blocking := self.delete_year(year):
            return self.status("held", year=year, holders=blocking, aborted=True, **details)
        return self.status("rolled-off", year=year, **details)

    def floor_year(self, year: int) -> None:
        path = self.folder / "floor-year.json"
        held = load_json(path)
        earliest = held.get("earliest_trade_year") if isinstance(held, dict) else None
        if type(earliest) is int and earliest > year:
            return
        self.write(
            path,
            canonical(
                {
                    "schema": SCHEMA,
                    "earliest_trade_year": year + 1,
                    "rolled_year": year,
                    "at_ms": self.now,
                }
            ),
        )

    def delete_year(self, year: int) -> list[str]:
        """The holds are read again, on the first and on a resumed run alike: a hold now naming the
        year closes the roll-off with an aborted-held row and is returned (floor-year.json not
        written, nothing deleted, nothing left open). Else floor-year.json, then the year's files
        are listed (after the floor write: a trade tool reads floor-year.json right before it
        publishes a file, so a file of that year that landed since the start row's listing is in
        this one, PR2 integrated review; that narrows the orphan window, it does not close it: a
        file a tool publishes in the milliseconds between its floor-year.json read and this
        listing passing its folder is left behind, and it heals at the next roll-off, which picks
        that year again as the oldest left), every one deleted under the guard, then the
        completion row with the number listed (listed_files). Rerun after a crash, it completes
        the same year."""
        if blocking := holders_of(read_holds(self.root), year):
            self.row(
                self.ledger,
                {"event": "aborted-held", "year": year, "holders": blocking, "at_ms": wall_ms()},
            )
            return blocking
        self.floor_year(year)
        files = [
            (rel, size) for rel, size, _venue, found in trade_files(self.root) if found == year
        ]
        deleted = nbytes = 0
        for rel, size in files:
            require_guard(self.cfg, need_receipt=True)
            try:
                (self.root / rel).unlink()
            except FileNotFoundError:
                continue
            deleted += 1
            nbytes += size
        require_guard(self.cfg, need_receipt=True)
        root_dev = device_of(self.root)
        for _venue, tree, _pattern in TRADE_TREES:
            remove_empty_dirs(self.root / tree, root_dev)
        self.row(
            self.ledger,
            {
                "event": "complete",
                "year": year,
                "listed_files": len(files),
                "deleted_files": deleted,
                "deleted_bytes": nbytes,
                "at_ms": wall_ms(),
            },
        )
        return []


def roll(cfg: dict[str, Any], log: Callable[[str], None]) -> int:
    verdict = history_guard(cfg, need_receipt=True)
    if verdict:
        say(f"WAITING_HISTORY_DISK {verdict}")
        return 0
    roller = Roller(cfg, log, wall_ms())
    try:
        return roller.run()
    except (OSError, RefusedError, RollError) as exc:
        log(f"roll FAILED: {type(exc).__name__}: {exc}")
        with contextlib.suppress(OSError, RefusedError):
            roller.row(
                roller.ledger,
                {"event": "error", "error": f"{type(exc).__name__}: {exc}", "at_ms": wall_ms()},
            )
        return 1


# ---------------------------------------------------------------- init, check, main


def source_has_data() -> bool:
    """Any regular file in the source parts; a part that is not a real directory refuses (its
    files would be invisible, so the source would wrongly read as empty)."""
    if odd := odd_parts(Path(SRC)):
        raise RefusedError(f"source parts {odd} are not real directories (symlinks?)")
    return any(stat.S_ISREG(info.st_mode) for _rel, info in part_files(Path(SRC)))


def init(cfg: dict[str, Any], log: Callable[[str], None]) -> int:
    """Mount 0755 when this uid owns it, the root and <root>/manifests/move; with no source data a
    complete empty receipt (a fresh disk)."""
    root, mount = Path(cfg["root"]), Path(cfg["disk"]["mount"])
    for _step in range(INIT_STEPS):
        verdict = history_guard(cfg, need_receipt=False)
        if verdict.startswith("mount-mode:"):
            mount.chmod(DIR_MODE)
            log(f"init: {mount} set to 0755")
        elif verdict.startswith("root-missing:"):
            root.mkdir(mode=DIR_MODE)
            log(f"init: {root} created")
        else:
            break
    require_guard(cfg)
    for folder in (root / "manifests", root / MOVE):
        folder.mkdir(mode=DIR_MODE, exist_ok=True)
    if move_receipt(root) is not None:
        log("init: a move receipt exists; nothing more to do")
        return 0
    # An absent source is a fresh disk; a present one must pass the source checks first (a source
    # that is a symlink to the empty root would otherwise read as empty and activate the tools).
    if lstat_or_none(Path(SRC)) is not None:
        source_device(cfg)
        if source_has_data():
            log(f"init: {SRC} holds history; next: copy, verify, stop-old, final")
            return 0
    now = wall_ms()
    receipt = {
        "schema": SCHEMA,
        "status": "complete",
        "root": cfg["root"],
        "disk_uuid": cfg["disk"]["uuid"],
        "source": SRC,
        "started_ms": now,
        "completed_ms": now,
        "counts": {},
        "verify_sha256": EMPTY_SHA,
        "empty_source": True,
    }
    require_guard(cfg)
    write_atomic(root / MOVE / "receipt.json", canonical(receipt))
    log("init: no source data; complete empty receipt written")
    return 0


def check(path: Path) -> int:
    """Read-only: parses the config, runs the guard and reports the move state; exit 0 when the
    code and the config are sound even if the disk is absent."""
    try:
        cfg = load_config(path)
    except ConfigError as exc:
        say(f"CONFIG REFUSED: {exc}")
        return 2
    verdict = history_guard(cfg, need_receipt=False)
    report: dict[str, object] = {"config": str(path), "root": cfg["root"], "guard": verdict or "ok"}
    if not verdict:
        root = Path(cfg["root"])
        receipt = move_receipt(root)
        checked = load_json(root / MOVE / "verify-receipt.json")
        report["receipt"] = receipt.get("status") if receipt else "absent"
        report["verify"] = checked.get("counts") if isinstance(checked, dict) else "absent"
        report["data_tools_active"] = history_guard(cfg, need_receipt=True) == ""
    say(json.dumps(report, sort_keys=True))
    return 0


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        prog="history_move.py",
        description="Move the history archives to the USB history disk; roll off old trade years.",
    )
    top.add_argument("--config", default=CONFIG, help=f"history config (default {CONFIG})")
    commands = top.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="read-only: config, guard verdict, move state")
    commands.add_parser("init", help="mount 0755, manifests/move; empty receipt for empty source")
    commands.add_parser("copy", help="copy the source parts (resumes copy_archive.py)")
    commands.add_parser("verify", help="verify every copied file")
    commands.add_parser("stop-old", help="stop the old mirror and venues loops")
    commands.add_parser("final", help="last copy and verify; writes the move receipt")
    pruning = commands.add_parser("prune-nvme", help="delete the verified NVMe copies")
    pruning.add_argument("--receipt", required=True, help="<root>/manifests/move/receipt.json")
    commands.add_parser("roll", help="one rolling-years step")
    return top


COMMANDS: dict[str, Callable[[dict[str, Any], Callable[[str], None]], int]] = {
    "init": init,
    "copy": copy,
    "verify": verify,
    "stop-old": stop_old,
    "final": final,
    "roll": roll,
}


def run(cfg: dict[str, Any], log: Callable[[str], None], args: argparse.Namespace) -> int:
    if args.command == "prune-nvme":
        return prune(cfg, log, Path(args.receipt))
    return COMMANDS[args.command](cfg, log)


def busy(log: Callable[[str], None], command: str, lock: Path) -> int:
    """Another history_move command holds the lock: a refusal, except for roll, the daily step,
    which only waits for its next run (busy, exit 0: not a failure)."""
    if command == "roll":
        log(f"BUSY: another history_move command holds {lock}")
        return 0
    log(f"REFUSED: another history_move command holds {lock}")
    return 1


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    path = Path(args.config)
    if args.command == "check":
        return check(path)
    try:
        cfg = load_config(path)
    except ConfigError as exc:
        say(f"REFUSED: config {exc}")
        return 2
    run_dir = Path(cfg["run_dir"])
    log = Log(run_dir)
    try:
        with (run_dir / LOCK_NAME).open("a", encoding="utf-8") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return busy(log, args.command, run_dir / LOCK_NAME)
            return run(cfg, log, args)
    except RefusedError as exc:
        log(f"REFUSED: {exc}")
        return 1
    except OSError as exc:
        log(f"FAILED: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
