"""Binance USD-M aggTrades whole history and Deribit DVOL, on the USB history disk only.

Decisions HISTORY-ON-USB-20261127, HISTORY-FULL-ON-USB-20261127, HISTORY-ROLLING-YEARS-20261127 and
DATA-TOOLS-DESIGN-ANSWERS-20261127; design .cache/claude-85437152/data-tools-design-20261127/
HISTORY-DESIGN.md 2.2 and 3.1-3.4. Linux standalone, stdlib only: no credentials, no trading
imports. Binance ZIPs stay compressed; Deribit DVOL pages are immutable gzip JSON.

    python -I public_market_history.py loop  --config C --run-dir R
    python -I public_market_history.py check --config C [--run-dir R]

Config C (default /data/recorder/history.json) follows schema 1, the closed schema of
deploy/router/history_move.py; this tool reads root, run_dir, disk, floor, trades.binance.from and
mbit.archive, again at the start of every pass. --run-dir, when given, must be the config's
run_dir exactly (history_move reads only that one): another value exits 2 before anything is
created, for loop and check alike. check is read-only: it parses the config, runs
the history guard and prints its verdict (exit 0 even when the disk is absent, 2 when the config
is malformed); it creates nothing. loop first takes <run_dir>/archive.worker.lock (NVMe program
state), then runs the history guard (history_guard, copied verbatim from history_move.py, with
the move receipt) and waits while it fails: one log line per verdict change, a re-check every 5
minutes, never an exit and never a write. Only a passing guard admits work, and the guard runs
again before every write (each file, part file, chunk and its checkpoint, link, seal, state and
status file) and before every unlink; inside a pass no folder is ever created at or above the
root, so a disk that goes away mid-pass receives nothing on the device below its mount point,
and the loop then waits for the guard again. Logs go to stderr.

Universe, plan format 2 (owner PLAN_OWNER; marks, partial downloads, DVOL state, refusals and
status keep OWNER public-market-history-v1): the folder names of the S3 delimiter listings of
data/futures/um/{monthly,daily}/aggTrades/ (COIN-M and spot are never listed), classified with
the keyless fapi exchangeInfo (its sha256, size and time recorded in the plan). A name with "_" is
a dated contract (excluded); contractType PERPETUAL with quoteAsset and marginAsset USDT or USDC is
a crypto perpetual (included); TRADIFI_PERPETUAL is TradFi (excluded, DATA-TOOLS-DESIGN-ANSWERS
item 1); a dated contractType is excluded; any other contractType is reported and blocks only its
own symbol. A folder that exchangeInfo no longer lists keeps the class an earlier listing recorded
("recorded"); one never seen there is classified by name ("by-name": included when it ends in USDT
or USDC). Each symbol's evidence and the rule used are written in the plan, never silently.

Rows: per included symbol a monthly ZIP when published, dailies only for months without one, the
unpartitioned artifacts kept; out of scope (trades.binance.from and earliest_trade_year of
<root>/manifests/rolling/floor-year.json) rows are not planned; newest month first across all
symbols. Listings: one file per symbol under state/listings, re-listed daily while the symbol is
TRADING or PENDING_TRADING in exchangeInfo and monthly otherwise; folders and exchangeInfo daily.

Each batch first re-verifies every held file without a fresh seal (also of a blocked symbol, so
moved files are re-sealed in the first batch), then downloads missing rows newest first, at most
64 per batch, re-reading floor-year.json before each fetch and again right before a downloaded ZIP
is linked into place (a year rolled off meanwhile is never published). A refusal that belongs to
one file (missing or malformed .CHECKSUM, a held file that no longer matches a fresh one, a held
file of another size, a preserved partial, an HTTP 4xx other than 403, 418 and 429, a SHA/CRC
failure; a 403 or 5xx for that file after its retries while the provider answers another file's
.CHECKSUM;
a local OSError of that file such as EIO while the guard passes, not a full or read-only
filesystem) is recorded in state/aggTrades-refused.json and that row is skipped, not requested
again before the next traversal (newest row to oldest, across batches), so one stuck row never
stops every batch; a rate limit, a transport failure or an outage ends the pass instead. An
unresolved ZIP or an unknown contractType blocks new downloads of its own symbol only.
aggTrades-complete.json is written only when every row is held verified and nothing is refused
or blocked. A traversal that settled every row (held, or refused or blocked and reported) waits
an hour. Growth counters (design change ROLL-GROWTH-COUNTERS, read by history_move roll): every
ZIP and DVOL page that lands and every daily ZIP the prune deletes is counted, per UTC day, in
<root>/manifests/growth/archive.json {"schema": 1, "tool": "archive", "updated_ms", "days":
{YYYY-MM-DD: {steady_landed, steady_deleted, backfill_landed, backfill_deleted}}} (bytes, the last
62 days). A file is steady when its period (the day or month its name ends with; a DVOL page's
end_timestamp) ended within the config's rolling.growth_window_days before the day it lands (for a
deleted ZIP: the day it landed, its mtime), and after the move receipt's completed_ms (data older
than the counters is backfill whenever it lands; for a deleted ZIP: its month ended after it), else
backfill (a Spark part names no month: backfill). The file is rewritten atomically under the guard
when a pass ends, whatever ended it, and every 5 minutes while files land; a failing guard or write
keeps the counts, also for the next pass (pass_growth). Marks, partials, plan, state and status
files are not counted. The tool writes no hold (holds are for lab jobs only).
A DVOL refusal is reported and does not stop the aggTrades pass. FloorReached (free bytes below
int(share * total) + extra_bytes of the root's filesystem, f_bavail, checked per 1 MiB chunk) ends
the pass as deferred-floor, outages and shutdown end it too; nothing is deleted to make room. A
daily ZIP is deleted (with its mark, an owned partial and a mirror .ok mark) only once the monthly
ZIP of its symbol-month holds a sealed mark (decision DATA-TOOLS-DESIGN-ANSWERS item 2).
"""

from __future__ import annotations

import argparse
import contextlib
import contextvars
import datetime as dt
import email.utils
import errno
import fcntl
import gzip
import hashlib
import json
import logging
import math
import os
import re
import shutil
import signal
import ssl
import stat
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from dataclasses import asdict, dataclass, field
from http.client import HTTPException
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Protocol, TypeGuard, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Iterator

LOG = logging.getLogger("public-history")
LIST_URL = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
GET_URL = "https://data.binance.vision/"
DVOL_URL = "https://www.deribit.com/api/v2/public/get_volatility_index_data"
EXCHANGE_INFO_URL = "https://fapi.binance.com/fapi/v1/exchangeInfo"
HOSTS = {
    urllib.parse.urlsplit(url).netloc for url in (LIST_URL, GET_URL, DVOL_URL, EXCHANGE_INFO_URL)
}
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
OWNER = "public-market-history-v1"
PLAN_OWNER = "public-market-history-plan-v2"
PLAN_FORMAT = 2
CHUNK = 1024 * 1024
ZIP_BATCH_FILES = 64
SYMBOL = re.compile(r"[A-Z0-9_㐀-䶿一-鿿]+\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
SPARK_PART = re.compile(r"part-\d{5}-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}-c\d{3}\.zip\Z")
UNSORTED_MONTH = re.compile(r"(?P<symbol>[^/]+)-aggTrades-(?P<month>\d{4}-\d{2})-unsort\.zip\Z")
ARTIFACT_KINDS = frozenset({"spark-part", "unsorted-month"})
STOP = threading.Event()
HTTP_OK = 200
HTTP_PARTIAL = 206
HTTP_CLIENT = 400
HTTP_SERVER = 500
# A CDN/WAF refusal, an IP ban and a rate limit: an outage, not one bad file (see file_level;
# Batch.fetch makes a 403 or 5xx one file's refusal only while the provider answers another).
PASS_WIDE_HTTP = frozenset({403, 418, 429})
# An IP ban and a rate limit tell this caller to stop: they always end the pass (Batch.fetch).
RATE_LIMITED = frozenset({418, 429})
# A transport failure is never one file's fault: it ends the pass (Batch.fetch).
NETWORK_ERRORS = (urllib.error.URLError, TimeoutError, ConnectionError, ssl.SSLError, HTTPException)
# OSError numbers of the whole filesystem, the network or the process, never of one file: they
# end the pass, like an OSError without a number (Batch.fetch).
PASS_WIDE_ERRNOS = frozenset(
    {
        errno.ENOSPC,
        errno.EDQUOT,
        errno.EROFS,
        errno.ENETDOWN,
        errno.ENETUNREACH,
        errno.ENETRESET,
        errno.EHOSTDOWN,
        errno.EHOSTUNREACH,
        errno.EMFILE,
        errno.ENFILE,
        errno.ENOMEM,
    }
)
RETRIES = 6
KEY_PARTS = 7
SHA_FIELDS = 2
INTERVAL_ENDPOINTS = 2
DVOL_FIELDS = 5
DAY_MS = 86_400_000
DVOL_RESOLUTION = "1"  # Finest official public candle; the only one stored.
MONTHS_PER_YEAR = 12
MBIT = 1_000_000
BITS_PER_BYTE = 8
REPORT_LIST = 50

FOLDER_PREFIXES = ("data/futures/um/monthly/aggTrades/", "data/futures/um/daily/aggTrades/")
DAILY_FOLDER = "data/futures/um/daily/aggTrades"
QUOTES = frozenset({"USDT", "USDC"})
CRYPTO_TYPES = frozenset({"PERPETUAL"})
TRADFI_TYPES = frozenset({"TRADIFI_PERPETUAL"})
# Measured in the 2026-11-27 exchangeInfo: CURRENT_QUARTER, NEXT_QUARTER; the two monthly types are
# the documented enum values of the same field. Every dated symbol also carries "_" in its name.
DATED_TYPES = frozenset({"CURRENT_QUARTER", "NEXT_QUARTER", "CURRENT_MONTH", "NEXT_MONTH"})
LIVE_STATUSES = frozenset({"TRADING", "PENDING_TRADING"})
INCLUDED = "crypto-perpetual"
UNKNOWN = "unknown"
# Tokenized gold is TradFi on every venue (readme-answers Q-FV-3/30; decision 1 of
# DATA-TOOLS-DESIGN-ANSWERS-20261127 keeps metals out of the history; venues.py TOKENIZED_GOLD):
# exchangeInfo lists PAXGUSDT as a plain PERPETUAL, so the contract fields cannot tell (PR2
# integrated review, data-safety 1). Judged by the base coin before any other rule.
TOKENIZED_GOLD = frozenset({"XAUT", "PAXG"})
TOKENIZED_GOLD_RULE = "tokenized-gold"
RELIST_LIVE_MS = DAY_MS
RELIST_DELISTED_MS = 30 * DAY_MS
UNIVERSE_RULES = {
    "invalid-name": "a folder name outside the symbol grammar or with a leading _ (reported)",
    "dated-name": "a folder name with _ is a dated contract (excluded)",
    TOKENIZED_GOLD_RULE: (
        "a folder whose base coin (its name without the USDT or USDC quote) is XAUT or PAXG is"
        " tokenized gold, TradFi whatever its contractType (excluded, readme-answers Q-FV-3/30 and"
        " decision DATA-TOOLS-DESIGN-ANSWERS-20261127 item 1); the exchangeInfo fields or the"
        " recorded ones are kept as evidence"
    ),
    "exchangeInfo": (
        "fapi exchangeInfo contractType PERPETUAL with quoteAsset and marginAsset USDT or USDC is"
        " a crypto perpetual (included); TRADIFI_PERPETUAL is TradFi (excluded, decision"
        " DATA-TOOLS-DESIGN-ANSWERS-20261127 item 1); a dated contractType is excluded; another"
        " quote is excluded whatever the contractType; any other contractType with quoteAsset"
        " and marginAsset USDT or USDC is unknown and blocks only its symbol"
    ),
    "recorded": (
        "a folder exchangeInfo no longer lists keeps the contractType and assets an earlier"
        " listing of this tool recorded, and the exchangeInfo rule is applied to them"
    ),
    "by-name": (
        "a folder never seen in exchangeInfo by this tool is included when its name ends in USDT"
        " or USDC; a TradFi perpetual delisted before the first listing cannot be told apart"
        " from a crypto one by its name, so the name is the best recorded evidence"
    ),
}

CONFIG = "/data/recorder/history.json"
TOOL = "archive"  # this tool's key in history.json (mbit.archive) and the supervisor mode
WORKER_LOCK = f"{TOOL}.worker.lock"
FLOOR_YEAR = "manifests/rolling/floor-year.json"
STATE = "manifests/public-history"
PLAN_NAME = "aggTrades-plan.json"
COMPLETE_NAME = "aggTrades-complete.json"
REFUSED_NAME = "aggTrades-refused.json"
GUARD_RECHECK_S = 300.0
REFUSED_WAIT_S = 600.0
FLOOR_WAIT_S = 600.0
PAUSED_WAIT_S = 60.0
COMPLETE_WAIT_S = 3600.0
RUN_DIR_MODE = 0o700
MARK_SUFFIX = ".public-history.ok.json"
PART_SUFFIX = ".public-history.part"
MIRROR_MARK = ".ok"
DAILY_ZIP = re.compile(
    r"(?P<base>(?P<symbol>[^/]+)-aggTrades-(?P<month>\d{4}-\d{2})-\d{2}\.zip)"
    r"(?P<suffix>|\.public-history\.ok\.json|\.public-history\.part|\.public-history\.part\.json"
    r"|\.ok)\Z"
)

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
MIN_YEAR = 1970
MAX_YEAR = 9999


class PausedError(Exception):
    """A checkpoint is durable; resume when shutdown or contention has cleared."""


class RefusedError(Exception):
    """External data or existing history needs attention; never evict."""


class FloorYearError(RefusedError):
    """floor-year.json could not be read at a landing admission (Batch.in_floor): the pass ends,
    as when skipped() cannot read it before a fetch; never one file's refusal (fetch_one)."""


class FloorReached(Exception):  # noqa: N818 -- The design's name for the per-chunk floor stop.
    """Free space reached the history floor: the pass is deferred, nothing is deleted."""


class DiskWaitError(Exception):
    """The history guard failed: write nothing, wait for the disk."""


class ConfigError(Exception):
    """The config file is missing or does not follow schema 1."""


def utc_ms() -> int:
    return time.time_ns() // 1_000_000  # noqa: TID251 -- Standalone historical-data receive time only.


def monotonic_s() -> float:
    return time.monotonic()  # noqa: TID251 -- Standalone public-download pacing, no trading deadline.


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


def digest_of(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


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


# ---------------------------------------------------------------- growth counters
# Design change ROLL-GROWTH-COUNTERS (decision HISTORY-ROLLING-YEARS-20261127): every tool that
# writes the history root counts, per UTC day, the bytes of the data files it lands and deletes in
# <root>/manifests/growth/<tool>.json, and history_move.py roll forecasts from the steady counts.
# The GROWTH_* names, growth_* functions and the Growth class are copied verbatim into mirror.py,
# venues.py and public_market_history.py (history_move.py holds the reader part); a test keeps the
# copies AST-identical.
GROWTH_DIR = "manifests/growth"
GROWTH_SCHEMA = 1
GROWTH_KEYS = ("steady_landed", "steady_deleted", "backfill_landed", "backfill_deleted")
GROWTH_TOP = frozenset({"schema", "tool", "updated_ms", "days"})
GROWTH_KEEP_DAYS = 62
GROWTH_MAX_BYTES = 1 << 20
GROWTH_DAY_MS = 86_400_000
GROWTH_DAY_RE = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])")
GROWTH_FLUSH_MS = 300_000
# The date that ends a data file's name before its extension (or before Binance's -unsort): a
# day YYYY-MM-DD or a month YYYY-MM. A Spark part export names none.
GROWTH_DATE_RE = re.compile(
    r"(?<!\d)(\d{4})-(0[1-9]|1[0-2])(?:-(0[1-9]|[12]\d|3[01]))?(?=\.|-unsort\.)"
)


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


