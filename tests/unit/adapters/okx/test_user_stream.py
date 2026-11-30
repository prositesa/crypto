"""MV19: the OKX private and business streams through the sbox relay, decoded into E1 events.

Plan: .cache/mv-design/PLAN.md MV19 (orders, positions, balance_and_position, account; orders-algo
on business; buffer, then the start-sequence REST reads; M19-1, M19-3). Frame shapes: the saved
OKX doc copy (.cache/mv-design/okx-v5): {"arg": {"channel", ...}, "data": [rows]}; a tradeId is a
fill and is returned once per instrument (later messages with the same tradeId are discarded).
"""

import asyncio
import json
import sys
from collections.abc import Mapping
from decimal import Decimal

import pytest

from tests.unit.adapters.gate_face_support import OKX, key
from tests.unit.adapters.gate_face_support import scope as face_scope
from tests.unit.adapters.read_support import LoopbackReader, okx_data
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
from trader.adapters.base.user_stream import DecodedKind, FrameVerdict
from trader.adapters.okx.recon_reads import OkxReconReads
from trader.adapters.okx.user_stream import (
    BUSINESS_CHANNELS,
    PRIVATE_CHANNELS,
    OkxUserStream,
    decode_okx_frame,
)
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
    UserEvent,
)
from trader_domain.venues import InstrumentKey, VenueId

SEGMENT = ContractVenue.OKX_SWAP
SCOPE = scope(SEGMENT)
BTC = InstrumentKey(SEGMENT, "BTC-USDT-SWAP")
LISTING = frozenset({"BTC-USDT-SWAP", "ETH-USDT-SWAP"})
linux_only = pytest.mark.skipif(sys.platform != "linux", reason="sbox is Linux only")


def order_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "instType": "SWAP", "instId": "BTC-USDT-SWAP", "ordId": "o-1",
        "clOrdId": "fixture-order-one", "side": "buy", "posSide": "net", "ordType": "limit",
        "px": "60000", "sz": "2", "state": "live", "accFillSz": "0", "fillSz": "0",
        "fillPx": "", "tradeId": "", "fillFee": "0", "fillFeeCcy": "", "fillPnl": "0",
        "fillTime": "", "execType": "", "avgPx": "", "reduceOnly": "false",
        "cancelSource": "", "stpMode": "cancel_maker", "uTime": "1790000000001",
        "cTime": "1790000000000",
    }  # fmt: skip
    row.update(changes)
    return row


def fill_row(trade_id: str = "t-1", **changes: object) -> dict[str, object]:
    fill: dict[str, object] = {
        "state": "partially_filled", "tradeId": trade_id, "fillSz": "1", "fillPx": "60000",
        "accFillSz": "1", "fillFee": "-0.02", "fillFeeCcy": "USDT", "fillPnl": "0.5",
        "execType": "M", "fillTime": "1790000000003", "avgPx": "60000",
    }  # fmt: skip
    return order_row(**(fill | changes))


def algo_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "instType": "SWAP", "instId": "BTC-USDT-SWAP", "algoId": "a-1",
        "algoClOrdId": "fixture-stop-one", "sz": "2", "ordType": "conditional", "side": "sell",
        "posSide": "net", "state": "live", "slTriggerPx": "55000", "slTriggerPxType": "mark",
        "slOrdPx": "-1", "tpTriggerPx": "", "tpTriggerPxType": "", "ordId": "", "actualSz": "",
        "actualPx": "", "triggerTime": "", "reduceOnly": "true", "failCode": "",
        "uTime": "1790000000005",
    }  # fmt: skip
    row.update(changes)
    return row


def position_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "instType": "SWAP", "instId": "BTC-USDT-SWAP", "posSide": "net", "pos": "-2",
        "avgPx": "60000", "upl": "1", "mgnMode": "isolated", "margin": "24",
        "realizedPnl": "-0.1", "bePx": "60010", "uTime": "1790000000006",
    }  # fmt: skip
    row.update(changes)
    return row


def frame(channel: str, *rows: Mapping[str, object], **top: object) -> str:
    return json.dumps({"arg": {"channel": channel, "uid": "u-1"}, **top, "data": list(rows)})


def decode(text: str) -> FrameVerdict:
    return decode_okx_frame(
        text, scope=SCOPE, listing=LISTING, received_mono_ns=5, received_utc_ns=7
    )


def events_of(text: str) -> tuple[UserEvent, ...]:
    verdict = decode(text)
    assert verdict.kind is DecodedKind.EVENT, verdict
    return verdict.events


# --- the decoder ----------------------------------------------------------------------------------


