"""Existing tape producer: retained-window recovery, durable gaps and single-writer controls,
plus the USDT/USDC-perpetual filter of the all-market liquidation stream and the perpetual-only
depth poll."""

from __future__ import annotations

import asyncio
import json
import os
import stat
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, NoReturn, Self

import pytest
import websockets
from deploy.router import tape_recorder as tape

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
NOW = 1_800_000_000_000
DAY_MS = 86_400_000
PERIOD_MS = 300_000
RECOVERY_START = NOW - 29 * DAY_MS
OLD_LAST = NOW - 33 * DAY_MS
# Raw all-market liquidation frames in the shape measured in the router's liquidations/um on
# 2026-11-27: "o.st" is 1 for USD-M (dated USD-M contracts too) and 2 for COIN-M.
USDM_FRAME = (
    '{"e":"forceOrder","E":1795651820156,"o":{"s":"SAHARAUSDT","S":"SELL","o":"LIMIT",'
    '"f":"IOC","q":"10","p":"0.1","ap":"0.1","X":"FILLED","l":"10","z":"10",'
    '"T":1795651819148,"ps":"BOTH","st":1}}'
)
DATED_USDM_FRAME = (
    '{"e":"forceOrder","E":1795651820157,"o":{"s":"BTCUSDT_270326","S":"BUY","o":"LIMIT",'
    '"f":"IOC","q":"0.01","p":"90000","ap":"90000","X":"FILLED","l":"0.01","z":"0.01",'
    '"T":1795651819149,"ps":"BOTH","st":1}}'
)
COIN_M_FRAME = (
    '{"e":"forceOrder","E":1795651820158,"o":{"s":"BTCUSD_PERP","S":"SELL","o":"LIMIT",'
    '"f":"IOC","q":"3","p":"89000","ap":"89000","X":"FILLED","l":"3","z":"3",'
    '"T":1795651819150,"ps":"BOTH","st":2}}'
)
USDC_FRAME = (
    '{"e":"forceOrder","E":1795651820159,"o":{"s":"BTCUSDC","S":"BUY","o":"LIMIT",'
    '"f":"IOC","q":"0.002","p":"91000","ap":"91000","X":"FILLED","l":"0.002","z":"0.002",'
    '"T":1795651819151,"ps":"BOTH","st":1}}'
)
# A USD-M perpetual margined in BTC, not a stablecoin (ETHBTC is listed with marginAsset BTC in
# tests/unit/binance_market/rest_data/exchange_info_fapi.json).
BTC_MARGINED_FRAME = (
    '{"e":"forceOrder","E":1795651820160,"o":{"s":"ETHBTC","S":"SELL","o":"LIMIT",'
    '"f":"IOC","q":"1","p":"0.03","ap":"0.03","X":"FILLED","l":"1","z":"1",'
    '"T":1795651819152,"ps":"BOTH","st":1}}'
)
LOBSTER = "\u9f99\u867eUSDT"  # a listed USD-M perpetual with a non-ASCII name


