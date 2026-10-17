# Synthetic normalized market events; measures json encode + gzip/zstd cost per MB of raw journal (laptop).
import json, time, zlib, random, sys
random.seed(1)
ev = []
for i in range(200000):
    ev.append({"seq": i, "t_ns": 1792000000000000000 + i*1000, "venue": "BINANCE", "kind": "bookTicker",
               "sym": random.choice(["BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","DOGEUSDT"]),
               "bid": f"{random.uniform(1,90000):.2f}", "bq": f"{random.uniform(0,50):.3f}",
               "ask": f"{random.uniform(1,90000):.2f}", "aq": f"{random.uniform(0,50):.3f}"})
t=time.perf_counter(); lines=[json.dumps(e, separators=(",",":")) for e in ev]; t_enc=time.perf_counter()-t
raw=("\n".join(lines)+"\n").encode()
mb=len(raw)/2**20
t=time.perf_counter(); c6=zlib.compress(raw,6); t6=time.perf_counter()-t
t=time.perf_counter(); c1=zlib.compress(raw,1); t1=time.perf_counter()-t
print(f"raw MB {mb:.1f}; json encode {mb/t_enc:.1f} MB/s; zlib6 {mb/t6:.1f} MB/s ratio {len(raw)/len(c6):.1f}; zlib1 {mb/t1:.1f} MB/s ratio {len(raw)/len(c1):.1f}")
try:
    from compression import zstd
    t=time.perf_counter(); cz=zstd.compress(raw,3); tz=time.perf_counter()-t
    print(f"zstd3 {mb/tz:.1f} MB/s ratio {len(raw)/len(cz):.1f}")
except Exception as e:
    print("zstd unavailable:", e)
