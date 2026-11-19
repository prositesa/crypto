"""``market check`` on the REAL composition root, over loopback sockets (Phase 3, task T16).

Nothing here is a fake of the program: the command line (``app.run_market``), the wiring
(``BinanceMarketWiring``), the HTTP transport, the WebSocket transport (``websockets``), the Binance
catalog and decoder, the waiter and the hub are the production ones. Only the exchange is a stand-in
on 127.0.0.1: the HTTP fakes of the Phase 2 tests answer the CAPTURED REST bodies, and two
``ScriptedWsServer`` hosts (one per stream host) acknowledge every control message and push a few
SYNTHETIC frames of the shapes of the captured ones. What this proves, which no fake-transport test
can: the four links go to the right host and the right route, the control messages on the wire are
the ones the catalog builds, the pool is shared, the real clock and waiter run the hub for seconds,
and everything (sockets, tasks, threads) is gone when the command returns.

The test waits in real time (about 8 seconds): it is the one test of the directory that does.
"""

import asyncio
import gc
import io
import json
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from types import TracebackType
from typing import Any, Final, Self

from websockets.exceptions import ConnectionClosed

from tests.contract.stream.scripted_server import ScriptedPeer, ScriptedWsServer
from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.fake_exchange import Reply, Route
from tests.unit.binance_read.rig import LoopbackRig, loopback_rig
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl import app
from trader.admin.ctl.market_real_wiring import (
    BinanceMarketWiring,
    production_market_config,
    production_read_settings,
)
from trader.admin.ctl.market_wiring import MarketConfig, MarketContext, MarketRuntime
from trader.marketdata.subscriptions import ControlLedger, ReplyVerdict
from trader_domain.clock import Clock, SystemClock
from trader_domain.market_models import StreamHost
from trader_domain.market_ports import ControlReply, ControlReplyKind
from trader_domain.stream_seam import ControlMethod

WINDOW_S: Final = 6
PUSH_EVERY_S: Final = 0.2
JOIN_S: Final = 30
HOUR_MS: Final = 3_600_000
EXCHANGE_HOSTS: Final = 2
DIAGNOSTIC_LINKS: Final = 8
DIAGNOSTIC_PEERS: Final = 8
DIAGNOSTIC_CONTROLS: Final = 12
DIAGNOSTIC_MESSAGE_CHARS: Final = 2000
DIAGNOSTIC_REPORT_CHARS: Final = 8000
REST_ROUTES: Final = {
    "futures": {
        "/fapi/v1/exchangeInfo": "exchange_info_fapi.json",
        "/fapi/v1/depth": "depth_btcusdt_l100.json",
        "/fapi/v1/klines": "klines_btcusdt_1m_last40.json",
        "/fapi/v1/ticker/bookTicker": "book_tickers_fapi.json",
        "/fapi/v1/premiumIndex": "premium_index_fapi.json",
        "/fapi/v1/tradingSchedule": "trading_schedule.json",
    },
    "coin_m": {
        "/dapi/v1/exchangeInfo": "exchange_info_dapi.json",
        "/dapi/v1/depth": "depth_btcusd_perp_l5.json",
        "/dapi/v1/klines": "klines_btcusd_perp_1m_l3.json",
        "/dapi/v1/ticker/bookTicker": "book_tickers_dapi.json",
        "/dapi/v1/premiumIndex": "premium_index_dapi.json",
    },
}
"""The answers of the fake hosts: the captured bodies. ``/fapi/v1/time`` keeps the fake's default,
which is the real clock, so that the clock offset of the run is about zero."""


def fixed(body: bytes) -> Route:
    return lambda _request: Reply(body=body)


