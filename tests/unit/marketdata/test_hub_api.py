"""The public API of the hub (Phase 3, task T13): events, depth snapshots, health, invalidation.

What Phase 4 and the commands call: ``subscribe_events``, ``depth_snapshot``, ``invalidate_all``,
``health``, ``diagnostics`` and the universe changes that reach a subscriber. Whole-hub scenarios on
fakes with virtual time.
"""

import asyncio
from collections.abc import Awaitable, Callable
from decimal import Decimal
from itertools import pairwise
from typing import Any

import pytest

from tests.unit.marketdata.hubkit import FSTREAM_MARKET, FSTREAM_PUBLIC
from tests.unit.marketdata.hubrig import SMALL_UNIVERSE, HubRig, drive, dumps, make_hub, run_hub
from trader.marketdata.events import EventSubscription, MarketEvent, MarketEventKind
from trader.marketdata.feeds import FeedEmptyError, FeedPolicy
from trader.marketdata.health import RestPoolHealth
from trader.marketdata.link import HealthFlag
from trader.marketdata.session import (
    RESUBSCRIBE_MIN_INTERVAL_NS,
    RESUBSCRIBE_PAUSE_NS,
    DepthRead,
)
from trader.marketdata.state import Receipt
from trader.marketdata.universe import UniverseChangeKind
from trader_domain.candles import Timeframe, last_closed_open_ms
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import Listing
from trader_domain.market_ports import KlineEvent, MarketRestError, MarketRestFault
from trader_domain.market_quality import (
    BarLookup,
    DataState,
    GlobalState,
    InputKind,
    LinkPhase,
    SeriesFacts,
)
from trader_domain.stream_seam import ControlMethod

S = NS_PER_S
BTC = "BTCUSDT"
TSLA = "TSLAUSDT"


def run(rig: HubRig, scenario: Callable[[], Awaitable[None]]) -> None:
    run_hub(rig, scenario)


def drain(subscription: EventSubscription) -> list[MarketEvent]:
    found: list[MarketEvent] = []
    while True:
        try:
            found.append(subscription.get_nowait())
        except FeedEmptyError:
            return found


def everything(rig: HubRig, maxlen: int = 100_000) -> EventSubscription:
    ordinary = (
        MarketEventKind.TOP,
        MarketEventKind.MARK,
        MarketEventKind.VERDICT,
        MarketEventKind.GLOBAL,
        MarketEventKind.UNIVERSE,
        MarketEventKind.INVALIDATED,
        MarketEventKind.HEALTH,
        MarketEventKind.DISPLAY,
    )
    return rig.hub.subscribe_events(ordinary, None, maxlen, FeedPolicy.DROP_OLDEST_COUNTED)


# --- events ------------------------------------------------------------------------------------


def test_a_subscriber_hears_verdicts_the_global_state_prices_marks_and_health() -> None:
    rig = make_hub()

    async def main() -> None:
        subscription = everything(rig)
        await rig.hold(15)
        events = drain(subscription)
        kinds = {event.kind for event in events}
        assert {
            MarketEventKind.VERDICT,
            MarketEventKind.GLOBAL,
            MarketEventKind.TOP,
            MarketEventKind.MARK,
            MarketEventKind.HEALTH,
        } <= kinds
        verdict = next(e for e in events if e.kind is MarketEventKind.VERDICT and e.symbol == BTC)
        assert verdict.verdict is not None
        assert verdict.verdict.symbol == BTC
        top = next(e for e in events if e.kind is MarketEventKind.TOP and e.symbol == BTC)
        assert top.snapshot is not None
        assert top.snapshot.top is not None
        mark = next(e for e in events if e.kind is MarketEventKind.MARK and e.symbol == BTC)
        assert mark.snapshot is not None
        assert mark.snapshot.mark is not None
        health = next(e for e in events if e.kind is MarketEventKind.HEALTH)
        assert health.health is not None
        assert len(health.health.connections) == 4

    run(rig, main)


def test_a_verdict_event_is_sent_when_the_state_or_the_gate_changes_and_not_otherwise() -> None:
    rig = make_hub()

    async def main() -> None:
        subscription = rig.hub.subscribe_events(
            [MarketEventKind.VERDICT], [BTC], 1000, FeedPolicy.DROP_OLDEST_COUNTED
        )
        await rig.hold(15)
        first = drain(subscription)
        assert first
        assert all(event.symbol == BTC for event in first)  # the symbol filter
        assert first[-1].verdict is not None
        assert first[-1].verdict.gate_open
        await rig.hold(30)  # steady: nothing changes
        assert drain(subscription) == []

    run(rig, main)


