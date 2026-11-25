"""The existing single writer refreshes focus data during a retained-history sweep."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import stat
import threading
import urllib.parse
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from deploy.router import tape_recorder as tape

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Iterator

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
BASE_NOW = 1_800_000_000_000
DAY_MS = 86_400_000
PERIOD_MS = 300_000
HOUR_MS = 3_600_000
ADVANCE_MS = HOUR_MS + 2 * PERIOD_MS
RECOVERY_START = BASE_NOW - 29 * DAY_MS
METRICS = ("open_interest", "taker_ratio", "basis")
SYMBOLS = ("AAAUSDT", "BTCUSDT", "ETHUSDT", "ZZZUSDT")


class Clock:
    """Advance the producer's two clocks without changing asyncio's real deadline clock."""

    def __init__(self) -> None:
        self.value = BASE_NOW
        self.lock = threading.Lock()

    def now_ms(self) -> int:
        with self.lock:
            return self.value

    def monotonic(self) -> float:
        return (self.now_ms() - BASE_NOW) / 1000

    def advance(self) -> None:
        with self.lock:
            self.value += ADVANCE_MS


@dataclass(frozen=True)
class Call:
    endpoint: str
    symbol: str | None
    start: int | None
    end: int | None
    limit: int | None


class Peer:
    """A real HTTP peer leaves an empty page before a later backfill barrier."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.calls: list[Call] = []
        self.blocked = threading.Event()
        self.release = threading.Event()
        self.barrier_timed_out = False
        self.background_pages = 0
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _format: str, *_args: object) -> None:
                pass

            def do_GET(self) -> None:
                status, body = owner.response(self.path)
                raw = json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        try:
            self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
            self.thread.start()
        except BaseException:
            self.server.server_close()
            raise

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def response(self, target: str) -> tuple[int, object]:
        parsed = urllib.parse.urlsplit(target)
        endpoint = parsed.path.rsplit("/", 1)[-1]
        if endpoint == "exchangeInfo":
            self.calls.append(Call(endpoint, None, None, None, None))
            return 200, {
                "symbols": [
                    {"symbol": symbol, "status": "TRADING", "contractType": "PERPETUAL"}
                    for symbol in reversed(SYMBOLS)
                ]
                + [
                    {"symbol": "INACTIVEUSDT", "status": "BREAK", "contractType": "PERPETUAL"},
                    {"symbol": "DATEDUSDT", "status": "TRADING", "contractType": "CURRENT_QUARTER"},
                ]
            }
        query = urllib.parse.parse_qs(parsed.query)
        start, end = int(query["startTime"][0]), int(query["endTime"][0])
        symbol = query.get("symbol", query.get("pair", [""]))[0]
        limit = int(query["limit"][0])
        self.calls.append(Call(endpoint, symbol, start, end, limit))
        if query["period"] != ["5m"] or limit != 500:
            return 400, {"code": -1130, "msg": "unexpected period or page limit"}
        if symbol == "AAAUSDT" and endpoint == "openInterestHist":
            self.background_pages += 1
            if self.background_pages == 1:
                self.clock.advance()
                return 200, []
            if self.background_pages == 2:
                self.blocked.set()
                if not self.release.wait(WAIT_S):
                    self.barrier_timed_out = True
                    return 504, {"msg": "backfill barrier was not released"}
        latest = self.clock.now_ms() - PERIOD_MS
        if endpoint == "takerlongshortRatio":
            latest -= PERIOD_MS  # The provider's raw taker timestamp is interval START.
        first = (start + PERIOD_MS - 1) // PERIOD_MS * PERIOD_MS
        last = min(end // PERIOD_MS * PERIOD_MS, latest)
        return 200, [
            self.row(endpoint, symbol, stamp) for stamp in range(first, last + 1, PERIOD_MS)
        ]

    @staticmethod
    def row(endpoint: str, symbol: str, timestamp: int) -> dict[str, object]:
        if endpoint == "openInterestHist":
            return {
                "symbol": symbol,
                "sumOpenInterest": "12.5",
                "sumOpenInterestValue": "125.0",
                "CMCCirculatingSupply": "1000.0",
                "timestamp": timestamp,
            }
        if endpoint == "takerlongshortRatio":
            return {
                "buySellRatio": "1.0",
                "buyVol": "12.5",
                "sellVol": "12.5",
                "timestamp": timestamp,
            }
        return {
            "pair": symbol,
            "contractType": "PERPETUAL",
            "futuresPrice": "10.0",
            "indexPrice": "10.0",
            "basis": "0.0",
            "basisRate": "0.0",
            "annualizedBasisRate": "0.0",
            "timestamp": timestamp,
        }

    def close(self) -> None:
        self.release.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(WAIT_S)
        assert not self.thread.is_alive()


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    clock = Clock()
    server = Peer(clock)
    monkeypatch.setattr(tape, "FAPI", server.url)
    monkeypatch.setattr(tape, "time", clock)
    monkeypatch.setattr(tape, "now_ms", clock.now_ms)
    try:
        yield server
    finally:
        server.close()


def seed_files() -> tuple[dict[tuple[str, str], tape.MetricFile], dict[tuple[str, str], bytes]]:
    seeded: dict[tuple[str, str], tape.MetricFile] = {}
    prefixes: dict[tuple[str, str], bytes] = {}
    for symbol in SYMBOLS:
        for metric in METRICS:
            last = BASE_NOW - (3 if metric == "taker_ratio" else 2) * PERIOD_MS
            if symbol == "AAAUSDT" and metric == "open_interest":
                last = BASE_NOW - 33 * DAY_MS
            saved = tape.MetricFile(metric, symbol)
            assert saved.append([{"timestamp": last, "symbol": symbol, "original": True}]) == 1
            seeded[metric, symbol] = saved
            prefixes[metric, symbol] = saved.path.read_bytes()
    return seeded, prefixes


def assert_focus(
    seeded: dict[tuple[str, str], tape.MetricFile], durable: set[tuple[Path, int]]
) -> None:
    for symbol in ("BTCUSDT", "ETHUSDT"):
        for metric in ("open_interest", "taker_ratio"):
            expected = BASE_NOW + ADVANCE_MS - PERIOD_MS
            if metric == "taker_ratio":
                expected -= PERIOD_MS
            path = seeded[metric, symbol].path
            row = json.loads(path.read_bytes().splitlines()[-1])
            assert row["timestamp"] == expected
            required = (
                {"sumOpenInterest", "sumOpenInterestValue", "symbol", "timestamp"}
                if metric == "open_interest"
                else {"buySellRatio", "buyVol", "sellVol", "timestamp"}
            )
            assert required <= row.keys()
            assert (path, expected) in durable
            assert tape.MetricFile(metric, symbol).last == expected


def assert_complete(
    peer: Peer,
    seeded: dict[tuple[str, str], tape.MetricFile],
    prefixes: dict[tuple[str, str], bytes],
    durable: set[tuple[Path, int]],
    admissions: list[tape.Pacer],
) -> None:
    assert not peer.barrier_timed_out
    expected_pages = []
    start = RECOVERY_START
    while start < BASE_NOW - PERIOD_MS:
        end = min(start + 500 * PERIOD_MS - 1, BASE_NOW - PERIOD_MS)
        expected_pages.append((start, end))
        start = end + 1
    assert [
        (call.start, call.end)
        for call in peer.calls
        if call.symbol == "AAAUSDT" and call.endpoint == "openInterestHist"
    ] == expected_pages
    assert {call.symbol for call in peer.calls if call.symbol is not None} == set(SYMBOLS)
    assert all(call.limit == 500 for call in peer.calls if call.symbol is not None)
    assert len(admissions) == len(peer.calls)
    assert len({id(pacer) for pacer in admissions}) == 1
    assert 0 < len(admissions[0].sent) <= 300
    for (metric, symbol), saved in seeded.items():
        expected = BASE_NOW + ADVANCE_MS - PERIOD_MS
        if symbol == "AAAUSDT" and metric == "open_interest":
            expected = BASE_NOW - PERIOD_MS  # Preserve the original in-progress endpoint.
        elif metric == "taker_ratio":
            expected -= PERIOD_MS
        assert tape.MetricFile(metric, symbol).last == expected
        assert (saved.path, expected) in durable
        assert saved.path.read_bytes().startswith(prefixes[metric, symbol])


def assert_logged_count(
    caplog: pytest.LogCaptureFixture,
    seeded: dict[tuple[str, str], tape.MetricFile],
    prefixes: dict[tuple[str, str], bytes],
) -> None:
    persisted = sum(
        len(saved.path.read_bytes().splitlines()) - len(prefixes[key].splitlines())
        for key, saved in seeded.items()
    )
    passes = [
        record
        for record in caplog.records
        if record.name == tape.log.name
        and isinstance(record.msg, str)
        and record.msg.startswith("statistics pass: ")
    ]
    assert len(passes) == 1
    arguments = passes[0].args
    assert isinstance(arguments, tuple)
    assert len(arguments) == 3
    assert arguments[0] == len(SYMBOLS)
    assert isinstance(arguments[1], int)
    assert arguments[1] == persisted


def test_hourly_focus_is_durable_before_later_empty_page_backfill_finishes(
    peer: Peer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=tape.log.name)
    monkeypatch.setattr(tape, "ROOT", tmp_path)
    monkeypatch.setattr(
        tape,
        "GUARD",
        tape.ReserveGuard(
            statvfs=lambda _path: SimpleNamespace(f_frsize=1, f_blocks=10**12, f_bavail=800 * 10**9)
        ),
    )
    seeded, prefixes = seed_files()
    real_fsync, real_wait = os.fsync, tape.Pacer.wait
    durable: set[tuple[Path, int]] = set()
    admissions: list[tape.Pacer] = []

    async def scenario() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()

        def fsync(fd: int) -> None:
            real_fsync(fd)
            if stat.S_ISREG(os.fstat(fd).st_mode):
                path = Path(f"/proc/self/fd/{fd}").readlink()
                if path.parent.name in METRICS:
                    timestamp = int(json.loads(path.read_bytes().splitlines()[-1])["timestamp"])
                    durable.add((path, timestamp))
                if path.parent.name == "basis" and path.stem == "ZZZUSDT":
                    loop.call_soon_threadsafe(stop.set)

        async def wait(pacer: tape.Pacer) -> None:
            await real_wait(pacer)
            admissions.append(pacer)

        monkeypatch.setattr(os, "fsync", fsync)
        monkeypatch.setattr(tape.Pacer, "wait", wait)
        job = asyncio.create_task(tape.poll_statistics(stop))
        try:
            assert await asyncio.wait_for(asyncio.to_thread(peer.blocked.wait, WAIT_S), WAIT_S)
            assert peer.background_pages == 2
            assert not peer.release.is_set()
            await asyncio.to_thread(assert_focus, seeded, durable)
            assert not any(call.symbol == "ZZZUSDT" for call in peer.calls)
            assert tape.MetricFile("open_interest", "AAAUSDT").last == BASE_NOW - 33 * DAY_MS
        finally:
            peer.release.set()
            await asyncio.wait_for(job, WAIT_S)
        await asyncio.to_thread(assert_complete, peer, seeded, prefixes, durable, admissions)
        await asyncio.to_thread(assert_logged_count, caplog, seeded, prefixes)

    asyncio.run(scenario())
