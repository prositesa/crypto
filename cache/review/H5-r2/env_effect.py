"""Does an environment variable change what the ``market`` group does? (loopback only, COPY work2)

Run the real ``entry.main`` for ``market universe`` and a short ``market check`` against the
loopback stand-ins of the repository's tests, under whatever environment this process was given.
Run: python -I -X utf8 env_effect.py
"""

import io
import os
import sys
from pathlib import Path

WORK = Path(__file__).resolve().parent / "work2"
sys.path[:0] = [str(WORK / "src"), str(WORK)]

from tests.unit.binance_read.rig import loopback_rig  # noqa: E402
from trader.admin.ctl import entry  # noqa: E402
from trader.admin.ctl.market_real_wiring import (  # noqa: E402
    BinanceMarketWiring,
    production_market_config,
    production_read_settings,
)

# the stream servers of the test kit import websockets on the SERVER side; build them after the
# client-side settings are read by the first import, so that both sides read the same variables
from tests.unit.ctl.test_market_loopback_hub import LoopbackStreams, serve_rest  # noqa: E402


def run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err
    try:
        code = entry.main(argv)
    finally:
        sys.stdout, sys.stderr = old
    return code, out.getvalue(), err.getvalue()


def main() -> None:
    shown = {k: v for k, v in os.environ.items() if k.startswith("WEBSOCKETS_")}
    print("environment:", shown)
    with LoopbackStreams() as streams, loopback_rig() as rig:
        serve_rest(rig)
        read = production_read_settings().model_copy(
            update={"futures_origin": rig.futures.origin, "coin_m_origin": rig.coin_m.origin}
        )
        wiring = BinanceMarketWiring(
            production_market_config(), read, stream_origins=streams.origins,
            allow_plaintext_loopback=True,
        )
        entry.production_market_wiring = lambda: wiring  # type: ignore[assignment]
        for argv in (
            ["market", "universe"],
            ["market", "check", "--seconds", "4", "--symbols", "BTCUSDT"],
        ):
            code, out, err = run(argv)
            links = [
                line.strip()[:90] for line in out.splitlines()
                if line.strip().startswith(("fstream/", "dstream/"))
            ]
            print(f"{' '.join(argv[:2])}: exit {code}; stderr={err.strip()[:160]!r}")
            for line in links[:4]:
                print("    ", line)
        print("REST requests:", len(rig.futures.requests) + len(rig.coin_m.requests))


if __name__ == "__main__":
    main()
