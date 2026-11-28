# ruff: noqa: INP001 -- Standalone router payload, deployed without a package.
"""Mirror of Binance's official public archive (data.binance.vision) on trader-vps, stage by
stage.

The user approved the downloads on 2026-10-15 ("download what you need"; line 300 Mbit/s, no data
cap). Phase 12 plan (.cache/p12-design/PLAN.md) stage 1: monthly 1m trade klines, 1m mark-price
klines and monthly funding rates of every USD-M crypto USDT/USDC perpetual folder (delisted ones
included, for survivorship). The program's own importer (task BT5) normalises these files later;
until then the zips are kept, verified against Binance's .CHECKSUM.

Scope (HISTORY-DESIGN 1.2 and the user's decisions of 2026-11-27): USD-M only
(COIN-M-REMOVED-20261127: nothing under data/futures/cm is listed or fetched); crypto USDT/USDC
perpetuals only (DATA-TOOLS-DESIGN-ANSWERS-20261127 (1), CRYPTO_RULE below: TradFi perpetuals and
tokenized gold, XAUT and PAXG, are not downloaded); no dated contracts (decision (4): their klines
and mark-price folders are no longer listed or fetched, the files already held are kept); no trade
files (Binance trade history has one tool, public_market_history.py). dest_of accepts a key only for
the five datasets klines and markPriceKlines (both under 1m/), fundingRate, metrics and bookDepth,
of a symbol without "_"; every other key (an aggTrades or cm row of an older manifest or retry list,
a dated contract) counts "invalid" and is never fetched; so does a row of a retry list or of a
manifest listed before the current CRYPTO_RULE (no classification under it in its summary) whose
folder that rule leaves out (judged by an exchangeInfo answer, see below). Files of removed rows
that are already held are never deleted by mirror. Every listing takes the classes from one keyless
fapi exchangeInfo answer (a server error answer, 5xx, is asked again: at most 3 tries) and lists
only the folders CRYPTO_RULE admits. A sync passes the answer of its stage 1 listing on to its daily
listing, to the daily fetch's retry rows and to the stage 2 extension. A fetch with rows to judge
and no answer passed in asks for one of its own (a `fetch <stage>` by hand, or the sync's resume of
an unfinished stage 1 from an older manifest: when that stage then completes, the night asks twice),
and so does a stage 2 extension after a stage 1 still unfinished tonight. The stage 1 and stage 2
summaries record the rule, the exchangeInfo sha256, every excluded folder with its reason and the
folders admitted by name alone. A folder exchangeInfo no longer lists keeps the TradFi or quote
class an earlier summary recorded for it (the best recorded evidence, recorded_classes); only a
folder without one is judged by its name.

    python -I mirror.py COMMAND [--config C] [--run-dir R], COMMAND one of
    check           read-only: parses the config (exit 2 when malformed) and prints the guard's
                    verdict as one JSON line, with the disk present also the number of files in
                    the unverifiable register (see Pass record); exit 0 when code and config are
                    sound, also with the disk absent; it writes, creates and locks nothing (nor
                    does --help)
    list  <stage>   write the manifest (every key, size, last-modified) and totals
    fetch <stage>   download what the manifest lists; resumable; verified
    sync            one whole pass: new monthly files of stage 1, plus the DAILY files of the
                    current and previous month (a month's monthly file appears only after the month
                    ends; daily files appear the next day); then stage 2 forward once
                    manifests/stage2.complete exists; then the pass record
    loop            the supervised worker (start-public-market.sh mode mirror: mirror.py loop
                    --config /data/recorder/history.json
                    --run-dir /data/recorder/public-market-run): waits for the history
                    disk, resumes an unfinished stage 1 at once (what start-recorder.sh's
                    'fetch 1' did), then runs sync every day at 15:30 UTC (after a list, fetch or
                    sync command that holds the lock)
    <stage> is 1, daily or 2.

Config (HISTORY-DESIGN 3.3; default /data/recorder/history.json, schema 1, the closed schema of
history_move.py, refused with exit 2 when malformed; the loop reads it again before every pass, like
venues and public_market_history, and waits while it is malformed or names another root or run dir,
which needs a restart): root is where mirror writes (/history/archive); run_dir its NVMe program
state (--run-dir, when given, must name that same folder: history_move.py reads the pass record
there); floor the free-space floor; mbit.mirror the byte cap in Mbit/s, 0 = none
(HISTORY-DAILY-FULLSPEED-20261125; the 15:30 UTC schedule and the request pacing stay).

Guard (history_guard, HISTORY-DESIGN 3.1, copied verbatim from history_move.py: a test keeps the
copies AST-identical), called with need_receipt (item 7: the complete move receipt) before the
first write and again before every file, mkdir, manifest, retry, complete, register or mark write
and every delete (drop_daily included). A failing guard writes and deletes nothing: list, fetch and
sync refuse (exit 1); the loop waits, checks again every 5 minutes, logs one line per verdict change
and never exits on a missing disk. Floor (HISTORY-DESIGN 1.3, the rule of every history tool): a
file is fetched only when the free space of the root's filesystem (f_bavail x f_frsize) minus the
files in flight minus its size stays at or above int(floor.share x total) + floor.extra_bytes; else
it is "deferred": nothing is deleted, it goes to the retry list and its stage is not marked
complete.

Pass record (the interface of history_move.py prune-nvme, HISTORY-DESIGN 4.2): after a whole sync
that refused no held file (a file already on the root whose row ended neither ok nor skip; fetch
counts them as "held_refused"), <run_dir>/mirror.pass.json {"tool": "mirror", "root",
"finished_ms", "held_refused": 0}, written atomically (temporary name, fsync, rename). A held copy
that was never verified (no .ok mark, a mark without a sha256, or the first version's "<sha256>
NO_CHECKSUM" mark: history_move.py's mark_sha finds no digest in it either) whose key Binance still
publishes without a .CHECKSUM is no refusal: there is no verified copy to protect, and counting it
would withhold the record until Binance publishes that .CHECKSUM, perhaps never. fetch counts it
"unverifiable" instead, keeps it as it is (its new bytes wait in quarantine, its row in the retry
list) and records it once in the register <root>/manifests/mirror-unverifiable.json {"schema": 1,
"files": {key: {"reason", "first_seen", "last_seen"}}}; its entry goes when the key verifies or its
file is gone; check reports the count. Mirror holds no trade data and does not read
manifests/rolling.

Growth counters (design change ROLL-GROWTH-COUNTERS, read by history_move.py roll): every file that
lands (verified, renamed into place) and every zip drop_daily deletes is counted, per UTC day, in
<root>/manifests/growth/mirror.json {"schema": 1, "tool": "mirror", "updated_ms", "days":
{YYYY-MM-DD: {steady_landed, steady_deleted, backfill_landed, backfill_deleted}}} (bytes, the last
62 days). A file is steady when the period its name ends with (a day or a month) ended within the
config's rolling.growth_window_days before the day it lands (for a deleted zip: the day it landed,
its mtime), and after the move receipt's completed_ms (data older than the counters is backfill
whenever it lands; for a deleted zip: its month ended after it), else backfill; a re-published
file that replaces a held copy counts the held copy as deleted with the landing's kind. The file
is rewritten atomically under the guard at the end of every fetch (also a failed one) and every 5
minutes while files land; quarantined bytes, marks, manifests and registers are not counted.

Old months rarely change: the history is downloaded once, and a file Binance re-publishes (a newer
LastModified in a later listing) is fetched and verified again. Afterwards only new days and months
arrive (about 0.15 GB a day).

Safety (LA-1 of .cache/p17-design/PLAN.md): the manifest is written atomically and its summary
keeps the row count and the sha256 (a fetch refuses a manifest that does not match);
manifests/stage<N>.complete is written only when every row of a whole pass ended "ok" or "skip",
failed, quarantined and deferred rows go to stage<N>.retry; an .ok mark holds the sha256 and the
LastModified; a file without a .CHECKSUM is kept in quarantine, never marked ok, and a copy of
that key already held stays as it is with its mark (a re-published version waits in quarantine,
its row in the retry list, until Binance publishes its .CHECKSUM); only keys of the expected shape
that stay under the root are fetched; once a month's monthly zip of klines or markPriceKlines
verifies, that month's daily zips of the same dataset and symbol are deleted. The nightly sync
re-lists only a completed stage; an unfinished stage resumes from its existing manifest.

Layout: <root>/<key> (the bucket's own paths) and manifests under <root>/manifests/; nothing of the
history goes to the NVMe. In the run dir only the locks mirror.lock (held by list, fetch and sync,
and by the loop during its sync) and mirror.loop.lock (one loop), and mirror.pass.json. The log
goes to stderr (the supervisor appends it to <run_dir>/mirror.log). Stdlib only; public data, no
key.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import logging
import os
import re
import stat
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, TypeGuard, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

ROOT = Path("/history/archive")  # the config's root, set by configure()
LIST_URL = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
GET_URL = "https://data.binance.vision/"
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
USER_AGENT = "trader-vps-archive-mirror/1"
RATE_BYTES_S = 0.0  # mbit.mirror of the config (configure); 0: no cap
CHUNK = 256 * 1024  # one read of a download (more than a second of tokens at 1 or 2 Mbit/s)
WORKERS = int(os.environ.get("MIRROR_WORKERS", "16"))

# stage -> list of (dataset prefix, interval folder or ""): USD-M only (COIN-M-REMOVED-20261127);
# the indexPriceKlines row is gone (it listed only the dated contracts, HISTORY-DESIGN 1.2)
STAGES = {
    "1": [
        ("data/futures/um/monthly/klines/", "1m/"),
        ("data/futures/um/monthly/markPriceKlines/", "1m/"),
        ("data/futures/um/monthly/fundingRate/", ""),
    ],
    # daily files of months whose monthly file does not exist yet (sync lists them with a month
    # filter)
    "daily": [
        ("data/futures/um/daily/klines/", "1m/"),
        ("data/futures/um/daily/markPriceKlines/", "1m/"),
    ],
}
SYNC_AT_UTC = (15, 30)  # Binance publishes the daily files at 08:00-14:00 UTC
# Symbols are upper-case ASCII, or CJK names that Binance lists as they are (for example the
# perpetuals named in Chinese, seen on 2026-10-16); the URL is percent-encoded by url_of().
SYM = r"[A-Z0-9_㐀-䶿一-鿿]+"
# The keys mirror fetches (HISTORY-DESIGN 1.2): USD-M, one of its five datasets (klines and
# markPriceKlines under 1m/), a symbol without "_" (dated contracts are not fetched, decision (4)).
PERP = r"[A-Z0-9㐀-䶿一-鿿]+"
KEY_RE = re.compile(
    rf"^data/futures/um/(monthly|daily)/"
    rf"(?:(?:klines|markPriceKlines)/{PERP}/1m/|(?:fundingRate|metrics|bookDepth)/{PERP}/)"
    rf"{PERP}-[A-Za-z0-9_.-]+\.zip$"
)
DROP_DATASETS = frozenset({"klines", "markPriceKlines"})  # the dailies drop_daily may delete
PUBLIC_HISTORY = ".public-history."  # public_market_history.py's marks and partials: never mirror's
MARK_FIELDS = 2  # sha256 LastModified
HELD_REFUSED = "held_refused"  # fetch's count of held files whose row ended neither ok nor skip
# fetch's count of the held files that were never verified and that Binance still publishes
# without a .CHECKSUM: no refusal (no verified copy to protect), recorded once in the register
UNVERIFIABLE = "unverifiable"
REGISTER_NAME = "mirror-unverifiable.json"  # <root>/manifests/: the register of those files
REGISTER_SCHEMA = 1
REGISTER_ENTRY = ("reason", "first_seen", "last_seen")
HALTED = "halted"  # a row left untouched because the guard failed during its fetch
# The program state in the NVMe run dir (HISTORY-DESIGN 1.3, 3.2): locks and the pass record.
SYNC_LOCK = "mirror.lock"
LOOP_LOCK = "mirror.loop.lock"
PROOF_NAME = "mirror.pass.json"
RUN_DIR_MODE = 0o700
GUARD_RETRY_S = 300.0  # the loop checks a failing guard again every 5 minutes (HISTORY-DESIGN 3.1)
# The history config, schema 1 (history_move.py: the same closed schema and checks).
CONFIG = "/data/recorder/history.json"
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
CFG: dict[str, Any] = {}  # the loaded config (configure); empty: the guard refuses every write
DAILY_NAME_RE = re.compile(r"(.+-\d{4}-\d{2})-\d{2}\.zip")
SHA_RE = re.compile(r"[0-9a-f]{64}")
HEADER = "key\tsize\tlast_modified"
HTTP_NOT_FOUND = 404
HTTP_SERVER_ERROR = 500  # fapi_get tries a 5xx answer again, never a 4xx one (418, 429)

log = logging.getLogger("mirror")


class ManifestError(Exception):
    """A manifest that cannot be read or does not match its summary: fetch refuses it."""


class GuardError(Exception):
    """The history-disk guard failed: nothing more is written or deleted and the pass stops (a
    command refuses, the loop waits for the disk)."""


class ConfigError(Exception):
    """The config file is missing or does not follow schema 1."""


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def wall_s() -> float:
    return time.time()  # noqa: TID251 -- Standalone router tool: the daily sync schedule.


def wall_ms() -> int:
    return time.time_ns() // 1_000_000  # noqa: TID251 -- Standalone router tool: the pass record time.


def mono_s() -> float:
    return time.monotonic()  # noqa: TID251 -- Standalone router tool: rate cap and progress.


def pause(seconds: float) -> None:
    time.sleep(seconds)  # noqa: TID251 -- Standalone router tool: retry back-off, rate cap, schedule.


def fsync_dir(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace_atomic(path: Path, data: bytes) -> None:
    """A crash leaves the old or the new file, never a torn one: .tmp, fsync, rename, folder
    fsync."""
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    fsync_dir(path.parent)


def write_atomic(path: Path, data: bytes) -> None:
    """replace_atomic of a file under the root, after the guard."""
    require_guard()
    replace_atomic(path, data)


# ---------------------------------------------------------------- config and guard
# The config checks and history_guard are copies of history_move.py's (one closed schema, one
# guard for every history tool); a test keeps them equal.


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


def require_guard() -> None:
    """GuardError unless the guard passes with the move receipt (mirror is a data tool)."""
    verdict = history_guard(CFG, need_receipt=True)
    if verdict:
        raise GuardError(verdict)


def make_dirs(folder: Path) -> None:
    """mkdir under the root, after the guard: only the missing folders strictly below the existing
    root, each made alone (no parents=True), so a root gone between the guard and this call (the
    disk detached, the bare mount point left) raises GuardError, or FileNotFoundError when it goes
    during the call, and nothing is made at or above it on the device below the mount
    (HISTORY-ON-USB; PR2 integrated review, data-safety 6)."""
    require_guard()
    if not folder.is_relative_to(ROOT):
        raise GuardError(f"folder outside the history root refused: {folder}")
    missing: list[Path] = []
    current = folder
    while not current.exists():
        if current == ROOT:
            raise GuardError(f"root-missing: {ROOT}; no folder is created")
        missing.append(current)
        current = current.parent
    for path in reversed(missing):
        path.mkdir(exist_ok=True)


def remove(path: Path) -> None:
    """unlink under the root (a missing file is fine), after the guard."""
    require_guard()
    path.unlink(missing_ok=True)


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


GROWTH: Growth | None = None  # mirror's growth counters under ROOT (growth())
MAKE_GROWTH = threading.Lock()  # one Growth per root, also when worker threads ask at once


def growth_window() -> int:
    """rolling.growth_window_days of the loaded config; 0 before one is loaded (then every file
    counts as backfill, never as growth)."""
    rolling = CFG.get("rolling")
    return int(rolling["growth_window_days"]) if isinstance(rolling, dict) else 0


def growth() -> Growth:
    """mirror's growth counters, <root>/manifests/growth/mirror.json (made at first use for the
    configured root; written under the guard by Growth.flush)."""
    global GROWTH  # noqa: PLW0603 -- One counter per run and root, like the loaded config.
    with MAKE_GROWTH:
        if GROWTH is None or GROWTH.root != ROOT:
            GROWTH = Growth(
                "mirror",
                ROOT,
                lambda: history_guard(CFG, need_receipt=True),
                growth_window,
                wall_ms,
                log.warning,
            )
        return GROWTH


def size_of(path: Path) -> int:
    """The size of a file (symlinks not followed), -1 when there is none."""
    try:
        return path.lstat().st_size
    except FileNotFoundError:
        return -1


def configure(cfg: dict[str, Any]) -> None:
    """Take the root, the guard's config and the byte cap from a loaded history.json."""
    global ROOT, CFG, RATE_BYTES_S  # noqa: PLW0603 -- The standalone script's one loaded config, read again every pass.
    CFG = cfg
    ROOT = Path(cfg["root"])
    RATE_BYTES_S = cfg["mbit"]["mirror"] * 1_000_000 / 8


