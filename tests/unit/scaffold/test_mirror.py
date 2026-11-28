"""Tests of deploy/router/mirror.py (HISTORY-DESIGN 1.4). Linux legs only.

Ported from the router's own tests of 2026-10-16 (.cache/archive/tests/test_mirror.py and
test_stage2.py) against a fake data.binance.vision and a fake public fapi in memory (no network),
without the first-version summary/mark, top-30, crash-day and aggTrades tests the design drops.
Added: the five-dataset allow-list (no cm, aggTrades or other dataset row is ever listed or
fetched), the crypto scope, drop_daily's scope, the history guard (each check failing alone writes
and deletes nothing), the floor, the run-dir locks, check and --help, the loop's wait for the disk
and the pass record. The guard runs for real: the test builds a disk UUID whose ext4 fsid rule (low
8 bytes XOR high 8 bytes, little-endian) equals statvfs(tmp).f_fsid, as test_history_guard.py does.
"""

from __future__ import annotations

import ast
import calendar
import contextlib
import datetime as dt
import email.message
import fcntl
import hashlib
import io
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, NoReturn

import pytest
from deploy.router import history_move, mirror

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[3]
LM1 = "2026-09-01T03:00:00.000Z"
LM2 = "2026-10-05T03:00:00.000Z"
UM = "data/futures/um/"
CJK = "币安人生USDT"  # a perpetual Binance lists under its Chinese name (seen 2026-10-16)
TODAY = dt.date(2026, 10, 16)  # stage 2 window 2025-10 .. 2026-09
EXCHANGE_INFO = "/fapi/v1/exchangeInfo"
TICKER = "/fapi/v1/ticker/24hr"
HIGH = 0x0123456789ABCDEF
FIXED_MS = 1_800_000_000_123
NOW_S = float(calendar.timegm((2026, 11, 2, 9, 0, 0)))


def monthly(
    symbol: str = "BTCUSDT", month: str = "2026-09", dataset: str = "klines", venue: str = "um"
) -> str:
    return f"data/futures/{venue}/monthly/{dataset}/{symbol}/1m/{symbol}-1m-{month}.zip"


def daily(
    symbol: str = "BTCUSDT", day: str = "2026-09-01", dataset: str = "klines", venue: str = "um"
) -> str:
    return f"data/futures/{venue}/daily/{dataset}/{symbol}/1m/{symbol}-1m-{day}.zip"


def agg_m(symbol: str, month: str) -> str:
    return f"{UM}monthly/aggTrades/{symbol}/{symbol}-aggTrades-{month}.zip"


def agg_d(symbol: str, day: str) -> str:
    return f"{UM}daily/aggTrades/{symbol}/{symbol}-aggTrades-{day}.zip"


def metrics(symbol: str, day: str) -> str:
    return f"{UM}daily/metrics/{symbol}/{symbol}-metrics-{day}.zip"


def depth(symbol: str, day: str) -> str:
    return f"{UM}daily/bookDepth/{symbol}/{symbol}-bookDepth-{day}.zip"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def gmtime_at(*when: int) -> time.struct_time:
    return time.gmtime(calendar.timegm((*when, 0)))


