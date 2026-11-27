"""The watchdogs and the resume guard (task T11): silence, the first frame, sleep and clock steps.

"Silence is not health" and "a quiet symbol is not a dead link": the canary stream of a connection
flows at least once per second, so ITS silence (not a symbol's) condemns the connection. These tests
move a virtual clock to the exact nanosecond of each limit.
"""

from collections.abc import Awaitable, Callable

from tests.unit.marketdata.hubkit import (
    DSTREAM_MARKET,
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    MS,
    Rig,
    S,
    book_ticker_text,
    make_rig,
)
from tests.unit.marketdata.support import run_async
from trader.marketdata.link import LinkFailureKind
from trader_domain.market_quality import DataState, LinkPhase, Reason, evaluate_connection

MARKET = (FSTREAM_MARKET,)


def run(rig: Rig, scenario: Callable[[], Awaitable[None]], watched: tuple[str, ...] = ()) -> None:
    async def main() -> None:
        rig.carry(list(watched))
        async with rig.supervisor:
            await scenario()

    run_async(main())


def verdict(rig: Rig, key: object = FSTREAM_PUBLIC) -> tuple[DataState, tuple[Reason, ...]]:
    result = evaluate_connection(rig.facts(key), rig.policy, rig.clock.monotonic_ns())  # type: ignore[arg-type]
    return result.state, result.reasons


def kinds(rig: Rig, link: str) -> list[LinkFailureKind]:
    return [failure.kind for name, _, failure in rig.listener.lost if name == link]


async def live_with_a_canary(rig: Rig) -> int:
    """Run until the public link is live, give it a canary frame now; return the frame's moment."""
    await rig.hold(2)
    rig.push_canary(FSTREAM_PUBLIC)
    await rig.driver.settle()
    return rig.clock.monotonic_ns()


# --- the silence of a canary stream ------------------------------------------------------------


def test_a_silent_canary_is_disconnected_one_nanosecond_after_three_seconds_and_not_before() -> (
    None
):
    rig = make_rig()
    limit = rig.policy.conn_silence_ms * MS

    async def scenario() -> None:
        received = await live_with_a_canary(rig)
        assert verdict(rig)[0] is DataState.FRESH
        await rig.driver.advance(received + limit - rig.clock.monotonic_ns())
        assert verdict(rig) == (DataState.FRESH, ())  # exactly 3000 ms of silence is still alive
        await rig.driver.advance(1)
        state, reasons = verdict(rig)
        assert state is DataState.DISCONNECTED
        assert reasons == (Reason.CONNECTION_SILENT,)
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE  # the verdict is not the teardown

    run(rig, scenario)
    assert kinds(rig, "fstream/public") == []


def test_a_canary_frame_at_any_moment_brings_the_link_back_to_fresh() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await live_with_a_canary(rig)
        await rig.driver.seconds(5)
        assert verdict(rig)[0] is DataState.DISCONNECTED
        rig.push_canary(FSTREAM_PUBLIC)
        await rig.driver.settle()
        assert verdict(rig)[0] is DataState.FRESH

    run(rig, scenario)
    assert kinds(rig, "fstream/public") == []


def test_a_canary_silence_is_torn_down_after_fifteen_seconds_and_not_before() -> None:
    rig = make_rig()
    abort = rig.settings.silence_abort_s * S

    async def scenario() -> None:
        received = await live_with_a_canary(rig)
        await rig.hold((received + abort - rig.clock.monotonic_ns()) / S, keys=MARKET)
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE  # exactly 15 s: alive
        assert kinds(rig, "fstream/public") == []
        await rig.hold(1.5, keys=MARKET)  # the next tick of the watchdog is one second away at most
        assert kinds(rig, "fstream/public") == [LinkFailureKind.SILENT]
        assert rig.status(FSTREAM_PUBLIC).phase is not LinkPhase.LIVE
        await rig.hold(3, keys=MARKET)
        assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 2  # and it connected again

    run(rig, scenario)
    assert "abort fstream.test/public/stream#1" in rig.events