def reload_config(path: Path) -> str:
    """Read history.json again at the start of a pass, so a changed floor, byte cap or rolling
    window needs no restart (PR2 integrated review, contracts 6: mirror read it once at start
    while venues and public_market_history read it every pass): "" when it was applied
    (configure); else why the loop waits (a malformed file, or one that names another root or
    run dir, which needs a restart)."""
    try:
        cfg = load_config(path)
    except ConfigError as exc:
        return f"config: {exc}"
    if cfg["root"] != CFG["root"] or cfg["run_dir"] != CFG["run_dir"]:
        return f"config: {path} names another root or run_dir; restart the loop to use it"
    configure(cfg)
    return ""


def stage_file(stage: str, suffix: str) -> Path:
    """manifests/stage<N><suffix>: .tsv, .summary.json, .complete or .retry."""
    return ROOT / "manifests" / f"stage{stage}{suffix}"


def dest_of(key: str) -> Path | None:
    """The local path of a listed key; None (with a warning) for a key outside KEY_RE (another
    venue, dataset or shape, a dated contract) or one whose path would leave ROOT."""
    if not KEY_RE.fullmatch(key):
        log.warning("skip %r: not a futures archive key of the expected shape", key)
        return None
    dest = ROOT / key
    if not dest.resolve().is_relative_to(ROOT.resolve()):
        log.warning("skip %r: its path leaves %s", key, ROOT)
        return None
    return dest


def url_of(key: str) -> str:
    """The download URL of a bucket key, percent-encoded (non-ASCII symbol names)."""
    return GET_URL + urllib.parse.quote(key, safe="/")


def close_http_error(exc: BaseException) -> None:
    """Close an HTTP error answer that a handler consumes: an HTTPError holds its response, which
    otherwise only the garbage collector closes (with a ResourceWarning)."""
    if isinstance(exc, urllib.error.HTTPError):
        with contextlib.suppress(OSError):
            exc.close()


def http_get(url: str, timeout: float = 60.0) -> bytes:
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 -- fixed https hosts
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https hosts
                return cast("bytes", r.read())
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                raise
            close_http_error(exc)
            pause(2**attempt)
        except OSError:
            pause(2**attempt)
    raise OSError(f"failed after retries: {url}")


