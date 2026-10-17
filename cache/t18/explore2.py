import sys, time, collections, json
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata.recording import load_recording
from tests.integration.marketdata.replay import Replay
from trader_domain.market_quality import DataState

rec = load_recording("weekend")
policy = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
broken = len(sys.argv) > 2 and sys.argv[2] == "norest"
replay = Replay(rec, policy_overrides=policy)
if broken:
    from trader_domain.market_ports import MarketRestError, MarketRestFault
    replay.rest.broken["book_tickers"] = MarketRestError(MarketRestFault.TIMEOUT, "scripted")
started = time.perf_counter()
result = replay.run()
print("elapsed", round(time.perf_counter() - started, 2))
trace = result.trace
for r in trace.seconds:
    if r % 5000 == 0:
        c = collections.Counter(v.state.value for v in trace.symbols[r].values() if not v.excluded)
        g = trace.feed[r]
        print(r, dict(c), g.state.value, [x.value for x in g.ntc_codes])
last = trace.seconds[-1]
q = sorted(s for s, v in trace.symbols[last].items() if v.state is DataState.QUIET)
print("QUIET at end", len(q))
uni = json.load(open("C:/Users/NSDAA/CRYPTO/.cache/t18/universe.json"))
quiet_tradifi = set(uni["quiet_tradifi"])
print("quiet tradifi that are QUIET", len(quiet_tradifi & set(q)), "of", len(quiet_tradifi), "others quiet:", sorted(set(q) - quiet_tradifi))
print("tradifi quiet not quiet:", [(s, trace.symbols[last][s].state.value) for s in sorted(quiet_tradifi - set(q))])
print("reasons of quiet:", collections.Counter(tuple(x.value for x in [i for i in trace.symbols[last][s].inputs if i.kind.value=="BOOK_TOP"][0].reasons) for s in q))
bad = collections.Counter()
for r in trace.seconds:
    for s, v in trace.symbols[r].items():
        if v.excluded: continue
        if v.state in (DataState.STALE, DataState.GAP, DataState.DESYNC, DataState.CROSSED, DataState.INVALID, DataState.DISCONNECTED):
            bad[(s.encode("unicode_escape").decode(), v.state.value)] += 1
print("forbidden states:", dict(bad))
d = result.diagnostics
print("reconcile", d.reconcile)
print("---- LAGGING details")
for r in (5000, 20000, 34000, 76000):
    for s, v in trace.symbols[r].items():
        if v.excluded or v.state is not DataState.LAGGING: continue
        bad = [(i.kind.value, i.state.value, [x.value for x in i.reasons], i.evidence) for i in v.inputs if i.state.rank > DataState.QUIET.rank]
        print(r, s.encode("unicode_escape").decode(), v.state.value, bad)
