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
perpetuals only (DATA-TOOLS-DESIGN-ANSWERS-20261127 (1), CRYPTO_RULE below: TradFi perpetuals are
not downloaded); no dated contracts (decision (4): their klines and mark-price folders are no
longer listed or fetched, the files already held are kept); no trade files (Binance trade history
has one tool, public_market_history.py). dest_of accepts a key only for the five datasets klines
and markPriceKlines (both under 1m/), fundingRate, metrics and bookDepth, of a symbol without "_";
every other key (an aggTrades or cm row of an older manifest or retry list, a dated contract)
counts "invalid" and is never fetched. Files of removed rows that are already held are never
deleted by mirror. Every listing reads fapi exchangeInfo once (keyless) and lists only the folders
CRYPTO_RULE admits; the stage 1 and stage 2 summaries record the rule, the exchangeInfo sha256,
every excluded folder with its reason and the folders admitted by name alone.

    python -I mirror.py list  <stage>    write the manifest (every key, size, last-modified) and
                                         totals
    python -I mirror.py fetch <stage>    download what the manifest lists; resumable; verified
    python -I mirror.py sync             new monthly files of stage 1, plus the DAILY files of the
                                         current and previous month (a month's monthly file appears
                                         only after the month ends; daily files appear the next
                                         day); then stage 2 forward once manifests/stage2.complete
                                         exists
    python -I mirror.py loop             run sync every day at 15:30 UTC (waits while a fetch runs)