def _text(node: ET.Element, tag: str) -> str:
    """The text of the child tag of an S3 listing element (AttributeError when it is absent)."""
    return cast("str", cast("ET.Element", node.find(NS + tag)).text)


def s3_list(
    prefix: str, delimiter: str = "/", start_after: str = ""
) -> tuple[list[str], list[tuple[str, int, str]]]:
    """All common prefixes and objects under a prefix (follows the marker pagination); with
    start_after, only those after that key (the S3 marker)."""
    prefixes: list[str] = []
    objects: list[tuple[str, int, str]] = []
    marker = start_after
    while True:
        q = {"delimiter": delimiter, "prefix": prefix}
        if marker:
            q["marker"] = marker
        root = ET.fromstring(http_get(f"{LIST_URL}?{urllib.parse.urlencode(q)}"))  # noqa: S314 -- the bucket listing of a fixed https host
        prefixes.extend(_text(cp, "Prefix") for cp in root.findall(f"{NS}CommonPrefixes"))
        objects.extend(
            (_text(c, "Key"), int(_text(c, "Size")), _text(c, "LastModified"))
            for c in root.findall(f"{NS}Contents")
        )
        if _text(root, "IsTruncated") != "true":
            return prefixes, objects
        nxt = root.find(f"{NS}NextMarker")
        marker = (
            nxt.text
            if nxt is not None and nxt.text
            else max([o[0] for o in objects[-1:]] + prefixes[-1:])
        )


def list_stage(
    stage: str, cat: Catalogue, month: str = ""
) -> tuple[list[tuple[str, int, str]], dict[str, Any]]:
    """Every zip of a stage in the folders CRYPTO_RULE admits, listed 8 folders at a time; with
    month (daily datasets) only that month. Keys of another shape, or leaving ROOT, are skipped
    with a warning. Returns the rows and the classification of the listed folders."""
    rows: list[tuple[str, int, str]] = []
    excluded: dict[str, str] = {}
    by_name: set[str] = set()
    with ThreadPoolExecutor(8) as pool:
        for dataset, interval in STAGES[stage]:
            symbol_prefixes, _ = s3_list(dataset)
            folders = {p.rstrip("/").rsplit("/", 1)[-1]: p for p in symbol_prefixes}
            chosen, out, named = cat.choose(folders)
            excluded |= out
            by_name |= set(named)
            log.info(
                "list %s: %d symbol folders, %d chosen, %d out of scope",
                dataset,
                len(symbol_prefixes),
                len(chosen),
                len(out),
            )

            def files_of(sp: str, interval: str = interval) -> list[tuple[str, int, str]]:
                symbol = sp.rstrip("/").rsplit("/", 1)[-1]
                name_prefix = (
                    f"{symbol}-{interval.rstrip('/')}-{month}" if month and interval else ""
                )
                _, objs = s3_list(sp + interval + name_prefix)
                return [
                    (k, s, m) for k, s, m in objs if k.endswith(".zip") and dest_of(k) is not None
                ]

            for found in pool.map(files_of, [folders[name] for name in chosen]):
                rows += found
    return rows, cat.classification(excluded, by_name)


def rows_text(rows: list[tuple[str, int, str]]) -> bytes:
    return (HEADER + "\n" + "".join(f"{k}\t{s}\t{m}\n" for k, s, m in rows)).encode("utf-8")


def parse_rows(data: bytes, name: str) -> list[tuple[str, int, str]]:
    try:
        lines = data.decode("utf-8").split("\n")
        if lines[0] != HEADER or lines[-1] != "":
            raise ValueError("bad header or torn last line")  # noqa: TRY301 -- One refusal path for every malformed manifest.
        rows = []
        for line in lines[1:-1]:
            k, s, m = line.split("\t")
            rows.append((k, int(s), m))
    except ValueError as exc:
        raise ManifestError(f"{name}: {exc}") from None
    return rows


def build_manifest(stage: str, cat: Catalogue | None = None) -> Path:
    """`list <stage>`: list the stage (with cat, or one fresh exchangeInfo) and write its manifest
    and summary, the summary with the classification of the listed folders."""
    if stage == "2":
        return build_manifest2()
    rows, classification = list_stage(stage, cat or catalogue())
    out = stage_file(stage, ".tsv")
    make_dirs(out.parent)
    data = rows_text(rows)
    write_atomic(out, data)
    total = sum(s for _, s, _ in rows)
    summary = {
        "stage": stage,
        "rows": len(rows),
        "files": len(rows),
        "bytes": total,
        "gb": round(total / 1e9, 2),
        "sha256": hashlib.sha256(data).hexdigest(),
        "source": GET_URL,
        "classification": classification,
    }
    write_atomic(stage_file(stage, ".summary.json"), json.dumps(summary, indent=1).encode())
    log.info("manifest %s: %d files, %.2f GB", out, len(rows), total / 1e9)
    return out


def read_manifest(stage: str) -> list[tuple[str, int, str]]:
    """The manifest's rows; ManifestError when it does not match the row count and sha256 of its
    summary (a summary of the first version, without them, is refused: HISTORY-DESIGN 1.2)."""
    manifest, summary_path = stage_file(stage, ".tsv"), stage_file(stage, ".summary.json")
    try:
        data = manifest.read_bytes()
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ManifestError(f"stage {stage}: {type(exc).__name__}: {exc}") from None
    if not isinstance(summary, dict):
        raise ManifestError(f"{summary_path.name}: not a summary object")
    rows = parse_rows(data, manifest.name)
    sha = hashlib.sha256(data).hexdigest()
    if summary.get("rows") != len(rows) or summary.get("sha256") != sha:
        raise ManifestError(
            f"{manifest.name}: {len(rows)} rows, sha256 {sha} do not match the summary"
        )
    return rows


def read_retry(stage: str) -> list[tuple[str, int, str]]:
    path = stage_file(stage, ".retry")
    if not path.exists():
        return []
    try:
        return parse_rows(path.read_bytes(), path.name)
    except (OSError, ManifestError) as exc:
        log.warning("retry list %s unreadable: %s", path, exc)
        return []


def mark_of(dest: Path) -> Path:
    return dest.with_name(dest.name + ".ok")


def read_mark(mark: Path) -> tuple[str, str] | None:
    """(sha256, LastModified) of an .ok mark. None when the mark is missing, torn, says NO_CHECKSUM
    (never verified) or holds no LastModified (a mark of the first version: the file is then
    fetched and verified again)."""
    try:
        parts = mark.read_text(encoding="ascii").split()
    except (OSError, ValueError):
        return None
    if len(parts) < MARK_FIELDS or not SHA_RE.fullmatch(parts[0]) or "NO_CHECKSUM" in parts:
        return None
    return parts[0], parts[1]


def write_mark(mark: Path, sha: str, last_modified: str) -> None:
    require_guard()
    tmp = mark.with_name(mark.name + ".tmp")
    tmp.write_text(f"{sha} {last_modified}\n", encoding="ascii")
    tmp.replace(mark)


def unverified_reason(dest: Path) -> str:
    """Why the held copy at dest was never verified, its .ok mark read as history_move.py's
    mark_sha reads it: "" when the mark records a sha256 and no NO_CHECKSUM (a verified copy, also
    the first version's one-field mark), else "no .ok mark", "NO_CHECKSUM mark" (the first
    version's "<sha256> NO_CHECKSUM" of a file it could not verify, as the router's tests of
    2026-10-16 show it), "unreadable .ok mark" or ".ok mark without a sha256"."""
    try:
        words = mark_of(dest).read_bytes().decode("utf-8").split()
    except FileNotFoundError:
        return "no .ok mark"
    except (OSError, ValueError):
        return "unreadable .ok mark"
    if "NO_CHECKSUM" in words:
        return "NO_CHECKSUM mark"
    return "" if words and SHA_RE.fullmatch(words[0]) else ".ok mark without a sha256"


def register_path(root: Path) -> Path:
    """<root>/manifests/mirror-unverifiable.json: the held files that were never verified and that
    Binance still publishes without a .CHECKSUM."""
    return root / "manifests" / REGISTER_NAME


