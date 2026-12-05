"""Subscription plans and the control ledger (task T11): names, connections, frames, replies.

The names are built by the real Binance catalog and the universe is the captured listing of both
hosts (tests/unit/domain/data: 35 USD-M rows with the quarterlies, the TradFi symbols and the five
Chinese-named ones, 30 COIN-M rows), so a plan is checked against names the exchange really has.
"""

import json
from collections.abc import Sequence
from typing import Any

import pytest

from tests.unit.domain.market_support import FETCHED_UTC_NS, captured_listing, make_record
from tests.unit.marketdata.support import make_policy, make_settings
from trader.adapters.binance.stream_names import (
    MAX_STREAMS_PER_CONNECTION,
    BinanceStreamCatalog,
    ascii_lower,
)
from trader.config.keys import DATA_CONN_SILENCE_MS
from trader.marketdata.link import LinkFailureKind
from trader.marketdata.settings import MarketSettings
from trader.marketdata.subscriptions import (
    CONTROL_SPACING_NS,
    ConnectionKey,
    ConnectionPlan,
    ControlLedger,
    PlanIssueKind,
    PlanRole,
    PlanSet,
    ReplyVerdict,
    SubscriptionManager,
)
from trader.marketdata.universe import ReferenceRole, UniverseTracker
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import Listing, StreamHost
from trader_domain.market_ports import ControlReply, ControlReplyKind
from trader_domain.market_quality import MARK_AGE_MIN_FOR_3S_PUSH_MS, SLOW_PUSH_MIN_SILENCE_MS
from trader_domain.stream_seam import (
    CONTROL_FRAMES_PER_SECOND,
    MAX_PARAMS_PER_FRAME,
    ControlMethod,
    StreamRoute,
    encode_control,
)

CATALOG = BinanceStreamCatalog()
FS_PUBLIC = ConnectionKey(StreamHost.FSTREAM, StreamRoute.PUBLIC)
FS_MARKET = ConnectionKey(StreamHost.FSTREAM, StreamRoute.MARKET)
DS_PUBLIC = ConnectionKey(StreamHost.DSTREAM, StreamRoute.PUBLIC)
DS_MARKET = ConnectionKey(StreamHost.DSTREAM, StreamRoute.MARKET)


def universe(settings: MarketSettings | None = None) -> UniverseTracker:
    tracker = UniverseTracker(settings or make_settings(), max_watched=500)
    for label in ("fapi", "dapi"):
        tracker.update(captured_listing(label), 1)
    return tracker


def build(watched: Sequence[str], **overrides: Any) -> PlanSet:
    settings = make_settings(**overrides)
    tracker = universe(settings)
    return SubscriptionManager(CATALOG, settings).build(
        tracker, watched, tracker.reference_symbols()
    )


def streams(plan_set: PlanSet, key: ConnectionKey) -> tuple[str, ...]:
    return plan_set.plans[key].streams


# --- the connections ----------------------------------------------------------------------------


def test_with_nothing_watched_there_are_the_two_universe_connections_and_nothing_else() -> None:
    plan_set = build([])
    assert set(plan_set.plans) == {FS_PUBLIC, FS_MARKET}
    assert streams(plan_set, FS_PUBLIC) == ("!bookTicker",)
    assert streams(plan_set, FS_MARKET) == ("!markPrice@arr@1s", "tradingSession")
    assert plan_set.issues == ()
    assert plan_set.throttled_streams == {"!bookTicker"}
    for plan in plan_set.plans.values():
        assert plan.role is PlanRole.UNIVERSE
        assert plan.canary == plan.streams[0]


def test_a_watched_usd_m_symbol_adds_its_streams_to_the_public_and_market_routes() -> None:
    plan_set = build(["BTCUSDT", "XAUUSDT"])
    assert streams(plan_set, FS_PUBLIC) == (
        "!bookTicker",
        "btcusdt@bookTicker",
        "btcusdt@depth@100ms",
        "xauusdt@bookTicker",
        "xauusdt@depth@100ms",
    )
    assert streams(plan_set, FS_MARKET) == (
        "!markPrice@arr@1s",
        "tradingSession",
        "btcusdt@kline_1m",
        "xauusdt@kline_1m",
    )
    assert DS_PUBLIC not in plan_set.plans  # no dstream connection without a COIN-M symbol


