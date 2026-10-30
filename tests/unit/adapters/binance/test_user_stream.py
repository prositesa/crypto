"""P5 E9 BinanceUserStream: user-data frames relayed by sbox's stream.attach, decoded into the E1
UserEvent types, with the gap, silence, buffer and dedupe rules of PLAN E9 / L-F / L-G.

Frames come from P5 E6's FakeBinance event log (the same JSON sbox's session relays). The
lifecycle runs on an in-memory frame link; the SI5 loopback tests (Linux, SO_PEERCRED) run the
real relay and the real gate.read verb on a kernel socket pair, with core's clients on the other
end.
"""

import asyncio
import json
import os
import socket
import sys
import threading
from collections import deque
from collections.abc import AsyncIterator, Iterator
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qsl

import pytest

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.fixtures import algo_request, order_request, world
from tests.contract.venue.wire_facts import WireRequest
from trader.adapters.base.sbox_verbs import (
    STREAM_VERB,
    SboxGateReader,
    StreamLink,
    attach_body,
    decode_stream_item,
)
from trader.adapters.binance.recon_reads import BinanceReconReads, ListedInstrument
from trader.adapters.binance.user_stream import (
    DEDUPE_WINDOW,
    Attribution,
    BinanceUserStream,
    DecodedKind,
    decode_user_frame,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import AlgoStatus, MarginType, OrderStatus
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import (
    AccountEvent,
    AlgoEvent,
    ConfigEvent,
    MarginCallEvent,
    OrderEvent,
    StreamState,
    StreamStateCause,
    TradeLiteHint,
    UserEvent,
)
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, VenueId, venue_of
from trader_safebox.gate.server import Delivered, Undelivered
from trader_safebox.venues import CanonicalRequest
from trader_safebox.wire import Venue

UM = ContractVenue.USD_M
CM = ContractVenue.COIN_M
BTC_UM = InstrumentKey(UM, "BTCUSDT")
BTC_CM = InstrumentKey(CM, "BTCUSD_PERP")
ATTRIBUTION = Attribution.from_listing(
    {BTC_UM: "USDT", InstrumentKey(UM, "ETHUSDT"): "USDT", BTC_CM: "BTC"}
)
linux_only = pytest.mark.skipif(sys.platform != "linux", reason="Linux SO_PEERCRED prerequisite")


def scope(segment: ContractVenue) -> VenueScope:
    return VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment)


def decode(text: str, segment: ContractVenue = UM) -> UserEvent | None:
    decoded = decode_user_frame(
        text, scope=scope(segment), attribution=ATTRIBUTION, received_mono_ns=5, received_utc_ns=7
    )
    assert decoded.kind in {DecodedKind.EVENT, DecodedKind.OTHER_SEGMENT}, decoded
    return decoded.event


def fake_events(venue: FakeBinance, segment: str) -> list[str]:
    return [json.dumps(event) for event in venue.events[segment]]


def filled_world() -> FakeBinance:
    venue, _clock = world()
    assert venue.handle(order_request(client_id="fixture-order-one")).status == 200
    order_id = max(venue.orders)
    venue.fill(order_id, "0.004", "60000", commission="0.1", commission_asset="USDT")
    assert venue.handle(algo_request(client_id="fixture-algo-one")).status == 200
    return venue


# --- the decoder ----------------------------------------------------------------------------------