def read_register(path: Path) -> dict[str, dict[str, str]]:
    """The register's files {key: {"reason", "first_seen", "last_seen"}}, {} when it does not
    exist; OSError or ValueError when it cannot be read or is not a register of REGISTER_SCHEMA."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    closed = _closed(data, ("schema", "files")) and data["schema"] == REGISTER_SCHEMA
    files = data["files"] if closed else None
    if not isinstance(files, dict) or not all(
        isinstance(key, str)
        and KEY_RE.fullmatch(key)
        and _closed(entry, REGISTER_ENTRY)
        and all(isinstance(value, str) for value in entry.values())
        for key, entry in files.items()
    ):
        raise ValueError(f"{path.name}: not a register of schema {REGISTER_SCHEMA}")
    return cast("dict[str, dict[str, str]]", files)


def update_register(seen: dict[str, str], verified: set[str]) -> None:
    """Record tonight's held, never-verified files that Binance still publishes without a
    .CHECKSUM (seen: key -> reason) in the register, each key once: its first_seen is kept, its
    reason and last_seen are renewed (one warning when a key is new). A key that verified tonight
    (verified: rows ended ok or skip) or whose file is no longer held leaves it. Written atomically
    after the guard, and only when it changes; an unreadable register is written again with
    tonight's keys only, with a warning (each key still unverifiable comes back on the next fetch
    of its stage). The files themselves are never touched."""
    path = register_path(ROOT)
    unreadable = False
    try:
        files = read_register(path)
    except (OSError, ValueError) as exc:
        log.warning("register %s unreadable, written again: %s: %s", path, type(exc).__name__, exc)
        files, unreadable = {}, True
    now = utc_now()
    kept = {
        key: entry
        for key, entry in files.items()
        if key not in verified and key not in seen and (ROOT / key).exists()
    }
    for key, reason in sorted(seen.items()):
        if key not in files:
            log.warning(
                "UNVERIFIABLE %s: held but never verified (%s) and Binance still has no .CHECKSUM"
                " for it; kept as it is, recorded in %s, not a held refusal",
                key,
                reason,
                path.name,
            )
        first = files[key]["first_seen"] if key in files else now
        kept[key] = {"reason": reason, "first_seen": first, "last_seen": now}
    if kept == files and not unreadable:
        return  # unchanged, or still no register at all
    make_dirs(path.parent)
    body = {"schema": REGISTER_SCHEMA, "files": dict(sorted(kept.items()))}
    write_atomic(path, (json.dumps(body, indent=1, sort_keys=True) + "\n").encode("ascii"))


def drop_daily(monthly_key: str) -> int:
    """After a monthly zip of klines or markPriceKlines verified: delete that month's daily zips of
    the same dataset and symbol, with their marks (the monthly file holds the same rows). Only
    mirror's own daily datasets (DROP_DATASETS), never aggTrades, and never a file of
    public_market_history.py (a name holding ".public-history."). Returns the number of zips
    deleted; each deleted zip is counted in the growth counters (Growth.deleted). The guard runs
    before the folder is listed (GuardError), so drop_daily refuses without the disk also when no
    daily file is found there (a root gone away holds none), and again before each unlink."""
    parts = monthly_key.split("/")
    if parts[4] not in DROP_DATASETS:
        return 0
    require_guard()
    parts[3] = "daily"
    folder = ROOT.joinpath(*parts[:-1])
    stem = parts[-1].removesuffix(".zip")
    gone = 0
    for path in sorted(folder.glob(f"{stem}-[0-3][0-9].zip*")):
        if PUBLIC_HISTORY in path.name:
            continue
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        remove(path)  # the guard right before each unlink: drop_daily refuses without the disk
        if path.name.endswith(".zip"):
            gone += 1
            growth().deleted(info.st_size, growth_period_end(path.name), growth_mtime_ms(info))
    if gone:
        log.info("dropped %d daily zips of %s (the monthly zip verified)", gone, stem)
    return gone


def covered_by_monthly(daily_key: str) -> bool:
    """True when the monthly zip of this daily file's month, dataset and symbol has verified."""
    parts = daily_key.split("/")
    found = DAILY_NAME_RE.fullmatch(parts[-1])
    if parts[3] != "daily" or not found:
        return False
    parts[3], parts[-1] = "monthly", found.group(1) + ".zip"
    monthly = ROOT.joinpath(*parts)
    return monthly.exists() and read_mark(mark_of(monthly)) is not None


class Bucket:
    """A shared token bucket for the download rate cap; it holds at most one second of tokens.
    take(n) books its n bytes at once, which may leave the bucket in debt, and then sleeps once
    until that debt is paid: the average stays at the cap, and a take larger than the bucket (a
    CHUNK at 1 or 2 Mbit/s) is paced instead of waiting for ever for tokens a full bucket can
    never hold. Each worker has at most one booking outstanding, so the debt stays below
    WORKERS x CHUNK."""

    def __init__(self, rate: float) -> None:
        self.rate, self.tokens, self.t, self.lock = rate, rate, mono_s(), threading.Lock()

    def take(self, n: int) -> None:
        if self.rate <= 0:  # mbit.mirror 0: no cap (HISTORY-DAILY-FULLSPEED-20261125)
            return
        with self.lock:
            now = mono_s()
            self.tokens = min(self.rate, self.tokens + (now - self.t) * self.rate) - n
            self.t = now
            debt = -self.tokens
        if debt > 0:
            pause(debt / self.rate)


class Floor:
    """The free-space floor of the root's filesystem (history.json floor, the rule of every history
    tool: int(share x total) + extra_bytes, counted on f_bavail, what uid 1000 may use). take(size)
    is False when a file of that size would not fit above it, the files in flight counted; nothing
    is ever deleted to make room (HISTORY-DESIGN 1.3)."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.inflight = 0
        self.deferred = 0

    def take(self, size: int) -> bool:
        with self.lock:
            try:
                fs = os.statvfs(ROOT)
            except OSError as exc:
                free, floor, why = 0, 1, f"statvfs {ROOT}: {exc}"
            else:
                free = fs.f_bavail * fs.f_frsize
                floor = floor_bytes(CFG, fs.f_blocks * fs.f_frsize)
                why = f"{free} bytes free, {self.inflight} in flight, floor {floor}"
            if free - self.inflight - size >= floor:
                self.inflight += size
                return True
            self.deferred += 1
            if self.deferred == 1:
                log.warning("floor: %s; files are deferred, nothing is deleted", why)
            return False

    def give(self, size: int) -> None:
        with self.lock:
            self.inflight -= size


def fetch_one(key: str, size: int, last_modified: str, bucket: Bucket, floor: Floor) -> str:
    try:
        return _fetch_one(key, size, last_modified, bucket, floor)
    except GuardError:
        raise  # not one bad file: the disk is gone, the whole fetch stops
    except Exception as exc:  # noqa: BLE001 - one bad file must not stop the stage
        close_http_error(exc)
        log.warning("fetch %s: %s: %s", key, type(exc).__name__, exc)
        return "failed"


def _fetch_one(key: str, size: int, last_modified: str, bucket: Bucket, floor: Floor) -> str:
    """One file: "skip" (verified before, listed with the same or an older LastModified), "ok"
    (fetched and verified against its .CHECKSUM), "quarantine" (Binance has no .CHECKSUM for it),
    "deferred" (it would not fit above the floor) or "failed". GuardError before anything is
    written when the guard fails."""
    dest = ROOT / key
    ok_mark = mark_of(dest)
    held = read_mark(ok_mark)
    if held and dest.exists() and dest.stat().st_size == size:
        if held[1] >= last_modified:
            return "skip"
        log.info("re-fetch %s: listed %s, held %s (re-published)", key, last_modified, held[1])
    require_guard()
    if not floor.take(size):
        return "deferred"
    try:
        return download(key, size, last_modified, bucket)
    finally:
        floor.give(size)


def land(tmp: Path, dest: Path, size: int) -> None:
    """Rename a verified download into place and count it in the growth counters as landed; a
    held copy it replaces (a re-published file) counts as deleted with the landing's kind."""
    held = size_of(dest)
    tmp.replace(dest)
    growth().landed(size, growth_period_end(dest.name), held)


def download(key: str, size: int, last_modified: str, bucket: Bucket) -> str:
    """Download, verify and publish one file (the guard before its folder, each attempt and its
    publication): "ok" (counted as landed in the growth counters, a replaced held copy as
    deleted), "quarantine" (the new bytes kept beside the key, a held copy and its mark untouched)
    or "failed"."""
    dest = ROOT / key
    ok_mark = mark_of(dest)
    quarantine = dest.with_name(dest.name + ".quarantine")
    reason = dest.with_name(dest.name + ".quarantine.reason")
    make_dirs(dest.parent)
    try:
        words = http_get(url_of(key) + ".CHECKSUM").decode("ascii", "replace").split()
        expected = words[0].lower() if words else ""
        if not SHA_RE.fullmatch(expected):
            raise ValueError(f"unreadable .CHECKSUM {words[:1]}")
    except urllib.error.HTTPError as exc:
        if exc.code != HTTP_NOT_FOUND:
            raise
        close_http_error(exc)
        expected = ""
        with contextlib.suppress(OSError):
            if (
                quarantine.stat().st_size == size
                and f" last_modified={last_modified} " in reason.read_text(encoding="utf-8")
            ):
                return "quarantine"  # kept by an earlier run; the .CHECKSUM is still missing
    tmp = dest.with_name(dest.name + ".part")
    for attempt in range(3):
        h = hashlib.sha256()
        require_guard()
        try:
            req = urllib.request.Request(url_of(key), headers={"User-Agent": USER_AGENT})  # noqa: S310 -- fixed https host
            with urllib.request.urlopen(req, timeout=120) as r, tmp.open("wb") as f:  # noqa: S310
                while chunk := r.read(CHUNK):
                    bucket.take(len(chunk))
                    f.write(chunk)
                    h.update(chunk)
                f.flush()
                os.fsync(f.fileno())
        except OSError as exc:
            close_http_error(exc)
            log.warning("get %s: %s", key, exc)
            pause(2**attempt)
            continue
        if tmp.stat().st_size != size or (expected and h.hexdigest() != expected):
            log.warning("verify failed %s (size %d/%d)", key, tmp.stat().st_size, size)
            continue
        require_guard()
        if not expected:
            # Only the new, unverified bytes go to quarantine. A copy already held stays as it is,
            # with its mark: it may be the only verified copy (history_move prunes the NVMe one).
            tmp.replace(quarantine)
            reason.write_text(
                f"{utc_now()} no .CHECKSUM (HTTP 404) size={size} last_modified={last_modified}"
                f" sha256={h.hexdigest()}\n",
                encoding="utf-8",
            )
            log.error(
                "QUARANTINE %s: Binance has no .CHECKSUM for it; kept as %s%s",
                key,
                quarantine.name,
                "; the copy already held stays" if dest.exists() else "",
            )
            return "quarantine"
        land(tmp, dest, size)
        write_mark(ok_mark, h.hexdigest(), last_modified)
        quarantine.unlink(missing_ok=True)
        reason.unlink(missing_ok=True)
        if key.split("/")[3] == "monthly":
            drop_daily(key)
        return "ok"
    return "failed"


