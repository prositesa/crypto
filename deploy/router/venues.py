# ruff: noqa: INP001 -- Standalone router payload, deployed without a package.
"""Mirror of Bybit's, OKX's and Kraken's public market history on the USB history disk, kept up
to date by itself.

The user asked for it on 2026-10-16 ("Bybit وOKX حملها وخلها تتحدث اوتوماتيك"); Kraken Derivatives
was added the same day as the fourth exchange (.cache/kr-design/PLAN.md 6.4 RC-KR2). No account, no
key, no trading: public keyless reads only, paced far below each venue's documented limit. Since
2026-11-27 (HISTORY-ON-USB-20261127, HISTORY-FULL-ON-USB-20261127, HISTORY-ROLLING-YEARS-20261127 and
the approval of .cache/claude-85437152/data-tools-design-20261127/HISTORY-DESIGN.md 2.3-2.6, 3.1-3.4)
it also downloads the WHOLE trade history of every crypto USDT- and USDC-margined perpetual of the
three venues, and it writes only under the history root on the USB disk.

    python -I venues.py COMMAND [--config C] [--run-dir R], COMMAND one of
    check                  read-only: config, guard verdict (writes nothing, creates nothing)
    list <venue>           refresh the venue's listing and write its manifests
    fetch <venue> [...]    download what the manifests list (resumable, verified)
    sync                   every enabled venue: refresh, then fetch only what is new
    loop                   sync now, then throughout the day (survives a failed pass)
The supervisor runs `venues.py loop --config /data/recorder/history.json --run-dir
/data/recorder/public-market-run`.

Config (default /data/recorder/history.json, schema 1, closed keys, the schema of history_move.py):
the history root `root` (every data file, manifest, ledger and gap row lives under it), `run_dir`
(NVMe program state: the two locks), `disk` (the guard), `floor` {share, extra_bytes} (free-space
floor of the root's filesystem: int(share * total) + extra_bytes, counted on f_bavail), `trades`
{bybit, okx, kraken: {from}} ("earliest" or the first month "YYYY-MM" kept; OKX: a UTC+8 month),
`venues` {bybit, okx, kraken: {enabled}} (which venues sync and loop handle) and `mbit` {venues}
(optional shared byte cap in Mbit/s, 0 = none). The loop reads the file again at the start of every
pass; a malformed file, or one that names another root or run dir, makes the loop wait.

Guard (history_guard, design 3.1, a verbatim copy of the one in history_move.py): before every pass,
before each new file and before every write or delete under the root (file, mkdir, manifest, ledger,
gap row, hold, compact, unlink), including the complete move receipt (item 7). While it fails
nothing is written or deleted anywhere under the root; the loop logs one line when the verdict
changes and re-checks every SYNC_RETRY_S; it never exits for a missing disk. Logs go to stderr (the
supervisor appends them to run/venues.log). Locks: <run_dir>/.venues-loop.lock (one loop) and
<run_dir>/.venues.lock (taken while a pass runs); whoever takes a lock writes its pid into it.

Bybit has no bulk archive of 1-minute candles, so they come from its public REST API v5
(api.bybit.com): the symbol universe from instruments-info (live AND status=Closed, so delisted
contracts are included), 1m klines, funding history and 1h open interest of every USDT linear
perpetual, written as gzip CSV files per symbol: one file per complete month, one per complete day of
the current month; on the first sync of a new month the days are sealed into the month's file (from
the daily files, REST only for a missing day) and the daily files go. Every file is complete when it
lands (written whole, then renamed) and is never appended to later.

OKX publishes an official daily all-swap archive found through a JSON listing API
(/api/v5/public/market-data-history): one zip per UTC+8 day with the 1m candles of every perpetual
swap, delisted ones included, and one with the funding rates, from 2021-09-01. The zips are kept whole
as published (they also hold the coin-margined swaps, whose rows readers ignore: decision 3 of
DATA-TOOLS-DESIGN-ANSWERS-20261127) and verified against the MD5 the CDN sends (Content-MD5, else a
plain ETag). Days without a daily funding file (2022-01 and around) are patched with the monthly
per-family funding files. Open interest has no archive: daily values since 2024-01-01 and hourly
values from the first sync on come from rubik/stat/contracts/open-interest-history.

Kraken (futures.kraken.com, linear perpetuals PF_<COIN>USD) has no bulk archive either: the universe
is /derivatives/api/v3/instruments, live and ?expired=true; klines_1m, mark_1m, index_1m, funding_1h,
oi_5m, liqvol_1m and liqvol_1h are written like Bybit's (kr-design KC4: klines and the analytics only
for the 13 crypto categories of KRAKEN_CRYPTO). Delisted symbols are cut at their last funding row +
1 h, else after their last minute with volume.

Trade history (the dataset `trades` of each venue, always the LAST dataset of a venue's pass, its
files newest period first across all symbols, so the small datasets stay current and a full disk
keeps the newest trades). Scope: crypto USDT/USDC perpetuals only (decision 1 of
DATA-TOOLS-DESIGN-ANSWERS-20261127): Bybit symbolType '' or 'innovation' with settleCoin USDT or
USDC; OKX families -USDT/-USDC whose instCategory is "1" (a family OKX no longer lists and no kept
catalogue record names is planned as crypto by the rule `okx-unrecorded`, written in the plan,
never silently); Kraken PF_ whose category is outside KRAKEN_TRADFI. Coin-margined, dated, spot,
margin and options trade files are never listed. Each pass also honours trades.<venue>.from and
<root>/manifests/rolling/floor-year.json (no trade file of a year before earliest_trade_year is
planned or downloaded; a malformed floor-year file stops the trade stage). Files:
    bybit/trades/<SYM>/<SYM><YYYY-MM-DD>.csv.gz   as published on public.bybit.com/trading, one per
        UTC day from max(first candle, 2020-03-25) to the delisting day (no launchTime fallback: a
        symbol without a probed first candle is not planned this pass); Content-Length, the MD5 of a
        single-part ETag (a multipart ETag '-N' carries none), the whole gzip stream, header form B1
        or B2, the column count of every line, and the first and last line by era (descending rows
        and fraction seconds up to 2021-12-06, ascending integer seconds 2021-12-07..2022-12-20,
        ascending fraction seconds after); a 404 is recorded in bybit-trades.absent.jsonl (asked again
        every pass while the day is younger than ABSENT_YOUNG_DAYS, else every ABSENT_RETRY_DAYS).
    okx/trades/<FAMILY>-SWAP/<FAMILY>-SWAP-trades-<YYYY-MM>.zip   module 1 monthly files as published
        (UTC+8 months from 2021-10, complete and published months only), families of a month taken
        from that month's verified all-swap candle files and listed 5 per call; Content-MD5 or MD5
        ETag, the one CSV member read to its end (CRC, ZIP64 members included), layout O1 (6 columns)
        or O2 (7) by column count, every line's column count, first and last line time and side;
        every kept file is HEADed every RECHECK_DAYS and fetched again when its ETag changed (OKX
        re-publishes old files).
    kraken/trades/<PF_SYM>/<PF_SYM>-trades-<YYYY-MM[-DD]>.csv.gz   written from the public executions
        history (api/history/v3/market/<symbol>/executions, 1000 a page, continuation token), one file
        per complete month and per day of the current month, days sealed into the month; timestamps
        non-decreasing, execution uids unique among the executions of one timestamp (overlapping
        pages land there), every row inside the unit; each row keeps the maker, taker and old taker
        orders' orderType as given (the only trade-type marker the venue publishes).
A file whose format is not one of the measured ones is a per-file refusal
(<venue>-trades.refused.jsonl), asked again after REFUSED_RETRY_DAYS or by another program version,
never blocking the other files. Files above RESUME_MIN_BYTES resume by HTTP Range
(<venue>-trades.partial.json). While a venue's trade plan still has files to download it holds
<root>/manifests/holds/venues-<venue>-backfill.json (history_move.py roll: a backfill is not growth,
and its years are not rolled off), removed when nothing is left.

Manifests under <root>/manifests/: <venue>-<dataset>.jsonl (every file to have, written atomically
before any download) with a .summary.json (row count, sha256, plan evidence), and
<venue>-<dataset>.done.jsonl (one row per verified file, appended with fsync as each file lands).
<venue>.complete is written when a whole pass over every dataset of the venue ended without a failure.
After every sync pass in which every enabled venue finished and no file it already held was refused,
<run_dir>/venues.pass.json {tool, root, finished_ms, held_refused} is written atomically (history_move.py
prune-nvme waits for one after the move receipt). Keys or paths that would leave the root are refused.

Pacing: Bybit API 3 requests/s over at most 2 kept-alive connections (HTTP 403 means over the limit:
every Bybit request pauses 15 minutes, a third 403 in a row stops Bybit until the next run); Bybit
files one at a time, BYBIT_FILES_PER_S; OKX listing API one call per 1.5 s, OKX REST 4/s, OKX files
one at a time with 0.5 s between them; Kraken 1 request/s on one kept-alive connection
($VENUES_KRAKEN_RPS), HTTP 429 or 403, Cloudflare's error 1015 and apiLimitExceeded are strikes (the
first pauses Kraken 10 minutes, a second in a row stops Kraken until the next run, and any writes
kraken_rps_cap = 1 into manifests/kraken-state.json). Backoff with retries on 429, 5xx, timeouts and
the venues' rate-limit codes (Bybit 10006/10018, OKX 50011/50061). Bytes are uncapped unless mbit.venues
is positive. Stdlib only.

Budget and disk: each sync pass takes no new file after SYNC_BUDGET_S (20 h); the next pass resumes
the rest. The loop starts immediately, waits one hour after complete passes and SYNC_RETRY_S after
incomplete or failed ones. The reserve guard reads statvfs of the root before each new data file:
below the config floor no data file is written (one gap row {reason: disk_reserve} in
<root>/venues-gaps.jsonl, ERROR in the log once an hour) until free space is back above the floor +
RESERVE_RESUME_MARGIN; a statvfs that fails refuses too. Nothing is ever deleted to make room
(history_move.py roll owns the rolling years).
"""

from __future__ import annotations

import argparse
import base64
import calendar
import contextlib
import datetime as dt
import fcntl
import gzip
import hashlib
import http.client
import io
import json
import logging
import math
import os
import random
import re
import stat
import sys
import threading
import time
import urllib.parse
import zipfile
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Protocol, TextIO, TypeGuard, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

CONFIG = "/data/recorder/history.json"
ROOT = Path("/history/archive")  # main() sets the config root
RUN_DIR = Path("/data/recorder/public-market-run")  # main() sets the config run_dir
CFG: dict[str, Any] | None = None  # main() sets the loaded config; the guard reads it
RUN_DIR_MODE = 0o700
SYNC_POLL_S = 3600.0
SYNC_RETRY_S = 900.0
BYBIT_RPS = float(
    os.environ.get("VENUES_BYBIT_RPS", "3")
)  # gentle: the user chose the slow pace (2026-10-16)
BYBIT_WORKERS = int(os.environ.get("VENUES_BYBIT_WORKERS", "2"))
BYBIT_FILES_PER_S = 2.0  # public.bybit.com trade files, one at a time (design 2.3)
OKX_RPS = float(os.environ.get("VENUES_OKX_RPS", "4"))
OKX_LIST_PER_S = 1 / 1.5
OKX_FILES_PER_S = 2.0  # one file at a time, 0.5 s between files
KRAKEN_RPS = float(
    os.environ.get("VENUES_KRAKEN_RPS", "1")
)  # kr-design RC-KR2, U-KR-12: 1/s, one connection
KRAKEN_RPS_CAP = (
    1  # kr-design KC17: after any refusal, every later run paces Kraken at most this fast
)
KRAKEN_WORKERS = 1
SYNC_BUDGET_S = 20 * 3600  # kr-design RC-KR2: a venue's sync pass takes no new file after this
RESERVE_RESUME_MARGIN = 10 * 10**9  # paused below the floor: writing resumes above floor + 10 GB
RESERVE_ERROR_EVERY_S = 3600.0
RESERVE_WARN_MARGIN = 40 * 10**9  # below floor + 40 GB: ERROR once a day, with the days left
RESERVE_WARN_EVERY_S = 86_400.0
RESERVE_RATE_MIN_S = (
    3600.0  # the fill rate is measured over at least an hour; before that the days left are unknown
)
RESUME_MIN_BYTES = 256 * 2**20  # files above this resume by HTTP Range (design 2.3, 2.4)
READ_CHUNK = 2**20
REFUSED_RETRY_DAYS = 30  # a per-file format refusal is asked again after this (or a new program)
ABSENT_YOUNG_DAYS = 10  # a Bybit day younger than this without a file is asked again every pass
ABSENT_RETRY_DAYS = 30  # an older one once a month

VENUES = ("bybit", "okx", "kraken")
TRADES = "trades"
PASS_FILE = "venues.pass.json"


def _program_id() -> str:
    """A short digest of this program's bytes: a refusal made by another version is asked again."""
    try:
        return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16]
    except OSError:
        return "unknown"


PROGRAM = _program_id()


# ---------------------------------------------------------------- config (schema 1)


class ConfigError(Exception):
    """The config file is missing or does not follow schema 1."""


class GuardError(Exception):
    """The history-disk guard refused: nothing is written or deleted under the root."""


SCHEMA = 1
CONFIG_KEYS = frozenset(
    {"schema", "root", "run_dir", "disk", "floor", "trades", "venues", "mbit", "rolling"}
)
DISK_KEYS = frozenset({"mount", "marker", "uuid", "min_bytes", "separate_from"})
FLOOR_KEYS = frozenset({"share", "extra_bytes"})
TRADE_VENUES = ("binance", "bybit", "okx", "kraken")
ARCHIVE_VENUES = ("bybit", "okx", "kraken")
MBIT_TOOLS = ("archive", "venues", "mirror")
ROLLING_KEYS = frozenset({"forecast_days", "growth_window_days"})
MIN_SAMPLE_DAYS = 7
MAX_DAYS = 3650
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
MONTH_RE = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])")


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
                _int(rolling["growth_window_days"], MIN_SAMPLE_DAYS, MAX_DAYS),
                f"rolling.growth_window_days must be {MIN_SAMPLE_DAYS}..{MAX_DAYS}",
            ),
        )
    )


def config_problem(cfg: object) -> str:
    """ "" when cfg follows schema 1 (the closed schema of history_move.py), else the first
    problem."""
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


def guard_verdict() -> str:
    """The guard's verdict for the loaded config ("" when the root may be written)."""
    if CFG is None:
        return "config: not loaded"
    return history_guard(CFG, need_receipt=True)


def require_guard() -> None:
    verdict = guard_verdict()
    if verdict:
        raise GuardError(f"history guard: {verdict}")


def under_root(path: Path) -> bool:
    return path == ROOT or path.is_relative_to(ROOT)


def enabled_venues() -> list[str]:
    """The venues sync and loop handle: config venues.<venue>.enabled (replaces venues.enabled)."""
    if CFG is None:
        raise ConfigError("config not loaded")
    return [v for v in VENUES if CFG["venues"][v]["enabled"] is True]


def rate_bytes() -> float:
    """The optional shared byte cap of this pass in bytes/s from config mbit.venues (0: none)."""
    mbit = CFG["mbit"]["venues"] if CFG is not None else 0
    return 0.0 if mbit == 0 else max(float(mbit), 0.1) * 1_000_000 / 8


USER_AGENT = "trader-vps-venues/1 (personal research; python stdlib)"
BYBIT_API = "https://api.bybit.com"
OKX_API = "https://www.okx.com"
KRAKEN_API = "https://futures.kraken.com"
API_HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json", "Accept-Encoding": "gzip"}
FILE_HEADERS = {"User-Agent": USER_AGENT}

MIN = 60_000
HOUR = 3_600_000
DAY = 86_400_000
UTC8 = 8 * HOUR

API_TRIES = 6
FILE_TRIES = 3
BAN_STRIKES = 2  # a third 403/418 in a row stops the venue's run
RECHECK_DAYS = (
    30  # OKX re-publishes old files (backfill): HEAD every kept file this often, compare ETags
)

BYBIT_EARLIEST = 1_585_094_400_000  # 2020-03-25 00:00 UTC, Bybit's first USDT perpetual minute
BYBIT_PROBE_FROM = 1_514_764_800_000  # 2018-01-01, the placeholder launchTime of old contracts
BYBIT_KEEP_STATUS = {"Trading", "Closed", "Settling", "Delivering"}
BYBIT_SYMBOL_RE = re.compile(r"[A-Z0-9]{1,40}USDT")  # the USDT datasets (klines, funding, OI)
BYBIT_ANY_RE = re.compile(r"[A-Z0-9]{1,40}")  # every linear perpetual of the universe (USDC: ...PERP)
BYBIT_SETTLES = ("USDT", "USDC")
BYBIT_CRYPTO_TYPES = frozenset({"", "innovation"})  # symbolType of a crypto perpetual (LIVE-DESIGN 1)
BYBIT_TRADES_URL = "https://public.bybit.com/trading"
# Header forms of the trading archive, measured 2026-11-27 (history-measure SUMMARY 1): exactly two.
BYBIT_TRADE_HEADERS = {
    "timestamp,symbol,side,size,price,tickDirection,trdMatchID,grossValue,homeNotional,"
    "foreignNotional": "B1",
    "timestamp,symbol,side,size,price,tickDirection,trdMatchID,grossValue,homeNotional,"
    "foreignNotional,RPI": "B2",
}
BYBIT_DESC_LAST = 1_638_748_800_000  # 2021-12-06: up to this day rows run newest first
BYBIT_INT_LAST = 1_671_494_400_000  # 2021-12-07..2022-12-20: integer seconds only
BYBIT_SECONDS_RE = re.compile(r"\d{10}(?:\.\d{1,4})?")  # epoch seconds, 0-4 fraction digits
BYBIT_INT_SECONDS_RE = re.compile(r"\d{10}")
BYBIT_SIDES = frozenset({"Buy", "Sell"})
BYBIT_TIME_COL, BYBIT_SIDE_COL = 0, 2