def test_fakebinance_order_algo_and_account_frames_decode_to_e1_events() -> None:
    venue = filled_world()
    venue.seed_position("fapi", "BTCUSDT", "0.004", entry_price="60000")
    venue.set_prices("fapi", "BTCUSDT", mark="60000", contract="60000")
    venue.external_close("fapi", "BTCUSDT", reason="EXTERNAL_CLOSE")
    events = [decode(text) for text in fake_events(venue, "fapi")]
    orders = [event for event in events if isinstance(event, OrderEvent)]
    assert [order.execution_type for order in orders][:2] == ["NEW", "TRADE"]
    trade = orders[1]
    assert trade.key == BTC_UM
    assert trade.client_id == "fixture-order-one"
    assert trade.status is OrderStatus.PARTIALLY_FILLED
    assert trade.last_quantity == Decimal("0.004")
    assert trade.cumulative_quantity == Decimal("0.004")
    assert trade.trade_id is not None
    assert trade.commission == Decimal("0.1")
    assert trade.stamp.received_mono_ns == 5
    assert trade.stamp.event_time_ms is not None
    assert orders[0].trade_id is None  # t 0 on a non-trade update is no trade id
    algos = [event for event in events if isinstance(event, AlgoEvent)]
    assert algos
    assert algos[0].status is AlgoStatus.NEW
    assert algos[0].client_algo_id == "fixture-algo-one"
    assert algos[0].child_order_id is None
    accounts = [event for event in events if isinstance(event, AccountEvent)]
    (account,) = accounts
    assert account.reason_raw == "ORDER"
    assert account.positions is not None
    assert account.positions[0].margin_type is MarginType.ISOLATED
    assert account.positions[0].signed_quantity == Decimal(0)


def test_a_coin_m_frame_belongs_to_the_coin_m_stream_only() -> None:
    venue, _clock = world()
    assert venue.handle(order_request(client_id="cm-one", segment="dapi")).status == 200
    (text,) = fake_events(venue, "dapi")
    event = decode(text, CM)
    assert isinstance(event, OrderEvent)
    assert event.key == BTC_CM
    assert event.stamp.scope.segment is CM
    other = decode_user_frame(
        text, scope=scope(UM), attribution=ATTRIBUTION, received_mono_ns=1, received_utc_ns=1
    )
    assert other.kind is DecodedKind.OTHER_SEGMENT
    assert other.event is None


def test_a_balance_only_update_is_attributed_by_its_asset_or_is_a_gap() -> None:
    usdt = json.dumps(
        {"e": "ACCOUNT_UPDATE", "E": 1, "T": 1,
         "a": {"m": "FUNDING_FEE", "B": [{"a": "USDT", "wb": "10", "cw": "10", "bc": "-0.1"}]}}
    )  # fmt: skip
    event = decode(usdt)
    assert isinstance(event, AccountEvent)
    assert event.balances is not None
    assert event.balances[0].balance_change == Decimal("-0.1")
    assert event.positions is None  # omitted positions are neither empty nor flat
    unknown = usdt.replace('"USDT"', '"BNB"')
    decoded = decode_user_frame(
        unknown, scope=scope(UM), attribution=ATTRIBUTION, received_mono_ns=1, received_utc_ns=1
    )
    assert decoded.kind is DecodedKind.UNATTRIBUTED


def test_config_margin_call_trade_lite_unknown_and_malformed_frames() -> None:
    leverage = json.dumps(
        {"e": "ACCOUNT_CONFIG_UPDATE", "E": 2, "T": 2, "ac": {"s": "BTCUSDT", "l": 7}}
    )
    config = decode(leverage)
    assert isinstance(config, ConfigEvent)
    assert config.symbol_change is not None
    assert config.symbol_change.leverage == 7
    multi = decode(json.dumps({"e": "ACCOUNT_CONFIG_UPDATE", "E": 2, "T": 2, "ai": {"j": True}}))
    assert isinstance(multi, ConfigEvent)
    assert multi.multi_assets_margin is True
    call = decode(json.dumps({"e": "MARGIN_CALL", "E": 3, "cw": "1", "p": []}), CM)
    assert isinstance(call, MarginCallEvent)  # unattributable wake-up: every segment
    lite = decode(
        json.dumps(
            {"e": "TRADE_LITE", "E": 4, "T": 4, "s": "BTCUSDT", "q": "0.1", "p": "0", "m": False,
             "c": "web_x", "S": "BUY", "L": "60000", "l": "0.1", "t": 9, "i": 77}
        )
    )  # fmt: skip
    assert isinstance(lite, TradeLiteHint)
    assert (lite.order_id, lite.trade_id) == ("77", "9")
    ignored = decode_user_frame(
        '{"e":"STRATEGY_UPDATE","E":1}',
        scope=scope(UM), attribution=ATTRIBUTION, received_mono_ns=1, received_utc_ns=1,
    )  # fmt: skip
    assert ignored.kind is DecodedKind.IGNORED
    negative = (
        '{"e":"ORDER_TRADE_UPDATE","E":1,"o":{"s":"BTCUSDT","i":1,"x":"NEW","X":"NEW",'
        '"S":"BUY","o":"LIMIT","ps":"BOTH","q":"-1"}}'
    )
    for bad in ("not json", '{"E":1}', '{"e":"ORDER_TRADE_UPDATE","E":1}', "[]", negative):
        decoded = decode_user_frame(
            bad, scope=scope(UM), attribution=ATTRIBUTION, received_mono_ns=1, received_utc_ns=1
        )
        assert decoded.kind is DecodedKind.MALFORMED, bad


