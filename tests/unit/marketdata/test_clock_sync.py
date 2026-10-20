"""The clock offset keeper (Phase 3, task T13): the schedule, the failures, the lag monitor.

``ClockSync`` keeps the estimator of ``trader_domain.clock`` fed from the public time read and keeps
the lag monitor told about the newest estimate. The lag of every stream element (rules MD-05 and
MD-06) depends on it: without a usable offset the absolute lag is UNKNOWN and never PASS. The tests
use a fake REST port whose exchange clock runs ahead by a chosen offset, and virtual time.
"""

from dataclasses import dataclass
from itertools import pairwise

import pytest

from tests.unit.marketdata.hubrig import RestWorld, S, drive, make_rest_world
from tests.unit.marketdata.owned_clock_support import OwnedTestClock, owned_test_clock
from tests.unit.marketdata.support import make_policy, run_async
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.test_memory_store import _case, _close, _close_case, _unit
from trader.marketdata.clock_sync import (
    RETRY_INITIAL_NS,
    RETRY_MAX_NS,
    ClockSync,
    RestTimeSource,
)
from trader.marketdata.loopmon import LagMonitor
from trader.risk.memory_store import Committed
from trader_domain.clock import (
    MAX_CONSECUTIVE_FAILURES,
    NS_PER_MS,
    ClockOffsetPolicy,
    OffsetReason,
    TimeSourceError,
)
from trader_domain.clock_service import OwnedRoundStop
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.risk_reservations import empty_ledger

MS = NS_PER_MS
OFFSET_MS = 150
PROBE_INTERVAL_S = 60


@dataclass
class Keeper:
    world: RestWorld
    owned: OwnedTestClock
    lag: LagMonitor
    sync: ClockSync

    @property
    def calls(self) -> int:
        return len(self.world.rest.calls_of("time"))

    def usable(self) -> bool:
        return self.lag.usable

    async def step_at(self, seconds_from_start: float, start_ns: int) -> None:
        """Move to ``start + seconds`` and take one turn of the keeper."""
        target = start_ns + round(seconds_from_start * S)
        now = self.world.clock.monotonic_ns()
        if target > now:
            await self.world.driver.advance(target - now)
        await drive(self.world.driver, self.sync.step(self.world.clock.monotonic_ns()), 0.1)


def make_keeper(
    *,
    round_trip_s: float = 0.0,
    offset_ms: int = OFFSET_MS,
    policy: ClockOffsetPolicy | None = None,
    financial_case: FamilyCase | None = None,
) -> Keeper:
    world = make_rest_world(round_trip_s=round_trip_s)
    world.rest.offset_ns = offset_ms * MS
    owned = owned_test_clock(
        world.rest,
        world.clock,
        policy or ClockOffsetPolicy(),
        states=() if financial_case is None else (financial_case[3],),
        ledgers=() if financial_case is None else (empty_ledger(financial_case[0].book),),
    )
    lag = LagMonitor(make_policy())
    sync = ClockSync(
        owned.service,
        lag,
        world.clock,
        world.waiter,
        probe_interval_s=PROBE_INTERVAL_S,
    )
    return Keeper(world, owned, lag, sync)


def error(fault: MarketRestFault) -> MarketRestError:
    return MarketRestError(fault, "a text that must not travel", retry_after_ns=None)


# --- the time source ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fault", "aborts"),
    [
        (MarketRestFault.THROTTLED, True),
        (MarketRestFault.BANNED, True),
        (MarketRestFault.BUDGET_REFUSED, True),
        (MarketRestFault.TIMEOUT, False),
        (MarketRestFault.UNREACHABLE, False),
        (MarketRestFault.SERVER_ERROR, False),
        (MarketRestFault.UNREADABLE, False),
        (MarketRestFault.REJECTED, False),
    ],
)
def test_a_failed_read_becomes_a_time_source_error_and_a_throttle_ends_the_round(
    fault: MarketRestFault, aborts: bool
) -> None:
    world = make_rest_world(0.0)
    world.rest.failures["time"] = [error(fault)]
    source = RestTimeSource(world.rest)

    async def main() -> None:
        with pytest.raises(TimeSourceError) as caught:
            await drive(world.driver, source.server_time_ms(), 0.1)
        assert caught.value.abort_round is aborts
        assert fault.value in str(caught.value)
        assert "must not travel" not in str(caught.value)

    run_async(main())


