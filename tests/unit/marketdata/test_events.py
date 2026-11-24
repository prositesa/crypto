"""Hub events and their subscriptions (Phase 3, task T13): filters, bounds, losses, counters.

A subscriber chooses the size of its queue and what a full queue does; the hub never waits for it.
These tests prove the filters (kinds and symbols), the validation of a subscription, the three loss
policies as the consumer sees them, the retirement of a closed subscription (its counters stay in
the totals) and the watcher that turns a changed snapshot into a TOP or a MARK event.
"""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.marketdata.support import make_policy, run_async
from trader.marketdata.events import (
    MAX_EVENT_QUEUE,
    MAX_SUBSCRIPTIONS,
    EventBroker,
    MarketEvent,
    MarketEventKind,
    SnapshotWatcher,
)
from trader.marketdata.feeds import (
    FeedClosedError,
    FeedEmptyError,
    FeedPolicy,
    PublishOutcome,
    sum_feed_counters,
)
from trader.marketdata.health import HubHealth, StoreCounters
from trader.marketdata.universe import UniverseChange, UniverseChangeKind
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import (
    DataState,
    GlobalState,
    aggregate_global,
    excluded_verdict,
)
from trader_domain.trade_display import TradeDisplayChange, TradeDisplayKind

NOW = 5 * NS_PER_S
KINDS = tuple(MarketEventKind)


def snapshot(symbol: str = "BTCUSDT", **parts: Any) -> SymbolSnapshot:
    return SymbolSnapshot(record=make_record(symbol=symbol, pair=symbol), **parts)


def verdict_event(symbol: str = "BTCUSDT") -> MarketEvent:
    return MarketEvent(
        kind=MarketEventKind.VERDICT,
        as_of_mono_ns=NOW,
        symbol=symbol,
        verdict=excluded_verdict(symbol, NOW),
    )


def top_event(symbol: str = "BTCUSDT") -> MarketEvent:
    return MarketEvent(
        kind=MarketEventKind.TOP, as_of_mono_ns=NOW, symbol=symbol, snapshot=snapshot(symbol)
    )


def global_event() -> MarketEvent:
    return MarketEvent(
        kind=MarketEventKind.GLOBAL,
        as_of_mono_ns=NOW,
        global_verdict=aggregate_global([], [], None, NOW),
    )


def universe_event(symbol: str = "BTCUSDT") -> MarketEvent:
    change = UniverseChange(
        kind=UniverseChangeKind.ADDED,
        venue=ContractVenue.USD_M,
        symbol=symbol,
        old=None,
        new="TRADING",
        at_mono_ns=NOW,
        was_watched=False,
    )
    return MarketEvent(
        kind=MarketEventKind.UNIVERSE, as_of_mono_ns=NOW, symbol=symbol, change=change
    )


def health_event() -> MarketEvent:
    health = HubHealth(
        as_of_mono_ns=NOW,
        connections=(),
        counters=StoreCounters(),
        resyncs=(),
        feeds=sum_feed_counters(()),
        rest_pool=None,
        lag=None,
        loop_lag=None,
    )
    return MarketEvent(kind=MarketEventKind.HEALTH, as_of_mono_ns=NOW, health=health)


def invalidated_event(detail: str = "resume") -> MarketEvent:
    return MarketEvent(kind=MarketEventKind.INVALIDATED, as_of_mono_ns=NOW, detail=detail)


def display_event(symbol: str = "BTCUSDT") -> MarketEvent:
    return MarketEvent(
        kind=MarketEventKind.DISPLAY,
        as_of_mono_ns=NOW,
        symbol=symbol,
        display=TradeDisplayChange(symbol=symbol, kind=TradeDisplayKind.SNAPSHOT),
    )


EVENT_MAKERS: dict[MarketEventKind, Callable[[], MarketEvent]] = {
    MarketEventKind.TOP: top_event,
    MarketEventKind.MARK: lambda: replace(top_event(), kind=MarketEventKind.MARK),
    MarketEventKind.VERDICT: verdict_event,
    MarketEventKind.GLOBAL: global_event,
    MarketEventKind.UNIVERSE: universe_event,
    MarketEventKind.INVALIDATED: invalidated_event,
    MarketEventKind.HEALTH: health_event,
    MarketEventKind.DISPLAY: display_event,
}