def test_attribution_refuses_assets_listed_on_both_segments() -> None:
    both = Attribution.from_listing({BTC_UM: "BTC", BTC_CM: "BTC"})
    assert "BTC" not in both.assets
    assert both.symbols == {"BTCUSDT": UM, "BTCUSD_PERP": CM}


# --- the stream lifecycle on an in-memory link -----------------------------------------


def item(payload: dict[str, object]) -> bytes:
    return canonical_bytes({"payload": payload, "v": 1, "verb": STREAM_VERB})


class MemoryLink:
    def __init__(self) -> None:
        self.sent: list[bytes] = []
        self.inbox: asyncio.Queue[bytes | BaseException] = asyncio.Queue()
        self.closed = False
        self.seq = 0
        self.push({"attached": "BINANCE"})

    def push(self, payload: dict[str, object]) -> None:
        self.inbox.put_nowait(item(payload))

    def frame(self, text: str) -> None:
        self.seq += 1
        self.push({"frame": text, "seq": self.seq, "venue": "BINANCE"})

    def gap(self) -> None:
        self.seq += 1
        self.push({"gap": "BINANCE", "seq": self.seq})

    def drop(self) -> None:
        self.inbox.put_nowait(ConnectionResetError())

    async def send(self, body: bytes) -> None:
        if self.closed:
            raise OSError("closed")
        self.sent.append(body)

    async def receive(self) -> bytes:
        got = await self.inbox.get()
        if isinstance(got, BaseException):
            raise got
        return got

    async def close(self) -> None:
        self.closed = True


class MemoryOpener:
    def __init__(self, *links: MemoryLink) -> None:
        self.links = deque(links)
        self.opened: list[MemoryLink] = []

    async def open(self, *, deadline_ns: int) -> MemoryLink:
        del deadline_ns
        link = self.links.popleft()
        self.opened.append(link)
        return link


async def no_sleep(_: float) -> None:
    await asyncio.sleep(0)


def stream(
    opener: MemoryOpener, *, silence_s: float = 5.0, ping_s: float = 1.0
) -> BinanceUserStream:
    return BinanceUserStream(
        scope(UM),
        opener=opener,
        clock=ManualClock(1_790_000_000_000_000_000),
        attribution=ATTRIBUTION,
        silence_s=silence_s,
        ping_s=ping_s,
        sleep=no_sleep,
    )


async def next_event(events: AsyncIterator[UserEvent], wait_s: float = 2.0) -> UserEvent:
    async with asyncio.timeout(wait_s):
        return await anext(events)


def order_frame(n: int, client: str = "fixture-order-one") -> str:
    return json.dumps(
        {"e": "ORDER_TRADE_UPDATE", "E": n, "T": n,
         "o": {"s": "BTCUSDT", "c": client, "S": "BUY", "o": "LIMIT", "f": "GTC", "q": "1",
               "p": "1", "ap": "0", "x": "NEW", "X": "NEW", "i": n, "l": "0", "z": "0", "L": "0",
               "T": n, "t": 0, "R": False, "ps": "BOTH"}}
    )  # fmt: skip


def order_ids(events: list[UserEvent]) -> list[str]:
    return [event.order_id for event in events if isinstance(event, OrderEvent)]


