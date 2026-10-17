"""Stronger assertions proposed by the B-mutation review (each must pass on the real tree and fail
on the named mutant). Scratch file: it lives under .cache and is run from a COPY of the tree."""

from decimal import Decimal

from tests.unit.domain.market_support import book_top
from tests.unit.marketdata.support import ManualWaiter, make_clock, run_async
from trader.marketdata.history import _refusal_wait_ns
from trader.marketdata.history import WeightPacer
from trader.marketdata.link import LinkFailure, LinkFailureKind, LinkPolicy, LinkSettings, ResumeGuard
from trader.marketdata.resync import ResyncPolicy, ResyncSettings
from trader.marketdata.rotation import RotationCycle
from trader.marketdata.snapshots import SnapshotScheduler
from trader.marketdata.topcheck import CheckResult, TopCrossCheck
from trader_domain.clock import NS_PER_S as S
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_quality import LatencyTracker
from trader_domain.order_book import BookTopView


def test_t9_78_a_baseline_minimum_older_than_the_baseline_span_is_forgotten() -> None:
    tracker = LatencyTracker(30 * S, 600 * S)
    for second in range(10):
        tracker.add(second * S, 100.0)
    for second in range(10):
        tracker.add((1000 + second) * S, 1000.0)
    stats = tracker.stats(1009 * S)
    assert stats.p50 == 1000.0
    assert stats.excess_p50 == 0.0  # the 100 ms points are 1000 s old: outside the 600 s span


def _settings() -> LinkSettings:
    return LinkSettings(
        backoff_initial_ns=S,
        backoff_max_ns=60 * S,
        conn_silence_ns=3 * S,
        silence_abort_ns=15 * S,
        first_msg_deadline_ns=10 * S,
        rotate_after_ns=23 * 3600 * S,
        reconnect_max_per_hour=30,
    )


def test_t11_04_the_backoff_starts_over_only_after_sixty_seconds_of_uptime() -> None:
    policy = LinkPolicy(_settings(), lambda: 1.0)
    failure = LinkFailure(LinkFailureKind.NETWORK, "x")
    policy.begin_attempt(0)
    assert policy.fail(0, failure).delay_ns == S
    watch = policy.begin_attempt(10 * S)
    watch.connected()
    assert policy.listed(100 * S)
    assert policy.fail(159 * S, failure).delay_ns == 2 * S  # up 59 s: the backoff keeps climbing


def test_t11_26_a_tick_two_seconds_after_the_last_is_an_ordinary_tick() -> None:
    guard = ResumeGuard()
    guard.prime(0, 0)
    assert guard.tick(2 * S, 2 * S) is None
    assert guard.tick(8 * S + 1, 8 * S + 1) is not None  # more than period 1 s + allowance 5 s


def test_t11_44_a_rotation_expires_after_120_seconds_not_before() -> None:
    cycle = RotationCycle(0)
    assert not cycle.expired(120 * S)
    assert cycle.expired(120 * S + 1)


def test_t12_12_the_resync_windows_of_many_symbols_are_all_kept() -> None:
    policy = ResyncPolicy(ResyncSettings(max_per_hour=6, cooloff_ns=600 * S, common_fraction=0.5))
    for index in range(6):
        policy.request(f"S{index}", "link", index * 10 * S, 100)
    assert policy.in_window("S0", 60 * S) == 1


def test_t12_14_five_books_need_three_broken_together_for_a_common_cause() -> None:
    policy = ResyncPolicy(ResyncSettings(max_per_hour=6, cooloff_ns=600 * S, common_fraction=0.5))
    policy.request("A", "link", 0, 5)
    assert not policy.request("B", "link", S, 5).common_cause  # 2 of 5 is below half
    assert policy.request("C", "link", 2 * S, 5).common_cause  # 3 of 5: ceil(2.5)


def test_t12_17_the_default_ticker_history_holds_a_burst() -> None:
    check = TopCrossCheck(2 * S)
    for update_id in range(1, 101):
        check.record_ticker(
            book_top(
                update_id=update_id,
                bid=Decimal("100"),
                bid_qty=Decimal("5"),
                ask=Decimal("101"),
                ask_qty=Decimal("4"),
            ),
            0,
        )
    view = BookTopView(
        bid=Decimal("100"),
        bid_quantity=Decimal("5"),
        ask=Decimal("101"),
        ask_quantity=Decimal("4"),
        last_update_id=60,
        version=1,
    )
    assert check.record_book(60, view, 0) == (CheckResult.MATCH,)  # the covering ticker (u=60)


def test_t12_32_a_short_refusal_never_shortens_a_long_one() -> None:
    clock = make_clock()
    scheduler = SnapshotScheduler(object(), clock, ManualWaiter(clock))  # type: ignore[arg-type]
    start = clock.monotonic_ns()
    scheduler._fault(MarketRestError(MarketRestFault.THROTTLED, "x", retry_after_ns=60 * S), start)
    until = scheduler.blocked_until_mono_ns
    scheduler._fault(MarketRestError(MarketRestFault.THROTTLED, "x", retry_after_ns=1 * S), start)
    assert scheduler.blocked_until_mono_ns == until == start + 60 * S