# --- the event itself --------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_every_kind_has_a_well_formed_event(kind: MarketEventKind) -> None:
    event = EVENT_MAKERS[kind]()
    assert event.kind is kind
    assert (event.symbol is not None) == (
        kind
        in {
            MarketEventKind.TOP,
            MarketEventKind.MARK,
            MarketEventKind.VERDICT,
            MarketEventKind.UNIVERSE,
            MarketEventKind.DISPLAY,
        }
    )


def test_an_event_without_the_payload_of_its_kind_is_refused() -> None:
    with pytest.raises(ValueError, match="payload"):
        MarketEvent(kind=MarketEventKind.VERDICT, as_of_mono_ns=NOW, symbol="BTCUSDT")
    with pytest.raises(ValueError, match="payload"):
        MarketEvent(kind=MarketEventKind.GLOBAL, as_of_mono_ns=NOW)


def test_an_event_with_the_payload_of_another_kind_is_refused() -> None:
    with pytest.raises(ValueError, match="payload"):
        MarketEvent(
            kind=MarketEventKind.TOP,
            as_of_mono_ns=NOW,
            symbol="BTCUSDT",
            snapshot=snapshot(),
            verdict=excluded_verdict("BTCUSDT", NOW),
        )
    with pytest.raises(ValueError, match="payload"):
        MarketEvent(
            kind=MarketEventKind.GLOBAL,
            as_of_mono_ns=NOW,
            global_verdict=aggregate_global([], [], None, NOW),
            detail="",
            snapshot=snapshot(),
        )


def test_a_symbol_is_set_exactly_for_the_symbol_events() -> None:
    with pytest.raises(ValueError, match="symbol"):
        MarketEvent(kind=MarketEventKind.TOP, as_of_mono_ns=NOW, symbol=None, snapshot=snapshot())
    with pytest.raises(ValueError, match="symbol"):
        MarketEvent(
            kind=MarketEventKind.GLOBAL,
            as_of_mono_ns=NOW,
            symbol="BTCUSDT",
            global_verdict=aggregate_global([], [], None, NOW),
        )


@pytest.mark.parametrize("detail", ["", "x\ny", "a" * 97])
def test_an_invalidated_event_names_a_short_printable_reason(detail: str) -> None:
    with pytest.raises(ValueError, match=r"reason|printable"):
        MarketEvent(kind=MarketEventKind.INVALIDATED, as_of_mono_ns=NOW, detail=detail)


def test_the_longest_reason_is_accepted() -> None:
    assert invalidated_event("a" * 96).detail == "a" * 96


@pytest.mark.parametrize("moment", [-1, 1.5, True])
def test_a_moment_is_a_non_negative_int(moment: Any) -> None:
    with pytest.raises(ValueError, match="as_of_mono_ns"):
        MarketEvent(kind=MarketEventKind.INVALIDATED, as_of_mono_ns=moment, detail="x")


# --- subscribing -------------------------------------------------------------------------------


def subscribe(broker: EventBroker, **overrides: Any) -> Any:
    arguments: dict[str, Any] = {
        "kinds": KINDS,
        "symbols": None,
        "maxlen": 10,
        "policy": FeedPolicy.DROP_OLDEST_COUNTED,
    }
    arguments.update(overrides)
    return broker.subscribe(**arguments)


@pytest.mark.parametrize(
    "overrides",
    [
        {"kinds": ()},
        {"kinds": ("TOP",)},
        {"symbols": ()},
        {"symbols": ("",)},
        {"maxlen": 0},
        {"maxlen": MAX_EVENT_QUEUE + 1},
        {"maxlen": True},
        {"maxlen": 2.0},
    ],
)
def test_a_bad_subscription_is_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"kinds|symbols|maxlen"):
        subscribe(EventBroker(), **overrides)


def test_the_largest_queue_is_accepted() -> None:
    assert subscribe(EventBroker(), maxlen=MAX_EVENT_QUEUE) is not None


