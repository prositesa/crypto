"""Throwaway: one `exchange status` run through the real ctl app, real BinanceAdapter and real
transport, against the loopback SYNTHETIC fake exchange of tests/unit/ctl (no real network)."""
import sys

from tests.unit.ctl.world import world
from trader.adapters.base.transport import TransportKind

kind = TransportKind[sys.argv[1]]
with world(kind=kind) as w:
    s = w.run("exchange", "status", "--symbols", "BTCUSDT,ETHUSDT")
    print(f"=== transport {kind.name}: exit code {s.code}")
    print(s.stdout)
    print("--- stderr:", repr(s.stderr))
    print("--- fake exchange saw:", len(w.exchange.requests), "requests; methods", sorted(w.exchange.methods()))
    paths = w.exchange.paths()
    from collections import Counter
    for p, n in Counter(paths).items():
        print(f"    {n} x GET {p}")
    print("--- all signed requests verified:", all(r.signature_ok and r.timestamp_ok for r in w.exchange.signed_requests()))