def progress(
    stage: str, done: tuple[int, int], done_bytes: int, began: float, counts: dict[str, int]
) -> None:
    rate = done_bytes / max(mono_s() - began, 1) * 8 / 1e6
    log.info(
        "stage %s: %d/%d files, %.2f GB, %s, about %.0f Mbit/s",
        stage,
        done[0],
        done[1],
        done_bytes / 1e9,
        counts,
        rate,
    )


def fetch_held(
    row: tuple[str, int, str], bucket: Bucket, floor: Floor, halt: threading.Event
) -> tuple[str, bool]:
    """(fetch_one's result, whether the row's file was already held). After a guard failure in any
    worker the rows not started yet are left alone ("halted") and the GuardError goes up."""
    if halt.is_set():
        return HALTED, False
    held = (ROOT / row[0]).exists()
    try:
        return fetch_one(row[0], row[1], row[2], bucket, floor), held
    except GuardError:
        halt.set()
        raise


def refusal_kind(key: str, result: str, unverifiable: dict[str, str]) -> str:
    """How fetch counts a held file whose row ended neither ok nor skip: UNVERIFIABLE (key and
    reason noted in unverifiable) when its held copy was never verified (unverified_reason) and
    the row ended "quarantine" (Binance still has no .CHECKSUM for it; download left the held copy
    and its mark as they were, so the mark read now is the mark held before the fetch): there is
    no verified copy to protect, so it is no refusal. Else HELD_REFUSED (a verified copy whose
    re-publication waits, or a failed or deferred row)."""
    reason = unverified_reason(ROOT / key) if result == "quarantine" else ""
    if reason:
        unverifiable[key] = reason
        return UNVERIFIABLE
    return HELD_REFUSED


