"""The verdicts of the whole hub (Phase 3, task T13): quiet, behind, dead, degraded, resumed.

Whole-hub scenarios on fakes. The question of each: what does the data-quality model say, through
the whole chain (streams, ingest, store, REST proofs, reconciler, publisher), when the market is
quiet, when a stream is behind the exchange, when a stream is dead, when the clock cannot be read,
when the connection keeps breaking, when the machine sleeps. A symbol that cannot be proven is never
called healthy, and a silence is QUIET only when REST says so.
"""

from collections.abc import Awaitable, Callable
from decimal import Decimal

from tests.unit.marketdata.bookrig import depth_frame
from tests.unit.marketdata.hubkit import FSTREAM_PUBLIC
from tests.unit.marketdata.hubrig import HubRig, make_hub, run_hub
from trader.marketdata.link import LinkFailureKind
from trader.marketdata.publisher import UNIVERSE_TOP_LINK
from trader.marketdata.supervisor import LinkStatus
from trader_domain.clock import NS_PER_S
from trader_domain.market_models import DataSource
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_quality import (
    DataState,
    GlobalState,
    InputKind,
    InputVerdict,
    LinkPhase,
    NoTradeCode,
    Reason,
)
from trader_domain.stream_seam import ControlMethod

S = NS_PER_S
TSLA = "TSLAUSDT"
BTC = "BTCUSDT"


def run(rig: HubRig, scenario: Callable[[], Awaitable[None]]) -> None:
    run_hub(rig, scenario)


def timeout_error() -> MarketRestError:
    return MarketRestError(MarketRestFault.TIMEOUT, "scripted")


def verdict_input(rig: HubRig, symbol: str, kind: InputKind) -> InputVerdict:
    verdict = rig.hub.view.verdict(symbol)
    return next(item for item in verdict.inputs if item.kind is kind)


def global_input(rig: HubRig, kind: InputKind) -> InputVerdict:
    return next(item for item in rig.hub.view.global_verdict().inputs if item.kind is kind)


# --- a quiet market and the proof --------------------------------------------------------------


def test_a_tradifi_symbol_that_is_silent_for_minutes_is_quiet_when_rest_says_so() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(15)
        assert verdict_input(rig, TSLA, InputKind.BOOK_TOP).state is DataState.FRESH
        await rig.hold(200)  # no row for TSLAUSDT for more than the silence limit
        top = verdict_input(rig, TSLA, InputKind.BOOK_TOP)
        assert top.state is DataState.QUIET
        assert top.reasons == (Reason.SESSION_CLOSED,)  # the schedule says NO_TRADING
        verdict = rig.hub.view.verdict(TSLA)
        assert verdict.state is DataState.QUIET
        assert verdict.gate_open
        assert rig.hub.view.global_verdict().state is GlobalState.OK

    run(rig, main)


def test_the_same_silence_turns_stale_when_the_proofs_stop_and_age_out() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(15)
        await rig.hold(50)  # the second proof is in (at about 60 s)
        rig.rest.broken["book_tickers"] = timeout_error()
        await rig.hold(125)  # 190 s: past the silence limit, the last proof is 130 s old
        assert verdict_input(rig, TSLA, InputKind.BOOK_TOP).state is DataState.QUIET
        await rig.hold(60)  # 250 s: the last proof is older than data.verify_max_age_s
        top = verdict_input(rig, TSLA, InputKind.BOOK_TOP)
        assert top.state is DataState.STALE
        assert top.reasons == (Reason.UNVERIFIED_SILENCE,)
        verdict = rig.hub.view.verdict(TSLA)
        assert not verdict.gate_open
        assert NoTradeCode.STALE_MARKET_DATA in verdict.ntc_codes
        assert rig.hub.view.global_verdict().state is not GlobalState.OK  # most symbols are silent

    run(rig, main)


def test_a_failing_rest_path_is_never_mistaken_for_a_proof() -> None:
    rig = make_hub()
    rig.rest.broken["book_tickers"] = timeout_error()

    async def main() -> None:
        await rig.hold(220)
        # no row ever arrived: the symbols that nothing has been received for are UNKNOWN or STALE
        for symbol in (TSLA, "XAUUSDT"):
            top = verdict_input(rig, symbol, InputKind.BOOK_TOP)
            assert top.state.rank >= DataState.STALE.rank, symbol
        assert rig.hub.diagnostics().reconcile.passes == 0
        assert rig.hub.diagnostics().reconcile.passes_failed > 0

    run(rig, main)


