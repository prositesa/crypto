import sys, time, collections
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata.recording import load_recording
from tests.integration.marketdata.replay import Replay
U = ["BTCUSDT","ETHUSDT","BTCUSDC","XAUUSDT","NVDAUSDT","NAVERUSDT","TSLAUSDT","BTCUSDT_261225","ETHUSDT_261225","\u5e01\u5b89\u4eba\u751fUSDT","AGPUUSDT","APLDUSDT","BWETUSDT","GAIBUSDT","BTCUSD_PERP","ETHUSD_PERP","SOLUSD_PERP","BTCUSD_261225"]
rec = load_recording("weekend").restricted(U)
print(len(rec.frames), rec.watch, sorted(rec.tracked))
t=time.perf_counter()
res = Replay(rec, until_ms=30000).run()
print("elapsed", round(time.perf_counter()-t,2))
tr=res.trace
last=tr.seconds[-1]
print(collections.Counter(v.state.value for v in tr.symbols[last].values() if not v.excluded), len(tr.symbols[last]))
print(res.diagnostics.sync.desyncs)
