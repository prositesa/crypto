"""The hub from start to stop (Phase 3, task T13): the start, readiness, life cycle, watch set.

Whole-hub scenarios on fakes: the fake stream transport, a scripted REST port with the captured
listings, the real catalog and decoder, virtual time. The user's amendment of 2026-10-10 applies:
the hub is a long-lived component with an idempotent async start and stop, nothing outlives
``stop``, a start after a stop works, and the owner needs no ctl code to run it.
"""

import asyncio
import subprocess
import sys
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.marketdata.hubkit import (
    DSTREAM_MARKET,
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    ORIGINS,
)
from tests.unit.marketdata.hubrig import SMALL_UNIVERSE, HubRig, make_hub, run_hub
from tests.unit.marketdata.support import run_async
from trader.marketdata.session import STREAM_START_PATIENCE_NS, HubConfig
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import Listing, StreamHost
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_quality import DataState, GlobalState, LinkPhase, Reason

S = NS_PER_S
DEFAULT_WATCH = ("BTCUSDT", "ETHUSDT", "XAUUSDT", "BTCUSDT_261225", "BTCUSD_PERP", "BTCUSDC")


def run(rig: HubRig, scenario: Callable[[], Awaitable[None]]) -> None:
    run_hub(rig, scenario)


def timeout_error() -> MarketRestError:
    return MarketRestError(MarketRestFault.TIMEOUT, "scripted")


# --- the order of the start --------------------------------------------------------------------


def test_the_connections_start_only_after_both_listings_are_in() -> None:
    rig = make_hub(round_trip_s=0.5)

    async def main() -> None:
        await rig.hold(6)
        listings = rig.rest.calls_of("listing")
        assert len(listings) == 2
        both_in = max(call.at_mono_ns for call in listings) + S // 2
        connects = [moment for moment, _ in rig.transport.connect_times]
        assert connects
        assert min(connects) >= both_in  # no stream row can be a ghost: the symbols are known
        assert rig.hub.health().counters.ghost_rows == 0

    run_async(_started(rig, main))


async def _started(rig: HubRig, scenario: Callable[[], Awaitable[None]]) -> None:
    async with rig.hub:
        await scenario()
    assert rig.hub.live_tasks == 0


def test_a_host_whose_listing_cannot_be_read_does_not_keep_the_other_one_from_streaming() -> None:
    rig = make_hub()
    rig.rest.listing_errors[ContractVenue.COIN_M] = timeout_error()

    async def main() -> None:
        await rig.hold(9)
        assert rig.transport.connect_times == []  # it waits for the other listing
        await rig.hold(4)
        assert [t for t, _ in rig.transport.connect_times]  # 10 s after the first listing
        first = min(t for t, _ in rig.transport.connect_times)
        listing_in = min(call.at_mono_ns for call in rig.rest.calls_of("listing")) + S // 5
        assert first - listing_in >= STREAM_START_PATIENCE_NS - S
        await rig.hold(10)
        assert len(rig.peers(FSTREAM_PUBLIC)) == 1
        snapshot = rig.hub.view.symbol("BTCUSDT")
        assert snapshot is not None
        assert (
            snapshot.mark is not None
        )  # the mark price fallback bridged the wait, the stream took over
        assert "listing:COIN_M" in rig.hub.readiness().missing
        assert not rig.peers(DSTREAM_PUBLIC)  # no COIN-M symbol is watched without its listing

    run(rig, main)


def test_the_host_that_was_late_joins_the_watch_set_and_gets_its_connections() -> None:
    rig = make_hub()
    rig.rest.listing_errors[ContractVenue.COIN_M] = timeout_error()

    async def main() -> None:
        await rig.hold(25)
        assert not rig.peers(DSTREAM_PUBLIC)
        del rig.rest.listing_errors[ContractVenue.COIN_M]
        await rig.hold(70)  # the retry backoff is at most a minute
        assert "BTCUSD_PERP" in rig.hub.watched  # the reference symbol of its role
        assert len(rig.peers(DSTREAM_PUBLIC)) == 1
        assert len(rig.peers(DSTREAM_MARKET)) == 1
        assert rig.hub.listing(ContractVenue.COIN_M) is not None

    run(rig, main)


# --- readiness ---------------------------------------------------------------------------------


def test_the_hub_is_not_ready_before_it_has_started_and_says_what_it_waits_for() -> None:
    rig = make_hub()
    state = rig.hub.readiness()
    assert not state.ready
    assert set(state.missing) == {
        "listing:USD_M",
        "listing:COIN_M",
        "mark_heartbeat",
        "first_verdicts",
    }


