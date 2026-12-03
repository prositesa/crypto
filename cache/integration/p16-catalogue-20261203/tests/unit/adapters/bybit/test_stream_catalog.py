"""The Bybit stream catalog (task MV7 ``stream_catalog.py``): topics, the route, the control plan.

The topics are the ones the CAPTURED subscriptions used (``data/ws_control.json``); the encoding of
a control is the seam's (task MV5), compared with the frames that were sent LIVE.
"""

import json
from typing import Any

import pytest

from tests.unit.adapters.bybit.support import capture
from trader.adapters.bybit.settings import BybitReadSettings
from trader.adapters.bybit.stream_catalog import (
    STREAM_ROUTE,
    TOPICS_PER_FRAME,
    BybitTopic,
    TopicKind,
    all_liquidation_topic,
    args_chars,
    kline_topic,
    orderbook_topic,
    ping_control,
    plan_controls,
    public_trade_topic,
    tickers_topic,
)
from trader_domain.candles import TIMEFRAMES, Timeframe
from trader_domain.stream_seam import (
    BYBIT_ARGS_CHARS_CEILING,
    ControlDialect,
    ControlMethod,
    StreamRoute,
    encode_control,
)


def sent_controls() -> list[dict[str, Any]]:
    """The control frames that were SENT in the capture (``dir`` out)."""
    return [
        entry["msg"] for entry in capture("ws_control.json")["frames"] if entry.get("dir") == "out"
    ]


def test_the_topics_of_the_plan_have_their_one_spelling() -> None:
    assert tickers_topic("BTCUSDT") == "tickers.BTCUSDT"
    assert orderbook_topic("BTCUSDT", 50) == "orderbook.50.BTCUSDT"
    assert orderbook_topic("BTCUSDT", 1) == "orderbook.1.BTCUSDT"
    assert public_trade_topic("BTCUSDT") == "publicTrade.BTCUSDT"
    assert all_liquidation_topic("ETHUSDT") == "allLiquidation.ETHUSDT"
    assert kline_topic("BTCUSDT", Timeframe.M1) == "kline.1.BTCUSDT"
    assert kline_topic("BTCUSDT", Timeframe.H4) == "kline.240.BTCUSDT"
    assert kline_topic("BTCUSDT", Timeframe.D1) == "kline.D.BTCUSDT"


def test_every_topic_the_capture_subscribed_parses_back_to_itself() -> None:
    names = [
        name
        for control in sent_controls()
        if control["op"] == "subscribe"
        for name in control["args"]
        if not str(name).startswith("nosuchtopic")
    ]
    assert len(names) == 10
    for name in names:
        assert BybitTopic.parse(name).name == name


@pytest.mark.parametrize("frame", TIMEFRAMES)
def test_every_timeframe_has_a_kline_topic(frame: Timeframe) -> None:
    topic = BybitTopic.parse(kline_topic("ETHUSDT", frame))
    assert (topic.kind, topic.timeframe, topic.symbol) == (TopicKind.KLINE, frame, "ETHUSDT")


@pytest.mark.parametrize(
    "name",
    [
        "orderbook.200.BTCUSDT",  # a depth the plan does not use
        "orderbook.BTCUSDT",
        "kline.7.BTCUSDT",  # an interval Bybit answers with an EMPTY list
        "kline.1m.BTCUSDT",
        "tickers.btcusdt",
        "tickers.BTCUSDT.extra",
        "nosuchtopic.BTCUSDT",
        "tickers.",
        "orderbook.050.BTCUSDT",
        "orderbook.\uff150.BTCUSDT",  # a full-width digit
        "",
    ],
)
def test_any_other_spelling_is_refused(name: str) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - each spelling fails its own rule
        BybitTopic.parse(name)


