"""Reconnecting (task T11): backoff, the one attempt per second, Retry-After, bans, the hourly cap.

The exchange can ban an IP that connects too often (BX-RL-06) and answers a handshake with 429 or
418 (BX-RL-03); the supervisor must therefore wait, never spin. Time is virtual: the tests read the
exact moments of the connect attempts from the recording transport. A link that is not fed canary
frames is torn down after about 12 seconds (its subscription delivers nothing), so every scenario
that runs longer keeps the links it does not test alive with ``rig.hold``.
"""

from collections.abc import Awaitable, Callable
from itertools import pairwise

from tests.unit.marketdata.hubkit import (
    DSTREAM_MARKET,
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    Rig,
    S,
    make_rig,
)
from tests.unit.marketdata.support import run_async
from trader.marketdata.link import HealthFlag
from trader_domain.market_models import StreamHost
from trader_domain.market_quality import LinkPhase
from trader_domain.stream_seam import (
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
)

HOUR = 3600 * S
MARKET = (FSTREAM_MARKET,)


def run(rig: Rig, scenario: Callable[[], Awaitable[None]], watched: tuple[str, ...] = ()) -> None:
    async def main() -> None:
        rig.carry(list(watched))
        async with rig.supervisor:
            await scenario()

    run_async(main())


def seconds_between(stamps: list[int]) -> list[float]:
    return [(later - earlier) / S for earlier, later in pairwise(stamps)]


# --- the backoff -------------------------------------------------------------------------------


def test_the_wait_between_attempts_doubles_from_one_second_to_sixty_and_stays() -> None:
    rig = make_rig(jitter=1.0)
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(503, times=None)

    async def scenario() -> None:
        await rig.hold(260, keys=MARKET)

    run(rig, scenario)
    attempts = rig.transport.attempts(FSTREAM_PUBLIC)
    assert seconds_between(attempts)[:9] == [1, 2, 4, 8, 16, 32, 60, 60, 60]
    assert attempts[0] == rig.transport.attempts(FSTREAM_MARKET)[0] + S  # one attempt per second


def test_the_jitter_takes_between_half_and_all_of_each_wait() -> None:
    rig = make_rig(jitter=0.0)
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(503, times=None)

    async def scenario() -> None:
        await rig.hold(100, keys=MARKET)

    run(rig, scenario)
    gaps = seconds_between(rig.transport.attempts(FSTREAM_PUBLIC))
    # the waits are 0.5, 1, 2, 4, 8, 16 s; the first is lengthened to the 1 s a host allows
    assert gaps[:6] == [1, 1, 2, 4, 8, 16]
    assert rig.jitter.calls >= 6


def test_a_connection_that_dies_within_a_minute_does_not_reset_the_backoff() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.hold(2, keys=MARKET)
        for index in range(4):
            attempts = rig.transport.attempts(FSTREAM_PUBLIC)
            assert len(attempts) == index + 1
            await rig.hold((attempts[index] + 5 * S - rig.clock.monotonic_ns()) / S, keys=MARKET)
            assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.LIVE  # it was up for five seconds
            rig.peer(FSTREAM_PUBLIC).reset_peer()
            await rig.hold((1 << index) + 0.5, keys=MARKET)  # the wait of this failure: 1, 2, 4, 8

    run(rig, scenario)
    gaps = seconds_between(rig.transport.attempts(FSTREAM_PUBLIC))
    assert gaps[:3] == [6, 7, 9]  # five seconds up, then 1, 2 and 4 seconds of waiting
    assert len(rig.transport.attempts(FSTREAM_PUBLIC)) == 5


def test_after_a_minute_up_the_wait_starts_from_one_second_again() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.hold(2, keys=MARKET)
        for index in range(2):  # two quick failures: the next wait would be 4 seconds
            attempts = rig.transport.attempts(FSTREAM_PUBLIC)
            await rig.hold((attempts[index] + 5 * S - rig.clock.monotonic_ns()) / S, keys=MARKET)
            rig.peer(FSTREAM_PUBLIC).reset_peer()
            await rig.hold(3, keys=MARKET)
        assert len(rig.transport.attempts(FSTREAM_PUBLIC)) == 3
        third = rig.transport.attempts(FSTREAM_PUBLIC)[2]
        await rig.hold((third + 70 * S - rig.clock.monotonic_ns()) / S)  # 70 seconds up
        rig.peer(FSTREAM_PUBLIC).reset_peer()
        await rig.hold(3, keys=MARKET)

    run(rig, scenario)
    attempts = rig.transport.attempts(FSTREAM_PUBLIC)
    assert len(attempts) == 4
    assert (attempts[3] - attempts[2]) / S == 71  # 70 seconds up, then ONE second of waiting