def test_the_silence_limit_follows_the_setting() -> None:
    rig = make_rig(settings_overrides={"silence_abort_s": 30})

    async def scenario() -> None:
        received = await live_with_a_canary(rig)
        await rig.hold((received + 29 * S - rig.clock.monotonic_ns()) / S, keys=MARKET)
        assert kinds(rig, "fstream/public") == []
        await rig.hold(3, keys=MARKET)
        assert kinds(rig, "fstream/public") == [LinkFailureKind.SILENT]

    run(rig, scenario)


def test_a_quiet_symbol_is_not_a_dead_link() -> None:
    """Ten minutes of silence of one symbol, while the heartbeat flows, change nothing."""
    rig = make_rig()
    rig.canary_symbol = "ETHUSDT"  # the heartbeat rows are ETHUSDT's; BTCUSDT never sends anything
    states: set[DataState] = set()

    async def scenario() -> None:
        await rig.hold(2)
        for _ in range(600):
            rig.push_canary(FSTREAM_PUBLIC, FSTREAM_MARKET)
            await rig.driver.seconds(1)
            states.add(verdict(rig)[0])
            states.add(verdict(rig, FSTREAM_MARKET)[0])
        btc = rig.store.snapshot("BTCUSDT")
        eth = rig.store.snapshot("ETHUSDT")
        assert btc is not None
        assert eth is not None
        assert btc.top is None
        assert btc.mark is None
        assert eth.top is not None  # the heartbeat itself is real data
        assert rig.status(FSTREAM_PUBLIC).counters.canary_frames == 600

    run(rig, scenario, ("BTCUSDT",))
    assert states <= {DataState.FRESH, DataState.UNKNOWN}
    assert DataState.DISCONNECTED not in states
    assert rig.listener.lost == []
    assert rig.supervisor.resumes == 0
    assert rig.supervisor.reconnect_times() == ()
    assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 1
    assert len(rig.endpoint(FSTREAM_MARKET).peers) == 1


def test_frames_of_other_streams_do_not_keep_a_link_alive() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await live_with_a_canary(rig)
        for index in range(20):  # a busy symbol, but no canary frame
            rig.endpoint(FSTREAM_PUBLIC).push_text(
                book_ticker_text("BTCUSDT", 100 + index, rig.now_ms)
            )
            await rig.hold(1, keys=MARKET)
        await rig.hold(1, keys=MARKET)

    run(rig, scenario, ("BTCUSDT",))
    assert kinds(rig, "fstream/public") == [LinkFailureKind.SILENT]


def test_a_subscription_that_delivers_after_nine_seconds_is_kept() -> None:
    rig = make_rig()
    deadline = rig.policy.first_msg_deadline_ms * MS

    async def scenario() -> None:
        await rig.driver.seconds(2)
        acked = rig.facts(FSTREAM_PUBLIC).acked_mono_ns
        assert acked is not None
        await rig.hold((acked + deadline - 1 * S - rig.clock.monotonic_ns()) / S, keys=MARKET)
        rig.push_canary(FSTREAM_PUBLIC)  # one second before the first-frame deadline
        await rig.driver.settle()
        assert verdict(rig)[0] is DataState.FRESH
        await rig.hold(30, keys=(FSTREAM_PUBLIC, FSTREAM_MARKET))
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE

    run(rig, scenario)
    assert kinds(rig, "fstream/public") == []


def test_a_message_that_is_never_answered_ends_the_link() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).auto_ack = False

    async def scenario() -> None:
        await rig.hold(9, keys=MARKET)
        assert kinds(rig, "fstream/public") == []
        await rig.hold(4, keys=MARKET)
        assert kinds(rig, "fstream/public") == [LinkFailureKind.NO_REPLY]

    run(rig, scenario)


# --- sleep, stalls and clock steps -------------------------------------------------------------