def test_the_time_source_returns_the_exchange_milliseconds() -> None:
    world = make_rest_world(0.0)
    world.rest.offset_ns = 5 * S
    source = RestTimeSource(world.rest)

    async def main() -> None:
        asked_at = world.clock.now_utc_ns()
        value = await drive(world.driver, source.server_time_ms(), 0.1)
        assert value == (asked_at + 5 * S) // MS

    run_async(main())


# --- the first round and the estimate ----------------------------------------------------------


def test_the_first_turn_measures_a_round_and_the_lag_monitor_gets_the_offset() -> None:
    keeper = make_keeper()

    async def main() -> None:
        assert not keeper.usable()
        await keeper.step_at(0, keeper.world.clock.monotonic_ns())

    run_async(main())
    policy = ClockOffsetPolicy()
    assert keeper.calls == policy.sample_count
    assert keeper.usable()
    estimate = keeper.sync.estimate()
    assert estimate.offset_ns is not None
    assert abs(estimate.offset_ns - OFFSET_MS * MS) <= MS  # the 1 ms resolution of the answer
    assert keeper.lag.uncertainty_ms is not None
    assert keeper.sync.counters.rounds == 1
    assert keeper.sync.counters.samples_accepted == policy.sample_count
    assert keeper.sync.last_round_mono_ns is not None


def test_the_lag_of_an_element_follows_the_measured_offset() -> None:
    keeper = make_keeper(offset_ms=-120)

    async def main() -> None:
        await keeper.step_at(0, keeper.world.clock.monotonic_ns())

    run_async(main())
    now_utc = keeper.world.clock.now_utc_ns()
    # an element stamped by the exchange 40 ms before "now" on the exchange's clock
    event_ms = (now_utc - 120 * MS) // MS - 40
    lag = keeper.lag.lag_ms(now_utc, event_ms)
    assert lag is not None
    assert lag == pytest.approx(40.0, abs=1.5)


# --- the schedule ------------------------------------------------------------------------------


def test_between_two_rounds_there_is_one_probe_a_minute_and_a_round_every_300_s() -> None:
    keeper = make_keeper()
    samples = ClockOffsetPolicy().sample_count
    resync = ClockOffsetPolicy().resync_interval_s

    async def main() -> None:
        start = keeper.world.clock.monotonic_ns()
        await keeper.step_at(0, start)
        assert keeper.calls == samples
        await keeper.step_at(PROBE_INTERVAL_S - 1, start)
        assert keeper.calls == samples  # not yet
        await keeper.step_at(PROBE_INTERVAL_S, start)
        assert keeper.calls == samples + 1  # one probe, not a round
        await keeper.step_at(2 * PROBE_INTERVAL_S, start)
        assert keeper.calls == samples + 2
        await keeper.step_at(resync, start)
        assert keeper.calls == 2 * samples + 2  # the round of the resync interval
        await keeper.step_at(resync + PROBE_INTERVAL_S - 1, start)
        assert keeper.calls == 2 * samples + 2

    run_async(main())
    assert keeper.sync.counters.rounds == 2


def test_a_second_turn_in_the_same_second_measures_nothing() -> None:
    keeper = make_keeper()

    async def main() -> None:
        start = keeper.world.clock.monotonic_ns()
        await keeper.step_at(0, start)
        calls = keeper.calls
        await keeper.step_at(0.5, start)
        await keeper.step_at(1.0, start)
        assert keeper.calls == calls

    run_async(main())


def test_without_the_keeper_the_estimate_ages_out_and_the_lag_becomes_unknown() -> None:
    keeper = make_keeper()
    max_age = ClockOffsetPolicy().max_sample_age_s

    async def main() -> None:
        start = keeper.world.clock.monotonic_ns()
        await keeper.step_at(0, start)
        assert keeper.usable()
        keeper.world.rest.broken["time"] = error(MarketRestFault.TIMEOUT)
        await keeper.world.driver.seconds(max_age + 1)
        await drive(keeper.world.driver, keeper.sync.step(keeper.world.clock.monotonic_ns()), 0.1)
        assert not keeper.usable()  # an offset that old is not used
        assert OffsetReason.SAMPLES_STALE in keeper.sync.estimate().reasons

    run_async(main())


# --- failures ----------------------------------------------------------------------------------