def test_the_hub_becomes_ready_when_listings_heartbeat_proofs_and_verdicts_are_in() -> None:
    rig = make_hub()

    async def main() -> None:
        waited = asyncio.create_task(rig.hub.wait_until_ready(20))
        await rig.hold(20)
        state = await waited
        assert state.ready
        assert state.missing == ()
        assert rig.hub.readiness().ready

    run(rig, main)


def test_wait_until_ready_returns_when_the_time_is_up_and_names_what_is_missing() -> None:
    rig = make_hub()
    rig.rest.broken["listing"] = timeout_error()

    async def main() -> None:
        started = rig.clock.monotonic_ns()
        waited = asyncio.create_task(rig.hub.wait_until_ready(3))
        await rig.hold(5)
        state = await waited
        assert not state.ready
        assert "listing:USD_M" in state.missing
        assert "listing:COIN_M" in state.missing
        assert rig.clock.monotonic_ns() - started >= 3 * S

    run(rig, main)


@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf"), True, "5", None])
def test_wait_until_ready_refuses_a_time_that_is_not_a_positive_finite_number(bad: Any) -> None:
    rig = make_hub()

    async def main() -> None:
        with pytest.raises(ValueError, match="within_s"):
            await rig.hub.wait_until_ready(bad)

    run_async(main())


# --- every family ------------------------------------------------------------------------------


def test_each_of_the_four_families_has_a_verdict_and_the_symbols_that_are_not_trading_do_not() -> (
    None
):
    rig = make_hub()

    async def main() -> None:
        await rig.hold(15)
        view = rig.hub.view
        expectations = {
            "BTCUSDT": ContractFamily.CRYPTO_PERPETUAL,
            "BTCUSDT_261225": ContractFamily.QUARTERLY_DELIVERY,
            "XAUUSDT": ContractFamily.TRADIFI_PERPETUAL,
            "BTCUSD_PERP": ContractFamily.COIN_M_PERPETUAL,
            "BTCUSD_261225": ContractFamily.COIN_M_DELIVERY,
        }
        for symbol, family in expectations.items():
            verdict = view.verdict(symbol)
            assert verdict.family is family, symbol
            assert not verdict.excluded, symbol
            assert verdict.state is DataState.FRESH, (symbol, verdict.reasons)
            assert verdict.gate_open, symbol
        assert view.global_verdict().state is GlobalState.OK
        settling = view.verdict("OMGUSDT")
        assert settling.excluded
        assert not settling.gate_open
        assert settling.reasons == (Reason.STATUS_NOT_TRADING,)
        pending = view.verdict("GAIBUSDT")
        assert pending.excluded

    run(rig, main)


def test_the_view_knows_every_listed_symbol_of_both_hosts() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(5)
        everything = rig.hub.view.symbols(None)
        assert len(everything) == len(SMALL_UNIVERSE)
        assert rig.hub.view.symbols(ContractFamily.COIN_M_PERPETUAL)
        assert rig.hub.view.symbol("BTCUSDT") is not None
        assert rig.hub.view.symbol("NOSUCHUSDT") is None

    run(rig, main)


# --- the connections and the watch set ---------------------------------------------------------


def test_the_default_watch_set_is_the_reference_set_found_by_role() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(6)
        assert set(rig.hub.watched) == set(DEFAULT_WATCH)

    run(rig, main)


def test_the_four_connections_carry_the_universe_streams_and_the_streams_of_the_watch_set() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(8)
        public = rig.peers(FSTREAM_PUBLIC)[0].subscriptions
        market = rig.peers(FSTREAM_MARKET)[0].subscriptions
        assert public[0] == "!bookTicker"  # the canary goes first
        assert market[0] == "!markPrice@arr@1s"
        assert "tradingSession" in market
        for symbol in ("btcusdt", "ethusdt", "xauusdt", "btcusdt_261225", "btcusdc"):
            assert f"{symbol}@bookTicker" in public
            assert f"{symbol}@depth@100ms" in public
            assert f"{symbol}@kline_1m" in market
        coin_public = rig.peers(DSTREAM_PUBLIC)[0].subscriptions
        assert coin_public[0] == "btcusd_perp@depth@100ms"
        assert "btcusd_perp@bookTicker" in coin_public
        assert rig.peers(DSTREAM_MARKET)[0].subscriptions[0] == "btcusd_perp@markPrice@1s"
        for key in (FSTREAM_PUBLIC, FSTREAM_MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET):
            assert len(rig.peers(key)) == 1

    run(rig, main)


def test_every_link_is_live_and_the_books_of_the_watch_set_are_usable() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(15)
        diagnostics = rig.hub.diagnostics()
        assert [link.phase for link in diagnostics.links] == [LinkPhase.LIVE] * 4
        for symbol in DEFAULT_WATCH:
            assert rig.hub.view.book(symbol, 5) is not None, symbol

    run(rig, main)