def test_a_quarterly_and_a_tradfi_symbol_are_named_from_their_symbol() -> None:
    plan_set = build(["BTCUSDT_261225", "TSLAUSDT"])
    names = streams(plan_set, FS_PUBLIC)
    assert "btcusdt_261225@bookTicker" in names
    assert "btcusdt_261225@depth@100ms" in names
    assert "tslausdt@bookTicker" in names
    assert "btcusdt_261225@kline_1m" in streams(plan_set, FS_MARKET)


def test_a_watched_coin_m_symbol_gets_the_dstream_connections_with_the_reference_canary() -> None:
    plan_set = build(["ETHUSD_PERP"])
    assert streams(plan_set, DS_PUBLIC) == (
        "btcusd_perp@depth@100ms",  # the canary: the reference perpetual, not the watched symbol
        "ethusd_perp@bookTicker",
        "ethusd_perp@depth@100ms",
    )
    assert streams(plan_set, DS_MARKET) == (
        "btcusd_perp@markPrice@1s",
        "ethusd_perp@kline_1m",
    )
    for key in (DS_PUBLIC, DS_MARKET):
        assert plan_set.plans[key].role is PlanRole.WATCH
        assert plan_set.plans[key].canary == plan_set.plans[key].streams[0]
    assert "ethusd_perp@bookTicker" not in streams(plan_set, FS_PUBLIC)


def test_the_reference_symbol_as_a_watched_symbol_is_not_subscribed_twice() -> None:
    plan_set = build(["BTCUSD_PERP"])
    assert streams(plan_set, DS_PUBLIC) == (
        "btcusd_perp@depth@100ms",
        "btcusd_perp@bookTicker",
    )
    assert streams(plan_set, DS_MARKET) == ("btcusd_perp@markPrice@1s", "btcusd_perp@kline_1m")


def test_all_four_families_make_four_connections_and_the_frames_fit_the_limits() -> None:
    watched = ["BTCUSDT", "XAUUSDT", "BTCUSDT_261225", "BTCUSD_PERP", "ETHUSD_PERP"]
    plan_set = build(watched)
    assert set(plan_set.plans) == {FS_PUBLIC, FS_MARKET, DS_PUBLIC, DS_MARKET}
    assert plan_set.issues == ()
    for plan in plan_set.plans.values():
        frames = CATALOG.plan_frames(plan.streams)
        assert all(1 <= len(frame) <= MAX_PARAMS_PER_FRAME for frame in frames)
        assert len(plan.streams) <= MAX_STREAMS_PER_CONNECTION
    # 4 USD-M style symbols x 2 on the public route plus the universe stream
    assert len(streams(plan_set, FS_PUBLIC)) == 1 + 3 * 2
    assert len(streams(plan_set, FS_MARKET)) == 2 + 3


def test_the_public_and_market_streams_never_share_a_connection() -> None:
    plan_set = build(["BTCUSDT", "BTCUSD_PERP"])
    for key, plan in plan_set.plans.items():
        for name in plan.streams:
            kind = CATALOG.kind_of(name)
            assert kind is not None
            assert CATALOG.route_for(key.host, kind) is key.route, (key, name)


def test_coin_m_symbols_go_to_fstream_when_the_key_says_so_and_no_dstream_exists() -> None:
    plan_set = build(["BTCUSD_PERP", "BTCUSDT"], coinm_host=StreamHost.FSTREAM)
    assert set(plan_set.plans) == {FS_PUBLIC, FS_MARKET}
    assert "btcusd_perp@depth@100ms" in streams(plan_set, FS_PUBLIC)
    assert "btcusd_perp@kline_1m" in streams(plan_set, FS_MARKET)
    assert plan_set.issues == ()


