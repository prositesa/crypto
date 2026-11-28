# ruff: noqa: INP001 -- Standalone router payload, deployed without a package.
"""Mirror of Bybit's, OKX's and Kraken's public market history on the USB history disk, kept up
to date by itself.

The user asked for it on 2026-10-16 ("Bybit وOKX حملها وخلها تتحدث اوتوماتيك"); Kraken Derivatives
was added the same day as the fourth exchange (.cache/kr-design/PLAN.md 6.4 RC-KR2). No account, no
key, no trading: public keyless reads only, paced far below each venue's documented limit. Since
2026-11-27 (HISTORY-ON-USB-20261127, HISTORY-FULL-ON-USB-20261127, HISTORY-ROLLING-YEARS-20261127
and the approval of .cache/claude-85437152/data-tools-design-20261127/HISTORY-DESIGN.md 2.3-2.6,
3.1-3.4) it also downloads the WHOLE trade history of every crypto USDT- and USDC-margined perpetual
of the three venues, and it writes only under the history root on the USB disk.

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
gap row, growth counters, compact, unlink), including the complete move receipt (item 7). While it
fails nothing is written or deleted anywhere under the root; the loop logs one line when the verdict
changes and re-checks every SYNC_RETRY_S; it never exits for a missing disk. Logs go to stderr (the
supervisor appends them to run/venues.log). Locks: <run_dir>/.venues-loop.lock (one loop) and
<run_dir>/.venues.lock (taken while a pass runs); whoever takes a lock writes its pid into it.

Bybit has no bulk archive of 1-minute candles, so they come from its public REST API v5
(api.bybit.com): the symbol universe from instruments-info (live AND status=Closed, so delisted
contracts are included), 1m klines, funding history and 1h open interest of every crypto USDT linear
perpetual (decision 1 of DATA-TOOLS-DESIGN-ANSWERS-20261127 covers the non-trade history too:
symbolType '' or 'innovation', not tokenized gold; a TradFi perpetual gets no new file, the files
already held stay), written as gzip CSV files per symbol: one file per complete month, one per
complete day of the current month; on the first sync of a new month the days are sealed into the
month's file (from the daily files, REST only for a missing day) and the daily files go. Every file
is complete when it lands (written whole, then renamed) and is never appended to later.

OKX publishes an official daily all-swap archive found through a JSON listing API
(/api/v5/public/market-data-history): one zip per UTC+8 day with the 1m candles of every perpetual
swap, delisted ones included, and one with the funding rates, from 2021-09-01. The zips are kept
whole as published (they also hold the coin-margined swaps, whose rows readers ignore: decision 3 of
DATA-TOOLS-DESIGN-ANSWERS-20261127) and verified against the MD5 the CDN sends (Content-MD5, else a
plain ETag). Days without a daily funding file (2022-01 and around) are patched with the monthly
per-family funding files of the crypto families. Open interest has no archive: daily values since
2024-01-01 and hourly values from the first sync on come from
rubik/stat/contracts/open-interest-history, for the crypto USDT swaps only (instCategory "1", not
tokenized gold: decision 1 covers the non-trade history too; the files already held of a TradFi swap
stay).

Kraken (futures.kraken.com, linear perpetuals PF_<COIN>USD) has no bulk archive either: the universe
is /derivatives/api/v3/instruments, live and ?expired=true; klines_1m, mark_1m, index_1m,
funding_1h, oi_5m, liqvol_1m and liqvol_1h are written like Bybit's (kr-design KC4: klines and the
analytics only for the 13 crypto categories of KRAKEN_CRYPTO; funding_1h for every crypto PF_ of
the trade scope, kraken_class: decision 1 covers the non-trade history too, so a TradFi category,
tokenized gold or a category never measured gets no new funding file, the files already held
stay). Delisted symbols are cut at their last funding row + 1 h, else after their last minute
with volume.

Trade history (the dataset `trades` of each venue, always the LAST dataset of a venue's pass, its
files newest period first across all symbols, so the small datasets stay current and a full disk
keeps the newest trades). Scope: crypto USDT/USDC perpetuals only (decision 1 of
DATA-TOOLS-DESIGN-ANSWERS-20261127): Bybit symbolType '' or 'innovation' with settleCoin USDT or
USDC; OKX families -USDT/-USDC whose instCategory is "1" (a family OKX no longer lists and no kept
catalogue record names is planned as crypto by the rule `okx-unrecorded`, one whose kept record has
no category by the rule `okx-instCategory:empty`, both written in the plan, never silently); Kraken
PF_ whose category is a measured crypto one (KRAKEN_CRYPTO_SEEN; an unknown category or none is not
planned, warned and recorded in the plan); tokenized gold (XAUT, PAXG) is TradFi on every venue
(rule tokenized-gold, readme-answers Q-FV-3/30). Coin-margined, dated, spot, margin and options
trade files are never listed. Each pass also honours trades.<venue>.from and
<root>/manifests/rolling/floor-year.json (no trade file of a year before earliest_trade_year is
planned or downloaded; a malformed floor-year file stops the trade stage). Files:
    bybit/trades/<SYM>/<SYM><YYYY-MM-DD>.csv.gz   as published on public.bybit.com/trading, one per
        UTC day from max(first candle, 2020-03-25) to the delisting day (no launchTime fallback: a
        symbol without a probed first candle is not planned this pass); Content-Length, the MD5 of a
        single-part ETag (a multipart ETag '-N' carries none), the whole gzip stream, header form B1
        or B2, the column count of every line, and the first and last line by era (descending rows
        and fraction seconds up to 2021-12-06, ascending integer seconds 2021-12-07..2022-12-20,
        ascending fraction seconds after); a 404 is recorded in bybit-trades.absent.jsonl (asked
        again every pass while the day is younger than ABSENT_YOUNG_DAYS, else every
        ABSENT_RETRY_DAYS).
    okx/trades/<FAMILY>-SWAP/<FAMILY>-SWAP-trades-<YYYY-MM>.zip   module 1 monthly files as
        published (UTC+8 months from 2021-10, complete and published months only), families of a
        month taken from that month's verified all-swap candle files and listed 5 per call (a
        month listed with fewer files than families is listed again a day later, OKX_SHORT_TRIES
        listings in all, and every month every RECHECK_DAYS: OKX publishes late and backfills);
        Content-MD5 or MD5 ETag, the one CSV member read to its end (CRC, ZIP64 members included),
        layout O1 (6 columns) or O2 (7) by column count, every line's column count, first and last
        line time and side; every kept file is HEADed every RECHECK_DAYS and fetched again when its
        ETag changed (OKX re-publishes old files; a fault of a file fetched again is registered at
        once, and TRADE_STREAK_STOP unanswered HEADs or fresh faults in a row end the re-check, due
        again TRADE_PAUSE_S later; it waits while the stage is paused; a HEAD answering 404, a file
        OKX no longer publishes, is no unanswered HEAD: the kept file stays and the walks of that
        re-check go past it); a kept file listed at a new URL is HEADed first and only downloaded
        again when its ETag or length changed.
    kraken/trades/<PF_SYM>/<PF_SYM>-trades-<YYYY-MM[-DD]>.csv.gz   written from the public
        executions history (api/history/v3/market/<symbol>/executions, 1000 a page, continuation
        token), one file per complete month and per day of the current month, days sealed into the
        month, each unit once it ended KRAKEN_TRADES_SETTLE ago (one hour: the history's lag was
        measured at seconds on 2026-11-27, plus a documented margin); rows in non-decreasing order
        of the element timestamp (the venue's own page order is not by timestamp in some eras: a row
        up to KRAKEN_TRADES_REORDER_MS below the highest timestamp seen is put in its place, a later
        one is a refusal), execution uids unique among the executions of one timestamp (overlapping
        pages land there), every row inside the unit; each row keeps the element and the execution
        timestamp (they differ by milliseconds in some eras) and the maker, taker and old taker
        orders' orderType as given (the only trade-type marker the venue publishes). Files written
        before the execution timestamp column (KRAKEN_TRADES_HEADER_V1) stay valid: their two
        timestamps were equal on every row, and they are read with the column filled from the first.
A file whose format is not one of the measured ones is a per-file refusal
(<venue>-trades.refused.jsonl), asked again after REFUSED_RETRY_DAYS or by another program version,
never blocking the other files. A file whose download failed (checksum, length, gzip or ZIP CRC, an
OKX file listed but 404, a Kraken error) is recorded in <venue>-trades.failed.jsonl and asked again
FAILED_RETRY_DAYS later, once a week after FAILED_STUCK failures; a register row stays until its
file lands after it (a held file whose new download failed keeps waiting). TRADE_STREAK_STOP fresh
failures or refusals in a row (an outage, or a file property never measured) stop the venue's trade
stage for TRADE_PAUSE_S (<venue>-trades.paused.json). Fresh: a failure of a file with no failed row
that is no suspect, a refusal of a file with no refused row; a failure of a file already in the
failed register is registered at once and is no fresh failure (due retries or a new program version
never stop the stage). The refusals of a streak are recorded like any refusal; its failures are not
registered at the stop but kept as suspects in the pause file, and a suspect that fails again in a
later pass is registered at once, so a stop never meets the same rows again. A Bybit 404 is an
absent day (recorded, asked again by its age), never part of a streak. The floor year is read again
before every new trade download and before a downloaded file is renamed into place, so a roll-off
during a stage never brings a rolled year back. Files above RESUME_MIN_BYTES resume by HTTP Range
(<venue>-trades.partial.json).

Growth counters (design change ROLL-GROWTH-COUNTERS, read by history_move.py roll): every data file
that lands (an archive file or trade file renamed into place, a REST unit or trade unit written, an
instrument snapshot) and every daily file deleted after its month landed is counted, per UTC day, in
<root>/manifests/growth/venues.json {"schema": 1, "tool": "venues", "updated_ms", "days":
{YYYY-MM-DD: {steady_landed, steady_deleted, backfill_landed, backfill_deleted}}} (bytes, the last
62 days), trade and non-trade data of all three venues alike. A file is steady when the period its
name ends with (a day or a month; OKX names a UTC+8 one) ended within the config's
rolling.growth_window_days before the day it lands (for a deleted file: the day it landed, its
mtime), and after the move receipt's completed_ms (the first whole-history download, newest periods
first, is backfill however recent its periods; for a deleted file: its month ended after it), else
backfill; a file that replaces a held copy counts the held copy as deleted with the landing's kind.
The file is rewritten atomically under the guard at the end of every pass and every 5 minutes while
files land; a failing guard or write keeps the counts. Manifests, ledgers, registers, state and
partial files are not counted. The program writes no hold (holds are for lab jobs only).

Manifests under <root>/manifests/: <venue>-<dataset>.jsonl (every file to have, written atomically
before any download) with a .summary.json (row count, sha256, plan evidence), and
<venue>-<dataset>.done.jsonl (one row per verified file, appended with fsync as each file lands).
<venue>.complete is written when a whole pass over every dataset of the venue ended without a
failure. After every sync pass in which every enabled venue finished and no file it already held was
refused, failed or left waiting for the retry of a failed download, <run_dir>/venues.pass.json
{tool, root, finished_ms, held_refused} is written atomically (history_move.py prune-nvme waits for
one after the move receipt). Keys or paths that would leave the root are refused.

Pacing: Bybit API 3 requests/s over at most 2 kept-alive connections (HTTP 403 means over the limit:
every Bybit request pauses 15 minutes, a third 403 in a row stops Bybit until the next run); Bybit
files one at a time, BYBIT_FILES_PER_S; OKX listing API one call per 1.5 s, OKX REST 4/s, OKX files
one at a time with 0.5 s between them; Kraken 1 request/s on one kept-alive connection
($VENUES_KRAKEN_RPS), HTTP 429 or 403, Cloudflare's error 1015 and apiLimitExceeded are strikes (the
first pauses Kraken 10 minutes, a second in a row stops Kraken until the next run, and any writes
kraken_rps_cap = 1 into manifests/kraken-state.json). Backoff with retries on 429, 5xx, timeouts and
the venues' rate-limit codes (Bybit 10006/10018, OKX 50011/50061). Bytes are uncapped unless
mbit.venues is positive. Stdlib only.

Budget and disk: each sync pass takes no new file after SYNC_BUDGET_S (20 h); the next pass resumes
the rest. The loop starts immediately, waits one hour after complete passes (trade files that only
wait in their registers or behind a stage pause count as complete for this) and SYNC_RETRY_S after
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
import heapq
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
FAILED_RETRY_DAYS = 1  # a trade file whose download failed is asked again a day later
FAILED_STUCK = 3  # after this many failures it no longer holds the roll-off and
FAILED_STUCK_RETRY_DAYS = 7  # is asked again once a week (at once by another program)
TRADE_STREAK_STOP = 10  # this many fresh failures or refusals in a row stop a trade stage and
TRADE_PAUSE_S = 6 * 3600  # pause that venue's trade stage (an outage, an unmeasured property)

VENUES = ("bybit", "okx", "kraken")
TRADES = "trades"
PROOF_FILE = "venues.pass.json"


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
ROLLING_KEYS = frozenset({"forecast_days", "growth_window_days", "full_margin_bytes"})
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


def make_dirs(folder: Path) -> None:
    """Create a folder and its missing ancestors. Under the history root only the missing folders
    strictly below the existing root, each made alone (no parents=True): a root gone after the
    guard (the disk detached, the bare mount point left) raises GuardError, or FileNotFoundError
    when it goes during the call, and nothing is made at or above it on the device below the mount
    (HISTORY-ON-USB; PR2 integrated review, data-safety 6). Elsewhere (the NVMe run dir) as
    before."""
    if not under_root(folder):
        folder.mkdir(parents=True, exist_ok=True)
        return
    missing: list[Path] = []
    current = folder
    while not current.exists():
        if current == ROOT:
            raise GuardError(f"history guard: root-missing: {ROOT}; no folder is created")
        missing.append(current)
        current = current.parent
    for path in reversed(missing):
        path.mkdir(exist_ok=True)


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
BYBIT_ANY_RE = re.compile(
    r"[A-Z0-9]{1,40}"
)  # every linear perpetual of the universe (USDC: ...PERP)
BYBIT_SETTLES = ("USDT", "USDC")
BYBIT_CRYPTO_TYPES = frozenset(
    {"", "innovation"}
)  # symbolType of a crypto perpetual (LIVE-DESIGN 1)
BYBIT_TRADES_URL = "https://public.bybit.com/trading"
# Header forms of the trading archive, measured 2026-11-27 (history-measure SUMMARY 1): exactly two.
BYBIT_TRADE_HEADERS = {
    "timestamp,symbol,side,size,price,tickDirection,trdMatchID,grossValue,homeNotional,"
    "foreignNotional": "B1",
    "timestamp,symbol,side,size,price,tickDirection,trdMatchID,grossValue,homeNotional,"
    "foreignNotional,RPI": "B2",
}
# The era switch days were bisected on BTCUSDT only (history-measure SUMMARY 1).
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
OKX_MS_RE = re.compile(r"\d{13}", re.ASCII)
OKX_SIDES = frozenset({"buy", "sell"})  # upper case up to 2022-07, lower case after (measured)
OKX_FAMILY_BATCH = 5  # the server refuses more than 5 families a call (code 50025, measured)
OKX_SHORT_TRIES = 3  # listings of a month that names fewer files than families, a day apart
OKX_FUNDING_MONTHLY_RE = re.compile(r"([A-Z0-9]{1,30}-USDT-SWAP)-fundingrates-(\d{4}-\d{2})\.zip")

KRAKEN_SYMBOL_RE = re.compile(r"PF_[A-Z0-9]{1,30}USD")
# The TradFi categories (LIVE-DESIGN 0.3, HISTORY-DESIGN 0.2): excluded from the trade history
# (decision 1 of DATA-TOOLS-DESIGN-ANSWERS-20261127); only a measured crypto category
# (KRAKEN_CRYPTO_SEEN) is planned.
KRAKEN_TRADFI = frozenset({"xStocks", "Equities", "Commodities", "Forex", "Pre-IPO", "Indices"})
# Tokenized gold is TradFi on every venue (readme-answers Q-FV-3/30 names Bybit's XAUT and PAXG
# TradFi; decision 1 of DATA-TOOLS-DESIGN-ANSWERS-20261127 keeps metals out of the history), by
# base coin and whatever class the venue gives it: Kraken lists PF_PAXGUSD and PF_XAUTUSD under
# category "Stablecoin" (instruments of 2026-11-26).
TOKENIZED_GOLD = frozenset({"XAUT", "PAXG"})
TOKENIZED_GOLD_RULE = "tokenized-gold"
TOKENIZED_GOLD_NOTE = (
    "tokenized-gold: XAUT and PAXG are TradFi metals (readme-answers Q-FV-3/30, decision 1 of "
    "DATA-TOOLS-DESIGN-ANSWERS-20261127), excluded whatever class the venue gives them"
)
KRAKEN_TRADES_PATH = "/api/history/v3/market/{symbol}/executions"
KRAKEN_TRADES_PAGE = 1000  # executions a page (measured: a fixed 1000 with count=1000)
# A trade unit is planned only once it ended this long ago (TIME-CALIBRATION-ALL-PHASES-20261127;
# PR2 integrated review, data-safety 3). Measured 2026-11-27 18:25-19:36 UTC with keyless
# executions GETs from the laptop, 1 a second (claude-85437152 scratchpad kraken-lag/FACTS.md):
# windows of PF_XBTUSD and of a small PF_ (PF_GPSUSD) ending at the request time, fetched again 5
# to 70 minutes later, never gained or lost an execution (the window that ended 0.48 s before its
# request already held all 835 of its executions; its newest one was 3.97 s before its end), and
# the last hour of 2026-11-26 plus the first 10 minutes after midnight were identical 18 and 19
# hours after that day ended. Measured lag L <= 5 s. Safety margin: one hour, never below 3 x L
# (15 s) and far under the 2-day cap: a delay of the history service after an incident was not
# measured, and a unit written too early lands short for good, every row passing every check (the
# month is then sealed from it); one hour covers up to 720 x L and is one pass (SYNC_POLL_S).
KRAKEN_TRADES_SETTLE = HOUR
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
# The header of the trade files written up to 2026-11-28: no execution timestamp column. That
# program refused every element whose execution timestamp differed from the element timestamp, so
# each of their rows had both equal; read_trade_lines reads them with the column filled from
# timestamp_ms, and a month is sealed from such daily files in the current format.
KRAKEN_TRADES_HEADER_V1 = ",".join(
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
# timestamp_ms is the element timestamp (the venue's since/before filter by it, measured 2026-11-28;
# the files are written in its order); the execution timestamp is kept beside it. Measured
# 2026-11-28 (keyless executions GETs from the laptop, 1 a second; claude-85437152
# kraken-ts-20261128/FACTS.md): the element timestamp was 1 to 107 ms after
# the execution timestamp on some rows of 2025-03..2026-10-06 and equal on every sampled row before
# and after; it was never earlier. No relation between the two is required here: both are kept.
KRAKEN_TRADES_HEADER = KRAKEN_TRADES_HEADER_V1 + ",execution_timestamp_ms"
KRAKEN_TRADES_NCOL_V1 = KRAKEN_TRADES_HEADER_V1.count(",") + 1
KRAKEN_TRADES_NCOL = KRAKEN_TRADES_HEADER.count(",") + 1
# How far below the highest element timestamp seen a venue row may come and still be put in its
# place (TradeWriter); a row below one already written is a refusal of the unit. Measured
# 2026-11-28 (claude-85437152 kraken-ts-20261128/FACTS.md): the executions history's page order is
# not by timestamp in 2022-06..2025-01, the same order ascending, descending and in split windows
# (2023-06-01 00-03 UTC: 2,691 executions each way, none repeated, none outside the window); whole
# PF_XBTUSD months 2023-08 (314,167 rows) went at most 30.2 s below the highest timestamp seen.
# Margin: ten minutes, 20 x that; the cost is only the rows held meanwhile (a few thousand). The
# walk's stop for a venue ignoring before uses the same bound (kraken_executions).
KRAKEN_TRADES_REORDER_MS = 10 * 60_000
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
# The categories measured on crypto PF_ perpetuals: the klines allow-list, two more of the live
# instruments of 2026-11-26, and six more that only delisted ones carry, every one tradfi false, in
# both kept copies of the expired list (instruments?expired=true of 2026-10-16,
# .cache/kr-design/account-costs-history/evidence/live/instruments_expired.json, and of 2026-10-23,
# .cache/claude-85437152/fv/LA-FV3-raw/run1/kraken/K04_futures_instruments_expired.body): NFT (7
# contracts: LOOKS MOCA ME ANIME ID RARI OMI), Payment and value (STMX AVA), Social (OG ZORA),
# Interoperability (AXL SXT), Culture (EDU) and DTF (LCAP), each PF_<name>USD. The trade plan takes
# these only; a category in neither this list nor KRAKEN_TRADFI (or none) is not planned, named in
# a warning and in the plan, as Bybit and OKX refuse an unknown class (PR2 integrated review,
# data-safety 7: a new TradFi category was planned as crypto until someone listed it).
KRAKEN_CRYPTO_SEEN = KRAKEN_CRYPTO | {
    "Stablecoin",
    "Real-world assets",
    "NFT",
    "Payment and value",
    "Social",
    "Interoperability",
    "Culture",
    "DTF",
}
KRAKEN_UNKNOWN_NOTE = (
    "a PF_ category in neither KRAKEN_TRADFI nor the measured crypto categories (or none) is not "
    "planned until it is added to one of them (decision 1 of DATA-TOOLS-DESIGN-ANSWERS-20261127: "
    "crypto only, never by default)"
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
KRAKEN_PAGE_ROUNDS = 3  # an executions page: rounds of API_TRIES tries, KRAKEN_BAN_S apart
KRAKEN_STAGES = ("live", "delisted")  # live symbols first, delisted ones after them
KRAKEN_1015_RE = re.compile(rb"\b1015\b")  # Cloudflare's "error code: 1015" (rate limited) page
SECONDS_MAX = (
    10**11
)  # an epoch below this is in seconds (until the year 5138), at or above it in ms
ISO_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?Z")

PART_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._#-]{0,150}")
# ASCII digits only: every number is written into ASCII files, and a str pattern's \d also takes
# other scripts' digits (a full-width digit would pass, then fail the ASCII encode of the file).
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", re.ASCII)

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


class RolledOffError(Exception):
    """A trade file's year was rolled off (floor-year.json moved past it) after it was planned: it
    is not downloaded, or not landed when the move came during its download."""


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
    make_dirs(path.parent)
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
    make_dirs(path.parent)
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
    config's int(share * total) + extra_bytes (50 GB on the history disk). Below it ok() is False:
    no data file is written, one gap row {reason: disk_reserve} goes to <ROOT>/venues-gaps.jsonl
    (under the guard) and an ERROR to the log, again once an hour while it lasts; above the floor +
    RESERVE_RESUME_MARGIN it resumes by itself. Not paused but below the floor +
    RESERVE_WARN_MARGIN it logs ERROR once a day with the days left at the fill rate measured since
    its first reading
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
                    "reserve guard: free space of %s unknown (%s); no data file is written",
                    ROOT,
                    exc,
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
    again. A manifest whose rows did not change (same row count and sha256 in the summary, same
    size on disk) is not written again, only its summary: a Bybit trades manifest is about 35 MB
    and changes about once a day while a sync pass runs every hour.
    """
    data = rows_bytes(rows)
    digest = hashlib.sha256(data).hexdigest()
    path = mfile(venue, dataset, ".jsonl")
    old = load_json(mfile(venue, dataset, ".summary.json"))
    if not (
        isinstance(old, dict)
        and old.get("sha256") == digest
        and old.get("rows") == len(rows)
        and file_size(path) == len(data)
    ):
        write_atomic(path, data)
    summary = {
        "venue": venue,
        "dataset": dataset,
        "rows": len(rows),
        "sha256": digest,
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
    off on load; compact() keeps only the rows whose file still exists, and rewrites the file only
    when it drops a row or the file holds a superseded or unreadable line (a whole Bybit trade
    ledger is about 200 MB: rewriting it every pass would rewrite GBs a day on the USB disk). Rows
    are held as their JSON lines and decoded by get(): for 580 k synthetic Bybit trade rows on
    CPython 3.14 that held 289 MB (293 MB peak while loading) against 653 MB (876 MB peak) as
    dicts. Every write runs the guard first, so compact never drops rows (or writes) while the
    history disk is absent.
    """

    def __init__(self, venue: str, dataset: str) -> None:
        self.path = mfile(venue, dataset, ".done.jsonl")
        self.rows: dict[str, bytes] = {}  # key -> its last JSON line (with the line end)
        self.stale = 0  # superseded or unreadable lines in the file (compact rewrites it)
        self.lock = threading.Lock()
        self.fh: BinaryIO | None = None
        try:
            with self.path.open("rb") as handle:
                lines = handle.readlines()  # no whole-file buffer next to the lines
        except FileNotFoundError:
            lines = []
        if lines and not lines[-1].endswith(b"\n"):
            lines.pop()
            write_atomic(self.path, b"".join(lines))
            log.warning("%s: torn last line cut off", self.path.name)
        for line in lines:
            try:
                rec = json.loads(line)
            except ValueError:
                log.warning("%s: unreadable row skipped", self.path.name)
                self.stale += 1
                continue
            if isinstance(rec, dict) and isinstance(rec.get("key"), str):
                self.stale += rec["key"] in self.rows
                self.rows[rec["key"]] = line
            else:
                self.stale += 1

    def get(self, key: object) -> dict[str, Any] | None:
        line = self.rows.get(cast("str", key))
        return None if line is None else cast("dict[str, Any]", json.loads(line))

    def has(self, key: object) -> bool:
        """True when the key has a row (no decoding)."""
        return cast("str", key) in self.rows

    def add(self, rec: dict[str, Any]) -> None:
        line = (json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n").encode()
        with self.lock:
            require_guard()
            if self.fh is None:
                make_dirs(self.path.parent)
                self.fh = self.path.open("ab")  # Kept open for the pass.
            self.fh.write(line)
            self.fh.flush()
            os.fsync(self.fh.fileno())
            self.stale += rec["key"] in self.rows
            self.rows[rec["key"]] = line

    def compact(self) -> None:
        with self.lock:
            self._close()
            require_guard()
            keep = {k: r for k, r in self.rows.items() if file_size(safe_path(k, quiet=True)) >= 0}
            if keep.keys() != self.rows.keys() or self.stale:
                write_atomic(self.path, b"".join(keep.values()))
            self.rows, self.stale = keep, 0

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
    at). A torn last line is cut off on load. drop_done() rewrites it with one row per key, without
    the rows of files that landed after them.
    """

    def __init__(self, venue: str, dataset: str, kind: str) -> None:
        self.path = mfile(venue, dataset, f".{kind}.jsonl")
        self.rows: dict[str, dict[str, Any]] = {}
        self.superseded = 0  # rows a later row of the same key replaced (dropped by drop_done)
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            data = b""
        if data and not data.endswith(b"\n"):
            data = data[: data.rfind(b"\n") + 1]
            write_atomic(self.path, data)
            log.warning("%s: torn last line cut off", self.path.name)
        for line in data.splitlines():
            with contextlib.suppress(ValueError):
                row = json.loads(line)
                if isinstance(row, dict) and isinstance(row.get("key"), str):
                    self.superseded += row["key"] in self.rows
                    self.rows[row["key"]] = row

    def get(self, key: str) -> dict[str, Any] | None:
        return self.rows.get(key)

    def put(self, row: dict[str, Any]) -> None:
        append_line(self.path, row)
        self.superseded += row["key"] in self.rows
        self.rows[row["key"]] = row

    def drop_done(self, ledger: Ledger) -> None:
        """Drop the rows of files that landed after them (landed_after). A row written after its
        file landed stays: a held file whose new download failed or was refused (a held file no
        longer the size its ledger row names, an OKX file re-published or listed under another URL)
        keeps waiting for its retry instead of being fetched again at every pass."""
        keep = {key: row for key, row in self.rows.items() if not landed_after(ledger, key, row)}
        if keep.keys() != self.rows.keys() or self.superseded:
            write_atomic(self.path, rows_bytes(list(keep.values())))
            self.rows, self.superseded = keep, 0


def landed_after(ledger: Ledger, key: str, row: dict[str, Any]) -> bool:
    """True when the ledger holds the key and its file landed after the register row was written:
    the ledger row's `at` (UTC seconds) against the row's `last` (a refusal or failure) or `at` (an
    absent day), in ms; the same second, or a time that cannot be read, counts as after."""
    if not ledger.has(key):
        return False
    landed_text = (ledger.get(key) or {}).get("at")
    seen = row.get("last", row.get("at"))
    if not isinstance(landed_text, str) or type(seen) is not int:
        return True
    try:
        landed = calendar.timegm(time.strptime(landed_text, "%Y-%m-%dT%H:%M:%SZ")) * 1000
    except ValueError:
        return True
    return seen < landed + 1000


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


def failure_due(row: dict[str, Any] | None, now: int) -> bool:
    """A trade file whose download failed is asked again FAILED_RETRY_DAYS after its last failure,
    FAILED_STUCK_RETRY_DAYS once it failed FAILED_STUCK times, at once by another program."""
    if row is None:
        return True
    last, count = row.get("last"), row.get("count")
    if row.get("program") != PROGRAM or not isinstance(last, int) or not isinstance(count, int):
        return True
    days = FAILED_STUCK_RETRY_DAYS if count >= FAILED_STUCK else FAILED_RETRY_DAYS
    return now - last >= days * DAY


def failed_stuck(row: dict[str, Any] | None) -> bool:
    """A file that failed FAILED_STUCK times: visible in its register, it holds no roll-off."""
    count = row.get("count") if row is not None else None
    return isinstance(count, int) and count >= FAILED_STUCK


def refuse(refusals: KeyLog, key: str, reason: str) -> None:
    """Record a per-file refusal or failure (reason, first and last seen, count, this program)."""
    now = now_ms()
    old = refusals.get(key) or {}
    first, count = old.get("first"), old.get("count")
    first = first if isinstance(first, int) else now
    count = count if isinstance(count, int) else 0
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
    """manifests/<venue>-<dataset>.partial.json: {key: {etag, length, md5, checksum}} of the
    downloads above RESUME_MIN_BYTES whose <file>.part is kept for an HTTP Range resume (design 2.3,
    2.4). An entry is written when such a download starts and removed when it lands or is
    discarded.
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


GROWTH: Growth | None = None  # venues' growth counters under ROOT (growth())
MAKE_GROWTH = threading.Lock()  # one Growth per root, also when worker threads ask at once


def growth() -> Growth:
    """venues' growth counters, <root>/manifests/growth/venues.json (made at first use for the
    configured root; written under the guard by Growth.flush)."""
    global GROWTH  # noqa: PLW0603 -- One counter per run and root, like the loaded config.
    with MAKE_GROWTH:
        if GROWTH is None or GROWTH.root != ROOT:
            GROWTH = Growth("venues", ROOT, guard_verdict, growth_window_days, now_ms, log.warning)
        return GROWTH


def count_landed(dest: Path, nbytes: int, held: int) -> None:
    """A data file of nbytes landed at dest: counted as landed in the growth counters, the held
    copy it replaced (held bytes, -1 for none) as deleted with the landing's kind (Growth.landed:
    by its name and the move receipt)."""
    growth().landed(nbytes, growth_period_end(dest.name), held)


def delete_data(path: Path) -> bool:
    """unlink_guarded of a data file, counted as deleted in the growth counters by its size and
    the day it landed (its mtime, read before the unlink)."""
    try:
        info: os.stat_result | None = path.stat()
    except OSError:
        info = None
    if not unlink_guarded(path):
        return False
    if info is not None:
        growth().deleted(info.st_size, growth_period_end(path.name), growth_mtime_ms(info))
    return True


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
    A kept connection that the server closed meanwhile is opened again once, but only while no
    part of the answer has reached on_head or sink: a reset in the middle of a body is a NetError
    (sent again it would hand sink the whole body a second time after the bytes it already wrote).
    Any other exception closes the connection, so a half-read answer is never reused.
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
        handed = False  # some of this answer reached on_head or sink: it is never sent again
        try:
            conn.request(method, target, headers=headers)
            resp = conn.getresponse()
            got = {k.lower(): v for k, v in resp.getheaders()}
            body = b""
            if on_head is not None:
                handed = True
                on_head(resp.status, got)
            if method == "HEAD":
                resp.read()
            elif sink is not None and resp.status in (HTTP_OK, HTTP_PARTIAL):
                while chunk := resp.read(256 * 1024):
                    handed = True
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
            if (
                reused
                and not handed
                and isinstance(
                    exc, (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError)
                )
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
        self.kraken_outage = False  # an executions page used up its rounds, none answered since
        self.deadlines: dict[
            str, float
        ] = {}  # venue -> CLOCK.mono() after which its sync takes no new file
        self.budget_noted: set[str] = set()
        self.lock = threading.Lock()
        self.requests: dict[str, int] = {}
        self.bytes: dict[str, int] = {}
        self.held_refused: dict[
            str, int
        ] = {}  # venue -> files it held whose check failed this pass
        self.finished: set[str] = set()  # venues whose pass ran to its end (not blocked, no error)

    def count(self, venue: str, nbytes: int = 0, request: bool = True) -> None:  # noqa: FBT001, FBT002 -- Preserve the deployed positional flag ABI.
        with self.lock:
            self.requests[venue] = self.requests.get(venue, 0) + int(request)
            self.bytes[venue] = self.bytes.get(venue, 0) + nbytes

    def outcome(self, venue: str, held: bool, result: str) -> str:  # noqa: FBT001 -- Small internal outcome helper.
        """Count a file the venue already held (a ledger row) that ends this pass refused or failed,
        or still waits for the retry of a failed download ("failing", counted at every pass like a
        refusal): such a pass is not clean (venues.pass.json is not written)."""
        if held and result in HELD_REFUSALS:
            with self.lock:
                self.held_refused[venue] = self.held_refused.get(venue, 0) + 1
        return result


HELD_REFUSALS = frozenset({"failed", "failing", "refused"})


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
    held = file_size(dest)
    write_atomic(dest, data)
    count_landed(dest, len(data), held)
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
        delete_data(path)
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


GOOD = {"skip", "ok", "adopted", "sealed", "nodata", "unreachable", "absent", "rolled"}
# Trade files that wait in their registers (a refusal or failure not due yet) or behind a stage
# pause: a pass sooner changes nothing for them, so they keep the hourly cadence (no SYNC_RETRY_S
# loop for one stuck file), but no <venue>.complete is written while any waits.
WAITING = frozenset({"refused", "failing", "paused", "stopped"})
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
                delete_data(path)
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
                    ds.venue, ledger.has(r.get("key")), rest_unit(ctx, ds, ledger, r)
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


# ---------------------------------------------------------------- trade history (common)


@dataclass(frozen=True)
class Scope:
    """Which periods a venue's trade plan keeps (design 2.6 and the rolling-years interface):
    trades.<venue>.from (first month kept, "" = earliest; OKX: a UTC+8 month) and the
    earliest_trade_year of <root>/manifests/rolling/floor-year.json (None when absent)."""

    venue: str
    first_month: str
    floor_year: int | None

    def month_ok(self, label: str) -> bool:
        """label "YYYY-MM": a UTC month (Bybit, Kraken) or a UTC+8 month label (OKX)."""
        return (not self.first_month or label >= self.first_month) and (
            self.floor_year is None or int(label[:4]) >= self.floor_year
        )

    def day_ok(self, ms: int) -> bool:
        return self.month_ok(ym(ms))

    def describe(self) -> dict[str, Any]:
        return {"from": self.first_month or "earliest", "earliest_trade_year": self.floor_year}


FLOOR_YEAR_MAX = 9999


def floor_year() -> int | None:
    """earliest_trade_year of <root>/manifests/rolling/floor-year.json (history_move.py roll writes
    it right before deleting a rolled year); None when the file is absent. Unreadable or malformed:
    ScopeError, so no trade file is planned that could belong to a rolled year."""
    path = ROOT / "manifests" / "rolling" / "floor-year.json"
    try:
        data = json.loads(path.read_bytes())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise ScopeError(f"{path}: {exc}") from None
    year = data.get("earliest_trade_year") if isinstance(data, dict) else None
    if type(year) is not int or not 1 <= year <= FLOOR_YEAR_MAX:
        raise ScopeError(f"{path}: no valid earliest_trade_year")
    return year


def trade_scope(venue: str) -> Scope:
    """The current scope of a venue's trades (read at every pass: no restart needed)."""
    if CFG is None:
        raise ScopeError("config not loaded")
    first = CFG["trades"][venue]["from"]
    return Scope(venue, "" if first == "earliest" else first, floor_year())