def test_a_clock_step_makes_the_hub_distrust_everything_and_reconnect_every_link() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.hold(2)
        ms = rig.now_ms
        rig.endpoint(FSTREAM_PUBLIC).push_text(
            book_ticker_text("BTCUSDT", 5, ms, stream="!bookTicker")
        )
        rig.push_canary(FSTREAM_MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET)
        await rig.driver.seconds(1)
        snapshot = rig.store.snapshot("BTCUSDT")
        assert snapshot is not None
        assert snapshot.top is not None
        assert snapshot.mark is not None
        assert rig.store.epoch == 0
        rig.clock.step_utc_ns(3600 * S)  # an operator fixes the time service: +1 hour
        await rig.driver.seconds(1)  # the guard ticks once per second
        assert rig.supervisor.resumes == 1
        assert rig.store.epoch == 1
        last = rig.store.last_invalidation
        assert last is not None
        assert "LOOP_STARVED_OR_RESUMED CLOCK_STEP" in last.reason
        after = rig.store.snapshot("BTCUSDT")
        assert after is not None
        assert (after.top, after.mark) == (None, None)  # nothing from before is served
        assert rig.view.verdict("BTCUSDT").state is DataState.UNKNOWN
        assert rig.view.verdict("BTCUSDT").gate_open is False
        for key in (FSTREAM_PUBLIC, FSTREAM_MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET):
            assert rig.status(key).phase is not LinkPhase.LIVE
        await rig.hold(10, keys=(FSTREAM_PUBLIC, FSTREAM_MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET))
        for key in (FSTREAM_PUBLIC, FSTREAM_MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET):
            assert rig.status(key).phase is LinkPhase.LIVE
            assert len(rig.endpoint(key).peers) == 2
        assert rig.supervisor.resumes == 1  # and the guard is quiet again

    run(rig, scenario, ("BTCUSD_PERP",))
    for name in ("fstream/public", "fstream/market", "dstream/public", "dstream/market"):
        assert kinds(rig, name) == [LinkFailureKind.RESUME], name


def test_a_stalled_event_loop_is_found_as_a_late_tick() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.hold(2)
        rig.push_canary()
        await rig.driver.settle()
        await rig.driver.stall(
            10 * S
        )  # the loop was blocked for ten seconds: no canary silence yet
        await rig.driver.seconds(1)
        assert rig.supervisor.resumes == 1
        last = rig.store.last_invalidation
        assert last is not None
        assert "LATE_TICK" in last.reason

    run(rig, scenario)
    for name in ("fstream/public", "fstream/market"):
        assert kinds(rig, name) == [LinkFailureKind.RESUME], name


def test_the_silence_watchdog_reads_the_monotonic_clock_only() -> None:
    """A step of the wall clock is the guard's business: it must not look like canary silence."""
    rig = make_rig()

    async def scenario() -> None:
        await rig.hold(2)
        rig.push_canary()
        await rig.driver.settle()
        rig.clock.step_utc_ns(24 * 3600 * S)
        await rig.driver.seconds(1.5)

    run(rig, scenario)
    for name in ("fstream/public", "fstream/market"):
        assert kinds(rig, name) == [LinkFailureKind.RESUME], name  # never SILENT


def test_ordinary_time_never_trips_the_guard() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.hold(300, step_s=5)

    run(rig, scenario)
    assert rig.supervisor.resumes == 0
    assert rig.store.epoch == 0


def test_a_bug_met_while_reacting_to_a_resume_does_not_stop_the_guard() -> None:
    rig = make_rig()
    calls: list[str] = []
    original = rig.store.invalidate_all

    def broken(reason: str) -> int:
        calls.append(reason)
        if len(calls) == 1:
            raise RuntimeError("bug in the store")
        return original(reason)

    rig.store.invalidate_all = broken  # type: ignore[method-assign]

    async def scenario() -> None:
        await rig.hold(2)
        rig.clock.step_utc_ns(3600 * S)
        await rig.driver.seconds(1)
        assert rig.supervisor.crashes.count == 1
        assert "resume guard: RuntimeError" in rig.supervisor.crashes.samples[0]
        rig.clock.step_utc_ns(3600 * S)  # the guard is still there for the next one
        await rig.driver.seconds(1)
        assert len(calls) == 2
        assert rig.store.epoch == 1

    run(rig, scenario)