OKX_FIRST_DAY = dt.date(2021, 9, 1)  # first day of the all-swap archive (UTC+8)
OKX_RECENT_DAYS = 20  # sync re-lists this many recent days (late files fill themselves in)
OKX_PUBLISH_LAG_DAYS = 3  # a day younger than this without a funding file is not a gap yet
OKX_OI_1D_FROM = 1_704_067_200_000  # 2024-01-01 00:00 UTC, the oldest daily open interest OKX keeps
OKX_OI_1H_BACK_DAYS = 55  # first sync of an instrument: hourly open interest this far back
OKX_OI_1H_REACH_DAYS = 58  # OKX keeps 1440 hourly values (60 days); older hours cannot be fetched
OKX_INST_RE = re.compile(r"[A-Z0-9]{1,30}-USDT-SWAP")  # the USDT datasets (open interest)
OKX_INST_ANY_RE = re.compile(r"[A-Z0-9]{1,30}-USD[TC]-SWAP")  # the universe: USDT and USDC swaps
OKX_FAMILY_RE = re.compile(r"([A-Z0-9]{1,30}-USDT)-SWAP(?:#OLD#\d+)?")  # funding patch families
OKX_TRADE_FAMILY_RE = re.compile(r"([A-Z0-9]{1,30}-USD[TC])-SWAP(?:#OLD#\d+)?")
OKX_URL_RE = re.compile(
    "https://static\\.okx\\.com/cdn/okex/traderecords/(?:candlesticks|sw"
    "aprates|trades)/(?:daily|monthly)/\\d{6,8}/([A-Za-z0-9._-]+)(?:\\?v=\\d{1,6"
    "})?"
)
# module 1 monthly file names, measured on all 145 listed names (history-measure SUMMARY 2)
OKX_TRADES_RE = re.compile(r"([A-Z0-9]{1,30}-USD[TC]-SWAP)-trades-(\d{4}-\d{2})\.zip")
OKX_TRADES_FIRST = (2021, 10)  # the first UTC+8 month of the trade archive
OKX_CRYPTO_CATEGORY = "1"  # instCategory of a crypto swap (LIVE-DESIGN 1)
OKX_LAYOUTS = {6: "O1", 7: "O2"}  # trades CSV column counts, measured (SUMMARY 2)
OKX_TIME_COL, OKX_SIDE_COL = 5, 2  # created_time (epoch ms) and side
OKX_MS_RE = re.compile(r"\d{13}")
OKX_SIDES = frozenset({"buy", "sell"})  # upper case up to 2022-07, lower case after (measured)
OKX_FAMILY_BATCH = 5  # the server refuses more than 5 families a call (code 50025, measured)
OKX_FUNDING_MONTHLY_RE = re.compile(r"([A-Z0-9]{1,30}-USDT-SWAP)-fundingrates-(\d{4}-\d{2})\.zip")

KRAKEN_SYMBOL_RE = re.compile(r"PF_[A-Z0-9]{1,30}USD")
# The TradFi categories (LIVE-DESIGN 0.3, HISTORY-DESIGN 0.2): any other category is crypto for the
# trade history (decision 1 of DATA-TOOLS-DESIGN-ANSWERS-20261127).
KRAKEN_TRADFI = frozenset({"xStocks", "Equities", "Commodities", "Forex", "Pre-IPO", "Indices"})
KRAKEN_TRADES_PATH = "/api/history/v3/market/{symbol}/executions"
KRAKEN_TRADES_PAGE = 1000  # executions a page (measured: a fixed 1000 with count=1000)
KRAKEN_TEXT_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")  # uids, directions and order types
KRAKEN_DIRECTIONS = frozenset({"Buy", "Sell"})
KRAKEN_ELEMENT_KEYS = frozenset({"uid", "timestamp", "event"})
KRAKEN_EVENT_KEYS = frozenset({"execution", "takerReducedQuantity"})
KRAKEN_EXECUTION_KEYS = frozenset(
    {"uid", "makerOrder", "takerOrder", "timestamp", "quantity", "price", "markPrice"}
    | {"limitFilled", "usdValue"}
)
KRAKEN_EXECUTION_OPTIONAL = frozenset({"oldTakerOrder"})  # on 17 rows of 2022 (measured)
KRAKEN_ORDER_KEYS = frozenset(
    {"uid", "tradeable", "direction", "quantity", "timestamp", "limitPrice", "orderType"}
    | {"reduceOnly", "lastUpdateTimestamp"}
)
KRAKEN_ORDERS = (("maker", "makerOrder"), ("taker", "takerOrder"), ("old_taker", "oldTakerOrder"))
KRAKEN_ORDER_COLUMNS = (
    "uid",
    "direction",
    "order_type",
    "quantity",
    "limit_price",
    "reduce_only",
    "timestamp_ms",
    "last_update_ms",
)
KRAKEN_TRADES_HEADER = ",".join(
    [
        "timestamp_ms",
        "execution_uid",
        "price",
        "quantity",
        "mark_price",
        "usd_value",
        "limit_filled",
        "taker_reduced_quantity",
        *(f"{side}_{column}" for side, _key in KRAKEN_ORDERS for column in KRAKEN_ORDER_COLUMNS),
        "event_uid",
    ]
)
KRAKEN_TRADES_NCOL = KRAKEN_TRADES_HEADER.count(",") + 1
KRAKEN_CRYPTO = frozenset(
    {  # kr-design KC4: the closed allow-list; any other category is not crypto
        "DeFi",
        "Layer 1",
        "Layer 2",
        "Meme",
        "Community",
        "Gaming",
        "AI",
        "Web3",
        "Privacy",
        "Utility",
        "DePIN",
        "DEX",
        "Infrastructure",
    }
)
# mark, index and 1m liquidation volume from the listing on: the top 40 crypto PF_ by 24 h volume
KRAKEN_TOP = 40
KRAKEN_INDEX_EXTRA = (
    "PF_USDTUSD",
    "PF_USDCUSD",
)  # their index is the USDT/USD and USDC/USD history
KRAKEN_PAGE = 2000  # candles and analytics buckets a call
KRAKEN_OI_FROM = (
    1_678_147_200_000  # 2023-03-07 00:00 UTC: Kraken's open-interest analytics start that day
)
KRAKEN_FUNDING_FROM = (
    1_760_486_400_000  # 2025-10-15 00:00 UTC: the oldest funding row served (08:00, 2026-10-16)
)
KRAKEN_STOP_AFTER = (
    2  # a second refusal in a row (429, 403, 1015, apiLimitExceeded) stops Kraken's run
)
KRAKEN_BAN_S = 600.0  # the first refusal pauses every Kraken request this long
KRAKEN_STAGES = ("live", "delisted")  # live symbols first, delisted ones after them
KRAKEN_1015_RE = re.compile(rb"\b1015\b")  # Cloudflare's "error code: 1015" (rate limited) page
SECONDS_MAX = (
    10**11
)  # an epoch below this is in seconds (until the year 5138), at or above it in ms
ISO_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?Z")

PART_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._#-]{0,150}")
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")

BYBIT_FUNDING_PAGE = 200
BYBIT_KLINE_FIELDS = 7
HTTP_NOT_FOUND = 404
HTTP_OK = 200
HTTP_PARTIAL = 206
RETRY_STATUSES = frozenset({403, 418, 429})
HTTP_SERVER_ERROR = 500
HTTP_TOO_MANY_REQUESTS = 429
KEY_PARTS = 4
KRAKEN_FUNDING_CACHE = 2
MAX_TIMESTAMP_DIGITS = 15
MD5_BYTES = 16
MONTHS_PER_YEAR = 12
OHLC_FIELDS = 4
OKX_OI_FIELDS = 4
PARENT_CACHE_MAX = 100000
PROGRESS_EVERY_S = 120

log = logging.getLogger("venues")


class DataError(Exception):
    """An answer or a file that does not have the expected shape."""


class Refused(DataError):  # noqa: N818 -- Named after the per-file outcome "refused" it records.
    """A file whose format is not one of the measured ones: a per-file refusal (recorded in
    <venue>-trades.refused.jsonl, asked again later), never a stop of the other files."""


class ScopeError(Exception):
    """The trade scope cannot be read (a malformed floor-year.json): no trade file is planned."""


class ApiError(Exception):
    """A request that failed for good (an error code, retries exhausted)."""

    def __init__(self, message: str, code: str = "") -> None:
        super().__init__(message)
        self.code = code


class NoData(Exception):  # noqa: N818 -- Keep the deployed public exception ABI.
    """The venue says the instrument no longer exists.

    Nothing can ever be fetched for it.
    """


class Blocked(Exception):  # noqa: N818 -- Keep the deployed public exception ABI.
    """The venue refuses this IP (403/418 again and again): its run stops; the next run tries
    again.
    """


class NetError(OSError):
    """A connection or protocol failure (retried)."""


class HttpStatus(Exception):  # noqa: N818 -- Keep the deployed public exception ABI.
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status


# ---------------------------------------------------------------- time


class Clock:
    """Wall time, monotonic time and sleep in one place (the tests replace it)."""

    def now(self) -> float:
        return time.time()  # noqa: TID251 -- Standalone archive scheduling clock; no trading clock authority.

    def mono(self) -> float:
        return time.monotonic()  # noqa: TID251 -- Standalone archive scheduling clock; no trading clock authority.

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)  # noqa: TID251 -- Standalone archive scheduling clock; no trading clock authority.


CLOCK = Clock()


def now_ms() -> int:
    return int(CLOCK.now() * 1000)


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(CLOCK.now()))


def day_start(ms: int) -> int:
    return ms - ms % DAY


