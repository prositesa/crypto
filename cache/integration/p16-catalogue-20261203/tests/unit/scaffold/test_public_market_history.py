"""Wire-shaped responses and physical archive/checkpoint recovery controls (Linux legs only).

HISTORY-DESIGN 2.2, 3.1-3.4 and 6.2 (test_public_market_history row): plan format 2 with its
universe evidence, crypto-only classification, scope and floor year, newest-first order, per-file
isolation, the per-chunk floor, no mirror lease, the run-dir worker lock, the history guard before
any write, relative DVOL pages and the daily prune after a sealed monthly. Guard-dependent
controls run the production guard on the test filesystem with a constructed disk UUID (the
history_move guard fixture). No test reads the host clock: utc_ms and wait are replaced.
"""

from __future__ import annotations

import datetime as dt
import errno
import fcntl
import gzip
import hashlib
import io
import json
import logging
import os
import shutil
import signal
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from scripts import public_market_history as history

from tests.unit.scaffold.test_history_guard import Disk, make_disk, tree

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import Self

NOW_MS = 21 * 3_600_000
GB = 10**9


def _zip_bytes(payload: bytes = b"1,100.25,0.01,1,1,1704067200000,true\n") -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("BTCUSDT-aggTrades-2024-01.csv", payload)
    return stream.getvalue()


