"""MV19: the Bybit private stream through the sbox relay, decoded into E1 events.

Plan: .cache/mv-design/PLAN.md MV19 (topics order, execution, position, wallet; buffer, then the
start-sequence REST reads; dedupe Filled by execId; M19-1, M19-2). The frames follow the Bybit V5
private topic shapes (an envelope with topic, creationTime and a data list of rows).
"""

import asyncio
import gc
import json
import socket
import sys
import threading
from collections.abc import AsyncGenerator, Iterator, Mapping
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from tests.unit.adapters.gate_face_support import BYBIT, key
from tests.unit.adapters.gate_face_support import scope as face_scope
from tests.unit.adapters.read_support import LoopbackReader, bybit_list
from tests.unit.adapters.stream_support import (
    CLOCK,
    LinkOpener,
    VenueLink,
    fill_row_facts,
    hub_of,
    next_event,
    scope,
)
from trader.adapters.base.sbox_verbs import StreamHub, attach_body
from trader.adapters.base.user_stream import DEDUPE_WINDOW, DecodedKind, FrameVerdict
from trader.adapters.bybit.recon_reads import BybitReconReads
from trader.adapters.bybit.user_stream import TOPICS, BybitUserStream, decode_bybit_frame
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    OrderStatus,
    OrderType,
    PositionSide,
    Side,
    TimeInForce,
    WorkingType,
)
from trader_domain.user_events import (
    AccountEvent,
    AlgoEvent,
    OrderEvent,
    StreamState,
    StreamStateCause,
    UserEvent,
)
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox.wire import Venue

SEGMENT = ContractVenue.BYBIT_LINEAR
SCOPE = scope(SEGMENT)
BTC = InstrumentKey(SEGMENT, "BTCUSDT")
LISTING = frozenset({"BTCUSDT", "ETHUSDT"})
linux_only = pytest.mark.skipif(sys.platform != "linux", reason="Linux SO_PEERCRED prerequisite")


def order_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "category": "linear", "symbol": "BTCUSDT", "orderId": "o-1",
        "orderLinkId": "fixture-order-one", "side": "Buy", "orderType": "Limit",
        "price": "60000", "qty": "0.004", "timeInForce": "GTC", "orderStatus": "New",
        "cumExecQty": "0", "avgPrice": "", "positionIdx": 0, "reduceOnly": False,
        "stopOrderType": "", "triggerPrice": "", "triggerBy": "", "triggerDirection": 0,
        "tpslMode": "", "smpType": "None", "rejectReason": "EC_NoError",
        "createdTime": "1790000000000", "updatedTime": "1790000000001",
    }  # fmt: skip
    row.update(changes)
    return row


def stop_row(**changes: object) -> dict[str, object]:
    stop: dict[str, object] = {
        "orderId": "s-1", "orderLinkId": "fixture-stop-one", "side": "Sell",
        "orderType": "Market", "price": "", "stopOrderType": "Stop", "triggerPrice": "55000",
        "triggerBy": "MarkPrice", "triggerDirection": 2, "orderStatus": "Untriggered",
        "reduceOnly": True,
    }  # fmt: skip
    return order_row(**(stop | changes))


def exec_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "category": "linear", "symbol": "BTCUSDT", "orderId": "o-1",
        "orderLinkId": "fixture-order-one", "side": "Buy", "orderPrice": "60000",
        "orderQty": "0.004", "leavesQty": "0", "orderType": "Limit", "stopOrderType": "",
        "execFee": "0.1", "execId": "e-1", "execPrice": "60000", "execQty": "0.004",
        "execPnl": "0", "execType": "Trade", "execTime": "1790000000003", "isMaker": True,
    }  # fmt: skip
    row.update(changes)
    return row


def position_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "category": "linear", "symbol": "BTCUSDT", "side": "Sell", "size": "0.004",
        "positionIdx": 0, "tradeMode": 1, "entryPrice": "60000", "breakEvenPrice": "60010",
        "unrealisedPnl": "1.5", "cumRealisedPnl": "-0.1", "positionBalance": "24",
        "updatedTime": "1790000000004",
    }  # fmt: skip
    row.update(changes)
    return row


def frame(topic: str, *rows: Mapping[str, object], frame_id: str = "f-1") -> str:
    return json.dumps(
        {"id": frame_id, "topic": topic, "creationTime": 1790000000009, "data": list(rows)}
    )