@linux_only
def test_sbox_subscribes_exactly_the_channels_this_decoder_reads() -> None:
    from trader_safebox.gate.websock import (  # noqa: PLC0415 - sbox is Linux only
        OKX_BUSINESS_CHANNELS,
        OKX_CHANNELS,
    )

    assert tuple(dict(channel)["channel"] for channel in OKX_CHANNELS) == PRIVATE_CHANNELS
    assert tuple(dict(channel)["channel"] for channel in OKX_BUSINESS_CHANNELS) == BUSINESS_CHANNELS


def test_an_order_row_without_a_trade_id_is_a_state_update() -> None:
    (event,) = events_of(frame("orders", order_row()))
    assert isinstance(event, OrderEvent)
    assert event.key == BTC
    assert (event.order_id, event.client_id) == ("o-1", "fixture-order-one")
    assert (event.status, event.exchange_status) == (OrderStatus.NEW, "live")
    assert event.execution_type == "NEW"
    assert event.trade_id is None
    assert (event.commission, event.maker, event.realized_pnl) == (None, None, None)
    assert (event.side, event.order_type, event.tif) == (Side.BUY, OrderType.LIMIT, TimeInForce.GTC)
    assert event.position_side is PositionSide.BOTH
    assert event.original_quantity == Decimal(2)  # contracts, as the REST read keeps them
    assert event.reduce_only is False
    assert event.order_trade_time_ms == 1790000000001


def test_an_order_row_with_a_trade_id_is_a_fill_with_okx_fee_sign() -> None:
    (fill,) = events_of(frame("orders", fill_row()))
    assert isinstance(fill, OrderEvent)
    assert fill.trade_id == "t-1"
    assert fill.execution_type == "TRADE"
    assert fill.status is OrderStatus.PARTIALLY_FILLED
    assert (fill.last_quantity, fill.cumulative_quantity) == (Decimal(1), Decimal(1))
    assert fill.last_price == Decimal(60000)
    assert fill.commission == Decimal("-0.02")  # negative: charged (OKX sign, as VenueFill)
    assert fill.commission_asset == "USDT"
    assert fill.realized_pnl == Decimal("0.5")
    assert fill.maker is True
    assert fill.order_trade_time_ms == 1790000000003
    assert fill.stamp.transaction_time_ms == 1790000000003


def rest_fill_row(**changes: object) -> dict[str, object]:
    """The same fill as ``fill_row()`` in a trade/fills answer (doc copy fields): ts is when the
    fill RECORD was generated and differs from fillTime, the trade time."""
    row: dict[str, object] = {
        "instType": "SWAP", "instId": "BTC-USDT-SWAP", "tradeId": "t-1", "ordId": "o-1",
        "clOrdId": "fixture-order-one", "billId": "b-1", "subType": "1", "tag": "",
        "fillPx": "60000", "fillSz": "1", "fillPnl": "0.5", "side": "buy", "posSide": "net",
        "execType": "M", "feeCcy": "USDT", "fee": "-0.02", "ts": "1790000000042",
        "fillTime": "1790000000003",
    }  # fmt: skip
    row.update(changes)
    return row


def rest_fills(row: Mapping[str, object]) -> object:
    reader = LoopbackReader(lambda _target, _params: (200, okx_data([row])))
    reads = OkxReconReads(face_scope(OKX), reader)
    trade_ms = 1_790_000_000_003  # Fixture fillTime, deliberately different from record ts.
    return asyncio.run(
        reads.fills_since(key(OKX), trade_ms, until_ms=trade_ms, deadline_ns=10**15)
    ).snapshot


def test_one_fill_has_the_same_facts_from_the_orders_channel_and_trade_fills() -> None:
    """MV19 review: the E9 overlap delivers one tradeId both ways; the OMS duplicate check
    compares these facts. One reader (``fill_facts``) serves both: the time is fillTime in both
    (never trade/fills' ts); only the fee field names differ (fee, feeCcy; fillFee, fillFeeCcy)."""
    (streamed,) = events_of(frame("orders", fill_row()))
    snapshot = rest_fills(rest_fill_row())
    assert isinstance(snapshot, tuple)
    (rest,) = snapshot
    assert isinstance(streamed, OrderEvent)
    assert fill_row_facts(streamed) == fill_row_facts(rest)
    assert fill_row_facts(rest)["event_time_ms"] == 1790000000003  # fillTime, not ts


def test_a_fill_without_its_time_is_malformed_never_time_zero() -> None:
    assert decode(frame("orders", fill_row(fillTime=""))).kind is DecodedKind.MALFORMED
    assert rest_fills(rest_fill_row(fillTime="")) is None