def test_a_slow_subscriber_loses_events_by_its_own_policy_and_the_hub_goes_on() -> None:
    rig = make_hub()

    async def main() -> None:
        slow = rig.hub.subscribe_events(
            [MarketEventKind.TOP, MarketEventKind.MARK], None, 3, FeedPolicy.DROP_OLDEST_COUNTED
        )
        await rig.hold(30)  # nobody reads
        assert slow.pending == 3
        assert slow.counters.dropped > 0
        assert rig.hub.health().feeds.dropped == slow.counters.dropped
        assert rig.hub.diagnostics().publisher_passes >= 29

    run(rig, main)


def test_a_conflating_subscriber_holds_the_newest_event_of_each_symbol() -> None:
    rig = make_hub()

    async def main() -> None:
        subscription = rig.hub.subscribe_events(
            [MarketEventKind.MARK], None, 1000, FeedPolicy.CONFLATE_BY_KEY
        )
        await rig.hold(10)
        pending = subscription.pending
        assert pending <= len(rig.hub.view.symbols(None))  # one per symbol, however long it waited
        assert subscription.counters.conflated > 0

    run(rig, main)


def test_end_subscriptions_closes_them_all() -> None:
    rig = make_hub()

    async def main() -> None:
        first, second = everything(rig), everything(rig)
        await rig.hold(3)
        rig.hub.end_subscriptions()
        assert first.closed
        assert second.closed

    run(rig, main)


def test_a_bad_subscription_is_refused() -> None:
    rig = make_hub()
    with pytest.raises(ValueError, match="kinds"):
        rig.hub.subscribe_events([], None, 10, FeedPolicy.DROP_OLDEST_COUNTED)


def test_a_new_symbol_a_removed_one_and_a_rollover_reach_the_subscriber_and_the_streams() -> None:
    rig = make_hub()
    usd = rig.rest.listings[ContractVenue.USD_M]
    eth = rig.record("ETHUSDT")
    quarter_next = rig.record("BTCUSDT_270326")

    async def main() -> None:
        subscription = rig.hub.subscribe_events(
            [MarketEventKind.UNIVERSE], None, 1000, FeedPolicy.DROP_OLDEST_COUNTED
        )
        await rig.hold(15)
        assert "BTCUSDT_261225" in rig.hub.watched
        assert drain(subscription) == []  # the baseline reading produces no change
        records = [r for r in usd.records if r.symbol not in ("BTCUSDT_261225", "BTCUSDT_270326")]
        records.append(quarter_next.model_copy(update={"contract_type_raw": "CURRENT_QUARTER"}))
        records.append(eth.model_copy(update={"symbol": "NEWUSDT", "pair": "NEWUSDT"}))
        rig.rest.listings[ContractVenue.USD_M] = Listing(
            venue=ContractVenue.USD_M,
            records=tuple(records),
            fetched_utc_ns=rig.clock.now_utc_ns(),
        )
        peer = rig.peers(FSTREAM_PUBLIC)[0]
        before = len(peer.controls)
        await rig.hold(310)  # the listing is read again after data.exchange_info.refresh_s
        changes = {
            (e.symbol, e.change.kind): e.change for e in drain(subscription) if e.change is not None
        }
        assert ("NEWUSDT", UniverseChangeKind.ADDED) in changes
        removed = changes[("BTCUSDT_261225", UniverseChangeKind.REMOVED)]
        assert removed.was_watched
        assert ("BTCUSDT_270326", UniverseChangeKind.RELABELED) in changes
        # the rollover: the dead contract is unwatched, the new current quarter is watched
        assert "BTCUSDT_261225" not in rig.hub.watched
        assert "BTCUSDT_270326" in rig.hub.watched
        assert rig.hub.view.symbol("BTCUSDT_261225") is None
        controls = peer.controls[before:]
        unsubscribed = [c for c in controls if c.method is ControlMethod.UNSUBSCRIBE]
        subscribed = [c for c in controls if c.method is ControlMethod.SUBSCRIBE]
        assert any("btcusdt_261225@depth@100ms" in c.params for c in unsubscribed)
        assert any("btcusdt_270326@depth@100ms" in c.params for c in subscribed)
        assert rig.hub.view.symbol("NEWUSDT") is not None

    run(rig, main)


