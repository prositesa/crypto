"""Private E6 wire payloads/lifecycle over retained in-memory and actual loopback WS engines."""

import asyncio
import json

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from tests.contract.venue.faults import Fault, FaultKind
from tests.contract.venue.fixtures import order_request, request, world
from tests.contract.venue.suite import object_body, placed
from tests.contract.venue.venue_stream import DAY_NS, HOUR_NS, PrivateFeed
from tests.contract.venue.wire_facts import ModelRefusalError
from trader_domain.clock import ManualClock
from trader_domain.stream_seam import StreamFault


def manual(feed: PrivateFeed) -> ManualClock:
    clock = feed.venue.clock
    assert isinstance(clock, ManualClock)
    return clock


def order_event(event: dict[str, object]) -> dict[str, object]:
    row = event["o"]
    assert isinstance(row, dict)
    return row


def feed_world() -> tuple[PrivateFeed, str]:
    venue, _ = world()
    key = object_body(venue.handle(request("POST", "listenKey")))["listenKey"]
    assert isinstance(key, str)
    return PrivateFeed(venue, "fapi", key), key


def test_native_fake_engine_receives_doc_payload_and_transport_stamps() -> None:
    async def scenario() -> None:
        feed, _ = feed_world()
        bridge = await feed.open_fake()
        try:
            identity = placed(feed.venue, order_request())
            bridge.pump()
            frame = await asyncio.wait_for(bridge.session.receive(), timeout=2)
            payload = json.loads(frame.text)
            assert payload["e"] == "ORDER_TRADE_UPDATE"
            assert payload["o"]["i"] == identity
            assert "sequence" not in payload
            assert frame.sequence == 1
            assert frame.received_mono_ns == 0
            assert {"E", "T", "o", "e"} == set(payload)
        finally:
            await bridge.close()

    asyncio.run(scenario())


@pytest.mark.parametrize(("kind", "count"), [(FaultKind.STREAM_DROP, 0), (FaultKind.STREAM_DUP, 2)])
def test_stream_drop_and_duplicate_faults_do_not_change_truth(kind: FaultKind, count: int) -> None:
    feed, _ = feed_world()
    placed(feed.venue, order_request())
    feed.venue.faults.append(Fault(kind))
    assert len(feed.poll()) == count
    assert len(feed.venue.orders) == 1
    assert feed.venue.log[-1].executed


def test_stream_delay_and_reorder_are_explicit_faults() -> None:
    feed, _ = feed_world()
    placed(feed.venue, order_request(client_id="one"))
    placed(feed.venue, order_request(client_id="two"))
    feed.venue.faults.append(Fault(FaultKind.STREAM_REORDER))
    batch = feed.poll()
    assert [order_event(row)["c"] for row in batch] == ["two", "one"]
    placed(feed.venue, order_request(client_id="three"))
    feed.venue.faults.append(Fault(FaultKind.STREAM_DELAY, value=100))
    assert feed.poll() == ()
    manual(feed).advance_ns(100_000_000)
    assert len(feed.poll()) == 1


def test_listen_key_keepalive_expiry_and_closed_key() -> None:
    feed, key = feed_world()
    clock = manual(feed)
    clock.advance_ns(HOUR_NS - 1)
    assert feed.venue.handle(request("PUT", "listenKey", {"listenKey": key})).status == 200
    clock.advance_ns(HOUR_NS - 1)
    assert feed.poll() == ()
    clock.advance_ns(1)
    assert feed.poll()[0]["e"] == "listenKeyExpired"
    assert not feed.closed
    assert feed.poll() == ()
    assert feed.venue.handle(request("PUT", "listenKey", {"listenKey": key})).status == 400
    with pytest.raises(ModelRefusalError):
        PrivateFeed(feed.venue, "fapi", key)


def test_explicit_key_expiry_is_not_a_connection_disconnection() -> None:
    feed, key = feed_world()
    feed.venue.faults.append(Fault(FaultKind.LISTENKEY_EXPIRE))
    assert feed.poll()[0]["e"] == "listenKeyExpired"
    assert key not in feed.venue.listenkeys
    assert not feed.closed


def test_24h_disconnect_uses_injected_elapsed_clock_and_native_close() -> None:
    async def scenario() -> None:
        feed, _ = feed_world()
        bridge = await feed.open_fake()
        try:
            manual(feed).advance_ns(DAY_NS)
            bridge.pump()
            with pytest.raises(StreamFault) as found:
                await asyncio.wait_for(bridge.session.receive(), timeout=2)
            assert found.value.close_code == 1001
            assert feed.closed
        finally:
            await bridge.close()

    asyncio.run(scenario())


def test_actual_private_loopback_ws_uses_only_bound_synthetic_key() -> None:
    async def scenario() -> None:
        feed, _ = feed_world()
        server = feed.server()
        await server.start()
        try:
            async with connect(
                server.origin + feed.path,
                proxy=None,
                open_timeout=3,
                close_timeout=1,
                ping_interval=None,
            ) as peer:
                await server.wait_requests(1)
                placed(feed.venue, order_request())
                await feed.flush_server(server)
                frame = await asyncio.wait_for(peer.recv(), timeout=3)
                assert json.loads(frame)["o"]["c"] == "fixture-order-one"
            with pytest.raises(InvalidStatus):
                async with connect(
                    server.origin + "/ws/SYNTHETIC_WRONG",
                    proxy=None,
                    open_timeout=3,
                    close_timeout=1,
                ):
                    pytest.fail("wrong synthetic key accepted")
        finally:
            await server.stop()
        assert server.open_connections == 0

    asyncio.run(scenario())
