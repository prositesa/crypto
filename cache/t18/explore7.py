import sys, time
sys.path.insert(0,"C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata import matrix as M
from tests.integration.marketdata.replay import Replay
from trader_domain.clock import NS_PER_MS
from trader_domain.market_quality import DataState, InputKind
kind = sys.argv[1]
AT, GAP = 25_000, 120_000
rec = M.matrix_recording("weekend")
if kind != "port":
    rec = rec.paused(AT, GAP)
until = AT + (0 if kind == "port" else GAP) + 45_000
replay = Replay(rec, policy_overrides={**M.POLICY, "clear_hold_s": 8}, until_ms=until)
if kind == "wall":
    replay.at(AT, "sleep", lambda rp: rp.rig.clock.step_utc_ns(GAP * NS_PER_MS))
elif kind == "loop":
    def starve(rp):
        rp.rig.clock.advance_ns(GAP * NS_PER_MS); rp.rig.waiter.release_due()
    replay.at(AT, "starve", starve)
else:
    replay.at(AT, "port", lambda rp: rp.rig.hub.invalidate_all("the user resumed the PC"))
t=time.perf_counter()
res = replay.run()
print("elapsed", round(time.perf_counter()-t,2), "resumes", res.diagnostics.resumes)
d=res.diagnostics
print("sync", d.sync.books_restarted, d.sync.builds_started, d.sync.desyncs, "links", [(l.connection_id,l.generation) for l in d.links])
print("store invalidations", res.rig.hub.health().counters.invalidations)
import collections
prev=None
for r in res.trace.seconds:
    if r < AT-2000: continue
    c = collections.Counter(v.state.value for v in res.trace.symbols[r].values() if not v.excluded)
    g = res.trace.feed[r]
    gates = sum(1 for v in res.trace.symbols[r].values() if v.gate_open)
    key=(tuple(sorted(c.items())), gates, g.state.value)
    if key!=prev:
        print(r, dict(c), "gates", gates, g.state.value, [x.value for x in g.ntc_codes], [(i.kind.value, i.state.value) for i in g.inputs if i.state.rank>0])
        prev=key
print("books", {s:(b.state.value,b.last_update_id) for s,b in res.books.items()})
print("book states NVDA", [(w,s.value) for w,s in res.trace.book_states("NVDAUSDT", AT-1000)][::5][:30])
