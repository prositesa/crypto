"""Original hub/catalog/keeper attachment for explicit hot/warm interests, on scripted seams.

These are DATA/source tests. They neither admit a financial order nor prove native runtime.
"""

import json
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.domain.market_support import FETCHED_UTC_NS, captured_listing, make_record
from tests.unit.marketdata.hubkit import FSTREAM_MARKET, FSTREAM_PUBLIC, book_ticker_text
from tests.unit.marketdata.hubrig import HubRig, make_hub, run_hub
from tests.unit.marketdata.support import NOW, make_settings
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.marketdata.events import MarketEventKind, NativeDataKind
from trader.marketdata.feeds import FeedPolicy
from trader.marketdata.session import HubWatchLease, MarketHub, WarmPlanRefusedError
from trader.marketdata.subscriptions import PlanIssueKind, SubscriptionManager
from trader.marketdata.universe import UniverseTracker
from trader.marketdata.watch import (
    WatchControl,
    WatchPriority,
    WatchRefusalReason,
    WatchRefused,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import Listing
from trader_domain.market_ports import DecodedFrame, PartialDepthEvent


class CountingDecoder(BinanceStreamDecoder):
    """Count real strict partial decoding without replacing the original numeric parser."""

    def __init__(self) -> None:
        self.partial_decodes = 0

    def decode(self, text: str) -> DecodedFrame:
        name = self.stream_name(text)
        if name is not None and "@depth20@" in name:
            self.partial_decodes += 1
        return super().decode(text)


class Additions:
    def __init__(self, available: int) -> None:
        self.available = available
        self.calls: list[str] = []

    def admit(self, symbol: str) -> bool:
        self.calls.append(symbol)
        if not self.available:
            return False
        self.available -= 1
        return True


def tier_rig(
    *, capacity: int = 40, additions: int = 10, book_cap: int = 25
) -> tuple[HubRig, Additions]:
    rig = make_hub(
        settings_overrides={"book_max_symbols": book_cap, "book_watch_symbols": ("BTCUSDT",)}
    )
    budget = Additions(additions)
    rig.parts = replace(
        rig.parts, hot_watch=WatchControl(max_symbols=capacity, admit_add=budget.admit)
    )
    rig.config = replace(rig.config, partial_max_age_ns=1_000 * NS_PER_MS)
    rig.hub = MarketHub(rig.parts, rig.config)
    return rig, budget


def partial_text(
    symbol: str, event_ms: int, *, speed: int, bid: str = "99.9", last_id: int = 30
) -> str:
    return json.dumps(
        {
            "stream": f"{symbol.lower()}@depth20@{speed}ms",
            "data": {
                "e": "depthUpdate",
                "s": symbol,
                "E": event_ms,
                "T": event_ms - 1,
                "U": last_id - 2,
                "u": last_id,
                "pu": last_id - 3,
                "b": [[bid, "2"], ["99.8", "3"]],
                "a": [["100.1", "4"], ["100.2", "5"]],
            },
        }
    )


def test_tier_manager_adds_real_hot_and_warm_streams_without_diff_depth_for_new_hot_symbols() -> (
    None
):
    settings = make_settings()
    tracker = UniverseTracker(settings, max_watched=25)
    for label in ("fapi", "dapi"):
        tracker.update(captured_listing(label), NOW)
    plans = SubscriptionManager(BinanceStreamCatalog(), settings).build(
        tracker,
        ("BTCUSDT",),
        tracker.reference_symbols(),
        hot_symbols=("ETHUSDT",),
        warm_symbols=("XAUUSDT", "ETHUSDT"),
    )
    public = plans.plans[FSTREAM_PUBLIC].streams
    market = plans.plans[FSTREAM_MARKET].streams
    assert "btcusdt@depth@100ms" in public  # Original legacy LocalBook stream remains.
    assert "ethusdt@depth20@100ms" in public
    assert "ethusdt@bookTicker" in public
    assert "ethusdt@aggTrade" in market
    assert "ethusdt@kline_1m" in market
    assert "xauusdt@depth20@500ms" in public
    assert "ethusdt@depth@100ms" not in public
    assert "ethusdt@depth20@500ms" not in public
    assert not plans.issues


def test_tier_manager_refuses_an_oversize_whole_connection_instead_of_partial_subscription() -> (
    None
):
    settings = make_settings()
    tracker = UniverseTracker(settings, max_watched=25)
    symbols = tuple(f"S{i}USDT" for i in range(901))
    listing = Listing(
        venue=ContractVenue.USD_M,
        records=tuple(make_record(symbol=symbol, pair=symbol) for symbol in symbols),
        fetched_utc_ns=FETCHED_UTC_NS,
    )
    tracker.update(listing, NOW)
    plans = SubscriptionManager(BinanceStreamCatalog(), settings).build(
        tracker,
        (),
        tracker.reference_symbols(),
        warm_symbols=symbols,
    )
    assert FSTREAM_PUBLIC not in plans.plans
    assert FSTREAM_MARKET in plans.plans
    assert any(issue.kind is PlanIssueKind.PLAN_REFUSED for issue in plans.issues)


def test_tier_hub_uses_actual_manager_and_same_native_broker_for_hot_partial_frames() -> None:
    rig, budget = tier_rig()

    async def main() -> None:
        await rig.hold(12)
        control = rig.hub.watch_control
        assert control is not None
        result = control.watch("ETHUSDT", WatchPriority.HOT_RANK, "ranked", owner="scout")
        assert isinstance(result, HubWatchLease)
        await rig.hold(2)
        diagnostics = rig.hub.diagnostics()
        public = next(link for link in diagnostics.links if link.connection_id == "fstream/public")
        assert public.streams >= 3
        sub = rig.hub.subscribe_events(
            (MarketEventKind.RAW_TICK,), ("ETHUSDT",), 8, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE
        )
        rig.push(FSTREAM_PUBLIC, partial_text("ETHUSDT", rig.now_ms, speed=100))
        await rig.driver.settle()
        event = sub.get_nowait()
        assert event.native is not None
        assert event.native.key.kind is NativeDataKind.PARTIAL_DEPTH
        assert isinstance(event.native.value, PartialDepthEvent)
        assert event.native.value.snapshot.last_id == 30
        assert event.native.origin.clock is not None
        assert rig.hub.view.book("ETHUSDT", None) is None  # Partial never becomes a diff LocalBook.
        assert budget.calls == ["ETHUSDT"]
        sub.close()

    run_hub(rig, main)


def test_tier_hub_physical_book_cap_refuses_pin_before_spending_churn_or_changing_policy() -> None:
    rig, budget = tier_rig(book_cap=1)

    async def main() -> None:
        await rig.hold(12)
        control = rig.hub.watch_control
        assert control is not None
        refused = control.watch("ETHUSDT", WatchPriority.PIN_PLAN, "plan", owner="plans")
        assert refused == WatchRefused("ETHUSDT", WatchRefusalReason.BOOK_CAPACITY)
        assert budget.calls == []
        ordinary = control.watch("ETHUSDT", WatchPriority.HOT_RANK, "rank", owner="scout")
        assert isinstance(ordinary, HubWatchLease)
        refused_pin = control.pin(ordinary, WatchPriority.PIN_HELD)
        assert refused_pin == WatchRefused("ETHUSDT", WatchRefusalReason.BOOK_CAPACITY)
        assert ordinary.priority is WatchPriority.HOT_RANK
        assert ordinary.active
        assert budget.calls == ["ETHUSDT"]
        assert control.unwatch(ordinary)
        assert not control.unwatch(ordinary)

    run_hub(rig, main)


def test_tier_hub_missing_symbol_does_not_consume_budget_or_allocate_a_placeholder() -> None:
    rig, budget = tier_rig()

    async def main() -> None:
        await rig.hold(12)
        control = rig.hub.watch_control
        assert control is not None
        result = control.watch("NOTLISTEDUSDT", WatchPriority.PIN_HELD, "held", owner="positions")
        assert result == WatchRefused("NOTLISTEDUSDT", WatchRefusalReason.SOURCE_UNAVAILABLE)
        assert budget.calls == []

    run_hub(rig, main)


def test_tier_hub_warm_snapshot_uses_original_depth_arithmetic_then_expires() -> None:
    rig, _ = tier_rig()
    decoder = CountingDecoder()
    rig.parts = replace(rig.parts, decoder=decoder)
    rig.hub = MarketHub(rig.parts, rig.config)

    async def main() -> None:
        await rig.hold(12)
        rig.hub.set_warm_symbols(
            ("ETHUSDT",)
        )  # Explicit eligibility fixture, no financial admission.
        await rig.hold(2)
        rig.push(FSTREAM_PUBLIC, partial_text("ETHUSDT", rig.now_ms, speed=500))
        await rig.driver.settle()
        assert decoder.partial_decodes == 0
        sample = rig.hub.partial_depth(
            "ETHUSDT", band_fraction=Decimal("0.005"), contract_size=None, contract_value=None
        )
        assert sample is not None
        assert decoder.partial_decodes == 1
        assert sample.bid_notional == Decimal("499.2")
        assert sample.ask_notional == Decimal("901.4")
        assert not sample.bid_complete
        assert not sample.ask_complete
        assert rig.hub.view.book("ETHUSDT", None) is None
        await rig.hold(2)
        assert (
            rig.hub.partial_depth(
                "ETHUSDT", band_fraction=Decimal("0.005"), contract_size=None, contract_value=None
            )
            is None
        )

    run_hub(rig, main)


def test_tier_hub_original_legacy_watch_keeps_auto_semantics_and_old_keeper_path() -> None:
    rig = make_hub(settings_overrides={"book_watch_symbols": ("BTCUSDT",)})
    assert rig.hub.watch_control is None

    async def main() -> None:
        await rig.hold(12)
        report = rig.hub.watch(("ETHUSDT",))
        assert report.added == ("ETHUSDT",)
        rig.push(FSTREAM_PUBLIC, book_ticker_text("ETHUSDT", 99, rig.now_ms))
        await rig.driver.settle()
        snapshot = rig.hub.view.symbol("ETHUSDT")
        assert snapshot is not None
        assert snapshot.top is not None
        assert snapshot.top.update_id == 99

    run_hub(rig, main)


def test_tier_actual_hub_blocks_callback_reentry_across_whole_plan_preflight() -> None:
    rig = make_hub(settings_overrides={"book_watch_symbols": ("BTCUSDT",)})

    def admit(symbol: str) -> bool:
        assert symbol == "ETHUSDT"
        with pytest.raises(RuntimeError, match="tier mutation"):
            rig.hub.set_warm_symbols(("XAUUSDT",))
        return True

    rig.parts = replace(rig.parts, hot_watch=WatchControl(max_symbols=40, admit_add=admit))
    rig.config = replace(rig.config, partial_max_age_ns=1_000 * NS_PER_MS)
    rig.hub = MarketHub(rig.parts, rig.config)

    async def main() -> None:
        await rig.hold(12)
        control = rig.hub.watch_control
        assert control is not None
        lease = control.watch("ETHUSDT", WatchPriority.HOT_RANK, "rank", owner="scout")
        assert isinstance(lease, HubWatchLease)
        assert lease.active
        assert control.unwatch(lease)

    run_hub(rig, main)


def test_attached_lease_direct_pin_obeys_book_cap_and_direct_release_detaches_real_streams() -> (
    None
):
    rig, _ = tier_rig(book_cap=1)

    async def main() -> None:
        await rig.hold(12)
        control = rig.hub.watch_control
        assert control is not None
        lease = control.watch("ETHUSDT", WatchPriority.HOT_RANK, "rank", owner="scout")
        assert isinstance(lease, HubWatchLease)
        await rig.hold(2)
        peer = rig.peers(FSTREAM_PUBLIC)[0]
        market = rig.peers(FSTREAM_MARKET)[0]
        assert "ethusdt@depth20@100ms" in peer.subscriptions
        assert "ethusdt@aggTrade" in market.subscriptions
        before = tuple(peer.controls)
        refused = lease.pin(WatchPriority.PIN_HELD)
        assert refused == WatchRefused("ETHUSDT", WatchRefusalReason.BOOK_CAPACITY)
        assert lease.priority is WatchPriority.HOT_RANK
        assert bool(lease.active)
        assert tuple(peer.controls) == before
        assert lease.unwatch()
        assert not lease.unwatch()
        assert not lease.active
        await rig.hold(2)
        assert "ethusdt@depth20@100ms" not in peer.subscriptions
        assert "ethusdt@bookTicker" not in peer.subscriptions
        assert "ethusdt@aggTrade" not in market.subscriptions
        assert "ethusdt@kline_1m" not in market.subscriptions
        fresh = control.watch("ETHUSDT", WatchPriority.HOT_RANK, "new rank", owner="scout")
        assert isinstance(fresh, HubWatchLease)
        await rig.hold(2)
        assert not lease.unwatch()  # A retired handle cannot remove the later real membership.
        assert fresh.active
        assert "ethusdt@depth20@100ms" in peer.subscriptions
        assert fresh.unwatch()

    run_hub(rig, main)


def test_attached_lease_direct_unpin_updates_original_book_target_and_keeps_other_owner_hot() -> (
    None
):
    rig, _ = tier_rig(book_cap=2)

    async def main() -> None:
        await rig.hold(12)
        control = rig.hub.watch_control
        assert control is not None
        pin = control.watch("ETHUSDT", WatchPriority.PIN_PLAN, "plan", owner="plans")
        rank = control.watch("ETHUSDT", WatchPriority.HOT_RANK, "rank", owner="scout")
        assert isinstance(pin, HubWatchLease)
        assert isinstance(rank, HubWatchLease)
        await rig.hold(2)
        peer = rig.peers(FSTREAM_PUBLIC)[0]
        assert "ethusdt@depth@100ms" in peer.subscriptions
        assert "ethusdt@depth20@100ms" in peer.subscriptions
        assert pin.unpin()
        assert not pin.unpin()
        assert rank.active
        assert rig.hub.view.book("ETHUSDT", None) is None
        await rig.hold(2)
        assert "ethusdt@depth@100ms" not in peer.subscriptions
        assert "ethusdt@depth20@100ms" in peer.subscriptions
        assert rank.unwatch()

    run_hub(rig, main)


def test_actual_hub_warm_oversize_refusal_preserves_pins_cache_and_public_plan() -> None:
    rig, _ = tier_rig(book_cap=2)
    original = rig.rest.listings[ContractVenue.USD_M]
    names = tuple(f"WARM{i}USDT" for i in range(901))
    rig.rest.listings[ContractVenue.USD_M] = Listing(
        venue=original.venue,
        records=original.records + tuple(make_record(symbol=name, pair=name) for name in names),
        fetched_utc_ns=original.fetched_utc_ns,
    )

    async def main() -> None:
        await rig.hold(12, marks=("BTCUSDT", "ETHUSDT"))
        control = rig.hub.watch_control
        assert control is not None
        held = control.watch("BTCUSDT", WatchPriority.PIN_HELD, "held", owner="positions")
        plan = control.watch("ETHUSDT", WatchPriority.PIN_PLAN, "plan", owner="plans")
        assert isinstance(held, HubWatchLease)
        assert isinstance(plan, HubWatchLease)
        rig.hub.set_warm_symbols(("BTCUSDC",))
        await rig.hold(2, marks=("BTCUSDT", "ETHUSDT"))
        rig.push(FSTREAM_PUBLIC, partial_text("BTCUSDC", rig.now_ms, speed=500))
        await rig.driver.settle()
        sample = rig.hub.partial_depth(
            "BTCUSDC", band_fraction=Decimal("0.005"), contract_size=None, contract_value=None
        )
        assert sample is not None
        peers = tuple(rig.peers(FSTREAM_PUBLIC))
        market_peers = tuple(rig.peers(FSTREAM_MARKET))
        prior_public = tuple(tuple(peer.subscriptions) for peer in peers)
        prior_market = tuple(tuple(peer.subscriptions) for peer in market_peers)
        prior_controls = tuple(tuple(peer.controls) for peer in (*peers, *market_peers))
        with pytest.raises(WarmPlanRefusedError) as rejected:
            rig.hub.set_warm_symbols(names)
        assert any(issue.kind is PlanIssueKind.PLAN_REFUSED for issue in rejected.value.issues)
        assert rig.hub.warm_plan_issues == rejected.value.issues
        assert held.active
        assert plan.active
        assert held.priority is WatchPriority.PIN_HELD
        assert plan.priority is WatchPriority.PIN_PLAN
        assert tuple(tuple(peer.subscriptions) for peer in peers) == prior_public
        assert tuple(tuple(peer.subscriptions) for peer in market_peers) == prior_market
        assert tuple(tuple(peer.controls) for peer in (*peers, *market_peers)) == prior_controls
        after = rig.hub.partial_depth(
            "BTCUSDC", band_fraction=Decimal("0.005"), contract_size=None, contract_value=None
        )
        assert after == sample  # Original raw entry was not dropped or replaced by the proposal.
        await rig.hold(2, marks=("BTCUSDT", "ETHUSDT"))
        assert all(not peer.closed for peer in (*peers, *market_peers))
        assert tuple(tuple(peer.subscriptions) for peer in peers) == prior_public
        assert tuple(tuple(peer.subscriptions) for peer in market_peers) == prior_market
        assert "btcusdt@bookTicker" in peers[0].subscriptions
        assert "ethusdt@depth@100ms" in peers[0].subscriptions

    run_hub(rig, main)