Stage 2 (Phase 12-13 plan, section 4.7 row 2, with the user's Q4), USD-M only: daily metrics of
every crypto perpetual folder from the first month of the window (the 12 complete calendar months
before the list date) on, and daily bookDepth of 30 symbols (10 per liquidity tercile) from
2023-01-01. `list 2` selects the bookDepth symbols ONCE from the public fapi (exchangeInfo and
ticker/24hr, keyless, 2 requests) and writes the selection with the volumes it came from into the
summary; `fetch 2` needs that manifest (it never selects by itself). A new `list 2` removes
stage2.complete, so the sync leaves a new selection alone until a `fetch 2` completes it. The sync
extends the same symbols forward (new days, up to yesterday), lists every part again and never
selects again; the 'top' list and the crash days of an older summary are no longer used.

Old months rarely change: the history is downloaded once, and a file Binance re-publishes (a newer
LastModified in a later listing) is fetched and verified again. Afterwards only new days and months
arrive (about 0.15 GB a day).

Safety (LA-1 of .cache/p17-design/PLAN.md): the manifest is written atomically and its summary
keeps the row count and the sha256 (a fetch refuses a manifest that does not match);
manifests/stage<N>.complete is written only when every row of a whole pass ended "ok" or "skip",
failed rows go to stage<N>.retry; an .ok mark holds the sha256 and the LastModified; a file without
a .CHECKSUM is kept in quarantine, never marked ok; only keys of the expected shape that stay under
ROOT are fetched; once a month's monthly zip verifies, that month's daily zips of the same dataset
and symbol are deleted. The loop re-lists only a completed stage; an unfinished stage resumes from
its existing manifest (start-recorder.sh starts that fetch at once after a container start).

Layout: /data/archive/<key> (the bucket's own paths), manifests under /data/archive/manifests/,
log in /data/archive/mirror.log, one instance (flock). Rate capped (default 100 Mbit/s, a third of
the line). Stdlib only; public data, no key.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import logging
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

ROOT = Path(os.environ.get("ARCHIVE_ROOT", "/data/archive"))
LIST_URL = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
GET_URL = "https://data.binance.vision/"
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
USER_AGENT = "trader-vps-archive-mirror/1"
RATE_BYTES_S = float(os.environ.get("MIRROR_MBIT", "100")) * 1_000_000 / 8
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
DAILY_NAME_RE = re.compile(r"(.+-\d{4}-\d{2})-\d{2}\.zip")
SHA_RE = re.compile(r"[0-9a-f]{64}")
HEADER = "key\tsize\tlast_modified"
HTTP_NOT_FOUND = 404

log = logging.getLogger("mirror")


class ManifestError(Exception):
    """A manifest that cannot be read or does not match its summary: fetch refuses it."""


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def wall_s() -> float:
    return time.time()  # noqa: TID251 -- Standalone router tool: the daily sync schedule.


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


def write_atomic(path: Path, data: bytes) -> None:
    """A crash leaves the old or the new file, never a torn one: .tmp, fsync, rename, folder
    fsync."""
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    fsync_dir(path.parent)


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


def http_get(url: str, timeout: float = 60.0) -> bytes:
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 -- fixed https hosts
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https hosts
                return cast("bytes", r.read())
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                raise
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
    out.parent.mkdir(parents=True, exist_ok=True)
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
    tmp = mark.with_name(mark.name + ".tmp")
    tmp.write_text(f"{sha} {last_modified}\n", encoding="ascii")
    tmp.replace(mark)


def drop_daily(monthly_key: str) -> int:
    """After a monthly zip of klines or markPriceKlines verified: delete that month's daily zips of
    the same dataset and symbol, with their marks (the monthly file holds the same rows). Only
    mirror's own daily datasets (DROP_DATASETS), never aggTrades, and never a file of
    public_market_history.py (a name holding ".public-history."). Returns the number of zips
    deleted."""
    parts = monthly_key.split("/")
    if parts[4] not in DROP_DATASETS:
        return 0
    parts[3] = "daily"
    folder = ROOT.joinpath(*parts[:-1])
    stem = parts[-1].removesuffix(".zip")
    gone = 0
    for path in sorted(folder.glob(f"{stem}-[0-3][0-9].zip*")):
        if PUBLIC_HISTORY in path.name:
            continue
        path.unlink(missing_ok=True)
        gone += path.name.endswith(".zip")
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
    """A shared token bucket for the download rate cap."""

    def __init__(self, rate: float) -> None:
        self.rate, self.tokens, self.t, self.lock = rate, rate, mono_s(), threading.Lock()

    def take(self, n: int) -> None:
        while True:
            with self.lock:
                now = mono_s()
                self.tokens = min(self.rate, self.tokens + (now - self.t) * self.rate)
                self.t = now
                if self.tokens >= n:
                    self.tokens -= n
                    return
                wait = (n - self.tokens) / self.rate
            pause(wait)


def fetch_one(key: str, size: int, last_modified: str, bucket: Bucket) -> str:
    try:
        return _fetch_one(key, size, last_modified, bucket)
    except Exception as exc:  # noqa: BLE001 - one bad file must not stop the stage
        log.warning("fetch %s: %s: %s", key, type(exc).__name__, exc)
        return "failed"


def _fetch_one(key: str, size: int, last_modified: str, bucket: Bucket) -> str:  # noqa: C901, PLR0915 -- The router's one-file download, kept whole.
    """One file: "skip" (verified before, listed with the same or an older LastModified), "ok"
    (fetched and verified against its .CHECKSUM), "quarantine" (Binance has no .CHECKSUM for it) or
    "failed"."""
    dest = ROOT / key
    ok_mark = mark_of(dest)
    held = read_mark(ok_mark)
    if held and dest.exists() and dest.stat().st_size == size:
        if held[1] >= last_modified:
            return "skip"
        log.info("re-fetch %s: listed %s, held %s (re-published)", key, last_modified, held[1])
    quarantine = dest.with_name(dest.name + ".quarantine")
    reason = dest.with_name(dest.name + ".quarantine.reason")
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        words = http_get(url_of(key) + ".CHECKSUM").decode("ascii", "replace").split()
        expected = words[0].lower() if words else ""
        if not SHA_RE.fullmatch(expected):
            raise ValueError(f"unreadable .CHECKSUM {words[:1]}")
    except urllib.error.HTTPError as exc:
        if exc.code != HTTP_NOT_FOUND:
            raise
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
        try:
            req = urllib.request.Request(url_of(key), headers={"User-Agent": USER_AGENT})  # noqa: S310 -- fixed https host
            with urllib.request.urlopen(req, timeout=120) as r, tmp.open("wb") as f:  # noqa: S310
                while chunk := r.read(256 * 1024):
                    bucket.take(len(chunk))
                    f.write(chunk)
                    h.update(chunk)
                f.flush()
                os.fsync(f.fileno())
        except OSError as exc:
            log.warning("get %s: %s", key, exc)
            pause(2**attempt)
            continue
        if tmp.stat().st_size != size or (expected and h.hexdigest() != expected):
            log.warning("verify failed %s (size %d/%d)", key, tmp.stat().st_size, size)
            continue
        if not expected:
            tmp.replace(quarantine)
            reason.write_text(
                f"{utc_now()} no .CHECKSUM (HTTP 404) size={size} last_modified={last_modified}"
                f" sha256={h.hexdigest()}\n",
                encoding="utf-8",
            )
            dest.unlink(missing_ok=True)
            ok_mark.unlink(missing_ok=True)
            log.error(
                "QUARANTINE %s: Binance has no .CHECKSUM for it; kept as %s", key, quarantine.name
            )
            return "quarantine"
        tmp.replace(dest)
        write_mark(ok_mark, h.hexdigest(), last_modified)
        quarantine.unlink(missing_ok=True)
        reason.unlink(missing_ok=True)
        if key.split("/")[3] == "monthly":
            drop_daily(key)
        return "ok"
    return "failed"


def fetch(stage: str, rows: list[tuple[str, int, str]] | None = None) -> dict[str, int]:  # noqa: C901, PLR0912 -- The router's stage fetch, kept whole (commit 2 changes no behaviour).
    """Fetch rows (key, size, last_modified); by default the stage's manifest, refused when it does
    not match its summary. Failed and quarantined rows go to manifests/stage<N>.retry; a
    whole-manifest pass in which every row ended "ok" or "skip" writes
    manifests/stage<N>.complete."""
    whole = rows is None
    if rows is None:
        if not stage_file(stage, ".tsv").exists():
            # its manifest carries the symbol selection the user approves: never implied
            if stage == "2":
                raise ManifestError("stage 2 has no manifest: run `mirror.py list 2` first")
            build_manifest(stage)
        rows = read_manifest(stage)
    else:  # rows of a fresh listing (the daily files): the failures of the last run are added
        known = {k for k, _, _ in rows}
        rows = rows + [r for r in read_retry(stage) if r[0] not in known]
    counts: dict[str, int] = {}
    todo: list[tuple[str, int, str]] = []
    for row in rows:
        if dest_of(row[0]) is None:
            counts["invalid"] = counts.get("invalid", 0) + 1
        elif row[0].split("/")[3] == "daily" and covered_by_monthly(row[0]):
            counts["covered"] = counts.get("covered", 0) + 1
        else:
            todo.append(row)
    bucket = Bucket(RATE_BYTES_S)
    left: list[tuple[str, int, str]] = []
    done_bytes = 0
    began = mono_s()
    with ThreadPoolExecutor(WORKERS) as pool:
        results = pool.map(lambda r: fetch_one(r[0], r[1], r[2], bucket), todo)
        for i, (row, result) in enumerate(zip(todo, results, strict=True), 1):
            counts[result] = counts.get(result, 0) + 1
            done_bytes += row[1]
            if result == "failed":
                log.error("FAILED %s", row[0])
            if result not in ("ok", "skip"):
                left.append(row)
            if i % 500 == 0 or i == len(todo):
                rate = done_bytes / max(mono_s() - began, 1) * 8 / 1e6
                log.info(
                    "stage %s: %d/%d files, %.2f GB, %s, about %.0f Mbit/s",
                    stage,
                    i,
                    len(todo),
                    done_bytes / 1e9,
                    counts,
                    rate,
                )
    retry = stage_file(stage, ".retry")
    retry.parent.mkdir(parents=True, exist_ok=True)
    if left:
        write_atomic(retry, rows_text(left))
    else:
        retry.unlink(missing_ok=True)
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
    "with a ticker/24hr quoteVolume above 0; book_depth: the universe sorted by rising quoteVolume "
    "and cut in three (low [:n//3], mid [n//3:2n//3], high [2n//3:]), 10 per tercile at index "
    "(2i+1)*len//20, i = 0..9"
)
# DATA-TOOLS-DESIGN-ANSWERS-20261127 (1) with the shared history contract: crypto USDT/USDC
# perpetuals only. Written into the stage summaries with every folder it leaves out.
CRYPTO_RULE = (
    "a USD-M symbol folder is listed when it names a crypto USDT- or USDC-margined perpetual: in "
    "fapi exchangeInfo, contractType PERPETUAL (TRADIFI_PERPETUAL and every other type are out) "
    "and quoteAsset USDT or USDC; a folder absent from exchangeInfo (delisted, so no catalogue "
    "class) by its name, the best recorded evidence: it ends in USDT or USDC; a name holding '_' "
    "is a dated contract and is out (decision 4)"
)
CATALOGUE_MIN = 3 * PER_TERCILE  # fewer USDT/USDC perpetuals in exchangeInfo: refused, not used
SUMMARY_HEAD = ("stage", "rows", "files", "bytes", "gb", "sha256", "source")
OBSOLETE_SUMMARY = ("crash_days",)  # an older summary's field that no longer describes the rows
DATE_RE = re.compile(r"-(\d{4}-\d{2}(?:-\d{2})?)\.zip$")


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
    """One keyless GET of the public USD-M API. A network error is tried 3 times; an HTTP error
    answer (above all 418 or 429) stops at once and is never repeated."""
    url = FAPI_URL + path
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 -- fixed https host
            with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https host
                return cast("bytes", r.read())
        except urllib.error.HTTPError:
            raise
        except OSError:
            pause(2**attempt)
    raise OSError(f"failed after retries: {url}")


class Catalogue:
    """One fapi exchangeInfo answer: the contract type and quote asset of every symbol it lists,
    the classes CRYPTO_RULE reads."""

    def __init__(self, info: dict[str, Any], raw: bytes) -> None:
        self.info = info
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
        if name not in self.symbols:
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


def catalogue() -> Catalogue:
    """fapi exchangeInfo, keyless, one request. ManifestError when it fails, is malformed or lists
    fewer than CATALOGUE_MIN USDT/USDC perpetuals: a listing never classifies without it."""
    try:
        raw = fapi_get(EXCHANGE_INFO)
        info = json.loads(raw)
    except (OSError, ValueError) as exc:
        raise ManifestError(f"exchangeInfo: {type(exc).__name__}: {exc}") from None
    if not isinstance(info, dict) or not isinstance(info.get("symbols"), list):
        raise ManifestError("exchangeInfo: an answer of an unexpected shape")
    cat = Catalogue(info, raw)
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
    admits from first_month; with the classification of the metrics folders."""
    end = through.isoformat()
    depth = sorted({s for members in selection["book_depth"].values() for s in members})
    perpetuals, excluded, by_name = cat.choose(folders_of(f"{UM}daily/metrics/"))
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
    out.parent.mkdir(parents=True, exist_ok=True)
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
        complete.unlink()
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


def sync() -> None:
    """Stage 1 and the daily files, then stage 2 forward once manifests/stage2.complete exists (a
    stage 2 that is only listed, waiting for the user's yes, or still unfinished is left alone)."""
    cat = sync_stage1()
    if stage_file("2", ".complete").exists():
        extend_stage2(cat=cat)


def sync_stage1() -> Catalogue | None:
    """Stage 1 first: an unfinished stage resumes from its existing manifest (no re-listing); only
    a completed stage is listed again for new and re-published files. Then the daily files.
    Returns the exchangeInfo its listings used (None when it did not list)."""
    if not stage_file("1", ".complete").exists():
        log.warning("sync: stage 1 is not complete; resuming it from its existing manifest")
        fetch("1")
        if not stage_file("1", ".complete").exists():
            log.error(
                "sync: stage 1 is still not complete (see manifests/stage1.retry); no re-listing"
                " tonight"
            )
            return None
    cat = catalogue()
    build_manifest("1", cat)
    fetch("1")
    today = time.gmtime()
    prev = (today.tm_year, today.tm_mon - 1) if today.tm_mon > 1 else (today.tm_year - 1, 12)
    months = [f"{prev[0]:04d}-{prev[1]:02d}", f"{today.tm_year:04d}-{today.tm_mon:02d}"]
    daily: list[tuple[str, int, str]] = []
    for month in months:
        daily += list_stage("daily", cat, month)[0]
    log.info("sync: %d daily files for %s", len(daily), months)
    fetch("daily", daily)
    return cat


def next_sync(now: float) -> float:
    """The next SYNC_AT_UTC after now (epoch seconds)."""
    day = int(now // 86_400) * 86_400
    target = day + SYNC_AT_UTC[0] * 3600 + SYNC_AT_UTC[1] * 60
    return target if target > now else target + 86_400


def loop(lock: IO[str]) -> None:
    while True:
        now = wall_s()
        pause(next_sync(now) - now)
        fcntl.flock(lock, fcntl.LOCK_EX)  # waits while a stage fetch holds it
        try:
            sync()
        except Exception as exc:  # noqa: BLE001 - the loop must survive a bad night
            log.error("sync failed: %s: %s", type(exc).__name__, exc)  # noqa: TRY400 -- One line per failed night, no traceback.
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=ROOT / "mirror.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    cmd = sys.argv[1]
    if cmd == "loop":
        single = (ROOT / ".loop.lock").open(
            "w", encoding="utf-8"
        )  # one loop only, held for its life
        try:
            fcntl.flock(single, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.error("another sync loop runs; exiting")  # noqa: TRY400 -- An expected refusal, no traceback.
            return
        loop((ROOT / ".lock").open("a", encoding="utf-8"))
        return
    lock = (ROOT / ".lock").open("a", encoding="utf-8")  # held for the life of the process
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log.error("another mirror runs; exiting")  # noqa: TRY400 -- An expected refusal, no traceback.
        return
    try:
        if cmd == "sync":
            sync()
            return
        stage = sys.argv[2]
        if stage not in STAGES and stage != "2":
            raise SystemExit(f"unknown stage {stage}")
        if cmd == "list":
            build_manifest(stage)
        elif cmd == "fetch":
            fetch(stage)
        else:
            raise SystemExit("usage: mirror.py list|fetch <stage>")
    except ManifestError as exc:
        log.error("refused: %s", exc)  # noqa: TRY400 -- An expected refusal, no traceback.
        raise SystemExit(f"refused: {exc}") from None


if __name__ == "__main__":
    main()
