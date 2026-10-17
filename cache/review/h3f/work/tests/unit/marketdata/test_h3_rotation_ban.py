"""H3 audit (scratch, copy only): a 418/429 answered to the REPLACEMENT connection of a rotation."""

from tests.unit.marketdata.hubkit import (
    ALL_KEYS,
    DSTREAM_MARKET,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    S,
    make_rig,
)
from tests.unit.marketdata.support import run_async

HOUR = 3600 * S
BAN_S = 7200


def _scenario(status: int) -> dict[str, object]:
    rig = make_rig(settings_overrides={"rotate_after_h": 1})
    out: dict[str, object] = {}

    async def main() -> None:
        rig.carry([])
        async with rig.supervisor:
            await rig.hold(1)
            first = rig.transport.attempts(FSTREAM_MARKET)[0]
            await rig.hold((first + HOUR - 3 * S - rig.clock.monotonic_ns()) / S, step_s=5)
            for key in ALL_KEYS:  # the IP is banned on every host from now on
                rig.endpoint(key).refuse_handshake(status, retry_after_s=BAN_S, times=None)
            ban_start = rig.clock.monotonic_ns()
            before = {key.name: len(rig.transport.attempts(key)) for key in ALL_KEYS}
            await rig.hold(BAN_S - 60, step_s=5)  # the old connections keep serving
            out["attempts_during_ban"] = {
                key.name: len(rig.transport.attempts(key)) - before[key.name] for key in ALL_KEYS
            }
            out["attempt_offsets_s"] = [
                (stamp - ban_start) // S
                for stamp in rig.transport.attempts(FSTREAM_MARKET)
                if stamp >= ban_start
            ]
            out["sink_throttles"] = list(rig.sink.throttles)
            out["status"] = {
                key.name: (rig.status(key).phase.value, rig.status(key).rotations)
                for key in (FSTREAM_PUBLIC, FSTREAM_MARKET)
            }
            out["flags"] = sorted(flag.value for flag in rig.supervisor.flags())
            out["budget_blocked_until_s"] = (
                rig.supervisor._shared.budget._blocked_until - ban_start
            ) // S

    run_async(main())
    return out


def test_rotation_upgrade_refused_with_418_during_an_ip_ban() -> None:
    out = _scenario(418)
    print("\n418:", out)
    attempts = out["attempts_during_ban"]
    assert isinstance(attempts, dict)
    # the correct behaviour: after the first 418 nothing is attempted to any host for 7200 s,
    # and the rate limit sink is told so that REST stops too
    assert sum(attempts.values()) <= len(ALL_KEYS), attempts
    assert out["sink_throttles"], "the 418 was never reported to the RateLimitSink"


def test_rotation_upgrade_refused_with_429_honours_retry_after() -> None:
    out = _scenario(429)
    print("\n429:", out)
    attempts = out["attempts_during_ban"]
    assert isinstance(attempts, dict)
    assert sum(attempts.values()) <= len(ALL_KEYS), attempts
    assert out["sink_throttles"], "the 429 was never reported to the RateLimitSink"