def test_the_mark_and_depth_speeds_choose_the_names() -> None:
    plan_set = build(["BTCUSDT"], markprice_speed_s=3, depth_speed_ms=500)
    assert streams(plan_set, FS_MARKET)[0] == "!markPrice@arr"  # 3 s is the default: no suffix
    assert "btcusdt@depth@500ms" in streams(plan_set, FS_PUBLIC)
    default_depth = build(["BTCUSDT"], depth_speed_ms=250)
    assert "btcusdt@depth" in streams(default_depth, FS_PUBLIC)  # 250 ms: no suffix either
    assert not any(
        "250ms" in name for plan in default_depth.plans.values() for name in plan.streams
    )


def test_a_chinese_named_symbol_keeps_its_letters() -> None:
    listing = captured_listing("fapi")
    chinese = [r.symbol for r in listing.records if not r.symbol.isascii() and r.is_trading]
    assert chinese
    plan_set = build(chinese[:1])
    assert f"{ascii_lower(chinese[0])}@bookTicker" in streams(plan_set, FS_PUBLIC)
    assert plan_set.issues == ()


def test_no_name_is_built_from_a_pair() -> None:
    watched = ["BTCUSD_PERP", "ETHUSD_PERP", "BTCUSD_261225", "BTCUSDT", "ETHBTC"]
    plan_set = build(watched)
    records = [r for label in ("fapi", "dapi") for r in captured_listing(label).records]
    symbols = {record.symbol.lower() for record in records}
    pairs = {record.pair.lower() for record in records} - symbols
    assert {
        "btcusd",
        "ethusd",
    } <= pairs  # COIN-M pairs are not symbols: BTCUSD_PERP has pair BTCUSD
    for plan in plan_set.plans.values():
        for name in plan.streams:
            assert name.partition("@")[0] not in pairs, name
    assert "btcusd_261225@kline_1m" in streams(plan_set, DS_MARKET)


def test_the_plans_are_the_same_for_the_same_inputs_and_come_in_key_order() -> None:
    first = build(["BTCUSDT", "BTCUSD_PERP"])
    second = build(["BTCUSDT", "BTCUSD_PERP"])
    assert first == second
    assert list(first.plans) == sorted(first.plans)
    again = build(["BTCUSDT", "BTCUSDT", "BTCUSD_PERP", "BTCUSD_PERP"])
    assert again == first  # a symbol watched twice is subscribed once


# --- what cannot be planned ----------------------------------------------------------------------


def test_without_the_reference_perpetual_the_dstream_connections_are_not_built() -> None:
    settings = make_settings()
    tracker = UniverseTracker(settings, max_watched=25)
    tracker.update(captured_listing("fapi"), 1)
    coin = captured_listing("dapi")
    tracker.update(
        Listing(
            venue=ContractVenue.COIN_M,
            records=tuple(r for r in coin.records if r.symbol != "BTCUSD_PERP"),
            fetched_utc_ns=FETCHED_UTC_NS,
        ),
        1,
    )
    assert tracker.reference_symbols().get(ReferenceRole.COIN_M_BTC_PERPETUAL) is None
    plan_set = SubscriptionManager(CATALOG, settings).build(
        tracker, ["BTCUSDT", "ETHUSD_PERP"], tracker.reference_symbols()
    )
    assert set(plan_set.plans) == {FS_PUBLIC, FS_MARKET}
    kinds = {(issue.kind, issue.key) for issue in plan_set.issues}
    assert kinds == {
        (PlanIssueKind.NO_REFERENCE_SYMBOL, DS_PUBLIC),
        (PlanIssueKind.NO_REFERENCE_SYMBOL, DS_MARKET),
    }
    assert len(plan_set.issues) == 2
    assert "btcusdt@bookTicker" in streams(plan_set, FS_PUBLIC)  # the rest is unharmed


class _Records:
    """A ``ListingSource`` over a list of records, for plans the captured listing cannot make."""

    def __init__(self, records: Sequence[ContractRecord]) -> None:
        self._records = {record.symbol: record for record in records}

    def listing(self, venue: ContractVenue) -> Listing | None:
        del venue
        return None

    def record(self, symbol: str) -> ContractRecord | None:
        return self._records.get(symbol)

    def fetched_mono_ns(self, venue: ContractVenue) -> int | None:
        del venue
        return None