def synthetic_frame(name: str, now_ms: int, counter: int) -> str | None:
    """A frame of the stream ``name`` in the shape of the captured ones (SYNTHETIC numbers)."""
    if name == "!bookTicker":
        data: object = {
            "e": "bookTicker", "u": 10_000 + counter, "s": "BTCUSDT", "ps": "BTCUSDT",
            "b": "82784.30", "B": "6.401", "a": "82784.40", "A": "5.654",
            "T": now_ms, "E": now_ms, "st": 1,
        }  # fmt: skip
    elif name == "!markPrice@arr@1s":
        data = [
            {
                "e": "markPriceUpdate", "E": now_ms, "s": "BTCUSDT", "p": "82786.24",
                "ap": "82786.24", "P": "82779.56", "i": "82830.84", "r": "-0.00000500",
                "T": now_ms + HOUR_MS, "st": 1,
            }
        ]  # fmt: skip
    elif name == "tradingSession":
        data = {
            "e": "EquityUpdate", "E": now_ms, "t": now_ms - HOUR_MS, "T": now_ms + HOUR_MS,
            "S": "NO_TRADING",
        }  # fmt: skip
    elif name == "btcusd_perp@depth@100ms":
        data = {
            "e": "depthUpdate", "E": now_ms, "T": now_ms, "s": "BTCUSD_PERP", "ps": "BTCUSD",
            "U": 500 + counter, "u": 500 + counter, "pu": 499 + counter, "b": [], "a": [], "st": 2,
        }  # fmt: skip
    elif name == "btcusd_perp@markPrice@1s":
        data = {
            "e": "markPriceUpdate", "E": now_ms, "s": "BTCUSD_PERP", "p": "82786.2",
            "ap": "82786.2", "P": "82779.5", "i": "82830.8", "r": "0.00010000",
            "T": now_ms + HOUR_MS, "st": 2,
        }  # fmt: skip
    else:
        return None
    return json.dumps({"stream": name, "data": data})


PEER_TRACE: dict[int, dict[str, Any]] = {}  # DIAG (revert): bounded per-peer push metadata.