def growth_window_days() -> int:
    """rolling.growth_window_days of the loaded config, read at every count: the growth counters
    class a file by it (history_move.py roll measures growth over that window); 0 while no config
    is loaded (every file then counts as backfill, never as growth)."""
    if CFG is None:
        return 0
    return int(CFG["rolling"]["growth_window_days"])


def newest_first(rows: list[dict[str, Any]], period: Callable[[dict[str, Any]], str]) -> None:
    """Sort trade rows newest period first across all symbols, by key within a period."""
    rows.sort(key=lambda r: r["key"])
    rows.sort(key=period, reverse=True)


def floor_guard(year: int) -> None:
    """RolledOffError when floor-year.json, read now, puts `year` before earliest_trade_year
    (history_move.py roll writes it right before the first deletion of a rolled year); ScopeError
    when it is unreadable. Read before every new trade download and again right before a
    downloaded file is renamed into place, so a roll-off during a long stage or a long download
    never brings a rolled year back."""
    floor = floor_year()
    if floor is not None and year < floor:
        raise RolledOffError(f"year {year} is before earliest_trade_year {floor}")


def landing_check(
    check: Callable[[Path], dict[str, Any]], year: int
) -> Callable[[Path], dict[str, Any]]:
    """check, then floor_guard(year): the last step before download() renames the part."""

    def checked(path: Path) -> dict[str, Any]:
        found = check(path)
        floor_guard(year)
        return found

    return checked