def universe() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """exchangeInfo and ticker/24hr: S00USDT..S94USDT with volumes 1..95 million, the CJK
    perpetual on top (200 million), and rows the selection must leave out although their volumes
    are the largest (a TradFi perpetual, a settling one, a dated one, a BTC-quoted one, a bad
    name, a zero volume, a symbol without a ticker and a ticker without a symbol)."""
    symbols: list[dict[str, Any]] = [
        {"symbol": f"S{i:02d}USDT", "status": "TRADING", "contractType": "PERPETUAL"}
        | {"quoteAsset": "USDT"}
        for i in range(95)
    ]
    tickers: list[dict[str, Any]] = [
        {
            "symbol": f"S{i:02d}USDT",
            "quoteVolume": f"{i + 1}000000.5",
            "closeTime": 1792100000000 + i,
        }
        for i in range(95)
    ]
    symbols.append(
        {"symbol": CJK, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"}
    )
    tickers.append({"symbol": CJK, "quoteVolume": "200000000", "closeTime": 1792100000500})
    for symbol, status, contract, quote in (
        ("TSLAUSDT", "TRADING", "TRADIFI_PERPETUAL", "USDT"),
        ("GONEUSDT", "SETTLING", "PERPETUAL", "USDT"),
        ("BTCUSDT_261225", "TRADING", "CURRENT_QUARTER", "USDT"),
        ("ETHBTC", "TRADING", "PERPETUAL", "BTC"),
        ("badusdt", "TRADING", "PERPETUAL", "USDT"),
    ):
        symbols.append(
            {"symbol": symbol, "status": status, "contractType": contract, "quoteAsset": quote}
        )
        tickers.append(
            {"symbol": symbol, "quoteVolume": "9000000000000", "closeTime": 1792100000000}
        )
    symbols.append(
        {
            "symbol": "ZEROUSDT",
            "status": "TRADING",
            "contractType": "PERPETUAL",
            "quoteAsset": "USDT",
        }
    )
    tickers.append({"symbol": "ZEROUSDT", "quoteVolume": "0", "closeTime": 1792100000000})
    symbols.append(
        {"symbol": "NOTICKUSDT", "status": "TRADING", "contractType": "PERPETUAL"}
        | {"quoteAsset": "USDT"}
    )
    tickers.append(
        {"symbol": "GHOSTUSDT", "quoteVolume": "9000000000000", "closeTime": 1792100000000}
    )
    return {"serverTime": 1792100001000, "symbols": symbols}, tickers


LOW = [f"S{i:02d}USDT" for i in (1, 4, 8, 11, 14, 17, 20, 24, 27, 30)]
MID = [f"S{i + 32:02d}USDT" for i in (1, 4, 8, 11, 14, 17, 20, 24, 27, 30)]
TOP3 = [f"S{i + 64:02d}USDT" for i in (1, 4, 8, 11, 14, 17, 20, 24, 27, 30)]


class EndLoop(BaseException):
    """Raised by the scripted pause to leave the endless loop under test."""


class FakeNet:
    """The S3 listing and the download host of data.binance.vision and the public fapi, in
    memory. on_get(path) runs before each data-host download is answered."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.checksums: dict[str, bytes | int] = {}
        self.served: dict[str, bytes] = {}
        self.gets: list[str] = []
        self.listed: list[str] = []
        self.fapi_gets: list[str] = []
        self.errors: list[urllib.error.HTTPError] = []
        info, tickers = universe()
        # a body, an HTTP status, or a list of them answered in turn (the last one then stays)
        self.fapi: dict[str, bytes | int | list[bytes | int]] = {
            EXCHANGE_INFO: json.dumps(info).encode(),
            TICKER: json.dumps(tickers).encode(),
        }
        self.on_get: Callable[[str], None] | None = None

    def publish(
        self, key: str, data: bytes, lm: str = LM1, checksum: bytes | int | None = None
    ) -> None:
        """A published file and its .CHECKSUM (checksum: another body or an HTTP status)."""
        self.objects[key] = (data, lm)
        name = key.rsplit("/", 1)[-1]
        self.checksums[key] = f"{sha(data)}  {name}\n".encode() if checksum is None else checksum

    def zip_gets(self, key: str) -> int:
        return self.gets.count(mirror.url_of(key))

    def fail(self, url: str, code: int) -> NoReturn:
        error = urllib.error.HTTPError(url, code, "fake", email.message.Message(), io.BytesIO())
        self.errors.append(error)
        raise error

    def urlopen(self, req: urllib.request.Request, timeout: float | None = None) -> io.BytesIO:
        del timeout
        url = req.full_url
        assert url.isascii(), url  # http.client sends no other request line
        if url.startswith(mirror.FAPI_URL):
            path = url.removeprefix(mirror.FAPI_URL)
            self.fapi_gets.append(path)
            answer = self.fapi.get(path, 404)
            if isinstance(answer, list):
                answer = answer.pop(0) if len(answer) > 1 else answer[0]
            if isinstance(answer, int):
                self.fail(url, answer)
            return io.BytesIO(answer)
        self.gets.append(url)
        path = urllib.parse.unquote(url.removeprefix(mirror.GET_URL))
        if path.endswith(".CHECKSUM"):
            body: bytes | int = self.checksums.get(path.removesuffix(".CHECKSUM"), 404)
        else:
            if self.on_get is not None:
                self.on_get(path)
            body = self.served.get(path, self.objects[path][0] if path in self.objects else 404)
        if isinstance(body, int):
            self.fail(url, body)
        return io.BytesIO(body)

    def s3_list(
        self, prefix: str, delimiter: str = "/", start_after: str = ""
    ) -> tuple[list[str], list[tuple[str, int, str]]]:
        self.listed.append(prefix)
        keys: dict[str, tuple[int, str]] = {}
        for key, (data, lm) in self.objects.items():
            keys[key] = (len(data), lm)
            body = self.checksums.get(key)
            if isinstance(body, bytes):
                keys[key + ".CHECKSUM"] = (len(body), lm)
        prefixes: set[str] = set()
        objects: list[tuple[str, int, str]] = []
        for key, (size, lm) in keys.items():
            if key.startswith(prefix) and key > start_after:
                rest = key[len(prefix) :]
                if delimiter in rest:
                    prefixes.add(prefix + rest.split(delimiter)[0] + delimiter)
                else:
                    objects.append((key, size, lm))
        return sorted(prefixes), sorted(objects)


@dataclass
class Pauses:
    """mirror.pause in a test: records every wait. With a script, the n-th call runs script[n]
    (None: nothing) and a call beyond the script ends the loop under test."""

    script: list[Callable[[], None] | None] | None = None
    waits: list[float] = field(default_factory=list)

    def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)
        if self.script is None:
            return
        if len(self.waits) > len(self.script):
            raise EndLoop
        action = self.script[len(self.waits) - 1]
        if action is not None:
            action()


def uuid_for(fsid: int) -> str:
    """A UUID whose ext4 fsid (low 8 bytes XOR high 8 bytes, little-endian) is fsid."""
    raw = (fsid ^ HIGH).to_bytes(8, "little") + HIGH.to_bytes(8, "little")
    text = raw.hex()
    return f"{text[:8]}-{text[8:12]}-{text[12:16]}-{text[16:20]}-{text[20:]}"


@dataclass
class Disk:
    """A history disk on the test filesystem (mount, initialised root, receipt), the NVMe run dir
    (not created) and the config file."""

    base: Path
    mount: Path
    root: Path
    run: Path
    config: Path
    cfg: dict[str, Any]

    def write_config(self) -> None:
        self.config.write_text(json.dumps(self.cfg), encoding="utf-8")

    def receipt(self, **fields: object) -> None:
        folder = self.root / "manifests" / "move"
        folder.mkdir(parents=True, exist_ok=True)
        body = {
            "status": "complete",
            "root": str(self.root),
            "disk_uuid": self.cfg["disk"]["uuid"],
            "completed_ms": 0,  # the move completed before every period these tests land
        }
        (folder / "receipt.json").write_text(json.dumps(body | fields), encoding="utf-8")

    def args(self, *command: str) -> list[str]:
        return [*command, "--config", str(self.config), "--run-dir", str(self.run)]

    def manifests(self) -> Path:
        return self.root / "manifests"

    def put(self, key: str, data: bytes = b"x", mark: str | None = None) -> Path:
        """A file already held on the root, with an optional .ok mark text."""
        dest = self.root / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        if mark is not None:
            dest.with_name(dest.name + ".ok").write_text(mark, encoding="utf-8")
        return dest

    def write_manifest(
        self,
        rows: list[tuple[str, int, str]],
        stage: str = "1",
        summary: dict[str, Any] | None = None,
    ) -> None:
        """A manifest and a matching summary written directly (as an older version wrote it)."""
        self.manifests().mkdir(parents=True, exist_ok=True)
        data = mirror.rows_text(rows)
        (self.manifests() / f"stage{stage}.tsv").write_bytes(data)
        if summary is None:
            summary = {"stage": stage, "rows": len(rows), "files": len(rows), "sha256": sha(data)}
        (self.manifests() / f"stage{stage}.summary.json").write_text(
            json.dumps(summary), encoding="utf-8"
        )

    def summary(self, stage: str) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads(
            (self.manifests() / f"stage{stage}.summary.json").read_text(encoding="utf-8")
        )
        return loaded


def make_disk(tmp_path: Path) -> Disk:
    base = tmp_path.resolve()
    mount = base / "history"
    mount.mkdir()
    mount.chmod(0o755)
    root = mount / "archive"
    root.mkdir()
    root.chmod(0o755)
    uuid = uuid_for(os.statvfs(mount).f_fsid)
    (mount / ".trader-history-disk").write_text(uuid + "\n", encoding="utf-8")
    cfg: dict[str, Any] = {
        "schema": 1,
        "root": str(root),
        "run_dir": str(base / "run"),
        "disk": {
            "mount": str(mount),
            "marker": ".trader-history-disk",
            "uuid": uuid,
            "min_bytes": 1,
            "separate_from": ["/proc"],
        },
        "floor": {"share": 0, "extra_bytes": 1000},
        "trades": {venue: {"from": "earliest"} for venue in ("binance", "bybit", "okx", "kraken")},
        "venues": {venue: {"enabled": True} for venue in ("bybit", "okx", "kraken")},
        "mbit": {"archive": 0, "venues": 0, "mirror": 0},
        "rolling": {"forecast_days": 60, "growth_window_days": 30, "full_margin_bytes": 20 * 10**9},
    }
    disk = Disk(base, mount, root, base / "run", base / "history.json", cfg)
    disk.write_config()
    disk.receipt()
    return disk


def tree(folder: Path) -> list[tuple[str, int, int]]:
    """(relative path, mode, size) of everything below folder, symlinks not followed."""
    return sorted(
        (str(path.relative_to(folder)), path.lstat().st_mode, path.lstat().st_size)
        for path in folder.rglob("*")
    )


@pytest.fixture
def disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Disk:
    """The configured history disk; every module global main() may change is restored."""
    made = make_disk(tmp_path)
    monkeypatch.setattr(mirror, "ROOT", made.root)
    monkeypatch.setattr(mirror, "CFG", made.cfg)
    monkeypatch.setattr(mirror, "RATE_BYTES_S", 0.0)
    monkeypatch.setattr(mirror, "wall_ms", lambda: FIXED_MS)
    monkeypatch.setattr(mirror, "wall_s", lambda: NOW_S)
    monkeypatch.setattr(mirror, "GROWTH", None)  # the growth counters of this test's root only
    monkeypatch.setattr(logging, "basicConfig", lambda **_kwargs: None)
    return made


@pytest.fixture
def pauses(monkeypatch: pytest.MonkeyPatch) -> Pauses:
    recorder = Pauses()
    monkeypatch.setattr(mirror, "pause", recorder)
    return recorder


@pytest.fixture
def net(monkeypatch: pytest.MonkeyPatch, pauses: Pauses) -> Iterator[FakeNet]:
    del pauses  # retries back off through the recorder, never a real sleep
    fake = FakeNet()
    monkeypatch.setattr(mirror, "s3_list", fake.s3_list)
    monkeypatch.setattr(urllib.request, "urlopen", fake.urlopen)
    yield fake
    for error in fake.errors:
        error.close()


@pytest.fixture
def mirror_log(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    caplog.set_level(logging.INFO, logger="mirror")
    return caplog


def messages(caplog: pytest.LogCaptureFixture, level: int) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "mirror" and r.levelno == level]


# ---------------------------------------------------------------- manifests: LA-1 item b


def test_manifest_written_atomically_with_count_and_sha(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    net.publish(monthly("BTCUSDT"), b"zip 0")
    net.publish(monthly("ETHUSDT"), b"zip 1")
    net.publish(monthly("BTCUSD_PERP", venue="cm"), b"zip 2")
    synced: list[Path] = []
    real = mirror.fsync_dir

    def spy(folder: Path) -> None:
        synced.append(folder)
        real(folder)

    monkeypatch.setattr(mirror, "fsync_dir", spy)
    out = mirror.build_manifest("1")
    data = out.read_bytes()
    summary = disk.summary("1")
    assert summary["rows"] == 2  # the cm folder is never listed
    assert summary["sha256"] == sha(data)
    assert len(data.decode("utf-8").splitlines()) == 3
    assert [p.name for p in disk.manifests().iterdir() if p.name.endswith(".tmp")] == []
    assert synced == [disk.manifests()] * 2
    assert len(mirror.read_manifest("1")) == 2
    assert not any(prefix.startswith("data/futures/cm") for prefix in net.listed)


def test_fetch_refuses_a_manifest_with_an_extra_row(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"a")
    mirror.build_manifest("1")
    with (disk.manifests() / "stage1.tsv").open("a", encoding="utf-8") as handle:
        handle.write(f"{monthly('ETHUSDT')}\t1\t{LM1}\n")
    with pytest.raises(mirror.ManifestError):
        mirror.fetch("1")
    assert net.gets == []


def test_fetch_refuses_a_manifest_changed_in_place(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"a")
    mirror.build_manifest("1")
    path = disk.manifests() / "stage1.tsv"
    path.write_bytes(path.read_bytes().replace(b"2026-09-01T03", b"2026-09-01T04"))
    with pytest.raises(mirror.ManifestError):
        mirror.fetch("1")
    assert net.gets == []


def test_fetch_refuses_a_torn_manifest_or_a_missing_summary(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"a")
    mirror.build_manifest("1")
    path = disk.manifests() / "stage1.tsv"
    path.write_bytes(path.read_bytes()[:-5])
    with pytest.raises(mirror.ManifestError):
        mirror.fetch("1")
    mirror.build_manifest("1")
    (disk.manifests() / "stage1.summary.json").unlink()
    with pytest.raises(mirror.ManifestError):
        mirror.fetch("1")
    assert net.gets == []


def test_a_first_version_summary_without_sha256_is_refused(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"abc")
    disk.write_manifest([(monthly(), 3, LM1)], summary={"stage": "1", "files": 1, "bytes": 3})
    with pytest.raises(mirror.ManifestError):
        mirror.fetch("1")
    assert net.gets == []


# ---------------------------------------------------------------- complete and retry: items a, c


def test_fetch_resumes_from_the_existing_manifest_without_listing(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    for symbol in ("BTCUSDT", "ETHUSDT"):
        net.publish(monthly(symbol), symbol.encode())
    mirror.build_manifest("1")
    disk.put(monthly("BTCUSDT"), b"BTCUSDT", f"{sha(b'BTCUSDT')} {LM1}\n")

    def no_listing(*_args: object) -> NoReturn:
        raise AssertionError("re-listed")

    monkeypatch.setattr(mirror, "s3_list", no_listing)
    assert mirror.fetch("1") == {"skip": 1, "ok": 1}
    assert (disk.manifests() / "stage1.complete").exists()
    assert not (disk.manifests() / "stage1.retry").exists()


def test_complete_only_when_every_row_ok_and_failures_retried(disk: Disk, net: FakeNet) -> None:
    for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
        net.publish(monthly(symbol), symbol.encode(), lm=LM2)
    net.served[monthly("ETHUSDT")] = b"ETHUSDX"  # same size, wrong bytes
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"ok": 2, "failed": 1}
    assert not (disk.manifests() / "stage1.complete").exists()
    retry = (disk.manifests() / "stage1.retry").read_text(encoding="utf-8").splitlines()
    assert retry == [mirror.HEADER, f"{monthly('ETHUSDT')}\t7\t{LM2}"]
    assert not (disk.root / monthly("ETHUSDT")).exists()
    del net.served[monthly("ETHUSDT")]
    assert mirror.fetch("1") == {"skip": 2, "ok": 1}
    assert (disk.manifests() / "stage1.complete").exists()
    assert not (disk.manifests() / "stage1.retry").exists()


def test_retry_rows_of_a_listing_run_are_added_next_time(disk: Disk, net: FakeNet) -> None:
    old_day = daily(day="2026-08-31")
    net.publish(old_day, b"old day")
    net.served[old_day] = b"corrupt"
    assert mirror.fetch("daily", [(old_day, 7, LM1)]) == {"failed": 1}
    del net.served[old_day]
    assert mirror.fetch("daily", []) == {"ok": 1}  # the new listing no longer has that month
    assert (disk.root / old_day).read_bytes() == b"old day"
    assert not (disk.manifests() / "stagedaily.retry").exists()
    assert not (disk.manifests() / "stagedaily.complete").exists()


# ---------------------------------------------------------------- the .ok marks: item d


def test_mark_holds_sha_and_last_modified(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"data")
    mirror.build_manifest("1")
    mirror.fetch("1")
    mark = (disk.root / (monthly() + ".ok")).read_text(encoding="utf-8")
    assert mark == f"{sha(b'data')} {LM1}\n"


@pytest.mark.usefixtures("disk")
def test_same_last_modified_is_skipped_without_a_request(net: FakeNet) -> None:
    net.publish(monthly(), b"data")
    mirror.build_manifest("1")
    mirror.fetch("1")
    net.gets.clear()
    assert mirror.fetch("1") == {"skip": 1}
    assert net.gets == []


def test_newer_last_modified_is_fetched_and_verified_again(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"first")
    mirror.build_manifest("1")
    mirror.fetch("1")
    net.publish(monthly(), b"again", lm=LM2)  # re-published, same size
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"ok": 1}
    assert (disk.root / monthly()).read_bytes() == b"again"
    assert (disk.root / (monthly() + ".ok")).read_text(
        encoding="utf-8"
    ) == f"{sha(b'again')} {LM2}\n"
    assert net.zip_gets(monthly()) == 2


def test_a_failed_refetch_of_a_held_file_keeps_it_and_counts_a_held_refusal(
    disk: Disk, net: FakeNet
) -> None:
    net.publish(monthly(), b"first")
    mirror.build_manifest("1")
    mirror.fetch("1")
    net.publish(monthly(), b"again", lm=LM2)
    net.served[monthly()] = b"wrong"
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"failed": 1, "held_refused": 1}
    assert (disk.root / (monthly() + ".ok")).read_text(
        encoding="utf-8"
    ) == f"{sha(b'first')} {LM1}\n"
    assert monthly() in (disk.manifests() / "stage1.retry").read_text(encoding="utf-8")


def test_a_one_field_mark_of_the_first_version_is_fetched_again(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"data")
    mirror.build_manifest("1")
    disk.put(monthly(), b"data", sha(b"data") + "\n")
    assert mirror.fetch("1") == {"ok": 1}
    assert net.zip_gets(monthly()) == 1
    assert (disk.root / (monthly() + ".ok")).read_text(
        encoding="utf-8"
    ) == f"{sha(b'data')} {LM1}\n"


def test_a_no_checksum_mark_is_not_ok(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"data")
    mirror.build_manifest("1")
    disk.put(monthly(), b"data", sha(b"data") + " NO_CHECKSUM\n")
    assert mirror.fetch("1") == {"ok": 1}
    assert (disk.root / (monthly() + ".ok")).read_text(
        encoding="utf-8"
    ) == f"{sha(b'data')} {LM1}\n"


# ---------------------------------------------------------------- quarantine: item e


def test_missing_checksum_goes_to_quarantine(
    disk: Disk, net: FakeNet, mirror_log: pytest.LogCaptureFixture
) -> None:
    net.publish(monthly(), b"unverified", checksum=404)
    net.publish(monthly("ETHUSDT"), b"fine")
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"quarantine": 1, "ok": 1}
    dest = disk.root / monthly()
    assert not dest.exists()
    assert not dest.with_name(dest.name + ".ok").exists()
    assert dest.with_name(dest.name + ".quarantine").read_bytes() == b"unverified"
    reason = dest.with_name(dest.name + ".quarantine.reason").read_text(encoding="utf-8")
    assert "no .CHECKSUM (HTTP 404)" in reason
    assert f" last_modified={LM1} " in reason
    assert len(reason.splitlines()) == 1
    assert any("QUARANTINE" in line for line in messages(mirror_log, logging.ERROR))
    assert not (disk.manifests() / "stage1.complete").exists()
    assert monthly() in (disk.manifests() / "stage1.retry").read_text(encoding="utf-8")


def test_quarantine_is_kept_without_a_new_download_and_cleared_by_a_checksum(
    disk: Disk, net: FakeNet
) -> None:
    net.publish(monthly(), b"unverified", checksum=404)
    mirror.build_manifest("1")
    mirror.fetch("1")
    net.gets.clear()
    assert mirror.fetch("1") == {"quarantine": 1}
    assert net.zip_gets(monthly()) == 0
    net.publish(monthly(), b"unverified")  # the .CHECKSUM appears
    assert mirror.fetch("1") == {"ok": 1}
    dest = disk.root / monthly()
    assert dest.read_bytes() == b"unverified"
    assert not dest.with_name(dest.name + ".quarantine").exists()
    assert not dest.with_name(dest.name + ".quarantine.reason").exists()
    assert (disk.manifests() / "stage1.complete").exists()


def test_other_checksum_errors_fail_without_quarantine(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"data", checksum=403)
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"failed": 1}
    assert list(disk.root.rglob("*.quarantine")) == []


def test_every_http_error_answer_mirror_consumes_is_closed_there(disk: Disk, net: FakeNet) -> None:
    """An HTTPError holds its response: each one mirror consumes is closed where it is consumed (a
    missing .CHECKSUM that quarantines the file, a .CHECKSUM answered 500 and retried, a 403 that
    fails the file, a zip GET answered 404 and retried), not left to the garbage collector (which
    closes it later with a ResourceWarning)."""
    del disk
    unchecked, retried, refused, gone = (
        monthly(month=month) for month in ("2026-06", "2026-07", "2026-08", "2026-09")
    )
    net.publish(unchecked, b"u", checksum=404)
    net.publish(retried, b"r", checksum=500)
    net.publish(refused, b"f", checksum=403)
    net.publish(gone, b"g")
    del net.objects[gone]  # its .CHECKSUM answers, its zip GET is answered 404
    rows = [(key, 1, LM1) for key in (unchecked, retried, refused, gone)]
    assert mirror.fetch("daily", rows) == {"quarantine": 1, "failed": 3}
    assert len(net.errors) == 1 + 6 + 1 + 3
    assert all(error.closed for error in net.errors)


@pytest.mark.parametrize(
    "mark", [f"{sha(b'first')} {LM1}\n", sha(b"first") + "\n"], ids=["verified", "first-version"]
)
def test_a_republished_held_file_without_checksum_keeps_the_held_copy(
    disk: Disk, net: FakeNet, mark: str
) -> None:
    """Review finding 2: the held copy and its mark were deleted when Binance re-published the
    file without a .CHECKSUM (history_move then found the destination unfit, or, after its prune,
    the only copy was gone); now only the new bytes go to quarantine."""
    dest = disk.put(monthly(), b"first", mark)
    ok_mark = dest.with_name(dest.name + ".ok")
    net.publish(monthly(), b"again", lm=LM2, checksum=404)  # re-published, same size
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"quarantine": 1, "held_refused": 1}
    assert dest.read_bytes() == b"first"
    assert ok_mark.read_text(encoding="utf-8") == mark
    assert dest.with_name(dest.name + ".quarantine").read_bytes() == b"again"
    assert monthly() in (disk.manifests() / "stage1.retry").read_text(encoding="utf-8")
    assert not (disk.manifests() / "stage1.complete").exists()
    assert not (disk.manifests() / mirror.REGISTER_NAME).exists()  # a verified copy: a refusal
    gets = net.zip_gets(monthly())
    assert mirror.fetch("1") == {"quarantine": 1, "held_refused": 1}
    assert net.zip_gets(monthly()) == gets  # the quarantined version is not fetched again
    assert dest.read_bytes() == b"first"
    assert ok_mark.read_text(encoding="utf-8") == mark
    net.publish(monthly(), b"again", lm=LM2)  # its .CHECKSUM appears
    assert mirror.fetch("1") == {"ok": 1}
    assert dest.read_bytes() == b"again"
    assert ok_mark.read_text(encoding="utf-8") == f"{sha(b'again')} {LM2}\n"
    assert not dest.with_name(dest.name + ".quarantine").exists()
    assert (disk.manifests() / "stage1.complete").exists()


# ---------------------------------------------------------------- unverifiable held files (N1)

NIGHT1 = "2026-11-01T15:30:00Z"
NIGHT2 = "2026-11-02T15:30:00Z"


def text_or_none(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.exists() else None


def register_of(disk: Disk) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(
        (disk.manifests() / mirror.REGISTER_NAME).read_text(encoding="utf-8")
    )
    return loaded


@pytest.mark.parametrize(
    ("mark", "reason"),
    [
        (None, "no .ok mark"),
        (f"{sha(b'legacy')} NO_CHECKSUM\n", "NO_CHECKSUM mark"),  # the router tests' first version
        ("torn", ".ok mark without a sha256"),
    ],
    ids=["no-mark", "no-checksum-mark", "torn-mark"],
)
def test_a_never_verified_held_file_without_checksum_is_registered_once_not_refused(
    disk: Disk,
    net: FakeNet,
    monkeypatch: pytest.MonkeyPatch,
    mirror_log: pytest.LogCaptureFixture,
    mark: str | None,
    reason: str,
) -> None:
    """Review N1: a held copy that was never verified, of a key Binance still publishes without
    a .CHECKSUM, counted "held_refused" every night (mirror.pass.json was never written and
    prune-nvme waited for ever). It is now counted "unverifiable", kept as it is and recorded
    once in the register: first_seen stays, last_seen moves."""
    night = [NIGHT1]
    monkeypatch.setattr(mirror, "utc_now", lambda: night[0])
    dest = disk.put(monthly(), b"legacy", mark)
    ok_mark = dest.with_name(dest.name + ".ok")
    net.publish(monthly(), b"legacy", checksum=404)
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"quarantine": 1, "unverifiable": 1}
    assert dest.read_bytes() == b"legacy"
    assert text_or_none(ok_mark) == mark
    assert monthly() in (disk.manifests() / "stage1.retry").read_text(encoding="utf-8")
    first = {"reason": reason, "first_seen": NIGHT1, "last_seen": NIGHT1}
    assert register_of(disk) == {"schema": 1, "files": {monthly(): first}}
    gets = net.zip_gets(monthly())
    night[0] = NIGHT2
    assert mirror.fetch("1") == {"quarantine": 1, "unverifiable": 1}
    assert net.zip_gets(monthly()) == gets  # its quarantined bytes are not fetched again
    assert dest.read_bytes() == b"legacy"
    assert text_or_none(ok_mark) == mark
    again = {"reason": reason, "first_seen": NIGHT1, "last_seen": NIGHT2}
    assert register_of(disk) == {"schema": 1, "files": {monthly(): again}}
    noted = [m for m in messages(mirror_log, logging.WARNING) if m.startswith("UNVERIFIABLE")]
    assert len(noted) == 1
    assert reason in noted[0]


def test_unverifiable_files_do_not_withhold_the_pass_record_and_check_counts_them(
    disk: Disk, net: FakeNet, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review N1: the whole sync writes mirror.pass.json; check reports the register's count,
    which drops when the key verifies once Binance publishes its .CHECKSUM."""
    dest = disk.put(monthly(), b"legacy", f"{sha(b'legacy')} NO_CHECKSUM\n")
    net.publish(monthly(), b"legacy", checksum=404)

    def unverifiable() -> object:
        assert mirror.main(disk.args("check")) == 0
        report: dict[str, Any] = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        assert report["register"] == str(disk.manifests() / mirror.REGISTER_NAME)
        return report["unverifiable"]

    assert unverifiable() == 0
    assert mirror.main(disk.args("sync")) == 0
    assert json.loads((disk.run / mirror.PROOF_NAME).read_text(encoding="utf-8")) == {
        "tool": "mirror",
        "root": str(disk.root),
        "finished_ms": FIXED_MS,
        "held_refused": 0,
    }
    assert history_move.missing_passes(disk.cfg, FIXED_MS - 1) == ["venues"]
    assert dest.read_bytes() == b"legacy"
    assert unverifiable() == 1
    net.publish(monthly(), b"legacy")  # its .CHECKSUM appears
    assert mirror.fetch("1") == {"ok": 1}
    assert dest.with_name(dest.name + ".ok").read_text(encoding="utf-8") == (
        f"{sha(b'legacy')} {LM1}\n"
    )
    assert register_of(disk) == {"schema": 1, "files": {}}
    assert unverifiable() == 0


def test_a_never_verified_held_file_that_fails_otherwise_is_a_held_refusal(
    disk: Disk, net: FakeNet
) -> None:
    """Only a missing .CHECKSUM makes a never-verified held file unverifiable: another failure
    (here the .CHECKSUM request answers 403) is a held refusal, as before."""
    dest = disk.put(monthly(), b"legacy")
    net.publish(monthly(), b"legacy", checksum=403)
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"failed": 1, "held_refused": 1}
    assert dest.read_bytes() == b"legacy"
    assert not (disk.manifests() / mirror.REGISTER_NAME).exists()