class Response(io.BytesIO):
    def __init__(
        self, body: bytes, *, status: int = 200, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(body)
        self.status = status
        self.headers = Message()
        for name, value in (headers or {}).items():
            self.headers[name] = value

    def __enter__(self) -> Self:
        return self

    def geturl(self) -> str:
        return history.DVOL_URL


class Peer:
    """FIFO public peer; an exception in either queue is raised at its turn."""

    def __init__(
        self,
        *,
        small: list[bytes | BaseException] | None = None,
        responses: list[Response | BaseException] | None = None,
    ) -> None:
        self.metadata = list(small or [])
        self.responses = list(responses or [])
        self.urls: list[str] = []
        self.requests: list[tuple[str, dict[str, str] | None]] = []

    def small(self, url: str) -> bytes:
        self.urls.append(url)
        value = self.metadata.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value

    def open(self, url: str, headers: dict[str, str] | None = None) -> Response:
        self.requests.append((url, headers))
        value = self.responses.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value


def _row(
    body: bytes,
    *,
    date: str = "2024-01",
    etag: str = '"object-version"',
    symbol: str = "BTCUSDT",
) -> history.Archive:
    period = "monthly" if len(date) == 7 else "daily"
    return history.Archive(
        f"data/futures/um/{period}/aggTrades/{symbol}/{symbol}-aggTrades-{date}.zip",
        len(body),
        "2024-02-05T00:00:00.000Z",
        etag,
    )


def _checksum(body: bytes, row: history.Archive) -> bytes:
    return f"{hashlib.sha256(body).hexdigest()}  {row.key.rsplit('/', 1)[1]}\n".encode("ascii")


def _response(body: bytes, row: history.Archive, *, offset: int = 0) -> Response:
    headers = {"Content-Length": str(len(body)), "ETag": row.etag}
    if offset:
        headers["Content-Range"] = f"bytes {offset}-{row.size - 1}/{row.size}"
    return Response(body, status=206 if offset else 200, headers=headers)


# Every HTTPError _http_error makes, closed after its test by close_http_errors: an HTTPError is a
# response object, and one left open warns ResourceWarning when it is collected, in whichever later
# test the collector runs (the PR2 legs of 2026-11-27 failed ten tests of three files that way).
HTTP_ERRORS: list[urllib.error.HTTPError] = []


@pytest.fixture(autouse=True)
def close_http_errors() -> Iterator[None]:
    yield
    while HTTP_ERRORS:
        HTTP_ERRORS.pop().close()


def _http_error(code: int) -> urllib.error.HTTPError:
    error = urllib.error.HTTPError(history.GET_URL, code, "refused", Message(), None)
    HTTP_ERRORS.append(error)
    return error


def _ready(monkeypatch: pytest.MonkeyPatch) -> None:
    def abundant(_path: object) -> Any:
        return shutil._ntuple_diskusage(1000 * GB, 200 * GB, 800 * GB)

    monkeypatch.setattr(shutil, "disk_usage", abundant)
    monkeypatch.setattr(history, "utc_ms", lambda: NOW_MS)
    monkeypatch.setattr(history, "wait", lambda _seconds: None)
    monkeypatch.setattr(history, "STOP", threading.Event())


def _stop_after(monkeypatch: pytest.MonkeyPatch, count: int) -> list[float]:
    """history.wait records its seconds and sets STOP at its count-th call."""
    waits: list[float] = []

    def recorded(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) >= count:
            history.STOP.set()
            raise history.PausedError("shutdown requested")

    monkeypatch.setattr(history, "wait", recorded)
    return waits


def _seal_receipt(disk: Disk) -> None:
    folder = disk.root / "manifests" / "move"
    folder.mkdir(parents=True)
    receipt = {
        "status": "complete",
        "root": str(disk.root),
        "disk_uuid": disk.cfg["disk"]["uuid"],
        "completed_ms": 0,  # the move completed before every period these tests land
    }
    (folder / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")


@pytest.fixture
def disk(tmp_path: Path) -> Disk:
    """The production guard passes on this disk: marker, fsid, modes and a complete receipt."""
    made = make_disk(tmp_path)
    _seal_receipt(made)
    assert history.history_guard(made.cfg, need_receipt=True) == ""
    return made


def _xml(rows: list[history.Archive], *, truncated: bool = False, marker: str = "") -> bytes:
    entries = "".join(
        f"<Contents><Key>{row.key}</Key><Size>{row.size}</Size>"
        f"<LastModified>{row.modified}</LastModified><ETag>{row.etag}</ETag></Contents>"
        for row in rows
    )
    next_marker = f"<NextMarker>{marker}</NextMarker>" if marker else ""
    return (
        f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        f"{entries}<IsTruncated>{str(truncated).lower()}</IsTruncated>{next_marker}"
        "</ListBucketResult>"
    ).encode()


def _folders_xml(prefix: str, names: list[str], *, truncated: bool = False) -> bytes:
    entries = "".join(
        f"<CommonPrefixes><Prefix>{prefix}{name}/</Prefix></CommonPrefixes>" for name in names
    )
    marker = f"<NextMarker>{prefix}{names[-1]}/</NextMarker>" if truncated else ""
    return (
        f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        f"{entries}<IsTruncated>{str(truncated).lower()}</IsTruncated>{marker}"
        "</ListBucketResult>"
    ).encode()


def _info(
    symbol: str, contract: str = "PERPETUAL", quote: str = "USDT", status: str = "TRADING"
) -> dict[str, Any]:
    return {
        "symbol": symbol,
        "contractType": contract,
        "status": status,
        "quoteAsset": quote,
        "marginAsset": quote,
        "underlyingType": "COIN",
    }


class Bucket:
    """A keyless public peer answering S3 folder and key listings and fapi exchangeInfo."""

    def __init__(
        self,
        archives: list[history.Archive],
        info: list[dict[str, Any]],
        *,
        folders: tuple[str, ...] = (),
    ) -> None:
        self.archives = archives
        self.info = info
        self.folders = folders
        self.urls: list[str] = []
        self.requests: list[tuple[str, dict[str, str] | None]] = []

    def small(self, url: str) -> bytes:
        self.urls.append(url)
        if url == history.EXCHANGE_INFO_URL:
            return json.dumps({"timezone": "UTC", "symbols": self.info}).encode()
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        prefix = query["prefix"][0]
        if "delimiter" in query:
            names = {
                row.key.removeprefix(prefix).split("/")[0]
                for row in self.archives
                if row.key.startswith(prefix)
            }
            return _folders_xml(prefix, sorted(names | set(self.folders)))
        return _xml([row for row in self.archives if row.key.startswith(prefix)])

    def open(self, url: str, headers: dict[str, str] | None = None) -> Response:
        self.requests.append((url, headers))
        raise AssertionError("a listing never downloads")

    def listed(self, symbol: str) -> bool:
        return any(f"/aggTrades/{symbol}/" in urllib.parse.unquote(url) for url in self.urls)


def _scope(**fields: object) -> dict[str, Any]:
    return {"from": "earliest", "earliest_trade_year": None, "first_month": None, **fields}


def _plan(
    rows: list[history.Archive],
    *,
    unresolved: list[dict[str, Any]] | None = None,
    blocked: dict[str, str] | None = None,
    scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A format-2 plan of these selected rows, assembled by the production code."""
    symbols = sorted(
        {row.symbol for row in rows} | {row["key"].split("/")[5] for row in unresolved or []}
    )
    listings = {
        symbol: {
            "owner": history.PLAN_OWNER,
            "symbol": symbol,
            "listed_at_ms": NOW_MS,
            "listed_files": sum(row.symbol == symbol for row in rows),
            "listed_bytes": sum(row.size for row in rows if row.symbol == symbol),
            "rows": [row.identity() for row in rows if row.symbol == symbol],
            "unresolved": [
                item for item in unresolved or [] if item["key"].split("/")[5] == symbol
            ],
        }
        for symbol in symbols
    }
    universe = {
        symbol: {"class": history.INCLUDED, "rule": "exchangeInfo", "status": "TRADING"}
        for symbol in symbols
    }
    return history.assemble_plan(
        universe, {}, {"sha256": "0" * 64}, listings, dict(blocked or {}), scope or _scope()
    )


def _publish_plan(work: history.Work, plan: dict[str, Any]) -> str:
    history.publish(work.state / history.PLAN_NAME, history.canonical(plan), replace=True)
    return hashlib.sha256(history.canonical(plan)).hexdigest()


def _held(root: Path, body: bytes, row: history.Archive) -> Path:
    """A held ZIP sealed by this tool's own verification."""
    path = history.destination(root, row)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    history.Downloader(Peer(), root).verify(path, row, hashlib.sha256(body).hexdigest())
    return path


def test_public_pacing_joins_shutdown_through_its_stop_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waits: list[float | None] = []

    class Interrupt(threading.Event):
        def wait(self, timeout: float | None = None) -> bool:
            waits.append(timeout)
            self.set()
            return super().wait(0)

    def blocking_sleep(_seconds: float) -> None:
        raise AssertionError("pacing must join the shutdown event")

    monkeypatch.setattr(history, "STOP", Interrupt())
    monkeypatch.setattr(history, "monotonic_s", lambda: 0.0)
    monkeypatch.setattr(history, "time", SimpleNamespace(sleep=blocking_sleep))
    with pytest.raises(history.PausedError, match="shutdown requested"):
        history.wait(600)
    assert waits == [1.0]


def test_s3_pagination_uses_actual_marker_and_keeps_actual_sizes() -> None:
    first, second = _row(b"123", date="2024-01"), _row(b"45678", date="2024-02")
    peer = Peer(small=[_xml([first], truncated=True, marker=first.key), _xml([second])])
    prefix = "data/futures/um/monthly/aggTrades/BTCUSDT/"
    assert history.list_prefix(peer, prefix) == [first.identity(), second.identity()]
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(peer.urls[1]).query)["marker"] == [first.key]


def test_s3_repeated_or_outside_prefix_key_refuses_instead_of_looping() -> None:
    row = _row(b"123")
    peer = Peer(small=[_xml([row], truncated=True, marker=row.key), _xml([row])])
    with pytest.raises(history.RefusedError, match="repeated or rolled back"):
        history.list_prefix(peer, "data/futures/um/monthly/aggTrades/BTCUSDT/")
    assert len(peer.urls) == 2
    with pytest.raises(history.RefusedError, match="escaped prefix"):
        history.list_prefix(Peer(small=[_xml([row])]), "data/futures/um/monthly/aggTrades/ETHUSDT/")


def test_folder_listing_follows_delimiter_pages_and_refuses_escaped_prefixes() -> None:
    prefix = history.FOLDER_PREFIXES[0]
    peer = Peer(
        small=[
            _folders_xml(prefix, ["AAAUSDT", "BBBUSDT"], truncated=True),
            _folders_xml(prefix, ["CCCUSDT"]),
        ]
    )
    assert history.list_folders(peer, prefix) == ["AAAUSDT", "BBBUSDT", "CCCUSDT"]
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(peer.urls[1]).query)
    assert query["delimiter"] == ["/"]
    assert query["marker"] == [f"{prefix}BBBUSDT/"]
    other = "data/futures/cm/monthly/aggTrades/"
    with pytest.raises(history.RefusedError, match="escaped prefix"):
        history.list_folders(Peer(small=[_folders_xml(other, ["BTCUSD_PERP"])]), prefix)


def test_plan_format_2_classifies_the_crypto_universe_with_its_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = b"zip"
    rows = [
        _row(body, symbol=symbol)
        for symbol in (
            "BTCUSDT",
            "ETHUSDC",
            "AAPLUSDT",
            "BTCUSDT_250328",
            "LUNAUSDT",
            "FOOBUSD",
            "NEWTYPEUSDT",
            "XYZBTC",
        )
    ]
    info = [
        _info("BTCUSDT"),
        _info("ETHUSDC", quote="USDC"),
        _info("AAPLUSDT", contract="TRADIFI_PERPETUAL"),
        _info("BTCUSDT_250328", contract="CURRENT_QUARTER"),
        _info("NEWTYPEUSDT", contract="FUTURE_TYPE_X"),
        _info("XYZBTC", quote="BTC"),
    ]
    bucket = Bucket(rows, info, folders=("_BAD",))
    plan = history.build_plan(bucket, tmp_path / "state", _scope(), None)
    universe = plan["universe"]["symbols"]
    assert plan["owner"] == history.PLAN_OWNER
    assert plan["format"] == history.PLAN_FORMAT
    assert plan["symbols"] == ["BTCUSDT", "ETHUSDC", "LUNAUSDT"]
    assert {name: entry["class"] for name, entry in universe.items()} == {
        "AAPLUSDT": "tradfi",
        "BTCUSDT": history.INCLUDED,
        "BTCUSDT_250328": "dated",
        "ETHUSDC": history.INCLUDED,
        "FOOBUSD": "quote",
        "LUNAUSDT": history.INCLUDED,
        "NEWTYPEUSDT": history.UNKNOWN,
        "XYZBTC": "quote",
        "_BAD": "invalid",
    }
    assert universe["LUNAUSDT"]["rule"] == universe["FOOBUSD"]["rule"] == "by-name"
    assert universe["BTCUSDT_250328"]["rule"] == "dated-name"
    assert universe["AAPLUSDT"]["contractType"] == "TRADIFI_PERPETUAL"
    assert plan["universe"]["rules"] == history.UNIVERSE_RULES
    evidence = plan["universe"]["exchange_info"]
    raw = json.dumps({"timezone": "UTC", "symbols": info}).encode()
    assert evidence["sha256"] == hashlib.sha256(raw).hexdigest()
    assert evidence["bytes"] == len(raw)
    assert evidence["fetched_at_ms"] == NOW_MS
    assert evidence["contract_types"] == {
        "CURRENT_QUARTER": 1,
        "FUTURE_TYPE_X": 1,
        "PERPETUAL": 3,
        "TRADIFI_PERPETUAL": 1,
    }
    assert set(plan["blocked"]) == {"NEWTYPEUSDT"}
    assert "unknown contractType 'FUTURE_TYPE_X'" in plan["blocked"]["NEWTYPEUSDT"]
    assert {row.symbol for row in history.plan_rows(plan)[0]} == {"BTCUSDT", "ETHUSDC", "LUNAUSDT"}
    for name in ("AAPLUSDT", "BTCUSDT_250328", "FOOBUSD", "NEWTYPEUSDT", "XYZBTC"):
        assert not bucket.listed(name)
    assert bucket.listed("BTCUSDT")
    assert not any("/cm/" in urllib.parse.unquote(url) for url in bucket.urls)
    assert not bucket.requests


def test_tokenized_gold_is_tradfi_whatever_exchange_info_calls_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR2 integrated review (data-safety 1): exchangeInfo lists PAXGUSDT as a plain USDT
    PERPETUAL, so its whole aggTrades history was planned, while venues.py keeps XAUT and PAXG out
    as TradFi on every venue (readme-answers Q-FV-3/30). Tokenized gold is TradFi by its base
    coin, before any contract rule, with the rule recorded and the exchangeInfo fields kept as
    evidence; a later plan without it in exchangeInfo keeps it out too."""
    _ready(monkeypatch)
    rows = [_row(b"zip", symbol=s) for s in ("BTCUSDT", "PAXGUSDT", "XAUTUSDT", "PAXGUSDC")]
    info = [_info("BTCUSDT"), _info("PAXGUSDT"), _info("PAXGUSDC", quote="USDC")]
    bucket = Bucket(rows, info)
    plan = history.build_plan(bucket, tmp_path / "state", _scope(), None)
    universe = plan["universe"]["symbols"]
    assert plan["symbols"] == ["BTCUSDT"]
    for name in ("PAXGUSDT", "XAUTUSDT", "PAXGUSDC"):
        entry = universe[name]
        assert (entry["class"], entry["rule"]) == ("tradfi", history.TOKENIZED_GOLD_RULE), name
        assert not bucket.listed(name)
    assert universe["PAXGUSDT"]["contractType"] == "PERPETUAL"  # the evidence is kept
    assert "XAUT or PAXG" in plan["universe"]["rules"][history.TOKENIZED_GOLD_RULE]
    later = history.build_plan(Bucket(rows, [_info("BTCUSDT")]), tmp_path / "state", _scope(), plan)
    assert later["universe"]["symbols"]["PAXGUSDT"]["class"] == "tradfi"
    assert later["symbols"] == ["BTCUSDT"]


def test_a_delisted_folder_keeps_the_class_an_earlier_listing_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    rows = [_row(b"zip", symbol="AAPLUSDT"), _row(b"zip", symbol="OLDUSDT")]
    first = history.build_plan(
        Bucket(rows, [_info("AAPLUSDT", contract="TRADIFI_PERPETUAL"), _info("OLDUSDT")]),
        tmp_path / "state",
        _scope(),
        None,
    )
    later = history.build_plan(Bucket(rows, []), tmp_path / "state", _scope(), first)
    universe = later["universe"]["symbols"]
    assert universe["AAPLUSDT"]["rule"] == universe["OLDUSDT"]["rule"] == "recorded"
    assert universe["AAPLUSDT"]["class"] == "tradfi"
    assert universe["OLDUSDT"]["class"] == history.INCLUDED
    assert universe["OLDUSDT"]["seen_at_ms"] == NOW_MS
    assert later["symbols"] == ["OLDUSDT"]


def test_complete_actual_monthly_and_daily_listing_precedes_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    monthly = _row(b"monthly")
    covered = _row(b"covered-day", date="2024-01-01")
    uncovered = _row(b"new-day", date="2024-02-01")
    bucket = Bucket([monthly, covered, uncovered], [_info("BTCUSDT")])
    plan = history.build_plan(bucket, tmp_path / "state", _scope(), None)
    assert plan["listed_files"] == 3
    assert plan["listed_bytes"] == monthly.size + covered.size + uncovered.size
    assert plan["selected_bytes"] == monthly.size + uncovered.size
    assert [row.key for row in history.plan_rows(plan)[0]] == [uncovered.key, monthly.key]
    assert not bucket.requests
    plan["rows"][0]["size"] += 1
    with pytest.raises(history.RefusedError, match="durable digest"):
        history.plan_rows(plan)


def test_rows_run_newest_month_first_across_every_symbol() -> None:
    rows = [
        _row(b"a", date="2023-05", symbol="AAAUSDT"),
        _row(b"b", date="2024-02-03", symbol="BBBUSDT"),
        _row(b"c", date="2024-01", symbol="AAAUSDT"),
        _row(b"d", date="2023-11", symbol="BBBUSDT"),
    ]
    plan = _plan(rows)
    assert [row.label_month for row in history.plan_rows(plan)[0]] == [
        "2024-02",
        "2024-01",
        "2023-11",
        "2023-05",
    ]


def test_scope_from_and_the_rolled_off_floor_year_stop_planning_older_months(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    root = disk.root
    assert history.scope_of(disk.cfg, root) == _scope()
    disk.cfg["trades"]["binance"]["from"] = "2024-02"
    assert history.scope_of(disk.cfg, root)["first_month"] == "2024-02"
    floor_year = root / history.FLOOR_YEAR
    floor_year.parent.mkdir(parents=True)
    floor_year.write_text(json.dumps({"schema": 1, "earliest_trade_year": 2025}), encoding="utf-8")
    scope = history.scope_of(disk.cfg, root)
    assert scope == {"from": "2024-02", "earliest_trade_year": 2025, "first_month": "2025-01"}
    part = history.Archive(
        "data/futures/um/monthly/aggTrades/BTCUSDT/"
        "part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip",
        7,
        "2023-12-14T17:44:11.000Z",
        '"export"',
    )
    rows = [_row(b"old", date="2024-12"), _row(b"new", date="2025-01"), part]
    plan = _plan(rows, scope=scope)
    assert [row.key for row in history.plan_rows(plan)[0]] == [rows[1].key, part.key]
    assert plan["out_of_scope_files"] == 1
    assert plan["out_of_scope_bytes"] == rows[0].size
    floor_year.write_text(json.dumps({"earliest_trade_year": "2025"}), encoding="utf-8")
    with pytest.raises(history.RefusedError, match="earliest_trade_year"):
        history.scope_of(disk.cfg, root)


def test_measured_spark_part_is_preserved_without_claiming_dated_coverage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    monthly, daily = _row(b"month"), _row(b"new-day", date="2024-02-01")
    # Exact official listing/HEAD facts captured by DIAG-PUBLIC-S3PARTS-08e1.
    part = history.Archive(
        "data/futures/um/monthly/aggTrades/BTCUSDT/"
        "part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip",
        417496454,
        "2023-12-14T17:44:11.000Z",
        '"f26920d143bf588878fba53f7a2dcc7d-50"',
    )
    bucket = Bucket([monthly, part, daily], [_info("BTCUSDT")])
    plan = history.build_plan(bucket, tmp_path / "state", _scope(), None)
    rows, blocked = history.plan_rows(plan)
    assert {row.key for row in rows} == {monthly.key, daily.key, part.key}
    assert blocked == {}
    assert plan["selected_bytes"] == monthly.size + daily.size + part.size
    assert plan["artifact_bytes"] == part.size
    assert plan["artifacts"] == [
        {**part.identity(), "classification": "unpartitioned-spark-part", "dated_coverage": False}
    ]
    assert plan["unresolved"] == []
    assert part.kind == "spark-part"
    assert part.month is None
    assert monthly.kind == "monthly"
    assert monthly.month == "2024-01"
    assert daily.kind == "daily"
    assert daily.month == "2024-02"
    assert not bucket.requests
    plan["artifacts"][0]["dated_coverage"] = True
    with pytest.raises(history.RefusedError, match="artifact classification differs"):
        history.plan_rows(plan)


def test_spark_artifact_alone_cannot_suppress_daily_history() -> None:
    # The folder says monthly; only a dated canonical monthly object covers a month.
    part = history.Archive(
        "data/futures/um/monthly/aggTrades/BTCUSDT/"
        "part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip",
        417496454,
        "2023-12-14T17:44:11.000Z",
        '"f26920d143bf588878fba53f7a2dcc7d-50"',
    )
    daily = _row(b"data", date="2024-01-01")
    selected = history.select_rows([part, daily])
    assert {row.key for row in selected} == {part.key, daily.key}


def test_spark_artifact_uses_same_official_checksum_size_crc_and_immutable_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    part = history.Archive(
        "data/futures/um/monthly/aggTrades/BTCUSDT/"
        "part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip",
        len(body),
        "2023-12-14T17:44:11.000Z",
        '"fixture-object"',
    )
    peer = Peer(small=[_checksum(body, part)], responses=[_response(body, part)])
    assert history.Downloader(peer, tmp_path).fetch(part) == "downloaded"
    assert history.destination(tmp_path, part).read_bytes() == body
    assert history.unchanged(history.destination(tmp_path, part), part)
    assert history.Downloader(Peer(), tmp_path).fetch(part) == "unchanged"


def _measured_unsorted_month() -> history.Archive:
    return history.Archive(
        "data/futures/um/daily/aggTrades/SOLUSDT/SOLUSDT-aggTrades-2021-03-unsort.zip",
        76383247,
        "2021-04-09T13:46:05.000Z",
        '"25a5bb4c1a0aea8452248fa6d4cadd52-10"',
    )


def _sol_calendar_archive(date: str) -> history.Archive:
    period = "monthly" if len(date) == 7 else "daily"
    return history.Archive(
        f"data/futures/um/{period}/aggTrades/SOLUSDT/SOLUSDT-aggTrades-{date}.zip",
        19,
        "2021-04-09T13:46:05.000Z",
        '"fixture-calendar-version"',
    )


def test_measured_unsorted_month_is_preserved_without_suppressing_dated_daily_coverage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    unsorted = _measured_unsorted_month()
    monthly, daily = _sol_calendar_archive("2021-02"), _sol_calendar_archive("2021-03-01")
    assert history.archive(unsorted.identity(), ["SOLUSDT"]) == unsorted
    assert unsorted.kind == "unsorted-month"
    assert unsorted.month is None
    assert unsorted.label_month == "2021-03"
    bucket = Bucket([monthly, daily, unsorted], [_info("SOLUSDT")])
    plan = history.build_plan(bucket, tmp_path / "state", _scope(), None)
    assert {row.key for row in history.plan_rows(plan)[0]} == {
        monthly.key,
        daily.key,
        unsorted.key,
    }
    assert plan["listed_files"] == plan["selected_files"] == 3
    assert (
        plan["listed_bytes"] == plan["selected_bytes"] == monthly.size + daily.size + unsorted.size
    )
    assert plan["per_symbol_bytes"] == {"SOLUSDT": monthly.size + daily.size + unsorted.size}
    assert plan["artifact_bytes"] == unsorted.size
    assert plan["artifacts"] == [
        {
            **unsorted.identity(),
            "classification": "unpartitioned-unsorted-month",
            "dated_coverage": False,
        }
    ]
    assert plan["unresolved"] == []
    assert not bucket.requests


@pytest.mark.parametrize("invalid", ["month13", "monthly-folder", "different-symbol-name"])
def test_unresolved_zip_is_retained_sized_and_blocks_only_its_own_symbol(
    invalid: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    good = _measured_unsorted_month()
    key = {
        "month13": good.key.replace("2021-03-unsort", "2021-13-unsort"),
        "monthly-folder": good.key.replace("/daily/", "/monthly/"),
        "different-symbol-name": good.key.replace("/SOLUSDT-aggTrades-", "/BTCUSDT-aggTrades-"),
    }[invalid]
    bad = history.Archive(key, good.size, good.modified, good.etag)
    with pytest.raises(history.RefusedError):
        history.archive(bad.identity(), ["SOLUSDT", "BTCUSDT"])
    other = _row(b"other-symbol", symbol="ETHUSDT")
    bucket = Bucket([bad, other], [_info("SOLUSDT"), _info("ETHUSDT")])
    plan = history.build_plan(bucket, tmp_path / "state", _scope(), None)
    rows, blocked = history.plan_rows(plan)
    assert plan["listed_bytes"] == bad.size + other.size
    assert plan["unresolved_bytes"] == bad.size
    assert [row.key for row in rows] == [other.key]
    assert plan["unresolved"][0]["key"] == bad.key
    assert plan["unresolved"][0]["disposition"] == "unresolved-coverage"
    assert set(blocked) == {"SOLUSDT"}
    assert "unresolved ZIP coverage" in blocked["SOLUSDT"]
    plan["unresolved"][0]["size"] += 1
    with pytest.raises(history.RefusedError, match="classification digest differs"):
        history.plan_rows(plan)


@pytest.mark.parametrize("invalid", ["none", "sha", "crc"])
def test_unsorted_month_uses_normal_checksum_crc_publication_and_reuse(
    invalid: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    original = _zip_bytes()
    body = original if invalid == "none" else original.replace(b"100.25", b"100.26", 1)
    measured = _measured_unsorted_month()
    # Physical transfer uses a tiny synthetic ZIP; measured listing bytes are tested separately.
    row = history.archive(
        {
            "key": measured.key,
            "size": len(body),
            "modified": measured.modified,
            "etag": '"fixture-unsorted-zip"',
        },
        ["SOLUSDT"],
    )
    checksum = _checksum(original if invalid == "sha" else body, row)
    peer = Peer(small=[checksum], responses=[_response(body, row)])
    downloader = history.Downloader(peer, tmp_path)
    if invalid != "none":
        with pytest.raises(history.RefusedError, match="SHA256" if invalid == "sha" else "ZIP CRC"):
            downloader.fetch(row)
        assert not history.destination(tmp_path, row).exists()
        assert next(tmp_path.rglob("*.public-history.part")).read_bytes() == body
    else:
        assert downloader.fetch(row) == "downloaded"
        path = history.destination(tmp_path, row)
        assert path.read_bytes() == body
        assert history.unchanged(path, row)
        assert history.Downloader(Peer(), tmp_path).fetch(row) == "unchanged"


def test_a_v1_plan_is_replaced_by_a_fresh_format_2_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    row = _row(b"zip")
    v1 = {"owner": history.OWNER, "inventory_sha256": "0" * 64, "rows": [row.identity()]}
    history.publish(state / history.PLAN_NAME, history.canonical(v1))
    bucket = Bucket([row], [_info("BTCUSDT")])
    plan, rows, blocked, digest = history.load_plan(bucket, state, _scope())
    assert plan["owner"] == history.PLAN_OWNER
    assert rows == [row]
    assert blocked == {}
    assert (state / history.PLAN_NAME).read_bytes() == history.canonical(plan)
    assert digest == hashlib.sha256(history.canonical(plan)).hexdigest()
    assert history.EXCHANGE_INFO_URL in bucket.urls


def test_a_fresh_format_2_plan_is_reused_without_any_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    plan = _plan([_row(b"zip")])
    history.publish(state / history.PLAN_NAME, history.canonical(plan))
    peer = Peer()
    assert history.load_plan(peer, state, _scope())[0] == plan
    assert not peer.urls
    narrowed = {"from": "2024-01", "earliest_trade_year": None, "first_month": "2024-01"}
    bucket = Bucket([_row(b"zip")], [_info("BTCUSDT")])
    assert history.load_plan(bucket, state, narrowed)[0]["scope"] == narrowed
    assert history.EXCHANGE_INFO_URL in bucket.urls


@pytest.mark.parametrize(
    ("changed", "refusal"),
    [
        ("rows-digest", "durable digest"),
        ("unresolved-digest", "classification digest differs"),
        ("owner-symbols", "unique valid names"),
    ],
)
def test_a_day_old_format_2_plan_is_validated_before_any_relisting(
    changed: str, refusal: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    plan = _plan([_row(b"zip")])
    if changed == "rows-digest":
        plan["rows"][0]["size"] += 1
    elif changed == "unresolved-digest":
        plan["unresolved_sha256"] = "0" * 64
    else:
        plan["symbols"] = ["BTCUSDT", "BTCUSDT"]
    state = tmp_path / "state"
    raw = history.canonical(plan)
    history.publish(state / history.PLAN_NAME, raw)
    monkeypatch.setattr(history, "utc_ms", lambda: NOW_MS + history.DAY_MS)
    peer = Peer()
    with pytest.raises(history.RefusedError, match=refusal):
        history.load_plan(peer, state, _scope())
    assert peer.urls == []
    assert (state / history.PLAN_NAME).read_bytes() == raw


def test_relisting_is_daily_for_trading_symbols_and_monthly_for_delisted_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    rows = [_row(b"live", symbol="LIVEUSDT"), _row(b"gone", symbol="GONEUSDT")]
    info = [_info("LIVEUSDT")]
    first = history.build_plan(Bucket(rows, info), state, _scope(), None)
    assert (state / "listings" / "LIVEUSDT.json").exists()
    monkeypatch.setattr(history, "utc_ms", lambda: NOW_MS + history.DAY_MS)
    day = Bucket(rows, info)
    history.build_plan(day, state, _scope(), first)
    assert day.listed("LIVEUSDT")
    assert not day.listed("GONEUSDT")
    monkeypatch.setattr(history, "utc_ms", lambda: NOW_MS + history.RELIST_DELISTED_MS)
    month = Bucket(rows, info)
    history.build_plan(month, state, _scope(), first)
    assert month.listed("GONEUSDT")


def test_listing_plan_and_dvol_files_are_written_only_after_the_guard_admits_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)

    def refuse() -> None:
        raise history.DiskWaitError("marker: gone")

    state = tmp_path / "state"
    bucket = Bucket([_row(b"zip")], [_info("BTCUSDT")])
    with pytest.raises(history.DiskWaitError, match="marker"):
        history.load_plan(bucket, state, _scope(), guard=refuse)
    assert not state.exists()
    pages = history.DVOL(
        Peer(small=[_dvol([[500, 45, 47, 44, 46]], None)]), tmp_path, state, guard=refuse
    )
    with pytest.raises(history.DiskWaitError, match="marker"):
        pages.sync("ETH", 1000)
    assert not list(tmp_path.rglob("*.json.gz"))


def test_noncanonical_zip_is_retained_sized_and_blocks_only_its_symbol_in_the_pass(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    good = _row(body, symbol="ETHUSDT")
    held_back = _row(body)
    noncanonical = {
        "key": "data/futures/um/monthly/aggTrades/BTCUSDT/unexplained-export.zip",
        "size": 41,
        "modified": "2024-02-05T00:00:00.000Z",
        "etag": '"fixture-export-version"',
        "classification": "unknown-zip",
        "disposition": "unresolved-coverage",
        "reason": "invalid archive date",
    }
    plan = _plan(
        [good, held_back],
        unresolved=[noncanonical],
        blocked={"BTCUSDT": "unresolved ZIP coverage: 1 noncanonical ZIP(s)"},
    )
    rows, blocked = history.plan_rows(plan)
    peer = Peer(small=[_checksum(body, good)], responses=[_response(body, good)])
    work = history.Work.of(disk.cfg, peer)
    result = history.fetch_batch(work, rows, "d" * 64, blocked)
    assert (result.traversed, result.complete, result.blocked_rows) == (True, False, 1)
    assert history.destination(disk.root, good).read_bytes() == body
    assert not history.destination(disk.root, held_back).exists()
    assert not (work.state / history.COMPLETE_NAME).exists()


def test_per_file_refusals_are_recorded_skipped_and_retried_without_withholding_others(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    no_checksum, rechecked, resized, gone, good = (
        _row(body, date=f"2024-0{month}") for month in (5, 4, 3, 2, 1)
    )
    for row, data in ((rechecked, body), (resized, body + b"x")):
        path = history.destination(disk.root, row)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    other = body.replace(b"100.25", b"100.26", 1)
    # Sweep 1 re-verifies the held files first, sweep 2 then fetches the missing rows.
    peer = Peer(
        small=[
            _checksum(other, rechecked),
            _http_error(404),
            _checksum(body, gone),
            _checksum(body, good),
        ],
        responses=[_http_error(404), _response(body, good)],
    )
    work = history.Work.of(disk.cfg, peer)
    rows = [no_checksum, rechecked, resized, gone, good]
    result = history.fetch_batch(work, rows, "e" * 64, {})
    assert (result.traversed, result.complete, result.refused) == (True, False, 4)
    refused = history.read_json(work.state / history.REFUSED_NAME)["rows"]
    assert refused[no_checksum.key]["reason"] == "HTTP 404"
    assert refused[gone.key]["reason"] == "HTTP 404"
    assert "SHA256/size mismatch" in refused[rechecked.key]["reason"]
    assert "size differs" in refused[resized.key]["reason"]
    assert {row["count"] for row in refused.values()} == {1}
    assert history.destination(disk.root, rechecked).read_bytes() == body
    assert history.destination(disk.root, resized).read_bytes() == body + b"x"
    assert history.destination(disk.root, good).read_bytes() == body
    assert not (work.state / history.COMPLETE_NAME).exists()
    assert len(peer.urls) == 4  # the resized held file is refused before any request
    retry = Peer(
        small=[_checksum(other, rechecked), _http_error(404), _http_error(404)],
    )
    again = history.fetch_batch(history.Work.of(disk.cfg, retry), rows, "e" * 64, {})
    assert again.refused == 4
    counted = history.read_json(work.state / history.REFUSED_NAME)["rows"]
    assert counted[no_checksum.key]["count"] == 2
    assert counted[no_checksum.key]["first_seen_ms"] == NOW_MS


def test_a_refused_row_is_requested_once_per_traversal_not_once_per_batch(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    refused = _row(body, date="2030-01")
    rows = [refused, *(_row(body, date=f"{2018 + i // 12}-{i % 12 + 1:02d}") for i in range(65))]
    peer = Peer(
        small=[_http_error(404), *(_checksum(body, row) for row in rows[1:])],
        responses=[_response(body, row) for row in rows[1:]],
    )
    work = history.Work.of(disk.cfg, peer)
    first = history.fetch_batch(work, rows, "9" * 64, {})
    assert (first.traversed, first.refused, first.downloaded) == (False, 1, 64)
    second = history.fetch_batch(work, rows, "9" * 64, {})
    assert (second.traversed, second.complete, second.refused) == (True, False, 1)
    assert len(peer.urls) == 66  # the refused .CHECKSUM once: the second batch skipped it
    saved = history.read_json(work.state / history.REFUSED_NAME)
    assert saved["rows"][refused.key]["count"] == 1
    assert saved["open"] is False
    later = Peer(small=[_http_error(404)])
    assert history.fetch_batch(history.Work.of(disk.cfg, later), rows, "9" * 64, {}).refused == 1
    assert len(later.urls) == 1  # the next traversal asks again, once
    assert history.read_json(work.state / history.REFUSED_NAME)["rows"][refused.key]["count"] == 2


def test_http_codes_split_into_file_refusals_and_outages() -> None:
    assert [history.file_level(_http_error(code)) for code in (400, 404, 410)] == [True] * 3
    assert [history.file_level(_http_error(code)) for code in (403, 418, 429, 500, 503)] == [
        False
    ] * 5


def test_a_403_is_retried_as_an_outage_and_never_recorded_as_one_bad_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = Message()
    headers["Retry-After"] = "30"
    refused = urllib.error.HTTPError(history.DVOL_URL, 403, "forbidden", headers, None)
    replies: list[Response | urllib.error.HTTPError] = [refused, Response(b"{}")]
    delays: list[float] = []

    def open_peer(_request: object, *, timeout: int) -> Response:
        assert timeout == 30
        value = replies.pop(0)
        if isinstance(value, urllib.error.HTTPError):
            raise value
        return value

    monkeypatch.setattr(history, "wait", delays.append)
    monkeypatch.setattr(history, "monotonic_s", lambda: 0.0)
    monkeypatch.setattr(history, "utc_ms", lambda: 0)
    monkeypatch.setattr(urllib.request, "urlopen", open_peer)
    assert history.PublicHTTP().small(history.DVOL_URL) == b"{}"
    assert delays == [0.0, 30.0]
    assert not history.file_level(refused)


def test_a_transport_outage_stops_the_pass_without_recording_a_file_refusal(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    first, second = _row(body, date="2024-02"), _row(body)
    # A 403 or 5xx asks one other file (the probe), which fails too: an outage. A transport
    # failure, an IP ban and a rate limit end the pass at once, with no further request.
    for failures in (
        [urllib.error.URLError("network down")],
        [_http_error(503), _http_error(503)],
        [_http_error(403), _http_error(502)],
        [_http_error(418)],
        [_http_error(429)],
    ):
        peer = Peer(small=list(failures))
        with pytest.raises((urllib.error.URLError, urllib.error.HTTPError)):
            history.fetch_batch(history.Work.of(disk.cfg, peer), [first, second], "f" * 64, {})
        assert len(peer.urls) == len(failures)
        assert peer.urls[1:] == [history.GET_URL + second.key + ".CHECKSUM"][: len(failures) - 1]
        assert not peer.requests
        assert not (disk.root / history.STATE / history.REFUSED_NAME).exists()


def test_a_5xx_for_one_held_file_is_its_refusal_while_the_provider_answers_another(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    newer, stuck = _row(body, date="2024-02"), _row(body)
    path = _held(disk.root, body, stuck)
    history.mark_path(path).unlink()  # held without a fresh seal: sweep 1 re-verifies it first
    peer = Peer(
        small=[_http_error(503), _checksum(body, newer), _checksum(body, newer)],
        responses=[_response(body, newer)],
    )
    work = history.Work.of(disk.cfg, peer)
    result = history.fetch_batch(work, [newer, stuck], "4" * 64, {})
    # Before: the 503 ended every batch at this row, so newer was never downloaded.
    assert (result.traversed, result.downloaded, result.refused) == (True, 1, 1)
    names = [url.rsplit("/", 1)[1] for url in peer.urls]
    checksum = [row.key.rsplit("/", 1)[1] + ".CHECKSUM" for row in (stuck, newer)]
    assert names == [checksum[0], checksum[1], checksum[1]]  # the probe asked the newest other row
    refused = history.read_json(work.state / history.REFUSED_NAME)["rows"]
    assert set(refused) == {stuck.key}
    assert refused[stuck.key]["reason"] == (
        "HTTP 503 for this file while the provider answers another"
    )
    assert history.destination(disk.root, newer).read_bytes() == body
    assert path.read_bytes() == body  # the held file is kept as it is


def test_a_held_file_failing_with_eio_is_refused_alone_and_the_batch_downloads_on(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    newer, stuck = _row(body, date="2024-02"), _row(body)
    path = _held(disk.root, body, stuck)
    history.mark_path(path).unlink()
    real_sha = history.file_sha

    def failing(source: Path) -> str:
        if source == path:
            raise OSError(errno.EIO, "Input/output error", str(source))
        return real_sha(source)

    monkeypatch.setattr(history, "file_sha", failing)
    peer = Peer(
        small=[_checksum(body, stuck), _checksum(body, newer)], responses=[_response(body, newer)]
    )
    work = history.Work.of(disk.cfg, peer)
    result = history.fetch_batch(work, [newer, stuck], "5" * 64, {})
    # Before: the EIO of the re-seal ended every batch before any download.
    assert (result.traversed, result.downloaded, result.refused) == (True, 1, 1)
    reason = history.read_json(work.state / history.REFUSED_NAME)["rows"][stuck.key]["reason"]
    assert reason.startswith("local OSError")
    assert "Input/output error" in reason
    assert history.destination(disk.root, newer).read_bytes() == body
    assert path.read_bytes() == body
    assert len(peer.urls) == 2  # an OSError of the file needs no probe


@pytest.mark.parametrize("case", ["disk-gone", "filesystem-full", "no-errno"])
def test_a_re_seal_error_of_a_lost_disk_or_the_whole_filesystem_still_ends_the_pass(
    disk: Disk, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    newer, stuck = _row(body, date="2024-02"), _row(body)
    path = _held(disk.root, body, stuck)
    history.mark_path(path).unlink()
    error = {
        "disk-gone": OSError(errno.EIO, "Input/output error"),
        "filesystem-full": OSError(errno.ENOSPC, "No space left on device"),
        "no-errno": OSError("controlled failure without an errno"),
    }[case]

    def failing(_source: Path) -> str:
        if case == "disk-gone":
            (disk.mount / ".trader-history-disk").unlink()
        raise error

    monkeypatch.setattr(history, "file_sha", failing)
    peer = Peer(small=[_checksum(body, stuck)])
    expected = history.DiskWaitError if case == "disk-gone" else OSError
    with pytest.raises(expected):
        history.fetch_batch(history.Work.of(disk.cfg, peer), [newer, stuck], "3" * 64, {})
    assert len(peer.urls) == 1
    assert not peer.requests
    assert not (disk.root / history.STATE / history.REFUSED_NAME).exists()
    assert path.read_bytes() == body


def test_the_per_chunk_floor_keeps_the_newest_months_and_defers_the_pass(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    monkeypatch.setattr(history, "dvol_batch", lambda _work, _remaining: True)
    body = _zip_bytes()
    newest, oldest = _row(body, date="2024-02"), _row(body)
    floor = disk.cfg["floor"]["extra_bytes"]

    def usage(_path: object) -> Any:
        used = sum(
            path.stat().st_size
            for path in disk.root.rglob("*")
            if path.name.endswith((".zip", ".public-history.part"))
        )
        return shutil._ntuple_diskusage(
            10**12, 10**12 - floor - len(body) + used, floor + len(body) - used
        )

    monkeypatch.setattr(shutil, "disk_usage", usage)
    peer = Peer(
        small=[_checksum(body, newest), _checksum(body, oldest)],
        responses=[_response(body, newest), _response(body, oldest)],
    )
    work = history.Work.of(disk.cfg, peer)
    _publish_plan(work, _plan([oldest, newest]))
    history.one_pass(work)
    assert history.destination(disk.root, newest).read_bytes() == body
    assert not history.destination(disk.root, oldest).exists()
    assert history.read_json(work.state / "status.json")["status"] == "deferred-floor"
    assert not (work.state / history.COMPLETE_NAME).exists()
    assert history.unchanged(history.destination(disk.root, newest), newest)


def _counters(disk: Disk) -> dict[str, dict[str, int]]:
    """<root>/manifests/growth/archive.json, read and checked as history_move roll reads it."""
    path = disk.root / "manifests" / "growth" / "archive.json"
    days, problem = history.growth_load(path, "archive")
    assert problem == ""
    return days


def _growth(sl: int = 0, sd: int = 0, bl: int = 0, bd: int = 0) -> dict[str, int]:
    return {
        "steady_landed": sl,
        "steady_deleted": sd,
        "backfill_landed": bl,
        "backfill_deleted": bd,
    }


JUNE_15 = (dt.date(2024, 6, 15) - dt.date(1970, 1, 1)).days * history.DAY_MS


def test_a_pass_stopped_by_the_floor_counts_nothing_and_still_covers_its_day(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At the floor nothing lands: the pass counts no bytes, yet it flushes its day, so
    history_move roll sees a covered day without growth and its full-disk trigger frees a year
    (the earlier hold and usage-sample scheme made the two wait for each other for ever)."""
    _ready(monkeypatch)
    monkeypatch.setattr(history, "utc_ms", lambda: JUNE_15)
    monkeypatch.setattr(history, "dvol_batch", lambda _work, _remaining: True)
    floor = disk.cfg["floor"]["extra_bytes"]
    monkeypatch.setattr(
        shutil, "disk_usage", lambda _path: shutil._ntuple_diskusage(10**12, 10**12 - floor, floor)
    )
    body = _zip_bytes()
    old = _row(body, date="2024-01")
    peer = Peer(small=[_checksum(body, old)], responses=[_response(body, old)])
    work = history.Work.of(disk.cfg, peer)
    _publish_plan(work, _plan([old]))
    with pytest.raises(history.FloorReached, match="nothing deleted"):
        history.cycle(work)
    assert not history.destination(disk.root, old).exists()
    assert _counters(disk) == {"2024-06-15": _growth()}


def test_capacity_is_reported_never_refused_and_the_floor_is_the_config_rule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = tmp_path / "older-history.zip"
    original.write_bytes(b"preserved")
    monkeypatch.setattr(
        shutil,
        "disk_usage",
        lambda _path: shutil._ntuple_diskusage(1000 * GB, 880 * GB, 120 * GB),
    )
    floor = history.Floor(0.1, 20 * GB)
    assert floor.bytes_for(1000 * GB) == 120 * GB
    report = floor.space(tmp_path, 500 * GB)
    assert report == {
        "free": 120 * GB,
        "total": 1000 * GB,
        "floor": 120 * GB,
        "needed": 500 * GB,
        "room": 0,
        "shortfall": 500 * GB,
    }
    floor.check(tmp_path, 0)
    with pytest.raises(history.FloorReached, match="nothing deleted"):
        floor.check(tmp_path, 1)
    assert (
        history.Floor.of({"floor": {"share": 0, "extra_bytes": 50 * GB}}) == history.DEFAULT_FLOOR
    )
    assert original.read_bytes() == b"preserved"
    assert list(tmp_path.iterdir()) == [original]


def test_no_mirror_lease_a_held_root_lock_never_pauses_history(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    with (disk.root / ".lock").open("a", encoding="utf-8") as mirror:
        fcntl.flock(mirror, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = history.fetch_batch(history.Work.of(disk.cfg, peer), [row], "a" * 64, {})
    assert result.complete
    assert history.destination(disk.root, row).read_bytes() == body
    assert not hasattr(history, "mirror_lease")


def test_the_worker_lock_lives_in_the_run_dir_and_refuses_a_second_worker(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    before = tree(disk.mount)
    disk.run.mkdir(mode=0o700)
    with (disk.run / history.WORKER_LOCK).open("a", encoding="utf-8") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert history.run_worker(disk.config, disk.run, Peer()) == 1
    assert tree(disk.mount) == before
    assert history.WORKER_LOCK == "archive.worker.lock"


def test_a_failing_guard_writes_nothing_and_logs_once_per_verdict_change(
    disk: Disk, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _ready(monkeypatch)
    marker = disk.mount / ".trader-history-disk"
    uuid = marker.read_text(encoding="utf-8")
    marker.unlink()
    before = tree(disk.mount)
    passes: list[history.Work] = []
    waits: list[float] = []

    def guarded_wait(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 3:
            marker.write_text(uuid, encoding="utf-8")

    def one_pass(work: history.Work) -> None:
        passes.append(work)
        history.STOP.set()

    monkeypatch.setattr(history, "wait", guarded_wait)
    monkeypatch.setattr(history, "one_pass", one_pass)
    caplog.set_level(logging.INFO, logger="public-history")
    history.run_loop(disk.config, Peer())
    assert waits == [history.GUARD_RECHECK_S] * 3
    messages = [record.getMessage() for record in caplog.records]
    waiting = [message for message in messages if "WAITING_HISTORY_DISK" in message]
    ready = [message for message in messages if "history disk ready" in message]
    assert len(waiting) == 1
    assert "marker:" in waiting[0]
    assert len(ready) == 1
    assert len(passes) == 1
    marker.unlink()
    assert tree(disk.mount) == before


def test_a_waiting_worker_holds_its_lock_and_creates_nothing_under_the_root(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    (disk.root / "manifests" / "move" / "receipt.json").unlink()
    before = tree(disk.mount)
    _stop_after(monkeypatch, 2)
    assert history.run_worker(disk.config, disk.run, Peer()) == 0
    assert tree(disk.mount) == before
    assert (disk.run / history.WORKER_LOCK).exists()
    assert not (disk.root / history.STATE).exists()


def test_check_is_read_only_and_reports_the_verdict(
    disk: Disk, capsys: pytest.CaptureFixture[str]
) -> None:
    before = tree(disk.mount)
    assert history.main(["check", "--config", str(disk.config)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["guard"] == "ok"
    assert report["root"] == str(disk.root)
    (disk.mount / ".trader-history-disk").unlink()
    assert history.main(["check", "--config", str(disk.config)]) == 0
    assert json.loads(capsys.readouterr().out)["guard"].startswith("marker:")
    disk.config.write_text("{}", encoding="utf-8")
    assert history.main(["check", "--config", str(disk.config)]) == 2
    assert not disk.run.exists()
    assert tree(disk.mount) == [item for item in before if item[0] != ".trader-history-disk"]


def test_a_run_dir_other_than_the_configs_is_refused_for_check_and_loop(
    disk: Disk, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    started: list[Path] = []

    def worker(_config: Path, run_dir: Path, _http: object) -> int:
        started.append(run_dir)
        return 0

    monkeypatch.setattr(history, "run_worker", worker)
    monkeypatch.setattr(signal, "signal", lambda *_args: None)  # no handler of pytest replaced
    other = disk.run.parent / "elsewhere"
    for command in ("check", "loop"):
        # history_move reads only the config's run_dir: another one would hide this worker.
        assert history.main([command, "--config", str(disk.config), "--run-dir", str(other)]) == 2
    assert started == []
    assert capsys.readouterr().out == ""
    assert not other.exists()
    assert not disk.run.exists()
    same = ["check", "--config", str(disk.config), "--run-dir", disk.cfg["run_dir"]]
    assert history.main(same) == 0
    assert json.loads(capsys.readouterr().out)["run_dir"] == disk.cfg["run_dir"]
    assert history.main(["loop", "--config", str(disk.config)]) == 0  # default: the config's
    assert started == [disk.run]


def test_landed_archives_count_steady_or_backfill_by_their_period_and_refusals_count_nothing(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ROLL-GROWTH-COUNTERS: an archive is steady when its period (the day or month its name ends
    with) ended within the 30-day growth window before the day it lands, else backfill; a row
    refused before its bytes lands nothing and counts nothing."""
    _ready(monkeypatch)
    monkeypatch.setattr(history, "utc_ms", lambda: JUNE_15)
    monkeypatch.setattr(history, "dvol_batch", lambda _work, _remaining: True)
    body = _zip_bytes()
    steady = _row(body, date="2024-06-14")  # ended 2024-06-15: steady
    month = _row(body, date="2024-05")  # ended 2024-06-01, 14 days before: steady
    old, refused = _row(body, date="2024-01"), _row(body, date="2023-12")  # backfill
    peer = Peer(
        small=[
            _checksum(body, steady),
            _checksum(body, month),
            _checksum(body, old),
            _http_error(404),
        ],
        responses=[_response(body, steady), _response(body, month), _response(body, old)],
    )
    work = history.Work.of(disk.cfg, peer)
    _publish_plan(work, _plan([steady, month, old, refused]))
    assert history.cycle(work) == "asof-pass-settled"
    assert history.read_json(work.state / history.REFUSED_NAME)["rows"][refused.key]["count"] == 1
    assert _counters(disk) == {"2024-06-15": _growth(sl=2 * len(body), bl=len(body))}
    again = history.Work.of(disk.cfg, Peer(small=[_http_error(404)]))
    assert history.cycle(again) == "asof-pass-settled"  # held rows: nothing lands again
    assert _counters(disk) == {"2024-06-15": _growth(sl=2 * len(body), bl=len(body))}


@pytest.mark.parametrize(
    ("ending", "raised"),
    [
        ("rate-limit", urllib.error.HTTPError),
        ("outage", urllib.error.HTTPError),
        ("transport", urllib.error.URLError),
        ("shutdown", history.PausedError),
    ],
)
def test_backfill_bytes_never_count_as_growth_whatever_failure_ends_the_pass(
    ending: str, raised: type[BaseException], disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A backfill row is counted as backfill when it lands, whatever failure ended an earlier
    pass: before, the backfill hold went on such a failure and came back at the next backfill
    byte, so a burst between two usage samples could count as growth and roll off a year early.
    The failed pass still flushes its day (covered, nothing counted)."""
    _ready(monkeypatch)
    monkeypatch.setattr(history, "utc_ms", lambda: JUNE_15)
    monkeypatch.setattr(history, "dvol_batch", lambda _work, _remaining: True)
    body = _zip_bytes()
    old = _row(body, date="2024-01")  # backfill: its month ended long before the window

    class Watching(Peer):
        def open(self, url: str, headers: dict[str, str] | None = None) -> Response:
            if ending == "shutdown":
                history.STOP.set()  # the copy loop's next check raises PausedError
            return super().open(url, headers)

    failures: dict[str, Response | BaseException] = {
        "rate-limit": _http_error(429),  # PublicHTTP's retries are spent: the pass ends
        "outage": _http_error(503),  # and no other file of the plan answers: not this file's
        "transport": urllib.error.URLError("connection reset"),
        "shutdown": _response(body, old),
    }
    peer = Watching(small=[_checksum(body, old)], responses=[failures[ending]])
    work = history.Work.of(disk.cfg, peer)
    _publish_plan(work, _plan([old]))
    with pytest.raises(raised):
        history.cycle(work)
    assert not history.destination(disk.root, old).exists()
    assert _counters(disk) == {"2024-06-15": _growth()}
    history.STOP.clear()
    resumed = Peer(small=[_checksum(body, old)], responses=[_response(body, old)])
    assert history.cycle(history.Work.of(disk.cfg, resumed)) == "asof-pass-complete"
    assert history.destination(disk.root, old).read_bytes() == body
    assert _counters(disk) == {"2024-06-15": _growth(bl=len(body))}


def _landed_at(path: Path, day: dt.date) -> None:
    """The mtime of a held file: the day it landed (01:00 UTC)."""
    at_ns = ((day - dt.date(1970, 1, 1)).days * history.DAY_MS + 3_600_000) * 1_000_000
    os.utime(path, ns=(at_ns, at_ns))


def test_the_daily_prune_counts_each_deleted_zip_by_the_day_it_landed(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A daily ZIP the prune deletes counts as deleted, steady or backfill by its day against the
    day it landed (its mtime), so a daily that landed steady nets out as steady however long
    after its day the prune runs (PR2 integrated review, data-safety 5); its sidecars never
    landed as data and count nothing."""
    _ready(monkeypatch)
    march = (dt.date(2024, 3, 10) - dt.date(1970, 1, 1)).days * history.DAY_MS
    monkeypatch.setattr(history, "utc_ms", lambda: march)
    body = _zip_bytes()
    monthly = _row(body, date="2024-02")
    _held(disk.root, body, monthly)
    folder = disk.root / history.DAILY_FOLDER / "BTCUSDT"
    folder.mkdir(parents=True)
    landed = {
        "2024-02-28": (b"r" * 30, dt.date(2024, 2, 29)),  # landed the next day: steady
        "2024-02-01": (b"f" * 20, dt.date(2024, 2, 2)),  # steady, 38 days before the prune
        "2024-02-05": (b"o" * 50, dt.date(2024, 3, 8)),  # backfilled 32 days late: backfill
    }
    for day, (data, at) in landed.items():
        path = folder / f"BTCUSDT-aggTrades-{day}.zip"
        path.write_bytes(data)
        _landed_at(path, at)
    (folder / "BTCUSDT-aggTrades-2024-02-05.zip.ok").write_bytes(b"mark")
    work = history.Work.of(disk.cfg, Peer())
    assert history.prune_dailies(work, [monthly]) == 3
    assert list(folder.iterdir()) == []
    assert work.growth.flush() is True
    assert _counters(disk) == {"2024-03-10": _growth(sd=30 + 20, bd=50)}


def test_the_daily_prune_counts_dailies_of_a_month_that_ended_before_the_receipt_as_backfill(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR2 closing review: main's tool fetched dailies for months without a monthly and never
    pruned, so the move brings along dailies of months that ended before its receipt; the first
    traversal after the move seals their monthlies (backfill: they ended before the receipt) and
    the prune deletes the dailies. Each landed the day after its day, so by its landing day it was
    netted out as steady with no steady landing against it, and steady growth read low for a
    window after the move. A deleted daily whose month ended at or before the receipt counts as
    backfill; a daily of the month the receipt falls in keeps the landing-day rule."""
    _ready(monkeypatch)
    march = (dt.date(2024, 3, 10) - dt.date(1970, 1, 1)).days * history.DAY_MS
    monkeypatch.setattr(history, "utc_ms", lambda: march)
    receipt = disk.root / "manifests" / "move" / "receipt.json"
    since = (dt.date(2024, 2, 15) - dt.date(1970, 1, 1)).days * history.DAY_MS
    body = json.loads(receipt.read_bytes()) | {"completed_ms": since}
    receipt.write_text(json.dumps(body), encoding="utf-8")
    data = _zip_bytes()
    january, february = _row(data, date="2024-01"), _row(data, date="2024-02")
    for monthly in (january, february):
        _held(disk.root, data, monthly)
    folder = disk.root / history.DAILY_FOLDER / "BTCUSDT"
    folder.mkdir(parents=True)
    landed = {
        "2024-01-30": (b"j" * 40, dt.date(2024, 1, 31)),  # January ended before the receipt
        "2024-02-10": (b"f" * 30, dt.date(2024, 2, 11)),  # February ended after it: steady
    }
    for day, (zipped, at) in landed.items():
        path = folder / f"BTCUSDT-aggTrades-{day}.zip"
        path.write_bytes(zipped)
        _landed_at(path, at)
    work = history.Work.of(disk.cfg, Peer())
    assert history.prune_dailies(work, [january, february]) == 2
    assert list(folder.iterdir()) == []
    assert work.growth.flush() is True
    assert _counters(disk) == {"2024-03-10": _growth(sd=30, bd=40)}


def test_counts_a_failed_flush_kept_reach_the_next_pass(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR2 review finding 4: every pass made its own counters, so the counts a failed flush keeps
    for the next flush (the guard failing right as a pass ends) were dropped with that pass, the
    deletions of prune_dailies among them (growth then read too high). The next pass's counters
    of the same root take them over."""
    _ready(monkeypatch)
    march = (dt.date(2024, 3, 10) - dt.date(1970, 1, 1)).days * history.DAY_MS
    monkeypatch.setattr(history, "utc_ms", lambda: march)
    body = _zip_bytes()
    monthly = _row(body, date="2024-02")
    _held(disk.root, body, monthly)
    folder = disk.root / history.DAILY_FOLDER / "BTCUSDT"
    folder.mkdir(parents=True)
    daily = folder / "BTCUSDT-aggTrades-2024-02-28.zip"
    daily.write_bytes(b"r" * 30)
    _landed_at(daily, dt.date(2024, 2, 29))  # landed the next day: steady
    work = history.Work.of(disk.cfg, Peer())
    work.growth.flushed_ms = march  # the deletion below does not flush by itself
    assert history.prune_dailies(work, [monthly]) == 1
    receipt = disk.root / "manifests" / "move" / "receipt.json"
    saved = receipt.read_bytes()
    receipt.unlink()  # the guard fails as the pass ends: the counts are kept
    assert work.growth.flush() is False
    receipt.write_bytes(saved)
    assert not (disk.root / "manifests" / "growth").exists()
    following = history.Work.of(disk.cfg, Peer())
    assert following.growth.flush() is True
    assert _counters(disk) == {"2024-03-10": _growth(sd=30)}
    assert following.growth.flush() is True  # taken over once, never counted twice
    assert _counters(disk) == {"2024-03-10": _growth(sd=30)}


def test_a_dvol_page_written_new_is_counted_once_with_its_end_timestamp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    counted: list[tuple[int, int | None]] = []

    def record(nbytes: int, end_ms: int | None) -> None:
        counted.append((nbytes, end_ms))

    row = [1795482240000, 51.89, 51.89, 51.89, 51.89]
    dvol = history.DVOL(
        Peer(small=[_dvol([row], None)]), tmp_path, tmp_path / "state", landed=record
    )
    params = {
        "currency": "BTC",
        "resolution": history.DVOL_RESOLUTION,
        "start_timestamp": 1795482240000,
        "end_timestamp": 1795482272408,
    }
    path = tmp_path / "public-dvol" / "BTC" / history.DVOL_RESOLUTION / "page.json.gz"
    body = dvol.page(path, params)[0]
    assert counted == [(len(body), 1795482272408)]
    assert path.read_bytes() == body
    assert dvol.page(path, params)[0] == body  # read back from the disk: not counted again
    assert counted == [(len(body), 1795482272408)]


@pytest.mark.parametrize("ending", ["healthy", "unreadable-tail", "io-error"])
def test_a_failing_last_status_ends_the_pass_after_its_counters_were_flushed(
    ending: str, disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """one_pass writes the pass's last status line, with the DVOL tails, after cycle returned;
    a failure of that last status (an unreadable DVOL tail, an OSError) ends the pass there and
    waits. cycle has flushed the growth counters by then: the archive that landed is counted
    (backfill) either way."""
    _ready(monkeypatch)
    monkeypatch.setattr(history, "utc_ms", lambda: JUNE_15)
    monkeypatch.setattr(history, "dvol_batch", lambda _work, _remaining: True)
    monkeypatch.setattr(history, "ZIP_BATCH_FILES", 1)
    waits: list[float] = []
    monkeypatch.setattr(history, "wait", waits.append)
    body = _zip_bytes()
    newer, older = _row(body, date="2024-02"), _row(body, date="2024-01")  # both backfill
    peer = Peer(small=[_checksum(body, newer)], responses=[_response(body, newer)])
    work = history.Work.of(disk.cfg, peer)
    _publish_plan(work, _plan([newer, older]))
    if ending == "unreadable-tail":
        tail = work.state / f"dvol-BTC-{history.DVOL_RESOLUTION}-tail.json"
        tail.write_text("{not json", encoding="utf-8")
    elif ending == "io-error":

        def failing(_state: Path) -> dict[str, Any]:
            raise OSError(errno.EIO, "Input/output error")

        monkeypatch.setattr(history, "dvol_tails", failing)
    history.one_pass(work)
    assert history.destination(disk.root, newer).read_bytes() == body
    assert _counters(disk) == {"2024-06-15": _growth(bl=len(body))}
    status = history.read_json(work.state / "status.json")
    if ending == "healthy":
        assert (status["status"], waits) == ("continuing", [])
    else:
        assert (status["status"], waits) == ("refused", [history.REFUSED_WAIT_S])


def test_a_fenced_pass_never_creates_its_root_or_a_folder_outside_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    root = tmp_path / "mount" / "archive"
    root.mkdir(parents=True)
    with history.fenced(root):
        history.mkdir(root / "a" / "b")
        assert (root / "a" / "b").is_dir()
        with pytest.raises(history.RefusedError, match="outside the history root"):
            history.mkdir(tmp_path / "elsewhere" / "x")
        root.rename(tmp_path / "mount" / "away")  # the history disk went away
        with pytest.raises(history.DiskWaitError, match="root-missing"):
            history.publish(root / "manifests" / "public-history" / "status.json", b"{}")
    assert not root.exists()
    assert not (tmp_path / "elsewhere").exists()
    history.mkdir(root / "x")  # outside a pass the helper creates every ancestor, as before
    assert (root / "x").is_dir()


def test_the_fence_alone_stops_a_download_whose_root_vanished_during_the_checksum(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    root = tmp_path / "mount" / "archive"
    root.mkdir(parents=True)

    class Unmounting(Peer):
        def small(self, url: str) -> bytes:
            value = super().small(url)
            root.rename(tmp_path / "mount" / "away")
            return value

    peer = Unmounting(small=[_checksum(body, row)], responses=[_response(body, row)])
    with history.fenced(root), pytest.raises(history.DiskWaitError, match="root-missing"):
        history.Downloader(peer, root).fetch(row)  # its guard admits all: only the fence stops it
    assert not root.exists()
    assert not peer.requests
    assert not list((tmp_path / "mount").rglob("*.public-history.part*"))


def test_a_disk_lost_during_a_request_receives_nothing_and_its_root_is_not_rebuilt(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    monkeypatch.setattr(history, "dvol_batch", lambda _work, _remaining: True)
    body = _zip_bytes()
    row = _row(body)
    away = disk.mount / "away"

    class Unmounting(Peer):
        def small(self, url: str) -> bytes:
            value = super().small(url)
            disk.root.rename(away)  # the history disk goes away during the .CHECKSUM request
            return value

    peer = Unmounting(small=[_checksum(body, row)], responses=[_response(body, row)])
    work = history.Work.of(disk.cfg, peer)
    _publish_plan(work, _plan([row]))
    history.one_pass(work)
    assert not disk.root.exists()
    assert not peer.requests
    assert not list(away.rglob("*.public-history.part*"))
    assert not list(away.rglob("*.zip"))
    assert history.read_json(away / history.STATE / "status.json")["status"] == "preflight"


def test_status_is_published_only_while_the_guard_passes(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    work = history.Work.of(disk.cfg, Peer())
    (disk.mount / ".trader-history-disk").unlink()
    with pytest.raises(history.DiskWaitError, match="marker:"):
        history.report(work, status="fetching")
    assert not (work.state / "status.json").exists()


def test_an_error_of_a_disk_gone_mid_pass_waits_for_the_guard_not_ten_minutes(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    waits: list[float] = []
    monkeypatch.setattr(history, "wait", waits.append)
    marker = disk.mount / ".trader-history-disk"
    uuid = marker.read_text(encoding="utf-8")
    calls: list[int] = []

    def failing(_work: history.Work) -> str:
        calls.append(1)
        if len(calls) == 1:
            marker.unlink()  # the disk goes away, the pass sees an I/O error
        raise OSError(5, "Input/output error")

    monkeypatch.setattr(history, "cycle", failing)
    work = history.Work.of(disk.cfg, Peer())
    history.one_pass(work)
    assert waits == []  # back to run_loop: its guard wait is 5 minutes, logged once
    assert not (work.state / "status.json").exists()
    marker.write_text(uuid, encoding="utf-8")
    history.one_pass(work)
    assert waits == [history.REFUSED_WAIT_S]
    assert history.read_json(work.state / "status.json")["status"] == "refused"


def test_an_http_error_answer_a_handler_consumes_is_closed_there(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An HTTPError holds its response: the one that ends a pass (one_pass) and the one DVOL is
    refused on (dvol_pass) are closed where they are consumed, not left to the garbage collector
    (which closes it later with a ResourceWarning)."""
    _ready(monkeypatch)
    waits: list[float] = []
    monkeypatch.setattr(history, "wait", waits.append)
    ended, refused = _http_error(503), _http_error(429)

    def failing(_work: history.Work) -> str:
        raise ended

    def dvol_failing(_work: history.Work, _remaining: int) -> bool:
        raise refused

    monkeypatch.setattr(history, "cycle", failing)
    monkeypatch.setattr(history, "dvol_batch", dvol_failing)
    work = history.Work.of(disk.cfg, Peer())
    history.one_pass(work)
    assert waits == [history.REFUSED_WAIT_S]
    assert history.read_json(work.state / "status.json")["status"] == "refused"
    assert ended.closed
    assert history.dvol_pass(work, 0) == (False, "HTTPError: HTTP Error 429: refused")
    assert refused.closed


def test_a_blocked_symbol_re_seals_its_held_files_and_downloads_nothing_new(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    good = _row(body, symbol="ETHUSDT")
    missing, moved = _row(body), _row(body, date="2023-12")
    path = history.destination(disk.root, moved)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)  # moved from the NVMe: held, no fresh seal
    plan = _plan(
        [good, missing, moved],
        blocked={"BTCUSDT": "unresolved ZIP coverage: 1 noncanonical ZIP(s)"},
    )
    rows, blocked = history.plan_rows(plan)
    peer = Peer(
        small=[_checksum(body, moved), _checksum(body, good)], responses=[_response(body, good)]
    )
    result = history.fetch_batch(history.Work.of(disk.cfg, peer), rows, "6" * 64, blocked)
    assert (result.traversed, result.complete, result.blocked_rows) == (True, False, 1)
    assert history.unchanged(path, moved)
    assert not history.destination(disk.root, missing).exists()
    assert history.destination(disk.root, good).read_bytes() == body
    assert len(peer.requests) == 1


def test_a_year_rolled_off_during_the_pass_is_not_downloaded(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    newer, older = _row(body, date="2025-01"), _row(body, date="2024-12")
    floor_year = disk.root / history.FLOOR_YEAR

    class Rolling(Peer):
        def small(self, url: str) -> bytes:
            # history_move writes floor-year.json, then deletes 2024, while this pass runs.
            floor_year.parent.mkdir(parents=True, exist_ok=True)
            floor_year.write_text(
                json.dumps({"schema": 1, "earliest_trade_year": 2025}), encoding="utf-8"
            )
            return super().small(url)

    peer = Rolling(small=[_checksum(body, newer)], responses=[_response(body, newer)])
    result = history.fetch_batch(history.Work.of(disk.cfg, peer), [newer, older], "8" * 64, {})
    assert (result.traversed, result.complete, result.rolled_off) == (True, False, 1)
    assert history.destination(disk.root, newer).read_bytes() == body
    assert not history.destination(disk.root, older).exists()
    assert len(peer.urls) == 1


def test_a_year_rolled_off_during_its_download_is_not_published(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR2 integrated review (contracts 3, data-safety 4): skipped() reads floor-year.json only
    before a fetch. history_move roll writes floor-year.json, lists the year's files, then deletes
    them; a download of that year that passed skipped() before the floor moved and was linked
    into place after the listing landed after the deletion: an orphan of a rolled year, which the
    next roll (smallest year first) spends its one-year step on while the disk stays full.
    The floor year is read again right before the link: the ZIP is not published, its part goes,
    and the pass counts the row as rolled off."""
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body, date="2024-12")
    floor_year = disk.root / history.FLOOR_YEAR

    class Rolling(Peer):
        def open(self, url: str, headers: dict[str, str] | None = None) -> Response:
            # history_move roll writes floor-year.json while this ZIP downloads.
            floor_year.parent.mkdir(parents=True, exist_ok=True)
            floor_year.write_text(
                json.dumps({"schema": 1, "earliest_trade_year": 2025}), encoding="utf-8"
            )
            return super().open(url, headers)

    peer = Rolling(small=[_checksum(body, row)], responses=[_response(body, row)])
    result = history.fetch_batch(history.Work.of(disk.cfg, peer), [row], "9" * 64, {})
    assert (result.traversed, result.complete) == (True, False)
    assert (result.downloaded, result.rolled_off, result.refused) == (0, 1, 0)
    path = history.destination(disk.root, row)
    assert not path.exists()
    assert not history.part_path(path).exists()
    assert not history.partial_state(history.part_path(path)).exists()
    assert len(peer.requests) == 1  # fetched once before the floor moved, never published


def test_an_unreadable_floor_year_at_the_landing_admission_ends_the_pass_unrecorded(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR2 integrated fix-verify (finding 4): floor-year.json unreadable when Batch.in_floor read it
    right before the link raised RefusedError, which fetch_one recorded as this row's refusal while
    the pass went on; skipped() ends the pass on the same error. It ends the pass now: no refusal
    recorded, nothing published, the verified part kept for the next pass."""
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body, date="2024-12")
    floor_year = disk.root / history.FLOOR_YEAR

    class Breaking(Peer):
        def open(self, url: str, headers: dict[str, str] | None = None) -> Response:
            # floor-year.json turns unreadable while this ZIP downloads
            floor_year.parent.mkdir(parents=True, exist_ok=True)
            floor_year.write_text("{not json", encoding="utf-8")
            return super().open(url, headers)

    peer = Breaking(small=[_checksum(body, row)], responses=[_response(body, row)])
    work = history.Work.of(disk.cfg, peer)
    with pytest.raises(history.FloorYearError, match="unreadable checkpoint"):
        history.fetch_batch(work, [row], "9" * 64, {})
    assert not (work.state / history.REFUSED_NAME).exists()
    path = history.destination(disk.root, row)
    assert not path.exists()
    assert history.part_path(path).stat().st_size == len(body)
    assert len(peer.requests) == 1


def test_held_files_are_re_sealed_before_any_download_of_the_batch(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    moved = _row(body, date="2017-01")
    rows = [*(_row(body, date=f"{2018 + i // 12}-{i % 12 + 1:02d}") for i in range(65)), moved]
    path = history.destination(disk.root, moved)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    peer = Peer(
        small=[_checksum(body, moved), *(_checksum(body, row) for row in rows[:64])],
        responses=[_response(body, row) for row in rows[:64]],
    )
    first = history.fetch_batch(history.Work.of(disk.cfg, peer), rows, "7" * 64, {})
    assert (first.traversed, first.downloaded) == (False, 64)
    assert peer.urls[0].endswith(moved.key + ".CHECKSUM")  # the oldest held file goes first
    assert history.unchanged(path, moved)


def test_a_dvol_refusal_is_reported_and_the_aggtrades_pass_goes_on(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)

    def refused(_work: history.Work, _remaining: int) -> bool:
        raise history.RefusedError("DVOL checkpoint identity differs")

    monkeypatch.setattr(history, "dvol_batch", refused)
    body = _zip_bytes()
    row = _row(body)
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    work = history.Work.of(disk.cfg, peer)
    _publish_plan(work, _plan([row]))
    assert history.cycle(work) == "asof-pass-settled"
    assert history.destination(disk.root, row).read_bytes() == body
    status = history.read_json(work.state / "status.json")
    assert (status["status"], status["complete"]) == ("pass", True)
    assert "DVOL checkpoint identity differs" in status["dvol_refused"]


def test_an_unknown_contract_type_blocks_only_a_usdt_or_usdc_symbol() -> None:
    assert history.by_contract(_info("NEWUSDT", contract="FUTURE_TYPE_X")) == history.UNKNOWN
    other = _info("NEWBUSD", contract="FUTURE_TYPE_X", quote="BUSD")
    assert history.by_contract(other) == "quote"
    mixed = {**_info("MIXUSDT", contract="FUTURE_TYPE_X"), "marginAsset": "BTC"}
    assert history.by_contract(mixed) == "quote"


def test_a_daily_zip_goes_only_after_its_monthly_holds_a_sealed_mark(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    monthly = _row(body)
    folder = disk.root / history.DAILY_FOLDER / "BTCUSDT"
    folder.mkdir(parents=True)
    names = {
        "covered": "BTCUSDT-aggTrades-2024-01-01.zip",
        "covered-mark": "BTCUSDT-aggTrades-2024-01-01.zip.public-history.ok.json",
        "mirror-mark": "BTCUSDT-aggTrades-2024-01-01.zip.ok",
        "second": "BTCUSDT-aggTrades-2024-01-02.zip",
        "owned-part": "BTCUSDT-aggTrades-2024-01-03.zip.public-history.part",
        "owned-state": "BTCUSDT-aggTrades-2024-01-03.zip.public-history.part.json",
        "unowned-part": "BTCUSDT-aggTrades-2024-01-04.zip.public-history.part",
        "other-month": "BTCUSDT-aggTrades-2024-02-01.zip",
        "unsorted": "BTCUSDT-aggTrades-2024-01-unsort.zip",
    }
    for label, name in names.items():
        content = json.dumps({"owner": history.OWNER}) if label == "owned-state" else label
        (folder / name).write_text(content, encoding="utf-8")
    rows = [monthly]
    work = history.Work.of(disk.cfg, Peer())
    assert history.prune_dailies(work, rows) == 0
    assert sorted(path.name for path in folder.iterdir()) == sorted(names.values())
    _held(disk.root, body, monthly)
    assert history.prune_dailies(work, rows) == 2
    assert sorted(path.name for path in folder.iterdir()) == sorted(
        [names["unowned-part"], names["other-month"], names["unsorted"]]
    )
    assert history.destination(disk.root, monthly).read_bytes() == body


def test_the_daily_prune_refuses_while_the_guard_fails(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    monthly = _row(body)
    _held(disk.root, body, monthly)
    daily = disk.root / history.DAILY_FOLDER / "BTCUSDT" / "BTCUSDT-aggTrades-2024-01-01.zip"
    daily.parent.mkdir(parents=True)
    daily.write_bytes(b"daily")
    (disk.mount / ".trader-history-disk").unlink()
    with pytest.raises(history.DiskWaitError, match="marker:"):
        history.prune_dailies(history.Work.of(disk.cfg, Peer()), [monthly])
    assert daily.read_bytes() == b"daily"


def test_owner_v1_records_still_load_beside_the_plan_v2_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    assert history.OWNER == "public-market-history-v1"
    assert history.PLAN_OWNER == "public-market-history-plan-v2"
    body = _zip_bytes()
    row = _row(body)
    path = _held(tmp_path, body, row)
    assert history.read_json(history.mark_path(path))["owner"] == history.OWNER
    assert history.unchanged(path, row)
    part = history.part_path(tmp_path / "kept.zip")
    part.write_bytes(body[:9])
    sha = hashlib.sha256(body).hexdigest()
    history.checkpoint(part, row, sha, hashlib.sha256(body[:9]), 9)
    assert history.resume(part, row, sha)[1] == 9
    plan = _plan([row])
    plan["owner"] = history.OWNER
    with pytest.raises(history.RefusedError, match="format-2"):
        history.plan_rows(plan)


@pytest.mark.parametrize(
    ("status", "headers", "message"),
    [
        (200, {"Content-Length": "7", "Content-Range": "bytes 3-9/10"}, "Range/status"),
        (206, {"Content-Length": "7", "Content-Range": "bytes 2-8/10"}, "Content-Range"),
        (206, {"Content-Length": "6", "Content-Range": "bytes 3-9/10"}, "Content-Length"),
        (
            206,
            {"Content-Length": "7", "Content-Range": "bytes 3-9/10", "ETag": '"changed"'},
            "ETag",
        ),
        (
            206,
            {"Content-Length": "7", "Content-Range": "bytes 3-9/10", "Content-Encoding": "gzip"},
            "encoded ZIP",
        ),
    ],
)
def test_resume_requires_exact_http_range_status_length_version(
    status: int, headers: dict[str, str], message: str
) -> None:
    row = _row(b"0123456789", etag="")
    if message == "ETag":
        row = _row(b"0123456789")
    with pytest.raises(history.RefusedError, match=message):
        history.check_response(Response(b"3456789", status=status, headers=headers), row, 3)
    history.check_response(_response(b"3456789", row, offset=3), row, 3)


def test_download_verifies_real_zip_sha_and_reuses_unchanged_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    downloader = history.Downloader(peer, tmp_path)
    assert downloader.fetch(row) == "downloaded"
    path = history.destination(tmp_path, row)
    assert path.read_bytes() == body
    assert history.unchanged(path, row)
    assert downloader.fetch(row) == "unchanged"
    assert len(peer.urls) == len(peer.requests) == 1
    assert not list(tmp_path.rglob("*.public-history.part*"))


@pytest.mark.parametrize("invalid", ["sha", "crc", "filename"])
def test_official_checksum_and_actual_zip_crc_both_guard_publication(
    invalid: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    original = _zip_bytes()
    body = original
    if invalid in {"sha", "crc"}:
        body = original.replace(b"100.25", b"100.26", 1)
    row = _row(body)
    checksum = _checksum(original if invalid == "sha" else body, row)
    if invalid == "filename":
        checksum = checksum.replace(b"BTCUSDT-aggTrades-2024-01.zip", b"other.zip")
    peer = Peer(small=[checksum], responses=[_response(body, row)])
    with pytest.raises(
        history.RefusedError,
        match={"sha": "SHA256", "crc": "ZIP CRC", "filename": "CHECKSUM"}[invalid],
    ):
        history.Downloader(peer, tmp_path).fetch(row)
    assert not history.destination(tmp_path, row).exists()
    if invalid != "filename":
        assert next(tmp_path.rglob("*.public-history.part")).read_bytes() == body
    else:
        assert not peer.requests


def test_a_non_ascii_checksum_is_a_refusal_of_that_file() -> None:
    row = _row(b"zip")
    with pytest.raises(history.RefusedError, match="not ASCII"):
        history.expected_sha(Peer(small=["é".encode()]), row)


def test_interrupted_transfer_resumes_actual_durable_prefix_with_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)

    class Interrupted(Response):
        def read(self, size: int | None = -1) -> bytes:
            if self.tell():
                raise OSError("controlled interrupted transport")
            amount = 17 if size is None or size < 0 else min(size, 17)
            return super().read(amount)

    interrupted = Interrupted(body, headers={"Content-Length": str(len(body)), "ETag": row.etag})
    peer = Peer(small=[_checksum(body, row)], responses=[interrupted])
    with pytest.raises(OSError, match="interrupted transport"):
        history.Downloader(peer, tmp_path).fetch(row)
    part = next(tmp_path.rglob("*.public-history.part"))
    assert part.read_bytes() == body[:17]
    assert history.read_json(history.partial_state(part))["offset"] == 17
    resumed = Peer(small=[_checksum(body, row)], responses=[_response(body[17:], row, offset=17)])
    assert history.Downloader(resumed, tmp_path).fetch(row) == "downloaded"
    assert resumed.requests[0][1] == {
        "Accept-Encoding": "identity",
        "Range": "bytes=17-",
        "If-Match": row.etag,
    }
    assert history.destination(tmp_path, row).read_bytes() == body


def test_resume_server_ignored_range_preserves_partial_without_appending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    path = history.destination(tmp_path, row)
    path.parent.mkdir(parents=True)
    part = path.with_name(path.name + ".public-history.part")
    prefix = body[:19]
    part.write_bytes(prefix)
    sha = hashlib.sha256(body).hexdigest()
    history.checkpoint(part, row, sha, hashlib.sha256(prefix), len(prefix))
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    with pytest.raises(history.RefusedError, match="Range/status"):
        history.Downloader(peer, tmp_path).fetch(row)
    assert part.read_bytes() == prefix
    assert not path.exists()


@pytest.mark.parametrize("extra", [False, True])
def test_actual_response_body_must_have_exact_listed_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, extra: bool
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    wire = body + b"unexpected" if extra else body[:-7]
    response = Response(wire, headers={"Content-Length": str(row.size), "ETag": row.etag})
    peer = Peer(small=[_checksum(body, row)], responses=[response])
    with pytest.raises(history.RefusedError, match=r"body (exceeds|ended before)"):
        history.Downloader(peer, tmp_path).fetch(row)
    assert not history.destination(tmp_path, row).exists()
    part = next(tmp_path.rglob("*.public-history.part"))
    assert part.read_bytes() == (body if extra else wire)


def test_owned_uncheckpointed_tail_after_file_sync_is_hashed_once_and_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    path = history.destination(tmp_path, row)
    path.parent.mkdir(parents=True)
    part = path.with_name(path.name + ".public-history.part")
    part.write_bytes(body[:11])
    sha = hashlib.sha256(body).hexdigest()
    history.checkpoint(part, row, sha, hashlib.sha256(body[:11]), 11)
    with part.open("ab") as handle:
        handle.write(body[11:29])
        handle.flush()
        os.fsync(handle.fileno())
    resumed = Peer(small=[_checksum(body, row)], responses=[_response(body[29:], row, offset=29)])
    assert history.Downloader(resumed, tmp_path).fetch(row) == "downloaded"
    headers = resumed.requests[0][1]
    assert headers is not None
    assert headers["Range"] == "bytes=29-"
    assert path.read_bytes() == body


def test_final_link_before_receipt_recovers_and_cleans_only_its_owned_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    path = history.destination(tmp_path, row)
    part = path.with_name(path.name + ".public-history.part")
    real_sync = history.fsync_dir

    def interrupted(folder: Path) -> None:
        if folder == path.parent and path.exists() and part.exists():
            raise OSError("controlled final publication directory-sync failure")
        real_sync(folder)

    monkeypatch.setattr(history, "fsync_dir", interrupted)
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    with pytest.raises(OSError, match="publication directory-sync"):
        history.Downloader(peer, tmp_path).fetch(row)
    assert path.read_bytes() == part.read_bytes() == body
    assert not history.mark_path(path).exists()
    monkeypatch.setattr(history, "fsync_dir", real_sync)
    recovered = Peer(small=[_checksum(body, row)])
    assert history.Downloader(recovered, tmp_path).fetch(row) == "rechecked"
    assert path.read_bytes() == body
    assert not part.exists()
    assert not history.partial_state(part).exists()
    assert history.unchanged(path, row)
    assert not recovered.requests


@pytest.mark.parametrize("change", ["changed-prefix", "rollback"])
def test_changed_or_rolled_back_partial_cannot_supply_a_durable_prefix(
    change: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    part = tmp_path / "owned.public-history.part"
    part.write_bytes(body[:20])
    sha = hashlib.sha256(body).hexdigest()
    history.checkpoint(part, row, sha, hashlib.sha256(body[:20]), 20)
    changed = b"x" + body[1:20] if change == "changed-prefix" else body[:10]
    part.write_bytes(changed)
    with pytest.raises(history.RefusedError, match=r"changed|rollback"):
        history.resume(part, row, sha)
    assert part.read_bytes() == changed


def test_partial_truncation_between_stat_and_read_refuses_at_first_eof(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    part = tmp_path / "owned.public-history.part"
    part.write_bytes(body[:20])
    sha = hashlib.sha256(body).hexdigest()
    history.checkpoint(part, row, sha, hashlib.sha256(body[:20]), 20)
    real_open = Path.open

    def truncation_at_open(
        path: Path,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> Any:
        if path == part and mode == "rb":
            part.write_bytes(body[:5])
        return real_open(path, mode, buffering, encoding, errors, newline)

    monkeypatch.setattr(Path, "open", truncation_at_open)
    with pytest.raises(history.RefusedError, match="truncated during durable-prefix read"):
        history.resume(part, row, sha)
    assert part.read_bytes() == body[:5]


def test_receipt_stat_change_or_provider_version_change_requires_full_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    path = history.destination(tmp_path, row)
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    history.Downloader(Peer(), tmp_path).verify(path, row, hashlib.sha256(body).hexdigest())
    previous = path.stat()
    path.write_bytes(body.replace(b"100.25", b"100.26", 1))
    os.utime(path, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    assert not history.unchanged(path, row)
    peer = Peer(small=[_checksum(body, row)])
    with pytest.raises(history.RefusedError, match="SHA256"):
        history.Downloader(peer, tmp_path).fetch(row)
    path.write_bytes(body)
    changed_version = _row(body, etag='"republished-version"')
    peer = Peer(small=[_checksum(body, changed_version)])
    assert history.Downloader(peer, tmp_path).fetch(changed_version) == "rechecked"
    assert history.unchanged(path, changed_version)
    assert not peer.requests


def test_same_size_foreign_write_after_verification_never_reuses_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The physical kernel's coarse timestamp window must not hide changed bytes."""
    _ready(monkeypatch)
    body = _zip_bytes()
    changed = body.replace(b"100.25", b"100.26", 1)
    assert changed != body
    assert len(changed) == len(body)
    row = _row(body)
    path = history.destination(tmp_path, row)
    path.parent.mkdir(parents=True)
    observations = []
    for _ in range(32):
        path.write_bytes(body)
        history.Downloader(Peer(), tmp_path).verify(path, row, hashlib.sha256(body).hexdigest())
        before = path.stat()
        path.write_bytes(changed)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        after = path.stat()
        actual = path.read_bytes()
        observations.append(
            {
                "before": [
                    before.st_dev,
                    before.st_ino,
                    before.st_size,
                    before.st_mtime_ns,
                    before.st_ctime_ns,
                ],
                "after": [
                    after.st_dev,
                    after.st_ino,
                    after.st_size,
                    after.st_mtime_ns,
                    after.st_ctime_ns,
                ],
                "bytes_changed": actual == changed and actual != body,
                "original_sha256": hashlib.sha256(body).hexdigest(),
                "current_sha256": hashlib.sha256(actual).hexdigest(),
                "cache_accepted": history.unchanged(path, row),
            }
        )
    assert not any(item["cache_accepted"] for item in observations), json.dumps(observations)


def test_legacy_unsealed_receipt_requires_one_full_recheck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    path = history.destination(tmp_path, row)
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    history.Downloader(Peer(), tmp_path).verify(path, row, hashlib.sha256(body).hexdigest())
    receipt = history.read_json(history.mark_path(path))
    receipt.pop("verified_after_ctime_ns")
    history.publish(history.mark_path(path), history.canonical(receipt), replace=True)
    assert not history.unchanged(path, row)
    peer = Peer(small=[_checksum(body, row)])
    assert history.Downloader(peer, tmp_path).fetch(row) == "rechecked"
    assert history.unchanged(path, row)
    assert history.Downloader(Peer(), tmp_path).fetch(row) == "unchanged"


def test_filesystem_barrier_is_bounded_and_joins_shutdown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    path = tmp_path / "archive.zip"
    path.write_bytes(b"retained")
    before = history.fingerprint(path)
    real_fstat = os.fstat

    def stalled(fd: int) -> SimpleNamespace:
        actual = real_fstat(fd)
        return SimpleNamespace(st_dev=actual.st_dev, st_ctime_ns=before[-1])

    monkeypatch.setattr(os, "fstat", stalled)
    ticks = iter([0.0, 0.0, 1.0])
    monkeypatch.setattr(history, "monotonic_s", lambda: next(ticks))
    with pytest.raises(history.RefusedError, match="ctime did not advance"):
        history.verification_barrier(path, before)
    assert path.read_bytes() == b"retained"
    monkeypatch.setattr(history, "monotonic_s", lambda: 0.0)
    monkeypatch.setattr(history.STOP, "wait", lambda _seconds: True)
    with pytest.raises(history.PausedError, match="shutdown requested"):
        history.verification_barrier(path, before)


@pytest.mark.parametrize(("hour", "minute"), [(20, 59), (21, 0), (0, 0), (2, 59), (3, 0), (12, 0)])
def test_history_downloads_verified_archive_at_all_hours_without_bandwidth_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hour: int, minute: int
) -> None:
    _ready(monkeypatch)
    stamp = int(dt.datetime(2024, 1, 1, hour, minute, tzinfo=dt.UTC).timestamp() * 1000)
    monkeypatch.setattr(history, "utc_ms", lambda: stamp)
    waits: list[float] = []
    monkeypatch.setattr(history, "wait", waits.append)
    body = _zip_bytes()
    row = _row(body)
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    assert history.Downloader(peer, tmp_path).fetch(row) == "downloaded"
    assert history.destination(tmp_path, row).read_bytes() == body
    assert history.read_json(history.mark_path(history.destination(tmp_path, row)))["sha256"] == (
        hashlib.sha256(body).hexdigest()
    )
    assert waits == []


def test_an_optional_byte_cap_paces_the_transfer_through_the_stop_aware_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    waits: list[float] = []
    monkeypatch.setattr(history, "wait", waits.append)
    monkeypatch.setattr(history, "monotonic_s", lambda: 0.0)
    body = _zip_bytes()
    row = _row(body)
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    assert history.Downloader(peer, tmp_path, mbit=1).fetch(row) == "downloaded"
    assert waits == [len(body) * 8 / 1_000_000]


def test_full_speed_shutdown_keeps_durable_prefix_and_resumes_without_a_time_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)

    class Shutdown(Response):
        def read(self, size: int | None = -1) -> bytes:
            amount = 23 if size is None or size < 0 else min(size, 23)
            result = super().read(amount)
            history.STOP.set()
            return result

    peer = Peer(
        small=[_checksum(body, row)],
        responses=[Shutdown(body, headers={"Content-Length": str(len(body)), "ETag": row.etag})],
    )
    with pytest.raises(history.PausedError, match="shutdown"):
        history.Downloader(peer, tmp_path).fetch(row)
    part = next(tmp_path.rglob("*.public-history.part"))
    assert history.read_json(history.partial_state(part))["offset"] == 23
    history.STOP.clear()
    monkeypatch.setattr(history, "utc_ms", lambda: 12 * 3_600_000)
    resumed = Peer(small=[_checksum(body, row)], responses=[_response(body[23:], row, offset=23)])
    assert history.Downloader(resumed, tmp_path).fetch(row) == "downloaded"


def test_uncapped_history_continues_across_files_and_writes_the_complete_record(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    rows = [_row(body, date=f"2023-0{month}") for month in range(4, 0, -1)]
    for row in rows[:2]:
        path = history.destination(disk.root, row)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    peer = Peer(
        small=[_checksum(body, row) for row in rows],
        responses=[_response(body, row) for row in rows[2:]],
    )
    work = history.Work.of(disk.cfg, peer)
    result = history.fetch_batch(work, rows, "a" * 64, {})
    assert (result.traversed, result.complete, result.downloaded) == (True, True, 2)
    assert all(history.destination(disk.root, row).read_bytes() == body for row in rows)
    assert history.read_json(work.state / history.COMPLETE_NAME)["plan_sha256"] == "a" * 64
    assert len(peer.requests) == 2


def test_uncapped_history_download_batch_is_bounded_and_resumes_remaining_archive(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    rows = [_row(body, date=f"{2018 + i // 12}-{i % 12 + 1:02d}") for i in range(65)]
    peer = Peer(
        small=[_checksum(body, row) for row in rows],
        responses=[_response(body, row) for row in rows],
    )
    work = history.Work.of(disk.cfg, peer)
    first = history.fetch_batch(work, rows, "b" * 64, {})
    assert (first.traversed, first.complete) == (False, False)
    assert len(peer.requests) == 64
    assert len(list(disk.root.rglob("*.zip"))) == 64
    assert not (work.state / history.COMPLETE_NAME).exists()
    assert history.fetch_batch(work, rows, "b" * 64, {}).complete
    assert len(peer.requests) == 65
    assert all(history.destination(disk.root, row).read_bytes() == body for row in rows)


def test_rechecking_existing_archives_does_not_consume_the_uncapped_download_batch(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    rows = [_row(body, date=f"{2018 + i // 12}-{i % 12 + 1:02d}") for i in range(65)]
    for row in rows[:32]:
        path = history.destination(disk.root, row)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    peer = Peer(
        small=[_checksum(body, row) for row in rows],
        responses=[_response(body, row) for row in rows[32:]],
    )
    assert history.fetch_batch(history.Work.of(disk.cfg, peer), rows, "c" * 64, {}).complete
    assert len(peer.requests) == 33
    assert all(history.destination(disk.root, row).read_bytes() == body for row in rows)


def _dvol(rows: list[list[float | int]], cursor: int | None) -> bytes:
    return history.canonical({"jsonrpc": "2.0", "result": {"data": rows, "continuation": cursor}})


@pytest.mark.parametrize(
    ("currency", "resolution", "row"),
    [
        ("BTC", "1", [1795482259000, 51.88, 51.88, 51.88, 51.88]),
        ("BTC", "1D", [1795478400000, 52.32, 52.34, 51.88, 51.88]),
        ("ETH", "1", [1795482259000, 65.5, 65.5, 65.5, 65.5]),
        ("ETH", "1D", [1795478400000, 65.74, 65.74, 65.48, 65.49]),
    ],
)
def test_actual_deribit_narrow_requests_include_the_start_resolution_bucket(
    currency: str, resolution: str, row: list[float | int]
) -> None:
    # Actual keyless Linux responses: DIAG-PUBLIC-DVOL-5d4e narrow requests at the stored
    # one-second resolution and at the daily resolution of the coverage estimate.
    request: dict[str, Any] = {
        "currency": currency,
        "resolution": resolution,
        "start_timestamp": 1795482259115,
        "end_timestamp": 1795482272408,
    }
    payload = json.loads(_dvol([row], None))
    assert history.validate_dvol(
        payload, request["start_timestamp"], request["end_timestamp"], resolution=resolution
    ) == ([row], None)
    bucket_ms = 86_400_000 if resolution == "1D" else int(resolution) * 1000
    before_bucket = (1795482259115 // bucket_ms) * bucket_ms - 1
    with pytest.raises(history.RefusedError, match="outside requested interval"):
        history.validate_dvol(
            json.loads(_dvol([[before_bucket, *row[1:]]], None)),
            1795482259115,
            1795482272408,
            resolution=resolution,
        )


# Actual minute/day revisions (DIAG-PUBLIC-DVOL-5d4e). The worker stores only the
# one-second resolution, whose tail applies the same as-of revision rule.
@pytest.mark.parametrize(
    ("currency", "before", "after"),
    [
        (
            "BTC",
            [1795482240000, 51.89, 51.89, 51.89, 51.89],
            [1795482240000, 51.89, 51.89, 51.88, 51.88],
        ),
        (
            "ETH",
            [1795482240000, 65.5, 65.5, 65.5, 65.5],
            [1795482240000, 65.5, 65.5, 65.49, 65.49],
        ),
        (
            "ETH",
            [1795478400000, 65.74, 65.74, 65.48, 65.5],
            [1795478400000, 65.74, 65.74, 65.48, 65.49],
        ),
    ],
)
def test_actual_deribit_current_period_revisions_keep_both_asof_observations(
    currency: str,
    before: list[float | int],
    after: list[float | int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    initial = Peer(small=[_dvol([before], None)])
    assert history.DVOL(initial, tmp_path, state).sync(currency, 1795482259114) == 1
    original = {path: path.read_bytes() for path in tmp_path.rglob("*.json.gz")}
    revised = Peer(small=[_dvol([after], None)])
    assert history.DVOL(revised, tmp_path, state).sync(currency, 1795482272408) == 1
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(revised.urls[0]).query)
    assert params["start_timestamp"] == [str(before[0])]
    assert len(revised.urls) == 1
    assert all(path.read_bytes() == body for path, body in original.items())
    pages = [json.loads(gzip.decompress(path.read_bytes())) for path in tmp_path.rglob("*.json.gz")]
    observations = [page["response"]["result"]["data"] for page in pages]
    assert [before] in observations
    assert [after] in observations
    assert len(list(tmp_path.rglob("tail/*.json.gz"))) == 1
    tail = history.read_json(history.DVOL(revised, tmp_path, state).tail_path(currency))
    assert tail["observed_through"] == before[0]
    assert tail["final"] is False


def test_actual_btc_late_seconds_are_revisited_from_observed_bar_not_request_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    before = [
        [1795482250000, 51.89, 51.89, 51.89, 51.89],
        [1795482251000, 51.89, 51.89, 51.89, 51.89],
    ]
    initial = Peer(small=[_dvol(before, None)])
    dvol = history.DVOL(initial, tmp_path, state)
    assert dvol.sync("BTC", 1795482259114) == 1
    seeded = history.read_json(dvol.tail_path("BTC"))
    assert seeded["observed_through"] == seeded["anchor"] == 1795482251000
    assert seeded["pending_after"] == 1795482252000
    assert seeded["pending_after"] < seeded["target"]
    assert seeded["final"] is False
    late = [
        [1795482251000, 51.89, 51.89, 51.89, 51.89],
        [1795482252000, 51.89, 51.89, 51.89, 51.89],
        [1795482253000, 51.89, 51.89, 51.89, 51.89],
        *[
            [stamp, 51.88, 51.88, 51.88, 51.88]
            for stamp in range(1795482254000, 1795482270000, 1000)
        ],
    ]
    revisited = Peer(small=[_dvol(late, None)])
    assert history.DVOL(revisited, tmp_path, state).sync("BTC", 1795482272408) == 1
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(revisited.urls[0]).query)
    assert params["start_timestamp"] == ["1795482251000"]
    assert params["end_timestamp"] == ["1795482272408"]
    saved = [
        json.loads(gzip.decompress(path.read_bytes())) for path in tmp_path.rglob("tail/*.json.gz")
    ]
    assert saved[0]["response"]["result"]["data"] == late
    assert {row[0] for row in late if 1795482252000 <= row[0] <= 1795482258000} == set(
        range(1795482252000, 1795482259000, 1000)
    )
    tail = history.read_json(dvol.tail_path("BTC"))
    assert tail["observed_through"] == tail["anchor"] == 1795482269000
    assert tail["pending_after"] == 1795482270000
    assert tail["pending_after"] < tail["target"]
    assert tail["known_missing"] == []
    assert tail["final"] is False


def test_dvol_tail_keeps_anchor_until_cursor_exhaustion_and_revisits_known_holes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    initial = Peer(small=[_dvol([[1795482251000, 51.89, 51.89, 51.89, 51.89]], None)])
    dvol = history.DVOL(initial, tmp_path, state)
    assert dvol.sync("BTC", 1795482259114) == 1
    latest_page = Peer(small=[_dvol([[1795482269000, 51.88, 51.88, 51.88, 51.88]], 1795482260000)])
    assert history.DVOL(latest_page, tmp_path, state).sync("BTC", 1795482272408, max_pages=1) == 1
    pending = history.read_json(dvol.tail_path("BTC"))
    assert pending["complete"] is False
    assert pending["next_end"] == 1795482260000
    assert pending["anchor"] == pending["observed_through"] == 1795482251000
    older_rows: list[list[float | int]] = [
        [stamp, 51.88, 51.88, 51.88, 51.88] for stamp in range(1795482251000, 1795482261000, 1000)
    ]
    older = Peer(small=[_dvol(older_rows, None)])
    assert history.DVOL(older, tmp_path, state).sync("BTC", 1795482272408, max_pages=1) == 1
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(older.urls[0]).query)
    assert params["end_timestamp"] == ["1795482260000"]
    exhausted = history.read_json(dvol.tail_path("BTC"))
    assert exhausted["complete"] is True
    assert exhausted["observed_through"] == 1795482269000
    assert exhausted["known_missing"] == [[1795482261000, 1795482268000]]
    assert exhausted["anchor"] == 1795482261000
    filled: list[list[float | int]] = [
        [stamp, 51.88, 51.88, 51.88, 51.88] for stamp in range(1795482261000, 1795482270000, 1000)
    ]
    refill = Peer(small=[_dvol(filled, None)])
    assert history.DVOL(refill, tmp_path, state).sync("BTC", 1795482280000, max_pages=1) == 1
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(refill.urls[0]).query)[
        "start_timestamp"
    ] == ["1795482261000"]
    repaired = history.read_json(dvol.tail_path("BTC"))
    assert repaired["known_missing"] == []
    assert repaired["anchor"] == 1795482269000
    assert repaired["final"] is False


def test_dvol_page_budget_is_shared_by_pending_tail_and_historical_backfill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    first = Peer(small=[_dvol([[1795482269000, 51.88, 51.88, 51.88, 51.88]], 1795482260000)])
    assert history.DVOL(first, tmp_path, state).sync("BTC", 1795482272408, max_pages=1) == 1
    shared = Peer(
        small=[
            _dvol([[1795482269000, 51.88, 51.88, 51.88, 51.88]], None),
            _dvol([[1795482259000, 51.88, 51.88, 51.88, 51.88]], 1795482250000),
        ]
    )
    assert history.DVOL(shared, tmp_path, state).sync("BTC", 1795482280000, max_pages=2) == 2
    assert len(first.urls) == 1
    assert len(shared.urls) == 2
    tail_params, old_params = [
        urllib.parse.parse_qs(urllib.parse.urlsplit(url).query) for url in shared.urls
    ]
    assert tail_params["start_timestamp"] == ["1795482269000"]
    assert tail_params["end_timestamp"] == ["1795482280000"]
    assert old_params["start_timestamp"] == ["0"]
    assert old_params["end_timestamp"] == ["1795482260000"]
    main = history.read_json(state / "dvol-BTC-1.json")
    assert main["target"] == 1795482272408
    assert main["next_end"] == 1795482250000
    assert main["complete"] is False
    assert history.read_json(history.DVOL(Peer(), tmp_path, state).tail_path("BTC"))["complete"]


def test_dvol_first_page_interior_hole_is_retained_without_inventing_earlier_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    first = Peer(
        small=[
            _dvol(
                [
                    [1795482251000, 51.89, 51.89, 51.89, 51.89],
                    [1795482253000, 51.89, 51.89, 51.89, 51.89],
                ],
                None,
            )
        ]
    )
    dvol = history.DVOL(first, tmp_path, state)
    assert dvol.sync("BTC", 1795482259114) == 1
    seed = history.read_json(dvol.tail_path("BTC"))
    assert seed["start"] == 1795482251000
    assert seed["anchor"] == 1795482252000
    assert seed["known_missing"] == [[1795482252000, 1795482252000]]
    assert seed["observed_through"] == 1795482253000
    # A later partial answer may fill an older hole while omitting the known latest bar.
    partial = Peer(small=[_dvol([[1795482252000, 51.89, 51.89, 51.89, 51.89]], None)])
    assert history.DVOL(partial, tmp_path, state).sync("BTC", 1795482272408) == 1
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(partial.urls[0]).query)
    assert params["start_timestamp"] == ["1795482252000"]
    tail = history.read_json(dvol.tail_path("BTC"))
    assert tail["observed_through"] == 1795482253000
    assert tail["known_missing"] == [[1795482253000, 1795482253000]]
    assert tail["anchor"] == 1795482253000
    assert tail["final"] is False


def test_dvol_tail_page_before_cursor_commit_recovers_same_immutable_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    initial = Peer(small=[_dvol([[1795482251000, 51.89, 51.89, 51.89, 51.89]], None)])
    dvol = history.DVOL(initial, tmp_path, state)
    assert dvol.sync("BTC", 1795482259114) == 1
    real_publish = history.publish

    def refused(path: Path, body: bytes, *, replace: bool = False) -> None:
        if path == dvol.tail_path("BTC"):
            value = json.loads(body)
            if value["complete"] and value["target"] == 1795482272408:
                raise OSError("controlled tail cursor publication failure")
        real_publish(path, body, replace=replace)

    monkeypatch.setattr(history, "publish", refused)
    late = Peer(small=[_dvol([[1795482269000, 51.88, 51.88, 51.88, 51.88]], None)])
    with pytest.raises(OSError, match="tail cursor publication"):
        history.DVOL(late, tmp_path, state).sync("BTC", 1795482272408)
    pending = history.read_json(dvol.tail_path("BTC"))
    assert pending["complete"] is False
    assert pending["anchor"] == 1795482251000
    pages = {path: path.read_bytes() for path in tmp_path.rglob("tail/*.json.gz")}
    assert len(pages) == 1
    monkeypatch.setattr(history, "publish", real_publish)
    recovered = Peer()
    assert history.DVOL(recovered, tmp_path, state).sync("BTC", 1795482272408) == 1
    assert not recovered.urls
    assert all(path.read_bytes() == body for path, body in pages.items())
    assert history.read_json(dvol.tail_path("BTC"))["complete"] is True


def test_dvol_uses_actual_backwards_end_timestamp_cursor_and_compressed_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    peer = Peer(small=[_dvol([[1500, 50, 52, 49, 51]], 1000), _dvol([[500, 45, 47, 44, 46]], None)])
    state = tmp_path / "state"
    assert history.DVOL(peer, tmp_path, state).sync("BTC", 2000) == 2
    params = [urllib.parse.parse_qs(urllib.parse.urlsplit(url).query) for url in peer.urls]
    assert [value["end_timestamp"] for value in params] == [["2000"], ["1000"]]
    assert all(
        value["start_timestamp"] == ["0"] and value["resolution"] == ["1"] for value in params
    )
    saved = [
        json.loads(gzip.decompress(path.read_bytes()))
        for path in sorted(tmp_path.rglob("*.json.gz"))
    ]
    assert {page["request"]["end_timestamp"] for page in saved} == {1000, 2000}
    assert history.read_json(state / "dvol-BTC-1.json")["complete"] is True
    assert history.DVOL(Peer(), tmp_path, state).sync("BTC", 2000) == 0
    incremental = Peer(small=[_dvol([[2500, 50, 52, 49, 51]], None)])
    assert history.DVOL(incremental, tmp_path, state).sync("BTC", 3000) == 1
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(incremental.urls[0]).query)[
        "start_timestamp"
    ] == ["1000"]


def test_dvol_checkpoints_store_the_page_relative_and_rebase_a_legacy_absolute_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    peer = Peer(small=[_dvol([[500, 45, 47, 44, 46]], None)])
    assert history.DVOL(peer, tmp_path, state).sync("ETH", 1000) == 1
    checkpoint = state / "dvol-ETH-1.json"
    saved = history.read_json(checkpoint)
    assert saved["last_page"] == "public-dvol/ETH/1/0-1000.json.gz"
    legacy = {**saved, "last_page": "/data/archive/public-dvol/ETH/1/0-1000.json.gz"}
    history.publish(checkpoint, history.canonical(legacy), replace=True)
    assert history.DVOL(Peer(), tmp_path, state).sync("ETH", 1000) == 0
    assert history.read_json(checkpoint)["last_page"] == "public-dvol/ETH/1/0-1000.json.gz"
    dvol = history.DVOL(Peer(), tmp_path, state)
    for escaped in (
        "/data/archive/other/ETH/1/0-1000.json.gz",
        "public-dvol/BTC/1/0-1000.json.gz",
        "public-dvol/ETH/1/../../../x.json.gz",
    ):
        with pytest.raises(history.RefusedError, match="escaped archive"):
            dvol.check_state({**saved, "last_page": escaped}, "ETH")


def test_a_moved_dvol_page_is_rehashed_once_and_its_new_stat_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    peer = Peer(small=[_dvol([[500, 45, 47, 44, 46]], None)])
    assert history.DVOL(peer, tmp_path, state).sync("ETH", 1000) == 1
    checkpoint = state / "dvol-ETH-1.json"
    page = tmp_path / history.read_json(checkpoint)["last_page"]
    moved = page.with_name("copy")
    shutil.copy2(page, moved)
    moved.replace(page)  # a copy: new inode, same bytes (the history move)
    assert history.read_json(checkpoint)["last_page_stat"] != history.fingerprint(page)
    assert history.DVOL(Peer(), tmp_path, state).sync("ETH", 1000) == 0
    assert history.read_json(checkpoint)["last_page_stat"] == history.fingerprint(page)
    page.write_bytes(gzip.compress(b"{}", mtime=0))
    with pytest.raises(history.RefusedError, match="committed page changed"):
        history.DVOL(Peer(), tmp_path, state).sync("ETH", 1000)


def test_dvol_page_publication_recovers_before_missing_cursor_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    real_publish = history.publish
    state = tmp_path / "state"
    checkpoint = state / "dvol-ETH-1.json"

    def refused(path: Path, body: bytes, *, replace: bool = False) -> None:
        if path == checkpoint and json.loads(body).get("complete"):
            raise OSError("controlled cursor publication failure")
        real_publish(path, body, replace=replace)

    monkeypatch.setattr(history, "publish", refused)
    peer = Peer(small=[_dvol([[500, 45, 47, 44, 46]], None)])
    with pytest.raises(OSError, match="cursor publication"):
        history.DVOL(peer, tmp_path, state).sync("ETH", 1000)
    assert history.read_json(checkpoint)["complete"] is False
    assert len(list(tmp_path.rglob("*.json.gz"))) == 1
    monkeypatch.setattr(history, "publish", real_publish)
    recovered = Peer()
    assert history.DVOL(recovered, tmp_path, state).sync("ETH", 1000) == 1
    assert not recovered.urls
    assert history.read_json(checkpoint)["complete"] is True


@pytest.mark.parametrize(
    "payload",
    [
        {"result": {"data": [[500, 45, 47, 44, 46]], "continuation": 1000}},
        {"result": {"data": [[500, 45, 47, 44, 46], [500, 45, 47, 44, 46]], "continuation": None}},
        {"result": {"data": [[500, 45, 44, 47, 46]], "continuation": None}},
        {"result": {"data": [[500, 45, float("nan"), 44, 46]], "continuation": None}},
        {"result": {"data": [], "continuation": 500}},
    ],
)
def test_dvol_rejects_nonprogress_duplicate_nonfinite_or_invalid_wire_candles(
    payload: object,
) -> None:
    with pytest.raises(history.RefusedError):
        history.validate_dvol(payload, 0, 1000)


def test_public_http_honors_429_retry_after_before_next_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = Message()
    headers["Retry-After"] = "720"
    refused = urllib.error.HTTPError(history.DVOL_URL, 429, "rate limited", headers, None)
    response = Response(b"{}")
    replies: list[Response | urllib.error.HTTPError] = [refused, response]
    delays: list[float] = []

    def open_peer(_request: object, *, timeout: int) -> Response:
        assert timeout == 30
        value = replies.pop(0)
        if isinstance(value, urllib.error.HTTPError):
            raise value
        return value

    monkeypatch.setattr(history, "wait", delays.append)
    monkeypatch.setattr(history, "monotonic_s", lambda: 0.0)
    monkeypatch.setattr(history, "utc_ms", lambda: 0)
    monkeypatch.setattr(urllib.request, "urlopen", open_peer)
    assert history.PublicHTTP().small(history.DVOL_URL) == b"{}"
    assert delays == [0.0, 720.0]


def test_the_fapi_exchange_info_host_is_the_only_new_public_host() -> None:
    expected = {
        "s3-ap-northeast-1.amazonaws.com",
        "data.binance.vision",
        "www.deribit.com",
        "fapi.binance.com",
    }
    assert expected == history.HOSTS
