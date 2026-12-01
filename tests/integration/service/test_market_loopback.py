"""L8 captured Phase3 data crosses real TCP, native wiring and public Unix IPC.

Existing HTTP/WS loopback rigs stand in for the public exchange. Recording
bytes and October10 timestamps remain unchanged; no freshness, account,
production CoreUID1001 or provider-readiness claim follows. Ordinary gate UID1000
sends no body and must be refused. ROOT separately invokes this same helper as
genuine UID0 to prove snapshot and subscribed data. The replay Clock is injected into
both the hub and fake exchange; no auth seam or captured timestamp is patched.
"""

import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Final

from tests.contract.stream.scripted_server import ScriptedPeer, ScriptedWsServer
from tests.integration.marketdata.recording import (
    ALL_BOOK_TICKER,
    FSTREAM_PUBLIC,
    Frame,
    Recording,
    load_recording,
)
from tests.unit.binance_read.rig import LoopbackRig, loopback_rig
from tests.unit.ctl.test_market_loopback_hub import control_reply, fixed, serve_rest
from trader.admin.ctl.market_real_wiring import (
    BinanceMarketWiring,
    production_market_config,
    production_read_settings,
)
from trader.marketdata.events import MarketEventKind
from trader.marketdata.feeds import FeedPolicy
from trader.sys.service.server import CORE_PEER_UIDS, CoreServer, PublicMarketHub
from trader_domain.clock import NS_PER_MS, SystemClock, utc_datetime_from_ns
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import (
    CoreHealth,
    CoreReply,
    MarketUpdate,
    SnapshotReply,
    SnapshotRequest,
    Subscribed,
    SubscribeRequest,
    decode_reply,
    encode_request,
    frame_length,
)
from trader_domain.market_models import BookTop, DataSource, StreamHost

FIRST_UPDATE: Final = 11_781_076_673_682
SECOND_UPDATE: Final = 11_781_077_016_503
FIRST_EVENT_MS: Final = 1_791_619_656_426
SECOND_EVENT_MS: Final = 1_791_619_661_438
NETWORK_BOUND_S: Final = 10
CONTROL_POLL_S: Final = 0.01
MAX_UPDATES: Final = 32
NATIVE_ALLOWED_UIDS: Final = frozenset({0, 1002, 1003})
type _Hosts = tuple[ScriptedWsServer, ScriptedWsServer]
type _Subscriptions = dict[ScriptedPeer, list[str]]


class _RecordedClock:
    """Captured UTC epoch; real host monotonic progress still drives every timer."""

    def __init__(self, start_utc_ns: int) -> None:
        self._base = SystemClock()
        self._start_mono_ns = self._base.monotonic_ns()
        self._start_utc_ns = start_utc_ns

    def now_utc_ns(self) -> int:
        return self._start_utc_ns + self._base.monotonic_ns() - self._start_mono_ns

    def now_utc(self) -> datetime:
        return utc_datetime_from_ns(self.now_utc_ns())

    def monotonic_ns(self) -> int:
        return self._base.monotonic_ns()


async def _until(predicate: Callable[[], bool], changed: asyncio.Event) -> None:
    async with asyncio.timeout(NETWORK_BOUND_S):
        while not predicate():
            changed.clear()
            await changed.wait()


async def _acknowledge(
    hosts: _Hosts, subscriptions: _Subscriptions, changed: asyncio.Event
) -> None:
    """Reuse existing exchange controls; emit no synthetic market row."""
    seen: dict[ScriptedPeer, int] = {}
    while True:
        for host in hosts:
            for peer in tuple(host.peers):
                position = seen.get(peer, 0)
                while position < len(peer.received):
                    message = peer.received[position]
                    assert isinstance(message, str)
                    response, names = control_reply(
                        json.loads(message), subscriptions.get(peer, [])
                    )
                    await peer.send_text(json.dumps(response))
                    subscriptions[peer] = names
                    changed.set()
                    position += 1
                    seen[peer] = position
        await asyncio.sleep(CONTROL_POLL_S)


@asynccontextmanager
async def _stream_hosts() -> AsyncIterator[tuple[_Hosts, _Subscriptions, asyncio.Event]]:
    hosts = (ScriptedWsServer(), ScriptedWsServer())
    subscriptions: _Subscriptions = {}
    changed = asyncio.Event()
    await hosts[0].start()
    control: asyncio.Task[None] | None = None
    try:
        await hosts[1].start()
        control = asyncio.create_task(_acknowledge(hosts, subscriptions, changed))
        yield hosts, subscriptions, changed
    finally:
        if control is not None:
            control.cancel()
            await asyncio.gather(control, return_exceptions=True)
        for host in hosts:
            await host.stop()
    for host in hosts:
        assert host.open_connections == 0
        assert all(peer.finished.is_set() for peer in host.peers)


