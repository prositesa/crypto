"""The runner of the market check on a whole hub over fakes (Phase 3, task T15).

The hub, its streams and its REST port are the fakes of the hub tests (captured listings, the real
catalog and decoder, virtual time); the runner is the real one. The tests move virtual time with
the ``HubRig`` while the run is a task: nothing sleeps, nothing opens a socket. They prove what the
runner promises: it starts the hub only when nobody has and stops it only then, takes over the
watch set, reads for itself nothing but the time and the all-symbol book tickers, stops reading
after a 429 or a 418, never leaves a task or a session behind, and judges what the hub showed.
"""

import asyncio
import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Final

import pytest

from tests.unit.marketdata.hubkit import FSTREAM_MARKET
from tests.unit.marketdata.hubrig import HubRig, dumps, make_hub
from tests.unit.marketdata.support import run_async
from trader.marketdata.session import MarketHub
from trader.sys.marketcheck.facts import MarketFacts, RestRead
from trader.sys.marketcheck.report import evaluate_market_check
from trader.sys.marketcheck.runner import (
    MAX_WINDOW_S,
    CheckPlan,
    RestReader,
    _window_ns,
    apply_watch,
    collect_market_facts,
    restore_watch,
    run_market_check,
)
from trader.sys.preflight.model import CheckStatus, PreflightReport
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import (
    BookTopBatch,
    KlinePage,
    Listing,
    MarkPriceBatch,
    TradingSchedule,
)
from trader_domain.market_ports import MarketRest, MarketRestError, MarketRestFault, Waiter
from trader_domain.market_quality import QualityPolicy
from trader_domain.order_book import DepthSnapshot

UNKNOWN: Final = CheckStatus.UNKNOWN
FAIL: Final = CheckStatus.FAIL
WINDOW_S: Final = 30
STEP_LIMIT: Final = 400
DEFAULT_WATCH: Final = (
    "BTCUSDT",
    "ETHUSDT",
    "XAUUSDT",
    "BTCUSDT_261225",
    "BTCUSD_PERP",
    "BTCUSDC",
)