def test_a_registered_file_that_is_gone_leaves_the_register(disk: Disk, net: FakeNet) -> None:
    dest = disk.put(monthly(), b"legacy")
    net.publish(monthly(), b"legacy", checksum=404)
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"quarantine": 1, "unverifiable": 1}
    assert list(register_of(disk)["files"]) == [monthly()]
    dest.unlink()  # gone (removed by hand): no longer held
    assert mirror.fetch("1") == {"quarantine": 1}
    assert register_of(disk) == {"schema": 1, "files": {}}


def test_an_unreadable_register_is_reported_by_check_and_written_again(
    disk: Disk,
    net: FakeNet,
    capsys: pytest.CaptureFixture[str],
    mirror_log: pytest.LogCaptureFixture,
) -> None:
    disk.put(monthly(), b"legacy")
    net.publish(monthly(), b"legacy", checksum=404)
    mirror.build_manifest("1")
    (disk.manifests() / mirror.REGISTER_NAME).write_text("{torn", encoding="utf-8")
    assert mirror.main(disk.args("check")) == 0
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert report["unverifiable"].startswith("register unreadable: JSONDecodeError")
    assert mirror.fetch("1") == {"quarantine": 1, "unverifiable": 1}
    assert list(register_of(disk)["files"]) == [monthly()]
    assert any(m.startswith("register ") for m in messages(mirror_log, logging.WARNING))


# ---------------------------------------------------------------- keys: item f, the allow-list

GOOD_KEYS = [
    "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip",
    "data/futures/um/daily/markPriceKlines/ETHUSDT/1m/ETHUSDT-1m-2026-10-01.zip",
    "data/futures/um/monthly/fundingRate/1000SHIBUSDT/1000SHIBUSDT-fundingRate-2026-09.zip",
    "data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2025-10-01.zip",
    "data/futures/um/daily/bookDepth/BTCUSDT/BTCUSDT-bookDepth-2023-01-01.zip",
]
# Binance lists perpetuals named in Chinese; their archive keys keep the name (seen 2026-10-16).
# Matched against KEY_RE without a path: dest_of resolves the path, and a non-ASCII path cannot be
# encoded under leg A's ASCII file-system encoding (production runs in UTF-8, as leg B does).
CJK_KEYS = [
    "data/futures/um/monthly/klines/币安人生USDT/1m/币安人生USDT-1m-2026-09.zip",
    "data/futures/um/monthly/klines/哈基米USDT/1m/哈基米USDT-1m-2026-09.zip",
]
BAD_KEYS = [
    "data/futures/um/monthly/klines/币安人生usdt/1m/币安人生usdt-1m-2026-09.zip",
    "data/futures/um/monthly/klines/币安人生USDT/1m/币安 人生USDT-1m-2026-09.zip",
    "data/spot/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip",
    "data/futures/um/monthly/klines/btcusdt/1m/btcusdt-1m-2026-09.zip",
    "data/futures/um/monthly/klines/BTCUSDT/5m/BTCUSDT-5m-2026-09.zip",
    "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip.CHECKSUM",
    "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip\n",
    "data/futures/um/monthly/klines/../../../../../etc/1m/x.zip",
    "data/futures/um/monthly/klines/BTCUSDT/1m/../x.zip",
    "/data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip",
    # HISTORY-DESIGN 1.2: no cm, no aggTrades, no other dataset, no dated contract
    "data/futures/cm/daily/markPriceKlines/BTCUSD_251226/1m/BTCUSD_251226-1m-2026-10-01.zip",
    "data/futures/cm/monthly/klines/BTCUSD_PERP/1m/BTCUSD_PERP-1m-2026-09.zip",
    "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2026-09.zip",
    "data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2026-09-01.zip",
    "data/futures/um/monthly/indexPriceKlines/BTCUSDT_250328/1m/BTCUSDT_250328-1m-2025-01.zip",
    "data/futures/um/monthly/premiumIndexKlines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip",
    "data/futures/um/monthly/klines/BTCUSDT_250328/1m/BTCUSDT_250328-1m-2025-01.zip",
    "data/futures/um/monthly/klines/BTCUSDT/BTCUSDT-1m-2026-09.zip",
    "data/futures/um/monthly/fundingRate/BTCUSDT/1m/BTCUSDT-fundingRate-2026-09.zip",
]


def test_url_of_percent_encodes_non_ascii_names() -> None:
    key = "data/futures/um/monthly/klines/币安人生USDT/1m/币安人生USDT-1m-2026-09.zip"
    url = mirror.url_of(key)
    assert url.isascii(), url
    assert "/1m/" in url
    assert mirror.url_of(GOOD_KEYS[0]) == "https://data.binance.vision/" + GOOD_KEYS[0]


def test_key_shapes(disk: Disk, mirror_log: pytest.LogCaptureFixture) -> None:
    for key in GOOD_KEYS:
        assert mirror.dest_of(key) == disk.root / key, key
    for key in CJK_KEYS:
        assert mirror.KEY_RE.fullmatch(key), key
    mirror_log.clear()
    for key in BAD_KEYS:
        assert mirror.dest_of(key) is None, key
    assert len(messages(mirror_log, logging.WARNING)) == len(BAD_KEYS)


def test_symlink_out_of_root_is_refused(disk: Disk) -> None:
    outside = disk.base / "outside"
    outside.mkdir()
    folder = disk.root / "data/futures/um/monthly/klines"
    folder.mkdir(parents=True)
    (folder / "EVILUSDT").symlink_to(outside, target_is_directory=True)
    assert mirror.dest_of(f"{UM}monthly/klines/EVILUSDT/1m/EVILUSDT-1m-2026-09.zip") is None


def test_listing_skips_bad_keys_with_a_warning(
    disk: Disk, net: FakeNet, mirror_log: pytest.LogCaptureFixture
) -> None:
    net.publish(monthly(), b"good")
    net.publish(f"{UM}monthly/klines/BTCUSDT/1m/btcusdt-1m-2026-09.zip", b"bad")
    mirror.build_manifest("1")
    assert [k for k, _, _ in mirror.read_manifest("1")] == [monthly()]
    assert any("btcusdt" in line for line in messages(mirror_log, logging.WARNING))
    assert disk.summary("1")["rows"] == 1


def test_fetch_skips_bad_rows_of_an_older_manifest(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"good")
    evil = "data/futures/um/monthly/klines/../../../../escape/1m/x.zip"
    net.objects[evil] = (b"evil", LM1)
    disk.write_manifest([(monthly(), 4, LM1), (evil, 4, LM1)])
    assert mirror.fetch("1") == {"invalid": 1, "ok": 1}
    assert not (disk.base / "escape").exists()
    assert mirror.url_of(evil) not in net.gets


