"""H3-R3: a 418 (IP ban, Retry-After 7200) or 429 on the HANDSHAKE of a rotation's replacement.

Plan T11: "handshake 429/418 waits max(Retry-After, backoff) ... and feeds the RateLimitSink (an IP
ban covers every host)". This script compares two paths on ManualClock (rotate_after_h = 1):
  A. the ban answers a RECONNECT of fstream/public (the server resets the link at minute 30);
  B. the ban answers the REPLACEMENT connect of the rotation of fstream/public (from minute 59).
For each: what the RateLimitSink was told, and how many upgrade attempts reached fstream/public
during the 7200 s of the ban.
"""

import asyncio
import gc
import pathlib
import sys

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from tests.unit.marketdata.hubkit import FSTREAM_PUBLIC  # noqa: E402
from tests.unit.marketdata.hubrig import QuickDriver, make_hub  # noqa: E402
from tests.unit.marketdata.test_hub_day import small_universe  # noqa: E402

MINUTE = 60
STATUS = int(sys.argv[1]) if len(sys.argv) > 1 else 418
RETRY_AFTER = 7200


def link(hub, name):  # type: ignore[no-untyped-def]
    return next(s for s in hub._supervisor.statuses() if s.connection_id == name)


async def scenario(path: str) -> None:
    rig = make_hub(settings_overrides={"rotate_after_h": 1})
    small_universe(rig)
    hub = rig.hub
    await hub.start()
    await rig.hold(5 * MINUTE, step_s=2)
    driver = rig.driver
    assert isinstance(driver, QuickDriver)
    driver.rounds = 8
    endpoint = rig.endpoint(FSTREAM_PUBLIC)
    ban_start = 30 if path == "A" else 59
    attempts_during_ban = 0
    peers_before = None
    for minute in range(5, 5 + 140):
        if minute == ban_start:
            endpoint.refuse_handshake(STATUS, retry_after_s=RETRY_AFTER, times=None)
            peers_before = len(endpoint.peers)
            refused_before = len(rig.transport.attempts(FSTREAM_PUBLIC))
            ban_ns = rig.clock.monotonic_ns()
            if path == "A":
                for peer in rig.peers(FSTREAM_PUBLIC):
                    peer.reset_peer()
        await rig.hold(MINUTE, step_s=2)
    connects = [e for e in rig.events if "fstream.test/public" in e and "connect" in e.lower()]
    tries = [t for t in rig.transport.attempts(FSTREAM_PUBLIC) if ban_ns <= t < ban_ns + RETRY_AFTER * 10**9]
    gaps = [round((b - a) / 1e9) for a, b in zip(tries, tries[1:])]
    print(f"[{path}] upgrade attempts to fstream/public during the ban window: {len(tries)}; seconds between them: {gaps}")
    status = link(hub, "fstream/public")
    print(f"[{path}] HTTP {STATUS} Retry-After {RETRY_AFTER}s from minute {ban_start}:")
    print(f"    sink.throttles={rig.sink.throttles} sink.bans={rig.sink.bans}")
    print(f"    connect events on fstream/public total={len(connects)} (before ban {refused_before})")
    print(f"    fstream/public phase={status.phase.value} rotations={status.rotations} "
          f"reconnects_1h={status.reconnects_1h} attempts_1h={status.attempts_1h} "
          f"last_failure={status.last_failure}")
    others = [(s.connection_id, s.phase.value) for s in hub._supervisor.statuses()]
    print(f"    all links: {others}")
    print(f"    last connect events: {connects[-8:]}")
    await hub.stop()


async def main() -> None:
    await scenario("A")
    await scenario("B")


asyncio.run(main())
gc.collect()