def test_a_failing_round_stops_after_three_probes_and_waits_5_10_20_s() -> None:
    keeper = make_keeper()
    keeper.world.rest.broken["time"] = error(MarketRestFault.TIMEOUT)

    async def main() -> None:
        start = keeper.world.clock.monotonic_ns()
        await keeper.step_at(0, start)
        assert keeper.calls == MAX_CONSECUTIVE_FAILURES
        await keeper.step_at(4, start)
        assert keeper.calls == MAX_CONSECUTIVE_FAILURES  # still waiting
        await keeper.step_at(5, start)
        assert keeper.calls == 2 * MAX_CONSECUTIVE_FAILURES
        await keeper.step_at(14, start)
        assert keeper.calls == 2 * MAX_CONSECUTIVE_FAILURES  # 5 s + 10 s
        await keeper.step_at(15, start)
        assert keeper.calls == 3 * MAX_CONSECUTIVE_FAILURES

    run_async(main())
    assert RETRY_INITIAL_NS == 5 * S
    assert keeper.sync.counters.rounds_without_sample == 3
    assert not keeper.usable()


def test_the_wait_after_failures_never_exceeds_a_minute() -> None:
    keeper = make_keeper()
    keeper.world.rest.broken["time"] = error(MarketRestFault.SERVER_ERROR)

    async def main() -> None:
        start = keeper.world.clock.monotonic_ns()
        for second in range(600):
            await keeper.step_at(second, start)

    run_async(main())
    times = [call.at_mono_ns for call in keeper.world.rest.calls_of("time")]
    rounds = [times[index] for index in range(0, len(times), MAX_CONSECUTIVE_FAILURES)]
    gaps = [later - earlier for earlier, later in pairwise(rounds)]
    assert gaps
    assert max(gaps) <= RETRY_MAX_NS + S  # one tick of slack
    assert min(gaps) >= RETRY_INITIAL_NS
    assert len(rounds) < 20  # about 5 + 10 + 20 + 40 and then a minute apart: no hammering


def test_a_throttled_answer_ends_the_round_at_once() -> None:
    keeper = make_keeper()
    keeper.world.rest.broken["time"] = error(MarketRestFault.THROTTLED)

    async def main() -> None:
        await keeper.step_at(0, keeper.world.clock.monotonic_ns())

    run_async(main())
    assert keeper.calls == 1


def test_a_recovery_after_failures_resets_the_wait() -> None:
    keeper = make_keeper()
    keeper.world.rest.broken["time"] = error(MarketRestFault.TIMEOUT)

    async def main() -> None:
        start = keeper.world.clock.monotonic_ns()
        await keeper.step_at(0, start)
        del keeper.world.rest.broken["time"]
        await keeper.step_at(5, start)
        assert keeper.usable()
        # the next probe is due a minute after the round, not after the old failure wait
        calls = keeper.calls
        await keeper.step_at(5 + PROBE_INTERVAL_S - 1, start)
        assert keeper.calls == calls
        await keeper.step_at(5 + PROBE_INTERVAL_S, start)
        assert keeper.calls == calls + 1

    run_async(main())


def test_an_estimate_that_is_too_uncertain_is_not_used_and_is_not_repeated_every_second() -> None:
    keeper = make_keeper(round_trip_s=2.5)  # an uncertainty of 1.25 s is above the cap of 1 s

    async def main() -> None:
        start = keeper.world.clock.monotonic_ns()
        await drive(keeper.world.driver, keeper.sync.step(start), 21)
        assert OffsetReason.UNCERTAINTY_TOO_LARGE in keeper.sync.estimate().reasons
        assert not keeper.usable()
        rounds = keeper.sync.counters.rounds
        await drive(keeper.world.driver, keeper.sync.step(keeper.world.clock.monotonic_ns()), 0.1)
        assert keeper.sync.counters.rounds == rounds  # it waits, it does not retry at once

    run_async(main())


# --- invalidation ------------------------------------------------------------------------------


def test_invalidate_makes_the_lag_unknown_at_once_and_measures_again_on_the_next_turn() -> None:
    keeper = make_keeper()

    async def main() -> None:
        start = keeper.world.clock.monotonic_ns()
        await keeper.step_at(0, start)
        assert keeper.usable()
        keeper.sync.invalidate()
        assert not keeper.usable()
        assert OffsetReason.INVALIDATED in keeper.sync.estimate().reasons
        calls = keeper.calls
        await keeper.step_at(1, start)  # no waiting for the schedule
        assert keeper.calls == calls + ClockOffsetPolicy().sample_count
        assert keeper.usable()

    run_async(main())
    assert keeper.sync.counters.invalidations == 1


def test_invalidate_clears_a_failure_wait() -> None:
    keeper = make_keeper()
    keeper.world.rest.broken["time"] = error(MarketRestFault.TIMEOUT)

    async def main() -> None:
        start = keeper.world.clock.monotonic_ns()
        await keeper.step_at(0, start)
        del keeper.world.rest.broken["time"]
        keeper.sync.invalidate()
        await keeper.step_at(1, start)  # well before the 5 s of the failure wait
        assert keeper.usable()

    run_async(main())