def test_configured_watch_symbols_replace_the_reference_set() -> None:
    rig = make_hub(settings_overrides={"book_watch_symbols": ("ETHUSDT", "TSLAUSDT")})

    async def main() -> None:
        await rig.hold(6)
        assert set(rig.hub.watched) == {"ETHUSDT", "TSLAUSDT"}
        assert not rig.peers(DSTREAM_PUBLIC)  # no COIN-M symbol is watched: no dstream connection

    run(rig, main)


def test_when_fstream_serves_coin_m_there_is_no_dstream_connection() -> None:
    rig = make_hub(settings_overrides={"coinm_host": StreamHost.FSTREAM})

    async def main() -> None:
        await rig.hold(10)
        assert not rig.peers(DSTREAM_PUBLIC)
        assert not rig.peers(DSTREAM_MARKET)
        assert "btcusd_perp@depth@100ms" in rig.peers(FSTREAM_PUBLIC)[0].subscriptions

    run(rig, main)


def test_watch_adds_a_symbol_within_the_limit_and_re_plans_the_subscriptions() -> None:
    rig = make_hub(settings_overrides={"book_max_symbols": 7})

    async def main() -> None:
        await rig.hold(8)
        result = rig.hub.watch(["TSLAUSDT"])
        assert result.added == ("TSLAUSDT",)
        await rig.hold(8)
        assert "tslausdt@bookTicker" in rig.peers(FSTREAM_PUBLIC)[0].subscriptions
        assert "TSLAUSDT" in rig.hub.watched
        assert rig.hub.view.book("TSLAUSDT", 5) is not None

    run(rig, main)


def test_watch_refuses_what_is_unknown_not_trading_or_beyond_the_limit() -> None:
    rig = make_hub(settings_overrides={"book_max_symbols": 6})

    async def main() -> None:
        await rig.hold(8)
        before = rig.hub.watched
        result = rig.hub.watch(["TSLAUSDT", "NOSUCHUSDT", "OMGUSDT", "BTCUSDT"])
        assert result.over_limit == ("TSLAUSDT",)  # the limit of book.max_symbols is full
        assert result.unknown == ("NOSUCHUSDT",)
        assert result.not_trading == ("OMGUSDT",)
        assert result.already == ("BTCUSDT",)
        assert result.added == ()
        assert rig.hub.watched == before

    run(rig, main)


def test_unwatch_removes_the_streams_and_the_book() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(8)
        assert rig.hub.view.book("XAUUSDT", 5) is not None
        assert rig.hub.unwatch(["XAUUSDT", "NOSUCHUSDT"]) == ("XAUUSDT",)
        await rig.hold(6)
        assert "xauusdt@depth@100ms" not in rig.peers(FSTREAM_PUBLIC)[0].subscriptions
        assert rig.hub.view.book("XAUUSDT", 5) is None
        assert "XAUUSDT" not in rig.hub.watched

    run(rig, main)


def test_once_the_owner_chose_the_reference_set_is_not_added_back() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(8)
        rig.hub.unwatch(["ETHUSDT"])
        await rig.hold(2)
        # a listing read changes nothing for the owner's choice
        for venue in (ContractVenue.USD_M, ContractVenue.COIN_M):
            rig.rest.listings[venue] = rig.rest.listings[venue]
        await rig.hold(310)
        assert "ETHUSDT" not in rig.hub.watched

    run(rig, main)


@pytest.mark.parametrize("owner_chose", [False, True])
def test_a_symbol_that_fills_a_reference_role_later_is_watched_only_while_the_owner_has_not_chosen(
    owner_chose: bool,
) -> None:
    rig = make_hub()
    full = rig.rest.listings[ContractVenue.USD_M]
    rig.rest.listings[ContractVenue.USD_M] = Listing(
        venue=ContractVenue.USD_M,
        records=tuple(r for r in full.records if r.symbol != "BTCUSDC"),
        fetched_utc_ns=full.fetched_utc_ns,
    )

    async def main() -> None:
        await rig.hold(8)
        assert "BTCUSDC" not in rig.hub.watched  # not listed yet
        if owner_chose:
            assert rig.hub.watch(["TSLAUSDT"]).added == ("TSLAUSDT",)
        rig.rest.listings[ContractVenue.USD_M] = full  # the symbol is listed now
        await rig.hold(310)
        listing = rig.hub.listing(ContractVenue.USD_M)
        assert listing is not None
        assert "BTCUSDC" in {record.symbol for record in listing.records}
        assert ("BTCUSDC" in rig.hub.watched) is (not owner_chose)

    run(rig, main)