def test_a_plan_beyond_900_streams_is_refused_and_never_partly_built() -> None:
    records = [make_record(symbol=f"AA{index}USDT", pair=f"AA{index}USDT") for index in range(460)]
    source = _Records(records)
    plan_set = SubscriptionManager(CATALOG, make_settings()).build(
        source, [record.symbol for record in records], universe().reference_symbols()
    )
    # 460 symbols x 2 on the public route + the universe stream = 921 > 900
    assert FS_PUBLIC not in plan_set.plans
    assert FS_MARKET in plan_set.plans  # 460 + 2 klines fit
    refused = [issue for issue in plan_set.issues if issue.kind is PlanIssueKind.PLAN_REFUSED]
    assert [issue.key for issue in refused] == [FS_PUBLIC]
    assert str(MAX_STREAMS_PER_CONNECTION) in refused[0].detail


def plan_of(count: int) -> PlanSet:
    records = [
        make_record(symbol=f"AA{index}USDT", pair=f"AA{index}USDT") for index in range(count)
    ]
    return SubscriptionManager(CATALOG, make_settings()).build(
        _Records(records), [r.symbol for r in records], universe().reference_symbols()
    )


def test_exactly_900_streams_are_allowed_and_901_are_not() -> None:
    allowed = plan_of(
        MAX_STREAMS_PER_CONNECTION - 2
    )  # the market route: 2 universe streams + n klines
    assert len(streams(allowed, FS_MARKET)) == MAX_STREAMS_PER_CONNECTION
    refused = plan_of(MAX_STREAMS_PER_CONNECTION - 1)
    assert FS_MARKET not in refused.plans
    assert any(issue.key == FS_MARKET for issue in refused.issues)


def test_a_symbol_that_is_not_listed_or_not_trading_gets_no_stream_and_an_issue() -> None:
    settling = make_record(symbol="OLDUSDT", pair="OLDUSDT", status_raw="SETTLING")
    source = _Records([make_record(), settling])
    plan_set = SubscriptionManager(CATALOG, make_settings()).build(
        source, ["BTCUSDT", "OLDUSDT", "GONEUSDT"], universe().reference_symbols()
    )
    assert streams(plan_set, FS_PUBLIC) == (
        "!bookTicker",
        "btcusdt@bookTicker",
        "btcusdt@depth@100ms",
    )
    issues = [issue for issue in plan_set.issues if issue.kind is PlanIssueKind.UNLISTED_SYMBOL]
    assert len(issues) == 2
    assert {issue.detail.split()[0] for issue in issues} == {"OLDUSDT", "GONEUSDT"}


def test_a_symbol_that_cannot_make_a_stream_name_is_an_issue_and_the_rest_is_planned() -> None:
    odd = make_record(symbol="BAD", pair="BAD")
    object.__setattr__(odd, "symbol", "BAD@X")  # a record built around its validator
    source = _Records([make_record(), odd])
    plan_set = SubscriptionManager(CATALOG, make_settings()).build(
        source, ["BTCUSDT", "BAD@X"], universe().reference_symbols()
    )
    assert [issue.kind for issue in plan_set.issues] == [PlanIssueKind.BAD_SYMBOL]
    assert "btcusdt@depth@100ms" in streams(plan_set, FS_PUBLIC)


# --- the plan type -------------------------------------------------------------------------------


def test_a_plan_starts_with_its_canary_and_names_nothing_twice() -> None:
    plan = ConnectionPlan(
        key=FS_PUBLIC, role=PlanRole.UNIVERSE, canary="!bookTicker", streams=("!bookTicker",)
    )
    assert plan.streams == (plan.canary,)
    with pytest.raises(ValueError, match="canary"):
        ConnectionPlan(
            key=FS_PUBLIC, role=PlanRole.UNIVERSE, canary="!bookTicker", streams=("x@bookTicker",)
        )
    with pytest.raises(ValueError, match="canary"):
        ConnectionPlan(key=FS_PUBLIC, role=PlanRole.UNIVERSE, canary="!bookTicker", streams=())
    with pytest.raises(ValueError, match="twice"):
        ConnectionPlan(
            key=FS_PUBLIC,
            role=PlanRole.UNIVERSE,
            canary="!bookTicker",
            streams=("!bookTicker", "x@bookTicker", "x@bookTicker"),
        )