# --- a stream that is behind the exchange ------------------------------------------------------


def test_rest_ahead_of_the_stream_is_a_gap_that_is_repaired_and_then_cleared() -> None:
    rig = make_hub()
    states: list[DataState] = []

    async def main() -> None:
        await rig.hold(15)
        rig.rest.set_top(TSLA, 9_000)  # the exchange moved on; the stream sent nothing
        for _ in range(130):
            await rig.hold(1)
            states.append(verdict_input(rig, TSLA, InputKind.BOOK_TOP).state)
        counters = rig.hub.diagnostics().reconcile
        assert counters.gaps == 1
        assert counters.reseeds == 1
        snapshot = rig.hub.view.symbol(TSLA)
        assert snapshot is not None
        assert snapshot.top is not None
        assert snapshot.top.update_id == 9_000

    run(rig, main)
    assert DataState.GAP in states
    first = states.index(DataState.GAP)
    held = 0
    for state in states[first:]:
        if state is not DataState.GAP:
            break
        held += 1
    assert held >= 25  # shown at once, cleared only after the clear hold
    assert states[-1] is not DataState.GAP


def test_a_depth_stream_that_died_is_found_through_the_exchange_and_its_streams_are_renewed() -> (
    None
):
    rig = make_hub()
    book_states: list[DataState] = []

    async def main() -> None:
        await rig.hold(15)
        peer = rig.peers(FSTREAM_PUBLIC)[0]
        before = len(peer.controls)
        # the exchange's counter is ahead of the book (no depth event came), and a new snapshot
        # will be current
        rig.rest.set_top(BTC, 5_000)
        rig.rest.snapshot_ids[BTC] = 6_000
        for _ in range(100):
            await rig.hold(1)
            book_states.append(verdict_input(rig, BTC, InputKind.BOOK).state)
        renewed = peer.controls[before:]
        methods = [c.method for c in renewed if "btcusdt@depth@100ms" in c.params]
        assert methods == [ControlMethod.UNSUBSCRIBE, ControlMethod.SUBSCRIBE]
        assert rig.hub.diagnostics().reconcile.resubscribes == 1
        assert rig.hub.view.book(BTC, 5) is not None  # rebuilt
        assert not rig.hub.diagnostics().paused

    run(rig, main)
    assert DataState.UNKNOWN in book_states  # while the book was being rebuilt: never PASS
    assert book_states[-1] in (DataState.FRESH, DataState.UNKNOWN)


def test_a_symbol_with_a_book_that_the_exchange_contradicts_is_rebuilt() -> None:
    rig = make_hub()
    rig.rest.snapshot_ids[BTC] = 900_000  # the book is ahead of every id used below

    async def main() -> None:
        await rig.hold(15)
        # the same update id as the local top, and another touch: the book or the top is wrong
        rig.push_top(BTC, 777_777)  # the stream top at id 777777
        await rig.hold(2)
        rig.rest.set_top(BTC, 777_777, shift_ticks=7)
        await rig.hold(100)  # the next read, then the throttled grace (30 s) and the slack
        counters = rig.hub.diagnostics().reconcile
        assert counters.mismatches == 1
        assert counters.resyncs_demanded == 1
        assert counters.resubscribes == 0  # a mismatch is not a missing stream
        assert rig.hub.diagnostics().sync.resyncs_scheduled >= 1

    run(rig, main)


# --- the mark price fallback -------------------------------------------------------------------


def test_a_dead_mark_price_stream_is_bridged_by_polling_the_exchange() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(15)
        assert rig.rest.calls_of("mark_prices") == []  # a live heartbeat needs no polling
        await rig.hold(10, market=False)  # the mark price arrays stop
        polls = len(rig.rest.calls_of("mark_prices"))
        assert polls >= 2
        snapshot = rig.hub.view.symbol(BTC)
        assert snapshot is not None
        assert snapshot.mark is not None
        assert snapshot.mark.source is DataSource.REST
        # the link is dead and the price is a degraded one: no entry
        assert not rig.hub.view.verdict(BTC).gate_open
        # the arrays return: the polling stops and the stream replaces the polled prices
        await rig.hold(25)
        later = len(rig.rest.calls_of("mark_prices"))
        await rig.hold(30)
        assert len(rig.rest.calls_of("mark_prices")) == later
        again = rig.hub.view.symbol(BTC)
        assert again is not None
        assert again.mark is not None
        assert again.mark.source is DataSource.STREAM
        await rig.hold(40)  # the clear hold of the dead link has passed
        assert verdict_input(rig, BTC, InputKind.MARK).state is DataState.FRESH
        assert rig.hub.view.verdict(BTC).gate_open

    run(rig, main)