def test_measure_now_runs_a_round_whatever_the_schedule_says() -> None:
    keeper = make_keeper()

    async def main() -> None:
        report = await drive(keeper.world.driver, keeper.sync.measure_now(), 0.1)
        assert report.installed == ClockOffsetPolicy().sample_count
        assert keeper.usable()

    run_async(main())


def test_the_probe_interval_is_a_positive_int() -> None:
    world = make_rest_world(0.0)
    owned = owned_test_clock(world.rest, world.clock, ClockOffsetPolicy())
    for bad in (0, -1, 1.5, True):
        with pytest.raises(ValueError, match="probe_interval_s"):
            ClockSync(
                owned.service,
                LagMonitor(make_policy()),
                world.clock,
                world.waiter,
                probe_interval_s=bad,  # type: ignore[arg-type]
            )


def test_actual_single_stale_has_completion_backoff_and_only_stale_credit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    keeper = make_keeper(financial_case=case)
    response_times: list[int] = []
    original = keeper.world.rest.fetch_server_time

    async def main() -> None:
        start = keeper.world.clock.monotonic_ns()
        await keeper.step_at(0, start)
        prepared = _unit(keeper.owned.repository, case)

        async def stale_time() -> int:
            value = await original()
            response_times.append(keeper.world.clock.monotonic_ns())
            result = keeper.owned.repository.commit(prepared)
            assert isinstance(result, Committed)
            return value

        first_round = keeper.sync.last_round_mono_ns
        before = keeper.sync.counters
        await keeper.world.driver.seconds(PROBE_INTERVAL_S)
        keeper.world.rest.round_trip_ns = 7 * S
        monkeypatch.setattr(keeper.world.rest, "fetch_server_time", stale_time)
        probe_start = keeper.world.clock.monotonic_ns()
        await drive(keeper.world.driver, keeper.sync.step(probe_start), 7)
        completion = response_times[-1]
        assert completion == probe_start + 7 * S
        assert keeper.world.clock.monotonic_ns() == completion
        after = keeper.sync.counters
        assert after.probes == before.probes + 1
        assert after.stale_candidates == 1
        assert after.samples_accepted == before.samples_accepted
        assert after.probe_failures == before.probe_failures
        assert after.probes_rejected == before.probes_rejected
        assert keeper.sync.last_round_mono_ns == first_round
        assert keeper.owned.service.estimate().usable_for_signing
        winner = keeper.owned.repository.read(case[0].book)
        assert keeper.sync._next_attempt_ns == completion + 5 * S
        calls = keeper.calls
        keeper.world.rest.round_trip_ns = 0
        await keeper.world.driver.advance(
            completion + 5 * S - 1 - keeper.world.clock.monotonic_ns()
        )
        await drive(keeper.world.driver, keeper.sync.step(keeper.world.clock.monotonic_ns()), 0)
        assert keeper.world.clock.monotonic_ns() == completion + 5 * S - 1
        assert keeper.calls == calls
        await keeper.world.driver.advance(1)
        await drive(keeper.world.driver, keeper.sync.step(keeper.world.clock.monotonic_ns()), 0)
        assert keeper.calls == calls + 1
        assert keeper.world.rest.calls_of("time")[-1].at_mono_ns == completion + 5 * S
        assert keeper.owned.repository.read(case[0].book) == winner

    run_async(main())