def decode(text: str) -> FrameVerdict:
    return decode_bybit_frame(
        text, scope=SCOPE, listing=LISTING, received_mono_ns=5, received_utc_ns=7
    )


def events_of(text: str) -> tuple[UserEvent, ...]:
    verdict = decode(text)
    assert verdict.kind is DecodedKind.EVENT, verdict
    return verdict.events


# --- the decoder ----------------------------------------------------------------------------------


@linux_only
def test_sbox_subscribes_exactly_the_topics_this_decoder_reads() -> None:
    from trader_safebox.gate.websock import BYBIT_TOPICS  # noqa: PLC0415 - sbox is Linux only

    assert TOPICS == BYBIT_TOPICS


def test_a_plain_order_row_is_an_order_state_event_without_a_fill() -> None:
    (event,) = events_of(frame("order", order_row(orderStatus="PartiallyFilled", cumExecQty="1")))
    assert isinstance(event, OrderEvent)
    assert event.key == BTC
    assert (event.order_id, event.client_id) == ("o-1", "fixture-order-one")
    assert event.status is OrderStatus.PARTIALLY_FILLED
    assert event.exchange_status == "PartiallyFilled"
    assert event.execution_type == "PARTIALLY_FILLED"
    assert event.trade_id is None
    assert event.last_quantity is None
    assert event.cumulative_quantity == Decimal(1)
    assert (event.side, event.order_type, event.tif) == (Side.BUY, OrderType.LIMIT, TimeInForce.GTC)
    assert event.position_side is PositionSide.BOTH
    assert event.order_price == Decimal(60000)
    assert event.stamp.event_time_ms == 1790000000009
    assert event.stamp.transaction_time_ms == 1790000000001
    assert event.stamp.received_mono_ns == 5


def test_a_conditional_order_row_is_an_algo_event_read_like_the_rest_row() -> None:
    (event,) = events_of(frame("order", stop_row()))
    assert isinstance(event, AlgoEvent)
    assert (event.algo_id, event.client_algo_id) == ("s-1", "fixture-stop-one")
    assert event.status is AlgoStatus.NEW
    assert event.order_type is OrderType.STOP_MARKET  # Sell, falls: a stop (MV17 _conditional_type)
    assert event.trigger_price == Decimal(55000)
    assert event.working_type is WorkingType.MARK_PRICE
    assert event.close_position is False
    assert event.quantity == Decimal("0.004")
    assert event.reduce_only is True
    assert event.rejection_reason_raw is None
    (full,) = events_of(frame("order", stop_row(stopOrderType="StopLoss", tpslMode="Full")))
    assert isinstance(full, AlgoEvent)
    assert (full.close_position, full.quantity) == (True, None)


def test_an_execution_is_a_fill_identified_by_exec_id_with_exact_cumulative() -> None:
    (fill,) = events_of(frame("execution", exec_row(leavesQty="0.001", execQty="0.003")))
    assert isinstance(fill, OrderEvent)
    assert fill.trade_id == "e-1"
    assert fill.execution_type == "TRADE"
    assert fill.exchange_status == "Trade"
    assert fill.status is OrderStatus.PARTIALLY_FILLED
    assert fill.last_quantity == Decimal("0.003")
    assert fill.cumulative_quantity == Decimal("0.003")  # orderQty - leavesQty
    assert fill.last_price == Decimal(60000)
    assert fill.commission == Decimal("0.1")
    assert fill.commission_asset == "USDT"
    assert fill.maker is True
    assert fill.order_trade_time_ms == 1790000000003
    (last,) = events_of(frame("execution", exec_row(execId="e-2")))
    assert isinstance(last, OrderEvent)
    assert last.status is OrderStatus.FILLED
    assert last.cumulative_quantity == Decimal("0.004")


