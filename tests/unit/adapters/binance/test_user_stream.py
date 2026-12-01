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
import tomllib
from collections import deque
from collections.abc import AsyncIterator, Iterator
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qsl

import pytest

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.fixtures import algo_request, order_request, world
from tests.contract.venue.wire_facts import WireRequest
from trader.adapters.base.sbox_verbs import (
    CORE_SBOX_CONNECTIONS,
    READ_CONNECTIONS_MAX,
    STREAM_VERB,
    WRITE_CONNECTIONS_RESERVED,
    GateReadRequest,
    LinkFailureError,
    LinkPhase,
    SboxGateReader,
    StreamHub,
    StreamLink,
    attach_body,
    decode_relay_item,
    decode_stream_item,
)
from trader.adapters.binance.recon_reads import (
    ORDER_PAGE,
    BinanceReconReads,
    ListedInstrument,
)
from trader.adapters.binance.user_stream import (
    BALANCE_ONLY,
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
ATTRIBUTION = Attribution.from_listing((BTC_UM, InstrumentKey(UM, "ETHUSDT"), BTC_CM))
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


def balance_only(asset: str, reason: str = "DEPOSIT") -> str:
    return json.dumps(
        {"e": "ACCOUNT_UPDATE", "E": 1, "T": 1,
         "a": {"m": reason, "B": [{"a": asset, "wb": "10", "cw": "10", "bc": "-0.1"}], "P": []}}
    )  # fmt: skip


@pytest.mark.parametrize("asset", ["USDT", "BNB", "BTC", "USDC"])
@pytest.mark.parametrize("segment", [UM, CM])
def test_a_balance_only_update_is_a_gap_on_both_segments_never_a_guess(
    asset: str, segment: ContractVenue
) -> None:
    """sbox relays both sessions on one subscription and names neither: a USD-M BNB or BTC
    wallet movement must not become a COIN-M balance (nor a USDT one a USD-M balance)."""
    decoded = decode_user_frame(
        balance_only(asset), scope=scope(segment), attribution=ATTRIBUTION,
        received_mono_ns=1, received_utc_ns=1,
    )  # fmt: skip
    assert decoded.kind is DecodedKind.UNATTRIBUTED
    assert decoded.reason == BALANCE_ONLY
    assert decoded.event is None


def test_an_account_update_with_positions_carries_its_balances_on_that_segment() -> None:
    frame = json.dumps(
        {"e": "ACCOUNT_UPDATE", "E": 1, "T": 1,
         "a": {"m": "ORDER", "B": [{"a": "USDT", "wb": "10", "cw": "10", "bc": "-0.1"}],
               "P": [{"s": "BTCUSDT", "pa": "0.1", "ep": "60000", "cr": "0", "up": "0",
                      "mt": "isolated", "iw": "5", "ps": "BOTH"}]}}
    )  # fmt: skip
    event = decode(frame)
    assert isinstance(event, AccountEvent)
    assert event.balances is not None
    assert event.balances[0].balance_change == Decimal("-0.1")
    other = decode_user_frame(
        frame, scope=scope(CM), attribution=ATTRIBUTION, received_mono_ns=1, received_utc_ns=1
    )
    assert other.kind is DecodedKind.OTHER_SEGMENT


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


def test_attribution_is_by_symbol_only_and_refuses_a_symbol_on_both_segments() -> None:
    both = Attribution.from_listing((BTC_UM, BTC_CM, InstrumentKey(CM, "BTCUSDT")))
    assert both.symbols == {"BTCUSD_PERP": CM}  # BTCUSDT is listed twice: neither
    assert not hasattr(both, "assets")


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


CLOCK = ManualClock(1_790_000_000_000_000_000)


def hub_of(opener: object, *, silence_s: float = 5.0, ping_s: float = 1.0) -> StreamHub:
    return StreamHub(
        opener,  # type: ignore[arg-type]
        CLOCK,
        silence_s=silence_s,
        ping_s=ping_s,
        sleep=no_sleep,
    )


def consumer(hub: StreamHub, segment: ContractVenue = UM) -> BinanceUserStream:
    return BinanceUserStream(scope(segment), hub=hub, clock=CLOCK, attribution=ATTRIBUTION)


def stream(opener: object, *, silence_s: float = 5.0, ping_s: float = 1.0) -> BinanceUserStream:
    return consumer(hub_of(opener, silence_s=silence_s, ping_s=ping_s))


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


def test_a_frame_queued_while_release_runs_never_overtakes_the_buffer() -> None:
    """Review repro (r6 e9-e8-review test_order_race.py): 1 and 2 are buffered, 3 arrives and is
    queued in the same tick as release(); the wake comes behind 3, yet 1 and 2 go first."""

    async def scenario() -> list[str]:
        link = MemoryLink()
        user = stream(MemoryOpener(link))
        events = user.events()
        await next_event(events)  # OPENED: buffering starts, the consumer keeps iterating
        epoch = user.epoch
        link.frame(order_frame(1))
        link.frame(order_frame(2))
        pending = asyncio.ensure_future(next_event(events))
        await asyncio.sleep(0.2)
        assert not pending.done()  # 1 and 2 are held in the buffer
        link.frame(order_frame(3))  # arrives while the FULL run finishes
        await asyncio.sleep(0)  # the hub queues it; the waiting consumer is woken
        assert user.release(epoch)  # the FULL run completes in the same tick
        got = [await pending] + [await next_event(events) for _ in range(2)]
        user.close()
        return order_ids(got)

    assert asyncio.run(scenario()) == ["1", "2", "3"]


def test_events_released_before_a_gap_are_delivered_before_it() -> None:
    async def scenario() -> list[str]:
        link = MemoryLink()
        user = stream(MemoryOpener(link))
        events = user.events()
        await next_event(events)
        epoch = user.epoch
        link.frame(order_frame(1))
        pending = asyncio.ensure_future(next_event(events))
        await asyncio.sleep(0.2)
        link.gap()
        await asyncio.sleep(0)
        assert user.release(epoch)
        got = [await pending] + [await next_event(events) for _ in range(2)]
        user.close()
        labels = []
        for event in got:
            if isinstance(event, OrderEvent):
                labels.append(event.order_id)
            else:
                assert isinstance(event, StreamState)
                labels.append(str(event.connected))
        return labels

    assert asyncio.run(scenario()) == ["1", "False", "True"]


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
        hub_of(MemoryOpener(), silence_s=0, ping_s=0.1)
    with pytest.raises(ValueError, match="silence_s"):
        hub_of(MemoryOpener(), silence_s=1, ping_s=1)
    with pytest.raises(ValueError, match="silence_s"):
        hub_of(MemoryOpener(), silence_s=3600, ping_s=60)
    with pytest.raises(TypeError, match="StreamHub"):
        BinanceUserStream(scope(UM), hub=object(), clock=CLOCK, attribution=ATTRIBUTION)  # type: ignore[arg-type]


# --- PC2-21: one stream connection, a bounded gate.read pool -------------------------------


def test_both_segments_share_one_stream_connection_and_their_frames() -> None:
    async def scenario() -> tuple[list[UserEvent], list[UserEvent], MemoryOpener, StreamHub]:
        link = MemoryLink()
        opener = MemoryOpener(link)
        hub = hub_of(opener)
        usd, coin = consumer(hub, UM), consumer(hub, CM)
        usd_events, coin_events = usd.events(), coin.events()
        assert isinstance(await next_event(usd_events), StreamState)
        assert isinstance(await next_event(coin_events), StreamState)  # joined: OPENED at once
        usd.release(usd.epoch)
        coin.release(coin.epoch)
        venue, _clock = world()
        assert venue.handle(order_request(client_id="cm-one", segment="dapi")).status == 200
        (coin_text,) = fake_events(venue, "dapi")
        link.frame(order_frame(1))  # BTCUSDT: USD-M
        link.frame(coin_text)  # BTCUSD_PERP: COIN-M
        link.frame(balance_only("BNB"))  # no symbol: a gap on both
        got_usd = [await next_event(usd_events) for _ in range(3)]
        got_coin = [await next_event(coin_events) for _ in range(3)]
        usd.close()
        coin.close()
        hub.close()
        return got_usd, got_coin, opener, hub

    got_usd, got_coin, opener, hub = asyncio.run(scenario())
    assert len(opener.opened) == 1  # one sbox.sock connection for both segments
    assert hub.connections_opened == 1
    sent = opener.opened[0].sent
    assert sent[0] == attach_body(VenueId.BINANCE)  # one subscription for the venue
    assert order_ids(got_usd) == ["1"]
    assert [type(event).__name__ for event in got_coin] == [
        "OrderEvent", "StreamState", "StreamState",
    ]  # fmt: skip
    for got in (got_usd, got_coin):
        lost, reopened = got[-2:]
        assert isinstance(lost, StreamState)
        assert lost.connected is False  # the balance-only frame: STALE, then FULL
        assert isinstance(reopened, StreamState)
        assert reopened.connected is True


def test_one_hub_attaches_each_venue_once_on_its_single_connection() -> None:
    async def scenario() -> MemoryLink:
        link = MemoryLink()
        hub = hub_of(MemoryOpener(link))
        binance = hub.subscribe(VenueId.BINANCE)
        hub.start()
        signal = await asyncio.wait_for(binance.get(), 2)
        assert signal is not None
        bybit = hub.subscribe(VenueId.BYBIT)  # a later venue: attached on the same connection
        await asyncio.sleep(0.05)
        link.push({"attached": "BYBIT"})
        assert await asyncio.wait_for(bybit.get(), 2) is not None
        link.seq += 1
        link.push({"frame": "{}", "seq": link.seq, "venue": "BYBIT"})
        got = await asyncio.wait_for(bybit.get(), 2)
        assert getattr(got, "text", None) == "{}"
        assert binance._queue.empty()
        hub.close()
        return link

    link = asyncio.run(scenario())
    venues_attached = [loads_strict(frame) for frame in link.sent[:2]]
    assert venues_attached == [
        {"payload": {"venue": "BINANCE"}, "v": 1, "verb": STREAM_VERB},
        {"payload": {"venue": "BYBIT"}, "v": 1, "verb": STREAM_VERB},
    ]
    assert decode_relay_item(item({"ping": 1}))[0] is None


class GatedLink:
    """A gate.read link whose answer waits until the test lets it go."""

    def __init__(self, owner: "GatedOpener") -> None:
        self.owner = owner
        self.request_id = ""

    async def send(self, body: bytes) -> None:
        outer = loads_strict(body)
        assert isinstance(outer, dict)
        payload = outer["payload"]
        assert isinstance(payload, dict)
        self.request_id = str(payload["request_id"])

    async def receive(self) -> bytes:
        await self.owner.go.wait()
        plain = {
            "fault_phase": None, "not_ready": None, "outcome": "SENT", "refusal": None,
            "request_id": self.request_id,
            "sent": {"body": "[]", "rate_headers": {}, "sign_ts": 1, "status": 200},
        }  # fmt: skip
        return canonical_bytes({"payload": plain, "v": 1, "verb": "gate.read"})

    async def close(self) -> None:
        self.owner.live -= 1


class GatedOpener:
    def __init__(self) -> None:
        self.go = asyncio.Event()
        self.live = 0
        self.peak = 0

    async def open(self, *, deadline_ns: int) -> GatedLink:
        del deadline_ns
        self.live += 1
        self.peak = max(self.peak, self.live)
        return GatedLink(self)


def test_reads_never_hold_more_than_three_connections_so_writes_keep_room() -> None:
    peers = Path(__file__).parents[4] / "src/trader_safebox/data/peers.toml"
    core = tomllib.loads(peers.read_text(encoding="utf-8"))["sockets"]["sbox.sock"]["peers"]["core"]
    assert core["max_connections"] == CORE_SBOX_CONNECTIONS
    assert (READ_CONNECTIONS_MAX, WRITE_CONNECTIONS_RESERVED) == (3, 2)

    async def scenario() -> tuple[int, int, int]:
        opener = GatedOpener()
        reader = SboxGateReader(opener, CLOCK)
        deadline = CLOCK.monotonic_ns() + 10**12

        def request(n: int) -> GateReadRequest:
            return GateReadRequest(f"r.{n}", VenueId.BINANCE, "USD_M", "BN-UM-R-OPEN-ORDERS", {})

        reads = [
            asyncio.ensure_future(reader.read(request(n), deadline_ns=deadline)) for n in range(7)
        ]
        await asyncio.sleep(0.05)
        held = reader.connections
        opener.go.set()
        done = await asyncio.gather(*reads)
        assert all(outcome.sent is not None for outcome in done)
        return opener.peak, held, reader.connections

    peak, held, after = asyncio.run(scenario())
    assert peak == held == READ_CONNECTIONS_MAX
    assert after == 0
    with pytest.raises(ValueError, match="connections"):
        SboxGateReader(GatedOpener(), CLOCK, max_connections=4)


@pytest.mark.parametrize("status", [False, True])
def test_a_read_that_waits_for_a_slot_past_its_deadline_sends_nothing(*, status: bool) -> None:
    async def scenario() -> LinkFailureError:
        opener = GatedOpener()
        reader = SboxGateReader(opener, CLOCK, max_connections=1, status_opener=opener)
        first = asyncio.ensure_future(
            reader.read(
                GateReadRequest("r.1", VenueId.BINANCE, "USD_M", "BN-UM-R-OPEN-ORDERS", {}),
                deadline_ns=CLOCK.monotonic_ns() + 10**12,
            )
        )
        await asyncio.sleep(0.01)
        try:
            async with asyncio.timeout(0.2):
                deadline = CLOCK.monotonic_ns() + 50_000_000
                if status:
                    await reader.write_status(
                        "entL01" + "0" * 26,
                        "11111111-2222-4333-8444-555555555555",
                        deadline_ns=deadline,
                    )
                else:
                    await reader.read(
                        GateReadRequest("r.2", VenueId.BINANCE, "USD_M", "BN-UM-R-OPEN-ORDERS", {}),
                        deadline_ns=deadline,
                    )
        except LinkFailureError as error:
            opener.go.set()
            await first
            return error
        raise AssertionError("the second read must not get a connection")

    error = asyncio.run(scenario())
    assert (error.phase, error.reason) == (LinkPhase.CONNECT, "DEADLINE")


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
    relay, opener = served_relay  # PairOpener: a second connection would fail the test
    venue = filled_world()
    assert venue.handle(order_request(client_id="cm-one", segment="dapi")).status == 200
    frames = fake_events(venue, "fapi")
    (coin_frame,) = fake_events(venue, "dapi")

    async def scenario() -> tuple[list[UserEvent], list[UserEvent]]:
        hub = hub_of(opener)
        usd, coin = consumer(hub, UM), consumer(hub, CM)
        usd_events, coin_events = usd.events(), coin.events()
        assert isinstance(await next_event(usd_events, 5.0), StreamState)
        assert isinstance(await next_event(coin_events, 5.0), StreamState)
        assert relay.subscribers(Venue.BINANCE) == 1  # type: ignore[attr-defined]
        usd.release(usd.epoch)
        coin.release(coin.epoch)
        for text in (*frames, coin_frame):
            relay.publish(Venue.BINANCE, text)  # type: ignore[attr-defined]
        got_usd = [await next_event(usd_events, 5.0) for _ in frames]
        got_coin = [await next_event(coin_events, 5.0)]
        relay.gap(Venue.BINANCE)  # type: ignore[attr-defined]
        for events, got in ((usd_events, got_usd), (coin_events, got_coin)):
            got.append(await next_event(events, 5.0))
            got.append(await next_event(events, 5.0))
        usd.close()
        coin.close()
        hub.close()
        return got_usd, got_coin

    got_usd, got_coin = asyncio.run(scenario())
    kinds = [type(event).__name__ for event in got_usd]
    assert kinds[: len(frames)].count("OrderEvent") >= 2
    assert "AlgoEvent" in kinds
    coin_order = got_coin[0]
    assert isinstance(coin_order, OrderEvent)
    assert coin_order.key == BTC_CM
    for got in (got_usd, got_coin):
        lost, reopened = got[-2:]
        assert isinstance(lost, StreamState)
        assert lost.connected is False
        assert isinstance(reopened, StreamState)
        assert reopened.connected is True


@linux_only
@pytest.mark.parametrize(
    ("known", "same_boot", "expected"),
    [(True, False, "SENT"), (False, False, "UNKNOWN"), (False, True, "NEVER_SENT")],
)
def test_core_status_reads_original_placement_from_reopened_sbox_journal(
    tmp_path: Path, expected: str, *, known: bool, same_boot: bool
) -> None:
    from tests.safebox.gate.fakes import BOOT_A, BOOT_B, FakeClock, make_gate, own_id  # noqa: PLC0415
    from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState  # noqa: PLC0415
    from trader_safebox.gate.relay import Relay, serve_sbox  # noqa: PLC0415
    from trader_safebox.gate.verbs import WriteStatus  # noqa: PLC0415

    clock = FakeClock()
    directory = tmp_path / "journal"
    gate = make_gate(directory, clock=clock)
    original = own_id("ent")
    raw = '{"orderId":77, "clientOrderId":"' + original + '"}'
    key = WriteKey("BINANCE", "USD_M", "BTCUSDT", original)
    try:
        gate.journal.record(key, "place", WriteState.INTENT, action=WriteAction.PLACE)
        gate.journal.record(
            key, "place", WriteState.SENT, action=WriteAction.PLACE, status=200, body=raw
        )
        gate.journal.record(key, "cancel", WriteState.INTENT, action=WriteAction.CANCEL)
        gate.journal.record(
            key, "cancel", WriteState.SENT, action=WriteAction.CANCEL, status=400, body="{}"
        )
    finally:
        gate.journal.close()
    cid = original if known else own_id("ent", 2)
    with closing(Journal(directory, boot_id=BOOT_B, clock=clock)) as restored:
        handler = serve_sbox(gate.pipeline, Relay(), clock, {"write.status": WriteStatus(restored)})
        sbox_end, core_end = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        with sbox_end, core_end:
            thread = threading.Thread(target=handler, args=(_lease(sbox_end),), daemon=True)
            thread.start()
            try:
                read_opener = GatedOpener()
                reader = SboxGateReader(read_opener, CLOCK, status_opener=PairOpener(core_end))
                receipt = asyncio.run(
                    reader.write_status(
                        cid,
                        BOOT_B if same_boot else BOOT_A,
                        deadline_ns=CLOCK.monotonic_ns() + 10**10,
                    )
                )
                assert receipt.client_id == cid
                assert receipt.kind.value == expected
                assert (receipt.status, receipt.body) == ((200, raw) if known else (None, None))
                assert reader.connections == read_opener.peak == 0
            finally:
                core_end.close()
                thread.join(5)
        assert not thread.is_alive()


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


class BodyReader:
    """sbox's read pool answering one fixed venue body (200)."""

    def __init__(self, body: bytes) -> None:
        self.body = body

    def ready(self, venue: Venue) -> bool:
        del venue
        return True

    def read(
        self, venue: Venue, request: CanonicalRequest, *, sign_basis_ms: int
    ) -> Delivered | Undelivered:
        del venue, request, sign_basis_ms
        return Delivered(200, {}, self.body)


def _served_orders_since(tmp_path: Path, body: bytes) -> object:
    """orders_since through the REAL SI5 GateRead (its body cap) on a kernel socket pair."""
    from tests.safebox.gate.fakes import FakeClock, make_gate  # noqa: PLC0415
    from tests.safebox.gate.test_verbs import Increasing  # noqa: PLC0415
    from trader_safebox.gate.relay import Relay, serve_sbox  # noqa: PLC0415
    from trader_safebox.gate.verbs import GateRead  # noqa: PLC0415
    from trader_safebox.ledger import Ledger  # noqa: PLC0415

    _venue, clock = world()
    sbox_clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=sbox_clock)
    gate = make_gate(tmp_path / "j", clock=sbox_clock, guard=Increasing())
    reads_verb = GateRead(
        clocks=gate.clocks, weights=gate.weights, reader=BodyReader(body), events=ledger,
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
        return asyncio.run(
            recon.orders_since(
                BTC_UM,
                1_790_000_000_000,
                until_ms=1_790_000_060_000,
                deadline_ns=clock.monotonic_ns() + 10**10,
            )
        )
    finally:
        core_end.close()
        thread.join(5)
        ledger.close()


@linux_only
@pytest.mark.parametrize("over_cap", [False, True])
def test_si5_gate_read_loopback_a_full_page_splits_and_an_over_cap_body_fails_closed(
    tmp_path: Path, over_cap: bool
) -> None:
    """Review finding: a full page must arrive under sbox's gate.read body cap, so the
    partial-page split really fires; a body over the cap is a read fault (UNKNOWN), never data."""
    from tests.unit.adapters.binance.test_recon_reads import (  # noqa: PLC0415
        compact,
        max_order_row,
    )
    from trader_safebox.gate.server import RESPONSE_BODY_CAP_BYTES  # noqa: PLC0415

    page = compact([max_order_row(n) for n in range(1, ORDER_PAGE + 1)]).encode("ascii")
    assert len(page) <= RESPONSE_BODY_CAP_BYTES
    body = b"[" + b" " * RESPONSE_BODY_CAP_BYTES + b"]" if over_cap else page
    result = _served_orders_since(tmp_path, body)
    outcome = result.outcome  # type: ignore[attr-defined]
    assert result.snapshot is None  # type: ignore[attr-defined]
    if over_cap:
        assert outcome.outcome_class.value == "INDETERMINATE"
        assert outcome.rule == "transport:after_write"
    else:
        assert outcome.rule == "read:partial_page"  # the caller splits the window
