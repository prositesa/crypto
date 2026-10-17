import sys
sys.path.insert(0,"C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata.test_replay_no_flap import *
res = scaled()
rec = load_recording("weekend")
sil = silence_of(rec, res)
end = res.trace.seconds[-1]
final = res.trace.symbols[end]
quiet = {s for s, v in final.items() if v.state is DataState.QUIET}
active = {s for s, last in sil.last_row_ms.items() if s in sil.scored and end - last <= 10_000}
print(end, len(quiet), len(active), sorted(active & quiet))
for s in sorted(active & quiet)[:5]:
    print(s, sil.last_row_ms[s], input_of(final[s], InputKind.BOOK_TOP))
print(len(sil.scored), sorted(sil.never_spoke & {s for s,f in sil.families.items() if f is ContractFamily.TRADIFI_PERPETUAL} - set(__import__("json").load(open(".cache/t18/universe.json"))["quiet_tradifi"])))
res2 = without_proofs()
final2 = res2.trace.symbols[end]
stale = [s for s,v in final2.items() if not v.excluded and input_of(v, InputKind.BOOK_TOP).state is DataState.STALE]
print("stale", len(stale), [(s, end - sil.last_row_ms.get(s, -1)) for s in stale][:40])
print("BTCUSD1", sil.last_row_ms.get("BTCUSD1"), input_of(final2["BTCUSD1"], InputKind.BOOK_TOP))