def month_start(ms: int) -> int:
    t = time.gmtime(ms // 1000)
    return calendar.timegm((t.tm_year, t.tm_mon, 1, 0, 0, 0)) * 1000


def next_month(ms: int) -> int:
    t = time.gmtime(ms // 1000)
    year, month = (t.tm_year, t.tm_mon + 1) if t.tm_mon < MONTHS_PER_YEAR else (t.tm_year + 1, 1)
    return calendar.timegm((year, month, 1, 0, 0, 0)) * 1000


def ceil_to(ms: int, step: int) -> int:
    return -(-ms // step) * step


def ymd(ms: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ms // 1000))


def ym(ms: int) -> str:
    return time.strftime("%Y-%m", time.gmtime(ms // 1000))


def utc8_ms(day: dt.date) -> int:
    """Epoch ms of 00:00 UTC+8 of a date (OKX's archive days and listing parameters are UTC+8)."""
    return calendar.timegm(day.timetuple()) * 1000 - UTC8


def utc8_today() -> dt.date:
    return dt.datetime.fromtimestamp(now_ms() / 1000 + UTC8 / 1000, dt.UTC).date()


def day_windows(start: int, end: int) -> Iterator[tuple[int, int, int]]:
    """(day, window start, window end) of every UTC day that [start, end) touches."""
    d = day_start(start)
    while d < end:
        yield d, max(start, d), min(end, d + DAY)
        d += DAY


# ---------------------------------------------------------------- files


def fsync_dir(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_atomic(path: Path, data: bytes) -> None:
    """A crash leaves the old or the new file, never a torn one.

    Uses .tmp, fsync, rename and folder fsync. Under the root the guard runs first.
    """
    if under_root(path):
        require_guard()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    fsync_dir(path.parent)


def file_size(path: Path | None) -> int:
    try:
        return path.stat().st_size if path is not None else -1
    except OSError:
        return -1


def load_json(path: Path) -> object:
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None


def dump_json(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, indent=1).encode()


def canonical(obj: object) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def append_line(path: Path, row: dict[str, Any]) -> None:
    """One JSON line under the root, after the guard, fsync'd before returning."""
    require_guard()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as f:
        f.write(canonical(row))
        f.flush()
        os.fsync(f.fileno())


def unlink_guarded(path: Path) -> bool:
    """Delete a file under the root, the guard read right before; True when one was deleted."""
    require_guard()
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True


def discard(path: Path) -> None:
    """Remove a temporary file of this program when the guard passes (else it stays)."""
    if guard_verdict() == "":
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)


def write_pid(lock_file: TextIO) -> None:
    """After the flock on lock_file is taken: the file holds this process's pid alone ("<pid>\\n"),
    so a stop
    step can read who holds it (kr-design RC-KR2, LA-KR6). The file is opened for append, so
    opening it never
    truncates a lock another process holds; only the holder truncates it, here. A failed write
    is logged and
    never stops the work (the flock, not the pid line, is what keeps one instance).
    """
    try:
        lock_file.flush()
        os.ftruncate(lock_file.fileno(), 0)
        lock_file.write(f"{os.getpid()}\n")
        lock_file.flush()
    except OSError as exc:
        log.warning("pid not written into %s: %s", getattr(lock_file, "name", "the lock file"), exc)


class StatVFS(Protocol):
    @property
    def f_frsize(self) -> int: ...

    @property
    def f_blocks(self) -> int: ...

    @property
    def f_bavail(self) -> int: ...


class ReserveGuard:
    """The free-space floor of the history root (design 1.3, 2.6, HISTORY-ROLLING-YEARS item 1):
    ok() is asked before each new data file. Free space is what an unprivileged writer may use
    (f_bavail x f_frsize) of the filesystem holding ROOT (f_blocks x f_frsize); the floor is the
    config's int(share * total) + extra_bytes (50 GB on the history disk). Below it ok() is False: no
    data file is written, one gap row {reason: disk_reserve} goes to <ROOT>/venues-gaps.jsonl (under
    the guard) and an ERROR to the log, again once an hour while it lasts; above the floor +
    RESERVE_RESUME_MARGIN it resumes by itself. Not paused but below the floor + RESERVE_WARN_MARGIN it
    logs ERROR once a day with the days left at the fill rate measured since its first reading
    (unknown before an hour has passed). A statvfs that fails, or a missing config, refuses too
    (design 3.1 item 3: ReserveGuard no longer lets writing go on). It never deletes anything: room
    is made only by history_move.py roll.
    """

    def __init__(self, statvfs: Callable[[Path], StatVFS] | None = None) -> None:
        self.statvfs = statvfs  # None: os.statvfs
        self.paused = False
        self.since = 0
        self.last_note: float | None = None
        self.failed_note: float | None = None
        self.warned: float | None = None
        self.first: tuple[float, int] | None = (
            None  # (mono, free) of the first reading: the fill rate's base
        )
        self.lock = threading.Lock()

    def reading(self) -> tuple[int, int, int] | None:
        """(total, free, floor) bytes, or None (logged at most once an hour) when unknown."""
        try:
            st = (self.statvfs or os.statvfs)(ROOT)
            total, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
            if CFG is None:
                raise TypeError("config not loaded")  # noqa: TRY301 -- One refusal path for every unknown floor.
            return total, free, floor_bytes(CFG, total)
        except (OSError, AttributeError, TypeError, KeyError, ValueError) as exc:
            with self.lock:
                note = (
                    self.failed_note is None
                    or CLOCK.mono() - self.failed_note >= RESERVE_ERROR_EVERY_S
                )
                if note:
                    self.failed_note = CLOCK.mono()
            if note:
                log.error(  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
                    "reserve guard: free space of %s unknown (%s); no data file is written", ROOT, exc
                )
            return None

    def ok(self) -> bool:  # noqa: C901 -- Keep the original atomic reserve decision in one lock.
        found = self.reading()
        if found is None:
            return False
        total, free, pause_below = found
        resume_above = pause_below + RESERVE_RESUME_MARGIN
        started = noted = resumed = False
        days = None
        with self.lock:
            now = CLOCK.mono()
            if self.first is None:
                self.first = (now, free)
            fine = not self.paused and free >= pause_below
            if fine:
                if free < pause_below + RESERVE_WARN_MARGIN and (
                    self.warned is None or now - self.warned >= RESERVE_WARN_EVERY_S
                ):
                    self.warned = now
                    first_at, first_free = self.first
                    rate = (
                        (first_free - free) / (now - first_at)
                        if now - first_at >= RESERVE_RATE_MIN_S
                        else 0.0
                    )
                    days = (
                        f"{(free - pause_below) / rate / 86_400:.1f}"
                        if rate > 0
                        else "an unknown number of"
                    )
            elif not self.paused:
                self.paused, self.since, self.last_note = True, now_ms(), now
                started = True
            elif free > resume_above:
                self.paused, resumed = False, True
            elif now - cast("float", self.last_note) >= RESERVE_ERROR_EVERY_S:
                self.last_note, noted = now, True
            since = self.since
        if days is not None:
            log.error(
                "disk reserve: %.1f GB free, within %.0f GB of the %.1f GB floor; about %s days "
                "left at the measured fill rate",
                free / 1e9,
                RESERVE_WARN_MARGIN / 1e9,
                pause_below / 1e9,
                days,
            )
        if fine:
            return True
        gb = f"{free / 1e9:.1f} GB free of {total / 1e9:.1f} GB"
        if resumed:
            log.info(
                "reserve guard: %s, above the floor + %.0f GB again; data files are written "
                "again (paused since %s)",
                gb,
                RESERVE_RESUME_MARGIN / 1e9,
                ymd(since),
            )
            return True
        if started or noted:
            log.error(
                "reserve guard (disk_reserve): %s is below the floor (%.1f GB); no data file is "
                "written until it is above %.1f GB",
                gb,
                pause_below / 1e9,
                resume_above / 1e9,
            )
        if started:
            self.gap_row(since, free, total, pause_below, resume_above)
        return False

    def gap_row(self, since: int, free: int, total: int, pause_below: int, resume: int) -> None:
        row = {
            "reason": "disk_reserve",
            "from": since,
            "to": None,
            "free_bytes": free,
            "fs_bytes": total,
            "pause_below": int(pause_below),
            "resume_above": int(resume),
            "at": utc_now(),
        }
        try:
            append_line(ROOT / "venues-gaps.jsonl", row)
        except (OSError, GuardError) as exc:
            log.error("reserve guard: gap row not written: %s", exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.


RESERVE = ReserveGuard()


_PARENTS_OK: dict[Path, bool] = {}


def safe_path(key: object, quiet: bool = False) -> Path | None:  # noqa: FBT001, FBT002 -- Preserve the deployed positional flag ABI.
    """The local path of a key <venue>/<dataset>/<SYMBOL>/<file>; None (with a warning) for a key
    of
    another shape or one whose path would resolve outside ROOT.
    """
    parts = key.split("/") if isinstance(key, str) else []
    if (
        len(parts) != KEY_PARTS
        or parts[0] not in VENUES
        or not all(PART_RE.fullmatch(p) and ".." not in p for p in parts)
    ):
        if not quiet:
            log.warning(
                "refused key %r: not <venue>/<dataset>/<SYMBOL>/<file> with plain names", key
            )
        return None
    dest = ROOT.joinpath(*parts)
    ok = _PARENTS_OK.get(dest.parent)
    if ok is None:
        ok = dest.parent.resolve().is_relative_to(ROOT.resolve())
        if ok and len(_PARENTS_OK) < PARENT_CACHE_MAX and dest.parent.is_dir():
            _PARENTS_OK[dest.parent] = ok
    if not ok or dest.is_symlink():
        if not quiet:
            log.warning("refused key %r: its path would leave %s", key, ROOT)
        return None
    return dest


def mfile(venue: str, name: str, suffix: str) -> Path:
    """manifests/<venue>-<name><suffix>."""
    return ROOT / "manifests" / f"{venue}-{name}{suffix}"


def complete_mark(venue: str) -> Path:
    return ROOT / "manifests" / f"{venue}.complete"


def rows_bytes(rows: list[dict[str, Any]]) -> bytes:
    return "".join(
        json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in rows
    ).encode()


def write_manifest(
    venue: str, dataset: str, rows: list[dict[str, Any]], extra: dict[str, Any] | None = None
) -> None:
    """The manifest (every file the dataset should have) and its summary, each written atomically.
    A
    crash between the two leaves a summary that does not match: the manifest is then built
    again.
    """
    data = rows_bytes(rows)
    write_atomic(mfile(venue, dataset, ".jsonl"), data)
    summary = {
        "venue": venue,
        "dataset": dataset,
        "rows": len(rows),
        "sha256": hashlib.sha256(data).hexdigest(),
        "built_at": utc_now(),
    }
    summary |= extra or {}
    write_atomic(mfile(venue, dataset, ".summary.json"), dump_json(summary))


def read_manifest(venue: str, dataset: str) -> list[dict[str, Any]] | None:
    """The manifest's rows, or None (logged) when it is missing or does not match its summary."""
    path = mfile(venue, dataset, ".jsonl")
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    summary = load_json(mfile(venue, dataset, ".summary.json"))
    try:
        rows = [json.loads(line) for line in data.splitlines()]
    except ValueError:
        rows = None
    if (
        not isinstance(summary, dict)
        or rows is None
        or summary.get("rows") != len(rows)
        or summary.get("sha256") != hashlib.sha256(data).hexdigest()
        or not all(isinstance(r, dict) and "key" in r for r in rows)
    ):
        log.warning("%s does not match its summary; building it again", path.name)
        return None
    return rows


class Ledger:
    """manifests/<venue>-<dataset>.done.jsonl: one row per verified file, appended with fsync as
    each file lands (the last row of a key wins). A torn last line (a crash while appending) is cut
    off on load; compact() keeps only the rows whose file still exists. Every write runs the guard
    first, so compact never drops rows (or writes) while the history disk is absent.
    """

    def __init__(self, venue: str, dataset: str) -> None:
        self.path = mfile(venue, dataset, ".done.jsonl")
        self.rows: dict[str, dict[str, Any]] = {}
        self.lock = threading.Lock()
        self.fh: BinaryIO | None = None
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            data = b""
        if data and not data.endswith(b"\n"):
            data = data[: data.rfind(b"\n") + 1]
            write_atomic(self.path, data)
            log.warning("%s: torn last line cut off", self.path.name)
        for line in data.splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                log.warning("%s: unreadable row skipped", self.path.name)
                continue
            if isinstance(rec, dict) and isinstance(rec.get("key"), str):
                # one shared copy of each field name: a trade ledger holds hundreds of thousands
                self.rows[rec["key"]] = {sys.intern(name): value for name, value in rec.items()}

    def get(self, key: object) -> dict[str, Any] | None:
        return self.rows.get(cast("str", key))

    def add(self, rec: dict[str, Any]) -> None:
        line = (json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n").encode()
        with self.lock:
            require_guard()
            if self.fh is None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.fh = self.path.open("ab")  # Kept open for the pass.
            self.fh.write(line)
            self.fh.flush()
            os.fsync(self.fh.fileno())
            self.rows[rec["key"]] = rec

    def compact(self) -> None:
        with self.lock:
            self._close()
            require_guard()
            keep = {k: r for k, r in self.rows.items() if file_size(safe_path(k, quiet=True)) >= 0}
            if keep.keys() != self.rows.keys() or self.path.exists():
                write_atomic(self.path, rows_bytes(list(keep.values())))
            self.rows = keep

    def _close(self) -> None:
        if self.fh is not None:
            self.fh.close()
            self.fh = None

    def close(self) -> None:
        with self.lock:
            self._close()


class KeyLog:
    """manifests/<venue>-<dataset>.<kind>.jsonl: one JSON row per event for a key (the last row of a
    key wins), appended with fsync under the guard: the per-file refusals (kind "refused": key,
    reason, first, last, count, program) and the Bybit days without a file (kind "absent": key, day,
    at). A torn last line is skipped. drop_done() rewrites it without the keys the ledger now holds.
    """

    def __init__(self, venue: str, dataset: str, kind: str) -> None:
        self.path = mfile(venue, dataset, f".{kind}.jsonl")
        self.rows: dict[str, dict[str, Any]] = {}
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            data = b""
        for line in data[: data.rfind(b"\n") + 1].splitlines():
            with contextlib.suppress(ValueError):
                row = json.loads(line)
                if isinstance(row, dict) and isinstance(row.get("key"), str):
                    self.rows[row["key"]] = row

    def get(self, key: str) -> dict[str, Any] | None:
        return self.rows.get(key)

    def put(self, row: dict[str, Any]) -> None:
        append_line(self.path, row)
        self.rows[row["key"]] = row

    def drop_done(self, ledger: Ledger) -> None:
        keep = {key: row for key, row in self.rows.items() if ledger.get(key) is None}
        if keep.keys() != self.rows.keys():
            write_atomic(self.path, rows_bytes(list(keep.values())))
            self.rows = keep


def refusal_due(row: dict[str, Any] | None, now: int) -> bool:
    """A refused file is asked again after REFUSED_RETRY_DAYS, or at once by another program."""
    if row is None:
        return True
    last = row.get("last")
    return (
        row.get("program") != PROGRAM
        or not isinstance(last, int)
        or now - last >= REFUSED_RETRY_DAYS * DAY
    )


def refuse(refusals: KeyLog, key: str, reason: str) -> None:
    """Record a per-file refusal (reason, first and last seen, count, this program)."""
    now = now_ms()
    old = refusals.get(key) or {}
    first = old.get("first") if isinstance(old.get("first"), int) else now
    count = old.get("count") if isinstance(old.get("count"), int) else 0
    refusals.put(
        {
            "key": key,
            "reason": reason[:300],
            "first": first,
            "last": now,
            "count": count + 1,
            "program": PROGRAM,
        }
    )


class Partials:
    """manifests/<venue>-<dataset>.partial.json: {key: {etag, length, md5, checksum}} of the downloads
    above RESUME_MIN_BYTES whose <file>.part is kept for an HTTP Range resume (design 2.3, 2.4). An
    entry is written when such a download starts and removed when it lands or is discarded.
    """

    def __init__(self, venue: str, dataset: str) -> None:
        self.path = mfile(venue, dataset, ".partial.json")
        state = load_json(self.path)
        self.state: dict[str, Any] = state if isinstance(state, dict) else {}

    def get(self, key: str) -> dict[str, Any] | None:
        entry = self.state.get(key)
        if (
            isinstance(entry, dict)
            and isinstance(entry.get("etag"), str)
            and entry["etag"]
            and type(entry.get("length")) is int
            and entry["length"] > 0
            and isinstance(entry.get("md5"), str)
            and isinstance(entry.get("checksum"), str)
        ):
            return entry
        return None

    def put(self, key: str, entry: dict[str, Any]) -> None:
        self.state[key] = entry
        write_atomic(self.path, dump_json(self.state))

    def drop(self, key: str) -> None:
        if key in self.state:
            del self.state[key]
            write_atomic(self.path, dump_json(self.state))


# ---------------------------------------------------------------- network


_LOCAL = threading.local()


def transport(  # noqa: C901, PLR0912 -- Keep the original atomic archive/recovery boundary.
    method: str,
    url: str,
    headers: dict[str, Any],
    timeout: float,
    sink: Callable[[bytes], None] | None = None,
    on_head: Callable[[int, dict[str, Any]], None] | None = None,
) -> tuple[int, dict[str, Any], bytes]:
    """One HTTPS request on this thread's kept-alive connection to the host: (status, lower-case
    headers, body). With sink, a 200 or 206 body is handed to sink(chunk) piece by piece instead
    (body b""); on_head(status, headers) runs before the body is read (it may raise to refuse it).
    A kept connection that the server closed meanwhile is opened again once; any other exception
    closes the connection, so a half-read answer is never reused.
    """
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError(f"not an https url: {url!r}")
    conns = getattr(_LOCAL, "conns", None)
    if conns is None:
        conns = _LOCAL.conns = {}
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    for fresh in (False, True):
        conn = conns.get(parts.netloc)
        reused = conn is not None and not fresh
        if conn is None or fresh:
            if conn is not None:
                conn.close()
            conn = conns[parts.netloc] = http.client.HTTPSConnection(parts.netloc, timeout=timeout)
        if conn.sock is not None:
            conn.sock.settimeout(timeout)
        try:
            conn.request(method, target, headers=headers)
            resp = conn.getresponse()
            got = {k.lower(): v for k, v in resp.getheaders()}
            body = b""
            if on_head is not None:
                on_head(resp.status, got)
            if method == "HEAD":
                resp.read()
            elif sink is not None and resp.status in (HTTP_OK, HTTP_PARTIAL):
                while chunk := resp.read(256 * 1024):
                    sink(chunk)
            else:
                body = resp.read()
            if resp.will_close:
                conn.close()
                conns.pop(parts.netloc, None)
            return resp.status, got, body  # noqa: TRY300 -- Preserve the original retry/exception scope.
        except (OSError, http.client.HTTPException) as exc:
            conn.close()
            conns.pop(parts.netloc, None)
            if reused and isinstance(
                exc, (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError)
            ):
                continue
            raise NetError(f"{type(exc).__name__}: {exc}") from None
        except BaseException:
            conn.close()
            conns.pop(parts.netloc, None)
            raise
    raise NetError(f"connection lost twice: {url}")


class Bucket:
    """An optional shared byte cap; zero permits every chunk without byte-pacing sleeps.
    Positive limits retain the original debt-based pacing for any chunk size.
    """

    def __init__(self, rate: float) -> None:
        self.rate = 0.0 if rate == 0 else max(rate, 1.0)
        self.tokens = self.rate
        self.t: float | None = None
        self.lock = threading.Lock()

    def take(self, n: int) -> None:
        if self.rate == 0:
            return
        with self.lock:
            now = CLOCK.mono()
            if self.t is not None:
                self.tokens = min(self.rate, self.tokens + (now - self.t) * self.rate)
            self.t = now
            self.tokens -= n
            wait = -self.tokens / self.rate if self.tokens < 0 else 0.0
        if wait > 0:
            CLOCK.sleep(wait)


class Pacer:
    """Requests to one host family spaced at least 1/per_second apart, across threads. ban() pauses
    them
    all; a ban while one is in force counts once; the stop_after-th ban in a row (default: more
    than
    BAN_STRIKES) blocks the venue.
    """

    def __init__(self, name: str, per_second: float, stop_after: int = BAN_STRIKES + 1) -> None:
        self.name = name
        self.gap = 1.0 / per_second
        self.next = 0.0
        self.pause_until = 0.0
        self.strikes = 0
        self.stop_after = stop_after
        self.blocked = False
        self.lock = threading.Lock()

    def wait(self) -> None:
        with self.lock:
            if self.blocked:
                raise Blocked(f"{self.name}: refused {self.strikes} times in a row")
            now = CLOCK.mono()
            at = max(now, self.next, self.pause_until)
            self.next = at + self.gap
        if at > now:
            CLOCK.sleep(at - now)

    def ban(self, seconds: float) -> None:
        with self.lock:
            now = CLOCK.mono()
            if now < self.pause_until:
                return
            self.strikes += 1
            if self.strikes >= self.stop_after:
                self.blocked = True
                return
            self.pause_until = now + seconds

    def good(self) -> None:
        self.strikes = 0


@dataclass
class Api:
    venue: str
    base: str
    pacer: Pacer
    code_field: str
    msg_field: str
    rate_codes: frozenset[str]
    ban_s: float
    backoff_s: float


def kraken_state() -> dict[str, Any]:
    """The Kraken archive's own state, manifests/kraken-state.json ({} when missing or unreadable):
    liq1m_from
    (the day of the first plan) and, after a refusal, kraken_rps_cap.
    """
    state = load_json(mfile("kraken", "state", ".json"))
    return state if isinstance(state, dict) else {}


def kraken_rate() -> float:
    """Kraken's pace for this run: $VENUES_KRAKEN_RPS, at most the kraken_rps_cap a refusal left in
    the state.
    """
    cap = kraken_state().get("kraken_rps_cap")
    if isinstance(cap, (int, float)) and not isinstance(cap, bool) and cap > 0 and cap < KRAKEN_RPS:
        log.info(
            (
                "kraken: %g requests/s capped at %g (kraken_rps_cap in kraken-stat"
                "e.json, left by a refusal)"
            ),
            KRAKEN_RPS,
            cap,
        )
        return float(cap)
    return KRAKEN_RPS


class Ctx:
    """What one run shares: the byte cap, the pacers, the request counters and each venue's sync
    deadline.
    """

    def __init__(self) -> None:
        self.bucket = Bucket(rate_bytes())
        self.bybit = Api(
            "bybit",
            BYBIT_API,
            Pacer("bybit", BYBIT_RPS),
            "retCode",
            "retMsg",
            frozenset({"10006", "10018"}),
            900.0,
            2.0,
        )
        self.okx_list = Api(
            "okx",
            OKX_API,
            Pacer("okx-listing", OKX_LIST_PER_S),
            "code",
            "msg",
            frozenset({"50011", "50061"}),
            300.0,
            10.0,
        )
        self.okx_rest = Api(
            "okx",
            OKX_API,
            Pacer("okx-rest", OKX_RPS),
            "code",
            "msg",
            frozenset({"50011", "50061"}),
            300.0,
            10.0,
        )
        self.okx_files = Pacer("okx-files", OKX_FILES_PER_S)
        self.bybit_files = Pacer("bybit-files", BYBIT_FILES_PER_S)
        self.kraken = Api(
            "kraken",
            KRAKEN_API,
            Pacer("kraken", kraken_rate(), KRAKEN_STOP_AFTER),
            "result",
            "error",
            frozenset({"apiLimitExceeded"}),
            KRAKEN_BAN_S,
            2.0,
        )
        self.kraken_funding: dict[
            str, dict[int, str] | NoData
        ] = {}  # symbol -> its funding rows (or NoData), the last two asked
        self.kraken_capped = False  # kraken_rps_cap written (or found) in this run
        self.deadlines: dict[
            str, float
        ] = {}  # venue -> CLOCK.mono() after which its sync takes no new file
        self.budget_noted: set[str] = set()
        self.lock = threading.Lock()
        self.requests: dict[str, int] = {}
        self.bytes: dict[str, int] = {}
        self.held_refused: dict[str, int] = {}  # venue -> files it held whose check failed this pass
        self.finished: set[str] = set()  # venues whose pass ran to its end (not blocked, no error)

    def count(self, venue: str, nbytes: int = 0, request: bool = True) -> None:  # noqa: FBT001, FBT002 -- Preserve the deployed positional flag ABI.
        with self.lock:
            self.requests[venue] = self.requests.get(venue, 0) + int(request)
            self.bytes[venue] = self.bytes.get(venue, 0) + nbytes

    def outcome(self, venue: str, held: bool, result: str) -> str:  # noqa: FBT001 -- Small internal outcome helper.
        """Count a file the venue already held (a ledger row) that ends this pass refused or failed:
        such a pass is not clean (venues.pass.json is not written)."""
        if held and result in HELD_REFUSALS:
            with self.lock:
                self.held_refused[venue] = self.held_refused.get(venue, 0) + 1
        return result


HELD_REFUSALS = frozenset({"failed", "refused"})


def over_budget(ctx: Ctx, venue: str) -> bool:
    """True when the venue's sync pass has used up SYNC_BUDGET_S: it takes no new file (logged once
    a run).
    """
    deadline = ctx.deadlines.get(venue)
    if deadline is None or CLOCK.mono() < deadline:
        return False
    with ctx.lock:
        first = venue not in ctx.budget_noted
        ctx.budget_noted.add(venue)
    if first:
        log.warning(
            (
                "%s sync: SYNC_BUDGET_S (%.0f h) used up; no new file is taken, th"
                "e next sync takes the rest"
            ),
            venue,
            SYNC_BUDGET_S / 3600,
        )
    return True


def backoff(attempt: int, base: float) -> None:
    CLOCK.sleep(min(600.0, base * 2**attempt) * random.uniform(1.0, 1.25))  # noqa: S311 -- Nonsecurity retry jitter; no secret or identifier.


def api_get(ctx: Ctx, api: Api, path: str, params: dict[str, Any]) -> dict[str, Any]:
    """GET a public JSON endpoint: paced, retried with backoff on timeouts, 429, 5xx and rate-limit
    codes;
    403/418 pause every request of the venue (Blocked after BAN_STRIKES). Raises ApiError when
    the venue
    answers with an error code (not retried) or every try failed.
    """
    url = f"{api.base}{path}?{urllib.parse.urlencode(params)}"
    problem = ""
    for attempt in range(API_TRIES):
        api.pacer.wait()
        try:
            status, headers, body = transport("GET", url, API_HEADERS, 30.0)
        except NetError as exc:
            ctx.count(api.venue)
            problem = str(exc)
            backoff(attempt, 2.0)
            continue
        ctx.count(api.venue, len(body))
        ctx.bucket.take(len(body))
        if status in (403, 418):
            problem = f"HTTP {status}"
            log.warning(
                "%s: HTTP %d (over the limit or this IP refused); %s requests pause %.0f min",
                api.venue,
                status,
                api.pacer.name,
                api.ban_s / 60,
            )
            api.pacer.ban(api.ban_s)
            continue
        if status == HTTP_TOO_MANY_REQUESTS or status >= HTTP_SERVER_ERROR:
            problem = f"HTTP {status}"
            backoff(attempt, api.backoff_s)
            continue
        if status != HTTP_OK:
            raise ApiError(f"HTTP {status} for {url}", str(status))
        try:
            if headers.get("content-encoding", "").lower() == "gzip":
                body = gzip.decompress(body)
            data = json.loads(body)
        except (OSError, EOFError, ValueError, zlib.error) as exc:
            problem = f"unreadable answer ({exc})"
            backoff(attempt, 2.0)
            continue
        if not isinstance(data, dict):
            problem = "answer is not an object"
            backoff(attempt, 2.0)
            continue
        code = str(data.get(api.code_field))
        if code in api.rate_codes:
            problem = f"code {code}"
            backoff(attempt, api.backoff_s)
            continue
        if code != "0":
            raise ApiError(f"{api.venue} code {code} ({data.get(api.msg_field)}) for {url}", code)
        api.pacer.good()
        return data
    raise ApiError(f"gave up after {API_TRIES} tries ({problem}): {url}", "retries")


def num(value: object) -> str:
    text = str(value)
    if not NUM_RE.fullmatch(text):
        raise DataError(f"not a number: {text[:40]!r}")
    return text


def stamp_of(value: object) -> int:
    text = str(value)
    if not text.isascii() or not text.isdigit() or len(text) > MAX_TIMESTAMP_DIGITS:
        raise DataError(f"not a timestamp: {text[:40]!r}")
    return int(text)


def lines_of(found: dict[int, str]) -> list[str]:
    return [found[ts] for ts in sorted(found)]


# ---------------------------------------------------------------- REST datasets (windowed files)


@dataclass(frozen=True)
class RestDs:
    venue: str
    name: str  # dataset folder
    tag: str  # file name part
    header: str
    daily_units: bool  # the current month as daily files (else only complete months)
    fetch: Callable[[Ctx, str, int, int], list[str]]  # ascending CSV lines inside [start,end)
    api: str  # Ctx attribute of the API it uses
    reach_days: int = 0  # the venue keeps only this many days (0: everything)


def unit_key(ds: RestDs, symbol: str, ms: int, monthly: bool) -> str:  # noqa: FBT001 -- Preserve the deployed positional flag ABI.
    return (
        f"{ds.venue}/{ds.name}/{symbol}/{symbol}-{ds.tag}-{ym(ms) if monthly else ymd(ms)}.csv.gz"
    )


def plan_units(ds: RestDs, symbol: str, first: int, end: int, today: int) -> list[dict[str, Any]]:
    """The files of one symbol: a file per complete month of [first, end), and (when the dataset
    keeps
    them) a file per day of the current month. end is at most today 00:00 UTC (complete days
    only).
    """
    units = []
    end = min(end, today)
    current = month_start(today)
    m = month_start(first)
    while m < end:
        m_end = next_month(m)
        s, e = max(first, m), min(end, m_end)
        if s < e:
            if m_end <= current:
                units.append(
                    {
                        "key": unit_key(ds, symbol, m, monthly=True),
                        "symbol": symbol,
                        "start": s,
                        "end": e,
                        "kind": "m",
                    }
                )
            elif ds.daily_units:
                units += [
                    {
                        "key": unit_key(ds, symbol, d, monthly=False),
                        "symbol": symbol,
                        "start": ws,
                        "end": we,
                        "kind": "d",
                    }
                    for d, ws, we in day_windows(s, e)
                ]
        m = m_end
    return units


def read_unit(path: Path, header: str, start: int, end: int) -> list[str]:
    """Every data line of a unit file, checked: the gzip stream, the header, the column count and
    the
    timestamps (strictly increasing, inside [start, end)); this covers the parse check of the
    first and
    the last line.
    """
    ncol = header.count(",") + 1
    try:
        with gzip.open(path, "rb") as f:
            text = f.read().decode("ascii")
    except (OSError, EOFError, UnicodeDecodeError, zlib.error) as exc:
        raise DataError(f"{path.name}: {type(exc).__name__}: {exc}") from None
    if not text.endswith("\n"):
        raise DataError(f"{path.name}: torn last line")
    lines = text[:-1].split("\n")
    if lines[0] != header:
        raise DataError(f"{path.name}: header {lines[0][:80]!r}")
    prev = start - 1
    for line in lines[1:]:
        cells = line.split(",")
        if len(cells) != ncol or not cells[0].isdigit():
            raise DataError(f"{path.name}: bad line {line[:80]!r}")
        ts = int(cells[0])
        if ts <= prev or ts >= end:
            raise DataError(f"{path.name}: timestamp {ts} out of order or outside [{start}, {end})")
        prev = ts
    return lines[1:]


def write_unit(
    ds: RestDs, ledger: Ledger, row: dict[str, Any], dest: Path, lines: list[str], note: str = ""
) -> None:
    """Write a unit file atomically.

    Read it back through the parse check, then record it.
    """
    data = gzip.compress(
        (ds.header + "\n" + "".join(line + "\n" for line in lines)).encode("ascii"), 6, mtime=0
    )
    write_atomic(dest, data)
    back = read_unit(dest, ds.header, row["start"], row["end"])
    if len(back) != len(lines):
        raise DataError(f"{dest.name}: read back {len(back)} rows, wrote {len(lines)}")
    record_unit(ledger, row, data, lines, note)


def record_unit(
    ledger: Ledger, row: dict[str, Any], data: bytes, lines: list[str], note: str = ""
) -> None:
    rec = {
        "key": row["key"],
        "start": row["start"],
        "end": row["end"],
        "rows": len(lines),
        "bytes": len(data),
        "first": int(lines[0].split(",", 1)[0]) if lines else None,
        "last": int(lines[-1].split(",", 1)[0]) if lines else None,
        "sha256": hashlib.sha256(data).hexdigest(),
        "at": utc_now(),
    }
    if note:
        rec["note"] = note
    ledger.add(rec)


def drop_dailies(ds: RestDs, row: dict[str, Any]) -> int:
    """After a month's file landed: delete that month's daily files of the symbol."""
    dest = safe_path(row["key"], quiet=True)
    if dest is None or not ds.daily_units or not dest.parent.is_dir():
        return 0
    stem = dest.name.removesuffix(".csv.gz")
    gone = 0
    for path in dest.parent.glob(f"{stem}-[0-3][0-9].csv.gz"):
        unlink_guarded(path)
        gone += 1
    return gone


def month_lines(ctx: Ctx, ds: RestDs, ledger: Ledger, row: dict[str, Any]) -> tuple[list[str], int]:
    """The lines of a month: from the verified daily files of that month where they exist, from
    REST for
    the other days; the whole month from REST in one walk when no daily file exists. Returns the
    lines and
    the number of daily files used.
    """
    days = list(day_windows(row["start"], row["end"])) if ds.daily_units else []
    held: dict[int, list[str]] = {}
    for d, s, e in days:
        key = unit_key(ds, row["symbol"], d, monthly=False)
        rec, path = ledger.get(key), safe_path(key, quiet=True)
        if (
            rec
            and rec.get("start") == s
            and rec.get("end") == e
            and file_size(path) == rec.get("bytes")
        ):
            with contextlib.suppress(DataError):
                held[d] = read_unit(cast("Path", path), ds.header, s, e)
    if not held:
        return ds.fetch(ctx, row["symbol"], row["start"], row["end"]), 0
    lines: list[str] = []
    for d, s, e in days:
        lines += held[d] if d in held else ds.fetch(ctx, row["symbol"], s, e)
    return lines, len(held)


def rest_unit(ctx: Ctx, ds: RestDs, ledger: Ledger, row: dict[str, Any]) -> str:  # noqa: C901, PLR0911, PLR0912 -- Keep the original atomic archive/recovery boundary. Keep original per-outcome early returns before external effects.
    """One unit file: "skip" (recorded, same window, same size), "adopted" (on disk but not
    recorded,
    e.g. after a crash, and it passes the parse check), "ok", "sealed" (a month built from its
    daily
    files), "nodata" (the venue says the instrument does not exist), "unreachable" (older than
    the venue
    keeps), "blocked", "budget" (the sync's SYNC_BUDGET_S is used up), "disk_reserve" (the
    reserve guard),
    "invalid" or "failed".
    """
    key, start, end = row.get("key"), row.get("start"), row.get("end")
    dest = safe_path(key)
    if dest is None or not isinstance(start, int) or not isinstance(end, int) or start >= end:
        return "invalid"
    rec = ledger.get(key)
    if (
        rec
        and rec.get("start") == start
        and rec.get("end") == end
        and file_size(dest) == rec.get("bytes")
    ):
        return "skip"
    api: Api = getattr(ctx, ds.api)
    if api.pacer.blocked:
        return "blocked"
    if rec is None and file_size(dest) >= 0:  # landed but never recorded (a crash between the two)
        try:
            lines = read_unit(dest, ds.header, start, end)
            data = dest.read_bytes()
        except (DataError, OSError) as exc:
            log.info("%s: not adopted (%s); fetching it again", key, exc)
        else:
            record_unit(ledger, row, data, lines, "adopted")
            if row.get("kind") == "m":
                drop_dailies(ds, row)
            return "adopted"
    if ds.reach_days and start < now_ms() - ds.reach_days * DAY:
        return "unreachable"
    if over_budget(ctx, ds.venue):
        return "budget"
    if not RESERVE.ok():
        return "disk_reserve"
    require_guard()  # before each new file: no request is made for a file that cannot be written
    try:
        if row.get("kind") == "m":
            lines, used = month_lines(ctx, ds, ledger, row)
        else:
            lines, used = ds.fetch(ctx, row["symbol"], start, end), 0
        write_unit(ds, ledger, row, dest, lines)
    except Blocked:
        return "blocked"
    except NoData as exc:
        write_unit(ds, ledger, row, dest, [], note=f"nodata: {exc}")
        return "nodata"
    except (ApiError, DataError, OSError) as exc:
        log.warning("%s: %s: %s", key, type(exc).__name__, exc)
        return "failed"
    if row.get("kind") == "m":
        gone = drop_dailies(ds, row)
        if used:
            log.info("%s: sealed from %d daily files (%d deleted)", key, used, gone)
            return "sealed"
    return "ok"


GOOD = {"skip", "ok", "adopted", "sealed", "nodata", "unreachable"}
DAILY_UNIT_RE = re.compile(r"(.+-\d{4}-\d{2})-\d{2}\.csv\.gz")


def drop_sealed_dailies(ledger: Ledger) -> int:
    """Daily files whose month's file is recorded (left by a crash between the two): deleted;
    compact()
    then drops their rows.
    """
    gone = 0
    for key in list(ledger.rows):
        found = DAILY_UNIT_RE.fullmatch(key)
        if found and f"{found.group(1)}.csv.gz" in ledger.rows:
            path = safe_path(key, quiet=True)
            if path is not None and file_size(path) >= 0:
                unlink_guarded(path)
                gone += 1
    if gone:
        log.info("%s: %d daily files of sealed months deleted", ledger.path.name, gone)
    return gone


def tally(counts: dict[str, Any], result: str) -> None:
    counts[result] = counts.get(result, 0) + 1


def run_rest(ctx: Ctx, ds: RestDs, rows: list[dict[str, Any]], workers: int) -> dict[str, int]:
    ledger = Ledger(ds.venue, ds.name)
    counts: dict[str, int] = {}
    began = last_note = CLOCK.mono()
    try:
        with ThreadPoolExecutor(max(1, workers)) as pool:
            results = pool.map(
                lambda r: ctx.outcome(
                    ds.venue, ledger.get(r.get("key")) is not None, rest_unit(ctx, ds, ledger, r)
                ),
                rows,
            )
            for i, result in enumerate(results, 1):
                tally(counts, result)
                if i == len(rows) or CLOCK.mono() - last_note > PROGRESS_EVERY_S:
                    last_note = CLOCK.mono()
                    log.info(
                        "%s %s: %d/%d files %s, %d requests, %.0f s",
                        ds.venue,
                        ds.name,
                        i,
                        len(rows),
                        counts,
                        ctx.requests.get(ds.venue, 0),
                        last_note - began,
                    )
    finally:
        if ds.daily_units:
            drop_sealed_dailies(ledger)
        ledger.compact()
    if counts.get("blocked"):
        raise Blocked(f"{ds.venue} {ds.name}: {counts['blocked']} files not fetched")
    return counts


def result_list(data: dict[str, Any]) -> list[Any]:
    found = (data.get("result") or {}).get("list") if isinstance(data.get("result"), dict) else None
    if not isinstance(found, list):
        raise DataError("answer has no result.list")
    return found


# ---------------------------------------------------------------- Bybit


def bybit_klines(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
    """1m klines of [start, end) in windows of exactly 1000 minutes (one page each, limit 1000)."""
    found: dict[int, str] = {}
    t = start
    while t < end:
        we = min(t + 1000 * MIN, end)
        params = {
            "category": "linear",
            "symbol": symbol,
            "interval": "1",
            "start": t,
            "end": we - 1,
            "limit": 1000,
        }
        for r in result_list(api_get(ctx, ctx.bybit, "/v5/market/kline", params)):
            if not isinstance(r, list) or len(r) != BYBIT_KLINE_FIELDS:
                raise DataError(f"kline row {str(r)[:80]}")
            ts = stamp_of(r[0])
            if ts % MIN:
                raise DataError(f"kline time {ts} is not a whole minute")
            if t <= ts < we:
                found[ts] = ",".join([str(ts)] + [num(v) for v in r[1:]])
        t = we
    return lines_of(found)


def bybit_funding(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
    """Funding of [start, end), paged backwards with endTime only.

    Pages have 200 rows, newest first.
    """
    found: dict[int, str] = {}
    cur = end - 1
    while True:
        params = {"category": "linear", "symbol": symbol, "endTime": cur, "limit": 200}
        page = result_list(api_get(ctx, ctx.bybit, "/v5/market/funding/history", params))
        oldest = None
        for r in page:
            if not isinstance(r, dict):
                raise DataError(f"funding row {str(r)[:80]}")
            ts = stamp_of(r.get("fundingRateTimestamp"))
            if start <= ts < end:
                found[ts] = f"{ts},{num(r.get('fundingRate'))}"
            oldest = ts if oldest is None else min(oldest, ts)
        if len(page) < BYBIT_FUNDING_PAGE or oldest is None or oldest <= start:
            return lines_of(found)
        if oldest > cur:
            raise DataError("funding paging made no progress")
        cur = oldest - 1


def bybit_oi(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
    """Hourly open interest (both sides and single side) of [start, end) in windows of 200 hours."""
    found: dict[int, str] = {}
    t = start
    while t < end:
        we = min(t + 200 * HOUR, end)
        params = {
            "category": "linear",
            "symbol": symbol,
            "intervalTime": "1h",
            "startTime": t,
            "endTime": we - 1,
            "limit": 200,
        }
        for r in result_list(api_get(ctx, ctx.bybit, "/v5/market/open-interest", params)):
            if not isinstance(r, dict):
                raise DataError(f"open-interest row {str(r)[:80]}")
            ts = stamp_of(r.get("timestamp"))
            single = r.get("singleOpenInterest")
            if t <= ts < we:
                found[ts] = (
                    f"{ts},{num(r.get('openInterest'))},"
                    f"{num(single) if single not in (None, '') else ''}"
                )
        t = we
    return lines_of(found)


BYBIT_DATASETS = (
    RestDs(
        "bybit",
        "klines_1m",
        "1m",
        "open_time_ms,open,high,low,close,volume,turnover",
        daily_units=True,
        fetch=bybit_klines,
        api="bybit",
    ),
    RestDs(
        "bybit",
        "funding",
        "funding",
        "funding_time_ms,funding_rate",
        daily_units=True,
        fetch=bybit_funding,
        api="bybit",
    ),
    RestDs(
        "bybit",
        "open_interest_1h",
        "oi-1h",
        "timestamp_ms,open_interest,single_open_interest",
        daily_units=True,
        fetch=bybit_oi,
        api="bybit",
    ),
)


def save_snapshot(venue: str, label: str, rows: list[Any]) -> None:
    """The raw instrument list of the day (delistings and renames stay reproducible)."""
    key = f"{venue}/instruments/ALL/instruments-{label}-{ymd(now_ms())}.json.gz"
    dest = safe_path(key)
    if dest is not None and RESERVE.ok():
        body = json.dumps(
            {"fetched_at": utc_now(), "status": label, "list": rows}, sort_keys=True
        ).encode()
        write_atomic(dest, gzip.compress(body, 6, mtime=0))


def bybit_instruments(ctx: Ctx, status: str) -> list[Any]:
    rows: list[Any] = []
    cursor, seen = "", set()
    for _ in range(100):
        params = {"category": "linear", "limit": 1000}
        if status:
            params["status"] = status
        if cursor:
            params["cursor"] = cursor
        data = api_get(ctx, ctx.bybit, "/v5/market/instruments-info", params)
        rows += result_list(data)
        cursor = str((data.get("result") or {}).get("nextPageCursor") or "")
        if not cursor or cursor in seen:
            return rows
        seen.add(cursor)
    raise DataError("instruments-info: more than 100 pages")


def int_or_zero(value: object) -> int:
    try:
        return int(cast("Any", value))
    except (TypeError, ValueError):
        return 0


def bybit_probe(ctx: Ctx, symbol: str, entry: dict[str, Any]) -> int | None:
    """The first 1m kline of a symbol (old contracts carry a placeholder launchTime). kline with
    only
    start returns the first rows from start on; a second call checks that nothing older exists.
    None: no
    candle yet (asked again next run); -1: a delisted symbol without any candle.
    """
    launch = entry.get("launch") or 0
    start = launch if launch >= BYBIT_EARLIEST else BYBIT_PROBE_FROM
    try:
        base = {"category": "linear", "symbol": symbol, "interval": "1"}
        rows = result_list(
            api_get(ctx, ctx.bybit, "/v5/market/kline", base | {"start": start, "limit": 1})
        )
        if not rows:
            return -1 if entry["status"] == "Closed" else None
        first = min(stamp_of(r[0]) for r in rows)
        older = result_list(
            api_get(
                ctx,
                ctx.bybit,
                "/v5/market/kline",
                base | {"start": first - 1000 * MIN, "end": first - 1, "limit": 1000},
            )
        )
        if older:
            fallback = month_start(max(start, BYBIT_EARLIEST))
            log.warning(
                "bybit %s: first-candle probe not confirmed (older rows exist); starting at %s",
                symbol,
                ymd(fallback),
            )
            return fallback
        if entry["status"] == "Closed" and entry.get("delivery") and first >= entry["delivery"]:
            return -1
        return first  # noqa: TRY300 -- Preserve the original retry/exception scope.
    except (ApiError, DataError, IndexError, TypeError) as exc:
        log.warning("bybit %s: first-candle probe failed: %s", symbol, exc)
        return None


def bybit_universe(ctx: Ctx) -> dict[str, Any]:  # noqa: C901 -- Keep the original atomic archive/recovery boundary.
    """Every USDT linear perpetual, live (Trading) and delisted (status=Closed), with its first
    candle.
    A live contract wins over an old closed one of the same name. Kept in
    manifests/bybit-universe.json.
    """
    path = mfile("bybit", "universe", ".json")
    old = load_json(path)
    old = old if isinstance(old, dict) else {}
    found: dict[str, dict[str, Any]] = {}
    for label, status in (("Trading", ""), ("Closed", "Closed"), ("PreLaunch", "PreLaunch")):
        rows = bybit_instruments(ctx, status)
        save_snapshot("bybit", label, rows)
        for r in rows:
            if (
                not isinstance(r, dict)
                or r.get("contractType") != "LinearPerpetual"
                or r.get("quoteCoin") != "USDT"
            ):
                continue
            if r.get("status") not in BYBIT_KEEP_STATUS:
                continue
            symbol = r.get("symbol")
            if not isinstance(symbol, str) or not BYBIT_SYMBOL_RE.fullmatch(symbol):
                log.warning("bybit: symbol %r refused (unexpected shape)", symbol)
                continue
            closed = r.get("status") == "Closed"
            entry: dict[str, Any] = {
                "status": "Closed" if closed else "Trading",
                "launch": int_or_zero(r.get("launchTime")),
                "delivery": int_or_zero(r.get("deliveryTime")) if closed else 0,
                "symbolType": str(r.get("symbolType") or ""),
            }
            prev = found.get(symbol)
            if prev is None or (prev["status"] == "Closed" and not closed):
                found[symbol] = entry
            elif closed and prev["status"] == "Closed":
                prev["delivery"] = max(prev["delivery"], entry["delivery"])
    today = day_start(now_ms())
    universe: dict[str, dict[str, Any]] = {}
    for symbol, entry in found.items():
        prev = cast("dict[str, Any]", old.get(symbol)) if isinstance(old.get(symbol), dict) else {}
        entry["first"] = prev.get("first")
        universe[symbol] = entry
    for symbol, old_entry in old.items():
        if (
            symbol not in universe
            and isinstance(old_entry, dict)
            and BYBIT_SYMBOL_RE.fullmatch(symbol)
        ):
            prev = dict(old_entry)
            if prev.get("status") == "Trading":
                prev |= {"status": "Closed", "delivery": today}
                log.warning("bybit %s: no longer listed; treated as delisted today", symbol)
            universe[symbol] = prev
    need = sorted(s for s, e in universe.items() if not isinstance(e.get("first"), int))
    with ThreadPoolExecutor(max(1, BYBIT_WORKERS)) as pool:
        for symbol, first in zip(
            need, pool.map(lambda s: bybit_probe(ctx, s, universe[s]), need), strict=False
        ):
            universe[symbol]["first"] = first
    write_atomic(path, dump_json(universe))
    live = sum(e["status"] == "Trading" for e in universe.values())
    log.info(
        "bybit universe: %d USDT perpetuals (%d live, %d delisted), %d probed",
        len(universe),
        live,
        len(universe) - live,
        len(need),
    )
    return universe


def bybit_plans(universe: dict[str, Any], now: int) -> dict[str, list[dict[str, Any]]]:
    """Every file of every dataset; delisted symbols first (they never change), then live ones."""
    today = day_start(now)
    plans: dict[str, list[dict[str, Any]]] = {ds.name: [] for ds in BYBIT_DATASETS}
    for symbol in sorted(universe, key=lambda s: (universe[s].get("status") != "Closed", s)):
        entry = universe[symbol]
        first = entry.get("first")
        if not isinstance(first, int) or first < 0:
            continue
        end = today
        if entry.get("status") == "Closed" and entry.get("delivery"):
            end = min(today, ceil_to(entry["delivery"], MIN))
        for ds in BYBIT_DATASETS:
            plans[ds.name] += plan_units(ds, symbol, first, end, today)
    return plans


def rest_estimate(
    ds: RestDs, rows: list[dict[str, Any]], ledger: Ledger, rps: float
) -> dict[str, Any]:
    """Rough totals for `list`: requests by the windows the fetch walks, disk by rows (20 B a 1m
    row).
    """
    per = {
        "1m": (1000 * MIN, 20),
        "funding": (0, 25),
        "oi-1h": (200 * HOUR, 12),
        "oi-1d": (99 * DAY, 15),
    }.get(ds.tag, (99 * HOUR, 15))
    step = {"1m": MIN, "funding": 8 * HOUR, "oi-1h": HOUR, "oi-1d": DAY}.get(ds.tag, HOUR)
    todo = [r for r in rows if not ledger.get(r["key"])]

    def requests(units: list[dict[str, Any]]) -> int:
        return sum(
            max(1, math.ceil((r["end"] - r["start"]) / per[0])) if per[0] else 1 for r in units
        )

    est_rows = sum((r["end"] - r["start"]) // step for r in rows)
    return {
        "files": len(rows),
        "files_to_do": len(todo),
        "requests_to_do": requests(todo),
        "hours_to_do": round(requests(todo) / rps / 3600, 1),
        "est_gb": round(est_rows * per[1] / 1e9, 2),
    }


def last_manifests(venue: str, names: list[str]) -> dict[str, list[dict[str, Any]]] | None:
    plans = {name: read_manifest(venue, name) for name in names}
    return (
        None
        if any(rows is None for rows in plans.values())
        else cast("dict[str, list[dict[str, Any]]]", plans)
    )


def bybit_run(ctx: Ctx, mode: str) -> dict[str, Any]:
    names = [ds.name for ds in BYBIT_DATASETS]
    plans = last_manifests("bybit", names) if mode == "fetch" else None
    if plans is None:
        try:
            universe = bybit_universe(ctx)
        except (ApiError, DataError) as exc:
            plans = last_manifests("bybit", names) if mode == "sync" else None
            if plans is None:
                raise
            log.warning(
                "bybit: universe refresh failed (%s); this sync works from the last manifests", exc
            )
        else:
            plans = bybit_plans(universe, now_ms())
            for ds in BYBIT_DATASETS:
                ledger = Ledger("bybit", ds.name)
                write_manifest(
                    "bybit",
                    ds.name,
                    plans[ds.name],
                    {"estimate": rest_estimate(ds, plans[ds.name], ledger, BYBIT_RPS)},
                )
    if mode == "list":
        return {
            ds.name: load_json(mfile("bybit", ds.name, ".summary.json")) for ds in BYBIT_DATASETS
        }
    return {ds.name: run_rest(ctx, ds, plans[ds.name], BYBIT_WORKERS) for ds in BYBIT_DATASETS}


# ---------------------------------------------------------------- OKX


@dataclass(frozen=True)
class ArchiveDs:
    name: str
    module: str  # listing module: 2 = 1m candles, 3 = funding rates
    file_re: re.Pattern[str]
    ncol: int  # csv columns
    time_col: int  # column of the epoch-ms time


OKX_CANDLES = ArchiveDs(
    "candles_1m", "2", re.compile(r"allswap-candlesticks-(\d{4}-\d{2}-\d{2})\.zip"), 10, 8
)
OKX_FUNDING = ArchiveDs(
    "funding", "3", re.compile(r"allswap-fundingrates-(\d{4}-\d{2}-\d{2})\.zip"), 3, 2
)
OKX_ARCHIVES = (OKX_CANDLES, OKX_FUNDING)


def okx_url_ok(url: object, filename: object) -> bool:
    found = OKX_URL_RE.fullmatch(url) if isinstance(url, str) else None
    return found is not None and found.group(1) == filename


def okx_parse_listing(
    data: dict[str, Any],
    dataset: str,
    monthly: bool,  # noqa: FBT001 -- Preserve the deployed positional flag ABI.
    name_re: re.Pattern[str] | None = None,
) -> list[dict[str, Any]]:
    """Rows {key, url, size_mib, period} of a market-data-history answer; entries of another shape,
    or whose URL is not an OKX archive URL ending in the listed file name, are refused. A monthly
    listing names its files by name_re (default: the monthly funding files); group 1 is the folder
    (<FAMILY>-SWAP) and group 2 the period.
    """
    rows = []
    for block in data.get("data") or []:
        for detail in (block.get("details") or []) if isinstance(block, dict) else []:
            for g in (detail.get("groupDetails") or []) if isinstance(detail, dict) else []:
                name, url = (
                    (g.get("filename"), g.get("url")) if isinstance(g, dict) else (None, None)
                )
                if monthly:
                    found = (name_re or OKX_FUNDING_MONTHLY_RE).fullmatch(name or "")
                    folder, period = (found.group(1), found.group(2)) if found else ("", "")
                else:
                    found = (
                        OKX_CANDLES if dataset == "candles_1m" else OKX_FUNDING
                    ).file_re.fullmatch(name or "")
                    folder, period = "ALLSWAP", found.group(1) if found else ""
                key = f"okx/{dataset}/{folder}/{name}"
                if not found or not okx_url_ok(url, name) or safe_path(key) is None:
                    log.warning("okx: listing entry refused: %r %r", name, url)
                    continue
                try:
                    size = float(g.get("sizeMB") or 0)
                except (TypeError, ValueError):
                    size = 0.0
                rows.append({"key": key, "url": url, "size_mib": size, "period": period})
    return rows


def okx_list_days(ctx: Ctx, ads: ArchiveDs, first: dt.date, last: dt.date) -> list[dict[str, Any]]:
    """The daily all-swap files of [first, last] (UTC+8 dates), listed 10 days a call."""
    rows: list[dict[str, Any]] = []
    d = first
    while d <= last:
        e = min(d + dt.timedelta(days=9), last)
        params = {
            "module": ads.module,
            "instType": "SWAP",
            "instFamilyList": "ANY",
            "dateAggrType": "daily",
            "begin": utc8_ms(d),
            "end": utc8_ms(e),
        }
        rows += okx_parse_listing(
            api_get(ctx, ctx.okx_list, "/api/v5/public/market-data-history", params),
            ads.name,
            monthly=False,
        )
        d = e + dt.timedelta(days=1)
    return merge_rows([], rows)


def merge_rows(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Union by key (a new listing wins: its URL may carry a new version), sorted by key."""
    merged = {r["key"]: r for r in old}
    merged |= {r["key"]: r for r in new}
    return [merged[k] for k in sorted(merged)]


def missing_days(rows: list[dict[str, Any]], first: dt.date, last: dt.date) -> list[str]:
    have = {r["period"] for r in rows}
    out, d = [], first
    while d <= last:
        if d.isoformat() not in have:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def md5_wanted(headers: dict[str, Any]) -> tuple[str, str]:
    """(hex md5, source) from Content-MD5 (base64) or else a plain ETag; ("", "none") without
    either (a multipart S3 ETag '<hex>-N' is not an MD5 of the file).
    """
    cm = headers.get("content-md5", "")
    if cm:
        with contextlib.suppress(ValueError):
            raw = base64.b64decode(cm, validate=True)
            if len(raw) == MD5_BYTES:
                return raw.hex(), "content-md5"
    etag = headers.get("etag", "").strip().strip('"')
    if re.fullmatch(r"[0-9A-Fa-f]{32}", etag):
        return etag.lower(), "etag"
    return "", "none"


def check_zip(path: Path, ncol: int, time_col: int) -> int:
    """The zip holds one CSV whose first and last lines have the expected columns (the last one a
    time
    in epoch ms); reading the member to its end makes zipfile check its CRC. Returns the line
    count.
    """
    try:
        with zipfile.ZipFile(path) as z:
            members = [i for i in z.infolist() if not i.is_dir()]
            if len(members) != 1:
                raise DataError(f"{path.name}: {len(members)} members, expected 1")
            with z.open(members[0]) as raw:
                text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
                first = text.readline()
                last, n = first, 1 if first else 0
                for line in text:
                    if line.strip():
                        last, n = line, n + 1
    except (zipfile.BadZipFile, OSError, EOFError, ValueError, zlib.error) as exc:
        raise DataError(f"{path.name}: {type(exc).__name__}: {exc}") from None
    head = first.rstrip("\r\n").split(",")
    tail = last.rstrip("\r\n").split(",")
    if len(head) != ncol or len(tail) != ncol or (n > 1 and not tail[time_col].strip().isdigit()):
        raise DataError(f"{path.name}: first or last line has an unexpected shape")
    return n


def zip_check(ncol: int, time_col: int) -> Callable[[Path], dict[str, Any]]:
    """The check of the all-swap candle and funding zips (check_zip; no extra ledger fields)."""

    def check(path: Path) -> dict[str, Any]:
        check_zip(path, ncol, time_col)
        return {}

    return check


@dataclass
class LineScan:
    """What scan_lines saw: the header, the first and the last data line, the data line count and
    the commas of all data lines (a C-speed count, so every line's column count is checked without
    a Python loop over hundreds of millions of rows)."""

    header: bytes = b""
    first: bytes = b""
    last: bytes = b""
    rows: int = 0
    commas: int = 0
    started: bool = False


def scan_lines(chunks: Iterable[bytes]) -> LineScan:
    """Scan a text stream given as byte chunks (LF line ends; a CR before it stays in the line)."""
    scan, tail = LineScan(), b""
    for chunk in chunks:
        data = tail + chunk
        cut = data.rfind(b"\n")
        if cut < 0:
            tail = data
            continue
        block, tail = data[: cut + 1], data[cut + 1 :]
        if not scan.started:
            end = block.index(b"\n")
            scan.header, block, scan.started = block[:end], block[end + 1 :], True
            if not block:
                continue
        if not scan.first:
            scan.first = block[: block.index(b"\n")]
        scan.rows += block.count(b"\n")
        scan.commas += block.count(b",")
        scan.last = block[block.rfind(b"\n", 0, len(block) - 1) + 1 : -1]
    if tail and not scan.started:
        scan.header, scan.started = tail, True
    elif tail:
        scan.rows += 1
        scan.commas += tail.count(b",")
        scan.first = scan.first or tail
        scan.last = tail
    return scan


def file_chunks(handle: BinaryIO) -> Iterator[bytes]:
    while chunk := handle.read(READ_CHUNK):
        yield chunk


def bybit_era(day: int) -> tuple[re.Pattern[str], bool]:
    """(timestamp form, descending) of a Bybit trade day, by the three measured eras."""
    if day <= BYBIT_DESC_LAST:
        return BYBIT_SECONDS_RE, True
    if day <= BYBIT_INT_LAST:
        return BYBIT_INT_SECONDS_RE, False
    return BYBIT_SECONDS_RE, False


def bybit_line(line: bytes, ncol: int, form: re.Pattern[str], name: str) -> float:
    """The timestamp of a first or last data line, checked: column count, era form, side."""
    try:
        cells = line.decode("ascii").split(",")
    except UnicodeDecodeError:
        raise Refused(f"{name}: a data line that is not ASCII") from None
    if (
        len(cells) != ncol
        or not form.fullmatch(cells[BYBIT_TIME_COL])
        or cells[BYBIT_SIDE_COL] not in BYBIT_SIDES
    ):
        raise Refused(f"{name}: data line {line[:120]!r} is not of the measured form for its day")
    return float(cells[BYBIT_TIME_COL])


def bybit_trades_check(day: int) -> Callable[[Path], dict[str, Any]]:
    """The check of a Bybit trade day file (design 2.3 with the measured eras): the whole gzip
    stream (CRC; a broken stream is an integrity failure, retried), header B1 or B2, every data line
    with the header's column count, the first and the last line in the era's timestamp form with a
    Buy/Sell side, and their order (descending up to 2021-12-06, ascending after). A format
    mismatch is a per-file refusal."""

    def check(path: Path) -> dict[str, Any]:
        try:
            with gzip.open(path, "rb") as handle:
                scan = scan_lines(file_chunks(cast("BinaryIO", handle)))
        except (OSError, EOFError, zlib.error) as exc:
            raise DataError(f"{path.name}: gzip: {type(exc).__name__}: {exc}") from None
        header = scan.header.decode("ascii", "replace")
        form = BYBIT_TRADE_HEADERS.get(header)
        if form is None:
            raise Refused(f"{path.name}: unknown header form {header[:160]!r}")
        ncol = header.count(",") + 1
        if scan.commas != scan.rows * (ncol - 1):
            raise Refused(f"{path.name}: a data line without {ncol} columns")
        found: dict[str, Any] = {"header": form, "rows": scan.rows}
        if scan.rows:
            pattern, descending = bybit_era(day)
            first = bybit_line(scan.first, ncol, pattern, path.name)
            last = bybit_line(scan.last, ncol, pattern, path.name)
            if (first < last) if descending else (first > last):
                raise Refused(f"{path.name}: rows not in the era's order ({first} .. {last})")
            found |= {"first_ts": scan.first.split(b",", 1)[0].decode()}
            found |= {"last_ts": scan.last.split(b",", 1)[0].decode()}
        return found

    return check


def okx_trade_line(line: bytes, ncol: int, name: str) -> int:
    """created_time of a first or last OKX trades line: column count, epoch ms time, side."""
    try:
        cells = line.rstrip(b"\r").decode("utf-8").split(",")
    except UnicodeDecodeError:
        raise Refused(f"{name}: a data line that is not UTF-8") from None
    if (
        len(cells) != ncol
        or not OKX_MS_RE.fullmatch(cells[OKX_TIME_COL])
        or cells[OKX_SIDE_COL].lower() not in OKX_SIDES
    ):
        raise Refused(f"{name}: data line {line[:120]!r} is not of a measured layout")
    return int(cells[OKX_TIME_COL])


def okx_trades_check(path: Path) -> dict[str, Any]:
    """The check of an OKX module-1 monthly trades zip (design 2.4 with the measured layouts): one
    member named like the zip (.csv), read to its end (zipfile checks its CRC; ZIP64 members are
    read through their extra field), layout O1 (6 columns) or O2 (7) by the header's column count
    (the header words are not compared: old files may carry other words), every data line with that
    column count, the first and the last line with an epoch-ms created_time and a buy/sell side (any
    case). A format mismatch is a per-file refusal."""
    expected = path.name.removesuffix(".part").removesuffix(".zip") + ".csv"
    try:
        with zipfile.ZipFile(path) as z:
            members = [i for i in z.infolist() if not i.is_dir()]
            if len(members) != 1 or members[0].filename != expected:
                names = [i.filename for i in members][:3]
                raise Refused(f"{path.name}: members {names}, expected only {expected}")
            with z.open(members[0]) as raw:
                scan = scan_lines(file_chunks(cast("BinaryIO", raw)))
    except (zipfile.BadZipFile, OSError, EOFError, ValueError, zlib.error) as exc:
        raise DataError(f"{path.name}: {type(exc).__name__}: {exc}") from None
    ncol = scan.header.rstrip(b"\r").count(b",") + 1
    layout = OKX_LAYOUTS.get(ncol)
    if layout is None:
        raise Refused(f"{path.name}: header of {ncol} columns {scan.header[:120]!r}")
    if scan.commas != scan.rows * (ncol - 1):
        raise Refused(f"{path.name}: a data line without {ncol} columns")
    found: dict[str, Any] = {"layout": layout, "rows": scan.rows}
    if scan.rows:
        found["first_ms"] = okx_trade_line(scan.first, ncol, path.name)
        found["last_ms"] = okx_trade_line(scan.last, ncol, path.name)
    return found


@dataclass
class Transfer:
    """One GET into <dest>.part: from byte 0, or resumed at `offset` by HTTP Range when a kept part
    and its partial-state entry (etag, length) still describe the same file. on_head runs before the
    body is read: a 206 must carry the kept ETag and Content-Range "bytes <offset>-<length-1>/
    <length>"; a 200 for a resume starts over from byte 0; a 200 above RESUME_MIN_BYTES records its
    partial-state entry first, so an interrupted transfer resumes on a later try or pass."""

    ctx: Ctx
    venue: str
    handle: BinaryIO
    offset: int
    saved: dict[str, Any] | None
    partials: Partials | None
    key: str
    md5: Any = field(default_factory=lambda: hashlib.md5(usedforsecurity=False))
    got: int = 0

    def on_head(self, status: int, head: dict[str, Any]) -> None:
        if status == HTTP_PARTIAL:
            saved = self.saved
            span = f"bytes {self.offset}-{saved['length'] - 1}/{saved['length']}" if saved else ""
            if (
                saved is None
                or not self.offset
                or head.get("etag", "").strip().strip('"') != saved["etag"]
                or head.get("content-range", "").strip() != span
            ):
                raise DataError(f"a range answer that does not continue the kept part ({span})")
            return
        if status != HTTP_OK:
            return
        if self.offset:  # the server sent the whole file again: start over
            self.handle.seek(0)
            self.handle.truncate()
            self.offset, self.saved = 0, None
            self.md5 = hashlib.md5(usedforsecurity=False)
        length = head.get("content-length", "")
        etag = head.get("etag", "").strip().strip('"')
        if self.partials is not None and length.isdigit() and int(length) > RESUME_MIN_BYTES:
            want, source = md5_wanted(head)
            self.saved = {"etag": etag, "length": int(length), "md5": want, "checksum": source}
            if etag:
                self.partials.put(self.key, self.saved)

    def sink(self, chunk: bytes) -> None:
        self.ctx.bucket.take(len(chunk))
        self.handle.write(chunk)
        self.md5.update(chunk)
        self.got += len(chunk)

    def hash_prefix(self, path: Path) -> None:
        """The MD5 of the kept bytes, so the whole file's MD5 is known without a second read."""
        with path.open("rb") as handle:
            left = self.offset
            while left > 0:
                chunk = handle.read(min(READ_CHUNK, left))
                if not chunk:
                    raise DataError(f"{path.name}: kept part shorter than {self.offset} bytes")
                self.md5.update(chunk)
                left -= len(chunk)


def resume_point(part: Path, saved: dict[str, Any] | None) -> int:
    """The byte a kept part resumes at: its size when its partial-state entry is complete and the
    part is shorter than the file, else 0 (the part is started again)."""
    if saved is None:
        return 0
    have = file_size(part)
    return have if 0 < have < saved["length"] else 0


def download(  # noqa: C901, PLR0912 -- One transfer with its resume, verification and cleanup paths.
    ctx: Ctx,
    venue: str,
    url: str,
    dest: Path,
    check: Callable[[Path], dict[str, Any]],
    *,
    partials: Partials | None = None,
    key: str = "",
    need_length: bool = False,
) -> dict[str, Any]:
    """One archive file to <dest>.part, through the byte cap; verified (the length the server
    announced, the MD5 it sends when it sends one, then check(part) for the format), then renamed
    into place. With partials a file above RESUME_MIN_BYTES keeps its part on a transfer failure
    and resumes by Range on the next try (design 2.3, 2.4). need_length: a missing Content-Length
    refuses (Bybit: verify by Content-Length). Raises HttpStatus, NetError, DataError, Refused or
    GuardError; check's dict is added to the returned ledger fields.
    """
    require_guard()
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    saved = partials.get(key) if partials is not None else None
    offset = resume_point(part, saved)
    if not offset:
        part.unlink(missing_ok=True)
        if partials is not None and saved is not None:
            partials.drop(key)
        saved = None
    keep = False
    try:
        with part.open("r+b" if offset else "wb") as handle:
            transfer = Transfer(ctx, venue, handle, offset, saved, partials, key)
            if offset:
                transfer.hash_prefix(part)
                handle.seek(offset)
            headers_out = dict(FILE_HEADERS) | ({"Range": f"bytes={offset}-"} if offset else {})
            try:
                status, headers, _ = transport(
                    "GET", url, headers_out, 120.0, transfer.sink, transfer.on_head
                )
            finally:
                handle.flush()
                os.fsync(handle.fileno())
                ctx.count(venue, transfer.got)
        if status not in (HTTP_OK, HTTP_PARTIAL):
            raise HttpStatus(status)
        total = transfer.offset + transfer.got
        if status == HTTP_PARTIAL:
            kept = transfer.saved
            if kept is None:
                raise DataError(f"{dest.name}: a range answer without a kept part")
            length: str | None = str(kept["length"])
            want, source = kept["md5"], kept["checksum"]
        else:
            length = headers.get("content-length")
            want, source = md5_wanted(headers)
        if length is None and need_length:
            raise DataError(f"{dest.name}: no Content-Length to check against")
        if length is not None and (not length.isdigit() or int(length) != total):
            raise DataError(f"{dest.name}: {total} bytes, Content-Length {length}")
        digest = transfer.md5.hexdigest()
        if want and digest != want:
            raise DataError(f"{dest.name}: md5 {digest} != {source} {want}")
        if not want and length is None:
            raise DataError(
                f"{dest.name}: neither a checksum nor a Content-Length to check against"
            )
        found = check(part)
        require_guard()
        part.replace(dest)
        fsync_dir(dest.parent)
        if partials is not None and transfer.saved is not None:
            partials.drop(key)
        return {
            "url": url,
            "bytes": total,
            "md5": digest,
            "checksum": source,
            "etag": headers.get("etag", "").strip().strip('"'),
            "last_modified": headers.get("last-modified", ""),
            "at": utc_now(),
        } | found
    except (NetError, HttpStatus) as exc:
        resumable = partials is not None and partials.get(key) is not None
        keep = resumable and (
            isinstance(exc, NetError)
            or exc.status in RETRY_STATUSES
            or exc.status >= HTTP_SERVER_ERROR
        )
        raise
    finally:
        if not keep and file_size(part) >= 0:
            discard(part)
            if partials is not None and partials.get(key) is not None:
                with contextlib.suppress(GuardError, OSError):
                    partials.drop(key)


def archive_unit(  # noqa: C901, PLR0911 -- Keep original per-outcome early returns before external effects.
    ctx: Ctx,
    ledger: Ledger,
    row: dict[str, Any],
    check: Callable[[Path], dict[str, Any]],
    force: bool = False,  # noqa: FBT001, FBT002 -- Preserve the deployed positional flag ABI.
    *,
    refusals: KeyLog | None = None,
    partials: Partials | None = None,
) -> str:
    """One OKX archive file: "skip" (recorded with the same URL and size), "ok", "missing" (listed
    but 404), "refused" (a format refusal, recorded when refusals is given, asked again later),
    "budget" (the sync's SYNC_BUDGET_S is used up), "disk_reserve" (the reserve guard), "invalid"
    or "failed".
    """
    key, url = row.get("key"), row.get("url")
    dest = safe_path(key)
    if dest is None or not okx_url_ok(url, dest.name):
        return "invalid"
    rec = ledger.get(key)
    if not force and rec and rec.get("url") == url and file_size(dest) == rec.get("bytes"):
        return "skip"
    if refusals is not None and not refusal_due(refusals.get(cast("str", key)), now_ms()):
        return "refused"
    if over_budget(ctx, "okx"):
        return "budget"
    if not RESERVE.ok():
        return "disk_reserve"
    require_guard()
    problem = ""
    for attempt in range(FILE_TRIES):
        ctx.okx_files.wait()
        try:
            got = download(
                ctx, "okx", cast("str", url), dest, check, partials=partials, key=cast("str", key)
            )
        except HttpStatus as exc:
            problem = str(exc)
            if exc.status == HTTP_NOT_FOUND:
                log.warning("okx: %s listed but HTTP 404; asked again next run", key)
                return "missing"
            if exc.status not in RETRY_STATUSES and exc.status < HTTP_SERVER_ERROR:
                break
            backoff(attempt, 10.0)
        except Refused as exc:
            if refusals is None:
                problem = f"{type(exc).__name__}: {exc}"
                break
            refuse(refusals, cast("str", key), str(exc))
            log.warning("okx: %s refused (asked again later): %s", key, exc)
            return "refused"
        except (NetError, DataError, OSError) as exc:
            problem = f"{type(exc).__name__}: {exc}"
            log.warning("okx: %s: %s", key, problem)
            backoff(attempt, 5.0)
        else:
            ledger.add({"key": key, **got})
            return "ok"
    log.error("okx: FAILED %s: %s", key, problem)
    return "failed"


def run_archive(
    ctx: Ctx,
    dataset: str,
    rows: list[dict[str, Any]],
    check: Callable[[Path], dict[str, Any]],
    *,
    refusals: KeyLog | None = None,
    partials: Partials | None = None,
) -> dict[str, int]:
    ledger = Ledger("okx", dataset)
    counts: dict[str, int] = {}
    began = last_note = CLOCK.mono()
    try:
        for i, row in enumerate(rows, 1):
            held = ledger.get(row.get("key")) is not None
            result = archive_unit(ctx, ledger, row, check, refusals=refusals, partials=partials)
            tally(counts, ctx.outcome("okx", held, result))
            if i == len(rows) or CLOCK.mono() - last_note > PROGRESS_EVERY_S:
                last_note = CLOCK.mono()
                log.info(
                    "okx %s: %d/%d files %s, %.2f GB so far, %.0f s",
                    dataset,
                    i,
                    len(rows),
                    counts,
                    ctx.bytes.get("okx", 0) / 1e9,
                    last_note - began,
                )
    finally:
        ledger.compact()
    return counts


def okx_recheck(  # noqa: C901 -- Keep the original per-file recheck loop with its early stop.
    ctx: Ctx,
    dataset: str,
    rows: list[dict[str, Any]],
    check: Callable[[Path], dict[str, Any]],
    *,
    refusals: KeyLog | None = None,
    partials: Partials | None = None,
) -> int:
    """OKX regenerates old files (backfill, measured for the trade files too): every RECHECK_DAYS a
    HEAD of every kept file; a changed ETag gets the file again (verified; the kept file stays
    until the new one passes). Returns the number of files fetched again.
    """
    path = mfile("okx", "recheck", ".json")
    state = load_json(path)
    state = state if isinstance(state, dict) else {}
    now = CLOCK.now()
    last = state.get(dataset)
    if not isinstance(last, (int, float)):
        state[dataset] = now
        write_atomic(path, dump_json(state))
        return 0
    if now - last < RECHECK_DAYS * 86_400:
        return 0
    ledger = Ledger("okx", dataset)
    changed = 0
    try:
        for row in rows:
            rec = ledger.get(row["key"])
            if (
                not rec
                or not rec.get("etag")
                or not okx_url_ok(row.get("url"), row["key"].rsplit("/", 1)[-1])
            ):
                continue
            if over_budget(
                ctx, "okx"
            ):  # the re-check is not recorded as done: the next sync makes it again
                log.info(
                    "okx %s: ETag re-check cut short by SYNC_BUDGET_S, %d files fetched again",
                    dataset,
                    changed,
                )
                return changed
            ctx.okx_files.wait()
            try:
                status, headers, _ = transport("HEAD", row["url"], FILE_HEADERS, 30.0)
            except NetError:
                continue
            ctx.count("okx")
            etag = headers.get("etag", "").strip().strip('"')
            if status == HTTP_OK and etag and etag.lower() != rec["etag"].lower():
                log.info(
                    "okx: %s re-published (ETag %s, kept %s); fetching it again",
                    row["key"],
                    etag,
                    rec["etag"],
                )
                result = archive_unit(
                    ctx, ledger, row, check, force=True, refusals=refusals, partials=partials
                )
                changed += ctx.outcome("okx", True, result) == "ok"  # noqa: FBT003 -- A held file.
    finally:
        ledger.compact()
    state[dataset] = now
    write_atomic(path, dump_json(state))
    log.info("okx %s: ETag re-check done, %d files fetched again", dataset, changed)
    return changed


def okx_families(
    rows: list[dict[str, Any]], pattern: re.Pattern[str] = OKX_FAMILY_RE
) -> set[str] | None:
    """Swap families (BTC-USDT) named in the given verified candle files, by pattern (default the
    USDT families of the funding patch); None while one of them is not fetched yet.
    """
    ledger = Ledger("okx", OKX_CANDLES.name)
    families: set[str] = set()
    for row in rows:
        rec, path = ledger.get(row["key"]), safe_path(row["key"], quiet=True)
        if not rec or file_size(path) != rec.get("bytes"):
            return None
        names: set[bytes] = set()
        try:
            with zipfile.ZipFile(cast("Path", path)) as z, z.open(z.infolist()[0]) as raw:
                for line in raw:
                    names.add(line.split(b",", 1)[0])
        except (zipfile.BadZipFile, OSError, IndexError, zlib.error) as exc:
            log.warning("okx: %s unreadable for the family list: %s", row["key"], exc)
            return None
        for name in names:
            found = pattern.fullmatch(name.decode("utf-8", "replace"))
            if found:
                families.add(found.group(1))
    return families


def okx_funding_patch(
    ctx: Ctx, candle_rows: list[dict[str, Any]], funding_rows: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Days with a candle file but no daily funding file (2022-01 and around): the monthly
    per-family
    funding files of those months (only months that ended at least OKX_PUBLISH_LAG_DAYS ago),
    families
    taken from that month's candle files, 5 per call. A month is listed once: returns the rows
    and the
    months listed, which the caller records in manifests/okx-funding-patch.json after the rows
    are in
    the funding manifest (a crash in between lists them again).
    """
    state = load_json(mfile("okx", "funding-patch", ".json"))
    state = state if isinstance(state, dict) else {}
    settled = (utc8_today() - dt.timedelta(days=OKX_PUBLISH_LAG_DAYS)).isoformat()[:7]
    funded = {r["period"] for r in funding_rows if "/ALLSWAP/" in r["key"]}
    gaps = sorted(
        {
            r["period"][:7]
            for r in candle_rows
            if r["period"] not in funded and r["period"][:7] < settled
        }
    )
    found: list[dict[str, Any]] = []
    listed: dict[str, dict[str, Any]] = {}
    for month in gaps:
        if month in state:
            continue
        families = okx_families([r for r in candle_rows if r["period"].startswith(month)])
        if families is None:
            log.info("okx funding patch %s: waits for that month's candle files", month)
            continue
        begin = utc8_ms(dt.date(int(month[:4]), int(month[5:7]), 1))
        rows: list[dict[str, Any]] = []
        ordered = sorted(families)
        # Actual server code50025 rejects more than5; docs still publish10.
        # Keep batches within the stricter observed limit.
        for i in range(0, len(ordered), 5):
            params = {
                "module": "3",
                "instType": "SWAP",
                "instFamilyList": ",".join(ordered[i : i + 5]),
                "dateAggrType": "monthly",
                "begin": begin,
                "end": begin,
            }
            rows += okx_parse_listing(
                api_get(ctx, ctx.okx_list, "/api/v5/public/market-data-history", params),
                OKX_FUNDING.name,
                monthly=True,
            )
        rows = [r for r in rows if r["period"] == month]
        found += rows
        listed[month] = {"families": len(families), "files": len(rows), "listed_at": utc_now()}
        log.info(
            "okx funding patch %s: %d families, %d monthly files", month, len(families), len(rows)
        )
    return found, listed


def okx_oi(period: str, step: int) -> Callable[[Ctx, str, int, int], list[str]]:
    def fetch(ctx: Ctx, inst: str, start: int, end: int) -> list[str]:
        """Open interest of [start, end) in windows of 99 periods (limit 100; begin and end
        exclusive).
        """
        found: dict[int, str] = {}
        t = start
        while t < end:
            we = min(t + 99 * step, end)
            params = {"instId": inst, "period": period, "begin": t - 1, "end": we, "limit": 100}
            try:
                data = api_get(
                    ctx, ctx.okx_rest, "/api/v5/rubik/stat/contracts/open-interest-history", params
                )
            except ApiError as exc:
                if exc.code == "51001":
                    raise NoData(f"{inst} does not exist (code 51001)") from None
                raise
            page = data.get("data")
            if not isinstance(page, list):
                raise DataError("open-interest answer has no data list")
            for r in page:
                if not isinstance(r, list) or len(r) < OKX_OI_FIELDS:
                    raise DataError(f"open-interest row {str(r)[:80]}")
                ts = stamp_of(r[0])
                if t <= ts < we:
                    found[ts] = ",".join([str(ts), num(r[1]), num(r[2]), num(r[3])])
            t = we
        return lines_of(found)

    return fetch


OKX_OI_HEADER = "timestamp_ms,oi_contracts,oi_ccy,oi_usd"
OKX_REST_DATASETS = (
    RestDs(
        "okx",
        "open_interest_1d",
        "oi-1d",
        OKX_OI_HEADER,
        daily_units=False,
        fetch=okx_oi("1D", DAY),
        api="okx_rest",
    ),
    RestDs(
        "okx",
        "open_interest_1h",
        "oi-1h",
        OKX_OI_HEADER,
        daily_units=True,
        fetch=okx_oi("1H", HOUR),
        api="okx_rest",
        reach_days=OKX_OI_1H_REACH_DAYS,
    ),
)


def okx_universe(ctx: Ctx) -> dict[str, Any]:
    """Live USDT and USDC linear swaps (OKX lists only live ones) with their instCategory (the class
    of the trade history: "1" is crypto); an instrument that disappears is kept with the day it went
    and its last category. Kept in manifests/okx-universe.json. The open-interest datasets keep
    their USDT scope (okx_oi_plans).
    """
    path = mfile("okx", "universe", ".json")
    old = load_json(path)
    old = old if isinstance(old, dict) else {}
    data = api_get(ctx, ctx.okx_rest, "/api/v5/public/instruments", {"instType": "SWAP"})
    rows = cast("list[Any]", data.get("data")) if isinstance(data.get("data"), list) else []
    save_snapshot("okx", "SWAP", rows)
    today = day_start(now_ms())
    universe: dict[str, dict[str, Any]] = {}
    for r in rows:
        if (
            not isinstance(r, dict)
            or r.get("ctType") != "linear"
            or r.get("settleCcy") not in ("USDT", "USDC")
            or r.get("state") not in ("live", "suspend")
        ):
            continue
        inst = r.get("instId")
        if not isinstance(inst, str) or not OKX_INST_ANY_RE.fullmatch(inst):
            log.warning("okx: instrument %r refused (unexpected shape)", inst)
            continue
        entry = dict(old.get(inst) or {})
        entry.pop("gone", None)
        listed = int_or_zero(r.get("listTime"))
        entry |= {
            "listTime": listed,
            "category": str(r.get("instCategory") or ""),
            "state": r.get("state"),
        }
        entry.setdefault("oi1h_from", max(ceil_to(listed, HOUR), today - OKX_OI_1H_BACK_DAYS * DAY))
        universe[inst] = entry
    for inst, entry in old.items():
        if inst not in universe and isinstance(entry, dict) and OKX_INST_ANY_RE.fullmatch(inst):
            universe[inst] = {**entry, "gone": entry.get("gone") or today}
    write_atomic(path, dump_json(universe))
    log.info(
        "okx universe: %d USDT/USDC linear swaps (%d no longer listed)",
        len(universe),
        sum("gone" in e for e in universe.values()),
    )
    return universe


def okx_oi_plans(universe: dict[str, Any], now: int) -> dict[str, list[dict[str, Any]]]:
    today = day_start(now)
    plans: dict[str, list[dict[str, Any]]] = {ds.name: [] for ds in OKX_REST_DATASETS}
    for inst in sorted(universe):
        if not OKX_INST_RE.fullmatch(inst):
            continue  # open interest keeps its USDT scope
        entry = universe[inst]
        end = min(today, entry.get("gone") or today)
        listed = int_or_zero(entry.get("listTime"))
        oi1d, oi1h = OKX_REST_DATASETS
        plans[oi1d.name] += plan_units(oi1d, inst, max(OKX_OI_1D_FROM, listed), end, today)
        start_1h = entry.get("oi1h_from")
        if isinstance(start_1h, int):
            plans[oi1h.name] += plan_units(oi1h, inst, start_1h, end, today)
    return plans


def okx_run(ctx: Ctx, mode: str) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- Keep the original atomic archive/recovery boundary.
    kept = load_json(mfile("okx", "universe", ".json"))
    universe = kept if mode == "fetch" else None
    if not isinstance(universe, dict):
        try:
            universe = okx_universe(ctx)
        except (ApiError, DataError) as exc:
            if mode != "sync" or not isinstance(kept, dict):
                raise
            log.warning(
                "okx: instrument refresh failed (%s); this sync works from the last universe", exc
            )
            universe = kept
    today8 = utc8_today()
    manifests: dict[str, list[dict[str, Any]]] = {}
    for ads in OKX_ARCHIVES:
        rows = read_manifest("okx", ads.name) if mode != "list" else None
        if rows is None:
            rows = okx_list_days(ctx, ads, OKX_FIRST_DAY, today8)
        elif mode == "sync":
            try:
                rows = merge_rows(
                    rows,
                    okx_list_days(
                        ctx, ads, today8 - dt.timedelta(days=OKX_RECENT_DAYS - 1), today8
                    ),
                )
            except (ApiError, DataError) as exc:
                log.warning(
                    (
                        "okx %s: listing of the recent days failed (%s); this sync works f"
                        "rom the last manifest"
                    ),
                    ads.name,
                    exc,
                )
                manifests[ads.name] = rows
                continue
        else:
            manifests[ads.name] = rows
            continue
        gaps = missing_days(
            [r for r in rows if "ALLSWAP" in r["key"]],
            OKX_FIRST_DAY,
            today8 - dt.timedelta(days=OKX_PUBLISH_LAG_DAYS),
        )
        if gaps:
            log.info("okx %s: %d days have no daily file (first %s)", ads.name, len(gaps), gaps[:5])
        mib = sum(r.get("size_mib", 0) for r in rows)
        write_manifest(
            "okx",
            ads.name,
            rows,
            {"est_gb": round(mib * 1_048_576 / 1e9, 2), "days_without_file": gaps},
        )
        manifests[ads.name] = rows
    plans = okx_oi_plans(universe, now_ms())
    for ds in OKX_REST_DATASETS:
        ledger = Ledger("okx", ds.name)
        write_manifest(
            "okx",
            ds.name,
            plans[ds.name],
            {"estimate": rest_estimate(ds, plans[ds.name], ledger, OKX_RPS)},
        )
    if mode == "list":
        names = [a.name for a in OKX_ARCHIVES] + [d.name for d in OKX_REST_DATASETS]
        return {name: load_json(mfile("okx", name, ".summary.json")) for name in names}
    counts = {
        OKX_CANDLES.name: run_archive(
            ctx,
            OKX_CANDLES.name,
            manifests[OKX_CANDLES.name],
            (OKX_CANDLES.ncol, OKX_CANDLES.time_col),
        )
    }
    try:
        patch, listed = okx_funding_patch(
            ctx, manifests[OKX_CANDLES.name], manifests[OKX_FUNDING.name]
        )
    except (ApiError, DataError) as exc:
        log.warning("okx funding patch: %s; tried again next run", exc)
        patch, listed = [], {}
    if patch:
        manifests[OKX_FUNDING.name] = merge_rows(manifests[OKX_FUNDING.name], patch)
        old = cast(
            "dict[str, Any]", load_json(mfile("okx", OKX_FUNDING.name, ".summary.json")) or {}
        )
        write_manifest(
            "okx",
            OKX_FUNDING.name,
            manifests[OKX_FUNDING.name],
            {k: old[k] for k in ("est_gb", "days_without_file") if k in old},
        )
    if listed:
        path = mfile("okx", "funding-patch", ".json")
        state = load_json(path)
        write_atomic(path, dump_json((state if isinstance(state, dict) else {}) | listed))
    counts[OKX_FUNDING.name] = run_archive(
        ctx, OKX_FUNDING.name, manifests[OKX_FUNDING.name], (OKX_FUNDING.ncol, OKX_FUNDING.time_col)
    )
    for ads in OKX_ARCHIVES:
        okx_recheck(ctx, ads.name, manifests[ads.name], (ads.ncol, ads.time_col))
    for ds in OKX_REST_DATASETS:
        counts[ds.name] = run_rest(ctx, ds, plans[ds.name], 2)
    return counts


# ---------------------------------------------------------------- Kraken


def iso_ms(value: object) -> int:
    """Epoch ms of a UTC time in Kraken's ISO form (2025-10-15T08:00:00Z, an optional fraction)."""
    found = ISO_RE.fullmatch(value) if isinstance(value, str) else None
    if found is None:
        raise DataError(f"not a UTC time: {str(value)[:40]!r}")
    y, mo, d, h, mi, s, frac = found.groups()
    try:
        when = dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(s), tzinfo=dt.UTC)
    except ValueError:
        raise DataError(f"not a UTC time: {cast('str', value)[:40]!r}") from None
    return int(when.timestamp()) * 1000 + int((frac or "0").ljust(3, "0")[:3])


def to_float(value: object) -> float:
    try:
        x = float(cast("Any", value))
    except (TypeError, ValueError):
        return 0.0
    return x if math.isfinite(x) else 0.0


def kraken_error(data: object) -> str:
    """The error text of a Kraken JSON answer ("" when it carries none), in any of its shapes:
    {"result": "error", "error": "..."}, {"status": "BAD_REQUEST", "result": "error", "errors":
    [{"code",
    "message"}]}, {"status": "NOT_FOUND"} and the analytics {"result": {...}, "errors": [...]}.
    """
    if not isinstance(data, dict):
        return ""
    parts = [data["error"]] if isinstance(data.get("error"), str) and data["error"] else []
    for e in cast("list[Any]", data.get("errors")) if isinstance(data.get("errors"), list) else []:
        parts.append(f"{e.get('code')}: {e.get('message')}" if isinstance(e, dict) else str(e))  # noqa: PERF401 -- Keep original sequential external-error parsing.
    if not parts and isinstance(data.get("status"), str) and data.get("result") != "success":
        parts.append(data["status"])
    if not parts and data.get("result") == "error":
        parts.append("error")
    return "; ".join(parts)[:300]


def kraken_shape_ok(data: dict[str, Any], shape: str) -> bool:
    """The three answer shapes: "charts" {candles, more_candles}, "analytics" {result: {timestamp,
    data,
    more}, errors} and "rest" {result: "success", ...}.
    """
    if shape == "charts":
        return isinstance(data.get("candles"), list) and isinstance(data.get("more_candles"), bool)
    if shape == "analytics":
        res = data.get("result")
        return (
            isinstance(res, dict)
            and isinstance(res.get("timestamp"), list)
            and isinstance(res.get("data"), (list, dict))
            and isinstance(res.get("more"), bool)
        )
    return data.get("result") == "success"


def kraken_cap_rps(ctx: Ctx, why: str, url: str) -> None:
    """A refusal (kr-design KC17, U-KR-12): write kraken_rps_cap = 1 into the archive's own state,
    with when, why
    and the refused path (for the lead), keeping the state's other keys; every later run then
    paces Kraken at
    most at 1 request/s. Once a run; never rewritten while a cap is already recorded.
    """
    with ctx.lock:
        if ctx.kraken_capped:
            return
        ctx.kraken_capped = True
    state = kraken_state()
    if state.get("kraken_rps_cap") == KRAKEN_RPS_CAP:
        return
    state |= {
        "kraken_rps_cap": KRAKEN_RPS_CAP,
        "kraken_rps_cap_at": utc_now(),
        "kraken_rps_cap_why": why[:200],
        "kraken_rps_cap_path": urllib.parse.urlsplit(url).path,
    }
    try:
        write_atomic(mfile("kraken", "state", ".json"), dump_json(state))
    except OSError as exc:
        log.error("kraken: kraken_rps_cap not written (%s); the next run is not capped", exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        return
    log.warning(
        (
            "kraken: kraken_rps_cap = 1 written to kraken-state.json; every la"
            "ter run paces Kraken at 1 request/s (refused path %s)"
        ),
        state["kraken_rps_cap_path"],
    )


def kraken_get(  # noqa: C901, PLR0915 -- Keep the original atomic archive/recovery boundary.
    ctx: Ctx,
    path: str,
    params: dict[str, Any],
    shape: str,
    exact: bool = False,  # noqa: FBT001, FBT002 -- Preserve the deployed positional flag ABI.
) -> dict[str, Any]:
    """GET a public futures.kraken.com endpoint and check that the answer has the shape asked for
    (see
    kraken_shape_ok). Paced; retried with backoff on timeouts, 5xx and unreadable answers. HTTP
    429 or 403,
    Cloudflare's error 1015 page and apiLimitExceeded are strikes: the first pauses every Kraken
    request
    KRAKEN_BAN_S, the second in a row stops Kraken until the next run (Blocked). A Kraken error
    (the REST
    error shapes, the analytics errors list, a plain-text charts error) raises ApiError whose
    code is the
    error text; an answer of another shape raises DataError. exact keeps JSON numbers as their
    text.
    """
    api = ctx.kraken
    url = f"{api.base}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    problem = ""
    for attempt in range(API_TRIES):
        api.pacer.wait()
        try:
            status, headers, body = transport("GET", url, API_HEADERS, 30.0)
        except NetError as exc:
            ctx.count(api.venue)
            problem = str(exc)
            backoff(attempt, 2.0)
            continue
        ctx.count(api.venue, len(body))
        ctx.bucket.take(len(body))
        try:
            if headers.get("content-encoding", "").lower() == "gzip":
                body = gzip.decompress(body)
        except (OSError, EOFError, zlib.error) as exc:
            if status not in (403, 429):
                problem = f"unreadable answer ({exc})"
                backoff(attempt, 2.0)
                continue
            body = b""  # a 403 or 429 is a strike whatever its body
        try:
            data = json.loads(body, parse_float=str) if exact else json.loads(body)
        except ValueError:
            data = None  # plain text (a charts error, a Cloudflare page)
        error = kraken_error(data)
        if (
            status in (403, 429)
            or any(code in error for code in api.rate_codes)
            or (data is None and KRAKEN_1015_RE.search(body[:4096]))
        ):
            problem = f"HTTP {status} {error}".strip()
            log.warning(
                (
                    "kraken: refused (%s); every Kraken request pauses %.0f min, a sec"
                    "ond refusal in a row stops Kraken until the next run"
                ),
                problem,
                api.ban_s / 60,
            )
            kraken_cap_rps(ctx, problem, url)
            api.pacer.ban(api.ban_s)
            continue
        if status >= HTTP_SERVER_ERROR:
            problem = f"HTTP {status}"
            backoff(attempt, api.backoff_s)
            continue
        if status != HTTP_OK:
            text = error or body[:120].decode("utf-8", "replace").strip()
            raise ApiError(f"kraken HTTP {status} ({text}) for {url}", text or str(status))
        if not isinstance(data, dict):
            problem = "answer is not a JSON object"
            backoff(attempt, 2.0)
            continue
        if error:
            raise ApiError(f"kraken error ({error}) for {url}", error)
        if not kraken_shape_ok(data, shape):
            raise DataError(f"kraken answer without the {shape} shape: {url}")
        api.pacer.good()
        return data
    raise ApiError(f"gave up after {API_TRIES} tries ({problem}): {url}", "retries")


def kraken_candles_of(
    ctx: Ctx, tick: str, symbol: str, resolution: str, step: int, start: int, end: int
) -> dict[int, dict[str, Any]]:
    """The candles of [start, end) by time (ms, whole steps). `from` and `to` are epoch seconds,
    `to`
    inclusive; a call answers at most KRAKEN_PAGE candles from `from` on and more_candles says
    that more
    follow: the next call starts after the last candle (an empty page with more_candles steps
    `from`
    forward by KRAKEN_PAGE steps).
    """
    found: dict[int, dict[str, Any]] = {}
    t = start
    while t < end:
        data = kraken_get(
            ctx,
            f"/api/charts/v1/{tick}/{symbol}/{resolution}",
            {"from": t // 1000, "to": (end - 1) // 1000},
            "charts",
        )
        last = None
        for c in data["candles"]:
            if not isinstance(c, dict):
                raise DataError(f"candle {str(c)[:80]}")
            ts = stamp_of(c.get("time"))
            if ts < SECONDS_MAX:
                raise DataError(f"candle time {ts} is not in epoch ms")
            if ts % step:
                raise DataError(f"candle time {ts} is not a whole {resolution}")
            if start <= ts < end:
                found[ts] = c
            last = ts if last is None else max(last, ts)
        if not data["more_candles"]:
            break
        nxt = last + step if last is not None else t + KRAKEN_PAGE * step
        if nxt <= t:
            raise DataError("candle paging made no progress")
        t = nxt
    return found


def kraken_volume(candle: dict[str, Any]) -> float:
    return float(num(candle.get("volume")))


def kraken_candles(tick: str, with_volume: bool) -> Callable[[Ctx, str, int, int], list[str]]:  # noqa: FBT001 -- Preserve the deployed positional flag ABI.
    cols = (
        ("open", "high", "low", "close", "volume")
        if with_volume
        else ("open", "high", "low", "close")
    )

    def fetch(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
        """1m candles of [start, end) (trade with volume; mark and spot without: theirs is always
        0).
        """
        found = kraken_candles_of(ctx, tick, symbol, "1m", MIN, start, end)
        return [",".join([str(ts)] + [num(found[ts].get(k)) for k in cols]) for ts in sorted(found)]

    return fetch


def kraken_analytics(
    kind: str,
    interval: int,
    ohlc: bool,  # noqa: FBT001 -- Preserve the deployed positional flag ABI.
) -> Callable[[Ctx, str, int, int], list[str]]:
    step = interval * 1000

    def fetch(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
        """Analytics buckets of [start, end). `since` and `to` (inclusive) are epoch SECONDS, and
        so are the
        answer's timestamps (written as ms). A call covers at most KRAKEN_PAGE buckets from
        `since` on and
        more says that buckets follow: the next call starts after the last bucket; an empty
        window with more
        (the time before the data begins) steps `since` forward by KRAKEN_PAGE intervals.
        """
        found: dict[int, str] = {}
        since, to = ceil_to(start, step) // 1000, (end - 1) // 1000
        while since <= to:
            params = {"since": since, "interval": interval, "to": to}
            res = kraken_get(ctx, f"/api/charts/v1/analytics/{symbol}/{kind}", params, "analytics")[
                "result"
            ]
            stamps, values = res["timestamp"], res["data"]
            if not isinstance(values, list) or len(values) != len(stamps):
                raise DataError(f"{kind}: {len(stamps)} timestamps and data of another length")
            last = None
            for raw_sec, value in zip(stamps, values, strict=False):
                sec = stamp_of(raw_sec)
                if sec >= SECONDS_MAX:
                    raise DataError(f"{kind} time {sec} is not in epoch seconds")
                ts = sec * 1000
                if ts % step:
                    raise DataError(f"{kind} time {ts} is not a whole {interval} s")
                if ohlc and (not isinstance(value, list) or len(value) != OHLC_FIELDS):
                    raise DataError(f"{kind} bucket {str(value)[:80]}")
                if start <= ts < end:
                    found[ts] = ",".join([str(ts)] + [num(v) for v in (value if ohlc else [value])])
                last = sec if last is None else max(last, sec)
            if not res["more"]:
                break
            nxt = last + interval if last is not None else since + KRAKEN_PAGE * interval
            if nxt <= since:
                raise DataError(f"{kind} paging made no progress")
            since = nxt
        return lines_of(found)

    return fetch


def kraken_funding_rows(ctx: Ctx, symbol: str) -> dict[int, str]:
    """Every funding row Kraken serves for a symbol, from one call (historical-funding-rates has no
    paging
    and no time filter): {funding_time_ms: csv line}, the rates kept as Kraken wrote them. A
    symbol Kraken
    calls invalid raises NoData.
    """
    try:
        data = kraken_get(
            ctx,
            "/derivatives/api/v3/historical-funding-rates",
            {"symbol": symbol},
            "rest",
            exact=True,
        )
    except ApiError as exc:
        if (
            "symbol" in exc.code.lower()
        ):  # "invalidArgument: symbol", "11: Argument invalid: symbol"
            raise NoData(f"{symbol}: {exc.code}") from None
        raise
    rates = data.get("rates")
    if not isinstance(rates, list):
        raise DataError("funding answer has no rates list")
    found: dict[int, str] = {}
    for r in rates:
        if not isinstance(r, dict):
            raise DataError(f"funding row {str(r)[:80]}")
        ts = iso_ms(r.get("timestamp"))
        if ts % HOUR:
            raise DataError(f"funding time {ts} is not a whole hour")
        found[ts] = f"{ts},{num(r.get('fundingRate'))},{num(r.get('relativeFundingRate'))}"
    return found


def kraken_funding(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
    """funding_1h of [start, end): a symbol's rows are read once a run (its files lie side by side
    in the
    manifest; the last two symbols are kept), so its month and day files cost one call together.
    """
    with ctx.lock:
        got = ctx.kraken_funding.get(symbol)
    if got is None:
        try:
            got = kraken_funding_rows(ctx, symbol)
        except NoData as exc:
            got = exc
        with ctx.lock:
            ctx.kraken_funding[symbol] = got
            while len(ctx.kraken_funding) > KRAKEN_FUNDING_CACHE:
                ctx.kraken_funding.pop(next(iter(ctx.kraken_funding)))
    if isinstance(got, NoData):
        raise NoData(str(got))
    return [got[ts] for ts in sorted(got) if start <= ts < end]


KRAKEN_CANDLE_HEADER = "open_time_ms,open,high,low,close"
KRAKEN_DATASETS = (  # funding first: Kraken serves about one year of it (kr-design U-KR-14)
    RestDs(
        "kraken",
        "funding_1h",
        "funding-1h",
        "funding_time_ms,funding_rate_abs,funding_rate_rel",
        daily_units=True,
        fetch=kraken_funding,
        api="kraken",
    ),
    RestDs(
        "kraken",
        "klines_1m",
        "1m",
        KRAKEN_CANDLE_HEADER + ",volume",
        daily_units=True,
        fetch=kraken_candles("trade", with_volume=True),
        api="kraken",
    ),
    RestDs(
        "kraken",
        "oi_5m",
        "oi-5m",
        "timestamp_ms,oi_open,oi_high,oi_low,oi_close",
        daily_units=True,
        fetch=kraken_analytics("open-interest", 300, ohlc=True),
        api="kraken",
    ),
    RestDs(
        "kraken",
        "liqvol_1h",
        "liqvol-1h",
        "timestamp_ms,liquidation_volume",
        daily_units=True,
        fetch=kraken_analytics("liquidation-volume", 3600, ohlc=False),
        api="kraken",
    ),
    RestDs(
        "kraken",
        "liqvol_1m",
        "liqvol-1m",
        "timestamp_ms,liquidation_volume",
        daily_units=True,
        fetch=kraken_analytics("liquidation-volume", 60, ohlc=False),
        api="kraken",
    ),
    RestDs(
        "kraken",
        "mark_1m",
        "mark-1m",
        KRAKEN_CANDLE_HEADER,
        daily_units=True,
        fetch=kraken_candles("mark", with_volume=False),
        api="kraken",
    ),
    RestDs(
        "kraken",
        "index_1m",
        "index-1m",
        KRAKEN_CANDLE_HEADER,
        daily_units=True,
        fetch=kraken_candles("spot", with_volume=False),
        api="kraken",
    ),
)


def kraken_instruments(ctx: Ctx, expired: bool) -> list[Any]:  # noqa: FBT001 -- Preserve the deployed positional flag ABI.
    data = kraken_get(
        ctx, "/derivatives/api/v3/instruments", {"expired": "true"} if expired else {}, "rest"
    )
    rows = data.get("instruments")
    if not isinstance(rows, list):
        raise DataError("instruments answer has no instruments list")
    return rows


def kraken_top(ctx: Ctx, universe: dict[str, Any]) -> list[str]:
    """The KRAKEN_TOP live crypto PF_ with the largest 24 h volume in USD (tickers volumeQuote)."""
    tickers = kraken_get(ctx, "/derivatives/api/v3/tickers", {}, "rest").get("tickers")
    if not isinstance(tickers, list):
        raise DataError("tickers answer has no tickers list")
    volume: dict[str, float] = {}
    for t in tickers:
        symbol = t.get("symbol") if isinstance(t, dict) else None
        entry = universe.get(symbol) if isinstance(symbol, str) else None
        if entry and entry.get("status") == "live" and entry.get("category") in KRAKEN_CRYPTO:
            volume[cast("str", symbol)] = to_float(t.get("volumeQuote"))
    return sorted(volume, key=lambda s: (-volume[s], s))[:KRAKEN_TOP]


def kraken_cut(ctx: Ctx, symbol: str, entry: dict[str, Any]) -> int | None:
    """Where a delisted symbol's data ends (exclusive, ms): its last funding row + 1 h, else the
    minute
    after its last minute with volume (the last daily candle with volume, then that day's
    minutes); -1
    when it never traded; None when the probe failed (asked again next run). Kraken keeps
    serving flat
    zero-volume candles after a delisting, so the end of the candles says nothing.
    """
    try:
        try:
            rows = kraken_funding_rows(ctx, symbol)
        except NoData:
            rows = {}
        if rows:
            return max(rows) + HOUR
        days = kraken_candles_of(
            ctx,
            "trade",
            symbol,
            "1d",
            DAY,
            day_start(int(entry["opening"])),
            day_start(now_ms()) + DAY,
        )
        traded = [ts for ts, c in days.items() if kraken_volume(c) > 0]
        if not traded:
            return -1
        day = max(traded)
        minutes = kraken_candles_of(ctx, "trade", symbol, "1m", MIN, day, day + DAY)
        traded = [ts for ts, c in minutes.items() if kraken_volume(c) > 0]
        return (max(traded) if traded else day + DAY - MIN) + MIN
    except (ApiError, DataError, KeyError, TypeError, ValueError) as exc:
        log.warning("kraken %s: delisting cut not found: %s", symbol, exc)
        return None


def kraken_universe(ctx: Ctx) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- Keep the original atomic archive/recovery boundary.
    """Every PF_ linear perpetual, live and delisted (?expired=true), with its listing time,
    category,
    top flag (once set it stays: the symbol's 1m history is then kept up) and, when delisted,
    its cut. A
    live contract wins over an expired one of the same name. Kept in
    manifests/kraken-universe.json; the
    raw instrument lists of the day go to kraken/instruments/ALL/.
    """
    path = mfile("kraken", "universe", ".json")
    old = load_json(path)
    old = old if isinstance(old, dict) else {}
    found: dict[str, dict[str, Any]] = {}
    for label, expired in (("live", False), ("expired", True)):
        rows = kraken_instruments(ctx, expired)
        save_snapshot("kraken", label, rows)
        for r in rows:
            symbol = r.get("symbol") if isinstance(r, dict) else None
            if (
                not isinstance(symbol, str)
                or not symbol.startswith("PF_")
                or r.get("type") != "flexible_futures"
            ):
                continue
            if not KRAKEN_SYMBOL_RE.fullmatch(symbol):
                log.warning("kraken: symbol %r refused (unexpected shape)", symbol)
                continue
            try:
                opening = iso_ms(r.get("openingDate"))
            except DataError as exc:
                log.warning("kraken %s: refused (openingDate %s)", symbol, exc)
                continue
            gone = expired or r.get("isExpired") is True
            entry: dict[str, Any] = {
                "status": "delisted" if gone else "live",
                "opening": opening,
                "category": str(r.get("category") or ""),
            }
            prev = found.get(symbol)
            if prev is None or (prev["status"] == "delisted" and not gone):
                found[symbol] = entry
            elif gone and prev["status"] == "delisted":
                prev["opening"] = min(prev["opening"], opening)
    universe: dict[str, dict[str, Any]] = {}
    for symbol, entry in found.items():
        prev = cast("dict[str, Any]", old.get(symbol)) if isinstance(old.get(symbol), dict) else {}
        entry["top"] = prev.get("top") is True
        if entry["status"] == "delisted":
            cut = prev.get("cut") if prev.get("status") == "delisted" else None
            entry["cut"] = cut if isinstance(cut, int) else None
        universe[symbol] = entry
    for symbol, old_entry in old.items():
        if (
            symbol not in universe
            and isinstance(old_entry, dict)
            and KRAKEN_SYMBOL_RE.fullmatch(symbol)
        ):
            prev = dict(old_entry)
            if prev.get("status") != "delisted":
                prev |= {"status": "delisted", "cut": None}
                log.warning(
                    "kraken %s: in neither instrument list any more; treated as delisted", symbol
                )
            universe[symbol] = prev
    try:
        top = kraken_top(ctx, universe)
    except (ApiError, DataError) as exc:
        if not any(e.get("top") for e in universe.values()):
            raise
        log.warning("kraken: tickers not read (%s); the top set stays as it was", exc)
        top = []
    for symbol in top:
        if not universe[symbol].get("top"):
            universe[symbol]["top"] = True
            log.info(
                (
                    "kraken %s: in the top set (mark, index and 1m liquidation volume "
                    "from its listing on)"
                ),
                symbol,
            )
    need = sorted(
        s
        for s, e in universe.items()
        if e.get("status") == "delisted" and not isinstance(e.get("cut"), int)
    )
    for symbol in need:
        universe[symbol]["cut"] = kraken_cut(ctx, symbol, universe[symbol])
    write_atomic(path, dump_json(universe))
    live = sum(e.get("status") == "live" for e in universe.values())
    log.info(
        (
            "kraken universe: %d PF_ perpetuals (%d live, %d delisted), %d cry"
            "pto, %d in the top set, %d cuts probed"
        ),
        len(universe),
        live,
        len(universe) - live,
        sum(e.get("category") in KRAKEN_CRYPTO for e in universe.values()),
        sum(e.get("top") is True for e in universe.values()),
        len(need),
    )
    return universe


def kraken_since(today: int) -> int:
    """The day of the first Kraken plan (manifests/kraken-state.json, written once): liquidation
    volume at
    1m for crypto PF_ outside the top set starts there, or at the symbol's listing day when that
    is later.
    The state's other keys (kraken_rps_cap) are kept.
    """
    state = kraken_state()
    if isinstance(state.get("liq1m_from"), int):
        return cast("int", state["liq1m_from"])
    write_atomic(
        mfile("kraken", "state", ".json"), dump_json(state | {"liq1m_from": today, "at": utc_now()})
    )
    return today


def kraken_plans(universe: dict[str, Any], now: int, since: int) -> dict[str, list[dict[str, Any]]]:
    """Every file of every dataset, each row tagged with its stage: "live", or "delisted" (fetched
    after
    every live file, and only once its cut is known).
    """
    today = day_start(now)
    plans: dict[str, list[dict[str, Any]]] = {ds.name: [] for ds in KRAKEN_DATASETS}
    for symbol in sorted(universe):
        entry = universe[symbol]
        opening = entry.get("opening")
        if not isinstance(opening, int) or not KRAKEN_SYMBOL_RE.fullmatch(symbol):
            continue
        stage, end = "live", today
        if entry.get("status") != "live":
            cut = entry.get("cut")
            if not isinstance(cut, int) or cut < 0:
                continue
            stage, end = "delisted", min(today, cut)
        first = day_start(opening)
        crypto = entry.get("category") in KRAKEN_CRYPTO
        top = crypto and entry.get("top") is True
        starts = {
            "funding_1h": max(first, KRAKEN_FUNDING_FROM),
            "klines_1m": first if crypto else None,
            "oi_5m": max(first, KRAKEN_OI_FROM) if crypto else None,
            "liqvol_1h": first if crypto and not top else None,
            "liqvol_1m": (first if top else max(first, since)) if crypto else None,
            "mark_1m": first if top else None,
            "index_1m": first if top or symbol in KRAKEN_INDEX_EXTRA else None,
        }
        for ds in KRAKEN_DATASETS:
            if starts[ds.name] is not None:
                plans[ds.name] += [
                    u | {"stage": stage}
                    for u in plan_units(ds, symbol, cast("int", starts[ds.name]), end, today)
                ]
    return plans


# dataset: (time one request covers, 0: one request a symbol; gzip bytes a row; row step)
KRAKEN_ESTIMATE = {
    "funding_1h": (0, 25, HOUR),
    "klines_1m": (KRAKEN_PAGE * MIN, 22, MIN),
    "oi_5m": (KRAKEN_PAGE * 5 * MIN, 22, 5 * MIN),
    "liqvol_1h": (KRAKEN_PAGE * HOUR, 8, HOUR),
    "liqvol_1m": (KRAKEN_PAGE * MIN, 6, MIN),
    "mark_1m": (KRAKEN_PAGE * MIN, 30, MIN),
    "index_1m": (KRAKEN_PAGE * MIN, 22, MIN),
}


def kraken_estimate(ds: RestDs, rows: list[dict[str, Any]], ledger: Ledger) -> dict[str, Any]:
    """Rough totals for `list`: requests by the pages the fetch walks, disk by rows."""
    window, row_bytes, step = KRAKEN_ESTIMATE[ds.name]
    todo = [r for r in rows if not ledger.get(r["key"])]
    if window:
        requests = sum(max(1, math.ceil((r["end"] - r["start"]) / window)) for r in todo)
    else:
        requests = len({r["symbol"] for r in todo})
    return {
        "files": len(rows),
        "files_to_do": len(todo),
        "delisted_files": sum(r.get("stage") == "delisted" for r in rows),
        "requests_to_do": requests,
        "hours_to_do": round(requests / KRAKEN_RPS / 3600, 1),
        "est_gb": round(sum((r["end"] - r["start"]) // step for r in rows) * row_bytes / 1e9, 2),
    }


def kraken_run(ctx: Ctx, mode: str) -> dict[str, Any]:
    names = [ds.name for ds in KRAKEN_DATASETS]
    plans = last_manifests("kraken", names) if mode == "fetch" else None
    if plans is None:
        try:
            universe = kraken_universe(ctx)
        except (ApiError, DataError) as exc:
            plans = last_manifests("kraken", names) if mode == "sync" else None
            if plans is None:
                raise
            log.warning(
                "kraken: universe refresh failed (%s); this sync works from the last manifests", exc
            )
        else:
            now = now_ms()
            plans = kraken_plans(universe, now, kraken_since(day_start(now)))
            for ds in KRAKEN_DATASETS:
                write_manifest(
                    "kraken",
                    ds.name,
                    plans[ds.name],
                    {"estimate": kraken_estimate(ds, plans[ds.name], Ledger("kraken", ds.name))},
                )
    if mode == "list":
        return {
            ds.name: load_json(mfile("kraken", ds.name, ".summary.json")) for ds in KRAKEN_DATASETS
        }
    counts: dict[str, dict[str, int]] = {ds.name: {} for ds in KRAKEN_DATASETS}
    for stage in KRAKEN_STAGES:
        for ds in KRAKEN_DATASETS:
            rows = [r for r in plans[ds.name] if r.get("stage", "live") == stage]
            for result, n in run_rest(ctx, ds, rows, KRAKEN_WORKERS).items():
                counts[ds.name][result] = counts[ds.name].get(result, 0) + n
    return counts


# ---------------------------------------------------------------- runs, sync and loop


VENUE_RUNS = {"bybit": bybit_run, "okx": okx_run, "kraken": kraken_run}


def run_venue(ctx: Ctx, venue: str, mode: str) -> bool:
    """One venue's list, fetch or sync; True when a fetch or sync pass ended without a failure
    (then
    manifests/<venue>.complete is written). Errors are logged, never raised: the other venues go
    on. A sync
    takes no new file after SYNC_BUDGET_S; a list or fetch has no budget.
    """
    began = CLOCK.mono()
    if mode == "sync":
        with ctx.lock:
            ctx.deadlines[venue] = began + SYNC_BUDGET_S
    try:
        counts = VENUE_RUNS[venue](ctx, mode)
    except Blocked as exc:
        log.error("%s: the venue refuses requests (%s); stopped until the next run", venue, exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        return False
    except Exception as exc:  # One venue failure must not stop the other or the loop.
        log.exception("%s %s failed: %s: %s", venue, mode, type(exc).__name__, exc)  # noqa: TRY401 -- Preserve the deployed exception log fields.
        return False
    if mode == "list":
        for name, summary in counts.items():
            line = (
                f"{venue} {name}: "
                f"{json.dumps(summary, sort_keys=True) if summary else 'no summary'}"
            )
            log.info(line)
            print(line)  # noqa: T201 -- Standalone CLI/self-check output.
        return True
    bad = {name: {k: v for k, v in c.items() if k not in GOOD} for name, c in counts.items()}
    bad = {name: c for name, c in bad.items() if c}
    log.info(
        "%s %s finished in %.0f s: %s; %d requests, %.2f GB",
        venue,
        mode,
        CLOCK.mono() - began,
        counts,
        ctx.requests.get(venue, 0),
        ctx.bytes.get(venue, 0) / 1e9,
    )
    if bad:
        log.warning("%s %s: not complete: %s (tried again next run)", venue, mode, bad)
        return False
    if not complete_mark(venue).exists():
        write_atomic(
            complete_mark(venue), f"{utc_now()} {json.dumps(counts, sort_keys=True)}\n".encode()
        )
        log.info("%s: complete (%s)", venue, complete_mark(venue).name)
    return True


def run_venues(venues: list[str], mode: str) -> dict[str, bool]:
    """The venues side by side (one thread each, one shared byte cap)."""
    ctx = Ctx()
    results: dict[str, bool] = {}
    threads = [
        threading.Thread(
            target=lambda v=v: results.__setitem__(v, run_venue(ctx, v, mode)), name=f"venue-{v}"
        )
        for v in venues
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def sync() -> dict[str, bool]:
    """Every enabled venue: a fresh listing (Bybit and Kraken universes, the last OKX days), then
    only the
    files not yet held (new days, a month to seal, anything an earlier run missed).
    """
    log.info("sync starts")
    return run_venues(enabled_venues(), "sync")


def loop(work_lock: TextIO) -> None:
    while True:
        delay = SYNC_RETRY_S
        fcntl.flock(work_lock, fcntl.LOCK_EX)  # waits while a fetch holds it
        try:
            write_pid(work_lock)
            if all(sync().values()):
                delay = SYNC_POLL_S
        except Exception as exc:  # The loop must survive a failed pass.  # noqa: BLE001 -- Keep the original loop recovery boundary.
            log.error("sync failed: %s: %s", type(exc).__name__, exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        finally:
            fcntl.flock(work_lock, fcntl.LOCK_UN)
        CLOCK.sleep(delay)


USAGE = (
    "usage: venues.py list <venue> | fetch <venue> [<venue>] | sync | "
    "loop   (venues: bybit, okx, kraken)"
)


def parse_args(argv: list[str]) -> tuple[str, list[str]]:
    if not argv:
        raise SystemExit(USAGE)
    cmd, rest = argv[0], argv[1:]
    if cmd in ("sync", "loop") and not rest:
        return cmd, []
    if cmd == "list" and len(rest) == 1 and rest[0] in VENUES:
        return cmd, rest
    if cmd == "fetch" and rest and all(v in VENUES for v in rest):
        return cmd, list(dict.fromkeys(rest))
    raise SystemExit(USAGE)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cmd, venues = parse_args(argv)
    ROOT.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(ROOT / "venues.log")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    try:
        if cmd == "loop":
            with (ROOT / ".venues-loop.lock").open("a", encoding="utf-8") as single:
                try:
                    fcntl.flock(single, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    log.error("another venues loop runs; exiting")  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
                    print("another venues loop runs (it holds .venues-loop.lock)")  # noqa: T201 -- Standalone CLI/self-check output.
                    return 0
                write_pid(single)
                log.info(
                    "loop started: sync now; byte cap %.0f B/s (0=unlimited); "
                    "complete poll %.0f s, incomplete retry %.0f s",
                    RATE_BYTES_S,
                    SYNC_POLL_S,
                    SYNC_RETRY_S,
                )
                with (ROOT / ".venues.lock").open("a", encoding="utf-8") as work:
                    loop(work)
            return 0
        with (ROOT / ".venues.lock").open("a", encoding="utf-8") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                log.error(  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
                    "another venues process runs (it holds .venues.lock); %s not started", cmd
                )
                print(  # noqa: T201 -- Standalone CLI/self-check output.
                    f"another venues process runs (it holds {ROOT / '.venues.lock'}); "
                    f"{cmd} not started"
                )
                return 0
            write_pid(lock)
            results = sync() if cmd == "sync" else run_venues(venues, cmd)
        print(  # noqa: T201 -- Standalone CLI/self-check output.
            " ".join(
                f"{v}: {'complete' if ok else 'NOT complete (see venues.log)'}"
                for v, ok in results.items()
            )
        )
        return 0 if all(results.values()) else 1
    finally:
        log.removeHandler(handler)
        handler.close()


if __name__ == "__main__":
    sys.exit(main())