def test_t14_57_the_pacer_window_is_one_minute() -> None:
    clock = make_clock()
    pacer = WeightPacer(clock, ManualWaiter(clock), 100)

    async def go() -> int:
        start = clock.monotonic_ns()
        await pacer.acquire(100)
        await pacer.acquire(100)
        return clock.monotonic_ns() - start

    assert run_async(go()) == 60 * S


def test_t14_52_t14_53_a_refusal_waits_what_it_names_with_a_floor_and_a_default() -> None:
    refused = MarketRestFault.BUDGET_REFUSED
    assert _refusal_wait_ns(MarketRestError(refused, "x", retry_after_ns=1_000_000)) == S
    assert _refusal_wait_ns(MarketRestError(refused, "x", retry_after_ns=3 * S)) == 3 * S
    assert _refusal_wait_ns(MarketRestError(refused, "x")) == 5 * S


def test_t13_29_two_tops_that_differ_only_in_the_ask_quantity_are_not_the_same() -> None:
    from trader.marketdata.reconcile import same_top

    first = book_top()
    assert same_top(first, book_top())
    assert not same_top(first, book_top(ask_qty=first.ask_qty + 1))
    assert not same_top(first, book_top(bid_qty=first.bid_qty + 1))


def test_t14_86_a_shorter_block_never_shortens_a_longer_one() -> None:
    from tests.unit.marketdata.candlekit import make_history_settings, make_rig
    from tests.unit.marketdata.hubkit import VirtualWaiter
    from trader.marketdata.candle_keeper import CandleKeeper

    rig = make_rig()
    keeper = CandleKeeper(
        rig.store,
        rig.exchange,  # type: ignore[arg-type]
        rig.clock,
        VirtualWaiter(rig.clock),
        rig.exchange_now,
        make_history_settings(),
    )
    start = rig.clock.monotonic_ns()
    keeper._block(60 * S)
    keeper._block(1 * S)
    assert keeper.blocked_until_mono_ns == start + 60 * S


def test_t14_31_the_deadline_of_a_hole_counts_from_the_oldest_hole() -> None:
    from tests.unit.marketdata.candlekit import DAY_START_MS, HOUR, MINUTE, SYMBOL, make_rig
    from trader_domain.candles import Timeframe

    first = DAY_START_MS + 8 * HOUR
    rig = make_rig(start_ms=first)
    rig.run_minutes(first, 5, skip=(first + 2 * MINUTE,))

    def hole_since() -> int | None:
        facts = rig.store.series_facts(SYMBOL)
        assert facts is not None
        return next(item for item in facts if item.timeframe is Timeframe.M1).hole_since_mono_ns

    oldest = hole_since()
    assert oldest is not None
    rig.run_minutes(first + 5 * MINUTE, 6, skip=(first + 7 * MINUTE,))
    assert hole_since() == oldest  # a second, younger hole does not postpone the first one's GAP


def test_t11_58_a_mark_frame_is_attributed_to_the_link_that_delivered_it() -> None:
    from tests.unit.marketdata.hubkit import mark_array_text
    from tests.unit.marketdata.support import EVENT_MS, MS, NOW, make_world
    from trader.adapters.binance.parse_stream import BinanceStreamDecoder
    from trader.marketdata.ingest import FrameIngest, IngestSource, LinkCounters
    from trader_domain.stream_seam import StreamFrame

    world = make_world()
    ingest = FrameIngest(BinanceStreamDecoder(), world.store)
    text = mark_array_text(EVENT_MS, [("BTCUSDT", 1)], stream="!markPrice@arr@1s")
    frame = StreamFrame(text, NOW, (EVENT_MS + 100) * MS, 1, len(text.encode("utf-8")))
    source = IngestSource("fstream/market", 1, "!markPrice@arr@1s", frozenset(), LinkCounters())
    ingest.handle(frame, source)
    links = world.store.links("BTCUSDT")
    assert links is not None and links.mark == "fstream/market"
    assert world.store.mark_connection_down("fstream/market") == ("BTCUSDT",)
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None and snapshot.mark is None  # M66: nothing from a lost link stays


def test_t8_41_t8_42_the_wait_probe_gives_its_weight_back_and_reads_seconds() -> None:
    from tests.unit.binance_market.rest_support import scripted_market
    from trader.adapters.binance.market_endpoints import depth_endpoint
    from trader_domain.contract_family import ContractVenue

    rig = scripted_market()
    endpoint = depth_endpoint(ContractVenue.USD_M, 1000)  # weight 20
    before = rig.used()
    assert rig.client._wait_ns(endpoint, 3, symbol_given=True) == 3 * S
    assert rig.client._wait_ns(endpoint, None, symbol_given=True) is None
    assert rig.used() == before  # the trial admission was refunded


def test_t13_10_a_gate_that_closes_with_an_unchanged_state_is_a_change() -> None:
    from tests.unit.marketdata.test_publisher import TRADING, make_world as make_pub_world

    world = make_pub_world()
    world.healthy()
    first = world.pass_()
    assert all(first.verdicts[symbol].gate_open for symbol in TRADING)
    now = world.clock.monotonic_ns()
    world.links.reconnects = tuple(now - index * S for index in range(5))  # a reconnect storm
    second = world.pass_()
    assert all(not second.verdicts[symbol].gate_open for symbol in TRADING)
    assert all(second.verdicts[s].state is first.verdicts[s].state for s in TRADING)
    assert set(second.changed) == set(TRADING)