def test_the_attempts_to_one_host_are_at_least_one_second_apart_whoever_makes_them() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(503, times=None)
    rig.endpoint(FSTREAM_MARKET).refuse_handshake(503, times=None)

    async def scenario() -> None:
        await rig.driver.seconds(150)

    run(rig, scenario)
    merged = sorted(
        stamp for key in (FSTREAM_PUBLIC, FSTREAM_MARKET) for stamp in rig.transport.attempts(key)
    )
    assert len(merged) > 12
    assert min(later - earlier for earlier, later in pairwise(merged)) >= S


def test_a_plain_failure_tells_the_rate_limit_sink_nothing() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(500, times=1)

    async def scenario() -> None:
        await rig.hold(10, keys=MARKET)

    run(rig, scenario)
    assert rig.sink.throttles == []
    assert HealthFlag.RATE_LIMITED not in rig.supervisor.flags()


# --- 429, 418 and the faults no retry repairs --------------------------------------------------


def test_a_429_waits_for_the_retry_after_header_and_tells_the_sink() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(429, retry_after_s=45, times=1)
    seen: list[set[HealthFlag]] = []

    async def scenario() -> None:
        await rig.hold(20)
        seen.append(set(rig.supervisor.flags()))
        assert len(rig.transport.attempts(FSTREAM_PUBLIC)) == 1
        await rig.hold(40)
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.LIVE
        seen.append(set(rig.supervisor.flags()))

    run(rig, scenario)
    first, second = rig.transport.attempts(FSTREAM_PUBLIC)[:2]
    assert second - first == 45 * S
    assert rig.sink.throttles == [(StreamHost.FSTREAM, 429, 45)]
    assert seen[0] == {HealthFlag.RATE_LIMITED}
    assert seen[1] == set()  # cleared when the link is live again


def test_a_429_without_a_header_waits_30_seconds_and_a_418_waits_120() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(429, times=1)
    rig.endpoint(FSTREAM_MARKET).refuse_handshake(418, times=1)

    async def scenario() -> None:
        await rig.hold(200)

    run(rig, scenario)
    public = rig.transport.attempts(FSTREAM_PUBLIC)
    market = rig.transport.attempts(FSTREAM_MARKET)
    # the 418 of fstream/market (at t=0) bans every host: the 429 link (second, at t>=1) also waits
    assert (market[1] - market[0]) / S == 120
    assert public[1] >= market[0] + 120 * S
    assert (StreamHost.FSTREAM, 429, None) in rig.sink.throttles
    assert (StreamHost.FSTREAM, 418, None) in rig.sink.throttles


def test_a_429_without_a_header_alone_waits_30_seconds() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(429, times=1)

    async def scenario() -> None:
        await rig.hold(60)

    run(rig, scenario)
    public = rig.transport.attempts(FSTREAM_PUBLIC)
    assert (public[1] - public[0]) / S == 30


def test_the_wait_is_never_shorter_than_the_backoff_even_with_a_short_retry_after() -> None:
    rig = make_rig()
    endpoint = rig.endpoint(FSTREAM_PUBLIC)
    endpoint.refuse_handshake(503, times=7)  # the backoff climbs to 60 s
    endpoint.refuse_handshake(429, retry_after_s=5, times=1)  # the eighth refusal

    async def scenario() -> None:
        await rig.hold(400, keys=MARKET)

    run(rig, scenario)
    gaps = seconds_between(rig.transport.attempts(FSTREAM_PUBLIC))
    assert gaps[:7] == [1, 2, 4, 8, 16, 32, 60]
    assert gaps[7] == 60  # Retry-After 5 s still waits for the backoff of 60 s
    assert rig.sink.throttles == [(StreamHost.FSTREAM, 429, 5)]


def test_a_418_blocks_every_host_until_the_ban_is_over() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(418, times=1)

    async def scenario() -> None:
        await rig.hold(10, keys=MARKET)
        assert rig.facts(DSTREAM_PUBLIC).phase is LinkPhase.LIVE
        rig.peer(DSTREAM_PUBLIC).reset_peer()  # dstream drops: it wants to come back after 1 s
        await rig.hold(115, keys=(*MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET))

    run(rig, scenario, ("BTCUSD_PERP",))
    ban_started = rig.transport.attempts(FSTREAM_PUBLIC)[0]
    attempts = rig.transport.attempts(DSTREAM_PUBLIC)
    assert len(attempts) == 2
    assert attempts[1] >= ban_started + 120 * S  # not at 11 seconds: the IP ban covers dstream too
    assert attempts[1] < ban_started + 125 * S