def test_the_number_of_subscriptions_is_bounded() -> None:
    broker = EventBroker(max_subscriptions=2)
    first = subscribe(broker)
    subscribe(broker)
    with pytest.raises(ValueError, match="too many"):
        subscribe(broker)
    first.close()
    assert subscribe(broker) is not None  # a closed subscription makes room


def test_the_default_bound_is_64_subscriptions() -> None:
    assert MAX_SUBSCRIPTIONS == 64
    broker = EventBroker()
    for _ in range(64):
        subscribe(broker)
    assert broker.subscriptions == 64
    with pytest.raises(ValueError, match="too many"):
        subscribe(broker)


def test_a_broker_holds_at_least_one_subscription() -> None:
    with pytest.raises(ValueError, match="max_subscriptions"):
        EventBroker(max_subscriptions=0)


# --- filtering ---------------------------------------------------------------------------------


def test_a_subscription_receives_only_the_kinds_it_asked_for() -> None:
    broker = EventBroker()
    tops = subscribe(broker, kinds=[MarketEventKind.TOP])
    both = subscribe(broker, kinds=[MarketEventKind.TOP, MarketEventKind.VERDICT])
    assert broker.publish(top_event()) == 2
    assert broker.publish(verdict_event()) == 1
    assert [tops.pending, both.pending] == [1, 2]
    assert tops.get_nowait().kind is MarketEventKind.TOP


def test_a_symbol_filter_passes_the_events_of_its_symbols_and_the_events_without_one() -> None:
    broker = EventBroker()
    btc = subscribe(broker, symbols=["BTCUSDT"])
    assert broker.publish(top_event("ETHUSDT")) == 0
    assert broker.publish(top_event("BTCUSDT")) == 1
    assert broker.publish(global_event()) == 1  # a global event has no symbol: not filtered
    assert btc.pending == 2


def test_the_broker_knows_which_kinds_somebody_wants() -> None:
    broker = EventBroker()
    assert not broker.wants_kind(MarketEventKind.TOP)
    subscription = subscribe(broker, kinds=[MarketEventKind.TOP])
    assert broker.wants_kind(MarketEventKind.TOP)
    assert not broker.wants_kind(MarketEventKind.MARK)
    subscription.close()
    assert not broker.wants_kind(MarketEventKind.TOP)


def test_publish_all_counts_the_offers() -> None:
    broker = EventBroker()
    subscribe(broker)
    assert broker.publish_all([top_event(), verdict_event(), global_event()]) == 3
    assert broker.published == 3


# --- the three policies as the consumer sees them ----------------------------------------------


def test_conflation_keeps_the_newest_event_of_a_kind_and_symbol() -> None:
    broker = EventBroker()
    sub = subscribe(broker, policy=FeedPolicy.CONFLATE_BY_KEY)
    for _ in range(5):
        sub.deliver(top_event("BTCUSDT"))
    sub.deliver(top_event("ETHUSDT"))
    assert sub.pending == 2
    assert sub.counters.conflated == 4


def test_drop_oldest_keeps_the_newest_events_and_counts_the_loss() -> None:
    broker = EventBroker()
    sub = subscribe(broker, maxlen=3, policy=FeedPolicy.DROP_OLDEST_COUNTED)
    for index in range(5):
        broker.publish(replace(invalidated_event(), detail=f"n{index}"))
    assert [sub.get_nowait().detail for _ in range(3)] == ["n2", "n3", "n4"]
    assert sub.counters.dropped == 2


def test_never_drop_refuses_the_new_event_and_marks_the_series() -> None:
    broker = EventBroker()
    sub = subscribe(broker, maxlen=1, policy=FeedPolicy.NEVER_DROP_MARK_INCOMPLETE)
    assert sub.deliver(top_event("BTCUSDT")) is PublishOutcome.QUEUED
    assert sub.deliver(top_event("ETHUSDT")) is PublishOutcome.REJECTED_INCOMPLETE
    assert sub.counters.rejected == 1
    assert sub.pending == 1


# --- closing and the totals --------------------------------------------------------------------