# --- the clock ---------------------------------------------------------------------------------


def test_a_clock_that_cannot_be_read_makes_the_latency_unknown_and_closes_every_gate() -> None:
    rig = make_hub()
    rig.rest.broken["time"] = timeout_error()

    async def main() -> None:
        await rig.hold(25)
        latency = global_input(rig, InputKind.LATENCY)
        assert latency.state is DataState.UNKNOWN
        assert rig.hub.view.global_verdict().state is GlobalState.UNKNOWN
        # nothing was measured, so no latency is abnormal: freshness just cannot be proven
        assert rig.hub.view.global_verdict().ntc_codes == (NoTradeCode.STALE_MARKET_DATA,)
        for symbol in (BTC, TSLA):
            assert not rig.hub.view.verdict(symbol).gate_open
        assert rig.hub.diagnostics().clock.rounds_without_sample >= 1
        # the clock comes back: the next round is within a minute
        del rig.rest.broken["time"]
        await rig.hold(75)
        assert rig.hub.view.global_verdict().state is GlobalState.OK
        assert rig.hub.view.verdict(BTC).gate_open

    run(rig, main)


def test_the_clock_is_measured_again_every_five_minutes_and_probed_every_minute() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(305)
        counters = rig.hub.diagnostics().clock
        assert counters.rounds == 2  # at the start and at 300 s
        assert 4 <= counters.probes - 2 * 8 <= 5  # one probe a minute in between

    run(rig, main)


# --- the connection keeps breaking -------------------------------------------------------------


def test_repeated_reconnects_are_a_storm_that_closes_the_gate() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(15)
        warned = False
        for attempt in range(5):
            for peer in rig.peers(FSTREAM_PUBLIC):
                peer.reset_peer()
            await rig.hold(2**attempt + 3)
            state = global_input(rig, InputKind.RECONNECTS).state
            if attempt == 2:
                warned = state is DataState.LAGGING
        assert warned  # three reconnects in the window warn
        reconnects = global_input(rig, InputKind.RECONNECTS)
        assert reconnects.state is DataState.STALE
        assert reconnects.reasons == (Reason.RECONNECT_STORM,)
        assert rig.hub.view.global_verdict().state is GlobalState.NO_TRADE
        assert not rig.hub.view.verdict(BTC).gate_open

    run(rig, main)


# --- the publisher is paced --------------------------------------------------------------------


def test_the_publisher_runs_once_per_second_and_does_not_catch_up_after_a_stall() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(5)
        first = rig.hub.diagnostics().publisher_passes
        await rig.hold(30)
        assert 29 <= rig.hub.diagnostics().publisher_passes - first <= 31
        before = rig.hub.diagnostics().publisher_passes
        await rig.driver.stall(20 * S)  # a blocked loop: nothing runs for 20 s
        await rig.driver.settle()
        assert rig.hub.diagnostics().publisher_passes - before <= 2  # one late pass, no burst

    run(rig, main)


def test_a_sleeping_machine_makes_every_symbol_unknown_until_the_feed_is_proven_again() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(20)
        assert rig.hub.view.verdict(BTC).gate_open
        await rig.driver.stall(120 * S)  # the PC slept: the monotonic clock may not count it
        await rig.driver.settle()
        await rig.hold(2)
        diagnostics = rig.hub.diagnostics()
        assert diagnostics.resumes == 1
        assert not rig.hub.view.verdict(BTC).gate_open
        assert global_input(rig, InputKind.RESUME).state is DataState.UNKNOWN
        assert Reason.RESYNC_PENDING in global_input(rig, InputKind.RESUME).reasons
        await rig.hold(120)
        assert global_input(rig, InputKind.RESUME).state is DataState.FRESH
        # the four links that the guard ended count as reconnects: a burst warns, it does not close
        assert rig.hub.view.global_verdict().state in (GlobalState.OK, GlobalState.DEGRADED)
        assert rig.hub.view.verdict(BTC).gate_open

    run(rig, main)