def test_no_cm_aggtrades_index_or_dated_row_of_an_older_manifest_is_fetched(
    disk: Disk, net: FakeNet
) -> None:
    old = [
        monthly("BTCUSD_PERP", venue="cm"),
        daily("BTCUSD_PERP", venue="cm"),
        agg_m("BTCUSDT", "2026-09"),
        agg_d("BTCUSDT", "2026-09-01"),
        f"{UM}monthly/indexPriceKlines/BTCUSDT_250328/1m/BTCUSDT_250328-1m-2025-01.zip",
        monthly("BTCUSDT_250328", "2025-01"),
    ]
    for key in [*old, monthly()]:
        net.publish(key, b"zip of " + key.encode())
    disk.write_manifest([(key, len(b"zip of " + key.encode()), LM1) for key in [*old, monthly()]])
    assert mirror.fetch("1") == {"invalid": len(old), "ok": 1}
    assert net.gets == [mirror.url_of(monthly()) + ".CHECKSUM", mirror.url_of(monthly())]


def test_aggtrades_rows_of_an_old_stage2_manifest_and_retry_count_invalid(
    disk: Disk, net: FakeNet
) -> None:
    rows = [
        agg_m("S94USDT", "2026-09"),
        agg_d("S00USDT", "2022-05-10"),
        metrics("S94USDT", "2026-09-30"),
    ]
    for key in rows:
        net.publish(key, b"zip of " + key.encode())
    table = [(key, len(b"zip of " + key.encode()), LM1) for key in rows]
    disk.write_manifest(table, stage="2")
    assert mirror.fetch("2") == {"invalid": 2, "ok": 1}
    (disk.manifests() / "stage2.retry").write_bytes(mirror.rows_text(table[:2]))
    net.gets.clear()
    assert mirror.fetch("2", []) == {"invalid": 2}
    assert net.gets == []


def test_cm_rows_of_an_old_daily_retry_list_count_invalid(disk: Disk, net: FakeNet) -> None:
    key = daily("BTCUSD_PERP", venue="cm")
    net.publish(key, b"cm day")
    disk.manifests().mkdir(parents=True, exist_ok=True)
    (disk.manifests() / "stagedaily.retry").write_bytes(mirror.rows_text([(key, 6, LM1)]))
    assert mirror.fetch("daily", []) == {"invalid": 1}
    assert net.gets == []
    assert not (disk.manifests() / "stagedaily.retry").exists()


def test_retry_rows_of_an_older_listing_are_judged_before_they_are_fetched(
    disk: Disk, net: FakeNet
) -> None:
    """Review nit 4: dest_of checks only a key's shape, so a TradFi row of an older retry list was
    fetched; retry rows are now judged by CRYPTO_RULE (one exchangeInfo, or the given one)."""
    tradfi, crypto = daily("TSLAUSDT", "2026-10-01"), daily("BTCUSDT", "2026-10-01")
    for key in (tradfi, crypto):
        net.publish(key, b"day")
    disk.manifests().mkdir(parents=True, exist_ok=True)
    retry = disk.manifests() / "stagedaily.retry"
    retry.write_bytes(mirror.rows_text([(tradfi, 3, LM1), (crypto, 3, LM1)]))
    assert mirror.fetch("daily", []) == {"invalid": 1, "ok": 1}
    assert net.fapi_gets == [EXCHANGE_INFO]
    assert net.zip_gets(tradfi) == 0
    assert not (disk.root / tradfi).exists()
    assert (disk.root / crypto).exists()
    assert not retry.exists()  # never retried
    cat = mirror.catalogue()
    net.fapi_gets.clear()
    retry.write_bytes(mirror.rows_text([(tradfi, 3, LM1)]))
    assert mirror.fetch("daily", [], cat) == {"invalid": 1}
    assert net.fapi_gets == []  # the given catalogue, no request
    assert net.zip_gets(tradfi) == 0


def test_a_manifest_listed_before_the_crypto_rule_is_judged_again(disk: Disk, net: FakeNet) -> None:
    """Review nit 4: a manifest whose summary has no classification under the current rule (an
    older version's stage2.tsv) is judged row by row; one of this version is not."""
    tradfi, crypto = metrics("TSLAUSDT", "2026-01-01"), metrics("S94USDT", "2026-01-01")
    publish(net, [tradfi, crypto])
    disk.write_manifest([(key, len(f"zip of {key}"), LM1) for key in (tradfi, crypto)], stage="2")
    assert mirror.fetch("2") == {"invalid": 1, "ok": 1}
    assert net.fapi_gets == [EXCHANGE_INFO]
    assert net.zip_gets(tradfi) == 0
    assert (disk.manifests() / "stage2.complete").exists()
    publish(net, IN_WINDOW)
    mirror.build_manifest2(TODAY)
    net.fapi_gets.clear()
    assert mirror.fetch("2") == {"ok": len(IN_WINDOW), "skip": 1}  # the S94USDT day held
    assert net.fapi_gets == []
    assert "TSLAUSDT" in disk.summary("2")["classification"]["excluded"]


def test_listing_takes_only_crypto_perpetual_folders_and_records_why(
    disk: Disk, net: FakeNet
) -> None:
    keep = [monthly("BTCUSDT"), monthly("S01USDT"), monthly("OLDUSDC")]  # CJK: test_key_shapes
    leave = [
        monthly("BTCUSDT_250328", "2025-01"),  # dated (decision 4)
        monthly("TSLAUSDT"),  # TradFi perpetual (decision 1)
        monthly("ETHBTC"),  # BTC-quoted
        monthly("OLDBUSD"),  # delisted, BUSD-margined
        monthly("BTCUSD_PERP", venue="cm"),
        f"{UM}monthly/indexPriceKlines/BTCUSDT_250328/1m/BTCUSDT_250328-1m-2025-01.zip",
    ]
    for key in keep + leave:
        net.publish(key, b"z")
    mirror.build_manifest("1")
    assert sorted(k for k, _, _ in mirror.read_manifest("1")) == sorted(keep)
    assert not any("/cm/" in p or "indexPriceKlines" in p for p in net.listed)
    for name in ("BTCUSDT_250328", "TSLAUSDT", "ETHBTC", "OLDBUSD"):
        assert not any(p.startswith(f"{UM}monthly/klines/{name}/") for p in net.listed), name
    classification = disk.summary("1")["classification"]
    assert classification["rule"] == mirror.CRYPTO_RULE
    assert classification["excluded"] == {
        "BTCUSDT_250328": "dated contract",
        "ETHBTC": "quoteAsset BTC",
        "OLDBUSD": "delisted, quote neither USDT nor USDC",
        "TSLAUSDT": "contractType TRADIFI_PERPETUAL",
    }
    assert classification["admitted_by_name"] == ["BTCUSDT", "OLDUSDC"]
    raw = net.fapi[EXCHANGE_INFO]
    assert isinstance(raw, bytes)
    assert classification["exchange_info"]["sha256"] == sha(raw)
    assert net.fapi_gets == [EXCHANGE_INFO]


def test_held_files_of_removed_rows_are_kept(disk: Disk, net: FakeNet) -> None:
    held = [
        disk.put(monthly("BTCUSDT_250328", "2025-01"), b"dated", f"{sha(b'dated')} {LM1}\n"),
        disk.put(monthly("TSLAUSDT"), b"tradfi", f"{sha(b'tradfi')} {LM1}\n"),
        disk.put(monthly("BTCUSD_PERP", venue="cm"), b"cm", f"{sha(b'cm')} {LM1}\n"),
        disk.put(agg_m("BTCUSDT", "2026-09"), b"agg"),
    ]
    net.publish(monthly("TSLAUSDT"), b"tradfi")
    net.publish(monthly("BTCUSDT_250328", "2025-01"), b"dated")
    net.publish(monthly(), b"btc")
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"ok": 1}
    assert all(path.exists() for path in held)


def test_a_failing_or_too_small_exchange_info_refuses_the_listing(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"z")
    net.fapi[EXCHANGE_INFO] = 503
    with pytest.raises(mirror.ManifestError):
        mirror.build_manifest("1")
    assert net.fapi_gets == [EXCHANGE_INFO] * 3  # a server error is tried 3 times
    small = {"symbols": [{"symbol": "AUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT"}]}
    net.fapi[EXCHANGE_INFO] = json.dumps(small).encode()
    with pytest.raises(mirror.ManifestError):
        mirror.build_manifest("1")
    net.fapi[EXCHANGE_INFO] = b"[]"
    with pytest.raises(mirror.ManifestError):
        mirror.build_manifest("1")
    assert not (disk.manifests() / "stage1.tsv").exists()
    assert net.gets == []


def test_a_server_error_of_exchange_info_is_tried_again(
    disk: Disk, net: FakeNet, pauses: Pauses
) -> None:
    """Review nit 5: one 502 or 503 of exchangeInfo cancelled the whole night; a 5xx is now tried
    3 times (a 418 or 429 still never: test_rate_limited_selection_is_refused_and_not_repeated)."""
    net.publish(monthly(), b"z")
    raw = net.fapi[EXCHANGE_INFO]
    assert isinstance(raw, bytes)
    net.fapi[EXCHANGE_INFO] = [502, 503, raw]
    mirror.build_manifest("1")
    assert net.fapi_gets == [EXCHANGE_INFO] * 3
    assert pauses.waits == [1, 2]
    assert [k for k, _, _ in mirror.read_manifest("1")] == [monthly()]
    assert disk.summary("1")["classification"]["exchange_info"]["sha256"] == sha(raw)


def test_the_catalogue_rule_case_by_case() -> None:
    info, _ = universe()
    cat = mirror.Catalogue(info, b"raw")
    assert mirror.CATALOGUE_MIN == 30
    assert cat.perpetuals() >= 30
    cases = {
        "S01USDT": "",
        CJK: "",
        "GONEUSDT": "",  # settling, still a crypto perpetual: its history is kept
        "TSLAUSDT": "contractType TRADIFI_PERPETUAL",
        "BTCUSDT_261225": "dated contract",
        "ETHBTC": "quoteAsset BTC",
        "DELISTEDUSDT": "",
        "DELISTEDUSDC": "",
        "DELISTEDBUSD": "delisted, quote neither USDT nor USDC",
        "OLD_X": "dated contract",
    }
    for name, reason in cases.items():
        assert cat.out_of_scope(name) == reason, name
    chosen, excluded, by_name = cat.choose(cases)
    assert chosen == [name for name, reason in cases.items() if not reason]
    assert by_name == ["DELISTEDUSDT", "DELISTEDUSDC"]
    assert set(excluded) == {name for name, reason in cases.items() if reason}


def test_tokenized_gold_is_out_whatever_its_contract_type() -> None:
    """PR2 integrated review (data-safety 1): Binance lists PAXGUSDT as a plain USDT PERPETUAL, so
    mirror listed its klines, mark prices, funding and metrics, and a stage 2 selection could
    pick it for bookDepth. Tokenized gold is TradFi on every venue (readme-answers Q-FV-3/30,
    venues.py TOKENIZED_GOLD): it is out by its base coin, listed or not, with its reason
    recorded, and never in the stage 2 universe."""
    info, tickers = universe()
    gold = {"status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"}
    info["symbols"].append({"symbol": "PAXGUSDT"} | gold)
    tickers.append({"symbol": "PAXGUSDT", "quoteVolume": "1.5", "closeTime": 1792100000000})
    cat = mirror.Catalogue(info, b"raw")
    for name in ("PAXGUSDT", "XAUTUSDT", "PAXGUSDC", "XAUTUSDC"):
        assert cat.out_of_scope(name) == mirror.TOKENIZED_GOLD_REASON, name
    assert cat.out_of_scope("PAXGXUSDT") == ""  # another base coin, admitted by its name
    chosen, excluded, _ = cat.choose(["S01USDT", "PAXGUSDT"])
    assert (chosen, excluded) == (["S01USDT"], {"PAXGUSDT": mirror.TOKENIZED_GOLD_REASON})
    assert "XAUT or PAXG" in mirror.CRYPTO_RULE
    selection = mirror.select_symbols(info, tickers)
    assert "PAXGUSDT" not in selection["quote_volume_24h"]


def test_a_delisted_tradfi_folder_keeps_its_recorded_class(disk: Disk, net: FakeNet) -> None:
    """Review nit 3: a TradFi perpetual that left exchangeInfo was admitted by its USDT name; the
    class an earlier listing recorded in its summary now keeps it out, and says so."""
    for key in (monthly("TSLAUSDT"), monthly("BTCUSDT"), monthly("ETHBTC")):
        net.publish(key, b"z")
    mirror.build_manifest("1")
    excluded = disk.summary("1")["classification"]["excluded"]
    assert excluded == {"TSLAUSDT": "contractType TRADIFI_PERPETUAL", "ETHBTC": "quoteAsset BTC"}
    info, _ = universe()
    info["symbols"] = [s for s in info["symbols"] if s["symbol"] not in {"TSLAUSDT", "ETHBTC"}]
    net.fapi[EXCHANGE_INFO] = json.dumps(info).encode()
    for _ in range(2):  # the recorded class carries over unchanged
        mirror.build_manifest("1")
        classification = disk.summary("1")["classification"]
        assert classification["excluded"] == {
            "TSLAUSDT": "contractType TRADIFI_PERPETUAL" + mirror.RECORDED,
            "ETHBTC": "quoteAsset BTC" + mirror.RECORDED,
        }
        assert classification["admitted_by_name"] == ["BTCUSDT"]
        assert classification["rule"] == mirror.CRYPTO_RULE
        assert [k for k, _, _ in mirror.read_manifest("1")] == [monthly("BTCUSDT")]