def bybit_trade_year(row: dict[str, Any]) -> int:
    return int(row["key"][-17:-13])  # <SYM>YYYY-MM-DD.csv.gz: the UTC year


def okx_trade_year(row: dict[str, Any]) -> int:
    return int(row["period"][:4])  # the UTC+8 month label, as history_move.py rolls OKX off


def kraken_trade_year(row: dict[str, Any]) -> int:
    return time.gmtime(row["start"] // 1000).tm_year


# venue -> the year of a trade row (the one history_move.py rolls off by)
TRADE_YEARS: dict[str, Callable[[dict[str, Any]], int]] = {
    "bybit": bybit_trade_year,
    "okx": okx_trade_year,
    "kraken": kraken_trade_year,
}


def pause_path(venue: str) -> Path:
    return mfile(venue, TRADES, ".paused.json")


def pause_state(venue: str) -> dict[str, Any]:
    """manifests/<venue>-trades.paused.json {until_ms, reason, program, suspects}, {} when absent
    or unreadable."""
    data = load_json(pause_path(venue))
    return cast("dict[str, Any]", data) if isinstance(data, dict) else {}


def paused_s(venue: str) -> float:
    """Seconds the venue's trade stage stays paused after a streak stop (run_trades); 0 when it is
    not paused or another program wrote the pause (a new version tries at once)."""
    data = pause_state(venue)
    until = data.get("until_ms")
    if type(until) is not int or data.get("program") != PROGRAM:
        return 0.0
    return max(0, until - now_ms()) / 1000


def pause_suspects(venue: str) -> set[str]:
    """The keys whose failures a stopped streak left unregistered (whichever program stopped it):
    a later failure of one is registered at once (TradeFiles.note_failure)."""
    found = pause_state(venue).get("suspects")
    return {key for key in found if isinstance(key, str)} if isinstance(found, list) else set()


def pause_trades(venue: str, reason: str, suspects: set[str]) -> None:
    body = {
        "until_ms": now_ms() + TRADE_PAUSE_S * 1000,
        "reason": reason[:300],
        "program": PROGRAM,
        "suspects": sorted(suspects),
    }
    write_atomic(pause_path(venue), dump_json(body))


def keep_suspects(venue: str, suspects: set[str]) -> None:
    """After a stage no streak stopped: the pause file keeps the suspects still to settle (one that
    landed, failed again and was registered, or left the plan goes); written only when they
    changed, the pause itself as it was."""
    if pause_suspects(venue) != suspects:
        state = pause_state(venue) | {"suspects": sorted(suspects)}
        write_atomic(pause_path(venue), dump_json(state))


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
        data = gzip.compress(body, 6, mtime=0)
        held = file_size(dest)
        write_atomic(dest, data)
        count_landed(dest, len(data), held)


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
    """Every USDT and USDC linear perpetual, live (Trading) and delisted (status=Closed), with its
    settle and quote coin, symbolType and first candle. A live contract wins over an old closed one
    of the same name. Kept in manifests/bybit-universe.json. The klines, funding and open-interest
    datasets keep their USDT scope, crypto only (bybit_plans); USDC enters only the trade plan.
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
                or r.get("settleCoin") not in BYBIT_SETTLES
            ):
                continue
            if r.get("status") not in BYBIT_KEEP_STATUS:
                continue
            symbol = r.get("symbol")
            if not isinstance(symbol, str) or not BYBIT_ANY_RE.fullmatch(symbol):
                log.warning("bybit: symbol %r refused (unexpected shape)", symbol)
                continue
            closed = r.get("status") == "Closed"
            entry: dict[str, Any] = {
                "status": "Closed" if closed else "Trading",
                "launch": int_or_zero(r.get("launchTime")),
                "delivery": int_or_zero(r.get("deliveryTime")) if closed else 0,
                "symbolType": str(r.get("symbolType") or ""),
                "settle": str(r.get("settleCoin")),
                "quote": str(r.get("quoteCoin") or ""),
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
            and BYBIT_ANY_RE.fullmatch(symbol)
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
        "bybit universe: %d USDT/USDC perpetuals (%d live, %d delisted), %d probed",
        len(universe),
        live,
        len(universe) - live,
        len(need),
    )
    return universe


def bybit_usdt(symbol: str, entry: dict[str, Any]) -> bool:
    """A USDT perpetual (the scope of klines, funding and open interest; entries kept from before
    the USDC widening carry no quote and are USDT by their name)."""
    return entry.get("quote", "USDT") == "USDT" and BYBIT_SYMBOL_RE.fullmatch(symbol) is not None


def bybit_plans(universe: dict[str, Any], now: int) -> dict[str, list[dict[str, Any]]]:
    """Every file of every USDT dataset of the crypto perpetuals (bybit_data_class: decision 1 of
    DATA-TOOLS-DESIGN-ANSWERS-20261127 covers the non-trade history too, so a stock, ETF,
    commodity or forex perpetual and tokenized gold get no new klines, funding or open-interest
    file; the files already held stay); delisted symbols first (they never change), then live
    ones."""
    today = day_start(now)
    plans: dict[str, list[dict[str, Any]]] = {ds.name: [] for ds in BYBIT_DATASETS}
    for symbol in sorted(universe, key=lambda s: (universe[s].get("status") != "Closed", s)):
        entry = universe[symbol]
        if not bybit_usdt(symbol, entry) or not bybit_data_class(symbol, entry)[0]:
            continue
        first = entry.get("first")
        if not isinstance(first, int) or first < 0:
            continue
        end = today
        if entry.get("status") == "Closed" and entry.get("delivery"):
            end = min(today, ceil_to(entry["delivery"], MIN))
        for ds in BYBIT_DATASETS:
            plans[ds.name] += plan_units(ds, symbol, first, end, today)
    return plans


BYBIT_DAY_RE = re.compile(r"bybit/trades/([A-Z0-9]{1,40})/\1(\d{4})-(\d{2})-(\d{2})\.csv\.gz")


def bybit_trade_key(symbol: str, day: int) -> str:
    return f"bybit/{TRADES}/{symbol}/{symbol}{ymd(day)}.csv.gz"


def bybit_trade_day(key: object) -> int | None:
    """The UTC day (ms) of a Bybit trade key, None for a key of another shape."""
    found = BYBIT_DAY_RE.fullmatch(key) if isinstance(key, str) else None
    if found is None:
        return None
    return calendar.timegm((int(found[2]), int(found[3]), int(found[4]), 0, 0, 0)) * 1000


def bybit_trade_label(row: dict[str, Any]) -> str:
    return cast("str", row["key"])[-17:-7]  # <SYM>YYYY-MM-DD.csv.gz: the day


def bybit_trade_class(entry: dict[str, Any]) -> tuple[bool, str]:
    """(crypto, rule) of a Bybit perpetual from its symbolType: '' and 'innovation' are crypto,
    every other value (stock, ETF, commodity, forex, any new one) is not. A Closed contract carries
    its symbolType in instruments-info, and the universe keeps it for one that is no longer listed;
    an entry without the field is read as '' (rule written in the plan)."""
    kind = entry.get("symbolType")
    if not isinstance(kind, str):
        return True, "bybit-symbolType-absent"
    return kind in BYBIT_CRYPTO_TYPES, f"bybit-symbolType:{kind or 'empty'}"


def bybit_data_class(symbol: str, entry: dict[str, Any]) -> tuple[bool, str]:
    """(crypto, rule) of a Bybit perpetual for every dataset, trades and non-trade alike:
    bybit_trade_class, and tokenized gold (TOKENIZED_GOLD) is never crypto."""
    crypto, rule = bybit_trade_class(entry)
    if crypto and bybit_base(symbol) in TOKENIZED_GOLD:
        return False, TOKENIZED_GOLD_RULE
    return crypto, rule


def bybit_data_excluded(universe: dict[str, Any]) -> dict[str, str]:
    """The USDT perpetuals of the klines, funding and open-interest scope that are not crypto
    (bybit_data_class), with their rule: written in those datasets' summaries."""
    excluded: dict[str, str] = {}
    for symbol in sorted(universe):
        entry = universe[symbol]
        if isinstance(entry, dict) and bybit_usdt(symbol, entry):
            crypto, rule = bybit_data_class(symbol, entry)
            if not crypto:
                excluded[symbol] = rule
    return excluded


def bybit_base(symbol: str) -> str:
    """The base coin of a Bybit linear perpetual: its symbol without the USDT, USDC or PERP (the
    USDC perpetuals' <BASE>PERP) suffix."""
    for suffix in ("USDT", "USDC", "PERP"):
        if symbol.endswith(suffix):
            return symbol.removesuffix(suffix)
    return symbol


def bybit_settle(symbol: str, entry: dict[str, Any]) -> str:
    settle = entry.get("settle")
    if isinstance(settle, str) and settle:
        return settle
    return "USDT" if BYBIT_SYMBOL_RE.fullmatch(symbol) else ""  # kept from the USDT-only universe


def bybit_trade_plan(
    universe: dict[str, Any], now: int, scope: Scope
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The trade day files (design 2.3): every crypto USDT/USDC perpetual, one row per UTC day from
    max(first candle, 2020-03-25) to min(delisting day, yesterday), in scope, newest day first. The
    first candle comes only from bybit_probe (no launchTime fallback: old contracts carry the
    2018-01-01 placeholder); a symbol whose probe gave None is not planned this pass, -1 (never
    traded) never. Returns the rows and the plan's evidence (classes by rule, exclusions)."""
    today = day_start(now)
    rows: list[dict[str, Any]] = []
    rules: Counter[str] = Counter()
    excluded: dict[str, str] = {}
    unprobed: list[str] = []
    for symbol in sorted(universe):
        entry = universe[symbol]
        if not isinstance(entry, dict) or not BYBIT_ANY_RE.fullmatch(symbol):
            continue
        settle = bybit_settle(symbol, entry)
        crypto, rule = bybit_data_class(symbol, entry)
        if settle not in BYBIT_SETTLES or not crypto:
            excluded[symbol] = rule if settle in BYBIT_SETTLES else f"settle {settle or 'none'}"
            continue
        first = entry.get("first")
        if not isinstance(first, int) or first < 0:
            if first is None:
                unprobed.append(symbol)
            continue
        rules[rule] += 1
        end = today
        delivery = entry.get("delivery")
        if entry.get("status") == "Closed" and isinstance(delivery, int) and delivery > 0:
            end = min(today, ceil_to(delivery, DAY))
        start = day_start(max(first, BYBIT_EARLIEST))
        rows += [
            {"key": bybit_trade_key(symbol, day)}
            for day in range(start, end, DAY)
            if scope.day_ok(day)
        ]
    newest_first(rows, bybit_trade_label)
    info = {
        "scope": scope.describe(),
        "symbols": sum(rules.values()),
        "class_rules": dict(rules),
        "excluded": excluded,
        "tokenized_gold_rule": TOKENIZED_GOLD_NOTE,
        "unprobed": unprobed,
        "files": len(rows),
    }
    return rows, info


def absent_due(row: dict[str, Any] | None, day: int, now: int) -> bool:
    """A day without a file is asked again every pass while it is younger than ABSENT_YOUNG_DAYS
    (files appear about 01:10 UTC the next day), else once every ABSENT_RETRY_DAYS."""
    if row is None or now - day < ABSENT_YOUNG_DAYS * DAY:
        return True
    at = row.get("at")
    return not isinstance(at, int) or now - at >= ABSENT_RETRY_DAYS * DAY


@dataclass
class TradeFiles:
    """One venue's trade-file registers for a pass: the ledger, the refusals, the absent days, the
    failed downloads (kind "failed": key, reason, first, last, count, program) and the kept parts
    of large downloads; year_of gives a row's year (the one history_move.py rolls off by).
    `noted` buffers the fresh failures since the last landed
    file and `fresh` counts the fresh failures and refusals in a row: run_trades registers the
    noted failures when a file lands or the stage ends, and keeps them as suspects in the pause
    file when a streak stops the stage (an outage or a systematic cause must not mark every file
    it met as failed).
    `suspects` are the keys earlier stops left so (pause_suspects): a suspect that fails again is
    registered at once, never a fresh failure, so no stop is met twice at the same rows."""

    venue: str
    ledger: Ledger
    refused: KeyLog
    absent: KeyLog
    failed: KeyLog
    partials: Partials
    year_of: Callable[[dict[str, Any]], int]
    seals: bool = False  # daily units sealed into months (Kraken): stale dailies go before compact
    noted: list[tuple[str, str]] = field(default_factory=list)
    fresh: int = 0
    suspects: set[str] = field(default_factory=set)

    @classmethod
    def open(cls, venue: str, *, seals: bool = False) -> TradeFiles:
        return cls(
            venue,
            Ledger(venue, TRADES),
            KeyLog(venue, TRADES, "refused"),
            KeyLog(venue, TRADES, "absent"),
            KeyLog(venue, TRADES, "failed"),
            Partials(venue, TRADES),
            TRADE_YEARS[venue],
            seals,
        )

    def waiting(self, key: str) -> bool:
        """An absent day, a recorded refusal or a file that failed FAILED_STUCK times: visible in
        their registers."""
        return (
            self.absent.get(key) is not None
            or self.refused.get(key) is not None
            or failed_stuck(self.failed.get(key))
        )

    def ready(self, row: dict[str, Any]) -> str:
        """Right before a new download: "" when it may start, "failing" while a failed file waits
        for its retry (failure_due), "rolled" when floor-year.json, read now, puts the row's year
        before earliest_trade_year. ScopeError when that file is unreadable."""
        if not failure_due(self.failed.get(row["key"]), now_ms()):
            return "failing"
        try:
            floor_guard(self.year_of(row))
        except RolledOffError:
            return "rolled"
        return ""

    def note_failure(self, key: str, reason: str) -> None:
        """A failed download. A file already in the failed register, or a suspect of an earlier
        streak stop, is registered at once and is no fresh failure: it says nothing new about an
        outage, and left unregistered it would stop the stage at the same rows after every pause
        (due retries and every retry after a new program version among them). Any other file is a
        fresh failure, noted until settle registers it."""
        if self.failed.get(key) is not None or key in self.suspects:
            refuse(self.failed, key, reason)
            self.suspects.discard(key)
            return
        self.noted.append((key, reason))
        self.fresh += 1

    def note_refusal(self, key: str, reason: str) -> None:
        """A format refusal, recorded at once as always; only a file without an earlier refusal
        row (asked again after REFUSED_RETRY_DAYS or by a new program) is a fresh refusal."""
        fresh = self.refused.get(key) is None
        refuse(self.refused, key, reason)
        if fresh:
            self.fresh += 1

    def settle(self) -> None:
        """Register the noted failures (a file landed after them, or the stage ended)."""
        for key, reason in self.noted:
            refuse(self.failed, key, reason)
        self.noted.clear()
        self.fresh = 0

    def open_suspects(self, rows: list[dict[str, Any]]) -> set[str]:
        """The suspects still to settle: planned in rows and not landed."""
        if not self.suspects:
            return set()
        planned = {row.get("key") for row in rows}
        return {key for key in self.suspects if key in planned and not self.ledger.has(key)}

    def close(self) -> None:
        if self.seals:
            drop_sealed_dailies(self.ledger)
        self.ledger.compact()
        self.absent.drop_done(self.ledger)
        self.refused.drop_done(self.ledger)
        self.failed.drop_done(self.ledger)


def bybit_trade_unit(  # noqa: C901, PLR0911, PLR0912 -- One file: per-outcome returns before effects.
    ctx: Ctx, files: TradeFiles, row: dict[str, Any]
) -> str:
    """One Bybit trade day file: "skip" (recorded, same size), "absent" (HTTP 404, recorded),
    "refused" (a format the archive was not measured to have, recorded), "failing" (failed before,
    retry not due), "rolled" (its year was rolled off), "ok", "budget", "disk_reserve", "invalid"
    or "failed" (noted: run_trades registers it)."""
    key = row.get("key")
    dest = safe_path(key)
    day = bybit_trade_day(key)
    if dest is None or day is None:
        return "invalid"
    key = cast("str", key)
    rec = files.ledger.get(key)
    if rec and file_size(dest) == rec.get("bytes"):
        return "skip"
    now = now_ms()
    gone = files.absent.get(key)
    if gone is not None and not absent_due(gone, day, now):
        return "absent"
    if not refusal_due(files.refused.get(key), now):
        return "refused"
    if wait := files.ready(row):
        return wait
    if over_budget(ctx, "bybit"):
        return "budget"
    if not RESERVE.ok():
        return "disk_reserve"
    require_guard()
    url = f"{BYBIT_TRADES_URL}/{key.split('/')[2]}/{dest.name}"
    check = landing_check(bybit_trades_check(day), files.year_of(row))
    problem = ""
    for attempt in range(FILE_TRIES):
        ctx.bybit_files.wait()
        try:
            if attempt:  # the floor again before each new try: a roll-off during the last one
                floor_guard(files.year_of(row))
            got = download(
                ctx, "bybit", url, dest, check, resume=Resume(files.partials, key), need_length=True
            )
        except HttpStatus as exc:
            problem = str(exc)
            if exc.status == HTTP_NOT_FOUND:
                files.absent.put({"key": key, "day": day, "at": now_ms()})
                return "absent"
            if exc.status not in RETRY_STATUSES and exc.status < HTTP_SERVER_ERROR:
                break
            backoff(attempt, 10.0)
        except RolledOffError:
            return "rolled"
        except Refused as exc:
            files.note_refusal(key, str(exc))
            log.warning("bybit: %s refused (asked again later): %s", key, exc)
            return "refused"
        except (NetError, DataError, OSError) as exc:
            problem = f"{type(exc).__name__}: {exc}"
            log.warning("bybit: %s: %s", key, problem)
            backoff(attempt, 5.0)
        else:
            got.pop("url", None)  # rebuilt from the key
            files.ledger.add({"key": key, **got})
            return "ok"
    log.error("bybit: FAILED %s: %s", key, problem)
    files.note_failure(key, problem)
    return "failed"


LANDED = frozenset({"ok", "adopted", "sealed"})
NO_DOWNLOAD = ("disk_reserve", "blocked")  # outcomes of a stage that could not download


def stop_streak(files: TradeFiles, rows: list[dict[str, Any]]) -> str:
    """A streak of TRADE_STREAK_STOP fresh failures or refusals: the stage pauses TRADE_PAUSE_S.
    The streak's noted failures are not registered now (an outage must not mark every file it met)
    but kept as suspects in the pause file, with the earlier suspects still to settle: a suspect
    that fails again in a later pass is registered at once and is no fresh failure, so the next
    stop, if any, comes at other rows. Returns why the stage stopped."""
    stopped = f"{files.fresh} fresh failures or refusals in a row"
    log.error(
        "%s trades: %s (an outage, or a file property never measured); the stage stops for %.0f h, "
        "its failures registered when they fail again after the pause",
        files.venue,
        stopped,
        TRADE_PAUSE_S / 3600,
    )
    suspects = files.open_suspects(rows) | {key for key, _reason in files.noted}
    files.noted.clear()
    files.fresh = 0
    pause_trades(files.venue, stopped, suspects)
    return stopped


def run_trades(
    ctx: Ctx,
    files: TradeFiles,
    rows: list[dict[str, Any]],
    unit: Callable[[Ctx, TradeFiles, dict[str, Any]], str],
) -> dict[str, int]:
    """Run a venue's trade rows in order (already scoped and sorted newest first); one file's
    refusal or failure never stops the others, and a failed file waits for its retry (failure_due).
    TRADE_STREAK_STOP fresh
    failures or refusals in a row stop the stage and pause it TRADE_PAUSE_S
    (manifests/<venue>-trades.paused.json): an outage, or a property of the files that was never
    measured (a single-part ETag that is not the MD5, a last line of another form), must not walk
    and mark the whole plan; the failures of that streak are not registered then but kept as
    suspects (stop_streak), registered at once when they fail again. An unreadable floor-year.json
    met before a download stops the stage as well (the failures noted before it are registered)."""
    venue = files.venue
    left = paused_s(venue)
    if left > 0:
        log.warning("%s trades: paused %.0f min more after a stopped stage", venue, left / 60)
        files.ledger.close()
        return {"paused": 1}
    files.suspects = pause_suspects(venue)
    counts: dict[str, int] = {}
    stopped = streak = ""
    began = last_note = CLOCK.mono()
    try:
        for i, row in enumerate(rows, 1):
            held = files.ledger.has(row.get("key"))
            try:
                result = unit(ctx, files, row)
            except ScopeError as exc:
                log.error("%s trades: %s; the stage stops", venue, exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
                result, stopped = "scope_refused", "floor year unreadable"
            tally(counts, ctx.outcome(venue, held, result))
            if result in LANDED:
                files.settle()
            elif files.fresh >= TRADE_STREAK_STOP:
                stopped = streak = stop_streak(files, rows)
                tally(counts, "stopped")
            if stopped or i == len(rows) or CLOCK.mono() - last_note > PROGRESS_EVERY_S:
                last_note = CLOCK.mono()
                log.info(
                    "%s trades: %d/%d files %s, %.2f GB so far, %.0f s",
                    venue,
                    i,
                    len(rows),
                    counts,
                    ctx.bytes.get(venue, 0) / 1e9,
                    last_note - began,
                )
            if stopped:
                break
        if not streak:
            files.settle()
            keep_suspects(venue, files.open_suspects(rows))
    finally:
        files.close()
    return counts


def run_bybit_trades(ctx: Ctx, rows: list[dict[str, Any]]) -> dict[str, int]:
    """The Bybit trade stage, last in the Bybit pass: the plan rows in the CURRENT scope (from and
    floor-year read now, so a rolled year is never fetched from an older manifest), newest first."""
    try:
        scope = trade_scope("bybit")
    except ScopeError as exc:
        log.error("bybit trades: %s; no trade file this pass", exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        return {"scope_refused": 1}
    todo = []
    for row in rows:
        day = bybit_trade_day(row.get("key"))
        if day is not None and scope.day_ok(day):
            todo.append(row)
    newest_first(todo, bybit_trade_label)
    return run_trades(ctx, TradeFiles.open("bybit"), todo, bybit_trade_unit)


def write_trade_manifest(venue: str, rows: list[dict[str, Any]], info: dict[str, Any]) -> None:
    write_manifest(venue, TRADES, rows, {"plan": info})


def bybit_trade_manifest(universe: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The trade plan of this pass written as the trades manifest; None when the scope cannot be
    read (the manifest then stays as it was)."""
    try:
        scope = trade_scope("bybit")
    except ScopeError as exc:
        log.error("bybit trades: %s; the trade plan is not rebuilt", exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        return None
    rows, info = bybit_trade_plan(universe, now_ms(), scope)
    write_trade_manifest("bybit", rows, info)
    log.info(
        "bybit trades plan: %d files of %d symbols (%d excluded, %d not probed yet)",
        len(rows),
        info["symbols"],
        len(info["excluded"]),
        len(info["unprobed"]),
    )
    return rows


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
    todo = [r for r in rows if not ledger.has(r["key"])]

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
    """Bybit's pass: klines, funding and open interest first, the trade files last."""
    names = [*(ds.name for ds in BYBIT_DATASETS), TRADES]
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
            excluded = bybit_data_excluded(universe)
            for ds in BYBIT_DATASETS:
                ledger = Ledger("bybit", ds.name)
                write_manifest(
                    "bybit",
                    ds.name,
                    plans[ds.name],
                    {
                        "estimate": rest_estimate(ds, plans[ds.name], ledger, BYBIT_RPS),
                        "excluded": excluded,
                        "tokenized_gold_rule": TOKENIZED_GOLD_NOTE,
                    },
                )
            trades = bybit_trade_manifest(universe)
            plans[TRADES] = trades if trades is not None else read_manifest("bybit", TRADES) or []
    if mode == "list":
        return {name: load_json(mfile("bybit", name, ".summary.json")) for name in names}
    counts = {ds.name: run_rest(ctx, ds, plans[ds.name], BYBIT_WORKERS) for ds in BYBIT_DATASETS}
    counts[TRADES] = run_bybit_trades(ctx, plans[TRADES])
    return counts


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


def zip_unreadable(exc: RuntimeError, *, reading: bool) -> bool:
    """A RuntimeError of zipfile meaning a member it cannot read: raised by ZipFile() (a zip
    version above the one it supports) or by ZipFile.open() (another compression method such as
    Deflate64, flag bit 5 or 6, encryption: NotImplementedError or RuntimeError, read from the
    CPython 3.14.6 zipfile source and probed on it), never while the member is read. A RuntimeError
    raised while the member is read (reading) and a RecursionError are program faults, raised."""
    return not reading and not isinstance(exc, RecursionError)


def check_zip(path: Path, ncol: int, time_col: int) -> int:
    """The zip holds one CSV whose first and last lines have the expected columns (the last one a
    time
    in epoch ms); reading the member to its end makes zipfile check its CRC. Returns the line
    count. A member zipfile cannot read (zip_unreadable) is refused: the same MD5-checked bytes
    fail the same way, so the pass does not download the file FILE_TRIES times (an all-swap file
    has no refusal register: it is asked again the next pass).
    """
    reading = False
    try:
        with zipfile.ZipFile(path) as z:
            members = [i for i in z.infolist() if not i.is_dir()]
            if len(members) != 1:
                raise DataError(f"{path.name}: {len(members)} members, expected 1")
            with z.open(members[0]) as raw:
                reading = True
                text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
                first = text.readline()
                last, n = first, 1 if first else 0
                for line in text:
                    if line.strip():
                        last, n = line, n + 1
    except (zipfile.BadZipFile, OSError, EOFError, ValueError, zlib.error) as exc:
        raise DataError(f"{path.name}: {type(exc).__name__}: {exc}") from None
    except RuntimeError as exc:
        if not zip_unreadable(exc, reading=reading):
            raise
        raise Refused(f"{path.name}: unreadable member: {type(exc).__name__}: {exc}") from None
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


COMMAS_AND_ENDS = bytes(b for b in range(256) if b not in b",\n")  # what translate deletes


@dataclass
class LineScan:
    """What scan_lines saw: the header, the first and the last data line, the data line count and
    whether some data line has another comma count than the header (ragged). Every line is checked
    at C speed, without a Python loop over hundreds of millions of rows: a block reduced to its
    commas and line ends (bytes.translate) must equal the header's comma run once per line."""

    header: bytes = b""
    first: bytes = b""
    last: bytes = b""
    rows: int = 0
    ragged: bool = False
    started: bool = False
    shape: bytes = b"\n"  # the header's commas, then a line end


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
            scan.shape = b"," * scan.header.count(b",") + b"\n"
            if not block:
                continue
        if not scan.first:
            scan.first = block[: block.index(b"\n")]
        lines = block.count(b"\n")
        scan.rows += lines
        if not scan.ragged and block.translate(None, COMMAS_AND_ENDS) != scan.shape * lines:
            scan.ragged = True
        scan.last = block[block.rfind(b"\n", 0, len(block) - 1) + 1 : -1]
    if tail and not scan.started:
        scan.header, scan.started = tail, True
    elif tail:
        scan.rows += 1
        scan.ragged = scan.ragged or tail.count(b",") != len(scan.shape) - 1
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
    mismatch is a per-file refusal. Whole files were measured in all three eras (the 2020-03-25
    sample of .cache/venues/bybit-research.md; XTZUSDT 2020-12-15 and BTCUSDT 2021-06-15,
    descending fraction seconds, B1; XTZUSDT 2022-06-15, ascending integer seconds, B1; XTZUSDT
    2025-06-15, ascending fraction seconds with 8 integer-only rows, B2 with RPI 0; all downloaded
    whole on 2026-11-27, and this check accepts all four): a single-part ETag equals the whole
    file's MD5 (2020, 2022 and 2025 files), a multipart ETag is that of 8 MiB parts (no MD5 of the
    file), the file is one gzip member ending with one LF and no blank line, every row has the
    header's column count and lies in its day. NOT MEASURED, and not relaxed here: whether every
    symbol switched eras on the days bisected on BTCUSDT (XTZUSDT agrees at yearly resolution).
    Where it does not hold, the files around a switch day are refused and asked again after
    REFUSED_RETRY_DAYS, and run_trades stops the stage after TRADE_STREAK_STOP of them in a row."""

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
        if scan.ragged:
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
    case). A format mismatch is a per-file refusal, and so is a member zipfile cannot read
    (zip_unreadable: another compression method such as Deflate64, flag bits 5 or 6, encryption;
    the 16 measured files are all deflate), so it never stops the pass; a RuntimeError while the
    member is read is a program fault and is raised. The last line of a whole file was not
    measured (only prefixes were read, history-measure SUMMARY 2): a blank trailing CRLF line would
    make every file refused, and run_trades stops the stage after TRADE_STREAK_STOP of them in a
    row."""
    expected = path.name.removesuffix(".part").removesuffix(".zip") + ".csv"
    reading = False
    try:
        with zipfile.ZipFile(path) as z:
            members = [i for i in z.infolist() if not i.is_dir()]
            if len(members) != 1 or members[0].filename != expected:
                names = [i.filename for i in members][:3]
                raise Refused(f"{path.name}: members {names}, expected only {expected}")
            with z.open(members[0]) as raw:
                reading = True
                scan = scan_lines(file_chunks(cast("BinaryIO", raw)))
    except (zipfile.BadZipFile, OSError, EOFError, ValueError, zlib.error) as exc:
        raise DataError(f"{path.name}: {type(exc).__name__}: {exc}") from None
    except RuntimeError as exc:
        if not zip_unreadable(exc, reading=reading):
            raise
        name = f"{type(exc).__name__}: {exc}"
        raise Refused(f"{path.name}: a member zipfile cannot read: {name}") from None
    ncol = scan.header.rstrip(b"\r").count(b",") + 1
    layout = OKX_LAYOUTS.get(ncol)
    if layout is None:
        raise Refused(f"{path.name}: header of {ncol} columns {scan.header[:120]!r}")
    if scan.ragged:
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


@dataclass(frozen=True)
class Resume:
    """Where a large download keeps its partial-state entry: the dataset's Partials and the key."""

    partials: Partials
    key: str


def resume_point(part: Path, saved: dict[str, Any] | None) -> int:
    """The byte a kept part resumes at: its size when its partial-state entry is complete and the
    part is shorter than the file, else 0 (the part is started again)."""
    if saved is None:
        return 0
    have = file_size(part)
    return have if 0 < have < saved["length"] else 0


def start_part(part: Path, resume: Resume | None) -> tuple[int, dict[str, Any] | None]:
    """(offset, partial-state entry) of a new transfer into part: a resumable kept part continues,
    anything else starts from byte 0 with no part and no entry."""
    saved = resume.partials.get(resume.key) if resume is not None else None
    offset = resume_point(part, saved)
    if offset:
        return offset, saved
    part.unlink(missing_ok=True)
    if resume is not None and saved is not None:
        resume.partials.drop(resume.key)
    return 0, None


def checked_transfer(
    name: str, status: int, headers: dict[str, Any], transfer: Transfer, *, need_length: bool
) -> tuple[int, str, str]:
    """(bytes, md5, checksum source) of a finished transfer, checked against what the server
    announced: the status, the length (Content-Length, or the kept length of a resumed file) and
    the MD5 it sends (Content-MD5 or a plain ETag; none for a multipart S3 ETag)."""
    if status not in (HTTP_OK, HTTP_PARTIAL):
        raise HttpStatus(status)
    total = transfer.offset + transfer.got
    if status == HTTP_PARTIAL:
        kept = transfer.saved
        if kept is None:
            raise DataError(f"{name}: a range answer without a kept part")
        length: str | None = str(kept["length"])
        want, source = kept["md5"], kept["checksum"]
    else:
        length = headers.get("content-length")
        want, source = md5_wanted(headers)
    if length is None and need_length:
        raise DataError(f"{name}: no Content-Length to check against")
    if length is not None and (not length.isdigit() or int(length) != total):
        raise DataError(f"{name}: {total} bytes, Content-Length {length}")
    digest = transfer.md5.hexdigest()
    if want and digest != want:
        raise DataError(f"{name}: md5 {digest} != {source} {want}")
    if not want and length is None:
        raise DataError(f"{name}: neither a checksum nor a Content-Length to check against")
    return total, digest, source


def keep_part(exc: Exception, resume: Resume | None) -> bool:
    """A transfer failure keeps the part of a resumable download (a recorded partial-state entry)
    for the next try: a broken connection, a rate limit or a server error."""
    if resume is None or resume.partials.get(resume.key) is None:
        return False
    return isinstance(exc, NetError) or (
        isinstance(exc, HttpStatus)
        and (exc.status in RETRY_STATUSES or exc.status >= HTTP_SERVER_ERROR)
    )


def download(
    ctx: Ctx,
    venue: str,
    url: str,
    dest: Path,
    check: Callable[[Path], dict[str, Any]],
    *,
    resume: Resume | None = None,
    need_length: bool = False,
) -> dict[str, Any]:
    """One archive file to <dest>.part, through the byte cap; verified (checked_transfer, then
    check(part) for the format), then renamed into place and counted in the growth counters
    (count_landed). With resume, a file above
    RESUME_MIN_BYTES keeps its part on a transfer failure and continues by HTTP Range on the next
    try (design 2.3, 2.4). need_length: a missing Content-Length refuses (Bybit: verify by
    Content-Length). Raises HttpStatus, NetError, DataError, Refused or GuardError; check's dict is
    added to the returned ledger fields.
    """
    require_guard()
    make_dirs(dest.parent)
    part = dest.with_name(dest.name + ".part")
    offset, saved = start_part(part, resume)
    keep = False
    try:
        with part.open("r+b" if offset else "wb") as handle:
            transfer = Transfer(
                ctx,
                venue,
                handle,
                offset,
                saved,
                resume.partials if resume is not None else None,
                resume.key if resume is not None else "",
            )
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
        total, digest, source = checked_transfer(
            dest.name, status, headers, transfer, need_length=need_length
        )
        found = check(part)
        require_guard()
        held = file_size(dest)
        part.replace(dest)
        fsync_dir(dest.parent)
        count_landed(dest, total, held)
        if resume is not None and transfer.saved is not None:
            resume.partials.drop(resume.key)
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
        keep = keep_part(exc, resume)
        raise
    finally:
        if not keep and file_size(part) >= 0:
            discard(part)
            if resume is not None and resume.partials.get(resume.key) is not None:
                with contextlib.suppress(GuardError, OSError):
                    resume.partials.drop(resume.key)


def okx_same_file(ctx: Ctx, rec: dict[str, Any], url: str) -> bool:
    """A kept OKX file listed again at another URL (a re-listing can give it a new ?v=; every URL
    measured carries ?v=1001, so whether the version changes without the content is not measured):
    True when a HEAD of the new URL answers 200 with the kept file's ETag and Content-Length, so the
    file (up to 1.38 GB measured) is not downloaded again for a new URL alone. Any other answer (a
    changed ETag or length, a NetError, another status) is False: the file is downloaded as before.
    No HEAD when the kept row has no ETag or the sync's SYNC_BUDGET_S is used up."""
    kept = rec.get("etag")
    if not isinstance(kept, str) or not kept or over_budget(ctx, "okx"):
        return False
    ctx.okx_files.wait()
    try:
        status, headers, _ = transport("HEAD", url, FILE_HEADERS, 30.0)
    except NetError as exc:
        log.info("okx: HEAD of %s: %s; the file is fetched again", url, exc)
        status, headers = 0, {}
    ctx.count("okx")
    etag = str(headers.get("etag", "")).strip().strip('"')
    return (
        status == HTTP_OK
        and etag.lower() == kept.lower()
        and headers.get("content-length") == str(rec.get("bytes"))
    )


def okx_kept(ctx: Ctx, ledger: Ledger, key: str, url: str, dest: Path) -> bool:
    """True when the key's file at dest is kept (its ledger row, the size on disk) as the listed
    one: at the same URL, or at another URL okx_same_file shows to be the kept file (the new URL is
    then recorded in its ledger row, nothing is downloaded)."""
    rec = ledger.get(key)
    if not rec or file_size(dest) != rec.get("bytes"):
        return False
    if rec.get("url") == url:
        return True
    if not okx_same_file(ctx, rec, url):
        return False
    log.info("okx: %s listed at %s, the kept file (same ETag and length)", key, url)
    ledger.add(rec | {"url": url})
    return True


def archive_unit(  # noqa: C901, PLR0911, PLR0912 -- Keep original per-outcome early returns before external effects.
    ctx: Ctx,
    ledger: Ledger,
    row: dict[str, Any],
    check: Callable[[Path], dict[str, Any]],
    force: bool = False,  # noqa: FBT001, FBT002 -- Preserve the deployed positional flag ABI.
    *,
    trade: TradeFiles | None = None,
) -> str:
    """One OKX archive file: "skip" (recorded with the same URL and size, or kept and listed at
    another URL that okx_same_file shows to be the kept file: the new URL is recorded, nothing is
    downloaded), "ok", "missing" (listed but 404), "refused" (a format refusal of a trade file,
    recorded, asked again later), "budget" (the sync's SYNC_BUDGET_S is used up), "disk_reserve"
    (the reserve guard), "rolled" (its year was rolled off), "failing" (a trade file failed before,
    retry not due), "invalid" or "failed". A trade file (trade: its registers) also gets
    TradeFiles.ready before the download, its kept part resumed by Range, the floor read again
    before each new try and before it lands, and its fresh failure, 404 or refusal noted for
    run_trades.
    """
    key, url = row.get("key"), row.get("url")
    dest = safe_path(key)
    if dest is None or not okx_url_ok(url, dest.name):
        return "invalid"
    if not force and okx_kept(ctx, ledger, cast("str", key), cast("str", url), dest):
        return "skip"
    refusals = trade.refused if trade is not None else None
    partials = trade.partials if trade is not None else None
    if refusals is not None and not refusal_due(refusals.get(cast("str", key)), now_ms()):
        return "refused"
    if trade is not None:
        if wait := trade.ready(row):
            return wait
        check = landing_check(check, trade.year_of(row))
    if over_budget(ctx, "okx"):
        return "budget"
    if not RESERVE.ok():
        return "disk_reserve"
    require_guard()
    problem = ""
    for attempt in range(FILE_TRIES):
        ctx.okx_files.wait()
        try:
            if attempt and trade is not None:  # the floor again before each new try
                floor_guard(trade.year_of(row))
            got = download(
                ctx,
                "okx",
                cast("str", url),
                dest,
                check,
                resume=Resume(partials, cast("str", key)) if partials is not None else None,
            )
        except HttpStatus as exc:
            problem = str(exc)
            if exc.status == HTTP_NOT_FOUND:
                log.warning("okx: %s listed but HTTP 404; asked again later", key)
                if trade is not None:
                    trade.note_failure(cast("str", key), "listed but HTTP 404")
                return "missing"
            if exc.status not in RETRY_STATUSES and exc.status < HTTP_SERVER_ERROR:
                break
            backoff(attempt, 10.0)
        except RolledOffError:
            return "rolled"
        except Refused as exc:
            if trade is None:  # only trade files have a refusal register
                problem = f"{type(exc).__name__}: {exc}"
                break
            trade.note_refusal(cast("str", key), str(exc))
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
    if trade is not None:
        trade.note_failure(cast("str", key), problem)
    return "failed"


def run_archive(
    ctx: Ctx,
    dataset: str,
    rows: list[dict[str, Any]],
    check: Callable[[Path], dict[str, Any]],
) -> dict[str, int]:
    ledger = Ledger("okx", dataset)
    counts: dict[str, int] = {}
    began = last_note = CLOCK.mono()
    try:
        for i, row in enumerate(rows, 1):
            held = ledger.has(row.get("key"))
            result = archive_unit(ctx, ledger, row, check)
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


@dataclass
class Recheck:
    """One walk of okx_recheck over the kept files: what it fetched again, the HEADs without an
    answer since the last 200 and the fresh failures or refusals in a row (TRADE_STREAK_STOP of
    either stop it: `stopped` says why), with the OKX trade registers when it rechecks trade files.
    gone: the keys whose HEAD answered 404 in this re-check (key -> when), kept by okx_recheck
    across a pause until a walk ends, and gone past without a HEAD."""

    ctx: Ctx
    dataset: str
    check: Callable[[Path], dict[str, Any]]
    trade: TradeFiles | None
    ledger: Ledger = field(init=False)
    changed: int = 0
    quiet: int = 0
    fresh: int = 0
    stopped: str = ""
    gone: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.ledger = self.trade.ledger if self.trade is not None else Ledger("okx", self.dataset)

    def kept(self, row: dict[str, Any]) -> dict[str, Any] | None:
        """The ledger row of a kept file to HEAD; None for a file not kept, without an ETag or an
        OKX URL, or (trade files) of a year floor-year.json, read now, puts before the floor."""
        rec = self.ledger.get(row["key"])
        if (
            not rec
            or not rec.get("etag")
            or not okx_url_ok(row.get("url"), row["key"].rsplit("/", 1)[-1])
        ):
            return None
        if self.trade is not None:
            try:
                floor_guard(self.trade.year_of(row))
            except RolledOffError:
                return None
        return rec

    def head(self, row: dict[str, Any]) -> str | None:
        """The ETag a HEAD of the file answers; None otherwise, never read as unchanged. A 404 is
        definitive (static.okx.com answers 404 NoSuchKey for a key it does not hold, measured on
        2026-11-27; the 404 even carries an ETag, that of its error body): the key goes into gone
        (the kept file stays) and the 404 does not count toward the streak, so files OKX removed
        never stop the walk. Every other non-200 (a NetError, 403, 429, 5xx) is a HEAD without an
        answer: TRADE_STREAK_STOP of them since the last 200 stop the walk."""
        self.ctx.okx_files.wait()
        try:
            status, headers, _ = transport("HEAD", row["url"], FILE_HEADERS, 30.0)
        except NetError as exc:
            status, headers, problem = 0, {}, str(exc)
        else:
            problem = f"HTTP {status}"
        self.ctx.count("okx")
        if status == HTTP_OK:
            self.quiet = 0
            return cast("str", headers.get("etag", "")).strip().strip('"')
        if status == HTTP_NOT_FOUND:
            self.gone[row["key"]] = utc_now()
            log.warning(
                "okx: %s answers HTTP 404 to its ETag re-check (no longer published); the kept "
                "file stays and the re-check goes past it until it ends",
                row["key"],
            )
            return None
        self.quiet += 1
        if self.quiet >= TRADE_STREAK_STOP:
            self.stopped = f"{self.quiet} unanswered HEADs since the last 200 (last: {problem})"
        return None

    def fetch(self, row: dict[str, Any]) -> str:
        """The file again (archive_unit, forced): a failure or refusal of a trade file is
        registered at once (its kept file stays good; the row waits for its retry and the next
        walk goes past it instead of stopping at it again)."""
        result = archive_unit(self.ctx, self.ledger, row, self.check, force=True, trade=self.trade)
        self.changed += self.ctx.outcome("okx", True, result) == "ok"  # noqa: FBT003 -- A held file.
        if self.trade is not None:
            self.fresh = 0 if result == "ok" else self.fresh + self.trade.fresh
            self.trade.settle()
            if self.fresh >= TRADE_STREAK_STOP:
                self.stopped = f"{self.fresh} fresh failures or refusals in a row"
        return result

    def run(self, rows: list[dict[str, Any]]) -> bool:
        """Walk the rows until the end or a stop; False when SYNC_BUDGET_S, the reserve guard or
        a venue refusal cut it short (then the re-check is not recorded at all)."""
        for row in rows:
            if row["key"] in self.gone:
                continue
            rec = self.kept(row)
            if rec is None:
                continue
            if over_budget(self.ctx, "okx"):
                return self.cut("SYNC_BUDGET_S")
            etag = self.head(row)
            if etag and etag.lower() != rec["etag"].lower():
                log.info(
                    "okx: %s re-published (ETag %s, kept %s); fetching it again",
                    row["key"],
                    etag,
                    rec["etag"],
                )
                result = self.fetch(row)
                if result == "budget" or result in NO_DOWNLOAD:
                    return self.cut(result)
            if self.stopped:
                break
        return True

    def cut(self, why: str) -> bool:
        log.info(
            "okx %s: ETag re-check cut short by %s, %d files fetched again; the next sync makes it",
            self.dataset,
            why,
            self.changed,
        )
        return False

    def close(self) -> None:
        if self.trade is not None:
            self.trade.close()
        else:
            self.ledger.compact()


def okx_recheck(
    ctx: Ctx,
    dataset: str,
    rows: list[dict[str, Any]],
    check: Callable[[Path], dict[str, Any]],
    *,
    trades: bool = False,
) -> int:
    """OKX regenerates old files (backfill, measured for the trade files too): every RECHECK_DAYS a
    HEAD of every kept file; a changed ETag gets the file again (verified; the kept file stays
    until the new one passes). Returns the number of files fetched again. A HEAD without an answer
    (a NetError, a status other than 200 and 404) is never read as unchanged: TRADE_STREAK_STOP of
    them since the last 200 (an outage, a CDN refusing the HEADs) end the re-check, and so do
    TRADE_STREAK_STOP fresh failures or refusals in a row of the trade files fetched again; the
    re-check is then due again TRADE_PAUSE_S later instead of RECHECK_DAYS. A 404 (a file OKX no
    longer publishes; the kept file stays) never counts toward that streak: its key is recorded in
    the state (<dataset>.gone) when the walk stops, every walk after the pause goes past it without
    a HEAD, and the record goes when a walk ends (the next re-check HEADs it again). Cut short by
    SYNC_BUDGET_S, the reserve guard or a venue refusal it is not recorded at all (the next sync
    makes it again). trades: the OKX trade registers (refusals, failures, kept parts) are used,
    each failure or refusal of a file fetched again is registered at once (Recheck.fetch), a file
    whose year floor-year.json, read before its HEAD, puts before earliest_trade_year is skipped,
    and a fetch again lands only if the floor still allows it (ScopeError when that file is
    unreadable).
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
    gone_key = f"{dataset}.gone"
    kept_gone = state.get(gone_key)
    gone = (
        {k: v for k, v in kept_gone.items() if isinstance(k, str) and isinstance(v, str)}
        if isinstance(kept_gone, dict)
        else {}
    )
    walk = Recheck(ctx, dataset, check, TradeFiles.open("okx") if trades else None, gone=gone)
    try:
        finished = walk.run(rows)
    finally:
        walk.close()
    if not finished:
        return walk.changed
    if walk.stopped:
        log.error(
            "okx %s: ETag re-check stopped: %s (an outage, or a property never measured), "
            "%d files fetched again, %d answered 404 (gone past after the pause); due again "
            "in %.0f h",
            dataset,
            walk.stopped,
            walk.changed,
            len(walk.gone),
            TRADE_PAUSE_S / 3600,
        )
        state[dataset] = now - RECHECK_DAYS * 86_400 + TRADE_PAUSE_S
        state[gone_key] = walk.gone
    else:
        log.info(
            "okx %s: ETag re-check done, %d files fetched again, %d answered 404 (kept)",
            dataset,
            walk.changed,
            len(walk.gone),
        )
        state[dataset] = now
        state.pop(gone_key, None)
    write_atomic(path, dump_json(state))
    return walk.changed


def okx_families(
    rows: list[dict[str, Any]], pattern: re.Pattern[str] = OKX_FAMILY_RE
) -> set[str] | None:
    """Swap families (BTC-USDT) named in the given verified candle files, by pattern (default the
    USDT families of the funding patch); None while one of them is not fetched yet.
    """
    ledger = Ledger("okx", OKX_CANDLES.name)
    paths = [safe_path(row["key"], quiet=True) for row in rows]
    for row, path in zip(rows, paths, strict=True):
        rec = ledger.get(row["key"])
        if not rec or file_size(path) != rec.get("bytes"):
            return None  # checked for every file before any is read
    families: set[str] = set()
    for row, path in zip(rows, paths, strict=True):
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
    ctx: Ctx,
    candle_rows: list[dict[str, Any]],
    funding_rows: list[dict[str, Any]],
    universe: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Days with a candle file but no daily funding file (2022-01 and around): the monthly
    per-family
    funding files of those months (only months that ended at least OKX_PUBLISH_LAG_DAYS ago),
    families
    taken from that month's candle files, 5 per call. A month is listed once: returns the rows
    and the
    months listed, which the caller records in manifests/okx-funding-patch.json after the rows
    are in
    the funding manifest (a crash in between lists them again). With the universe, only the crypto
    families (okx_family_class: decision 1 covers the non-trade history too) are listed, and the
    month records the families it left out with their rule.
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
        left_out: dict[str, str] = {}
        if universe is not None:
            for family in sorted(families):
                crypto, rule = okx_family_class(family, universe)
                if not crypto:
                    left_out[family] = rule
        ordered = sorted(families - set(left_out))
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
        listed[month] = {"families": len(ordered), "files": len(rows), "listed_at": utc_now()}
        if left_out:
            listed[month]["excluded"] = left_out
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
    """The open-interest units of the crypto USDT swaps: decision 1 of
    DATA-TOOLS-DESIGN-ANSWERS-20261127 covers the non-trade history too, so a swap whose
    instCategory is not "1" (TradFi) or that is tokenized gold (okx_family_class) gets no new
    file; the files already held stay."""
    today = day_start(now)
    plans: dict[str, list[dict[str, Any]]] = {ds.name: [] for ds in OKX_REST_DATASETS}
    for inst in sorted(universe):
        if not OKX_INST_RE.fullmatch(inst):
            continue  # open interest keeps its USDT scope
        if not okx_family_class(inst.removesuffix("-SWAP"), universe)[0]:
            continue  # crypto only (okx_oi_excluded writes why in the summaries)
        entry = universe[inst]
        end = min(today, entry.get("gone") or today)
        listed = int_or_zero(entry.get("listTime"))
        oi1d, oi1h = OKX_REST_DATASETS
        plans[oi1d.name] += plan_units(oi1d, inst, max(OKX_OI_1D_FROM, listed), end, today)
        start_1h = entry.get("oi1h_from")
        if isinstance(start_1h, int):
            plans[oi1h.name] += plan_units(oi1h, inst, start_1h, end, today)
    return plans


def okx_oi_excluded(universe: dict[str, Any]) -> dict[str, str]:
    """The USDT swaps of the open-interest scope that are not crypto (okx_family_class), with
    their rule: written in the open-interest summaries."""
    excluded: dict[str, str] = {}
    for inst in sorted(universe):
        if OKX_INST_RE.fullmatch(inst):
            crypto, rule = okx_family_class(inst.removesuffix("-SWAP"), universe)
            if not crypto:
                excluded[inst] = rule
    return excluded


def okx_trade_months(today8: dt.date) -> list[str]:
    """The UTC+8 months of the trade archive that are complete and published (the open month
    arrives on T+2 after its end; live recording covers it), from 2021-10, newest first."""
    settled = (today8 - dt.timedelta(days=OKX_PUBLISH_LAG_DAYS)).isoformat()[:7]
    year, month = OKX_TRADES_FIRST
    months: list[str] = []
    while (label := f"{year:04d}-{month:02d}") < settled:
        months.append(label)
        year, month = (year, month + 1) if month < MONTHS_PER_YEAR else (year + 1, 1)
    return months[::-1]


def okx_trade_months_of_day(day: int) -> list[str]:
    """The UTC+8 month labels whose trade files cover the UTC day starting at `day` (design 2.4 and
    the live-prune interface 5): the file of month M runs from M-01 00:00 UTC+8 (the last day of
    M-1 16:00 UTC), so 16:00-24:00 UTC of a month's last UTC day lies in the NEXT month's file."""
    return sorted({ym(day + UTC8), ym(day + DAY - 1 + UTC8)})


def okx_family_class(family: str, universe: dict[str, Any]) -> tuple[bool, str]:
    """(crypto, rule) of an OKX swap family: the instCategory of <family>-SWAP in the universe (the
    live listing and the kept entries of instruments OKX no longer lists); "1" is crypto. OKX
    publishes no class for delisted swaps: a family no kept record names is planned as crypto by the
    rule okx-unrecorded, and one whose kept record carries no category by the rule
    okx-instCategory:empty (both written in the plan; OKX's TradFi swaps are recent listings the
    universe records while they trade). Tokenized gold is never crypto (TOKENIZED_GOLD)."""
    if family.split("-", 1)[0] in TOKENIZED_GOLD:
        return False, TOKENIZED_GOLD_RULE
    entry = universe.get(f"{family}-SWAP")
    if not isinstance(entry, dict):
        return True, "okx-unrecorded"
    category = entry.get("category")
    if isinstance(category, str) and category:
        return category == OKX_CRYPTO_CATEGORY, f"okx-instCategory:{category}"
    return True, "okx-instCategory:empty"


def okx_list_month(ctx: Ctx, month: str, families: list[str]) -> list[dict[str, Any]]:
    """The module-1 monthly trade files of one UTC+8 month for the given families, 5 a call."""
    begin = utc8_ms(dt.date(int(month[:4]), int(month[5:7]), 1))
    rows: list[dict[str, Any]] = []
    for i in range(0, len(families), OKX_FAMILY_BATCH):
        params = {
            "module": "1",
            "instType": "SWAP",
            "instFamilyList": ",".join(families[i : i + OKX_FAMILY_BATCH]),
            "dateAggrType": "monthly",
            "begin": begin,
            "end": begin,
        }
        rows += okx_parse_listing(
            api_get(ctx, ctx.okx_list, "/api/v5/public/market-data-history", params),
            TRADES,
            monthly=True,
            name_re=OKX_TRADES_RE,
        )
    wanted = {f"{family}-SWAP" for family in families}
    return [r for r in rows if r["period"] == month and r["key"].split("/")[2] in wanted]


def okx_month_due(entry: object, now: int) -> bool:
    """A month of the trade listing is listed when it never was; again a day after a listing that
    named fewer files than crypto families (a file OKX published later, a family missing from a
    short answer, an entry whose URL form was refused), OKX_SHORT_TRIES listings in a row at most;
    and every RECHECK_DAYS (OKX's backfill adds and rewrites files). An entry without its listing
    time (listed_ms) is listed again."""
    if not isinstance(entry, dict):
        return True
    at, files, families, tries = (entry.get(k) for k in ("listed_ms", "files", "families", "tries"))
    if type(at) is not int or now - at >= RECHECK_DAYS * DAY:
        return True
    short = type(files) is int and type(families) is int and files < families
    return short and type(tries) is int and tries < OKX_SHORT_TRIES and now - at >= DAY


def okx_list_trades(
    ctx: Ctx,
    universe: dict[str, Any],
    candle_rows: list[dict[str, Any]],
    scope: Scope,
    state: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The trade files of every complete month in scope that is due (okx_month_due; newest
    first): its families from that month's verified all-swap candle files (USDT and USDC families;
    coin-margined -USD swaps never match), the crypto ones listed 5 a call. Returns the rows and,
    per month listed, its evidence (tries: the listings in a row that named fewer files than
    families); a month whose candle files are not all verified waits; a listing failure stops
    here (the months listed so far are kept)."""
    found: list[dict[str, Any]] = []
    listed: dict[str, Any] = {}
    now = now_ms()
    for month in okx_trade_months(utc8_today()):
        old = state.get(month)
        if not okx_month_due(old, now) or not scope.month_ok(month):
            continue
        if over_budget(ctx, "okx"):
            break
        month_rows = [r for r in candle_rows if r["period"].startswith(month)]
        families = okx_families(month_rows, OKX_TRADE_FAMILY_RE) if month_rows else None
        if not families:
            log.info("okx trades %s: waits for that month's verified candle files", month)
            continue
        crypto: list[str] = []
        excluded: dict[str, str] = {}
        unrecorded: list[str] = []
        uncategorized: list[str] = []
        for family in sorted(families):
            ok, rule = okx_family_class(family, universe)
            if not ok:
                excluded[family] = rule
            else:
                crypto.append(family)
                if rule == "okx-unrecorded":
                    unrecorded.append(family)
                elif rule == "okx-instCategory:empty":
                    uncategorized.append(family)
        try:
            rows = okx_list_month(ctx, month, crypto)
        except (ApiError, DataError) as exc:
            log.warning("okx trades %s: listing failed (%s); listed again next run", month, exc)
            break
        found += rows
        before = old.get("tries") if isinstance(old, dict) else None
        short = len(rows) < len(crypto)
        listed[month] = {
            "families": len(crypto),
            "files": len(rows),
            "excluded": excluded,
            "unrecorded": unrecorded,
            "uncategorized": uncategorized,
            "listed_at": utc_now(),
            "listed_ms": now,
            "tries": (before if type(before) is int else 0) + 1 if short else 0,
        }
        log.info(
            "okx trades %s: %d crypto families (%d by rule okx-unrecorded), %d excluded, %d files",
            month,
            len(crypto),
            len(unrecorded),
            len(excluded),
            len(rows),
        )
    return found, listed


def okx_trade_info(
    scope: Scope, state: dict[str, Any], rows: list[dict[str, Any]]
) -> dict[str, Any]:
    """The plan evidence of the OKX trades manifest: scope, months listed, classes by rule."""
    excluded: dict[str, str] = {}
    unrecorded: set[str] = set()
    uncategorized: set[str] = set()
    for month in state.values():
        if isinstance(month, dict):
            excluded |= month.get("excluded") or {}
            unrecorded |= set(month.get("unrecorded") or [])
            uncategorized |= set(month.get("uncategorized") or [])
    return {
        "scope": scope.describe(),
        "files": len(rows),
        "months_listed": len(state),
        "excluded": excluded,
        "unrecorded_rule": "okx-unrecorded: no kept catalogue record; planned as crypto",
        "unrecorded": sorted(unrecorded),
        "uncategorized_rule": (
            "okx-instCategory:empty: a kept catalogue record without a category; planned as crypto"
        ),
        "uncategorized": sorted(uncategorized),
        "tokenized_gold_rule": TOKENIZED_GOLD_NOTE,
    }


def okx_trade_manifest(
    ctx: Ctx,
    universe: dict[str, Any],
    candle_rows: list[dict[str, Any]],
    scope: Scope,
    rows: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """List the new months, then write the trades manifest and, after it, the months listed
    (manifests/okx-trades-listed.json; a crash in between lists them again). rows None: the
    manifest is missing or does not match its summary (a crash, a power cut or a guard failure
    while it was written); the months listed are forgotten first, so every month is listed again
    and no file leaves the plan (kept, they would leave the older months out of every later
    manifest)."""
    path = mfile("okx", "trades-listed", ".json")
    if rows is None:
        log.warning("okx trades: no readable trades manifest; every month is listed again")
        write_atomic(path, dump_json({}))
        rows = []
    state = load_json(path)
    state = state if isinstance(state, dict) else {}
    new, listed = okx_list_trades(ctx, universe, candle_rows, scope, state)
    if new or listed or not mfile("okx", TRADES, ".jsonl").exists():
        rows = merge_rows(rows, new)
        write_trade_manifest("okx", rows, okx_trade_info(scope, state | listed, rows))
    if listed:
        write_atomic(path, dump_json(state | listed))
    return rows


def okx_trade_unit(ctx: Ctx, files: TradeFiles, row: dict[str, Any]) -> str:
    return archive_unit(ctx, files.ledger, row, okx_trades_check, trade=files)


def okx_trades_stage(
    ctx: Ctx, mode: str, universe: dict[str, Any], candle_rows: list[dict[str, Any]]
) -> dict[str, int]:
    """The OKX trade stage, last in the OKX pass: new months listed (not in fetch mode), then the
    files in the CURRENT scope newest month first, then the ETag re-check of the kept ones (not
    while a streak stop pauses the stage: its outage would meet the re-check too)."""
    try:
        scope = trade_scope("okx")
    except ScopeError as exc:
        log.error("okx trades: %s; no trade file this pass", exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        return {"scope_refused": 1}
    rows = read_manifest("okx", TRADES)
    if rows is None or mode != "fetch":
        rows = okx_trade_manifest(ctx, universe, candle_rows, scope, rows)
    if mode == "list":
        return {}
    todo = [r for r in rows if isinstance(r.get("period"), str) and scope.month_ok(r["period"])]
    newest_first(todo, lambda r: cast("str", r["period"]))
    counts = run_trades(ctx, TradeFiles.open("okx"), todo, okx_trade_unit)
    if counts.get("paused") or counts.get("stopped"):
        log.info("okx trades: the stage is paused; the ETag re-check waits for it")
        return counts
    try:
        okx_recheck(ctx, TRADES, todo, okx_trades_check, trades=True)
    except ScopeError as exc:
        log.error("okx trades: %s; the ETag re-check waits for the next pass", exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
    return counts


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
    excluded = okx_oi_excluded(universe)
    for ds in OKX_REST_DATASETS:
        ledger = Ledger("okx", ds.name)
        write_manifest(
            "okx",
            ds.name,
            plans[ds.name],
            {
                "estimate": rest_estimate(ds, plans[ds.name], ledger, OKX_RPS),
                "excluded": excluded,
                "tokenized_gold_rule": TOKENIZED_GOLD_NOTE,
            },
        )
    if mode == "list":
        okx_trades_stage(ctx, mode, universe, manifests[OKX_CANDLES.name])
        names = [a.name for a in OKX_ARCHIVES] + [d.name for d in OKX_REST_DATASETS] + [TRADES]
        return {name: load_json(mfile("okx", name, ".summary.json")) for name in names}
    counts = {
        OKX_CANDLES.name: run_archive(
            ctx,
            OKX_CANDLES.name,
            manifests[OKX_CANDLES.name],
            zip_check(OKX_CANDLES.ncol, OKX_CANDLES.time_col),
        )
    }
    try:
        patch, listed = okx_funding_patch(
            ctx, manifests[OKX_CANDLES.name], manifests[OKX_FUNDING.name], universe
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
        ctx,
        OKX_FUNDING.name,
        manifests[OKX_FUNDING.name],
        zip_check(OKX_FUNDING.ncol, OKX_FUNDING.time_col),
    )
    for ads in OKX_ARCHIVES:
        okx_recheck(ctx, ads.name, manifests[ads.name], zip_check(ads.ncol, ads.time_col))
    for ds in OKX_REST_DATASETS:
        counts[ds.name] = run_rest(ctx, ds, plans[ds.name], 2)
    counts[TRADES] = okx_trades_stage(ctx, mode, universe, manifests[OKX_CANDLES.name])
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
    """The four answer shapes: "charts" {candles, more_candles}, "analytics" {result: {timestamp,
    data, more}, errors}, "executions" {len, elements, continuationToken} (measured 2026-11-27; the
    token is read as absent or null on a last page) and "rest" {result: "success", ...}.
    """
    if shape == "executions":
        elements, token = data.get("elements"), data.get("continuationToken")
        return (
            isinstance(elements, list)
            and type(data.get("len")) is int
            and data["len"] == len(elements)
            and (token is None or isinstance(token, str))
        )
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
    *,
    head: dict[str, Any] | None = None,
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
    text; head, when given, receives the answer's headers (lower-case names).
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
        (head if head is not None else {}).update(headers)  # the caller's copy, if it asked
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


def no_rest_fetch(_ctx: Ctx, symbol: str, _start: int, _end: int) -> list[str]:
    """The trade units are written by kraken_trade_unit (streamed), never through RestDs.fetch."""
    raise DataError(f"kraken trades of {symbol} are not a windowed REST dataset")


# The file names and month sealing of the other Kraken datasets (plan_units, drop_dailies).
KRAKEN_TRADES = RestDs(
    "kraken",
    TRADES,
    TRADES,
    KRAKEN_TRADES_HEADER,
    daily_units=True,
    fetch=no_rest_fetch,
    api="kraken",
)


def kraken_keys(
    value: object, required: frozenset[str], optional: frozenset[str], what: str
) -> dict[str, Any]:
    """value as a dict with exactly the measured keys (required, optional): another shape is a
    refusal of the unit (pinned before code depends on it; design 2.5)."""
    if not isinstance(value, dict):
        raise Refused(f"{what} is not an object")
    keys = set(value)
    if not required <= keys or not keys <= required | optional:
        raise Refused(f"{what} keys {sorted(keys)[:12]} are not the measured ones")
    return value


def kraken_text(value: object, what: str) -> str:
    if not isinstance(value, str) or not KRAKEN_TEXT_RE.fullmatch(value):
        raise Refused(f"{what} {str(value)[:40]!r} is not a plain token")
    return value


def kraken_stamp(value: object, what: str) -> str:
    if type(value) is not int or value < 0:
        raise Refused(f"{what} {str(value)[:40]!r} is not an epoch ms integer")
    return str(value)


def kraken_number(value: object, what: str, *, empty: bool = False) -> str:
    if empty and value == "":
        return ""
    if not isinstance(value, str) or not NUM_RE.fullmatch(value):
        raise Refused(f"{what} {str(value)[:40]!r} is not a number string")
    return value


def kraken_flag(value: object, what: str) -> str:
    if not isinstance(value, bool):
        raise Refused(f"{what} {str(value)[:40]!r} is not a boolean")
    return "true" if value else "false"


def kraken_order(value: object, symbol: str, what: str) -> list[str]:
    """The eight order columns (KRAKEN_ORDER_COLUMNS); orderType is kept exactly as given."""
    order = kraken_keys(value, KRAKEN_ORDER_KEYS, frozenset(), what)
    if order["tradeable"] != symbol:
        raise Refused(f"{what} tradeable {str(order['tradeable'])[:40]!r} is not {symbol}")
    direction = kraken_text(order["direction"], f"{what} direction")
    if direction not in KRAKEN_DIRECTIONS:
        raise Refused(f"{what} direction {direction!r} is not Buy or Sell")
    return [
        kraken_text(order["uid"], f"{what} uid"),
        direction,
        kraken_text(order["orderType"], f"{what} orderType"),
        kraken_number(order["quantity"], f"{what} quantity"),
        kraken_number(order["limitPrice"], f"{what} limitPrice"),
        kraken_flag(order["reduceOnly"], f"{what} reduceOnly"),
        kraken_stamp(order["timestamp"], f"{what} timestamp"),
        kraken_stamp(order["lastUpdateTimestamp"], f"{what} lastUpdateTimestamp"),
    ]


def kraken_execution(element: object, symbol: str) -> tuple[int, str, str]:
    """(element timestamp, execution uid, CSV line) of one executions element in the measured shape
    (history-measure SUMMARY 3): {uid, timestamp, event: {Execution: {execution: {...},
    takerReducedQuantity}}}. The element and the execution timestamp are both kept (the last
    column; they differ by milliseconds in some eras, KRAKEN_TRADES_HEADER)."""
    item = kraken_keys(element, KRAKEN_ELEMENT_KEYS, frozenset(), "element")
    event = kraken_keys(item["event"], frozenset({"Execution"}), frozenset(), "event")
    wrapper = kraken_keys(event["Execution"], KRAKEN_EVENT_KEYS, frozenset(), "Execution")
    execution = kraken_keys(
        wrapper["execution"], KRAKEN_EXECUTION_KEYS, KRAKEN_EXECUTION_OPTIONAL, "execution"
    )
    stamp = kraken_stamp(item["timestamp"], "element timestamp")
    executed = kraken_stamp(execution["timestamp"], "execution timestamp")
    uid = kraken_text(execution["uid"], "execution uid")
    cells = [
        stamp,
        uid,
        kraken_number(execution["price"], "price"),
        kraken_number(execution["quantity"], "quantity"),
        kraken_number(execution["markPrice"], "markPrice"),
        kraken_number(execution["usdValue"], "usdValue"),
        kraken_flag(execution["limitFilled"], "limitFilled"),
        kraken_number(wrapper["takerReducedQuantity"], "takerReducedQuantity", empty=True),
    ]
    for _side, key in KRAKEN_ORDERS:
        if key in execution:
            cells += kraken_order(execution[key], symbol, key)
        else:
            cells += [""] * len(KRAKEN_ORDER_COLUMNS)
    cells.append(kraken_text(item["uid"], "element uid"))
    cells.append(executed)
    return int(stamp), uid, ",".join(cells)


def kraken_page(
    ctx: Ctx, path: str, params: dict[str, Any], head: dict[str, Any]
) -> dict[str, Any]:
    """One executions page (kraken_get). When every try of a round failed on the network, on a 5xx
    or on an unreadable answer (ApiError code "retries": an outage), the SAME request, its
    continuation token included, is sent again after KRAKEN_BAN_S, KRAKEN_PAGE_ROUNDS rounds in
    all, so an outage of up to about half an hour no longer throws away the walk of a month (a
    PF_XBTUSD month is 3.5-4.8 k pages, 1.3-1.7 h). The token is a cursor (base64 of <ms>/<number>,
    history-measure SUMMARY 3), and the strike path already sends the same token again after
    KRAKEN_BAN_S; a token the venue no longer took would answer an error or another shape, which
    fails the unit as before. head receives the answer's headers. A page that used up all its
    rounds sets ctx.kraken_outage, and until a page is answered again every page gets one round
    only: a long outage fails each later unit after one round instead of KRAKEN_PAGE_ROUNDS, so
    the TRADE_STREAK_STOP units before the streak stop do not hold Kraken's pass (and with it,
    through run_venues, the next pass of every venue) for hours."""
    rounds = 1
    while True:
        try:
            data = kraken_get(ctx, path, params, "executions", exact=True, head=head)
        except ApiError as exc:
            if exc.code != "retries":
                raise
            if rounds >= KRAKEN_PAGE_ROUNDS or ctx.kraken_outage:
                ctx.kraken_outage = True
                raise
            log.warning(
                "kraken: %s; the same page is asked again in %.0f min (round %d of %d)",
                exc,
                KRAKEN_BAN_S / 60,
                rounds + 1,
                KRAKEN_PAGE_ROUNDS,
            )
        else:
            ctx.kraken_outage = False
            return data
        rounds += 1
        CLOCK.sleep(KRAKEN_BAN_S)


def kraken_executions(
    ctx: Ctx, symbol: str, start: int, end: int
) -> Iterator[list[tuple[int, str, str]]]:
    """The executions of [start, end) page by page (1000 each, in the venue's ascending order),
    continued with the continuation token until the answer carries none (or no element). since is
    start - 1 and before is end, and rows outside [start, end) are dropped. Measured 2026-11-28
    (kraken-ts-20261128/FACTS.md): both filter by the element timestamp, since inclusive and before
    exclusive, so no row at or after end comes back. If before were ever not honoured, the walk
    stops at the first page whose every row is KRAKEN_TRADES_REORDER_MS or more past end: the page
    order is not by timestamp in some eras, so a page reaching end alone does not prove that no
    later row falls before it. The token is the body's continuationToken, else the
    Next-Continuation-Token header (measured equal to it); a full page whose Is-Truncated header
    (measured "true" on a truncated page; its value on a last page was not measured) says more
    follow but which carries no token anywhere is a DataError, never the unit's end."""
    token = ""
    seen: set[str] = set()
    path = KRAKEN_TRADES_PATH.format(symbol=symbol)
    while True:
        params: dict[str, Any] = {
            "since": start - 1,
            "before": end,
            "sort": "asc",
            "count": KRAKEN_TRADES_PAGE,
        }
        if token:
            params["continuation_token"] = token
        head: dict[str, Any] = {}
        data = kraken_page(ctx, path, params, head)
        elements = data["elements"]
        page = [kraken_execution(element, symbol) for element in elements]
        yield [row for row in page if start <= row[0] < end]
        nxt = data.get("continuationToken") or head.get("next-continuation-token")
        if not elements or min(row[0] for row in page) >= end + KRAKEN_TRADES_REORDER_MS:
            return
        if not isinstance(nxt, str) or not nxt:
            full = len(elements) >= KRAKEN_TRADES_PAGE
            if full and str(head.get("is-truncated", "")).lower() == "true":
                raise DataError(f"kraken {symbol}: a full page marked truncated carries no token")
            return
        if nxt in seen:
            raise DataError(f"kraken {symbol}: executions paging made no progress")
        seen.add(nxt)
        token = nxt


class TradeOrder:
    """The order rules of a written trade unit: timestamps non-decreasing inside [start, end),
    execution uids unique among the executions of one timestamp (paging overlaps land there).
    TradeWriter puts the venue's rows in this order first (KRAKEN_TRADES_REORDER_MS)."""

    def __init__(self, start: int, end: int) -> None:
        self.start, self.end = start, end
        self.prev = start
        self.run: set[str] = set()
        self.rows = 0
        self.first: int | None = None
        self.last: int | None = None

    def add(self, ts: int, uid: str, name: str) -> None:
        if ts < self.prev or ts >= self.end:
            raise Refused(
                f"{name}: timestamp {ts} out of order or outside [{self.start}, {self.end})"
            )
        if ts != self.prev or not self.rows:
            self.run.clear()
        if uid in self.run:
            raise Refused(f"{name}: execution {uid} twice at {ts}")
        self.run.add(uid)
        self.prev = ts
        self.rows += 1
        self.first = ts if self.first is None else self.first
        self.last = ts


class TradeWriter:
    """A trade unit streamed into <file>.part (gzip, mtime 0) under the order rules. Rows are held
    until the highest timestamp seen is KRAKEN_TRADES_REORDER_MS past them and written in timestamp
    order (rows of one timestamp in the order they came), so a venue row up to that far below an
    earlier one lands in its place; a row below one already written breaks TradeOrder (a refusal).
    At most the rows of that window are held."""

    def __init__(self, path: Path, start: int, end: int) -> None:
        self.path = path
        self.order = TradeOrder(start, end)
        self.held: list[tuple[int, int, str, str]] = []  # heap of (timestamp, arrival, uid, line)
        self.arrivals = 0
        self.high: int | None = None
        self.raw = path.open("wb")
        self.gz = gzip.GzipFile(filename="", mode="wb", fileobj=self.raw, compresslevel=6, mtime=0)
        self.gz.write((KRAKEN_TRADES_HEADER + "\n").encode("ascii"))

    def add(self, rows: Iterable[tuple[int, str, str]]) -> None:
        for ts, uid, line in rows:
            heapq.heappush(self.held, (ts, self.arrivals, uid, line))
            self.arrivals += 1
            self.high = ts if self.high is None else max(self.high, ts)
            while self.held and self.held[0][0] <= self.high - KRAKEN_TRADES_REORDER_MS:
                self.emit(heapq.heappop(self.held))

    def emit(self, item: tuple[int, int, str, str]) -> None:
        ts, _arrival, uid, line = item
        self.order.add(ts, uid, self.path.name)
        self.gz.write((line + "\n").encode("ascii"))

    def flush(self) -> None:
        """Write every held row (the unit's walk has ended)."""
        while self.held:
            self.emit(heapq.heappop(self.held))

    def close(self) -> None:
        self.flush()
        self.gz.close()
        self.raw.flush()
        os.fsync(self.raw.fileno())
        self.raw.close()

    def abort(self) -> None:
        self.held.clear()
        with contextlib.suppress(OSError, ValueError, EOFError):
            self.gz.close()
        self.raw.close()


def read_trade_lines(path: Path, start: int, end: int) -> Iterator[tuple[int, str, str]]:
    """Every row of a written trade unit, checked: the gzip stream, the header (the current one or
    KRAKEN_TRADES_HEADER_V1), the column count, both timestamps, the order rules (non-decreasing
    timestamps inside [start, end), uids unique per timestamp). Lines come in the current format:
    a V1 line gets its execution timestamp from its timestamp_ms (equal on every V1 row)."""
    order = TradeOrder(start, end)
    try:
        with gzip.open(path, "rb") as handle:
            header = handle.readline()
            if header == (KRAKEN_TRADES_HEADER + "\n").encode("ascii"):
                ncol, v1 = KRAKEN_TRADES_NCOL, False
            elif header == (KRAKEN_TRADES_HEADER_V1 + "\n").encode("ascii"):
                ncol, v1 = KRAKEN_TRADES_NCOL_V1, True
            else:
                raise DataError(f"{path.name}: header is not the trades header")
            for raw in handle:
                if not raw.endswith(b"\n"):
                    raise DataError(f"{path.name}: torn last line")
                line = raw[:-1].decode("ascii")
                cells = line.split(",", 2)
                executed = cells[0] if v1 else line.rpartition(",")[2]
                if line.count(",") + 1 != ncol or not cells[0].isdigit() or not executed.isdigit():
                    raise DataError(f"{path.name}: bad line {line[:80]!r}")
                ts = int(cells[0])
                try:
                    order.add(ts, cells[1], path.name)
                except Refused as exc:  # a written file: damage, not a format of the venue
                    raise DataError(str(exc)) from None
                yield ts, cells[1], (f"{line},{executed}" if v1 else line)
    except (OSError, EOFError, UnicodeDecodeError, zlib.error) as exc:
        raise DataError(f"{path.name}: {type(exc).__name__}: {exc}") from None


def trade_unit_stats(path: Path, start: int, end: int) -> tuple[int, int | None, int | None]:
    """(rows, first, last) of a written trade unit read back through every check."""
    rows, first, last = 0, None, None
    for ts, _uid, _line in read_trade_lines(path, start, end):
        rows += 1
        first = ts if first is None else first
        last = ts
    return rows, first, last


def record_trade_unit(ledger: Ledger, row: dict[str, Any], path: Path, note: str = "") -> None:
    rows, first, last = trade_unit_stats(path, row["start"], row["end"])
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    rec = {
        "key": row["key"],
        "start": row["start"],
        "end": row["end"],
        "rows": rows,
        "bytes": file_size(path),
        "first": first,
        "last": last,
        "sha256": digest,
        "at": utc_now(),
    }
    if note:
        rec["note"] = note
    ledger.add(rec)


def held_days(ledger: Ledger, row: dict[str, Any]) -> dict[int, Path]:
    """The recorded daily trade files of a month unit that still pass every check, by day (a
    damaged one is fetched again from the executions history instead)."""
    held: dict[int, Path] = {}
    for d, s, e in day_windows(row["start"], row["end"]):
        key = unit_key(KRAKEN_TRADES, row["symbol"], d, monthly=False)
        rec, path = ledger.get(key), safe_path(key, quiet=True)
        if (
            path is not None
            and rec
            and rec.get("start") == s
            and rec.get("end") == e
            and file_size(path) == rec.get("bytes")
        ):
            with contextlib.suppress(DataError):
                trade_unit_stats(path, s, e)
                held[d] = path
    return held


def write_trade_unit(ctx: Ctx, ledger: Ledger, row: dict[str, Any], dest: Path) -> int:
    """Write one trade unit (streamed: a month of PF_XBTUSD holds millions of executions): a month
    from its verified daily files where they exist and the executions history for the other days
    (in one walk when no daily file exists), read back through every check, renamed into place and
    recorded. Returns the number of daily files used."""
    part = dest.with_name(dest.name + ".part")
    make_dirs(dest.parent)
    writer = TradeWriter(part, row["start"], row["end"])
    try:
        used = fill_trade_unit(ctx, ledger, row, writer)
        land_trade_part(writer, part, dest, row)
    except BaseException:
        writer.abort()
        discard(part)
        raise
    record_trade_unit(ledger, row, dest)
    return used


def fill_trade_unit(ctx: Ctx, ledger: Ledger, row: dict[str, Any], writer: TradeWriter) -> int:
    """Stream a unit's rows into writer; returns the number of daily files sealed into it."""
    held = held_days(ledger, row) if row.get("kind") == "m" else {}
    if not held:
        for page in kraken_executions(ctx, row["symbol"], row["start"], row["end"]):
            writer.add(page)
        return 0
    for d, s, e in day_windows(row["start"], row["end"]):
        if d in held:
            writer.add(read_trade_lines(held[d], s, e))
            continue
        for page in kraken_executions(ctx, row["symbol"], s, e):
            writer.add(page)
    return len(held)


def land_trade_part(writer: TradeWriter, part: Path, dest: Path, row: dict[str, Any]) -> None:
    """Close the part, read it back through every check, read the floor year again (a month unit
    walks for hours: a roll-off meanwhile is not landed), then rename it into place (guarded)."""
    writer.close()
    if trade_unit_stats(part, row["start"], row["end"])[0] != writer.order.rows:
        raise DataError(f"{dest.name}: read back another row count")
    floor_guard(kraken_trade_year(row))
    require_guard()
    held = file_size(dest)
    part.replace(dest)
    fsync_dir(dest.parent)
    count_landed(dest, file_size(dest), held)


def kraken_trade_unit(  # noqa: C901, PLR0911, PLR0912 -- One unit: per-outcome returns before effects.
    ctx: Ctx, files: TradeFiles, row: dict[str, Any]
) -> str:
    """One Kraken trade unit: "skip", "adopted" (on disk, unrecorded, passes every check), "ok",
    "sealed" (a month built from its daily files), "refused" (an answer or row shape not measured,
    recorded), "failing" (failed before, retry not due), "rolled" (its year was rolled off),
    "blocked", "budget", "disk_reserve", "invalid" or "failed" (noted: run_trades registers it)."""
    key, start, end = row.get("key"), row.get("start"), row.get("end")
    dest = safe_path(key)
    if dest is None or not isinstance(start, int) or not isinstance(end, int) or start >= end:
        return "invalid"
    key = cast("str", key)
    rec = files.ledger.get(key)
    if (
        rec
        and rec.get("start") == start
        and rec.get("end") == end
        and file_size(dest) == rec.get("bytes")
    ):
        return "skip"
    if ctx.kraken.pacer.blocked:
        return "blocked"
    if rec is None and file_size(dest) >= 0:  # landed but never recorded (a crash between the two)
        try:
            record_trade_unit(files.ledger, row, dest, "adopted")
        except (DataError, OSError) as exc:
            log.info("%s: not adopted (%s); fetching it again", key, exc)
        else:
            if row.get("kind") == "m":
                drop_dailies(KRAKEN_TRADES, row)
            return "adopted"
    if not refusal_due(files.refused.get(key), now_ms()):
        return "refused"
    if wait := files.ready(row):
        return wait
    if over_budget(ctx, "kraken"):
        return "budget"
    if not RESERVE.ok():
        return "disk_reserve"
    require_guard()
    try:
        used = write_trade_unit(ctx, files.ledger, row, dest)
    except Blocked:
        return "blocked"
    except RolledOffError:
        return "rolled"
    except Refused as exc:
        files.note_refusal(key, str(exc))
        log.warning("kraken: %s refused (asked again later): %s", key, exc)
        return "refused"
    except (ApiError, DataError, OSError) as exc:
        log.warning("%s: %s: %s", key, type(exc).__name__, exc)
        files.note_failure(key, f"{type(exc).__name__}: {exc}")
        return "failed"
    if row.get("kind") == "m":
        gone = drop_dailies(KRAKEN_TRADES, row)
        if used:
            log.info("%s: sealed from %d daily files (%d deleted)", key, used, gone)
            return "sealed"
    return "ok"


def kraken_class(symbol: str, category: str) -> tuple[bool | None, str]:
    """(crypto, rule) of a PF_ perpetual for its trade and funding history (decision 1 of
    DATA-TOOLS-DESIGN-ANSWERS-20261127, the non-trade history included): False for tokenized gold
    (TOKENIZED_GOLD, whatever its category) or a KRAKEN_TRADFI category, True for a measured
    crypto category (KRAKEN_CRYPTO_SEEN), None for any other category or none (not planned until
    it is added to one of them: KRAKEN_UNKNOWN_NOTE)."""
    if symbol.removeprefix("PF_").removesuffix("USD") in TOKENIZED_GOLD:
        return False, TOKENIZED_GOLD_RULE
    rule = f"kraken-category:{category or 'empty'}"
    if category in KRAKEN_TRADFI:
        return False, rule
    return (True if category in KRAKEN_CRYPTO_SEEN else None), rule


def kraken_funding_excluded(universe: dict[str, Any]) -> dict[str, str]:
    """The PF_ perpetuals that get no funding file (kraken_class not crypto), with their rule:
    written in the funding_1h summary."""
    excluded: dict[str, str] = {}
    for symbol in sorted(universe):
        entry = universe[symbol]
        if isinstance(entry, dict) and KRAKEN_SYMBOL_RE.fullmatch(symbol):
            crypto, rule = kraken_class(symbol, str(entry.get("category") or ""))
            if crypto is not True:
                excluded[symbol] = rule
    return excluded


def kraken_trade_plan(
    universe: dict[str, Any], now: int, scope: Scope
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The trade units (design 2.5 narrowed by decision 1): every PF_ perpetual whose category is a
    measured crypto one (KRAKEN_CRYPTO_SEEN; a TradFi one, KRAKEN_TRADFI, is excluded, and any other
    or none is not planned: KRAKEN_UNKNOWN_NOTE) and whose base is not tokenized gold
    (TOKENIZED_GOLD), live or delisted (a delisted one once its cut is known), a file per complete
    month and per day of the current month from its listing day, in scope, newest first; a unit
    only once it ended KRAKEN_TRADES_SETTLE ago (the plan's day is now - that margin, so a month is
    sealed a margin after it ends too)."""
    today = day_start(now - KRAKEN_TRADES_SETTLE)
    rows: list[dict[str, Any]] = []
    rules: Counter[str] = Counter()
    excluded: dict[str, str] = {}
    unknown: dict[str, str] = {}
    for symbol in sorted(universe):
        entry = universe[symbol]
        opening = entry.get("opening") if isinstance(entry, dict) else None
        if not isinstance(opening, int) or not KRAKEN_SYMBOL_RE.fullmatch(symbol):
            continue
        crypto, rule = kraken_class(symbol, str(entry.get("category") or ""))
        if crypto is False:
            excluded[symbol] = rule
            continue
        if crypto is None:
            unknown[symbol] = rule  # not planned until the category is known (warned, recorded)
            continue
        end = today
        if entry.get("status") != "live":
            cut = entry.get("cut")
            if not isinstance(cut, int) or cut < 0:
                continue
            end = min(today, cut)
        rules[rule] += 1
        rows += [
            unit
            for unit in plan_units(KRAKEN_TRADES, symbol, day_start(opening), end, today)
            if scope.day_ok(unit["start"])
        ]
    newest_first(rows, kraken_trade_label)
    if unknown:
        log.warning(
            "kraken trades: %d symbols of a category never measured are not planned (neither "
            "KRAKEN_TRADFI nor KRAKEN_CRYPTO_SEEN; add the category to one of them): %s",
            len(unknown),
            dict(list(unknown.items())[:10]),
        )
    info = {
        "scope": scope.describe(),
        "symbols": sum(rules.values()),
        "class_rules": dict(rules),
        "excluded": excluded,
        "tokenized_gold_rule": TOKENIZED_GOLD_NOTE,
        "unknown_category_rule": KRAKEN_UNKNOWN_NOTE,
        "unknown_category": unknown,
        "files": len(rows),
    }
    return rows, info


def kraken_trade_label(row: dict[str, Any]) -> str:
    return ymd(cast("int", row["start"]))


def kraken_trade_manifest(universe: dict[str, Any]) -> list[dict[str, Any]] | None:
    try:
        scope = trade_scope("kraken")
    except ScopeError as exc:
        log.error("kraken trades: %s; the trade plan is not rebuilt", exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        return None
    rows, info = kraken_trade_plan(universe, now_ms(), scope)
    write_trade_manifest("kraken", rows, info)
    return rows


def run_kraken_trades(ctx: Ctx, rows: list[dict[str, Any]]) -> dict[str, int]:
    """The Kraken trade stage, last in the Kraken pass, in the CURRENT scope, newest first."""
    try:
        scope = trade_scope("kraken")
    except ScopeError as exc:
        log.error("kraken trades: %s; no trade file this pass", exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        return {"scope_refused": 1}
    todo = [r for r in rows if isinstance(r.get("start"), int) and scope.day_ok(r["start"])]
    newest_first(todo, kraken_trade_label)
    return run_trades(ctx, TradeFiles.open("kraken", seals=True), todo, kraken_trade_unit)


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
    after every live file, and only once its cut is known). funding_1h only for a crypto PF_
    (kraken_class: decision 1 covers the non-trade history too, so a TradFi category, tokenized
    gold or a category never measured gets no new funding file; the files already held stay).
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
        funding = kraken_class(symbol, str(entry.get("category") or ""))[0] is True
        starts = {
            "funding_1h": max(first, KRAKEN_FUNDING_FROM) if funding else None,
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
    todo = [r for r in rows if not ledger.has(r["key"])]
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
    """Kraken's pass: the small datasets (live symbols, then delisted ones), trade units last."""
    names = [*(ds.name for ds in KRAKEN_DATASETS), TRADES]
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
            funding_excluded = {
                "excluded": kraken_funding_excluded(universe),
                "tokenized_gold_rule": TOKENIZED_GOLD_NOTE,
                "unknown_category_rule": KRAKEN_UNKNOWN_NOTE,
            }
            for ds in KRAKEN_DATASETS:
                write_manifest(
                    "kraken",
                    ds.name,
                    plans[ds.name],
                    {
                        "estimate": kraken_estimate(ds, plans[ds.name], Ledger("kraken", ds.name)),
                        **(funding_excluded if ds.name == "funding_1h" else {}),
                    },
                )
            trades = kraken_trade_manifest(universe)
            plans[TRADES] = trades if trades is not None else read_manifest("kraken", TRADES) or []
    if mode == "list":
        return {name: load_json(mfile("kraken", name, ".summary.json")) for name in names}
    counts: dict[str, dict[str, int]] = {ds.name: {} for ds in KRAKEN_DATASETS}
    for stage in KRAKEN_STAGES:
        for ds in KRAKEN_DATASETS:
            rows = [r for r in plans[ds.name] if r.get("stage", "live") == stage]
            for result, n in run_rest(ctx, ds, rows, KRAKEN_WORKERS).items():
                counts[ds.name][result] = counts[ds.name].get(result, 0) + n
    counts[TRADES] = run_kraken_trades(ctx, plans[TRADES])
    return counts


# ---------------------------------------------------------------- runs, sync and loop


VENUE_RUNS = {"bybit": bybit_run, "okx": okx_run, "kraken": kraken_run}


def run_venue(ctx: Ctx, venue: str, mode: str) -> bool:
    """One venue's list, fetch or sync; True when a fetch or sync pass ended without a failure a
    pass sooner could change (files WAITING in their registers or behind a stage pause are logged,
    not counted; manifests/<venue>.complete is written once a pass ends with none of either).
    Errors are logged, never raised: the other venues go on. A sync takes no new file after
    SYNC_BUDGET_S; a list or fetch has no budget. A pass that ran to its end (not blocked, no
    error, the guard held) marks the venue finished in ctx.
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
    with ctx.lock:
        ctx.finished.add(venue)
    if mode == "list":
        for name, summary in counts.items():
            line = (
                f"{venue} {name}: "
                f"{json.dumps(summary, sort_keys=True) if summary else 'no summary'}"
            )
            log.info(line)
            print(line)  # noqa: T201 -- Standalone CLI/self-check output.
        return True
    bad = {
        name: {k: v for k, v in c.items() if k not in GOOD and k not in WAITING}
        for name, c in counts.items()
    }
    bad = {name: c for name, c in bad.items() if c}
    waiting = {name: {k: v for k, v in c.items() if k in WAITING} for name, c in counts.items()}
    waiting = {name: c for name, c in waiting.items() if c}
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
    if waiting:
        log.info(
            "%s %s: files waiting in their registers or behind a stage pause: %s",
            venue,
            mode,
            waiting,
        )
        return True
    if not complete_mark(venue).exists():
        write_atomic(
            complete_mark(venue), f"{utc_now()} {json.dumps(counts, sort_keys=True)}\n".encode()
        )
        log.info("%s: complete (%s)", venue, complete_mark(venue).name)
    return True


def run_venues(venues: list[str], mode: str) -> dict[str, bool]:
    """The venues side by side (one thread each, one shared byte cap); then the growth counters
    are flushed (Growth.flush, under the guard: every pass covers its day). After a sync pass in
    which every venue ran to its end and no file a venue already held was refused or failed, the
    pass proof <run_dir>/venues.pass.json is written (history_move.py prune-nvme reads it)."""
    ctx = Ctx()
    counters = growth()  # made before the venue threads start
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
    counters.flush()
    if mode == "sync":
        unfinished = [v for v in venues if v not in ctx.finished]
        held = sum(ctx.held_refused.values())
        if unfinished or held:
            log.warning(
                "venues pass not clean (unfinished %s, %d held files refused or failed); "
                "%s not written",
                unfinished,
                held,
                PROOF_FILE,
            )
        else:
            write_pass()
    return results


def write_pass() -> None:
    """<run_dir>/venues.pass.json {tool, root, finished_ms, held_refused}, temp + fsync + rename."""
    root = CFG["root"] if CFG is not None else str(ROOT)
    body = {"tool": "venues", "root": root, "finished_ms": now_ms(), "held_refused": 0}
    write_atomic(RUN_DIR / PROOF_FILE, canonical(body))
    log.info("venues pass clean: %s written", PROOF_FILE)


def sync() -> dict[str, bool]:
    """Every enabled venue: a fresh listing (Bybit and Kraken universes, the last OKX days), then
    only the files not yet held (new days, a month to seal, anything an earlier run missed)."""
    log.info("sync starts")
    return run_venues(enabled_venues(), "sync")


def reload_config(path: Path) -> str:
    """Read the config again at the start of a pass (no restart needed for a changed scope or
    venue switch): "" when it was applied; else why the loop waits (a malformed file, or one that
    names another root or run dir, which needs a restart)."""
    global CFG  # noqa: PLW0603 -- The standalone tool's one loaded config, read again every pass.
    try:
        cfg = load_config(path)
    except ConfigError as exc:
        return f"config: {exc}"
    if cfg["root"] != str(ROOT) or cfg["run_dir"] != str(RUN_DIR):
        return f"config: {path} names another root or run_dir; restart the loop to use it"
    CFG = cfg
    return ""


def loop(config: Path, work_lock: TextIO) -> None:
    """Pass after pass: config and guard first (waiting SYNC_RETRY_S while either fails, one log
    line per verdict change, never exiting for a missing disk), then a sync under the work lock."""
    said: str | None = None
    while True:
        verdict = reload_config(config) or guard_verdict()
        if verdict != said:
            if verdict:
                log.warning(
                    "WAITING_HISTORY_DISK: %s; checked again every %.0f s", verdict, SYNC_RETRY_S
                )
            else:
                log.info("history root %s ready (guard ok)", ROOT)
            said = verdict
        if verdict:
            CLOCK.sleep(SYNC_RETRY_S)
            continue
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


def parser() -> argparse.ArgumentParser:
    """`venues.py COMMAND [--config C] [--run-dir R]` (the options also before the command)."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--config", default=argparse.SUPPRESS, help=f"history config (default {CONFIG})"
    )
    common.add_argument(
        "--run-dir",
        default=argparse.SUPPRESS,
        help="run dir for locks (default: the config's run_dir; another value is refused)",
    )
    top = argparse.ArgumentParser(
        prog="venues.py",
        description="Bybit, OKX and Kraken public history on the USB history disk.",
        parents=[common],
    )
    commands = top.add_subparsers(dest="command", required=True)
    commands.add_parser("check", parents=[common], help="read-only: config and guard verdict")
    listing = commands.add_parser("list", parents=[common], help="refresh a venue's manifests")
    listing.add_argument("venue", choices=VENUES)
    fetching = commands.add_parser("fetch", parents=[common], help="download what manifests list")
    fetching.add_argument("venues", nargs="+", choices=VENUES)
    commands.add_parser("sync", parents=[common], help="every enabled venue: refresh, then fetch")
    commands.add_parser("loop", parents=[common], help="sync now, then throughout the day")
    return top


def say(text: str) -> None:
    print(text)  # noqa: T201 -- Standalone CLI/self-check output.
    sys.stdout.flush()


def check(config: Path, run_dir: str | None) -> int:
    """Read-only: parses the config and runs the guard (it writes and creates nothing); exit 0
    when the code and the config are sound, even with the disk absent; 2 for a refused config."""
    try:
        cfg = load_config(config)
    except ConfigError as exc:
        say(f"CONFIG REFUSED: {exc}")
        return 2
    if run_dir is not None and run_dir != cfg["run_dir"]:
        say(f"CONFIG REFUSED: --run-dir {run_dir} is not the config's run_dir {cfg['run_dir']}")
        return 2
    verdict = history_guard(cfg, need_receipt=True)
    report = {
        "config": str(config),
        "root": cfg["root"],
        "run_dir": cfg["run_dir"],
        "guard": verdict or "ok",
        "venues": [v for v in VENUES if cfg["venues"][v]["enabled"] is True],
        "trades_from": {v: cfg["trades"][v]["from"] for v in VENUES},
    }
    say(json.dumps(report, sort_keys=True))
    return 0


def take(lock: TextIO, what: str) -> bool:
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    write_pid(lock)
    log.debug("%s taken", what)
    return True


def run_command(args: argparse.Namespace) -> int:
    """list, fetch or sync: refused (exit 1) while the guard fails; one at a time (.venues.lock)."""
    verdict = guard_verdict()
    if verdict:
        log.error("WAITING_HISTORY_DISK: %s; %s not started", verdict, args.command)
        say(f"WAITING_HISTORY_DISK: {verdict}; {args.command} not started")
        return 1
    with (RUN_DIR / ".venues.lock").open("a", encoding="utf-8") as lock:
        if not take(lock, ".venues.lock"):
            log.error(
                "another venues process runs (it holds .venues.lock); %s not started", args.command
            )
            say(
                f"another venues process runs (it holds {RUN_DIR / '.venues.lock'}); "
                f"{args.command} not started"
            )
            return 0
        if args.command == "sync":
            results = sync()
        elif args.command == "list":
            results = run_venues([args.venue], "list")
        else:
            results = run_venues(list(dict.fromkeys(args.venues)), "fetch")
    say(
        " ".join(
            f"{v}: {'complete' if ok else 'NOT complete (see the log)'}"
            for v, ok in results.items()
        )
    )
    return 0 if all(results.values()) else 1


def main(argv: list[str] | None = None) -> int:
    global CFG, ROOT, RUN_DIR
    args = parser().parse_args(sys.argv[1:] if argv is None else argv)
    config = Path(getattr(args, "config", CONFIG))
    run_dir = getattr(args, "run_dir", None)
    if args.command == "check":
        return check(config, run_dir)
    try:
        cfg = load_config(config)
    except ConfigError as exc:
        say(f"REFUSED: config {exc}")
        return 2
    if run_dir is not None and run_dir != cfg["run_dir"]:
        say(f"REFUSED: --run-dir {run_dir} is not the config's run_dir {cfg['run_dir']}")
        return 2
    CFG, ROOT, RUN_DIR = cfg, Path(cfg["root"]), Path(cfg["run_dir"])
    RUN_DIR.mkdir(mode=RUN_DIR_MODE, parents=True, exist_ok=True)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    try:
        if args.command != "loop":
            return run_command(args)
        with (RUN_DIR / ".venues-loop.lock").open("a", encoding="utf-8") as single:
            if not take(single, ".venues-loop.lock"):
                # Exit 1 like mirror, public_market_history and reconcile: the supervisor resets
                # its backoff on 0 and would respawn this every second (PR2 review, contracts 5).
                log.error("another venues loop runs; exiting")
                say("another venues loop runs (it holds .venues-loop.lock)")
                return 1
            log.info(
                "loop started: root %s, run dir %s; byte cap %.0f B/s (0=unlimited); "
                "complete poll %.0f s, incomplete retry %.0f s",
                ROOT,
                RUN_DIR,
                rate_bytes(),
                SYNC_POLL_S,
                SYNC_RETRY_S,
            )
            with (RUN_DIR / ".venues.lock").open("a", encoding="utf-8") as work:
                loop(config, work)
        return 0
    finally:
        log.removeHandler(handler)
        handler.close()


if __name__ == "__main__":
    sys.exit(main())