def test_a_throttled_proof_read_is_not_repeated_until_the_time_the_answer_names() -> None:
    rig = make_hub()
    rig.rest.failures["book_tickers"] = [
        MarketRestError(MarketRestFault.THROTTLED, "429", retry_after_ns=45 * S)
    ]

    async def main() -> None:
        await rig.hold(40)
        assert len(rig.rest.calls_of("book_tickers")) == 1  # the one that was throttled
        await rig.hold(15)
        assert len(rig.rest.calls_of("book_tickers")) >= 2

    run(rig, main)


def test_the_feed_is_not_proven_again_while_the_exchange_cannot_be_asked() -> None:
    rig = make_hub()

    async def main() -> None:
        await rig.hold(20)
        rig.rest.broken["book_tickers"] = timeout_error()
        rig.hub.invalidate_all("the user resumed the PC")
        await rig.hold(70)  # every link carries frames again, but no REST proof can be taken
        assert all(link.phase is LinkPhase.LIVE for link in rig.hub.diagnostics().links)
        resume = global_input(rig, InputKind.RESUME)
        assert resume.state is DataState.UNKNOWN
        assert Reason.RESYNC_PENDING in resume.reasons
        assert not rig.hub.view.verdict(BTC).gate_open
        del rig.rest.broken["book_tickers"]
        await rig.hold(70)
        assert global_input(rig, InputKind.RESUME).state is DataState.FRESH
        assert rig.hub.view.verdict(BTC).gate_open

    run(rig, main)


def test_a_depth_frame_the_decoder_refuses_withdraws_its_book_through_the_hub() -> None:
    """Hardening finding H2-1, the wiring: decoder, ingest, the hub's depth namer, the books."""
    rig = make_hub()

    async def main() -> None:
        await rig.hold(15)
        rig.push(FSTREAM_PUBLIC, depth_frame(BTC, 1990, 2005, 1980))
        await rig.hold(2)
        assert verdict_input(rig, BTC, InputKind.BOOK).state is DataState.FRESH
        good = depth_frame(BTC, 2006, 2010, 2005, bids=[(Decimal(1), Decimal(1))])
        twice = good.replace('[["1","1"]]', '[["1","1"],["1","2"]]')  # one price twice
        assert twice != good
        rig.push(FSTREAM_PUBLIC, twice)
        await rig.hold(1)
        assert rig.hub.diagnostics().sync.desyncs.get("DEPTH_LOST") == 1
        assert verdict_input(rig, BTC, InputKind.BOOK).state is not DataState.FRESH

    run(rig, main)


def test_a_book_ticker_the_book_never_reaches_withdraws_the_book_through_the_hub() -> None:
    """Hardening finding H2-1, the general guard: the depth event that would carry the ticker's
    update never arrives (a dead depth stream behind a live bookTicker), the canary flows on."""
    rig = make_hub()

    async def main() -> None:
        await rig.hold(15)
        rig.push(FSTREAM_PUBLIC, depth_frame(BTC, 1990, 2005, 1980))
        await rig.hold(2)
        assert verdict_input(rig, BTC, InputKind.BOOK).state is DataState.FRESH
        rig.push_top(BTC, 2100, stream="btcusdt@bookTicker")
        await rig.hold(4)
        assert rig.hub.diagnostics().sync.desyncs.get("TICKER_AHEAD") == 1
        assert verdict_input(rig, BTC, InputKind.BOOK).state is not DataState.FRESH

    run(rig, main)


def test_books_that_break_together_end_their_connection_and_the_hub_rebuilds_them() -> None:
    rig = make_hub()
    names = (BTC, "ETHUSDT", "XAUUSDT", "BTCUSDT_261225")

    def status() -> LinkStatus:
        return next(s for s in rig.hub.diagnostics().links if s.connection_id == UNIVERSE_TOP_LINK)

    async def main() -> None:
        await rig.hold(15)
        for name in names:
            rig.push(FSTREAM_PUBLIC, depth_frame(name, 1990, 2005, 1980))
        await rig.hold(3)
        first = status().generation
        assert rig.hub.diagnostics().sync.common_cause_events == 0
        for name in names:
            rig.push(FSTREAM_PUBLIC, depth_frame(name, 2100, 2110, 2050))  # a hole in the chain
        await rig.hold(10)
        assert rig.hub.diagnostics().sync.common_cause_events == 1
        assert status().generation > first
        failure = status().last_failure
        assert failure is not None
        assert failure.kind is LinkFailureKind.BOOKS_DESYNC

    run(rig, main)