def test_events_are_buffered_until_the_full_run_releases_their_epoch_in_order() -> None:
    async def scenario() -> None:
        link = MemoryLink()
        user = stream(MemoryOpener(link))
        events = user.events()
        opened = await next_event(events)
        assert isinstance(opened, StreamState)
        assert (opened.connected, opened.cause) == (True, StreamStateCause.OPENED)
        epoch = user.epoch
        for n in (1, 2, 3):
            link.frame(order_frame(n))
        pending = asyncio.ensure_future(next_event(events))
        await asyncio.sleep(0.3)
        assert not pending.done()  # held: the FULL run has not completed
        assert not user.release(epoch - 1)  # an older epoch releases nothing
        assert user.release(epoch)
        got = [await pending] + [await next_event(events) for _ in range(2)]
        assert order_ids(got) == ["1", "2", "3"]
        link.frame(order_frame(4))  # live after the release
        assert order_ids([await next_event(events)]) == ["4"]
        user.close()

    asyncio.run(scenario())


def test_a_relay_gap_makes_the_venue_stale_and_starts_a_new_buffered_epoch() -> None:
    async def scenario() -> None:
        link = MemoryLink()
        opener = MemoryOpener(link)
        user = stream(opener)
        events = user.events()
        await next_event(events)
        first = user.epoch
        assert user.release(first)
        link.frame(order_frame(1))
        assert order_ids([await next_event(events)]) == ["1"]
        link.gap()  # sbox's session ended (expired key, 24 h cut, rotation)
        lost = await next_event(events)
        reopened = await next_event(events)
        assert isinstance(lost, StreamState)
        assert (lost.connected, lost.cause) == (False, StreamStateCause.DISCONNECTED)
        assert isinstance(reopened, StreamState)
        assert reopened.connected is True
        assert user.epoch == first + 1
        link.frame(order_frame(2))
        pending = asyncio.ensure_future(next_event(events))
        await asyncio.sleep(0.3)
        assert not pending.done()  # M5-54: no event flows before the resync
        assert not user.release(first)
        assert user.release(first + 1)
        assert order_ids([await pending]) == ["2"]
        assert user.counters.gaps == 1
        assert opener.opened == [link]  # same subscription: no reconnect needed
        user.close()

    asyncio.run(scenario())


def test_duplicates_of_a_session_overlap_are_dropped_and_order_is_kept() -> None:
    async def scenario() -> None:
        link = MemoryLink()
        user = stream(MemoryOpener(link))
        events = user.events()
        await next_event(events)
        user.release(user.epoch)
        for n in (1, 2, 1, 3, 2, 5, 4):  # STREAM_DUP and STREAM_REORDER
            link.frame(order_frame(n))
        got = [await next_event(events) for _ in range(5)]
        assert order_ids(got) == ["1", "2", "3", "5", "4"]  # arrival order, never sorted
        assert user.counters.duplicates == 2
        user.close()

    asyncio.run(scenario())
    assert DEDUPE_WINDOW >= 1024


def test_silence_is_judged_on_every_message_and_ends_the_connection() -> None:
    async def scenario() -> None:
        quiet, chatty, spare = MemoryLink(), MemoryLink(), MemoryLink()
        user = stream(MemoryOpener(chatty, quiet, spare), silence_s=0.4, ping_s=0.1)
        events = user.events()
        await next_event(events)
        user.release(user.epoch)

        async def pings() -> None:
            for n in range(1, 9):
                chatty.push({"ping": n})
                await asyncio.sleep(0.1)
            chatty.drop()

        pinger = asyncio.ensure_future(pings())
        # Only sbox pings for 0.8 s (twice silence_s), no data frame: still alive.
        lost = await next_event(events, 3.0)
        await pinger
        assert isinstance(lost, StreamState)
        assert lost.cause is StreamStateCause.DISCONNECTED  # ended by the drop, not silence
        reopened = await next_event(events)
        assert isinstance(reopened, StreamState)
        assert reopened.connected is True
        silent = await next_event(events, 3.0)  # quiet link: nothing at all
        assert isinstance(silent, StreamState)
        assert (silent.connected, silent.cause) == (False, StreamStateCause.SILENCE)
        assert quiet.closed
        user.close()

    asyncio.run(scenario())


