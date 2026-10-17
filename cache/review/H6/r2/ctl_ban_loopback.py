"""H6 r2: `market universe` on the REAL wiring and the production httpx2 transport, over loopback fake
hosts, when the exchange answers 418 (with Retry-After) or 429 (without). What reaches the wire,
what the user reads, which exit code."""

import gc
import io
import sys

from tests.unit.binance_read.fake_exchange import error_reply
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl.test_market_real_wiring import loopback_wiring, serve_the_captured_bodies
from trader.adapters.base.transport import TransportKind
from trader.admin.ctl import app
from trader.admin.ctl.market_wiring import MarketContext
from trader_domain.clock import SystemClock


def run(case: str) -> None:
    out, err = io.StringIO(), io.StringIO()
    with loopback_rig() as rig:
        serve_the_captured_bodies(rig)
        if case == "418":
            rig.futures.fail(
                "/fapi/v1/exchangeInfo",
                error_reply(418, -1003, "SYNTHETIC", headers=(("Retry-After", "777"),)),
            )
        else:
            rig.futures.fail("/fapi/v1/exchangeInfo", error_reply(429, -1003, "SYNTHETIC", headers=(("Retry-After", "300"),)))
        context = MarketContext.create(SystemClock(), out, err)
        code = app.run_market(
            context, loopback_wiring(rig, kind=TransportKind.HTTPX2), ["market", "universe"]
        )
        gc.collect()
        print(f"=== {case}: exit code {code}")
        print("fapi paths:", [r.path for r in rig.futures.requests])
        print("dapi paths:", [r.path for r in rig.coin_m.requests])
    text = out.getvalue()
    print("stderr:", repr(err.getvalue()[:300]))
    print("ascii:", text.isascii())
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if "WAIT BEFORE" in line)
    for line in lines[start:start + 8]:
        print("  |", line)


for case in sys.argv[1:] or ["418", "429"]:
    run(case)