def test_a_429_does_not_block_the_other_host() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(429, retry_after_s=100, times=1)
    alive = (*MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET)

    async def scenario() -> None:
        await rig.hold(10, keys=alive)
        rig.peer(DSTREAM_PUBLIC).reset_peer()
        await rig.hold(10, keys=alive)
        assert rig.facts(DSTREAM_PUBLIC).phase is LinkPhase.LIVE

    run(rig, scenario, ("BTCUSD_PERP",))
    attempts = rig.transport.attempts(DSTREAM_PUBLIC)
    assert len(attempts) == 2
    assert (attempts[1] - attempts[0]) / S < 15


def test_a_refusal_waits_300_seconds_and_shows_the_operator_a_flag_until_the_link_is_live() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(403, times=1)
    flags: list[frozenset[HealthFlag]] = []

    async def scenario() -> None:
        await rig.hold(100, keys=MARKET)
        flags.append(rig.supervisor.flags())
        assert rig.status(FSTREAM_PUBLIC).flags == {HealthFlag.HANDSHAKE_REFUSED}
        await rig.hold(250)
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.LIVE
        flags.append(rig.supervisor.flags())

    run(rig, scenario)
    first, second = rig.transport.attempts(FSTREAM_PUBLIC)[:2]
    assert second - first == 300 * S
    assert flags == [frozenset({HealthFlag.HANDSHAKE_REFUSED}), frozenset()]
    assert rig.sink.throttles == []


def test_a_failed_certificate_and_a_redirect_are_treated_as_refusals() -> None:
    tls = StreamFault(
        StreamFaultPhase.CONNECT,
        StreamFaultClass.TLS,
        StreamFaultReason.TLS_VERIFY,
        "certificate does not match",
    )
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).fail_connect(tls, times=1)
    rig.endpoint(FSTREAM_MARKET).refuse_handshake(301, times=1)
    seen: list[frozenset[HealthFlag]] = []

    async def scenario() -> None:
        await rig.driver.seconds(60)
        seen.append(rig.supervisor.flags())

    run(rig, scenario)
    assert seen == [frozenset({HealthFlag.TLS_FAILED, HealthFlag.HANDSHAKE_REFUSED})]
    for key in (FSTREAM_PUBLIC, FSTREAM_MARKET):
        assert len(rig.transport.attempts(key)) == 1  # 300 seconds have not passed yet


# --- the hourly cap ----------------------------------------------------------------------------


def test_a_host_never_sees_more_attempts_in_an_hour_than_the_cap_allows() -> None:
    rig = make_rig(settings_overrides={"reconnect_max_per_h": 4})
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(503, times=None)
    rig.endpoint(FSTREAM_MARKET).refuse_handshake(503, times=None)
    capped: list[bool] = []

    async def scenario() -> None:
        for _ in range(180):  # three hours in minutes
            await rig.driver.seconds(60)
            capped.append(HealthFlag.RECONNECT_CAP in rig.supervisor.flags())

    run(rig, scenario)
    stamps = sorted(
        stamp for key in (FSTREAM_PUBLIC, FSTREAM_MARKET) for stamp in rig.transport.attempts(key)
    )
    assert len(stamps) > 8  # the window slides: attempts go on
    for stamp in stamps:
        inside = sum(1 for other in stamps if stamp - HOUR < other <= stamp)
        assert inside <= 4, (stamp, inside)
    assert rig.supervisor.cap_waits() >= 1
    assert any(capped)


def test_the_cap_does_not_touch_the_other_host() -> None:
    rig = make_rig(settings_overrides={"reconnect_max_per_h": 3})
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(503, times=None)

    async def scenario() -> None:
        await rig.hold(1200, step_s=10, keys=(*MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET))
        assert rig.facts(DSTREAM_PUBLIC).phase is LinkPhase.LIVE

    run(rig, scenario, ("BTCUSD_PERP",))
    assert len(rig.transport.attempts(DSTREAM_PUBLIC)) == 1
    fstream_public = rig.transport.attempts(FSTREAM_PUBLIC)
    assert len(fstream_public) <= 3  # the cap of the first hour, shared with the market link