# --- the life cycle ----------------------------------------------------------------------------


def test_start_and_stop_are_idempotent_and_nothing_survives_the_stop() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hub.start()
        await rig.hub.start()
        await rig.hold(10)
        running = rig.hub.running
        assert rig.hub.live_tasks > 0
        sessions_before = len(rig.transport.live_sessions)
        async with asyncio.timeout(10):  # a bounded time, in real time as well
            await rig.hub.stop()
        assert (running, rig.hub.running) == (True, False)
        assert sessions_before == 4
        assert len(rig.transport.live_sessions) == 0
        assert rig.hub.live_tasks == 0
        await rig.hub.stop()
        await rig.hub.stop()
        assert rig.hub.leaked_tasks == 0

    run_async(main())
    assert all(
        f"abort {label}" in rig.events or f"close {label}" in rig.events
        for label in (
            "fstream.test/public/stream#1",
            "fstream.test/market/stream#1",
            "dstream.test/public/stream#1",
            "dstream.test/market/stream#1",
        )
    )


def test_stopping_a_hub_that_never_started_does_nothing() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hub.stop()

    run_async(main())
    assert rig.hub.live_tasks == 0
    assert rig.rest.calls == []


def test_a_start_after_a_stop_works_and_distrusts_what_was_held_before() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hub.start()
        await rig.hold(12)
        assert rig.hub.view.verdict("BTCUSDT").gate_open
        await rig.hub.stop()
        await rig.hub.start()
        # the store was invalidated at the restart: nothing from before the stop is served as fresh
        assert not rig.hub.view.verdict("BTCUSDT").gate_open
        await rig.hold(15)
        assert rig.hub.view.verdict("BTCUSDT").gate_open  # a new run has no history to protect
        assert rig.hub.view.global_verdict().state is GlobalState.OK
        assert len(rig.transport.live_sessions) == 4
        await rig.hub.stop()
        assert rig.hub.live_tasks == 0

    run_async(main())
    assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 2  # one connection per run


def test_a_cancelled_owner_leaves_nothing_behind() -> None:
    rig = make_hub()

    async def owner() -> None:
        async with rig.hub:
            await rig.hold(8)
            await asyncio.Event().wait()

    async def main() -> None:
        task = asyncio.create_task(owner())
        for _ in range(400):
            await asyncio.sleep(0)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert rig.hub.live_tasks == 0
        assert rig.transport.live_sessions == ()

    run_async(main())


@pytest.mark.parametrize("turns", [0, 1, 2, 3, 5, 8, 13, 40])
def test_an_owner_cancelled_while_the_hub_starts_leaves_no_task_and_no_socket(turns: int) -> None:
    """Review F1 (concurrency): the supervisor cancels the owner through exactly this path."""
    rig = make_hub()

    async def owner() -> None:
        async with rig.hub:
            await asyncio.Event().wait()

    async def main() -> None:
        task = asyncio.create_task(owner())
        for _ in range(turns):
            await asyncio.sleep(0)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        wound_down = not rig.hub.running
        assert wound_down
        assert rig.hub.live_tasks == 0
        assert rig.transport.live_sessions == ()
        await rig.hold(10)  # ten virtual seconds later nothing has come back to life
        assert rig.hub.live_tasks == 0
        assert rig.transport.live_sessions == ()
        assert rig.hub.leaked_tasks == 0
        await rig.hub.start()  # and the hub can be started again by the next owner
        await rig.hold(2)
        running_again = rig.hub.running
        assert running_again
        await rig.hub.stop()
        assert rig.hub.live_tasks == 0

    run_async(main())


def test_the_hub_needs_no_ctl_code_to_run() -> None:
    rig = make_hub()
    run(rig, lambda: rig.hold(5))  # the owner of this test is no ctl either
    code = (
        "import sys\n"
        "import trader.marketdata.session\n"
        "print(*[name for name in sorted(sys.modules) if name.startswith('trader.admin')])\n"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=PROJECT_ROOT,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == []  # a fresh interpreter: importing the hub loads no ctl module


def test_a_configuration_that_could_never_connect_is_refused() -> None:
    rig = make_hub()
    with pytest.raises(ValueError, match="fstream"):
        HubConfig(
            settings=rig.settings,
            policy=rig.policy,
            origins={StreamHost.DSTREAM: ORIGINS[StreamHost.DSTREAM]},
        )
    with pytest.raises(ValueError, match="COIN-M"):
        HubConfig(
            settings=rig.settings,
            policy=rig.policy,
            origins={StreamHost.FSTREAM: ORIGINS[StreamHost.FSTREAM]},
        )