def _wiring(rest: LoopbackRig, hosts: _Hosts) -> BinanceMarketWiring:
    read = production_read_settings().model_copy(
        update={
            "futures_origin": rest.futures.origin,
            "spot_origin": rest.spot.origin,
            "coin_m_origin": rest.coin_m.origin,
        }
    )
    return BinanceMarketWiring(
        production_market_config(),
        read,
        stream_origins={StreamHost.FSTREAM: hosts[0].origin, StreamHost.DSTREAM: hosts[1].origin},
        allow_plaintext_loopback=True,
    )


def _captured_pair(recording: Recording) -> tuple[Frame, Frame]:
    frames = tuple(
        frame
        for frame in recording.frames
        if frame.link == FSTREAM_PUBLIC
        and frame.stream == ALL_BOOK_TICKER
        and frame.symbol == "BTCUSDT"
    )
    first, second = frames[:2]
    assert (first.data["u"], second.data["u"]) == (FIRST_UPDATE, SECOND_UPDATE)
    assert (first.data["E"], second.data["E"]) == (FIRST_EVENT_MS, SECOND_EVENT_MS)
    return first, second


async def _receive(reader: asyncio.StreamReader) -> CoreReply:
    async with asyncio.timeout(NETWORK_BOUND_S):
        header = await reader.readexactly(4)
        return decode_reply(header + await reader.readexactly(frame_length(header)))


async def _close_client(writer: asyncio.StreamWriter) -> None:
    writer.close()
    with suppress(ConnectionResetError):
        async with asyncio.timeout(NETWORK_BOUND_S):
            await writer.wait_closed()


def _assert_captured_top(top: BookTop, *, second: bool) -> None:
    """Literal oracle from existing weekend capture, never computed by the producer."""
    assert top.symbol == "BTCUSDT"
    assert top.source is DataSource.STREAM
    assert type(top.bid) is Decimal
    assert top.bid == Decimal("82784.30")
    assert top.ask == Decimal("82784.40")
    assert top.bid_qty == Decimal("10.880" if second else "10.565")
    assert top.ask_qty == Decimal("3.944" if second else "4.013")
    assert top.update_id == (SECOND_UPDATE if second else FIRST_UPDATE)
    assert top.event_ms == (SECOND_EVENT_MS if second else FIRST_EVENT_MS)
    assert top.tx_ms == (SECOND_EVENT_MS if second else FIRST_EVENT_MS)
    assert top.venue_tag == 1


async def _first_top(hub: PublicMarketHub, peer: ScriptedPeer, first: Frame) -> None:
    events = hub.subscribe_events(
        (MarketEventKind.TOP,), ("BTCUSDT",), 4, FeedPolicy.DROP_OLDEST_COUNTED
    )
    try:
        await peer.send_text(first.text)
        async with asyncio.timeout(NETWORK_BOUND_S):
            while True:
                value = hub.view.symbol("BTCUSDT")
                if (
                    value is not None
                    and value.top is not None
                    and value.top.update_id == FIRST_UPDATE
                ):
                    _assert_captured_top(value.top, second=False)
                    return
                await events.get()
    finally:
        events.close()


async def _stream_top(service: CoreServer, peer: ScriptedPeer, second: Frame) -> None:
    reader, writer = await asyncio.open_unix_connection(service.path)
    try:
        writer.write(
            encode_request(
                SubscribeRequest(
                    v=1, request_id="recorded-stream", verb="market.subscribe", symbols=("BTCUSDT",)
                )
            )
        )
        await writer.drain()
        assert isinstance(await _receive(reader), Subscribed)
        await peer.send_text(second.text)
        last_sequence = 0
        for _ in range(MAX_UPDATES):
            update = await _receive(reader)
            assert isinstance(update, MarketUpdate)
            assert update.sequence > last_sequence
            last_sequence = update.sequence
            if update.kind == "TOP" and update.row is not None:
                current = update.row.snapshot
                if (
                    current is not None
                    and current.top is not None
                    and current.top.update_id == SECOND_UPDATE
                ):
                    _assert_captured_top(current.top, second=True)
                    return
        raise AssertionError("captured TCP update never reached Unix subscriber")
    finally:
        await _close_client(writer)