def test_one_execution_has_the_same_fill_facts_from_the_stream_and_the_execution_list() -> None:
    """MV19 review: the E9 start sequence overlaps the stream and the REST reads on purpose (buffer,
    FULL run, drain), so one execId arrives both ways; the OMS duplicate check compares these
    facts and any difference is OMS_FILL_ID_CONFLICT. One reader (``fill_facts``) serves both;
    execPnl is on the stream row only, so neither source reads it."""
    row = exec_row(execPnl="1.25", leavesQty="0.001", execQty="0.003", orderLinkId="x-1")
    (streamed,) = events_of(frame("execution", row))
    reader = LoopbackReader(lambda _target, _params: (200, bybit_list([row])))
    reads = BybitReconReads(face_scope(BYBIT), reader)
    read = asyncio.run(reads.fills_since(key(BYBIT), 1, until_ms=2, deadline_ns=10**15))
    assert read.snapshot is not None
    (rest,) = read.snapshot
    assert isinstance(streamed, OrderEvent)
    assert fill_row_facts(streamed) == fill_row_facts(rest)
    assert fill_row_facts(rest)["realized_pnl"] is None
    assert fill_row_facts(rest)["event_time_ms"] == 1790000000003


def test_an_execution_without_its_time_is_malformed_never_time_zero() -> None:
    assert decode(frame("execution", exec_row(execTime=""))).kind is DecodedKind.MALFORMED
    reader = LoopbackReader(lambda _target, _params: (200, bybit_list([exec_row(execTime="")])))
    reads = BybitReconReads(face_scope(BYBIT), reader)
    read = asyncio.run(reads.fills_since(key(BYBIT), 1, until_ms=2, deadline_ns=10**15))
    assert read.snapshot is None


def test_funding_and_settlement_executions_wake_the_account_without_a_fill() -> None:
    funding, settle = events_of(
        frame("execution", exec_row(execType="Funding"), exec_row(execType="Settle", execId="e-9"))
    )
    assert isinstance(funding, AccountEvent)
    assert (funding.reason_raw, funding.funding_symbol) == ("Funding", "BTCUSDT")
    assert (funding.balances, funding.positions) == (None, None)
    assert isinstance(settle, AccountEvent)
    assert (settle.reason_raw, settle.funding_symbol) == ("Settle", None)


def test_position_and_wallet_rows_are_account_events() -> None:
    (position_event,) = events_of(
        frame("position", position_row(), position_row(symbol="ETHUSDT", side="", size="0"))
    )
    assert isinstance(position_event, AccountEvent)
    assert position_event.positions is not None
    short, flat = position_event.positions
    assert short.key == BTC
    assert short.signed_quantity == Decimal("-0.004")
    # These deprecated wire fields prove neither account mode nor isolated wallet.
    assert short.margin_type is MarginType.UNKNOWN
    assert short.isolated_wallet is None
    assert short.break_even_price == Decimal(60010)
    assert flat.signed_quantity == 0
    coins = [{"coin": "USDT", "walletBalance": "1000"}, {"coin": "BTC", "walletBalance": "0.1"}]
    wallet = {"accountType": "UNIFIED", "coin": coins}
    (wallet_event,) = events_of(frame("wallet", wallet))
    assert isinstance(wallet_event, AccountEvent)
    assert wallet_event.balances is not None
    assert [(row.asset, row.wallet_balance) for row in wallet_event.balances] == [
        ("USDT", Decimal(1000)),
        ("BTC", Decimal("0.1")),
    ]


def test_rows_of_another_category_or_an_unlisted_symbol_are_skipped_and_counted() -> None:
    verdict = decode(
        frame(
            "order",
            order_row(category="spot"),
            order_row(symbol="DOGEUSDT"),
            order_row(orderId="o-2"),
        )
    )
    assert verdict.kind is DecodedKind.EVENT
    assert verdict.skipped == 2
    assert [event.order_id for event in verdict.events if isinstance(event, OrderEvent)] == ["o-2"]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ('{"success":true,"ret_msg":"","op":"subscribe","conn_id":"c"}', DecodedKind.IGNORED),
        ('{"success":false,"ret_msg":"x","op":"subscribe","conn_id":"c"}', DecodedKind.MALFORMED),
        ('{"op":"order.create","args":[]}', DecodedKind.MALFORMED),
        ('{"topic":"greeks","data":[]}', DecodedKind.IGNORED),
        ('{"data":[]}', DecodedKind.MALFORMED),
        ("not json", DecodedKind.MALFORMED),
        ('{"topic":"order","creationTime":1,"data":{}}', DecodedKind.MALFORMED),
        ('{"topic":"order","creationTime":"1","data":[]}', DecodedKind.MALFORMED),
        ('{"topic":"order","creationTime":1,"data":[{"x":NaN}]}', DecodedKind.MALFORMED),
    ],
)
def test_control_answers_unknown_topics_and_malformed_frames(text: str, kind: DecodedKind) -> None:
    assert decode(text).kind is kind


