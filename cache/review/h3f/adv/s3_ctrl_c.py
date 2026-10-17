"""S3: SIGINT (what Ctrl+C delivers to Python) during `market watch` on the real stack over loopback.

One SIGINT after WAIT_S, then (second run) two SIGINTs 0.3 s apart. The command must end with the
exit code of its verdict on the first (not 4), with 4 on the second, and leave no connection open.
"""

import io
import pathlib
import signal
import sys
import threading
import time

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from s1_soak import Streams  # noqa: E402
from tests.unit.binance_read.rig import loopback_rig  # noqa: E402
from tests.unit.ctl.test_market_loopback_hub import serve_rest  # noqa: E402
from trader.admin.ctl import app  # noqa: E402
from trader.admin.ctl.market_wiring import MarketContext  # noqa: E402
from trader.admin.ctl.market_real_wiring import (  # noqa: E402
    BinanceMarketWiring,
    production_market_config,
    production_read_settings,
)
from trader_domain.clock import SystemClock  # noqa: E402

WAIT_S = 12.0


def run_once(streams: Streams, rig, sigints: int) -> None:  # type: ignore[no-untyped-def]
    read = production_read_settings().model_copy(
        update={"futures_origin": rig.futures.origin, "coin_m_origin": rig.coin_m.origin}
    )
    wiring = BinanceMarketWiring(
        production_market_config(), read, stream_origins=streams.origins, allow_plaintext_loopback=True
    )
    out, err = io.StringIO(), io.StringIO()

    def fire() -> None:
        for _ in range(sigints):
            signal.raise_signal(signal.SIGINT)
            time.sleep(0.3)

    timer = threading.Timer(WAIT_S, fire)
    timer.start()
    started = time.perf_counter()
    try:
        code = app.run_market(
            MarketContext.create(SystemClock(), out, err),
            wiring,
            ["market", "watch", "--seconds", "60", "--interval-s", "5", "--symbols", "BTCUSDT,BTCUSD_PERP"],
        )
        escaped = None
    except BaseException as exc:  # noqa: BLE001
        code = None
        escaped = type(exc).__name__
    took = time.perf_counter() - started
    timer.join()
    time.sleep(1.0)
    text = out.getvalue()
    print(f"sigints={sigints} exit={code} escaped={escaped} took={took:.1f}s server_open_after={streams.open_connections()}")
    print("   stdout tail:", [line for line in text.splitlines() if line.strip()][-4:])
    print("   stderr:", err.getvalue().strip().splitlines()[-2:])


def main() -> int:
    with Streams() as streams, loopback_rig() as rig:
        serve_rest(rig)
        run_once(streams, rig, 1)
        run_once(streams, rig, 2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
