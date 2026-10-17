import sys, time, collections
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata.recording import load_recording
from tests.integration.marketdata.replay import Replay
from trader_domain.market_quality import DataState

name = sys.argv[1] if len(sys.argv) > 1 else "weekend"
rec = load_recording(name)
print("frames", len(rec.frames), "snapshots", [(s.symbol, s.response_ms) for s in rec.snapshots], "watch", rec.watch, "tracked", sorted(rec.tracked))
started = time.perf_counter()
replay = Replay(rec)
result = replay.run()
print("elapsed", round(time.perf_counter() - started, 2), "delivered", result.delivered, "dropped_no_peer", result.dropped_no_peer, "dropped_unsub", result.dropped_unsubscribed)
trace = result.trace
for r in trace.seconds:
    if r % 5000 == 0 or r < 12000:
        c = collections.Counter(v.state.value for v in trace.symbols[r].values() if not v.excluded)
        g = trace.feed[r]
        print(r, dict(c), g.state.value, [x.value for x in g.ntc_codes])
d = result.diagnostics
print("rest calls", collections.Counter(c.name for c in replay.rest.calls))
print("captured", replay.rest.captured_served, "derived", replay.rest.derived_served)
print("sync desyncs", d.sync.desyncs, "snaps", d.sync.snapshots_requested, d.sync.snapshots_loaded)
print("reconcile", d.reconcile)
print("links", [(l.connection_id, l.phase.value, l.generation) for l in d.links])
print("ghosts", result.ghost_samples)
print("---- non-FRESH details")
for r in (3000, 20000, 34000, 36000, 76000):
    if r not in trace.symbols: continue
    for s, v in trace.symbols[r].items():
        if v.excluded or v.state is DataState.FRESH: continue
        bad = [(i.kind.value, i.state.value, [x.value for x in i.reasons]) for i in v.inputs if i.state.rank > DataState.QUIET.rank]
        print(r, s.encode("unicode_escape").decode(), v.state.value, bad)