class SpyRest:
    """The REST port the runner reads through: it records the calls and can fail chosen ones.

    The hub keeps the raw fake of the rig, so ``calls`` are the reads of the CHECK and nobody else.
    """

    def __init__(self, inner: MarketRest) -> None:
        self._inner = inner
        self.calls: list[str] = []
        self.errors: dict[str, list[MarketRestError]] = {}

    def _enter(self, name: str) -> None:
        self.calls.append(name)
        queue = self.errors.get(name)
        if queue:
            raise queue.pop(0)

    async def fetch_listing(self, venue: ContractVenue) -> Listing:
        self._enter("listing")
        return await self._inner.fetch_listing(venue)

    async def fetch_depth(self, venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
        self._enter("depth")
        return await self._inner.fetch_depth(venue, symbol, limit)

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        self._enter("klines")
        return await self._inner.fetch_klines(venue, symbol, timeframe, limit, end_ms)

    async def fetch_book_tickers(self, venue: ContractVenue) -> BookTopBatch:
        self._enter("book_tickers")
        return await self._inner.fetch_book_tickers(venue)

    async def fetch_mark_prices(self, venue: ContractVenue) -> MarkPriceBatch:
        self._enter("mark_prices")
        return await self._inner.fetch_mark_prices(venue)

    async def fetch_trading_schedule(self) -> TradingSchedule:
        self._enter("schedule")
        return await self._inner.fetch_trading_schedule()

    async def fetch_server_time(self) -> int:
        self._enter("time")
        return await self._inner.fetch_server_time()


@dataclass(frozen=True, slots=True)
class Runtime:
    """What the composition root hands the runner (``CheckRuntime``)."""

    hub: MarketHub
    rest: MarketRest
    clock: Clock
    waiter: Waiter
    policy: QualityPolicy
    spy: SpyRest = field(compare=False)


def runtime_of(rig: HubRig) -> Runtime:
    spy = SpyRest(rig.rest)
    return Runtime(rig.hub, spy, rig.clock, rig.waiter, rig.policy, spy)


async def push_session(rig: HubRig) -> None:
    """One ``tradingSession`` frame (the universe stream of the market route)."""
    now = rig.now_ms
    frame = {
        "stream": "tradingSession",
        "data": {
            "e": "EquityUpdate",
            "E": now,
            "t": now - 1_000,
            "T": now + 1_000,
            "S": "NO_TRADING",
        },
    }
    rig.push(FSTREAM_MARKET, dumps(frame))


async def drive[T](rig: HubRig, task: "asyncio.Future[T]") -> T:
    """Move virtual time one second at a time, with the beats of a healthy world, until done."""
    for _ in range(STEP_LIMIT):
        if task.done():
            break
        await push_session(rig)
        await rig.hold(1)
    assert task.done(), "the run did not end in virtual time"
    return await task


def run_check(
    plan: CheckPlan | None = None,
    seconds: float = WINDOW_S,
    *,
    setup: Callable[[HubRig, Runtime], Awaitable[None]] | None = None,
    teardown: Callable[[HubRig, Runtime, MarketFacts], Awaitable[None]] | None = None,
) -> tuple[HubRig, Runtime, MarketFacts]:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> MarketFacts:
        if setup is not None:
            await setup(rig, runtime)
        task = asyncio.ensure_future(collect_market_facts(runtime, plan or CheckPlan(), seconds))
        facts = await drive(rig, task)
        if teardown is not None:
            await teardown(rig, runtime, facts)
        return facts

    facts = run_async(main())
    return rig, runtime, facts


# --- the default run ------------------------------------------------------------------------------


def test_a_default_run_watches_the_reference_set_and_observes_the_whole_window() -> None:
    rig, _, facts = run_check()
    assert facts.watch.watched == DEFAULT_WATCH
    assert facts.watch.requested == ()
    assert facts.ready
    assert facts.ready_missing == ()
    assert WINDOW_S <= facts.observed_s < WINDOW_S + 1
    assert facts.first_message_deadline_ms == rig.policy.first_msg_deadline_ms
    assert [item.link for item in facts.connections] == [
        "fstream/public",
        "fstream/market",
        "dstream/public",
        "dstream/market",
    ]
    assert facts.clock is not None


def test_the_check_reads_the_time_and_the_book_tickers_of_both_hosts_and_nothing_else() -> None:
    _, runtime, facts = run_check()
    assert runtime.spy.calls == ["time", "book_tickers", "book_tickers"]
    assert facts.exchange_ms is not None
    assert facts.usdm_book.value is not None
    assert facts.coinm_book.value is not None
    assert facts.usdm_book.value.venue is ContractVenue.USD_M
    assert facts.coinm_book.value.venue is ContractVenue.COIN_M


def test_the_hub_is_started_and_stopped_by_the_run_and_nothing_is_left_behind() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> None:
        assert not is_running(rig.hub)
        task = asyncio.ensure_future(collect_market_facts(runtime, CheckPlan(), WINDOW_S))
        await drive(rig, task)
        assert not is_running(rig.hub)
        assert rig.hub.live_tasks == 0
        assert rig.hub.leaked_tasks == 0
        assert rig.transport.live_sessions == ()

    run_async(main())


def test_a_hub_that_somebody_else_started_is_not_stopped_by_the_run() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> None:
        await rig.hub.start()
        await rig.hold(12)
        task = asyncio.ensure_future(collect_market_facts(runtime, CheckPlan(), WINDOW_S))
        await drive(rig, task)
        assert is_running(rig.hub)
        await rig.hub.stop()
        assert rig.hub.live_tasks == 0

    run_async(main())


def test_the_whole_run_gives_a_report_without_a_failure_and_names_what_it_could_not_prove() -> None:
    _, _, facts = run_check()
    report = evaluate_market_check(facts)
    assert report.failed == ()
    unknown_ids = {item.check_id for item in report.unknown}
    # sparse per-symbol streams nobody pushed a frame for, the top check (no bookTicker followed a
    # depth event) and the candles (the fake hub keeps none): silence and absence prove nothing
    assert "MD.route.fstream.market.kline" in unknown_ids
    assert "MD.route.fstream.public.depth" in unknown_ids
    assert "MI-Q05.candles" in unknown_ids
    assert "MI-Q03.top-crosscheck" in unknown_ids
    assert not report.passed
    by_id = {item.check_id: item for item in report.checks}
    for check_id in (
        "MD.hub.ready",
        "MD.watch",
        "MD.clock",
        "MD.listing.parse",
        "MD.listing.cross",
        "MD.listing.cross.coinm",
        "MD.route.fstream.public.book_top",
        "MD.route.fstream.market.mark",
        "MD.route.fstream.market.session",
        "MD.route.dstream.public.depth",
        "MD.route.dstream.market.mark",
        "MD.stream.control",
        "MI-Q01.mark",
        "MI-Q02.price",
        "MI-Q06.latency",
        "MI-Q06.rest-rtt",
        "MD.rest.reconcile",
        "MD.hub.counters",
        "MD.breadth",
    ):
        assert by_id[check_id].status is CheckStatus.PASS, by_id[check_id]


def test_run_market_check_returns_the_report_of_the_facts() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> PreflightReport:
        return await drive(
            rig, asyncio.ensure_future(run_market_check(runtime, CheckPlan(), WINDOW_S))
        )

    report = run_async(main())
    assert isinstance(report, PreflightReport)
    assert report.checks
    assert {item.check_id for item in report.checks} >= {"MD.hub.ready", "MD.breadth"}


# --- the watch set --------------------------------------------------------------------------------


def test_named_symbols_replace_the_reference_set() -> None:
    plan = CheckPlan(symbols=("BTCUSDT", "ETHUSDT"))
    _, _, facts = run_check(plan)
    assert facts.watch.requested == ("BTCUSDT", "ETHUSDT")
    assert facts.watch.watched == ("BTCUSDT", "ETHUSDT")
    assert facts.watch.refused == ()
    assert [item.link for item in facts.connections] == ["fstream/public", "fstream/market"]
    report = evaluate_market_check(facts)
    assert {item.check_id for item in report.checks if item.check_id.startswith("MI-Q03.book")} >= {
        "MI-Q03.book.0",
        "MI-Q03.book.1",
    }


def test_a_symbol_the_hub_does_not_know_is_refused_and_the_watch_check_fails() -> None:
    plan = CheckPlan(symbols=("BTCUSDT", "TYPOUSDT", "OMGUSDT"))
    _, _, facts = run_check(plan)
    assert facts.watch.watched == ("BTCUSDT",)
    assert facts.watch.unknown == ("TYPOUSDT",)
    assert facts.watch.not_trading == ("OMGUSDT",)
    report = evaluate_market_check(facts)
    watch = next(item for item in report.checks if item.check_id == "MD.watch")
    assert watch.status is FAIL
    assert "TYPOUSDT" in watch.detail
    assert "OMGUSDT" in watch.detail


def test_families_limit_the_reference_set_to_those_families() -> None:
    plan = CheckPlan(families=frozenset({ContractFamily.COIN_M_PERPETUAL}))
    _, _, facts = run_check(plan)
    assert facts.watch.watched == ("BTCUSD_PERP",)
    assert facts.watch.missing_roles == ()
    assert [item.link for item in facts.connections] == [
        "fstream/public",
        "fstream/market",
        "dstream/public",
        "dstream/market",
    ]


def test_a_family_limit_without_coin_m_leaves_no_coin_m_symbol_watched() -> None:
    plan = CheckPlan(families=frozenset({ContractFamily.CRYPTO_PERPETUAL}))
    _, _, facts = run_check(plan)
    assert facts.watch.watched == ("BTCUSDT", "ETHUSDT", "BTCUSDC")
    assert "dstream/public" not in {item.link for item in facts.connections}


def test_apply_watch_leaves_the_automatic_set_when_the_plan_asks_for_nothing() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hub.start()
        await rig.hold(12)
        facts = apply_watch(rig.hub, CheckPlan())
        assert facts.watched == DEFAULT_WATCH
        assert facts.requested == ()
        await rig.hub.stop()

    run_async(main())


# --- the reads of the check -----------------------------------------------------------------------


def throttled() -> MarketRestError:
    return MarketRestError(MarketRestFault.THROTTLED, "scripted 429", retry_after_ns=1)


def banned() -> MarketRestError:
    return MarketRestError(MarketRestFault.BANNED, "scripted 418")


def timeout() -> MarketRestError:
    return MarketRestError(MarketRestFault.TIMEOUT, "scripted timeout")


async def script(runtime: Runtime, name: str, *errors: MarketRestError) -> None:
    runtime.spy.errors[name] = list(errors)


def test_after_a_429_on_the_time_the_check_asks_for_nothing_more() -> None:
    async def setup(_rig: HubRig, runtime: Runtime) -> None:
        await script(runtime, "time", throttled())

    _, runtime, facts = run_check(setup=setup)
    assert runtime.spy.calls == ["time"]
    assert facts.exchange_ms is None
    assert facts.usdm_book.attempted is False
    assert facts.coinm_book.attempted is False
    assert "not attempted" in facts.usdm_book.failure
    report = evaluate_market_check(facts)
    by_id = {item.check_id: item for item in report.checks}
    assert by_id["MD.listing.cross"].status is UNKNOWN
    assert by_id["MD.listing.cross.coinm"].status is UNKNOWN


def test_after_a_418_on_the_first_book_the_second_is_not_asked_for() -> None:
    async def setup(_rig: HubRig, runtime: Runtime) -> None:
        await script(runtime, "book_tickers", banned())

    _, runtime, facts = run_check(setup=setup)
    assert runtime.spy.calls == ["time", "book_tickers"]
    assert facts.exchange_ms is not None
    assert facts.usdm_book.value is None
    assert facts.usdm_book.failure.startswith("BANNED: scripted 418")
    assert facts.usdm_book.attempted is True
    assert facts.coinm_book.attempted is False


def test_a_timeout_does_not_stop_the_other_reads() -> None:
    async def setup(_rig: HubRig, runtime: Runtime) -> None:
        await script(runtime, "time", timeout())

    _, runtime, facts = run_check(setup=setup)
    assert runtime.spy.calls == ["time", "book_tickers", "book_tickers"]
    assert facts.exchange_ms is None
    assert facts.usdm_book.value is not None
    report = evaluate_market_check(facts)
    by_id = {item.check_id: item for item in report.checks}
    assert by_id["MD.listing.cross"].status is CheckStatus.PASS


def is_limited(reader: RestReader) -> bool:
    return reader.limited


def is_running(hub: MarketHub) -> bool:
    return hub.running


def test_a_reader_returns_a_value_or_the_sentence_of_the_failure_and_remembers_a_limit() -> None:
    reader = RestReader()

    async def value() -> int:
        return 7

    async def failing() -> int:
        raise MarketRestError(MarketRestFault.REJECTED, "bad symbol", http_status=400)

    async def limited() -> int:
        raise throttled()

    async def main() -> None:
        ok = await reader.read(value)
        assert ok.value == 7
        assert ok.failure == ""
        rejected = await reader.read(failing)
        assert rejected.value is None
        assert rejected.failure == "REJECTED: bad symbol"
        assert not is_limited(reader)
        hit = await reader.read(limited)
        assert hit.failure.startswith("THROTTLED")
        assert is_limited(reader)
        later = await reader.read(value)
        assert later.attempted is False
        assert "not attempted" in later.failure

    run_async(main())


def test_a_failed_read_keeps_the_waits_of_its_error_for_the_notice() -> None:
    """Hardening finding H6-F2: the Retry-After of a 418 reaches the notice of the command."""
    reader = RestReader()

    async def banned() -> int:
        raise MarketRestError(
            MarketRestFault.BANNED,
            "banned",
            http_status=418,
            retry_after_ns=777 * NS_PER_S,
            asked_wait_s=777,
        )

    async def main() -> None:
        hit = await reader.read(banned)
        assert (hit.retry_after_ns, hit.asked_wait_s) == (777 * NS_PER_S, 777)
        skipped = await reader.read(banned)
        assert skipped.attempted is False
        assert (skipped.retry_after_ns, skipped.asked_wait_s) == (None, None)
        assert reader.failed == (hit,)

    run_async(main())


def test_a_wait_belongs_to_a_failed_read_only() -> None:
    with pytest.raises(ValueError, match="wait"):
        RestRead(value=1, retry_after_ns=NS_PER_S)
    with pytest.raises(ValueError, match="wait"):
        RestRead[int](failure="BANNED: x", asked_wait_s=-1)


def test_a_bug_in_a_read_is_not_swallowed() -> None:
    reader = RestReader()

    async def broken() -> int:
        raise RuntimeError("a bug")

    async def main() -> None:
        with pytest.raises(RuntimeError, match="a bug"):
            await reader.read(broken)

    run_async(main())


def test_the_sentence_of_a_failure_is_ascii_and_short() -> None:
    reader = RestReader()

    async def failing() -> int:
        raise MarketRestError(MarketRestFault.UNREADABLE, "symbol 币安人生USDT " + "x" * 500)

    async def main() -> None:
        read = await reader.read(failing)
        assert read.failure.isascii()
        assert len(read.failure) <= 200

    run_async(main())


# --- the window, the plan, the end ---------------------------------------------------------------


@pytest.mark.parametrize(
    "seconds", [0, -1, 0.0, math.nan, math.inf, -math.inf, True, "30", None, MAX_WINDOW_S + 0.001]
)
def test_a_window_that_is_not_a_number_in_range_is_refused_before_anything_starts(
    seconds: Any,
) -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> None:
        with pytest.raises(ValueError, match="seconds"):
            # a run that is wrongly accepted waits for a driver that is not there: bound it
            await asyncio.wait_for(collect_market_facts(runtime, CheckPlan(), seconds), timeout=2)
        assert not rig.hub.running
        assert rig.hub.live_tasks == 0
        assert runtime.spy.calls == []

    run_async(main())


def test_the_window_is_bounded_by_one_hour_and_by_zero_exclusive() -> None:
    assert MAX_WINDOW_S == 3600
    assert _window_ns(3600) == 3_600_000_000_000
    assert _window_ns(0.001) == 1_000_000
    assert _window_ns(30) == 30_000_000_000
    for refused in (0, 0.0, -0.001, 3600.001, 3601):
        with pytest.raises(ValueError, match="seconds"):
            _window_ns(refused)


def test_a_plan_refuses_a_symbol_named_twice_an_empty_symbol_and_too_many() -> None:
    with pytest.raises(ValueError, match="twice"):
        CheckPlan(symbols=("BTCUSDT", "BTCUSDT"))
    with pytest.raises(ValueError, match="not empty"):
        CheckPlan(symbols=("",))
    with pytest.raises(ValueError, match="too many"):
        CheckPlan(symbols=tuple(f"S{n}USDT" for n in range(101)))
    assert CheckPlan(symbols=tuple(f"S{n}USDT" for n in range(100))).symbols[0] == "S0USDT"


def test_a_cancelled_run_stops_the_hub_it_started() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> None:
        task = asyncio.ensure_future(collect_market_facts(runtime, CheckPlan(), WINDOW_S))
        await rig.hold(15)
        assert is_running(rig.hub)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not is_running(rig.hub)
        assert rig.hub.live_tasks == 0
        assert rig.transport.live_sessions == ()

    run_async(main())


def test_a_hub_that_somebody_else_owns_gets_its_watch_set_back() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> None:
        await rig.hub.start()
        await rig.hold(12)
        owners = rig.hub.watched
        assert owners == DEFAULT_WATCH
        plan = CheckPlan(symbols=("OMGUSDT", "BTCUSDT", "TSLAUSDT"))
        task = asyncio.ensure_future(collect_market_facts(runtime, plan, WINDOW_S))
        facts = await drive(rig, task)
        assert facts.watch.watched == ("BTCUSDT", "TSLAUSDT")
        assert facts.watch.not_trading == ("OMGUSDT",)
        assert set(rig.hub.watched) == set(owners)
        await rig.hold(3)
        await rig.hub.stop()

    run_async(main())


def test_restoring_a_watch_set_that_did_not_change_does_nothing() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hub.start()
        await rig.hold(12)
        before = rig.hub.watched
        restore_watch(rig.hub, before)
        assert rig.hub.watched == before
        restore_watch(rig.hub, ("BTCUSDT",))
        assert rig.hub.watched == ("BTCUSDT",)
        await rig.hub.stop()

    run_async(main())


def subscribed_names(rig: HubRig) -> set[str]:
    """Every stream name any session of the run was asked to subscribe to."""
    return {
        name
        for session in rig.transport.logged
        for _, control in session.control_times
        if control.method.value == "SUBSCRIBE"
        for name in control.params
    }


def test_named_symbols_never_cause_the_reference_set_to_be_subscribed() -> None:
    rig, _, facts = run_check(CheckPlan(symbols=("ETHUSDT",)))
    assert facts.watch.watched == ("ETHUSDT",)
    names = subscribed_names(rig)
    assert "ethusdt@depth@100ms" in names
    assert not {name for name in names if name.startswith(("btcusdt", "xauusdt", "btcusd_perp"))}


def test_the_default_run_subscribes_the_streams_of_the_reference_set() -> None:
    rig, _, _ = run_check()
    names = subscribed_names(rig)
    assert {"btcusdt@depth@100ms", "xauusdt@depth@100ms", "btcusd_perp@depth@100ms"} <= names


def test_the_watch_set_is_taken_over_before_the_hub_can_apply_its_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A coarse look at the listings lets the hub start streaming first; the early take-over keeps
    # it from subscribing the reference set that the plan is about to replace.
    monkeypatch.setattr("trader.admin.ctl.marketcheck.runner.LISTING_POLL_NS", 3_000_000_000)
    rig, _, facts = run_check(CheckPlan(symbols=("ETHUSDT",)))
    assert facts.watch.watched == ("ETHUSDT",)
    names = subscribed_names(rig)
    assert not {name for name in names if name.startswith(("btcusdt", "xauusdt", "btcusd_perp"))}