@pytest.mark.parametrize(
    ("topic", "row"),
    [
        ("execution", exec_row(leavesQty="0.005")),  # more left than ordered
        ("execution", exec_row(execId="")),  # a fill without its identity
        ("execution", exec_row(side="")),
        ("position", position_row(side="", size="1")),
        ("order", order_row(orderId=7)),
    ],
)
def test_a_malformed_row_makes_the_whole_frame_a_gap(topic: str, row: dict[str, object]) -> None:
    good = {"execution": exec_row(execId="e-ok"), "position": position_row(), "order": order_row()}
    verdict = decode(frame(topic, good[topic], row))
    assert verdict.kind is DecodedKind.MALFORMED
    assert verdict.events == ()


def test_the_decoder_and_the_stream_refuse_another_segment() -> None:
    with pytest.raises(ValueError, match="BYBIT_LINEAR"):
        decode_bybit_frame("{}", scope=scope(ContractVenue.OKX_SWAP), listing=LISTING,
                           received_mono_ns=0, received_utc_ns=0)  # fmt: skip
    hub = hub_of(LinkOpener())
    with pytest.raises(TypeError):
        BybitUserStream(scope(ContractVenue.USD_M), hub=hub, clock=CLOCK, listing=LISTING)
    with pytest.raises(TypeError):
        BybitUserStream(SCOPE, hub=hub, clock=CLOCK, listing=())
    with pytest.raises(TypeError):
        BybitUserStream(SCOPE, hub=object(), clock=CLOCK, listing=LISTING)  # type: ignore[arg-type]


# --- the stream over core's hub -------------------------------------------------------------------


def consumer(hub: StreamHub) -> BybitUserStream:
    return BybitUserStream(SCOPE, hub=hub, clock=CLOCK, listing=LISTING)


def order_ids(events: list[UserEvent]) -> list[str]:
    return [event.order_id for event in events if isinstance(event, OrderEvent)]


def test_m19_1_events_wait_for_the_full_run_release_and_flow_in_arrival_order() -> None:
    async def scenario() -> None:
        link = VenueLink(VenueId.BYBIT)
        user = consumer(hub_of(LinkOpener(link)))
        events = user.events()
        opened = await next_event(events)
        assert isinstance(opened, StreamState)
        assert (opened.connected, opened.cause) == (True, StreamStateCause.OPENED)
        link.frame(frame("order", order_row(orderId="o-1"), order_row(orderId="o-2")))
        link.frame(frame("execution", exec_row(orderId="o-3", execId="e-3"), frame_id="f-2"))
        pending = asyncio.ensure_future(next_event(events))
        await asyncio.sleep(0.3)
        assert not pending.done()  # M19-1: nothing is applied before the REST reads complete
        assert not user.release(user.epoch - 1)
        assert user.release(user.epoch)
        got = [await pending] + [await next_event(events) for _ in range(2)]
        assert order_ids(got) == ["o-1", "o-2", "o-3"]
        link.frame(frame("order", order_row(orderId="o-4"), frame_id="f-3"))
        assert order_ids([await next_event(events)]) == ["o-4"]
        assert all(body == attach_body(VenueId.BYBIT) for body in link.sent)
        user.close()

    asyncio.run(scenario())


def test_m19_2_a_duplicate_execution_is_applied_once_even_in_another_frame() -> None:
    async def scenario() -> None:
        link = VenueLink(VenueId.BYBIT)
        user = consumer(hub_of(LinkOpener(link)))
        events = user.events()
        await next_event(events)
        user.release(user.epoch)
        link.frame(frame("execution", exec_row(execId="e-1"), frame_id="f-1"))
        link.frame(frame("execution", exec_row(execId="e-1"), frame_id="f-2"))  # resent
        link.frame(
            frame("execution", exec_row(execId="e-1"), exec_row(execId="e-2"), frame_id="f-3")
        )
        got = [await next_event(events), await next_event(events)]
        assert [event.trade_id for event in got if isinstance(event, OrderEvent)] == ["e-1", "e-2"]
        assert user.counters.duplicates == 2
        user.close()

    asyncio.run(scenario())