def test_an_orders_algo_row_is_an_algo_event_read_like_the_rest_row() -> None:
    (event,) = events_of(frame("orders-algo", algo_row()))
    assert isinstance(event, AlgoEvent)
    assert (event.algo_id, event.client_algo_id) == ("a-1", "fixture-stop-one")
    assert event.status is AlgoStatus.NEW
    assert event.order_type is OrderType.STOP_MARKET
    assert event.trigger_price == Decimal(55000)
    assert event.working_type is WorkingType.MARK_PRICE
    assert event.close_position is None  # the push has no closeFraction: not said
    assert event.quantity == Decimal(2)
    assert event.reduce_only is True
    (whole,) = events_of(frame("orders-algo", algo_row(closeFraction="1")))
    assert isinstance(whole, AlgoEvent)
    assert (whole.close_position, whole.quantity) == (True, None)
    (fired,) = events_of(
        frame("orders-algo", algo_row(state="effective", ordId="o-9", actualSz="2",
                                      triggerTime="1790000000010"))
    )  # fmt: skip
    assert isinstance(fired, AlgoEvent)
    assert fired.status is AlgoStatus.FINISHED
    assert (fired.child_order_id, fired.actual_quantity) == ("o-9", Decimal(2))
    assert fired.trigger_time_ms == 1790000000010
    (failed,) = events_of(frame("orders-algo", algo_row(state="order_failed", failCode="51008")))
    assert isinstance(failed, AlgoEvent)
    assert (failed.status, failed.rejection_reason_raw) == (AlgoStatus.REJECTED, "51008")


def test_positions_balance_and_position_and_account_frames_are_account_events() -> None:
    (positions,) = events_of(frame("positions", position_row(), eventType="snapshot"))
    assert isinstance(positions, AccountEvent)
    assert positions.reason_raw == "snapshot"
    assert positions.positions is not None
    (short,) = positions.positions
    assert (short.key, short.signed_quantity) == (BTC, Decimal(-2))
    assert (short.margin_type, short.isolated_wallet) == (MarginType.ISOLATED, Decimal(24))
    assert short.break_even_price == Decimal(60010)
    swap = position_row(pos="2", mgnMode="cross", tradeId="t-1")
    margin = position_row(instType="MARGIN", instId="BTC-USDT")
    trades = [{"instId": "BTC-USDT-SWAP", "tradeId": "t-1"}]
    both = {
        "pTime": "1790000000007", "eventType": "filled", "posData": [swap, margin],
        "balData": [{"ccy": "USDT", "cashBal": "1000", "uTime": "1"}], "trades": trades,
    }  # fmt: skip
    verdict = decode(frame("balance_and_position", both))
    assert verdict.skipped == 1  # the MARGIN row is not this segment's
    (moved,) = verdict.events
    assert isinstance(moved, AccountEvent)
    assert (moved.reason_raw, moved.stamp.event_time_ms) == ("filled", 1790000000007)
    assert moved.balances is not None
    assert [(row.asset, row.wallet_balance) for row in moved.balances] == [("USDT", Decimal(1000))]
    assert moved.positions is not None
    assert [(row.key, row.signed_quantity) for row in moved.positions] == [(BTC, Decimal(2))]
    account = {"uTime": "1790000000008", "details": [{"ccy": "USDT", "cashBal": "990"}]}
    (wallet,) = events_of(frame("account", account))
    assert isinstance(wallet, AccountEvent)
    assert wallet.balances is not None
    assert wallet.balances[0].wallet_balance == Decimal(990)
    assert wallet.stamp.event_time_ms == 1790000000008


def test_rows_of_another_type_or_outside_the_listing_are_skipped_and_counted() -> None:
    verdict = decode(
        frame(
            "orders",
            order_row(instId="BTC-USD-SWAP"),
            order_row(instType="FUTURES"),
            order_row(ordId="o-2"),
        )
    )
    assert verdict.kind is DecodedKind.EVENT
    assert verdict.skipped == 2
    assert [event.order_id for event in verdict.events if isinstance(event, OrderEvent)] == ["o-2"]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ('{"event":"login","code":"0","msg":"","connId":"c"}', DecodedKind.IGNORED),
        ('{"event":"subscribe","arg":{"channel":"orders"},"connId":"c"}', DecodedKind.IGNORED),
        ('{"event":"notice","code":"64008","msg":"upgrade"}', DecodedKind.IGNORED),
        ('{"event":"error","code":"60012","msg":"x"}', DecodedKind.MALFORMED),
        ('{"event":"channel-conn-count-error","channel":"orders"}', DecodedKind.MALFORMED),
        ("pong", DecodedKind.IGNORED),
        ('{"arg":{"channel":"tickers"},"data":[]}', DecodedKind.IGNORED),
        ('{"arg":{},"data":[]}', DecodedKind.MALFORMED),
        ('{"arg":{"channel":"orders"},"data":{}}', DecodedKind.MALFORMED),
        ("not json", DecodedKind.MALFORMED),
    ],
)
def test_control_answers_unknown_channels_and_malformed_frames(
    text: str, kind: DecodedKind
) -> None:
    assert decode(text).kind is kind


