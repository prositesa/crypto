"""Scratch (H7): every market command with the internet down from the first moment (offline rig).

Every REST read fails with UNREACHABLE and every WebSocket connect is refused before the command
starts. Spec (T16 and the docstring of market.py): a down network is UNKNOWN, exit 3, never 4.
Prints the exit code, the stderr and the RESULT block of each command.
"""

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

DOWN = MarketRestError(MarketRestFault.UNREACHABLE, "getaddrinfo failed")
READS = ("listing", "depth", "klines", "book_tickers", "mark_prices", "schedule", "time")
COMMANDS = (
    ["market", "universe"],
    ["market", "check", "--seconds", "30"],
    ["market", "watch", "--seconds", "30", "--interval-s", "10"],
    ["market", "book", "BTCUSDT", "--seconds", "20"],
    ["market", "candles", "BTCUSDT"],
    ["market", "candles", "BTCUSDT", "--tf", "1m", "--verify", "--seconds", "30"],
    ["market", "bootstrap"],
    ["market", "bootstrap", "--run", "--scope", "watch"],
)


def cut(wiring: object) -> None:
    rig = wiring.rig  # type: ignore[attr-defined]
    for key in ALL_KEYS:
        endpoint: FakeEndpoint = rig.transport.endpoint(target_of(key))
        endpoint.fail_connect(
            StreamFault(
                StreamFaultPhase.CONNECT,
                StreamFaultClass.RESET,
                StreamFaultReason.TCP_REFUSED,
                "refused",
            ),
            times=None,
        )
    rig.rest.broken = {name: DOWN for name in READS}
    if wiring.exchange is not None:  # type: ignore[attr-defined]
        wiring.exchange.broken = DOWN  # type: ignore[attr-defined]


def main() -> None:
  for argv in COMMANDS:
    wiring = make_wiring(sessions=True)
    cut(wiring)
    result = run_market_ctl(argv, wiring)
    print(f"### {' '.join(argv)} -> exit {result.code}  (beats {wiring.beats})")
    lines = result.stdout.splitlines()
    print("  first:", lines[0] if lines else "")
    at = next((i for i, line in enumerate(lines) if line.startswith("RESULT")), None)
    shown = [
        line
        for line in lines
        if line.startswith(("  [FAIL]", "  [UNKNOWN]", "GLOBAL", "STATES", "NOTICE", "LIMIT"))
    ]
    for line in shown[:12]:
        print("  |", line)
    if at is not None:
        for line in lines[at : at + 4]:
            print("  R|", line)
    for line in result.stderr.splitlines():
        print("  err|", line)


if __name__ == "__main__":
    main()