def growth_period_end(name: str) -> int | None:
    """The ms right after the period a data file covers, by the date that ends its name
    (GROWTH_DATE_RE: a day ends at the next 00:00 UTC, a month at the first day of the next one;
    an OKX file names a UTC+8 day or month, read as UTC: at most 8 hours late); None when the
    name holds no such date (a Spark part export): such a file counts as backfill."""
    found = list(GROWTH_DATE_RE.finditer(name))
    if not found:
        return None
    year, month, day = found[-1].groups()
    try:
        if day is None:
            end = dt.date(int(year) + int(month) // 12, int(month) % 12 + 1, 1)
        else:
            end = dt.date(int(year), int(month), int(day)) + dt.timedelta(days=1)
    except (ValueError, OverflowError):
        return None
    return (end - dt.date(1970, 1, 1)).days * GROWTH_DAY_MS


def growth_month_end(end_ms: int | None) -> int | None:
    """The ms right after the month of a period that ended at end_ms (growth_period_end): a daily
    file's month, a monthly file's own end; None when end_ms is None or that month ends beyond
    the calendar. Growth.deleted holds it against the move receipt."""
    if end_ms is None:
        return None
    try:
        last = dt.date(1970, 1, 1) + dt.timedelta(days=(end_ms - 1) // GROWTH_DAY_MS)
        end = dt.date(last.year + last.month // 12, last.month % 12 + 1, 1)
    except (ValueError, OverflowError):
        return None
    return (end - dt.date(1970, 1, 1)).days * GROWTH_DAY_MS


def growth_since(root: Path) -> int | None:
    """completed_ms of the complete move receipt <root>/manifests/move/receipt.json (written by
    history_move.py final or init): the data tools write the root only after it, so the counters
    start with it. None when the receipt is missing, unreadable, not complete or names no such
    time: a landing or a deletion then counts as backfill, never as growth."""
    data, problem = growth_read(root / "manifests" / "move" / "receipt.json")
    if problem or data is None:
        return None
    try:
        body = json.loads(data)
    except (ValueError, RecursionError):
        return None
    if not isinstance(body, dict) or body.get("status") != "complete":
        return None
    since = body.get("completed_ms")
    return since if type(since) is int and since >= 0 else None


def growth_mtime_ms(info: os.stat_result) -> int:
    """The landing time in ms of a data file by its stat: every tool writes a data file whole and
    renames or links it into place (its mtime is the end of that write), and history_move.py
    copies a file with its mtime; Growth.deleted classifies a deletion by it."""
    return info.st_mtime_ns // 1_000_000


def growth_kind(end_ms: int | None, at_ms: int, window_days: int, since_ms: int | None) -> str:
    """ "steady" when the period a file covers ended (end_ms) within window_days before the UTC day
    of at_ms (the day it landed) and after since_ms; else "backfill" (an unknown end or an unknown
    since_ms too)."""
    if end_ms is None or since_ms is None:
        return "backfill"
    day = at_ms - at_ms % GROWTH_DAY_MS
    return "steady" if end_ms > max(day - window_days * GROWTH_DAY_MS, since_ms) else "backfill"


class Growth:
    """The growth counters of one tool, <root>/manifests/growth/<tool>.json: {"schema": 1, "tool",
    "updated_ms", "days": {YYYY-MM-DD: {"steady_landed", "steady_deleted", "backfill_landed",
    "backfill_deleted"}}}, bytes per UTC day, the last GROWTH_KEEP_DAYS days. landed() and
    deleted() count one data file at the UTC day of the call, steady or backfill by growth_kind
    with the config's rolling.growth_window_days read then and the day the file landed (the call
    for landed(), the file's mtime for deleted()); a landing is steady only when its period also
    ended after the move receipt (growth_since), a deletion only when its month did
    (growth_month_end). flush() adds the counts to the file as it is on the disk (a restart
    loses nothing flushed) together with today's row, zero when
    nothing landed (the day is covered), atomically and with the guard's verdict read right
    before; a failing guard or a failed write keeps the counts for the next flush, and an
    unreadable or malformed file is logged and counted again from now. A count flushes by itself
    once the last flush is GROWTH_FLUSH_MS old; each tool also flushes at the end of every pass.
    Thread-safe; it never raises for the disk or the file."""

    def __init__(
        self,
        tool: str,
        root: Path,
        verdict: Callable[[], str],
        window_days: Callable[[], int],
        clock: Callable[[], int],
        warn: Callable[[str], None],
    ) -> None:
        self.tool = tool
        self.root = root
        self.verdict = verdict
        self.window_days = window_days
        self.clock = clock
        self.warn = warn
        self.lock = threading.Lock()
        self.pending: dict[str, list[int]] = {}
        self.flushed_ms = 0

    def path(self) -> Path:
        return self.root / GROWTH_DIR / f"{self.tool}.json"

    def landed(self, nbytes: int, end_ms: int | None, held: int = -1) -> None:
        """A data file of nbytes landed (verified and renamed into place); the held copy it
        replaced (held bytes, -1 for none: a re-published file) counts as deleted with the same
        kind, so a re-publication nets its size change. Steady only when its period also ended
        after the move receipt (growth_since): data older than the counters is backfill whenever
        it lands, so the first whole-history download (newest periods first, the last
        growth_window_days of every symbol within hours) never counts as growth."""
        at = self.clock()
        kind = growth_kind(end_ms, at, self.window_days(), growth_since(self.root))
        self.add(at, {f"{kind}_landed": nbytes, f"{kind}_deleted": held})

    def deleted(self, nbytes: int, end_ms: int | None, landed_ms: int) -> None:
        """A data file of nbytes was deleted by the tool (a daily file once its monthly landed),
        counted at the UTC day of the call. Backfill when its month (growth_month_end) ended at or
        before the move receipt (growth_since; no receipt: backfill too): a monthly of that month
        is backfill whenever it lands (landed()), so its dailies net out as backfill. Counted
        steady by their landing day, the dailies of such months that the move brought along,
        deleted when the first passes after the move land their monthlies, had no steady landing
        to net against and pulled steady growth low for up to growth_window_days (PR2 closing
        review). A daily of a month that ended after the receipt is steady or backfill by the
        window from the day it landed (landed_ms, its mtime: growth_mtime_ms), so one that landed
        steady is netted out as steady whenever it goes: by the day of the deletion, a daily of a
        month's first days that landed steady fell out of the window before its monthly landed
        and was netted as backfill (PR2 integrated review, contracts 4 and data-safety 5). Such a
        daily that landed before the receipt (copied by the move, which keeps its mtime, and
        never counted) is netted by its landing day too, so a steady monthly that covers days
        before the receipt is netted out by those dailies."""
        at = self.clock()
        month_end = growth_month_end(end_ms)
        since = growth_since(self.root)
        if month_end is None or since is None or month_end <= since:
            kind = "backfill"
        else:
            kind = growth_kind(end_ms, landed_ms, self.window_days(), 0)
        self.add(at, {f"{kind}_deleted": nbytes})

    def add(self, at: int, counts: dict[str, int]) -> None:
        """Add the counts (negative ones as 0) to the pending row of the UTC day of at; a flush
        follows once the last one is GROWTH_FLUSH_MS old."""
        with self.lock:
            row = self.pending.setdefault(growth_day(at), [0] * len(GROWTH_KEYS))
            for key, nbytes in counts.items():
                row[GROWTH_KEYS.index(key)] += max(nbytes, 0)
            due = at - self.flushed_ms >= GROWTH_FLUSH_MS
        if due:
            self.flush()

    def flush(self) -> bool:
        """Write the counts (see the class); True when they are on the disk."""
        with self.lock:
            now = self.clock()
            self.flushed_ms = now
            verdict = self.verdict()
            if verdict:
                self.warn(f"growth counters of {self.tool} kept for the next flush: {verdict}")
                return False
            path = self.path()
            days, problem = growth_load(path, self.tool)
            if problem:
                self.warn(f"growth counters {path} counted again from now: {problem}")
            body = self.merged(days, now)
            data = (json.dumps(body, sort_keys=True, separators=(",", ":")) + "\n").encode()
            try:
                self.write(path, data)
            except OSError as exc:
                self.warn(f"growth counters {path} kept for the next flush: {exc}")
                return False
            self.pending.clear()
            return True

    def merged(self, days: dict[str, dict[str, int]], now: int) -> dict[str, Any]:
        """The file's days plus the pending counts and today's row, the last GROWTH_KEEP_DAYS."""
        merged = {day: dict(row) for day, row in days.items()}
        today = (growth_day(now), [0] * len(GROWTH_KEYS))
        for day, counts in (*self.pending.items(), today):
            row = merged.setdefault(day, dict.fromkeys(GROWTH_KEYS, 0))
            for key, value in zip(GROWTH_KEYS, counts, strict=True):
                row[key] += value
        oldest = growth_day(now - (GROWTH_KEEP_DAYS - 1) * GROWTH_DAY_MS)
        kept = {day: merged[day] for day in sorted(merged) if day >= oldest}
        return {"schema": GROWTH_SCHEMA, "tool": self.tool, "updated_ms": now, "days": kept}

    def write(self, path: Path, data: bytes) -> None:
        """A temporary file in the folder, fsync, rename and a folder fsync; the folders manifests
        and manifests/growth are made strictly below the root, never the root itself."""
        for folder in (self.root / "manifests", path.parent):
            with contextlib.suppress(FileExistsError):
                folder.mkdir(mode=0o755)
        temporary = path.with_name(f".{path.name}.tmp")
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = os.open(temporary, flags, 0o644)
        try:
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view) :]
            os.fsync(fd)
        finally:
            os.close(fd)
        temporary.replace(path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


# ---------------------------------------------------------------- files


def fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


WRITE_ROOT: contextvars.ContextVar[Path | None] = contextvars.ContextVar(
    "public_history_write_root", default=None
)


@contextlib.contextmanager
def fenced(root: Path) -> Iterator[None]:
    """A pass creates folders only strictly below its existing root (HISTORY-ON-USB): one_pass
    runs inside this fence, so no write path can rebuild the root on the device below the mount."""
    token = WRITE_ROOT.set(root)
    try:
        yield
    finally:
        WRITE_ROOT.reset(token)


def mkdir(path: Path) -> None:
    """Durably create every new ancestor, including after a power-cut restart. Inside a fenced
    pass only folders strictly below the existing root: a path outside it is refused and a
    missing root (the history disk went away) is DiskWaitError, with nothing created."""
    root = WRITE_ROOT.get()
    if root is not None and not path.is_relative_to(root):
        raise RefusedError(f"folder outside the history root refused: {path}")
    missing: list[Path] = []
    current = path
    while not current.exists():
        if root is not None and current == root:
            raise DiskWaitError(f"root-missing: {root}; no folder is created")
        missing.append(current)
        current = current.parent
    for folder in reversed(missing):
        folder.mkdir(exist_ok=True)
        fsync_dir(folder.parent)


def publish(path: Path, body: bytes, *, replace: bool = False) -> None:
    mkdir(path.parent)
    if path.is_symlink():
        raise RefusedError(f"symlink publication refused: {path}")
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".history-", delete=False) as handle:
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
        if replace:
            temporary.replace(path)
        else:
            try:
                os.link(temporary, path)
            except FileExistsError:
                if path.read_bytes() != body:
                    raise RefusedError(f"immutable history differs, preserved: {path}") from None
        fsync_dir(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path: Path) -> dict[str, Any]:
    try:
        return obj(json.loads(path.read_bytes()))
    except (ValueError, OSError) as exc:
        raise RefusedError(f"unreadable checkpoint {path}: {exc}") from exc


def heavy_allowed() -> None:
    if STOP.is_set():
        raise PausedError("shutdown requested")


def admit_all() -> None:
    """The default write admission of the helpers; a pass passes its history guard instead."""


@dataclass(frozen=True)
class Floor:
    """The free-space floor of the root's filesystem: int(share * total) + extra_bytes bytes,
    counted against f_bavail (shutil.disk_usage free), the rule of history.json floor."""

    share: float
    extra_bytes: int

    @classmethod
    def of(cls, cfg: dict[str, Any]) -> Floor:
        return cls(cfg["floor"]["share"], int(cfg["floor"]["extra_bytes"]))

    def bytes_for(self, total: int) -> int:
        return int(total * self.share) + self.extra_bytes

    def space(self, root: Path, needed: int) -> dict[str, int]:
        """Report only (never a refusal): free, total, floor, needed and the shortfall."""
        usage = shutil.disk_usage(root)
        floor = self.bytes_for(usage.total)
        room = max(0, usage.free - floor)
        return {
            "free": usage.free,
            "total": usage.total,
            "floor": floor,
            "needed": needed,
            "room": room,
            "shortfall": max(0, needed - room),
        }

    def check(self, root: Path, additional: int) -> None:
        usage = shutil.disk_usage(root)
        floor = self.bytes_for(usage.total)
        if additional < 0 or usage.free - additional < floor:
            raise FloorReached(
                f"free={usage.free}, next={additional}, floor={floor}: deferred, nothing deleted"
            )


DEFAULT_FLOOR = Floor(0, 50 * 10**9)  # history.json floor of the history disk


class Response(Protocol):
    status: int
    headers: Any

    def read(self, amount: int = -1) -> bytes: ...
    def close(self) -> None: ...
    def geturl(self) -> str: ...


class Digest(Protocol):
    def update(self, data: bytes) -> None: ...
    def hexdigest(self) -> str: ...


class HTTP(Protocol):
    def open(self, url: str, headers: dict[str, str] | None = None) -> Response: ...
    def small(self, url: str) -> bytes: ...


def retry_after(value: str | None, at_ms: int) -> float:
    if value:
        try:
            seconds = float(value)
            if math.isfinite(seconds):
                return max(0.0, seconds)
        except ValueError:
            with contextlib.suppress(ValueError, TypeError, OverflowError):
                return max(0.0, email.utils.parsedate_to_datetime(value).timestamp() - at_ms / 1000)
    return 600.0


def wait(seconds: float) -> None:
    end = monotonic_s() + seconds
    while not STOP.is_set() and (remaining := end - monotonic_s()) > 0:
        STOP.wait(min(remaining, 1.0))
    if STOP.is_set():
        raise PausedError("shutdown requested")


class PublicHTTP:
    """Single caller, one request/second; bounded retries and provider cooldowns."""

    def __init__(self) -> None:
        self.next_at = 0.0

    def open(self, url: str, headers: dict[str, str] | None = None) -> Response:
        split = urllib.parse.urlsplit(url)
        if split.scheme != "https" or split.netloc not in HOSTS:
            raise RefusedError("fixed official public HTTPS host required")
        heavy_request = split.path.endswith((".zip", "/get_volatility_index_data"))
        for attempt in range(RETRIES):
            wait(max(0.0, self.next_at - monotonic_s()))
            if heavy_request:
                heavy_allowed()
            self.next_at = monotonic_s() + 1.0
            request = urllib.request.Request(  # noqa: S310 -- Fixed HTTPS hosts checked above.
                url, headers={"User-Agent": "trader-vps-public-history/1", **(headers or {})}
            )
            try:
                response: Response = urllib.request.urlopen(request, timeout=30)  # noqa: S310 -- Fixed official HTTPS hosts.
                actual_url = urllib.parse.urlsplit(response.geturl())
                if actual_url.scheme != "https" or actual_url.netloc not in HOSTS:
                    response.close()
                    raise RefusedError("unexpected public redirect")
            except urllib.error.HTTPError as exc:
                if exc.code not in {403, 418, 429, 500, 502, 503, 504}:
                    raise
                delay = retry_after(exc.headers.get("Retry-After"), utc_ms())
                self.next_at = monotonic_s() + max(delay, 2.0**attempt)
                exc.close()
                if attempt == RETRIES - 1:
                    raise
            except (TimeoutError, urllib.error.URLError):
                if attempt == RETRIES - 1:
                    raise
                self.next_at = monotonic_s() + 2.0**attempt
            else:
                return response
        raise AssertionError("bounded retry exhausted")

    def small(self, url: str) -> bytes:
        response = self.open(url)
        try:
            if response.status != HTTP_OK:
                raise RefusedError(f"unexpected HTTP status {response.status}")
            body = response.read(16 * CHUNK + 1)
            if len(body) > 16 * CHUNK:
                raise RefusedError("metadata response exceeds 16 MiB")
            return body
        finally:
            response.close()


# ---------------------------------------------------------------- archives


@dataclass(frozen=True)
class Archive:
    key: str
    size: int
    modified: str
    etag: str

    def identity(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def symbol(self) -> str:
        return self.key.split("/")[5]

    @property
    def kind(self) -> str:
        if SPARK_PART.fullmatch(Path(self.key).name):
            return "spark-part"
        parts = self.key.split("/")
        unsorted = UNSORTED_MONTH.fullmatch(parts[-1])
        if parts[3] == "daily" and unsorted and unsorted["symbol"] == parts[5]:
            return "unsorted-month"
        return parts[3]

    @property
    def month(self) -> str | None:
        if self.kind in ARTIFACT_KINDS:
            return None
        return self.key.rsplit("-aggTrades-", 1)[1][:7]

    @property
    def label_month(self) -> str | None:
        """The dated month, or the month a -unsort export names; None for a Spark part."""
        if self.kind == "unsorted-month":
            found = UNSORTED_MONTH.fullmatch(Path(self.key).name)
            return found["month"] if found else None
        return self.month


def archive(value: object, symbols: Collection[str]) -> Archive:
    row = obj(value)
    key = row.get("key")
    if not isinstance(key, str):
        raise RefusedError("archive key required")
    parts = key.split("/")
    if len(parts) != KEY_PARTS or parts[:3] != ["data", "futures", "um"]:
        raise RefusedError("invalid USD-M archive key")
    period, dataset, symbol, filename = parts[3:]
    if period not in {"monthly", "daily"} or dataset != "aggTrades" or symbol not in symbols:
        raise RefusedError("archive outside the planned aggTrades symbols")
    if SPARK_PART.fullmatch(filename) is None:
        unsorted = UNSORTED_MONTH.fullmatch(filename)
        if period == "daily" and unsorted and unsorted["symbol"] == symbol:
            # This measured export's month is a name, not dated coverage.
            validate_archive_date(f"{symbol}-aggTrades-{unsorted['month']}.zip", "monthly", symbol)
        else:
            validate_archive_date(filename, period, symbol)
    size = uint(row.get("size"))
    if not size or not isinstance(row.get("modified"), str) or not isinstance(row.get("etag"), str):
        raise RefusedError("archive size/version required")
    if (
        not row["modified"]
        or not row["etag"]
        or any(character in row["etag"] for character in ("\r", "\n"))
    ):
        raise RefusedError("nonempty archive source version required")
    return Archive(key, size, row["modified"], row["etag"])


def validate_archive_date(filename: str, period: str, symbol: str) -> None:
    date = filename.removeprefix(f"{symbol}-aggTrades-").removesuffix(".zip")
    try:
        parsed = dt.datetime.strptime(date, "%Y-%m" if period == "monthly" else "%Y-%m-%d").replace(
            tzinfo=dt.UTC
        )
    except ValueError as exc:
        raise RefusedError("invalid archive date") from exc
    expected = parsed.strftime("%Y-%m" if period == "monthly" else "%Y-%m-%d")
    if filename != f"{symbol}-aggTrades-{expected}.zip":
        raise RefusedError("invalid archive filename")


def listing_xml(body: bytes) -> ET.Element:
    if b"\x00" in body or b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
        raise RefusedError("S3 listing XML declarations refused")
    return ET.fromstring(body)  # noqa: S314 -- Bounded public metadata; DTD/entity declarations rejected above.


def next_marker(root: ET.Element, page: list[str], marker: str) -> str | None:
    """None at the last page; else the advancing S3 marker."""
    truncated = root.findtext(f"{NS}IsTruncated")
    if truncated == "false":
        return None
    if truncated != "true" or not page:
        raise RefusedError("S3 pagination missing terminal/progress contract")
    following = root.findtext(f"{NS}NextMarker") or max(page)
    if following <= marker:
        raise RefusedError("S3 pagination did not advance")
    return following


def list_prefix(http: HTTP, prefix: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    marker = ""
    seen: set[str] = set()
    while True:
        query = {"prefix": prefix, "max-keys": "1000"}
        if marker:
            query["marker"] = marker
        root = listing_xml(http.small(LIST_URL + "?" + urllib.parse.urlencode(query)))
        page: list[str] = []
        for item in root.findall(f"{NS}Contents"):
            key = item.findtext(f"{NS}Key", "")
            if not key.startswith(prefix) or key in seen or key <= marker:
                raise RefusedError("S3 listing key escaped prefix, repeated or rolled back")
            seen.add(key)
            page.append(key)
            if key.endswith(".zip"):
                rows.append(
                    {
                        "key": key,
                        "size": int(item.findtext(f"{NS}Size", "-1")),
                        "modified": item.findtext(f"{NS}LastModified", ""),
                        "etag": item.findtext(f"{NS}ETag", ""),
                    }
                )
        following = next_marker(root, page, marker)
        if following is None:
            return rows
        marker = following


def list_folders(http: HTTP, prefix: str) -> list[str]:
    """The folder names (S3 common prefixes) directly below prefix, every page."""
    names: list[str] = []
    marker = ""
    seen: set[str] = set()
    while True:
        query = {"prefix": prefix, "delimiter": "/", "max-keys": "1000"}
        if marker:
            query["marker"] = marker
        root = listing_xml(http.small(LIST_URL + "?" + urllib.parse.urlencode(query)))
        page: list[str] = []
        for item in root.findall(f"{NS}CommonPrefixes"):
            value = item.findtext(f"{NS}Prefix", "")
            if (
                not value.startswith(prefix)
                or not value.endswith("/")
                or value in seen
                or value <= marker
            ):
                raise RefusedError("S3 folder listing escaped prefix, repeated or rolled back")
            seen.add(value)
            page.append(value)
            names.append(value[len(prefix) : -1])
        page.extend(item.findtext(f"{NS}Key", "") for item in root.findall(f"{NS}Contents"))
        following = next_marker(root, page, marker)
        if following is None:
            return names
        marker = following


def noncanonical_zip(row: dict[str, Any], reason: str) -> dict[str, Any]:
    if not isinstance(row.get("key"), str):
        raise RefusedError("noncanonical ZIP key required")
    uint(row.get("size"))  # S3 can list zero-byte placeholders; account for them too.
    if any(not isinstance(row.get(field), str) or not row[field] for field in ("modified", "etag")):
        raise RefusedError("noncanonical ZIP source version required")
    return {
        **row,
        "classification": "spark-part"
        if SPARK_PART.fullmatch(Path(row["key"]).name)
        else "unknown-zip",
        "disposition": "unresolved-coverage",
        "reason": reason,
    }


def artifact_rows(rows: list[Archive]) -> list[dict[str, Any]]:
    return [
        {**row.identity(), "classification": f"unpartitioned-{row.kind}", "dated_coverage": False}
        for row in rows
        if row.kind in ARTIFACT_KINDS
    ]


def select_rows(rows: list[Archive]) -> list[Archive]:
    """A monthly ZIP when published, dailies only for months without one, artifacts kept."""
    monthly = {(row.symbol, row.month) for row in rows if row.kind == "monthly"}
    return [
        row
        for row in rows
        if row.kind == "monthly"
        or row.kind in ARTIFACT_KINDS
        or (row.symbol, row.month) not in monthly
    ]


def newest_first(row: Archive) -> tuple[int, str]:
    month = row.label_month
    rank = -(int(month[:4]) * MONTHS_PER_YEAR + int(month[5:7])) if month else 0
    return rank, row.key


def in_scope(row: Archive, first_month: str | None) -> bool:
    """Out of scope only when its (label) month is before the first planned month; a Spark part
    names no month, so it is kept (it cannot be called older without guessing)."""
    month = row.label_month
    return first_month is None or month is None or month >= first_month


# ---------------------------------------------------------------- universe


def exchange_info(http: HTTP) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """The fapi exchangeInfo symbols with their class fields, and the evidence of the read."""
    body = http.small(EXCHANGE_INFO_URL)
    try:
        value = obj(json.loads(body))
    except ValueError as exc:
        raise RefusedError(f"exchangeInfo is not JSON: {exc}") from exc
    rows = value.get("symbols")
    if not isinstance(rows, list):
        raise RefusedError("exchangeInfo symbols list required")
    catalogue: dict[str, dict[str, Any]] = {}
    for item in rows:
        row = obj(item)
        name = row.get("symbol")
        if not isinstance(name, str) or name in catalogue:
            raise RefusedError("exchangeInfo symbol names must be unique strings")
        catalogue[name] = {
            key: row.get(key)
            for key in ("contractType", "status", "quoteAsset", "marginAsset", "underlyingType")
        }
    evidence = {
        "url": EXCHANGE_INFO_URL,
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
        "fetched_at_ms": utc_ms(),
        "symbols": len(catalogue),
        "contract_types": dict(
            sorted(Counter(str(row["contractType"]) for row in catalogue.values()).items())
        ),
    }
    return catalogue, evidence


def recorded_classes(previous: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """The exchangeInfo fields an earlier format-2 plan recorded for each folder."""
    universe = (previous or {}).get("universe")
    symbols = universe.get("symbols") if isinstance(universe, dict) else None
    if not isinstance(symbols, dict):
        return {}
    recorded: dict[str, dict[str, Any]] = {}
    for name, entry in symbols.items():
        if isinstance(entry, dict) and entry.get("rule") in {"exchangeInfo", "recorded"}:
            recorded[name] = {
                key: entry.get(key)
                for key in (
                    "contractType",
                    "quoteAsset",
                    "marginAsset",
                    "underlyingType",
                    "seen_at_ms",
                )
            }
    return recorded


def tokenized_gold(name: str) -> bool:
    """XAUT or PAXG by base coin: the folder name is the base followed by USDT or USDC."""
    return any(name == base + quote for base in TOKENIZED_GOLD for quote in QUOTES)


def by_contract(fields: dict[str, Any]) -> str:
    kind, quote = fields.get("contractType"), fields.get("quoteAsset")
    stable = quote in QUOTES and fields.get("marginAsset") == quote
    if kind in CRYPTO_TYPES:
        return INCLUDED if stable else "quote"
    if kind in TRADFI_TYPES:
        return "tradfi"
    if kind in DATED_TYPES:
        return "dated"
    # Another quote is excluded whatever the type, so only a USDT/USDC one can block its symbol.
    return UNKNOWN if stable else "quote"


def classify(
    name: str,
    info: dict[str, dict[str, Any]],
    recorded: dict[str, dict[str, Any]],
    seen_at_ms: int,
) -> dict[str, Any]:
    """One folder's class with the rule used and its evidence (design 2.2 item 3)."""
    if SYMBOL.fullmatch(name) is None or name.startswith("_"):
        return {"class": "invalid", "rule": "invalid-name"}
    if "_" in name:
        return {"class": "dated", "rule": "dated-name"}
    if tokenized_gold(name):  # before by_contract: Binance calls PAXGUSDT a PERPETUAL
        known = {**info[name], "seen_at_ms": seen_at_ms} if name in info else recorded.get(name)
        return {"class": "tradfi", "rule": TOKENIZED_GOLD_RULE, **(known or {})}
    if name in info:
        fields = {**info[name], "seen_at_ms": seen_at_ms}
        return {"class": by_contract(fields), "rule": "exchangeInfo", **fields}
    if name in recorded:
        fields = {**recorded[name], "status": "absent from exchangeInfo"}
        return {"class": by_contract(fields), "rule": "recorded", **fields}
    quote = next((item for item in sorted(QUOTES) if name.endswith(item)), None)
    return {
        "class": INCLUDED if quote else "quote",
        "rule": "by-name",
        "status": "never seen in exchangeInfo",
        "quote_by_name": quote,
    }


def live_symbol(entry: dict[str, Any]) -> bool:
    return entry.get("rule") == "exchangeInfo" and entry.get("status") in LIVE_STATUSES


def listing_ok(value: object, symbol: str) -> TypeGuard[dict[str, Any]]:
    if not isinstance(value, dict) or value.get("owner") != PLAN_OWNER:
        return False
    rows, unresolved = value.get("rows"), value.get("unresolved")
    try:
        uint(value.get("listed_at_ms"))
        uint(value.get("listed_files"))
        uint(value.get("listed_bytes"))
        if value.get("symbol") != symbol or not isinstance(rows, list):
            return False
        for row in rows:
            archive(row, {symbol})
    except RefusedError:
        return False
    return isinstance(unresolved, list) and all(
        isinstance(row, dict) and isinstance(row.get("key"), str) and type(row.get("size")) is int
        for row in unresolved
    )


def symbol_listing(
    http: HTTP,
    state: Path,
    symbol: str,
    *,
    live: bool,
    now: int,
    guard: Callable[[], None] = admit_all,
) -> dict[str, Any]:
    """The saved listing of one symbol, re-listed when due (daily live, monthly otherwise)."""
    path = state / "listings" / f"{symbol}.json"
    saved: object = None
    with contextlib.suppress(RefusedError):
        saved = read_json(path) if path.exists() else None
    if listing_ok(saved, symbol) and now - saved["listed_at_ms"] < (
        RELIST_LIVE_MS if live else RELIST_DELISTED_MS
    ):
        return saved
    rows: list[Archive] = []
    unresolved: list[dict[str, Any]] = []
    for period in ("monthly", "daily"):
        for row in list_prefix(http, f"data/futures/um/{period}/aggTrades/{symbol}/"):
            try:
                rows.append(archive(row, {symbol}))
            except RefusedError as exc:
                # Preserve and classify actual noncanonical ZIPs; one export artifact must not
                # hide the rest of the listing or its size.
                unresolved.append(noncanonical_zip(row, str(exc)))
    listing = {
        "owner": PLAN_OWNER,
        "symbol": symbol,
        "listed_at_ms": utc_ms(),
        "listed_files": len(rows) + len(unresolved),
        "listed_bytes": sum(row.size for row in rows) + sum(row["size"] for row in unresolved),
        "rows": [row.identity() for row in select_rows(rows)],
        "unresolved": unresolved,
    }
    guard()
    publish(path, canonical(listing), replace=True)
    return listing


def earliest_trade_year(root: Path) -> int | None:
    """earliest_trade_year of history_move's floor-year.json; None while no year rolled off."""
    path = root / FLOOR_YEAR
    if not path.exists():
        return None
    year = read_json(path).get("earliest_trade_year")
    if type(year) is not int or not MIN_YEAR <= year <= MAX_YEAR:
        raise RefusedError(f"{path}: earliest_trade_year must be a year")
    return year


def scope_of(cfg: dict[str, Any], root: Path) -> dict[str, Any]:
    """trades.binance.from and the rolled-off floor year: the first month that is planned."""
    start = cfg["trades"]["binance"]["from"]
    year = earliest_trade_year(root)
    months: list[str] = []
    if start != "earliest":
        months.append(start)
    if year is not None:
        months.append(f"{year:04d}-01")
    return {"from": start, "earliest_trade_year": year, "first_month": max(months, default=None)}


def build_plan(
    http: HTTP,
    state: Path,
    scope: dict[str, Any],
    previous: dict[str, Any] | None,
    *,
    guard: Callable[[], None] = admit_all,
) -> dict[str, Any]:
    """List the universe and the due symbols; select, scope and order the rows (format 2)."""
    folders: set[str] = set()
    folder_counts: dict[str, int] = {}
    for prefix in FOLDER_PREFIXES:
        names = list_folders(http, prefix)
        folder_counts[prefix] = len(names)
        folders.update(names)
    info, evidence = exchange_info(http)
    recorded = recorded_classes(previous)
    universe = {
        name: classify(name, info, recorded, evidence["fetched_at_ms"]) for name in sorted(folders)
    }
    now = utc_ms()
    blocked = {
        name: f"unknown contractType {entry.get('contractType')!r}: reported, blocked until known"
        for name, entry in universe.items()
        if entry["class"] == UNKNOWN
    }
    listings: dict[str, dict[str, Any]] = {}
    for name in sorted(name for name, entry in universe.items() if entry["class"] == INCLUDED):
        try:
            listing = symbol_listing(
                http, state, name, live=live_symbol(universe[name]), now=now, guard=guard
            )
        except RefusedError as exc:
            blocked[name] = f"listing refused: {exc}"
            continue
        listings[name] = listing
        universe[name]["listed_at_ms"] = listing["listed_at_ms"]
        if listing["unresolved"]:
            blocked[name] = (
                f"unresolved ZIP coverage: {len(listing['unresolved'])} noncanonical ZIP(s); "
                "inspect the saved listing, nothing silently excluded"
            )
    return assemble_plan(universe, folder_counts, evidence, listings, blocked, scope)


def assemble_plan(
    universe: dict[str, dict[str, Any]],
    folder_counts: dict[str, int],
    evidence: dict[str, Any],
    listings: dict[str, dict[str, Any]],
    blocked: dict[str, str],
    scope: dict[str, Any],
) -> dict[str, Any]:
    symbols = sorted(listings)
    every = [Archive(**row) for name in symbols for row in listings[name]["rows"]]
    chosen = sorted((row for row in every if in_scope(row, scope["first_month"])), key=newest_first)
    dropped = [row for row in every if not in_scope(row, scope["first_month"])]
    unresolved = [row for name in symbols for row in listings[name]["unresolved"]]
    rows = [row.identity() for row in chosen]
    return {
        "owner": PLAN_OWNER,
        "format": PLAN_FORMAT,
        "listed_at_ms": utc_ms(),
        "universe": {
            "rules": UNIVERSE_RULES,
            "exchange_info": evidence,
            "folders": folder_counts,
            "classes": dict(sorted(Counter(entry["class"] for entry in universe.values()).items())),
            "symbols": universe,
        },
        "scope": scope,
        "symbols": symbols,
        "blocked": dict(sorted(blocked.items())),
        "listed_files": sum(listings[name]["listed_files"] for name in symbols),
        "listed_bytes": sum(listings[name]["listed_bytes"] for name in symbols),
        "out_of_scope_files": len(dropped),
        "out_of_scope_bytes": sum(row.size for row in dropped),
        "selected_files": len(rows),
        "selected_bytes": sum(row.size for row in chosen),
        "per_symbol_bytes": {
            name: sum(row.size for row in chosen if row.symbol == name) for name in symbols
        },
        "rows_sha256": digest_of(rows),
        "rows": rows,
        "artifacts": artifact_rows(chosen),
        "artifact_bytes": sum(row.size for row in chosen if row.kind in ARTIFACT_KINDS),
        "unresolved": unresolved,
        "unresolved_bytes": sum(row["size"] for row in unresolved),
        "unresolved_sha256": digest_of(unresolved),
    }


def plan_rows(plan: dict[str, Any]) -> tuple[list[Archive], dict[str, str]]:
    """The validated rows of a format-2 plan and its blocked symbols (name -> reason)."""
    if plan.get("owner") != PLAN_OWNER or plan.get("format") != PLAN_FORMAT:
        raise RefusedError("plan is not a format-2 aggTrades plan of this tool")
    symbols, blocked = plan.get("symbols"), plan.get("blocked")
    if (
        not isinstance(symbols, list)
        or any(not isinstance(name, str) or SYMBOL.fullmatch(name) is None for name in symbols)
        or len(set(symbols)) != len(symbols)
    ):
        raise RefusedError("plan symbols must be unique valid names")
    if not isinstance(blocked, dict) or any(
        not isinstance(name, str) or not isinstance(reason, str) for name, reason in blocked.items()
    ):
        raise RefusedError("plan blocked symbols must map names to reasons")
    unresolved = plan.get("unresolved")
    if not isinstance(unresolved, list) or plan.get("unresolved_sha256") != digest_of(unresolved):
        raise RefusedError("noncanonical archive classification digest differs")
    rows = plan.get("rows")
    if not isinstance(rows, list) or plan.get("rows_sha256") != digest_of(rows):
        raise RefusedError("archive plan rows differ from durable digest")
    names = frozenset(symbols)
    parsed = [archive(row, names) for row in rows]
    if len({row.key for row in parsed}) != len(parsed):
        raise RefusedError("duplicate archive plan key")
    if plan.get("selected_files") != len(parsed) or plan.get("selected_bytes") != sum(
        row.size for row in parsed
    ):
        raise RefusedError("archive plan totals differ")
    artifacts = artifact_rows(parsed)
    if plan.get("artifacts") != artifacts or plan.get("artifact_bytes") != sum(
        row["size"] for row in artifacts
    ):
        raise RefusedError("archive artifact classification differs from selected source keys")
    return parsed, dict(blocked)


def destination(root: Path, row: Archive) -> Path:
    path = root / row.key
    if not path.resolve().is_relative_to(root.resolve()):
        raise RefusedError("archive path leaves root")
    current = path
    while current != root:
        if current.is_symlink():
            raise RefusedError("archive symlink refused")
        current = current.parent
    return path


def fingerprint(path: Path) -> list[int]:
    st = path.stat()
    return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]


def verification_barrier(
    path: Path, before: list[int], *, check: Callable[[], None] = heavy_allowed
) -> int:
    """Start the byte read after this filesystem has left the file's ctime tick."""
    deadline = monotonic_s() + 1.0
    with tempfile.TemporaryFile(dir=path.parent) as probe:
        while True:
            check()
            stamp = os.fstat(probe.fileno())
            if stamp.st_dev != before[0]:
                raise RefusedError("verification probe is on another filesystem")
            if stamp.st_ctime_ns > before[-1]:
                return stamp.st_ctime_ns
            if monotonic_s() >= deadline:
                raise RefusedError("filesystem ctime did not advance before verification")
            # Actual router measurements have ~10ms ctime ticks. Observe a real
            # transition rather than assuming any particular kernel resolution.
            if STOP.wait(0.002):
                raise PausedError("shutdown requested")
            os.utime(probe.fileno(), None)


def mark_path(path: Path) -> Path:
    return path.with_name(path.name + MARK_SUFFIX)


def part_path(path: Path) -> Path:
    return path.with_name(path.name + PART_SUFFIX)


def unchanged(path: Path, row: Archive) -> bool:
    if not path.exists() or path.is_symlink() or not mark_path(path).exists():
        return False
    with contextlib.suppress(RefusedError):
        mark = read_json(mark_path(path))
        return (
            mark.get("owner") == OWNER
            and mark.get("archive") == row.identity()
            and mark.get("stat") == fingerprint(path)
            and type(mark.get("verified_after_ctime_ns")) is int
            and mark["verified_after_ctime_ns"] > mark["stat"][-1]
            and path.stat().st_size == row.size
            and isinstance(mark.get("sha256"), str)
            and SHA.fullmatch(mark["sha256"]) is not None
        )
    return False


def file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            heavy_allowed()
            chunk = handle.read(CHUNK)
            if not chunk:
                return digest.hexdigest()
            digest.update(chunk)


def verify_zip(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as packed:
            if not packed.infolist():
                raise RefusedError("empty ZIP archive")
            for item in packed.infolist():
                with packed.open(item) as handle:
                    while True:
                        heavy_allowed()
                        if not handle.read(CHUNK):
                            break
    except (zipfile.BadZipFile, RuntimeError, EOFError) as exc:
        raise RefusedError(f"ZIP CRC/read failure: {path}") from exc


def expected_sha(http: HTTP, row: Archive) -> str:
    url = GET_URL + urllib.parse.quote(row.key, safe="/")
    try:
        fields = http.small(url + ".CHECKSUM").decode("ascii").split()
    except UnicodeDecodeError as exc:
        raise RefusedError("official CHECKSUM is not ASCII") from exc
    if (
        len(fields) != SHA_FIELDS
        or SHA.fullmatch(fields[0]) is None
        or fields[1].lstrip("*") != Path(row.key).name
    ):
        raise RefusedError("official CHECKSUM digest/filename invalid")
    return fields[0]


def check_response(response: Response, row: Archive, offset: int) -> None:
    expected_status = HTTP_PARTIAL if offset else HTTP_OK
    if response.status != expected_status:
        raise RefusedError(f"Range/status refused: offset={offset}, status={response.status}")
    if response.headers.get("Content-Encoding", "identity") != "identity":
        raise RefusedError("encoded ZIP transfer refused")
    if response.headers.get("Content-Length") != str(row.size - offset):
        raise RefusedError("HTTP Content-Length differs from listed size")
    if (
        offset
        and response.headers.get("Content-Range") != f"bytes {offset}-{row.size - 1}/{row.size}"
    ):
        raise RefusedError("HTTP Content-Range differs from requested range")
    if row.etag and response.headers.get("ETag") != row.etag:
        raise RefusedError("HTTP object ETag differs from listing")


def partial_state(part: Path) -> Path:
    return part.with_name(part.name + ".json")


def checkpoint(part: Path, row: Archive, sha: str, digest: Digest, offset: int) -> None:
    publish(
        partial_state(part),
        canonical(
            {
                "owner": OWNER,
                "archive": row.identity(),
                "sha256": sha,
                "offset": offset,
                "prefix_sha256": digest.hexdigest(),
                "stat": fingerprint(part),
            }
        ),
        replace=True,
    )


def resume(part: Path, row: Archive, sha: str) -> tuple[Digest, int]:
    digest = hashlib.sha256()
    if not part.exists():
        if partial_state(part).exists():
            raise RefusedError("partial file vanished; preserved checkpoint requires attention")
        return digest, 0
    if part.is_symlink() or not partial_state(part).exists():
        raise RefusedError("unowned partial file preserved")
    state = read_json(partial_state(part))
    if (
        state.get("owner") != OWNER
        or state.get("archive") != row.identity()
        or state.get("sha256") != sha
    ):
        raise RefusedError("partial archive version differs, preserved")
    offset = uint(state.get("offset"))
    size = part.stat().st_size
    if size > row.size or offset > size:
        # A rollback/truncation is not evidence that an earlier complete prefix survived.
        file_sha(part)
        raise RefusedError("partial rollback/oversize, fully rechecked and preserved")
    with part.open("rb") as handle:
        while handle.tell() < offset:
            heavy_allowed()
            chunk = handle.read(min(CHUNK, offset - handle.tell()))
            if not chunk:
                raise RefusedError("partial truncated during durable-prefix read, preserved")
            digest.update(chunk)
        if digest.hexdigest() != state.get("prefix_sha256"):
            raise RefusedError("partial durable prefix changed, preserved")
        # A crash between file fsync and metadata publication can leave extra bytes.
        # Keep them, hash them once, and verify the complete official SHA before publish.
        while True:
            heavy_allowed()
            chunk = handle.read(CHUNK)
            if not chunk:
                return digest, size
            digest.update(chunk)


def remaining_bytes(root: Path, rows: list[Archive]) -> tuple[int, int]:
    """(bytes still to download, held files whose size differs from the listing); report only."""
    needed = changed = 0
    for row in rows:
        try:
            path = destination(root, row)
        except RefusedError:
            continue
        if path.exists():
            changed += path.stat().st_size != row.size
            continue
        part = part_path(path)
        size = part.stat().st_size if part.exists() and partial_state(part).exists() else 0
        needed += max(0, row.size - size)
    return needed, changed


class Pacer:
    """The optional byte cap of mbit.archive (0 = none, HISTORY-DAILY-FULLSPEED-20261125)."""

    def __init__(self, mbit: int) -> None:
        self.mbit = mbit
        self.started = monotonic_s()
        self.sent = 0

    def account(self, count: int) -> None:
        if self.mbit <= 0:
            return
        self.sent += count
        ahead = self.sent * BITS_PER_BYTE / (self.mbit * MBIT) - (monotonic_s() - self.started)
        if ahead > 0:
            wait(ahead)


def uncounted(_row: Archive) -> None:
    """The default landing hook of a Downloader: nothing counted (a pass gives Batch.landed)."""


def every_row(_row: Archive) -> bool:
    """The default landing admission of a Downloader: every row (a pass gives Batch.in_floor)."""
    return True


class Downloader:
    """One archive at a time. guard (a pass gives its history guard) runs again before every
    write: the part file, each chunk and its checkpoint, the link, the seal and every unlink, so
    a disk that goes away during a request or a transfer receives nothing more. admits (a pass
    gives the floor year, read again then) is asked right before a downloaded archive is linked
    into place: a row it no longer admits is not published, its part goes ("rolled"). landed
    runs once right after a downloaded archive is linked into place (a pass counts it in the
    growth counters), never for a row that did not land."""

    def __init__(
        self,
        http: HTTP,
        root: Path,
        floor: Floor = DEFAULT_FLOOR,
        mbit: int = 0,
        guard: Callable[[], None] = admit_all,
        landed: Callable[[Archive], None] = uncounted,
        admits: Callable[[Archive], bool] = every_row,
    ) -> None:
        self.http = http
        self.root = root
        self.floor = floor
        self.pacer = Pacer(mbit)
        self.guard = guard
        self.landed = landed
        self.admits = admits

    def fetch(self, row: Archive) -> str:
        heavy_allowed()
        path = destination(self.root, row)
        if unchanged(path, row):
            part = part_path(path)
            if partial_state(part).exists():
                self.cleanup_partial(path, row, read_json(mark_path(path))["sha256"])
            return "unchanged"
        if path.exists() and path.stat().st_size != row.size:
            raise RefusedError(f"held archive size differs from the listing, preserved: {path}")
        sha = expected_sha(self.http, row)
        self.guard()  # the .CHECKSUM request (and its retries) can outlast the disk
        if path.exists():
            self.verify(path, row, sha)
            self.cleanup_partial(path, row, sha)
            return "rechecked"
        part = part_path(path)
        digest, offset = resume(part, row, sha)  # reads only; a refused partial grows nothing
        mkdir(path.parent)
        if not part.exists():
            with part.open("xb") as handle:
                handle.flush()
                os.fsync(handle.fileno())
            fsync_dir(part.parent)
            checkpoint(part, row, sha, digest, 0)
        if offset < row.size:
            self.transfer(part, row, sha, digest, offset)
        if part.stat().st_size != row.size or digest.hexdigest() != sha:
            raise RefusedError(f"official SHA256/size mismatch; partial preserved: {part}")
        # CRC must pass before publication. The SHA read follows our final
        # link/unlink, so its receipt covers the final inode metadata as well.
        verify_zip(part)
        if not self.admits(row):
            # history_move roll wrote floor-year.json during this download (it writes the floor,
            # lists the year's files, then deletes them): a rolled year is never published.
            self.guard()
            part.unlink()
            partial_state(part).unlink()
            fsync_dir(part.parent)
            return "rolled"
        self.guard()
        # Linking instead of replacing keeps existing user history immutable on a race.
        os.link(part, path)
        fsync_dir(path.parent)
        self.landed(row)
        part.unlink()
        partial_state(part).unlink()
        fsync_dir(path.parent)
        self.verify(path, row, sha, zip_verified=True)
        return "downloaded"

    def cleanup_partial(self, path: Path, row: Archive, sha: str) -> None:
        part = part_path(path)
        if part.is_symlink() or not partial_state(part).exists():
            return
        state = read_json(partial_state(part))
        if (
            state.get("owner") == OWNER
            and state.get("archive") == row.identity()
            and state.get("sha256") == sha
            and (not part.exists() or part.samefile(path))
        ):
            self.guard()
            part.unlink(missing_ok=True)
            partial_state(part).unlink()
            fsync_dir(path.parent)
            # Removing our old hardlink changes ctime. This rare crash recovery
            # must establish a new read barrier before caching the final inode.
            self.verify(path, row, sha)

    def transfer(self, part: Path, row: Archive, sha: str, digest: Digest, offset: int) -> None:
        headers = {"Accept-Encoding": "identity"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        if row.etag:
            headers["If-Match"] = row.etag
        response = self.http.open(GET_URL + urllib.parse.quote(row.key, safe="/"), headers)
        try:
            check_response(response, row, offset)
            with part.open("ab") as handle:
                self.copy(response, handle, part, row, sha, digest, offset)
        finally:
            response.close()

    def copy(
        self,
        response: Response,
        handle: BinaryIO,
        part: Path,
        row: Archive,
        sha: str,
        digest: Digest,
        offset: int,
    ) -> None:
        while offset < row.size:
            heavy_allowed()
            chunk = response.read(min(CHUNK, row.size - offset))
            if not chunk:
                raise RefusedError("HTTP body ended before listed expected size; partial preserved")
            if len(chunk) > row.size - offset:
                raise RefusedError("HTTP body exceeds listed expected size")
            self.guard()
            self.floor.check(self.root, len(chunk))
            handle.write(chunk)
            handle.flush()
            os.fsync(handle.fileno())
            digest.update(chunk)
            offset += len(chunk)
            checkpoint(part, row, sha, digest, offset)
            self.pacer.account(len(chunk))
        if response.read(1):
            raise RefusedError("HTTP body exceeds listed expected size")

    @staticmethod
    def mark(path: Path, row: Archive, sha: str, barrier: int) -> None:
        publish(
            mark_path(path),
            canonical(
                {
                    "owner": OWNER,
                    "archive": row.identity(),
                    "sha256": sha,
                    "stat": fingerprint(path),
                    "verified_after_ctime_ns": barrier,
                    "verified_at_ms": utc_ms(),
                }
            ),
            replace=True,
        )

    def verify(self, path: Path, row: Archive, sha: str, *, zip_verified: bool = False) -> None:
        before = fingerprint(path)
        barrier = verification_barrier(path, before)
        if path.stat().st_size != row.size or file_sha(path) != sha:
            raise RefusedError(f"official SHA256/size mismatch; existing bytes preserved: {path}")
        if not zip_verified:
            verify_zip(path)
        if fingerprint(path) != before:
            raise RefusedError("archive changed during verification")
        self.guard()
        self.mark(path, row, sha, barrier)


# ---------------------------------------------------------------- DVOL


def dvol_interval(resolution: str) -> int:
    # Stored candles use DVOL_RESOLUTION; the daily candle only measures coarse coverage.
    if resolution not in {DVOL_RESOLUTION, "1D"}:
        raise ValueError("unsupported official DVOL resolution")
    return DAY_MS if resolution == "1D" else int(resolution) * 1000


def validate_dvol(
    value: object, start: int, end: int, *, resolution: str = "1"
) -> tuple[list[list[Any]], int | None]:
    result = obj(obj(value).get("result"))
    if "continuation" not in result:
        raise RefusedError("DVOL continuation field missing")
    rows = result.get("data")
    if not isinstance(rows, list):
        raise RefusedError("DVOL candle array required")
    interval = dvol_interval(resolution)
    # Actual public responses round an arbitrary start down to its candle bucket.
    lower = start // interval * interval
    stamps: set[int] = set()
    for row in rows:
        if not isinstance(row, list) or len(row) != DVOL_FIELDS:
            raise RefusedError("DVOL timestamp/OHLC five-field candle required")
        stamp = uint(row[0])
        if not lower <= stamp <= end or stamp in stamps:
            raise RefusedError("DVOL timestamp outside requested interval or duplicate")
        stamps.add(stamp)
        if any(
            type(number) not in {int, float} or not math.isfinite(number) or number < 0
            for number in row[1:]
        ):
            raise RefusedError("DVOL finite nonnegative OHLC required")
        if row[2] < max(row[1], row[3], row[4]) or row[3] > min(row[1], row[2], row[4]):
            raise RefusedError("DVOL OHLC bounds inconsistent")
    cursor = result.get("continuation")
    if cursor is not None:
        cursor = uint(cursor)
        if not lower <= cursor < end or not rows:
            raise RefusedError("DVOL end_timestamp continuation did not move backwards")
    return rows, cursor


def merge_coverage(
    ranges: list[list[int]], rows: list[list[Any]], interval: int
) -> list[list[int]]:
    """Compact actual observed buckets; never manufacture a bar for a gap."""
    ordered = sorted([*ranges, *[[uint(row[0]) // interval * interval] * 2 for row in rows]])
    merged: list[list[int]] = []
    for begin, end in ordered:
        if merged and begin <= merged[-1][1] + interval:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([begin, end])
    return merged


def coverage_holes(
    ranges: list[list[int]], start: int, latest: int, interval: int
) -> list[list[int]]:
    missing: list[list[int]] = []
    cursor = start
    for begin, end in ranges:
        if begin > cursor:
            missing.append([cursor, begin - interval])
        cursor = max(cursor, end + interval)
    if cursor <= latest:
        missing.append([cursor, latest])
    return missing


def dvol_page_relative(value: object, currency: str, resolution: str) -> str:
    """The committed page relative to the root. A legacy absolute value (the NVMe era wrote
    /data/archive/public-dvol/...) is re-based by taking the part from public-dvol/ on."""
    if not isinstance(value, str) or not value:
        raise RefusedError("DVOL checkpoint page path required")
    text = value
    if text.startswith("/"):
        at = text.find("/public-dvol/")
        if at < 0:
            raise RefusedError("DVOL checkpoint page escaped archive")
        text = text[at + 1 :]
    parts = text.split("/")
    if parts[:3] != ["public-dvol", currency, resolution] or any(
        part in {"", ".", ".."} for part in parts
    ):
        raise RefusedError("DVOL checkpoint page escaped archive")
    return text


def uncounted_page(_nbytes: int, _end_ms: int | None) -> None:
    """The default landing hook of DVOL: nothing counted (a pass gives its growth counters)."""


class DVOL:
    """Finest free candles; official continuation is the NEXT end_timestamp. A page written new
    is counted by landed (its bytes, its end_timestamp as the end of its period)."""

    def __init__(
        self,
        http: HTTP,
        root: Path,
        state: Path,
        floor: Floor = DEFAULT_FLOOR,
        guard: Callable[[], None] = admit_all,
        landed: Callable[[int, int | None], None] = uncounted_page,
    ) -> None:
        self.http, self.root, self.state = http, root, state
        self.resolution = DVOL_RESOLUTION
        self.floor = floor
        self.guard = guard
        self.landed = landed

    def write(self, path: Path, body: bytes, *, replace: bool = False) -> None:
        """Every DVOL page, estimate and checkpoint: the guard first, then the publication."""
        self.guard()
        publish(path, body, replace=replace)

    def estimate(self, currency: str, end: int) -> dict[str, Any]:
        """Measure coarse available coverage and a finest-page compression/request cost.

        Coarse coverage is evidence, not a promise of the oldest finest candle.
        Actual backfill always starts at epoch zero and follows every continuation.
        """
        path = self.state / f"dvol-{currency}-{self.resolution}-estimate.json"
        if path.exists():
            return read_json(path)
        heavy_allowed()
        cursor, calls = end, 0
        stamps: list[int] = []
        while True:
            heavy_allowed()
            params = {
                "currency": currency,
                "start_timestamp": 0,
                "end_timestamp": cursor,
                "resolution": "1D",
            }
            payload = json.loads(self.http.small(DVOL_URL + "?" + urllib.parse.urlencode(params)))
            rows, next_end = validate_dvol(payload, 0, cursor, resolution="1D")
            calls += 1
            stamps.extend(row[0] for row in rows)
            if next_end is None:
                break
            cursor = next_end
        params = {
            "currency": currency,
            "start_timestamp": 0,
            "end_timestamp": end,
            "resolution": self.resolution,
        }
        sample = json.loads(self.http.small(DVOL_URL + "?" + urllib.parse.urlencode(params)))
        sample_observed_at = utc_ms()
        rows, _ = validate_dvol(sample, 0, end, resolution=self.resolution)
        interval = dvol_interval(self.resolution)
        earliest = min(stamps) if stamps else end
        projected_rows = max(0, (end - earliest) // interval + 1) if rows else 0
        packed = gzip.compress(canonical({"request": params, "response": sample}), mtime=0)
        # A twofold sample allowance is an estimate, never an invented exact size.
        projected_bytes = math.ceil(len(packed) / max(1, len(rows)) * projected_rows * 2)
        estimate = {
            "owner": OWNER,
            "currency": currency,
            "resolution": self.resolution,
            "target": end,
            "coarse_resolution": "1D",
            "coarse_calls": calls,
            "coarse_candles": len(stamps),
            "coarse_earliest_ms": earliest,
            "finest_earliest_unproven": True,
            "sample_rows": len(rows),
            "sample_gzip_bytes": len(packed),
            "projected_rows": projected_rows,
            "projected_bytes": projected_bytes,
            "projected_calls": math.ceil(projected_rows / max(1, len(rows))),
            "sample_request": params,
            "sample_response": sample,
            "sample_observed_at_ms": sample_observed_at,
        }
        self.write(path, canonical(estimate))
        return estimate

    def pending_estimate(self, currency: str, estimate: dict[str, Any]) -> int:
        path = self.state / f"dvol-{currency}-{self.resolution}.json"
        total = uint(estimate.get("projected_bytes"))
        if not path.exists():
            return total
        state = read_json(path)
        if state.get("complete"):
            return 0
        earliest, target = uint(estimate["coarse_earliest_ms"]), uint(estimate["target"])
        lower = max(earliest, uint(state.get("start")))
        fraction = max(0, uint(state["next_end"]) - lower) / max(1, target - earliest)
        return math.ceil(total * min(1.0, fraction))

    def check_state(self, state: dict[str, Any], currency: str) -> bool:
        """Validate a checkpoint; True when it was re-based or re-bound (worth republishing)."""
        if (state.get("owner"), state.get("currency"), state.get("resolution")) != (
            OWNER,
            currency,
            self.resolution,
        ):
            raise RefusedError("DVOL checkpoint identity differs")
        if type(state.get("complete")) is not bool or uint(state.get("start")) > uint(
            state.get("target")
        ):
            raise RefusedError("DVOL checkpoint interval/completion invalid")
        lower = (
            uint(state["start"]) // dvol_interval(self.resolution) * dvol_interval(self.resolution)
        )
        if not state["complete"] and not lower <= uint(state.get("next_end")) <= uint(
            state["target"]
        ):
            raise RefusedError("DVOL checkpoint cursor outside original interval")
        if "last_page" not in state:
            return False
        relative = dvol_page_relative(state["last_page"], currency, self.resolution)
        path = self.root / relative
        if not path.resolve().is_relative_to(
            (self.root / "public-dvol" / currency / self.resolution).resolve()
        ):
            raise RefusedError("DVOL checkpoint page escaped archive")
        if not path.is_file() or path.is_symlink():
            raise RefusedError("DVOL committed page missing or symlinked")
        changed = bool(relative != state["last_page"])
        state["last_page"] = relative
        if state.get("last_page_stat") != fingerprint(path):
            body = path.read_bytes()
            gzip.decompress(body)
            if hashlib.sha256(body).hexdigest() != state.get("last_page_sha256"):
                raise RefusedError("DVOL committed page changed; fully checked and preserved")
            state["last_page_stat"] = fingerprint(path)
            changed = True
        return changed

    def check_tail(self, state: dict[str, Any], currency: str) -> None:
        self.check_state(state, currency)
        if uint(state.get("anchor")) > uint(state["target"]) or state.get("final") is not False:
            raise RefusedError("DVOL mutable-tail anchor/finality invalid")
        ranges = state.get("coverage_ranges")
        if not isinstance(ranges, list):
            raise RefusedError("DVOL tail observed coverage required")
        for row in ranges:
            if not isinstance(row, list) or len(row) != INTERVAL_ENDPOINTS:
                raise RefusedError("DVOL tail coverage interval required")
            if not uint(state["start"]) <= uint(row[0]) <= uint(row[1]) <= uint(state["target"]):
                raise RefusedError("DVOL tail coverage escaped snapshot interval")

    def tail_path(self, currency: str) -> Path:
        return self.state / f"dvol-{currency}-{self.resolution}-tail.json"

    def seed_tail(self, currency: str, target: int, rows: list[list[Any]]) -> None:
        path = self.tail_path(currency)
        if path.exists():
            return
        interval = dvol_interval(self.resolution)
        ranges = merge_coverage([], rows, interval)
        observed = ranges[-1][1] if ranges else None
        lower = ranges[0][0] if ranges else 0
        missing = coverage_holes(ranges, lower, observed, interval) if observed is not None else []
        anchor = missing[0][0] if missing else observed or 0
        self.write(
            path,
            canonical(
                {
                    "owner": OWNER,
                    "currency": currency,
                    "resolution": self.resolution,
                    "start": lower,
                    "anchor": anchor,
                    "target": target,
                    "next_end": None,
                    "complete": True,
                    "observed_through": observed,
                    "pending_after": observed + interval if observed is not None else 0,
                    "coverage_ranges": ranges,
                    "known_missing": missing,
                    "final": False,
                    "revision_coverage": [lower, target],
                    "policy": "OBSERVED-DVOL-TAIL-ANCHOR-20261124",
                }
            ),
        )

    def page(
        self, path: Path, params: dict[str, Any], *, sample: bool = False
    ) -> tuple[bytes, list[list[Any]], int | None]:
        existed = path.exists()
        if existed:
            body = path.read_bytes()
            stored = obj(json.loads(gzip.decompress(body)))
            if stored.get("request") != params:
                raise RefusedError("DVOL immutable page request differs")
            payload = stored.get("response")
        else:
            estimate_path = (
                self.state / f"dvol-{params['currency']}-{self.resolution}-estimate.json"
            )
            estimate = read_json(estimate_path) if sample and estimate_path.exists() else {}
            if estimate.get("sample_request") == params:
                payload = estimate["sample_response"]
                received = estimate.get("sample_observed_at_ms")
            else:
                payload = json.loads(
                    self.http.small(DVOL_URL + "?" + urllib.parse.urlencode(params))
                )
                received = utc_ms()
            body = gzip.compress(
                canonical({"request": params, "response": payload, "received_at_ms": received}),
                compresslevel=1,
                mtime=0,
            )
        rows, next_end = validate_dvol(
            payload,
            uint(params["start_timestamp"]),
            uint(params["end_timestamp"]),
            resolution=self.resolution,
        )
        self.floor.check(self.root, 0 if existed else len(body))
        heavy_allowed()
        self.write(path, body)
        if not existed:
            self.landed(len(body), uint(params["end_timestamp"]))
        return body, rows, next_end

    def commit_page(
        self,
        state: dict[str, Any],
        path: Path,
        body: bytes,
        rows: list[list[Any]],
        next_end: int | None,
    ) -> None:
        state.update(
            next_end=next_end,
            complete=next_end is None,
            last_page=path.relative_to(self.root).as_posix(),
            last_page_sha256=hashlib.sha256(body).hexdigest(),
            last_page_stat=fingerprint(path),
            last_rows=len(rows),
            updated_at_ms=utc_ms(),
            final=False,
        )

    def sync(self, currency: str, end: int, *, max_pages: int | None = None) -> int:
        heavy_allowed()
        if currency not in {"BTC", "ETH"}:
            raise ValueError("BTC/ETH DVOL only")
        if max_pages is not None and max_pages <= 0:
            raise ValueError("positive DVOL page budget required")
        checkpoint_path = self.state / f"dvol-{currency}-{self.resolution}.json"
        main = read_json(checkpoint_path) if checkpoint_path.exists() else {}
        if main and self.check_state(main, currency):
            self.write(checkpoint_path, canonical(main), replace=True)
        pages = 0
        if self.tail_path(currency).exists():
            budget = self.tail_budget(main, max_pages)
            if budget is None or budget > 0:
                pages = self.sync_tail(currency, end, max_pages=budget)
        remaining = None if max_pages is None else max_pages - pages
        if (remaining is None or remaining > 0) and not main.get("complete"):
            pages += self.backfill(currency, end, max_pages=remaining)
        return pages

    @staticmethod
    def tail_budget(main: dict[str, Any], max_pages: int | None) -> int | None:
        if main.get("complete") or max_pages is None:
            return max_pages
        return max(1, max_pages // 2)

    def backfill(self, currency: str, end: int, *, max_pages: int | None) -> int:
        checkpoint_path = self.state / f"dvol-{currency}-{self.resolution}.json"
        state = (
            read_json(checkpoint_path)
            if checkpoint_path.exists()
            else {
                "owner": OWNER,
                "currency": currency,
                "resolution": self.resolution,
                "start": 0,
                "target": end,
                "next_end": end,
                "complete": False,
                "final": False,
            }
        )
        self.check_state(state, currency)
        self.write(checkpoint_path, canonical(state), replace=True)
        pages = 0
        while not state["complete"] and (max_pages is None or pages < max_pages):
            heavy_allowed()
            start, cursor = uint(state["start"]), uint(state["next_end"])
            params = {
                "currency": currency,
                "start_timestamp": start,
                "end_timestamp": cursor,
                "resolution": self.resolution,
            }
            path = (
                self.root / "public-dvol" / currency / self.resolution / f"{start}-{cursor}.json.gz"
            )
            body, rows, next_end = self.page(path, params, sample=True)
            self.seed_tail(currency, uint(state["target"]), rows)
            self.commit_page(state, path, body, rows, next_end)
            self.write(checkpoint_path, canonical(state), replace=True)
            pages += 1
        return pages

    def finish_tail(self, state: dict[str, Any]) -> None:
        interval = dvol_interval(self.resolution)
        ranges = state["coverage_ranges"]
        previous = state.get("observed_through")
        observed = [end for _, end in ranges]
        if previous is not None:
            observed.append(uint(previous))
        latest = max(observed, default=None)
        if latest is not None:
            latest = uint(latest)
            missing = coverage_holes(ranges, uint(state["start"]), latest, interval)
            state.update(
                observed_through=latest,
                known_missing=missing,
                anchor=missing[0][0] if missing else latest,
                pending_after=latest + interval,
            )
        state.update(revision_coverage=[state["start"], state["target"]], final=False)

    def sync_tail(self, currency: str, end: int, *, max_pages: int | None) -> int:
        path = self.tail_path(currency)
        state = read_json(path)
        self.check_tail(state, currency)
        if state["complete"]:
            if end <= uint(state["target"]):
                return 0
            state.update(
                start=uint(state["anchor"]),
                target=end,
                next_end=end,
                complete=False,
                coverage_ranges=[],
            )
        self.write(path, canonical(state), replace=True)
        pages = 0
        while not state["complete"] and (max_pages is None or pages < max_pages):
            heavy_allowed()
            start, cursor = uint(state["start"]), uint(state["next_end"])
            params = {
                "currency": currency,
                "start_timestamp": start,
                "end_timestamp": cursor,
                "resolution": self.resolution,
            }
            page = (
                self.root
                / "public-dvol"
                / currency
                / self.resolution
                / "tail"
                / f"{start}-{state['target']}-{cursor}.json.gz"
            )
            body, rows, next_end = self.page(page, params)
            state["coverage_ranges"] = merge_coverage(
                state["coverage_ranges"], rows, dvol_interval(self.resolution)
            )
            self.commit_page(state, page, body, rows, next_end)
            if state["complete"]:
                self.finish_tail(state)
            self.write(path, canonical(state), replace=True)
            pages += 1
        return pages

    def current(self, currency: str, end: int) -> bool:
        main_path = self.state / f"dvol-{currency}-{self.resolution}.json"
        if not main_path.exists() or not self.tail_path(currency).exists():
            return False
        main, tail = read_json(main_path), read_json(self.tail_path(currency))
        return bool(main["complete"] and tail["complete"] and uint(tail["target"]) >= end)


# ---------------------------------------------------------------- one pass


GROWTH: Growth | None = None  # the growth counters of the latest pass (pass_growth)


def pass_growth(cfg: dict[str, Any]) -> Growth:
    """The growth counters of a pass, <root>/manifests/growth/archive.json, with the guard and
    window of its config. They take over the counts the latest pass's counters of the same root
    still hold, as mirror's and venues' module-level counters keep theirs: a flush that failed as
    that pass ended (the guard failing right then) keeps its counts for the next flush, and a new
    pass must not drop them (the deletions of prune_dailies among them would leave growth reading
    too high)."""
    global GROWTH  # noqa: PLW0603 -- The counts outlive a pass, like mirror's and venues' counters.
    root = Path(cfg["root"])
    made = Growth(
        TOOL,
        root,
        lambda: history_guard(cfg, need_receipt=True),
        lambda: int(cfg["rolling"]["growth_window_days"]),
        utc_ms,
        LOG.warning,
    )
    previous = GROWTH
    GROWTH = made
    if previous is not None and previous.root == root:
        with previous.lock:
            made.pending, previous.pending = previous.pending, {}
    return made


@dataclass(frozen=True)
class Work:
    """One pass: the config read at its start, the paths and limits derived from it and the
    pass's growth counters (pass_growth: <root>/manifests/growth/archive.json, flushed when the
    pass ends; counts a failed flush kept go on to the next pass)."""

    cfg: dict[str, Any]
    http: HTTP
    root: Path
    state: Path
    floor: Floor
    mbit: int
    growth: Growth

    @classmethod
    def of(cls, cfg: dict[str, Any], http: HTTP) -> Work:
        root = Path(cfg["root"])
        growth = pass_growth(cfg)
        return cls(cfg, http, root, root / STATE, Floor.of(cfg), int(cfg["mbit"][TOOL]), growth)

    def require_guard(self) -> None:
        verdict = history_guard(self.cfg, need_receipt=True)
        if verdict:
            raise DiskWaitError(verdict)


def report(work: Work, **fields: object) -> None:
    """state/status.json, under the guard like every other write of the pass."""
    work.require_guard()
    publish(
        work.state / "status.json",
        canonical({"owner": OWNER, "at_ms": utc_ms(), **fields}),
        replace=True,
    )


@dataclass
class Refusals:
    """state/aggTrades-refused.json: every row refused for a reason of its own (key -> reason,
    first and last seen, count, the traversal that saw it last); cleared when the row succeeds.
    A traversal runs from the newest row to the oldest across batches; a row refused in the open
    traversal is not requested again before the next one (a refusal costs a .CHECKSUM request
    and maybe a re-hash of a multi-GB held file)."""

    path: Path
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)
    traversal: int = 0
    open: bool = False
    changed: bool = False

    @classmethod
    def load(cls, path: Path) -> Refusals:
        found = cls(path)
        if path.exists():
            saved = read_json(path)
            rows, traversal = saved.get("rows"), saved.get("traversal")
            if isinstance(rows, dict):
                found.rows = {
                    key: value
                    for key, value in rows.items()
                    if isinstance(key, str) and isinstance(value, dict)
                }
            if type(traversal) is int and traversal >= 0:
                found.traversal = traversal
                found.open = saved.get("open") is True
        return found

    def begin(self) -> None:
        """Open the next traversal unless one is open (a batch that stopped early resumes it).
        Saved with the first refusal it records; without one there is nothing to skip."""
        if not self.open:
            self.traversal += 1
            self.open = True

    def finish(self) -> None:
        """Close the traversal; saved whenever a refusal exists, so the next one asks again."""
        self.open = False
        self.changed = self.changed or bool(self.rows)

    def seen_now(self, key: str) -> bool:
        """Refused already in the open traversal: skipped without a request until the next."""
        row = self.rows.get(key)
        return self.open and row is not None and row.get("traversal") == self.traversal

    def record(self, key: str, reason: str, at_ms: int) -> None:
        old = self.rows.get(key, {})
        self.rows[key] = {
            "reason": reason,
            "first_seen_ms": old.get("first_seen_ms", at_ms),
            "last_seen_ms": at_ms,
            "count": int(old.get("count", 0)) + 1,
            "traversal": self.traversal,
        }
        self.changed = True

    def clear(self, key: str) -> None:
        if self.rows.pop(key, None) is not None:
            self.changed = True

    def retain(self, keys: set[str]) -> None:
        for key in [key for key in self.rows if key not in keys]:
            self.clear(key)

    def save(self) -> None:
        if self.changed:
            body = {"owner": OWNER, "rows": self.rows, "traversal": self.traversal}
            publish(self.path, canonical({**body, "open": self.open}), replace=True)
            self.changed = False

    def summary(self) -> dict[str, Any]:
        keys = sorted(self.rows)
        return {
            "count": len(keys),
            "rows": {key: self.rows[key] for key in keys[:REPORT_LIST]},
        }


def file_level(exc: urllib.error.HTTPError) -> bool:
    """An HTTP 4xx other than 403, 418 and 429 belongs to one file; the rest is an outage. A
    missing object answers 404 NoSuchKey (measured 2026-11-27 on data.binance.vision for a
    missing .zip and .CHECKSUM, CloudFront from S3), so a 403 is the CDN or WAF refusing this
    caller, which PublicHTTP retries like 418/429 before the pass stops."""
    return HTTP_CLIENT <= exc.code < HTTP_SERVER and exc.code not in PASS_WIDE_HTTP


@dataclass(frozen=True)
class PassResult:
    traversed: bool
    complete: bool
    downloaded: int
    refused: int
    blocked_rows: int
    rolled_off: int = 0


def fetch_one(work: Work, downloader: Downloader, row: Archive, refusals: Refusals) -> str:
    work.require_guard()
    try:
        outcome = downloader.fetch(row)
    except FloorYearError:
        raise  # the floor year, not this file: the pass ends, nothing recorded for the row
    except RefusedError as exc:
        refusals.record(row.key, str(exc), utc_ms())
        return "refused"
    except urllib.error.HTTPError as exc:
        if not file_level(exc):
            raise
        with contextlib.suppress(OSError):
            exc.close()
        refusals.record(row.key, f"HTTP {exc.code}", utc_ms())
        return "refused"
    refusals.clear(row.key)
    return outcome


def placed(root: Path, row: Archive) -> str:
    """quiet (held and sealed, no leftover partial: nothing to write, no request), held (a file
    to re-verify) or missing (to download; a refused destination is recorded by the fetch)."""
    try:
        path = destination(root, row)
    except RefusedError:
        return "missing"
    if unchanged(path, row) and not partial_state(part_path(path)).exists():
        return "quiet"
    return "held" if path.exists() else "missing"


def quiet(root: Path, row: Archive) -> bool:
    return placed(root, row) == "quiet"


@dataclass
class Batch:
    """One fetch_batch: its refusals and counters, the plan's keys (newest first), the last row
    whose file the provider answered, and its downloader (the pass's guard before every write;
    each archive that lands counted in the pass's growth counters)."""

    work: Work
    refusals: Refusals
    digest: str
    files: int
    keys: tuple[str, ...] = ()
    done: int = 0
    downloaded: int = 0
    blocked_rows: int = 0
    rolled_off: int = 0
    answered: str | None = None
    downloader: Downloader = field(init=False)

    def __post_init__(self) -> None:
        work = self.work
        self.downloader = Downloader(
            work.http,
            work.root,
            work.floor,
            work.mbit,
            work.require_guard,
            self.landed,
            self.in_floor,
        )

    def in_floor(self, row: Archive) -> bool:
        """The downloader's landing admission: the row is still at or after the rolled-off floor
        year, floor-year.json read now, right before the link (PR2 integrated review, contracts 3:
        skipped() reads it only before the fetch). An unreadable floor-year.json ends the pass
        (FloorYearError, which fetch_one does not record), as it does in skipped(): an outage of
        the floor is never recorded as this row's refusal; the verified part stays for the next
        pass."""
        try:
            first = scope_of(self.work.cfg, self.work.root)["first_month"]
        except RefusedError as exc:
            raise FloorYearError(str(exc)) from exc
        return in_scope(row, first)

    def landed(self, row: Archive) -> None:
        """The downloader's landing hook: the archive counts in the growth counters, steady or
        backfill by the period its name ends with (a Spark part names none: backfill)."""
        self.work.growth.landed(row.size, growth_period_end(Path(row.key).name))

    def result(self, *, traversed: bool, complete: bool = False) -> PassResult:
        return PassResult(
            traversed=traversed,
            complete=complete,
            downloaded=self.downloaded,
            refused=len(self.refusals.rows),
            blocked_rows=self.blocked_rows,
            rolled_off=self.rolled_off,
        )

    def skipped(self, row: Archive) -> bool:
        """Refused already in this traversal, or now before the rolled-off floor year (history_move
        writes floor-year.json before it deletes that year: it is read again before each fetch)."""
        if self.refusals.seen_now(row.key):
            return True
        if not in_scope(row, scope_of(self.work.cfg, self.work.root)["first_month"]):
            self.rolled_off += 1
            return True
        return False

    def provider_answers(self, failed: Archive) -> bool:
        """Whether data.binance.vision answers another file now: the .CHECKSUM of the row it last
        answered in this batch, else of the newest other row of the plan. Any answer counts (a
        404 too); a 403, 5xx, rate limit or transport failure means an outage. One request
        (retried by PublicHTTP), made only after a failure that would otherwise end the pass."""
        candidates = (self.answered, *self.keys)
        key = next((key for key in candidates if key is not None and key != failed.key), None)
        if key is None:
            return False
        try:
            self.work.http.small(GET_URL + urllib.parse.quote(key, safe="/") + ".CHECKSUM")
        except urllib.error.HTTPError as exc:
            with contextlib.suppress(OSError):
                exc.close()
            return file_level(exc)
        except NETWORK_ERRORS:
            return False
        except RefusedError:
            return True  # an answer this tool refuses (its status or size) is still an answer
        return True

    def fetch(self, row: Archive) -> None:
        """fetch_one, then a failure that would end the pass but belongs to this one file is its
        refusal too (skipped until the next traversal), so one stuck row never stops every batch:
        a 403 or 5xx answer for it (after PublicHTTP's retries) while the provider answers
        another file's .CHECKSUM, or a local OSError of this file (EIO, a vanished or unreadable
        file) while the guard passes. A rate limit or IP ban, a transport failure, an OSError
        without a number or of PASS_WIDE_ERRNOS (filesystem full or read-only, network, process
        limits), a lost disk, the floor, an unreadable floor year (FloorYearError) and a shutdown
        still end the pass, and an outage is never recorded as a per-file refusal."""
        try:
            outcome = fetch_one(self.work, self.downloader, row, self.refusals)
        except urllib.error.HTTPError as exc:
            if exc.code in RATE_LIMITED or not self.provider_answers(row):
                raise
            with contextlib.suppress(OSError):
                exc.close()
            reason = f"HTTP {exc.code} for this file while the provider answers another"
            self.refusals.record(row.key, reason, utc_ms())
            outcome = "refused"
        except NETWORK_ERRORS:
            raise
        except OSError as exc:
            self.work.require_guard()  # a disk gone away: DiskWaitError, nothing recorded
            if exc.errno is None or exc.errno in PASS_WIDE_ERRNOS:
                raise
            self.refusals.record(row.key, f"local {type(exc).__name__}: {exc}", utc_ms())
            outcome = "refused"
        if outcome in {"rechecked", "downloaded"}:
            self.answered = row.key
        self.downloaded += outcome == "downloaded"
        self.rolled_off += outcome == "rolled"
        report(
            self.work,
            status="fetching",
            plan_sha256=self.digest,
            done=self.done,
            files=self.files,
            key=row.key,
            outcome=outcome,
            refused=len(self.refusals.rows),
        )

    def reseal(self, rows: list[Archive]) -> list[Archive]:
        """Sweep 1, every batch: a quiet row costs a stat and a mark read; a held file without a
        fresh seal is re-verified now, also of a blocked symbol (a block stops new downloads, not
        the re-seal history_move's prune-nvme waits for after the move). Returns the missing
        rows, newest first, for sweep 2."""
        missing: list[Archive] = []
        for row in rows:
            where = placed(self.work.root, row)
            if where == "missing":
                missing.append(row)
                continue
            self.done += 1
            if where == "quiet":
                self.refusals.clear(row.key)
            elif not self.skipped(row):
                self.fetch(row)
        return missing

    def download(self, rows: list[Archive], blocked: dict[str, str]) -> bool:
        """Sweep 2: the missing rows of unblocked symbols, at most ZIP_BATCH_FILES downloads.
        False when the batch stopped early (the traversal stays open)."""
        for row in rows:
            if row.symbol in blocked:
                self.blocked_rows += 1
                continue
            if self.skipped(row):
                continue
            if self.downloaded >= ZIP_BATCH_FILES:
                return False
            self.done += 1
            self.fetch(row)
        return True


def fetch_batch(
    work: Work, rows: list[Archive], digest: str, blocked: dict[str, str]
) -> PassResult:
    """Sweep 1 re-seals held files, sweep 2 downloads the missing rows newest first (Batch). A
    per-file refusal, also a stuck row (Batch.fetch), is recorded and skipped, the pass
    continues. At most ZIP_BATCH_FILES downloads per batch; the next batch starts again at the
    newest row of the same traversal."""
    refusals = Refusals.load(work.state / REFUSED_NAME)
    refusals.retain({row.key for row in rows})
    refusals.begin()
    batch = Batch(work, refusals, digest, len(rows), tuple(row.key for row in rows))
    disk_lost = False
    try:
        if not batch.download(batch.reseal(rows), blocked):
            return batch.result(traversed=False)
        refusals.finish()
        complete = not refusals.rows and not blocked and not batch.rolled_off
        if complete:
            work.require_guard()
            publish(
                work.state / COMPLETE_NAME,
                canonical({"plan_sha256": digest, "at_ms": utc_ms()}),
                replace=True,
            )
        return batch.result(traversed=True, complete=complete)
    except DiskWaitError:
        disk_lost = True
        raise
    finally:
        if not disk_lost and not history_guard(work.cfg, need_receipt=True):
            refusals.save()


def daily_folder(root: Path, symbol: str) -> Path:
    folder = root / DAILY_FOLDER / symbol
    current = folder
    while current != root:
        if current.is_symlink():
            raise RefusedError(f"daily folder symlink refused: {current}")
        current = current.parent
    return folder


def drop_daily(work: Work, folder: Path, base: str, suffixes: set[str]) -> int:
    """Delete one covered daily ZIP and its sidecars: our mark, our own partial pair and the
    mirror .ok mark; anything else (an unowned partial, a symlink) is kept. The ZIP counts as
    deleted in the growth counters (its sidecars never landed as data: not counted)."""
    members = [base] if "" in suffixes else []
    members += [base + suffix for suffix in (MARK_SUFFIX, MIRROR_MARK) if suffix in suffixes]
    part = folder / (base + PART_SUFFIX)
    owned = False
    if partial_state(part).exists() and not partial_state(part).is_symlink():
        with contextlib.suppress(RefusedError):
            owned = read_json(partial_state(part)).get("owner") == OWNER
    if owned:
        members += [part.name, partial_state(part).name]
    gone = 0
    for name in members:
        path = folder / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode):
            continue
        work.require_guard()
        path.unlink()
        if name == base:
            gone += 1
            work.growth.deleted(info.st_size, growth_period_end(base), growth_mtime_ms(info))
    if members:
        fsync_dir(folder)
    return gone


def prune_dailies(work: Work, rows: list[Archive]) -> int:
    """Decision DATA-TOOLS-DESIGN-ANSWERS-20261127 item 2: a daily ZIP goes once the monthly ZIP of
    the same symbol-month holds a sealed mark of this tool (unchanged against its plan row)."""
    sealed: dict[str, dict[str, Archive]] = {}
    for row in rows:
        if row.kind == "monthly" and row.month is not None and quiet(work.root, row):
            sealed.setdefault(row.symbol, {})[row.month] = row
    deleted = 0
    for symbol, months in sorted(sealed.items()):
        folder = daily_folder(work.root, symbol)
        try:
            with os.scandir(folder) as entries:
                names = sorted(entry.name for entry in entries)
        except FileNotFoundError:
            continue
        groups: dict[tuple[str, str], set[str]] = {}
        for name in names:
            found = DAILY_ZIP.fullmatch(name)
            if found and found["symbol"] == symbol and found["month"] in months:
                groups.setdefault((found["month"], found["base"]), set()).add(found["suffix"])
        for (month, base), suffixes in sorted(groups.items()):
            if not quiet(work.root, months[month]):
                continue  # the monthly changed since the scan: keep the daily
            deleted += drop_daily(work, folder, base, suffixes)
    return deleted


def load_plan(
    http: HTTP, state: Path, scope: dict[str, Any], *, guard: Callable[[], None] = admit_all
) -> tuple[dict[str, Any], list[Archive], dict[str, str], str]:
    """The working plan: a v1 plan or none is replaced by a fresh format-2 listing; a saved
    format-2 plan is validated before any re-listing, and re-listed daily or on a scope change."""
    path = state / PLAN_NAME
    previous = read_json(path) if path.exists() else None
    if previous is None or previous.get("owner") != PLAN_OWNER:
        plan = build_plan(http, state, scope, None, guard=guard)
        guard()
        publish(path, canonical(plan), replace=True)
    else:
        plan_rows(previous)
        due = utc_ms() - uint(previous.get("listed_at_ms")) >= DAY_MS
        if due or previous.get("scope") != scope:
            plan = build_plan(http, state, scope, previous, guard=guard)
            guard()
            publish(path, canonical(plan), replace=True)
        else:
            plan = previous
    rows, blocked = plan_rows(plan)
    return plan, rows, blocked, hashlib.sha256(canonical(plan)).hexdigest()


def dvol_batch(work: Work, archive_remaining: int) -> bool:
    dvol = DVOL(
        work.http, work.root, work.state, work.floor, work.require_guard, work.growth.landed
    )
    target = utc_ms()
    estimates = {currency: dvol.estimate(currency, target) for currency in ("BTC", "ETH")}
    needed = archive_remaining + sum(
        dvol.pending_estimate(currency, estimate) for currency, estimate in estimates.items()
    )
    # Samples are durable separately; the health report stays small and readable.
    report(
        work,
        status="dvol-estimated",
        capacity=work.floor.space(work.root, needed),
        estimates={
            currency: {
                key: value
                for key, value in estimate.items()
                if key not in {"sample_request", "sample_response"}
            }
            for currency, estimate in estimates.items()
        },
    )
    complete = True
    for currency in ("BTC", "ETH"):
        report(work, status="dvol", currency=currency)
        dvol.sync(currency, target, max_pages=25)
        complete = complete and dvol.current(currency, target)
    return complete


# A Deribit outage or a refused DVOL page or checkpoint: reported, the aggTrades pass goes on.
DVOL_REFUSALS = (
    RefusedError,
    ValueError,
    HTTPException,
    urllib.error.URLError,
    TimeoutError,
    ConnectionError,
)


def close_http_error(exc: BaseException) -> None:
    """Close an HTTP error answer that a handler consumes: an HTTPError holds its response, which
    otherwise only the garbage collector closes (with a ResourceWarning)."""
    if isinstance(exc, urllib.error.HTTPError):
        with contextlib.suppress(OSError):
            exc.close()


def dvol_pass(work: Work, remaining: int) -> tuple[bool, str]:
    """(complete, refusal): DVOL runs before the ZIPs, so its refusal must not stop them; a lost
    disk (DiskWaitError), the floor, a shutdown and a local OSError still end the pass."""
    try:
        return dvol_batch(work, remaining), ""
    except DVOL_REFUSALS as exc:
        close_http_error(exc)
        LOG.warning("DVOL refused, the aggTrades pass continues: %s", exc)
        return False, f"{type(exc).__name__}: {exc}"


def cycle(work: Work) -> str:
    """One pass (traverse): asof-pass-complete (every row held, nothing refused or blocked, DVOL
    current), asof-pass-settled (the traversal settled every row and DVOL is current or refused:
    refusals and blocks are reported and retried next traversal) or continuing (more to do now).
    The pass's growth counters are flushed when it ends, whatever ended it (Growth.flush: under
    the guard, it never raises): each pass covers its day, and only archives that landed count."""
    try:
        return traverse(work)
    finally:
        work.growth.flush()


def traverse(work: Work) -> str:
    """cycle's pass: the plan, DVOL, one batch (fetch_batch), covered dailies and the report."""
    heavy_allowed()
    work.require_guard()
    mkdir(work.state)
    scope = scope_of(work.cfg, work.root)
    plan, rows, blocked, digest = load_plan(work.http, work.state, scope, guard=work.require_guard)
    remaining, size_changed = remaining_bytes(work.root, rows)
    report(
        work,
        status="preflight",
        plan_sha256=digest,
        capacity=work.floor.space(work.root, remaining),
        selected_bytes=plan["selected_bytes"],
        selected_files=len(rows),
        blocked=blocked,
        held_size_changed=size_changed,
    )
    try:
        dvol_complete, dvol_refused = dvol_pass(work, remaining)
        result = fetch_batch(work, rows, digest, blocked)
    except FloorReached:
        prune_dailies(work, rows)  # frees covered dailies; never anything else
        raise
    pruned = prune_dailies(work, rows) if result.traversed else 0
    report(
        work,
        status="pass",
        plan_sha256=digest,
        traversed=result.traversed,
        complete=result.complete,
        downloaded=result.downloaded,
        refused=Refusals.load(work.state / REFUSED_NAME).summary(),
        blocked=blocked,
        blocked_rows=result.blocked_rows,
        rolled_off=result.rolled_off,
        pruned_dailies=pruned,
        dvol_refused=dvol_refused,
    )
    if not result.traversed or not (dvol_complete or dvol_refused):
        return "continuing"
    return "asof-pass-complete" if result.complete and dvol_complete else "asof-pass-settled"


def dvol_tails(state: Path) -> dict[str, Any]:
    tails = {}
    for currency in ("BTC", "ETH"):
        path = state / f"dvol-{currency}-{DVOL_RESOLUTION}-tail.json"
        if path.exists():
            tail = read_json(path)
            tails[currency] = {
                key: tail[key]
                for key in (
                    "observed_through",
                    "pending_after",
                    "known_missing",
                    "final",
                    "revision_coverage",
                    "complete",
                    "target",
                )
            }
    return tails


def safe_report(work: Work, **fields: object) -> None:
    """A status line written only while the guard passes; a lost disk never raises here."""
    with contextlib.suppress(OSError, RefusedError, DiskWaitError):
        report(work, **fields)


def last_status(work: Work, outcome: str) -> None:
    """The pass's last status line, with the DVOL tails, written after cycle returned; a failure
    here (an unreadable DVOL tail, an OSError) ends the pass like one inside cycle."""
    report(work, status=outcome, dvol_tails=dvol_tails(work.state))


def one_pass(work: Work) -> None:
    """One cycle, its last status (last_status) and its wait, fenced to the root; every refusal
    keeps all history (never evicts). A pass that settled waits COMPLETE_WAIT_S, so refusals
    retry once an hour."""
    with fenced(work.root):
        try:
            outcome = cycle(work)
            last_status(work, outcome)
            if outcome != "continuing":
                wait(COMPLETE_WAIT_S)
        except DiskWaitError:
            return  # the loop re-runs the guard and logs the verdict change
        except PausedError as exc:
            safe_report(work, status="paused", reason=str(exc))
            if STOP.is_set():
                raise
            wait(PAUSED_WAIT_S)
        except FloorReached as exc:
            safe_report(work, status="deferred-floor", reason=str(exc))
            LOG.warning("deferred-floor: %s", exc)
            wait(FLOOR_WAIT_S)
        except (RefusedError, OSError, ValueError, ET.ParseError, HTTPException) as exc:
            close_http_error(exc)  # an HTTP error answer that ended the pass
            if history_guard(work.cfg, need_receipt=True):
                return  # the disk went away mid-pass: the loop's 5-minute guard wait, no 10
            safe_report(work, status="refused", reason=str(exc))
            LOG.exception("history preserved")
            wait(REFUSED_WAIT_S)


def run_loop(config: Path, http: HTTP) -> None:
    """Wait for the guard (one log line per verdict change, re-check every 5 min), then pass
    after pass; the config is read again before every pass."""
    last: str | None = None
    while not STOP.is_set():
        cfg: dict[str, Any] | None = None
        try:
            cfg = load_config(config)
        except ConfigError as exc:
            verdict = f"config: {exc}"
        else:
            verdict = history_guard(cfg, need_receipt=True)
        if verdict != last:
            if verdict:
                LOG.warning("WAITING_HISTORY_DISK %s", verdict)
            else:
                LOG.info("history disk ready: %s", config)
            last = verdict
        try:
            if verdict or cfg is None:
                wait(GUARD_RECHECK_S)
                continue
            one_pass(Work.of(cfg, http))
        except PausedError:
            return


def run_worker(config: Path, run_dir: Path, http: HTTP) -> int:
    """The worker lock lives in the NVMe run dir and is taken before the guard, so a worker that
    waits for the disk still holds it (the supervisor can find and reload it)."""
    run_dir.mkdir(mode=RUN_DIR_MODE, parents=True, exist_ok=True)
    lock_path = run_dir / WORKER_LOCK
    if lock_path.is_symlink():
        LOG.error("worker lock is a symlink: %s", lock_path)
        return 1
    with lock_path.open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            LOG.error("another public_market_history worker holds %s", lock_path)  # noqa: TRY400 -- A held lock, not a crash.
            return 1
        run_loop(config, http)
    return 0


def check(config: Path, run_dir: Path, cfg: dict[str, Any]) -> int:
    """Read-only: config, run dir and guard verdict; creates and writes nothing."""
    verdict = history_guard(cfg, need_receipt=True)
    print(
        canonical(
            {
                "tool": "public_market_history",
                "config": str(config),
                "root": cfg["root"],
                "run_dir": str(run_dir),
                "from": cfg["trades"]["binance"]["from"],
                "guard": verdict or "ok",
            }
        ).decode()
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
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr
    )
    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        LOG.error("config refused: %s", exc)  # noqa: TRY400 -- A config refusal, not a crash.
        return 2
    if problem := run_dir_problem(args.run_dir, cfg):
        LOG.error("REFUSED: %s", problem)
        return 2
    run_dir = Path(cfg["run_dir"])
    if args.command == "check":
        return check(args.config, run_dir, cfg)

    def stop(_number: int, _frame: object) -> None:
        STOP.set()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        return run_worker(args.config, run_dir, PublicHTTP())
    except PausedError:
        return 0
    except (RefusedError, OSError, ValueError, ET.ParseError, HTTPException):
        LOG.exception("history stopped without deleting data")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