def test_only_a_tradfi_or_quote_class_is_recorded_evidence(
    disk: Disk, mirror_log: pytest.LogCaptureFixture
) -> None:
    disk.manifests().mkdir(parents=True, exist_ok=True)
    excluded = {
        "AUSDT": "contractType TRADIFI_PERPETUAL" + mirror.RECORDED,
        "BUSDT": "contractType PERPETUAL_DELIVERING",  # unmeasured: its name decides
        "CUSDT": "quoteAsset USD1",
        "D_X": "dated contract",
        "EBUSD": "delisted, quote neither USDT nor USDC",
    }
    summary = {"classification": {"excluded": excluded}}
    (disk.manifests() / "stage2.summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (disk.manifests() / "stage1.summary.json").write_text("{torn", encoding="utf-8")
    assert mirror.recorded_classes() == {
        "AUSDT": "contractType TRADIFI_PERPETUAL",
        "CUSDT": "quoteAsset USD1",
    }
    assert any("stage1.summary.json" in m for m in messages(mirror_log, logging.WARNING))
    cat = mirror.Catalogue(universe()[0], b"raw", mirror.recorded_classes())
    assert cat.out_of_scope("AUSDT") == "contractType TRADIFI_PERPETUAL" + mirror.RECORDED
    assert cat.out_of_scope("BUSDT") == ""


# ---------------------------------------------------------------- drop_daily: item g


def daily_files(disk: Disk) -> list[str]:
    folder = disk.root / "data/futures/um/daily"
    return sorted(str(p.relative_to(disk.root)) for p in folder.rglob("*") if p.is_file())


def test_verified_monthly_drops_that_months_daily_zips(disk: Disk, net: FakeNet) -> None:
    disk.put(daily(day="2026-09-01"), b"d", f"{sha(b'd')} {LM1}\n")
    disk.put(daily(day="2026-09-30"), b"d", f"{sha(b'd')} {LM1}\n")
    disk.put(daily(day="2026-09-29") + ".part", b"half")
    keep = [
        daily(day="2026-10-01"),
        daily(symbol="ETHUSDT", day="2026-09-01"),
        daily(day="2026-09-01", dataset="markPriceKlines"),
    ]
    for key in keep:
        disk.put(key, b"d", f"{sha(b'd')} {LM1}\n")
    net.publish(monthly(month="2026-09"), b"month")
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"ok": 1}
    assert daily_files(disk) == sorted(keep + [k + ".ok" for k in keep])


def test_drop_daily_never_touches_public_history_files_or_aggtrades(
    disk: Disk, net: FakeNet
) -> None:
    disk.put(daily(day="2026-09-01"), b"d", f"{sha(b'd')} {LM1}\n")
    stranger = disk.put(daily(day="2026-09-02") + ".public-history.ok.json", b"{}")
    partial = disk.put(daily(day="2026-09-03") + ".public-history.part", b"half")
    trades = [
        disk.put(agg_d("BTCUSDT", "2026-09-01"), b"agg"),
        disk.put(agg_d("BTCUSDT", "2026-09-01") + ".public-history.ok.json", b"{}"),
        disk.put(agg_d("BTCUSDT", "2026-09-02") + ".public-history.part.json", b"{}"),
    ]
    net.publish(monthly(month="2026-09"), b"month")
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"ok": 1}
    assert not (disk.root / daily(day="2026-09-01")).exists()
    assert stranger.exists()
    assert partial.exists()
    assert all(path.exists() for path in trades)


def test_drop_daily_runs_only_for_klines_and_mark_price_monthlies(disk: Disk) -> None:
    held = [
        disk.put(agg_d("BTCUSDT", "2026-09-01"), b"agg"),
        disk.put(f"{UM}daily/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-09-01.zip", b"f"),
    ]
    assert mirror.drop_daily(agg_m("BTCUSDT", "2026-09")) == 0
    assert (
        mirror.drop_daily(f"{UM}monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-09.zip") == 0
    )
    assert all(path.exists() for path in held)
    disk.put(daily(day="2026-09-05", dataset="markPriceKlines"), b"m")
    assert mirror.drop_daily(monthly(dataset="markPriceKlines")) == 1


def test_drop_daily_refuses_when_the_guard_fails(disk: Disk) -> None:
    held = disk.put(daily(day="2026-09-01"), b"d", f"{sha(b'd')} {LM1}\n")
    (disk.root / "manifests" / "move" / "receipt.json").unlink()
    with pytest.raises(mirror.GuardError):
        mirror.drop_daily(monthly())
    assert held.exists()
    assert held.with_name(held.name + ".ok").exists()


def test_failed_monthly_keeps_the_daily_zips(disk: Disk, net: FakeNet) -> None:
    disk.put(daily(day="2026-09-01"), b"d", f"{sha(b'd')} {LM1}\n")
    net.publish(monthly(month="2026-09"), b"month")
    net.served[monthly(month="2026-09")] = b"wrong"
    mirror.build_manifest("1")
    assert mirror.fetch("1") == {"failed": 1}
    assert (disk.root / daily(day="2026-09-01")).exists()


def test_daily_rows_covered_by_a_verified_monthly_are_not_fetched(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(month="2026-09"), b"month")
    mirror.build_manifest("1")
    mirror.fetch("1")
    for day in ("2026-09-01", "2026-10-01"):
        net.publish(daily(day=day), b"day")
    rows = [(daily(day="2026-09-01"), 3, LM1), (daily(day="2026-10-01"), 3, LM1)]
    assert mirror.fetch("daily", rows) == {"covered": 1, "ok": 1}
    assert not (disk.root / daily(day="2026-09-01")).exists()
    assert (disk.root / daily(day="2026-10-01")).exists()


# ---------------------------------------------------------------- growth counters

GROWTH_NOW_MS = calendar.timegm((2026, 10, 16, 12, 0, 0)) * 1000  # noon of TODAY (UTC)


def counters(disk: Disk) -> dict[str, dict[str, int]]:
    """<root>/manifests/growth/mirror.json, read and checked as history_move.py roll reads it."""
    path = disk.root / "manifests" / "growth" / "mirror.json"
    days, problem = mirror.growth_load(path, "mirror")
    assert problem == ""
    body = json.loads(path.read_bytes())
    assert (body["schema"], body["tool"], body["updated_ms"]) == (1, "mirror", GROWTH_NOW_MS)
    return days


def growth_row(
    steady_landed: int = 0,
    steady_deleted: int = 0,
    backfill_landed: int = 0,
    backfill_deleted: int = 0,
) -> dict[str, int]:
    return {
        "steady_landed": steady_landed,
        "steady_deleted": steady_deleted,
        "backfill_landed": backfill_landed,
        "backfill_deleted": backfill_deleted,
    }


def test_landed_and_dropped_files_are_counted_steady_or_backfill_by_their_period(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ROLL-GROWTH-COUNTERS: a file is steady when its period ended within the 30-day growth
    window before the day it lands, else backfill (an old month fetched now is a backfill, never
    growth). drop_daily's deletions count by the same rule from the day the zip landed (its
    mtime), so a daily that landed steady nets out as steady although its day ended 45 days
    before the deletion (PR2 integrated review, contracts 4); marks do not count."""
    monkeypatch.setattr(mirror, "wall_ms", lambda: GROWTH_NOW_MS)
    recent, old = monthly(month="2026-09"), monthly(month="2026-01")
    yesterday = daily(day="2026-10-15")
    net.publish(recent, b"m" * 300)  # ended 2026-10-01, 15 days ago: steady
    net.publish(old, b"o" * 5000)  # ended 2026-02-01: backfill
    net.publish(yesterday, b"y" * 40)  # steady
    late = disk.put(daily(day="2026-09-03"), b"d" * 7, f"{sha(b'd' * 7)} {LM1}\n")
    first = disk.put(daily(day="2026-09-01"), b"e" * 11, f"{sha(b'e' * 11)} {LM1}\n")
    for path, landed in ((late, (2026, 10, 15, 3)), (first, (2026, 9, 2, 1))):
        at_ns = calendar.timegm((*landed, 0, 0)) * 10**9
        os.utime(path, ns=(at_ns, at_ns))  # 09-03 backfilled 42 days late; 09-01 landed steady
    rows = [(recent, 300, LM1), (old, 5000, LM1), (yesterday, 40, LM1)]
    assert mirror.fetch("daily", rows) == {"ok": 3}
    assert not (disk.root / daily(day="2026-09-03")).exists()  # dropped: the monthly verified
    assert not (disk.root / daily(day="2026-09-01")).exists()
    assert counters(disk) == {
        "2026-10-16": growth_row(
            steady_landed=340, steady_deleted=11, backfill_landed=5000, backfill_deleted=7
        )
    }


def test_a_dropped_daily_of_a_month_that_ended_before_the_receipt_counts_as_backfill(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR2 closing review: the move brings along dailies of months that ended before its
    receipt. Such a month's monthly lands as backfill (it ended before the counters started), so
    drop_daily nets its dailies out as backfill too, although each landed the hour after its day:
    counted steady, they had no steady landing against them and steady growth read low for a
    window after the move. A daily of the month the receipt falls in, also one the move brought
    along, keeps the landing-day rule."""
    monkeypatch.setattr(mirror, "wall_ms", lambda: GROWTH_NOW_MS)
    disk.receipt(completed_ms=calendar.timegm((2026, 9, 15, 0, 0, 0)) * 1000)
    august, september = monthly(month="2026-08"), monthly(month="2026-09")
    net.publish(august, b"a" * 500)  # ended 2026-09-01, before the receipt: backfill
    net.publish(september, b"s" * 300)  # ended 2026-10-01, after it and in the window: steady
    held = (("2026-08-31", b"d" * 7, (2026, 9, 1, 1)), ("2026-09-01", b"e" * 11, (2026, 9, 2, 1)))
    for day, data, landed in held:  # each landed the hour after its day, before the receipt
        path = disk.put(daily(day=day), data, f"{sha(data)} {LM1}\n")
        at_ns = calendar.timegm((*landed, 0, 0)) * 10**9
        os.utime(path, ns=(at_ns, at_ns))
    assert mirror.fetch("daily", [(august, 500, LM1), (september, 300, LM1)]) == {"ok": 2}
    assert not (disk.root / daily(day="2026-08-31")).exists()  # dropped: the monthly verified
    assert not (disk.root / daily(day="2026-09-01")).exists()
    assert counters(disk) == {
        "2026-10-16": growth_row(
            steady_landed=300, steady_deleted=11, backfill_landed=500, backfill_deleted=7
        )
    }


def test_a_republished_file_counts_its_new_bytes_landed_and_the_held_copy_deleted(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mirror, "wall_ms", lambda: GROWTH_NOW_MS)
    key = monthly(month="2026-09")
    disk.put(key, b"a" * 100, f"{sha(b'a' * 100)} {LM1}\n")
    net.publish(key, b"b" * 130, lm=LM2)
    assert mirror.fetch("daily", [(key, 130, LM2)]) == {"ok": 1}
    assert counters(disk) == {"2026-10-16": growth_row(steady_landed=130, steady_deleted=100)}