def test_a_gap_drops_the_unreleased_buffer_and_a_replayed_fill_is_delivered_after_it() -> None:
    async def scenario() -> None:
        link = VenueLink(VenueId.BYBIT)
        user = consumer(hub_of(LinkOpener(link)))
        events = user.events()
        await next_event(events)
        link.frame(frame("execution", exec_row(execId="e-7"), frame_id="f-1"))  # held
        link.gap()  # sbox's session ended: the venue is STALE, a new FULL run is needed
        lost, reopened = await next_event(events), await next_event(events)
        assert isinstance(lost, StreamState)
        assert lost.connected is False
        assert isinstance(reopened, StreamState)
        assert reopened.connected is True
        assert user.release(user.epoch)
        link.frame(frame("execution", exec_row(execId="e-7"), frame_id="f-2"))  # the replay
        replay = await next_event(events)
        assert isinstance(replay, OrderEvent)
        assert replay.trade_id == "e-7"
        assert user.counters.gaps == 1
        user.close()

    asyncio.run(scenario())


def test_an_unusable_frame_is_a_gap_and_the_fill_window_is_bounded() -> None:
    async def scenario() -> None:
        link = VenueLink(VenueId.BYBIT)
        user = consumer(hub_of(LinkOpener(link)))
        events = user.events()
        await next_event(events)
        user.release(user.epoch)
        link.frame('{"success":false,"op":"subscribe","ret_msg":"x"}')
        lost, reopened = await next_event(events), await next_event(events)
        assert isinstance(lost, StreamState)
        assert lost.connected is False
        assert isinstance(reopened, StreamState)
        assert user.counters.refused == 1
        user.release(user.epoch)
        for n in range(DEDUPE_WINDOW + 1):
            link.frame(frame("execution", exec_row(execId=f"w-{n}"), frame_id=f"w-{n}"))
        for _ in range(DEDUPE_WINDOW + 1):
            await next_event(events)
        link.frame(frame("execution", exec_row(execId="w-0"), frame_id="again"))
        oldest = await next_event(events)  # beyond the window: delivered, never kept forever
        assert isinstance(oldest, OrderEvent)
        assert oldest.trade_id == "w-0"
        user.close()

    asyncio.run(scenario())


# --- the real SI5 relay on a socket pair (Linux) -------------------------------------------------


@pytest.fixture
def served_relay(tmp_path: Path) -> Iterator[tuple[object, object]]:
    from tests.safebox.gate.fakes import FakeClock, ReducingGuard, make_gate  # noqa: PLC0415
    from tests.unit.adapters.binance.test_user_stream import PairOpener, _lease  # noqa: PLC0415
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
def test_si5_relay_loopback_delivers_bybit_frames_and_gaps(
    served_relay: tuple[object, object],
) -> None:
    relay, opener = served_relay
    frames = (
        frame("order", order_row()),
        frame("execution", exec_row(), frame_id="f-2"),
        frame("execution", exec_row(), frame_id="f-3"),  # Bybit's duplicate Filled message
    )

    async def scenario() -> list[UserEvent]:
        hub = hub_of(opener)
        user = consumer(hub)
        events = user.events()
        try:
            assert isinstance(await next_event(events, 5.0), StreamState)
            user.release(user.epoch)
            for text in frames:
                relay.publish(Venue.BYBIT, text)  # type: ignore[attr-defined]
            got = [await next_event(events, 5.0) for _ in range(2)]
            relay.gap(Venue.BYBIT)  # type: ignore[attr-defined]
            got += [await next_event(events, 5.0), await next_event(events, 5.0)]
        finally:
            user.close()
            await cast("AsyncGenerator[UserEvent]", events).aclose()
            await hub.reap()
        assert hub.release_ready
        gc.collect()  # Surface socket-retirement warnings before this event loop closes.
        return got

    got = asyncio.run(scenario())
    order, fill, lost, reopened = got
    assert isinstance(order, OrderEvent)
    assert order.trade_id is None
    assert isinstance(fill, OrderEvent)
    assert fill.trade_id == "e-1"
    assert isinstance(lost, StreamState)
    assert lost.connected is False
    assert isinstance(reopened, StreamState)
    assert reopened.connected is True