def test_core_sends_only_stream_attach_for_binance_and_pings_its_subscription() -> None:
    async def scenario() -> MemoryLink:
        link = MemoryLink()
        user = stream(MemoryOpener(link), silence_s=5.0, ping_s=0.1)
        events = user.events()
        await next_event(events)
        user.release(user.epoch)
        link.push({"pong": "BINANCE"})
        await asyncio.sleep(0.35)
        link.frame(order_frame(1))
        await next_event(events)
        user.close()
        return link

    link = asyncio.run(scenario())
    assert len(link.sent) >= 3  # the attach and at least two pings
    assert set(link.sent) == {attach_body(VenueId.BINANCE)}
    for frame in link.sent:
        assert loads_strict(frame) == {"payload": {"venue": "BINANCE"}, "v": 1, "verb": STREAM_VERB}
        lowered = frame.lower()
        assert b"delete" not in lowered
        assert b"listen" not in lowered
        assert b"key" not in lowered


def test_an_unusable_frame_is_a_gap_and_a_lost_connection_reconnects() -> None:
    async def scenario() -> None:
        first, second = MemoryLink(), MemoryLink()
        opener = MemoryOpener(first, second)
        user = stream(opener)
        events = user.events()
        await next_event(events)
        user.release(user.epoch)
        first.frame("not json")
        lost = await next_event(events)
        assert isinstance(lost, StreamState)
        assert lost.connected is False
        await next_event(events)  # OPENED on the same subscription
        first.drop()
        dropped = await next_event(events)
        assert isinstance(dropped, StreamState)
        assert dropped.connected is False
        reopened = await next_event(events)
        assert isinstance(reopened, StreamState)
        assert reopened.connected is True
        assert opener.opened == [first, second]
        assert first.closed
        assert user.counters.refused == 1
        user.close()

    asyncio.run(scenario())


def test_construction_refuses_unsafe_timing() -> None:
    with pytest.raises(ValueError, match="silence_s"):
        stream(MemoryOpener(), silence_s=0, ping_s=0.1)
    with pytest.raises(ValueError, match="silence_s"):
        stream(MemoryOpener(), silence_s=1, ping_s=1)
    with pytest.raises(ValueError, match="silence_s"):
        stream(MemoryOpener(), silence_s=3600, ping_s=60)


def test_stream_items_outside_the_relay_grammar_are_refused() -> None:
    from trader.adapters.base.sbox_verbs import StreamItemKind, VerbRefusedError  # noqa: PLC0415

    assert decode_stream_item(item({"ping": 3}), VenueId.BINANCE).kind is StreamItemKind.PING
    payloads: tuple[dict[str, object], ...] = (
        {"attached": "BYBIT"},
        {"frame": "x", "seq": 0, "venue": "BINANCE"},
        {"frame": 1, "seq": 1, "venue": "BINANCE"},
        {"gap": "BINANCE"},
        {"frame": "x", "seq": 1, "venue": "BINANCE", "extra": 1},
    )
    for payload in payloads:
        with pytest.raises(VerbRefusedError):
            decode_stream_item(item(payload), VenueId.BINANCE)


# --- the SI5 loopback: the real relay and gate.read on a kernel socket pair -------------


def _lease(sbox_end: socket.socket) -> object:
    from trader_safebox.gate.admission import Admission  # noqa: PLC0415

    admission = Admission("sbox.sock", peer_auth="uid")
    policy = next(peer for peer in admission.policy.peers.values() if peer.role == "core")
    return admission._reserve(sbox_end, policy, os.getpid())


class PairOpener:
    """Hands core's end of one socketpair whose other end sbox serves (one connection)."""

    def __init__(self, core_end: socket.socket) -> None:
        self.core_end = core_end
        self.used = False

    async def open(self, *, deadline_ns: int) -> StreamLink:
        del deadline_ns
        assert not self.used
        self.used = True
        reader, writer = await asyncio.open_unix_connection(sock=self.core_end)
        return StreamLink(reader, writer)


@pytest.fixture
def served_relay(tmp_path: Path) -> Iterator[tuple[object, PairOpener]]:
    from tests.safebox.gate.fakes import FakeClock, ReducingGuard, make_gate  # noqa: PLC0415
    from trader_safebox.gate.relay import Relay, serve_sbox  # noqa: PLC0415

    relay = Relay()
    gate = make_gate(tmp_path / "journal", clock=FakeClock(), guard=ReducingGuard())
    sbox_end, core_end = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    handler = serve_sbox(gate.pipeline, relay, FakeClock())
    thread = threading.Thread(target=handler, args=(_lease(sbox_end),), daemon=True)
    thread.start()
    yield relay, PairOpener(core_end)
    core_end.close()
    thread.join(5)


