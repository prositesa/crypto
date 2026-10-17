"""H1r: does the mark price REST fallback fire at hub start? (T18 replay harness, virtual time)."""
import sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata.recording import load_recording
from tests.integration.marketdata.replay import Replay
from trader_domain.clock import NS_PER_MS
rt_ms = int(sys.argv[1])
rec = load_recording("usdm")
rp = Replay(rec, until_ms=8000)
rp.rest.round_trip_ns = rt_ms * NS_PER_MS
res = rp.run()
start = rp.rest.calls[0].at_mono_ns if hasattr(rp.rest.calls[0], "at_mono_ns") else None
for call in rp.rest.calls[:40]:
    print(call)
c = res.diagnostics
print("store counters mark_regressions:", res.rig.hub.health().counters.mark_regressions, "marks_applied", res.rig.hub.health().counters.marks_applied)
print("mark_prices calls:", len(rp.rest.calls_of("mark_prices")))
