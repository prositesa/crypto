"""Mirror of Binance's official public archive (data.binance.vision) on trader-vps, stage by stage.

The user approved the downloads on 2026-10-15 ("download what you need"; line 300 Mbit/s, no data cap).
Phase 12 plan (.cache/p12-design/PLAN.md) stage 1: monthly 1m trade klines and 1m mark-price klines of
every USD-M and COIN-M symbol folder (delisted ones included, for survivorship), monthly funding rates,
and 1m index-price klines for COIN-M and for USD-M dated contracts. The program's own importer (task
BT5) normalises these files later; until then the zips are kept, verified against Binance's .CHECKSUM.

    python -I mirror.py list  <stage>    write the manifest (every key, size, last-modified) and totals
    python -I mirror.py fetch <stage>    download what the manifest lists; resumable; verified
    python -I mirror.py sync             new monthly files of stage 1, plus the DAILY files of the current
                                         and previous month (a month's monthly file appears only after the
                                         month ends; daily files appear the next day); then stage 2 forward
                                         once manifests/stage2.complete exists
    python -I mirror.py loop             run sync every day at 15:30 UTC (waits while a fetch runs)

Stage 2 (Phase 12-13 plan, section 4.7 row 2, with the user's Q4 and Q17), USD-M only: monthly aggTrades
of the top 30 perpetuals by 24 h quote volume over the last 12 complete calendar months before the list
date; daily aggTrades of every symbol folder on the crash days; daily metrics of every perpetual folder
over the same 12 months; daily bookDepth of 30 symbols (10 per liquidity tercile) from 2023-01-01.
`list 2` selects the symbols ONCE from the public fapi (exchangeInfo and ticker/24hr, keyless, 2 requests)
and writes the selection with the volumes it came from into the summary; `fetch 2` needs that manifest
(it never selects by itself). A new `list 2` removes stage2.complete, so the sync leaves a new selection
alone until a `fetch 2` completes it. The sync extends the same symbols forward (new months and days, up
to yesterday), lists every part again except the fixed crash days, and never selects again.

Old months rarely change: the history is downloaded once, and a file Binance re-publishes (a newer
LastModified in a later listing) is fetched and verified again. Afterwards only new days and months
arrive (about 0.15 GB a day).

Safety (LA-1 of .cache/p17-design/PLAN.md): the manifest is written atomically and its summary keeps the
row count and the sha256 (a fetch refuses a manifest that does not match); manifests/stage<N>.complete is
written only when every row of a whole pass ended "ok" or "skip", failed rows go to stage<N>.retry; an
.ok mark holds the sha256 and the LastModified; a file without a .CHECKSUM is kept in quarantine, never
marked ok; only keys of the expected shape that stay under ROOT are fetched; once a month's monthly zip
verifies, that month's daily zips of the same dataset and symbol are deleted. The loop re-lists only a
completed stage; an unfinished stage resumes from its existing manifest (start-recorder.sh starts that
fetch at once after a container start).

Layout: /data/archive/<key> (the bucket's own paths), manifests under /data/archive/manifests/, log in
/data/archive/mirror.log, one instance (flock). Rate capped (default 100 Mbit/s, a third of the line).
Stdlib only; public data, no key.
"""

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

ROOT = Path(os.environ.get("ARCHIVE_ROOT", "/data/archive"))
LIST_URL = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
GET_URL = "https://data.binance.vision/"
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
USER_AGENT = "trader-vps-archive-mirror/1"
RATE_BYTES_S = float(os.environ.get("MIRROR_MBIT", "100")) * 1_000_000 / 8
WORKERS = int(os.environ.get("MIRROR_WORKERS", "16"))

# stage -> list of (dataset prefix, interval folder or "", symbol filter)
STAGES = {
    "1": [
        ("data/futures/um/monthly/klines/", "1m/", "all"),
        ("data/futures/um/monthly/markPriceKlines/", "1m/", "all"),
        ("data/futures/um/monthly/fundingRate/", "", "all"),
        ("data/futures/um/monthly/indexPriceKlines/", "1m/", "dated"),
        ("data/futures/cm/monthly/klines/", "1m/", "all"),
        ("data/futures/cm/monthly/markPriceKlines/", "1m/", "all"),
        ("data/futures/cm/monthly/indexPriceKlines/", "1m/", "all"),
        ("data/futures/cm/monthly/fundingRate/", "", "all"),
    ],
    # daily files of months whose monthly file does not exist yet (sync lists them with a month filter)
    "daily": [
        ("data/futures/um/daily/klines/", "1m/", "all"),
        ("data/futures/um/daily/markPriceKlines/", "1m/", "all"),
        ("data/futures/cm/daily/klines/", "1m/", "all"),
        ("data/futures/cm/daily/markPriceKlines/", "1m/", "all"),
    ],
}
SYNC_AT_UTC = (15, 30)  # Binance publishes the daily files at 08:00-14:00 UTC
# Symbols are upper-case ASCII, or CJK names that Binance lists as they are (for example the
# perpetuals named in Chinese, seen on 2026-10-16); the URL is percent-encoded by url_of().
SYM = r"[A-Z0-9_㐀-䶿一-鿿]+"
KEY_RE = re.compile(rf"^data/futures/(um|cm)/(monthly|daily)/[A-Za-z]+/{SYM}/(1m/)?{SYM}-[A-Za-z0-9_.-]+\.zip$")
DAILY_NAME_RE = re.compile(r"(.+-\d{4}-\d{2})-\d{2}\.zip")
SHA_RE = re.compile(r"[0-9a-f]{64}")
HEADER = "key\tsize\tlast_modified"

