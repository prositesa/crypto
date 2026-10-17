"""Scratch (H7, exit codes): the REAL market stack (httpx2 + websockets) when every host drops us.

A loopback TCP server accepts every connection and closes it at once (what a dead route or a
middlebox reset looks like); the production wiring is pointed at it (REST and both stream hosts).
No Binance host is contacted. Spec: a down network is UNKNOWN (exit 3), never 1 or 4.

Usage: python -X utf8 real_down.py <command words after "market"...>
"""

import io
import socket
import sys
import threading
import time

from trader.admin.ctl import app
from trader.admin.ctl.market_real_wiring import (
    BinanceMarketWiring,
    production_market_config,
    production_read_settings,
)
from trader.admin.ctl.market_wiring import MarketContext
from trader.adapters.base.transport import TransportKind
from trader_domain.clock import SystemClock
from trader_domain.market_models import StreamHost


def serve(listener: socket.socket, stop: threading.Event) -> None:
    listener.settimeout(0.2)
    while not stop.is_set():
        try:
            conn, _ = listener.accept()
        except TimeoutError:
            continue
        except OSError:
            return
        conn.close()


listener = socket.socket()
listener.bind(("127.0.0.1", 0))
listener.listen(64)
port = listener.getsockname()[1]
stop = threading.Event()
thread = threading.Thread(target=serve, args=(listener, stop), daemon=True)
thread.start()

origin = f"http://127.0.0.1:{port}"
read = production_read_settings().model_copy(
    update={"futures_origin": origin, "coin_m_origin": origin}
)
wiring = BinanceMarketWiring(
    production_market_config(),
    read,
    stream_origins={StreamHost.FSTREAM: f"ws://127.0.0.1:{port}", StreamHost.DSTREAM: f"ws://127.0.0.1:{port}"},
    transport_kind=TransportKind.HTTPX2,
    allow_plaintext_loopback=True,
)
out, err = io.StringIO(), io.StringIO()
started = time.monotonic()
code = app.run_market(MarketContext.create(SystemClock(), out, err), wiring, ["market", *sys.argv[1:]])
elapsed = time.monotonic() - started
stop.set()
listener.close()
print(f"### market {' '.join(sys.argv[1:])} -> exit {code} in {elapsed:.1f} s")
lines = out.getvalue().splitlines()
for index, line in enumerate(lines):
    if line.startswith(("This command", "BOOK    ", "GLOBAL", "  [FAIL]", "  [UNKNOWN] MD.watch", "  [UNKNOWN] MD.listing.parse")):
        print("  |", line)
        for follow in lines[index + 1 : index + 5]:
            if follow.startswith("             "):
                print("  |", follow)
    if line.startswith(("  FAILED", "  NOT VERIFIED", "  PASSED", "  exit code")):
        print("  R|", line)
for line in err.getvalue().splitlines():
    print("  err|", line)
print("  ascii:", out.getvalue().isascii() and err.getvalue().isascii())