@pytest.mark.parametrize(
    ("channel", "row"),
    [
        ("orders", order_row(side="")),
        ("orders", order_row(sz="1e3")),
        ("orders", order_row(state="")),
        ("orders-algo", algo_row(algoId="")),
        ("positions", position_row(pos="x")),
        ("positions", position_row(instId=7)),
    ],
)
def test_a_malformed_row_makes_the_whole_frame_a_gap(channel: str, row: dict[str, object]) -> None:
    good = {"orders": order_row(), "orders-algo": algo_row(), "positions": position_row()}
    verdict = decode(frame(channel, good[channel], row))
    assert verdict.kind is DecodedKind.MALFORMED
    assert verdict.events == ()


def test_the_decoder_and_the_stream_refuse_another_segment() -> None:
    with pytest.raises(ValueError, match="OKX_SWAP"):
        decode_okx_frame("{}", scope=scope(ContractVenue.BYBIT_LINEAR), listing=LISTING,
                         received_mono_ns=0, received_utc_ns=0)  # fmt: skip
    hub = hub_of(LinkOpener())
    with pytest.raises(TypeError):
        OkxUserStream(scope(ContractVenue.BYBIT_LINEAR), hub=hub, clock=CLOCK, listing=LISTING)
    with pytest.raises(TypeError):
        OkxUserStream(SCOPE, hub=hub, clock=CLOCK, listing=[""])


# --- the stream over core's hub -------------------------------------------------------------------


def consumer(hub: StreamHub) -> OkxUserStream:
    return OkxUserStream(SCOPE, hub=hub, clock=CLOCK, listing=LISTING)


def test_m19_1_private_and_business_events_wait_for_release_in_arrival_order() -> None:
    async def scenario() -> None:
        link = VenueLink(VenueId.OKX)
        user = consumer(hub_of(LinkOpener(link)))
        events = user.events()
        assert isinstance(await next_event(events), StreamState)
        link.frame(frame("orders", order_row()))
        link.frame(frame("orders-algo", algo_row()))  # relayed from the business session
        link.frame(frame("positions", position_row(), eventType="snapshot"))
        pending = asyncio.ensure_future(next_event(events))
        await asyncio.sleep(0.3)
        assert not pending.done()  # M19-1: held until the FULL run releases the epoch
        assert user.release(user.epoch)
        got = [await pending, await next_event(events), await next_event(events)]
        assert [type(event).__name__ for event in got] == [
            "OrderEvent",
            "AlgoEvent",
            "AccountEvent",
        ]
        assert all(body == attach_body(VenueId.OKX) for body in link.sent)
        user.close()

    asyncio.run(scenario())


def test_a_trade_id_is_applied_once_per_instrument() -> None:
    async def scenario() -> None:
        link = VenueLink(VenueId.OKX)
        user = consumer(hub_of(LinkOpener(link)))
        events = user.events()
        await next_event(events)
        user.release(user.epoch)
        link.frame(frame("orders", fill_row("t-1")))
        link.frame(frame("orders", fill_row("t-1", uTime="1790000000099")))  # a later copy
        link.frame(frame("orders", fill_row("t-1", instId="ETH-USDT-SWAP"), fill_row("t-2")))
        got = [await next_event(events) for _ in range(3)]
        assert [
            (event.key.symbol, event.trade_id) for event in got if isinstance(event, OrderEvent)
        ] == [("BTC-USDT-SWAP", "t-1"), ("ETH-USDT-SWAP", "t-1"), ("BTC-USDT-SWAP", "t-2")]
        assert user.counters.duplicates == 1
        user.close()

    asyncio.run(scenario())


def test_m19_3_a_business_session_gap_makes_the_venue_stale_and_buffers_again() -> None:
    """sbox reports the end of either OKX session as a gap of the venue: without the business
    login no algo update arrives, so core never stays LIVE on the private session alone."""

    async def scenario() -> None:
        link = VenueLink(VenueId.OKX)
        user = consumer(hub_of(LinkOpener(link)))
        events = user.events()
        await next_event(events)
        user.release(user.epoch)
        before = user.epoch
        link.gap()
        lost, reopened = await next_event(events), await next_event(events)
        assert isinstance(lost, StreamState)
        assert lost.connected is False
        assert isinstance(reopened, StreamState)
        assert reopened.connected is True
        assert user.epoch == before + 1
        link.frame(frame("orders-algo", algo_row()))
        pending = asyncio.ensure_future(next_event(events))
        await asyncio.sleep(0.3)
        assert not pending.done()  # held for the new FULL run
        user.release(user.epoch)
        assert isinstance(await pending, AlgoEvent)
        user.close()

    asyncio.run(scenario())