def test_a_connection_is_named_by_its_host_and_route() -> None:
    assert [key.name for key in (FS_PUBLIC, FS_MARKET, DS_PUBLIC, DS_MARKET)] == [
        "fstream/public",
        "fstream/market",
        "dstream/public",
        "dstream/market",
    ]
    assert all(len(key.name) <= 48 and key.name.isprintable() for key in (FS_PUBLIC, DS_MARKET))


# --- wire finding W1: the canary must flow faster than the silence limit -------------------------

# Largest gaps between two frames of each canary seen in the captures (plan Appendix D, handoff W1):
# seconds, per canary stream and push speed.
CAPTURED_MAX_GAP_S = {
    "!bookTicker": 0.42,
    "!markPrice@arr@1s": 0.69,
    "!markPrice@arr": 3.3,  # every 3 s
    "btcusd_perp@depth@100ms": 0.22,
    "btcusd_perp@depth@500ms": 0.7,
    "btcusd_perp@depth": 0.5,
    "btcusd_perp@markPrice@1s": 1.10,
    "btcusd_perp@markPrice": 3.29,  # every 3 s (btcusdt@markPrice median gap 2.999 s, max 3.29 s)
}


@pytest.mark.parametrize("mark_speed", [1, 3])
@pytest.mark.parametrize("depth_speed", [100, 250, 500])
def test_every_canary_flows_faster_than_the_silence_limit_that_the_configuration_demands(
    mark_speed: int, depth_speed: int
) -> None:
    plan_set = build(["BTCUSD_PERP"], markprice_speed_s=mark_speed, depth_speed_ms=depth_speed)
    silence_ms = SLOW_PUSH_MIN_SILENCE_MS if mark_speed == 3 else make_policy().conn_silence_ms
    assert make_policy().conn_silence_ms == DATA_CONN_SILENCE_MS.default.value
    for plan in plan_set.plans.values():
        gap_ms = CAPTURED_MAX_GAP_S[plan.canary] * 1000
        assert gap_ms < silence_ms, (plan.key.name, plan.canary, gap_ms, silence_ms)
    assert MARK_AGE_MIN_FOR_3S_PUSH_MS > SLOW_PUSH_MIN_SILENCE_MS


# --- the control ledger --------------------------------------------------------------------------


def names(count: int, start: int = 0) -> tuple[str, ...]:
    return (
        "!bookTicker",
        *(f"aa{index}usdt@bookTicker" for index in range(start, start + count - 1)),
    )


def ack(request_id: int | None) -> ControlReply:
    return ControlReply(kind=ControlReplyKind.ACK, request_id=request_id)


def listing(request_id: int | None, streams_: Sequence[str]) -> ControlReply:
    return ControlReply(
        kind=ControlReplyKind.LISTING, request_id=request_id, streams=tuple(streams_)
    )


def error(request_id: int | None = 1, code: int = 2) -> ControlReply:
    return ControlReply(
        kind=ControlReplyKind.ERROR, request_id=request_id, error_code=code, error_message="bad"
    )


def test_the_first_batch_has_chunks_of_fifty_the_canary_first_and_the_list_last() -> None:
    ledger = ControlLedger(CATALOG)
    wish = names(77)
    batch = ledger.plan_batch(wish)
    assert [control.method for control in batch] == [
        ControlMethod.SUBSCRIBE,
        ControlMethod.SUBSCRIBE,
        ControlMethod.LIST_SUBSCRIPTIONS,
    ]
    assert [len(control.params) for control in batch] == [50, 27, 0]
    assert batch[0].params[0] == "!bookTicker"
    assert [control.request_id for control in batch] == [1, 2, 3]
    assert tuple(name for control in batch for name in control.params) == wish
    assert ledger.sent == set(wish)
    assert ledger.pending == 3
    assert ledger.next_request_id == 4


def test_a_batch_is_never_empty_and_nothing_is_sent_when_nothing_differs() -> None:
    ledger = ControlLedger(CATALOG)
    assert ledger.plan_batch(()) == ()
    wish = names(10)
    first = ledger.plan_batch(wish)
    assert all(
        control.method is ControlMethod.LIST_SUBSCRIPTIONS or control.params for control in first
    )
    assert ledger.plan_batch(wish) == ()  # what is asked for is not asked again
    assert ledger.next_request_id == len(first) + 1


