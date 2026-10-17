import sys, time, collections, json
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata.recording import load_recording
from tests.integration.marketdata.replay import Replay
from tests.integration.marketdata import faults as F
from tests.integration.marketdata.replay_rest import ReplayRest
from trader_domain.market_quality import DataState, InputKind

rec = load_recording("weekend")
which = sys.argv[1]
victim = sys.argv[2] if len(sys.argv) > 2 else "NVDAUSDT"
onset = int(sys.argv[3]) if len(sys.argv) > 3 else 14000
until = int(sys.argv[4]) if len(sys.argv) > 4 else 40000
probe = Replay(rec)  # for truth
truth = probe.rest.truth
if which == "drop": fault = F.drop_event(rec, victim, onset)
elif which == "repeat": fault = F.repeat_event(rec, victim, onset)
elif which == "swap": fault = F.swap_events(rec, victim, onset)
elif which == "top": fault = F.corrupt_top(rec, truth, victim, onset)
elif which == "deep": fault = F.corrupt_deep(rec, truth, victim, onset)
elif which == "crossbook": fault = F.crossed_book(rec, truth, victim, onset)
elif which == "crossticker": fault = F.crossed_ticker(rec, victim, onset)
elif which == "stop": fault = F.stop_symbol(rec, victim, onset)
elif which == "cut": fault = F.cut_socket(rec, victim, onset)
elif which == "freeze": fault = F.freeze_marks(rec, victim, onset)
elif which == "shift31": fault = F.shift_marks(rec, victim, onset, 3100, "shift31")
elif which == "shift29": fault = F.shift_marks(rec, victim, onset, 2900, "shift29")
elif which == "late": fault = F.late_events(rec, onset, 5000)
print("fault", fault.name, dict(fault.facts))
policy = {"verify_interval_s": 10}
replay = Replay(rec, frames=fault.frames, policy_overrides=policy, until_ms=until)
fault.setup(replay)
t = time.perf_counter()
res = replay.run()
print("elapsed", round(time.perf_counter() - t, 2))
d = res.diagnostics
print("desyncs", d.sync.desyncs, "ignored_old", d.sync.events_ignored_old, "applied", d.sync.events_applied, "builds", d.sync.builds_started, d.sync.builds_completed, "snapshots", d.sync.snapshots_requested, "stale", d.sync.snapshots_stale)
print("reconcile gaps", d.reconcile.gaps, "mism", d.reconcile.mismatches, "books_behind", d.reconcile.books_behind, "resub", d.reconcile.resubscribes, "resyncs", d.reconcile.resyncs_demanded, "reseeds", d.reconcile.reseeds)
print("links", [(l.connection_id, l.phase.value, l.generation, l.reconnects_1h if hasattr(l, 'reconnects_1h') else None) for l in d.links])
print("derived", replay.rest.derived_served, "captured", replay.rest.captured_served)
import os
victim = os.environ.get("VICTIM", victim)
tr = res.trace
prev=None
for r in tr.seconds:
    v = tr.symbols[r][victim]
    bad = [(i.kind.value, i.state.value, [x.value for x in i.reasons]) for i in v.inputs if i.state.rank > DataState.QUIET.rank]
    g = tr.feed[r]
    key=(v.state, v.gate_open, tuple(c for c in v.ntc_codes), tuple((b[0],b[1]) for b in bad), g.state, tuple(g.ntc_codes))
    if key != prev:
        print(r, v.state.value, v.gate_open, [c.value for c in v.ntc_codes], bad, "| feed", g.state.value, [c.value for c in g.ntc_codes])
        prev = key
coll = collections.Counter()
for r in tr.seconds:
    if r < 9000: continue
    for s_, v in tr.symbols[r].items():
        if s_ != victim and not v.excluded and v.state.rank >= DataState.STALE.rank:
            coll[(s_.encode("unicode_escape").decode(), v.state.value)] += 1
print("collateral after 9 s", dict(coll))
print("book states of victim:")
prev=None
for when, st in tr.book_states(victim):
    if st != prev:
        print("  ", when, st.value); prev = st
