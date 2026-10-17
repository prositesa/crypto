"""E5b: a 418 on one host blocks EVERY host (an IP ban covers all); 429 only waits that link.

Also: Retry-After beyond 3 days is clamped, a ban report reaches the sink once per failure, and the
wait is max(Retry-After, backoff).
"""

import asyncio

import common
from common import run

from tests.unit.marketdata.hubkit import (
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    make_rig,
)
from trader_domain.clock import NS_PER_S

S = NS_PER_S


async def main() -> None:
    rig = make_rig()
    rig.carry(["BTCUSDT", "BTCUSD_PERP"])
    await rig.supervisor.start()
    await rig.hold(5)
    t_ban = rig.clock.monotonic_ns()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(418, retry_after_s=130, times=1)
    rig.endpoint(FSTREAM_PUBLIC).latest.reset_peer()
    await rig.hold(300, step_s=5)
    attempts = {
        name: [round((a - t_ban) / S, 1) for a in rig.transport.attempts(key) if a >= t_ban]
        for name, key in (("fstream/public", FSTREAM_PUBLIC), ("fstream/market", FSTREAM_MARKET), ("dstream/public", DSTREAM_PUBLIC))
    }
    print("attempt offsets after the 418 (s):", attempts)
    print("sink bans:", rig.sink.bans, "throttles:", rig.sink.throttles)
    # nothing may connect to ANY host in the first 130 s after the 418 answer
    early = {k: [a for a in v if 0 < a < 129] for k, v in attempts.items()}
    print("attempts inside the ban window (should be only the failing one):", early)
    await rig.supervisor.stop()


run(main())