def test_a_change_of_the_wish_sends_the_difference_and_a_new_list_with_new_ids() -> None:
    ledger = ControlLedger(CATALOG)
    base = names(5)
    ledger.plan_batch(base)
    wish = (*base[:3], "newa@bookTicker", "newb@bookTicker")
    batch = ledger.plan_batch(wish)
    assert [(c.method, c.params) for c in batch[:-1]] == [
        (ControlMethod.SUBSCRIBE, ("newa@bookTicker", "newb@bookTicker")),
        (ControlMethod.UNSUBSCRIBE, (base[3], base[4])),
    ]
    assert batch[-1].method is ControlMethod.LIST_SUBSCRIPTIONS
    assert [c.request_id for c in batch] == [3, 4, 5]
    assert ledger.sent == set(wish)


def test_ids_are_unique_over_the_life_of_a_connection() -> None:
    ledger = ControlLedger(CATALOG)
    seen: list[int] = []
    for round_ in range(6):
        wish = names(3 + round_ * 40)
        seen.extend(control.request_id for control in ledger.plan_batch(wish))
    assert seen == sorted(set(seen))
    assert seen[0] == 1


def test_a_wish_the_catalog_refuses_changes_nothing() -> None:
    ledger = ControlLedger(CATALOG)
    ledger.plan_batch(names(3))
    before = (ledger.sent, ledger.pending, ledger.next_request_id)
    with pytest.raises(ValueError, match="name"):
        ledger.plan_batch((*names(3), "BTCUSDT@bookTicker"))  # upper case: acknowledged and silent
    with pytest.raises(ValueError, match="at most"):
        ledger.plan_batch(names(MAX_STREAMS_PER_CONNECTION + 1))
    assert (ledger.sent, ledger.pending, ledger.next_request_id) == before


def test_the_replies_come_in_order_and_the_list_must_echo_exactly_the_wish() -> None:
    ledger = ControlLedger(CATALOG)
    wish = names(60)
    ledger.plan_batch(wish)  # ids 1, 2 (subscribe) and 3 (list)
    assert ledger.on_reply(ack(1)).verdict is ReplyVerdict.ACKNOWLEDGED
    assert ledger.on_reply(ack(2)).verdict is ReplyVerdict.ACKNOWLEDGED
    assert not ledger.settled(wish)  # the list is still pending
    result = ledger.on_reply(listing(3, list(reversed(wish))))  # the order does not matter
    assert result.verdict is ReplyVerdict.LISTED
    assert result.failure is None
    assert ledger.settled(wish)
    assert not ledger.settled(names(61))


@pytest.mark.parametrize(
    ("echo", "text"),
    [
        (lambda wish: wish[:-1], "missing"),
        (lambda wish: (*wish, "extra@bookTicker"), "extra 1"),
        (lambda _wish: (), "listed 0"),
        (lambda wish: (*wish[:-1], "btcusdt@bogus"), "missing"),  # an invalid name is echoed too
    ],
)
def test_a_listing_that_differs_from_the_wish_fails_the_connection(echo: Any, text: str) -> None:
    ledger = ControlLedger(CATALOG)
    wish = names(5)
    ledger.plan_batch(wish)
    ledger.on_reply(ack(1))
    result = ledger.on_reply(listing(2, echo(wish)))
    assert result.verdict is ReplyVerdict.FAILED
    assert result.failure is not None
    assert result.failure.kind is LinkFailureKind.LIST_MISMATCH
    assert text in result.failure.detail


def test_an_error_reply_is_always_fatal_whatever_is_pending() -> None:
    ledger = ControlLedger(CATALOG)
    ledger.plan_batch(names(3))
    result = ledger.on_reply(error(1, code=4))
    assert result.verdict is ReplyVerdict.FAILED
    assert result.failure is not None
    assert result.failure.kind is LinkFailureKind.ERROR_REPLY
    assert "code 4" in result.failure.detail
    empty = ControlLedger(CATALOG).on_reply(error(None, code=2))
    assert empty.failure is not None
    assert empty.failure.kind is LinkFailureKind.ERROR_REPLY


