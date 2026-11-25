"""All-hours, free public archive continuation for the pinned live 50.

Linux standalone entrypoint; no credentials, trading imports or archive deletion.
Binance ZIPs remain compressed. Deribit DVOL pages are immutable gzip JSON.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import email.utils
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
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import asdict, dataclass
from http.client import HTTPException
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

LOG = logging.getLogger("public-history")
LIST_URL = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
GET_URL = "https://data.binance.vision/"
DVOL_URL = "https://www.deribit.com/api/v2/public/get_volatility_index_data"
HOSTS = {urllib.parse.urlsplit(url).netloc for url in (LIST_URL, GET_URL, DVOL_URL)}
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
OWNER = "public-market-history-v1"
CHUNK = 1024 * 1024
ZIP_BATCH_FILES = 64
EXTRA_RESERVE = 20 * 10**9
SYMBOL = re.compile(r"[A-Z0-9_㐀-䶿一-鿿]+\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
SPARK_PART = re.compile(r"part-\d{5}-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}-c\d{3}\.zip\Z")
UNSORTED_MONTH = re.compile(r"(?P<symbol>[^/]+)-aggTrades-(?P<month>\d{4}-\d{2})-unsort\.zip\Z")
ARTIFACT_KINDS = frozenset({"spark-part", "unsorted-month"})
STOP = threading.Event()
SYMBOL_COUNT = 50
HTTP_OK = 200
HTTP_PARTIAL = 206
RETRIES = 6
KEY_PARTS = 7
SHA_FIELDS = 2
INTERVAL_ENDPOINTS = 2
DVOL_FIELDS = 5
DAY_MS = 86_400_000


class PausedError(Exception):
    """A checkpoint is durable; resume when shutdown or contention has cleared."""


class RefusedError(Exception):
    """External data, capacity or existing history needs attention; never evict."""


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


def fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def mkdir(path: Path) -> None:
    """Durably create every new ancestor, including after a power-cut restart."""
    missing: list[Path] = []
    current = path
    while not current.exists():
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


def inventory(path: Path) -> tuple[list[str], str]:
    body = path.read_bytes()
    value = obj(json.loads(body))
    symbols = value.get("symbols")
    if not isinstance(symbols, list) or len(symbols) != SYMBOL_COUNT:
        raise RefusedError("the existing pinned 50-symbol inventory is required")
    if any(not isinstance(item, str) or SYMBOL.fullmatch(item) is None for item in symbols):
        raise RefusedError("invalid pinned symbol")
    if len(set(symbols)) != SYMBOL_COUNT:
        raise RefusedError("duplicate pinned symbol")
    return symbols, hashlib.sha256(body).hexdigest()


def heavy_allowed() -> None:
    if STOP.is_set():
        raise PausedError("shutdown requested")


def capacity(root: Path, additional: int) -> dict[str, int]:
    usage = shutil.disk_usage(root)
    reserve = usage.total // 10 + EXTRA_RESERVE
    if additional < 0 or usage.free - additional < reserve:
        raise RefusedError(
            f"capacity refusal: free={usage.free}, needed={additional}, reserve={reserve}; "
            "history preserved; user capacity decision required"
        )
    return {"free": usage.free, "total": usage.total, "reserve": reserve, "needed": additional}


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


@dataclass(frozen=True)
class Archive:
    key: str
    size: int
    modified: str
    etag: str

    def identity(self) -> dict[str, Any]:
        return asdict(self)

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


def archive(value: object, symbols: list[str]) -> Archive:
    row = obj(value)
    key = row.get("key")
    if not isinstance(key, str):
        raise RefusedError("archive key required")
    parts = key.split("/")
    if len(parts) != KEY_PARTS or parts[:3] != ["data", "futures", "um"]:
        raise RefusedError("invalid USD-M archive key")
    period, dataset, symbol, filename = parts[3:]
    if period not in {"monthly", "daily"} or dataset != "aggTrades" or symbol not in symbols:
        raise RefusedError("archive outside pinned50 aggTrades")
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


def list_prefix(http: HTTP, prefix: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    marker = ""
    seen: set[str] = set()
    while True:
        query = {"prefix": prefix, "max-keys": "1000"}
        if marker:
            query["marker"] = marker
        body = http.small(LIST_URL + "?" + urllib.parse.urlencode(query))
        if b"\x00" in body or b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
            raise RefusedError("S3 listing XML declarations refused")
        root = ET.fromstring(body)  # noqa: S314 -- Bounded public metadata; DTD/entity declarations rejected above.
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
        truncated = root.findtext(f"{NS}IsTruncated")
        if truncated == "false":
            return rows
        if truncated != "true" or not page:
            raise RefusedError("S3 pagination missing terminal/progress contract")
        next_marker = root.findtext(f"{NS}NextMarker") or max(page)
        if next_marker <= marker:
            raise RefusedError("S3 pagination did not advance")
        marker = next_marker


def build_plan(http: HTTP, symbols: list[str], inventory_sha: str) -> dict[str, Any]:
    """List BOTH complete directories for the same pinned symbols before fetch."""
    all_rows: list[Archive] = []
    unresolved: list[dict[str, Any]] = []
    for symbol in symbols:
        for period in ("monthly", "daily"):
            prefix = f"data/futures/um/{period}/aggTrades/{symbol}/"
            for row in list_prefix(http, prefix):
                try:
                    all_rows.append(archive(row, symbols))
                except RefusedError as exc:
                    # Preserve and classify actual noncanonical ZIPs; do not let
                    # one export artifact hide the rest of the listing or its size.
                    unresolved.append(noncanonical_zip(row, str(exc)))
    monthly = {(row.key.split("/")[5], row.month) for row in all_rows if row.kind == "monthly"}
    chosen = [
        row
        for row in all_rows
        if row.kind == "monthly"
        or row.kind in ARTIFACT_KINDS
        or (row.key.split("/")[5], row.month) not in monthly
    ]
    chosen.sort(key=lambda row: row.key)
    rows = [row.identity() for row in chosen]
    return {
        "owner": OWNER,
        "inventory_sha256": inventory_sha,
        "listed_at_ms": utc_ms(),
        "listed_files": len(all_rows) + len(unresolved),
        "listed_bytes": sum(row.size for row in all_rows) + sum(row["size"] for row in unresolved),
        "selected_files": len(rows),
        "selected_bytes": sum(row.size for row in chosen),
        "per_symbol_bytes": {
            symbol: sum(row.size for row in chosen if row.key.split("/")[5] == symbol)
            for symbol in symbols
        },
        "rows_sha256": hashlib.sha256(canonical(rows)).hexdigest(),
        "rows": rows,
        "artifacts": artifact_rows(chosen),
        "artifact_bytes": sum(row.size for row in chosen if row.kind in ARTIFACT_KINDS),
        "unresolved": unresolved,
        "unresolved_bytes": sum(row["size"] for row in unresolved),
        "unresolved_sha256": hashlib.sha256(canonical(unresolved)).hexdigest(),
    }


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


def plan_rows(
    plan: dict[str, Any], symbols: list[str], inventory_sha: str, *, allow_unresolved: bool = False
) -> list[Archive]:
    rows = plan.get("rows")
    if plan.get("owner") != OWNER or plan.get("inventory_sha256") != inventory_sha:
        raise RefusedError("plan does not belong to the SAME pinned inventory")
    if "unresolved" in plan:
        unresolved = plan["unresolved"]
        if (
            not isinstance(unresolved, list)
            or plan.get("unresolved_sha256") != hashlib.sha256(canonical(unresolved)).hexdigest()
        ):
            raise RefusedError("noncanonical archive classification digest differs")
        if unresolved and not allow_unresolved:
            raise RefusedError(
                "noncanonical ZIP coverage unresolved; inspect saved complete listing; "
                "nothing silently excluded"
            )
    if (
        not isinstance(rows, list)
        or plan.get("rows_sha256") != hashlib.sha256(canonical(rows)).hexdigest()
    ):
        raise RefusedError("archive plan rows differ from durable digest")
    parsed = [archive(row, symbols) for row in rows]
    if len({row.key for row in parsed}) != len(parsed):
        raise RefusedError("duplicate archive plan key")
    if plan.get("selected_files") != len(parsed) or plan.get("selected_bytes") != sum(
        row.size for row in parsed
    ):
        raise RefusedError("archive plan totals differ")
    artifacts = artifact_rows(parsed)
    if plan.get("artifacts", []) != artifacts or plan.get("artifact_bytes", 0) != sum(
        row["size"] for row in artifacts
    ):
        raise RefusedError("archive artifact classification differs from selected source keys")
    return parsed


def reclassify_plan(plan: dict[str, Any], symbols: list[str], inventory_sha: str) -> dict[str, Any]:
    """Reuse a completed listing; promote only newly understood raw artifacts."""
    rows = plan_rows(plan, symbols, inventory_sha, allow_unresolved=True)
    remaining = []
    promoted = 0
    for raw in plan.get("unresolved", []):
        try:
            row = archive(raw, symbols)
        except RefusedError:
            remaining.append(raw)
            continue
        if row.kind not in ARTIFACT_KINDS:
            remaining.append(raw)
            continue
        if any(previous.key == row.key for previous in rows):
            raise RefusedError("cached unresolved artifact duplicates a selected key")
        rows.append(row)
        promoted += 1
    if not promoted:
        return plan
    rows.sort(key=lambda row: row.key)
    identities = [row.identity() for row in rows]
    updated = {
        **plan,
        "rows": identities,
        "rows_sha256": hashlib.sha256(canonical(identities)).hexdigest(),
        "selected_files": len(rows),
        "selected_bytes": sum(row.size for row in rows),
        "per_symbol_bytes": {
            symbol: sum(row.size for row in rows if row.key.split("/")[5] == symbol)
            for symbol in symbols
        },
        "artifacts": artifact_rows(rows),
        "artifact_bytes": sum(row.size for row in rows if row.kind in ARTIFACT_KINDS),
        "unresolved": remaining,
        "unresolved_bytes": sum(row["size"] for row in remaining),
        "unresolved_sha256": hashlib.sha256(canonical(remaining)).hexdigest(),
        "reclassified_at_ms": utc_ms(),
        "reclassified_from_sha256": hashlib.sha256(canonical(plan)).hexdigest(),
    }
    plan_rows(updated, symbols, inventory_sha, allow_unresolved=True)
    return updated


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
    return path.with_name(path.name + ".public-history.ok.json")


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
    fields = http.small(url + ".CHECKSUM").decode("ascii").split()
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


def remaining_bytes(root: Path, rows: list[Archive]) -> int:
    needed = 0
    for row in rows:
        path = destination(root, row)
        if path.exists():
            if path.stat().st_size != row.size:
                raise RefusedError(f"existing immutable archive size differs, preserved: {path}")
            continue
        part = path.with_name(path.name + ".public-history.part")
        size = part.stat().st_size if part.exists() and partial_state(part).exists() else 0
        needed += max(0, row.size - size)
    return needed


class Downloader:
    def __init__(self, http: HTTP, root: Path, *, bytes_per_second: int = 0) -> None:
        if bytes_per_second < 0:
            raise ValueError("nonnegative download byte rate required; zero is unlimited")
        self.http = http
        self.root = root
        self.bytes_per_second = bytes_per_second

    def fetch(self, row: Archive) -> str:
        heavy_allowed()
        path = destination(self.root, row)
        if unchanged(path, row):
            part = path.with_name(path.name + ".public-history.part")
            if partial_state(part).exists():
                self.cleanup_partial(path, row, read_json(mark_path(path))["sha256"])
            return "unchanged"
        sha = expected_sha(self.http, row)
        if path.exists():
            self.verify(path, row, sha)
            self.cleanup_partial(path, row, sha)
            return "rechecked"
        mkdir(path.parent)
        part = path.with_name(path.name + ".public-history.part")
        digest, offset = resume(part, row, sha)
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
        # Linking instead of replacing keeps existing user history immutable on a race.
        os.link(part, path)
        fsync_dir(path.parent)
        part.unlink()
        partial_state(part).unlink()
        fsync_dir(path.parent)
        self.verify(path, row, sha, zip_verified=True)
        return "downloaded"

    def cleanup_partial(self, path: Path, row: Archive, sha: str) -> None:
        part = path.with_name(path.name + ".public-history.part")
        if part.is_symlink() or not partial_state(part).exists():
            return
        state = read_json(partial_state(part))
        if (
            state.get("owner") == OWNER
            and state.get("archive") == row.identity()
            and state.get("sha256") == sha
            and (not part.exists() or part.samefile(path))
        ):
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
            started = monotonic_s()
            chunk = response.read(min(CHUNK, row.size - offset))
            if not chunk:
                raise RefusedError("HTTP body ended before listed expected size; partial preserved")
            if len(chunk) > row.size - offset:
                raise RefusedError("HTTP body exceeds listed expected size")
            capacity(self.root, len(chunk))
            handle.write(chunk)
            handle.flush()
            os.fsync(handle.fileno())
            digest.update(chunk)
            offset += len(chunk)
            checkpoint(part, row, sha, digest, offset)
            if self.bytes_per_second:
                wait(max(0.0, len(chunk) / self.bytes_per_second - (monotonic_s() - started)))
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

    def verify(
        self, path: Path, row: Archive, sha: str, *, mark: bool = True, zip_verified: bool = False
    ) -> None:
        before = fingerprint(path)
        barrier = verification_barrier(path, before)
        if path.stat().st_size != row.size or file_sha(path) != sha:
            raise RefusedError(f"official SHA256/size mismatch; existing bytes preserved: {path}")
        if not zip_verified:
            verify_zip(path)
        if fingerprint(path) != before:
            raise RefusedError("archive changed during verification")
        if mark:
            self.mark(path, row, sha, barrier)


def dvol_interval(resolution: str) -> int:
    if resolution not in {"1", "60", "3600", "43200", "1D"}:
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


class DVOL:
    """Finest free candles; official continuation is the NEXT end_timestamp."""

    def __init__(self, http: HTTP, root: Path, state: Path, *, resolution: str = "1") -> None:
        if resolution not in {"1", "60", "3600", "43200", "1D"}:
            raise ValueError("unsupported official DVOL resolution")
        self.http, self.root, self.state, self.resolution = http, root, state, resolution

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
        publish(path, canonical(estimate))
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

    def check_state(self, state: dict[str, Any], currency: str) -> None:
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
        if "last_page" in state:
            path = Path(state["last_page"])
            if not path.resolve().is_relative_to(
                (self.root / "public-dvol" / currency / self.resolution).resolve()
            ):
                raise RefusedError("DVOL checkpoint page escaped archive")
            if not path.is_file() or path.is_symlink():
                raise RefusedError("DVOL committed page missing or symlinked")
            if state.get("last_page_stat") != fingerprint(path):
                body = path.read_bytes()
                gzip.decompress(body)
                if hashlib.sha256(body).hexdigest() != state.get("last_page_sha256"):
                    raise RefusedError("DVOL committed page changed; fully checked and preserved")
                state["last_page_stat"] = fingerprint(path)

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
        publish(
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

    def ensure_tail(self, currency: str, state: dict[str, Any]) -> None:
        if self.tail_path(currency).exists() or "last_page" not in state:
            return
        # Migrate the original as-of checkpoint from its FIRST (latest) page,
        # never its last backwards page or an assumed request-time frontier.
        start, target = uint(state["start"]), uint(state["target"])
        first = self.root / "public-dvol" / currency / self.resolution / f"{start}-{target}.json.gz"
        legacy = False
        try:
            stored = obj(json.loads(gzip.decompress(first.read_bytes())))
        except FileNotFoundError:
            start, target, stored = self.legacy_previous_first(currency, state)
            legacy = True
        params = obj(stored.get("request"))
        if params != {
            "currency": currency,
            "start_timestamp": start,
            "end_timestamp": target,
            "resolution": self.resolution,
        }:
            raise RefusedError("DVOL first-page migration request differs")
        rows, _ = validate_dvol(stored.get("response"), start, target, resolution=self.resolution)
        if legacy:
            checkpoint = self.state / f"dvol-{currency}-{self.resolution}.json"
            original = checkpoint.read_bytes()
            digest = hashlib.sha256(original).hexdigest()
            publish(
                self.state / f"dvol-{currency}-{self.resolution}-legacy-{digest}.json", original
            )
        self.seed_tail(currency, target, rows)

    def legacy_previous_first(
        self, currency: str, state: dict[str, Any]
    ) -> tuple[int, int, dict[str, Any]]:
        """Recover 5d's published new interval before its first response validated."""
        start, target = uint(state["start"]), uint(state["target"])
        if not start or state["complete"] is not False or uint(state["next_end"]) != target:
            raise RefusedError("missing first page is not an old pre-first catchup checkpoint")
        last = Path(state["last_page"])
        stored = obj(json.loads(gzip.decompress(last.read_bytes())))
        request = obj(stored.get("request"))
        old_start, old_end = (
            uint(request.get("start_timestamp")),
            uint(request.get("end_timestamp")),
        )
        if (
            request.get("currency") != currency
            or request.get("resolution") != self.resolution
            or not old_start <= old_end < start
        ):
            raise RefusedError("legacy retained page does not belong to the preceding interval")
        _, cursor = validate_dvol(
            stored.get("response"), old_start, old_end, resolution=self.resolution
        )
        if cursor is not None:
            raise RefusedError("legacy retained interval was not exhausted")
        old_target = start - 1  # Exact old writer: new start = completed target + 1.
        first = (
            self.root
            / "public-dvol"
            / currency
            / self.resolution
            / f"{old_start}-{old_target}.json.gz"
        )
        if first != last:
            stored = obj(json.loads(gzip.decompress(first.read_bytes())))
        return old_start, old_target, stored

    def page(
        self, path: Path, params: dict[str, Any], *, sample: bool = False
    ) -> tuple[bytes, list[list[Any]], int | None]:
        if path.exists():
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
        capacity(self.root, len(body) if not path.exists() else 0)
        heavy_allowed()
        publish(path, body)
        return body, rows, next_end

    @staticmethod
    def commit_page(
        state: dict[str, Any], path: Path, body: bytes, rows: list[list[Any]], next_end: int | None
    ) -> None:
        state.update(
            next_end=next_end,
            complete=next_end is None,
            last_page=str(path),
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
        if main:
            self.check_state(main, currency)
            self.ensure_tail(currency, main)
        pages = 0
        if self.tail_path(currency).exists():
            budget = self.tail_budget(main, max_pages, checkpoint_path)
            if budget is None or budget > 0:
                pages = self.sync_tail(currency, end, max_pages=budget)
        remaining = None if max_pages is None else max_pages - pages
        if (remaining is None or remaining > 0) and not main.get("complete"):
            pages += self.backfill(currency, end, max_pages=remaining)
        return pages

    @staticmethod
    def tail_budget(main: dict[str, Any], max_pages: int | None, path: Path) -> int | None:
        if main.get("complete") or max_pages is None:
            return max_pages
        if max_pages == 1:
            tail_turn = main.get("next_budget_phase", "tail") == "tail"
            main["next_budget_phase"] = "backfill" if tail_turn else "tail"
            publish(path, canonical(main), replace=True)
            return int(tail_turn)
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
        publish(checkpoint_path, canonical(state), replace=True)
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
            publish(checkpoint_path, canonical(state), replace=True)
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
        publish(path, canonical(state), replace=True)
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
            publish(path, canonical(state), replace=True)
            pages += 1
        return pages

    def current(self, currency: str, end: int) -> bool:
        main_path = self.state / f"dvol-{currency}-{self.resolution}.json"
        if not main_path.exists() or not self.tail_path(currency).exists():
            return False
        main, tail = read_json(main_path), read_json(self.tail_path(currency))
        return bool(main["complete"] and tail["complete"] and uint(tail["target"]) >= end)


def report(state: Path, **fields: object) -> None:
    publish(
        state / "status.json",
        canonical({"owner": OWNER, "at_ms": utc_ms(), **fields}),
        replace=True,
    )


def load_plan(
    args: argparse.Namespace, http: HTTP, state: Path, symbols: list[str], inventory_sha: str
) -> tuple[dict[str, Any], list[Archive], str]:
    path = state / "aggTrades-plan.json"
    try:
        original = path.read_bytes()
    except FileNotFoundError:
        seed = getattr(args, "initial_plan", None)
        if seed is not None:
            seeded = reclassify_plan(read_json(Path(seed)), symbols, inventory_sha)
            plan_rows(seeded, symbols, inventory_sha)
            original = canonical(seeded)
            publish(path, original)
        elif args.command == "fetch":
            raise RefusedError("list actual archive sizes before fetch") from None
        else:
            original = canonical(build_plan(http, symbols, inventory_sha))
            publish(path, original, replace=True)
    plan = obj(json.loads(original))
    reclassified = reclassify_plan(plan, symbols, inventory_sha)
    if reclassified is not plan:
        digest = hashlib.sha256(original).hexdigest()
        publish(state / f"aggTrades-plan-before-classification-{digest}.json", original)
        publish(path, canonical(reclassified), replace=True)
        plan = reclassified
    complete_path = state / "aggTrades-complete.json"
    complete = read_json(complete_path) if complete_path.exists() else {}
    digest = hashlib.sha256(canonical(plan)).hexdigest()
    age = utc_ms() - uint(plan.get("listed_at_ms"))
    if args.command == "loop" and complete.get("plan_sha256") == digest and age >= DAY_MS:
        plan = build_plan(http, symbols, inventory_sha)
        publish(path, canonical(plan), replace=True)
        digest = hashlib.sha256(canonical(plan)).hexdigest()
    return plan, plan_rows(plan, symbols, inventory_sha), digest


@contextlib.contextmanager
def mirror_lease(root: Path) -> Iterator[None]:
    """Share the actual existing mirror.py archive-write lock, not just our lock."""
    with (root / ".lock").open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise PausedError("existing archive mirror owns root/.lock; history waits") from exc
        yield


def fetch_batch(
    args: argparse.Namespace, http: HTTP, root: Path, state: Path, rows: list[Archive], digest: str
) -> bool:
    return fetch_owned_batch(args, http, root, state, rows, digest)


def fetch_owned_batch(
    args: argparse.Namespace, http: HTTP, root: Path, state: Path, rows: list[Archive], digest: str
) -> bool:
    downloader = Downloader(http, root, bytes_per_second=args.bytes_per_second)
    downloaded = 0
    batch_files = ZIP_BATCH_FILES if args.bytes_per_second == 0 else 1
    for index, row in enumerate(rows):
        with mirror_lease(root):
            if (
                args.command == "loop"
                and downloaded >= batch_files
                and not unchanged(destination(root, row), row)
            ):
                return False
            outcome = downloader.fetch(row)
        downloaded += outcome == "downloaded"
        if outcome != "unchanged" or index == len(rows) - 1:
            report(
                state,
                status="fetching",
                plan_sha256=digest,
                done=index + 1,
                files=len(rows),
                key=row.key,
                outcome=outcome,
            )
    publish(
        state / "aggTrades-complete.json",
        canonical({"plan_sha256": digest, "at_ms": utc_ms()}),
        replace=True,
    )
    return True


def dvol_batch(
    args: argparse.Namespace, http: HTTP, root: Path, state: Path, archive_remaining: int
) -> bool:
    dvol = DVOL(http, root, state, resolution=args.dvol_resolution)
    target = utc_ms()
    estimates = {currency: dvol.estimate(currency, target) for currency in ("BTC", "ETH")}
    needed = archive_remaining + sum(
        dvol.pending_estimate(currency, estimate) for currency, estimate in estimates.items()
    )
    space = capacity(root, needed)
    # Samples are durable separately; the health report stays small and readable.
    report(
        state,
        status="dvol-estimated",
        capacity=space,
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
        report(state, status="dvol", currency=currency)
        dvol.sync(currency, target, max_pages=25 if args.command == "loop" else None)
        complete = complete and dvol.current(currency, target)
    return complete


def cycle(
    args: argparse.Namespace,
    http: HTTP,
    root: Path,
    state: Path,
    symbols: list[str],
    inventory_sha: str,
) -> bool:
    heavy_allowed()
    if args.command == "dvol":
        return dvol_batch(args, http, root, state, 0)
    plan, rows, digest = load_plan(args, http, state, symbols, inventory_sha)
    remaining = remaining_bytes(root, rows)
    report(
        state,
        status="preflight",
        plan_sha256=digest,
        capacity=capacity(root, remaining),
        selected_bytes=plan["selected_bytes"],
        selected_files=len(rows),
    )
    dvol_complete = True
    if args.command == "loop":
        dvol_complete = dvol_batch(args, http, root, state, remaining)
    return fetch_batch(args, http, root, state, rows, digest) and dvol_complete


def run_loop(
    args: argparse.Namespace,
    http: HTTP,
    root: Path,
    state: Path,
    symbols: list[str],
    inventory_sha: str,
) -> None:
    while not STOP.is_set():
        try:
            complete = cycle(args, http, root, state, symbols, inventory_sha)
            phase = "asof-pass-complete" if complete else "continuing"
            if args.command == "fetch" and complete:
                phase = "complete"
            tails = {}
            for currency in ("BTC", "ETH"):
                path = state / f"dvol-{currency}-{args.dvol_resolution}-tail.json"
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
            report(state, status=phase, dvol_tails=tails)
            if args.command != "loop":
                return
            if complete:
                wait(3600)
        except PausedError as exc:
            report(state, status="paused", reason=str(exc))
            if STOP.is_set() or args.command != "loop":
                return
            wait(60)
        except (RefusedError, OSError, ValueError, ET.ParseError, HTTPException) as exc:
            report(state, status="refused", reason=str(exc))
            LOG.exception("history preserved")
            if args.command != "loop":
                raise
            wait(600)


def execute(args: argparse.Namespace, http: HTTP) -> None:
    root = Path(args.root)
    state = root / "manifests" / "public-history"
    symbols, inventory_sha = inventory(Path(args.inventory))
    if args.command == "check-plan":
        seed = getattr(args, "initial_plan", None)
        if seed is None:
            raise RefusedError("--initial-plan is required for check-plan")
        plan = read_json(Path(seed))
        rows = plan_rows(plan, symbols, inventory_sha)
        print(
            canonical(
                {"status": "validated-plan", "files": len(rows), "bytes": plan["selected_bytes"]}
            ).decode()
        )
        return
    mkdir(root)
    mkdir(state)
    with (state / "history.lock").open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RefusedError("another history owner holds this archive lock") from exc
        if args.command == "list":
            plan = build_plan(http, symbols, inventory_sha)
            publish(state / "aggTrades-plan.json", canonical(plan), replace=True)
            rows = plan_rows(plan, symbols, inventory_sha, allow_unresolved=True)
            report(
                state,
                status="listed-unresolved" if plan["unresolved"] else "listed",
                plan=plan,
                capacity=capacity(root, remaining_bytes(root, rows) + plan["unresolved_bytes"]),
            )
            return
        run_loop(args, http, root, state, symbols, inventory_sha)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("list", "fetch", "dvol", "loop", "check-plan"))
    parser.add_argument(
        "--inventory", required=True, help="SAME pinned50 market-symbols.json as live recorder"
    )
    parser.add_argument("--root", default="/data/archive")
    parser.add_argument(
        "--initial-plan",
        type=Path,
        help="validated immutable seed, adopted only when the working plan is absent",
    )
    parser.add_argument(
        "--bytes-per-second",
        type=int,
        default=0,
        help="serial ZIP byte rate; default 0 is unlimited",
    )
    parser.add_argument(
        "--dvol-resolution", choices=("1", "60", "3600", "43200", "1D"), default="1"
    )
    args = parser.parse_args()
    if args.bytes_per_second < 0:
        parser.error("--bytes-per-second must be nonnegative; zero is unlimited")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    def stop(_number: int, _frame: object) -> None:
        STOP.set()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        execute(args, PublicHTTP())
    except PausedError:
        return 0
    except (RefusedError, OSError, ValueError, ET.ParseError, HTTPException):
        LOG.exception("history stopped without deleting data")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
