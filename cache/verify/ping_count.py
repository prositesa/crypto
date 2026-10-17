"""Throwaway: count the requests that `exchange ping --clock-samples N` sends, on the loopback fake."""
from collections import Counter

from tests.unit.ctl.world import world
from trader.adapters.base.transport import TransportKind

for kind in (TransportKind.HTTPX2, TransportKind.STDLIB):
    for n in ("1", "2"):
        with world(kind=kind, generate_key=False) as w:
            s = w.run("exchange", "ping", "--clock-samples", n)
            print(kind.name, "clock-samples", n, "-> exit", s.code, "requests", len(w.exchange.requests),
                  dict(Counter(w.exchange.paths())), "methods", sorted(w.exchange.methods()),
                  "key header on any:", any(r.has_key_header for r in w.exchange.requests))