@pytest.mark.parametrize(
    "reply",
    [
        ack(2),  # not the oldest pending id
        ack(None),  # a null id matches nothing
        ack(99),
        listing(1, ()),  # a listing answering a SUBSCRIBE
    ],
)
def test_a_reply_that_no_pending_request_explains_fails_the_connection(reply: ControlReply) -> None:
    ledger = ControlLedger(CATALOG)
    ledger.plan_batch(names(3))
    result = ledger.on_reply(reply)
    assert result.verdict is ReplyVerdict.FAILED
    assert result.failure is not None
    assert result.failure.kind is LinkFailureKind.CONTROL_MISMATCH


def test_an_acknowledgement_in_answer_to_a_list_and_a_reply_with_nothing_pending_fail() -> None:
    ledger = ControlLedger(CATALOG)
    ledger.plan_batch(names(3))
    ledger.on_reply(ack(1))
    wrong_shape = ledger.on_reply(ack(2))  # the pending request is LIST_SUBSCRIPTIONS
    assert wrong_shape.failure is not None
    assert wrong_shape.failure.kind is LinkFailureKind.CONTROL_MISMATCH
    unsolicited = ControlLedger(CATALOG).on_reply(ack(1))
    assert unsolicited.failure is not None
    assert unsolicited.failure.kind is LinkFailureKind.CONTROL_MISMATCH


def test_the_age_of_the_oldest_unanswered_message_counts_from_when_it_was_sent() -> None:
    ledger = ControlLedger(CATALOG)
    batch = ledger.plan_batch(names(60))
    assert ledger.oldest_pending_since() is None  # planned, not sent
    ledger.mark_sent(batch[0], 100)
    ledger.mark_sent(batch[1], 200)
    ledger.mark_sent(batch[2], 300)
    assert ledger.oldest_pending_since() == 100
    ledger.on_reply(ack(1))
    assert ledger.oldest_pending_since() == 200
    ledger.on_reply(ack(2))
    ledger.on_reply(listing(3, names(60)))
    assert ledger.oldest_pending_since() is None


def test_the_spacing_of_control_messages_is_a_quarter_of_a_second() -> None:
    assert CONTROL_SPACING_NS == NS_PER_S // CONTROL_FRAMES_PER_SECOND == 250_000_000


def test_the_wire_form_of_a_batch_is_what_the_exchange_expects() -> None:
    ledger = ControlLedger(CATALOG)
    batch = ledger.plan_batch(("!bookTicker", "btcusdt@bookTicker"))
    wire = [json.loads(encode_control(control)) for control in batch]
    assert wire == [
        {"method": "SUBSCRIBE", "params": ["!bookTicker", "btcusdt@bookTicker"], "id": 1},
        {"method": "LIST_SUBSCRIPTIONS", "id": 2},
    ]


# --- names come from the symbol, never from the pair (wire finding W5 of the chunk A review) ---


def test_no_stream_of_a_plan_is_named_after_a_pair_and_the_canary_is_a_symbol() -> None:
    """The catalog cannot tell a symbol from a pair: ``btcusd@markPrice@1s`` is a name it builds,
    the exchange acknowledges it and never sends a frame (pair-level mark streams are silent, five
    captures). Every name, and the canary of the COIN-M connections, is built from the symbol."""
    listing = captured_listing("dapi")
    pairs = {record.pair.lower() for record in listing.records}
    symbols = {ascii_lower(record.symbol) for record in listing.records}
    assert pairs & symbols == set()  # a COIN-M pair is never also a symbol: the test can tell
    plan_set = build([record.symbol for record in listing.records[:3]])
    named = {
        name.split("@", maxsplit=1)[0]
        for plan in plan_set.plans.values()
        for name in plan.streams
        if not name.startswith("!") and "@" in name
    }
    assert named
    assert named <= symbols | {
        ascii_lower(record.symbol) for record in captured_listing("fapi").records
    }
    assert named & pairs == set()
    for key in (DS_PUBLIC, DS_MARKET):
        canary_symbol = plan_set.plans[key].canary.split("@", maxsplit=1)[0]
        assert canary_symbol in symbols
        assert canary_symbol not in pairs