def classified(stage: str) -> bool:
    """The stage's summary records a classification under the current CRYPTO_RULE: its manifest
    was listed by this version, and its rows need no other scope check."""
    try:
        summary = json.loads(stage_file(stage, ".summary.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    classification = summary.get("classification") if isinstance(summary, dict) else None
    return isinstance(classification, dict) and classification.get("rule") == CRYPTO_RULE


def fetch_rows(
    stage: str, rows: list[tuple[str, int, str]] | None
) -> tuple[bool, list[tuple[str, int, str]], set[str]]:
    """(whole, rows, unclassified): the stage's manifest (refused when it does not match its
    summary; built when missing, except stage 2), or the given rows of a fresh listing plus the
    failures of the last run. unclassified holds the keys no listing of the current CRYPTO_RULE
    chose: every row of a manifest whose summary has no such classification (an older version's)
    and the rows added from the retry list."""
    if rows is None:
        if not stage_file(stage, ".tsv").exists():
            # its manifest carries the symbol selection the user approves: never implied
            if stage == "2":
                raise ManifestError("stage 2 has no manifest: run `mirror.py list 2` first")
            build_manifest(stage)
        manifest = read_manifest(stage)
        return True, manifest, set() if classified(stage) else {k for k, _, _ in manifest}
    known = {k for k, _, _ in rows}
    retry = [r for r in read_retry(stage) if r[0] not in known]
    return False, rows + retry, {k for k, _, _ in retry}


def out_of_scope_keys(
    rows: list[tuple[str, int, str]], unclassified: set[str], cat: Catalogue | None
) -> set[str]:
    """The unclassified keys of the expected shape whose symbol folder CRYPTO_RULE leaves out,
    judged by cat, or by one fresh exchangeInfo when such a key exists and cat is None (a
    ManifestError when it fails: they are never fetched unjudged)."""
    keys = [k for k, _, _ in rows if k in unclassified and KEY_RE.fullmatch(k)]
    if not keys:
        return set()
    scope = cat or catalogue()
    out = set()
    for key in keys:
        reason = scope.out_of_scope(key.split("/")[5])
        if reason:
            log.warning("skip %s: a row of an older listing, out of scope (%s)", key, reason)
            out.add(key)
    return out


def fetch(
    stage: str, rows: list[tuple[str, int, str]] | None = None, cat: Catalogue | None = None
) -> dict[str, int]:
    """fetch_stage, then the growth counters are flushed (Growth.flush, under the guard; also
    when the fetch failed): each fetch of a pass writes them at least once."""
    counters = growth()  # made before the worker threads start
    try:
        return fetch_stage(stage, rows, cat)
    finally:
        counters.flush()


def fetch_stage(
    stage: str, rows: list[tuple[str, int, str]] | None, cat: Catalogue | None
) -> dict[str, int]:
    """Fetch rows (key, size, last_modified); by default the stage's manifest, refused when it does
    not match its summary. Rows no listing of the current CRYPTO_RULE chose (fetch_rows) are judged
    by cat (one fresh exchangeInfo when None and needed) and those out of scope count "invalid",
    like a key of another shape: never fetched, never retried. Failed, quarantined and deferred
    rows go to manifests/stage<N>.retry; a whole-manifest pass in which every row ended "ok" or
    "skip" writes manifests/stage<N>.complete. A row whose file was already held and that ended
    neither "ok" nor "skip" is also counted under "held_refused", or under "unverifiable" when
    that held copy was never verified and Binance still has no .CHECKSUM for it (refusal_kind;
    then recorded in the register, update_register). A failing guard stops the whole fetch with
    GuardError: the rows not started are left alone, no retry list, no complete mark and no
    register change."""
    whole, rows, unclassified = fetch_rows(stage, rows)
    out = out_of_scope_keys(rows, unclassified, cat)
    counts: dict[str, int] = {}
    todo: list[tuple[str, int, str]] = []
    for row in rows:
        if dest_of(row[0]) is None or row[0] in out:
            counts["invalid"] = counts.get("invalid", 0) + 1
        elif row[0].split("/")[3] == "daily" and covered_by_monthly(row[0]):
            counts["covered"] = counts.get("covered", 0) + 1
        else:
            todo.append(row)
    bucket, floor, halt = Bucket(RATE_BYTES_S), Floor(), threading.Event()
    left: list[tuple[str, int, str]] = []
    unverifiable: dict[str, str] = {}
    done_bytes = 0
    began = mono_s()
    with ThreadPoolExecutor(WORKERS) as pool:
        results = pool.map(lambda row: fetch_held(row, bucket, floor, halt), todo)
        for i, (row, (result, held)) in enumerate(zip(todo, results, strict=True), 1):
            counts[result] = counts.get(result, 0) + 1
            done_bytes += row[1]
            if result == "failed":
                log.error("FAILED %s", row[0])
            if result not in ("ok", "skip"):
                left.append(row)
                if held:
                    kind = refusal_kind(row[0], result, unverifiable)
                    counts[kind] = counts.get(kind, 0) + 1
            if i % 500 == 0 or i == len(todo):
                progress(stage, (i, len(todo)), done_bytes, began, counts)
    retry = stage_file(stage, ".retry")
    make_dirs(retry.parent)
    if left:
        write_atomic(retry, rows_text(left))
    else:
        remove(retry)
    # every row of todo ended (a guard failure raised above): those not left ended ok or skip
    update_register(unverifiable, {k for k, _, _ in todo} - {k for k, _, _ in left})
    if whole and not left:
        write_atomic(
            stage_file(stage, ".complete"), f"{utc_now()} {len(rows)} rows {counts}\n".encode()
        )
    log.info(
        "stage %s finished: %s%s",
        stage,
        counts,
        f"; {len(left)} rows in {retry.name}" if left else "",
    )
    return counts


# --- Stage 2 (Phase 12-13 plan, section 4.7 "Stages" row 2; the user's Q4 of 2026-10-15),
# without its aggTrades parts (HISTORY-DESIGN 1.2: Binance trade history has one tool)
#   metrics    daily (Binance publishes no monthly metrics); every USD-M crypto perpetual folder;
#              from the first month of the window on
#   bookDepth  daily (no monthly bookDepth either); 30 symbols, 10 per liquidity tercile; from
#              2023-01-01
FAPI_URL = "https://fapi.binance.com"
EXCHANGE_INFO = "/fapi/v1/exchangeInfo"
TICKER_24HR = "/fapi/v1/ticker/24hr"
UM = "data/futures/um/"
PER_TERCILE = 10
MONTHS_BACK = 12
BOOK_DEPTH_FROM = "2023-01-01"  # the first day of the bookDepth archive
QUOTE_ASSETS = ("USDT", "USDC")
SELECTION_RULE = (
    "universe: fapi exchangeInfo status TRADING, contractType PERPETUAL, quoteAsset USDT or USDC, "
    "not tokenized gold (XAUT, PAXG), with a ticker/24hr quoteVolume above 0; book_depth: the "
    "universe sorted by rising quoteVolume and cut in three (low [:n//3], mid [n//3:2n//3], high "
    "[2n//3:]), 10 per tercile at index (2i+1)*len//20, i = 0..9"
)
# DATA-TOOLS-DESIGN-ANSWERS-20261127 (1) with the shared history contract: crypto USDT/USDC
# perpetuals only. Written into the stage summaries with every folder it leaves out.
RECORDED = " (recorded in an earlier listing)"
CRYPTO_RULE = (
    "a USD-M symbol folder is listed when it names a crypto USDT- or USDC-margined perpetual: in "
    "fapi exchangeInfo, contractType PERPETUAL (TRADIFI_PERPETUAL and every other type are out) "
    "and quoteAsset USDT or USDC; a folder absent from exchangeInfo (delisted, so no catalogue "
    "class now) by the best recorded evidence: the out-of-scope class an earlier listing recorded "
    "for it in a stage summary's classification (contractType TRADIFI_PERPETUAL, or a quoteAsset "
    f"other than USDT or USDC) when there is one (its reason then ends '{RECORDED.strip()}'), "
    "else its name: it ends in USDT or USDC; a name holding '_' is a dated contract and is out "
    "(decision 4); tokenized gold (base coin XAUT or PAXG: the name without its USDT or USDC "
    "quote) is TradFi and out whatever its contractType (readme-answers Q-FV-3/30)"
)
# Tokenized gold is TradFi on every venue (readme-answers Q-FV-3/30; decision 1 of
# DATA-TOOLS-DESIGN-ANSWERS-20261127 keeps metals out of the history; venues.py TOKENIZED_GOLD):
# Binance lists PAXGUSDT as a plain PERPETUAL, so its contractType cannot tell (PR2 integrated
# review, data-safety 1). Its reason is written in the stage summaries like any other.
TOKENIZED_GOLD = frozenset({"XAUT", "PAXG"})
TOKENIZED_GOLD_REASON = "tokenized gold (XAUT or PAXG): TradFi, readme-answers Q-FV-3/30"
# The recorded reasons that stay evidence after exchangeInfo drops a folder: the measured TradFi
# class (livecat probe 2026-11-27: TRADIFI_PERPETUAL TRADING, PENDING_TRADING and SETTLING) and a
# quote mismatch. Another contract type is not carried forward (its name decides): no other
# undated type was measured, and a crypto perpetual must not stay out on an unmeasured class.
CATALOGUE_REASONS = ("contractType TRADIFI_PERPETUAL", "quoteAsset ")
RECORD_STAGES = ("1", "daily", "2")  # the stage summaries whose classification is evidence
CATALOGUE_MIN = 3 * PER_TERCILE  # fewer USDT/USDC perpetuals in exchangeInfo: refused, not used
SUMMARY_HEAD = ("stage", "rows", "files", "bytes", "gb", "sha256", "source")
OBSOLETE_SUMMARY = ("crash_days",)  # an older summary's field that no longer describes the rows
DATE_RE = re.compile(r"-(\d{4}-\d{2}(?:-\d{2})?)\.zip$")


def tokenized_gold(name: str) -> bool:
    """XAUT or PAXG by base coin: the symbol is the base followed by USDT or USDC."""
    return any(name == base + quote for base in TOKENIZED_GOLD for quote in QUOTE_ASSETS)


def folder_name_ok(name: str) -> bool:
    """A symbol folder name of the expected shape; a leading "_" (__HIVE_DEFAULT_PARTITION__) is
    refused."""
    return bool(re.fullmatch(SYM, name)) and not name.startswith("_")


def date_of(key: str) -> str:
    """The YYYY-MM or YYYY-MM-DD in an archive zip name; "" when it has none."""
    found = DATE_RE.search(key)
    return found.group(1) if found else ""


def month_add(month: str, n: int) -> str:
    year, index = divmod(int(month[:4]) * 12 + int(month[5:7]) - 1 + n, 12)
    return f"{year:04d}-{index + 1:02d}"


def month_end(month: str) -> dt.date:
    return dt.date.fromisoformat(month_add(month, 1) + "-01") - dt.timedelta(days=1)


def today_utc() -> dt.date:
    return dt.date(*time.gmtime()[:3])


def stage2_window(today: dt.date) -> tuple[str, str]:
    """(first, last) month of the last MONTHS_BACK complete calendar months before today."""
    last = month_add(today.isoformat()[:7], -1)
    return month_add(last, 1 - MONTHS_BACK), last


def fapi_get(path: str) -> bytes:
    """One keyless GET of the public USD-M API. A network error or a server error answer (5xx) is
    tried 3 times; any other HTTP error answer (above all 418 or 429) stops at once and is never
    repeated."""
    url = FAPI_URL + path
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 -- fixed https host
            with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https host
                return cast("bytes", r.read())
        except urllib.error.HTTPError as exc:
            if exc.code < HTTP_SERVER_ERROR:
                raise
            exc.close()
            pause(2**attempt)
        except OSError:
            pause(2**attempt)
    raise OSError(f"failed after retries: {url}")


class Catalogue:
    """One fapi exchangeInfo answer: the contract type and quote asset of every symbol it lists,
    the classes CRYPTO_RULE reads; with recorded, the catalogue class earlier listings recorded
    for the folders they left out (recorded_classes)."""

    def __init__(
        self, info: dict[str, Any], raw: bytes, recorded: dict[str, str] | None = None
    ) -> None:
        self.info = info
        self.recorded = recorded or {}
        self.symbols: dict[str, tuple[object, object]] = {
            s["symbol"]: (s.get("contractType"), s.get("quoteAsset"))
            for s in info["symbols"]
            if isinstance(s, dict) and isinstance(s.get("symbol"), str)
        }
        self.source = {
            "url": FAPI_URL + EXCHANGE_INFO,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "taken_at": utc_now(),
        }

    def perpetuals(self) -> int:
        """The number of USDT/USDC PERPETUAL symbols it lists."""
        return sum(
            contract == "PERPETUAL" and quote in QUOTE_ASSETS
            for contract, quote in self.symbols.values()
        )

    def out_of_scope(self, name: str) -> str:
        """ "" when the folder name is in scope (CRYPTO_RULE), else why it is not."""
        if "_" in name:
            return "dated contract"
        if tokenized_gold(name):
            return TOKENIZED_GOLD_REASON
        if name not in self.symbols:
            if name in self.recorded:
                return self.recorded[name] + RECORDED
            return "" if name.endswith(QUOTE_ASSETS) else "delisted, quote neither USDT nor USDC"
        contract, quote = self.symbols[name]
        if contract != "PERPETUAL":
            return f"contractType {contract}"
        return "" if quote in QUOTE_ASSETS else f"quoteAsset {quote}"

    def choose(self, names: Iterable[str]) -> tuple[list[str], dict[str, str], list[str]]:
        """(the names in scope, {name out of scope: reason}, the in-scope names absent from
        exchangeInfo, admitted by name)."""
        chosen: list[str] = []
        excluded: dict[str, str] = {}
        for name in names:
            reason = self.out_of_scope(name)
            if reason:
                excluded[name] = reason
            else:
                chosen.append(name)
        return chosen, excluded, [name for name in chosen if name not in self.symbols]

    def classification(self, excluded: dict[str, str], by_name: Iterable[str]) -> dict[str, Any]:
        """The summary record of one listing's scope decisions."""
        return {
            "rule": CRYPTO_RULE,
            "exchange_info": self.source,
            "excluded": dict(sorted(excluded.items())),
            "admitted_by_name": sorted(by_name),
        }


def recorded_classes() -> dict[str, str]:
    """The out-of-scope class (CATALOGUE_REASONS) that the classification of each stage summary
    (RECORD_STAGES) recorded for a folder it left out: the best recorded evidence for a folder
    exchangeInfo no longer lists. A missing summary gives none; an unreadable one gives none, with
    a warning (the folder is then classified by its name)."""
    found: dict[str, str] = {}
    for stage in RECORD_STAGES:
        path = stage_file(stage, ".summary.json")
        try:
            summary = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as exc:
            log.warning("no recorded classes from %s: %s: %s", path.name, type(exc).__name__, exc)
            continue
        classification = summary.get("classification") if isinstance(summary, dict) else None
        excluded = classification.get("excluded") if isinstance(classification, dict) else None
        for name, reason in excluded.items() if isinstance(excluded, dict) else ():
            if isinstance(name, str) and isinstance(reason, str):
                evidence = reason.removesuffix(RECORDED)
                if evidence.startswith(CATALOGUE_REASONS):
                    found.setdefault(name, evidence)
    return found


def catalogue() -> Catalogue:
    """fapi exchangeInfo, keyless, one request (a 5xx tried again), with the classes earlier
    listings recorded (recorded_classes). ManifestError when it fails, is malformed or lists
    fewer than CATALOGUE_MIN USDT/USDC perpetuals: a listing never classifies without it."""
    try:
        raw = fapi_get(EXCHANGE_INFO)
        info = json.loads(raw)
    except (OSError, ValueError) as exc:
        close_http_error(exc)
        raise ManifestError(f"exchangeInfo: {type(exc).__name__}: {exc}") from None
    if not isinstance(info, dict) or not isinstance(info.get("symbols"), list):
        raise ManifestError("exchangeInfo: an answer of an unexpected shape")
    cat = Catalogue(info, raw, recorded_classes())
    if cat.perpetuals() < CATALOGUE_MIN:
        raise ManifestError(f"exchangeInfo: only {cat.perpetuals()} USDT/USDC perpetuals; refused")
    return cat


def spaced(items: list[str], k: int) -> list[str]:
    """k items evenly spread through a list (the middle of each of k equal slices); all when
    <= k."""
    if len(items) <= k:
        return list(items)
    return [items[(2 * i + 1) * len(items) // (2 * k)] for i in range(k)]


def select_symbols(info: dict[str, Any], tickers: list[Any]) -> dict[str, Any]:
    """The stage 2 selection from one exchangeInfo and one ticker/24hr answer (SELECTION_RULE).
    Returns the bookDepth picks per tercile and every universe volume, so the selection can be
    recomputed from the summary alone."""
    perpetual = {
        s.get("symbol")
        for s in info.get("symbols", [])
        if isinstance(s, dict)
        and isinstance(s.get("symbol"), str)
        and s.get("status") == "TRADING"
        and s.get("contractType") == "PERPETUAL"
        and s.get("quoteAsset") in QUOTE_ASSETS
        and not tokenized_gold(s["symbol"])
    }
    volume: dict[str, float] = {}
    for t in tickers:
        symbol = t.get("symbol") if isinstance(t, dict) else None
        if isinstance(symbol, str) and symbol in perpetual and folder_name_ok(symbol):
            quote = float(t.get("quoteVolume") or 0)
            if 0 < quote < float("inf"):
                volume[symbol] = quote
    ranked = sorted(volume, key=lambda s: (-volume[s], s))
    rising = ranked[::-1]
    n = len(rising)
    terciles = {
        "low": rising[: n // 3],
        "mid": rising[n // 3 : 2 * n // 3],
        "high": rising[2 * n // 3 :],
    }
    return {
        "rule": SELECTION_RULE,
        "universe": n,
        "book_depth": {name: spaced(members, PER_TERCILE) for name, members in terciles.items()},
        "tercile_quote_volume": {
            name: [volume[m[0]], volume[m[-1]]] for name, m in terciles.items() if m
        },
        "quote_volume_24h": {s: volume[s] for s in ranked},
    }


def fetch_selection(cat: Catalogue) -> dict[str, Any]:
    """The selection from the exchangeInfo of cat and one live ticker/24hr (weight 40), with the
    answers' times and sha256. ManifestError when an answer is missing, malformed or too small to
    select from."""
    try:
        ticker_raw = fapi_get(TICKER_24HR)
        tickers = json.loads(ticker_raw)
        if not isinstance(tickers, list):
            raise ValueError("an answer of an unexpected shape")  # noqa: TRY004, TRY301 -- One refusal path; the message names the type.
        selection = select_symbols(cat.info, tickers)
        close_ms = max(
            (int(t.get("closeTime") or 0) for t in tickers if isinstance(t, dict)), default=0
        )
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        close_http_error(exc)
        raise ManifestError(f"stage 2 selection: {type(exc).__name__}: {exc}") from None
    if selection["universe"] < 3 * PER_TERCILE:
        raise ManifestError(
            f"stage 2 selection: only {selection['universe']} perpetuals with volume; refused"
        )
    return {
        "taken_at": utc_now(),
        "server_time_ms": cat.info.get("serverTime"),
        "ticker_close_time_ms": close_ms,
        "sources": {
            "exchangeInfo": {"url": cat.source["url"], "sha256": cat.source["sha256"]},
            "ticker_24hr": {
                "url": FAPI_URL + TICKER_24HR,
                "sha256": hashlib.sha256(ticker_raw).hexdigest(),
            },
        },
    } | selection


def folders_of(prefix: str) -> list[str]:
    """The symbol folder names under a dataset prefix; odd names are skipped with a warning."""
    names = []
    for sub in s3_list(prefix)[0]:
        name = sub[len(prefix) :].rstrip("/")
        if folder_name_ok(name):
            names.append(name)
        else:
            log.warning("skip folder %r: not a symbol name of the expected shape", sub)
    return names


def stage2_files(dataset: str, symbol: str, first: str, last: str) -> list[tuple[str, int, str]]:
    """The daily zips of one USD-M symbol folder named exactly <symbol>-<dataset>-<day>.zip whose
    day lies in [first, last], listed from first on (the S3 marker)."""
    folder = f"{UM}daily/{dataset}/{symbol}/"
    stem = f"{symbol}-{dataset}-"
    _, objs = s3_list(folder, "/", folder + stem + first)
    shape = re.compile(re.escape(folder + stem) + r"(\d{4}-\d{2}-\d{2})\.zip")
    found: list[tuple[str, int, str]] = []
    for key, size, last_modified in objs:
        exact = shape.fullmatch(key)
        if exact and first <= exact.group(1) <= last and dest_of(key) is not None:
            found.append((key, size, last_modified))
    return found


def stage2_rows(
    selection: dict[str, Any], first_month: str, through: dt.date, cat: Catalogue
) -> tuple[list[tuple[str, int, str]], dict[str, Any]]:
    """Every stage 2 row up to the day through, sorted by key: daily bookDepth of the selection's
    book_depth symbols from BOOK_DEPTH_FROM and daily metrics of every metrics folder CRYPTO_RULE
    admits from first_month; with the classification of the metrics folders. A book_depth symbol
    CRYPTO_RULE now leaves out (tokenized gold picked by an older selection) is not listed and is
    recorded with its reason; its files already held are kept."""
    end = through.isoformat()
    picked = sorted({s for members in selection["book_depth"].values() for s in members})
    depth, depth_out, _ = cat.choose(picked)
    perpetuals, excluded, by_name = cat.choose(folders_of(f"{UM}daily/metrics/"))
    excluded |= depth_out
    with ThreadPoolExecutor(8) as pool:

        def each(
            fn: Callable[[str], list[tuple[str, int, str]]], items: Iterable[str]
        ) -> list[tuple[str, int, str]]:
            return [row for rows in pool.map(fn, items) for row in rows]

        book = each(lambda s: stage2_files("bookDepth", s, BOOK_DEPTH_FROM, end), depth)
        metrics = each(lambda s: stage2_files("metrics", s, first_month + "-01", end), perpetuals)
    rows = {row[0]: row for row in book + metrics}
    return [rows[key] for key in sorted(rows)], cat.classification(excluded, by_name)


def stage2_parts(rows: list[tuple[str, int, str]]) -> dict[str, dict[str, Any]]:
    """Files, bytes, symbols and date range of each part of stage 2."""
    parts: dict[str, dict[str, Any]] = {}
    for key, size, _ in rows:
        bits, date = key.split("/"), date_of(key)
        part = parts.setdefault(
            f"{bits[4]} {bits[3]}",
            {"files": 0, "bytes": 0, "symbols": set(), "first": date, "last": date},
        )
        part["files"] += 1
        part["bytes"] += size
        part["symbols"].add(bits[5])
        part["first"], part["last"] = min(part["first"], date), max(part["last"], date)
    return {
        name: {
            "files": p["files"],
            "bytes": p["bytes"],
            "gb": round(p["bytes"] / 1e9, 2),
            "symbols": len(p["symbols"]),
            "first": p["first"],
            "last": p["last"],
        }
        for name, p in sorted(parts.items())
    }


def write_stage2(rows: list[tuple[str, int, str]], fields: dict[str, Any]) -> Path:
    """The stage 2 manifest and its summary (the common head, then fields), both atomic."""
    out = stage_file("2", ".tsv")
    make_dirs(out.parent)
    data = rows_text(rows)
    write_atomic(out, data)
    total = sum(s for _, s, _ in rows)
    summary = {
        "stage": "2",
        "rows": len(rows),
        "files": len(rows),
        "bytes": total,
        "gb": round(total / 1e9, 2),
        "sha256": hashlib.sha256(data).hexdigest(),
        "source": GET_URL,
    } | {k: v for k, v in fields.items() if k not in SUMMARY_HEAD}
    write_atomic(stage_file("2", ".summary.json"), json.dumps(summary, indent=1).encode())
    log.info(
        "manifest %s: %d files, %.2f GB, through %s",
        out,
        len(rows),
        total / 1e9,
        summary.get("through"),
    )
    return out


def build_manifest2(today: dt.date | None = None) -> Path:
    """`list 2`: select the symbols once (live fapi), list the window, write manifest and summary.
    A new selection waits for its own `fetch 2`: stage2.complete of an earlier one is removed."""
    today = today or today_utc()
    first, last = stage2_window(today)
    cat = catalogue()
    selection = fetch_selection(cat)
    through = month_end(last)
    rows, classification = stage2_rows(selection, first, through, cat)
    complete = stage_file("2", ".complete")
    if complete.exists():
        remove(complete)
        log.warning(
            "list 2: a new selection; %s removed (the sync leaves stage 2 alone until fetch 2"
            " completes)",
            complete.name,
        )
    return write_stage2(
        rows,
        {
            "listed_at": utc_now(),
            "list_date": today.isoformat(),
            "window": {"first_month": first, "last_month": last},
            "through": through.isoformat(),
            "book_depth_from": BOOK_DEPTH_FROM,
            "parts": stage2_parts(rows),
            "selection": selection,
            "classification": classification,
        },
    )


def extend_stage2(today: dt.date | None = None, cat: Catalogue | None = None) -> dict[str, int]:
    """The sync's stage 2 step: the same selection and first month, now up to yesterday (new
    days). Every part is listed again (a re-published file is fetched again), the metrics folders
    with cat (or one fresh exchangeInfo). Then the whole manifest is fetched."""
    rows = read_manifest("2")  # refuses a manifest that does not match its summary
    try:
        summary = json.loads(stage_file("2", ".summary.json").read_text(encoding="utf-8"))
        selection, first = summary["selection"], summary["window"]["first_month"]
        held = dt.date.fromisoformat(summary["through"])
        names = [s for members in selection["book_depth"].values() for s in members]
        if (
            not re.fullmatch(r"\d{4}-\d{2}", first)
            or not names
            or not all(isinstance(s, str) and folder_name_ok(s) for s in names)
        ):
            raise ValueError("selection or window of an unexpected shape")  # noqa: TRY301 -- One refusal path for every malformed summary.
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ManifestError(f"stage2.summary.json: {type(exc).__name__}: {exc}") from None
    through = max(held, (today or today_utc()) - dt.timedelta(days=1))
    fresh, classification = stage2_rows(selection, first, through, cat or catalogue())
    log.info(
        "sync: stage 2 extended from %s to %s: %d rows before, %d now",
        held,
        through,
        len(rows),
        len(fresh),
    )
    kept = {k: v for k, v in summary.items() if k not in OBSOLETE_SUMMARY}
    write_stage2(
        fresh,
        kept
        | {
            "through": through.isoformat(),
            "extended_at": utc_now(),
            "parts": stage2_parts(fresh),
            "classification": classification,
        },
    )
    return fetch("2")


def sync() -> int:
    """One whole pass: stage 1 and the daily files, then stage 2 forward once
    manifests/stage2.complete exists (a stage 2 that is only listed, waiting for the user's yes, or
    still unfinished is left alone). Returns the number of held files the pass refused."""
    held, cat = sync_stage1()
    if stage_file("2", ".complete").exists():
        held += extend_stage2(cat=cat).get(HELD_REFUSED, 0)
    return held


def sync_stage1() -> tuple[int, Catalogue | None]:
    """Stage 1 first: an unfinished stage resumes from its existing manifest (no re-listing); only
    a completed stage is listed again for new and re-published files. Then the daily files.
    Returns the held files refused and the exchangeInfo its listings used (None: no listing)."""
    held = 0
    if not stage_file("1", ".complete").exists():
        log.warning("sync: stage 1 is not complete; resuming it from its existing manifest")
        held += fetch("1").get(HELD_REFUSED, 0)
        if not stage_file("1", ".complete").exists():
            log.error(
                "sync: stage 1 is still not complete (see manifests/stage1.retry); no re-listing"
                " tonight"
            )
            return held, None
    cat = catalogue()
    build_manifest("1", cat)
    held += fetch("1").get(HELD_REFUSED, 0)
    today = time.gmtime()
    prev = (today.tm_year, today.tm_mon - 1) if today.tm_mon > 1 else (today.tm_year - 1, 12)
    months = [f"{prev[0]:04d}-{prev[1]:02d}", f"{today.tm_year:04d}-{today.tm_mon:02d}"]
    daily: list[tuple[str, int, str]] = []
    for month in months:
        daily += list_stage("daily", cat, month)[0]
    log.info("sync: %d daily files for %s", len(daily), months)
    held += fetch("daily", daily, cat).get(HELD_REFUSED, 0)  # retry rows judged by cat
    return held, cat


def write_pass(run_dir: Path) -> None:
    """<run_dir>/mirror.pass.json after a whole pass that refused no held file (HISTORY-DESIGN
    4.2, read by history_move.py prune-nvme), atomic, in the NVMe run dir (program state, not
    history)."""
    record = {"tool": "mirror", "root": CFG["root"], "finished_ms": wall_ms(), "held_refused": 0}
    replace_atomic(run_dir / PROOF_NAME, (json.dumps(record, sort_keys=True) + "\n").encode())


def run_pass(run_dir: Path) -> int:
    """sync, then the pass record when no held file was refused. Returns the refused count."""
    held = sync()
    if held:
        log.warning("pass finished with %d held files refused; %s not written", held, PROOF_NAME)
    else:
        write_pass(run_dir)
        log.info("pass finished; %s written", PROOF_NAME)
    return held


def next_sync(now: float) -> float:
    """The next SYNC_AT_UTC after now (epoch seconds)."""
    day = int(now // 86_400) * 86_400
    target = day + SYNC_AT_UTC[0] * 3600 + SYNC_AT_UTC[1] * 60
    return target if target > now else target + 86_400


class GuardWait:
    """The loop's wait for the history disk: the config (reload_config, when a path is given) and
    the guard are checked every GUARD_RETRY_S while either fails, and one line is logged per
    verdict change (never one per check), so the supervisor keeps a live worker that writes
    nothing (HISTORY-DESIGN 3.1)."""

    def __init__(self, config: Path | None = None) -> None:
        self.config = config
        self.verdict: str | None = None  # None: nothing logged yet

    def note(self, verdict: str) -> None:
        if verdict == self.verdict:
            return
        if verdict:
            log.warning("history guard: waiting, nothing is written: %s", verdict)
        else:
            log.info("history guard: ok, writing under %s", ROOT)
        self.verdict = verdict

    def wait(self) -> None:
        while True:
            verdict = reload_config(self.config) if self.config is not None else ""
            verdict = verdict or history_guard(CFG, need_receipt=True)
            self.note(verdict)
            if not verdict:
                return
            pause(GUARD_RETRY_S)


def guarded_run(gate: GuardWait, lock: IO[str], job: Callable[[], object]) -> None:
    """Run job under the sync lock once the guard passes. A guard failure during it waits for the
    disk (one log line per verdict change) and runs it again; any other failure is logged and the
    job waits for its next turn."""
    while True:
        gate.wait()
        fcntl.flock(lock, fcntl.LOCK_EX)  # waits while a list, fetch or sync command holds it
        try:
            job()
        except GuardError as exc:
            gate.note(str(exc))
        except Exception as exc:  # noqa: BLE001 - the loop must survive a bad night
            close_http_error(exc)
            log.error("sync failed: %s: %s", type(exc).__name__, exc)  # noqa: TRY400 -- One line per failed night, no traceback.
            return
        else:
            return
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
        pause(GUARD_RETRY_S)


def loop(run_dir: Path, lock: IO[str], config: Path | None = None) -> None:
    """The supervised worker: waits for the history disk (never exits for it), resumes an
    unfinished stage 1 at once, then runs a whole pass every day at SYNC_AT_UTC; the config is
    read again before each (GuardWait)."""
    gate = GuardWait(config)
    gate.wait()
    if not stage_file("1", ".complete").exists():
        log.warning("loop: stage 1 is not complete; resuming it now from its manifest")
        guarded_run(gate, lock, lambda: fetch("1"))
    while True:
        now = wall_s()
        pause(next_sync(now) - now)
        guarded_run(gate, lock, lambda: run_pass(run_dir))


def check(config: str, cfg: dict[str, Any]) -> int:
    """Read-only: the guard's verdict for a sound config as one JSON line on stdout; exit 0 also
    with the disk absent. With the disk present it also reads the register: "unverifiable" is the
    number of held files that were never verified and that Binance still publishes without a
    .CHECKSUM (kept, no held refusal; null with the disk absent, a text when the register cannot
    be read). It writes, creates and locks nothing."""
    verdict = history_guard(cfg, need_receipt=False)
    register = register_path(Path(cfg["root"]))
    unverifiable: int | str | None = None
    if not verdict:
        try:
            unverifiable = len(read_register(register))
        except (OSError, ValueError) as exc:
            unverifiable = f"register unreadable: {type(exc).__name__}: {exc}"
    report = {
        "tool": "mirror",
        "config": config,
        "root": cfg["root"],
        "run_dir": cfg["run_dir"],
        "guard": verdict or "ok",
        "active": not verdict and history_guard(cfg, need_receipt=True) == "",
        "mbit": cfg["mbit"]["mirror"],
        "unverifiable": unverifiable,
        "register": str(register),
    }
    sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
    sys.stdout.flush()
    return 0


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        prog="mirror.py",
        description="Mirror of Binance's public USD-M archive (data.binance.vision) on the history"
        " disk.",
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=CONFIG, help=f"history config (default {CONFIG})")
    common.add_argument(
        "--run-dir", help="the config's run_dir (locks, mirror.pass.json); refused when another"
    )
    commands = top.add_subparsers(dest="command", required=True)
    commands.add_parser("check", parents=[common], help="read-only: config and guard verdict")
    for name, text in (("list", "write a stage's manifest"), ("fetch", "fetch a stage")):
        sub = commands.add_parser(name, parents=[common], help=text)
        sub.add_argument("stage", choices=("1", "daily", "2"))
    commands.add_parser("sync", parents=[common], help="one whole pass, then the pass record")
    commands.add_parser("loop", parents=[common], help="the supervised daily worker")
    return top


def run_command(args: argparse.Namespace, run_dir: Path) -> int:
    """list, fetch or sync under the sync lock; a failing guard or a refused manifest: exit 1."""
    with (run_dir / SYNC_LOCK).open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.error("REFUSED: another mirror command holds %s", run_dir / SYNC_LOCK)  # noqa: TRY400 -- An expected refusal, no traceback.
            return 1
        try:
            require_guard()
            if args.command == "sync":
                run_pass(run_dir)
            elif args.command == "list":
                build_manifest(args.stage)
            else:
                fetch(args.stage)
        except GuardError as exc:
            log.error("REFUSED: history guard: %s", exc)  # noqa: TRY400 -- An expected refusal, no traceback.
            return 1
        except ManifestError as exc:
            log.error("REFUSED: %s", exc)  # noqa: TRY400 -- An expected refusal, no traceback.
            return 1
    return 0


def run_loop(run_dir: Path, config: Path | None = None) -> int:
    """The loop, one at a time (mirror.loop.lock held for its life)."""
    with (
        (run_dir / LOOP_LOCK).open("a", encoding="utf-8") as single,
        (run_dir / SYNC_LOCK).open("a", encoding="utf-8") as lock,
    ):
        try:
            fcntl.flock(single, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.error("REFUSED: another mirror loop holds %s", run_dir / LOOP_LOCK)  # noqa: TRY400 -- An expected refusal, no traceback.
            return 1
        loop(run_dir, lock, config)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    logging.basicConfig(
        stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    try:
        cfg = load_config(Path(args.config))
    except ConfigError as exc:
        log.error("REFUSED: config %s", exc)  # noqa: TRY400 -- An expected refusal, no traceback.
        return 2
    run_dir = Path(cfg["run_dir"])
    if args.run_dir is not None and Path(args.run_dir).resolve() != run_dir.resolve():
        log.error("REFUSED: --run-dir %s is not the config's run_dir %s", args.run_dir, run_dir)
        return 2
    if args.command == "check":
        return check(args.config, cfg)
    configure(cfg)
    run_dir.mkdir(mode=RUN_DIR_MODE, parents=True, exist_ok=True)
    if args.command == "loop":
        return run_loop(run_dir, Path(args.config))
    return run_command(args, run_dir)


if __name__ == "__main__":
    sys.exit(main())