def test_failed_and_quarantined_rows_count_nothing_and_the_counts_survive_a_restart(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a file that landed counts; the counters file is read again by a new run (a restart)
    and added to, never replaced."""
    monkeypatch.setattr(mirror, "wall_ms", lambda: GROWTH_NOW_MS)
    # both months ended 2026-10-01, within the 30-day window: each counts steady when it lands
    good, bad = monthly(month="2026-09"), monthly(symbol="ETHUSDT", month="2026-09")
    unchecked = monthly(month="2026-07")
    net.publish(good, b"g" * 10)
    net.publish(bad, b"b" * 10)
    net.served[bad] = b"x" * 10  # its sha256 never matches: failed
    net.publish(unchecked, b"u" * 10, checksum=404)  # no .CHECKSUM: quarantine
    rows = [(good, 10, LM1), (bad, 10, LM1), (unchecked, 10, LM1)]
    assert mirror.fetch("daily", rows) == {"ok": 1, "failed": 1, "quarantine": 1}
    assert counters(disk) == {"2026-10-16": growth_row(steady_landed=10)}
    monkeypatch.setattr(mirror, "GROWTH", None)  # a new run of mirror
    net.served.pop(bad)
    # the quarantined row comes back from the retry list and stays in quarantine: not counted
    assert mirror.fetch("daily", [(bad, 10, LM1)]) == {"ok": 1, "quarantine": 1}
    assert counters(disk) == {"2026-10-16": growth_row(steady_landed=20)}


def test_a_fetch_flushes_the_counters_with_todays_row_even_when_nothing_landed(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each pass covers its day: history_move.py roll divides by the days the counters cover."""
    del net
    monkeypatch.setattr(mirror, "wall_ms", lambda: GROWTH_NOW_MS)
    assert mirror.fetch("daily", []) == {}
    assert counters(disk) == {"2026-10-16": growth_row()}


# ---------------------------------------------------------------- sync: items a, h

SYNC_NOW = gmtime_at(2026, 10, 16, 15, 30)


def test_sync_time() -> None:
    assert mirror.SYNC_AT_UTC == (15, 30)
    day = calendar.timegm((2026, 10, 16, 0, 0, 0))
    assert mirror.next_sync(day + 10 * 3600) == day + 15 * 3600 + 1800
    assert mirror.next_sync(day + 15 * 3600 + 1800) == day + 86_400 + 15 * 3600 + 1800
    assert mirror.next_sync(day + 16 * 3600) == day + 86_400 + 15 * 3600 + 1800


def test_sync_of_an_incomplete_stage_resumes_without_listing(
    disk: Disk, net: FakeNet, mirror_log: pytest.LogCaptureFixture
) -> None:
    net.publish(monthly(), b"data")
    net.served[monthly()] = b"bad!"
    mirror.build_manifest("1")
    net.listed.clear()
    net.fapi_gets.clear()
    assert mirror.sync() == 0
    assert net.listed == []
    assert net.fapi_gets == []
    assert net.zip_gets(monthly()) == 3  # resumed (three tries), not re-listed
    assert not (disk.manifests() / "stage1.complete").exists()
    assert any("still not complete" in line for line in messages(mirror_log, logging.ERROR))


def test_sync_after_resume_completes_lists_again_and_fetches_daily(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    net.publish(monthly(month="2026-09"), b"month")
    mirror.build_manifest("1")
    for day in ("2026-09-30", "2026-10-15"):
        net.publish(daily(day=day), b"day")
    net.publish(monthly(month="2026-08"), b"older")  # appears in the next listing only
    net.listed.clear()
    monkeypatch.setattr(time, "gmtime", lambda *_args: SYNC_NOW)
    assert mirror.sync() == 0
    assert (disk.manifests() / "stage1.complete").exists()
    assert "data/futures/um/monthly/klines/" in net.listed
    assert (disk.root / monthly(month="2026-08")).exists()
    assert not (disk.root / daily(day="2026-09-30")).exists()  # covered by the monthly zip
    assert (disk.root / daily(day="2026-10-15")).exists()


def test_the_sync_judges_old_daily_retry_rows_with_the_nights_catalogue(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    mirror.fetch("1")  # an empty, complete stage 1
    tradfi = daily("TSLAUSDT", "2026-10-01")
    net.publish(tradfi, b"day")
    (disk.manifests() / "stagedaily.retry").write_bytes(mirror.rows_text([(tradfi, 3, LM1)]))
    net.fapi_gets.clear()
    monkeypatch.setattr(time, "gmtime", lambda *_args: SYNC_NOW)
    assert mirror.sync() == 0
    assert net.fapi_gets == [EXCHANGE_INFO]  # one exchangeInfo for the listings and the retry rows
    assert net.zip_gets(tradfi) == 0
    assert not (disk.manifests() / "stagedaily.retry").exists()


# ---------------------------------------------------------------- stage 2

IN_WINDOW = [
    metrics("S94USDT", "2025-10-01"),
    metrics("S94USDT", "2026-09-30"),
    metrics("OLDUSDT", "2025-12-01"),  # a perpetual delisted inside the window (survivorship)
    depth("S01USDT", "2023-01-01"),
    depth("S01USDT", "2026-09-30"),
]
OUT_OF_WINDOW = [
    agg_m(CJK, "2025-10"),  # no aggTrades part any more (HISTORY-DESIGN 1.2)
    agg_m("S94USDT", "2026-09"),
    agg_d("S94USDT", "2025-10-10"),
    agg_d("S00USDT", "2022-05-10"),  # a crash day of the old suite
    agg_d("OLDUSDT", "2020-03-12"),
    metrics("S94USDT", "2025-09-30"),
    metrics("S94USDT", "2026-10-01"),
    metrics("BTCUSDT_251226", "2026-01-01"),  # a dated contract is not a perpetual
    metrics("TSLAUSDT", "2026-01-01"),  # a TradFi perpetual (decision 1)
    f"{UM}daily/metrics/__HIVE_DEFAULT_PARTITION__/__HIVE_DEFAULT_PARTITION__-metrics-2026-01-01.zip",
    depth("S01USDT", "2022-12-31"),
    depth("S01USDT", "2026-10-01"),
    depth("S00USDT", "2024-01-01"),  # not bookDepth picks
    depth(CJK, "2024-01-01"),
]


def publish(net: FakeNet, keys: list[str]) -> None:
    for key in keys:
        net.publish(key, f"zip of {key}".encode())


def manifest_keys() -> list[str]:
    return [key for key, _, _ in mirror.read_manifest("2")]


def test_universe_and_terciles() -> None:
    selection = mirror.select_symbols(*universe())
    assert selection["universe"] == 96
    assert "top" not in selection
    assert selection["book_depth"] == {"low": LOW, "mid": MID, "high": TOP3}
    assert len(selection["quote_volume_24h"]) == 96
    left_out = ("TSLAUSDT", "GONEUSDT", "BTCUSDT_261225", "ETHBTC", "badusdt", "ZEROUSDT")
    for name in (*left_out, "NOTICKUSDT", "GHOSTUSDT"):
        assert name not in selection["quote_volume_24h"]
    assert selection["tercile_quote_volume"]["low"] == [1000000.5, 32000000.5]
    assert selection["tercile_quote_volume"]["high"] == [65000000.5, 200000000.0]


def test_ties_by_name_and_small_terciles() -> None:
    info = {
        "symbols": [
            {"symbol": s, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDC"}
            for s in "CBA"
        ]
    }
    selection = mirror.select_symbols(info, [{"symbol": s, "quoteVolume": "5"} for s in "CBA"])
    assert selection["book_depth"] == {"low": ["C"], "mid": ["B"], "high": ["A"]}


def test_spaced_takes_the_middle_of_equal_slices() -> None:
    assert mirror.spaced([str(i) for i in range(32)], 10) == [
        str(i) for i in (1, 4, 8, 11, 14, 17, 20, 24, 27, 30)
    ]
    assert mirror.spaced([str(i) for i in range(30)], 10) == [
        str(i) for i in (1, 4, 7, 10, 13, 16, 19, 22, 25, 28)
    ]
    assert mirror.spaced(["1", "2", "3"], 10) == ["1", "2", "3"]


def test_window_is_the_last_12_complete_months_before_the_list_date() -> None:
    assert mirror.stage2_window(dt.date(2026, 10, 16)) == ("2025-10", "2026-09")
    assert mirror.stage2_window(dt.date(2026, 10, 1)) == ("2025-10", "2026-09")
    assert mirror.stage2_window(dt.date(2026, 9, 30)) == ("2025-09", "2026-08")
    assert mirror.stage2_window(dt.date(2026, 1, 31)) == ("2025-01", "2025-12")
    assert mirror.stage2_window(dt.date(2026, 3, 1)) == ("2025-03", "2026-02")


def test_month_helpers() -> None:
    assert mirror.month_add("2026-01", -1) == "2025-12"
    assert mirror.month_add("2025-12", 1) == "2026-01"
    assert mirror.month_add("2026-09", -11) == "2025-10"
    assert mirror.month_end("2024-02") == dt.date(2024, 2, 29)
    assert mirror.month_end("2026-12") == dt.date(2026, 12, 31)
    assert mirror.date_of(agg_m(CJK, "2026-09")) == "2026-09"
    assert mirror.date_of(metrics("S01USDT", "2026-09-30")) == "2026-09-30"


def test_list_2_writes_the_window_the_selection_and_the_scope(
    disk: Disk, net: FakeNet, mirror_log: pytest.LogCaptureFixture
) -> None:
    publish(net, IN_WINDOW + OUT_OF_WINDOW)
    mirror.build_manifest2(TODAY)
    assert manifest_keys() == sorted(IN_WINDOW)
    assert net.fapi_gets == [EXCHANGE_INFO, TICKER]
    assert net.gets == []  # listing only
    assert not any("/aggTrades/" in prefix for prefix in net.listed)
    assert any("__HIVE_DEFAULT_PARTITION__" in m for m in messages(mirror_log, logging.WARNING))
    summary = disk.summary("2")
    data = (disk.manifests() / "stage2.tsv").read_bytes()
    assert summary["stage"] == "2"
    assert summary["rows"] == len(IN_WINDOW)
    assert summary["sha256"] == sha(data)
    assert summary["list_date"] == "2026-10-16"
    assert summary["window"] == {"first_month": "2025-10", "last_month": "2026-09"}
    assert summary["through"] == "2026-09-30"
    assert summary["book_depth_from"] == "2023-01-01"
    assert "crash_days" not in summary
    parts = summary["parts"]
    assert {name: (p["files"], p["symbols"]) for name, p in parts.items()} == {
        "bookDepth daily": (2, 1),
        "metrics daily": (3, 2),
    }
    assert (parts["bookDepth daily"]["first"], parts["bookDepth daily"]["last"]) == (
        "2023-01-01",
        "2026-09-30",
    )
    selection = summary["selection"]
    assert selection["book_depth"] == {"low": LOW, "mid": MID, "high": TOP3}
    assert selection["server_time_ms"] == 1792100001000
    assert selection["ticker_close_time_ms"] == 1792100000500
    info_raw, ticker_raw = net.fapi[EXCHANGE_INFO], net.fapi[TICKER]
    assert isinstance(info_raw, bytes)
    assert isinstance(ticker_raw, bytes)
    assert selection["sources"]["ticker_24hr"]["sha256"] == sha(ticker_raw)
    assert selection["sources"]["exchangeInfo"]["sha256"] == sha(info_raw)
    assert summary["classification"]["excluded"] == {
        "BTCUSDT_251226": "dated contract",
        "TSLAUSDT": "contractType TRADIFI_PERPETUAL",
    }
    assert summary["classification"]["admitted_by_name"] == ["OLDUSDT"]


def test_selection_is_reproducible_from_the_summary_alone(disk: Disk, net: FakeNet) -> None:
    publish(net, IN_WINDOW)
    mirror.build_manifest2(TODAY)
    selection = disk.summary("2")["selection"]
    volumes = selection["quote_volume_24h"]
    info = {
        "symbols": [
            {"symbol": s, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"}
            for s in volumes
        ]
    }
    tickers = [{"symbol": s, "quoteVolume": repr(v)} for s, v in volumes.items()]
    assert mirror.select_symbols(info, tickers)["book_depth"] == selection["book_depth"]


def test_fetch_2_downloads_and_verifies_the_manifest(disk: Disk, net: FakeNet) -> None:
    publish(net, IN_WINDOW + OUT_OF_WINDOW)
    mirror.build_manifest2(TODAY)
    assert mirror.fetch("2") == {"ok": len(IN_WINDOW)}
    assert (disk.manifests() / "stage2.complete").exists()
    for key in IN_WINDOW:
        body = f"zip of {key}".encode()
        assert (disk.root / key).read_bytes() == body
        assert (disk.root / (key + ".ok")).read_text(encoding="utf-8") == f"{sha(body)} {LM1}\n"
    for key in OUT_OF_WINDOW:
        assert not (disk.root / key).exists(), key
    net.gets.clear()
    assert mirror.fetch("2") == {"skip": len(IN_WINDOW)}
    assert net.gets == []


def test_fetch_2_failure_goes_to_retry_without_complete(disk: Disk, net: FakeNet) -> None:
    publish(net, IN_WINDOW)
    bad = metrics("S94USDT", "2025-10-01")
    net.served[bad] = b"x" * len(f"zip of {bad}")
    mirror.build_manifest2(TODAY)
    assert mirror.fetch("2") == {"ok": len(IN_WINDOW) - 1, "failed": 1}
    assert not (disk.manifests() / "stage2.complete").exists()
    assert bad in (disk.manifests() / "stage2.retry").read_text(encoding="utf-8")


def test_fetch_2_without_a_manifest_is_refused(disk: Disk, net: FakeNet) -> None:
    with pytest.raises(mirror.ManifestError):
        mirror.fetch("2")
    assert (net.fapi_gets, net.listed, net.gets) == ([], [], [])
    assert not (disk.manifests() / "stage2.tsv").exists()


@pytest.mark.parametrize(
    "refused", [pytest.param(EXCHANGE_INFO, id="exchangeInfo"), pytest.param(TICKER, id="ticker")]
)
def test_rate_limited_selection_is_refused_and_not_repeated(
    disk: Disk, net: FakeNet, refused: str
) -> None:
    """A 429 of exchangeInfo (catalogue) or of ticker/24hr (fetch_selection) refuses the list and
    is never asked again. Its HTTPError holds the response and is closed at the refusal, not left
    to the garbage collector (PR2 closing review: the net fixture closes every fake error at its
    teardown, so this is checked right after the refusal)."""
    net.fapi[refused] = 429
    with pytest.raises(mirror.ManifestError):
        mirror.build_manifest2(TODAY)
    asked = [EXCHANGE_INFO, TICKER]
    assert net.fapi_gets == asked[: asked.index(refused) + 1]
    assert len(net.errors) == 1
    assert net.errors[0].closed
    assert not (disk.manifests() / "stage2.tsv").exists()


def test_too_small_a_universe_is_refused(disk: Disk, net: FakeNet) -> None:
    _, tickers = universe()
    net.fapi[TICKER] = json.dumps(tickers[:20]).encode()
    with pytest.raises(mirror.ManifestError):
        mirror.build_manifest2(TODAY)
    assert net.listed == []
    assert not (disk.manifests() / "stage2.tsv").exists()


def test_a_new_list_removes_stage2_complete(disk: Disk, net: FakeNet) -> None:
    publish(net, IN_WINDOW)
    mirror.build_manifest2(TODAY)
    mirror.fetch("2")
    assert (disk.manifests() / "stage2.complete").exists()
    mirror.build_manifest2(TODAY)
    assert not (disk.manifests() / "stage2.complete").exists()


def test_list_2_then_fetch_2_through_main(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(net, IN_WINDOW)
    now = gmtime_at(2026, 10, 16, 9, 0)
    monkeypatch.setattr(time, "gmtime", lambda *_args: now)
    assert mirror.main(disk.args("list", "2")) == 0
    assert manifest_keys() == sorted(IN_WINDOW)
    assert disk.summary("2")["window"]["last_month"] == "2026-09"
    assert net.gets == []
    assert mirror.main(disk.args("fetch", "2")) == 0
    assert (disk.manifests() / "stage2.complete").exists()


def test_fetch_2_without_list_is_refused_by_main(
    disk: Disk, net: FakeNet, mirror_log: pytest.LogCaptureFixture
) -> None:
    assert mirror.main(disk.args("fetch", "2")) == 1
    assert any("list 2" in m for m in messages(mirror_log, logging.ERROR))
    assert (net.fapi_gets, net.listed, net.gets) == ([], [], [])


def test_an_unknown_stage_is_refused_by_the_parser(disk: Disk, net: FakeNet) -> None:
    with pytest.raises(SystemExit) as refused:
        mirror.main(disk.args("list", "3"))
    assert refused.value.code == 2
    assert (net.fapi_gets, net.listed) == ([], [])


NEW_DAYS = [
    metrics("S94USDT", "2026-10-01"),
    metrics("S94USDT", "2026-11-01"),
    metrics("NEWUSDT", "2026-10-20"),  # listed after the list date: metrics take every perpetual
    depth("S01USDT", "2026-10-15"),
]
NOT_TAKEN = [
    metrics("S94USDT", "2026-11-02"),  # today: after yesterday
    depth("S00USDT", "2026-10-15"),  # not selected
    agg_m("S00USDT", "2026-10"),  # no aggTrades part any more
    agg_d(CJK, "2026-10-01"),
    agg_d("S00USDT", "2022-06-13"),
]


def completed_stage2(disk: Disk, net: FakeNet) -> None:
    publish(net, IN_WINDOW)
    mirror.build_manifest2(TODAY)
    mirror.fetch("2")
    assert (disk.manifests() / "stage2.complete").exists()
    del net.fapi[TICKER]  # a new selection would need it: the sync never selects again
    net.fapi_gets.clear()


def sync_at(monkeypatch: pytest.MonkeyPatch, *when: int) -> int:
    now = gmtime_at(*when)
    monkeypatch.setattr(time, "gmtime", lambda *_args: now)
    return mirror.sync()


def test_sync_extends_the_same_selection_to_yesterday(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    completed_stage2(disk, net)
    before = disk.summary("2")
    publish(net, NEW_DAYS + NOT_TAKEN)
    net.listed.clear()
    assert sync_at(monkeypatch, 2026, 11, 2, 15, 30) == 0
    assert TICKER not in net.fapi_gets
    assert manifest_keys() == sorted(IN_WINDOW + NEW_DAYS)
    after = disk.summary("2")
    for name in ("selection", "window", "list_date", "listed_at", "book_depth_from"):
        assert after[name] == before[name], name
    assert after["through"] == "2026-11-01"
    assert "extended_at" in after
    assert after["rows"] == len(IN_WINDOW) + len(NEW_DAYS)
    assert not any("/aggTrades/" in prefix for prefix in net.listed)
    for key in NEW_DAYS:
        assert (disk.root / key).exists(), key
    for key in NOT_TAKEN:
        assert not (disk.root / key).exists(), key
    assert (disk.manifests() / "stage2.complete").exists()


def test_an_older_summary_top_and_crash_days_are_ignored(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    completed_stage2(disk, net)
    summary = disk.summary("2")
    summary["selection"]["top"] = ["../../../etc", "S94USDT"]  # no longer read or validated
    summary["crash_days"] = ["2020-03-12"]
    (disk.manifests() / "stage2.summary.json").write_text(json.dumps(summary), encoding="utf-8")
    assert sync_at(monkeypatch, 2026, 11, 2, 15, 30) == 0
    after = disk.summary("2")
    assert "crash_days" not in after
    assert after["selection"]["top"] == ["../../../etc", "S94USDT"]
    assert not any("aggTrades" in key for key in manifest_keys())


def test_sync_leaves_a_listed_but_unfetched_stage2_alone(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(net, IN_WINDOW)
    mirror.build_manifest2(TODAY)
    data = (disk.manifests() / "stage2.tsv").read_bytes()
    publish(net, NEW_DAYS)
    net.listed.clear()
    net.gets.clear()
    sync_at(monkeypatch, 2026, 11, 2, 15, 30)
    assert (disk.manifests() / "stage2.tsv").read_bytes() == data
    assert net.gets == []
    assert [p for p in net.listed if "/metrics/" in p or "/bookDepth/" in p] == []
    assert not (disk.manifests() / "stage2.complete").exists()


def test_sync_refuses_a_changed_manifest_or_summary(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    completed_stage2(disk, net)
    with (disk.manifests() / "stage2.tsv").open("a", encoding="utf-8") as handle:
        handle.write(f"{metrics('S00USDT', '2026-09-01')}\t1\t{LM1}\n")
    net.gets.clear()
    with pytest.raises(mirror.ManifestError):
        sync_at(monkeypatch, 2026, 11, 2, 15, 30)
    assert net.gets == []
    net.fapi = FakeNet().fapi
    mirror.build_manifest2(TODAY)  # a fresh, matching manifest ...
    mirror.fetch("2")
    summary = disk.summary("2")
    summary["selection"]["book_depth"]["low"][0] = "../../../etc"  # ... naming a path
    (disk.manifests() / "stage2.summary.json").write_text(json.dumps(summary), encoding="utf-8")
    net.gets.clear()
    with pytest.raises(mirror.ManifestError):
        sync_at(monkeypatch, 2026, 11, 2, 15, 30)
    assert not any("/bookDepth/" in url for url in net.gets)


# ---------------------------------------------------------------- the history guard: 3.1


def _root_symlink(disk: Disk) -> None:
    real = disk.mount / "real"
    disk.root.rename(real)
    disk.root.symlink_to(real)


def _root_missing(disk: Disk) -> None:
    disk.root.rename(disk.mount / "elsewhere")


def _marker_missing(disk: Disk) -> None:
    (disk.mount / ".trader-history-disk").unlink()


def _marker_other(disk: Disk) -> None:
    (disk.mount / ".trader-history-disk").write_text(uuid_for(1) + "\n", encoding="utf-8")


def _marker_symlink(disk: Disk) -> None:
    marker = disk.mount / ".trader-history-disk"
    target = disk.mount / "elsewhere"
    target.write_text(disk.cfg["disk"]["uuid"] + "\n", encoding="utf-8")
    marker.unlink()
    marker.symlink_to(target)


def _marker_fifo(disk: Disk) -> None:
    marker = disk.mount / ".trader-history-disk"
    marker.unlink()
    os.mkfifo(marker)


def _fsid_other(disk: Disk) -> None:
    other = uuid_for(os.statvfs(disk.mount).f_fsid ^ 1)
    disk.cfg["disk"]["uuid"] = other
    (disk.mount / ".trader-history-disk").write_text(other + "\n", encoding="utf-8")


def _too_small(disk: Disk) -> None:
    disk.cfg["disk"]["min_bytes"] = 2**62


def _same_device(disk: Disk) -> None:
    disk.cfg["disk"]["separate_from"] = ["/proc", str(disk.mount.parent)]


def _mount_writable(disk: Disk) -> None:
    disk.mount.chmod(0o777)


def _root_writable(disk: Disk) -> None:
    disk.root.chmod(0o777)


def _receipt_missing(disk: Disk) -> None:
    (disk.root / "manifests" / "move" / "receipt.json").unlink()


def _receipt_incomplete(disk: Disk) -> None:
    disk.receipt(status="incomplete")


def _receipt_of_another_root(disk: Disk) -> None:
    disk.receipt(root="/history/other")


FAILURES: dict[str, tuple[Callable[[Disk], None], str]] = {
    "root through a symlink": (_root_symlink, "path:"),
    "root missing": (_root_missing, "root-missing:"),
    "marker missing": (_marker_missing, "marker:"),
    "marker names another disk": (_marker_other, "marker:"),
    "marker is a symlink": (_marker_symlink, "marker:"),
    "marker is a FIFO": (_marker_fifo, "marker:"),
    "fsid of another filesystem": (_fsid_other, "fsid:"),
    "filesystem not above min_bytes": (_too_small, "size:"),
    "mount on the device of a separate path": (_same_device, "device:"),
    "mount group or world writable": (_mount_writable, "mount-mode:"),
    "root group or world writable": (_root_writable, "root-mode:"),
    "move receipt missing": (_receipt_missing, "receipt:"),
    "move receipt incomplete": (_receipt_incomplete, "receipt:"),
    "move receipt of another root": (_receipt_of_another_root, "receipt:"),
}


@pytest.mark.parametrize("case", sorted(FAILURES))
def test_each_guard_check_failing_alone_writes_and_deletes_nothing(
    case: str, disk: Disk, net: FakeNet
) -> None:
    net.publish(monthly(), b"month")
    disk.put(daily(day="2026-09-01"), b"d", f"{sha(b'd')} {LM1}\n")
    breaker, code = FAILURES[case]
    breaker(disk)
    disk.write_config()
    assert mirror.history_guard(disk.cfg, need_receipt=True).startswith(code)
    before = tree(disk.mount)
    for command in (("list", "1"), ("fetch", "1"), ("fetch", "daily"), ("sync",)):
        assert mirror.main(disk.args(*command)) == 1, command
        assert tree(disk.mount) == before, command
    assert (net.gets, net.fapi_gets, net.listed) == ([], [], [])
    with pytest.raises(mirror.GuardError):
        mirror.drop_daily(monthly())
    with pytest.raises(mirror.GuardError):
        mirror.fetch("daily", [(monthly(), 5, LM1)])
    assert tree(disk.mount) == before
    assert not (disk.run / mirror.PROOF_NAME).exists()


def test_a_guard_failure_during_a_fetch_halts_it_without_retry_or_complete(
    disk: Disk, net: FakeNet, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The receipt goes during the first download and is back before the next row starts: only
    the halt keeps rows 2 and 3 from being fetched (review nit 6: with the receipt still missing
    they failed at the guard anyway, so the test passed without the halt)."""
    monkeypatch.setattr(mirror, "WORKERS", 1)
    keys = [monthly(symbol) for symbol in ("AAAUSDT", "BBBUSDT", "CCCUSDT")]
    for key in keys:
        net.publish(key, b"z")
    mirror.build_manifest("1")

    def lose_receipt(_path: str) -> None:
        net.on_get = None
        _receipt_missing(disk)  # the disk loses its receipt mid-download

    real_guard = mirror.require_guard
    refused: list[str] = []

    def guard_then_disk_back() -> None:
        try:
            real_guard()
        except mirror.GuardError as exc:
            if not refused:
                refused.append(str(exc))
                disk.receipt()  # back before the single worker starts the next row
            raise

    net.on_get = lose_receipt
    monkeypatch.setattr(mirror, "require_guard", guard_then_disk_back)
    with pytest.raises(mirror.GuardError):
        mirror.fetch("1")
    assert len(refused) == 1
    assert refused[0].startswith("receipt:")
    assert mirror.history_guard(disk.cfg, need_receipt=True) == ""
    assert [net.zip_gets(key) for key in keys] == [1, 0, 0]
    assert list(disk.root.rglob("*.ok")) == []
    assert not (disk.manifests() / "stage1.retry").exists()
    assert not (disk.manifests() / "stage1.complete").exists()


# ---------------------------------------------------------------- the floor: 1.3


def test_below_the_floor_a_file_is_deferred_and_nothing_is_deleted(
    disk: Disk, net: FakeNet, mirror_log: pytest.LogCaptureFixture
) -> None:
    net.publish(monthly(), b"month")
    held = disk.put(daily(day="2026-09-01"), b"d", f"{sha(b'd')} {LM1}\n")
    mirror.build_manifest("1")
    disk.cfg["floor"]["extra_bytes"] = 2**62
    assert mirror.fetch("1") == {"deferred": 1}
    assert net.gets == []
    assert held.exists()
    assert monthly() in (disk.manifests() / "stage1.retry").read_text(encoding="utf-8")
    assert not (disk.manifests() / "stage1.complete").exists()
    assert len([m for m in messages(mirror_log, logging.WARNING) if m.startswith("floor:")]) == 1
    disk.cfg["floor"]["extra_bytes"] = 1000
    assert mirror.fetch("1") == {"ok": 1}
    assert not held.exists()


def test_a_held_file_deferred_by_the_floor_is_a_held_refusal(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"first")
    mirror.build_manifest("1")
    mirror.fetch("1")
    net.publish(monthly(), b"again", lm=LM2)
    mirror.build_manifest("1")
    disk.cfg["floor"]["extra_bytes"] = 2**62
    assert mirror.fetch("1") == {"deferred": 1, "held_refused": 1}
    assert (disk.root / monthly()).read_bytes() == b"first"


def test_the_floor_counts_the_files_in_flight(disk: Disk) -> None:
    fs = os.statvfs(disk.root)
    free = fs.f_bavail * fs.f_frsize
    disk.cfg["floor"] = {"share": 0, "extra_bytes": 0}
    size = free // 2 + free // 8  # one fits; two do not, with an eighth of free space to spare
    floor = mirror.Floor()
    assert floor.take(size)
    assert not floor.take(size)
    floor.give(size)
    assert floor.take(size)


def test_mbit_0_is_no_cap_and_a_cap_is_bytes_per_second(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_wait(_seconds: float) -> NoReturn:
        raise AssertionError("paced without a cap")

    monkeypatch.setattr(mirror, "pause", no_wait)
    mirror.Bucket(0.0).take(10**15)
    cfg = json.loads(json.dumps(disk.cfg))
    cfg["mbit"]["mirror"] = 8
    mirror.configure(cfg)
    rate, root = mirror.RATE_BYTES_S, mirror.ROOT
    assert rate == 1_000_000.0
    assert root == disk.root


@pytest.mark.parametrize("mbit", [1, 2, 8])
def test_a_chunk_larger_than_the_bucket_is_paced_not_stuck(
    mbit: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """mbit.mirror 1 or 2: one CHUNK (262,144 bytes) is more than the bucket holds (125,000 or
    250,000 bytes); the takes still finish, at the cap on average (review finding 1: they waited
    for ever). A fake clock that the recorded pauses advance; no real wait."""
    clock = [0.0]
    waits: list[float] = []

    def advance(seconds: float) -> None:
        waits.append(seconds)
        assert len(waits) <= 100, "the bucket never lets the chunk through"
        clock[0] += seconds

    monkeypatch.setattr(mirror, "mono_s", lambda: clock[0])
    monkeypatch.setattr(mirror, "pause", advance)
    rate = mbit * 1_000_000 / 8
    bucket = mirror.Bucket(rate)
    takes = 20
    for _ in range(takes):
        bucket.take(mirror.CHUNK)
    assert mirror.CHUNK > 250_000
    assert len(waits) <= takes
    assert (takes - 1) * mirror.CHUNK <= rate * clock[0] + rate  # not above the cap (1 s burst)
    assert clock[0] <= takes * mirror.CHUNK / rate  # not slower than the cap


# ---------------------------------------------------------------- run dir, check, help: 1.3


@contextlib.contextmanager
def held(path: Path) -> Iterator[None]:
    """Another process's flock on path (flock locks open file descriptions, not processes)."""
    with path.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def test_locks_live_in_the_run_dir_and_a_held_lock_refuses(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"month")
    disk.run.mkdir(mode=0o700)
    before = tree(disk.mount)
    with held(disk.run / "mirror.lock"):
        assert mirror.main(disk.args("fetch", "1")) == 1
        assert mirror.main(disk.args("sync")) == 1
    assert tree(disk.mount) == before
    assert mirror.main(disk.args("fetch", "1")) == 0
    assert (disk.root / monthly()).exists()
    assert sorted(p.name for p in disk.run.iterdir()) == ["mirror.lock"]
    assert [p for p in disk.root.rglob("*") if p.name.endswith(".lock")] == []


def test_one_loop_at_a_time(disk: Disk, net: FakeNet, pauses: Pauses) -> None:
    disk.run.mkdir(mode=0o700)
    with held(disk.run / "mirror.loop.lock"):
        assert mirror.main(disk.args("loop")) == 1
    assert pauses.waits == []
    assert net.gets == []


def test_check_and_help_touch_no_disk(
    disk: Disk, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def check() -> dict[str, Any]:
        before = tree(disk.base)
        assert mirror.main(disk.args("check")) == 0
        assert tree(disk.base) == before
        assert not disk.run.exists()
        report: dict[str, Any] = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        return report

    before = tree(disk.base)
    with pytest.raises(SystemExit) as helped:
        mirror.main(["--help"])
    assert helped.value.code == 0
    assert tree(disk.base) == before
    assert "loop" in capsys.readouterr().out
    report = check()
    assert (report["guard"], report["active"], report["root"]) == ("ok", True, str(disk.root))
    assert report["unverifiable"] == 0  # no register: none recorded
    _receipt_missing(disk)
    report = check()
    assert (report["guard"], report["active"]) == ("ok", False)
    _marker_missing(disk)
    report = check()
    assert report["guard"].startswith("marker:")
    assert report["active"] is False
    assert report["unverifiable"] is None  # the disk is absent: the register is not read
    seen: dict[str, object] = {}
    monkeypatch.setattr(logging, "basicConfig", lambda **kwargs: seen.update(kwargs))
    assert mirror.main(disk.args("check")) == 0
    assert seen["stream"] is sys.stderr
    assert "filename" not in seen


def test_a_malformed_config_or_another_run_dir_is_refused_with_exit_2(disk: Disk) -> None:
    other = disk.base / "other-run"
    assert mirror.main(["check", "--config", str(disk.config), "--run-dir", str(other)]) == 2
    assert mirror.main(["loop", "--config", str(disk.config), "--run-dir", str(other)]) == 2
    disk.cfg["floor"] = {"share": 0.1}
    disk.write_config()
    assert mirror.main(disk.args("check")) == 2
    assert mirror.main(disk.args("sync")) == 2
    assert not disk.run.exists()
    assert not other.exists()


# ---------------------------------------------------------------- the loop: 1.3


def test_the_loop_waits_for_the_disk_then_resumes_stage_1_at_once(
    disk: Disk, net: FakeNet, pauses: Pauses, mirror_log: pytest.LogCaptureFixture
) -> None:
    net.publish(monthly(), b"month")
    _receipt_missing(disk)
    before = tree(disk.mount)

    def still_nothing_written() -> None:
        assert tree(disk.mount) == before

    pauses.script = [still_nothing_written, still_nothing_written, disk.receipt]
    with pytest.raises(EndLoop):
        mirror.main(disk.args("loop"))
    schedule = mirror.next_sync(NOW_S) - NOW_S
    assert pauses.waits == [300.0, 300.0, 300.0, schedule]
    assert (disk.manifests() / "stage1.complete").exists()
    assert (disk.root / monthly()).read_bytes() == b"month"
    waiting = [m for m in messages(mirror_log, logging.WARNING) if m.startswith("history guard")]
    assert len(waiting) == 1
    assert "receipt:" in waiting[0]
    assert len([m for m in messages(mirror_log, logging.INFO) if "guard: ok" in m]) == 1
    assert not (disk.run / mirror.PROOF_NAME).exists()  # a stage 1 resume is no whole pass


def test_a_guard_failure_during_the_nightly_pass_waits_and_runs_it_again(
    disk: Disk, net: FakeNet, pauses: Pauses, mirror_log: pytest.LogCaptureFixture
) -> None:
    mirror.fetch("1")  # an empty, complete stage 1
    net.publish(monthly(), b"month")

    def lose_receipt(_path: str) -> None:
        net.on_get = None
        _receipt_missing(disk)

    net.on_get = lose_receipt
    pauses.script = [None, disk.receipt]
    with pytest.raises(EndLoop):
        mirror.main(disk.args("loop"))
    schedule = mirror.next_sync(NOW_S) - NOW_S
    assert pauses.waits == [schedule, 300.0, schedule]
    assert net.zip_gets(monthly()) == 2
    assert (disk.root / monthly()).read_bytes() == b"month"
    record = json.loads((disk.run / mirror.PROOF_NAME).read_text(encoding="utf-8"))
    assert record == {
        "tool": "mirror",
        "root": str(disk.root),
        "finished_ms": FIXED_MS,
        "held_refused": 0,
    }
    waiting = [m for m in messages(mirror_log, logging.WARNING) if m.startswith("history guard")]
    assert len(waiting) == 1


@pytest.mark.usefixtures("net")
def test_the_loop_reads_history_json_again_before_every_pass(
    disk: Disk, pauses: Pauses, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR2 integrated review (contracts 6): mirror read history.json once at start, so a deployed
    config (byte cap, floor, rolling window) reached it only after a reload or a reboot, while
    venues and public_market_history read it every pass. The loop now reads it again before each
    pass; a malformed file, or one that names another root, makes it wait without a pass."""
    mirror.fetch("1")  # an empty, complete stage 1: the loop goes to its nightly passes
    seen: list[tuple[float, int]] = []

    def record(_run_dir: Path) -> int:
        seen.append((mirror.RATE_BYTES_S, mirror.growth_window()))
        return 0

    monkeypatch.setattr(mirror, "run_pass", record)

    def deploy_config() -> None:
        disk.cfg["mbit"]["mirror"] = 8
        disk.cfg["rolling"]["growth_window_days"] = 7
        disk.write_config()

    other = disk.cfg | {"root": str(disk.mount / "other")}

    def another_root() -> None:
        disk.config.write_text(json.dumps(other), encoding="utf-8")

    pauses.script = [deploy_config, another_root, disk.write_config]
    with pytest.raises(EndLoop):
        mirror.main(disk.args("loop"))
    schedule = mirror.next_sync(NOW_S) - NOW_S
    assert pauses.waits == [schedule, schedule, 300.0, schedule]
    assert seen == [(1_000_000.0, 7), (1_000_000.0, 7)]  # the deployed values, read each pass
    assert disk.root == mirror.ROOT  # another root waited, never taken


def test_make_dirs_never_makes_a_folder_at_or_above_a_root_gone_after_the_guard(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR2 integrated review (data-safety 6): make_dirs ran mkdir(parents=True) after the guard, so
    a disk that detached between the two, leaving the bare mount point, got the root and its
    folders made again on the device below the mount (the NVMe). Only the missing folders strictly
    below the existing root are made, each alone."""
    monkeypatch.setattr(mirror, "require_guard", lambda: None)  # the guard passed just before
    mirror.make_dirs(disk.root / "data" / "futures")
    assert (disk.root / "data" / "futures").is_dir()
    disk.root.rename(disk.base / "detached")  # the disk went away: the bare mount point is left
    with pytest.raises(mirror.GuardError, match="root-missing"):
        mirror.make_dirs(disk.root / "data" / "futures" / "um")
    assert not disk.root.exists()
    with pytest.raises(mirror.GuardError, match="outside the history root"):
        mirror.make_dirs(disk.mount / "elsewhere")
    assert sorted(path.name for path in disk.mount.iterdir()) == [".trader-history-disk"]


# ---------------------------------------------------------------- the pass record: 4.2


def test_a_clean_sync_writes_the_pass_record_atomically(disk: Disk, net: FakeNet) -> None:
    net.publish(monthly(), b"month")
    assert mirror.main(disk.args("sync")) == 0
    path = disk.run / mirror.PROOF_NAME
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "tool": "mirror",
        "root": str(disk.root),
        "finished_ms": FIXED_MS,
        "held_refused": 0,
    }
    assert path.read_bytes().endswith(b"\n")
    assert sorted(p.name for p in disk.run.iterdir()) == ["mirror.lock", "mirror.pass.json"]
    assert not (disk.root / mirror.PROOF_NAME).exists()
    assert history_move.missing_passes(disk.cfg, FIXED_MS - 1) == ["venues"]


def test_a_held_refusal_withholds_the_pass_record(
    disk: Disk, net: FakeNet, mirror_log: pytest.LogCaptureFixture
) -> None:
    net.publish(monthly(), b"first")
    mirror.build_manifest("1")
    mirror.fetch("1")
    disk.run.mkdir(mode=0o700)
    old = {"tool": "mirror", "root": str(disk.root), "finished_ms": 1, "held_refused": 0}
    (disk.run / mirror.PROOF_NAME).write_text(json.dumps(old), encoding="utf-8")
    net.publish(monthly(), b"again", lm=LM2)
    net.served[monthly()] = b"wrong"
    assert mirror.main(disk.args("sync")) == 0
    assert json.loads((disk.run / mirror.PROOF_NAME).read_text(encoding="utf-8")) == old
    assert any("held files refused" in m for m in messages(mirror_log, logging.WARNING))


# ---------------------------------------------------------------- one guard, one schema


def _functions(path: Path) -> dict[str, str]:
    tree_ = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.name: ast.dump(node, include_attributes=False)
        for node in tree_.body
        if isinstance(node, ast.FunctionDef)
    }


COPIED = (
    "history_guard",
    "config_problem",
    "load_config",
    "floor_bytes",
    "_closed",
    "_abs",
    "_int",
    "_inside",
    "_first",
    "_from_ok",
    "_disk_problem",
    "_paths_problem",
    "_floor_problem",
    "_sections_problem",
    "_rolling_problem",
)


def test_the_guard_and_the_config_checks_are_copies_of_history_move() -> None:
    ours = _functions(PROJECT_ROOT / "deploy/router/mirror.py")
    theirs = _functions(PROJECT_ROOT / "deploy/router/history_move.py")
    for name in COPIED:
        assert ours[name] == theirs[name], name


def test_the_deployed_config_loads_and_malformed_ones_refuse_alike() -> None:
    path = PROJECT_ROOT / "deploy/router/history.json"
    cfg = mirror.load_config(path)
    assert cfg == json.loads(path.read_bytes())
    assert mirror.floor_bytes(cfg, 4_960_386_199_552) == 50 * 10**9
    assert cfg["mbit"]["mirror"] == 0
    changes: list[dict[str, Any]] = [
        {"floor": {"share": 0.1}},
        {"mbit": {"archive": 0, "venues": 0}},
        {"root": "/data/archive"},
        {"schema": 2},
    ]
    for change in changes:
        bad = json.loads(json.dumps(cfg)) | change
        problem = mirror.config_problem(bad)
        assert problem
        assert problem == history_move.config_problem(bad)
    assert re.fullmatch(r"[0-9a-f-]{36}", cfg["disk"]["uuid"])
