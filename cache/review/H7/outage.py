"""Scratch (H7, M§66): `market watch` while the internet goes away and comes back (offline scenario).

All four sockets are reset at beat CUT and refuse every new connect until beat BACK; every REST read
fails with UNREACHABLE in the same interval. Virtual time: 1 beat = 1 s. Prints the watch blocks.
"""

import sys

from tests.contract.stream.fakes import FakeEndpoint
from tests.unit.ctl.market_support import make_wiring, run_market_ctl
from tests.unit.marketdata.hubkit import ALL_KEYS, target_of
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.stream_seam import (
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
)

CUT = int(sys.argv[1])
BACK = int(sys.argv[2])
SECONDS = int(sys.argv[3])
DOWN = MarketRestError(MarketRestFault.UNREACHABLE, "connection refused")
READS = ("listing", "depth", "klines", "book_tickers", "mark_prices", "schedule", "time")

wiring = make_wiring(sessions=True)


def endpoints(rig: object) -> list[FakeEndpoint]:
    return [rig.transport.endpoint(target_of(key)) for key in ALL_KEYS]  # type: ignore[attr-defined]


def on_beat(rig: object, beat: int) -> None:
    if beat == CUT:
        for endpoint in endpoints(rig):
            endpoint.fail_connect(
                StreamFault(
                    StreamFaultPhase.CONNECT,
                    StreamFaultClass.RESET,
                    StreamFaultReason.TCP_REFUSED,
                    "refused",
                ),
                times=None,
            )
            for peer in endpoint.peers:
                if not peer.closed:
                    peer.reset_peer()
        rig.rest.broken = {name: DOWN for name in READS}  # type: ignore[attr-defined]
    if beat == BACK:
        for endpoint in endpoints(rig):
            endpoint.clear_failures()
        rig.rest.broken = {}  # type: ignore[attr-defined]


wiring.on_beat = on_beat
result = run_market_ctl(
    ["market", "watch", "--seconds", str(SECONDS), "--interval-s", sys.argv[4] if len(sys.argv) > 4 else "10"], wiring
)
print("exit code:", result.code)
lines = result.stdout.splitlines()
verdict_at = next((i for i, line in enumerate(lines) if line.startswith("WATCH ENDED")), len(lines))
for line in lines[:verdict_at]:
    print("out|", line)
print("out| --- final verdict (selected)")
for line in lines[verdict_at:]:
    if line.startswith(("WATCH ENDED", "GLOBAL", "STATES", "CLOCK", "LATENCY", "REST ", "FEEDS", "        ")) or "[FAIL]" in line or "[UNKNOWN]" in line or "[WARN]" in line or line.startswith(("RESULT", "  NOT VERIFIED", "  FAILED", "  PASSED", "  exit code")):
        print("out|", line)
for line in result.stderr.splitlines():
    print("err|", line)