def test_the_proofs_of_a_symbol_that_left_the_listing_are_dropped_at_once() -> None:
    rig = make_hub()
    usd = rig.rest.listings[ContractVenue.USD_M]

    async def main() -> None:
        await rig.hold(15)
        tracked = rig.hub.diagnostics().reconcile_tracked
        assert tracked >= 10  # every TRADING symbol of the small universe
        # the exchange goes on answering for it until the hub has read the listing
        extra = rig.rest.row("BTCUSDT_261225", rig.rest.default_id)
        rig.rest.listings[ContractVenue.USD_M] = Listing(
            venue=ContractVenue.USD_M,
            records=tuple(r for r in usd.records if r.symbol != "BTCUSDT_261225"),
            fetched_utc_ns=rig.clock.now_utc_ns(),
        )
        rig.rest.extra_tops[ContractVenue.USD_M].append(extra)
        await rig.hold(310)  # read again after data.exchange_info.refresh_s; a proof lives 180 s
        assert rig.hub.view.symbol("BTCUSDT_261225") is None
        # the row of the removed symbol (read at most a minute before the listing) is gone with it
        assert rig.hub.diagnostics().reconcile_tracked == tracked - 1

    run(rig, main)


# --- depth snapshots ---------------------------------------------------------------------------


def test_a_depth_snapshot_is_read_through_the_shared_pacing_and_carries_its_age() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(10)
        read = await drive(rig.driver, rig.hub.depth_snapshot(TSLA, 100), 2)
        assert isinstance(read, DepthRead)
        assert read.symbol == TSLA
        assert read.limit == 100
        assert read.snapshot.requested_limit == 100
        assert read.snapshot.bids[0][0] > Decimal(0)
        assert read.age_ns(read.taken_mono_ns) == 0
        assert read.age_ns(read.taken_mono_ns + 3 * S) == 3 * S
        assert read.age_ns(read.taken_mono_ns - S) == 0  # never negative
        calls = [c.argument for c in rig.rest.calls_of("depth") if c.argument[1] == TSLA]
        assert calls == [(ContractVenue.USD_M, TSLA, 100)]
        assert rig.hub.diagnostics().scheduler.completed >= 1

    run(rig, main)