async def serve_peer(peer: ScriptedPeer, clock: SystemClock) -> None:
    """Acknowledge every control message like the exchange does (any name) and push frames."""
    seen = 0
    names: list[str] = []
    counters: dict[str, int] = {}
    row: dict[str, Any] = {"iters": 0, "frames": 0, "max_gap_ms": 0, "max_send_ms": 0}
    if len(PEER_TRACE) < 32:
        PEER_TRACE[id(peer)] = row
    row["path"] = peer.request.path[:60]
    try:
        while not peer.finished.is_set():
            start = clock.monotonic_ns()
            if "last_ns" in row:
                row["max_gap_ms"] = max(row["max_gap_ms"], (start - row["last_ns"]) // 1_000_000)
            row["last_ns"] = start
            row["iters"] += 1
            while seen < len(peer.received):
                message = peer.received[seen]
                seen += 1
                control = json.loads(message)
                reply, names = control_reply(control, names)
                await peer.send_text(json.dumps(reply))
            now_ms = clock.now_utc_ns() // 1_000_000
            texts = synthetic_frames(list(names), now_ms, counters)
            row["names"] = len(names)
            row["last_count"] = len(texts)
            sent = clock.monotonic_ns()
            for text in texts:
                await peer.send_text(text)
            done = clock.monotonic_ns()
            row["max_send_ms"] = max(row["max_send_ms"], (done - sent) // 1_000_000)
            if texts:
                row["frames"] += len(texts)
                row["last_frame_ns"] = done
            await asyncio.sleep(PUSH_EVERY_S)
    except ConnectionClosed:
        row["closed"] = 1
        return
    except BaseException as error:
        row["error"] = f"{type(error).__name__}: {str(error)[:160]}"
        raise


def control_reply(control: dict[str, Any], names: list[str]) -> tuple[dict[str, object], list[str]]:
    """The exchange's set semantics: both mutations ACK, and LIST alone returns names."""
    method = control["method"]
    if method == "LIST_SUBSCRIPTIONS":
        return {"result": list(names), "id": control["id"]}, list(names)
    if method == "SUBSCRIBE":
        updated = list(dict.fromkeys([*names, *control["params"]]))
    elif method == "UNSUBSCRIBE":
        removed = frozenset(control["params"])
        updated = [name for name in names if name not in removed]
    else:
        raise ValueError("the loopback exchange received an unknown control method")
    return {"result": None, "id": control["id"]}, updated


def test_synthetic_subscribe_list_unsubscribe_list_obeys_the_real_control_ledger() -> None:
    ledger = ControlLedger(BinanceStreamCatalog())
    names: list[str] = []
    replies = []
    for wanted in (("!bookTicker", "btcusdt@depth@100ms"), ()):
        for control in ledger.plan_batch(wanted):
            reply, names = control_reply(
                {
                    "method": control.method.value,
                    "params": list(control.params),
                    "id": control.request_id,
                },
                names,
            )
            replies.append(reply)
            payload = reply["result"]
            assert payload is None or isinstance(payload, list)
            listing = payload is not None
            observed = ledger.on_reply(
                ControlReply(
                    kind=ControlReplyKind.LISTING if listing else ControlReplyKind.ACK,
                    request_id=control.request_id,
                    streams=tuple(payload) if isinstance(payload, list) else (),
                )
            )
            assert observed.failure is None
        assert ledger.settled(wanted)
    assert replies == [
        {"result": None, "id": 1},
        {"result": ["!bookTicker", "btcusdt@depth@100ms"], "id": 2},
        {"result": None, "id": 3},
        {"result": [], "id": 4},
    ]
    assert names == []


def test_synthetic_duplicate_subscriptions_have_set_semantics_and_echo_is_a_snapshot() -> None:
    names: list[str] = []
    for request_id, params in enumerate(
        (["!bookTicker", "!bookTicker"], ["btcusdt@depth@100ms", "!bookTicker"]), start=1
    ):
        original = list(names)
        reply, updated = control_reply(
            {"method": "SUBSCRIBE", "params": params, "id": request_id}, names
        )
        assert reply == {"result": None, "id": request_id}
        assert names == original
        names = updated
    echo, names = control_reply({"method": "LIST_SUBSCRIPTIONS", "id": 3}, names)
    assert names == ["!bookTicker", "btcusdt@depth@100ms"]
    reply, names = control_reply(
        {"method": "UNSUBSCRIBE", "params": ["!bookTicker", "not-subscribed"], "id": 4}, names
    )
    assert reply == {"result": None, "id": 4}
    assert names == ["btcusdt@depth@100ms"]
    assert echo == {"result": ["!bookTicker", "btcusdt@depth@100ms"], "id": 3}


def synthetic_frames(names: list[str], now_ms: int, counters: dict[str, int]) -> list[str]:
    """Advance each emitted feed's own sequence; unrelated/unknown names cannot create gaps."""
    frames = []
    for name in names:
        counter = counters.get(name, 0) + 1
        text = synthetic_frame(name, now_ms, counter)
        if text is not None:
            counters[name] = counter
            frames.append(text)
    return frames


def test_synthetic_depth_sequence_is_contiguous_with_other_watched_names() -> None:
    depth = "btcusd_perp@depth@100ms"
    counters: dict[str, int] = {}
    updates: list[dict[str, Any]] = []
    for turn in range(4):
        names = [depth, "btcusd_perp@bookTicker", "btcusd_perp@kline_1m"]
        if turn % 2:
            names = ["!markPrice@arr@1s", *reversed(names)]
        frames = [json.loads(text) for text in synthetic_frames(names, 1000 + turn, counters)]
        updates.extend(frame["data"] for frame in frames if frame["stream"] == depth)
    assert [(row["U"], row["u"], row["pu"]) for row in updates] == [
        (501, 501, 500),
        (502, 502, 501),
        (503, 503, 502),
        (504, 504, 503),
    ]
    assert counters == {depth: 4, "!markPrice@arr@1s": 2}


class LoopbackStreams:
    """The two stream hosts of the exchange on 127.0.0.1, in a thread of their own.

    The command under test runs ``asyncio.run`` itself, so the servers live in another event loop.
    ``origins`` are the ``ws://`` origins to hand to the wiring; after ``__exit__`` the servers, the
    feeders and the thread are gone and ``fstream`` and ``dstream`` can be read.
    """

    def __init__(self) -> None:
        self.fstream: ScriptedWsServer | None = None
        self.dstream: ScriptedWsServer | None = None
        self.origins: dict[StreamHost, str] = {}
        self.error: BaseException | None = None
        self._ready = threading.Event()
        self._stop: asyncio.Event | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread = threading.Thread(target=self._run, name="loopback-streams")

    def __enter__(self) -> Self:
        self._thread.start()
        assert self._ready.wait(JOIN_S), "the stream servers did not start"
        assert self.error is None, self.error
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._loop is not None and self._stop is not None:
            self._loop.call_soon_threadsafe(self._stop.set)
        self._thread.join(JOIN_S)
        assert not self._thread.is_alive(), "the stream servers did not stop"
        assert self.error is None, self.error

    def _run(self) -> None:
        try:
            asyncio.run(self._main())
        except BaseException as error:  # noqa: BLE001 - handed to the test thread
            self.error = error
            self._ready.set()

    async def _main(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        self.fstream, self.dstream = ScriptedWsServer(), ScriptedWsServer()
        await self.fstream.start()
        await self.dstream.start()
        self.origins = {
            StreamHost.FSTREAM: self.fstream.origin,
            StreamHost.DSTREAM: self.dstream.origin,
        }
        clock = SystemClock()
        tasks: list[asyncio.Task[None]] = []

        async def feed(server: ScriptedWsServer) -> None:
            started = 0
            while True:
                while started < len(server.peers):
                    tasks.append(asyncio.ensure_future(serve_peer(server.peers[started], clock)))
                    started += 1
                await asyncio.sleep(0.05)

        feeders = [
            asyncio.ensure_future(feed(self.fstream)),
            asyncio.ensure_future(feed(self.dstream)),
        ]
        self._ready.set()
        try:
            await self._stop.wait()
        finally:
            for task in [*feeders, *tasks]:
                task.cancel()
            await asyncio.gather(*feeders, *tasks, return_exceptions=True)
            await self.fstream.stop()
            await self.dstream.stop()


def serve_rest(rig: LoopbackRig) -> None:
    for fake, key in ((rig.futures, "futures"), (rig.coin_m, "coin_m")):
        for path, name in REST_ROUTES[key].items():
            fake.route(path, fixed(raw_body(name)))


def symbol_part_is_lower(name: object) -> bool:
    """The symbol of a stream name is lower case (the kind after ``@`` is not)."""
    assert isinstance(name, str)
    if name == "tradingSession" or name.startswith("!"):
        return True
    head = name.split("@", 1)[0]
    return head == head.lower()


def controls_of(peer: ScriptedPeer) -> list[dict[str, Any]]:
    return [json.loads(message) for message in peer.received if isinstance(message, str)]


@dataclass
class ObservedMarketWiring:
    """Delegate the actual wiring and retain one bounded, read-only diagnostic snapshot."""

    actual: BinanceMarketWiring
    diagnostics: dict[str, object] = field(default_factory=dict)

    def market_settings(self) -> MarketConfig:
        return self.actual.market_settings()

    @asynccontextmanager
    async def runtime(
        self, clock: Clock, *, coinm_host: StreamHost | None = None
    ) -> AsyncIterator[MarketRuntime]:
        async with self.actual.runtime(clock, coinm_host=coinm_host) as runtime:
            try:
                yield runtime
            finally:
                observed = runtime.hub.diagnostics()
                self.diagnostics = {
                    "links": [
                        {
                            "name": link.connection_id,
                            "generation": link.generation,
                            "reconnects": link.reconnects_1h,
                            "last_failure": None
                            if link.last_failure is None
                            else {
                                "kind": link.last_failure.kind.value,
                                "detail": link.last_failure.detail,
                            },
                        }
                        for link in observed.links[:DIAGNOSTIC_LINKS]
                    ],
                    "resumes": observed.resumes,
                    "crashes": observed.crash_count,
                    "crash_samples": observed.crash_samples[:DIAGNOSTIC_CONTROLS],
                }


def failure_diagnostics(streams: LoopbackStreams, wiring: ObservedMarketWiring, text: str) -> str:
    """Evidence for an unexpected physical reconnect; acceptance remains exactly four links."""
    peers = [
        {
            "host": host,
            "path": peer.request.path,
            "controls": [
                message[:DIAGNOSTIC_MESSAGE_CHARS]
                if isinstance(message, str)
                else repr(message[:DIAGNOSTIC_MESSAGE_CHARS])
                for message in peer.received[-DIAGNOSTIC_CONTROLS:]
            ],
            "finished": peer.finished.is_set(),
            "end": None
            if peer.end is None
            else {
                "kind": type(peer.end).__name__,
                "received_code": None if peer.end.rcvd is None else peer.end.rcvd.code,
                "sent_code": None if peer.end.sent is None else peer.end.sent.code,
            },
        }
        for host, server in (("fstream", streams.fstream), ("dstream", streams.dstream))
        if server is not None
        for peer in server.peers[:DIAGNOSTIC_PEERS]
    ]
    return json.dumps(
        {"hub": wiring.diagnostics, "peers": peers, "report": text[-DIAGNOSTIC_REPORT_CHARS:]},
        ensure_ascii=True,
    )


def test_the_whole_check_runs_on_the_real_stack_over_loopback_and_leaves_nothing_behind() -> None:
    out, err = io.StringIO(), io.StringIO()
    with LoopbackStreams() as streams, loopback_rig() as rig:
        serve_rest(rig)
        read = production_read_settings().model_copy(
            update={"futures_origin": rig.futures.origin, "coin_m_origin": rig.coin_m.origin}
        )
        wiring = ObservedMarketWiring(
            BinanceMarketWiring(
                production_market_config(),
                read,
                stream_origins=streams.origins,
                allow_plaintext_loopback=True,
            )
        )
        code = app.run_market(
            MarketContext.create(SystemClock(), out, err),
            wiring,
            ["market", "check", "--seconds", str(WINDOW_S), "--symbols", "BTCUSDT,BTCUSD_PERP"],
        )
        gc.collect()
        rest_requests = [*rig.futures.requests, *rig.coin_m.requests]
        assert rest_requests
        assert {request.method for request in rest_requests} == {"GET"}
        assert all(not request.has_api_key_header for request in rest_requests)
        assert all(
            not {"signature", "timestamp", "recvWindow"} & set(request.query)
            for request in rest_requests
        )
        assert rig.spot.requests == []
    assert streams.fstream is not None
    assert streams.dstream is not None
    text = out.getvalue()
    assert err.getvalue() == ""
    assert code in {1, 3}, (code, text[-1500:])
    assert text.isascii()
    diagnostic = failure_diagnostics(streams, wiring, text)

    # four links, each to the right host and the right route, none to any other path
    for server in (streams.fstream, streams.dstream):
        assert sorted(request.path for request in server.requests) == [
            "/market/stream",
            "/public/stream",
        ], diagnostic
        for request in server.requests:
            assert request.headers["user-agent"] == "trader-desktop"
            assert "origin" not in request.headers
            assert "authorization" not in request.headers
    assert len(streams.fstream.peers) == len(streams.dstream.peers) == EXCHANGE_HOSTS, diagnostic

    # the control messages on the wire are the ones the catalog builds
    by_route = {
        (name, peer.request.path): controls_of(peer)
        for name, server in (("f", streams.fstream), ("d", streams.dstream))
        for peer in server.peers
    }
    first = {key: messages[0] for key, messages in by_route.items()}
    assert first[("f", "/public/stream")]["params"][0] == "!bookTicker"
    # The watch update may precede or follow the first subscriber batch.
    assert set(first[("f", "/market/stream")]["params"]) in (
        {"!markPrice@arr@1s", "tradingSession"},
        {"!markPrice@arr@1s", "tradingSession", "btcusdt@kline_1m"},
    )
    assert first[("d", "/public/stream")]["params"][0] == "btcusd_perp@depth@100ms"
    assert first[("d", "/market/stream")]["params"][0] == "btcusd_perp@markPrice@1s"
    allowed = {"SUBSCRIBE", "UNSUBSCRIBE", "LIST_SUBSCRIPTIONS"}
    for messages in by_route.values():
        assert {message["method"] for message in messages} <= allowed
        ids = [message["id"] for message in messages]
        assert ids == sorted(set(ids))  # one counter per connection, never reused
        for message in messages:
            params = message.get("params", [])
            assert isinstance(params, list)
            assert len(params) <= 50
            assert all(symbol_part_is_lower(name) for name in params)
            assert all("/" not in name and "listen" not in name.lower() for name in params)
    subscribed = {
        name
        for messages in by_route.values()
        for message in messages
        if message["method"] == "SUBSCRIBE"
        for name in message["params"]
    }
    assert {"btcusdt@bookTicker", "btcusdt@depth@100ms", "btcusdt@kline_1m"} <= subscribed
    assert {"btcusd_perp@bookTicker", "btcusd_perp@kline_1m"} <= subscribed

    # frames flowed on every link, the pool was shared, and every connection ended
    for link in ("fstream/public", "fstream/market", "dstream/public", "dstream/market"):
        row = next(line for line in text.splitlines() if line.strip().startswith(link))
        assert "LIVE" in row, row
        assert float(row.split()[2]) > 0, row
    assert "weight " in text
    for server in (streams.fstream, streams.dstream):
        assert all(peer.finished.is_set() for peer in server.peers)
        assert server.open_connections == 0
    assert threading.active_count() == 1


def test_a_watch_update_after_the_first_batch_keeps_the_original_list_echo() -> None:
    """A base batch in flight and the later kline delta each retain their own LIST wish."""
    ledger = ControlLedger(BinanceStreamCatalog())
    base = ("!markPrice@arr@1s", "tradingSession")
    watched = (*base, "btcusdt@kline_1m")
    initial = ledger.plan_batch(base)
    assert [(item.method, item.params, item.request_id) for item in initial] == [
        (ControlMethod.SUBSCRIBE, base, 1),
        (ControlMethod.LIST_SUBSCRIPTIONS, (), 2),
    ]
    changed = ledger.plan_batch(watched)
    assert [(item.method, item.params, item.request_id) for item in changed] == [
        (ControlMethod.SUBSCRIBE, ("btcusdt@kline_1m",), 3),
        (ControlMethod.LIST_SUBSCRIPTIONS, (), 4),
    ]
    assert ledger.sent == frozenset(watched)
    assert ledger.pending == 4
    assert not ledger.settled(watched)
    acknowledged = ledger.on_reply(ControlReply(kind=ControlReplyKind.ACK, request_id=1))
    assert acknowledged.verdict is ReplyVerdict.ACKNOWLEDGED
    first_list = ledger.on_reply(
        ControlReply(kind=ControlReplyKind.LISTING, request_id=2, streams=base)
    )
    assert first_list.verdict is ReplyVerdict.LISTED
    assert first_list.failure is None
    assert not ledger.settled(watched)
    acknowledged = ledger.on_reply(ControlReply(kind=ControlReplyKind.ACK, request_id=3))
    assert acknowledged.verdict is ReplyVerdict.ACKNOWLEDGED
    final_list = ledger.on_reply(
        ControlReply(kind=ControlReplyKind.LISTING, request_id=4, streams=watched)
    )
    assert final_list.verdict is ReplyVerdict.LISTED
    assert final_list.failure is None
    assert ledger.settled(watched)
    assert ledger.pending == 0
    assert ledger.next_request_id == 5
    assert ledger.plan_batch(watched) == ()


def test_a_watch_update_before_the_first_batch_is_subscribed_together() -> None:
    """When the current wish already includes the kline, one exact initial batch carries it."""
    ledger = ControlLedger(BinanceStreamCatalog())
    watched = ("!markPrice@arr@1s", "tradingSession", "btcusdt@kline_1m")
    initial = ledger.plan_batch(watched)
    assert [(item.method, item.params, item.request_id) for item in initial] == [
        (ControlMethod.SUBSCRIBE, watched, 1),
        (ControlMethod.LIST_SUBSCRIPTIONS, (), 2),
    ]
    assert ledger.sent == frozenset(watched)
    assert ledger.pending == 2
    assert not ledger.settled(watched)
    acknowledged = ledger.on_reply(ControlReply(kind=ControlReplyKind.ACK, request_id=1))
    assert acknowledged.verdict is ReplyVerdict.ACKNOWLEDGED
    final_list = ledger.on_reply(
        ControlReply(kind=ControlReplyKind.LISTING, request_id=2, streams=watched)
    )
    assert final_list.verdict is ReplyVerdict.LISTED
    assert final_list.failure is None
    assert ledger.settled(watched)
    assert ledger.pending == 0
    assert ledger.next_request_id == 3
    assert ledger.plan_batch(watched) == ()