def test_close_releases_the_subscription_but_pending_events_stay_gettable() -> None:
    broker = EventBroker()
    sub = subscribe(broker)
    broker.publish(top_event())
    sub.close()
    assert sub.closed
    assert broker.subscriptions == 0
    assert sub.get_nowait().kind is MarketEventKind.TOP
    with pytest.raises(FeedEmptyError):
        sub.get_nowait()
    assert broker.publish(top_event()) == 0  # nobody left


def test_a_closed_feed_ends_a_waiting_consumer_after_the_last_event() -> None:
    broker = EventBroker()
    sub = subscribe(broker)

    async def main() -> None:
        broker.publish(top_event())
        assert (await sub.get()).kind is MarketEventKind.TOP
        waiter = asyncio.create_task(sub.get())
        await asyncio.sleep(0)
        sub.close()
        with pytest.raises(FeedClosedError):
            await waiter

    run_async(main())


def test_the_totals_keep_the_counters_of_closed_subscriptions() -> None:
    broker = EventBroker()
    first = subscribe(broker, maxlen=1)
    second = subscribe(broker, maxlen=1)
    for _ in range(3):
        broker.publish(top_event())
    lost_open = broker.counters().dropped
    first.close()
    assert broker.counters().dropped == lost_open
    second.close()
    totals = broker.counters()
    assert totals.published == 6
    assert totals.dropped == 4


def test_release_all_closes_every_subscription() -> None:
    broker = EventBroker()
    subs = [subscribe(broker) for _ in range(3)]
    broker.release_all()
    assert all(item.closed for item in subs)
    assert broker.subscriptions == 0


def test_a_subscription_reports_what_it_was_asked_for() -> None:
    sub = subscribe(EventBroker(), kinds=[MarketEventKind.MARK], symbols=["ETHUSDT"])
    assert sub.kinds == frozenset({MarketEventKind.MARK})
    assert sub.symbols == frozenset({"ETHUSDT"})


# --- the snapshot watcher ----------------------------------------------------------------------


def with_top(symbol: str, update_id: int) -> SymbolSnapshot:
    top = book_top(symbol=symbol, update_id=update_id)
    return snapshot(symbol, top=top, top_received_mono_ns=1)


def test_the_watcher_reports_a_top_once_and_again_only_when_it_changes() -> None:
    watcher = SnapshotWatcher()
    first = with_top("BTCUSDT", 1)
    events = watcher.look([first], NOW, tops=True, marks=True)
    assert [(e.kind, e.symbol) for e in events] == [(MarketEventKind.TOP, "BTCUSDT")]
    assert watcher.look([first], NOW, tops=True, marks=True) == []
    second = with_top("BTCUSDT", 2)
    assert len(watcher.look([second], NOW, tops=True, marks=True)) == 1


def test_the_watcher_reports_marks_and_ignores_the_kinds_nobody_wants() -> None:
    watcher = SnapshotWatcher()
    marked = snapshot(mark=mark_tick(), mark_received_mono_ns=1)
    assert watcher.look([marked], NOW, tops=True, marks=False) == []
    events = watcher.look([marked], NOW, tops=False, marks=True)
    assert [e.kind for e in events] == [MarketEventKind.MARK]


def test_the_watcher_skips_a_symbol_without_data_and_forgets_on_request() -> None:
    watcher = SnapshotWatcher()
    assert watcher.look([snapshot()], NOW, tops=True, marks=True) == []
    seen = with_top("BTCUSDT", 1)
    watcher.look([seen], NOW, tops=True, marks=True)
    watcher.forget(["BTCUSDT"])
    assert len(watcher.look([seen], NOW, tops=True, marks=True)) == 1


def test_the_watcher_makes_events_that_carry_the_snapshot() -> None:
    watcher = SnapshotWatcher()
    item = with_top("BTCUSDT", 1)
    (event,) = watcher.look([item], NOW, tops=True, marks=False)
    assert event.snapshot is item
    assert event.as_of_mono_ns == NOW


def test_default_policy_objects_are_usable_in_the_tests() -> None:
    assert make_policy().clear_hold_s > 0
    assert DataState.FRESH.rank == 0
    assert GlobalState.OK.rank == 0