def test_depth_snapshots_never_run_more_than_two_at_a_time_and_start_250_ms_apart() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(10)
        starts_before = len(rig.rest.calls_of("depth"))
        tasks = [
            asyncio.ensure_future(rig.hub.depth_snapshot(symbol, 20))
            for symbol in (
                "TSLAUSDT",
                "NVDAUSDT",
                "BTCUSDT_270326",
                "ETHUSDT_270326",
                "LGELECTRONICSUSDT",
            )
        ]
        await rig.driver.seconds(5)
        reads = await asyncio.gather(*tasks)
        assert len(reads) == 5
        assert rig.rest.depth_high_water <= 2
        mine = rig.rest.calls_of("depth")[starts_before:]
        times = sorted(c.at_mono_ns for c in mine if c.argument[2] == 20)
        assert len(times) == 5
        assert all(later - earlier >= S // 4 for earlier, later in pairwise(times))

    run(rig, main)


def test_a_refusal_of_the_budget_is_raised_with_its_wait_and_holds_the_other_reads_back() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(10)
        rig.rest.failures["depth"] = [
            MarketRestError(MarketRestFault.BUDGET_REFUSED, "pool", retry_after_ns=7 * S)
        ]
        with pytest.raises(MarketRestError) as caught:
            await drive(rig.driver, rig.hub.depth_snapshot(TSLA, 100), 1)
        assert caught.value.fault is MarketRestFault.BUDGET_REFUSED
        assert caught.value.retry_after_ns == 7 * S
        refused_at = rig.clock.monotonic_ns()
        assert rig.hub.diagnostics().scheduler.refused == 1
        # the next read waits for the refusal to expire (seven seconds from the refusal)

        task = asyncio.ensure_future(rig.hub.depth_snapshot("NVDAUSDT", 100))
        await rig.driver.seconds(3)
        assert not task.done()
        await rig.driver.seconds(8)
        await task
        starts = [c.at_mono_ns for c in rig.rest.calls_of("depth") if c.argument[1] == "NVDAUSDT"]
        assert starts
        assert starts[-1] >= refused_at - S + 6 * S

    run(rig, main)


@pytest.mark.parametrize(
    ("symbol", "limit"),
    [("NOSUCHUSDT", 100), ("OMGUSDT", 100), (BTC, 250), (BTC, 0), (BTC, 5000)],
)
def test_a_depth_snapshot_of_an_unknown_symbol_or_a_bad_limit_is_refused_before_any_read(
    symbol: str, limit: int
) -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(5)
        with pytest.raises(ValueError, match=r"limit|TRADING"):
            await drive(rig.driver, rig.hub.depth_snapshot(symbol, limit), 2)
        asked = [c for c in rig.rest.calls_of("depth") if c.argument[1:] == (symbol, limit)]
        assert asked == []  # the book snapshots of the hub are of other symbols

    run(rig, main)


# --- health and diagnostics --------------------------------------------------------------------


def test_the_health_shows_the_pipes_the_counters_and_the_lag() -> None:
    pool = RestPoolHealth(
        used_estimate=120,
        limit_per_minute=1200,
        cap_non_protect=1000,
        own_in_window=100,
        banned=False,
        throttled=False,
    )
    rig = make_hub(rest_pool=lambda: pool)

    async def main() -> None:
        await rig.hold(20)
        health = rig.hub.health()
        assert sorted(item.connection_id for item in health.connections) == [
            "dstream/market",
            "dstream/public",
            "fstream/market",
            "fstream/public",
        ]
        assert all(item.state is LinkPhase.LIVE for item in health.connections)
        assert all(item.frames > 0 and item.sequence_gaps == 0 for item in health.connections)
        assert health.counters.marks_applied > 0
        assert health.counters.tops_applied > 0
        assert health.ghost_rows == 0
        assert health.lag is not None
        assert health.lag.n >= 5
        assert health.loop_lag is not None
        assert health.rest_pool is pool
        assert health.rest_pool.fraction_used == pytest.approx(0.1)
        assert health.as_of_mono_ns == rig.clock.monotonic_ns()

    run(rig, main)


def test_the_health_before_any_data_has_no_lag_and_no_pool() -> None:
    rig = make_hub()
    health = rig.hub.health()
    assert health.connections == ()
    assert health.lag is None
    assert health.loop_lag is None
    assert health.rest_pool is None


def test_the_diagnostics_count_what_every_part_did() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(70)
        d = rig.hub.diagnostics()
        assert len(d.links) == 4
        assert len(d.books) == 6
        assert d.reconcile.passes >= 4  # two hosts, at the start and a minute later
        assert d.clock.rounds >= 1
        assert d.universe.listings == 2
        assert d.schedule.reads == 1
        assert d.sync.builds_completed >= 6
        assert d.publisher_passes >= 69
        assert set(d.watched) == {
            "BTCUSDT",
            "ETHUSDT",
            "XAUUSDT",
            "BTCUSDT_261225",
            "BTCUSD_PERP",
            "BTCUSDC",
        }
        assert d.paused == ()
        assert d.flags == frozenset()
        assert (d.crash_count, d.leaked_tasks, d.resumes) == (0, 0, 0)
        assert d.clock_estimate.offset_ns is not None

    run(rig, main)


def test_a_job_that_crashes_is_counted_flagged_and_restarted() -> None:
    rig = make_hub()

    original = rig.rest.fetch_listing
    state = {"broken": True}

    async def listing(venue: ContractVenue) -> Any:
        if state["broken"]:
            raise RuntimeError("a bug in the REST port")
        return await original(venue)

    rig.rest.fetch_listing = listing  # type: ignore[method-assign]

    async def main() -> None:
        await rig.hold(12)
        d = rig.hub.diagnostics()
        assert d.crash_count >= 2
        assert d.job_restarts.get("universe", 0) >= 1
        assert HealthFlag.TASK_CRASHED in d.flags
        assert any("universe: RuntimeError" in sample for sample in d.crash_samples)
        state["broken"] = False
        await rig.hold(20)
        assert rig.hub.listing(ContractVenue.USD_M) is not None  # the job came back by itself
        assert rig.hub.view.verdict(BTC).state in (DataState.FRESH, DataState.UNKNOWN)

    run(rig, main)


# --- invalidation ------------------------------------------------------------------------------


def test_invalidate_all_makes_every_symbol_unknown_and_the_feed_is_proven_again() -> None:
    rig = make_hub()

    async def main() -> None:
        subscription = rig.hub.subscribe_events(
            [MarketEventKind.INVALIDATED], None, 10, FeedPolicy.DROP_OLDEST_COUNTED
        )
        await rig.hold(20)
        assert rig.hub.view.verdict(BTC).gate_open
        proofs = rig.hub.diagnostics().reconcile.passes
        count = rig.hub.invalidate_all("the user resumed the PC")
        assert count == len(SMALL_UNIVERSE)
        verdict = rig.hub.view.verdict(BTC)  # at once, before the next pass
        assert verdict.state is DataState.UNKNOWN
        assert not verdict.gate_open
        (event,) = drain(subscription)
        assert event.detail == "the user resumed the PC"
        assert rig.hub._reconciler.proofs(BTC) == ()
        assert rig.hub.diagnostics().clock.invalidations == 1
        assert rig.hub.diagnostics().sync.books_restarted == 6
        await rig.hold(3)
        resume = next(i for i in rig.hub.view.global_verdict().inputs if i.kind is InputKind.RESUME)
        assert resume.state is DataState.UNKNOWN
        await rig.hold(90)
        assert rig.hub.diagnostics().reconcile.passes >= proofs + 2  # new proofs were read
        resume = next(i for i in rig.hub.view.global_verdict().inputs if i.kind is InputKind.RESUME)
        assert resume.state is DataState.FRESH
        assert rig.hub.view.global_verdict().state is GlobalState.OK
        assert rig.hub.view.verdict(BTC).gate_open

    run(rig, main)


def test_invalidate_all_needs_a_reason() -> None:
    rig = make_hub()
    root = rig.owned_clock.repository._capture_root()
    epoch = rig.hub._store.epoch
    with pytest.raises(ValueError, match="reason"):
        rig.hub.invalidate_all("  ")
    assert rig.owned_clock.repository._capture_root() is root
    assert rig.hub._store.epoch == epoch
    assert rig.hub.diagnostics().clock.invalidations == 0


def test_invalidate_all_before_the_start_does_no_harm() -> None:
    rig = make_hub()
    assert rig.hub.invalidate_all("before the start") == 0


def test_public_invalidation_publishes_clock_before_a_throwing_book_restart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = make_hub()
    error = RuntimeError("synthetic book restart failure")

    async def main() -> None:
        await rig.hold(15)
        assert rig.owned_clock.service.estimate().usable_for_signing
        before = rig.owned_clock.repository._capture_root()

        def fail() -> None:
            raise error

        with monkeypatch.context() as patch:
            patch.setattr(rig.hub._sync, "restart_books", fail)
            with pytest.raises(RuntimeError) as caught:
                rig.hub.invalidate_all("real valid reason")
            assert caught.value is error
        after = rig.owned_clock.repository._capture_root()
        assert after is not before
        assert after.books is before.books
        assert after.receipts is before.receipts
        assert rig.owned_clock.owner.capture().snapshot.invalidated
        assert rig.owned_clock.owner.capture().snapshot.samples == ()
        assert rig.hub.diagnostics().clock.invalidations == 1

    run(rig, main)


def test_changed_epoch_maintenance_publishes_clock_before_a_throwing_proof_mirror(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = make_hub()
    error = RuntimeError("synthetic proof reset failure")

    async def main() -> None:
        await rig.hold(15)
        assert rig.owned_clock.service.estimate().usable_for_signing
        before = rig.owned_clock.repository._capture_root()
        rig.hub._store.invalidate_all("actual changed epoch")

        def fail() -> None:
            raise error

        with monkeypatch.context() as patch:
            patch.setattr(rig.hub._reconciler, "reset", fail)
            with pytest.raises(RuntimeError) as caught:
                rig.hub._maintain(rig.clock.monotonic_ns())
            assert caught.value is error
        after = rig.owned_clock.repository._capture_root()
        assert after is not before
        assert after.books is before.books
        assert after.records is before.records
        assert rig.owned_clock.owner.capture().snapshot.invalidated
        assert rig.hub.diagnostics().clock.invalidations == 1

    run(rig, main)


# --- the extension points of the candle keeper --------------------------------------------------


class Bars:
    """A candle keeper that holds fresh closed bars of the decision frames for some symbols."""

    def __init__(self, rig: HubRig, symbols: tuple[str, ...]) -> None:
        self._rig = rig
        self._symbols = symbols

    def series_facts(self, symbol: str) -> list[SeriesFacts] | None:
        if symbol not in self._symbols:
            return None
        return [
            SeriesFacts(
                timeframe=frame,
                latest_closed_open_ms=last_closed_open_ms(self._rig.now_ms, frame, 0),
                lookup=BarLookup.NOT_ASKED,
                hole_since_mono_ns=None,
                rest_mismatch=False,
            )
            for frame in (Timeframe.M15, Timeframe.H1, Timeframe.H4)
        ]


def test_a_candle_source_set_after_the_construction_makes_the_bars_of_its_symbols_critical() -> (
    None
):
    rig = make_hub()

    async def main() -> None:
        await rig.hold(15)
        kinds = {item.kind for item in rig.hub.view.verdict(BTC).inputs}
        assert InputKind.CANDLES not in kinds
        rig.hub.set_candle_source(Bars(rig, (BTC,)))
        await rig.hold(3)
        assert InputKind.CANDLES in {item.kind for item in rig.hub.view.verdict(BTC).inputs}
        assert InputKind.CANDLES not in {
            item.kind for item in rig.hub.view.verdict("ETHUSDT").inputs
        }
        rig.hub.set_candle_source(None)
        await rig.hold(3)
        assert InputKind.CANDLES not in {item.kind for item in rig.hub.view.verdict(BTC).inputs}

    run(rig, main)


def test_the_kline_handler_of_the_store_is_reachable_through_the_hub() -> None:
    rig = make_hub()
    seen: list[str] = []

    def handler(event: KlineEvent, receipt: Receipt) -> None:
        del receipt
        seen.append(event.symbol)

    async def main() -> None:
        rig.hub.set_kline_handler(handler)
        await rig.hold(8)
        bar = {
            "t": 1_791_619_740_000,
            "T": 1_791_619_799_999,
            "s": BTC,
            "i": "1m",
            "f": 1,
            "L": 2,
            "o": "1.0",
            "c": "1.1",
            "h": "1.2",
            "l": "0.9",
            "v": "10",
            "n": 5,
            "x": True,
            "q": "11",
            "V": "5",
            "Q": "5.5",
            "B": "0",
        }
        frame = {
            "stream": "btcusdt@kline_1m",
            "data": {"e": "kline", "E": rig.now_ms, "s": BTC, "k": bar},
        }
        rig.push(FSTREAM_MARKET, dumps(frame))
        await rig.driver.settle()

    run(rig, main)
    assert seen == [BTC]


# --- the resubscription of a symbol --------------------------------------------------------------


def test_the_streams_of_a_resubscribed_symbol_stay_off_for_five_seconds() -> None:
    """Review B-15 (T13-75, T13-90): the UNSUBSCRIBE is sent at once, the SUBSCRIBE five seconds
    later; a pause of half a second, or none, is not a pause."""
    assert RESUBSCRIBE_PAUSE_NS == 5 * S
    assert RESUBSCRIBE_MIN_INTERVAL_NS == 60 * S
    rig = make_hub()

    async def main() -> None:
        await rig.hold(10)
        peer = rig.peers(FSTREAM_PUBLIC)[0]
        before = len(peer.controls)
        assert rig.hub._resubscribe("ETHUSDT")

        def depth_controls() -> list[ControlMethod]:
            return [c.method for c in peer.controls[before:] if "ethusdt@depth@100ms" in c.params]

        await rig.hold(4)  # four seconds: the symbol is still paused
        assert rig.hub.diagnostics().paused == ("ETHUSDT",)
        assert depth_controls() == [ControlMethod.UNSUBSCRIBE]
        assert rig.hub.view.book("ETHUSDT", 5) is None
        await rig.hold(2)  # six seconds: the pause is over and the streams are asked for again
        assert rig.hub.diagnostics().paused == ()
        assert depth_controls() == [ControlMethod.UNSUBSCRIBE, ControlMethod.SUBSCRIBE]

    run(rig, main)


def test_a_resubscription_is_rationed_and_only_a_watched_symbol_can_have_one() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(10)
        peer = rig.peers(FSTREAM_PUBLIC)[0]
        before = len(peer.controls)
        assert rig.hub._resubscribe("ETHUSDT")
        assert rig.hub.diagnostics().paused == ("ETHUSDT",)
        assert not rig.hub._resubscribe("ETHUSDT")
        assert not rig.hub._resubscribe(TSLA)
        await rig.hold(8)  # the pause of five seconds is over
        assert rig.hub.diagnostics().paused == ()
        assert not rig.hub._resubscribe("ETHUSDT")
        methods = [c.method for c in peer.controls[before:] if "ethusdt@depth@100ms" in c.params]
        assert methods == [ControlMethod.UNSUBSCRIBE, ControlMethod.SUBSCRIBE]
        await rig.hold(60)
        assert rig.hub._resubscribe("ETHUSDT")
        assert rig.hub.view.book("ETHUSDT", 5) is None  # the book is gone while it is renewed
        await rig.hold(20)
        assert rig.hub.view.book("ETHUSDT", 5) is not None  # and rebuilt

    run(rig, main)