def test_real_round_install_then_stale_keeps_history_credit_without_success_timestamp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    keeper = make_keeper(policy=ClockOffsetPolicy(sample_count=3), financial_case=case)
    original = keeper.world.rest.fetch_server_time
    calls = 0
    response_times: list[int] = []

    async def main() -> None:
        nonlocal calls
        await drive(keeper.world.driver, keeper.sync.measure_now(), 0)
        previous_round = keeper.sync.last_round_mono_ns
        assert previous_round is not None
        await keeper.world.driver.advance(S)
        before = keeper.sync.counters
        prepared = _unit(keeper.owned.repository, case)

        async def second_stale() -> int:
            nonlocal calls
            value = await original()
            calls += 1
            response_times.append(keeper.world.clock.monotonic_ns())
            if calls == 2:
                result = keeper.owned.repository.commit(prepared)
                assert isinstance(result, Committed)
            return value

        monkeypatch.setattr(keeper.world.rest, "fetch_server_time", second_stale)
        report = await drive(keeper.world.driver, keeper.sync.measure_now(), 0)
        completion = response_times[-1]
        assert completion > previous_round
        assert keeper.world.clock.monotonic_ns() == completion
        assert (
            report.attempted,
            report.installed,
            report.stale_candidates,
            report.failed,
            report.rejected,
        ) == (2, 1, 1, 0, 0)
        assert report.stop is OwnedRoundStop.OWNER_CHANGED
        assert keeper.sync.last_round_mono_ns == previous_round
        assert keeper.sync.counters.samples_accepted == before.samples_accepted + 1
        assert keeper.sync.counters.stale_candidates == 1
        assert keeper.sync.counters.rounds_without_sample == 0
        assert keeper.sync._next_attempt_ns == completion + 5 * S
        assert keeper.owned.service.estimate().usable_for_signing
        winner = keeper.owned.repository.read(case[0].book)
        deadline = completion + 5 * S
        await keeper.world.driver.advance(deadline - 1 - keeper.world.clock.monotonic_ns())
        await drive(keeper.world.driver, keeper.sync.step(keeper.world.clock.monotonic_ns()), 0)
        assert calls == 2
        assert keeper.world.clock.monotonic_ns() == deadline - 1
        await keeper.world.driver.advance(1)
        await drive(keeper.world.driver, keeper.sync.step(keeper.world.clock.monotonic_ns()), 0)
        assert calls == 5
        assert [call.at_mono_ns for call in keeper.world.rest.calls_of("time")[-3:]] == [
            deadline
        ] * 3
        assert keeper.sync.counters.rounds == before.rounds + 2
        assert keeper.owned.repository.read(case[0].book) == winner

    run_async(main())


def test_actual_repeated_stale_uses_capped_backoff_not_network_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    keeper = make_keeper(policy=ClockOffsetPolicy(sample_count=1), financial_case=case)
    original = keeper.world.rest.fetch_server_time
    publication = 0

    async def stale() -> int:
        nonlocal publication
        value = await original()
        publication += 1
        prepared = _close(keeper.owned.repository, _close_case(identity=100 + publication))
        winner = keeper.owned.repository.commit(prepared)
        assert isinstance(winner, Committed)
        return value

    async def main() -> None:
        await drive(keeper.world.driver, keeper.sync.measure_now(), 0)
        monkeypatch.setattr(keeper.world.rest, "fetch_server_time", stale)
        actual_starts: list[int] = []
        for index, seconds in enumerate((5, 10, 20, 40, 60, 60)):
            now = keeper.world.clock.monotonic_ns()
            if index == 0:
                report = await drive(keeper.world.driver, keeper.sync.measure_now(), 0)
                assert report.stop is OwnedRoundStop.OWNER_CHANGED
            else:
                await drive(keeper.world.driver, keeper.sync.step(now), 0)
            actual_starts.append(keeper.world.rest.calls_of("time")[-1].at_mono_ns)
            assert actual_starts[-1] == now
            assert keeper.world.clock.monotonic_ns() == now
            assert keeper.sync._next_attempt_ns == now + seconds * S
            assert keeper.owned.service.estimate().usable_for_signing
            await keeper.world.driver.advance(seconds * S)
        assert keeper.sync.counters.stale_candidates == 6
        assert keeper.sync.counters.samples_accepted == 1
        assert keeper.sync.counters.probe_failures == 0
        assert [later - earlier for earlier, later in pairwise(actual_starts)] == [
            5 * S,
            10 * S,
            20 * S,
            40 * S,
            60 * S,
        ]
        monkeypatch.setattr(keeper.world.rest, "fetch_server_time", original)
        recovery_start = keeper.world.clock.monotonic_ns()
        await drive(keeper.world.driver, keeper.sync.step(recovery_start), 0)
        assert keeper.world.rest.calls_of("time")[-1].at_mono_ns == actual_starts[-1] + 60 * S
        assert keeper.sync.counters.samples_accepted == 2
        assert keeper.sync._failures == 0

    run_async(main())


def test_clock_owner_invalidation_survives_failing_lag_mirror(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    keeper = make_keeper()

    async def initial() -> None:
        await keeper.step_at(0, keeper.world.clock.monotonic_ns())

    run_async(initial())
    error = RuntimeError("synthetic lag mirror failure")

    def fail(_estimate: object) -> None:
        raise error

    monkeypatch.setattr(keeper.lag, "set_estimate", fail)
    with pytest.raises(RuntimeError) as caught:
        keeper.sync.invalidate()
    assert caught.value is error
    assert keeper.owned.owner.capture().snapshot.invalidated
    assert keeper.owned.owner.capture().snapshot.samples == ()