@linux_only
def test_si5_relay_loopback_delivers_fakebinance_frames_and_gaps(
    served_relay: tuple[object, PairOpener],
) -> None:
    relay, opener = served_relay
    venue = filled_world()
    frames = fake_events(venue, "fapi")

    async def scenario() -> list[UserEvent]:
        user = stream(opener)  # type: ignore[arg-type]
        events = user.events()
        opened = await next_event(events, 5.0)
        assert isinstance(opened, StreamState)
        user.release(user.epoch)
        for text in frames:
            relay.publish(Venue.BINANCE, text)  # type: ignore[attr-defined]
        got = [await next_event(events, 5.0) for _ in frames]
        relay.gap(Venue.BINANCE)  # type: ignore[attr-defined]
        got.append(await next_event(events, 5.0))
        got.append(await next_event(events, 5.0))
        user.close()
        return got

    got = asyncio.run(scenario())
    kinds = [type(event).__name__ for event in got]
    assert kinds[: len(frames)].count("OrderEvent") >= 2
    assert "AlgoEvent" in kinds
    lost, reopened = got[-2:]
    assert isinstance(lost, StreamState)
    assert lost.connected is False
    assert isinstance(reopened, StreamState)
    assert reopened.connected is True


class FakeBinanceReader:
    """sbox's read pool answered by FakeBinance (no TLS, no key; the real sender is SI5's)."""

    def __init__(self, venue: FakeBinance) -> None:
        self.venue = venue
        self.paths: list[str] = []

    def ready(self, venue: Venue) -> bool:
        del venue
        return True

    def read(
        self, venue: Venue, request: CanonicalRequest, *, sign_basis_ms: int
    ) -> Delivered | Undelivered:
        del venue, sign_basis_ms
        assert request.method == "GET"
        self.paths.append(request.path)
        reply = self.venue.handle(WireRequest("GET", request.path, tuple(parse_qsl(request.query))))
        return Delivered(reply.status, {}, reply.body)


@linux_only
def test_si5_gate_read_loopback_serves_recon_reads_from_fakebinance(tmp_path: Path) -> None:
    from tests.safebox.gate.fakes import FakeClock, make_gate  # noqa: PLC0415
    from tests.safebox.gate.test_verbs import Increasing  # noqa: PLC0415
    from trader_safebox.gate.relay import Relay, serve_sbox  # noqa: PLC0415
    from trader_safebox.gate.verbs import GateRead  # noqa: PLC0415
    from trader_safebox.ledger import Ledger  # noqa: PLC0415

    venue, clock = world()
    assert venue.handle(order_request(client_id="fixture-order-one")).status == 200
    sbox_clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=sbox_clock)
    gate = make_gate(tmp_path / "j", clock=sbox_clock, guard=Increasing())
    fake_reader = FakeBinanceReader(venue)
    reads_verb = GateRead(
        clocks=gate.clocks, weights=gate.weights, reader=fake_reader, events=ledger,
        clock=sbox_clock,
    )  # fmt: skip
    handler = serve_sbox(gate.pipeline, Relay(), sbox_clock, {"gate.read": reads_verb})
    sbox_end, core_end = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    thread = threading.Thread(target=handler, args=(_lease(sbox_end),), daemon=True)
    thread.start()
    try:
        recon = BinanceReconReads(
            scope(UM),
            reader=SboxGateReader(PairOpener(core_end), clock),
            clock=clock,
            listing={BTC_UM: ListedInstrument(ContractFamily.CRYPTO_PERPETUAL, "USDT")},
        )
        result = asyncio.run(
            recon.working_orders(BTC_UM, deadline_ns=clock.monotonic_ns() + 10**10)
        )
    finally:
        core_end.close()
        thread.join(5)
        ledger.close()
    assert result.snapshot is not None, result.outcome
    assert [order.client_id for order in result.snapshot] == ["fixture-order-one"]
    assert fake_reader.paths == ["/fapi/v1/openOrders"]