log = logging.getLogger("mirror")


class ManifestError(Exception):
    """A manifest that cannot be read or does not match its summary: fetch refuses it."""


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def fsync_dir(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_atomic(path: Path, data: bytes) -> None:
    """A crash leaves the old or the new file, never a torn one: .tmp, fsync, rename, folder fsync."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fsync_dir(path.parent)


def stage_file(stage: str, suffix: str) -> Path:
    """manifests/stage<N><suffix>: .tsv, .summary.json, .complete or .retry."""
    return ROOT / "manifests" / f"stage{stage}{suffix}"


def dest_of(key: str) -> Path | None:
    """The local path of a listed key; None (with a warning) for a key of another shape or one whose
    path would leave ROOT."""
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
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https hosts
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                raise
            time.sleep(2 ** attempt)
        except OSError:
            time.sleep(2 ** attempt)
    raise OSError(f"failed after retries: {url}")


def s3_list(prefix: str, delimiter: str = "/", start_after: str = "") -> tuple[list[str], list[tuple[str, int, str]]]:
    """All common prefixes and objects under a prefix (follows the marker pagination); with start_after,
    only those after that key (the S3 marker)."""
    prefixes, objects, marker = [], [], start_after
    while True:
        q = {"delimiter": delimiter, "prefix": prefix}
        if marker:
            q["marker"] = marker
        root = ET.fromstring(http_get(f"{LIST_URL}?{urllib.parse.urlencode(q)}"))
        for cp in root.findall(f"{NS}CommonPrefixes"):
            prefixes.append(cp.find(f"{NS}Prefix").text)
        for c in root.findall(f"{NS}Contents"):
            objects.append((c.find(f"{NS}Key").text, int(c.find(f"{NS}Size").text), c.find(f"{NS}LastModified").text))
        if root.find(f"{NS}IsTruncated").text != "true":
            return prefixes, objects
        nxt = root.find(f"{NS}NextMarker")
        marker = nxt.text if nxt is not None and nxt.text else max([o[0] for o in objects[-1:]] + prefixes[-1:])


def list_stage(stage: str, month: str = "") -> list[tuple[str, int, str]]:
    """Every zip of a stage, listed 8 folders at a time; with month (daily datasets) only that month.
    Keys of another shape, or leaving ROOT, are skipped with a warning."""
    rows: list[tuple[str, int, str]] = []
    with ThreadPoolExecutor(8) as pool:
        for dataset, interval, keep in STAGES[stage]:
            symbol_prefixes, _ = s3_list(dataset)
            chosen = [p for p in symbol_prefixes if keep == "all" or "_" in p.rstrip("/").rsplit("/", 1)[-1]]
            log.info("list %s: %d symbol folders, %d chosen", dataset, len(symbol_prefixes), len(chosen))

            def files_of(sp: str, interval: str = interval) -> list[tuple[str, int, str]]:
                symbol = sp.rstrip("/").rsplit("/", 1)[-1]
                name_prefix = f"{symbol}-{interval.rstrip('/')}-{month}" if month and interval else ""
                _, objs = s3_list(sp + interval + name_prefix)
                return [(k, s, m) for k, s, m in objs if k.endswith(".zip") and dest_of(k) is not None]

            for found in pool.map(files_of, chosen):
                rows += found
    return rows


def rows_text(rows: list[tuple[str, int, str]]) -> bytes:
    return (HEADER + "\n" + "".join(f"{k}\t{s}\t{m}\n" for k, s, m in rows)).encode("utf-8")


def parse_rows(data: bytes, name: str) -> list[tuple[str, int, str]]:
    try:
        lines = data.decode("utf-8").split("\n")
        if lines[0] != HEADER or lines[-1] != "":
            raise ValueError("bad header or torn last line")
        rows = []
        for line in lines[1:-1]:
            k, s, m = line.split("\t")
            rows.append((k, int(s), m))
    except ValueError as exc:
        raise ManifestError(f"{name}: {exc}") from None
    return rows


def build_manifest(stage: str) -> Path:
    if stage == "2":
        return build_manifest2()
    rows = list_stage(stage)
    out = stage_file(stage, ".tsv")
    out.parent.mkdir(parents=True, exist_ok=True)
    data = rows_text(rows)
    write_atomic(out, data)
    total = sum(s for _, s, _ in rows)
    summary = {
        "stage": stage, "rows": len(rows), "files": len(rows), "bytes": total, "gb": round(total / 1e9, 2),
        "sha256": hashlib.sha256(data).hexdigest(), "source": GET_URL,
    }
    write_atomic(stage_file(stage, ".summary.json"), json.dumps(summary, indent=1).encode())
    log.info("manifest %s: %d files, %.2f GB", out, len(rows), total / 1e9)
    return out


def read_manifest(stage: str) -> list[tuple[str, int, str]]:
    """The manifest's rows; ManifestError when it does not match the row count and sha256 of its summary.
    A summary of the first version (no sha256) is accepted when its file count and byte total match, and
    then gets the row count and sha256."""
    manifest, summary_path = stage_file(stage, ".tsv"), stage_file(stage, ".summary.json")
    try:
        data = manifest.read_bytes()
        summary = json.loads(summary_path.read_text())
    except (OSError, ValueError) as exc:
        raise ManifestError(f"stage {stage}: {type(exc).__name__}: {exc}") from None
    if not isinstance(summary, dict):
        raise ManifestError(f"{summary_path.name}: not a summary object")
    rows = parse_rows(data, manifest.name)
    sha = hashlib.sha256(data).hexdigest()
    if "sha256" not in summary:
        if summary.get("files") != len(rows) or summary.get("bytes") != sum(s for _, s, _ in rows):
            raise ManifestError(f"{manifest.name}: {len(rows)} rows do not match the summary {summary}")
        summary |= {"rows": len(rows), "sha256": sha}
        write_atomic(summary_path, json.dumps(summary, indent=1).encode())
        log.info("manifest %s: summary of the first version checked; row count and sha256 added", manifest)
    elif summary.get("rows") != len(rows) or summary["sha256"] != sha:
        raise ManifestError(f"{manifest.name}: {len(rows)} rows, sha256 {sha} do not match the summary")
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


def read_mark(mark: Path) -> tuple[str, str | None] | None:
    """(sha256, LastModified) of an .ok mark; the LastModified is None in a mark of the first version
    (sha256 only). None when the mark is missing, torn, or says NO_CHECKSUM (never verified)."""
    try:
        parts = mark.read_text(encoding="ascii").split()
    except (OSError, ValueError):
        return None
    if not parts or not SHA_RE.fullmatch(parts[0]) or "NO_CHECKSUM" in parts:
        return None
    return parts[0], (parts[1] if len(parts) > 1 else None)


def epoch_of(last_modified: str) -> float:
    """Epoch seconds of an S3 LastModified such as 2026-10-01T05:23:11.000Z; 0 when unreadable."""
    try:
        return dt.datetime.fromisoformat(last_modified).timestamp()
    except ValueError:
        return 0.0


def write_mark(mark: Path, sha: str, last_modified: str) -> None:
    tmp = mark.with_name(mark.name + ".tmp")
    tmp.write_text(f"{sha} {last_modified}\n", encoding="ascii")
    os.replace(tmp, mark)


def drop_daily(monthly_key: str) -> int:
    """After a monthly zip verified: delete that month's daily zips of the same dataset and symbol, with
    their marks (the monthly file holds the same rows). Returns the number of zips deleted."""
    parts = monthly_key.split("/")
    parts[3] = "daily"
    folder = ROOT.joinpath(*parts[:-1])
    stem = parts[-1].removesuffix(".zip")
    gone = 0
    for path in folder.glob(f"{stem}-[0-3][0-9].zip*"):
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
        self.rate, self.tokens, self.t, self.lock = rate, rate, time.monotonic(), threading.Lock()

    def take(self, n: int) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                self.tokens = min(self.rate, self.tokens + (now - self.t) * self.rate)
                self.t = now
                if self.tokens >= n:
                    self.tokens -= n
                    return
                wait = (n - self.tokens) / self.rate
            time.sleep(wait)


def fetch_one(key: str, size: int, last_modified: str, bucket: Bucket) -> str:
    try:
        return _fetch_one(key, size, last_modified, bucket)
    except Exception as exc:  # noqa: BLE001 - one bad file must not stop the stage
        log.warning("fetch %s: %s: %s", key, type(exc).__name__, exc)
        return "failed"


def _fetch_one(key: str, size: int, last_modified: str, bucket: Bucket) -> str:
    """One file: "skip" (verified before, listed with the same or an older LastModified), "ok" (fetched and
    verified against its .CHECKSUM), "quarantine" (Binance has no .CHECKSUM for it) or "failed"."""
    dest = ROOT / key
    ok_mark = mark_of(dest)
    held = read_mark(ok_mark)
    if held and dest.exists() and dest.stat().st_size == size:
        if held[1] is None and ok_mark.stat().st_mtime >= epoch_of(last_modified):
            write_mark(ok_mark, held[0], last_modified)  # a first-version mark written after that version
            return "skip"
        if held[1] is not None and held[1] >= last_modified:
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
        if exc.code != 404:
            raise
        expected = ""
        with contextlib.suppress(OSError):
            if quarantine.stat().st_size == size and f" last_modified={last_modified} " in reason.read_text():
                return "quarantine"  # kept by an earlier run; the .CHECKSUM is still missing
    tmp = dest.with_name(dest.name + ".part")
    for attempt in range(3):
        h = hashlib.sha256()
        try:
            req = urllib.request.Request(url_of(key), headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:  # noqa: S310
                while chunk := r.read(256 * 1024):
                    bucket.take(len(chunk))
                    f.write(chunk)
                    h.update(chunk)
                f.flush()
                os.fsync(f.fileno())
        except OSError as exc:
            log.warning("get %s: %s", key, exc)
            time.sleep(2 ** attempt)
            continue
        if tmp.stat().st_size != size or (expected and h.hexdigest() != expected):
            log.warning("verify failed %s (size %d/%d)", key, tmp.stat().st_size, size)
            continue
        if not expected:
            os.replace(tmp, quarantine)
            reason.write_text(
                f"{utc_now()} no .CHECKSUM (HTTP 404) size={size} last_modified={last_modified} sha256={h.hexdigest()}\n"
            )
            dest.unlink(missing_ok=True)
            ok_mark.unlink(missing_ok=True)
            log.error("QUARANTINE %s: Binance has no .CHECKSUM for it; kept as %s", key, quarantine.name)
            return "quarantine"
        os.replace(tmp, dest)
        write_mark(ok_mark, h.hexdigest(), last_modified)
        quarantine.unlink(missing_ok=True)
        reason.unlink(missing_ok=True)
        if key.split("/")[3] == "monthly":
            drop_daily(key)
        return "ok"
    return "failed"


def fetch(stage: str, rows: list[tuple[str, int, str]] | None = None) -> dict[str, int]:
    """Fetch rows (key, size, last_modified); by default the stage's manifest, refused when it does not
    match its summary. Failed and quarantined rows go to manifests/stage<N>.retry; a whole-manifest pass
    in which every row ended "ok" or "skip" writes manifests/stage<N>.complete."""
    whole = rows is None
    if whole:
        if not stage_file(stage, ".tsv").exists():
            if stage == "2":  # its manifest carries the symbol selection the user approves: never implied
                raise ManifestError("stage 2 has no manifest: run `mirror.py list 2` first")
            build_manifest(stage)
        rows = read_manifest(stage)
    else:  # rows of a fresh listing (the daily files): the failures of the last run are added
        known = {k for k, _, _ in rows}
        rows = rows + [r for r in read_retry(stage) if r[0] not in known]
    counts: dict[str, int] = {}
    todo = []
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
    began = time.monotonic()
    with ThreadPoolExecutor(WORKERS) as pool:
        for i, (row, result) in enumerate(zip(todo, pool.map(lambda r: fetch_one(*r, bucket), todo)), 1):
            counts[result] = counts.get(result, 0) + 1
            done_bytes += row[1]
            if result == "failed":
                log.error("FAILED %s", row[0])
            if result not in ("ok", "skip"):
                left.append(row)
            if i % 500 == 0 or i == len(todo):
                rate = done_bytes / max(time.monotonic() - began, 1) * 8 / 1e6
                log.info("stage %s: %d/%d files, %.2f GB, %s, about %.0f Mbit/s", stage, i, len(todo), done_bytes / 1e9, counts, rate)
    retry = stage_file(stage, ".retry")
    retry.parent.mkdir(parents=True, exist_ok=True)
    if left:
        write_atomic(retry, rows_text(left))
    else:
        retry.unlink(missing_ok=True)
    if whole and not left:
        write_atomic(stage_file(stage, ".complete"), f"{utc_now()} {len(rows)} rows {counts}\n".encode())
    log.info("stage %s finished: %s%s", stage, counts, f"; {len(left)} rows in {retry.name}" if left else "")
    return counts


# --- Stage 2 (Phase 12-13 plan, section 4.7 "Stages" row 2; the user's Q4 and Q17 of 2026-10-15) --------
#   aggTrades  monthly; the top 30 USD-M perpetuals by 24 h quote volume; the last 12 complete calendar
#              months before the list date (the daily files of a month whose monthly file is not out yet)
#   aggTrades  daily; every USD-M symbol folder (delisted and dated ones included) on the crash days
#   metrics    daily (Binance publishes no monthly metrics); every USD-M perpetual folder; the same 12 months
#   bookDepth  daily (no monthly bookDepth either); 30 symbols, 10 per liquidity tercile; from 2023-01-01
FAPI_URL = "https://fapi.binance.com"
UM = "data/futures/um/"
TOP_N = 30
PER_TERCILE = 10
MONTHS_BACK = 12
BOOK_DEPTH_FROM = "2023-01-01"  # the first day of the bookDepth archive
QUOTE_ASSETS = ("USDT", "USDC")
# The plan's crash suite: the mandatory 2020-03-12/13, 2021-05-19 and 2025-10-10/11, plus the days the user
# added (Q17). The "top 10 days chosen from the data" come later (task BT13), as a list of their own.
CRASH_DAYS = (
    "2020-03-12", "2020-03-13", "2021-05-19", "2021-12-04",
    "2022-05-09", "2022-05-10", "2022-05-11", "2022-05-12", "2022-06-13",
    "2022-11-08", "2022-11-09", "2022-11-10", "2024-08-05", "2025-10-10", "2025-10-11",
)
SELECTION_RULE = (
    "universe: fapi exchangeInfo status TRADING, contractType PERPETUAL, quoteAsset USDT or USDC, with a "
    "ticker/24hr quoteVolume above 0; top: the 30 highest quoteVolume (ties by name); book_depth: the "
    "universe sorted by rising quoteVolume and cut in three (low [:n//3], mid [n//3:2n//3], high [2n//3:]), "
    "10 per tercile at index (2i+1)*len//20, i = 0..9"
)
SUMMARY_HEAD = ("stage", "rows", "files", "bytes", "gb", "sha256", "source")
DATE_RE = re.compile(r"-(\d{4}-\d{2}(?:-\d{2})?)\.zip$")


def folder_name_ok(name: str) -> bool:
    """A symbol folder name of the expected shape; a leading "_" (__HIVE_DEFAULT_PARTITION__) is refused."""
    return bool(re.fullmatch(SYM, name)) and not name.startswith("_")


def date_of(key: str) -> str:
    """The YYYY-MM or YYYY-MM-DD in an archive zip name; "" when it has none."""
    found = DATE_RE.search(key)
    return found.group(1) if found else ""


def month_add(month: str, n: int) -> str:
    year, index = divmod(int(month[:4]) * 12 + int(month[5:7]) - 1 + n, 12)
    return f"{year:04d}-{index + 1:02d}"


def months_from(first: str, last: str) -> list[str]:
    """Every month from first to last (YYYY-MM), both included."""
    out = []
    while first <= last:
        out.append(first)
        first = month_add(first, 1)
    return out


def month_end(month: str) -> dt.date:
    return dt.date.fromisoformat(month_add(month, 1) + "-01") - dt.timedelta(days=1)


def today_utc() -> dt.date:
    return dt.date(*time.gmtime()[:3])


def stage2_window(today: dt.date) -> tuple[str, str]:
    """(first, last) month of the last MONTHS_BACK complete calendar months before today."""
    last = month_add(today.isoformat()[:7], -1)
    return month_add(last, 1 - MONTHS_BACK), last


def fapi_get(path: str) -> bytes:
    """One keyless GET of the public USD-M API. A network error is tried 3 times; an HTTP error answer
    (above all 418 or 429) stops at once and is never repeated."""
    url = FAPI_URL + path
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https host
                return r.read()
        except urllib.error.HTTPError:
            raise
        except OSError:
            time.sleep(2 ** attempt)
    raise OSError(f"failed after retries: {url}")


def spaced(items: list[str], k: int) -> list[str]:
    """k items evenly spread through a list (the middle of each of k equal slices); all when <= k."""
    if len(items) <= k:
        return list(items)
    return [items[(2 * i + 1) * len(items) // (2 * k)] for i in range(k)]


def select_symbols(info: dict, tickers: list) -> dict:
    """The stage 2 selection from one exchangeInfo and one ticker/24hr answer (SELECTION_RULE). Returns
    the top list, the bookDepth picks per tercile and every universe volume, so the selection can be
    recomputed from the summary alone."""
    perpetual = {
        s.get("symbol") for s in info.get("symbols", [])
        if isinstance(s, dict) and isinstance(s.get("symbol"), str) and s.get("status") == "TRADING"
        and s.get("contractType") == "PERPETUAL" and s.get("quoteAsset") in QUOTE_ASSETS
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
    terciles = {"low": rising[: n // 3], "mid": rising[n // 3: 2 * n // 3], "high": rising[2 * n // 3:]}
    return {
        "rule": SELECTION_RULE,
        "universe": n,
        "top": ranked[:TOP_N],
        "book_depth": {name: spaced(members, PER_TERCILE) for name, members in terciles.items()},
        "tercile_quote_volume": {name: [volume[m[0]], volume[m[-1]]] for name, m in terciles.items() if m},
        "quote_volume_24h": {s: volume[s] for s in ranked},
    }


def fetch_selection() -> dict:
    """The selection from the live public fapi (2 requests, weight 41), with the answers' times and
    sha256. ManifestError when an answer is missing, malformed or too small to select from."""
    try:
        info_raw = fapi_get("/fapi/v1/exchangeInfo")
        ticker_raw = fapi_get("/fapi/v1/ticker/24hr")
        info, tickers = json.loads(info_raw), json.loads(ticker_raw)
        if not isinstance(info, dict) or not isinstance(tickers, list):
            raise ValueError("an answer of an unexpected shape")
        selection = select_symbols(info, tickers)
        close_ms = max((int(t.get("closeTime") or 0) for t in tickers if isinstance(t, dict)), default=0)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise ManifestError(f"stage 2 selection: {type(exc).__name__}: {exc}") from None
    if selection["universe"] < max(TOP_N, 3 * PER_TERCILE):
        raise ManifestError(f"stage 2 selection: only {selection['universe']} perpetuals with volume; refused")
    return {
        "taken_at": utc_now(),
        "server_time_ms": info.get("serverTime"),
        "ticker_close_time_ms": close_ms,
        "sources": {
            "exchangeInfo": {"url": FAPI_URL + "/fapi/v1/exchangeInfo", "sha256": hashlib.sha256(info_raw).hexdigest()},
            "ticker_24hr": {"url": FAPI_URL + "/fapi/v1/ticker/24hr", "sha256": hashlib.sha256(ticker_raw).hexdigest()},
        },
    } | selection


def folders_of(prefix: str) -> list[str]:
    """The symbol folder names under a dataset prefix; odd names are skipped with a warning."""
    names = []
    for sub in s3_list(prefix)[0]:
        name = sub[len(prefix):].rstrip("/")
        if folder_name_ok(name):
            names.append(name)
        else:
            log.warning("skip folder %r: not a symbol name of the expected shape", sub)
    return names


def stage2_files(dataset: str, daily: bool, symbol: str, first: str, last: str, date_prefix: str = "") -> list[tuple[str, int, str]]:
    """The zips of one USD-M symbol folder named exactly <symbol>-<dataset>-<date>.zip whose date lies in
    [first, last]; listed from first on (the S3 marker), or by the name prefix <symbol>-<dataset>-<date_prefix>."""
    folder = f"{UM}{'daily' if daily else 'monthly'}/{dataset}/{symbol}/"
    stem = f"{symbol}-{dataset}-"
    if date_prefix:
        _, objs = s3_list(folder + stem + date_prefix)
    else:
        _, objs = s3_list(folder, "/", folder + stem + first)
    shape = re.compile(re.escape(folder + stem) + (r"(\d{4}-\d{2}-\d{2})" if daily else r"(\d{4}-\d{2})") + r"\.zip")
    found = []
    for key, size, last_modified in objs:
        exact = shape.fullmatch(key)
        if exact and first <= exact.group(1) <= last and dest_of(key) is not None:
            found.append((key, size, last_modified))
    return found


def stage2_rows(selection: dict, first_month: str, through: dt.date,
                crash: list[tuple[str, int, str]] | None) -> list[tuple[str, int, str]]:
    """Every stage 2 row from first_month (aggTrades, metrics) or BOOK_DEPTH_FROM (bookDepth) up to the day
    through, sorted by key. crash: the crash-day rows to carry over; None lists them. A daily aggTrades
    row whose monthly file is in the same rows is left out (the monthly holds the same trades)."""
    end = through.isoformat()
    complete = end[:7] if (through + dt.timedelta(days=1)).day == 1 else month_add(end[:7], -1)
    top = list(selection["top"])
    depth = sorted({s for members in selection["book_depth"].values() for s in members})
    before = month_add(first_month, -1)
    with ThreadPoolExecutor(8) as pool:
        def each(fn, items) -> list[tuple[str, int, str]]:
            return [row for rows in pool.map(fn, items) for row in rows]

        monthly = each(lambda s: stage2_files("aggTrades", False, s, first_month, complete), top)
        newest: dict[str, str] = {}
        for key, _, _ in monthly:
            symbol = key.split("/")[5]
            newest[symbol] = max(newest.get(symbol, before), date_of(key))
        out = max(newest.values(), default=before)  # the newest month whose monthly file is out
        # daily files for a month without its monthly file yet: after the symbol's newest monthly file
        # and not before the newest month out (so a delisted symbol costs no listing of every month since)
        open_months = [(s, m) for s in top for m in months_from(first_month, end[:7]) if m > newest.get(s, before) and m >= out]
        daily = each(lambda sm: stage2_files("aggTrades", True, sm[0], sm[1] + "-01", end, sm[1] + "-"), open_months)
        book = each(lambda s: stage2_files("bookDepth", True, s, BOOK_DEPTH_FROM, end), depth)
        perpetuals = [s for s in folders_of(f"{UM}daily/metrics/") if "_" not in s]
        metrics = each(lambda s: stage2_files("metrics", True, s, first_month + "-01", end), perpetuals)
        if crash is None:
            groups: dict[str, list[str]] = {}
            for day in CRASH_DAYS:
                if day <= end:
                    groups.setdefault(day[:7], []).append(day)
            jobs = [(s, days) for s in folders_of(f"{UM}daily/aggTrades/") for days in groups.values()]
            crash = each(lambda job: [
                row for row in stage2_files("aggTrades", True, job[0], job[1][0], job[1][-1], os.path.commonprefix(job[1]))
                if date_of(row[0]) in job[1]
            ], jobs)
    covered = {(key.split("/")[5], date_of(key)) for key, _, _ in monthly}
    rows: dict[str, tuple[str, int, str]] = {}
    for row in monthly + daily + list(crash) + book + metrics:
        parts = row[0].split("/")
        if parts[3:5] == ["daily", "aggTrades"] and (parts[5], date_of(row[0])[:7]) in covered:
            continue
        rows[row[0]] = row
    return [rows[key] for key in sorted(rows)]


def stage2_parts(rows: list[tuple[str, int, str]]) -> dict[str, dict]:
    """Files, bytes, symbols and date range of each part of stage 2."""
    parts: dict[str, dict] = {}
    for key, size, _ in rows:
        bits, date = key.split("/"), date_of(key)
        name = f"{bits[4]} {bits[3]}"
        if name == "aggTrades daily":
            name = "aggTrades crash days" if date in CRASH_DAYS else "aggTrades daily (month without its monthly file yet)"
        part = parts.setdefault(name, {"files": 0, "bytes": 0, "symbols": set(), "first": date, "last": date})
        part["files"] += 1
        part["bytes"] += size
        part["symbols"].add(bits[5])
        part["first"], part["last"] = min(part["first"], date), max(part["last"], date)
    return {
        name: {"files": p["files"], "bytes": p["bytes"], "gb": round(p["bytes"] / 1e9, 2), "symbols": len(p["symbols"]),
               "first": p["first"], "last": p["last"]}
        for name, p in sorted(parts.items())
    }


def write_stage2(rows: list[tuple[str, int, str]], fields: dict) -> Path:
    """The stage 2 manifest and its summary (the common head, then fields), both atomic."""
    out = stage_file("2", ".tsv")
    out.parent.mkdir(parents=True, exist_ok=True)
    data = rows_text(rows)
    write_atomic(out, data)
    total = sum(s for _, s, _ in rows)
    summary = {
        "stage": "2", "rows": len(rows), "files": len(rows), "bytes": total, "gb": round(total / 1e9, 2),
        "sha256": hashlib.sha256(data).hexdigest(), "source": GET_URL,
    } | {k: v for k, v in fields.items() if k not in SUMMARY_HEAD}
    write_atomic(stage_file("2", ".summary.json"), json.dumps(summary, indent=1).encode())
    log.info("manifest %s: %d files, %.2f GB, through %s", out, len(rows), total / 1e9, summary.get("through"))
    return out


def build_manifest2(today: dt.date | None = None) -> Path:
    """`list 2`: select the symbols once (live fapi), list the window, write manifest and summary. A new
    selection waits for its own `fetch 2`: stage2.complete of an earlier one is removed."""
    today = today or today_utc()
    first, last = stage2_window(today)
    selection = fetch_selection()
    through = month_end(last)
    rows = stage2_rows(selection, first, through, None)
    complete = stage_file("2", ".complete")
    if complete.exists():
        complete.unlink()
        log.warning("list 2: a new selection; %s removed (the sync leaves stage 2 alone until fetch 2 completes)", complete.name)
    return write_stage2(rows, {
        "listed_at": utc_now(),
        "list_date": today.isoformat(),
        "window": {"first_month": first, "last_month": last},
        "through": through.isoformat(),
        "book_depth_from": BOOK_DEPTH_FROM,
        "crash_days": list(CRASH_DAYS),
        "parts": stage2_parts(rows),
        "selection": selection,
    })


def extend_stage2(today: dt.date | None = None) -> dict[str, int]:
    """The sync's stage 2 step: the same selection and first month, now up to yesterday (new months and
    days). Every part is listed again (a re-published file is fetched again) except the crash days, fixed
    past days whose rows are carried over. Then the whole manifest is fetched."""
    rows = read_manifest("2")  # refuses a manifest that does not match its summary
    try:
        summary = json.loads(stage_file("2", ".summary.json").read_text())
        selection, first = summary["selection"], summary["window"]["first_month"]
        held = dt.date.fromisoformat(summary["through"])
        names = list(selection["top"]) + [s for members in selection["book_depth"].values() for s in members]
        if not re.fullmatch(r"\d{4}-\d{2}", first) or not names or not all(isinstance(s, str) and folder_name_ok(s) for s in names):
            raise ValueError("selection or window of an unexpected shape")
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ManifestError(f"stage2.summary.json: {type(exc).__name__}: {exc}") from None
    through = max(held, (today or today_utc()) - dt.timedelta(days=1))
    crash = [row for row in rows if row[0].split("/")[3:5] == ["daily", "aggTrades"] and date_of(row[0]) in CRASH_DAYS]
    fresh = stage2_rows(selection, first, through, crash)
    log.info("sync: stage 2 extended from %s to %s: %d rows before, %d now", held, through, len(rows), len(fresh))
    write_stage2(fresh, summary | {"through": through.isoformat(), "extended_at": utc_now(), "parts": stage2_parts(fresh)})
    return fetch("2")


def sync() -> None:
    """Stage 1 and the daily files, then stage 2 forward once manifests/stage2.complete exists (a stage 2
    that is only listed, waiting for the user's yes, or still unfinished is left alone)."""
    sync_stage1()
    if stage_file("2", ".complete").exists():
        extend_stage2()


def sync_stage1() -> None:
    """Stage 1 first: an unfinished stage resumes from its existing manifest (no re-listing); only a
    completed stage is listed again for new and re-published files. Then the daily files."""
    if not stage_file("1", ".complete").exists():
        log.warning("sync: stage 1 is not complete; resuming it from its existing manifest")
        fetch("1")
        if not stage_file("1", ".complete").exists():
            log.error("sync: stage 1 is still not complete (see manifests/stage1.retry); no re-listing tonight")
            return
    build_manifest("1")
    fetch("1")
    today = time.gmtime()
    prev = (today.tm_year, today.tm_mon - 1) if today.tm_mon > 1 else (today.tm_year - 1, 12)
    months = [f"{prev[0]:04d}-{prev[1]:02d}", f"{today.tm_year:04d}-{today.tm_mon:02d}"]
    daily: list[tuple[str, int, str]] = []
    for month in months:
        daily += list_stage("daily", month)
    log.info("sync: %d daily files for %s", len(daily), months)
    fetch("daily", daily)


def next_sync(now: float) -> float:
    """The next SYNC_AT_UTC after now (epoch seconds)."""
    day = int(now // 86_400) * 86_400
    target = day + SYNC_AT_UTC[0] * 3600 + SYNC_AT_UTC[1] * 60
    return target if target > now else target + 86_400


def loop(lock) -> None:
    while True:
        now = time.time()
        time.sleep(next_sync(now) - now)
        fcntl.flock(lock, fcntl.LOCK_EX)  # waits while a stage fetch holds it
        try:
            sync()
        except Exception as exc:  # noqa: BLE001 - the loop must survive a bad night
            log.error("sync failed: %s: %s", type(exc).__name__, exc)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=ROOT / "mirror.log", level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cmd = sys.argv[1]
    if cmd == "loop":
        single = open(ROOT / ".loop.lock", "w")  # noqa: SIM115 - one loop only, held for its life
        try:
            fcntl.flock(single, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.error("another sync loop runs; exiting")
            return
        loop(open(ROOT / ".lock", "a"))  # noqa: SIM115
        return
    lock = open(ROOT / ".lock", "a")  # noqa: SIM115 - held for the life of the process
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log.error("another mirror runs; exiting")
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
        log.error("refused: %s", exc)
        raise SystemExit(f"refused: {exc}") from None


if __name__ == "__main__":
    main()