class Peer:
    """Real local HTTP transport enforces the provider's retained-window boundary."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int, int, int]] = []
        self.events: list[str] = []
        self.request_symbols: list[str] = []
        self.block_symbol: str | None = None
        self.blocked = threading.Event()
        self.release = threading.Event()
        self.published_rows = False
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _format: str, *_args: object) -> None:
                pass

            def do_GET(self) -> None:
                parsed = urllib.parse.urlsplit(self.path)
                query = urllib.parse.parse_qs(parsed.query)
                start, end = int(query["startTime"][0]), int(query["endTime"][0])
                metric = parsed.path.rsplit("/", 1)[-1]
                symbol = query.get("symbol", query.get("pair", ["BTCUSDT"]))[0]
                status = 400 if start < NOW - 30 * DAY_MS else 200
                owner.calls.append((metric, start, end, status))
                owner.request_symbols.append(symbol)
                owner.events.append("request:" + metric)
                if symbol == owner.block_symbol and metric == "takerlongshortRatio":
                    owner.blocked.set()
                    if not owner.release.wait(WAIT_S):
                        self.send_error(504, "test barrier was not released")
                        return
                timestamp = end // PERIOD_MS * PERIOD_MS
                body: object = (
                    {"code": -1130, "msg": "startTime outside retained window"}
                    if status != 200
                    else [owner.row(metric, symbol, timestamp)]
                    if timestamp >= start
                    else []
                )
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

    def row(self, metric: str, symbol: str, timestamp: int) -> dict[str, object]:
        if not self.published_rows:
            return {"timestamp": timestamp, "symbol": "BTCUSDT", "value": "12.5"}
        if metric == "takerlongshortRatio":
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
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(WAIT_S)
        assert not self.thread.is_alive()


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    server = Peer()
    monkeypatch.setattr(tape, "FAPI", server.url)
    try:
        yield server
    finally:
        server.close()


@pytest.fixture(autouse=True)
def environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tape, "ROOT", tmp_path)
    monkeypatch.setattr(tape, "now_ms", lambda: NOW)
    monkeypatch.setattr(
        tape,
        "GUARD",
        tape.ReserveGuard(
            statvfs=lambda _path: SimpleNamespace(f_frsize=1, f_blocks=10**12, f_bavail=800 * 10**9)
        ),
    )


def seed(metric: str, timestamp: int, *, symbol: str = "BTCUSDT") -> tape.MetricFile:
    saved = tape.MetricFile(metric, symbol)
    assert saved.append([{"timestamp": timestamp, "symbol": symbol, "original": True}]) == 1
    return saved


def poll(files: dict[tuple[str, str], tape.MetricFile]) -> int:
    async def run() -> int:
        return await asyncio.wait_for(tape.poll_symbol(tape.Pacer(), "BTCUSDT", files), WAIT_S)

    return asyncio.run(run())


@pytest.mark.parametrize("stage", ["construction", "start"])
def test_peer_partial_startup_closes_actual_server_socket(
    stage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed: list[int] = []
    original = ThreadingHTTPServer.server_close

    def close(server: ThreadingHTTPServer) -> None:
        original(server)
        closed.append(server.socket.fileno())

    def fail(*_args: object, **_kwargs: object) -> NoReturn:
        raise OSError("thread admission failed")

    monkeypatch.setattr(ThreadingHTTPServer, "server_close", close)
    if stage == "construction":
        monkeypatch.setattr(threading, "Thread", fail)
    else:
        monkeypatch.setattr(threading.Thread, "start", fail)
    with pytest.raises(OSError, match="thread admission failed"):
        Peer()
    assert closed == [-1]


def test_actual_http400_response_is_closed_and_status_headers_are_preserved(
    peer: Peer, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = urllib.request.urlopen  # noqa: S310 -- This spy forwards only the local real HTTP peer request.
    observed: list[urllib.error.HTTPError] = []

    def request_error(request: urllib.request.Request, *, timeout: float) -> NoReturn:
        try:
            response = original(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            observed.append(error)
            raise
        response.close()
        pytest.fail("the real retained-window peer should reject this old boundary")

    monkeypatch.setattr(urllib.request, "urlopen", request_error)
    try:
        status, body, headers = tape.http_get(
            "/futures/data/takerlongshortRatio",
            {
                "symbol": "BTCUSDT",
                "period": "5m",
                "limit": "500",
                "startTime": str(OLD_LAST + 1),
                "endTime": str(OLD_LAST + 500 * PERIOD_MS),
            },
        )
        assert status == 400
        assert body is None
        assert peer.calls[0][3] == 400
        assert len(observed) == 1
        assert observed[0].closed
        assert headers == dict(observed[0].headers or {})
        assert headers["Content-Type"] == "application/json"
    finally:
        for error in observed:
            error.close()


def test_actual_http_stale_recovery_preserves_prefix_gap_order_and_reopen(
    peer: Peer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {("taker_ratio", "BTCUSDT"): seed("taker_ratio", OLD_LAST)}
    files["basis", "BTCUSDT"] = seed("basis", NOW - 2 * PERIOD_MS)
    before = {key: saved.path.read_bytes() for key, saved in files.items()}
    real_fsync = os.fsync

    def fsync(fd: int) -> None:
        real_fsync(fd)
        if stat.S_ISREG(os.fstat(fd).st_mode):
            peer.events.append("fsync:" + str(Path(f"/proc/self/fd/{fd}").readlink()))

    monkeypatch.setattr(os, "fsync", fsync)
    assert poll(files) > 0
    assert all(saved.last == NOW - PERIOD_MS for saved in files.values())
    assert all(saved.path.read_bytes().startswith(before[key]) for key, saved in files.items())
    gaps = sorted((tmp_path / "futures_data/recovery_gaps").glob("*.jsonl"))
    assert len(gaps) == 1
    for path in gaps:
        row = json.loads(path.read_bytes())
        assert (row["from_ms"], row["to_ms"]) == (OLD_LAST + 1, RECOVERY_START)
        assert row["reason"] == "backfill_policy_window"
        assert row["documented_window_start_ms"] == NOW - 30 * DAY_MS
        assert row["entire_interval_proven_unavailable"] is False
        assert row["metric"] == "taker_ratio"
        assert peer.events.index("fsync:" + str(path)) < peer.events.index(
            "request:takerlongshortRatio"
        )
    assert all(code == 200 for _metric, _start, _end, code in peer.calls)
    assert (
        min(start for metric, start, _end, _code in peer.calls if metric != "basis")
        == RECOVERY_START
    )
    assert (
        next(start for metric, start, _end, _code in peer.calls if metric == "basis")
        == NOW - 2 * PERIOD_MS + 1
    )
    reopened = {(metric, symbol): tape.MetricFile(metric, symbol) for metric, symbol in files}
    after = {key: saved.path.read_bytes() for key, saved in reopened.items()}
    assert poll(reopened) == 0
    assert all(saved.path.read_bytes() == after[key] for key, saved in reopened.items())


@pytest.mark.parametrize("failure", ["directory", "gap_file"])
def test_gap_fsync_failure_admits_no_http_or_new_rows(
    failure: str, peer: Peer, monkeypatch: pytest.MonkeyPatch
) -> None:
    taker = seed("taker_ratio", OLD_LAST)
    prefix = taker.path.read_bytes()
    real_fsync = os.fsync

    def fsync(fd: int) -> None:
        is_file = stat.S_ISREG(os.fstat(fd).st_mode)
        if (failure == "gap_file") == is_file:
            raise OSError("gap custody unavailable")
        real_fsync(fd)

    monkeypatch.setattr(os, "fsync", fsync)
    with pytest.raises(OSError, match="gap custody unavailable"):
        poll({("taker_ratio", "BTCUSDT"): taker})
    assert peer.calls == []
    assert taker.last == OLD_LAST
    assert taker.path.read_bytes() == prefix


def test_reserve_refusal_cannot_admit_stale_recovery_request(
    peer: Peer, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {("taker_ratio", "BTCUSDT"): seed("taker_ratio", OLD_LAST)}
    files["basis", "BTCUSDT"] = seed("basis", NOW - PERIOD_MS)
    monkeypatch.setattr(
        tape,
        "GUARD",
        tape.ReserveGuard(
            statvfs=lambda _path: SimpleNamespace(f_frsize=1, f_blocks=10**12, f_bavail=1)
        ),
    )
    assert poll(files) == 0
    assert peer.calls == []
    assert files["taker_ratio", "BTCUSDT"].last == OLD_LAST


def test_metric_fsync_failure_holds_progress_and_actual_reopen_deduplicates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saved = seed("taker_ratio", OLD_LAST)
    with monkeypatch.context() as broken:

        def fail(_fd: int) -> None:
            raise OSError("metric fsync failed")

        broken.setattr(os, "fsync", fail)
        with pytest.raises(OSError, match="metric fsync failed"):
            saved.append([{"timestamp": NOW - PERIOD_MS}])
        assert saved.last == OLD_LAST
    reopened = tape.MetricFile("taker_ratio", "BTCUSDT")
    assert reopened.last == NOW - PERIOD_MS
    body = reopened.path.read_bytes()
    assert reopened.append([{"timestamp": NOW - PERIOD_MS}]) == 0
    assert reopened.path.read_bytes() == body


def test_current_cursor_does_not_publish_a_recovery_gap(peer: Peer, tmp_path: Path) -> None:
    files = {
        (metric, "BTCUSDT"): seed(metric, NOW - 2 * PERIOD_MS)
        for metric in ("taker_ratio", "basis")
    }
    assert poll(files) == 2
    assert not (tmp_path / "futures_data/recovery_gaps").exists()
    assert all(start == NOW - 2 * PERIOD_MS + 1 for _metric, start, _end, _code in peer.calls)
    assert [metric for metric, _start, _end, _code in peer.calls] == [
        "takerlongshortRatio",
        "basis",
    ]


def test_priority_sweep_records_both_before_waiting_for_other_symbols(
    peer: Peer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory = ["AAAUSDT", "ETHUSDT", "BTCUSDT", "ZZZUSDT"]
    seeded = {
        (metric, symbol): seed(
            metric, NOW - 2 * PERIOD_MS if metric == "basis" else OLD_LAST, symbol=symbol
        )
        for symbol in inventory
        for metric in ("taker_ratio", "basis")
    }
    peer.block_symbol = "AAAUSDT"
    peer.published_rows = True
    synced: set[Path] = set()
    real_fsync = os.fsync
    real_wait = tape.Pacer.wait
    admissions: list[tape.Pacer] = []

    def assert_progress(
        symbols: tuple[str, ...], timestamp: int, *, durable: bool, all_metrics: bool = False
    ) -> None:
        metrics = ("taker_ratio", "basis") if all_metrics else ("taker_ratio",)
        for symbol in symbols:
            for metric in metrics:
                path = seeded[metric, symbol].path
                assert json.loads(path.read_bytes().splitlines()[-1])["timestamp"] == timestamp
                if durable:
                    assert path in synced
                    assert tape.MetricFile(metric, symbol).last == timestamp

    async def scenario() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()

        def fsync(fd: int) -> None:
            real_fsync(fd)
            if stat.S_ISREG(os.fstat(fd).st_mode):
                path = Path(f"/proc/self/fd/{fd}").readlink()
                synced.add(path)
                if path.parent.name == "basis" and path.stem == "ZZZUSDT":
                    loop.call_soon_threadsafe(stop.set)

        async def symbols(_pacer: tape.Pacer) -> list[str]:
            return list(inventory)

        async def wait(pacer: tape.Pacer) -> None:
            await real_wait(pacer)
            admissions.append(pacer)

        monkeypatch.setattr(tape, "perpetual_symbols", symbols)
        monkeypatch.setattr(tape.Pacer, "wait", wait)
        monkeypatch.setattr(os, "fsync", fsync)
        job = asyncio.create_task(tape.poll_statistics(stop))
        try:
            assert await asyncio.wait_for(asyncio.to_thread(peer.blocked.wait, WAIT_S), WAIT_S)
            await asyncio.to_thread(
                assert_progress, ("BTCUSDT", "ETHUSDT"), NOW - PERIOD_MS, durable=True
            )
            await asyncio.to_thread(
                assert_progress, ("AAAUSDT", "ZZZUSDT"), OLD_LAST, durable=False
            )
        finally:
            peer.release.set()
            await asyncio.wait_for(job, WAIT_S)
        await asyncio.to_thread(
            assert_progress, tuple(inventory), NOW - PERIOD_MS, durable=True, all_metrics=True
        )
        assert list(dict.fromkeys(peer.request_symbols)) == [
            "BTCUSDT",
            "ETHUSDT",
            "AAAUSDT",
            "ZZZUSDT",
        ]
        assert all(code == 200 for _metric, _start, _end, code in peer.calls)
        assert len(admissions) == len(peer.calls)
        assert len({id(pacer) for pacer in admissions}) == 1
        assert 0 < len(admissions[0].sent) <= 300

    asyncio.run(scenario())


def test_pacer_keeps_rate_limit_pause_before_admission(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        instants = [0.0]
        waits: list[float] = []

        async def sleep(delay: float) -> None:
            waits.append(delay)
            instants[0] += delay

        monkeypatch.setattr(time, "monotonic", lambda: instants[0])
        monkeypatch.setattr(asyncio, "sleep", sleep)
        pacer = tape.Pacer()
        for _ in range(300):
            await pacer.wait()
        await pacer.wait()
        pacer.pause(120)
        await pacer.wait()
        assert waits == [300.1, 120.0]

    asyncio.run(scenario())


def test_existing_lifetime_lock_refuses_second_owner_without_rewriting(tmp_path: Path) -> None:
    path = tmp_path / ".lock"
    owner = tape.take_lock(path)
    assert owner is not None
    try:
        before = path.read_bytes()
        assert tape.take_lock(path) is None
        assert path.read_bytes() == before
    finally:
        owner.close()
    replacement = tape.take_lock(path)
    assert replacement is not None
    replacement.close()


@pytest.mark.parametrize("argument", ["--help", "-h"])
def test_actual_help_cli_creates_no_recorder_data(argument: str, tmp_path: Path) -> None:
    result = run_owned(
        [sys.executable, "-I", str(Path(tape.__file__).resolve()), argument],
        env={**os.environ, "TAPE_ROOT": str(tmp_path)},
        timeout_s=WAIT_S,
    )
    assert result.returncode == 0
    assert "usage: tape_recorder.py" in result.stdout
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "symbol",
    ["SAHARAUSDT", "BTCUSDC", "IPUSDC", "1000PEPEUSDT", "XAUUSDT", LOBSTER],
)
def test_all_market_liquidation_filter_keeps_usdt_and_usdc_perpetuals(symbol: str) -> None:
    assert tape.stablecoin_perpetual_row({"e": "forceOrder", "o": {"s": symbol, "st": 1}})
    # A row without the stream-type marker is judged by its symbol alone.
    assert tape.stablecoin_perpetual_row({"e": "forceOrder", "o": {"s": symbol}})


@pytest.mark.parametrize(
    "symbol",
    # Dated USD-M delivery contracts, USD-M perpetuals margined in BTC, USD1 or U (all listed in
    # tests/unit/binance_market/rest_data/exchange_info_fapi.json), and COIN-M names.
    ["BTCUSDT_270326", "ETHUSDT_261225", "ETHBTC", "BTCUSD1", "BTCU", "BTCUSD_PERP"],
)
def test_all_market_liquidation_filter_drops_every_other_contract(symbol: str) -> None:
    assert not tape.stablecoin_perpetual_row({"e": "forceOrder", "o": {"s": symbol, "st": 1}})


def test_all_market_liquidation_filter_on_measured_frames() -> None:
    assert tape.stablecoin_perpetual_row(json.loads(USDM_FRAME))
    assert tape.stablecoin_perpetual_row(json.loads(USDC_FRAME))
    assert not tape.stablecoin_perpetual_row(json.loads(DATED_USDM_FRAME))
    assert not tape.stablecoin_perpetual_row(json.loads(BTC_MARGINED_FRAME))
    assert not tape.stablecoin_perpetual_row(json.loads(COIN_M_FRAME))
    # The COIN-M marker drops a row even when its symbol looks like a USDT perpetual.
    assert not tape.stablecoin_perpetual_row({"e": "forceOrder", "o": {"s": "BTCUSDT", "st": 2}})
    # Messages that name no contract, or of another shape, are written as received.
    assert tape.stablecoin_perpetual_row({"e": "forceOrder", "o": {"st": 1}})
    assert tape.stablecoin_perpetual_row({"e": "forceOrder", "o": {"s": 7, "st": 1}})
    assert tape.stablecoin_perpetual_row({"result": None, "id": 1})
    assert tape.stablecoin_perpetual_row([json.loads(COIN_M_FRAME)])


def test_liquidation_stream_writes_perpetual_rows_unchanged_and_drops_the_rest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frames = [COIN_M_FRAME, USDM_FRAME, DATED_USDM_FRAME, BTC_MARGINED_FRAME, USDC_FRAME]
    connected: list[str] = []

    async def scenario() -> None:
        stop = asyncio.Event()

        class Socket:
            async def __aenter__(self) -> Self:
                return self

            async def __aexit__(self, *_exc: object) -> bool:
                return False

            def __aiter__(self) -> AsyncIterator[str]:
                return self.receive()

            async def receive(self) -> AsyncIterator[str]:
                for frame in frames:
                    yield frame
                stop.set()

        def connect(url: str, **_options: object) -> Socket:
            connected.append(url)
            return Socket()

        monkeypatch.setattr(websockets, "connect", connect)
        await asyncio.wait_for(
            tape.record_stream(
                "um", lambda: tape.UM_LIQUIDATIONS, stop, keep=tape.stablecoin_perpetual_row
            ),
            WAIT_S,
        )

    asyncio.run(scenario())
    assert connected == [tape.UM_LIQUIDATIONS]
    rows = [
        line
        for path in sorted((tmp_path / "liquidations" / "um").glob("*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    # Each kept USDT/USDC perpetual row is byte-identical to the row written before the filter
    # existed; the COIN-M, dated and BTC-margined rows are not written.
    assert rows == [
        json.dumps({"rt": NOW, "m": json.loads(frame)}, separators=(",", ":"))
        for frame in (USDM_FRAME, USDC_FRAME)
    ]
    gaps = [
        line
        for path in sorted((tmp_path / "liquidations" / "um-gaps").glob("*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    # The dropped COIN-M frame still proves the connection was up: the start gap closes at it.
    assert gaps == [json.dumps({"from": NOW, "to": NOW})]


def test_depth_polls_only_perpetuals_with_an_encoded_symbol(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    requested: list[str] = []
    opened: list[tape.DayFiles] = []
    USDT = {"marginAsset": "USDT"}  # noqa: N806 -- One shared fixture field, named like the asset it holds.
    listing = {
        "symbols": [
            {"symbol": "BTCUSDT", "status": "TRADING", "contractType": "PERPETUAL", **USDT},
            {
                "symbol": "BTCUSDT_261225",
                "status": "TRADING",
                "contractType": "CURRENT_QUARTER",
                **USDT,
            },
            {"symbol": LOBSTER, "status": "TRADING", "contractType": "PERPETUAL", **USDT},
            {"symbol": "OLDUSDT", "status": "SETTLING", "contractType": "PERPETUAL", **USDT},
            # Crypto only: a TradFi perpetual (XAUUSDT is TRADIFI_PERPETUAL) is not polled.
            {"symbol": "XAUUSDT", "status": "TRADING", "contractType": "TRADIFI_PERPETUAL", **USDT},
            # A perpetual margined in another asset is not polled either (LIQ-PERPETUALS-ONLY).
            {
                "symbol": "ETHBTC",
                "status": "TRADING",
                "contractType": "PERPETUAL",
                "marginAsset": "BTC",
            },
        ]
    }

    class Tracked(tape.DayFiles):
        def __init__(self, folder: Path) -> None:
            super().__init__(folder)
            opened.append(self)

    async def scenario() -> None:
        stop = asyncio.Event()

        async def get_json(url: str) -> object:
            requested.append(url)
            if url.endswith("/fapi/v1/exchangeInfo"):
                return listing
            if sum("/fapi/v1/depth?" in seen for seen in requested) == 2:
                stop.set()
            return {"E": 7, "T": 8, "bids": [["1", "2"]], "asks": [["3", "4"]]}

        monkeypatch.setattr(tape, "get_json", get_json)
        await asyncio.wait_for(tape.poll_depth(stop), WAIT_S)

    monkeypatch.setattr(tape, "DayFiles", Tracked)
    monkeypatch.setattr(tape, "DEPTH_EVERY_S", 0.01)
    try:
        asyncio.run(scenario())
    finally:
        for files in opened:
            files.close()
    depth = [url for url in requested if "/fapi/v1/depth?" in url]
    assert all(url.isascii() for url in depth)
    assert [urllib.parse.parse_qs(urllib.parse.urlsplit(url).query) for url in depth] == [
        {"symbol": ["BTCUSDT"], "limit": ["20"]},
        {"symbol": [LOBSTER], "limit": ["20"]},
    ]
    rows = [
        json.loads(line)
        for path in sorted((tmp_path / "depth" / "um").glob("*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    assert [(row["s"], row["b"], row["a"]) for row in rows] == [
        ("BTCUSDT", [["1", "2"]], [["3", "4"]]),
        (LOBSTER, [["1", "2"]], [["3", "4"]]),
    ]