async def _positive(service: CoreServer, peer: ScriptedPeer, second: Frame) -> None:
    reader, writer = await asyncio.open_unix_connection(service.path)
    try:
        writer.write(
            encode_request(
                SnapshotRequest(
                    v=1,
                    request_id="recorded-snapshot",
                    verb="market.snapshot",
                    symbols=("BTCUSDT",),
                )
            )
        )
        await writer.drain()
        snapshot = await _receive(reader)
        assert isinstance(snapshot, SnapshotReply)
        assert len(snapshot.rows) == 1
        original = snapshot.rows[0].snapshot
        assert original is not None
        assert original.top is not None
        _assert_captured_top(original.top, second=False)
        await _stream_top(service, peer, second)
        # Native publication replaces values: the first reply remains immutable.
        _assert_captured_top(original.top, second=False)
    finally:
        await _close_client(writer)


async def _kernel_branch(service: CoreServer, peer: ScriptedPeer, second: Frame) -> bool:
    uid = os.geteuid()
    if uid in NATIVE_ALLOWED_UIDS:
        await _positive(service, peer, second)
        return True
    reader, writer = await asyncio.open_unix_connection(service.path)
    try:
        # An actual denied UID sends no frame/header/body at all.
        async with asyncio.timeout(NETWORK_BOUND_S):
            with suppress(ConnectionResetError):
                assert await reader.read() == b""
        assert uid not in {0, 1002, 1003}
        if uid == 1000:
            assert uid not in CORE_PEER_UIDS
        return False
    finally:
        await _close_client(writer)


def _public_requests_only(rest: LoopbackRig) -> None:
    requests = [*rest.futures.requests, *rest.coin_m.requests]
    assert requests
    assert {observed.method for observed in requests} == {"GET"}
    assert all(not observed.has_api_key_header for observed in requests)
    assert all(
        not {"signature", "timestamp", "recvWindow"} & set(observed.query) for observed in requests
    )
    assert rest.spot.requests == []


async def _run_recorded_market_loopback(socket_dir: Path) -> None:
    """Actual-UID helper: ordinary1000 refusal; genuine0 positive packet is separate."""
    assert CORE_PEER_UIDS == NATIVE_ALLOWED_UIDS
    recording = load_recording("weekend").restricted(("BTCUSDT",))
    first, second = _captured_pair(recording)
    clock = _RecordedClock((recording.origin_utc_ms + first.t_ms) * NS_PER_MS)
    with loopback_rig() as rest:
        # Default /time replies read each fake's injected Clock at request time.
        rest.clock = clock
        for exchange in (rest.futures, rest.spot, rest.coin_m):
            exchange.clock = clock
        serve_rest(rest)
        # Reuse pre-window REST capture so it cannot supersede the later WS update.
        rest.futures.route(
            "/fapi/v1/ticker/bookTicker",
            fixed(json.dumps(recording.pre_rest[ContractVenue.USD_M]).encode("utf-8")),
        )
        async with _stream_hosts() as (hosts, subscriptions, changed):
            async with _wiring(rest, hosts).runtime(clock) as runtime:
                hub = runtime.hub

                def state() -> CoreHealth:
                    return CoreHealth(
                        ts_utc_ns=clock.now_utc_ns(),
                        ts_mono_ns=clock.monotonic_ns(),
                        service_state="RUNNING",
                        store_state="NOT_OPEN",
                        vault_state="NOT_ASSESSED",
                        preflight_state="NOT_RUN",
                        non_flat=None,
                        last_protect_verified_ns=None,
                    )

                service = CoreServer(
                    hub, state, path=socket_dir / "core.sock", socket_gid=os.getegid()
                )
                await hub.start()
                try:

                    def ready_peers() -> tuple[ScriptedPeer, ...]:
                        return tuple(
                            peer
                            for peer, names in subscriptions.items()
                            if peer in hosts[0].peers
                            and peer.request.path == "/public/stream"
                            and ALL_BOOK_TICKER in names
                        )

                    await _until(lambda: bool(ready_peers()), changed)
                    peer = ready_peers()[0]
                    await _first_top(hub, peer, first)
                    await service.start()
                    positive = await _kernel_branch(service, peer, second)
                finally:
                    await service.close()
            assert hub.live_tasks == 0
            assert service.active_clients == 0
            assert not service.path.exists()
        _public_requests_only(rest)
    assert positive is (os.geteuid() in NATIVE_ALLOWED_UIDS)
    logging.getLogger(__name__).info(
        "CORE-RECORDED-TCP-UNIX %s",
        json.dumps(
            {
                "actual_uid": os.geteuid(),
                "unix_positive_proven": positive,
                "captured_frames_sent_over_tcp": 2 if positive else 1,
                "timestamps_unchanged": [FIRST_EVENT_MS, SECOND_EVENT_MS],
            }
        ),
    )


def test_recorded_loopback_obeys_the_actual_kernel_uid(tmp_path: Path) -> None:
    asyncio.run(_run_recorded_market_loopback(tmp_path))