def test_a_topic_cannot_carry_a_part_of_another_kind() -> None:
    with pytest.raises(ValueError, match="depth"):
        BybitTopic(TopicKind.TICKERS, "BTCUSDT", depth=50)
    with pytest.raises(ValueError, match="depth"):
        BybitTopic(TopicKind.ORDERBOOK, "BTCUSDT")
    with pytest.raises(ValueError, match="1 or 50"):
        BybitTopic(TopicKind.ORDERBOOK, "BTCUSDT", depth=25)


def test_the_route_is_the_public_linear_stream_of_the_seam() -> None:
    assert STREAM_ROUTE is StreamRoute.BYBIT_LINEAR_PUBLIC
    assert STREAM_ROUTE.dialect is ControlDialect.BYBIT
    target = BybitReadSettings().stream_target()
    assert target.route is STREAM_ROUTE
    assert target.url.endswith("/v5/public/linear")


def test_a_plan_is_bybit_controls_of_at_most_ten_topics_with_consecutive_ids() -> None:
    names = [tickers_topic(f"A{index}USDT") for index in range(23)]
    controls = plan_controls(names, first_request_id=7)
    assert [len(control.params) for control in controls] == [10, 10, 3]
    assert [control.request_id for control in controls] == [7, 8, 9]
    assert all(control.dialect is ControlDialect.BYBIT for control in controls)
    assert all(control.method is ControlMethod.SUBSCRIBE for control in controls)
    assert [name for control in controls for name in control.params] == names
    assert TOPICS_PER_FRAME == 10


def test_a_planned_subscribe_is_the_frame_the_capture_sent() -> None:
    (control,) = plan_controls(["orderbook.50.BTCUSDT", "orderbook.1.BTCUSDT"], first_request_id=3)
    sent = json.loads(encode_control(control))
    assert sent == {
        "op": "subscribe",
        "req_id": "3",
        "args": ["orderbook.50.BTCUSDT", "orderbook.1.BTCUSDT"],
    }
    captured = next(item for item in sent_controls() if item.get("req_id") == "sub-book")
    assert (captured["op"], captured["args"]) == (sent["op"], sent["args"])


def test_unsubscribe_and_ping_are_bybit_frames() -> None:
    (control,) = plan_controls(
        ["kline.1.BTCUSDT"], first_request_id=9, method=ControlMethod.UNSUBSCRIBE
    )
    assert json.loads(encode_control(control)) == {
        "op": "unsubscribe",
        "req_id": "9",
        "args": ["kline.1.BTCUSDT"],
    }
    assert encode_control(ping_control(4)) == '{"op":"ping"}'


def test_a_plan_that_names_a_topic_twice_or_none_is_refused() -> None:
    with pytest.raises(ValueError, match="once"):
        plan_controls(["tickers.BTCUSDT", "tickers.BTCUSDT"], first_request_id=1)
    with pytest.raises(ValueError, match="once"):
        plan_controls([], first_request_id=1)
    with pytest.raises(ValueError, match="subscribes"):
        plan_controls(["tickers.BTCUSDT"], first_request_id=1, method=ControlMethod.PING)


def test_a_subscription_over_the_args_ceiling_of_a_connection_is_refused() -> None:
    names: list[str] = []
    index = 0
    while args_chars(names) <= BYBIT_ARGS_CHARS_CEILING:
        names.append(orderbook_topic(f"COIN{index:06d}USDT", 50))
        index += 1
    with pytest.raises(ValueError, match="ceiling"):
        plan_controls(names, first_request_id=1)
    assert plan_controls(names[:-1], first_request_id=1)
    # an UNSUBSCRIBE gives topics back and is never refused for size
    assert plan_controls(names, first_request_id=1, method=ControlMethod.UNSUBSCRIBE)


def test_args_chars_counts_the_json_list_the_venue_reads() -> None:
    assert args_chars([]) == 0
    assert args_chars(["tickers.BTCUSDT"]) == len('["tickers.BTCUSDT"]')
    assert args_chars(["a.B1", "c.D2"]) == len('["a.B1","c.D2"]')
